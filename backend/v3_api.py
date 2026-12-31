"""COME.in mobile design implementation; additive tables and existing domain models.
No existing columns or data are removed. Run migrate_v3.py before upgrading.
"""
from password_policy import require_strong

import hashlib, json, os, secrets, uuid, re
from email_validation import email_error
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Header
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import JSON, String, Integer, ForeignKey, UniqueConstraint, select, delete
from sqlalchemy.orm import Mapped, mapped_column, Session
from sqlalchemy.exc import IntegrityError
from main import Base, engine, db, current, role, tenant_get, User, Tenant, Notice, Ticket, Invoice, Payment, passwords, invoice_out
from v2_api import Room, Facility, ChatMessage, ChatAttachment, Meal, Expense, receipt

router=APIRouter(prefix='/api/v3',tags=['COME.in V3'])
def now():return datetime.now(timezone.utc)
def iso(value):return (value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value).isoformat()
class Document(Base):
 __tablename__='comein_v3_documents'
 id:Mapped[int]=mapped_column(primary_key=True)
 tenant_id:Mapped[int]=mapped_column(ForeignKey('tenants.id'),index=True)
 kind:Mapped[str]=mapped_column(String(40),index=True)
 key:Mapped[str]=mapped_column(String(120))
 payload:Mapped[dict]=mapped_column(JSON,default=dict)
 __table_args__=(UniqueConstraint('tenant_id','kind','key'),)
class PrivateFile(Base):
 __tablename__='comein_v3_files'
 id:Mapped[int]=mapped_column(primary_key=True)
 tenant_id:Mapped[int]=mapped_column(ForeignKey('tenants.id'),index=True)
 author_id:Mapped[int]=mapped_column(ForeignKey('users.id'))
 purpose:Mapped[str]=mapped_column(String(20))
 filename:Mapped[str]=mapped_column(String(180))
 mime:Mapped[str]=mapped_column(String(80))
 key:Mapped[str]=mapped_column(String(40),unique=True)
 size:Mapped[int]=mapped_column(Integer)
class Alert(Base):
 __tablename__='comein_v3_alerts'
 id:Mapped[int]=mapped_column(primary_key=True)
 tenant_id:Mapped[int]=mapped_column(ForeignKey('tenants.id'),index=True)
 user_id:Mapped[Optional[int]]=mapped_column(ForeignKey('users.id'),nullable=True)
 audience:Mapped[str]=mapped_column(String(20),default='all')
 title:Mapped[str]=mapped_column(String(180))
 body:Mapped[str]=mapped_column(String(1000))
 destination:Mapped[str]=mapped_column(String(40))
 created_at:Mapped[str]=mapped_column(String(50),default=lambda:iso(now()))

def doc(s,tenant,kind,key):return s.scalar(select(Document).where(Document.tenant_id==tenant,Document.kind==kind,Document.key==str(key)))
def meta(s,tenant,kind,key):
 d=doc(s,tenant,kind,key);return dict(d.payload) if d else {}
def put(s,tenant,kind,key,data):
 d=doc(s,tenant,kind,key)
 if d:d.payload=dict(data)
 else:s.add(Document(tenant_id=tenant,kind=kind,key=str(key),payload=dict(data)))
 return data
def owner(u):role(u,'owner','manager')
def alert(s,u,title,body,destination,user_id=None,audience='all',property_id=None,entity_id=None):
 a=Alert(tenant_id=u.tenant_id,user_id=user_id,audience=audience,title=title,body=body[:1000],destination=destination)
 s.add(a)
 s.flush()
 if os.environ.get('PUSH_ENABLED') == '1':
  from push_notifications import PushJob
  s.add(PushJob(alert_id=a.id))
 if property_id is not None or entity_id is not None:
  s.flush()
  put(s,u.tenant_id,'alert_meta',a.id,{'property_id':property_id,'entity_id':entity_id,'created_by':u.id})
 return a
def audit(s,u,action,details):put(s,u.tenant_id,'audit',uuid.uuid4().hex,{'actor':u.id,'action':action,'details':details,'at':iso(now())})
def commit(s):
 try:s.commit()
 except IntegrityError:s.rollback();raise HTTPException(409,'This record conflicts with an existing record. Refresh and try again.')
def property_exists(s,u,pid,lock=False):
 if pid==0:
  # The tenant remains the account/billing anchor after its primary PG is deleted.
  if lock:s.scalar(select(Tenant).where(Tenant.id==u.tenant_id).with_for_update())
  if meta(s,u.tenant_id,'primary_property',0).get('deleted'):raise HTTPException(404,'Active property not found')
  return
 q=select(Document).where(Document.tenant_id==u.tenant_id,Document.kind=='property',Document.key==str(pid))
 # Serialize property-scoped writes against permanent deletion on PostgreSQL.
 if lock:q=q.with_for_update()
 prop=s.scalar(q)
 if not prop or prop.payload.get('archived'):
  raise HTTPException(404,'Active property not found')
def property_name(s,u,pid):
 property_exists(s,u,pid)
 return next((p['name'] for p in property_rows(s,u) if p['id']==pid), 'Unknown PG')
def message_property(s,u,message):
 return int(meta(s,u.tenant_id,'message_meta',message.id).get('property_id',0))
def chat_access(s,u,pid,lock=False):
 property_exists(s,u,pid,lock=lock)
 if u.role in ('resident','staff') and int(meta(s,u.tenant_id,'resident_meta' if u.role=='resident' else 'staff_meta',u.id).get('property_id',0) or 0)!=pid:
  raise HTTPException(403,'This community belongs to another PG')
def visible_property(s,u,pid):
 return u.role!='resident' or int(meta(s,u.tenant_id,'resident_meta',u.id).get('property_id',0))==int(pid)
def visible_alert(s,u,a):
 md=meta(s,u.tenant_id,'alert_meta',a.id)
 return md.get('property_id') is None or visible_property(s,u,md['property_id'])
def alert_access(s,u,a,md=None):
 if a.tenant_id!=u.tenant_id or (a.user_id is not None and a.user_id!=u.id):return False
 if not (a.audience=='all' or a.audience==u.role or a.audience=='owners' and u.role in ('owner','manager')):return False
 md=meta(s,u.tenant_id,'alert_meta',a.id) if md is None else md
 if 'recipient_ids' in md and u.id not in md['recipient_ids']:return False
 return (md.get('property_id') is None or visible_property(s,u,md['property_id'])) and (a.user_id==u.id or int(md.get('created_by',-1))!=u.id)

def notification_rows(s,u):
 """Last 200 visible notifications, not the last 200 alerts for the whole tenant."""
 read=set(meta(s,u.tenant_id,'alert_read',u.id).get('ids',[]))
 audience=['all',u.role]+(['owners'] if u.role in ('owner','manager') else [])
 q=select(Alert).where(Alert.tenant_id==u.tenant_id,
     (Alert.user_id.is_(None))|(Alert.user_id==u.id),Alert.audience.in_(audience))
 result=[];before=None
 while len(result)<200:
  page=s.scalars((q if before is None else q.where(Alert.id<before)).order_by(Alert.id.desc()).limit(200)).all()
  if not page:break
  ids=[str(a.id) for a in page]
  metadata={d.key:d.payload for d in s.scalars(select(Document).where(Document.tenant_id==u.tenant_id,
      Document.kind=='alert_meta',Document.key.in_(ids)))}
  hidden={d.key:d.payload.get('alert_created_at') for d in s.scalars(select(Document).where(Document.tenant_id==u.tenant_id,
      Document.kind=='alert_hidden',Document.key.in_([f'{u.id}:{i}' for i in ids])))}
  for a in page:
   md=metadata.get(str(a.id),{})
   if md.get('superseded') or hidden.get(f'{u.id}:{a.id}')==a.created_at or not alert_access(s,u,a,md):continue
   result.append(dict(id=a.id,title=a.title,body=a.body,destination=a.destination,
       entity_id=md.get('entity_id'),property_id=md.get('property_id'),created_at=a.created_at,read=a.id in read))
   if len(result)==200:break
  before=page[-1].id
  if len(page)<200:break
 return result

@router.get('/notifications')
def notifications(u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner','manager','resident','staff')
 return {'notifications':notification_rows(s,u)}

def safe_file(s,u,fid,purpose):
 if not fid:return
 f=tenant_get(s,PrivateFile,fid,u.tenant_id)
 if f.author_id!=u.id or f.purpose!=purpose:raise HTTPException(403,'This attachment cannot be used here')
def safe_email(v):
 v=v.strip().lower()
 error=email_error(v)
 if error:raise HTTPException(422,error)
 return v
def security_check(u,payload,authorization,session):
 if payload.get('iat',0)<=meta(session,u.tenant_id,'deleted_account',u.id).get('deleted_at',0):raise HTTPException(401,'Sign in again.')
 key=hashlib.sha256(authorization.encode()).hexdigest()
 if doc(session,u.tenant_id,'revoked',key) or (payload.get('jti') and doc(session,u.tenant_id,'revoked_session',payload['jti'])):raise HTTPException(401,'Session has ended. Sign in again.')
 before=meta(session,u.tenant_id,'security',u.id).get('changed_at',0)
 if payload.get('iat',0)<before:raise HTTPException(401,'Account security changed. Sign in again.')

def profile_out(s,u):
 from identity_api import photo_revision
 t=s.get(Tenant,u.tenant_id);prefs=meta(s,u.tenant_id,'profile',u.id)
 from phone_auth import VerifiedPhone
 verified=s.get(VerifiedPhone,u.id)
 return {'id':u.id,'name':u.name,'email':u.email,'role':u.role,'room':u.room,'phone':prefs.get('phone',''),'login_phone':verified.phone if verified else '', 'verified_login_phone':verified.phone if verified and verified.verified_at>0 else '', 'photo_revision':photo_revision(s,u.tenant_id,'user',u.id),'home_tour_seen':bool(meta(s,u.tenant_id,'home_tour',u.id).get('seen')),'preferences':prefs,'must_change_password':bool(meta(s,u.tenant_id,'onboarding',u.id).get('must_change',False)),'tenant':{'id':t.id,'name':t.name}}
@router.get('/profile')
def profile(u:User=Depends(current),s:Session=Depends(db)):return profile_out(s,u)
@router.post('/home-tour/seen')
def mark_home_tour_seen(u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner','manager','resident','staff')
 # Serialize concurrent acknowledgements and store only the authenticated user's flag.
 s.scalar(select(User).where(User.id==u.id).with_for_update())
 if not meta(s,u.tenant_id,'home_tour',u.id).get('seen'):
  put(s,u.tenant_id,'home_tour',u.id,{'seen':True})
  commit(s)
 return {'seen':True}
@router.get('/login-status')
def login_status(u:User=Depends(current),s:Session=Depends(db)):
 from main import property_setup_pending
 return {'role':u.role,'must_change_password':bool(meta(s,u.tenant_id,'onboarding',u.id).get('must_change')),**({'property_setup_pending':property_setup_pending(s,u)} if meta(s,u.tenant_id,'property_setup_required',u.id).get('required') else {})}

@router.patch('/profile')
def edit_profile(data:dict,u:User=Depends(current),s:Session=Depends(db)):
 if 'appearance' in data and data['appearance'] not in ('Light','Dark','System'):raise HTTPException(422,'Invalid appearance')
 if 'notifications' in data and (not isinstance(data['notifications'],dict) or any(not isinstance(v,bool) for v in data['notifications'].values())):raise HTTPException(422,'Notification preferences must contain boolean values')
 name=str(data.get('name',u.name)).strip();raw_email=str(data.get('email',u.email)).strip().lower()
 email=u.email if raw_email==u.email.lower() else safe_email(raw_email)
 if email!=u.email and s.scalar(select(User).where(User.email==email,User.id!=u.id)):raise HTTPException(409,'Email is already registered')
 if not 2<=len(name)<=120:raise HTTPException(422,'Name must contain 2–120 characters')
 u.name=name;u.email=email
 prefs=meta(s,u.tenant_id,'profile',u.id)
 for k in ('phone','appearance','notifications'):
  if k in data:prefs[k]=data[k]
 put(s,u.tenant_id,'profile',u.id,prefs);commit(s);return profile_out(s,u)
class ChangePassword(BaseModel):
 current_password:str|None=None
 new_password:str=Field(min_length=8,max_length=128)
@router.post('/password')
def password(data:ChangePassword,u:User=Depends(current),s:Session=Depends(db)):
 u=s.scalar(select(User).where(User.id==u.id).with_for_update().execution_options(populate_existing=True))
 prior=meta(s,u.tenant_id,'onboarding',u.id)
 was_first_login=bool(prior.get('must_change',False))
 if was_first_login and u.role=='resident' and prior.get('expires',0)<=now().timestamp():raise HTTPException(403,'Temporary access expired. Request new access from your PG owner.')
 if not (was_first_login and u.role=='resident' and data.current_password is None) and (not data.current_password or not passwords.verify(data.current_password,u.password_hash)):raise HTTPException(400,'Current password is incorrect')
 u.password_hash=passwords.hash(require_strong(data.new_password))
 prior=meta(s,u.tenant_id,'onboarding',u.id)
 put(s,u.tenant_id,'onboarding',u.id,{**prior,'must_change':False,
      'documents_required':prior.get('documents_required',False) or (was_first_login and u.role=='resident')})
 put(s,u.tenant_id,'security',u.id,{'changed_at':now().timestamp()});audit(s,u,'password_change',{});commit(s);return {'ok':True,'reauthenticate':True}
@router.post('/session/renew')
def renew_session(authorization:str=Header(...),u:User=Depends(current),s:Session=Depends(db)):
 from main import SECRET
 import jwt
 from datetime import timedelta
 payload=jwt.decode(authorization[7:],SECRET,algorithms=['HS256'])
 if not payload.get('jti'):raise HTTPException(401,'Sign in again to renew your session.')
 payload['exp']=now()+timedelta(hours=24)
 return {'token':jwt.encode(payload,SECRET,algorithm='HS256'),'expires_in':86400}

@router.post('/logout')
def logout(authorization:str=Header(...),u:User=Depends(current),s:Session=Depends(db)):
 from main import SECRET
 import jwt
 payload=jwt.decode(authorization[7:],SECRET,algorithms=['HS256'])
 if payload.get('jti'):put(s,u.tenant_id,'revoked_session',payload['jti'],{'at':iso(now())})
 put(s,u.tenant_id,'revoked',hashlib.sha256(authorization.encode()).hexdigest(),{'at':iso(now())});commit(s);return {'ok':True}
class Registration(BaseModel):
 name:str=Field(min_length=2,max_length=120)
 email:str
 phone:str=Field(min_length=7,max_length=20)
 password:str=Field(min_length=8,max_length=128)
 role:str=Field(default='owner',pattern='^owner$')
 property_name:str=''
 joining_code:str=''
@router.post('/register',status_code=201)
def register(data:Registration,s:Session=Depends(db)):
 # Explicit migration-only escape hatch for older clients; new registrations require verified mobile.
 from phone_auth import strict_phone_login
 if strict_phone_login() or os.getenv('ALLOW_LEGACY_EMAIL_REGISTRATION','false').lower()!='true':raise HTTPException(410,'Update Stay Sync and register using a verified mobile number.')
 email=safe_email(data.email)
 if s.scalar(select(User).where(User.email==email)):raise HTTPException(409,'Email is already registered')
 if data.role!='owner':raise HTTPException(403,'Residents must be invited by their PG owner.')
 if len(data.property_name.strip())<2:raise HTTPException(422,'Enter the property name')
 t=Tenant(name=data.property_name.strip(),primary_color='#3B1E3F');s.add(t);s.flush()
 u=User(tenant_id=t.id,name=data.name.strip(),email=email,password_hash=passwords.hash(require_strong(data.password)),role='owner',room='');s.add(u);s.flush()
 put(s,t.id,'profile',u.id,{'phone':data.phone});commit(s)
 return {'id':u.id,'message':'Owner account created. Sign in to continue.'}

class OwnerResidentInvite(BaseModel):
 name:str=Field(min_length=2,max_length=120)
 email:str|None=None
 phone:str=Field(default='',max_length=20)
 room:str=Field(default='',max_length=30)
 property_id:int=0
 bed:int=Field(default=0,ge=0)
 monthly_rent:Decimal=Field(default=Decimal('0'),ge=0,le=10000000,max_digits=12,decimal_places=2)
 deposit_amount:Decimal=Field(default=Decimal('0'),ge=0,le=10000000,max_digits=12,decimal_places=2)
 # None preserves the existing billing behavior for older clients and bulk imports.
 initial_collection:bool|None=None
 rent_due_day:int|None=Field(default=None,ge=1,le=31)
 rent_start_date:str|None=Field(default=None,max_length=10)
 auto_monthly_rent:bool|None=None
 single_rent_date:bool=False

def rent_configuration(data, previous=None):
 from datetime import date
 previous = previous or {}
 start = data.rent_start_date
 if start is None:
  start = previous.get('rent_start_date')
 enabled = data.auto_monthly_rent
 if enabled is None:
  enabled = previous.get('auto_monthly_rent',False)
 if start:
  try:
   parsed = date.fromisoformat(start)
   if parsed.isoformat() != start:
    raise ValueError()
  except (ValueError,TypeError):
   raise HTTPException(422,'Enter a valid rent start date (YYYY-MM-DD).')
 else:
  start = None
 single=getattr(data,'single_rent_date',False)
 if enabled and not start:
  if not single:raise HTTPException(422,'Rent start date is required for automatic billing.')
  from rent_reminders import billing_today
  start=billing_today().isoformat()
 if enabled and data.monthly_rent <= 0:
  raise HTTPException(422,'Monthly rent must be greater than zero for automatic billing.')
 from monthly_rent import billing_activation_period, next_rent_period
 activation=billing_activation_period(previous,bool(enabled))
 # For a newly enabled single-date schedule, use the next upcoming due date.
 # Do not backdate rent or override an already active legacy schedule.
 if single and enabled and not previous.get('auto_monthly_rent'):
  from main import monthly_rent_due_date
  from rent_reminders import billing_today
  today=billing_today()
  period=today.strftime('%Y-%m')
  due=date.fromisoformat(monthly_rent_due_date(period,data.rent_due_day or previous.get('rent_due_day',1)))
  activation=period if due>today else next_rent_period(period)
  start=today.isoformat()
 return {
  'rent_start_date':start,
  'auto_monthly_rent':bool(enabled),
  'auto_billing_from_period':activation,
  **({'single_rent_date':True} if (single and enabled and not previous.get('auto_monthly_rent')) or previous.get('single_rent_date') else {})
 }

def issue_temporary_access(s,u,resident):
 # Password is shown only in the response; only its Argon2 hash is persisted.
 token=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789') for _ in range(20))
 resident.password_hash=passwords.hash(token)
 prior=meta(s,u.tenant_id,'onboarding',resident.id)
 put(s,u.tenant_id,'onboarding',resident.id,{**prior,'must_change':True,'expires':(now()+timedelta(days=3)).timestamp(),'created_by':u.id})
 put(s,u.tenant_id,'security',resident.id,{'changed_at':now().timestamp()})
 return token

@router.post('/residents/invite',status_code=201)
def invite_resident(data:OwnerResidentInvite,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner')
 result=create_resident_account(s,u,data)
 commit(s)
 return result

def create_resident_account(s,u,data):
 # Shared by individual creation and atomic bulk import. Caller owns commit.
 if len(data.name.strip())<2:raise HTTPException(422,'Enter the resident name.')
 # Internal non-deliverable unique identifier; never used for SMS login.
 mail=safe_email(data.email) if (data.email or "").strip() else f'resident-{uuid.uuid4().hex}@staysync.invalid'
 if not (data.email or "").strip() and not data.phone.strip():raise HTTPException(422,'Resident mobile number is required.')
 if s.scalar(select(User).where(User.email==mail)):raise HTTPException(409,'Email is already registered')
 property_exists(s,u,data.property_id,lock=True)
 allocation_check(s,u,data.room.strip(),data.bed,data.property_id)
 resident=User(tenant_id=u.tenant_id,name=data.name.strip(),email=mail,role='resident',room=data.room.strip(),password_hash='')
 s.add(resident);s.flush()
 from phone_auth import assign_login_phone, strict_phone_login, login_number
 if data.phone.strip():assigned=assign_login_phone(s,resident,data.phone)
 elif strict_phone_login():raise HTTPException(422,'Resident mobile number is required.')
 else:assigned=''
 temp=issue_temporary_access(s,u,resident)
 if not assigned:put(s,u.tenant_id,'profile',resident.id,{'phone':''})
 put(s,u.tenant_id,'resident_meta',resident.id,{'property_id':data.property_id,'bed':data.bed,'monthly_rent':str(data.monthly_rent),'rent_due_day':data.rent_due_day or 1,**rent_configuration(data)})
 from resident_deposits import create_deposit
 create_deposit(s,u,resident,data.deposit_amount)
 if data.initial_collection is not None:
  from resident_initial_collection import record_initial_collection
  record_initial_collection(s,u,resident,data)
 audit(s,u,'resident_invited',{'resident_id':resident.id})
 s.flush()
 return {'id':resident.id,'name':resident.name,'email':resident.email,'phone':login_number(s,resident),'role':'resident','tenant_id':resident.tenant_id,'property_id':int(meta(s,u.tenant_id,'resident_meta',resident.id).get('property_id',0)),'temporary_password':temp,'expires_in_hours':72,'must_change_password':True}

class ResidentAccessChange(BaseModel):
 active:bool

@router.patch('/residents/{resident_id}/access')
def change_resident_access(resident_id:int,data:ResidentAccessChange,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner')
 resident=tenant_get(s,User,resident_id,u.tenant_id)
 if resident.role!='resident':raise HTTPException(404,'Resident not found')
 from platform_api import PlatformUserAccess
 access=s.get(PlatformUserAccess,resident.id)
 if access is None:
  access=PlatformUserAccess(user_id=resident.id,is_active=int(data.active));s.add(access)
 else:access.is_active=int(data.active)
 audit(s,u,'resident_access_changed',{'resident_id':resident.id,'active':data.active})
 commit(s)
 return {'id':resident.id,'active':data.active,'message':'Resident account activated' if data.active else 'Resident account deactivated. History is preserved.'}

class ResidentLoginRepair(BaseModel):
 phone:str|None=Field(default=None,max_length=20)

@router.post('/residents/{resident_id}/reset-access')
def reissue_resident_access(resident_id:int,data:ResidentLoginRepair|None=None,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner')
 resident=s.scalar(select(User).where(User.id==resident_id,User.tenant_id==u.tenant_id,User.role=='resident'))
 if resident is None:raise HTTPException(404,'Resident not found')
 from phone_auth import login_number, repair_resident_login_phone, strict_phone_login
 from main import _platform_user_enabled
 pid=int(meta(s,u.tenant_id,'resident_meta',resident.id).get('property_id',0))
 property_exists(s,u,pid,lock=True)
 resident=s.scalar(select(User).where(User.id==resident_id,User.tenant_id==u.tenant_id,User.role=='resident').with_for_update().execution_options(populate_existing=True))
 if resident is None or int(meta(s,u.tenant_id,'resident_meta',resident.id).get('property_id',0))!=pid:raise HTTPException(409,'Resident assignment changed. Refresh and retry.')
 if not _platform_user_enabled(s,resident.id):raise HTTPException(409,'Activate this resident account before reissuing login.')
 if data and data.phone:repair_resident_login_phone(s,resident,data.phone)
 elif not login_number(s,resident) and strict_phone_login():raise HTTPException(422,'Confirm the resident login mobile number first.')
 temp=issue_temporary_access(s,u,resident)
 audit(s,u,'resident_access_reissued',{'resident_id':resident.id})
 commit(s)
 return {'id':resident.id,'name':resident.name,'email':resident.email,'phone':login_number(s,resident),'role':'resident','tenant_id':resident.tenant_id,'property_id':int(meta(s,u.tenant_id,'resident_meta',resident.id).get('property_id',0)),'temporary_password':temp,'expires_in_hours':72,'must_change_password':True}

class RecoveryRequest(BaseModel):
 email:str
class ResetRequest(BaseModel):
 email:str
 code:str=Field(min_length=6,max_length=6)
 new_password:str=Field(min_length=8,max_length=128)

def recovery_digest(code):
 from main import SECRET
 return hashlib.sha256((SECRET+code).encode()).hexdigest()

def send_recovery_email(email,code, *, subject=None, body=None, html=None):
  """Send reset code over HTTPS on Render Free; preserve SMTP fallback for other hosts."""
  from email.message import EmailMessage
  from time import monotonic
  started=monotonic()
  from api_usage import record_attributed
  sender=os.getenv('RESET_EMAIL_FROM','').strip() or os.getenv('SMTP_FROM','').strip() or os.getenv('SMTP_USER','').strip()
  key=os.getenv('RESEND_API_KEY','').strip()
  mailjet_key=os.getenv('MAILJET_API_KEY','').strip()
  mailjet_secret=os.getenv('MAILJET_SECRET_KEY','').strip()
  mailjet_sender=os.getenv('MAILJET_FROM_EMAIL','').strip()
  mailjet_ready=bool(mailjet_key and mailjet_secret and mailjet_sender)
  if not (mailjet_ready or (sender and (key or os.getenv('SMTP_HOST','').strip()))):
   raise HTTPException(503,'Email recovery is not configured. Contact your PG administrator.')
  subject=subject or 'Stay Sync Manage password reset code'
  body=body or (f'Your Stay Sync Manage password reset code is {code}. '
        'It expires in 15 minutes. If you did not request this, ignore this email.')
  if mailjet_ready:
   import base64, urllib.request, urllib.error
   auth=base64.b64encode(f'{mailjet_key}:{mailjet_secret}'.encode('utf-8')).decode('ascii')
   payload={'Messages':[{'From':{'Email':mailjet_sender,'Name':os.getenv('MAILJET_FROM_NAME','Stay Sync Manage').strip() or 'Stay Sync Manage'},
                         'To':[{'Email':email}], 'Subject':subject, 'TextPart':body, **({'HTMLPart':html} if html else {})}]}
   request=urllib.request.Request('https://api.mailjet.com/v3.1/send',
       data=json.dumps(payload).encode('utf-8'),method='POST',
       headers={'Authorization':f'Basic {auth}','Content-Type':'application/json',
                'User-Agent':'StaySyncManage/1.0'})
   try:
    with urllib.request.urlopen(request,timeout=15) as response:
     if not 200<=response.status<300:
      raise RuntimeError('Mailjet rejected email request')
     result=json.loads(response.read().decode('utf-8'))
    messages=result.get('Messages',[])
    if not messages or any(m.get('Status')!='success' for m in messages):
     raise RuntimeError('Mailjet did not accept email message')
    record_attributed('mailjet', 'accepted', latency_ms=(monotonic()-started)*1000)
    return
   except Exception as exc:
    record_attributed('mailjet', 'failed', latency_ms=(monotonic()-started)*1000)
    # Never return provider credentials or password reset codes to the caller.
    import logging
    logging.getLogger(__name__).warning('Mailjet recovery delivery failed (%s)',
        getattr(getattr(exc,'code',None),'value',None) or getattr(exc,'code',type(exc).__name__))
    raise HTTPException(503,'Recovery email could not be delivered. Try again later.') from exc
  if key:
   import urllib.request, urllib.error
   payload=json.dumps({'from':sender,'to':[email],'subject':subject,'text':body, **({'html':html} if html else {})}).encode('utf-8')
   request=urllib.request.Request('https://api.resend.com/emails',data=payload,method='POST',headers={
    'Authorization':f'Bearer {key}','Content-Type':'application/json','User-Agent':'StaySyncManage/1.0'})
   try:
    with urllib.request.urlopen(request,timeout=15) as response:
     if not 200<=response.status<300:raise RuntimeError('Email provider rejected the request')
    record_attributed('resend', 'accepted', latency_ms=(monotonic()-started)*1000)
    return
   except Exception as exc:
    record_attributed('resend', 'failed', latency_ms=(monotonic()-started)*1000)
    raise HTTPException(503,'Recovery email could not be delivered. Try again later.') from exc
  import smtplib,ssl
  smtp_host=os.getenv('SMTP_HOST','').strip().lower()
  smtp_provider='aws_ses' if smtp_host.startswith('email-smtp.') and smtp_host.endswith(('.amazonaws.com','.amazonaws.com.cn')) else 'smtp'
  message=EmailMessage();message['From']=sender;message['To']=email;message['Subject']=subject
  message.set_content(body)
  if html: message.add_alternative(html, subtype="html")
  try:
   port=int(os.getenv('SMTP_PORT','587'))
   with smtplib.SMTP(os.environ['SMTP_HOST'],port,timeout=15) as smtp:
    smtp.starttls(context=ssl.create_default_context())
    if os.getenv('SMTP_USER'):smtp.login(os.environ['SMTP_USER'],os.getenv('SMTP_PASSWORD',''))
    refused = smtp.send_message(message)
    if refused:
     raise RuntimeError('SMTP refused recipient')
   record_attributed(smtp_provider, 'accepted', latency_ms=(monotonic()-started)*1000)
  except Exception as exc:
   record_attributed(smtp_provider, 'failed', latency_ms=(monotonic()-started)*1000)
   raise HTTPException(503,'Recovery email could not be delivered. Try again later.') from exc

@router.post('/forgot-password')
def forgot(data:RecoveryRequest,s:Session=Depends(db)):
 from phone_auth import strict_phone_login
 if strict_phone_login():raise HTTPException(410,'Use mobile password recovery or contact support.')
 if not ((os.getenv('MAILJET_API_KEY') and os.getenv('MAILJET_SECRET_KEY') and os.getenv('MAILJET_FROM_EMAIL')) or ((os.getenv('RESEND_API_KEY') or os.getenv('SMTP_HOST')) and (os.getenv('RESET_EMAIL_FROM') or os.getenv('SMTP_FROM') or os.getenv('SMTP_USER')))):raise HTTPException(503,'Email recovery is not configured. Contact your PG administrator.')
 email=data.email.strip().lower();u=s.scalar(select(User).where(User.email==email))
 from phone_auth import VerifiedPhone
 if u and (record:=s.get(VerifiedPhone,u.id)) and record.verified_at>0:u=None # Verified accounts recover only via mobile OTP.
 if u:
  old=meta(s,u.tenant_id,'recovery',u.id)
  if now().timestamp()-old.get('requested_at',0)<60:raise HTTPException(429,'Wait a minute before requesting another code.')
  code=str(secrets.randbelow(1000000)).zfill(6)
  put(s,u.tenant_id,'recovery',u.id,{'digest':recovery_digest(code),'expires':(now()+timedelta(minutes=15)).timestamp(),'requested_at':now().timestamp(),'attempts':0})
  from api_usage import attribution
  with attribution('password_reset', u.id):
   send_recovery_email(u.email,code)
  commit(s)
 return {'ok':True,'message':'If the account exists, a reset code has been emailed.'}

@router.post('/reset-password')
def reset_password(data:ResetRequest,s:Session=Depends(db)):
 from phone_auth import strict_phone_login
 if strict_phone_login():raise HTTPException(410,'Use mobile password recovery or contact support.')
 u=s.scalar(select(User).where(User.email==data.email.strip().lower()))
 from phone_auth import VerifiedPhone
 if u and (record:=s.get(VerifiedPhone,u.id)) and record.verified_at>0:u=None
 md=meta(s,u.tenant_id,'recovery',u.id) if u else {}
 if not u or md.get('expires',0)<now().timestamp() or md.get('attempts',0)>=5:raise HTTPException(400,'The reset code is invalid or expired.')
 if not secrets.compare_digest(md.get('digest',''),recovery_digest(data.code)):
  md['attempts']=md.get('attempts',0)+1;put(s,u.tenant_id,'recovery',u.id,md);commit(s);raise HTTPException(400,'The reset code is invalid or expired.')
 u.password_hash=passwords.hash(require_strong(data.new_password));put(s,u.tenant_id,'security',u.id,{'changed_at':now().timestamp()});put(s,u.tenant_id,'recovery',u.id,{'expires':0,'attempts':5});commit(s)
 return {'ok':True}

@router.get('/joining-code')
def joining_code(property_id:int=0,u:User=Depends(current),s:Session=Depends(db)):
 owner(u);property_exists(s,u,property_id,lock=True)
 # Preserve previously issued primary-PG codes so existing invitations do not silently change.
 if property_id==0:
  legacy=s.scalar(select(Document).where(Document.tenant_id==u.tenant_id,Document.kind=='joining_code'))
  if legacy:return {'code':legacy.key,'property_id':0,'property_name':property_name(s,u,0),
                    'message':'Owner approval and invitation are still required.'}
 # Per-property codes identify a PG, but remain owner-controlled invitation references.
 # Never authenticate or admit an account based solely on this code.
 key=f'property:{property_id}'
 item=meta(s,u.tenant_id,'property_joining_code',key)
 if not item:
  item={'code':secrets.token_hex(6).upper(),'property_id':property_id}
  put(s,u.tenant_id,'property_joining_code',key,item);commit(s)
 return {'code':item['code'],'property_id':property_id,'property_name':property_name(s,u,property_id),
         'message':'Share only with approved residents. A joining code does not replace an owner invitation.'}


def property_rows(s,u):
 from identity_api import photo_revision
 from platform_api import PlatformUserAccess
 t=s.get(Tenant,u.tenant_id)
 primary={'id':0,'name':t.name,'city':'','address':'','upi':t.upi_id,'archived':False,**meta(s,u.tenant_id,'primary_property',0)}
 rows=([] if primary.get('deleted') else [primary])+[dict(d.payload,id=int(d.key)) for d in s.scalars(select(Document).where(Document.tenant_id==u.tenant_id,Document.kind=='property').order_by(Document.id)).all()]
 counts={}
 if u.role in ('owner','manager'):
  assignments={d.key:d.payload for d in s.scalars(select(Document).where(Document.tenant_id==u.tenant_id,Document.kind=='resident_meta'))}
  for rid,active in s.execute(select(User.id,PlatformUserAccess.is_active).outerjoin(PlatformUserAccess,PlatformUserAccess.user_id==User.id).where(User.tenant_id==u.tenant_id,User.role=='resident')):
   if active is None or bool(active):
    pid=int(assignments.get(str(rid),{}).get('property_id',0))
    counts[pid]=counts.get(pid,0)+1
 # Payment settings are authoritative when explicitly configured; older property
 # records remain a fallback (including QR-only configurations).
 return [dict(p,active_residents=counts.get(p['id'],0),floors=property_floors(s,u,p['id']),upi=meta(s,u.tenant_id,'property_payment',p['id']).get('upi_id',(t.upi_id if p['id']==0 else p.get('upi',''))) or '',
              photo_revision=photo_revision(s,u.tenant_id,'property',p['id'])) for p in rows]
def user_rows(s,u,role_name):
 from identity_api import photo_revision
 from platform_api import PlatformUserAccess
 from phone_auth import VerifiedPhone
 rows=s.scalars(select(User).where(User.tenant_id==u.tenant_id,User.role==role_name)).all()
 phones={b.user_id:b for b in s.scalars(select(VerifiedPhone).where(VerifiedPhone.user_id.in_([r.id for r in rows])))}
 return [dict(id=r.id,name=r.name,email=r.email,room=r.room,photo_revision=photo_revision(s,u.tenant_id,'user',r.id),**meta(s,u.tenant_id,'profile',r.id),**meta(s,u.tenant_id,'resident_meta' if role_name=='resident' else 'staff_meta',r.id),is_active=(bool(s.get(PlatformUserAccess,r.id).is_active) if s.get(PlatformUserAccess,r.id) else True),login_phone=phones[r.id].phone if r.id in phones else '',login_phone_verified=bool(r.id in phones and phones[r.id].verified_at>0)) for r in rows]
@router.get('/residents')
def resident_directory(u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner','manager')
 return user_rows(s,u,'resident')

def chat_rows(s,u,property_id=None,focus_id=None):
 from identity_api import DisplayPhoto
 photos=dict(s.execute(select(DisplayPhoto.subject_id,DisplayPhoto.revision).where(DisplayPhoto.tenant_id==u.tenant_id,DisplayPhoto.kind=='user')).all())
 messages=s.scalars(select(ChatMessage).where(ChatMessage.tenant_id==u.tenant_id).order_by(ChatMessage.id.desc())).all();members={r.id:r for r in s.scalars(select(User).where(User.tenant_id==u.tenant_id))};names={i:r.name for i,r in members.items()};out=[]
 for m in reversed(messages):
  md=meta(s,u.tenant_id,'message_meta',m.id)
  if u.id in md.get('hidden_by',[]):continue
  pid=int(md.get('property_id',0))
  if not visible_property(s,u,pid) or (property_id is not None and pid!=property_id):continue
  out.append({'property_id':pid,'id':m.id,'author_id':m.author_id,'author':names.get(m.author_id,'Former member'),'author_role':members[m.author_id].role if m.author_id in members else '', 'author_room':members[m.author_id].room if m.author_id in members and members[m.author_id].role=='resident' else '', 'author_photo_revision':photos.get(m.author_id,0) if m.author_id in members else 0,'mentions':[] if m.deleted else md.get('mentions',[]),'reply_id':md.get('reply_id'), 'body':'' if m.deleted else m.body,'deleted':bool(m.deleted),'created_at':iso(m.created_at),'edited':md.get('edited',False),'reply':md.get('reply',''),'attachments':[] if m.deleted else [{'id':a.id,'filename':a.filename,'content_type':a.content_type,'url':f'/api/community/attachments/{a.id}'} for a in s.scalars(select(ChatAttachment).where(ChatAttachment.message_id==m.id,ChatAttachment.tenant_id==u.tenant_id))]})
 from guest_features import member_guest_rows
 out.extend(member_guest_rows(s,u,property_id))
 out=sorted(out,key=lambda m:(m['created_at'],m['id']))
 if focus_id is not None:
  index=next((i for i,m in enumerate(out) if m['id']==focus_id and not m['deleted']),None)
  if index is None:raise HTTPException(404,'Community message is no longer available')
  return out[index:index+200]
 return out[-200:]

class RoomTransferInput(BaseModel):
 room_id:int
 bed:int=Field(ge=1)
 reason:str=Field(min_length=3,max_length=300)

@router.post('/residents/{resident_id}/transfer-room')
def transfer_room(resident_id:int,data:RoomTransferInput,u:User=Depends(current),s:Session=Depends(db)):
 owner(u)
 person=s.scalar(select(User).where(User.id==resident_id,User.tenant_id==u.tenant_id,User.role=='resident').with_for_update())
 if person is None:raise HTTPException(404,'Resident not found')
 room=s.scalar(select(Room).where(Room.id==data.room_id,Room.tenant_id==u.tenant_id).with_for_update())
 if room is None:raise HTTPException(404,'Target room not found')
 property_id=meta(s,u.tenant_id,'room_meta',room.id).get('property_id',0)
 allocation_check(s,u,room.name,data.bed,property_id,exclude=resident_id)
 old=meta(s,u.tenant_id,'resident_meta',resident_id)
 prior={'room':person.room,'bed':old.get('bed',0),'property_id':old.get('property_id',0)}
 target={'room':room.name,'bed':data.bed,'property_id':property_id}
 if prior==target:raise HTTPException(409,'Resident is already assigned to that bed')
 old['property_id']=property_id
 old['bed']=data.bed
 old['transfer_history']=[*old.get('transfer_history',[]),{'from':prior,'to':target,'reason':data.reason.strip(),'by':u.id,'at':iso(now())}]
 person.room=room.name
 put(s,u.tenant_id,'resident_meta',resident_id,old)
 audit(s,u,'room_transfer',{'resident_id':resident_id,'from':prior,'to':target,'reason':data.reason.strip()})
 alert(s,u,'Room assignment updated',f'Your accommodation has changed to {room.name}, bed {data.bed}.','accommodation',user_id=resident_id)
 commit(s)
 return {'ok':True,'allocation':target}

def payment_risk_out(s:Session, tenant_id:int, payment:Payment)->dict:
 """Read-only risk summary; old records are explicitly marked not analyzed."""
 md=meta(s,tenant_id,'payment_meta',payment.id)
 if 'analysis_status' not in md and 'risk_level' not in md:
  return {**md, 'risk_acknowledged':bool(md.get('risk_acknowledged',False)), 'risk_level':'not_analyzed', 'analysis_status':'legacy_not_analyzed',
          'risk_flags':[], 'review_notes':['This submission predates document analysis or has no stored analysis. Verify bank credit independently.'],
          'authenticity_verified':False}
 return {'risk_acknowledged':False,'risk_level':'unverified','analysis_status':'not_requested','risk_flags':[],
         'review_notes':[], 'authenticity_verified':False, **md}

def meal_rows(s,u):
 pid=int(meta(s,u.tenant_id,'resident_meta',u.id).get('property_id',0)) if u.role=='resident' else None
 records=[dict(d.payload,id=int(d.key)) for d in s.scalars(select(Document).where(Document.tenant_id==u.tenant_id,Document.kind=='property_meal')).all()]
 if pid is None or pid==0:
  override_days={x.get('day') for x in records if x.get('property_id')==0}
  records.extend(dict(id=m.id,day=m.day,breakfast=m.breakfast,lunch=m.lunch,dinner=m.dinner,property_id=0)
      for m in s.scalars(select(Meal).where(Meal.tenant_id==u.tenant_id)).all() if m.day not in override_days)
 return [m for m in records if pid is None or int(m.get('property_id',0))==pid]

def payment_destination(s,u,pid):
 property_exists(s,u,pid)
 if pid==0:
  t=s.get(Tenant,u.tenant_id)
  legacy={'upi_id':t.upi_id,'bank_holder':t.bank_holder,'bank_name':t.bank_name,
          'bank_account_masked':'****'+t.bank_account[-4:] if t.bank_account else '',
          'bank_account':t.bank_account,
          'ifsc':t.ifsc,'qr_file_id':meta(s,u.tenant_id,'owner_payment_qr','current').get('file_id')}
 else:
  legacy={'upi_id':meta(s,u.tenant_id,'property',pid).get('upi','')}
 settings=meta(s,u.tenant_id,'property_payment',pid)
 merged={**legacy,**settings}
 if merged.get('bank_account'):
  merged['bank_account_masked']='****'+merged['bank_account'][-4:]
 merged['property_id']=pid
 merged['property_name']=property_name(s,u,pid)
 merged['configured']=bool(merged.get('upi_id') or merged.get('qr_file_id') or merged.get('bank_account_masked'))
 from direct_upi import account_preview
 try:
  cfg={'upi_id':str(merged.get('upi_id') or ''),'payee':str(merged.get('bank_holder') or merged.get('property_name') or ''),'enabled':True}
  if cfg['upi_id']:merged['account_qr']=account_preview(cfg).get('account_qr')
 except HTTPException:pass  # Old malformed IDs must not break the workspace.
 return merged

class PropertyPaymentInput(BaseModel):
 property_id:int=Field(ge=0)
 upi_id:str=Field(default='',max_length=100)
 bank_holder:str=Field(default='',max_length=120)
 bank_name:str=Field(default='',max_length=120)
 bank_account:str=Field(default='',max_length=40)
 ifsc:str=Field(default='',max_length=20)

@router.get('/property-payment')
def get_property_payment(property_id:int=0,u:User=Depends(current),s:Session=Depends(db)):
 pid=property_id if u.role in ('owner','manager') else int(meta(s,u.tenant_id,'resident_meta',u.id).get('property_id',0))
 if u.role not in ('owner','manager','resident'):raise HTTPException(403,'Not permitted')
 if u.role=='resident' and property_id!=pid:raise HTTPException(403,'Not your PG payment account')
 return payment_destination(s,u,pid)

class RentCheckoutInput(BaseModel):
 amount_paise:int=Field(gt=0,le=100000000000)

@router.post('/invoices/{invoice_id}/upi-checkout')
def resident_upi_checkout(invoice_id:int,data:RentCheckoutInput,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'resident')
 invoice=s.get(Invoice,invoice_id)
 if not invoice or invoice.tenant_id!=u.tenant_id or invoice.resident_id!=u.id:raise HTTPException(404,'Invoice not found')
 balance=int((invoice.amount-invoice.paid)*100)
 if data.amount_paise>balance:raise HTTPException(409,'Amount exceeds the outstanding balance. Refresh your invoice.')
 if s.scalar(select(Payment.id).where(Payment.tenant_id==u.tenant_id,Payment.invoice_id==invoice.id,Payment.status=='pending').limit(1)):raise HTTPException(409,'Payment awaiting review. Do not pay again.')
 pid=int(meta(s,u.tenant_id,'resident_meta',u.id).get('property_id',0))
 dest=payment_destination(s,u,pid)
 from direct_upi import checkout
 config={'upi_id':dest.get('upi_id') or '', 'payee':dest.get('bank_holder') or dest.get('property_name') or 'PG owner','enabled':True}
 if not config['upi_id']:raise HTTPException(409,'Ask your PG owner to configure a UPI ID.')
 return checkout(config,'SSR'+secrets.token_hex(10).upper(),data.amount_paise,'Stay Sync rent')

@router.put('/property-payment')
def update_property_payment(data:PropertyPaymentInput,u:User=Depends(current),s:Session=Depends(db)):
 owner(u);property_exists(s,u,data.property_id,lock=True)
 existing=payment_destination(s,u,data.property_id)
 changed={k:getattr(data,k).strip() for k in ('upi_id','bank_holder','bank_name','ifsc')}
 # A blank account number means retain the existing one; never return full account digits.
 account=data.bank_account.strip()
 if account:
  if not account.isdigit() or len(account)>40:raise HTTPException(422,'Invalid bank account number')
  changed['bank_account_masked']='****'+account[-4:]
  # Existing application persists sensitive bank data on the primary Tenant;
  # retain that established storage model for primary, but never expose full digits in JSON.
  if data.property_id==0:s.get(Tenant,u.tenant_id).bank_account=account
  else:changed['bank_account']=account
 changed['qr_file_id']=existing.get('qr_file_id')
 if data.property_id==0:
  legacy_tenant=s.get(Tenant,u.tenant_id)
  for field in ('upi_id','bank_holder','bank_name','ifsc'):
   setattr(legacy_tenant,field,changed[field])
 put(s,u.tenant_id,'property_payment',data.property_id,{**meta(s,u.tenant_id,'property_payment',data.property_id),**changed})
 # Keep the legacy property field consistent with the payment destination.
 kind='primary_property' if data.property_id==0 else 'property'
 put(s,u.tenant_id,kind,data.property_id,{**meta(s,u.tenant_id,kind,data.property_id),'upi':changed['upi_id']})
 audit(s,u,'property_payment_updated',{'property_id':data.property_id})
 commit(s)
 return payment_destination(s,u,data.property_id)

def complaint_location(s, u):
 """Server-owned location snapshot; never trust client-provided identity."""
 md=meta(s,u.tenant_id,'resident_meta',u.id)
 pid=int(md.get('property_id',0) or 0)
 return {'property_id':pid,'reported_room':u.room or '', 'reported_bed':md.get('bed') or None}

def complaint_out(s, viewer, ticket):
 # Only serialize a scoped ticket, and never resolve a reporter across tenants.
 if viewer.role not in ('owner','manager','resident','staff') or ticket.tenant_id!=viewer.tenant_id or (viewer.role=='resident' and ticket.resident_id!=viewer.id) or (viewer.role=='staff' and ticket.assigned_to!=viewer.id):
  raise HTTPException(404,'Complaint not found')
 md=meta(s,viewer.tenant_id,'ticket_meta',ticket.id)
 reporter=s.get(User,ticket.resident_id)
 valid=reporter is not None and reporter.tenant_id==viewer.tenant_id and reporter.role=='resident'
 current_location=complaint_location(s,reporter) if valid else {}
 pid=int(md.get('property_id',current_location.get('property_id',0)) or 0)
 # Historical complaints keep the location captured at submission; legacy
 # tickets use the current room only when it belongs to the same PG.
 same_property=current_location.get('property_id')==pid
 room=md.get('reported_room',current_location.get('reported_room','') if same_property else '') if valid else ''
 bed=md.get('reported_bed',current_location.get('reported_bed') if same_property else None) if valid else None
 prop=meta(s,viewer.tenant_id,'primary_property' if pid==0 else 'property',pid)
 tenant=s.get(Tenant,viewer.tenant_id)
 property_label=prop.get('name') or (tenant.name if pid==0 and tenant else 'PG unavailable')
 history=md.get('history',[])
 return {**{k:v for k,v in md.items() if k not in ('reported_room','reported_bed')},'id':ticket.id,'resident_id':ticket.resident_id,'category':ticket.category,
         'description':ticket.description,'status':ticket.status,'assigned_to':ticket.assigned_to,
         'property_id':pid,'resident_name':reporter.name if valid else 'Former or unavailable resident',
         'resident_room':room,'resident_bed':bed,'resident_property_name':property_label,
         'created_at':next((x.get('at') for x in history if x.get('status')=='submitted'),None)}


@router.get('/state')
def state(u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner','manager','resident','staff');is_owner=u.role in ('owner','manager')
 if meta(s,u.tenant_id,'onboarding',u.id).get('must_change'):
  return {'profile':profile_out(s,u),'identity_onboarding':None}
 if u.role=='resident':
  from identity_api import identity_progress
  progress=identity_progress(s,u)
  if progress['needs_submission']:return {'profile':profile_out(s,u),'identity_onboarding':progress}
 inv=s.scalars(select(Invoice).where(Invoice.tenant_id==u.tenant_id,*([] if is_owner else [Invoice.resident_id==u.id]))).all() if u.role!='staff' else []
 pay=s.scalars(select(Payment).where(Payment.tenant_id==u.tenant_id,*([] if is_owner else [Payment.resident_id==u.id]))).all() if u.role!='staff' else []
 tickets=s.scalars(select(Ticket).where(Ticket.tenant_id==u.tenant_id,*([Ticket.resident_id==u.id] if u.role=='resident' else [Ticket.assigned_to==u.id] if u.role=='staff' else []))).all()
 notices=s.scalars(select(Notice).where(Notice.tenant_id==u.tenant_id).order_by(Notice.id.desc())).all()
 facilities=s.scalars(select(Facility).where(Facility.tenant_id==u.tenant_id).order_by(Facility.id.desc())).all()
 notice_read=meta(s,u.tenant_id,'notice_read',u.id).get('ids',[])

 financial_names = {
  person.id: person.name
  for person in s.scalars(select(User).where(
   User.tenant_id == u.tenant_id,
   User.role.in_(('resident', 'former_resident'))
  ))
 } if is_owner else {u.id: u.name}
 t=s.get(Tenant,u.tenant_id)
 resident_property=meta(s,u.tenant_id,'resident_meta',u.id).get('property_id',0)
 accommodation_property=next((p['name'] for p in property_rows(s,u) if p['id']==resident_property),t.name)
 from identity_api import identity_progress
 identity_onboarding=identity_progress(s,u) if u.role=='resident' else None
 deposit_summary={}
 if u.role=='resident':
  from resident_deposits import ledger
  deposit_summary={k:v for k,v in ledger(s,u.tenant_id,u.id).items() if k in ('required_paise','collected_paise','outstanding_paise','held_paise','refunded_paise','status')}
 return {'files':[{'id':f.id,'filename':f.filename,'mime':f.mime} for f in s.scalars(select(PrivateFile).where(PrivateFile.tenant_id==u.tenant_id)) if f.author_id==u.id or is_owner or u.role=='staff' and any(meta(s,u.tenant_id,'ticket_meta',t.id).get('file_id')==f.id for t in tickets)],'profile':profile_out(s,u),'properties':property_rows(s,u) if is_owner else [],'rooms':[dict(id=r.id,name=r.name,beds=r.beds,**meta(s,u.tenant_id,'room_meta',r.id)) for r in s.scalars(select(Room).where(Room.tenant_id==u.tenant_id))] if is_owner else [],'residents':user_rows(s,u,'resident') if is_owner else [],'staff':user_rows(s,u,'staff') if is_owner else [],'invoices':[dict(invoice_out(i),resident_name=financial_names.get(i.resident_id,'Former resident')) for i in inv],'payments':[dict(id=p.id,invoice_id=p.invoice_id,resident_id=p.resident_id,resident_name=financial_names.get(p.resident_id,'Former resident'),amount=str(p.amount),reference=p.reference,status=p.status,created_at=iso(p.created_at),**payment_risk_out(s,u.tenant_id,p)) for p in pay],'complaints':[complaint_out(s,u,t) for t in tickets],'notices':[dict(id=n.id,title=n.title,body=n.body,category=n.category,status=n.status,read=n.id in notice_read,created_at=iso(n.created_at),**meta(s,u.tenant_id,'notice_meta',n.id)) for n in notices if visible_property(s,u,meta(s,u.tenant_id,'notice_meta',n.id).get('property_id',0))],'facilities':[dict(id=f.id,title=f.title,details=f.details,category=f.category,status=f.status,**meta(s,u.tenant_id,'facility_meta',f.id)) for f in facilities if visible_property(s,u,meta(s,u.tenant_id,'facility_meta',f.id).get('property_id',0))],'expenses':[dict(id=e.id,period=e.period,description=e.description,category=e.category,amount=str(e.amount),**meta(s,u.tenant_id,'expense_meta',e.id)) for e in s.scalars(select(Expense).where(Expense.tenant_id==u.tenant_id))] if is_owner else [],'bookings':[dict(d.payload,id=int(d.key)) for d in s.scalars(select(Document).where(Document.tenant_id==u.tenant_id,Document.kind=='booking'))] if is_owner else [],'meals':meal_rows(s,u),'messages':chat_rows(s,u) if u.role!='staff' else [],'members':[],'identity_onboarding':identity_onboarding,'notifications':notification_rows(s,u),'payment_methods':payment_destination(s,u,resident_property) if u.role=='resident' else next((payment_destination(s,u,int(p['id'])) for p in property_rows(s,u) if not p.get('archived')), {}),'property_payment_methods':[payment_destination(s,u,int(p['id'])) for p in property_rows(s,u) if p.get('archived')!=True] if is_owner else [],'accommodation':{'property':accommodation_property,'room':u.room,**meta(s,u.tenant_id,'resident_meta',u.id),'security_deposit':deposit_summary}}

class PropertyInput(BaseModel):
 name:str=Field(min_length=2,max_length=120)
 city:str=Field(default='',max_length=100)
 address:str=Field(default='',max_length=500)
 upi:str=Field(default='',max_length=100)
 archived:bool=False
 floor_count:Optional[int]=Field(default=None,ge=0,le=100)
class RoomInput(BaseModel):
 name:str=Field(min_length=1,max_length=50)
 floor:str='Ground'
 beds:int=Field(ge=1,le=100)
 property_id:int=0
class PersonInput(BaseModel):
 name:str=Field(min_length=2,max_length=120)
 email:str=""
 phone:str=''
 password:str=Field(default='',max_length=128)
 room:str=''
 property_id:int=0
 bed:int=Field(default=0,ge=0)
 job:str='Maintenance'
 monthly_rent:Decimal=Field(default=Decimal('0'),ge=0,le=10000000,max_digits=12,decimal_places=2)
 rent_due_day:int|None=Field(default=None,ge=1,le=31)
 rent_start_date:str|None=Field(default=None,max_length=10)
 auto_monthly_rent:bool|None=None
 single_rent_date:bool=False
class ExpenseInput(BaseModel):
 period:str=Field(pattern=r'^\d{4}-(0[1-9]|1[0-2])$')
 description:str=Field(min_length=2,max_length=300)
 category:str=Field(min_length=2,max_length=40)
 amount:Decimal=Field(gt=0,max_digits=12,decimal_places=2)
 property_id:int=0
class BookingInput(BaseModel):
 name:str=Field(min_length=2,max_length=120)
 phone:str=Field(min_length=7,max_length=20)
 room:str=''
 status:str=Field(default='Enquiry',pattern='^(Enquiry|Contacted|Closed|Cancelled)$')
 property_id:int=0
class FacilityInput(BaseModel):
 property_id:int=Field(default=0,ge=0)
 title:str=Field(min_length=3,max_length=160)
 details:str=Field(min_length=3,max_length=2500)
 category:str=Field(pattern='^(water|power|wifi|maintenance|other)$')
 status:str=Field(pattern='^(scheduled|outage|maintenance|restored|normal)$')
class NoticeInput(BaseModel):
 property_id:int=Field(default=0,ge=0)
 title:str=Field(min_length=3,max_length=160)
 body:str=Field(min_length=3,max_length=4000)
 category:str='general'
 status:str=Field(default='active',pattern='^(active|archived)$')
 important:bool=False
class MealInput(BaseModel):
 day:str=Field(pattern='^(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)$')
 breakfast:str=Field(min_length=1,max_length=250)
 lunch:str=Field(min_length=1,max_length=250)
 dinner:str=Field(min_length=1,max_length=250)
 property_id:int=Field(default=0,ge=0)
class ComplaintInput(BaseModel):
 category:str=Field(min_length=2,max_length=50)
 description:str=Field(min_length=5,max_length=2000)
 priority:str=Field(default='Medium',pattern='^(Low|Medium|High|Urgent)$')
 file_id:Optional[int]=None
class ComplaintUpdate(BaseModel):
 status:str=Field(pattern='^(submitted|assigned|in_progress|resolved|reopened)$')
 assigned_to:Optional[int]=None
 note:str=Field(min_length=2,max_length=1000)

def allocation_check(s,u,room_name,bed,property_id,exclude=None):
 if not room_name:
  if bed:raise HTTPException(422,'Choose a room before assigning a bed')
  return
 from short_stay import guard_monthly
 guard_monthly(s,u.tenant_id,room_name,property_id,exclude=exclude)
 rooms=s.scalars(select(Room).where(Room.tenant_id==u.tenant_id,Room.name==room_name).with_for_update()).all()
 r=next((r for r in rooms if meta(s,u.tenant_id,'room_meta',r.id).get('property_id',0)==property_id),None)
 if not r:raise HTTPException(422,'Choose a room in the selected property')
 users=s.scalars(select(User).where(User.tenant_id==u.tenant_id,User.role=='resident',User.room==room_name)).all()
 occupants=[p for p in users if p.id!=exclude and meta(s,u.tenant_id,'resident_meta',p.id).get('property_id',0)==property_id]
 if len(occupants)>=r.beds:raise HTTPException(409,'Room is full')
 if bed<0 or bed>r.beds:raise HTTPException(422,'Choose a valid bed number')
 if bed and any(meta(s,u.tenant_id,'resident_meta',p.id).get('bed')==bed for p in occupants):raise HTTPException(409,'Bed is already occupied')

def allowed_property_floors(count):
 return ['Ground']+[f'Floor {i}' for i in range(1,count+1)]

def property_floor_count(s,u,pid):
 return meta(s,u.tenant_id,'primary_property' if pid==0 else 'property',pid).get('floor_count')

def property_floors(s,u,pid):
 data=meta(s,u.tenant_id,'primary_property' if pid==0 else 'property',pid)
 count=data.get('floor_count')
 if count is None:return []
 removed=set(data.get('deleted_floors',[]))
 return [f for f in allowed_property_floors(count) if f not in removed]

def validate_property_floors(s,u,pid,count):
 if count is None:return
 for r in s.scalars(select(Room).where(Room.tenant_id==u.tenant_id)):
  md=meta(s,u.tenant_id,'room_meta',r.id)
  if md.get('property_id',0)!=pid:continue
  floor=str(md.get('floor','Ground')).strip()
  match=re.fullmatch(r'(?:Floor\s+)?(\d+)',floor,re.I)
  if match and int(match.group(1))>count:raise HTTPException(409,'Existing rooms are on higher floors. Move them before reducing the floor count.')

@router.put('/property-onboarding')
def complete_property_onboarding(data:PropertyInput,u:User=Depends(current),s:Session=Depends(db)):
 from phone_auth import VerifiedPhone
 role(u,'owner')
 verified=s.get(VerifiedPhone,u.id)
 if not verified or verified.verified_at<=0:raise HTTPException(403,'Verified owner mobile number required')
 if len(data.name.strip())<2 or len(data.city.strip())<2 or len(data.address.strip())<5 or data.floor_count is None:raise HTTPException(422,'Enter the property name, city, complete address and floor count.')
 property_exists(s,u,0,lock=True)
 previous=meta(s,u.tenant_id,'primary_property',0)
 t=s.get(Tenant,u.tenant_id)
 # This endpoint only completes an incomplete primary profile; never overrides receiving account details.
 if previous.get('floor_count') is not None and len(str(previous.get('city','')).strip())>=2 and len(str(previous.get('address','')).strip())>=5:
  raise HTTPException(409,'Property setup is already complete. Edit it from Properties.')
 return save_entity('property',0,{'name':data.name.strip(),'city':data.city.strip(),'address':data.address.strip(),'floor_count':data.floor_count,'upi':previous.get('upi',t.upi_id or ''),'archived':False},u,s,creating=False)

SCHEMAS={'property':PropertyInput,'room':RoomInput,'resident':PersonInput,'staff':PersonInput,'expense':ExpenseInput,'booking':BookingInput,'facility':FacilityInput,'notice':NoticeInput,'meal':MealInput,'complaint':ComplaintInput}
@router.post('/entities/{kind}',status_code=201)
def create_entity(kind:str,data:dict,u:User=Depends(current),s:Session=Depends(db)):
 return save_entity(kind,0,data,u,s,creating=True)
@router.put('/entities/{kind}/{identifier}')
def update_entity(kind:str,identifier:int,data:dict,u:User=Depends(current),s:Session=Depends(db)):
 return save_entity(kind,identifier,data,u,s,creating=False)
def _lock_property_for_delete(s,u,pid):
 role(u,'owner')
 if pid==0:
  s.scalar(select(Tenant).where(Tenant.id==u.tenant_id).with_for_update())
  if meta(s,u.tenant_id,'primary_property',0).get('deleted'):raise HTTPException(404,'Property not found')
  return None
 prop=s.scalar(select(Document).where(Document.tenant_id==u.tenant_id,Document.kind=='property',Document.key==str(pid)).with_for_update())
 if not prop:raise HTTPException(404,'Property not found')
 return prop

def _clear_room(s,u,room,pid):
 from short_stay import Booking as StayBooking, Inventory, RoomSharing, Night, MealUpgrade, ACTIVE, event, lock_room
 room=lock_room(s,room.id)
 for person in s.scalars(select(User).where(User.tenant_id==u.tenant_id,User.role=='resident',User.room==room.name).with_for_update()):
  md=meta(s,u.tenant_id,'resident_meta',person.id)
  if int(md.get('property_id',0))==pid:
   person.room=''
   put(s,u.tenant_id,'resident_meta',person.id,{**md,'bed':0})
 for booking in s.scalars(select(StayBooking).where(StayBooking.tenant_id==u.tenant_id,StayBooking.room_id==room.id).with_for_update()):
  if booking.status in (*ACTIVE,'requested'):
   booking.status='cancelled';booking.invitation_hash='';booking.session_hash=''
   booking.invitation_until=0;booking.session_until=0;booking.extension=''
   upgrade=s.get(MealUpgrade,booking.id)
   if upgrade and upgrade.status=='pending':upgrade.status='rejected'
   event(s,booking,f'owner:{u.id}','cancel','Room permanently deleted; any refund requires external verification.')
  # Keep financial/booking history. Never send or mark a refund automatically.
  booking.room_id=-room.id
 for n in s.scalars(select(Night).where(Night.room_id==room.id)):s.delete(n)
 for model in (RoomSharing,Inventory):
  obj=s.get(model,room.id)
  if obj:s.delete(obj)
 md=doc(s,u.tenant_id,'room_meta',room.id)
 if md:s.delete(md)
 s.delete(room)

@router.delete('/entities/room/{identifier}')
def delete_room(identifier:int,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner')
 room=tenant_get(s,Room,identifier,u.tenant_id)
 pid=int(meta(s,u.tenant_id,'room_meta',identifier).get('property_id',0))
 _lock_property_for_delete(s,u,pid)
 _clear_room(s,u,room,pid)
 audit(s,u,'room_delete',{'id':identifier,'property_id':pid})
 commit(s);return {'ok':True,'id':identifier}

@router.delete('/entities/room/{identifier}/beds/{bed}')
def delete_bed(identifier:int,bed:int,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner')
 room=tenant_get(s,Room,identifier,u.tenant_id)
 pid=int(meta(s,u.tenant_id,'room_meta',identifier).get('property_id',0))
 _lock_property_for_delete(s,u,pid)
 from short_stay import lock_room, guard_room_change
 room=lock_room(s,identifier)
 # Beds are sequential numbers, not independent records. Removing the last
 # number avoids changing the meaning of other residents' allocated beds.
 if bed!=room.beds:raise HTTPException(409,'Only the highest numbered bed can be removed. Reassign other beds first.')
 if bed<=1:raise HTTPException(409,'Delete the room to remove its final bed.')
 guard_room_change(s,identifier)
 people=[]
 for person in s.scalars(select(User).where(User.tenant_id==u.tenant_id,User.role=='resident',User.room==room.name).with_for_update()):
  md=meta(s,u.tenant_id,'resident_meta',person.id)
  if int(md.get('property_id',0))==pid:people.append((person,md))
 # Release the occupant of the removed bed, or an unspecified assignment
 # if all remaining numbered beds are occupied. Keep financial history.
 affected=[(p,md) for p,md in people if int(md.get('bed',0))>=bed]
 remaining=[(p,md) for p,md in people if int(md.get('bed',0))<bed]
 overflow=max(0,len(remaining)-(bed-1))
 if overflow:
  unnumbered=[(p,md) for p,md in remaining if not md.get('bed')]
  if len(unnumbered)<overflow:raise HTTPException(409,'Room assignment records are inconsistent. Reassign residents first.')
  affected+=unnumbered[:overflow]
 for person,md in affected:
  person.room=''
  put(s,u.tenant_id,'resident_meta',person.id,{**md,'bed':0})
 room.beds-=1
 audit(s,u,'bed_delete',{'room_id':identifier,'bed':bed,'residents_unassigned':len(affected)})
 commit(s)
 return {'ok':True,'beds':room.beds,'residents_unassigned':len(affected)}

@router.delete('/entities/property/{identifier}/floors/{floor}')
def delete_floor(identifier:int,floor:str,u:User=Depends(current),s:Session=Depends(db)):
 prop=_lock_property_for_delete(s,u,identifier)
 kind='primary_property' if identifier==0 else 'property'
 details=meta(s,u.tenant_id,kind,identifier)
 rooms=[r for r in s.scalars(select(Room).where(Room.tenant_id==u.tenant_id).order_by(Room.id)) if int(meta(s,u.tenant_id,'room_meta',r.id).get('property_id',0))==identifier and str(meta(s,u.tenant_id,'room_meta',r.id).get('floor') or 'Ground')==floor]
 if floor not in property_floors(s,u,identifier) and not rooms:raise HTTPException(404,'Floor not found')
 for room in rooms:_clear_room(s,u,room,identifier)
 details['deleted_floors']=sorted(set(details.get('deleted_floors',[]))|{floor})
 put(s,u.tenant_id,kind,identifier,details)
 audit(s,u,'floor_delete',{'property_id':identifier,'floor':floor,'rooms':len(rooms)})
 commit(s);return {'ok':True,'rooms_deleted':len(rooms)}

@router.delete('/entities/property/{identifier}')
def delete_property(identifier:int,u:User=Depends(current),s:Session=Depends(db)):
 prop=_lock_property_for_delete(s,u,identifier)
 from identity_api import display_photo
 from explore_bridge import LinkGrant
 from platform_api import PlatformUserAccess
 from push_notifications import PushJob,PushDelivery
 tid=u.tenant_id
 rooms=[r for r in s.scalars(select(Room).where(Room.tenant_id==tid).order_by(Room.id)) if int(meta(s,tid,'room_meta',r.id).get('property_id',0))==identifier]
 for room in rooms:_clear_room(s,u,room,identifier)
 # Retain user identities and financial history, but terminate deleted-property
 # access and exclude affected people from active resident billing.
 people=s.scalars(select(User).where(User.tenant_id==tid,User.role.in_(['resident','staff'])).with_for_update()).all()
 for person in people:
  kind=person.role+'_meta';md=meta(s,tid,kind,person.id)
  if int(md.get('property_id',0))!=identifier:continue
  person.room=''
  put(s,tid,kind,person.id,{**md,'property_id':-1,'bed':0,'deleted_property_id':identifier})
  access=s.get(PlatformUserAccess,person.id)
  if access:access.is_active=0
  else:s.add(PlatformUserAccess(user_id=person.id,is_active=0))
  put(s,tid,'security',person.id,{'changed_at':now().timestamp()})
 # Delete live property operations. Financial expenses and historical receipts
 # keep their original IDs; no unrelated tenant/account data is removed.
 models={'facility_meta':Facility,'notice_meta':Notice,'message_meta':ChatMessage,'alert_meta':Alert}
 for md in s.scalars(select(Document).where(Document.tenant_id==tid)).all():
  if md.kind in models and str(md.payload.get('property_id',0))==str(identifier):
   model=models[md.kind];obj=s.get(model,int(md.key)) if md.key.isdigit() else None
   if obj and obj.tenant_id==tid:
    if model is ChatMessage:
     s.execute(delete(ChatAttachment).where(ChatAttachment.tenant_id==tid,ChatAttachment.message_id==obj.id))
    if model is Alert:
     s.execute(delete(PushDelivery).where(PushDelivery.alert_id==obj.id))
     s.execute(delete(PushJob).where(PushJob.alert_id==obj.id))
    s.delete(obj)
   s.delete(md)
  elif md.kind in ('booking','meal','property_meal','meal_override','property_review','meal_poll','meal_poll_alert') and str(md.payload.get('property_id',0))==str(identifier):
   s.delete(md)
 owner_ids=select(User.id).where(User.tenant_id==tid)
 for grant in s.scalars(select(LinkGrant).where(LinkGrant.owner_id.in_(owner_ids),LinkGrant.property_id==identifier)):s.delete(grant)
 for kind,key in [('property_payment',identifier),('property_joining_code',f'property:{identifier}'),('short_stay_rates',identifier)]:
  item=doc(s,tid,kind,key)
  if item:s.delete(item)
 photo=display_photo(s,tid,'property',identifier)
 if photo:s.delete(photo)
 name=prop.payload.get('name','') if prop else s.get(Tenant,tid).name
 if prop:s.delete(prop)
 else:
  # Never delete the tenant, which owns subscriptions, identities and receipts.
  t=s.get(Tenant,tid)
  # Pre-multi-property records without metadata belong to the original PG.
  for kind,model in [('facility_meta',Facility),('notice_meta',Notice),('message_meta',ChatMessage)]:
   for item in s.scalars(select(model).where(model.tenant_id==tid)).all():
    if doc(s,tid,kind,item.id) is not None:continue
    if model is ChatMessage:s.execute(delete(ChatAttachment).where(ChatAttachment.tenant_id==tid,ChatAttachment.message_id==item.id))
    s.delete(item)
  s.execute(delete(Meal).where(Meal.tenant_id==tid))
  for field in ('upi_id','bank_holder','bank_name','bank_account','ifsc','qr_image_url'):setattr(t,field,'')
  for d in s.scalars(select(Document).where(Document.tenant_id==tid,Document.kind.in_(['joining_code','owner_payment_qr']))):s.delete(d)
  put(s,tid,'primary_property',0,{'deleted':True})
 audit(s,u,'property_delete',{'id':identifier,'name':name,'rooms':len(rooms)})
 commit(s);return {'ok':True,'id':identifier,'rooms_deleted':len(rooms)}

def save_entity(kind,identifier,data,u,s,creating):
 if kind not in SCHEMAS:raise HTTPException(404,'Unknown record type')
 if kind=='complaint':role(u,'resident')
 else:owner(u)
 if kind=='resident' and creating:raise HTTPException(422,'Use owner resident invitation to generate and share temporary access.')
 try:d=SCHEMAS[kind].model_validate(data).model_dump()
 except ValidationError as err:raise HTTPException(422,err.errors(include_url=False,include_context=False,include_input=False))
 if 'property_id' in d:property_exists(s,u,d['property_id'],lock=True)
 if kind=='property':
  if not creating and identifier==0:property_exists(s,u,0,lock=True)
  if not creating:
   persisted=meta(s,u.tenant_id,'primary_property' if identifier==0 else 'property',identifier)
   d['deleted_floors']=persisted.get('deleted_floors',[])
  if d['archived']:raise HTTPException(409,'Property archiving has been removed. Use Delete property instead.')
  if not creating and identifier!=0:
   existing=s.scalar(select(Document).where(Document.tenant_id==u.tenant_id,Document.kind=='property',Document.key==str(identifier)).with_for_update())
   if not existing:raise HTTPException(404,'Property not found')
   if existing.payload.get('archived'):raise HTTPException(409,'This inactive property can only be deleted.')
  # Preserve a configured destination when an older client omits the UPI field.
  if not creating and 'upi' not in data:
   previous=next((p for p in property_rows(s,u) if p['id']==identifier),{})
   d['upi']=previous.get('upi','')
  d['upi']=d['upi'].strip()
  if not creating and d['floor_count'] is None:d['floor_count']=property_floor_count(s,u,identifier)
  if not creating:validate_property_floors(s,u,identifier,d['floor_count'])
 if kind in ('property','booking'):
  if creating:
   identifier=secrets.randbelow(2**30)+1
  elif kind=='property' and identifier==0:
   t=s.get(Tenant,u.tenant_id);t.name=d['name'];t.upi_id=d['upi'];put(s,u.tenant_id,'primary_property',0,d)
   put(s,u.tenant_id,'property_payment',0,{**meta(s,u.tenant_id,'property_payment',0),'upi_id':d['upi']})
   audit(s,u,'property_edit',{'id':0});commit(s);return {'id':0}
  elif not doc(s,u.tenant_id,kind,identifier):raise HTTPException(404,'Record not found')
  put(s,u.tenant_id,kind,identifier,d)
  if kind=='property':
   put(s,u.tenant_id,'property_payment',identifier,{**meta(s,u.tenant_id,'property_payment',identifier),'upi_id':d['upi']})
 elif kind=='room':
  count=property_floor_count(s,u,d['property_id'])
  if creating and count is None and u.role=='owner':
   from phone_auth import VerifiedPhone
   verified=s.get(VerifiedPhone,u.id)
   if verified and verified.verified_at>0:raise HTTPException(422,'Set the property floor count before creating rooms.')
  if count is not None and d['floor'] not in property_floors(s,u,d['property_id']):
   previous=meta(s,u.tenant_id,'room_meta',identifier) if not creating else {}
   if creating or previous.get('property_id',0)!=d['property_id'] or previous.get('floor')!=d['floor']:raise HTTPException(422,'Select a floor within the configured property floor count.')
  r=Room(tenant_id=u.tenant_id,name=d['name'],beds=d['beds']) if creating else tenant_get(s,Room,identifier,u.tenant_id)
  if not creating:
   from short_stay import guard_room_change
   guard_room_change(s,r.id)
   old_property=meta(s,u.tenant_id,'room_meta',r.id).get('property_id',0)
   occupants=[p for p in user_rows(s,u,'resident') if p['room']==r.name and p.get('property_id',0)==old_property]
   if len(occupants)>d['beds'] or any(p.get('bed',0)>d['beds'] for p in occupants):raise HTTPException(409,'Move residents before reducing occupied bed capacity')
   if occupants and d['property_id']!=old_property:raise HTTPException(409,'An occupied room cannot be moved to another property')
   for p in occupants:s.get(User,p['id']).room=d['name']
  duplicate=s.scalars(select(Room).where(Room.tenant_id==u.tenant_id,Room.name==d['name'])).all()
  if any(x.id!=r.id and meta(s,u.tenant_id,'room_meta',x.id).get('property_id',0)==d['property_id'] for x in duplicate):raise HTTPException(409,'Room already exists in this property')
  r.name=d['name'];r.beds=d['beds'];s.add(r);s.flush();identifier=r.id;put(s,u.tenant_id,'room_meta',identifier,{'floor':d['floor'],'property_id':d['property_id']})
 elif kind in ('resident','staff'):
  if creating and kind=='staff' and len(d['password'])<8:raise HTTPException(422,'Initial password must be at least 8 characters')
  mail=safe_email(d['email']) if d['email'].strip() else None
  if kind=='staff' and mail is None:raise HTTPException(422,'Email is required.')
  r=User(tenant_id=u.tenant_id,name=d['name'],email=mail,role=kind,password_hash=passwords.hash(require_strong(d['password'])) if kind=='staff' else '',room=d['room']) if creating else tenant_get(s,User,identifier,u.tenant_id)
  if not creating and r.role!=kind:raise HTTPException(404,'Person not found')
  if kind=='resident':
   previous=meta(s,u.tenant_id,'resident_meta',identifier)
   allocation=(d['property_id'],d['room'],d['bed'])
   existing=(previous.get('property_id',0),r.room,previous.get('bed',0))
   if creating or allocation!=existing:
    allocation_check(s,u,d['room'],d['bed'],d['property_id'],None if creating else identifier)
  r.name=d['name'];r.email=mail or r.email;r.room=d['room'];s.add(r);s.flush();identifier=r.id
  if creating and kind=='resident':issue_temporary_access(s,u,r)
  if creating and kind=='staff':
   from phone_auth import assign_login_phone, strict_phone_login
   if d['phone'].strip():assign_login_phone(s,r,d['phone'])
   elif strict_phone_login():raise HTTPException(422,'Staff mobile number is required.')
  pm=meta(s,u.tenant_id,'profile',identifier);pm['phone']=d['phone'];put(s,u.tenant_id,'profile',identifier,pm)
  put(s,u.tenant_id,kind+'_meta',identifier,{**meta(s,u.tenant_id,kind+'_meta',identifier),**{k:d[k] for k in ('property_id','bed','job')},**({'monthly_rent':str(d['monthly_rent']),'rent_due_day':d['rent_due_day'] or meta(s,u.tenant_id,'resident_meta',identifier).get('rent_due_day',1),**rent_configuration(PersonInput.model_validate(d),meta(s,u.tenant_id,'resident_meta',identifier))} if kind=='resident' else {})})
 elif kind=='expense':
  vals={k:d[k] for k in ('period','description','category','amount')};r=Expense(tenant_id=u.tenant_id,**vals) if creating else tenant_get(s,Expense,identifier,u.tenant_id)
  for k,v in vals.items():setattr(r,k,v)
  s.add(r);s.flush();identifier=r.id;put(s,u.tenant_id,'expense_meta',identifier,{'property_id':d['property_id']})
 elif kind=='facility':
  pid=d.pop('property_id')
  r=Facility(tenant_id=u.tenant_id,**d) if creating else tenant_get(s,Facility,identifier,u.tenant_id)
  for k,v in d.items():setattr(r,k,v)
  s.add(r);s.flush();identifier=r.id;md=meta(s,u.tenant_id,'facility_meta',identifier)
  if not creating and int(md.get('property_id',0))!=pid:raise HTTPException(409,'Facility cannot be moved between PGs')
  md['property_id']=pid
  md['history']=[*md.get('history',[]),{'status':d['status'],'at':iso(now())}]
  put(s,u.tenant_id,'facility_meta',identifier,md)
  alert(s,u,'Facility update',f'{property_name(s,u,pid)}: {d["title"]}','facilities',property_id=pid,entity_id=identifier)
 elif kind=='notice':
  important=d.pop('important');pid=d.pop('property_id')
  r=Notice(tenant_id=u.tenant_id,**d) if creating else tenant_get(s,Notice,identifier,u.tenant_id)
  for k,v in d.items():setattr(r,k,v)
  s.add(r);s.flush();identifier=r.id
  old=meta(s,u.tenant_id,'notice_meta',identifier)
  if not creating and int(old.get('property_id',0))!=pid:raise HTTPException(409,'Announcement cannot be moved between PGs')
  put(s,u.tenant_id,'notice_meta',identifier,{**old,'important':important,'property_id':pid})
  alert(s,u,'Announcement',f'{property_name(s,u,pid)}: {d["title"]}','announcements',property_id=pid,entity_id=identifier)
 elif kind=='meal':
  pid=d['property_id']
  all_meals=s.scalars(select(Document).where(Document.tenant_id==u.tenant_id,Document.kind=='property_meal')).all()
  existing=next((x for x in all_meals if int(x.payload.get('property_id',0))==pid and x.payload.get('day')==d['day']),None)
  if creating:
   identifier=int(existing.key) if existing else secrets.randbelow(2**30)+1
  else:
   existing=doc(s,u.tenant_id,'property_meal',identifier)
   if not existing:
    # Legacy primary meal record may be edited without modifying other properties.
    old=s.get(Meal,identifier)
    if pid!=0 or not old or old.tenant_id!=u.tenant_id:raise HTTPException(404,'Meal not found for this PG')
   elif int(existing.payload.get('property_id',0))!=pid:
    raise HTTPException(409,'A meal cannot be moved to a different PG')
  put(s,u.tenant_id,'property_meal',identifier,d)
 elif kind=='complaint':
  safe_file(s,u,d['file_id'],'complaint');pid=int(meta(s,u.tenant_id,'resident_meta',u.id).get('property_id',0))
  r=Ticket(tenant_id=u.tenant_id,resident_id=u.id,category=d['category'],description=d['description'],status='submitted');s.add(r);s.flush();identifier=r.id
  put(s,u.tenant_id,'ticket_meta',identifier,{'priority':d['priority'],**complaint_location(s,u),'file_id':d['file_id'],'history':[{'status':'submitted','note':'Complaint submitted','at':iso(now())}]})
  alert(s,u,'New complaint',f'{property_name(s,u,pid)} · Complaint #{identifier} · {d["category"]}: {d["description"][:120]}','complaints',audience='owners',property_id=pid,entity_id=identifier)
 audit(s,u,kind+('_create' if creating else '_update'),{'id':identifier});commit(s);return {'id':identifier}
@router.patch('/complaints/{identifier}')
def change_complaint(identifier:int,data:ComplaintUpdate,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner','manager','staff');t=tenant_get(s,Ticket,identifier,u.tenant_id)
 if u.role=='staff' and (t.assigned_to!=u.id or data.assigned_to!=u.id):raise HTTPException(403,'Only your assigned tasks can be updated')
 if data.assigned_to:
  staff=tenant_get(s,User,data.assigned_to,u.tenant_id)
  if staff.role!='staff':raise HTTPException(422,'Choose a staff member')
 t.status=data.status;t.assigned_to=data.assigned_to;md=meta(s,u.tenant_id,'ticket_meta',t.id);md['history']=[*md.get('history',[]),{'status':data.status,'note':data.note,'at':iso(now())}];put(s,u.tenant_id,'ticket_meta',t.id,md);alert(s,u,'Complaint updated',f'{property_name(s,u,int(md.get("property_id",0)))} · Complaint #{t.id}: {data.note}','complaints',user_id=t.resident_id,property_id=int(md.get('property_id',0)),entity_id=t.id);audit(s,u,'complaint_update',{'id':t.id});commit(s);return {'ok':True}
class ProofInput(BaseModel):
 invoice_id:int
 amount:Decimal=Field(gt=0,max_digits=12,decimal_places=2)
 reference:Optional[str]=Field(default=None,max_length=120)
 file_id:Optional[int]=None
@router.post('/payments',status_code=201)
def payment(data:ProofInput,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'resident');i=tenant_get(s,Invoice,data.invoice_id,u.tenant_id)
 if i.resident_id!=u.id:raise HTTPException(403,'Not your invoice')
 pending_total=sum((q.amount for q in s.scalars(select(Payment).where(
  Payment.tenant_id==u.tenant_id,Payment.invoice_id==i.id,Payment.status=='pending'))),Decimal('0'))
 if data.amount>i.amount-i.paid-pending_total:raise HTTPException(409,'Amount exceeds balance after pending verification')
 reference=(data.reference or '').strip() or 'PROOF-'+uuid.uuid4().hex.upper()[:20]
 if len(reference)<6:raise HTTPException(422,'Invalid reference')
 if s.scalar(select(Payment).where(Payment.tenant_id==u.tenant_id,Payment.reference==reference,Payment.status!='rejected')):raise HTTPException(409,'Reference already submitted')
 safe_file(s,u,data.file_id,'payment')
 from risk_checks import inspect_file
 risk={'risk_level':'review_required','risk_flags':['No proof attached'], 'analysis_status':'not_requested', 'authenticity_verified':False, 'ai_generated_verified':False}
 if data.file_id:
  f=tenant_get(s,PrivateFile,data.file_id,u.tenant_id)
  raw=(STORAGE/f.key).read_bytes() if (STORAGE/f.key).is_file() else b''
  # Compare submitted payment file fingerprints within the same PG tenant.
  previous=[meta(s,u.tenant_id,'payment_meta',q.id) for q in s.scalars(
   select(Payment).where(Payment.tenant_id==u.tenant_id).order_by(Payment.id.desc()).limit(100))]
  known=[item.get('sha256') for item in previous]
  visual=[item.get('visual_hash') for item in previous]
  risk=inspect_file(raw,f.mime,filter(None,known),
       known_visual_hashes=filter(None,visual),document_kind='payment',
       expected_amount=data.amount,expected_reference=reference)
  if not raw:
   risk['risk_flags'].append('Uploaded payment proof was not accessible for analysis')
   risk['risk_level']='review_required'
 p=Payment(tenant_id=u.tenant_id,resident_id=u.id,invoice_id=i.id,amount=data.amount,reference=reference);s.add(p);s.flush()
 put(s,u.tenant_id,'payment_meta',p.id,{'file_id':data.file_id,**risk})
 alert(s,u,'Payment submitted',f'{u.name}: {data.amount}','payments',audience='owners',entity_id=p.id);commit(s);return {'id':p.id,'risk_level':risk['risk_level'],'analysis_status':risk.get('analysis_status','not_requested')}
class Review(BaseModel):
 decision:str=Field(pattern='^(approved|rejected)$')
 reason:str=''
 bank_confirmed:bool=False
 risk_acknowledged:bool=False
@router.post('/payments/{identifier}/review')
def review(identifier:int,data:Review,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner');p=s.scalar(select(Payment).where(Payment.id==identifier,Payment.tenant_id==u.tenant_id).with_for_update())
 if not p:raise HTTPException(404,'Payment not found')
 if p.status!='pending':raise HTTPException(409,'Payment already reviewed')
 i=s.scalar(select(Invoice).where(Invoice.id==p.invoice_id,Invoice.tenant_id==u.tenant_id).with_for_update())
 if data.decision=='approved':
  if payment_risk_out(s,u.tenant_id,p).get('risk_level')=='review_required' and not data.risk_acknowledged:
   raise HTTPException(422,'Risk flags must be reviewed and acknowledged before approval')
  if not data.bank_confirmed:raise HTTPException(422,'Confirm bank credit first')
  if i.paid+p.amount>i.amount:raise HTTPException(409,'Payment exceeds the remaining balance')
  i.paid+=p.amount
 elif len(data.reason.strip())<3:raise HTTPException(422,'Give a rejection reason')
 p.status=data.decision;md=meta(s,u.tenant_id,'payment_meta',p.id);md.update(reason=data.reason,reviewed_by=u.id,reviewed_at=iso(now()),risk_acknowledged=bool(data.risk_acknowledged) if data.decision=='approved' else False);put(s,u.tenant_id,'payment_meta',p.id,md);alert(s,u,'Payment '+p.status,data.reason or str(p.amount),'rent',user_id=p.resident_id,entity_id=p.invoice_id);audit(s,u,'payment_review',{'id':p.id,'decision':p.status});commit(s);return {'ok':True}
@router.get('/notifications/{identifier}/target')
def notification_target(identifier:int,u:User=Depends(current),s:Session=Depends(db)):
 # Resolve only a notification visible to the authenticated account. Never
 # accept an arbitrary destination, entity or property from a push payload.
 row=tenant_get(s,Alert,identifier,u.tenant_id)
 if not alert_access(s,u,row) or meta(s,u.tenant_id,'alert_hidden',f'{u.id}:{identifier}').get('alert_created_at')==row.created_at:
  raise HTTPException(404,'Notification no longer available')
 md=meta(s,u.tenant_id,'alert_meta',row.id)
 destination=row.destination
 if destination=='residents' and row.title in ('Resident ID proof submitted','Resident photograph submitted'):
  destination='residentProofReview'
 allowed={'residentProofReview','residents','complaints','announcements','facilities','payments','rent','accommodation','community','privateChat','mealPolls','shortStay','support','supportAccess','ownerSubscription'}
 if destination not in allowed:raise HTTPException(404,'Notification destination is no longer available')
 if destination in ('residentProofReview','residents','payments') and u.role not in ('owner','manager'):raise HTTPException(404,'Notification destination is no longer available')
 if destination in ('ownerSubscription','shortStay') and u.role!='owner':raise HTTPException(404,'Notification destination is no longer available')
 if destination=='accommodation' and u.role!='resident':raise HTTPException(404,'Notification destination is no longer available')
 if destination in ('privateChat','mealPolls') and u.role not in ('owner','resident'):raise HTTPException(404,'Notification destination is no longer available')
 result={'destination':destination,'entity_id':md.get('entity_id'),'property_id':md.get('property_id'),'title':row.title}
 # Historical festival alerts intentionally retain the legacy announcement
 # destination for old clients. Their authenticated metadata distinguishes
 # a greeting from a real PG notice, without relying on the push payload.
 event=md.get('festival_event')
 if destination=='announcements' and row.user_id==u.id and isinstance(event,str) and event:
  result.update(kind='festival_greeting',festival_event=event,body=row.body,created_at=row.created_at)
 return result

@router.post('/read/{kind}/{identifier}')
def read_item(kind:str,identifier:int,u:User=Depends(current),s:Session=Depends(db)):
 if kind not in ('notice','alert'):raise HTTPException(404,'Unknown type')
 model=Notice if kind=='notice' else Alert;row=tenant_get(s,model,identifier,u.tenant_id)
 if kind=='notice' and not visible_property(s,u,meta(s,u.tenant_id,'notice_meta',identifier).get('property_id',0)):
  raise HTTPException(404,'Announcement not found')
 if kind=='alert':
  if not alert_access(s,u,row):raise HTTPException(404,'Notification not found')
 md=meta(s,u.tenant_id,kind+'_read',u.id);md['ids']=list(set(md.get('ids',[])+[identifier]));put(s,u.tenant_id,kind+'_read',u.id,md);commit(s);return {'ok':True}
class DismissNotifications(BaseModel):
 ids:list[int]=Field(min_length=1,max_length=200)

@router.post('/notifications/dismiss')
def dismiss_notifications(data:DismissNotifications,u:User=Depends(current),s:Session=Depends(db)):
 # Serialize per-account dismissals; do not modify alerts shared by other users.
 s.scalar(select(User).where(User.id==u.id).with_for_update())
 for identifier in set(data.ids):
  row=tenant_get(s,Alert,identifier,u.tenant_id)
  if not alert_access(s,u,row):raise HTTPException(404,'Notification not found')
  put(s,u.tenant_id,'alert_hidden',f'{u.id}:{identifier}',{'hidden_at':iso(now()),'alert_created_at':row.created_at})
 commit(s)
 return {'ok':True}

class ChatInput(BaseModel):
 property_id:int=Field(default=0,ge=0)
 body:str=Field(min_length=1,max_length=2000)
 reply:str=Field(default='',max_length=300)
 mentions:list[int]=Field(default_factory=list,max_length=50)
 reply_id:int|None=None
@router.get('/community-members')
def community_members(property_id:int,u:User=Depends(current),s:Session=Depends(db)):
 """Return only members assigned to a PG; no cross-property membership leakage."""
 role(u,'owner','manager','resident','staff')
 chat_access(s,u,property_id)
 from platform_api import PlatformUserAccess
 from identity_api import photo_revision
 result=[]
 for member in s.scalars(select(User).where(User.tenant_id==u.tenant_id)):
  access=s.get(PlatformUserAccess,member.id)
  if access is not None and not access.is_active:continue
  if member.role in ('owner','manager'):
   # Organization owner/manager may participate in each of its communities.
   result.append({'id':member.id,'name':member.name,'role':member.role,'property_id':property_id,'room':member.room if member.role=='resident' else '', 'photo_revision':photo_revision(s,u.tenant_id,'user',member.id)})
  elif member.role in ('resident','staff'):
   assignment=meta(s,u.tenant_id,'resident_meta' if member.role=='resident' else 'staff_meta',member.id)
   if int(assignment.get('property_id',0) or 0)==property_id:
    result.append({'id':member.id,'name':member.name,'role':member.role,'property_id':property_id,'room':member.room if member.role=='resident' else '', 'photo_revision':photo_revision(s,u.tenant_id,'user',member.id)})
 return result

@router.get('/community-capabilities')
def community_capabilities(u:User=Depends(current)):
 role(u,'owner','manager','resident')
 return {'property_scoped':True,'message_schema_version':3}

@router.get('/messages')
def messages(property_id:int=0,focus_id:int|None=None,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner','manager','resident');chat_access(s,u,property_id);return chat_rows(s,u,property_id,focus_id)
@router.post('/messages',status_code=201)
def send_message(data:ChatInput,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner','manager','resident');text=data.body.strip();pid=data.property_id
 chat_access(s,u,pid,lock=True)
 if not text:raise HTTPException(422,'Message cannot be blank')
 allowed={r['id'] for r in community_members(pid,u,s)}
 if any(i not in allowed for i in data.mentions):raise HTTPException(422,'Mention must belong to this community')
 reply=data.reply
 if data.reply_id is not None:
  target=tenant_get(s,ChatMessage,data.reply_id,u.tenant_id)
  if target.deleted or message_property(s,u,target)!=pid or u.id in meta(s,u.tenant_id,'message_meta',target.id).get('hidden_by',[]):raise HTTPException(404,'Reply target unavailable')
  reply=target.body[:300]
 m=ChatMessage(tenant_id=u.tenant_id,author_id=u.id,body=text);s.add(m);s.flush();put(s,u.tenant_id,'message_meta',m.id,{'reply':reply,'reply_id':data.reply_id,'mentions':list(set(data.mentions)),'property_id':pid})
 for recipient in s.scalars(select(User).where(User.tenant_id==u.tenant_id,User.id!=u.id,User.role.in_(['owner','manager','resident']))):
  if recipient.id not in allowed:continue
  alert(s,u,'You were mentioned' if recipient.id in data.mentions else 'New community message',f'{property_name(s,u,pid)} · {u.name}: {text[:90]}','community',user_id=recipient.id,property_id=pid,entity_id=m.id)
 commit(s);return {'id':m.id}
class CommunityReadInput(BaseModel):
 property_id:int=Field(ge=0)
 ids:list[int]=Field(max_length=200)
@router.post('/messages/read')
def mark_community_read(data:CommunityReadInput,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner','manager','resident');chat_access(s,u,data.property_id,lock=True)
 for m in s.scalars(select(ChatMessage).where(ChatMessage.tenant_id==u.tenant_id,ChatMessage.id.in_(set(data.ids)))):
  if m.author_id==u.id or m.deleted or message_property(s,u,m)!=data.property_id:continue
  if u.id in meta(s,u.tenant_id,'message_meta',m.id).get('hidden_by',[]):continue
  key=f'{m.id}:{iso(m.created_at)}:{u.id}'
  if not doc(s,u.tenant_id,'community_read',key):put(s,u.tenant_id,'community_read',key,{'at':iso(now())})
 commit(s);return {'ok':True}
@router.get('/messages/{identifier}/seen')
def community_seen(identifier:int,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner','manager','resident')
 m=tenant_get(s,ChatMessage,identifier,u.tenant_id);pid=message_property(s,u,m);chat_access(s,u,pid)
 if m.author_id!=u.id or m.deleted:raise HTTPException(403,'Only the sender can view read receipts')
 result=[]
 for member in community_members(pid,u,s):
  if member['id']==u.id:continue
  receipt=meta(s,u.tenant_id,'community_read',f"{m.id}:{iso(m.created_at)}:{member['id']}")
  if receipt.get('at'):result.append({'id':member['id'],'name':member['name'],'at':receipt['at']})
 return result
@router.patch('/messages/{identifier}')
def edit_message(identifier:int,data:ChatInput,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner','manager','resident')
 m=tenant_get(s,ChatMessage,identifier,u.tenant_id);editable(m,u)
 pid=message_property(s,u,m);chat_access(s,u,pid,lock=True)
 if any(i not in {r['id'] for r in community_members(pid,u,s)} for i in data.mentions):raise HTTPException(422,'Mention must belong to this community')
 m.body=data.body.strip()
 if not m.body:raise HTTPException(422,'Message cannot be blank')
 md=meta(s,u.tenant_id,'message_meta',m.id);md['edited']=True;md['mentions']=list(set(data.mentions));put(s,u.tenant_id,'message_meta',m.id,md);commit(s);return {'ok':True}
def editable(m,u):
 if m.author_id!=u.id:raise HTTPException(403,'Only the sender may change this message')
 if m.deleted:raise HTTPException(409,'Message has been unsent')
 when=m.created_at.replace(tzinfo=timezone.utc) if m.created_at.tzinfo is None else m.created_at
 if now()-when>timedelta(minutes=15):raise HTTPException(409,'The 15 minute edit/unsend window has ended')
@router.delete('/messages/{identifier}')
def delete_message(identifier:int,for_everyone:bool=False,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner','manager','resident')
 if identifier<0:
  from guest_features import remove_guest_message
  return remove_guest_message(s,u,identifier,for_everyone)
 m=tenant_get(s,ChatMessage,identifier,u.tenant_id)
 chat_access(s,u,message_property(s,u,m),lock=True)
 if for_everyone:editable(m,u);m.deleted=1;m.body=''
 else:
  md=meta(s,u.tenant_id,'message_meta',m.id);md['hidden_by']=list(set(md.get('hidden_by',[])+[u.id]));put(s,u.tenant_id,'message_meta',m.id,md)
 commit(s);return {'ok':True}
STORAGE=Path(os.getenv('COMEIN_PRIVATE_STORAGE',str(Path(__file__).parent/'private_uploads')))
class PaymentQrInput(BaseModel):
 file_id:int
 property_id:int=Field(default=0,ge=0)
@router.put('/payment-qr')
def update_owner_payment_qr(data:PaymentQrInput,u:User=Depends(current),s:Session=Depends(db)):
 owner(u);property_exists(s,u,data.property_id,lock=True)
 safe_file(s,u,data.file_id,'owner_qr')
 settings=meta(s,u.tenant_id,'property_payment',data.property_id)
 settings['qr_file_id']=data.file_id
 put(s,u.tenant_id,'property_payment',data.property_id,settings)
 if data.property_id==0:
  put(s,u.tenant_id,'owner_payment_qr','current',{'file_id':data.file_id})
  s.get(Tenant,u.tenant_id).qr_image_url=''
 audit(s,u,'owner_payment_qr_updated',{'file_id':data.file_id,'property_id':data.property_id})
 commit(s)
 return {'ok':True,'qr_file_id':data.file_id,'property_id':data.property_id}

@router.post('/files/{purpose}',status_code=201)
async def upload(purpose:str,file:UploadFile=File(...),u:User=Depends(current),s:Session=Depends(db)):
 if purpose not in ('payment','complaint','owner_qr'):raise HTTPException(404,'Unsupported attachment purpose')
 role(u,'owner') if purpose=='owner_qr' else role(u,'resident')
 mime=file.content_type or '';allowed={'image/png','image/jpeg','image/webp','application/pdf'}
 if purpose=='owner_qr':allowed.remove('application/pdf')
 if mime not in allowed:raise HTTPException(415,'Unsupported file type')
 data=await file.read(5*1024*1024+1)
 if not data or len(data)>5*1024*1024:raise HTTPException(413,'Use a non-empty file smaller than 5 MB')
 valid=(mime=='image/png' and data.startswith(b'\x89PNG\r\n\x1a\n') or mime=='image/jpeg' and data.startswith(b'\xff\xd8\xff') or mime=='image/webp' and data[:4]==b'RIFF' and data[8:12]==b'WEBP' or mime=='application/pdf' and data.startswith(b'%PDF-'))
 if not valid:raise HTTPException(415,'File bytes do not match the declared type')
 key=uuid.uuid4().hex;STORAGE.mkdir(parents=True,exist_ok=True);path=STORAGE/key;path.write_bytes(data)
 try:
  f=PrivateFile(tenant_id=u.tenant_id,author_id=u.id,purpose=purpose,filename=Path(file.filename or 'attachment').name[:180],mime=mime,key=key,size=len(data));s.add(f);s.flush();identifier=f.id;commit(s)
 except Exception:path.unlink(missing_ok=True);raise
 return {'id':identifier,'name':f.filename,'size':f.size,'content_type':mime}
@router.get('/files/{identifier}')
def download(identifier:int,u:User=Depends(current),s:Session=Depends(db)):
 f=tenant_get(s,PrivateFile,identifier,u.tenant_id)
 permitted=(f.author_id==u.id or u.role in ('owner','manager'))
 if f.purpose=='owner_qr' and u.role=='resident':
  rp=int(meta(s,u.tenant_id,'resident_meta',u.id).get('property_id',0))
  permitted=(payment_destination(s,u,rp).get('qr_file_id')==f.id)
 if u.role=='staff' and f.purpose=='complaint':
  assigned=s.scalars(select(Ticket).where(Ticket.tenant_id==u.tenant_id,Ticket.assigned_to==u.id)).all();permitted=any(meta(s,u.tenant_id,'ticket_meta',t.id).get('file_id')==f.id for t in assigned)
 if not permitted:raise HTTPException(403,'This attachment is private')
 path=STORAGE/f.key
 if not path.is_file():raise HTTPException(404,'File no longer available')
 return FileResponse(path,media_type=f.mime,filename=f.filename)

def lookup_phone(s,value):
 from phone_auth import normalize_phone, binding
 try: phone=normalize_phone(value)
 except HTTPException: return None
 record=binding(s,phone)
 return s.get(User,record.user_id) if record else None

@router.post('/reminders/{resident_id}')
def rent_reminder(resident_id:int,u:User=Depends(current),s:Session=Depends(db)):
 owner(u);r=tenant_get(s,User,resident_id,u.tenant_id)
 if r.role!='resident':raise HTTPException(404,'Resident not found')
 invoices=s.scalars(select(Invoice).where(Invoice.tenant_id==u.tenant_id,Invoice.resident_id==r.id)).all()
 balance=sum((i.amount-i.paid for i in invoices),Decimal(0))
 alert(s,u,'Rent reminder',f'Your outstanding rent is INR {balance}. Please review My rent.','rent',user_id=r.id)
 audit(s,u,'rent_reminder',{'resident_id':r.id,'balance':str(balance)});commit(s);return {'ok':True,'delivery':'in_app'}


class ResidentRentSettings(BaseModel):
 monthly_rent:Decimal=Field(ge=0,le=10000000,max_digits=12,decimal_places=2)
 rent_due_day:int=Field(ge=1,le=31)
 rent_start_date:str|None=Field(default=None,max_length=10)
 auto_monthly_rent:bool=False
 single_rent_date:bool=False


@router.get('/residents/{resident_id}/rent-settings')
def get_resident_rent_settings(resident_id:int,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner')
 person=s.scalar(select(User).where(
  User.id==resident_id,
  User.tenant_id==u.tenant_id,
  User.role=='resident'
 ))
 if person is None:
  raise HTTPException(404,'Resident not found')
 settings=meta(s,u.tenant_id,'resident_meta',resident_id)
 return {
  'monthly_rent':settings.get('monthly_rent','0'),
  'rent_due_day':settings.get('rent_due_day',1),
  'rent_start_date':settings.get('rent_start_date'),
  'auto_monthly_rent':settings.get('auto_monthly_rent',False),
  'auto_billing_from_period':settings.get('auto_billing_from_period')
 }


@router.put('/residents/{resident_id}/rent-settings')
def update_resident_rent_settings(resident_id:int,data:ResidentRentSettings,u:User=Depends(current),s:Session=Depends(db)):
 role(u,'owner')
 person=s.scalar(select(User).where(
  User.id==resident_id,
  User.tenant_id==u.tenant_id,
  User.role=='resident'
 ).with_for_update())
 if person is None:
  raise HTTPException(404,'Resident not found')
 settings=meta(s,u.tenant_id,'resident_meta',resident_id)
 updated={
  **settings,
  'monthly_rent':str(data.monthly_rent),
  'rent_due_day':data.rent_due_day,
  **rent_configuration(data,settings)
 }
 put(s,u.tenant_id,'resident_meta',resident_id,updated)
 audit(s,u,'resident_rent_settings_updated',{'resident_id':resident_id})
 commit(s)
 return get_resident_rent_settings(resident_id,u,s)

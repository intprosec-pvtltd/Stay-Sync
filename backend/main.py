"""PG Platform MVP API. SQLite is development-only; PostgreSQL supported via DATABASE_URL."""
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional
from fastapi import FastAPI, HTTPException, Depends, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, String, Integer, ForeignKey, DateTime, Numeric, Text, select, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, Session
from pwdlib import PasswordHash
import jwt
from dotenv import load_dotenv
from production_config import production_origins, validate_production
load_dotenv()
validate_production()
URL=os.getenv('DATABASE_URL','sqlite:///./pg_dev.db')
engine=create_engine(URL,connect_args={'check_same_thread':False} if URL.startswith('sqlite') else {},pool_pre_ping=True)
SessionLocal=sessionmaker(engine,expire_on_commit=False)
class Base(DeclarativeBase): pass
class Tenant(Base):
 __tablename__='tenants'
 id:Mapped[int]=mapped_column(primary_key=True)
 name:Mapped[str]=mapped_column(String(120))
 primary_color:Mapped[str]=mapped_column(String(10),default='#FFDD00')
 upi_id:Mapped[str]=mapped_column(String(100),default='')
 qr_image_url:Mapped[str]=mapped_column(String(500),default='')
 bank_holder:Mapped[str]=mapped_column(String(120),default='')
 bank_name:Mapped[str]=mapped_column(String(120),default='')
 bank_account:Mapped[str]=mapped_column(String(40),default='')
 ifsc:Mapped[str]=mapped_column(String(30),default='')
class User(Base):
 __tablename__='users'
 id:Mapped[int]=mapped_column(primary_key=True)
 tenant_id:Mapped[int]=mapped_column(ForeignKey('tenants.id'),index=True)
 name:Mapped[str]=mapped_column(String(120))
 email:Mapped[str]=mapped_column(String(160),unique=True)
 password_hash:Mapped[str]=mapped_column(String(300))
 role:Mapped[str]=mapped_column(String(20))
 room:Mapped[str]=mapped_column(String(30),default='')
class Notice(Base):
 __tablename__='notices'
 id:Mapped[int]=mapped_column(primary_key=True)
 tenant_id:Mapped[int]=mapped_column(ForeignKey('tenants.id'),index=True)
 title:Mapped[str]=mapped_column(String(160))
 body:Mapped[str]=mapped_column(Text)
 category:Mapped[str]=mapped_column(String(40),default='general')
 status:Mapped[str]=mapped_column(String(40),default='active')
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class Ticket(Base):
 __tablename__='tickets'
 id:Mapped[int]=mapped_column(primary_key=True)
 tenant_id:Mapped[int]=mapped_column(ForeignKey('tenants.id'),index=True)
 resident_id:Mapped[int]=mapped_column(ForeignKey('users.id'))
 category:Mapped[str]=mapped_column(String(50))
 description:Mapped[str]=mapped_column(Text)
 status:Mapped[str]=mapped_column(String(30),default='submitted')
 assigned_to:Mapped[Optional[int]]=mapped_column(ForeignKey('users.id'),nullable=True)
class Invoice(Base):
 __tablename__='invoices'
 id:Mapped[int]=mapped_column(primary_key=True)
 tenant_id:Mapped[int]=mapped_column(ForeignKey('tenants.id'),index=True)
 resident_id:Mapped[int]=mapped_column(ForeignKey('users.id'))
 period:Mapped[str]=mapped_column(String(7))
 amount:Mapped[Decimal]=mapped_column(Numeric(12,2))
 paid:Mapped[Decimal]=mapped_column(Numeric(12,2),default=0)
 due_date:Mapped[str]=mapped_column(String(10))
 __table_args__=(UniqueConstraint('tenant_id','resident_id','period'),)
class Payment(Base):
 __tablename__='payments'
 id:Mapped[int]=mapped_column(primary_key=True)
 tenant_id:Mapped[int]=mapped_column(ForeignKey('tenants.id'),index=True)
 invoice_id:Mapped[int]=mapped_column(ForeignKey('invoices.id'))
 resident_id:Mapped[int]=mapped_column(ForeignKey('users.id'))
 amount:Mapped[Decimal]=mapped_column(Numeric(12,2))
 reference:Mapped[str]=mapped_column(String(120))
 status:Mapped[str]=mapped_column(String(30),default='pending')
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class Credentials(BaseModel):
 email:str
 password:str
class NewNotice(BaseModel):
 title:str=Field(min_length=3,max_length=160)
 body:str=Field(min_length=3,max_length=4000)
 category:str='general'
class NewTicket(BaseModel):
 category:str
 description:str=Field(min_length=5,max_length=2000)
class TicketUpdate(BaseModel):
 status:str
 assigned_to:Optional[int]=None
class PaymentSubmission(BaseModel):
 invoice_id:int
 amount:Decimal=Field(gt=0)
 reference:str=Field(min_length=4,max_length=120)
class VerifyPayment(BaseModel):
 decision:str
class InvoiceCreate(BaseModel):
 resident_id:int
 period:str=Field(pattern=r'^\d{4}-(0[1-9]|1[0-2])$')
 amount:Decimal=Field(gt=0)
 due_date:Optional[str]=None
class BankUpdate(BaseModel):
 upi_id:str=''
 qr_image_url:str=''
 bank_holder:str=''
 bank_name:str=''
 bank_account:str=''
 ifsc:str=''
passwords=PasswordHash.recommended()
SECRET=os.getenv('SECRET_KEY','development-only-not-for-production')
app=FastAPI(title='Stay Sync Manage API',version='0.1.0')
# Explicit allowlist: the deployed admin dashboard must be permitted even when
# CORS_ORIGINS was configured for localhost only. Never use '*' with credentials.
_cors_origins = {'https://comein-admin.onrender.com', 'http://localhost:5173', 'http://127.0.0.1:5173'}
_cors_origins = production_origins() if os.getenv('STAYSYNC_ENV') == 'production' else _cors_origins | production_origins()
app.add_middleware(CORSMiddleware, allow_origins=sorted(_cors_origins),
                   allow_credentials=True, allow_methods=['*'], allow_headers=['*'])
def db():
 with SessionLocal() as session: yield session
def _platform_user_enabled(session, user_id):
 from sqlalchemy import select as _select
 table = Base.metadata.tables.get('platform_user_access')
 if table is None:
  return True
 row = session.execute(_select(table.c.is_active).where(table.c.user_id == user_id)).first()
 return bool(row[0]) if row is not None else True

def property_setup_pending(session,user):
 if user.role!='owner' or 'meta' not in globals():return False
 if not meta(session,user.tenant_id,'property_setup_required',user.id).get('required'):return False
 p=meta(session,user.tenant_id,'primary_property',0)
 return p.get('floor_count') is None or len(str(p.get('city','')).strip())<2 or len(str(p.get('address','')).strip())<5

def current(request:Request,authorization:Optional[str]=Header(None),session:Session=Depends(db)):
 if not authorization or not authorization.startswith('Bearer '):raise HTTPException(401,'Login required')
 try: payload=jwt.decode(authorization[7:],SECRET,algorithms=['HS256']); user=session.get(User,int(payload['sub']))
 except (jwt.PyJWTError,ValueError,KeyError):raise HTTPException(401,'Invalid or expired session')
 if not user or user.tenant_id!=payload.get('tenant'):raise HTTPException(401,'Invalid session')
 if not _platform_user_enabled(session,user.id):raise HTTPException(403,'Account disabled by platform administrator')
 if 'security_check' in globals():security_check(user,payload,authorization,session)
 if 'meta' in globals():
  onboarding=meta(session,user.tenant_id,'onboarding',user.id)
  if onboarding.get('must_change') and request.url.path not in ('/api/v3/state','/api/v3/password','/api/v3/logout','/api/v3/login-status'):
   raise HTTPException(403,'Change your temporary password before using the app.')
  if user.role=='resident' and onboarding.get('documents_required') and not onboarding.get('must_change'):
   from identity_api import identity_progress
   path=request.url.path
   allowed=path in ('/api/v3/state','/api/v3/logout','/api/v3/session/renew','/api/v3/login-status','/api/v3/password','/api/me','/api/v3/profile') or path.startswith('/api/identity/')
   if not allowed and identity_progress(session,user)['needs_submission']:
    raise HTTPException(403,'Submit your photograph and identity proof before using the app.')
  if property_setup_pending(session,user):
   allowed={'/api/v3/state','/api/v3/login-status','/api/v3/property-onboarding','/api/v3/logout','/api/v3/session/renew','/api/v3/push-tokens','/api/v3/push-permission','/api/trial/me'}
   if request.url.path not in allowed:raise HTTPException(403,'Complete your PG property setup before using the workspace.')
 return user
def role(u,*roles):
 if u.role not in roles:raise HTTPException(403,'Insufficient permission')
def tenant_get(session,model,identifier,tenant):
 obj=session.get(model,identifier)
 if not obj or obj.tenant_id!=tenant:raise HTTPException(404,'Not found')
 return obj
def money(v):return str(v)
def invoice_out(i):
    from rent_reminders import invoice_rent_status

    return dict(
        id=i.id,
        resident_id=i.resident_id,
        period=i.period,
        amount=money(i.amount),
        paid=money(i.paid),
        due_date=i.due_date,
        outstanding=money(i.amount-i.paid),
        rent_status=invoice_rent_status(i)
    )
@app.get('/api/health')
def health():return {'status':'ok','version':'0.1.0','release_build':6050,'festival_backport':6047}
@app.post('/api/login')
def login(data:Credentials,session:Session=Depends(db)):
 from phone_auth import strict_phone_login
 if strict_phone_login():raise HTTPException(410,'Sign in using your mobile number and password.')
 u=session.scalar(select(User).where(User.email==data.email.strip().lower()))
 return issue_login(u,data.password,session)
def issue_login(u,password,session,expected_role=None):
 if not u or not passwords.verify(password,u.password_hash):raise HTTPException(401,'Invalid credentials')
 if not _platform_user_enabled(session,u.id):raise HTTPException(403,'Account disabled by platform administrator')
 if u.role not in ('owner','manager','staff','resident'):raise HTTPException(403,'Account type is not supported.')
 # Check the account type only AFTER verifying the password. A selected role
 # can restrict access but can never create, change or elevate the stored role.
 if expected_role and u.role not in ({'owner','manager'} if expected_role=='owner' else {'staff','manager'} if expected_role=='staff' else {'resident'}):
  raise HTTPException(403,'This sign-in is for a different account type. Select the correct sign-in option. Residents must use their owner-issued credentials.')
 if 'meta' in globals():
  onboard=meta(session,u.tenant_id,'onboarding',u.id)
  if onboard.get('must_change') and onboard.get('expires',0)<datetime.now(timezone.utc).timestamp():raise HTTPException(403,'Temporary password expired. Request new access from your PG owner.')
 token=jwt.encode({'sub':str(u.id),'tenant':u.tenant_id,'iat':datetime.now(timezone.utc).timestamp(),'jti':os.urandom(16).hex(),'exp':datetime.now(timezone.utc)+timedelta(hours=24)},SECRET,algorithm='HS256')
 return {'token':token,'user':{'id':u.id,'name':u.name,'role':u.role,'room':u.room,'must_change_password':bool(meta(session,u.tenant_id,'onboarding',u.id).get('must_change'))},'tenant_id':u.tenant_id}
@app.get('/api/me')
def me(u:User=Depends(current),session:Session=Depends(db)):
 t=session.get(Tenant,u.tenant_id)
 return {'id':u.id,'name':u.name,'role':u.role,'room':u.room,'tenant':{'id':t.id,'name':t.name,'primary_color':t.primary_color}}
@app.get('/api/residents')
def residents(u:User=Depends(current),session:Session=Depends(db)):
 role(u,'owner','manager')
 return [{'id':x.id,'name':x.name,'room':x.room,'email':x.email,'role':x.role} for x in session.scalars(select(User).where(User.tenant_id==u.tenant_id,User.role=='resident')).all()]
@app.get('/api/notices')
def notices(u:User=Depends(current),session:Session=Depends(db)):
 from v3_api import meta,visible_property
 return [{'id':n.id,'title':n.title,'body':n.body,'category':n.category,'status':n.status,'created_at':n.created_at.isoformat()} for n in session.scalars(select(Notice).where(Notice.tenant_id==u.tenant_id).order_by(Notice.id.desc())).all() if visible_property(session,u,meta(session,u.tenant_id,'notice_meta',n.id).get('property_id',0))]
@app.post('/api/notices',status_code=201)
def notice_create(data:NewNotice,u:User=Depends(current),session:Session=Depends(db)):
 role(u,'owner','manager');n=Notice(tenant_id=u.tenant_id,**data.model_dump());session.add(n);session.commit();return {'id':n.id}
@app.get('/api/tickets')
def tickets(u:User=Depends(current),session:Session=Depends(db)):
 query=select(Ticket).where(Ticket.tenant_id==u.tenant_id)
 if u.role=='resident':query=query.where(Ticket.resident_id==u.id)
 if u.role=='staff':query=query.where(Ticket.assigned_to==u.id)
 from v3_api import complaint_out
 return [complaint_out(session,u,t) for t in session.scalars(query.order_by(Ticket.id.desc())).all()]
@app.post('/api/tickets',status_code=201)
def ticket_create(data:NewTicket,u:User=Depends(current),session:Session=Depends(db)):
 role(u,'resident');t=Ticket(tenant_id=u.tenant_id,resident_id=u.id,**data.model_dump());session.add(t);session.flush()
 from v3_api import complaint_location,put,iso,now,alert,property_name
 location=complaint_location(session,u);pid=location['property_id']
 put(session,u.tenant_id,'ticket_meta',t.id,{**location,'history':[{'status':'submitted','note':'Complaint submitted','at':iso(now())}]})
 alert(session,u,'New complaint',f'{property_name(session,u,pid)} · Complaint #{t.id} · {t.category}','complaints',audience='owners',property_id=pid,entity_id=t.id)
 session.commit();return {'id':t.id}
@app.patch('/api/tickets/{ticket_id}')
def ticket_update(ticket_id:int,data:TicketUpdate,u:User=Depends(current),session:Session=Depends(db)):
 role(u,'owner','manager','staff');t=tenant_get(session,Ticket,ticket_id,u.tenant_id)
 if u.role=='staff' and t.assigned_to!=u.id:raise HTTPException(403,'Not assigned')
 if data.status not in ('submitted','assigned','in_progress','resolved','reopened'):raise HTTPException(400,'Invalid status')
 if data.assigned_to is not None:
  role(u,'owner','manager');assigned=tenant_get(session,User,data.assigned_to,u.tenant_id)
  if assigned.role!='staff':raise HTTPException(400,'Must assign staff')
  t.assigned_to=assigned.id
 t.status=data.status;session.commit();return {'ok':True}
@app.get('/api/invoices')
def invoices(u:User=Depends(current),session:Session=Depends(db)):
 query=select(Invoice).where(Invoice.tenant_id==u.tenant_id)
 if u.role=='resident':query=query.where(Invoice.resident_id==u.id)
 elif u.role=='staff':raise HTTPException(403,'Not permitted')
 return [invoice_out(i) for i in session.scalars(query.order_by(Invoice.id.desc())).all()]
def monthly_rent_due_date(period, due_day):
 from calendar import monthrange
 from datetime import date
 try:
  year,month=map(int,period.split('-'))
  day=int(due_day)
  if not 1<=day<=31:
   raise ValueError('Invalid rent day')
  return date(year,month,min(day,monthrange(year,month)[1])).isoformat()
 except (ValueError,TypeError,OverflowError):
  raise HTTPException(422,'Invalid rent period or due day')

@app.post('/api/invoices',status_code=201)
def create_invoice(data:InvoiceCreate,u:User=Depends(current),session:Session=Depends(db)):
 role(u,'owner','manager');r=tenant_get(session,User,data.resident_id,u.tenant_id)
 if r.role!='resident':raise HTTPException(400,'Must choose resident')
 values=data.model_dump()
 if not values.get('due_date'):
  settings=meta(session,u.tenant_id,'resident_meta',r.id)
  values['due_date']=monthly_rent_due_date(
   data.period,settings.get('rent_due_day',1)
  )
 else:
  from datetime import date
  try:
   values['due_date']=date.fromisoformat(values['due_date']).isoformat()
  except (ValueError,TypeError):
   raise HTTPException(422,'Invalid invoice due date')
 i=Invoice(tenant_id=u.tenant_id,**values);session.add(i)
 try:session.commit()
 except Exception:session.rollback();raise HTTPException(409,'Invoice already exists or invalid')
 return invoice_out(i)
class MonthlyRentGenerationInput(BaseModel):
 period:Optional[str]=Field(
  default=None,
  pattern=r'^\d{4}-(0[1-9]|1[0-2])$'
 )

@app.post('/api/invoices/generate-monthly')
def generate_monthly_invoices(
 data:MonthlyRentGenerationInput,
 u:User=Depends(current),
 session:Session=Depends(db)
):
 raise HTTPException(403, 'Bulk rent generation is temporarily disabled. Create individual invoices or configure automatic billing.')
 role(u,'owner')
 from monthly_rent import generate_monthly_rent
 try:
  result=generate_monthly_rent(
   session,u.tenant_id,data.period
  )
  session.commit()
  return result
 except Exception:
  session.rollback()
  raise

@app.get('/api/payment-methods')
def payment_methods(u:User=Depends(current),session:Session=Depends(db)):
 t=session.get(Tenant,u.tenant_id)
 return {'upi_id':t.upi_id,'qr_image_url':t.qr_image_url,'bank_holder':t.bank_holder,'bank_name':t.bank_name,'bank_account_masked':('****'+t.bank_account[-4:]) if t.bank_account else '', 'ifsc':t.ifsc}
@app.put('/api/payment-methods')
def update_payment_methods(data:BankUpdate,u:User=Depends(current),session:Session=Depends(db)):
 role(u,'owner');t=session.get(Tenant,u.tenant_id)
 changes=data.model_dump(exclude_unset=True)
 for k,v in changes.items():setattr(t,k,v)
 if 'upi_id' in changes:
  from v3_api import meta,put
  put(session,u.tenant_id,'primary_property',0,{**meta(session,u.tenant_id,'primary_property',0),'upi':t.upi_id})
  put(session,u.tenant_id,'property_payment',0,{**meta(session,u.tenant_id,'property_payment',0),'upi_id':t.upi_id})
 session.commit();return {'ok':True,'warning':'In production require step-up authentication and audit log'}
@app.post('/api/payments',status_code=201)
def submit_payment(data:PaymentSubmission,u:User=Depends(current),session:Session=Depends(db)):
 role(u,'resident');i=tenant_get(session,Invoice,data.invoice_id,u.tenant_id)
 if i.resident_id!=u.id:raise HTTPException(403,'Not your invoice')
 if data.amount>i.amount-i.paid:raise HTTPException(400,'Amount exceeds outstanding balance')
 duplicate=session.scalar(select(Payment).where(Payment.tenant_id==u.tenant_id,Payment.reference==data.reference,Payment.status!='rejected'))
 if duplicate:raise HTTPException(409,'Reference already submitted')
 p=Payment(tenant_id=u.tenant_id,invoice_id=i.id,resident_id=u.id,amount=data.amount,reference=data.reference);session.add(p);session.commit();return {'id':p.id,'status':'pending'}
@app.get('/api/payments')
def payments(u:User=Depends(current),session:Session=Depends(db)):
 role(u,'owner','manager','resident');query=select(Payment).where(Payment.tenant_id==u.tenant_id)
 if u.role=='resident':query=query.where(Payment.resident_id==u.id)
 return [{'id':p.id,'invoice_id':p.invoice_id,'resident_id':p.resident_id,'amount':money(p.amount),'reference':p.reference,'status':p.status} for p in session.scalars(query.order_by(Payment.id.desc())).all()]
@app.post('/api/payments/{payment_id}/verify')
def verify(payment_id:int,data:VerifyPayment,u:User=Depends(current),session:Session=Depends(db)):
 role(u,'owner');p=tenant_get(session,Payment,payment_id,u.tenant_id)
 if p.status!='pending':raise HTTPException(409,'Payment already reviewed')
 if data.decision not in ('approved','rejected'):raise HTTPException(400,'Choose approved or rejected')
 i=tenant_get(session,Invoice,p.invoice_id,u.tenant_id)
 if data.decision=='approved':
  if i.paid+p.amount>i.amount:raise HTTPException(409,'Overpayment')
  i.paid+=p.amount
 p.status=data.decision;session.commit();return {'status':p.status,'invoice':invoice_out(i)}
@app.get('/api/summary')
def summary(u:User=Depends(current),session:Session=Depends(db)):
 role(u,'owner','manager');res=session.scalars(select(User).where(User.tenant_id==u.tenant_id,User.role=='resident')).all();inv=session.scalars(select(Invoice).where(Invoice.tenant_id==u.tenant_id)).all();issues=session.scalars(select(Ticket).where(Ticket.tenant_id==u.tenant_id,Ticket.status!='resolved')).all()
 return {'residents':len(res),'billed':money(sum((i.amount for i in inv),Decimal(0))),'collected':money(sum((i.paid for i in inv),Decimal(0))),'outstanding':money(sum((i.amount-i.paid for i in inv),Decimal(0))),'open_tickets':len(issues)}
Base.metadata.create_all(engine)
if os.getenv('DEMO_SEED','false').lower()=='true':
 with SessionLocal() as s:
  if not s.scalar(select(Tenant).limit(1)):
   t=Tenant(name='Sunrise Residency',upi_id='owner@upi',bank_holder='Demo Owner',primary_color='#FFDD00');s.add(t);s.flush()
   for name,email,role_name,room in [('Demo Owner','owner@demo.pg','owner',''),('Rahul Kumar','resident@demo.pg','resident','204'),('Arjun Technician','staff@demo.pg','staff','')]:
    u=User(tenant_id=t.id,name=name,email=email,role=role_name,room=room,password_hash=passwords.hash('Demo123!'));s.add(u);s.flush()
    if role_name=='resident':resident_id=u.id
   s.add(Notice(tenant_id=t.id,title='Water supply interrupted',body='Water unavailable since 7 AM. Estimated restoration 10:30 AM.',category='water'))
   s.add(Invoice(tenant_id=t.id,resident_id=resident_id,period='2026-10',amount=Decimal('8500'),paid=Decimal('0'),due_date='2026-10-31'))
   s.commit()

# V2 additive modules; original MVP endpoints and tables remain available.
from v2_api import router as v2_router
app.include_router(v2_router)
# Create additive V2 tables after importing their models (development SQLite only).
Base.metadata.create_all(engine)

# V3 mobile implementation: additive models and authenticated endpoints.
from v3_api import router as v3_router, security_check, lookup_phone, meta
app.include_router(v3_router)
Base.metadata.create_all(engine)

# COME.in V21 platform administration - separate IntProSec privileged API.
from platform_api import router as platform_router, install_schema as install_platform_schema
install_platform_schema()
app.include_router(platform_router)

# Guarded account erasure API (admin + PG-owner authorization).
from account_deletion import router as deletion_router
app.include_router(deletion_router)

import api_usage  # register usage model before creating the push receipt table
from push_notifications import router as push_router, start_push_worker, permission_router
app.include_router(push_router)
app.include_router(permission_router)
Base.metadata.create_all(engine)

@app.on_event('startup')
def start_staysync_notifications():
    start_push_worker()



# Resident ID proof (manual review; DigiLocker disabled).
from identity_api import router as identity_router
app.include_router(identity_router)
Base.metadata.create_all(engine)


# Additive, administrator-controlled organization trials; no automatic grants.
from trial_api import router as trial_router, enforcement_middleware
app.include_router(trial_router)
app.middleware('http')(enforcement_middleware)
# Existing application uses additive create_all on startup; the trial record is
# also additive and does not modify or delete existing subscription rows.
from trial_api import OrganizationTrial, TrialReminder, start_reminder_worker
Base.metadata.create_all(engine, tables=[OrganizationTrial.__table__, TrialReminder.__table__])

@app.on_event('startup')
def start_staysync_trial_reminders():
    start_reminder_worker()

# STAYSYNC_PHASE2_SUBSCRIPTION_MOUNT
from subscription_integration import mount_subscription_router
subscription_store = mount_subscription_router()
app.state.subscription_store = subscription_store

from feature_control import router as feature_control_router
app.include_router(feature_control_router)

# Additive mobile authentication; legacy web API remains available.
from app_feedback import router as feedback_router
app.include_router(feedback_router)

from phone_auth import router as phone_router
app.include_router(phone_router)

from api_cost_admin import router as api_cost_router
from customer_support import router as support_router, customer_router
app.include_router(api_cost_router)
app.include_router(support_router)
app.include_router(customer_router)
from account_assistance import customer as assistance_customer, admin as assistance_admin, start_expiry_worker
app.include_router(assistance_customer)
app.include_router(assistance_admin)
from api_monitoring import router as api_monitoring_router
app.include_router(api_monitoring_router)
from help_extensions import customer as help_customer, admin as help_admin
app.include_router(help_customer)
app.include_router(help_admin)
Base.metadata.create_all(engine)

@app.on_event('startup')
def start_staysync_assistance_expiry():
    start_expiry_worker()

# Additive short stay module (disabled until platform admin opts in).
from short_stay import router as short_stay_router, integration as short_stay_integration, admin_router as short_stay_admin
app.include_router(short_stay_router)
app.include_router(short_stay_integration)
app.include_router(short_stay_admin)
Base.metadata.create_all(engine)

# Restore the property-link API expected by Explore and the existing owner dashboard.
from private_chat import router as private_chat_router
app.include_router(private_chat_router)
from meal_polls import router as meal_polls_router
app.include_router(meal_polls_router)
Base.metadata.create_all(engine)

from explore_bridge import router as explore_bridge_router
app.include_router(explore_bridge_router)
from app_release import router as app_release_router
from copilot import router as copilot_router, history_cleanup_worker
app.include_router(app_release_router)
app.include_router(copilot_router)
Base.metadata.create_all(engine)


@app.on_event('startup')
async def start_copilot_history_cleanup():
    import asyncio
    app.state.copilot_history_task = asyncio.create_task(history_cleanup_worker())


@app.on_event('shutdown')
async def stop_copilot_history_cleanup():
    import asyncio
    task = getattr(app.state, 'copilot_history_task', None)
    if task:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

# Release 6046 additive APIs (all existing tables remain unchanged).
from resident_deposits import router as resident_deposit_router
from resident_bulk import router as resident_bulk_router
from resident_invitation_sms import start_worker as start_invitation_worker
app.include_router(resident_deposit_router)
app.include_router(resident_bulk_router)

@app.on_event('startup')
def start_resident_invitation_worker():
    start_invitation_worker()

from owner_dashboard import router as owner_dashboard_router
from owner_meal_reminders import start_worker as start_meal_reminder_worker
app.include_router(owner_dashboard_router)

@app.on_event('startup')
def start_owner_meal_reminders():
    start_meal_reminder_worker()

from admin_accommodation import router as admin_accommodation_router
app.include_router(admin_accommodation_router)

# Festival-only release 6047: additive calendar and guarded scheduler.
from festival_greetings import router as festival_router, start_worker as start_festival_worker
app.include_router(festival_router)
Base.metadata.create_all(engine)

@app.on_event('startup')
def start_festival_greetings():
    start_festival_worker()

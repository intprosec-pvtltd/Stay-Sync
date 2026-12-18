"""Customer-initiated, admin-bound delegated assistance. Never issues customer JWTs."""
import os
import hashlib
import hmac
import secrets
import time
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import Float, String, Text, select, update, func
from sqlalchemy.orm import Mapped, Session, mapped_column
from main import Base, User, Tenant, Invoice, current, db, passwords
from phone_auth import VerifiedPhone, active, binding, normalize_phone, limit
from platform_api import AdminUser, AdminAudit, _audit, _requires_admin
from customer_support import HelpTicket
from v3_api import alert, meta, Document

customer = APIRouter(prefix='/api/v3/support/assistance', tags=['Account assistance'])
admin = APIRouter(prefix='/api/platform/assistance', tags=['Account assistance'])
CODE_SECONDS = 300
SESSION_SECONDS = 86400

class Assistance(Base):
    __tablename__ = 'platform_account_assistance'
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(index=True)
    tenant_id: Mapped[int]
    phone: Mapped[str] = mapped_column(String(16))
    binding_at: Mapped[float] = mapped_column(Float)
    issue: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(String(24))
    ticket_id: Mapped[str | None] = mapped_column(String(32))
    code_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[float] = mapped_column(Float)
    code_expires: Mapped[float] = mapped_column(Float)
    admin_id: Mapped[int | None]
    started_at: Mapped[float | None] = mapped_column(Float)
    expires_at: Mapped[float | None] = mapped_column(Float)
    ended_at: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(16))
    resolution: Mapped[str] = mapped_column(Text, default='')
    identity_hash: Mapped[str] = mapped_column(String(64))

class Create(BaseModel):
    issue: str = Field(min_length=5,max_length=2000)
    scope: Literal['diagnostics','profile_correction']
    consent: Literal[True]
    password: str = Field(min_length=1,max_length=256)
    ticket_id: str | None = Field(default=None,max_length=32)

class Redeem(BaseModel):
    phone: str = Field(min_length=7,max_length=32)
    code: str = Field(pattern=r'^[0-9]{6}$')

class End(BaseModel):
    resolution: str = Field(min_length=5,max_length=2000)

class ProfileFix(BaseModel):
    name: str = Field(min_length=2,max_length=120)
    reason: str = Field(min_length=5,max_length=500)

def digest(value):
    from phone_auth import secret
    return hmac.new(secret(), ('assistance:'+value).encode(), hashlib.sha256).hexdigest()

def status(row):
    if row.status == 'pending' and row.code_expires <= time.time(): return 'expired'
    if row.status == 'active' and (row.expires_at or 0) <= time.time(): return 'expired'
    return row.status

def output(s,row):
    agent=s.get(AdminUser,row.admin_id) if row.admin_id else None
    return dict(id=row.id, user_id=row.user_id, tenant_id=row.tenant_id, phone=row.phone,
                issue=row.issue, scope=row.scope, ticket_id=row.ticket_id,status=status(row),
                created_at=row.created_at,code_expires=row.code_expires,started_at=row.started_at,
                expires_at=row.expires_at,ended_at=row.ended_at,agent=agent.name if agent else None,
                resolution=row.resolution)

def check_identity(s,row):
    u=s.get(User,row.user_id)
    p=s.get(VerifiedPhone,row.user_id)
    if not active(s,u) or u.tenant_id!=row.tenant_id or not p or p.phone!=row.phone or p.verified_at!=row.binding_at or not hmac.compare_digest(row.identity_hash,digest(u.role+":"+u.password_hash)):
        raise HTTPException(403,'Customer account changed; request fresh authorization.')
    return u

def lock(s, id):
    # Conditional no-op UPDATE obtains a write lock on SQLite and PostgreSQL.
    if not s.execute(update(Assistance).where(Assistance.id==id).values(status=Assistance.status)).rowcount:
        raise HTTPException(404,'Assistance request not found')
    row=s.get(Assistance,id);s.refresh(row)
    return row

def notify(s,u,text):
    alert(s,u,'Account assistance',text,'supportAccess',user_id=u.id)

@customer.get('')
def list_customer(response: Response,u:User=Depends(current),s:Session=Depends(db)):
    response.headers['Cache-Control']='no-store'
    return [output(s,r) for r in s.scalars(select(Assistance).where(Assistance.user_id==u.id,Assistance.tenant_id==u.tenant_id).order_by(Assistance.created_at.desc()).limit(100))]

@customer.post('',status_code=201)
def create(data:Create,response:Response,u:User=Depends(current),s:Session=Depends(db)):
    limit(s,f'assistance-create:{u.id}',5,300)
    if not passwords.verify(data.password,u.password_hash): raise HTTPException(401,'Confirm your current password.')
    p=s.get(VerifiedPhone,u.id)
    if not p: raise HTTPException(409,'Assign a login mobile number before requesting assistance.')
    if data.ticket_id:
        t=s.get(HelpTicket,data.ticket_id)
        if not t or t.user_id!=u.id or t.tenant_id!=u.tenant_id: raise HTTPException(404,'Ticket not found')
    if len(data.issue.strip())<5: raise HTTPException(422,'Describe the issue')
    # Serialize requests for one user, and invalidate old unused codes only.
    s.execute(update(User).where(User.id==u.id).values(name=User.name))
    now=time.time()
    if s.scalar(select(func.count()).select_from(Assistance).where(Assistance.user_id==u.id,Assistance.status=='active',Assistance.expires_at>now)):
        raise HTTPException(409,'End your active assistance session before creating another.')
    s.execute(update(Assistance).where(Assistance.user_id==u.id,Assistance.status=='pending').values(status='revoked',code_hash='',ended_at=now))
    code=f'{secrets.randbelow(1000000):06d}'
    id=uuid.uuid4().hex
    row=Assistance(id=id,user_id=u.id,tenant_id=u.tenant_id,phone=p.phone,binding_at=p.verified_at,
      issue=data.issue.strip(),scope=data.scope,ticket_id=data.ticket_id or None,code_hash=digest(id+':'+code),
      identity_hash=digest(u.role+":"+u.password_hash),created_at=now,code_expires=now+CODE_SECONDS,status='pending')
    s.add(row);s.commit()
    response.headers['Cache-Control']='no-store'
    return {**output(s,row),'code':code}

@customer.post('/{id}/revoke')
def revoke(id:str,u:User=Depends(current),s:Session=Depends(db)):
    row=lock(s,id)
    if row.user_id!=u.id or row.tenant_id!=u.tenant_id: raise HTTPException(404,'Assistance request not found')
    row.status='revoked';row.code_hash='';row.ended_at=time.time()
    if row.admin_id:s.add(AdminAudit(admin_id=row.admin_id,action='assistance_revoked_by_customer',target=row.id))
    notify(s,u,'Your assistance access has ended.');s.commit()
    return output(s,row)

@admin.post('/redeem')
def redeem(data:Redeem,response:Response,a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    phone=normalize_phone(data.phone)
    limit(s,f'assistance-admin:{a.id}',20,300)
    limit(s,f'assistance-target:{phone}',5,300)
    p=binding(s,phone)
    row=s.scalar(select(Assistance).where(Assistance.user_id==p.user_id,Assistance.status=='pending').order_by(Assistance.created_at.desc()).limit(1)) if p else None
    if not row: raise HTTPException(400,'Invalid or expired support code')
    row=lock(s,row.id)
    if status(row)!='pending' or not hmac.compare_digest(row.code_hash,digest(row.id+':'+data.code)):
        raise HTTPException(400,'Invalid or expired support code')
    u=check_identity(s,row)
    now=time.time();row.status='active';row.code_hash='';row.admin_id=a.id;row.started_at=now;row.expires_at=now+SESSION_SECONDS
    notify(s,u,f'{a.name} started your authorized assistance session. Access expires in 24 hours. You can revoke it anytime.')
    _audit(s,a,'assistance_started',row.id);s.commit();response.headers['Cache-Control']='no-store'
    return output(s,row)

@admin.get('')
def list_admin(response:Response,a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    response.headers['Cache-Control']='no-store'
    # Pending codes and details are not available to other engineers before redemption.
    return [output(s,r) for r in s.scalars(select(Assistance).where(Assistance.admin_id==a.id).order_by(Assistance.created_at.desc()).limit(100))]

def authorized(s,id,a):
    row=lock(s,id)
    if row.admin_id!=a.id:raise HTTPException(404,'Assistance session not found')
    if status(row)!='active':raise HTTPException(403,'Assistance session expired or revoked')
    return row,check_identity(s,row)

@admin.get('/{id}/workspace')
def workspace(id:str,response:Response,a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    row,u=authorized(s,id,a)
    from push_notifications import PushPermission
    from trial_api import state
    p=s.get(PushPermission,u.id)
    profile=dict(name=u.name,role=u.role,organization=s.get(Tenant,u.tenant_id).name,
      login_mobile=row.phone,room_assigned=bool(u.room),password_change_required=bool(meta(s,u.tenant_id,'onboarding',u.id).get('must_change')),
      subscription_status=state(s,u.tenant_id)['status'],notification_permission=getattr(p,'status','unknown'))
    # Only diagnostic summaries, no payment details, private messages or documents.
    from v2_api import Room
    from push_notifications import PushDevice
    profile['registered_devices']=s.scalar(select(func.count()).select_from(PushDevice).where(PushDevice.user_id==u.id,PushDevice.tenant_id==u.tenant_id,PushDevice.active==1))
    if u.role=='owner':
        from short_stay import Booking
        profile['room_count']=s.scalar(select(func.count()).select_from(Room).where(Room.tenant_id==u.tenant_id))
        profile['booking_count']=s.scalar(select(func.count()).select_from(Booking).where(Booking.tenant_id==u.tenant_id))
        profile['resident_count']=s.scalar(select(func.count()).select_from(User).where(User.tenant_id==u.tenant_id,User.role=='resident'))
    elif u.role=='resident':
        profile['outstanding_invoice_count']=s.scalar(select(func.count()).select_from(Invoice).where(Invoice.tenant_id==u.tenant_id,Invoice.resident_id==u.id,Invoice.paid<Invoice.amount))
    _audit(s,a,'assistance_workspace_viewed',row.id);s.commit();response.headers['Cache-Control']='no-store'
    return {'session':output(s,row),'profile':profile,'allowed_actions':['correct_display_name'] if row.scope=='profile_correction' else []}

@admin.post('/{id}/correct-display-name')
def correct_name(id:str,data:ProfileFix,a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    row,u=authorized(s,id,a)
    if row.scope!='profile_correction':raise HTTPException(403,'Customer has not authorized profile correction')
    if len(data.name.strip())<2 or len(data.reason.strip())<5:raise HTTPException(422,'Enter a name and reason')
    u.name=data.name.strip();_audit(s,a,'assistance_display_name_corrected',row.id)
    notify(s,u,'Support corrected your display name within your authorized assistance session. Reason: '+data.reason.strip());s.commit()
    return {'ok':True}

@admin.post('/{id}/end')
def end(id:str,data:End,a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    row=lock(s,id)
    if row.admin_id!=a.id:raise HTTPException(404,'Assistance session not found')
    if row.status not in ('active','revoked'):raise HTTPException(409,'Session already ended')
    row.status='closed';row.ended_at=time.time();row.code_hash='';row.resolution=data.resolution.strip()
    u=s.get(User,row.user_id)
    if u and u.tenant_id==row.tenant_id:notify(s,u,'Support ended your assistance session. Resolution: '+row.resolution)
    _audit(s,a,'assistance_ended',row.id);s.commit();return output(s,row)

@admin.get('/{id}/activity')
def activity(id:str,a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    row=s.get(Assistance,id)
    if not row or row.admin_id!=a.id:raise HTTPException(404,'Assistance session not found')
    return [{'action':r.action,'at':r.created_at.isoformat()} for r in s.scalars(select(AdminAudit).where(AdminAudit.target==id).order_by(AdminAudit.id.desc()).limit(100))]


def supervisor(a):
    return str(a.id) in {v.strip() for v in os.getenv('ASSISTANCE_SUPERVISOR_ADMIN_IDS','').split(',') if v.strip()}

@admin.get('/supervision/sessions')
def supervise(a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    if not supervisor(a):raise HTTPException(403,'Supervisor permission required')
    return [output(s,r) for r in s.scalars(select(Assistance).where(Assistance.status=='active',Assistance.expires_at>time.time()).order_by(Assistance.started_at.desc()).limit(100))]

@admin.post('/supervision/{id}/terminate')
def terminate(id:str,data:End,a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    if not supervisor(a):raise HTTPException(403,'Supervisor permission required')
    row=lock(s,id)
    if status(row)!='active':raise HTTPException(409,'Session is no longer active')
    row.status='revoked';row.ended_at=time.time();row.resolution=data.resolution.strip()
    u=s.get(User,row.user_id)
    if u and u.tenant_id==row.tenant_id:notify(s,u,'A support supervisor ended your assistance session.')
    _audit(s,a,'assistance_terminated_by_supervisor',row.id);s.commit();return output(s,row)


def expire_due(s):
    """Expiry is enforced in authorized(); this additionally delivers the end notification once."""
    now=time.time()
    ids=s.scalars(select(Assistance.id).where(Assistance.status=='active',Assistance.expires_at<=now).limit(200)).all()
    for key in ids:
        changed=s.execute(update(Assistance).where(Assistance.id==key,Assistance.status=='active',Assistance.expires_at<=now).values(status='expired',ended_at=now,code_hash='')).rowcount
        if not changed:continue
        row=s.get(Assistance,key);u=s.get(User,row.user_id)
        if u and u.tenant_id==row.tenant_id:notify(s,u,'Your 24-hour account assistance session expired.')
        if row.admin_id:s.add(AdminAudit(admin_id=row.admin_id,action='assistance_expired',target=row.id))
    s.commit()


def start_expiry_worker():
    import threading, logging
    from main import SessionLocal
    if os.getenv('STAYSYNC_QA_ONLY')=='1' or os.getenv('ASSISTANCE_EXPIRY_WORKER','1')!='1':return
    def worker():
        while True:
            try:
                with SessionLocal() as s:expire_due(s)
            except Exception:logging.getLogger(__name__).exception('Assistance expiry notification failed')
            time.sleep(60)
    threading.Thread(target=worker,name='assistance-expiry',daemon=True).start()

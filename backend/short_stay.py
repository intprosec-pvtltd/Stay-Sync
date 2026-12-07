"""Opt-in dedicated short-stay rooms; guest credentials never authorize resident APIs."""
import hashlib, hmac, os, secrets, time
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import String, Text, Float, Boolean, select, update
from sqlalchemy.orm import Mapped, mapped_column, Session
from main import Base, User, Tenant, current, db, role, passwords, _platform_user_enabled
from v2_api import Room
from v3_api import meta, property_name, property_rows, audit, alert, safe_email
from platform_api import AdminUser, _requires_admin, _audit

router=APIRouter(prefix='/api/v3/short-stay',tags=['Short stay owner'])
integration=APIRouter(prefix='/api/short-stay',tags=['Short stay integration and guest'])
admin_router=APIRouter(prefix='/api/platform/short-stay',tags=['Short stay admin'])
ACTIVE=('approved','checked_in','checkout_requested')

def today(): return datetime.now(timezone(timedelta(hours=5,minutes=30))).date()
def digest(value): return hashlib.sha256(value.encode()).hexdigest()
def fail(code, detail): raise HTTPException(code,detail)

class Switch(Base):
    __tablename__='short_stay_switch'
    id:Mapped[int]=mapped_column(primary_key=True)
    enabled:Mapped[bool]=mapped_column(Boolean,default=False)

class Inventory(Base):
    __tablename__='short_stay_inventory'
    room_id:Mapped[int]=mapped_column(primary_key=True)
    tenant_id:Mapped[int]=mapped_column(index=True)
    property_id:Mapped[int]
    enabled:Mapped[bool]=mapped_column(Boolean,default=True)
    nightly:Mapped[int]
    weekly:Mapped[int]
    food_daily:Mapped[int]
    deposit:Mapped[int]
    capacity:Mapped[int]
    min_nights:Mapped[int]
    max_nights:Mapped[int]
    cleaning:Mapped[bool]=mapped_column(Boolean,default=False)

class Booking(Base):
    __tablename__='short_stay_bookings'
    id:Mapped[str]=mapped_column(String(32),primary_key=True)
    tenant_id:Mapped[int]=mapped_column(index=True)
    property_id:Mapped[int]
    room_id:Mapped[int]=mapped_column(index=True)
    room_name:Mapped[str]=mapped_column(String(50))
    property_name:Mapped[str]=mapped_column(String(160))
    name:Mapped[str]=mapped_column(String(120))
    email:Mapped[str]=mapped_column(String(160))
    phone:Mapped[str]=mapped_column(String(32))
    arrival:Mapped[str]=mapped_column(String(10))
    departure:Mapped[str]=mapped_column(String(10))
    guests:Mapped[int]
    food:Mapped[bool]
    nightly:Mapped[int]
    weekly:Mapped[int]
    food_daily:Mapped[int]
    deposit:Mapped[int]
    total:Mapped[int]
    paid:Mapped[int]=mapped_column(default=0)
    refunded:Mapped[int]=mapped_column(default=0)
    status:Mapped[str]=mapped_column(String(32),default='requested')
    created:Mapped[float]=mapped_column(Float,default=time.time)
    invitation_hash:Mapped[str]=mapped_column(String(64),default='')
    invitation_until:Mapped[float]=mapped_column(Float,default=0)
    password_hash:Mapped[str]=mapped_column(String(300),default='')
    session_hash:Mapped[str]=mapped_column(String(64),default='')
    session_until:Mapped[float]=mapped_column(Float,default=0)
    email_status:Mapped[str]=mapped_column(String(24),default='pending')
    extension:Mapped[str]=mapped_column(String(10),default='')
    checked_in:Mapped[float]=mapped_column(Float,default=0)
    checked_out:Mapped[float]=mapped_column(Float,default=0)
    rating:Mapped[int]=mapped_column(default=0)
    review:Mapped[str]=mapped_column(Text,default='')
    failed_logins:Mapped[int]=mapped_column(default=0)
    locked_until:Mapped[float]=mapped_column(Float,default=0)

class Night(Base):
    __tablename__='short_stay_reserved_nights'
    room_id:Mapped[int]=mapped_column(primary_key=True)
    day:Mapped[str]=mapped_column(String(10),primary_key=True)
    booking_id:Mapped[str]=mapped_column(String(32),index=True)

class Event(Base):
    __tablename__='short_stay_events'
    id:Mapped[int]=mapped_column(primary_key=True)
    booking_id:Mapped[str]=mapped_column(String(32),index=True)
    actor:Mapped[str]=mapped_column(String(80))
    action:Mapped[str]=mapped_column(String(80))
    detail:Mapped[str]=mapped_column(Text,default='')
    created:Mapped[float]=mapped_column(Float,default=time.time)

class InventoryInput(BaseModel):
    enabled:bool=True
    nightly:int=Field(gt=0,le=10000000,description='Paise per room/night')
    weekly:int=Field(default=0,ge=0,le=70000000)
    food_daily:int=Field(default=0,ge=0,le=10000000)
    deposit:int=Field(default=0,ge=0,le=10000000)
    capacity:int=Field(ge=1,le=100)
    min_nights:int=Field(default=1,ge=1,le=90)
    max_nights:int=Field(default=30,ge=1,le=90)

class RequestInput(BaseModel):
    room_id:int
    name:str=Field(min_length=2,max_length=120)
    email:str=Field(max_length=160)
    phone:str=Field(min_length=7,max_length=32,pattern=r'^\+?[0-9]{7,15}$')
    arrival:date
    departure:date
    guests:int=Field(default=1,ge=1,le=100)
    food:bool=False

class Action(BaseModel):
    action:Literal['approve','reject','cancel','no_show','check_in','check_out','payment','refund','approve_extension','reject_extension','invite']
    amount:int=Field(default=0,ge=0,le=1000000000)
    reference:str=Field(default='',max_length=200)
    response_note:str=Field(default='',max_length=500)

class Login(BaseModel):
    booking_id:str=Field(min_length=32,max_length=32)
    secret:str=Field(min_length=12,max_length=128)
    password:str=Field(default='',max_length=128)

class Extension(BaseModel):
    departure:date
class Review(BaseModel):
    rating:int=Field(ge=1,le=5)
    review:str=Field(default='',max_length=1000)


def enabled(s):
    row=s.get(Switch,1)
    return bool(row and row.enabled)
def require_enabled(s):
    if not enabled(s): fail(403,'Short stay is not enabled by the platform')
def lock_room(s,rid):
    # UPDATE obtains a write lock in SQLite and a row lock in PostgreSQL.
    if not s.execute(update(Room).where(Room.id==rid).values(name=Room.name)).rowcount: fail(404,'Room not found')
    return s.get(Room,rid)
def dedicated(s,rid):
    i=s.get(Inventory,rid)
    return bool(i and i.enabled)
def guard_monthly(s,tenant,name):
    if not name:return
    for r in s.scalars(select(Room).where(Room.tenant_id==tenant,Room.name==name).order_by(Room.id)):
        lock_room(s,r.id)
        if dedicated(s,r.id):fail(409,'Room is dedicated to short stays; disable short stay before monthly allocation')
def guard_room_change(s,rid):
    lock_room(s,rid)
    if dedicated(s,rid):fail(409,'Disable short stay before editing this room')
def occupied(s,r):
    return s.scalar(select(User.id).where(User.tenant_id==r.tenant_id,User.role=='resident',User.room==r.name).limit(1)) is not None

def event(s,b,actor,action,detail=''):
    s.add(Event(booking_id=b.id,actor=actor,action=action,detail=detail))

def owner_notice(s,b,title):
    for u in s.scalars(select(User).where(User.tenant_id==b.tenant_id,User.role=='owner')):
        if _platform_user_enabled(s,u.id):alert(s,u,title,'Open Short Stay Requests to review.','shortStay',user_id=u.id)
def price(n,guests,food,nightly,weekly,food_daily,deposit):
    weekly=min(weekly or nightly*7,nightly*7)
    return n//7*weekly+n%7*nightly+(n*guests*food_daily if food else 0)+deposit

def span(a,d):
    return (d-a).days

def available(s,i,a,d,ignore=None):
    if i.cleaning:return False
    for b in s.scalars(select(Booking).where(Booking.room_id==i.room_id,Booking.status.in_(ACTIVE))):
        if b.id==ignore:continue
        if b.status in ('checked_in','checkout_requested') and date.fromisoformat(b.departure)<=today():return False
        if b.arrival<d.isoformat() and b.departure>a.isoformat():return False
    return True

def dates(i,a,d):
    if a<today() or not i.min_nights<=span(a,d)<=i.max_nights or a>today()+timedelta(days=365):fail(422,'Invalid dates or duration')
def reserve(s,b,a,d):
    for n in range(span(a,d)):
        day=(a+timedelta(days=n)).isoformat()
        if s.get(Night,(b.room_id,day)):fail(409,'Room is already reserved')
        s.add(Night(room_id=b.room_id,day=day,booking_id=b.id))
    s.flush()
def release(s,b):
    for night in s.scalars(select(Night).where(Night.booking_id==b.id)):s.delete(night)

def out(b,private=True):
    keys='id property_id room_id room_name property_name arrival departure guests food total paid refunded deposit status email_status extension checked_in checked_out rating review'.split()
    if private:keys+=['name','email','phone']
    return {k:getattr(b,k) for k in keys}|{'balance':max(0,b.total-b.paid) if b.status not in ('completed','cancelled','no_show','rejected') else 0,'overdue':b.status in ('checked_in','checkout_requested') and b.departure<=today().isoformat()}

def inventory_out(i,r,p):
    return {k:getattr(i,k) for k in ('room_id','property_id','enabled','nightly','weekly','food_daily','deposit','capacity','min_nights','max_nights','cleaning')}|{'room_name':r.name,'property_name':p}

@router.get('/rooms')
def rooms(u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner'); result=[]
    for r in s.scalars(select(Room).where(Room.tenant_id==u.tenant_id)):
        pid=int(meta(s,u.tenant_id,'room_meta',r.id).get('property_id',0)); i=s.get(Inventory,r.id)
        result.append({'room_id':r.id,'room_name':r.name,'property_id':pid,'property_name':property_name(s,u,pid),'beds':r.beds,'monthly_occupied':occupied(s,r),'settings':inventory_out(i,r,property_name(s,u,pid)) if i else None})
    return {'platform_enabled':enabled(s),'rooms':result}

@router.put('/rooms/{rid}')
def configure(rid:int,data:InventoryInput,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner');r=lock_room(s,rid)
    if r.tenant_id!=u.tenant_id:fail(404,'Room not found')
    i=s.get(Inventory,rid)
    if data.enabled:
        require_enabled(s)
        if occupied(s,r):fail(409,'Monthly residents already occupy this room')
        if data.capacity>r.beds or data.min_nights>data.max_nights:fail(422,'Invalid capacity or stay limits')
    elif i and (i.cleaning or s.scalar(select(Booking.id).where(Booking.room_id==rid,Booking.status.in_(ACTIVE)).limit(1))):fail(409,'Finish reservations and cleaning first')
    pid=int(meta(s,u.tenant_id,'room_meta',r.id).get('property_id',0))
    if not i:i=Inventory(room_id=rid,tenant_id=u.tenant_id,property_id=pid);s.add(i)
    i.property_id=pid
    for k,v in data.model_dump().items():setattr(i,k,v)
    audit(s,u,'short_stay_inventory',{'room_id':rid,'enabled':data.enabled});s.commit()
    return inventory_out(i,r,property_name(s,u,pid))

@router.post('/rooms/{rid}/ready')
def ready(rid:int,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner');r=lock_room(s,rid);i=s.get(Inventory,rid)
    if not i or r.tenant_id!=u.tenant_id:fail(404,'Room not found')
    i.cleaning=False;audit(s,u,'short_stay_room_ready',{'room_id':rid});s.commit();return {'ok':True}

def bridge(secret:str|None=Header(None,alias='X-Short-Stay-Key')):
    expected=os.getenv('SHORT_STAY_INTEGRATION_KEY','')
    if len(expected)<32 or not secret or not hmac.compare_digest(secret,expected):fail(403,'Integration unavailable')

@integration.get('/availability',dependencies=[Depends(bridge)])
def discover(arrival:date,departure:date,guests:int=1,food:bool=False,s:Session=Depends(db)):
    require_enabled(s)
    if not 1<=guests<=100 or arrival<today() or not 1<=span(arrival,departure)<=90:fail(422,'Invalid search')
    result=[]
    for i in s.scalars(select(Inventory).where(Inventory.enabled==True,Inventory.capacity>=guests).limit(500)):
        r=s.get(Room,i.room_id)
        if not r or occupied(s,r) or not i.min_nights<=span(arrival,departure)<=i.max_nights or not available(s,i,arrival,departure):continue
        owner=s.scalar(select(User).where(User.tenant_id==i.tenant_id,User.role=='owner').limit(1))
        if owner and _platform_user_enabled(s,owner.id):
            p=next((p for p in property_rows(s,owner) if p['id']==i.property_id and not p.get('archived')),None)
            if p:result.append(inventory_out(i,r,p['name'])|{'tenant_id':i.tenant_id,'city':p.get('city',''),'address':p.get('address',''),'total':price(span(arrival,departure),guests,food,i.nightly,i.weekly,i.food_daily,i.deposit)})
    return result

def create(s,data):
    require_enabled(s);r=lock_room(s,data.room_id);i=s.get(Inventory,r.id)
    if not i or not i.enabled:fail(404,'Short stay room not found')
    dates(i,data.arrival,data.departure)
    if data.guests>i.capacity or occupied(s,r) or not available(s,i,data.arrival,data.departure):fail(409,'Room unavailable')
    u=s.scalar(select(User).where(User.tenant_id==r.tenant_id,User.role=='owner').limit(1))
    if not u or not _platform_user_enabled(s,u.id):fail(409,'Owner unavailable')
    b=Booking(id=secrets.token_hex(16),tenant_id=r.tenant_id,property_id=i.property_id,room_id=r.id,room_name=r.name,property_name=property_name(s,u,i.property_id),name=data.name.strip(),email=safe_email(data.email),phone=data.phone,arrival=data.arrival.isoformat(),departure=data.departure.isoformat(),guests=data.guests,food=data.food,nightly=i.nightly,weekly=i.weekly,food_daily=i.food_daily,deposit=i.deposit,total=price(span(data.arrival,data.departure),data.guests,data.food,i.nightly,i.weekly,i.food_daily,i.deposit))
    s.add(b);s.flush();event(s,b,'explore','requested');alert(s,u,'Short stay request','A new short stay booking requires review.','shortStay',user_id=u.id);s.commit();return out(b)

@integration.post('/requests',dependencies=[Depends(bridge)],status_code=201)
def request_booking(data:RequestInput,s:Session=Depends(db)):return create(s,data)
@router.get('/bookings')
def bookings(u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner');return [decision_out(s,b) for b in s.scalars(select(Booking).where(Booking.tenant_id==u.tenant_id).order_by(Booking.created.desc()).limit(500))]

def decision_note(s,b):
    e=s.scalar(select(Event).where(Event.booking_id==b.id,Event.action.in_(['approve','reject'])).order_by(Event.id.desc()).limit(1))
    return e.detail if e else ''

def decision_out(s,b,private=True):
    return out(b,private)|{'response_note':decision_note(s,b)}

@router.get('/bookings/{bid}/availability')
def check_booking_availability(bid:str,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner');b=s.get(Booking,bid)
    if not b or b.tenant_id!=u.tenant_id:fail(404,'Booking not found')
    r=s.get(Room,b.room_id);i=s.get(Inventory,b.room_id)
    start=date.fromisoformat(b.arrival);end=date.fromisoformat(b.departure)
    reason='Available for the requested dates'
    if b.status!='requested':reason='Request has already been processed'
    elif not enabled(s):reason='Short stay is disabled by Platform Admin'
    elif not r or not i or not i.enabled or r.tenant_id!=u.tenant_id:reason='Room is not enabled for short stays'
    elif occupied(s,r):reason='Room occupied by monthly resident'
    elif start<today() or start>today()+timedelta(days=365) or not i.min_nights<=span(start,end)<=i.max_nights:reason='Requested dates are outside current stay limits'
    elif b.guests>i.capacity:reason='Guest count exceeds room capacity'
    elif not available(s,i,start,end):reason='Room reserved or not ready'
    return {'available':reason=='Available for the requested dates','reason':reason,'room_id':b.room_id,'room_name':b.room_name,'arrival':b.arrival,'departure':b.departure,'guests':b.guests,'food':b.food,'total':b.total,'deposit':b.deposit}

def send_invite(s,b):
    token=secrets.token_urlsafe(32);b.invitation_hash=digest(token);b.invitation_until=time.time()+86400;b.email_status='pending';s.commit()
    try:
        from v3_api import send_recovery_email
        send_recovery_email(b.email,token,subject='Stay Sync Manage guest invitation',body=f'Your short stay at {b.property_name} is approved. Booking ID: {b.id}. Open Stay Sync Manage, choose Guest sign in, enter this booking ID and activation code: {token}. Set your own password. Code expires in 24 hours. Arrival {b.arrival}; departure {b.departure}. Total INR {b.total/100:.2f} (including deposit INR {b.deposit/100:.2f}). Owner response: {decision_note(s,b) or "Approved"}. Never share the code.')
        b.email_status='accepted'
    except Exception:b.email_status='failed';b.invitation_hash='';b.invitation_until=0
    s.commit()

def send_rejection(s,b):
    # No credentials are generated for rejected requests. The decision is already
    # committed and remains available to the Explore bridge even if email fails.
    try:
        from v3_api import send_recovery_email
        send_recovery_email(b.email,'',subject='Stay Sync Manage short stay request declined',body=f'Your short stay request at {b.property_name} for {b.arrival} to {b.departure} was declined. Booking ID: {b.id}. Owner response: {decision_note(s,b) or "Accommodation unavailable"}. No reservation has been confirmed.')
        b.email_status='accepted'
    except Exception:b.email_status='failed'
    s.commit()

@router.post('/bookings/{bid}/action')
def act(bid:str,data:Action,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner');b=s.get(Booking,bid)
    if not b or b.tenant_id!=u.tenant_id:fail(404,'Booking not found')
    r=lock_room(s,b.room_id);s.refresh(b);i=s.get(Inventory,r.id);a=data.action
    start=date.fromisoformat(b.arrival);end=date.fromisoformat(b.departure)
    if a=='approve' and b.status=='requested':
        require_enabled(s)
        if not i or not i.enabled or occupied(s,r):fail(409,'Room unavailable')
        dates(i,start,end)
        if b.guests>i.capacity or not available(s,i,start,end):fail(409,'Room unavailable')
        reserve(s,b,start,end);b.status='approved'
    elif a=='invite' and b.status in ACTIVE and not b.password_hash:pass
    elif a=='reject' and b.status=='requested':b.status='rejected'
    elif a in ('cancel','no_show') and b.status in ('requested','approved'):
        if a=='no_show' and today()<start:fail(409,'Arrival date not reached')
        release(s,b);b.status='cancelled' if a=='cancel' else 'no_show';b.invitation_hash='';b.session_hash=''
    elif a=='check_in' and b.status=='approved':
        if not start<=today()<end or i.cleaning or occupied(s,r) or not available(s,i,start,end,b.id):fail(409,'Room not ready or outside booking dates')
        b.status='checked_in';b.checked_in=time.time()
    elif a=='check_out' and b.status in ('checked_in','checkout_requested'):
        if b.paid-b.refunded<b.total:fail(409,'Settle outstanding charges first')
        release(s,b);b.status='completed';b.checked_out=time.time();i.cleaning=True
    elif a=='payment' and b.status in ACTIVE and 0<data.amount<=b.total-b.paid+b.refunded and data.reference.strip():
        if s.scalar(select(Event.id).where(Event.booking_id==b.id,Event.action=='payment',Event.detail==f'{data.amount} paise; {data.reference}').limit(1)):fail(409,'Payment already recorded')
        b.paid+=data.amount
    elif a=='refund' and b.status in ('completed','cancelled','no_show','rejected') and 0<data.amount<=b.paid-b.refunded and data.reference.strip():
        if b.status=='completed' and b.refunded+data.amount>b.deposit:fail(409,'Refund exceeds deposit; adjustments need review')
        if s.scalar(select(Event.id).where(Event.booking_id==b.id,Event.action=='refund',Event.detail==f'{data.amount} paise; {data.reference}').limit(1)):fail(409,'Refund already recorded')
        b.refunded+=data.amount
    elif a=='approve_extension' and b.status=='checked_in' and b.extension:
        new=date.fromisoformat(b.extension)
        if end<today() or not end<new or span(start,new)>i.max_nights or not available(s,i,end,new,b.id):fail(409,'Extension unavailable')
        reserve(s,b,end,new);b.departure=new.isoformat();b.total=max(b.total,price(span(start,new),b.guests,b.food,b.nightly,b.weekly,b.food_daily,b.deposit));b.extension=''
    elif a=='reject_extension' and b.extension:b.extension=''
    else:fail(409,'Action is not permitted in this booking state')
    event(s,b,f'owner:{u.id}',a,f'{data.amount} paise; {data.reference}' if a in ('payment','refund') else data.response_note.strip() if a in ('approve','reject') else '')
    audit(s,u,'short_stay_'+a,{'booking_id':b.id});s.commit()
    if a in ('approve','invite'):send_invite(s,b)
    elif a=='reject':send_rejection(s,b)
    return decision_out(s,b)

@integration.post('/guest/login')
def login(data:Login,s:Session=Depends(db)):
    b=s.get(Booking,data.booking_id)
    if not b:fail(401,'Invalid guest credentials')
    lock_room(s,b.room_id);s.refresh(b)
    if b.status not in (*ACTIVE,'completed'):fail(401,'Invalid guest credentials')
    if b.locked_until>time.time():fail(429,'Too many attempts; retry in 15 minutes')
    valid=passwords.verify(data.secret,b.password_hash) if b.password_hash else bool(b.invitation_hash and b.invitation_until>=time.time() and hmac.compare_digest(b.invitation_hash,digest(data.secret)) and len(data.password)>=12)
    if not valid:
        b.failed_logins+=1
        if b.failed_logins>=5:b.locked_until=time.time()+900;b.failed_logins=0
        s.commit();fail(401,'Invalid guest credentials or expired invitation')
    b.failed_logins=0;b.locked_until=0
    if not b.password_hash:
        b.password_hash=passwords.hash(data.password);b.invitation_hash='';b.invitation_until=0
    token=secrets.token_urlsafe(32);b.session_hash=digest(token);b.session_until=time.time()+86400;s.commit();return {'token':token,'booking':out(b)}

def guest(s,authorization):
    if not authorization or not authorization.startswith('Bearer '):fail(401,'Guest login required')
    b=s.scalar(select(Booking).where(Booking.session_hash==digest(authorization[7:]),Booking.session_until>time.time()))
    if not b or b.status not in (*ACTIVE,'completed'):fail(401,'Invalid guest session')
    return b
@integration.get('/guest/booking')
def guest_booking(authorization:str|None=Header(None),s:Session=Depends(db)):return out(guest(s,authorization))
@integration.post('/guest/logout')
def guest_logout(authorization:str|None=Header(None),s:Session=Depends(db)):
    b=guest(s,authorization);b.session_hash='';b.session_until=0;s.commit();return {'ok':True}
@integration.post('/guest/checkout')
def guest_checkout(authorization:str|None=Header(None),s:Session=Depends(db)):
    b=guest(s,authorization);lock_room(s,b.room_id);s.refresh(b)
    if b.status!='checked_in':fail(409,'Not checked in')
    b.status='checkout_requested';event(s,b,'guest','checkout_requested');owner_notice(s,b,'Guest check-out requested');s.commit();return out(b)
@integration.post('/guest/extension')
def guest_extension(data:Extension,authorization:str|None=Header(None),s:Session=Depends(db)):
    b=guest(s,authorization);lock_room(s,b.room_id);s.refresh(b);i=s.get(Inventory,b.room_id)
    if b.status!='checked_in' or data.departure<=date.fromisoformat(b.departure) or span(date.fromisoformat(b.arrival),data.departure)>i.max_nights:fail(409,'Invalid extension')
    b.extension=data.departure.isoformat();event(s,b,'guest','extension_requested');owner_notice(s,b,'Guest extension requested');s.commit();return out(b)
@integration.post('/guest/review')
def guest_review(data:Review,authorization:str|None=Header(None),s:Session=Depends(db)):
    b=guest(s,authorization)
    if b.status!='completed':fail(409,'Complete stay first')
    b.rating=data.rating;b.review=data.review;event(s,b,'guest','review');s.commit();return out(b)

class Toggle(BaseModel):enabled:bool
@admin_router.get('')
def admin_list(admin:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    return {'enabled':enabled(s),'bookings':[out(b,False)|{'tenant_id':b.tenant_id} for b in s.scalars(select(Booking).order_by(Booking.created.desc()).limit(1000))]}
@admin_router.put('/settings')
def toggle(data:Toggle,admin:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    row=s.get(Switch,1)
    if not row:row=Switch(id=1,enabled=data.enabled);s.add(row)
    else:row.enabled=data.enabled
    _audit(s,admin,'short_stay_toggle',str(data.enabled));s.commit();return {'enabled':data.enabled}

@integration.get('/requests/{bid}',dependencies=[Depends(bridge)])
def bridge_status(bid:str,s:Session=Depends(db)):
    b=s.get(Booking,bid)
    if not b:fail(404,'Booking not found')
    return decision_out(s,b,False)

@router.get('/bookings/{bid}/activity')
def activity(bid:str,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner');b=s.get(Booking,bid)
    if not b or b.tenant_id!=u.tenant_id:fail(404,'Booking not found')
    return [dict(action=e.action,actor=e.actor,detail=e.detail,created=e.created) for e in s.scalars(select(Event).where(Event.booking_id==bid).order_by(Event.id))]

class ServiceMessage(Base):
    __tablename__='short_stay_service_messages'
    id:Mapped[int]=mapped_column(primary_key=True)
    booking_id:Mapped[str]=mapped_column(String(32),index=True)
    sender:Mapped[str]=mapped_column(String(10))
    body:Mapped[str]=mapped_column(Text)
    created:Mapped[float]=mapped_column(Float,default=time.time)
class Message(BaseModel):
    body:str=Field(min_length=2,max_length=2000)
def messages(s,b):
    return [dict(id=m.id,sender=m.sender,body=m.body,created=m.created) for m in s.scalars(select(ServiceMessage).where(ServiceMessage.booking_id==b.id).order_by(ServiceMessage.id.desc()).limit(100))][::-1]
def active_stay(b):
    if b.status not in ('checked_in','checkout_requested') or not b.arrival<=today().isoformat()<b.departure:fail(403,'PG services are available during the authorized stay only')
@integration.get('/guest/services')
def services(authorization:str|None=Header(None),s:Session=Depends(db)):
    b=guest(s,authorization);active_stay(b)
    from v3_api import Document
    from v2_api import Facility, Meal
    meals=[]
    if b.food:
        meals=[{k:d.payload.get(k,'') for k in ('day','breakfast','lunch','dinner')} for d in s.scalars(select(Document).where(Document.tenant_id==b.tenant_id,Document.kind=='property_meal')) if d.payload.get('property_id',0)==b.property_id]
        if b.property_id==0 and not meals:meals=[dict(day=m.day,breakfast=m.breakfast,lunch=m.lunch,dinner=m.dinner) for m in s.scalars(select(Meal).where(Meal.tenant_id==b.tenant_id))]
    facilities=[dict(title=f.title,status=f.status,details=f.details) for f in s.scalars(select(Facility).where(Facility.tenant_id==b.tenant_id)) if meta(s,b.tenant_id,'facility_meta',f.id).get('property_id',0)==b.property_id]
    return {'meals':meals,'facilities':facilities,'messages':messages(s,b)}
@integration.post('/guest/services')
def guest_message(data:Message,authorization:str|None=Header(None),s:Session=Depends(db)):
    b=guest(s,authorization);lock_room(s,b.room_id);s.refresh(b);active_stay(b)
    s.add(ServiceMessage(booking_id=b.id,sender='guest',body=data.body.strip()));event(s,b,'guest','service_message');owner_notice(s,b,'New guest service request');s.commit();return {'ok':True}
@router.get('/bookings/{bid}/messages')
def owner_messages(bid:str,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner');b=s.get(Booking,bid)
    if not b or b.tenant_id!=u.tenant_id:fail(404,'Booking not found')
    return messages(s,b)
@router.post('/bookings/{bid}/messages')
def owner_message(bid:str,data:Message,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner');b=s.get(Booking,bid)
    if not b or b.tenant_id!=u.tenant_id:fail(404,'Booking not found')
    lock_room(s,b.room_id);s.refresh(b);active_stay(b)
    s.add(ServiceMessage(booking_id=b.id,sender='owner',body=data.body.strip()));event(s,b,f'owner:{u.id}','service_reply');s.commit();return {'ok':True}

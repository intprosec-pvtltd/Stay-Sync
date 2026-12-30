"""Property-priced vacant-bed short stays; legacy room settings remain compatible; guest credentials never authorize resident APIs."""
import hashlib, hmac, os, secrets, time, json
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import String, Text, Float, Boolean, select, update
from sqlalchemy.orm import Mapped, mapped_column, Session, object_session
from sqlalchemy.exc import IntegrityError
from short_stay_capacity import free_beds, quote, extension_charge
from main import Base, User, Tenant, current, db, role, passwords, _platform_user_enabled
from v2_api import Room
from v3_api import meta, put, property_exists, property_name, property_rows, audit, alert, safe_email
from platform_api import AdminUser, _requires_admin, _audit
from short_stay_policy import settlement, refund_allowed, temporary_access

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
    enabled:Mapped[bool]=mapped_column(Boolean,default=True)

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

class ExploreRequestKey(Base):
    __tablename__='short_stay_explore_requests'
    request_key:Mapped[str]=mapped_column(String(36),primary_key=True)
    fingerprint:Mapped[str]=mapped_column(String(64))
    booking_id:Mapped[str]=mapped_column(String(32),unique=True,index=True)

class RoomSharing(Base):
    __tablename__='short_stay_room_sharing'
    room_id:Mapped[int]=mapped_column(primary_key=True)
    shared:Mapped[bool]=mapped_column(Boolean,default=False)
    dirty_beds:Mapped[int]=mapped_column(default=0)

class BookingSharing(Base):
    __tablename__='short_stay_booking_sharing'
    booking_id:Mapped[str]=mapped_column(String(32),primary_key=True)
    shared:Mapped[bool]=mapped_column(Boolean,default=False)

class MealUpgrade(Base):
    __tablename__='short_stay_meal_upgrades'
    booking_id:Mapped[str]=mapped_column(String(32),primary_key=True)
    start:Mapped[str]=mapped_column(String(10))
    end:Mapped[str]=mapped_column(String(10))
    amount:Mapped[int]
    status:Mapped[str]=mapped_column(String(20),default='pending')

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
    shared:bool|None=None
    nightly:int=Field(gt=0,le=10000000,description='Paise per bed/night when shared; otherwise per room/night')
    weekly:int=Field(default=0,ge=0,le=70000000)
    food_daily:int=Field(default=0,ge=0,le=10000000)
    deposit:int=Field(default=0,ge=0,le=10000000)
    capacity:int=Field(ge=1,le=100)
    min_nights:int=Field(default=1,ge=1,le=90)
    max_nights:int=Field(default=30,ge=1,le=90)

class PropertyRatesInput(BaseModel):
    enabled:bool=True
    nightly:int=Field(gt=0,le=10000000)
    food_daily:int=Field(default=0,ge=0,le=10000000)
    deposit:int=Field(default=0,ge=0,le=10000000)
    min_nights:int=Field(default=1,ge=1,le=90)
    max_nights:int=Field(default=30,ge=1,le=90)

def room_property(s,r):
    return int(meta(s,r.tenant_id,'room_meta',r.id).get('property_id',0))

def property_rates(s,tid,pid):
    return meta(s,tid,'short_stay_rates',pid)

def automatic(s,r):
    return bool(property_rates(s,r.tenant_id,room_property(s,r)))

def effective_inventory(s,r,*,persist=False):
    """No room setup is needed. Persist only when a booking needs an inventory
    row for its existing lifecycle/cleaning operations; GETs never write."""
    old=s.get(Inventory,r.id)
    pid=room_property(s,r)
    rate=property_rates(s,r.tenant_id,pid)
    if not rate:return old
    values=dict(room_id=r.id,tenant_id=r.tenant_id,property_id=pid,
        enabled=bool(rate['enabled']),nightly=rate['nightly'],weekly=rate['nightly']*7,
        food_daily=rate['food_daily'],deposit=rate['deposit'],capacity=r.beds,
        min_nights=rate['min_nights'],max_nights=rate['max_nights'],
        cleaning=bool(old and old.cleaning))
    if not persist:return Inventory(**values)
    if old is None:
        old=Inventory(**values);s.add(old)
    else:
        for k,v in values.items():setattr(old,k,v)
    if not room_sharing(s,r.id):s.add(RoomSharing(room_id=r.id,shared=True,dirty_beds=0))
    s.flush()
    return old

class RequestInput(BaseModel):
    room_id:int
    name:str=Field(min_length=2,max_length=120)
    email:str=Field(max_length=160)
    phone:str=Field(min_length=7,max_length=32,pattern=r'^\+?[0-9]{7,15}$')
    arrival:date
    departure:date
    guests:int=Field(default=1,ge=1,le=100)
    food:bool=False
    booking_mode:Literal['per_bed','private_room']|None=None

class ExploreRequest(RequestInput):
    request_key:str=Field(pattern=r'^[a-f0-9-]{36}$')
    expected_total:int=Field(ge=0)
    tenant_id:int|None=None
    property_id:int|None=None

class Action(BaseModel):
    action:Literal['approve','reject','cancel','no_show','check_in','check_out','payment','refund','cancellation_refund','approve_extension','reject_extension','invite','reset_guest_access','approve_meals','reject_meals']
    amount:int=Field(default=0,ge=0,le=1000000000)
    reference:str=Field(default='',max_length=200)
    response_note:str=Field(default='',max_length=500)

class Login(BaseModel):
    booking_id:str=Field(min_length=32,max_length=32)
    secret:str=Field(min_length=8,max_length=128)
    password:str=Field(default='',max_length=128)
    mode:Literal['activate','signin']|None=None

    @field_validator('booking_id', mode='before')
    @classmethod
    def normalize_id(cls, value):
        return ''.join(value.split()).lower() if isinstance(value,str) else value

class Extension(BaseModel):
    departure:date
class Review(BaseModel):
    rating:int=Field(ge=1,le=5)
    review:str=Field(default='',max_length=1000)


def enabled(s):
    # Short stay is a standard platform feature, not an administrator opt-in.
    # Legacy switch rows are intentionally ignored; room-level availability still applies.
    return True
def require_enabled(s):
    if not enabled(s): fail(403,'Short stay is not enabled by the platform')
def lock_room(s,rid):
    # UPDATE obtains a write lock in SQLite and a row lock in PostgreSQL.
    if not s.execute(update(Room).where(Room.id==rid).values(name=Room.name)).rowcount: fail(404,'Room not found')
    return s.get(Room,rid)
def dedicated(s,rid):
    r=s.get(Room,rid)
    i=s.get(Inventory,rid)
    return bool(r and not automatic(s,r) and i and i.enabled)

def monthly_count(s,r,exclude=None):
    pid=room_property(s,r)
    return sum(int(meta(s,r.tenant_id,'resident_meta',u.id).get('property_id',0))==pid
               for u in s.scalars(select(User).where(User.tenant_id==r.tenant_id,
                   User.role=='resident',User.room==r.name)) if u.id!=exclude)

def guard_monthly(s,tenant,name,property_id=None,exclude=None,additional=1):
    if not name:return
    for r in s.scalars(select(Room).where(Room.tenant_id==tenant,Room.name==name).order_by(Room.id)):
        if property_id is not None and room_property(s,r)!=property_id:continue
        r=lock_room(s,r.id)
        if dedicated(s,r.id):fail(409,'Room is dedicated to short stays; set a property rate to share vacant beds')
        i=effective_inventory(s,r)
        if not i:continue
        # A monthly allocation has no end date: protect every already confirmed
        # future reservation, including overdue arrivals and cleaning capacity.
        end=max([today()+timedelta(days=1)]+[date.fromisoformat(d) for d in s.scalars(
            select(Booking.departure).where(Booking.room_id==r.id,Booking.status.in_(ACTIVE)))])
        if free_places(s,i,today(),end,exclude_resident=exclude)<additional:
            fail(409,'No bed is available without conflicting with an existing short stay')

def guard_room_change(s,rid):
    r=lock_room(s,rid)
    i=s.get(Inventory,rid);mode=room_sharing(s,rid)
    if dedicated(s,rid) or (i and i.cleaning) or (mode and mode.dirty_beds) or s.scalar(
        select(Booking.id).where(Booking.room_id==rid,Booking.status.in_(ACTIVE)).limit(1)):
        fail(409,'Finish active reservations and cleaning before changing this room')

def occupied(s,r):
    return monthly_count(s,r)>0

def event(s,b,actor,action,detail=''):
    s.add(Event(booking_id=b.id,actor=actor,action=action,detail=detail))

def owner_notice(s,b,title):
    for u in s.scalars(select(User).where(User.tenant_id==b.tenant_id,User.role=='owner')):
        if _platform_user_enabled(s,u.id):alert(s,u,title,'Open Short Stay Requests to review.','shortStay',user_id=u.id,entity_id=b.id)
def price(n,guests,food,nightly,weekly,food_daily,deposit):
    weekly=min(weekly or nightly*7,nightly*7)
    return n//7*weekly+n%7*nightly+(n*guests*food_daily if food else 0)+deposit

def span(a,d):
    return (d-a).days

def room_sharing(s,rid):
    return s.get(RoomSharing,rid)
def shared_room(s,rid):
    r=s.get(Room,rid)
    if r and automatic(s,r):return True
    row=room_sharing(s,rid)
    if row is not None:return bool(row.shared)
    i=s.get(Inventory,rid)
    # An unconfigured legacy inventory defaults to individual beds. Each
    # legacy booking retains its own room-wide snapshot, and still blocks all
    # beds on overlapping nights; it does not force new, non-overlapping
    # reservations into room-wide mode.
    return bool(i and i.capacity>1)
def shared_booking(s,b):
    row=s.get(BookingSharing,b.id);return bool(row and row.shared)
def free_places(s,i,a,d,ignore=None,exclude_resident=None):
    if i.cleaning:return 0
    mode=room_sharing(s,i.room_id)
    dirty=mode.dirty_beds if mode else 0
    r=s.get(Room,i.room_id)
    if r:dirty+=monthly_count(s,r,exclude_resident)
    rows=[]
    for b in s.scalars(select(Booking).where(Booking.room_id==i.room_id,Booking.status.in_(ACTIVE))):
        if b.id==ignore:continue
        rows.append((date.fromisoformat(b.arrival),date.fromisoformat(b.departure),b.guests,shared_booking(s,b),b.status in ('checked_in','checkout_requested') and date.fromisoformat(b.departure)<=today()))
    return free_beds(i.capacity,a,d,rows,dirty,today())
def available(s,i,a,d,ignore=None,guests=1,shared=None):
    shared=shared_room(s,i.room_id) if shared is None else shared
    return free_places(s,i,a,d,ignore)>=(guests if shared else i.capacity)
def quote_room(s,i,n,guests,food):
    return quote(n,guests,food,i.nightly,i.weekly,i.food_daily,i.deposit,shared_room(s,i.room_id))

def dates(i,a,d):
    if a<today() or not i.min_nights<=span(a,d)<=i.max_nights or a>today()+timedelta(days=365):fail(422,'Invalid dates or duration')
def reserve(s,b,a,d):
    if shared_booking(s,b):return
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
    s=object_session(b);meal=s.get(MealUpgrade,b.id) if s else None
    is_shared=shared_booking(s,b) if s else False
    inventory=s.get(Inventory,b.room_id) if s and b.room_id>0 else None
    extra={'shared':is_shared,'booking_mode':'per_bed' if is_shared else 'private_room','reserved_beds':b.guests if is_shared else (inventory.capacity if inventory and b.status in (*ACTIVE,'requested') else None),'daily_rate':b.nightly,'meal_daily':b.food_daily,'meal_upgrade':{'status':meal.status,'start':meal.start,'end':meal.end,'amount':meal.amount} if meal else None,'deposit_due':max(0,b.deposit-b.paid+b.refunded) if b.status in ACTIVE else 0}
    if b.extension and b.status=='checked_in' and b.extension>b.departure:
        extra['extension_amount']=extension_charge(span(date.fromisoformat(b.arrival),date.fromisoformat(b.departure)),span(date.fromisoformat(b.arrival),date.fromisoformat(b.extension)),b.guests,b.food,b.nightly,b.weekly,b.food_daily,extra['shared'],bool(meal and meal.status=='approved'))
    if private:extra['guest_activated']=bool(b.password_hash)
    return {k:getattr(b,k) for k in keys}|extra|{**settlement(b.status,b.total,b.paid,b.refunded,b.deposit),'overdue':b.status in ('checked_in','checkout_requested') and b.departure<=today().isoformat()}

def inventory_out(i,r,p,s=None):
    s=s or object_session(i);mode=room_sharing(s,i.room_id)
    return {k:getattr(i,k) for k in ('room_id','property_id','enabled','nightly','weekly','food_daily','deposit','capacity','min_nights','max_nights','cleaning')}|{'room_name':r.name,'property_name':p,'weekly':min(i.weekly or i.nightly*7,i.nightly*7),'shared':shared_room(s,i.room_id),'dirty_beds':mode.dirty_beds if mode else 0,'cleaning':bool(i.cleaning or (mode and mode.dirty_beds))}

@router.get('/rooms')
def rooms(u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner'); result=[]
    properties=[p for p in property_rows(s,u) if not p.get('archived')]
    names={p['id']:p['name'] for p in properties}
    for r in s.scalars(select(Room).where(Room.tenant_id==u.tenant_id).order_by(Room.id)):
        pid=room_property(s,r)
        if pid not in names:continue
        i=effective_inventory(s,r)
        count=monthly_count(s,r)
        result.append({'room_id':r.id,'room_name':r.name,'property_id':pid,'property_name':names[pid],
            'beds':r.beds,'monthly_occupied':bool(count),'monthly_occupied_beds':count,
            'automatic':automatic(s,r),'settings':(inventory_out(i,r,names[pid],s)|{
            'available_beds_today':free_places(s,i,today(),today()+timedelta(days=1)) if i.enabled and (automatic(s,r) or not count) else 0}) if i else None})
    rates=[{'property_id':p['id'],'property_name':p['name'],'settings':property_rates(s,u.tenant_id,p['id']) or None} for p in properties]
    return {'platform_enabled':enabled(s),'rooms':result,'properties':rates}

@router.put('/properties/{pid}/rates')
def set_property_rates(pid:int,data:PropertyRatesInput,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner');property_exists(s,u,pid,lock=True)
    if data.min_nights>data.max_nights:fail(422,'Invalid stay limits')
    for r in s.scalars(select(Room).where(Room.tenant_id==u.tenant_id).order_by(Room.id)):
        if room_property(s,r)==pid:lock_room(s,r.id)
    put(s,u.tenant_id,'short_stay_rates',pid,data.model_dump())
    audit(s,u,'short_stay_property_rates',{'property_id':pid,'enabled':data.enabled})
    s.commit()
    return {'property_id':pid,'settings':data.model_dump()}

@router.put('/rooms/{rid}')
def configure(rid:int,data:InventoryInput,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner');r=lock_room(s,rid)
    if r.tenant_id!=u.tenant_id:fail(404,'Room not found')
    if automatic(s,r):fail(409,'Edit short-stay rates for this property instead')
    i=s.get(Inventory,rid)
    if data.enabled:
        require_enabled(s)
        if occupied(s,r):fail(409,'Monthly residents already occupy this room')
        if data.capacity>r.beds or data.min_nights>data.max_nights:fail(422,'Invalid capacity or stay limits')
    elif i and (i.cleaning or s.scalar(select(Booking.id).where(Booking.room_id==rid,Booking.status.in_(ACTIVE)).limit(1))):fail(409,'Finish reservations and cleaning first')
    pid=int(meta(s,u.tenant_id,'room_meta',r.id).get('property_id',0))
    mode=room_sharing(s,rid)
    desired=data.shared if data.shared is not None else (mode.shared if mode else data.capacity>1)
    previous_mode=shared_room(s,rid) if i else desired
    if (desired!=previous_mode or (i is not None and data.capacity!=i.capacity)) and s.scalar(select(Booking.id).where(Booking.room_id==rid,Booking.status.in_((*ACTIVE,'requested'))).limit(1)):
        fail(409,'Finish existing requests and stays before changing booking mode or capacity')
    if mode and mode.dirty_beds and (not data.enabled or desired!=mode.shared):fail(409,'Mark beds cleaned first')
    if not mode:mode=RoomSharing(room_id=rid,shared=desired,dirty_beds=0);s.add(mode)
    else:mode.shared=desired
    if not i:i=Inventory(room_id=rid,tenant_id=u.tenant_id,property_id=pid);s.add(i)
    i.property_id=pid
    for k,v in data.model_dump(exclude={'shared'}).items():setattr(i,k,v)
    if data.enabled:i.weekly=i.nightly*7
    audit(s,u,'short_stay_inventory',{'room_id':rid,'enabled':data.enabled});s.commit()
    return inventory_out(i,r,property_name(s,u,pid))

@router.post('/rooms/{rid}/ready')
def ready(rid:int,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner');r=lock_room(s,rid)
    if r.tenant_id!=u.tenant_id:fail(404,'Room not found')
    i=effective_inventory(s,r,persist=True)
    if not i:fail(404,'Room not found')
    i.cleaning=False
    mode=room_sharing(s,rid)
    if mode:mode.dirty_beds=0
    audit(s,u,'short_stay_room_ready',{'room_id':rid});s.commit();return {'ok':True}

def bridge(secret:str|None=Header(None,alias='X-Short-Stay-Key')):
    expected=os.getenv('SHORT_STAY_INTEGRATION_KEY','')
    if len(expected)<32 or not secret or not hmac.compare_digest(secret,expected):fail(403,'Integration unavailable')

@integration.get('/availability',dependencies=[Depends(bridge)])
def discover(arrival:date,departure:date,guests:int=1,food:bool=False,s:Session=Depends(db)):
    require_enabled(s)
    if not 1<=guests<=100 or arrival<today() or not 1<=span(arrival,departure)<=90:fail(422,'Invalid search')
    result=[]
    for r in s.scalars(select(Room).where(Room.beds>=guests).order_by(Room.id)):
        i=effective_inventory(s,r)
        if not i or not i.enabled or not i.min_nights<=span(arrival,departure)<=i.max_nights or not available(s,i,arrival,departure,guests=guests):continue
        if not automatic(s,r) and occupied(s,r):continue
        owner=next((u for u in s.scalars(select(User).where(User.tenant_id==r.tenant_id,User.role=='owner')) if _platform_user_enabled(s,u.id)),None)
        if owner:
            p=next((p for p in property_rows(s,owner) if p['id']==i.property_id and not p.get('archived')),None)
            if p:result.append(inventory_out(i,r,p['name'],s)|{'tenant_id':i.tenant_id,'city':p.get('city',''),'address':p.get('address',''),'available_beds':free_places(s,i,arrival,departure),'cleaning':bool(i.cleaning),'booking_mode':'per_bed' if shared_room(s,i.room_id) else 'private_room','total':quote_room(s,i,span(arrival,departure),guests,food)})
        if len(result)>=500:break
    return result

def create(s,data):
    require_enabled(s);r=lock_room(s,data.room_id)
    is_explore=isinstance(data,ExploreRequest)
    if is_explore:
        fingerprint=digest(json.dumps(data.model_dump(mode='json'),sort_keys=True,separators=(',',':')))
        prior=s.get(ExploreRequestKey,data.request_key)
        if prior:
            if prior.fingerprint!=fingerprint:fail(409,'Request key already used')
            b=s.get(Booking,prior.booking_id)
            if not b:fail(409,'Original request is unavailable')
            return decision_out(s,b)
        if (data.tenant_id is not None and data.tenant_id!=r.tenant_id) or (data.property_id is not None and data.property_id!=room_property(s,r)):
            fail(409,'Room no longer belongs to the selected property')
    i=effective_inventory(s,r,persist=True)
    if not i or not i.enabled:fail(404,'Short stay room not found')
    dates(i,data.arrival,data.departure)
    if data.guests>i.capacity or (not automatic(s,r) and occupied(s,r)) or not available(s,i,data.arrival,data.departure,guests=data.guests):fail(409,'Room unavailable')
    u=next((v for v in s.scalars(select(User).where(User.tenant_id==r.tenant_id,User.role=='owner')) if _platform_user_enabled(s,v.id)),None)
    if not u:fail(409,'Owner unavailable')
    mode=shared_room(s,i.room_id)
    if data.booking_mode is not None and data.booking_mode!=('per_bed' if mode else 'private_room'):
        fail(409,'Booking mode changed. Refresh availability before confirming.')
    if is_explore and quote_room(s,i,span(data.arrival,data.departure),data.guests,data.food)!=data.expected_total:
        fail(409,'Price changed. Refresh availability before confirming.')
    if room_sharing(s,i.room_id) is None:s.add(RoomSharing(room_id=i.room_id,shared=mode,dirty_beds=0))
    b=Booking(id=secrets.token_hex(16),tenant_id=r.tenant_id,property_id=i.property_id,room_id=r.id,room_name=r.name,property_name=property_name(s,u,i.property_id),name=data.name.strip(),email=safe_email(data.email),phone=data.phone,arrival=data.arrival.isoformat(),departure=data.departure.isoformat(),guests=data.guests,food=data.food,nightly=i.nightly,weekly=i.weekly,food_daily=i.food_daily,deposit=i.deposit,total=quote_room(s,i,span(data.arrival,data.departure),data.guests,data.food))
    s.add(b);s.add(BookingSharing(booking_id=b.id,shared=mode))
    if is_explore:s.add(ExploreRequestKey(request_key=data.request_key,fingerprint=fingerprint,booking_id=b.id))
    try:
        s.flush();event(s,b,'explore','requested');alert(s,u,'Short stay request','A new short stay booking requires review.','shortStay',user_id=u.id,entity_id=b.id);s.commit()
    except IntegrityError:
        s.rollback()
        if not is_explore:raise
        prior=s.get(ExploreRequestKey,data.request_key)
        if prior and prior.fingerprint==fingerprint:
            b=s.get(Booking,prior.booking_id)
            if b:return decision_out(s,b)
        fail(409,'Request key already used or room changed')
    return out(b)

@integration.post('/requests',dependencies=[Depends(bridge)],status_code=201)
def request_booking(data:RequestInput,s:Session=Depends(db)):return create(s,data)
@integration.post('/explore-requests',dependencies=[Depends(bridge)],status_code=201)
def explore_request(data:ExploreRequest,s:Session=Depends(db)):return create(s,data)

@integration.post('/explore-requests/{bid}/cancel',dependencies=[Depends(bridge)])
def explore_cancel(bid:str,s:Session=Depends(db)):
    b=s.get(Booking,bid)
    if not b:fail(404,'Booking not found')
    if not s.scalar(select(ExploreRequestKey.booking_id).where(ExploreRequestKey.booking_id==bid)):
        fail(409,'This reservation must be cancelled through its original channel')
    if b.room_id<=0:fail(409,'Room unavailable')
    lock_room(s,b.room_id);s.refresh(b)
    if b.status=='cancelled':return decision_out(s,b)
    if b.status!='requested':fail(409,'Only pending requests can be cancelled online')
    b.status='cancelled';release(s,b);event(s,b,'explore','cancel')
    s.commit();return decision_out(s,b)

@router.get('/bookings/{bid}/notification-target')
def booking_notification_target(bid:str,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner')
    b=s.scalar(select(Booking).where(Booking.id==bid,Booking.tenant_id==u.tenant_id))
    if not b:fail(404,'Booking not found')
    return decision_out(s,b)

@router.get('/bookings')
def bookings(offset:int=0,limit:int=500,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner')
    if offset<0 or not 1<=limit<=500:fail(422,'Invalid history page')
    return [decision_out(s,b) for b in s.scalars(select(Booking).where(Booking.tenant_id==u.tenant_id).order_by(Booking.created.desc(),Booking.id.desc()).offset(offset).limit(limit))]

def decision_note(s,b):
    e=s.scalar(select(Event).where(Event.booking_id==b.id,Event.action.in_(['approve','reject'])).order_by(Event.id.desc()).limit(1))
    return e.detail if e else ''

def decision_out(s,b,private=True):
    return out(b,private)|{'response_note':decision_note(s,b)}

@router.get('/bookings/{bid}/availability')
def check_booking_availability(bid:str,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner');b=s.get(Booking,bid)
    if not b or b.tenant_id!=u.tenant_id:fail(404,'Booking not found')
    r=s.get(Room,b.room_id);i=effective_inventory(s,r) if r else None
    start=date.fromisoformat(b.arrival);end=date.fromisoformat(b.departure)
    reason='Available for the requested dates'
    if b.status!='requested':reason='Request has already been processed'
    elif not enabled(s):reason='Short stay is disabled by Platform Admin'
    elif not r or not i or not i.enabled or r.tenant_id!=u.tenant_id:reason='Room is not enabled for short stays'
    elif not automatic(s,r) and occupied(s,r):reason='Room occupied by monthly resident'
    elif start<today() or start>today()+timedelta(days=365) or not i.min_nights<=span(start,end)<=i.max_nights:reason='Requested dates are outside current stay limits'
    elif b.guests>i.capacity:reason='Guest count exceeds room capacity'
    elif not available(s,i,start,end,guests=b.guests,shared=shared_booking(s,b)):reason='Room reserved or not ready'
    return {'available':reason=='Available for the requested dates','available_beds':free_places(s,i,start,end) if i and i.enabled and r else 0,'reason':reason,'room_id':b.room_id,'room_name':b.room_name,'arrival':b.arrival,'departure':b.departure,'guests':b.guests,'food':b.food,'total':b.total,'deposit':b.deposit}

def send_invite(s,b,owner_id=None,reset=False):
    from guest_invitation import invitation_content
    from api_usage import attribution
    # Reacquire the room lock after the booking decision was committed.
    lock_room(s,b.room_id);s.refresh(b)
    if b.status not in ACTIVE or (b.password_hash and not reset) or (reset and not b.password_hash):
        s.commit();return
    token=secrets.token_urlsafe(32);token_hash=digest(token)
    b.invitation_hash=token_hash;b.invitation_until=time.time()+86400
    b.failed_logins=0;b.locked_until=0;b.email_status='pending'
    body,html=invitation_content(b,token,decision_note(s,b) or 'Approved',reset=reset)
    email=b.email;property_id=b.property_id;bid=b.id
    s.commit()
    try:
        from v3_api import send_recovery_email
        with attribution('short_stay_invitation',owner_id,property_id=property_id):
            send_recovery_email(email,token,subject='Reset your guest password | Stay Sync Manage' if reset else 'Your stay is confirmed | Stay Sync Manage',body=body,html=html)
        values={'email_status':'accepted'}
    except Exception:
        values={'email_status':'failed','invitation_hash':'','invitation_until':0}
    # A concurrent resend or activation must not be overwritten by an older send.
    s.execute(update(Booking).where(Booking.id==bid,Booking.invitation_hash==token_hash).values(**values))
    s.commit();s.refresh(b)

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
    a=data.action
    if b.room_id<0:
        b=s.scalar(select(Booking).where(Booking.id==bid,Booking.tenant_id==u.tenant_id).with_for_update())
        if a not in ('refund','cancellation_refund'):fail(409,'Room deleted; only verified refunds may be recorded')
        r=None;i=None
    else:
        r=lock_room(s,b.room_id);s.refresh(b);i=effective_inventory(s,r,persist=True)
    start=date.fromisoformat(b.arrival);end=date.fromisoformat(b.departure)
    if a=='approve' and b.status=='requested':
        require_enabled(s)
        if not i or not i.enabled or (not automatic(s,r) and occupied(s,r)):fail(409,'Room unavailable')
        dates(i,start,end)
        if b.guests>i.capacity or not available(s,i,start,end,guests=b.guests,shared=shared_booking(s,b)):fail(409,'Room unavailable')
        reserve(s,b,start,end);b.status='approved'
    elif a=='invite' and b.status in ACTIVE and not b.password_hash:pass
    elif a=='reset_guest_access' and b.status in ACTIVE and b.password_hash:pass
    elif a=='reject' and b.status=='requested':b.status='rejected'
    elif a in ('cancel','no_show') and b.status in ('requested','approved'):
        if a=='no_show' and today()<start:fail(409,'Arrival date not reached')
        release(s,b);b.status='cancelled' if a=='cancel' else 'no_show';b.invitation_hash='';b.session_hash=''
    elif a=='check_in' and b.status=='approved':
        if not start<=today()<end or i.cleaning or (not automatic(s,r) and occupied(s,r)) or not available(s,i,today(),end,b.id,guests=b.guests,shared=shared_booking(s,b)):fail(409,'Room not ready or outside booking dates')
        if b.paid-b.refunded<b.deposit:fail(409,'Record the collected security deposit before check-in')
        b.status='checked_in';b.checked_in=time.time()
    elif a=='check_out' and b.status in ('checked_in','checkout_requested'):
        if b.paid-b.refunded<b.total:fail(409,'Settle outstanding charges first')
        release(s,b);b.status='completed';b.checked_out=time.time();b.session_hash='';b.session_until=0;b.invitation_hash='';b.invitation_until=0;b.extension=''
        meal=s.get(MealUpgrade,b.id)
        if meal and meal.status=='pending':meal.status='rejected'
        if shared_booking(s,b):
            mode=room_sharing(s,b.room_id);mode.dirty_beds+=b.guests
        else:i.cleaning=True
    elif a=='payment' and b.status in ACTIVE and 0<data.amount<=b.total-b.paid+b.refunded and data.reference.strip():
        if any(e.detail.split('; ',1)[-1].strip().casefold()==data.reference.strip().casefold() for e in s.scalars(select(Event).where(Event.booking_id==b.id,Event.action=='payment'))):fail(409,'Payment reference already recorded')
        b.paid+=data.amount
    elif a in ('refund','cancellation_refund'):
        if not data.reference.strip():fail(422,'Verified refund transaction reference required')
        if not refund_allowed(a,b.status,b.total,b.paid,b.refunded,b.deposit,data.amount,data.response_note):fail(409,'Refund exceeds refundable deposit or cancellation authorization is missing')
        if any(e.detail.split('; ',1)[-1].split(' | reason: ',1)[0].strip().casefold()==data.reference.strip().casefold() for e in s.scalars(select(Event).where(Event.booking_id==b.id,Event.action.in_(['refund','cancellation_refund'])))):fail(409,'Refund reference already recorded')
        b.refunded+=data.amount
    elif a=='approve_extension' and b.status=='checked_in' and b.extension:
        new=date.fromisoformat(b.extension)
        if end<today() or not end<new or span(start,new)>i.max_nights or not available(s,i,end,new,b.id,guests=b.guests,shared=shared_booking(s,b)):fail(409,'Extension unavailable')
        meal=s.get(MealUpgrade,b.id)
        if meal and meal.status=='pending':fail(409,'Resolve the pending meal request first')
        extra=bool(meal and meal.status=='approved')
        charge=extension_charge(span(start,end),span(start,new),b.guests,b.food,b.nightly,b.weekly,b.food_daily,shared_booking(s,b),extra)
        reserve(s,b,end,new);b.departure=new.isoformat();b.total+=charge;b.extension=''
        if extra:meal.end=b.departure;meal.amount+=span(end,new)*b.guests*b.food_daily
        event(s,b,f'owner:{u.id}','extension_charge',f'{charge} paise; {end} to {new}')
    elif a in ('approve_meals','reject_meals') and b.status=='checked_in':
        meal=s.get(MealUpgrade,b.id)
        if not meal or meal.status!='pending':fail(409,'No pending meal request')
        if a=='approve_meals':
            if meal.start!=today().isoformat() or meal.end!=b.departure or b.food:fail(409,'Meal quote expired; reject and request again')
            b.total+=meal.amount;meal.status='approved';event(s,b,f'owner:{u.id}','meal_charge',f'{meal.amount} paise; {meal.start} to {meal.end}')
        else:meal.status='rejected'
    elif a=='reject_extension' and b.extension:b.extension=''
    else:fail(409,'Action is not permitted in this booking state')
    event(s,b,f'owner:{u.id}',a,(f'{data.amount} paise; {data.reference.strip()}' + (' | reason: '+data.response_note.strip() if a=='cancellation_refund' else '')) if a in ('payment','refund','cancellation_refund') else data.response_note.strip() if a in ('approve','reject') else '')
    audit(s,u,'short_stay_'+a,{'booking_id':b.id});s.commit()
    if a in ('approve','invite','reset_guest_access'):send_invite(s,b,u.id,reset=a=='reset_guest_access')
    elif a=='reject':send_rejection(s,b)
    return decision_out(s,b)

@integration.post('/guest/login')
def login(data:Login,s:Session=Depends(db)):
    b=s.get(Booking,data.booking_id)
    if not b:fail(401,'Invalid guest credentials')
    lock_room(s,b.room_id);s.refresh(b)
    if b.status not in ACTIVE:fail(401,'Guest access is not active or credentials are invalid')
    if b.locked_until>time.time():
        remaining=max(1,int(b.locked_until-time.time()+0.999))
        raise HTTPException(429,f'Too many attempts; retry in {remaining} seconds',headers={'Retry-After':str(remaining)})
    has_password=bool(b.password_hash)
    invite_pending=bool(b.invitation_hash and b.invitation_until>=time.time())
    if data.mode=='activate' and has_password and not invite_pending:
        fail(409,'This booking is already activated. Choose Sign in again and enter your guest password.')
    if data.mode=='signin' and not has_password:
        fail(409,'Activate your stay first using the invitation email.')
    if not has_password and not invite_pending:
        fail(401,'Invitation expired or unavailable. Ask your PG owner to resend it.')
    # An emailed reset invitation does not invalidate an existing password until
    # the guest proves possession of the fresh code and chooses a new password.
    activate=bool(data.mode!='signin' and invite_pending and hmac.compare_digest(b.invitation_hash,digest(data.secret.strip())))
    valid=activate or bool(data.mode!='activate' and has_password and passwords.verify(data.secret,b.password_hash))
    if not valid:
        b.failed_logins+=1
        if b.failed_logins>=5:b.locked_until=time.time()+900;b.failed_logins=0
        s.commit();fail(401,'Invalid guest credentials or expired invitation')
    b.failed_logins=0;b.locked_until=0
    if activate:
        from password_policy import require_strong
        b.password_hash=passwords.hash(require_strong(data.password));b.invitation_hash='';b.invitation_until=0
        if b.email_status=='pending':b.email_status='accepted'
    token=secrets.token_urlsafe(32);b.session_hash=digest(token);b.session_until=time.time()+86400;s.commit();return {'token':token,'booking':out(b)}

def guest(s,authorization):
    if not authorization or not authorization.startswith('Bearer '):fail(401,'Guest login required')
    b=s.scalar(select(Booking).where(Booking.session_hash==digest(authorization[7:]),Booking.session_until>time.time()))
    if not b or b.status not in ACTIVE:fail(401,'Guest session ended or expired')
    return b
@integration.get('/guest/booking')
def guest_booking(authorization:str|None=Header(None),s:Session=Depends(db)):return out(guest(s,authorization))
@integration.post('/guest/upi-checkout')
def guest_upi_checkout(authorization:str|None=Header(None),s:Session=Depends(db)):
    b=guest(s,authorization)
    balance=settlement(b.status,b.total,b.paid,b.refunded,b.deposit)['balance']
    if balance<=0:fail(409,'No outstanding balance')
    owner=s.scalar(select(User).where(User.tenant_id==b.tenant_id,User.role=='owner').order_by(User.id).limit(1))
    if not owner:fail(409,'PG payment account unavailable')
    from v3_api import payment_destination
    from direct_upi import checkout
    dest=payment_destination(s,owner,b.property_id)
    if not dest.get('upi_id'):fail(409,'Ask your PG owner to configure a UPI ID')
    config={'upi_id':dest['upi_id'],'payee':dest.get('bank_holder') or b.property_name,'enabled':True}
    return checkout(config,'SSG'+secrets.token_hex(10).upper(),balance,'Stay Sync short stay')

@integration.post('/guest/session/renew')
def guest_renew(authorization:str|None=Header(None),s:Session=Depends(db)):
    b=guest(s,authorization)
    # Lock and revalidate the presented token against concurrent checkout or revocation.
    s.refresh(b,with_for_update=True)
    if b.session_hash!=digest(authorization[7:]) or b.session_until<=time.time() or b.status not in ACTIVE:fail(401,'Guest session ended or expired')
    b.session_until=time.time()+86400;s.commit();return out(b)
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
    b.extension=data.departure.isoformat();event(s,b,'guest','extension_requested',b.extension);owner_notice(s,b,'Guest extension requested');s.commit();return out(b)
@integration.post('/guest/review')
def guest_review(data:Review,authorization:str|None=Header(None),s:Session=Depends(db)):
    b=guest(s,authorization)
    lock_room(s,b.room_id);s.refresh(b)
    if b.status not in ('checked_in','checkout_requested'):fail(409,'Submit feedback during your stay before confirmed checkout')
    b.rating=data.rating;b.review=data.review;event(s,b,'guest','review');s.commit();return out(b)

class Toggle(BaseModel):enabled:bool
@admin_router.get('')
def admin_list(admin:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    return {'enabled':enabled(s),'bookings':[out(b,False)|{'tenant_id':b.tenant_id} for b in s.scalars(select(Booking).order_by(Booking.created.desc()).limit(1000))]}
@admin_router.put('/settings')
def toggle(data:Toggle,admin:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    # Retain the endpoint for older clients without allowing global disable.
    if not data.enabled:fail(409,'Short stay is always available on the platform. Manage availability per room.')
    return {'enabled':True}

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
def messages(s,b,before=None):
    q=select(ServiceMessage).where(ServiceMessage.booking_id==b.id)
    if before is not None:q=q.where(ServiceMessage.id<before)
    return [dict(id=m.id,sender=m.sender,body=m.body,created=m.created) for m in s.scalars(q.order_by(ServiceMessage.id.desc()).limit(100))][::-1]
def active_stay(b):
    if not temporary_access(b.status,b.checked_in,b.checked_out,b.arrival,today().isoformat()):fail(403,'PG services are available from check-in until confirmed checkout only')
@integration.get('/guest/services')
def services(authorization:str|None=Header(None),s:Session=Depends(db)):
    b=guest(s,authorization);active_stay(b)
    from v3_api import Document
    from v2_api import Facility, Meal
    upgrade=s.get(MealUpgrade,b.id)
    # Active guests may see the menu before deciding to add paid meals.
    meals=[{k:d.payload.get(k,'') for k in ('day','breakfast','lunch','dinner')} for d in s.scalars(select(Document).where(Document.tenant_id==b.tenant_id,Document.kind=='property_meal')) if d.payload.get('property_id',0)==b.property_id]
    if b.property_id==0 and not meals:meals=[dict(day=m.day,breakfast=m.breakfast,lunch=m.lunch,dinner=m.dinner) for m in s.scalars(select(Meal).where(Meal.tenant_id==b.tenant_id))]
    facilities=[dict(title=f.title,status=f.status,details=f.details) for f in s.scalars(select(Facility).where(Facility.tenant_id==b.tenant_id)) if meta(s,b.tenant_id,'facility_meta',f.id).get('property_id',0)==b.property_id]
    return {'meals':meals,'facilities':facilities,'messages':messages(s,b),'meals_included':bool(b.food or (upgrade and upgrade.status=='approved')),'meal_upgrade':out(b)['meal_upgrade'],'meal_quote':None if b.food or b.status!='checked_in' or b.food_daily<=0 or (upgrade and upgrade.status in ('pending','approved')) or today()>=date.fromisoformat(b.departure) else {'start':today().isoformat(),'end':b.departure,'amount':span(today(),date.fromisoformat(b.departure))*b.guests*b.food_daily}}
class MealRequest(BaseModel):
    start:date
    end:date
    amount:int=Field(gt=0)
@integration.post('/guest/meals')
def request_meals(data:MealRequest,authorization:str|None=Header(None),s:Session=Depends(db)):
    b=guest(s,authorization);lock_room(s,b.room_id);s.refresh(b);active_stay(b)
    if b.status!='checked_in' or b.food or b.food_daily<=0 or data.start!=today() or data.end.isoformat()!=b.departure or data.amount!=span(data.start,data.end)*b.guests*b.food_daily or data.end<=data.start:fail(409,'Meal quote changed or is unavailable')
    meal=s.get(MealUpgrade,b.id)
    if meal and meal.status in ('pending','approved'):fail(409,'Meal request already exists')
    if not meal:meal=MealUpgrade(booking_id=b.id);s.add(meal)
    meal.start=data.start.isoformat();meal.end=data.end.isoformat();meal.amount=data.amount;meal.status='pending';event(s,b,'guest','meals_requested');owner_notice(s,b,'Guest meal request');s.commit();return out(b)
@integration.post('/guest/services')
def guest_message(data:Message,authorization:str|None=Header(None),s:Session=Depends(db)):
    b=guest(s,authorization);lock_room(s,b.room_id);s.refresh(b);active_stay(b)
    s.add(ServiceMessage(booking_id=b.id,sender='guest',body=data.body.strip()));event(s,b,'guest','service_message');owner_notice(s,b,'New guest service request');s.commit();return {'ok':True}
@router.get('/bookings/{bid}/messages')
def owner_messages(bid:str,before:int|None=None,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner');b=s.get(Booking,bid)
    if not b or b.tenant_id!=u.tenant_id:fail(404,'Booking not found')
    return messages(s,b,before)
@router.post('/bookings/{bid}/messages')
def owner_message(bid:str,data:Message,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner');b=s.get(Booking,bid)
    if not b or b.tenant_id!=u.tenant_id:fail(404,'Booking not found')
    lock_room(s,b.room_id);s.refresh(b);active_stay(b)
    s.add(ServiceMessage(booking_id=b.id,sender='owner',body=data.body.strip()));event(s,b,f'owner:{u.id}','service_reply');s.commit();return {'ok':True}

# Register booking-scoped community and property-review routes on existing routers.
import guest_features


"""Manage-owned property exports, scoped to the authenticated owner or trusted Explore bridge."""
import hashlib
import secrets
import time
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, String, Integer, Float, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, Session
from main import Base, User, current, db, passwords, _platform_user_enabled, role
from v3_api import property_rows, meta
from short_stay import bridge
from phone_auth import throttle, login_number, normalize_phone, binding, VerifiedPhone
from subscription_phase3 import active_paid_until

router=APIRouter(prefix='/api/explore')
class LinkGrant(Base):
    __tablename__='staysync_explore_link_grants'
    digest:Mapped[str]=mapped_column(String(64),primary_key=True)
    owner_id:Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),index=True)
    property_id:Mapped[int]=mapped_column(Integer)
    expires:Mapped[float]=mapped_column(Float)
    listing_key:Mapped[str]=mapped_column(String(180),default='')
    issued:Mapped[float]=mapped_column(Float)

def owner_ok(s,u):
    return bool(u and u.role=='owner' and _platform_user_enabled(s,u.id) and not meta(s,u.tenant_id,'onboarding',u.id).get('must_change'))
def prop(s,u,pid):
    p=next((p for p in property_rows(s,u) if p['id']==pid and not p.get('archived')),None)
    if not p: raise HTTPException(404,'Active property not found')
    return {'exists':True,'tenant_id':u.tenant_id,'property_id':pid,'name':p['name'],'address':p.get('address',''),'city':p.get('city',''),'paid_until':active_paid_until(s,u.tenant_id)}
def inventory_summary(s,u,pid):
    """Use the same effective inventory and capacity rules as short-stay booking.
    Property-wide rates do not require a persisted legacy Inventory row.
    Monthly placements must also respect confirmed future short stays.
    """
    from datetime import date, timedelta
    from v2_api import Room
    from short_stay import (ACTIVE, Booking, automatic, effective_inventory, enabled,
                            free_places, monthly_count, room_property, shared_room, today)
    rooms=[r for r in s.scalars(select(Room).where(Room.tenant_id==u.tenant_id))
           if room_property(s,r)==pid]
    start=today();tomorrow=start+timedelta(days=1)
    monthly=0;daily=0;rates=[];sharing={};short_enabled=False;private_rooms=0
    for room in rooms:
        count=monthly_count(s,room)
        inventory=effective_inventory(s,room)
        auto=automatic(s,room)
        dedicated=bool(inventory and inventory.enabled and not auto)
        if not dedicated:
            free=max(0,room.beds-count)
            if inventory:
                ends=[date.fromisoformat(v) for v in s.scalars(select(Booking.departure).where(
                    Booking.room_id==room.id,Booking.status.in_(ACTIVE)))]
                free=min(free,free_places(s,inventory,start,max([tomorrow]+ends)))
            monthly+=free
            label={1:'Single',2:'Double',3:'Triple',4:'Four',5:'Five',6:'Six'}.get(room.beds)
            if label:sharing[label]=sharing.get(label,0)+free
        if inventory and inventory.enabled and enabled(s) and (auto or not count):
            short_enabled=True
            places=free_places(s,inventory,start,tomorrow)
            if shared_room(s,room.id):
                available=places
            else:
                available=inventory.capacity if places>=inventory.capacity else 0
                if available:private_rooms+=1
            daily+=available
            if available:rates.append(inventory.nightly)
    return {'rooms':len(rooms),'monthly_available_beds':monthly,'monthly_sharing_beds':sharing,
            'short_stay_available_beds':daily,'short_stay_min_nightly_paise':min(rates,default=None),
            'short_stay_enabled':short_enabled,'short_stay_available_private_rooms':private_rooms}

@router.get('/admin-properties',dependencies=[Depends(bridge)])
def admin_properties(after:int=Query(default=0,ge=0),s:Session=Depends(db)):
    # The trusted Explore admin gets active property inventory, never resident PII,
    # passwords, private rent amounts, or payment destinations.
    tenant_ids=list(s.scalars(select(User.tenant_id).where(User.role=='owner',User.tenant_id>after)
        .distinct().order_by(User.tenant_id).limit(51)))
    result=[]
    for tid in tenant_ids[:50]:
        u=next((owner for owner in s.scalars(select(User).where(User.tenant_id==tid,User.role=='owner')
                 .order_by(User.id)) if owner_ok(s,owner)),None)
        if not u:continue
        for p in property_rows(s,u):
            if p.get('archived') or not p.get('address') or not p.get('city'):continue
            pid=int(p['id'])
            result.append(prop(s,u,pid)|inventory_summary(s,u,pid))
    return {'properties':result,'next_after':tenant_ids[49] if len(tenant_ids)>50 else None}

def issue(s,u,pid):
    from v3_api import property_exists
    property_exists(s,u,pid,lock=True)
    p=prop(s,u,pid)
    raw=secrets.token_urlsafe(32)
    now=time.time()
    s.add(LinkGrant(digest=hashlib.sha256(raw.encode()).hexdigest(),owner_id=u.id,property_id=pid,expires=now+600,issued=now,listing_key=''))
    s.commit()
    return p|{'code':raw,'expires_in':600}
@router.get('/owner/properties')
def properties(u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner')
    return {'properties':[prop(s,u,p['id']) for p in property_rows(s,u) if not p.get('archived')],'paid_until':active_paid_until(s,u.tenant_id)}
@router.post('/owner/properties/{pid}/code')
def code(pid:int,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner');return issue(s,u,pid)
class Credentials(BaseModel):
    email:str=Field(min_length=3,max_length=160)
    password:str=Field(min_length=1,max_length=128)
    property_id:int|None=None
def credential_user(s,request,identifier,purpose):
    # Legacy integrations pass email, current Manage users may enter their
    # canonical assigned mobile number in the same credential field.
    identifier=identifier.strip().lower()
    if '@' in identifier:
        throttle(s,request,identifier,purpose,8,300)
        return s.scalar(select(User).where(User.email==identifier))
    try:phone=normalize_phone(identifier)
    except HTTPException:raise HTTPException(401,'Invalid Manage credentials') from None
    throttle(s,request,phone,purpose,8,300)
    record=binding(s,phone)
    if record is None:return None
    u=s.get(User,record.user_id,populate_existing=True,with_for_update=True)
    assigned=s.get(VerifiedPhone,u.id,populate_existing=True,with_for_update=True) if u else None
    return u if assigned and assigned.phone==phone else None

@router.post('/owner-credentials',dependencies=[Depends(bridge)])
def credentials(data:Credentials,request:Request,s:Session=Depends(db)):
    u=credential_user(s,request,data.email,'explore-owner')
    if not owner_ok(s,u) or not passwords.verify(data.password,u.password_hash):raise HTTPException(401,'Invalid Manage owner credentials')
    if data.property_id is not None:return issue(s,u,data.property_id)
    return {'owner_id':u.id,'tenant_id':u.tenant_id,'name':u.name,'email':u.email,'phone':login_number(s,u),'properties':[prop(s,u,p['id']) for p in property_rows(s,u) if not p.get('archived')]}
@router.post('/account-credentials',dependencies=[Depends(bridge)])
def account_credentials(data:Credentials,request:Request,s:Session=Depends(db)):
    u=credential_user(s,request,data.email,'explore-account')
    if not u or u.role not in ('owner','resident') or not _platform_user_enabled(s,u.id) or meta(s,u.tenant_id,'onboarding',u.id).get('must_change') or not passwords.verify(data.password,u.password_hash):
        raise HTTPException(401,'Invalid Manage credentials or account requires activation/password change in Manage')
    return {'owner_id':u.id,'tenant_id':u.tenant_id,'name':u.name,'email':u.email,'phone':login_number(s,u),'role':u.role}

class LinkedOwner(BaseModel):
    owner_id:int=Field(ge=1)
    tenant_id:int=Field(ge=1)
    property_id:int|None=Field(default=None,ge=0)

@router.post('/linked-owner-properties',dependencies=[Depends(bridge)])
def linked_owner_properties(data:LinkedOwner,s:Session=Depends(db)):
    u=s.get(User,data.owner_id)
    if not owner_ok(s,u) or u.tenant_id!=data.tenant_id:
        raise HTTPException(403,'Manage owner access unavailable')
    if data.property_id is not None:return prop(s,u,data.property_id)
    return {'properties':[prop(s,u,p['id']) for p in property_rows(s,u) if not p.get('archived')]}

class Redeem(BaseModel):
    code:str=Field(min_length=32,max_length=128)
    listing_key:str=Field(min_length=1,max_length=180)
@router.post('/redeem',dependencies=[Depends(bridge)])
def redeem(data:Redeem,s:Session=Depends(db)):
    key=hashlib.sha256(data.code.encode()).hexdigest()
    # One grant can only bind to a single listing identity. Repeat previews are safe.
    from sqlalchemy import update, or_
    changed=s.execute(update(LinkGrant).where(LinkGrant.digest==key,LinkGrant.expires>time.time(),or_(LinkGrant.listing_key=='',LinkGrant.listing_key==data.listing_key)).values(listing_key=data.listing_key)).rowcount
    if not changed:raise HTTPException(409,'Link code expired or already reserved')
    row=s.get(LinkGrant,key);u=s.get(User,row.owner_id)
    if not owner_ok(s,u):raise HTTPException(403,'Owner access unavailable')
    result=prop(s,u,row.property_id);s.commit();return result
class PropertyKey(BaseModel):
    tenant_id:int
    property_id:int
class StatusRequest(BaseModel):
    properties:list[PropertyKey]=Field(max_length=500)
@router.post('/status',dependencies=[Depends(bridge)])
def status(data:StatusRequest,s:Session=Depends(db)):
    out=[]
    for key in data.properties:
        u=next((u for u in s.scalars(select(User).where(User.tenant_id==key.tenant_id,User.role=='owner')) if owner_ok(s,u)),None)
        if u:
            try:out.append(prop(s,u,key.property_id)|inventory_summary(s,u,key.property_id));continue
            except HTTPException as e:
                if e.status_code!=404:raise
        out.append({'exists':False,'tenant_id':key.tenant_id,'property_id':key.property_id,'paid_until':None})
    return out

@router.post('/reviews',dependencies=[Depends(bridge)])
def public_reviews(data:PropertyKey,s:Session=Depends(db)):
    from v3_api import Document
    # Only currently active properties and reviews explicitly shared by residents.
    u=next((u for u in s.scalars(select(User).where(User.tenant_id==data.tenant_id,User.role=='owner')) if owner_ok(s,u)),None)
    if not u:raise HTTPException(404,'Property unavailable')
    prop(s,u,data.property_id)
    rows=[]
    for d in s.scalars(select(Document).where(Document.tenant_id==data.tenant_id,Document.kind=='pg_resident_review')):
        p=d.payload
        if p.get('property_id')!=data.property_id or p.get('publish_on_explore') is not True:continue
        rows.append({'source_key':hashlib.sha256(f'{data.tenant_id}:{data.property_id}:{d.id}'.encode()).hexdigest(),'rating':p['rating'],'comment':p['review'],'updated_at':p['updated_at']})
    return rows

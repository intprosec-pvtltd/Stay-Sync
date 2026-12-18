"""Booking-scoped community and private PG feedback. Never creates a resident user."""
import time, uuid
from datetime import datetime, timezone
from fastapi import Depends, Header, HTTPException
from pydantic import BaseModel, Field, StrictInt
from sqlalchemy import select
from sqlalchemy.orm import Session
from main import User, current, db, role, _platform_user_enabled
from v2_api import ChatMessage, ChatAttachment, Room
from v3_api import Document, meta, put, property_exists, chat_access, visible_property, property_rows, audit, iso, now
from short_stay import Booking, integration, router, guest, lock_room, active_stay, event, digest

KIND = 'short_guest_community'

def guest_documents(s, tenant, pid=None, since=None):
    q = select(Document).where(Document.tenant_id == tenant, Document.kind == KIND)
    if pid is not None:
        q = q.where(Document.payload['property_id'].as_integer() == pid)
    if since is not None:
        q = q.where(Document.payload['created_at'].as_string() >= since)
    return list(s.scalars(q.order_by(Document.id.desc()).limit(200)))

def guest_row(d):
    p = d.payload
    return {'id': -d.id, 'property_id': p['property_id'], 'author_id': 'guest:' + digest(p['booking_id'])[:20],
            'author': p['author'], 'author_role': 'short_stay_guest', 'author_phone': '', 'author_room': '',
            'body': '' if p.get('deleted') else p['body'], 'deleted': bool(p.get('deleted')),
            'created_at': p['created_at'], 'edited': False, 'reply': '', 'attachments': []}

def member_guest_rows(s, u, property_id=None):
    if property_id is None and u.role == 'resident':
        property_id = int(meta(s,u.tenant_id,'resident_meta',u.id).get('property_id',0) or 0)
    return [guest_row(d) for d in guest_documents(s,u.tenant_id,property_id)
            if visible_property(s,u,d.payload['property_id']) and u.id not in d.payload.get('hidden_by',[])]

def remove_guest_message(s,u,identifier,for_everyone):
    d = s.get(Document,-identifier,with_for_update=True)
    if not d or d.kind != KIND or d.tenant_id != u.tenant_id:
        raise HTTPException(404,'Message not found')
    p = dict(d.payload)
    chat_access(s,u,p['property_id'])
    if for_everyone:
        role(u,'owner','manager')
        p.update(deleted=True,body='')
        audit(s,u,'short_guest_message_moderated',{'message_id':identifier})
    else:
        p['hidden_by'] = sorted(set(p.get('hidden_by',[])+[u.id]))
    d.payload=p;s.commit();return {'ok':True}

class CommunityInput(BaseModel):
    body: str = Field(min_length=1,max_length=1000)

def guest_context(s,authorization,write=False):
    b=guest(s,authorization)
    if write:
        lock_room(s,b.room_id);s.refresh(b)
        if b.session_hash != digest(authorization[7:]) or b.session_until<=time.time():
            raise HTTPException(401,'Guest session expired')
    active_stay(b)
    property_exists(s,b,b.property_id)
    if not any(_platform_user_enabled(s,u.id) for u in s.scalars(select(User).where(User.tenant_id==b.tenant_id,User.role=='owner'))):
        raise HTTPException(403,'Property account unavailable')
    return b

@integration.get('/guest/community')
def guest_community(authorization:str|None=Header(None),s:Session=Depends(db)):
    b=guest_context(s,authorization)
    start=datetime.fromtimestamp(b.checked_in,timezone.utc)
    # Only messages posted since this guest actually checked in. No contact,
    # room assignments, member directory, attachments or other resident data.
    q=select(ChatMessage).where(ChatMessage.tenant_id==b.tenant_id,ChatMessage.created_at>=start,ChatMessage.deleted==0).order_by(ChatMessage.id.desc())
    rows=[]
    for m in s.scalars(q):
        if int(meta(s,b.tenant_id,'message_meta',m.id).get('property_id',0))!=b.property_id:continue
        if s.scalar(select(ChatAttachment.id).where(ChatAttachment.message_id==m.id).limit(1)):continue
        author=s.get(User,m.author_id)
        rows.append({'id':m.id,'author':author.name if author else 'Former member','author_role':author.role if author else '','body':m.body,'created_at':iso(m.created_at),'mine':False})
        if len(rows)>=200:break
    for d in guest_documents(s,b.tenant_id,b.property_id,start.isoformat()):
        p=d.payload
        if not p.get('deleted'):
            rows.append({'id':-d.id,'author':p['author'],'author_role':'short_stay_guest','body':p['body'],'created_at':p['created_at'],'mine':p['booking_id']==b.id})
    return sorted(rows,key=lambda x:(x['created_at'],x['id']))[-200:]

@integration.post('/guest/community',status_code=201)
def guest_community_post(data:CommunityInput,authorization:str|None=Header(None),s:Session=Depends(db)):
    b=guest_context(s,authorization,write=True);body=data.body.strip()
    if not body:raise HTTPException(422,'Message cannot be blank')
    last=meta(s,b.tenant_id,'short_guest_chat_rate',b.id)
    if time.time()-float(last.get('last',0))<2:raise HTTPException(429,'Please wait before sending another message')
    day=now().date().isoformat();count=int(last.get('count',0)) if last.get('day')==day else 0
    if count>=100:raise HTTPException(429,'Daily guest message limit reached')
    put(s,b.tenant_id,'short_guest_chat_rate',b.id,{'last':time.time(),'day':day,'count':count+1})
    put(s,b.tenant_id,KIND,uuid.uuid4().hex,{'property_id':b.property_id,'booking_id':b.id,'author':b.name,'body':body,'created_at':now().isoformat(),'deleted':False})
    event(s,b,'guest','community_message');s.commit();return {'ok':True}

class PropertyFeedback(BaseModel):
    rating:StrictInt=Field(ge=1,le=5)
    review:str=Field(min_length=5,max_length=1000)
    publish_on_explore:bool=False

def assigned_property(s,u):
    role(u,'resident')
    pid=int(meta(s,u.tenant_id,'resident_meta',u.id).get('property_id',0) or 0)
    property_exists(s,u,pid)
    if not u.room or not any(int(meta(s,u.tenant_id,'room_meta',r.id).get('property_id',0))==pid for r in s.scalars(select(Room).where(Room.tenant_id==u.tenant_id,Room.name==u.room))):
        raise HTTPException(403,'An active room allocation is required to review this PG')
    return pid

@router.get('/property-reviews/mine')
def my_review(u:User=Depends(current),s:Session=Depends(db)):
    pid=assigned_property(s,u)
    return {'property_id':pid,'review':meta(s,u.tenant_id,'pg_resident_review',f'{pid}:{u.id}') or None}

@router.put('/property-reviews/mine')
def save_review(data:PropertyFeedback,u:User=Depends(current),s:Session=Depends(db)):
    s.get(User,u.id,with_for_update=True);s.refresh(u);pid=assigned_property(s,u)
    review=data.review.strip()
    if len(review)<5:raise HTTPException(422,'Write at least 5 characters')
    put(s,u.tenant_id,'pg_resident_review',f'{pid}:{u.id}',{'property_id':pid,'rating':data.rating,'review':review,'publish_on_explore':data.publish_on_explore,'updated_at':now().isoformat()})
    s.commit();return {'saved':True}

@router.get('/property-reviews')
def property_reviews(u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner','manager')
    properties={p['id']:p['name'] for p in property_rows(s,u)}
    rows=[]
    for d in s.scalars(select(Document).where(Document.tenant_id==u.tenant_id,Document.kind=='pg_resident_review')):
        p=d.payload
        rows.append({'id':f'resident-{d.id}','property_id':p['property_id'],'property_name':properties.get(p['property_id'],'Former PG'),'rating':p['rating'],'review':p['review'],'source':'Resident','updated_at':p['updated_at']})
    for b in s.scalars(select(Booking).where(Booking.tenant_id==u.tenant_id,Booking.status=='completed',Booking.rating>0)):
        rows.append({'id':f'guest-{b.id}','property_id':b.property_id,'property_name':b.property_name,'rating':b.rating,'review':b.review,'source':'Short Stay guest','updated_at':datetime.fromtimestamp(b.checked_out or b.created,timezone.utc).isoformat()})
    return sorted(rows,key=lambda r:r['updated_at'],reverse=True)[:500]

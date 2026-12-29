"""Daily PG meal headcounts. Owners publish; current residents vote yes/no."""
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from main import User, current, db, role, _platform_user_enabled
from v3_api import Alert, Document, doc, meta, put, property_exists, alert, commit, iso, now

router=APIRouter(prefix='/api/v3/meal-polls',tags=['Food headcounts'])
IST=timezone(timedelta(hours=5,minutes=30))

class PollInput(BaseModel):
    property_id:int=Field(ge=0)
    day:date
    meal:Literal['breakfast','lunch','dinner']
    closes_at:str=Field(pattern=r'^([01][0-9]|2[0-3]):[0-5][0-9]$')

class VoteInput(BaseModel):
    attending:bool

def permitted(s,u,pid,lock=False):
    role(u,'owner','resident')
    property_exists(s,u,pid,lock=lock)
    if u.role=='resident' and int(meta(s,u.tenant_id,'resident_meta',u.id).get('property_id',0))!=pid:
        raise HTTPException(404,'Meal poll not found')

def eligible(s,u,pid):
    return {str(r.id) for r in s.scalars(select(User).where(User.tenant_id==u.tenant_id,User.role=='resident'))
            if _platform_user_enabled(s,r.id) and int(meta(s,u.tenant_id,'resident_meta',r.id).get('property_id',0))==pid}

def closed(p):
    return bool(p.get('closed')) or datetime.fromisoformat(p['closes_at'])<=datetime.now(IST)

def out(s,u,row,people=None):
    p=row.payload
    if people is None:people=eligible(s,u,p['property_id'])
    votes={k:v for k,v in p.get('votes',{}).items() if k in people}
    yes=sum(v is True for v in votes.values())
    no=sum(v is False for v in votes.values())
    return {'id':row.id,'property_id':p['property_id'],'day':p['day'],'meal':p['meal'],
            'closes_at':p['closes_at'],'closed':closed(p),'yes':yes,'no':no,
            'not_responded':len(people)-yes-no,'eligible':len(people),
            'my_vote':votes.get(str(u.id)) if u.role=='resident' else None}

def get_poll(s,u,identifier,lock=False):
    role(u,'owner','resident')
    q=select(Document).where(Document.id==identifier,Document.tenant_id==u.tenant_id,Document.kind=='meal_poll')
    row=s.scalar(q)
    if row is None:raise HTTPException(404,'Meal poll not found')
    permitted(s,u,row.payload['property_id'],lock=lock)
    if lock:
        row=s.scalar(q.with_for_update().execution_options(populate_existing=True))
        if row is None:raise HTTPException(404,'Meal poll not found')
        permitted(s,u,row.payload['property_id'])
    return row

@router.get('')
def list_polls(property_id:int|None=Query(None,ge=0),day:date|None=None,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner','resident')
    if property_id is None:
        if u.role=='owner':raise HTTPException(422,'Select a PG')
        property_id=int(meta(s,u.tenant_id,'resident_meta',u.id).get('property_id',0))
    permitted(s,u,property_id)
    day=day or datetime.now(IST).date()
    people=eligible(s,u,property_id)
    keys=[f'{property_id}:{day.isoformat()}:{meal}' for meal in ('breakfast','lunch','dinner')]
    rows=s.scalars(select(Document).where(Document.tenant_id==u.tenant_id,Document.kind=='meal_poll',Document.key.in_(keys)))
    return {'day':day.isoformat(),'property_id':property_id,'polls':[out(s,u,r,people) for r in rows]}

@router.post('',status_code=201)
def create_poll(data:PollInput,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner')
    permitted(s,u,data.property_id,lock=True)
    today=datetime.now(IST).date()
    if not today<=data.day<=today+timedelta(days=30):raise HTTPException(422,'Select today or the next 30 days.')
    deadline=datetime.combine(data.day,time.fromisoformat(data.closes_at),tzinfo=IST)
    if deadline<=datetime.now(IST):raise HTTPException(422,'Choose a future voting deadline.')
    key=f'{data.property_id}:{data.day.isoformat()}:{data.meal}'
    if doc(s,u.tenant_id,'meal_poll',key):raise HTTPException(409,'A poll already exists for this PG, date and meal.')
    row=Document(tenant_id=u.tenant_id,kind='meal_poll',key=key,payload={'property_id':data.property_id,
        'day':data.day.isoformat(),'meal':data.meal,'closes_at':deadline.isoformat(),'closed':False,'votes':{},'created_by':u.id})
    s.add(row);s.flush()
    group_key=f'{data.property_id}:{data.day.isoformat()}'
    group=meta(s,u.tenant_id,'meal_poll_alert',group_key)
    existing=s.get(Alert,group.get('alert_id')) if group.get('alert_id') else None
    meals=[meal.title() for meal in ('breakfast','lunch','dinner') if doc(s,u.tenant_id,'meal_poll',f'{group_key}:{meal}')]
    body=f'{data.day.isoformat()} · Breakfast, lunch & dinner. Available: '+', '.join(meals)+'. Open food polls to respond.'
    if existing is not None and existing.tenant_id==u.tenant_id:
        existing.body=body
        existing.created_at=iso(now())
        put(s,u.tenant_id,'alert_meta',existing.id,{'property_id':data.property_id,'entity_id':row.id,'created_by':u.id})
    else:
        existing=alert(s,u,'Daily food polls',body,'mealPolls',
            audience='resident',property_id=data.property_id,entity_id=row.id)
        put(s,u.tenant_id,'meal_poll_alert',group_key,{'alert_id':existing.id,'property_id':data.property_id})
    commit(s)
    return out(s,u,row)

@router.get('/{identifier}')
def poll_detail(identifier:int,u:User=Depends(current),s:Session=Depends(db)):
    return out(s,u,get_poll(s,u,identifier))

@router.put('/{identifier}/vote')
def vote(identifier:int,data:VoteInput,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'resident')
    row=get_poll(s,u,identifier,lock=True)
    p=dict(row.payload)
    if closed(p):raise HTTPException(409,'Voting has closed.')
    if str(u.id) not in eligible(s,u,p['property_id']):raise HTTPException(403,'Only active residents of this PG may vote.')
    p['votes']={**p.get('votes',{}),str(u.id):data.attending}
    row.payload=p
    commit(s)
    return out(s,u,row)

@router.post('/{identifier}/close')
def close_poll(identifier:int,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner')
    row=get_poll(s,u,identifier,lock=True)
    row.payload={**row.payload,'closed':True}
    commit(s)
    return out(s,u,row)

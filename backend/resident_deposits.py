"""Resident security deposits are a separate refundable liability, never rent.

Additive document ledger: immutable transaction entries, owner-recorded verified
external transfers, exact paise accounting. No payment initiation.
"""
from decimal import Decimal
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from main import User, Tenant, current, db, role
from v3_api import Document, meta, put, now, iso, commit, audit

router = APIRouter(prefix='/api/v3/resident-deposits', tags=['Resident deposits'])

def paise(amount):
    return int(amount * 100)

def create_deposit(s, owner, resident, amount):
    if amount > 0:
        put(s, owner.tenant_id, 'resident_deposit', resident.id, {
            'resident_id': resident.id, 'resident_name': resident.name,
            'required_paise': paise(amount), 'created_at': iso(now())})

def ledger(s, tid, rid):
    account = meta(s, tid, 'resident_deposit', rid)
    entries = [dict(d.payload, receipt_id=d.key) for d in s.scalars(select(Document).where(
        Document.tenant_id == tid, Document.kind == 'resident_deposit_event',
        Document.key.like(f'{rid}:%')).order_by(Document.id))]
    collected = sum(x['amount_paise'] for x in entries if x['action'] == 'collect')
    refunded = sum(x['amount_paise'] for x in entries if x['action'] == 'refund')
    required = int(account.get('required_paise', 0))
    from phone_auth import login_number
    person=s.get(User,rid)
    closed=bool(refunded or (person and person.role=='former_resident'))
    return {'resident_id': rid, 'required_paise': required, 'collected_paise': collected,
            'refunded_paise': refunded, 'held_paise': collected-refunded,
            'outstanding_paise': 0 if closed else max(0, required-collected), 'entries': entries,
            'collection_closed':closed,
            'resident_name': account.get('resident_name', ''),
            'resident_phone': login_number(s,person) if person and person.role=='resident' and person.tenant_id==tid else '',
            'status': 'refunded' if collected and not collected-refunded else
                      'partially_refunded' if refunded else 'held' if collected-refunded else 'closed' if closed else 'uncollected' if required else 'none'}

def has_deposit(s, resident):
    return bool(meta(s, resident.tenant_id, 'resident_deposit', resident.id))

@router.get('')
def list_deposits(u: User=Depends(current), s: Session=Depends(db)):
    role(u, 'owner', 'manager', 'resident')
    rows = s.scalars(select(Document).where(Document.tenant_id==u.tenant_id,
        Document.kind=='resident_deposit')).all()
    return [ledger(s,u.tenant_id,int(d.key)) for d in rows
            if u.role != 'resident' or int(d.key) == u.id]

@router.get('/{resident_id}')
def get_deposit(resident_id:int, u: User=Depends(current), s: Session=Depends(db)):
    role(u,'owner','manager','resident')
    person=s.get(User,resident_id)
    if not person or person.tenant_id!=u.tenant_id or person.role not in ('resident','former_resident') or (u.role=='resident' and u.id!=resident_id):
        raise HTTPException(404,'Resident not found')
    return ledger(s,u.tenant_id,resident_id)

class DepositTransfer(BaseModel):
    action: Literal['collect','refund']
    amount: Decimal = Field(gt=0, le=10000000, max_digits=12, decimal_places=2)
    reference: str = Field(min_length=3,max_length=120)
    operation_id: str = Field(pattern=r'^[A-Za-z0-9_-]{16,80}$')
    verified: bool = False

@router.post('/{resident_id}/transactions',status_code=201)
def record_transfer(resident_id:int,data:DepositTransfer,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner')
    if not data.verified or len(data.reference.strip())<3:
        raise HTTPException(422, 'Confirm the actual external transfer and enter its reference.')
    s.get(Tenant,u.tenant_id,with_for_update=True)
    person=s.get(User,resident_id,with_for_update=True)
    if not person or person.tenant_id!=u.tenant_id or person.role not in ('resident','former_resident') or not has_deposit(s,person):
        raise HTTPException(404,'Deposit account not found')
    key=f'{resident_id}:{data.operation_id}'
    previous=meta(s,u.tenant_id,'resident_deposit_event',key)
    amount=paise(data.amount)
    if previous:
        if (previous['action'], previous['amount_paise'], previous['reference'])!=(data.action,amount,data.reference.strip()):
            raise HTTPException(409,'This operation ID has already been used.')
        return ledger(s,u.tenant_id,resident_id)
    state=ledger(s,u.tenant_id,resident_id)
    if any(e['action']==data.action and e['reference'].casefold()==data.reference.strip().casefold() for e in state['entries']):
        raise HTTPException(409,'This transfer reference has already been recorded.')
    if data.action=='collect':
        if person.role!='resident' or state['refunded_paise'] or amount>state['outstanding_paise']:
            raise HTTPException(409,'Collection exceeds the outstanding deposit or the account is closed.')
    elif amount>state['held_paise']:
        raise HTTPException(409,'Refund exceeds the deposit actually collected and still held.')
    put(s,u.tenant_id,'resident_deposit_event',key,{
        'resident_id':resident_id,'action':data.action,'amount_paise':amount,
        'reference':data.reference.strip(),'at':iso(now()),'recorded_by':u.id})
    audit(s,u,'resident_deposit_'+data.action,{'resident_id':resident_id,'receipt_id':key,'amount_paise':amount})
    commit(s)
    return ledger(s,u.tenant_id,resident_id)

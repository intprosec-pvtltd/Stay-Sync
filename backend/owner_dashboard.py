"""Lightweight overview: real rent and assignment data, tenant scoped."""
from collections import defaultdict
from decimal import Decimal
from datetime import date
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session
from main import User, Invoice, Payment, Ticket, current, db, role, _platform_user_enabled
from v2_api import Room
from v3_api import Document, property_rows
from meal_polls import IST
from datetime import datetime

router=APIRouter(prefix='/api/v3/owner-dashboard', tags=['Owner overview'])
def month_before(period,n):
    y,m=map(int,period.split('-'))
    total=y*12+m-1-n
    return f'{total//12:04d}-{total%12+1:02d}'

@router.get('')
def dashboard(property_id:int|None=Query(None,ge=0),period:str|None=Query(None,pattern=r'^\d{4}-(0[1-9]|1[0-2])$'),
              u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner','manager')
    period=period or datetime.now(IST).strftime('%Y-%m')
    from v3_api import property_exists
    if property_id is not None:property_exists(s,u,property_id)
    properties=[{'id':p['id'],'name':p['name']} for p in property_rows(s,u) if not p.get('archived')]
    metadata={(d.kind,d.key):d.payload for d in s.scalars(select(Document).where(Document.tenant_id==u.tenant_id,
        Document.kind.in_(['resident_meta','room_meta'])))}
    def pid(kind,identifier):return int(metadata.get((kind,str(identifier)),{}).get('property_id',0))
    def selected(kind,identifier):return property_id is None or pid(kind,identifier)==property_id
    people={p.id:p for p in s.scalars(select(User).where(User.tenant_id==u.tenant_id,User.role.in_(['resident','former_resident'])))}
    active=[p for p in people.values() if p.role=='resident' and selected('resident_meta',p.id) and _platform_user_enabled(s,p.id)]
    rooms=[r for r in s.scalars(select(Room).where(Room.tenant_id==u.tenant_id)) if selected('room_meta',r.id)]
    room_keys={(pid('room_meta',r.id),r.name) for r in rooms}
    # Include disabled residents still holding a physical assignment, matching allocation_check.
    occupied=sum(1 for p in people.values() if p.role=='resident' and (pid('resident_meta',p.id),p.room) in room_keys)
    capacity=sum(r.beds for r in rooms)
    months=[month_before(period,i) for i in reversed(range(6))]
    invoices=[i for i in s.scalars(select(Invoice).where(Invoice.tenant_id==u.tenant_id,Invoice.period.in_(months))) if selected('resident_meta',i.resident_id)]
    summary=[]
    for m in months:
        rows=[i for i in invoices if i.period==m]
        billed=sum((i.amount for i in rows),Decimal(0)); paid=sum((i.paid for i in rows),Decimal(0))
        summary.append({'period':m,'billed':str(billed),'collected':str(paid),'outstanding':str(sum((max(Decimal(0),i.amount-i.paid) for i in rows),Decimal(0)))})
    pending=[p for p in s.scalars(select(Payment).where(Payment.tenant_id==u.tenant_id,Payment.status=='pending')) if selected('resident_meta',p.resident_id)]
    tickets=[t for t in s.scalars(select(Ticket).where(Ticket.tenant_id==u.tenant_id,Ticket.status!='resolved')) if selected('resident_meta',t.resident_id)]
    recent=[p for p in s.scalars(select(Payment).where(Payment.tenant_id==u.tenant_id).order_by(Payment.id.desc()).limit(100)) if selected('resident_meta',p.resident_id)][:5]
    return {'properties':properties,'period':period,'active_residents':len(active),'rooms':len(rooms),
        'beds':capacity,'assigned_beds':occupied,'vacant_beds':max(0,capacity-occupied),
        'unassigned_residents':sum(1 for p in active if (pid('resident_meta',p.id),p.room) not in room_keys),
        'pending_payments':len(pending),'open_complaints':len(tickets),'rent':summary[-1],'trend':summary,
        'recent_payments':[{'id':p.id,'name':people[p.resident_id].name if p.resident_id in people else 'Former resident',
            'amount':str(p.amount),'status':p.status,'created_at':p.created_at.isoformat()} for p in recent],
        'property_filter_basis':'current_assignment'}

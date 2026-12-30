"""Release 6041 integration regression coverage; run with isolated QA databases."""
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from main import SessionLocal, Tenant, User, Invoice, Payment
from platform_api import AdminUser
from v2_api import Room
from v3_api import OwnerResidentInvite, allocation_check, invite_resident, put
from short_stay import (Action, Booking, BookingSharing, Event, Inventory,
                        PropertyRatesInput, RequestInput, RoomSharing, act,
                        create, discover, free_places, effective_inventory,
                        rooms, set_property_rates, today)
from account_deletion import EraseConfirm, admin_delete, admin_preview
from phone_auth import login_number
from customer_support import HelpTicket, HelpMessage
from help_extensions import HelpFile
from organization_deletion import organization_plan


def person(s, tenant, role, room='', name='QA'):
    u=User(tenant_id=tenant.id, role=role, room=room, name=name,
           email=f'{uuid4().hex}@example.test', password_hash='not-a-real-password')
    s.add(u);s.flush()
    return u


def test_automatic_vacancy_and_locked_monthly_allocation(monkeypatch):
    monkeypatch.setattr('short_stay.send_invite',lambda *args,**kwargs:None)
    with SessionLocal() as s:
        t=Tenant(name='6041 capacity');s.add(t);s.flush()
        owner=person(s,t,'owner')
        r=Room(tenant_id=t.id,name='6041-A',beds=6);s.add(r);s.flush()
        for n in range(1,5):
            p=person(s,t,'resident',r.name)
            put(s,t.id,'resident_meta',p.id,{'property_id':0,'bed':n})
        s.commit()
        set_property_rates(0,PropertyRatesInput(nightly=45000),owner,s)
        day=today();end=day+timedelta(days=2)
        assert s.get(Inventory,r.id) is None
        listing=next(x for x in discover(day,end,2,False,s) if x['room_id']==r.id)
        assert listing['available_beds']==2 and listing['total']==180000
        assert listing['booking_mode']=='per_bed'
        assert s.get(Inventory,r.id) is None  # discovery never writes
        data=RequestInput(room_id=r.id,name='QA Guest',email='qa-guest@example.test',
                          phone='+919000000041',arrival=day,departure=end,guests=1)
        one=create(s,data);two=create(s,data)
        act(one['id'],Action(action='approve'),owner,s)
        assert free_places(s,effective_inventory(s,r),day,end)==1
        # The other free bed may be assigned to a monthly resident; the pending
        # request then cannot be approved. Approved short stays are protected.
        allocation_check(s,owner,r.name,5,0)
        p=person(s,t,'resident',r.name)
        put(s,t.id,'resident_meta',p.id,{'property_id':0,'bed':5});s.commit()
        with pytest.raises(HTTPException) as e:
            act(two['id'],Action(action='approve'),owner,s)
        assert e.value.status_code==409;s.rollback()
        with pytest.raises(HTTPException) as e:
            allocation_check(s,owner,r.name,6,0)
        assert e.value.status_code==409;s.rollback()
        # Future approved reservation and existing monthly occupancy still
        # constrain the room after a rate edit or disabling new bookings.
        set_property_rates(0,PropertyRatesInput(nightly=50000,enabled=False),owner,s)
        assert not any(x['room_id']==r.id for x in discover(day,end,1,False,s))
        assert s.get(Booking,one['id']).total==90000


def test_phone_only_invitation_and_linked_admin_resident(monkeypatch):
    with SessionLocal() as s:
        t=Tenant(name='6041 phone');s.add(t);s.flush()
        owner=person(s,t,'owner')
        admin=AdminUser(name='QA admin',email=f'{uuid4().hex}@example.test',password_hash='none',is_active=1)
        s.add(admin);s.commit()
        phone='+919000604141'
        result=invite_resident(OwnerResidentInvite(name='Phone only',phone=phone,email=None),owner,s)
        resident=s.get(User,result['id'])
        assert login_number(s,resident)==phone
        assert resident.email.endswith('@staysync.invalid')
        s.add(Invoice(tenant_id=t.id,resident_id=resident.id,period='2026-12',amount=100,paid=0,due_date='2026-12-31'))
        s.commit()
        review=admin_preview(resident.id,admin,s)
        assert review['eligible'] and review['history_retained']
        assert review['confirmation_phone']==phone
        out=admin_delete(resident.id,EraseConfirm(confirm_phone=phone),admin,s)
        assert out['history_retained'] and out['access_revoked']
        assert s.get(User,resident.id).role=='former_resident'
        assert s.scalar(select(Invoice).where(Invoice.resident_id==resident.id))


def test_last_owner_deletes_only_confirmed_organization():
    with SessionLocal() as s:
        t=Tenant(name='6041 delete target');other=Tenant(name='6041 unrelated')
        s.add_all([t,other]);s.flush()
        owner=person(s,t,'owner');resident=person(s,t,'resident');survivor=person(s,other,'owner')
        r=Room(tenant_id=t.id,name='6041 delete room',beds=2);s.add(r);s.flush()
        invoice=Invoice(tenant_id=t.id,resident_id=resident.id,period='2026-12',amount=100,paid=0,due_date='2026-12-31');s.add(invoice);s.flush()
        s.add(Payment(tenant_id=t.id,resident_id=resident.id,invoice_id=invoice.id,amount=10,reference='6041-QA',status='pending'))
        s.add(RoomSharing(room_id=r.id,shared=True,dirty_beds=0))
        helpid=uuid4().hex
        s.add(HelpTicket(id=helpid,user_id=resident.id,tenant_id=t.id,category='account'))
        s.add(HelpMessage(ticket_id=helpid,sender='customer',body='QA message'))
        fid=uuid4().hex;s.add(HelpFile(id=fid,ticket_id=helpid,name='qa.txt',mime='text/plain',content=b'qa',sender='customer'))
        admin=AdminUser(name='QA admin',email=f'{uuid4().hex}@example.test',password_hash='none',is_active=1);s.add(admin)
        put(s,t.id,'profile',owner.id,{'phone':'qa'})
        put(s,other.id,'profile',survivor.id,{'phone':'keep'})
        s.commit()
        tid,oid,rid,inv,other_id,keep_id=t.id,owner.id,r.id,invoice.id,other.id,survivor.id
        email=owner.email
        assert admin_preview(oid,admin,s)['requires_organization_confirmation']
        with pytest.raises(HTTPException):
            admin_delete(oid,EraseConfirm(confirm_email=email),admin,s)
        s.rollback()
        assert s.get(Tenant,tid) is not None
        out=admin_delete(oid,EraseConfirm(confirm_email=email,confirm_organization=True),admin,s)
        assert out['organization_deleted'] and out['tenant_id']==tid
        s.expire_all()
        assert s.get(Tenant,tid) is None
        assert s.get(User,oid) is None
        assert s.get(Room,rid) is None and s.get(RoomSharing,rid) is None
        assert s.get(Invoice,inv) is None and s.get(HelpFile,fid) is None
        assert s.get(Tenant,other_id) is not None and s.get(User,keep_id) is not None

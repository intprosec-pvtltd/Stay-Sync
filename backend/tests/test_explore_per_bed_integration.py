"""Cross-product regression: one guest reserves one bed, not a six-bed room."""
import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

import main
import v3_api
from main import SessionLocal, Tenant, User, passwords
from phone_auth import assign_login_phone
from short_stay import Booking, Night, today
from v2_api import Room
from v3_api import put


def test_property_rate_six_beds_and_bridge(monkeypatch):
    monkeypatch.setenv('SHORT_STAY_INTEGRATION_KEY','q'*40)
    monkeypatch.setenv('PUSH_ENABLED','0')
    monkeypatch.setenv('TRIAL_ENFORCEMENT_ENABLED','false')
    monkeypatch.setattr(v3_api,'send_recovery_email',lambda *args,**kwargs:None)
    marker=uuid.uuid4().hex
    phone='9'+str(int(marker[:12],16)%1000000000).zfill(9)
    owner_email=marker+'@example.test'
    password='Qa123456!'
    with SessionLocal.begin() as s:
        tenant=Tenant(name='Six bed PG');s.add(tenant);s.flush();tid=tenant.id
        u=User(tenant_id=tid,name='QA owner',email=owner_email,password_hash=passwords.hash(password),role='owner',room='')
        s.add(u);s.flush();uid=u.id
        assign_login_phone(s,u,phone)
        put(s,tid,'primary_property',0,{'address':'1 Test Road','city':'Bengaluru'})
        room=Room(tenant_id=tid,name='Six beds',beds=6);s.add(room);s.flush();rid=room.id
    client=TestClient(main.app)
    key={'X-Short-Stay-Key':'q'*40}
    def call(method,path,expected=200,headers=None,**kwargs):
        response=client.request(method,path,headers=headers or {},**kwargs)
        assert response.status_code==expected,response.text
        return response.json()
    owner={'Authorization':'Bearer '+call('POST','/api/login',json={'email':owner_email,'password':password})['token']}
    for identifier in (phone,'+91'+phone,owner_email):
        identity=call('POST','/api/explore/account-credentials',headers=key,
                      json={'email':identifier,'password':password})
        assert identity['owner_id']==uid and identity['tenant_id']==tid and identity['role']=='owner'
    call('POST','/api/explore/account-credentials',401,headers=key,json={'email':phone,'password':'wrong'})
    call('POST','/api/explore/account-credentials',403,json={'email':phone,'password':password})
    call('POST','/api/explore/linked-owner-properties',403,headers=key,json={'owner_id':uid,'tenant_id':tid+1})
    base='/api/v3/short-stay';public='/api/short-stay'
    call('PUT',base+'/properties/0/rates',headers=owner,json={'nightly':35000})
    dates={'arrival':today().isoformat(),'departure':(today()+timedelta(days=3)).isoformat()}
    def room_availability(guests=1):
        rows=call('GET',public+'/availability',headers=key,params=dates|{'guests':guests})
        return next((r for r in rows if r['room_id']==rid),None)
    def catalog():
        rows=call('GET','/api/explore/admin-properties',headers=key,params={'after':tid-1})['properties']
        entry=next(p for p in rows if p['tenant_id']==tid and p['property_id']==0)
        assert 'email' not in entry and 'phone' not in entry
        status=call('POST','/api/explore/status',headers=key,json={'properties':[{'tenant_id':tid,'property_id':0}]})[0]
        assert status['monthly_available_beds']==entry['monthly_available_beds']
        assert status['short_stay_available_beds']==entry['short_stay_available_beds']
        return entry
    call('GET','/api/explore/admin-properties',403)
    assert room_availability()['available_beds']==6
    assert room_availability()['booking_mode']=='per_bed'
    assert catalog()['short_stay_available_beds']==6
    assert catalog()['monthly_available_beds']==6
    payload={'room_id':rid,'name':'QA guest','email':marker+'guest@example.test','phone':'9876543210','food':False,'guests':1,**dates}
    # Stale or explicitly incorrect booking type must not create a full-room reservation.
    call('POST',public+'/requests',409,headers=key,json=payload|{'booking_mode':'private_room'})
    ep=payload|{'booking_mode':'per_bed','request_key':str(uuid.uuid4()),'expected_total':105000,'tenant_id':tid,'property_id':0}
    call('POST',public+'/explore-requests',409,headers=key,json=ep|{'expected_total':1})
    first=call('POST',public+'/explore-requests',201,headers=key,json=ep)
    assert call('POST',public+'/explore-requests',201,headers=key,json=ep)['id']==first['id']
    call('POST',public+'/explore-requests',409,headers=key,json=ep|{'guests':2})
    assert first['booking_mode']=='per_bed' and first['reserved_beds']==1 and first['total']==105000
    path=base+'/bookings/'+first['id']+'/action'
    confirmed=call('POST',path,headers=owner,json={'action':'approve'})
    assert confirmed['reserved_beds']==1 and confirmed['booking_mode']=='per_bed'
    assert room_availability()['available_beds']==5
    assert room_availability(5)['available_beds']==5
    assert room_availability(6) is None
    assert catalog()['short_stay_available_beds']==5
    assert catalog()['monthly_available_beds']==5
    call('POST',path,headers=owner,json={'action':'check_in'})
    assert room_availability()['available_beds']==5
    owner_inventory=call('GET',base+'/rooms',headers=owner)['rooms']
    assert next(r for r in owner_inventory if r['room_id']==rid)['settings']['available_beds_today']==5
    with SessionLocal() as s:
        assert not s.scalar(select(Night.booking_id).where(Night.room_id==rid))
        assert s.get(Booking,first['id']).guests==1
    call('POST',public+'/requests',409,headers=key,json=payload|{'guests':6,'booking_mode':'per_bed'})
    second=call('POST',public+'/requests',201,headers=key,json=payload|{'guests':5,'booking_mode':'per_bed'})
    assert second['total']==525000
    call('POST',base+'/bookings/'+second['id']+'/action',headers=owner,json={'action':'approve'})
    assert room_availability() is None
    assert catalog()['short_stay_available_beds']==0
    call('POST',base+'/bookings/'+second['id']+'/action',headers=owner,json={'action':'cancel'})
    assert room_availability()['available_beds']==5
    call('POST',path,headers=owner,json={'action':'payment','amount':105000,'reference':'QA payment reference'})
    call('POST',path,headers=owner,json={'action':'check_out'})
    assert room_availability()['available_beds']==5  # Only the actual reserved bed needs cleaning.
    call('POST',base+'/rooms/'+str(rid)+'/ready',headers=owner)
    assert room_availability()['available_beds']==6

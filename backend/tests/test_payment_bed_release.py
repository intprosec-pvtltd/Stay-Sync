"""API regression: six-bed inventory, guest and resident payment destination."""
import uuid
from decimal import Decimal
from datetime import timedelta
from urllib.parse import urlsplit,parse_qs
from fastapi.testclient import TestClient
import main, v3_api
from main import User,Tenant,Invoice,Payment,SessionLocal,passwords
from v2_api import Room
from short_stay import today, Night, RoomSharing
from sqlalchemy import select


def test_six_bed_booking_and_guest_checkout(monkeypatch):
    monkeypatch.setenv('SHORT_STAY_INTEGRATION_KEY','s'*40)
    monkeypatch.setenv('PUSH_ENABLED','0')
    monkeypatch.setenv('TRIAL_ENFORCEMENT_ENABLED','false')
    codes=[];monkeypatch.setattr(v3_api,'send_recovery_email',lambda email,code,**kw:codes.append(code))
    m=uuid.uuid4().hex;pw='TestPassword123!';email=m+'@example.test'
    with SessionLocal.begin() as s:
        t=Tenant(name='Six bed QA',upi_id='qaowner@example',bank_holder='QA Owner');s.add(t);s.flush()
        s.add(User(tenant_id=t.id,name='Owner',email=email,password_hash=passwords.hash(pw),role='owner',room=''))
        r=Room(tenant_id=t.id,name='Six bed room',beds=6);s.add(r);s.flush();rid=r.id
    c=TestClient(main.app);b='/api/v3/short-stay';pub='/api/short-stay';key={'X-Short-Stay-Key':'s'*40}
    def req(method,path,code=200,headers=None,**kw):
        response=c.request(method,path,headers=headers,**kw);assert response.status_code==code,response.text;return response.json()
    owner={'Authorization':'Bearer '+req('POST','/api/login',json={'email':email,'password':pw})['token']}
    config={'nightly':10000,'capacity':6,'deposit':1000}
    assert req('PUT',f'{b}/rooms/{rid}',headers=owner,json=config)['shared'] is True
    # Simulate an old inventory row created before the room-sharing table existed.
    with SessionLocal.begin() as s:s.delete(s.get(RoomSharing,rid))
    dates={'arrival':today().isoformat(),'departure':(today()+timedelta(days=2)).isoformat()}
    def search(n):return [r for r in req('GET',pub+'/availability',headers=key,params=dates|{'guests':n}) if r['room_id']==rid]
    def create(n):return req('POST',pub+'/requests',201,key,json=dates|{'room_id':rid,'guests':n,'name':'QA Guest','email':m+str(n)+'@example.test','phone':'9876543210'})
    def action(bid,action,code=200,**data):return req('POST',f'{b}/bookings/{bid}/action',code,owner,json={'action':action}|data)
    assert search(1)[0]['available_beds']==6
    first=create(1);assert first['shared'] and first['total']==21000
    first=action(first['id'],'approve');assert first['status']=='approved'
    first_code=codes[-1]
    assert search(1)[0]['available_beds']==5 and search(5)[0]['total']==101000
    assert next(r for r in req('GET',b+'/rooms',headers=owner)['rooms'] if r['room_id']==rid)['settings']['available_beds_today']==5
    assert not search(6)
    guest={'Authorization':'Bearer '+req('POST',pub+'/guest/login',json={'booking_id':first['id'],'secret':first_code,'password':'GuestPass12345!'})['token']}
    q=req('POST',pub+'/guest/upi-checkout',headers=guest)
    assert parse_qs(urlsplit(q['upi_uri']).query)['pa']==['qaowner@example'] and q['amount_cents']==21000
    assert req('GET',pub+'/guest/booking',headers=guest)['paid']==0
    second=create(5);third=create(1)
    action(second['id'],'approve');action(third['id'],'approve',409)
    assert not search(1)
    action(second['id'],'cancel');assert search(1)[0]['available_beds']==5
    req('PUT',f'{b}/rooms/{rid}',409,owner,json=config|{'shared':False})
    with SessionLocal() as s:assert not s.scalars(select(Night).where(Night.room_id==rid)).all()


def test_resident_checkout_is_scoped_and_does_not_pay_invoice(monkeypatch):
    m=uuid.uuid4().hex;pw='TestPassword123!'
    with SessionLocal.begin() as s:
        t=Tenant(name='Rent QA',upi_id='qaowner@example',bank_holder='QA Owner');s.add(t);s.flush()
        residents=[User(tenant_id=t.id,name='Resident',email=m+str(i)+'@example.test',password_hash=passwords.hash(pw),role='resident',room='') for i in range(2)];s.add_all(residents);s.flush()
        inv=Invoice(tenant_id=t.id,resident_id=residents[0].id,period='2026-12',amount=Decimal('1200.00'),paid=Decimal('200.00'),due_date='2026-12-30');s.add(inv);s.flush();iid=inv.id;tid=t.id;uid=residents[0].id
    c=TestClient(main.app)
    def token(n):return {'Authorization':'Bearer '+c.post('/api/login',json={'email':m+str(n)+'@example.test','password':pw}).json()['token']}
    path=f'/api/v3/invoices/{iid}/upi-checkout';auth=token(0);other=token(1)
    assert c.post(path,headers=other,json={'amount_paise':100000}).status_code==404
    assert c.post(path,headers=auth,json={'amount_paise':100001}).status_code==409
    q=c.post(path,headers=auth,json={'amount_paise':100000});assert q.status_code==200,q.text
    p=parse_qs(urlsplit(q.json()['upi_uri']).query);assert p['pa']==['qaowner@example'] and p['am']==['1000.00']
    with SessionLocal.begin() as s:
        assert s.get(Invoice,iid).paid==Decimal('200.00')
        s.add(Payment(tenant_id=tid,resident_id=uid,invoice_id=iid,amount=Decimal('100.00'),reference='QA-PENDING',status='pending'))
    assert c.post(path,headers=auth,json={'amount_paise':100000}).status_code==409

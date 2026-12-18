"""Run in a fresh local QA database; email delivery is mocked."""
import uuid
from datetime import timedelta
from fastapi.testclient import TestClient
from main import app, SessionLocal, Tenant, User, passwords
from platform_api import AdminUser
from v2_api import Room
from short_stay import today, Booking, Night
import v3_api


def test_booking_lifecycle_and_isolation(monkeypatch):
    monkeypatch.setenv('SHORT_STAY_INTEGRATION_KEY','x'*40)
    monkeypatch.setenv('PUSH_ENABLED','0')
    monkeypatch.setenv('TRIAL_ENFORCEMENT_ENABLED','false')
    monkeypatch.setenv('PLATFORM_ADMIN_JWT_SECRET','short-stay-test-secret-32-characters')
    codes=[];emails=[]
    def capture(email,code,**kw):
        codes.append(code);emails.append(kw)
    monkeypatch.setattr(v3_api,'send_recovery_email',capture)
    marker=uuid.uuid4().hex;secret='TestPassword123!'
    addresses=[f'{r}-{marker}@example.com' for r in ('admin','owner','other')]
    with SessionLocal.begin() as s:
        t=Tenant(name='Short stay QA');other=Tenant(name='Other QA');s.add_all([t,other]);s.flush()
        s.add(AdminUser(email=addresses[0],name='QA Admin',password_hash=passwords.hash(secret)))
        s.add_all([User(tenant_id=t.id,name='Owner',email=addresses[1],password_hash=passwords.hash(secret),role='owner'),User(tenant_id=other.id,name='Other',email=addresses[2],password_hash=passwords.hash(secret),role='owner')])
        r=Room(tenant_id=t.id,name='QA dedicated '+marker[:8],beds=2);s.add(r);s.flush();rid=r.id
    c=TestClient(app)
    def request(method,path,status=200,headers=None,**kw):
        response=c.request(method,path,headers=headers,**kw);assert response.status_code==status,response.text;return response.json()
    admin={'Authorization':'Bearer '+request('POST','/api/platform/auth/login',json={'email':addresses[0],'password':secret})['access_token']}
    owner={'Authorization':'Bearer '+request('POST','/api/login',json={'email':addresses[1],'password':secret})['token']}
    other={'Authorization':'Bearer '+request('POST','/api/login',json={'email':addresses[2],'password':secret})['token']}
    key={'X-Short-Stay-Key':'x'*40};base='/api/v3/short-stay';public='/api/short-stay'
    request('PUT','/api/platform/short-stay/settings',headers=admin,json={'enabled':True})
    config={'nightly':75000,'capacity':2,'shared':False,'food_daily':25000,'deposit':50000}
    request('PUT',f'{base}/rooms/{rid}',404,headers=other,json=config)
    request('PUT',f'{base}/rooms/{rid}',headers=owner,json=config)
    dates={'arrival':today().isoformat(),'departure':(today()+timedelta(days=3)).isoformat()}
    request('GET',public+'/availability',403,params=dates)
    assert any(r['room_id']==rid for r in request('GET',public+'/availability',headers=key,params=dates))
    payload={'room_id':rid,'name':'QA Guest','email':f'guest-{marker}@example.com','phone':'9876543210','guests':1,'food':True,**dates}
    request('POST',base+'/bookings',405,headers=owner,json=payload)
    request('POST',public+'/requests',403,headers=owner,json=payload)
    first=request('POST',public+'/requests',201,headers=key,json=payload);second=request('POST',public+'/requests',201,headers=key,json=payload)
    path=f'{base}/bookings/{first["id"]}/action'
    request('POST',path,404,headers=other,json={'action':'approve'})
    check=f'{base}/bookings/{first["id"]}/availability'
    request('GET',check,404,headers=other)
    assert request('GET',check,headers=owner)['available'] is True
    b=request('POST',path,headers=owner,json={'action':'approve','response_note':'Room confirmed'});assert b['total']==350000 and b['email_status']=='accepted'
    request('POST',f'{base}/bookings/{second["id"]}/action',409,headers=owner,json={'action':'approve'})
    assert request('GET',f'{base}/bookings/{second["id"]}/availability',headers=owner)['available'] is False
    assert request('GET',public+'/requests/'+first['id'],headers=key)['response_note']=='Room confirmed'
    rejected=request('POST',f'{base}/bookings/{second["id"]}/action',headers=owner,json={'action':'reject','response_note':'Room unavailable'})
    assert rejected['status']=='rejected' and rejected['response_note']=='Room unavailable'
    assert rejected['email_status']=='accepted' and codes[-1]==''
    assert 'Room unavailable' in emails[-1]['body']
    assert 'Room confirmed' in emails[0]['body']
    request('POST',public+'/guest/login',401,json={'booking_id':second['id'],'secret':codes[0],'password':'GuestPass12345!'})
    assert request('GET',public+'/requests/'+second['id'],headers=key)['response_note']=='Room unavailable'
    assert not any(r['room_id']==rid for r in request('GET',public+'/availability',headers=key,params=dates))
    guest={'Authorization':'Bearer '+request('POST',public+'/guest/login',json={'booking_id':b['id'],'secret':codes[0],'password':'GuestPass12345!'})['token']}
    request('POST',public+'/guest/login',401,json={'booking_id':b['id'],'secret':codes[0],'password':'GuestPass12345!'})
    request('GET','/api/v3/state',401,headers=guest)
    request('GET',public+'/guest/services',403,headers=guest)
    request('POST',path,409,headers=owner,json={'action':'check_in'})
    request('POST',path,headers=owner,json={'action':'payment','amount':50000,'reference':'QA deposit received'})
    request('POST',path,headers=owner,json={'action':'check_in'})
    request('GET',public+'/guest/services',headers=guest)
    request('POST',public+'/guest/services',headers=guest,json={'body':'Need clean towels'})
    request('POST',public+'/guest/checkout',headers=guest)
    request('POST',path,409,headers=owner,json={'action':'check_out'})
    request('POST',path,headers=owner,json={'action':'payment','amount':300000,'reference':'QA cash receipt'})
    request('POST',path,headers=owner,json={'action':'check_out'})
    request('GET',public+'/guest/services',401,headers=guest)
    request('GET',public+'/guest/booking',401,headers=guest)
    request('POST',path,headers=owner,json={'action':'refund','amount':50000,'reference':'QA deposit refund'})
    request('POST',f'{base}/rooms/{rid}/ready',headers=owner)
    assert any(r['room_id']==rid for r in request('GET',public+'/availability',headers=key,params=dates))
    request('POST',public+'/guest/logout',401,headers=guest)
    request('GET',public+'/guest/booking',401,headers=guest)

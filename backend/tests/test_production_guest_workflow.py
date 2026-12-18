"""Run in a fresh local QA database; email delivery is mocked."""
import uuid, os
import pytest
if os.getenv("STAYSYNC_QA_ONLY")!="1" or not os.getenv("DATABASE_URL","").startswith("sqlite:///") or os.getenv("STAYSYNC_ENV")=="production":
    pytest.skip("Explicit isolated QA SQLite database required",allow_module_level=True)
from datetime import timedelta
from fastapi.testclient import TestClient
from main import app, SessionLocal, Tenant, User, passwords
from platform_api import AdminUser
from v2_api import Room
from short_stay import today, Booking, Night
import v3_api


def test_production_guest_community_and_settlement(monkeypatch):
    monkeypatch.setenv('SHORT_STAY_INTEGRATION_KEY','x'*40)
    monkeypatch.setenv('PUSH_ENABLED','0')
    monkeypatch.setenv('TRIAL_ENFORCEMENT_ENABLED','false')
    monkeypatch.setenv('PLATFORM_ADMIN_JWT_SECRET','short-stay-test-secret-32-characters')
    codes=[];emails=[]
    def capture(email,code,**kw):
        codes.append(code);emails.append(kw)
    monkeypatch.setattr(v3_api,'send_recovery_email',capture)
    marker=uuid.uuid4().hex;secret='TestPassword123!'
    addresses=[f'{r}-{marker}@example.com' for r in ('admin','owner','other','resident')]
    with SessionLocal.begin() as s:
        t=Tenant(name='Short stay QA');other=Tenant(name='Other QA');s.add_all([t,other]);s.flush()
        s.add(AdminUser(email=addresses[0],name='QA Admin',password_hash=passwords.hash(secret)))
        s.add_all([User(tenant_id=t.id,name='Owner',email=addresses[1],password_hash=passwords.hash(secret),role='owner'),User(tenant_id=other.id,name='Other',email=addresses[2],password_hash=passwords.hash(secret),role='owner')])
        r=Room(tenant_id=t.id,name='QA dedicated '+marker[:8],beds=2);s.add(r);s.flush();rid=r.id
        monthly=Room(tenant_id=t.id,name='QA monthly '+marker[:8],beds=2);s.add(monthly);s.flush()
        resident=User(tenant_id=t.id,name='QA Resident',email=addresses[3],password_hash=passwords.hash(secret),role='resident',room=monthly.name);s.add(resident);s.flush()
        v3_api.put(s,t.id,'resident_meta',resident.id,{'property_id':0,'bed':1})
        v3_api.put(s,t.id,'property',1,{'name':'Other property','archived':False})
    c=TestClient(app)
    def request(method,path,status=200,headers=None,**kw):
        response=c.request(method,path,headers=headers,**kw);assert response.status_code==status,response.text;return response.json()
    admin={'Authorization':'Bearer '+request('POST','/api/platform/auth/login',json={'email':addresses[0],'password':secret})['access_token']}
    owner={'Authorization':'Bearer '+request('POST','/api/login',json={'email':addresses[1],'password':secret})['token']}
    other={'Authorization':'Bearer '+request('POST','/api/login',json={'email':addresses[2],'password':secret})['token']}
    resident={'Authorization':'Bearer '+request('POST','/api/login',json={'email':addresses[3],'password':secret})['token']}
    key={'X-Short-Stay-Key':'x'*40};base='/api/v3/short-stay';public='/api/short-stay'
    request('PUT','/api/platform/short-stay/settings',headers=admin,json={'enabled':True})
    config={'nightly':75000,'capacity':2,'food_daily':25000,'deposit':50000,'shared':False}
    request('PUT',f'{base}/rooms/{rid}',404,headers=other,json=config)
    request('PUT',f'{base}/rooms/{rid}',headers=owner,json=config)
    dates={'arrival':today().isoformat(),'departure':(today()+timedelta(days=3)).isoformat()}
    request('GET',public+'/availability',403,params=dates)
    assert any(r['room_id']==rid for r in request('GET',public+'/availability',headers=key,params=dates))
    payload={'room_id':rid,'name':'QA Guest','email':f'guest-{marker}@example.com','phone':'9876543210','guests':1,'food':True,**dates}
    request('POST',base+'/bookings',405,headers=owner,json=payload)
    request('POST',public+'/requests',403,headers=owner,json=payload)
    if any(getattr(r,'path','')==public+'/explore-requests' for r in app.routes):
        quote=payload|{'request_key':str(uuid.uuid4()),'expected_total':350000}
        request('POST',public+'/explore-requests',409,headers=key,json=quote|{'expected_total':3500})
        first=request('POST',public+'/explore-requests',201,headers=key,json=quote)
        assert request('POST',public+'/explore-requests',201,headers=key,json=quote)['id']==first['id']
        second=request('POST',public+'/explore-requests',201,headers=key,json=quote|{'request_key':str(uuid.uuid4())})
    else:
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
    assert '<table' in emails[0]['html'] and 'First visit' in emails[0]['html']
    request('POST',public+'/guest/login',401,json={'booking_id':second['id'],'secret':codes[0],'password':'GuestPass12345!'})
    assert request('GET',public+'/requests/'+second['id'],headers=key)['response_note']=='Room unavailable'
    assert not any(r['room_id']==rid for r in request('GET',public+'/availability',headers=key,params=dates))
    request('POST',public+'/guest/login',409,json={'booking_id':b['id'],'secret':'GuestPass12345!','mode':'signin'})
    guest={'Authorization':'Bearer '+request('POST',public+'/guest/login',json={'booking_id':' '+b['id'].upper()+'\n','secret':codes[0],'password':'GuestPass12345!','mode':'activate'})['token']}
    request('POST',public+'/guest/login',409,json={'booking_id':b['id'],'secret':codes[0],'password':'GuestPass12345!','mode':'activate'})
    request('POST',public+'/guest/login',401,json={'booking_id':b['id'],'secret':codes[0],'password':'GuestPass12345!'})
    request('GET','/api/v3/state',401,headers=guest)
    request('GET',public+'/guest/services',403,headers=guest)
    request('GET',public+'/guest/community',403,headers=guest)
    request('POST','/api/v3/messages',201,headers=resident,json={'property_id':0,'body':'Private pre-stay history'})
    request('POST',path,409,headers=owner,json={'action':'check_in'})
    request('POST',path,headers=owner,json={'action':'payment','amount':50000,'reference':'QA deposit received'})
    request('POST',path,headers=owner,json={'action':'check_in'})
    request('GET',public+'/guest/services',headers=guest)
    # Password (not invitation) works for subsequent sign-in, and rotates session.
    old_guest=guest
    guest={'Authorization':'Bearer '+request('POST',public+'/guest/login',json={'booking_id':b['id'],'secret':'GuestPass12345!','password':''})['token']}
    request('GET',public+'/guest/community',401,headers=old_guest)
    request('POST',path,404,headers=other,json={'action':'reset_guest_access'})
    request('POST',path,headers=owner,json={'action':'reset_guest_access'})
    reset_code=codes[-1]
    assert 'Reset your guest password' in emails[-1]['body']
    # Existing login remains valid before the guest redeems the reset invitation.
    guest={'Authorization':'Bearer '+request('POST',public+'/guest/login',json={'booking_id':b['id'],'secret':'GuestPass12345!','mode':'signin'})['token']}
    old_guest=guest
    guest={'Authorization':'Bearer '+request('POST',public+'/guest/login',json={'booking_id':b['id'],'secret':reset_code,'password':'NewGuestPass123!','mode':'activate'})['token']}
    request('GET',public+'/guest/booking',401,headers=old_guest)
    request('POST',public+'/guest/login',401,json={'booking_id':b['id'],'secret':'GuestPass12345!','mode':'signin'})
    request('POST',public+'/guest/community',201,headers=guest,json={'body':'Hello from guest'})
    request('POST',public+'/guest/community',429,headers=guest,json={'body':'Too fast'})
    assert any(m['body']=='Hello from guest' for m in request('GET','/api/v3/messages?property_id=0',headers=owner))
    assert not any(m['body']=='Hello from guest' for m in request('GET','/api/v3/messages?property_id=0',headers=other))
    assert any(m['body']=='Hello from guest' for m in request('GET','/api/v3/messages?property_id=0',headers=resident))
    assert not any(m['body']=='Hello from guest' for m in request('GET','/api/v3/messages?property_id=1',headers=owner))
    request('POST','/api/v3/messages',201,headers=resident,json={'property_id':0,'body':'Welcome guest'})
    request('POST','/api/v3/messages',201,headers=owner,json={'property_id':1,'body':'Other property only'})
    messages=request('GET',public+'/guest/community',headers=guest)
    assert any(m['body']=='Welcome guest' for m in messages)
    assert all('author_phone' not in m and 'attachments' not in m for m in messages)
    assert not any(m['body'] in ('Other property only','Private pre-stay history') for m in messages)
    request('GET','/api/v3/state',401,headers=guest)
    request('POST',public+'/guest/services',headers=guest,json={'body':'Need clean towels'})
    request('POST',public+'/guest/review',headers=guest,json={'rating':4,'review':'Good short stay'})
    request('POST',public+'/guest/checkout',headers=guest)
    request('POST',path,409,headers=owner,json={'action':'check_out'})
    request('POST',path,headers=owner,json={'action':'payment','amount':300000,'reference':'QA cash receipt'})
    request('POST',path,headers=owner,json={'action':'check_out'})
    request('GET',public+'/guest/services',401,headers=guest)
    request('GET',public+'/guest/booking',401,headers=guest)
    request('POST',public+'/guest/login',401,json={'booking_id':b['id'],'secret':'GuestPass12345!','password':''})
    request('GET',public+'/guest/community',401,headers=guest)
    request('POST',public+'/guest/community',401,headers=guest,json={'body':'After checkout'})
    request('POST',path,409,headers=owner,json={'action':'refund','amount':350000,'reference':'Invalid full refund'})
    request('POST',path,headers=owner,json={'action':'refund','amount':25000,'reference':'QA deposit refund one'})
    request('POST',path,409,headers=owner,json={'action':'refund','amount':10000,'reference':'QA deposit refund one'})
    request('POST',path,headers=owner,json={'action':'refund','amount':25000,'reference':'QA deposit refund two'})
    request('POST',path,409,headers=owner,json={'action':'refund','amount':1,'reference':'Invalid excess refund'})
    request('POST',public+'/guest/review',401,headers=guest,json={'rating':4,'review':'Good short stay'})
    assert any(r['review']=='Good short stay' for r in request('GET',base+'/property-reviews',headers=owner))
    assert not any(r['review']=='Good short stay' for r in request('GET',base+'/property-reviews',headers=other))
    request('PUT','/api/v3/app-feedback',headers=owner,json={'rating':4,'comment':'QA owner app feedback'})
    assert request('GET','/api/v3/app-feedback',headers=owner)['feedback']['rating']==4
    request('PUT',base+'/property-reviews/mine',headers=resident,json={'rating':5,'review':'Good resident experience'})
    request('PUT',base+'/property-reviews/mine',headers=resident,json={'rating':4,'review':'Updated resident experience'})
    rows=request('GET',base+'/property-reviews',headers=owner)
    matching=[r for r in rows if r['source']=='Resident'];assert len(matching)==1 and matching[0]['rating']==4 and 'email' not in matching[0]
    request('GET',base+'/property-reviews',403,headers=resident)
    request('PUT','/api/v3/app-feedback',headers=resident,json={'rating':3,'comment':'QA resident app feedback'})
    request('GET','/api/v3/platform/app-feedback',401,headers=owner)
    feedback=request('GET','/api/v3/platform/app-feedback',headers=admin)['items']
    assert {r['role'] for r in feedback if r['comment'] in ('QA owner app feedback','QA resident app feedback')}=={'owner','resident'}


    request('POST',f'{base}/rooms/{rid}/ready',headers=owner)
    assert any(r['room_id']==rid for r in request('GET',public+'/availability',headers=key,params=dates))
    request('POST',public+'/guest/logout',401,headers=guest)
    request('GET',public+'/guest/booking',401,headers=guest)
    # Shared rooms reserve only requested beds. Each price uses the guest count.
    request('PUT',f'{base}/rooms/{rid}',headers=owner,json=config|{'shared':True})
    def make_shared():
        data=payload|{'food':False}
        if 'post' in app.openapi()['paths'].get(public+'/explore-requests',{}):
            return request('POST',public+'/explore-requests',201,headers=key,json=data|{'request_key':str(uuid.uuid4()),'expected_total':275000})
        return request('POST',public+'/requests',201,headers=key,json=data)
    a=make_shared();c2=make_shared();c3=make_shared()
    ap=f'{base}/bookings/{a["id"]}/action';cp=f'{base}/bookings/{c2["id"]}/action'
    assert a['total']==275000
    request('POST',ap,headers=owner,json={'action':'approve'})
    first_code=codes[-1]
    results=request('GET',public+'/availability',headers=key,params=dates)
    assert next(x for x in results if x['room_id']==rid)['available_beds']==1
    request('POST',cp,headers=owner,json={'action':'approve'})
    request('POST',f'{base}/bookings/{c3["id"]}/action',409,headers=owner,json={'action':'approve'})
    assert not any(x['room_id']==rid for x in request('GET',public+'/availability',headers=key,params=dates))
    request('POST',ap,headers=owner,json={'action':'payment','amount':50000,'reference':'shared deposit'})
    request('POST',ap,headers=owner,json={'action':'check_in'})
    g={'Authorization':'Bearer '+request('POST',public+'/guest/login',json={'booking_id':a['id'],'secret':first_code,'password':'AnotherGuest123!'})['token']}
    mq=request('GET',public+'/guest/services',headers=g)['meal_quote'];assert mq['amount']==75000
    request('POST',public+'/guest/meals',409,headers=g,json=mq|{'amount':1})
    request('POST',public+'/guest/meals',headers=g,json=mq)
    assert request('POST',ap,headers=owner,json={'action':'approve_meals'})['total']==350000
    request('POST',ap,409,headers=owner,json={'action':'approve_meals'})
    extended=(today()+timedelta(days=4)).isoformat()
    assert request('POST',public+'/guest/extension',headers=g,json={'departure':extended})['extension_amount']==100000
    assert request('POST',ap,headers=owner,json={'action':'approve_extension'})['total']==450000
    request('POST',ap,headers=owner,json={'action':'payment','amount':400000,'reference':'shared remaining balance'})
    request('POST',ap,headers=owner,json={'action':'check_out'})
    request('GET',public+'/guest/booking',401,headers=g)
    assert not any(x['room_id']==rid for x in request('GET',public+'/availability',headers=key,params=dates))
    request('POST',f'{base}/rooms/{rid}/ready',headers=owner)
    assert next(x for x in request('GET',public+'/availability',headers=key,params=dates) if x['room_id']==rid)['available_beds']==1
    request('GET',f'{base}/bookings/{a["id"]}/activity',headers=owner)
    request('GET',f'{base}/bookings/{a["id"]}/messages',404,headers=other)
    assert len(request('GET',base+'/bookings?limit=1&offset=1',headers=owner))==1


"""New release regression tests. Use an isolated QA database."""
import uuid
from datetime import timedelta
from fastapi.testclient import TestClient
from main import app,SessionLocal,Tenant,User,passwords
from platform_api import AdminUser
from v2_api import Room
from v3_api import put
from short_stay import RoomSharing,today
import phone_auth
import v3_api

def auth(c,email,password='QaTestPassword123!'):
    r=c.post('/api/login',json={'email':email,'password':password})
    assert r.status_code==200,r.text
    return {'Authorization':'Bearer '+r.json()['token']}

def test_mobile_release_role_permissions_and_guardrails(monkeypatch):
    monkeypatch.setenv('PLATFORM_ADMIN_JWT_SECRET','release-test-admin-secret-32-chars')
    marker=uuid.uuid4().hex;pw='QaTestPassword123!'
    with SessionLocal.begin() as s:
        t=Tenant(name='QA release');s.add(t);s.flush()
        s.add(AdminUser(name='QA Admin',email=marker+'a@example.test',password_hash=passwords.hash(pw)))
        s.add(User(name='QA owner',email=marker+'o@example.test',tenant_id=t.id,role='owner',password_hash=passwords.hash(pw),room=''))
    c=TestClient(app)
    r=c.post('/api/platform/auth/login',json={'email':marker+'a@example.test','password':pw})
    assert r.status_code==200,r.text
    admin={'Authorization':'Bearer '+r.json()['access_token']}
    owner=auth(c,marker+'o@example.test')
    public='/api/v3/mobile-release/android';admin_url='/api/platform/mobile-release/android'
    data={'latest_build':6029,'minimum_build':6028,'version':'1.0.6','store_url':'https://evil.example','notes':'QA update'}
    assert c.put(admin_url,headers=owner,json=data).status_code==401
    assert c.put(admin_url,headers=admin,json=data|{'minimum_build':6030}).status_code==422
    assert c.put('/api/platform/mobile-release/ios',headers=admin,json=data).status_code==422
    assert c.put(admin_url,headers=admin,json=data).status_code==200
    r=c.get(public);assert r.status_code==200
    assert r.headers['cache-control']=='no-store'
    assert r.json()['latest_build']==6029 and r.json()['minimum_build']==6028
    assert r.json()['store_url'].endswith('id=com.intprosec.pg_resident') and 'updated_by' not in r.json()
    assert c.put('/api/platform/mobile-release/ios',headers=admin,json=data|{'store_url':'https://apps.apple.com/in/app/id123456789'}).status_code==200
    assert c.get('/api/v3/mobile-release/ios').json()['latest_build']==6029
    assert c.put(admin_url,headers=admin,json={'latest_build':0,'minimum_build':0}).status_code==200

def test_copilot_role_filter_and_navigation(monkeypatch):
    monkeypatch.delenv('COPILOT_LLM_URL',raising=False)
    pw='QaTestPassword123!';marker=uuid.uuid4().hex
    with SessionLocal.begin() as s:
        t=Tenant(name='PRIVATE QA TEST TENANT');s.add(t);s.flush()
        for role in ('owner','resident','staff'):
            s.add(User(name='Private QA',email=marker+role+'@example.test',tenant_id=t.id,role=role,password_hash=passwords.hash(pw),room=''))
    c=TestClient(app);path='/api/v3/copilot'
    assert c.get(path+'/topics').status_code==401
    owner=auth(c,marker+'owner@example.test');resident=auth(c,marker+'resident@example.test');staff=auth(c,marker+'staff@example.test')
    topics=lambda h:{d['route'] for d in c.get(path+'/topics',headers=h).json()}
    assert 'shortStay' in topics(owner) and 'shortStay' not in topics(resident)
    assert 'mealPolls' in topics(resident) and 'mealPolls' not in topics(staff)
    r=c.post(path+'/ask',headers=resident,json={'question':'How do I pay my rent?'})
    assert r.status_code==200,r.text
    assert 'rent' in [d['route'] for d in r.json()['sources']]
    assert 'PRIVATE QA TEST TENANT' not in r.text
    r=c.post(path+'/ask',headers=resident,json={'question':'Short stay owner'}).json()
    assert all(d['route']!='shortStay' for d in r['sources'])
    assert c.post(path+'/ask',headers=resident,json={'question':'x'*401}).status_code==422

def test_phone_signup_without_property_and_server_gate(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET','qa-release-otp-secret-32-characters')
    monkeypatch.setenv('ALLOW_LEGACY_EMAIL_REGISTRATION','false')
    monkeypatch.setattr(phone_auth,'sms_config',lambda:('test','test','test',''))
    codes={};monkeypatch.setattr(phone_auth,'send_sms',lambda phone,code:codes.update({phone:code}))
    marker=uuid.uuid4().hex;phone='9'+str(uuid.uuid4().int%1000000000).zfill(9);pw='QaTestPassword123!'
    c=TestClient(app);base='/api/v3/phone'
    r=c.post(base+'/register/request',json={'phone':phone});assert r.status_code==200,r.text
    data={'phone':phone,'name':'New PG Owner','email':marker+'@example.test','password':pw,'code':codes['+91'+phone]}
    r=c.post(base+'/register',json=data);assert r.status_code==201,r.text
    r=c.post(base+'/login',json={'phone':phone,'password':pw});assert r.status_code==200,r.text
    h={'Authorization':'Bearer '+r.json()['token']}
    assert c.get('/api/v3/login-status',headers=h).json()['property_setup_pending']
    assert c.get('/api/v3/state',headers=h).status_code==200
    assert c.get('/api/v3/copilot/topics',headers=h).status_code==403
    assert c.post('/api/v3/entities/room',headers=h,json={'name':'Room','beds':6}).status_code==403
    r=c.put('/api/v3/property-onboarding',headers=h,json={'name':'QA PG','city':'Bengaluru','address':'Example Road 1','floor_count':2})
    assert r.status_code==200,r.text
    assert not c.get('/api/v3/login-status',headers=h).json()['property_setup_pending']
    assert c.get('/api/v3/copilot/topics',headers=h).status_code==200

def test_legacy_reservation_does_not_force_new_future_booking_private(monkeypatch):
    monkeypatch.setenv('SHORT_STAY_INTEGRATION_KEY','s'*40)
    monkeypatch.setattr(v3_api,'send_recovery_email',lambda *args,**kw:None)
    marker=uuid.uuid4().hex;pw='QaTestPassword123!'
    with SessionLocal.begin() as s:
        t=Tenant(name='QA PG');s.add(t);s.flush()
        s.add(User(name='Owner',email=marker+'@example.test',tenant_id=t.id,role='owner',password_hash=passwords.hash(pw),room=''))
        r=Room(name='Six beds',tenant_id=t.id,beds=6);s.add(r);s.flush();rid=r.id
    c=TestClient(app);h=auth(c,marker+'@example.test');key={'X-Short-Stay-Key':'s'*40}
    base='/api/v3/short-stay';public='/api/short-stay'
    def call(method,path,headers,status=200,**kw):
        result=c.request(method,path,headers=headers,**kw);assert result.status_code==status,result.text
        return result.json()
    config={'nightly':10000,'capacity':6,'shared':False}
    call('PUT',f'{base}/rooms/{rid}',h,json=config)
    def payload(start,end):
        return {'room_id':rid,'name':'Guest QA','email':marker+'g@example.test','phone':'9876543210','guests':1,'arrival':start.isoformat(),'departure':end.isoformat()}
    def request(start,end):return call('POST',public+'/requests',key,201,json=payload(start,end))
    def approve(b):return call('POST',f"{base}/bookings/{b['id']}/action",h,json={'action':'approve'})
    a=today();end=a+timedelta(days=2)
    old=approve(request(a,end));assert not old['shared']
    with SessionLocal.begin() as s:s.delete(s.get(RoomSharing,rid))
    def availability(start,finish):
        return [i for i in call('GET',public+'/availability',key,params={'arrival':start.isoformat(),'departure':finish.isoformat()}) if i['room_id']==rid]
    assert not availability(a,end)
    assert availability(end,end+timedelta(days=2))[0]['available_beds']==6
    new=approve(request(end,end+timedelta(days=2)))
    assert new['shared'] and new['reserved_beds']==1
    assert availability(end,end+timedelta(days=2))[0]['available_beds']==5

def test_optional_model_uses_retrieved_context_and_safe_source_routes(monkeypatch):
    import json
    import copilot
    monkeypatch.setenv('COPILOT_LLM_URL','https://model.example.test/v1/chat/completions')
    monkeypatch.setenv('COPILOT_LLM_MODEL','qa-model')
    seen=[]
    class Response:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def read(self,*args):return json.dumps({'choices':[{'message':{'content':'Open your rent screen.'}}]}).encode()
    def fake(request,**kw):
        seen.append(json.loads(request.data))
        return Response()
    monkeypatch.setattr(copilot,'urlopen',fake)
    result=copilot.grounded_answer('How can I pay my rent?','resident')
    assert result['mode']=='rag' and result['answer']=='Open your rent screen.'
    assert any(source['route']=='rent' for source in result['sources'])
    assert all(source['route']!='dues' for source in result['sources'])
    assert 'Documentation:' in seen[0]['messages'][0]['content']
    copilot.grounded_answer('Rent for abc@example.com','resident')
    assert len(seen)==1
    monkeypatch.setattr(copilot,'urlopen',lambda *a,**k:(_ for _ in ()).throw(OSError('offline')))
    assert copilot.grounded_answer('Rent','resident')['mode']=='knowledge'

"""New support and API-management regression tests. Provider calls are synthetic."""
import time, base64, uuid
from sqlalchemy import select
from test_platform_operations import actors, call, COSTS
from main import SessionLocal
from account_assistance import Assistance
from api_usage import record

C='/api/v3/support/assistance'; A='/api/platform/assistance'; H='/api/v3/support/help'; P='/api/platform/support/help'; M='/api/platform/api-management'

def new_request(client,customer,scope='diagnostics'):
    return call(client,customer,'POST',C,201,json={'issue':'Check my account settings','scope':scope,'consent':True,'password':'SupportTest123!'}).json()

def test_assistance_single_use_and_revocation(actors):
    c,(admin,other,owner,resident),_,(phone,rphone)=actors
    r=new_request(c,owner,'profile_correction');assert r['code_expires']-r['created_at']==300
    assert 'code' not in call(c,owner,'GET',C).json()[0]
    call(c,owner,'POST',A+'/redeem',401,json={'phone':phone,'code':r['code']})
    call(c,admin,'POST',A+'/redeem',400,json={'phone':rphone,'code':r['code']})
    result=call(c,admin,'POST',A+'/redeem',json={'phone':phone,'code':r['code']}).json()
    assert result['expires_at']-result['started_at']==86400 and 'token' not in result
    path=A+'/'+r['id'];call(c,other,'GET',path+'/workspace',404)
    call(c,admin,'POST',A+'/redeem',400,json={'phone':phone,'code':r['code']})
    assert call(c,admin,'GET',path+'/workspace').json()['profile']['role']=='owner'
    call(c,admin,'POST',path+'/correct-display-name',json={'name':'Corrected Owner','reason':'Customer confirmed typo'})
    assert call(c,admin,'GET',path+'/workspace').json()['profile']['name']=='Corrected Owner'
    call(c,resident,'POST',C+'/'+r['id']+'/revoke',404)
    call(c,owner,'POST',C+'/'+r['id']+'/revoke')
    call(c,admin,'GET',path+'/workspace',403)
    call(c,admin,'POST',path+'/correct-display-name',403,json={'name':'Invalid','reason':'Must be blocked'})

def test_assistance_expiry_and_scope(actors):
    c,(admin,other,owner,resident),_,(phone,rphone)=actors
    r=new_request(c,resident)
    with SessionLocal.begin() as s:s.get(Assistance,r['id']).code_expires=time.time()-1
    call(c,admin,'POST',A+'/redeem',400,json={'phone':rphone,'code':r['code']})
    r=new_request(c,resident)
    call(c,admin,'POST',A+'/redeem',json={'phone':rphone,'code':r['code']})
    path=A+'/'+r['id'];call(c,admin,'POST',path+'/correct-display-name',403,json={'name':'Wrong','reason':'Not authorized'})
    with SessionLocal.begin() as s:s.get(Assistance,r['id']).expires_at=time.time()-1
    call(c,admin,'GET',path+'/workspace',403)

def test_ticket_file_rating_and_internal_notes(actors):
    c,(admin,other,owner,resident),_,_=actors
    t=call(c,owner,'POST',H,201,json={'category':'technical','subject':'Broken screen','body':'Screen does not load'}).json();id=t['id']
    raw=b'%PDF-1.4\nSynthetic QA file';data={'name':'example.pdf','content':base64.b64encode(raw).decode()}
    f=call(c,owner,'POST',f'{H}/{id}/attachments',json=data).json()['id']
    call(c,resident,'GET',f'{H}/{id}/attachments/{f}',404)
    assert call(c,admin,'GET',f'{P}/{id}/attachments/{f}').json()['content']==data['content']
    call(c,owner,'POST',f'{H}/{id}/attachments',422,json={**data,'name':'bad.html'})
    call(c,admin,'POST',f'{P}/{id}/notes',json={'body':'Private engineering note'})
    assert 'Private engineering note' not in call(c,owner,'GET',H).text
    assert call(c,admin,'GET',f'{P}/{id}/timeline').json()['notes'][0]['body']=='Private engineering note'
    call(c,owner,'POST',f'{H}/{id}/rating',409,json={'rating':5})
    call(c,admin,'POST',f'{P}/{id}/update',json={'status':'closed','resolution':'Screen fixed'})
    call(c,owner,'POST',f'{H}/{id}/rating',json={'rating':5})
    assert call(c,owner,'GET',H).json()[0]['rating']==5
    assert any(t['id']==id for t in call(c,admin,'GET',P+'?search=Broken%20screen').json())
    assert id in call(c,admin,'GET',P+'/export').text

def test_api_provider_registry_and_actual_record(actors):
    c,(admin,other,owner,resident),_,_=actors
    key='qa_'+uuid.uuid4().hex[:12]
    data={'key':key,'name':'Synthetic API','category':'test','unit':'request'}
    call(c,owner,'POST',M+'/providers',401,json=data)
    call(c,admin,'POST',M+'/providers',201,json=data)
    call(c,admin,'POST',M+'/providers',409,json=data)
    record(key,'synthetic_operation','accepted',latency_ms=125)
    record(key,'synthetic_operation','failed',latency_ms=75)
    rows=call(c,admin,'GET',M+'/usage?provider='+key).json()['providers'];assert rows[0]['requests']==2 and rows[0]['failed']==1 and rows[0]['average_latency_ms']==100
    assert len(call(c,admin,'GET',M+'/activity?provider='+key).json())==2
    month=time.strftime('%Y-%m',time.gmtime());call(c,admin,'PUT',f'{COSTS}/{month}/rates/{key}',json={'unit_micros':1000000,'free_units':0})
    assert next(p for p in call(c,admin,'GET',f'{COSTS}/{month}').json()['providers'] if p['provider']==key)['estimated_micros']==1000000
    assert next(p for p in call(c,admin,'GET',M+'/providers').json() if p['key']==key)['integration']=='registry_only'

def test_supervisor_termination_and_expiry_notice(actors,monkeypatch):
    c,(admin,other,owner,resident),_,(phone,rphone)=actors
    from account_assistance import expire_due
    r=new_request(c,owner);call(c,admin,'POST',A+'/redeem',json={'phone':phone,'code':r['code']})
    call(c,other,'GET',A+'/supervision/sessions',403)
    from platform_api import AdminUser
    email=call(c,other,'GET','/api/platform/auth/me').json()['email']
    with SessionLocal() as s:agent_id=s.scalar(select(AdminUser.id).where(AdminUser.email==email))
    monkeypatch.setenv('ASSISTANCE_SUPERVISOR_ADMIN_IDS',str(agent_id))
    assert any(x['id']==r['id'] for x in call(c,other,'GET',A+'/supervision/sessions').json())
    call(c,other,'POST',A+'/supervision/'+r['id']+'/terminate',json={'resolution':'Customer requested termination'})
    call(c,admin,'GET',A+'/'+r['id']+'/workspace',403)
    r=new_request(c,resident);call(c,admin,'POST',A+'/redeem',json={'phone':rphone,'code':r['code']})
    with SessionLocal.begin() as s:s.get(Assistance,r['id']).expires_at=time.time()-1
    with SessionLocal() as s:expire_due(s)
    assert call(c,resident,'GET',C).json()[0]['status']=='expired'

"""New bridge, session and settlement regression checks (isolated DB, mocked provider)."""
import uuid,time
import pytest,jwt
from fastapi.testclient import TestClient
from fastapi import HTTPException
import main,direct_upi
from main import SessionLocal,Tenant,User,passwords
from v3_api import put
from password_policy import strong_password

def test_password_and_direct_upi_contract(monkeypatch):
    assert strong_password('Aa9!bcde') and not strong_password('Aa9!bcd') and not strong_password('Password1!')
    from urllib.parse import urlsplit,parse_qs
    cfg={'upi_id':'qa@example','payee':'QA only','enabled':True}
    order=direct_upi.checkout(cfg,'MGTEST',9900,'Test')
    assert parse_qs(urlsplit(order['upi_uri']).query)['am']==['99.00']
    assert order['qr_data'].startswith('data:image/png;base64,')
    with pytest.raises(HTTPException):direct_upi.checkout(cfg|{'enabled':False},'MGTEST',9900,'Test')

def test_bridge_session_and_direct_upi(monkeypatch):
    monkeypatch.setenv('SHORT_STAY_INTEGRATION_KEY','q'*40)
    marker=uuid.uuid4().hex;email=marker+'@example.test';pw='Aa9!bcde'
    with SessionLocal.begin() as s:
        t=Tenant(name='QA PG');s.add(t);s.flush();tid=t.id
        u=User(tenant_id=tid,name='QA owner',email=email,password_hash=passwords.hash(pw),role='owner',room='');s.add(u);s.flush()
        s.add(User(tenant_id=tid,name='QA resident',email=marker+'r@example.test',password_hash=passwords.hash(pw),role='resident',room=''))
        put(s,tid,'primary_property',0,{'address':'1 Example Road','city':'Bengaluru'})
        put(s,tid,'pg_resident_review','0:1',{'property_id':0,'rating':5,'review':'Private feedback','updated_at':'2026-01-01'})
        put(s,tid,'pg_resident_review','0:2',{'property_id':0,'rating':4,'review':'Public feedback','updated_at':'2026-01-01','publish_on_explore':True})
    c=TestClient(main.app); key={'X-Short-Stay-Key':'q'*40}
    def call(method,path,status=200,headers=None,**kw):
        result=c.request(method,path,headers=headers or {},**kw);assert result.status_code==status,result.text;return result.json()
    call('POST','/api/explore/owner-credentials',403,json={'email':email,'password':pw})
    call('POST','/api/explore/owner-credentials',401,key,json={'email':email,'password':'bad'})
    props=call('POST','/api/explore/owner-credentials',200,key,json={'email':email,'password':pw})['properties'];assert props[0]['address']=='1 Example Road'
    code=call('POST','/api/explore/owner-credentials',200,key,json={'email':email,'password':pw,'property_id':0})['code']
    call('POST','/api/explore/redeem',200,key,json={'code':code,'listing_key':'listing-1'})
    call('POST','/api/explore/redeem',409,key,json={'code':code,'listing_key':'listing-2'})
    rows=call('POST','/api/explore/reviews',200,key,json={'tenant_id':tid,'property_id':0});assert len(rows)==1 and rows[0]['rating']==4 and 'email' not in rows[0]
    token=call('POST','/api/login',json={'email':email,'password':pw})['token'];auth={'Authorization':'Bearer '+token}
    renewed=call('POST','/api/v3/session/renew',200,auth)['token'];old=jwt.decode(token,main.SECRET,algorithms=['HS256']);new=jwt.decode(renewed,main.SECRET,algorithms=['HS256']);assert old['jti']==new['jti'] and 86390<new['exp']-time.time()<=86400
    from platform_api import AdminUser
    with SessionLocal.begin() as s:s.add(AdminUser(email=marker+'a@example.test',name='QA Admin',password_hash=passwords.hash(pw)))
    admin={'Authorization':'Bearer '+call('POST','/api/platform/auth/login',json={'email':marker+'a@example.test','password':pw})['access_token']}
    base='/api/owner-subscriptions';call('PUT',base+'/admin/direct-upi',200,admin,json={'upi_id':'qa@example','payee':'QA only','enabled':True})
    from test_direct_upi import config,profile
    call('PUT',base+'/admin/tax',200,admin,json=config())
    call('POST',base+'/me/billing-profile',200,auth,json=profile())
    period=call('GET',base+'/me',200,auth)['current_period']
    invoice=call('POST',base+'/me/invoice/'+period+'?months=3',200,auth)
    order=call('POST',base+'/me/direct-order/'+invoice['id'],200,auth)
    assert order['amount_cents']==27612 and order['upi_uri'].startswith('upi://pay?')
    assert call('POST',base+'/me/direct-order/'+invoice['id'],200,auth)['reference']==order['reference']
    payment=call('POST',base+'/me/direct-payment',200,auth,json={'invoice_id':invoice['id'],'utr':'QAUTR123456'})
    assert payment['status']=='pending' and call('GET',base+'/me',200,auth)['invoices'][0]['status']=='unpaid'
    call('PUT',base+'/admin/payments/'+payment['id']+'/review',409,admin,json={'approve':True,'bank_verified':False})
    assert call('PUT',base+'/admin/payments/'+payment['id']+'/review',200,admin,json={'approve':True,'bank_verified':True,'remarks':'Verified fixture'})['activation']['status']=='activated'
    call('PUT',base+'/admin/payments/'+payment['id']+'/review',409,admin,json={'approve':True,'bank_verified':True})
    assert len(call('GET',base+'/me',200,auth)['payments'])==1
    assert call('GET',base+'/invoice/'+invoice['id']+'/document',200,auth)['media_type']=='application/pdf'
    call('POST','/api/v3/logout',200,auth);call('GET','/api/me',401,{'Authorization':'Bearer '+renewed})


def test_admin_sliding_revocation(monkeypatch):
    from platform_api import AdminUser
    email=uuid.uuid4().hex+'@example.test';pw='Aa9!bcde'
    with SessionLocal.begin() as s:s.add(AdminUser(email=email,name='QA Admin',password_hash=passwords.hash(pw)))
    c=TestClient(main.app)
    login=c.post('/api/platform/auth/login',json={'email':email,'password':pw});assert login.status_code==200,login.text
    assert login.json()['expires_in']==86400
    auth={'Authorization':'Bearer '+login.json()['access_token']}
    renewed=c.post('/api/platform/auth/session/renew',headers=auth);assert renewed.status_code==200,renewed.text
    assert c.post('/api/platform/auth/logout',headers=auth).status_code==200
    assert c.get('/api/platform/auth/me',headers={'Authorization':'Bearer '+renewed.json()['access_token']}).status_code==401


def test_cross_product_resident_and_linked_owner_scope(monkeypatch):
    monkeypatch.setenv('SHORT_STAY_INTEGRATION_KEY','k'*40)
    mark=uuid.uuid4().hex;pw='Aa9!bcde'
    with SessionLocal.begin() as s:
        t=Tenant(name='QA PG');other=Tenant(name='Other PG');s.add_all([t,other]);s.flush();tid=t.id;oid=other.id
        owner=User(tenant_id=tid,name='QA owner',email=mark+'o@example.test',password_hash=passwords.hash(pw),role='owner',room='')
        resident=User(tenant_id=tid,name='QA resident',email=mark+'r@example.test',password_hash=passwords.hash(pw),role='resident',room='')
        s.add_all([owner,resident]);s.flush();ownerid=owner.id;residentid=resident.id
        put(s,tid,'primary_property',0,{'address':'1 Example Road','city':'Bengaluru'})
    c=TestClient(main.app);key={'X-Short-Stay-Key':'k'*40}
    def call(path,status=200,headers=key,**kw):
        r=c.post('/api/explore/'+path,headers=headers,**kw);assert r.status_code==status,r.text;return r.json()
    login={'email':mark+'r@example.test','password':pw}
    call('account-credentials',403,{},json=login)
    r=call('account-credentials',json=login);assert r['role']=='resident' and 'properties' not in r
    call('account-credentials',401,json=login|{'password':'bad'})
    call('owner-credentials',401,json=login)
    call('linked-owner-properties',403,json={'owner_id':residentid,'tenant_id':tid})
    call('linked-owner-properties',403,json={'owner_id':ownerid,'tenant_id':oid})
    out=call('linked-owner-properties',json={'owner_id':ownerid,'tenant_id':tid});assert out['properties'][0]['city']=='Bengaluru'
    call('linked-owner-properties',404,json={'owner_id':ownerid,'tenant_id':tid,'property_id':999})
    assert call('linked-owner-properties',json={'owner_id':ownerid,'tenant_id':tid,'property_id':0})['address']=='1 Example Road'

"""6037 scoped community actions, private attachments and subscription renewal."""
import base64
from datetime import datetime, timedelta, date, timezone
from test_v3 import client, req, create
from test_resident_access_private_chat import owner_account, finish
from main import SessionLocal, User
from v3_api import meta, Document, Alert
from sqlalchemy import select
from fastapi import FastAPI
from fastapi.testclient import TestClient
from staysync_subscriptions import BillingStore,create_router
from test_direct_upi import config,profile

def test_community_profile_mentions_reads_and_private_file(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET','qa-only-secret-6037-1234567890123456789')
    owner,oid=owner_account()
    pid=create('property',{'name':'Second PG','floor_count':1},owner)
    a,_,ha=finish(owner,0); b,_,hb=finish(owner,0); c,_,hc=finish(owner,pid)
    other,foreign_owner=owner_account(); d,_,hd=finish(other)
    aid,bid,cid=a['id'],b['id'],c['id']
    pixel=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
    response=client.post(f'/api/identity/display-photos/user/{aid}',headers=ha,files={'file':('photo.png',pixel,'image/png')})
    assert response.status_code==200,response.text
    image=f'/api/identity/display-photos/user/{aid}'
    assert client.get(image,headers=hb).status_code==200
    assert client.get(image,headers=hc).status_code==403
    assert client.get(image,headers=hd).status_code==404
    roster=req('GET','/v3/community-members?property_id=0',hb)
    assert {r['id'] for r in roster}=={oid,aid,bid}
    assert next(r for r in roster if r['id']==aid)['photo_revision']>0
    assert all('room' in r for r in roster)
    req('POST','/v3/messages',ha,{'property_id':0,'body':'bad mention','mentions':[cid]},422)
    msg=req('POST','/v3/messages',ha,{'property_id':0,'body':'@resident Hello','mentions':[bid]},201)['id']
    assert req('GET',f'/v3/messages/{msg}/seen',ha)==[]
    req('GET',f'/v3/messages/{msg}/seen',hb,expected=403)
    req('POST','/v3/messages/read',hc,{'property_id':0,'ids':[msg]},403)
    req('POST','/v3/messages/read',hc,{'property_id':pid,'ids':[msg]})
    req('POST','/v3/messages/read',hb,{'property_id':0,'ids':[msg]})
    req('POST','/v3/messages/read',hb,{'property_id':0,'ids':[msg]})
    assert [r['id'] for r in req('GET',f'/v3/messages/{msg}/seen',ha)]==[bid]
    rows=req('GET','/v3/messages?property_id=0',hb)
    assert next(r for r in rows if r['id']==msg)['mentions']==[bid]
    reply=req('POST','/v3/messages',hb,{'property_id':0,'body':'Reply','reply_id':msg},201)['id']
    req('POST','/v3/messages',hc,{'property_id':pid,'body':'wrong reply','reply_id':msg},404)
    assert next(r for r in req('GET','/v3/messages?property_id=0',ha) if r['id']==reply)['reply_id']==msg
    req('PATCH',f'/v3/messages/{msg}',hb,{'body':'Edit by another user'},403)
    req('PATCH',f'/v3/messages/{msg}',ha,{'body':'Edited','mentions':[bid]})
    req('DELETE',f'/v3/messages/{msg}',hb)
    assert all(r['id']!=msg for r in req('GET','/v3/messages?property_id=0',hb))
    req('DELETE',f'/v3/messages/{msg}?for_everyone=true',ha)
    assert next(r for r in req('GET','/v3/messages?property_id=0',ha) if r['id']==msg)['deleted']
    payload=b'%PDF-1.4 synthetic test'
    r=client.post(f'/api/v3/private-chat/{oid}/attachments',headers=ha,files={'file':('proof.pdf',payload,'application/pdf')})
    assert r.status_code==201,r.text
    item=r.json();mid=item['id']
    assert item['attachments'][0]['filename']=='proof.pdf'
    root=f'/api/v3/private-chat/{aid}/attachments/{mid}'
    assert client.get(root,headers=owner).content==payload
    assert client.get(f'/api/v3/private-chat/{oid}/attachments/{mid}',headers=ha).content==payload
    assert client.get(f'/api/v3/private-chat/{oid}/attachments/{mid}',headers=hb).status_code==404
    assert client.get(root,headers=other).status_code==404
    assert client.post(f'/api/v3/private-chat/{oid}/attachments',headers=ha,files={'file':('evil.pdf',b'not pdf','application/pdf')}).status_code==415
    assert next(m for m in req('GET',f'/v3/private-chat/{aid}/messages',owner)['messages'] if m['id']==mid)['attachments'][0]['content_type']=='application/pdf'

def test_paid_renewal_only_next_term_and_no_second_unpaid(tmp_path):
    from direct_upi import IST
    today=datetime.now(IST).date()
    from calendar import monthrange
    end=today.replace(day=monthrange(today.year,today.month)[1])
    entitlement={'status':'paid','paid_until':end.isoformat()}
    store=BillingStore(str(tmp_path/'ledger.db'),str(tmp_path/'media'))
    store.save_setting('admin','tax',config());store.save_profile('1',profile())
    app=FastAPI();app.include_router(create_router(store,lambda:{'role':'owner','id':'1','owner_id':'1'},lambda owner:(100,20),entitlement_provider=lambda owner:entitlement))
    c=TestClient(app);root='/api/owner-subscriptions/me'
    data=c.get(root).json();period=data['renewal_period']
    assert data['current_period']!=period
    assert c.post(root+'/invoice/2099-01').status_code==400
    assert c.post(root+'/invoice/'+data['current_period']).status_code==400
    q=c.get(root+'/quote?months=3').json()
    path=root+'/invoice/'+period+'?months=3&expected_amount_cents='+str(q['amount_cents'])
    first=c.post(path);assert first.status_code==200,first.text
    assert c.post(path).json()['id']==first.json()['id']
    assert len(store.invoices('1'))==1

def test_paid_reminder_idempotent_and_renews(monkeypatch):
    from trial_api import run_due_reminders
    from platform_api import Subscription
    from subscription_phase3 import VerifiedSubscriptionActivation
    from direct_upi import IST
    owner,oid=owner_account()
    with SessionLocal() as s:
        member=s.get(User,oid);tid=member.tenant_id
        sub=s.get(Subscription,tid)
        if sub is None:sub=Subscription(tenant_id=tid,status='active');s.add(sub)
        else:sub.status='active'
        until=datetime.now(IST).date()+timedelta(days=3)
        s.add(VerifiedSubscriptionActivation(id='qa6037-pay1',tenant_id=tid,invoice_id='qa6037-inv1',period=until.strftime('%Y-%m'),paid_until=until.isoformat(),activated_at=datetime.now(timezone.utc),admin_id=1));s.commit()
    run_due_reminders();run_due_reminders()
    with SessionLocal() as s:
        alerts=list(s.scalars(select(Alert).where(Alert.tenant_id==tid,Alert.destination=='ownerSubscription')))
        assert len(alerts)==1 and alerts[0].user_id==oid
        item=s.get(VerifiedSubscriptionActivation,'qa6037-pay1')
        item.paid_until=(datetime.now(IST).date()+timedelta(days=1)).isoformat();s.commit()
    run_due_reminders();run_due_reminders()
    with SessionLocal() as s:
        assert len(list(s.scalars(select(Alert).where(Alert.tenant_id==tid,Alert.destination=='ownerSubscription'))))==2

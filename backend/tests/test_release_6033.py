"""6033: scoped complaint identity, fixed billing, and real-provider contract (mocked)."""
import json
import uuid
from urllib.error import HTTPError
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from main import SessionLocal, Tenant, User, Ticket, passwords
from platform_api import _owner_counts, _billable_owner_count, PlatformUserAccess, ResidentBillingOverride
from staysync_subscriptions import BillingStore, calculate_invoice
from test_direct_upi import config, profile
from v3_api import complaint_out, complaint_location, put, meta
import copilot


def test_complaint_location_snapshot_scope_and_legacy():
    with SessionLocal.begin() as db:
        pg=Tenant(name='QA property');other=Tenant(name='Other PG')
        db.add_all([pg,other]);db.flush()
        def person(t,role,name,room=''):
            u=User(tenant_id=t.id,role=role,name=name,room=room,email=uuid.uuid4().hex+'@example.test',password_hash=passwords.hash('TestPassword123!'))
            db.add(u);db.flush();return u
        owner=person(pg,'owner','Owner')
        resident=person(pg,'resident','Reporter','101')
        outsider=person(other,'owner','Outsider')
        staff=person(pg,'staff','Staff')
        put(db,pg.id,'resident_meta',resident.id,{'property_id':0,'bed':2})
        db.flush()
        ticket=Ticket(tenant_id=pg.id,resident_id=resident.id,category='Water',description='Water is leaking',status='submitted',assigned_to=staff.id)
        db.add(ticket);db.flush()
        location=complaint_location(db,resident)
        put(db,pg.id,'ticket_meta',ticket.id,{**location,'history':[{'status':'submitted','at':'2026-12-26T10:00:00Z'}]})
        db.flush()
        resident.room='202'
        dto=complaint_out(db,owner,ticket)
        assert dto['resident_name']=='Reporter' and dto['resident_room']=='101' and dto['resident_bed']==2
        assert dto['resident_property_name']=='QA property' and dto['created_at']
        assert complaint_out(db,staff,ticket)['resident_room']=='101'
        assert 'email' not in dto and 'password_hash' not in dto and 'reported_room' not in dto
        with pytest.raises(HTTPException):complaint_out(db,outsider,ticket)
        ticket.assigned_to=None
        with pytest.raises(HTTPException):complaint_out(db,staff,ticket)
        old=Ticket(tenant_id=pg.id,resident_id=resident.id,category='Legacy',description='Legacy issue',status='submitted')
        db.add(old);db.flush()
        assert complaint_out(db,owner,old)['resident_room']=='202'
        resident.role='former_resident'
        assert complaint_out(db,owner,ticket)['resident_room']==''


def test_billable_people_and_gst_with_historical_invoices(tmp_path):
    store=BillingStore(str(tmp_path/'billing.db'),str(tmp_path/'media'))
    q=store.quote('1',0,1)
    assert q['amount_cents']==3422 and q['profile_required'] and q['supplier_required']
    with pytest.raises(ValueError):store.issue_invoice('1','2026-11',0,0,owners=1)
    store.save_setting('qa','tax',config())
    store.save_profile('1',profile())
    q=store.quote('1',1,1)
    assert (q['billable_users'],q['subtotal_cents'],q['gst_cents'],q['amount_cents'])==(2,7800,1404,9204)
    assert store.quote('1',501,2,months=3)['amount_cents']==(501*2300+2*2900)*3*118//100
    i=store.issue_invoice('1','2026-11',20,1,owners=1,expected_amount_cents=9204)
    assert i['owners']==1 and i['billable_users']==2
    assert store.issue_invoice('1','2026-11',99,99,owners=9)['amount_cents']==9204
    assert calculate_invoice(100,1)['amount_cents']==310222
    store.save_setting('qa','discount:1',1000)
    assert store.quote('1',1,1)['discount_cents']==780


def test_distinct_active_owner_and_eligible_resident_count():
    with SessionLocal.begin() as db:
        pg=Tenant(name='Counting QA');db.add(pg);db.flush()
        def person(role):
            u=User(tenant_id=pg.id,role=role,name='QA',room='',email=uuid.uuid4().hex+'@example.test',password_hash=passwords.hash('TestPassword123!'))
            db.add(u);db.flush();return u
        owner=person('owner');other=person('owner');inactive=person('owner')
        resident=person('resident');disabled=person('resident');exempt=person('resident')
        person('staff');person('former_resident')
        db.add_all([PlatformUserAccess(user_id=inactive.id,is_active=0),PlatformUserAccess(user_id=disabled.id,is_active=0),ResidentBillingOverride(resident_id=exempt.id,reason='QA exemption')])
        db.flush()
        assert _billable_owner_count(db,pg.id)==2
        assert _owner_counts(db,pg)['billable_residents']==1


def test_gemini_conversation_retry_and_knowledge(monkeypatch):
    monkeypatch.setenv('COPILOT_LLM_URL','https://generativelanguage.googleapis.com/v1beta/openai/chat/completions')
    monkeypatch.setenv('COPILOT_LLM_MODEL','gemini-3.5-flash-lite')
    monkeypatch.setenv('COPILOT_LLM_KEY','synthetic-qa-key')
    monkeypatch.setenv('COPILOT_LLM_MODE','live')
    calls=[]
    class Response:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def read(self,*args):return json.dumps({'choices':[{'finish_reason':'stop','message':{'content':'Open Complaints, then check Reported by.'}}]}).encode()
    def fake(req,**kw):
        calls.append(json.loads(req.data))
        if len(calls)==1:raise HTTPError(req.full_url,503,'QA only',{},None)
        return Response()
    monkeypatch.setattr(copilot,'urlopen',fake)
    result=copilot.grounded_answer('How to find complent room details?', 'owner')
    assert result['mode']=='rag' and len(calls)==2 and result['sources']
    assert calls[-1]['max_tokens']>=800 and calls[-1]['reasoning_effort']=='none'
    assert result['sources'][0]['route']=='complaints'
    assert 'Reported by' in calls[-1]['messages'][0]['content']
    assert copilot.retrieve('today day','owner')==[]
    assert not any(d['route']=='ownerSubscription' for d in copilot.retrieve('GST subscription pricing','resident'))
    assert any(d['route']=='ownerSubscription' for d in copilot.retrieve('GST subscription pricing','owner'))
    monkeypatch.setattr(copilot,'urlopen',lambda req,**kw: (_ for _ in ()).throw(HTTPError(req.full_url,429,'QA quota',{},None)))
    assert copilot.grounded_answer('complaints','owner')['availability']=='unavailable'

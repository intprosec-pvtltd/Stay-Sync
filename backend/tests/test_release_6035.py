"""Live operational retrieval, tenant isolation, current records and no provider leakage."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import uuid

from fastapi.testclient import TestClient
from main import SessionLocal, Tenant, User, Ticket, Invoice, app, passwords
from v2_api import Room, Expense
from platform_api import PlatformUserAccess
from short_stay import Inventory, Booking
from v3_api import put
import copilot


def test_live_reports_scope_refresh_context_privacy_and_legacy_guide(monkeypatch):
    marker=uuid.uuid4().hex
    calls=[]
    monkeypatch.setenv('ALLOW_LEGACY_EMAIL_LOGIN','true')
    monkeypatch.setenv('COPILOT_LLM_URL','https://generativelanguage.googleapis.com/v1beta/openai/chat/completions')
    monkeypatch.setenv('COPILOT_LLM_MODEL','gemini-test')
    monkeypatch.setenv('COPILOT_LLM_KEY','synthetic-only')
    monkeypatch.setenv('COPILOT_LLM_MODE','live')
    class Response:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def read(self,*args):
            return json.dumps({'choices':[{'finish_reason':'stop','message':{'content':'Open Manage, then Rooms & beds.'}}]}).encode()
    def fake(req,**kw):
        calls.append(json.loads(req.data))
        return Response()
    monkeypatch.setattr(copilot,'urlopen',fake)
    secret='TestPassword123!'
    hashed=passwords.hash(secret)
    day=datetime.now(timezone(timedelta(minutes=330))).date()
    period=day.strftime('%Y-%m')
    with SessionLocal.begin() as s:
        tenant=Tenant(name='Alpha QA PG')
        foreign=Tenant(name='Foreign QA PG')
        s.add_all([tenant,foreign]);s.flush()
        tid,other_id=tenant.id,foreign.id
        def user(t,role,name,room=''):
            u=User(tenant_id=t,role=role,name=name,room=room,email=f'{name}-{marker}@example.test',password_hash=hashed)
            s.add(u);s.flush();return u
        pgowner=user(tid,'owner','owner')
        outsider=user(other_id,'owner','outsider')
        r1=user(tid,'resident','private-resident','101')
        disabled=user(tid,'resident','disabled','101')
        r2=user(tid,'resident','resident-2','101')
        user(other_id,'resident','foreign-resident','101')
        s.add(PlatformUserAccess(user_id=disabled.id,is_active=0))
        put(s,tid,'property',91,{'name':'Beta QA PG','archived':False})
        put(s,tid,'property',12,{'name':'Archived QA PG','archived':True})
        for r,p in ((r1,0),(disabled,0),(r2,91)):
            put(s,tid,'resident_meta',r.id,{'property_id':p,'bed':1})
        def room(t,p,name,beds):
            r=Room(tenant_id=t,name=name,beds=beds);s.add(r);s.flush()
            put(s,t,'room_meta',r.id,{'property_id':p,'floor':'Ground'})
            return r
        room(tid,0,'101',4);room(tid,0,'102',2);room(tid,91,'101',3)
        short=room(tid,91,'103',6)
        room(other_id,0,'101',99)
        s.add(Inventory(room_id=short.id,tenant_id=tid,property_id=91,enabled=True,
                        nightly=10000,weekly=70000,food_daily=0,deposit=0,capacity=6,min_nights=1,max_nights=30))
        s.add(Booking(id=uuid.uuid4().hex,tenant_id=tid,property_id=91,room_id=short.id,
                      property_name='Beta QA PG',room_name='103',name='Guest',email='guest@example.test',
                      phone='0000000000',arrival=day.isoformat(),departure=(day+timedelta(days=1)).isoformat(),
                      guests=1,food=False,nightly=10000,weekly=70000,food_daily=0,deposit=0,total=10000,status='approved'))
        ex=Expense(tenant_id=tid,period=period,category='Power',description='Private description',amount=Decimal('120.50'))
        s.add(ex);s.flush();put(s,tid,'expense_meta',ex.id,{'property_id':0})
        s.add(Expense(tenant_id=other_id,period=period,category='Foreign expense',description='Foreign',amount=Decimal('99999')))
        s.add(Invoice(tenant_id=tid,resident_id=r1.id,period=period,amount=Decimal('1000'),paid=Decimal('600'),due_date=day.isoformat()))
        ticket=Ticket(tenant_id=tid,resident_id=r1.id,category='Water',description='Private issue',status='submitted')
        s.add(ticket);s.flush();put(s,tid,'ticket_meta',ticket.id,{'property_id':0})
        owner_email,resident_email,other_email=pgowner.email,r1.email,outsider.email
    client=TestClient(app)
    def auth(email):
        res=client.post('/api/login',json={'email':email,'password':secret})
        assert res.status_code==200,res.text
        return {'Authorization':'Bearer '+res.json()['token']}
    owner,resident,other=auth(owner_email),auth(resident_email),auth(other_email)
    def ask(q,headers=owner,**kwargs):
        res=client.post('/api/v3/copilot/ask',headers=headers,json={'question':q,**kwargs})
        assert res.status_code==200,res.text
        return res.json()
    assert client.get('/api/v3/copilot/status',headers=owner).json()['live_operations'] is True
    assert client.get('/api/v3/copilot/status',headers=resident).json()['live_operations'] is False
    v=ask('How many rooms are empty?')
    assert v['mode']=='operations' and v['live_data'] is True
    assert '6 vacant, 9 total' in v['answer'] and 'Completely empty monthly rooms: 1' in v['answer']
    assert '99' not in v['answer']
    assert 'Active residents: 2' in ask('How many residents are in my PG?')['answer']
    a=ask('How many residents in Beta QA PG?',save_history=True)
    assert 'Active residents: 1' in a['answer']
    b=ask('And vacant beds?',thread_id=a['thread_id'])
    assert 'Beta QA PG' in b['answer'] and '2 vacant, 3 total' in b['answer']
    assert client.get('/api/v3/copilot/threads/'+a['thread_id'],headers=other).status_code==404
    cross=ask('Show expenses for Foreign QA PG')
    assert 'could not match' in cross['answer'] and '99999' not in cross['answer']
    assert '₹120.50' in ask('Expense report')['answer']
    assert '₹400.00' in ask('How much rent is pending?')['answer']
    assert '₹479.50' in ask('Net cash flow this month')['answer']
    assert '1 unresolved' in ask('How many complaints are unresolved?')['answer']
    assert '1 approved' in ask('Short stay bookings today')['answer']
    assert 'owner only' in ask('How many rooms?',resident)['answer']
    assert '₹99,999.00' in ask('Expense report',other)['answer']
    assert not calls
    # A changed record is retrieved again rather than repeating old context.
    with SessionLocal.begin() as s:
        s.add(Expense(tenant_id=tid,period=period,category='Water',description='Synthetic',amount=Decimal('20')))
    assert '₹140.50' in ask('Expense report')['answer']
    # Feature guidance stays on the configured model, without live report turns.
    c=ask('How do I add a room?',thread_id=a['thread_id'])
    assert c['mode']=='rag' and len(calls)==1
    body=json.dumps(calls[0])
    assert 'Beta QA PG' not in body and '6 vacant' not in body and 'private-resident' not in body
    # Reject private credentials; valid dates are accepted for local reporting only.
    assert ask('my password=secret123 how many rooms')['availability']=='private'
    d=ask('Expense report for '+day.isoformat())
    assert d['mode']=='operations' and 'monthly' in d['answer']
    assert len(calls)==1

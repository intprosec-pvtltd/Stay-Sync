"""Fresh publication delivery, inbox, targeted reminders and cooldown (isolated DB)."""
from datetime import datetime,timedelta
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import select
from test_v3 import req, create
from test_resident_access_private_chat import owner_account,finish
from main import SessionLocal
from v3_api import Alert,Document,meta
from meal_polls import IST
from push_notifications import PushDevice, PushJob, _process_job


def test_new_publication_and_targeted_reminder(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET','qa-6043-only-not-production-123456')
    # Worker was initialized with push disabled. Create outbox jobs but use a fake FCM.
    monkeypatch.setenv('PUSH_ENABLED','1')
    owner,oid=owner_account()
    outsider,_=owner_account()
    pid=create('property',{'name':'Food PG','floor_count':1},owner)
    a,_,ha=finish(owner,pid)
    b,_,hb=finish(owner,pid)
    c,_,hc=finish(owner,0)
    d,_,hd=finish(outsider,0)
    day=(datetime.now(IST).date()+timedelta(days=1)).isoformat()
    root='/v3/meal-polls'
    payload={'property_id':pid,'day':day,'meal':'breakfast','closes_at':'07:00'}
    def inbox(h):
        return [q for q in req('GET','/v3/notifications',h)['notifications'] if q['destination']=='mealPolls']
    def target(item,h):
        return req('GET',f"/v3/notifications/{item['id']}/target",h)
    first=req('POST',root,owner,payload,201)
    breakfast=f"{root}/{first['id']}"
    original=inbox(ha)[0]
    req('POST',f"/v3/read/alert/{original['id']}",ha)
    assert inbox(ha)[0]['read']
    req('POST','/v3/notifications/dismiss',hb,{'ids':[original['id']]})
    assert not inbox(hb)
    second=req('POST',root,owner,{**payload,'meal':'lunch','closes_at':'11:00'},201)
    current=inbox(ha)[0]
    assert current['id']!=original['id'] and current['read'] is False
    assert inbox(hb)==[current] and not inbox(hc) and not inbox(hd)
    assert target(original,ha)['entity_id']==first['id']
    assert target(current,ha)['entity_id']==second['id']

    # Both publications have independent jobs and may notify the same device.
    tokens={}
    with SessionLocal.begin() as s:
        for user in (a,b,c,d):
            token=uuid4().hex;tokens[user['id']]=token
            s.add(PushDevice(tenant_id=user['tenant_id'],user_id=user['id'],token=token))
    sent=[]
    messaging=SimpleNamespace(send=sent.append,Message=dict,Notification=dict,AndroidConfig=dict,AndroidNotification=dict)
    def deliver(item):
        with SessionLocal.begin() as s:
            job=s.scalar(select(PushJob).where(PushJob.alert_id==item['id']))
            assert job is not None
            _process_job(s,job,messaging)
    deliver(original);deliver(current)
    assert [(m['data']['alert_id'],m['token']) for m in sent].count((str(original['id']),tokens[a['id']]))==1
    assert {(m['data']['alert_id'],m['token']) for m in sent}=={
        (str(item['id']),tokens[person['id']]) for item in (original,current) for person in (a,b)}
    deliver(current)
    assert len(sent)==4

    req('PUT',breakfast+'/vote',ha,{'attending':True})
    req('POST',breakfast+'/remind',ha,expected=403)
    req('POST',breakfast+'/remind',outsider,expected=404)
    result=req('POST',breakfast+'/remind',owner)
    assert result['notified']==1 and result['reminder_available_at']
    reminder=next(n for n in inbox(hb) if n['title']=='Breakfast reminder')
    assert target(reminder,hb)['entity_id']==first['id']
    assert all(n['id']!=reminder['id'] for n in inbox(ha))
    for h in (ha,hc,hd):
        req('GET',f"/v3/notifications/{reminder['id']}/target",h,expected=404)
        req('POST',f"/v3/read/alert/{reminder['id']}",h,expected=404)
    req('POST',breakfast+'/remind',owner,expected=429)
    deliver(reminder)
    assert len(sent)==5 and sent[-1]['token']==tokens[b['id']]
    # Simulate cooldown expiry and a delayed delivery; votes after the queue
    # operation must stop provider delivery to the newly responding resident.
    with SessionLocal.begin() as s:
        poll=s.get(Document,first['id'])
        poll.payload={**poll.payload,'reminder_available_at':(datetime.now(IST)-timedelta(seconds=1)).isoformat()}
    assert req('POST',breakfast+'/remind',owner)['notified']==1
    delayed=inbox(hb)[0]
    assert delayed['id']!=reminder['id']
    req('PUT',breakfast+'/vote',hb,{'attending':False})
    deliver(delayed)
    assert len(sent)==5
    assert req('POST',breakfast+'/remind',owner)['notified']==0
    summary=req('GET',f'{root}?property_id={pid}&day={day}',owner)['polls']
    breakfast_summary=next(p for p in summary if p['id']==first['id'])
    assert (breakfast_summary['yes'],breakfast_summary['no'],breakfast_summary['not_responded'])==(1,1,0)
    req('POST',breakfast+'/close',owner)
    req('POST',breakfast+'/remind',owner,expected=409)
    req('DELETE',f'/v3/entities/property/{pid}',owner)
    req('GET','/v3/notifications',hb,expected=403)
    with SessionLocal() as s:
        assert not any(meta(s,a['tenant_id'],'alert_meta',item.id).get('property_id')==pid
            for item in s.scalars(select(Alert).where(Alert.tenant_id==a['tenant_id'],Alert.destination=='mealPolls')))


"""Authenticated notification targets and legacy proof routing (isolated QA only)."""
from test_v3 import req, create
from test_resident_access_private_chat import owner_account, finish
from main import SessionLocal, User
from v3_api import alert, meta
from push_notifications import eligible

def test_notification_targets_scope_and_dismissal(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET','qa-only-secret-6038-1234567890123456789')
    owner,oid=owner_account()
    foreign,_=owner_account()
    pid=create('property',{'name':'Second PG','floor_count':1},owner)
    a,_,ha=finish(owner,0)
    b,_,hb=finish(owner,pid)
    notices=req('GET','/v3/state',owner)['notifications']
    proof=next(n for n in notices if n['title']=='Resident ID proof submitted' and n['entity_id']==a['id'])
    target=req('GET',f"/v3/notifications/{proof['id']}/target",owner)
    assert target['destination']=='residentProofReview' and target['entity_id']==a['id']
    req('GET',f"/v3/notifications/{proof['id']}/target",foreign,expected=404)
    req('GET',f"/v3/notifications/{proof['id']}/target",ha,expected=404)

    notice=create('notice',{'title':'Only primary PG','body':'QA notice','property_id':0},owner)
    ids=[n for n in req('GET','/v3/state',ha)['notifications'] if n['destination']=='announcements' and n['entity_id']==notice]
    target=req('GET',f"/v3/notifications/{ids[0]['id']}/target",ha)
    assert target['entity_id']==notice and target['property_id']==0
    req('GET',f"/v3/notifications/{ids[0]['id']}/target",hb,expected=404)
    req('POST','/v3/notifications/dismiss',ha,{'ids':[ids[0]['id']]})
    req('GET',f"/v3/notifications/{ids[0]['id']}/target",ha,expected=404)

def test_community_focus_and_targeted_self_alert(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET','qa-only-secret-6038-1234567890123456789')
    owner,oid=owner_account()
    a,_,ha=finish(owner)
    msg=req('POST','/v3/messages',ha,{'property_id':0,'body':'QA focus target'},201)['id']
    result=req('GET',f'/v3/messages?property_id=0&focus_id={msg}',owner)
    assert result[0]['id']==msg
    req('GET','/v3/messages?property_id=0&focus_id=999999999',owner,expected=404)
    req('DELETE',f'/v3/messages/{msg}?for_everyone=true',ha)
    req('GET',f'/v3/messages?property_id=0&focus_id={msg}',owner,expected=404)
    with SessionLocal() as s:
        resident=s.get(User,a['id'])
        item=alert(s,resident,'QA rent','Invoice prepared','rent',user_id=resident.id,entity_id=123)
        iid=item.id
        assert eligible(s,item,resident)
        s.commit()
    target=req('GET',f'/v3/notifications/{iid}/target',ha)
    assert target['destination']=='rent' and target['entity_id']==123

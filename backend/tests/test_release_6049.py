"""Release 6049: historical greetings, private access and normal notice compatibility."""
from test_v3 import req, create
from test_resident_access_private_chat import owner_account, finish
from main import SessionLocal
from v3_api import Alert, put


def test_festival_greeting_resolves_authenticated_historical_alert():
    owner, _ = owner_account()
    resident, _, recipient = finish(owner)
    _, _, other_resident = finish(owner)
    foreign_owner, _ = owner_account()
    uid = resident['id']
    body = "Enjoy the last sunset of the year. Celebrate safely!"
    with SessionLocal() as s:
        from main import User
        account=s.get(User,uid)
        original=Alert(tenant_id=account.tenant_id,user_id=uid,audience='all',
                       title='Happy New Year!',body=body,destination='announcements',
                       created_at='2026-12-31T12:55:00+00:00')
        s.add(original);s.flush()
        identifier=original.id
        put(s,account.tenant_id,'alert_meta',identifier,{'festival_event':'new-year-eve-2026'})
        s.commit()
    path=f'/v3/notifications/{identifier}/target'
    target=req('GET',path,recipient)
    assert target=={'destination':'announcements','entity_id':None,'property_id':None,
                    'title':'Happy New Year!','kind':'festival_greeting',
                    'festival_event':'new-year-eve-2026','body':body,
                    'created_at':'2026-12-31T12:55:00+00:00'}
    req('GET',path,owner,expected=404)
    req('GET',path,other_resident,expected=404)
    req('GET',path,foreign_owner,expected=404)
    req('POST',f'/v3/read/alert/{identifier}',recipient)
    inbox=req('GET','/v3/notifications',recipient)['notifications']
    record=next(x for x in inbox if x['id']==identifier)
    assert record['read'] is True
    req('POST','/v3/notifications/dismiss',recipient,{'ids':[identifier]})
    req('GET',path,recipient,expected=404)


def test_normal_announcements_keep_their_real_destination():
    owner,_=owner_account()
    _,_,recipient=finish(owner)
    notice=create('notice',{'title':'Happy New Year!','body':'Actual PG notice','property_id':0},owner)
    inbox=req('GET','/v3/notifications',recipient)['notifications']
    row=next(x for x in inbox if x['destination']=='announcements' and x['entity_id']==notice)
    target=req('GET',f"/v3/notifications/{row['id']}/target",recipient)
    assert target['entity_id']==notice
    assert target['destination']=='announcements'
    assert 'kind' not in target and 'festival_event' not in target

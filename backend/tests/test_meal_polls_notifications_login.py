from datetime import datetime, timedelta

from test_v3 import req, create, client, login
from test_resident_access_private_chat import owner_account, invite, finish, new_phone
from main import SessionLocal, User
from phone_auth import VerifiedPhone, assign_login_phone

from meal_polls import IST

def regular_login(phone,password,status=200):
    res=client.post('/api/v3/phone/login',json={'phone':phone,'password':password})
    assert res.status_code==status,res.text
    return res.json()

def test_roleless_login_and_repair(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET','qa-only-roleless-login-test-secret')
    owner,oid=owner_account()
    owner_phone=new_phone()
    with SessionLocal() as s:
        assign_login_phone(s,s.get(User,oid),owner_phone);s.commit()
    assert regular_login(owner_phone,'OwnerPass123!')['user']['role']=='owner'
    resident,old=invite(owner)
    old_pw=resident['temporary_password']
    auth=regular_login(old,old_pw)
    assert auth['user']['id']==resident['id'] and auth['user']['role']=='resident'
    assert auth['user']['must_change_password']
    # Explicitly fix a wrong, owner-assigned unverified identifier.
    new=new_phone()
    updated=req('POST',f"/v3/residents/{resident['id']}/reset-access",owner,{'phone':new})
    regular_login(old,old_pw,401)
    regular_login(new,old_pw,401)
    assert regular_login(new,updated['temporary_password'])['user']['role']=='resident'
    with SessionLocal() as s:
        s.get(VerifiedPhone,resident['id']).verified_at=1;s.commit()
    req('POST',f"/v3/residents/{resident['id']}/reset-access",owner,{'phone':new_phone()},409)
    other,other_phone=invite(owner)
    req('POST',f"/v3/residents/{other['id']}/reset-access",owner,{'phone':new},409)
    # Missing legacy binding can be repaired by explicit owner confirmation.
    with SessionLocal() as s:
        s.delete(s.get(VerifiedPhone,other['id']));s.commit()
    fresh=req('POST',f"/v3/residents/{other['id']}/reset-access",owner,{'phone':other_phone})
    assert regular_login(other_phone,fresh['temporary_password'])['user']['id']==other['id']
    r=next(r for r in req('GET','/v3/state',owner)['residents'] if r['id']==resident['id'])
    assert r['login_phone']=='+91'+new and r['login_phone_verified']

def test_meal_poll_voting_scopes_and_notification_hide(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET','qa-only-meal-poll-test-secret-123456789')
    owner,oid=owner_account()
    outsider,other_oid=owner_account()
    pid=create('property',{'name':'Meal test second PG','floor_count':1},owner)
    a,_,resident=finish(owner,pid)
    b,_,resident2=finish(owner,pid)
    c,_,elsewhere=finish(owner,0)
    d,_,foreign=finish(outsider,0)
    day=(datetime.now(IST).date()+timedelta(days=1)).isoformat()
    root='/v3/meal-polls'
    payload={'property_id':pid,'day':day,'meal':'breakfast','closes_at':'07:00'}
    # No owner or resident can publish to another tenant's PG.
    req('POST',root,outsider,payload,404)
    req('POST',root,resident,payload,403)
    poll=req('POST',root,owner,payload,201)
    assert poll['yes']==0 and poll['eligible']==2 and poll['not_responded']==2
    req('POST',root,owner,payload,409)
    endpoint=f"{root}/{poll['id']}"
    req('GET',f'{root}?property_id={pid}&day={day}',elsewhere,expected=404)
    req('PUT',endpoint+'/vote',foreign,{'attending':True},404)
    req('PUT',endpoint+'/vote',elsewhere,{'attending':True},404)
    req('PUT',endpoint+'/vote',owner,{'attending':True},403)
    yes=req('PUT',endpoint+'/vote',resident,{'attending':True})
    assert yes['yes']==1 and yes['not_responded']==1 and yes['my_vote'] is True
    no=req('PUT',endpoint+'/vote',resident,{'attending':False})
    assert no['yes']==0 and no['no']==1 and no['not_responded']==1
    req('PUT',endpoint+'/vote',resident2,{'attending':True})
    summary=req('GET',f'{root}?property_id={pid}&day={day}',owner)['polls'][0]
    assert summary['yes']==summary['no']==1 and summary['my_vote'] is None and 'votes' not in summary
    req('POST',endpoint+'/close',resident,expected=403)
    req('POST',endpoint+'/close',owner)
    req('PUT',endpoint+'/vote',resident,{'attending':True},409)
    # Both recipients receive the same property alert; hiding affects only caller.
    alerts=req('GET','/v3/state',resident)['notifications']
    n=next(n for n in alerts if n['destination']=='mealPolls')
    assert n['id'] in [q['id'] for q in req('GET','/v3/state',resident2)['notifications']]
    req('POST',f"/v3/read/alert/{n['id']}",resident2)
    req('POST','/v3/notifications/dismiss',elsewhere,{'ids':[n['id']]},404)
    req('POST','/v3/notifications/dismiss',foreign,{'ids':[n['id']]},404)
    req('POST','/v3/notifications/dismiss',resident,{'ids':[n['id']]})
    req('POST','/v3/notifications/dismiss',resident,{'ids':[n['id']]})
    assert n['id'] not in [q['id'] for q in req('GET','/v3/state',resident)['notifications']]
    assert n['id'] in [q['id'] for q in req('GET','/v3/state',resident2)['notifications']]
    second=req('POST',root,owner,{**payload,'meal':'lunch','closes_at':'11:00'},201)
    updated=[q for q in req('GET','/v3/state',resident)['notifications'] if q['destination']=='mealPolls']
    assert len(updated)==1 and updated[0]['id']!=n['id'] and updated[0]['entity_id']==second['id']
    assert updated[0]['read'] is False
    refreshed=[q for q in req('GET','/v3/notifications',resident2)['notifications'] if q['destination']=='mealPolls']
    assert refreshed==updated
    assert req('GET',f"/v3/notifications/{n['id']}/target",resident2)['entity_id']==poll['id']
    # A property delete removes its polls, and cannot leak them via an old ID.
    req('DELETE',f'/v3/entities/property/{pid}',owner)
    req('POST',endpoint+'/close',owner,expected=404)

def test_upi_bootstrap_does_not_override_admin(tmp_path,monkeypatch):
    from test_subscription_customer_v3 import setup
    store,c=setup(tmp_path,1)
    monkeypatch.setenv('STAYSYNC_CORPORATE_UPI_ENABLED','1')
    # Non-production placeholder used only to exercise QR serialization.
    monkeypatch.setenv('STAYSYNC_CORPORATE_UPI_ID','qa-test@invalid')
    monkeypatch.setenv('STAYSYNC_CORPORATE_UPI_PAYEE','QA only')
    assert store.seed_corporate_upi()
    cfg=store.upi()
    assert cfg['enabled']
    root='/api/owner-subscriptions/me'
    me=c.get(root).json()
    assert me['upi']['account_qr'].startswith('data:image/png;base64,')
    assert not store.invoices('1')
    from test_direct_upi import config,profile
    store.save_setting('qa','tax',config());store.save_profile('1',profile())
    invoice=c.post(root+'/invoice/'+me['current_period'])
    assert invoice.status_code==200,invoice.text
    checkout=c.post(root+'/direct-order/'+invoice.json()['id'])
    assert checkout.status_code==200,checkout.text
    assert checkout.json()['amount_cents']==9204 and checkout.json()['qr_data'].startswith('data:image/png;base64,')
    assert len(store.invoices('1'))==1
    store.save_setting('admin','upi',{**cfg,'enabled':False})
    assert not store.seed_corporate_upi() and not store.upi()['enabled']
    assert c.post(root+'/direct-order/'+invoice.json()['id']).status_code>=400

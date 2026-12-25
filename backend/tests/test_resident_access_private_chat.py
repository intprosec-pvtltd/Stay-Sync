"""End-to-end resident invitation, correct role and private messaging."""
import uuid
from test_v3 import client, req, create, login, complete_identity_submission
from main import SessionLocal, User
from phone_auth import assign_login_phone
from sqlalchemy import select


def owner_account():
    email=f'private-chat-{uuid.uuid4().hex}@test.pg'
    response=client.post('/api/v3/register',json={'name':'Chat Owner','email':email,
        'phone':'9876543210','password':'OwnerPass123!','role':'owner','property_name':'Chat PG'})
    assert response.status_code==201,response.text
    return login(email,'OwnerPass123!'),response.json()['id']


def new_phone():
    return '9'+str(uuid.uuid4().int%1_000_000_000).zfill(9)


def invite(owner, pid=0):
    phone=new_phone()
    result=req('POST','/v3/residents/invite',owner,{'name':'Chat Resident',
        'email':f'resident-{uuid.uuid4().hex}@test.pg','phone':phone,'property_id':pid},201)
    assert result['role']=='resident' and result['must_change_password']
    return result,phone


def mobile(phone,password,expected='resident',status=200):
    r=client.post('/api/v3/phone/login',json={'phone':phone,'password':password,'expected_role':expected})
    assert r.status_code==status,r.text
    return r.json()


def finish(owner,pid=0):
    data,phone=invite(owner,pid)
    temp=data['temporary_password']
    bad=mobile(phone,temp,'owner',403)
    assert 'token' not in bad
    auth=mobile(phone,temp)
    assert auth['user']['role']=='resident' and auth['user']['must_change_password']
    assert auth['user']['id']==data['id'] and auth['tenant_id']==data['tenant_id']
    h={'Authorization':'Bearer '+auth['token']}
    state=req('GET','/v3/state',h)
    assert state['profile']['role']=='resident' and state['profile']['must_change_password']
    assert state['profile']['tenant']['id']==data['tenant_id']
    assert 'properties' not in state
    req('GET','/v3/private-chat/contacts',h,expected=403)
    req('POST','/v3/password',h,{'current_password':temp,'new_password':'ResidentPass123!'})
    req('GET','/v3/state',h,expected=401)
    mobile(phone,temp,status=401)
    auth=mobile(phone,'ResidentPass123!')
    assert auth['user']['role']=='resident' and not auth['user']['must_change_password']
    h={'Authorization':'Bearer '+auth['token']}
    req('PUT','/v3/property-onboarding',h,{'name':'Wrong PG','city':'Bengaluru','address':'Test address','floor_count':1},403)
    complete_identity_submission(h)
    state=req('GET','/v3/state',h)
    assert state['profile']['role']=='resident' and state['properties']==[]
    return data,phone,h


def test_resident_sign_in_no_owner_registration_and_reissued_password_revokes_old_session(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET','test-secret-for-login-throttling-123456')
    owner,oid=owner_account()
    owner_phone=new_phone()
    with SessionLocal() as s:
        assign_login_phone(s,s.get(User,oid),owner_phone);s.commit()
    mobile(owner_phone,'OwnerPass123!','resident',403)
    assert mobile(owner_phone,'OwnerPass123!','owner')['user']['role']=='owner'
    data,phone,h=finish(owner)
    # Even the verified-registration endpoint cannot reuse an invited mobile.
    req('POST','/v3/phone/register',{}, {'name':'Fake owner','email':'other-'+uuid.uuid4().hex+'@test.pg',
        'phone':phone,'code':'123456','password':'OtherPass123!','property_name':'Unwanted PG'},409)
    new=req('POST',f"/v3/residents/{data['id']}/reset-access",owner)
    assert new['role']=='resident'
    req('GET','/v3/state',h,expected=401)
    mobile(phone,'ResidentPass123!',status=401)
    assert mobile(phone,new['temporary_password'])['user']['must_change_password']


def test_private_chat_isolation_history_read_and_notifications(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET','test-secret-for-login-throttling-123456')
    owner,oid=owner_account()
    other_owner,other_oid=owner_account()
    pid=create('property',{'name':'Direct chat second PG','floor_count':1},owner)
    a,_,resident=finish(owner,pid)
    b,_,other_resident=finish(owner,pid)
    c,_,foreign_resident=finish(other_owner)
    aid,bid,cid=a['id'],b['id'],c['id']
    contacts=req('GET','/v3/private-chat/contacts',resident)
    assert [p['id'] for p in contacts]==[oid] and contacts[0]['property_id']==pid
    assert {p['id'] for p in req('GET','/v3/private-chat/contacts',owner)}=={aid,bid}
    root='/v3/private-chat'
    req('GET',f'{root}/{bid}/messages',resident,expected=404)
    req('POST',f'{root}/{other_oid}/messages',resident,{'body':'wrong tenant'},404)
    req('GET',f'{root}/{aid}/messages',other_owner,expected=404)
    req('POST',f'{root}/{cid}/messages',owner,{'body':'wrong tenant'},404)
    req('GET',f'{root}/{oid}/messages',other_resident)
    m=req('POST',f'{root}/{oid}/messages',resident,{'body':'Private question 1'},201)
    n=req('POST',f'{root}/{aid}/messages',owner,{'body':'Private owner reply 2'},201)
    assert m['sender_id']==aid and m['recipient_id']==oid
    assert n['sender_id']==oid and n['recipient_id']==aid
    thread=req('GET',f'{root}/{aid}/messages',owner)['messages']
    assert [r['body'] for r in thread]==['Private question 1','Private owner reply 2']
    assert req('GET',f'{root}/{oid}/messages',other_resident)['messages']==[]
    assert req('GET',f'{root}/{bid}/messages',owner)['messages']==[]
    assert req('GET',f'{root}/{aid}/messages?limit=1',owner)['has_more']
    assert req('GET',f'{root}/{aid}/messages?before_id={n["id"]}',owner)['messages'][0]['id']==m['id']
    assert req('GET',f'{root}/{aid}/messages?after_id={m["id"]}',owner)['messages'][0]['id']==n['id']
    assert next(c for c in req('GET',f'{root}/contacts',owner) if c['id']==aid)['unread']==1
    assert req('POST',f'{root}/{aid}/read',owner,{'up_to_id':n['id']})['read']==1
    updated=req('GET',f'{root}/{oid}/messages',resident)['messages']
    assert updated[0]['read'] and not updated[1]['read']
    assert req('POST',f'{root}/{oid}/read',resident,{'up_to_id':n['id']})['read']==1
    for auth in (owner,resident,other_resident):
        state=req('GET','/v3/state',auth)
        assert not any('Private question' in x['body'] or 'Private owner reply' in x['body'] for x in state['messages'])
        assert not any('Private question' in x['body'] or 'Private owner reply' in x['body'] for x in state['notifications'])
    assert any(x['destination']=='privateChat' for x in req('GET','/v3/state',resident)['notifications'])
    assert not any(x['destination']=='privateChat' for x in req('GET','/v3/state',other_resident)['notifications'])
    req('POST',f'{root}/{aid}/messages',owner,{'body':'  '},422)
    req('POST',f'{root}/{aid}/messages',owner,{'body':'x'*2001},422)
    req('GET',f'{root}/contacts',login('staff@demo.pg'),expected=403)
    req('PATCH',f'/v3/residents/{aid}/access',owner,{'active':False})
    req('GET',f'{root}/{aid}/messages',owner,expected=404)
    req('GET',f'{root}/{oid}/messages',resident,expected=403)
    # Disabling or deleting the resident's property cannot enable private access elsewhere.
    req('DELETE',f'/v3/entities/property/{pid}',owner)
    req('GET',f'{root}/{bid}/messages',owner,expected=404)

"""Mobile-change regression tests. Run only with an isolated QA database."""
import uuid

from fastapi import HTTPException
from fastapi.testclient import TestClient

from main import app, SessionLocal, Tenant, User, passwords
import phone_auth as pa
from push_notifications import PushDevice

PW = 'QaTestPassword123!'
BASE = '/api/v3/phone'


def phone():
    return '+919' + str(uuid.uuid4().int % 1000000000).zfill(9)


def account(number):
    with SessionLocal.begin() as s:
        tenant = Tenant(name='QA mobile change')
        s.add(tenant)
        s.flush()
        user = User(tenant_id=tenant.id, name='QA Owner',
                    email=uuid.uuid4().hex+'@example.test', role='owner',
                    password_hash=passwords.hash(PW), room='')
        s.add(user)
        s.flush()
        pa.bind(s, user, number)
        return user.id, tenant.id


def login(c, number, status=200):
    r = c.post(BASE+'/login', json={'phone': number, 'password': PW})
    assert r.status_code == status, r.text
    return {'Authorization': 'Bearer '+r.json()['token']} if status == 200 else None


def transport(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET', 'mobile-change-qa-test-secret-32-chars')
    monkeypatch.setattr(pa, 'sms_config', lambda: ('qa', 'qa', 'qa'))
    sent = {}
    monkeypatch.setattr(pa, 'send_sms', lambda number, code: sent.update({number: code}))
    return sent


def test_change_number_preserves_identity_and_revokes_old_sessions(monkeypatch):
    sent = transport(monkeypatch)
    old, new, duplicate = phone(), phone(), phone()
    ident, tenant = account(old)
    account(duplicate)
    with SessionLocal.begin() as s:
        s.add(PushDevice(tenant_id=tenant, user_id=ident,
                         token='qa-'+uuid.uuid4().hex, active=1))
    c = TestClient(app)
    h, other_session = login(c, old), login(c, old)
    path = BASE+'/change'
    data = {'phone': new, 'current_password': PW}
    assert c.post(path+'/request', json=data).status_code == 401
    assert c.post(path+'/request', headers=h, json={**data, 'current_password': 'wrong'}).status_code == 400
    assert c.post(path+'/request', headers=h, json={**data, 'phone': old}).status_code == 409
    assert c.post(path+'/request', headers=h, json={**data, 'phone': duplicate}).status_code == 409
    assert sent == {}
    r = c.post(path+'/request', headers=h, json=data)
    assert r.status_code == 200, r.text
    code = sent[new]
    assert c.post(path+'/confirm', headers=other_session, json={**data, 'code': code}).status_code == 400
    wrong = '000000' if code != '000000' else '111111'
    assert c.post(path+'/confirm', headers=h, json={**data, 'code': wrong}).status_code == 400
    profile = c.get('/api/v3/profile', headers=h).json()
    assert profile['verified_login_phone'] == old
    login(c, new, 401)

    # A recovery grant issued against the original phone must stop working.
    r = c.post(BASE+'/forgot-password', json={'phone': old})
    assert r.status_code == 200, r.text
    r = c.post(BASE+'/reset/verify', json={'phone': old, 'code': sent[old]})
    assert r.status_code == 200, r.text
    grant = r.json()['reset_token']
    r = c.post(path+'/confirm', headers=h, json={**data, 'code': code})
    assert r.status_code == 200, r.text
    assert r.json() == {'ok': True, 'login_phone': new, 'reauthenticate': True}
    assert c.get('/api/v3/profile', headers=h).status_code == 401
    assert c.get('/api/v3/profile', headers=other_session).status_code == 401
    login(c, old, 401)
    new_h = login(c, new)
    profile = c.get('/api/v3/profile', headers=new_h).json()
    assert profile['id'] == ident and profile['tenant']['id'] == tenant
    assert profile['login_phone'] == profile['verified_login_phone'] == profile['phone'] == new
    assert c.post(path+'/confirm', headers=new_h, json={**data, 'code': code}).status_code == 409
    with SessionLocal() as s:
        assert s.get(pa.VerifiedPhone, ident).phone == new
        assert not s.query(pa.PhoneResetGrant).filter_by(user_id=ident).first()
        assert not s.query(PushDevice).filter_by(user_id=ident, active=1).first()
    assert c.post(BASE+'/reset-password', json={'phone': new, 'reset_token': grant,
                                                 'new_password': 'AnotherPassword123!'}).status_code == 400


def test_mobile_change_provider_failure_never_changes_binding(monkeypatch):
    transport(monkeypatch)
    old, new = phone(), phone()
    ident, _ = account(old)
    c = TestClient(app)
    h = login(c, old)
    captured = []
    def fail(number, code):
        captured.append(code)
        raise HTTPException(503, 'QA provider unavailable')
    monkeypatch.setattr(pa, 'send_sms', fail)
    data = {'phone': new, 'current_password': PW}
    r = c.post(BASE+'/change/request', headers=h, json=data)
    assert r.status_code == 503, r.text
    assert c.post(BASE+'/change/confirm', headers=h, json={**data, 'code': captured[0]}).status_code == 400
    with SessionLocal() as s:
        assert s.get(pa.VerifiedPhone, ident).phone == old

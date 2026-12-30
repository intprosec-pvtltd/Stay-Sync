"""End-to-end platform operations tests with synthetic accounts and provider responses."""
import time
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

import main
import phone_auth
from api_usage import UsageEvent, record
from main import SessionLocal, Tenant, User, app, passwords
from phone_auth import VerifiedPhone
from platform_api import AdminUser, Subscription, SubscriptionInvoice
from staysync_subscriptions import BillingStore
from trial_api import OrganizationTrial
from v3_api import Alert, put

COSTS = '/api/platform/api-costs'
SUPPORT = '/api/platform/support/tickets'
CUSTOMER = '/api/v3/support/tickets'


@pytest.fixture
def actors(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET', 'test-support-secret-32-characters-only')
    monkeypatch.setenv('PLATFORM_ADMIN_JWT_SECRET', 'test-admin-secret-32-characters-only')
    monkeypatch.setenv('TRIAL_ENFORCEMENT_ENABLED', 'false')
    monkeypatch.setenv('PUSH_ENABLED', '0')
    monkeypatch.setenv('TWOFACTOR_SUPPORT_CTID','12345678901234567')
    monkeypatch.setenv('TWOFACTOR_SUPPORT_BODY_APPROVED','1')
    monkeypatch.setattr(phone_auth, 'sms_config', lambda: ('fake', 'INPRSC', '12345678901234567'))
    marker = uuid.uuid4().hex
    phones = [f'+1500{int(marker[:8], 16) % 10000000:07d}',
              f'+1600{int(marker[:8], 16) % 10000000:07d}']
    email = [f'{role}-{marker}@example.com' for role in ('admin', 'other-admin', 'owner', 'resident')]
    secret = 'SupportTest123!'
    hashed = passwords.hash(secret)
    with SessionLocal.begin() as s:
        tenant = Tenant(name='Synthetic PG')
        s.add(tenant)
        s.flush()
        for address in email[:2]:
            s.add(AdminUser(email=address, name='Synthetic support agent', password_hash=hashed))
        users = [User(tenant_id=tenant.id, name=role, email=address, password_hash=hashed, role=role)
                 for address, role in zip(email[2:], ('owner', 'resident'))]
        s.add_all(users)
        s.flush()
        put(s, tenant.id, 'property', 240, {'name': 'Synthetic property'})
        put(s, tenant.id, 'resident_meta', users[1].id, {'property_id': 240})
        for user, phone in zip(users, phones):
            s.add(VerifiedPhone(user_id=user.id, phone=phone, verified_at=time.time()))
    client = TestClient(app)
    headers = []
    for index, address in enumerate(email):
        path = '/api/platform/auth/login' if index < 2 else '/api/login'
        response = client.post(path, json={'email': address, 'password': secret})
        assert response.status_code == 200, response.text
        headers.append({'Authorization': 'Bearer ' + response.json().get(
            'access_token' if index < 2 else 'token')})
    return client, headers, users, phones


def call(client, headers, method, path, expected=200, **kwargs):
    response = client.request(method, path, headers=headers, **kwargs)
    assert response.status_code == expected, response.text
    return response


def test_ticket_code_scope_revocation_and_audit(actors, monkeypatch):
    client, (admin, other_admin, owner, resident), (_, customer), (_, phone) = actors
    seen = []

    def submit(*args, body):
        seen.append((args[-1], body))
        return 'queued'

    monkeypatch.setattr(phone_auth, 'submit_sms', submit)
    data = {'phone': phone, 'scope': 'account', 'issue': 'Help checking room assignment'}
    call(client, owner, 'POST', SUPPORT, 401, json=data)
    one = call(client, admin, 'POST', SUPPORT, 201, json=data).json()['id']
    two = call(client, admin, 'POST', SUPPORT, 201, json=data).json()['id']
    first, second = f'{SUPPORT}/{one}', f'{SUPPORT}/{two}'
    call(client, admin, 'GET', first+'/diagnostics', 403)
    call(client, other_admin, 'POST', first+'/send-code', 404)
    call(client, admin, 'POST', first+'/send-code')
    code, message = seen.pop()
    assert one in message and 'account status' in message and code in message
    # Challenge state for a different ticket or a normal reset cannot consume this code.
    call(client, admin, 'POST', second+'/authorize', 400, json={'code': code})
    call(client, admin, 'POST', first+'/authorize', 400, json={'code': '999999' if code != '999999' else '000000'})
    authorized = call(client, admin, 'POST', first+'/authorize', json={'code': code}).json()
    assert authorized['access_active'] and 'token' not in authorized
    call(client, admin, 'POST', first+'/authorize', 409, json={'code': code})
    assert call(client, admin, 'GET', first+'/diagnostics').json()['assigned_pg'] is True
    call(client, other_admin, 'GET', first+'/diagnostics', 404)
    call(client, owner, 'POST', f'{CUSTOMER}/{one}/revoke', 404)
    assert call(client, resident, 'GET', CUSTOMER).json()[1]['id'] == one
    call(client, resident, 'POST', f'{CUSTOMER}/{one}/revoke')
    call(client, admin, 'GET', first+'/diagnostics', 403)
    call(client, admin, 'POST', first+'/close', json={'resolution': 'Confirmed property association'})
    audit = {row['action'] for row in call(client, admin, 'GET', first+'/activity').json()}
    assert {'support_access_authorized', 'support_account_viewed',
            'support_access_revoked_by_customer', 'support_ticket_closed'} <= audit
    with SessionLocal() as s:
        assert s.scalar(select(UsageEvent).where(UsageEvent.operation == 'support',
                                                UsageEvent.user_id == customer.id)).outcome == 'accepted'
        alerts = s.scalars(select(Alert).where(Alert.user_id == customer.id)).all()
        assert len(alerts) == 4 and not any(code in item.body for item in alerts)


def test_support_expiry_failure_and_erasure(actors, monkeypatch):
    from customer_support import SupportTicket
    from sms_transport import SmsDeliveryError

    client, (admin, _, _, resident), (_, customer), (_, phone) = actors
    data = {'phone': phone, 'scope': 'billing', 'issue': 'Confirm billing status'}
    ticket = call(client, admin, 'POST', SUPPORT, 201, json=data).json()['id']
    path = f'{SUPPORT}/{ticket}'
    monkeypatch.setattr(phone_auth, 'submit_sms', lambda *args, **kwargs: 'queued')
    call(client, admin, 'POST', path+'/send-code')
    with SessionLocal.begin() as s:
        item = s.get(SupportTicket, ticket)
        item.authorized_at = time.time() - 1000
        item.authorized_until = time.time() - 1
    call(client, admin, 'GET', path+'/diagnostics', 403)
    call(client, admin, 'POST', path+'/revoke')
    assert call(client, resident, 'GET', CUSTOMER).json()[0]['status'] == 'revoked'

    def failure(*args, **kwargs):
        raise SmsDeliveryError('transport_failure')

    monkeypatch.setattr(phone_auth, 'submit_sms', failure)
    failed_ticket = call(client, admin, 'POST', SUPPORT, 201, json=data).json()['id']
    call(client, admin, 'POST', f'{SUPPORT}/{failed_ticket}/send-code', 503)
    call(client, admin, 'POST', f'{SUPPORT}/{failed_ticket}/authorize', 400, json={'code': '000000'})
    user_path = f'/api/platform/users/{customer.id}'
    assert call(client, admin, 'GET', user_path+'/deletion-review').json()['eligible']
    call(client, admin, 'DELETE', user_path, json={'confirm_email': customer.email})
    with SessionLocal() as s:
        assert s.get(SupportTicket, ticket).issue == 'Account erased'
        assert s.scalar(select(UsageEvent).where(UsageEvent.user_id == customer.id)) is None


def test_allowances_reconciliation_csv_and_revenue_overlap(actors, tmp_path, monkeypatch):
    client, (admin, _, owner, _), (org_owner, resident), _ = actors
    store = BillingStore(str(tmp_path/'billing.db'), str(tmp_path/'proofs'))
    monkeypatch.setattr(main, 'subscription_store', store)
    month = datetime.now(timezone.utc).strftime('%Y-%m')
    path = f'{COSTS}/{month}'
    call(client, owner, 'GET', path, 401)
    with SessionLocal.begin() as s:
        s.add(SubscriptionInvoice(tenant_id=org_owner.tenant_id, period=month,
            billable_residents=1, unit_rate=Decimal('39'), subtotal=Decimal('39'), status='paid'))
        other = Tenant(name='Second organization')
        s.add(other)
        s.flush()
        other_id = other.id
    from test_direct_upi import config,profile
    store.save_setting('qa','tax',config())
    for tenant_id in (org_owner.tenant_id, other_id):
        store.save_profile(str(tenant_id),profile())
        row = store.issue_invoice(str(tenant_id), month, 4, 2)
        with store.connect() as ledger:
            ledger.execute("UPDATE ss_invoices SET status='paid' WHERE id=?", (row['id'],))

    with SessionLocal.begin() as s:
        s.add(OrganizationTrial(tenant_id=org_owner.tenant_id, status='trial_active',
                                expires_at=datetime.now(timezone.utc) + timedelta(days=2)))
    record('google_maps', 'test_lookup', 'accepted', units=2)
    record('google_maps', 'test_lookup', 'accepted', user_id=resident.id, units=3)
    with SessionLocal.begin() as s:
        s.add(Subscription(tenant_id=org_owner.tenant_id, status='active'))
    record('google_maps', 'test_lookup', 'failed', user_id=resident.id, retry=True)
    raw = call(client, admin, 'GET', path).json()
    providers = lambda report: {row['provider']: row for row in report['providers']}
    assert providers(raw)['google_maps']['estimated_micros'] is None
    call(client, admin, 'PUT', path+'/rates/google_maps',
         json={'unit_micros': 400000, 'free_units': 2, 'budget_micros': 1000000})
    call(client, admin, 'PUT', path+'/invoices/google_maps',
         json={'reference': '=INVOICE-1', 'billed_micros': 1500000})
    report = call(client, admin, 'GET', path).json()
    maps = providers(report)['google_maps']
    assert (maps['estimated_micros'], maps['variance_micros'], maps['used_free_units'],
            maps['failed'], maps['retries'], maps['budget_alert']) == (1200000, 300000, 2, 1, 1, True)
    assert report['revenue_micros'] == 166000000  # Paid revenue excludes GST
    pg_group = next(row for row in report['breakdowns']['property'] if row['property_id'] == 240 and row['tenant_id'] == org_owner.tenant_id)
    assert pg_group['estimated_micros'] == 1200000
    assert {row['customer_status'] for row in report['usage'] if row['provider'] == 'google_maps'} == {
        'trial_active', 'paid', 'unattributed',
    }
    assert "'=INVOICE-1" in call(client, admin, 'GET', path+'/export').text
    assert month in call(client, admin, 'GET', COSTS+'/months').json()


def test_push_retry_and_receipt_are_tracked(actors):
    from push_notifications import PushDevice, PushJob, PushReceipt, _process_job
    client, (_, _, owner, resident), (_, customer), _ = actors
    sent = []

    def send(message):
        sent.append(message)
        if len(sent) == 1:
            raise RuntimeError('Synthetic provider rejection')

    messaging = SimpleNamespace(send=send, Message=dict, Notification=dict, AndroidConfig=dict,
                                AndroidNotification=dict)
    with SessionLocal.begin() as s:
        notice = Alert(tenant_id=customer.tenant_id, user_id=customer.id, title='Support notice',
                       body='Synthetic notification', destination='notifications')
        s.add(notice)
        s.flush()
        job = PushJob(alert_id=notice.id)
        s.add_all([job, PushDevice(tenant_id=customer.tenant_id, user_id=customer.id,
                                  token=uuid.uuid4().hex)])
        s.flush()
        _process_job(s, job, messaging)
        assert job.status == 'retry'
    with SessionLocal.begin() as s:
        job = s.get(PushJob, job.id)
        _process_job(s, job, messaging)
        assert job.status == 'done'
    key = sent[-1]['data']['receipt_key']
    path = '/api/v3/push-receipts'
    call(client, owner, 'POST', path, 404, json={'key': key})
    for _ in range(2):
        call(client, resident, 'POST', path, json={'key': key})
    with SessionLocal() as s:
        receipt = s.get(PushReceipt, key)
        assert s.get(UsageEvent, receipt.usage_id).outcome == 'delivered'
        rows = s.scalars(select(UsageEvent).where(UsageEvent.provider == 'fcm',
                        UsageEvent.user_id == customer.id).order_by(UsageEvent.id)).all()
        assert [(row.outcome, row.retry) for row in rows] == [('failed', False), ('delivered', True)]


def test_in_app_consent_help_and_permission(actors):
    client, (admin, other_admin, owner, resident), (_, customer), (_, phone) = actors
    ticket = call(client, admin, 'POST', SUPPORT, 201, json={'phone':phone,'scope':'account','issue':'Check room assignment'}).json()['id']
    path = f'{SUPPORT}/{ticket}'
    customer_path = f'{CUSTOMER}/{ticket}'
    call(client, resident, 'POST', customer_path+'/approve', 409)
    call(client, admin, 'POST', path+'/request-access')
    call(client, owner, 'POST', customer_path+'/approve', 404)
    assert call(client, resident, 'POST', customer_path+'/approve').json()['access_active']
    call(client, admin, 'GET', path+'/diagnostics')
    call(client, resident, 'POST', customer_path+'/revoke')
    call(client, admin, 'GET', path+'/diagnostics', 403)
    help_path = '/api/v3/support/help'
    h = call(client, resident, 'POST', help_path, 201, json={'category':'technical','body':'Notifications not working'}).json()['id']
    call(client, owner, 'POST', f'{help_path}/{h}/reply', 404, json={'body':'Not my ticket'})
    a = '/api/platform/support/help'
    call(client, admin, 'POST', f'{a}/{h}/reply', json={'body':'Please check settings'})
    assert len(call(client, resident, 'GET', help_path).json()[0]['messages']) == 2
    call(client, admin, 'POST', f'{a}/{h}/close')
    call(client, resident, 'POST', f'{help_path}/{h}/reply', 409, json={'body':'Closed'})
    call(client, resident, 'POST', '/api/v3/push-permission', json={'status':'denied'})
    rows = call(client, admin, 'GET', '/api/platform/notification-permissions').json()
    assert any(r['user_id']==customer.id and r['status']=='denied' for r in rows)


def test_help_lifecycle_and_tenant_isolation(actors):
    client,(admin,other_admin,owner,resident),_,_=actors
    customer='/api/v3/support/help';platform='/api/platform/support/help'
    t=call(client,resident,'POST',customer,201,json={'subject':'Login trouble','category':'technical','body':'Cannot sign in on my mobile'}).json()
    tid=t['id'];assert t['subject']=='Login trouble' and t['priority']=='normal'
    call(client,owner,'POST',customer+'/'+tid+'/reply',404,json={'body':'Not my ticket'})
    call(client,resident,'GET',platform,401)
    path=platform+'/'+tid+'/update'
    result=call(client,admin,'POST',path,json={'status':'in_progress','priority':'high','assign_to_me':True}).json()
    assert result['status']=='in_progress' and result['priority']=='high' and result['assignee_id']
    call(client,other_admin,'POST',path,409,json={'assign_to_me':False})
    call(client,admin,'POST',path,json={'status':'waiting_customer'})
    assert any(t['id']==tid for t in call(client,admin,'GET',platform+'?status=waiting_customer').json())
    result=call(client,resident,'POST',customer+'/'+tid+'/reply',json={'body':'Here is the requested information'}).json()
    assert result['status']=='open'
    call(client,admin,'POST',path,422,json={'status':'closed','resolution':' '})
    result=call(client,admin,'POST',path,json={'status':'closed','resolution':'Updated customer configuration'}).json()
    assert result['resolution']=='Updated customer configuration'
    call(client,resident,'POST',customer+'/'+tid+'/reply',409,json={'body':'Still broken'})
    result=call(client,resident,'POST',customer+'/'+tid+'/reopen',json={'body':'Still broken'}).json()
    assert result['status']=='open' and result['resolution']=='' and len(result['messages'])==3
    assert call(client,admin,'GET',platform+'/summary').json()['open']>=1


def test_copy_api_rates_preserves_existing_and_reports_operations(actors):
    client,(admin,_,owner,_),_,_=actors
    first='2024-01';second='2024-02'
    data={'unit_micros':200000,'free_units':20,'budget_micros':10000000}
    call(client,admin,'PUT',f'{COSTS}/{first}/rates/2factor',json=data)
    call(client,admin,'PUT',f'{COSTS}/{first}/rates/smtp',json=data)
    call(client,admin,'PUT',f'{COSTS}/{second}/rates/smtp',json=data|{'unit_micros':300000})
    call(client,owner,'POST',f'{COSTS}/{second}/copy-rates/{first}',401)
    assert call(client,admin,'POST',f'{COSTS}/{second}/copy-rates/{first}').json()['copied']==1
    assert call(client,admin,'POST',f'{COSTS}/{second}/copy-rates/{first}').json()['copied']==0
    report=call(client,admin,'GET',f'{COSTS}/{second}').json()
    rates={r['provider']:r for r in report['providers']}
    assert rates['smtp']['unit_micros']==300000 and rates['2factor']['unit_micros']==200000
    assert 'operations' in report

from contextlib import contextmanager
from datetime import date
from types import SimpleNamespace

import main
import rent_scheduler


def test_scheduler_disabled_by_default(monkeypatch):

    monkeypatch.delenv(
        'MONTHLY_RENT_AUTOMATION_ENABLED',
        raising=False
    )

    def unexpected():
        raise AssertionError('Database must not be accessed')

    monkeypatch.setattr(
        rent_scheduler,
        'candidate_tenant_ids',
        unexpected
    )

    result = rent_scheduler.run_monthly_rent_scheduler()

    assert result['enabled'] is False
    assert result['created'] == 0
    assert result['processed'] == 0


def test_scheduler_entitlement_and_failure_isolation(monkeypatch):

    monkeypatch.setenv(
        'MONTHLY_RENT_AUTOMATION_ENABLED',
        'true'
    )

    monkeypatch.setattr(
        rent_scheduler,
        'current_rent_period',
        lambda: '2027-02'
    )
    monkeypatch.setattr(rent_scheduler,'billing_today',lambda:date(2027,2,14))

    monkeypatch.setattr(
        rent_scheduler,
        'candidate_tenant_ids',
        lambda: [1, 2, 3, 4]
    )

    def entitlement(tenant_id):

        if tenant_id == 2:
            return False, 'trial_expired'

        return True, 'paid'

    monkeypatch.setattr(
        rent_scheduler,
        'automatic_billing_entitlement',
        entitlement
    )

    attempted = []
    committed = []
    rolled_back = []

    @contextmanager
    def transaction():

        session = SimpleNamespace(tenant_id=None)

        try:
            yield session

        except Exception:
            rolled_back.append(session.tenant_id)
            raise

        else:
            committed.append(session.tenant_id)

    monkeypatch.setattr(
        rent_scheduler,
        'SessionLocal',
        SimpleNamespace(begin=transaction)
    )

    def generate(session, tenant_id, period, *, automatic):

        session.tenant_id = tenant_id

        attempted.append(tenant_id)

        assert period == '2027-02'
        assert automatic is True

        if tenant_id == 3:
            raise RuntimeError('QA generation failure')

        return {
            'created': 2,
            'existing': 1,
        }

    monkeypatch.setattr(
        rent_scheduler,
        'generate_monthly_rent',
        generate
    )

    result = rent_scheduler.run_monthly_rent_scheduler()

    assert result['enabled'] is True
    assert result['organizations'] == 4
    assert result['processed'] == 2
    assert result['skipped'] == 1
    assert result['failed'] == 1
    assert result['created'] == 4
    assert result['existing'] == 2

    assert attempted == [1, 3, 4]
    assert committed == [1, 4]
    assert rolled_back == [3]

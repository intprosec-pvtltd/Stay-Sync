from contextlib import contextmanager
from datetime import date

import main
import rent_scheduler
import rent_reminders
import rent_reminder_delivery


def test_reminder_scheduler_disabled(monkeypatch):

    monkeypatch.delenv('RENT_REMINDERS_ENABLED', raising=False)

    def forbidden():
        raise AssertionError('Database must not be queried')

    monkeypatch.setattr(
        rent_scheduler, 'candidate_tenant_ids', forbidden
    )

    result = rent_scheduler.run_rent_reminder_scheduler()

    assert result['enabled'] is False
    assert result['created'] == 0


def test_reminder_scheduler_enabled(monkeypatch):

    monkeypatch.setenv('RENT_REMINDERS_ENABLED', 'true')

    monkeypatch.setattr(
        rent_reminders,
        'billing_today',
        lambda: date(2027, 1, 10)
    )

    monkeypatch.setattr(
        rent_scheduler,
        'candidate_tenant_ids',
        lambda: [1, 2, 3, 4]
    )

    monkeypatch.setattr(
        rent_scheduler,
        'automatic_billing_entitlement',
        lambda tid: (tid != 2, 'qa')
    )

    attempted = []
    committed = []
    rolled_back = []

    @contextmanager
    def transaction():
        try:
            yield object()
        except Exception:
            rolled_back.append(attempted[-1])
            raise
        else:
            committed.append(attempted[-1])

    monkeypatch.setattr(
        rent_scheduler.SessionLocal,
        'begin',
        transaction
    )

    def deliver(session, tenant_id, today):

        attempted.append(tenant_id)

        assert today == date(2027, 1, 10)

        if tenant_id == 3:
            raise RuntimeError('Simulated failure')

        return {'created': 2, 'duplicate': 1}

    monkeypatch.setattr(
        rent_reminder_delivery,
        'deliver_rent_reminders',
        deliver
    )

    result = rent_scheduler.run_rent_reminder_scheduler()

    assert result['enabled'] is True
    assert result['organizations'] == 4
    assert result['processed'] == 2
    assert result['skipped'] == 1
    assert result['failed'] == 1
    assert result['created'] == 4
    assert result['duplicate'] == 2

    assert attempted == [1, 3, 4]
    assert committed == [1, 4]
    assert rolled_back == [3]

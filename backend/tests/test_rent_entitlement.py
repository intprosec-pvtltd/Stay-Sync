import pytest
import main

import rent_entitlement

from rent_entitlement import (
    subscription_allows_automatic_billing,
    automatic_billing_entitlement,
)


@pytest.mark.parametrize('status,expected', [
    ('paid', True),
    ('trial_active', True),
    ('trial_expired', False),
    ('paid_expired', False),
    ('suspended', False),
    ('pending', False),
    ('paused', False),
    ('cancelled', False),
    ('unknown', False),
    (None, False),
])
def test_subscription_status(status, expected):
    assert subscription_allows_automatic_billing(
        status
    ) is expected


def test_verification_failure_blocks_billing(monkeypatch):

    def fail(*args, **kwargs):
        raise RuntimeError('QA subscription verification failure')

    monkeypatch.setattr(
        rent_entitlement,
        'state',
        fail
    )

    allowed, reason = automatic_billing_entitlement(0)

    assert allowed is False
    assert reason == 'verification_failed'

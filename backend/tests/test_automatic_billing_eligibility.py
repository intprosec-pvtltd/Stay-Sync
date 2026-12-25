from types import SimpleNamespace

import pytest
import main

from monthly_rent import automatic_billing_eligibility


def settings(**changes):
    return {
        'auto_monthly_rent': True,
        'auto_billing_from_period': '2027-02',
        'rent_start_date': '2027-01-15',
        'monthly_rent': '7500',
        'rent_due_day': 5,
        'bed': 1,
        **changes
    }


@pytest.mark.parametrize('changes,room,period,expected', [
    ({}, '101', '2027-02', None),
    ({'auto_billing_from_period': None}, '101', '2027-02', 'activation_missing'),
    ({'auto_billing_from_period': '2027-13'}, '101', '2027-02', 'invalid_activation_period'),
    ({'auto_billing_from_period': '2027-03'}, '101', '2027-02', 'activation_pending'),
    ({'auto_billing_from_period': '2027-02'}, '101', '2027-03', None),
    ({'auto_monthly_rent': False}, '101', '2027-02', 'disabled'),
    ({'auto_monthly_rent': None}, '101', '2027-02', 'disabled'),
    ({'bed': 0}, '101', '2027-02', 'unallocated'),
    ({}, '', '2027-02', 'unallocated'),
    ({'bed': 'invalid'}, '101', '2027-02', 'unallocated'),
    ({'rent_start_date': None}, '101', '2027-02', 'invalid_start_date'),
    ({'rent_start_date': '2027-02-30'}, '101', '2027-03', 'invalid_start_date'),
    ({}, '101', '2027-01', 'not_commenced'),
    ({}, '101', '2026-12', 'not_commenced'),
])
def test_automatic_billing_eligibility(changes, room, period, expected):
    resident = SimpleNamespace(room=room)

    assert automatic_billing_eligibility(
        resident, settings(**changes), period
    ) == expected

import pytest
import main

from monthly_rent import (
    next_rent_period,
    billing_activation_period,
)


@pytest.mark.parametrize('period,expected', [
    ('2026-12', '2027-01'),
    ('2027-01', '2027-02'),
    ('2027-02', '2027-03'),
    ('2027-11', '2027-12'),
])
def test_next_rent_period(period, expected):
    assert next_rent_period(period) == expected


def test_new_activation():
    assert billing_activation_period(
        {}, True, '2026-12'
    ) == '2027-01'


def test_existing_activation_preserved():
    previous = {
        'auto_monthly_rent': True,
        'auto_billing_from_period': '2027-01',
    }

    assert billing_activation_period(
        previous, True, '2027-03'
    ) == '2027-01'


def test_disabled_billing():
    assert billing_activation_period(
        {'auto_monthly_rent': True},
        False,
        '2027-03'
    ) is None


def test_reactivation():
    previous = {
        'auto_monthly_rent': False,
        'auto_billing_from_period': '2027-01',
    }

    assert billing_activation_period(
        previous, True, '2027-03'
    ) == '2027-04'


def test_legacy_configuration():
    assert billing_activation_period(
        {'auto_monthly_rent': True},
        True,
        '2027-03'
    ) == '2027-04'

import pytest
from fastapi import HTTPException

import main

from v3_api import (
    OwnerResidentInvite,
    PersonInput,
    rent_configuration,
)


def config(**values):
    return OwnerResidentInvite(
        name='Rent QA Resident',
        email='rentqa@example.test',
        **values
    )


def test_automatic_billing_disabled_by_default():
    result = rent_configuration(config(monthly_rent=7500))
    assert result['auto_monthly_rent'] is False
    assert result['rent_start_date'] is None


def test_valid_automatic_billing():
    result = rent_configuration(config(
        monthly_rent=7500,
        rent_start_date='2027-01-01',
        auto_monthly_rent=True
    ))
    assert result['auto_monthly_rent'] is True
    assert result['rent_start_date'] == '2027-01-01'


@pytest.mark.parametrize('values', [
    {
        'monthly_rent': 7500,
        'auto_monthly_rent': True
    },
    {
        'monthly_rent': 0,
        'rent_start_date': '2027-01-01',
        'auto_monthly_rent': True
    },
    {
        'monthly_rent': 7500,
        'rent_start_date': '2027-02-30',
        'auto_monthly_rent': True
    },
    {
        'monthly_rent': 7500,
        'rent_start_date': '2027-13-01',
        'auto_monthly_rent': True
    },
])
def test_invalid_configuration(values):
    with pytest.raises(HTTPException) as error:
        rent_configuration(config(**values))
    assert error.value.status_code == 422


def test_existing_configuration_preserved():
    previous = {
        'rent_start_date': '2027-01-01',
        'auto_monthly_rent': True
    }

    data = PersonInput(
        name='Updated Resident',
        email='rentqa@example.test',
        monthly_rent=8500
    )

    from monthly_rent import next_rent_period

    assert rent_configuration(data, previous) == {
        **previous,
        'auto_billing_from_period': next_rent_period(),
    }


def test_owner_can_disable_automatic_billing():
    previous = {
        'rent_start_date': '2027-01-01',
        'auto_monthly_rent': True
    }

    result = rent_configuration(
        config(
            monthly_rent=7500,
            auto_monthly_rent=False
        ),
        previous
    )

    assert result['auto_monthly_rent'] is False
    assert result['rent_start_date'] == '2027-01-01'


def test_new_configuration_sets_activation(monkeypatch):
    monkeypatch.setattr(
        'monthly_rent.current_rent_period',
        lambda: '2026-12'
    )

    result = rent_configuration(config(
        monthly_rent=7500,
        rent_start_date='2026-08-15',
        auto_monthly_rent=True
    ))

    assert result['auto_billing_from_period'] == '2027-01'


def test_existing_activation_remains_unchanged():
    previous = {
        'rent_start_date': '2026-08-15',
        'auto_monthly_rent': True,
        'auto_billing_from_period': '2027-01',
    }

    data = PersonInput(
        name='Updated Resident',
        email='rentqa@example.test',
        monthly_rent=8500
    )

    assert rent_configuration(data, previous) == previous


def test_disabling_clears_activation():
    previous = {
        'rent_start_date': '2026-08-15',
        'auto_monthly_rent': True,
        'auto_billing_from_period': '2027-01',
    }

    result = rent_configuration(
        config(monthly_rent=7500, auto_monthly_rent=False),
        previous
    )

    assert result['auto_billing_from_period'] is None


def test_reactivation_sets_new_period(monkeypatch):
    monkeypatch.setattr(
        'monthly_rent.current_rent_period',
        lambda: '2027-03'
    )

    previous = {
        'rent_start_date': '2026-08-15',
        'auto_monthly_rent': False,
        'auto_billing_from_period': None,
    }

    result = rent_configuration(
        config(monthly_rent=7500, auto_monthly_rent=True),
        previous
    )

    assert result['auto_billing_from_period'] == '2027-04'

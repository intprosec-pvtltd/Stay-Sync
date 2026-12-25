from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from rent_reminders import (
    invoice_rent_status,
    reminder_milestone,
    reminder_content,
)


def invoice(**changes):
    return SimpleNamespace(**{
        'amount': Decimal('7500'),
        'paid': Decimal('0'),
        'due_date': '2027-01-10',
        'period': '2027-01',
        **changes,
    })


@pytest.mark.parametrize('day,expected', [
    (6, None),
    (7, 'upcoming'),
    (8, None),
    (9, None),
    (10, 'due_today'),
    (11, 'overdue_1'),
    (12, None),
    (17, 'overdue_7'),
    (18, None),
])
def test_reminder_schedule(day, expected):
    assert reminder_milestone(
        invoice(),
        date(2027, 1, day)
    ) == expected


@pytest.mark.parametrize('day,expected', [
    (7, 'upcoming'),
    (10, 'due_today'),
    (11, 'overdue'),
])
def test_invoice_status(day, expected):
    assert invoice_rent_status(
        invoice(),
        date(2027, 1, day)
    ) == expected


def test_fully_paid_invoice():
    record = invoice(paid=Decimal('7500'))

    assert invoice_rent_status(
        record, date(2027, 1, 17)
    ) == 'paid'

    assert reminder_milestone(
        record, date(2027, 1, 17)
    ) is None


def test_partial_payment():
    record = invoice(paid=Decimal('2500'))

    assert invoice_rent_status(
        record, date(2027, 1, 7)
    ) == 'partially_paid'

    assert invoice_rent_status(
        record, date(2027, 1, 11)
    ) == 'overdue'

    title, body = reminder_content(
        record, 'overdue_1'
    )

    assert 'INR 5,000.00' in body
    assert '7,500.00' not in body


def test_pending_payment_suppresses_reminder():
    assert reminder_milestone(
        invoice(),
        date(2027, 1, 10),
        payment_pending=True
    ) is None


def test_inactive_resident_suppresses_reminder():
    assert reminder_milestone(
        invoice(),
        date(2027, 1, 10),
        resident_active=False
    ) is None


def test_invalid_due_date():
    record = invoice(due_date='invalid')

    assert invoice_rent_status(
        record, date(2027, 1, 10)
    ) == 'invalid_due_date'

    assert reminder_milestone(
        record, date(2027, 1, 10)
    ) is None


def test_overpayment_does_not_generate_reminder():
    record = invoice(paid=Decimal('8000'))

    assert reminder_milestone(
        record, date(2027, 1, 10)
    ) is None


def test_invalid_milestone():
    with pytest.raises(ValueError):
        reminder_content(invoice(), 'unknown')

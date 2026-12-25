from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo


REMINDER_MILESTONES = {
    -3: 'upcoming',
    0: 'due_today',
    1: 'overdue_1',
    7: 'overdue_7',
}


def billing_today():
    return datetime.now(
        ZoneInfo('Asia/Kolkata')
    ).date()


def invoice_rent_status(invoice, today=None):

    today = today or billing_today()

    balance = max(
        Decimal('0'),
        Decimal(str(invoice.amount)) -
        Decimal(str(invoice.paid))
    )

    if balance == 0:
        return 'paid'

    try:
        due = date.fromisoformat(invoice.due_date)
    except (ValueError, TypeError):
        return 'invalid_due_date'

    if today > due:
        return 'overdue'

    if today == due:
        return 'due_today'

    if Decimal(str(invoice.paid)) > 0:
        return 'partially_paid'

    return 'upcoming'


def reminder_milestone(
    invoice,
    today=None,
    *,
    resident_active=True,
    payment_pending=False
):

    if not resident_active or payment_pending:
        return None

    today = today or billing_today()

    status = invoice_rent_status(invoice, today)

    if status in ('paid', 'invalid_due_date'):
        return None

    due = date.fromisoformat(invoice.due_date)

    days = (today - due).days

    return REMINDER_MILESTONES.get(days)


def reminder_content(invoice, milestone):

    balance = max(
        Decimal('0'),
        Decimal(str(invoice.amount)) -
        Decimal(str(invoice.paid))
    )

    amount = f'INR {balance:,.2f}'

    titles = {
        'upcoming': 'Upcoming rent payment',
        'due_today': 'Rent payment due today',
        'overdue_1': 'Rent payment overdue',
        'overdue_7': 'Outstanding rent reminder',
    }

    if milestone not in titles:
        raise ValueError('Invalid reminder milestone')

    body = (
        f'Your rent for {invoice.period} has an outstanding '
        f'balance of {amount}. '
        f'Due date: {invoice.due_date}. '
        'Open Stay Sync Manage to view your rent details.'
    )

    return titles[milestone], body

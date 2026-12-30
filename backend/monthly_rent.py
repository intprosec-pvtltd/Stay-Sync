from datetime import datetime, date, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from main import (
    Invoice,
    User,
    monthly_rent_due_date,
    _platform_user_enabled,
)
from v3_api import meta, alert
from rent_reminders import billing_today


def current_rent_period():
    return datetime.now(
        ZoneInfo('Asia/Kolkata')
    ).strftime('%Y-%m')


def next_rent_period(period=None):
    period = period or current_rent_period()
    monthly_rent_due_date(period, 1)

    year, month = map(int, period.split('-'))

    if month == 12:
        return f'{year + 1:04d}-01'

    return f'{year:04d}-{month + 1:02d}'


def billing_activation_period(previous, enabled, period=None):
    previous = previous or {}

    if not enabled:
        return None

    existing = previous.get('auto_billing_from_period')

    if previous.get('auto_monthly_rent') is True and existing:
        monthly_rent_due_date(existing, 1)
        return existing

    return next_rent_period(period)



def valid_billing_allocation(session, resident, settings):
    from v2_api import Room
    from v3_api import property_exists

    try:
        property_id = int(settings.get('property_id', 0))
        bed = int(settings.get('bed', 0))

        if property_id < 0 or bed < 1 or not resident.room:
            return False

        property_exists(session, resident, property_id)

        rooms = session.scalars(
            select(Room).where(
                Room.tenant_id == resident.tenant_id,
                Room.name == resident.room
            )
        ).all()

        matching = [
            room for room in rooms
            if int(meta(
                session,
                resident.tenant_id,
                'room_meta',
                room.id
            ).get('property_id', 0)) == property_id
        ]

        if len(matching) != 1:
            return False

        if bed > matching[0].beds:
            return False

        occupants = session.scalars(
            select(User).where(
                User.tenant_id == resident.tenant_id,
                User.role == 'resident',
                User.room == resident.room,
                User.id != resident.id
            )
        ).all()

        for occupant in occupants:
            other = meta(
                session,
                resident.tenant_id,
                'resident_meta',
                occupant.id
            )

            if (
                int(other.get('property_id', 0)) == property_id
                and int(other.get('bed', 0)) == bed
            ):
                return False

        return True

    except (ValueError, TypeError, OverflowError, HTTPException):
        return False


def automatic_billing_eligibility(resident, settings, period):
    from datetime import date

    if settings.get('auto_monthly_rent') is not True:
        return 'disabled'

    if not resident.room or not resident.room.strip():
        return 'unallocated'

    try:
        if int(settings.get('bed', 0)) <= 0:
            return 'unallocated'
    except (ValueError, TypeError, OverflowError):
        return 'unallocated'

    try:
        start = date.fromisoformat(
            settings.get('rent_start_date') or ''
        )
    except (ValueError, TypeError):
        return 'invalid_start_date'

    if period < start.strftime('%Y-%m') or (period == start.strftime('%Y-%m') and not settings.get('single_rent_date')):
        return 'not_commenced'

    activation = settings.get('auto_billing_from_period')

    if not activation:
        return 'activation_missing'

    try:
        monthly_rent_due_date(activation, 1)
    except (ValueError, TypeError, HTTPException):
        return 'invalid_activation_period'

    if period < activation:
        return 'activation_pending'

    return None


def automatic_invoice_ready(due_date, today):
    return today >= date.fromisoformat(due_date) - timedelta(days=1)


def automatic_periods(today):
    period=today.strftime('%Y-%m')
    return [period, next_rent_period(period)] if (today+timedelta(days=1)).month!=today.month else [period]


def generate_monthly_rent(session, tenant_id, period=None, *, automatic=False):
    period = period or current_rent_period()

    # Validate billing period before processing.
    monthly_rent_due_date(period, 1)

    today=billing_today()
    if automatic and period not in automatic_periods(today):
        raise ValueError(
            'Automatic billing is restricted to the current month or next month on its preceding day'
        )


    result = {
        'period': period,
        'created': 0,
        'existing': 0,
        'inactive': 0,
        'invalid_rent': 0,
    }

    residents = session.scalars(
        select(User).where(
            User.tenant_id == tenant_id,
            User.role == 'resident'
        ).order_by(User.id).with_for_update()
    ).all()

    for resident in residents:

        if not _platform_user_enabled(session, resident.id):
            result['inactive'] += 1
            continue

        existing = session.scalar(
            select(Invoice.id).where(
                Invoice.tenant_id == tenant_id,
                Invoice.resident_id == resident.id,
                Invoice.period == period
            )
        )

        if existing is not None:
            result['existing'] += 1
            continue

        settings = meta(
            session,
            tenant_id,
            'resident_meta',
            resident.id
        )

        if automatic:
            reason = automatic_billing_eligibility(
                resident, settings, period
            )

            if reason:
                result[reason] = result.get(reason, 0) + 1
                continue


        if automatic and not valid_billing_allocation(
            session, resident, settings
        ):
            result['invalid_allocation'] = (
                result.get('invalid_allocation', 0) + 1
            )
            continue

        try:
            rent = Decimal(str(
                settings.get('monthly_rent', '0')
            ))

            if (
                not rent.is_finite()
                or rent <= 0
                or rent > Decimal('10000000')
            ):
                result['invalid_rent'] += 1
                continue

            rent = rent.quantize(Decimal('0.01'))

            if rent <= 0:
                result['invalid_rent'] += 1
                continue

        except (InvalidOperation, ValueError, TypeError):
            result['invalid_rent'] += 1
            continue

        due_date = monthly_rent_due_date(
            period,
            settings.get('rent_due_day', 1)
        )

        if automatic and not automatic_invoice_ready(due_date,today):
            result['not_due_yet']=result.get('not_due_yet',0)+1
            continue

        try:
            with session.begin_nested():
                invoice=Invoice(
                    tenant_id=tenant_id,
                    resident_id=resident.id,
                    period=period,
                    amount=rent,
                    paid=Decimal('0.00'),
                    due_date=due_date
                )
                session.add(invoice)
                session.flush()
                if automatic:
                    # Explicitly targeted self-alerts are delivered; the target must receive
                    # the alert. No public file or invoice data is exposed.
                    alert(session,resident,'Rent invoice ready',
                          f'Your rent for {period} is INR {rent:,.2f}. Due {due_date}. Open My rent to view your invoice.',
                          'rent',user_id=resident.id,audience='resident',entity_id=invoice.id)
                    session.flush()

            result['created'] += 1

        except IntegrityError:
            duplicate = session.scalar(
                select(Invoice.id).where(
                    Invoice.tenant_id == tenant_id,
                    Invoice.resident_id == resident.id,
                    Invoice.period == period
                )
            )

            if duplicate is None:
                raise

            result['existing'] += 1

    return result

import logging
import os

from sqlalchemy import select

from main import SessionLocal, User
from monthly_rent import (
    current_rent_period,
    automatic_periods,
    generate_monthly_rent,
)
from rent_entitlement import automatic_billing_entitlement
from rent_reminders import billing_today


logger = logging.getLogger('staysync.rent_scheduler')


def scheduler_enabled():
    return os.getenv(
        'MONTHLY_RENT_AUTOMATION_ENABLED',
        'false'
    ).strip().lower() == 'true'


def candidate_tenant_ids():
    with SessionLocal() as session:
        return list(session.scalars(
            select(User.tenant_id)
            .where(User.role == 'resident')
            .distinct()
            .order_by(User.tenant_id)
        ).all())


def run_monthly_rent_scheduler():

    result = {
        'enabled': scheduler_enabled(),
        'period': current_rent_period(),
        'organizations': 0,
        'processed': 0,
        'skipped': 0,
        'failed': 0,
        'created': 0,
        'existing': 0,
    }

    if not result['enabled']:
        return result

    period = result['period']
    today = billing_today()

    tenant_ids = candidate_tenant_ids()

    result['organizations'] = len(tenant_ids)

    for tenant_id in tenant_ids:

        try:
            if current_rent_period() != period or billing_today()!=today:
                logger.warning(
                    'Billing period changed during scheduler execution'
                )
                break

            allowed, reason = automatic_billing_entitlement(
                tenant_id
            )

            if not allowed:
                result['skipped'] += 1

                logger.info(
                    'Rent generation skipped: tenant=%s reason=%s',
                    tenant_id,
                    reason
                )

                continue

            with SessionLocal.begin() as session:

                totals={'created':0,'existing':0}
                for billing_period in automatic_periods(today):
                    generated=generate_monthly_rent(session,tenant_id,billing_period,automatic=True)
                    for key in totals:
                        totals[key]+=generated[key]

            result['processed'] += 1
            result['created'] += totals['created']
            result['existing'] += totals['existing']

        except Exception:

            result['failed'] += 1

            logger.exception(
                'Monthly rent generation failed: tenant=%s',
                tenant_id
            )

    logger.info(
        'Monthly rent scheduler completed: %s',
        result
    )

    return result

def run_rent_reminder_scheduler():

    from rent_reminder_delivery import deliver_rent_reminders
    from rent_reminders import billing_today

    enabled = os.getenv(
        'RENT_REMINDERS_ENABLED', 'false'
    ).strip().lower() == 'true'

    result = {
        'enabled': enabled,
        'organizations': 0,
        'processed': 0,
        'skipped': 0,
        'failed': 0,
        'created': 0,
        'duplicate': 0,
    }

    if not enabled:
        return result

    today = billing_today()
    tenant_ids = candidate_tenant_ids()

    result['organizations'] = len(tenant_ids)

    for tenant_id in tenant_ids:

        try:

            if billing_today() != today:
                break

            allowed, reason = automatic_billing_entitlement(
                tenant_id
            )

            if not allowed:
                result['skipped'] += 1
                continue

            with SessionLocal.begin() as session:
                delivered = deliver_rent_reminders(
                    session, tenant_id, today
                )

            result['processed'] += 1
            result['created'] += delivered['created']
            result['duplicate'] += delivered['duplicate']

        except Exception:
            result['failed'] += 1
            logger.exception(
                'Rent reminder processing failed: tenant=%s',
                tenant_id
            )

    logger.info('Rent reminder scheduler: %s', result)

    return result

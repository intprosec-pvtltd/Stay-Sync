import logging

from sqlalchemy import select

from main import SessionLocal, User, _platform_user_enabled
from trial_api import state


logger = logging.getLogger(__name__)

ALLOWED_STATUSES = frozenset({
    'paid',
    'trial_active',
})


def subscription_allows_automatic_billing(status):
    return status in ALLOWED_STATUSES


def automatic_billing_entitlement(tenant_id):
    try:
        with SessionLocal() as session:

            subscription = state(
                session,
                tenant_id,
                strict=True
            )

            status = subscription.get('status')

            if not subscription_allows_automatic_billing(status):
                return False, status or 'unknown_subscription'

            owners = session.scalars(
                select(User).where(
                    User.tenant_id == tenant_id,
                    User.role == 'owner'
                )
            ).all()

            if not any(
                _platform_user_enabled(session, owner.id)
                for owner in owners
            ):
                return False, 'no_active_owner'

            return True, status

    except Exception:
        logger.exception(
            'Automatic rent entitlement check failed for tenant %s',
            tenant_id
        )

        return False, 'verification_failed'

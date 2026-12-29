from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from main import (
    Invoice,
    Payment,
    User,
    _platform_user_enabled,
)

from v3_api import Document, doc, alert

from rent_reminders import (
    billing_today,
    reminder_milestone,
    reminder_content,
)


def deliver_rent_reminders(session, tenant_id, today=None):

    today = today or billing_today()

    result = {
        'created': 0,
        'duplicate': 0,
        'inactive': 0,
        'payment_pending': 0,
        'not_due': 0,
    }

    invoices = session.scalars(
        select(Invoice).where(
            Invoice.tenant_id == tenant_id,
            Invoice.amount > Invoice.paid
        ).order_by(Invoice.id).with_for_update()
    ).all()

    for invoice in invoices:

        resident = session.scalar(
            select(User).where(
                User.id == invoice.resident_id,
                User.tenant_id == tenant_id,
                User.role == 'resident'
            )
        )

        if resident is None or not _platform_user_enabled(
            session, resident.id
        ):
            result['inactive'] += 1
            continue

        milestone = reminder_milestone(invoice, today)

        if milestone is None:
            result['not_due'] += 1
            continue

        pending = session.scalar(
            select(Payment.id).where(
                Payment.tenant_id == tenant_id,
                Payment.invoice_id == invoice.id,
                Payment.status == 'pending'
            ).limit(1)
        )

        if pending is not None:
            result['payment_pending'] += 1
            continue

        key = f'{invoice.id}:{milestone}'

        if doc(session, tenant_id, 'rent_reminder', key):
            result['duplicate'] += 1
            continue

        try:
            with session.begin_nested():

                session.add(Document(
                    tenant_id=tenant_id,
                    kind='rent_reminder',
                    key=key,
                    payload={
                        'invoice_id': invoice.id,
                        'resident_id': resident.id,
                        'milestone': milestone,
                        'created_on': today.isoformat()
                    }
                ))

                session.flush()

                title, body = reminder_content(
                    invoice, milestone
                )

                alert(
                    session,
                    resident,
                    title,
                    body,
                    'rent',
                    user_id=resident.id, entity_id=invoice.id
                )

                session.flush()

            result['created'] += 1

        except IntegrityError:

            if not doc(
                session, tenant_id, 'rent_reminder', key
            ):
                raise

            result['duplicate'] += 1

    return result

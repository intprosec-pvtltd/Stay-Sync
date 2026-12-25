from datetime import date
from decimal import Decimal
from uuid import uuid4

import main

from sqlalchemy import select

from main import (
    Invoice, Payment, SessionLocal,
    Tenant, User, passwords
)

from platform_api import PlatformUserAccess
from v3_api import Alert, Document
from rent_reminder_delivery import deliver_rent_reminders


def test_rent_reminder_delivery(monkeypatch):

    monkeypatch.setenv('PUSH_ENABLED', '0')

    with SessionLocal.begin() as s:

        tenant = Tenant(name='Rent Reminder QA')
        foreign = Tenant(name='Foreign Reminder QA')

        s.add_all([tenant, foreign])
        s.flush()

        password_hash = passwords.hash(
            'ReminderQA123!'
        )

        def create_invoice(
            name,
            paid='0',
            role='resident',
            tenant_id=None,
            due_date='2027-01-10'
        ):

            tid = tenant_id or tenant.id

            resident = User(
                tenant_id=tid,
                name=name,
                email=f'{uuid4().hex}@example.test',
                password_hash=password_hash,
                role=role,
                room='QA Room'
            )

            s.add(resident)
            s.flush()

            invoice = Invoice(
                tenant_id=tid,
                resident_id=resident.id,
                period='2027-01',
                amount=Decimal('7500'),
                paid=Decimal(paid),
                due_date=due_date
            )

            s.add(invoice)
            s.flush()

            return resident, invoice

        active, active_invoice = create_invoice(
            'Active Resident'
        )

        partial, partial_invoice = create_invoice(
            'Partial Payment', paid='2500'
        )

        paid, paid_invoice = create_invoice(
            'Paid Resident', paid='7500'
        )

        pending, pending_invoice = create_invoice(
            'Pending Payment'
        )

        inactive, inactive_invoice = create_invoice(
            'Inactive Resident'
        )

        removed, removed_invoice = create_invoice(
            'Removed Resident', role='former_resident'
        )

        future, future_invoice = create_invoice(
            'Future Rent', due_date='2027-01-25'
        )

        other, other_invoice = create_invoice(
            'Foreign Resident', tenant_id=foreign.id
        )

        s.add(PlatformUserAccess(
            user_id=inactive.id,
            is_active=0
        ))

        s.add(Payment(
            tenant_id=tenant.id,
            invoice_id=pending_invoice.id,
            resident_id=pending.id,
            amount=Decimal('7500'),
            reference='QA-PENDING-PAYMENT',
            status='pending'
        ))

        s.flush()

        today = date(2027, 1, 10)

        first = deliver_rent_reminders(
            s, tenant.id, today
        )

        assert first['created'] == 2
        assert first['inactive'] == 2
        assert first['payment_pending'] == 1
        assert first['not_due'] == 1

        second = deliver_rent_reminders(
            s, tenant.id, today
        )

        assert second['created'] == 0
        assert second['duplicate'] == 2

        alerts = s.scalars(
            select(Alert).where(
                Alert.tenant_id == tenant.id
            )
        ).all()

        assert len(alerts) == 2

        recipients = {a.user_id: a for a in alerts}

        assert set(recipients) == {
            active.id, partial.id
        }

        assert 'INR 5,000.00' in recipients[
            partial.id
        ].body

        assert all(
            a.destination == 'rent'
            for a in alerts
        )

        markers = s.scalars(
            select(Document).where(
                Document.tenant_id == tenant.id,
                Document.kind == 'rent_reminder'
            )
        ).all()

        assert len(markers) == 2

        assert s.scalar(
            select(Alert.id).where(
                Alert.tenant_id == foreign.id
            )
        ) is None

        next_day = deliver_rent_reminders(
            s, tenant.id, date(2027, 1, 11)
        )

        assert next_day['created'] == 2

        repeated = deliver_rent_reminders(
            s, tenant.id, date(2027, 1, 11)
        )

        assert repeated['created'] == 0
        assert repeated['duplicate'] == 2

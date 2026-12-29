from decimal import Decimal
from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import select

from main import Invoice, SessionLocal, Tenant, User, passwords
from platform_api import PlatformUserAccess
from monthly_rent import generate_monthly_rent
from v3_api import put
from v2_api import Room


def test_automatic_generation(monkeypatch):

    monkeypatch.setattr(
        'monthly_rent.current_rent_period',
        lambda: '2027-02'
    )
    monkeypatch.setattr('monthly_rent.billing_today',lambda:date(2027,2,27))

    with SessionLocal.begin() as s:

        tenant = Tenant(name='Automatic Rent QA')
        foreign_tenant = Tenant(name='Foreign Rent QA')

        s.add_all([tenant, foreign_tenant])
        s.flush()

        s.add_all([
            Room(tenant_id=tenant.id, name='QA Room', beds=30),
            Room(tenant_id=foreign_tenant.id, name='QA Room', beds=30)
        ])
        s.flush()

        next_bed = 0

        password_hash = passwords.hash('AutomaticRentQA123!')

        def resident(name, tenant_id=None, role='resident',
                     room='QA Room', **changes):

            nonlocal next_bed
            next_bed += 1

            tid = tenant_id if tenant_id is not None else tenant.id

            user = User(
                tenant_id=tid,
                name=name,
                email=f'{uuid4().hex}@example.test',
                password_hash=password_hash,
                role=role,
                room=room
            )

            s.add(user)
            s.flush()

            settings = {
                'monthly_rent': '7500',
                'rent_due_day': 5,
                'rent_start_date': '2027-01-15',
                'auto_monthly_rent': True,
                'auto_billing_from_period': '2027-02',
                'bed': next_bed,
                **changes
            }

            put(s, tid, 'resident_meta', user.id, settings)

            return user

        active = resident('Eligible Resident')

        month_end = resident(
            'Month End',
            monthly_rent='8500',
            rent_due_day=31
        )

        disabled = resident(
            'Disabled Billing',
            auto_monthly_rent=False
        )

        first_month = resident(
            'First Month',
            rent_start_date='2027-02-01'
        )

        pending = resident(
            'Pending Activation',
            auto_billing_from_period='2027-03'
        )

        missing = resident(
            'Missing Activation',
            auto_billing_from_period=None
        )

        unallocated = resident(
            'Unallocated',
            room='',
            bed=0
        )

        missing_room = resident(
            'Missing Room',
            room='Nonexistent Room'
        )

        invalid_bed = resident(
            'Invalid Bed',
            bed=999
        )

        inactive = resident('Inactive Resident')

        removed = resident(
            'Removed Resident',
            role='former_resident'
        )

        invalid = resident(
            'Invalid Rent',
            monthly_rent='0'
        )

        existing = resident('Existing Invoice')

        foreign = resident(
            'Foreign Resident',
            tenant_id=foreign_tenant.id
        )

        s.add(PlatformUserAccess(
            user_id=inactive.id,
            is_active=0
        ))

        s.add(Invoice(
            tenant_id=tenant.id,
            resident_id=existing.id,
            period='2027-02',
            amount=Decimal('9000'),
            paid=Decimal('2500'),
            due_date='2027-02-10'
        ))

        s.flush()

        first = generate_monthly_rent(
            s, tenant.id, automatic=True
        )

        assert first['created'] == 2
        assert first['existing'] == 1
        assert first['inactive'] == 1
        assert first['disabled'] == 1
        assert first['not_commenced'] == 1
        assert first['activation_pending'] == 1
        assert first['activation_missing'] == 1
        assert first['unallocated'] == 1
        assert first['invalid_rent'] == 1
        assert first['invalid_allocation'] == 2

        second = generate_monthly_rent(
            s, tenant.id, automatic=True
        )

        assert second['created'] == 0
        assert second['existing'] == 3

        invoices = s.scalars(
            select(Invoice).where(
                Invoice.tenant_id == tenant.id,
                Invoice.period == '2027-02'
            )
        ).all()

        records = {i.resident_id: i for i in invoices}

        assert set(records) == {
            active.id,
            month_end.id,
            existing.id
        }

        assert records[active.id].amount == Decimal('7500')
        assert records[active.id].due_date == '2027-02-05'

        assert records[month_end.id].amount == Decimal('8500')
        assert records[month_end.id].due_date == '2027-02-28'

        assert records[existing.id].amount == Decimal('9000')
        assert records[existing.id].paid == Decimal('2500')
        assert records[existing.id].due_date == '2027-02-10'

        for excluded in (
            disabled, first_month, pending, missing,
            unallocated, inactive, removed, invalid
        ):
            assert excluded.id not in records

        assert s.scalar(
            select(Invoice).where(
                Invoice.resident_id == foreign.id
            )
        ) is None


@pytest.mark.parametrize('period', [
    '2027-01',
    '2027-03',
])
def test_automatic_generation_rejects_noncurrent_period(
    monkeypatch, period
):
    monkeypatch.setattr(
        'monthly_rent.current_rent_period',
        lambda: '2027-02'
    )
    monkeypatch.setattr('monthly_rent.billing_today',lambda:date(2027,2,27))

    with SessionLocal.begin() as s:
        with pytest.raises(
            ValueError,
            match='restricted to the current month'
        ):
            generate_monthly_rent(
                s, 0, period, automatic=True
            )

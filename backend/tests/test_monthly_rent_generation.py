from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select

from main import Invoice, SessionLocal, Tenant, User, passwords
from platform_api import PlatformUserAccess
from monthly_rent import generate_monthly_rent
from v3_api import put


def test_monthly_generation_and_duplicate_prevention():

    with SessionLocal.begin() as s:

        tenant = Tenant(name='Monthly Rent QA')
        other = Tenant(name='Other Tenant QA')

        s.add_all([tenant, other])
        s.flush()

        password_hash = passwords.hash('MonthlyRentQA123!')

        def resident(name, tenant_id, rent, day, role='resident'):
            user = User(
                tenant_id=tenant_id,
                name=name,
                email=f'{uuid4().hex}@example.test',
                password_hash=password_hash,
                role=role,
                room='QA Room'
            )

            s.add(user)
            s.flush()

            put(s, tenant_id, 'resident_meta', user.id, {
                'monthly_rent': rent,
                'rent_due_day': day
            })

            return user

        active = resident('Active', tenant.id, '7500', 5)
        month_end = resident('Month End', tenant.id, '8500', 31)
        existing = resident('Existing', tenant.id, '9000', 10)
        inactive = resident('Inactive', tenant.id, '6000', 5)
        removed = resident(
            'Removed', tenant.id, '7000', 5, 'former_resident'
        )
        invalid = resident('Invalid', tenant.id, '0', 5)
        foreign = resident('Foreign', other.id, '5000', 5)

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
            s, tenant.id, '2027-02'
        )

        assert first['created'] == 2
        assert first['existing'] == 1
        assert first['inactive'] == 1
        assert first['invalid_rent'] == 1

        second = generate_monthly_rent(
            s, tenant.id, '2027-02'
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

        assert len(records) == 3

        assert records[active.id].amount == Decimal('7500')
        assert records[active.id].due_date == '2027-02-05'

        assert records[month_end.id].amount == Decimal('8500')
        assert records[month_end.id].due_date == '2027-02-28'

        assert records[existing.id].amount == Decimal('9000')
        assert records[existing.id].paid == Decimal('2500')

        assert inactive.id not in records
        assert removed.id not in records
        assert invalid.id not in records

        assert s.scalar(
            select(Invoice).where(
                Invoice.resident_id == foreign.id
            )
        ) is None

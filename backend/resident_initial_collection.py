"""Explicit initial monthly invoice and externally collected rent/deposit.

Called only in the transaction that creates an authorized owner's new resident.
The existing unique invoice constraint and unique mobile binding prevent duplicate
financial records. No money is moved by this operation.
"""
from decimal import Decimal
from main import Invoice, Payment, monthly_rent_due_date
from rent_reminders import billing_today
from resident_deposits import paise
from v3_api import audit, iso, now, put

def record_initial_collection(s, owner, resident, data):
    period = billing_today().strftime('%Y-%m')
    verified = data.initial_collection is True
    rent = data.monthly_rent
    deposit = data.deposit_amount
    reference = f'ONBOARDING-{resident.id}-{period}'
    if rent > 0:
        invoice = Invoice(tenant_id=owner.tenant_id, resident_id=resident.id,
                          period=period, amount=rent,
                          paid=rent if verified else Decimal('0.00'),
                          due_date=monthly_rent_due_date(period, data.rent_due_day or 1))
        s.add(invoice)
        s.flush()
        if verified:
            payment = Payment(tenant_id=owner.tenant_id, invoice_id=invoice.id,
                              resident_id=resident.id, amount=rent,
                              reference=reference, status='approved')
            s.add(payment)
            s.flush()
            put(s, owner.tenant_id, 'payment_meta', payment.id, {
                'source':'owner_initial_collection', 'bank_confirmed':True,
                'reviewed_by':owner.id, 'reviewed_at':iso(now()),
                'reason':'Owner confirmed actual collection at resident onboarding'})
    if deposit > 0 and verified:
        key = f'{resident.id}:initial-collection-{period}'
        put(s, owner.tenant_id, 'resident_deposit_event', key, {
            'resident_id':resident.id, 'action':'collect', 'amount_paise':paise(deposit),
            'reference':reference, 'at':iso(now()), 'recorded_by':owner.id})
    audit(s, owner, 'resident_initial_collection', {
        'resident_id':resident.id, 'period':period, 'confirmed':verified,
        'rent_paise':paise(rent), 'deposit_paise':paise(deposit)})

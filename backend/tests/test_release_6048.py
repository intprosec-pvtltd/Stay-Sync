"""Initial collection is explicit and atomic, separate from the refundable ledger."""
from decimal import Decimal
import pytest
from sqlalchemy import select
from fastapi import HTTPException
from main import SessionLocal,Tenant,User,Invoice,Payment
from v3_api import OwnerResidentInvite,invite_resident,meta
from test_release_6041 import person
from resident_deposits import get_deposit,DepositTransfer,record_transfer
from rent_reminders import billing_today
from monthly_rent import generate_monthly_rent
from staysync_subscriptions import BillingStore

def test_initial_paid_unpaid_and_legacy():
    with SessionLocal() as s:
        t=Tenant(name='6048 QA');s.add(t);s.flush()
        owner=person(s,t,'owner');s.commit()
        for i,flag in enumerate((True,False,None)):
            data=OwnerResidentInvite(name=f'QA new {i}',phone='900006048'+str(i),monthly_rent=Decimal('8500.55'),deposit_amount=Decimal('5000.25'),rent_due_day=31,initial_collection=flag)
            result=invite_resident(data,owner,s);rid=result['id']
            invoice=s.scalar(select(Invoice).where(Invoice.resident_id==rid))
            payments=s.scalars(select(Payment).where(Payment.resident_id==rid)).all()
            ledger=get_deposit(rid,owner,s)
            assert ledger['required_paise']==500025
            assert ledger['resident_phone']=='+91900006048'+str(i)
            if flag is None:
                assert invoice is None
                assert ledger['outstanding_paise']==500025
            else:
                assert invoice.period==billing_today().strftime('%Y-%m')
                assert invoice.amount==Decimal('8500.55')
                assert invoice.paid==(invoice.amount if flag else 0)
                assert ledger['held_paise']==(500025 if flag else 0)
                assert ledger['outstanding_paise']==(0 if flag else 500025)
                assert len(payments)==int(flag)
                if flag:
                    assert payments[0].status=='approved'
                    assert payments[0].amount==invoice.amount
                    assert meta(s,t.id,'payment_meta',payments[0].id)['source']=='owner_initial_collection'
                    refunded=record_transfer(rid,DepositTransfer(action='refund',amount=Decimal('1000.25'),reference='QA external transfer',operation_id='6048-qa-partial-refund',verified=True),owner,s)
                    assert refunded['held_paise']==400000
                    with pytest.raises(HTTPException):
                        record_transfer(rid,DepositTransfer(action='refund',amount=Decimal('4000.01'),reference='QA invalid refund',operation_id='6048-qa-excess-refund',verified=True),owner,s)
                    s.rollback()
            with pytest.raises(HTTPException):invite_resident(data,owner,s)
            s.rollback()
            assert len(s.scalars(select(User).where(User.tenant_id==t.id,User.role=='resident')).all())==i+1
        summary=generate_monthly_rent(s,t.id,billing_today().strftime('%Y-%m'))
        assert summary['existing']==2
        assert summary['created']==1
        assert len(s.scalars(select(Payment).where(Payment.tenant_id==t.id)).all())==1

def test_plan_rebrand_preserves_prices_and_stable_keys(tmp_path):
    store=BillingStore(str(tmp_path/'new6048.db'),str(tmp_path/'media'))
    plans=store.plan_catalog('1')
    assert [p['name'] for p in plans]==['Try','Work','Consistent','Win']
    assert [p['id'] for p in plans]==['starter','growth','business','scale']
    assert [p['rate_cents'] for p in plans]==[4900,2900,2600,2300]

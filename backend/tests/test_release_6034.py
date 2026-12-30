"""Split owner/resident billing, exact aggregate GST and immutable history."""
import base64
import csv
import io
from staysync_subscriptions import BillingStore, calculate_invoice
import direct_upi
from test_direct_upi import config,profile


def test_owner_and_resident_lines():
    q=calculate_invoice(10,1)
    assert q['owner_rate_cents']==2900 and q['resident_rate_cents']==4900
    assert q['owner_charge_cents']==2900
    assert q['resident_charge_cents']==49000
    assert (q['gross_cents'],q['subtotal_cents'],q['gst_cents'],q['amount_cents'])==(51900,51900,9342,61242)
    assert calculate_invoice(0,1)['resident_charge_cents']==0
    assert calculate_invoice(0,1)['amount_cents']==3422


def test_period_discount_estimate_and_invoice_match(tmp_path):
    store=BillingStore(str(tmp_path/'ledger.sqlite'),str(tmp_path/'media'))
    estimate=store.quote('one',10,1,months=3)
    assert (estimate['owner_charge_cents'],estimate['resident_charge_cents'],estimate['gross_cents'],estimate['gst_cents'],estimate['amount_cents'])==(8700,147000,155700,28026,183726)
    store.save_setting('qa','tax',config())
    store.save_profile('one',profile())
    for months in (1,3,12):
        q=store.quote('one',10,1,months=months)
        assert q['owner_charge_cents']==2900*months
        assert q['resident_charge_cents']==49000*months
        assert q['amount_cents']==61242*months
        assert q['cgst_cents']+q['sgst_cents']+q['igst_cents']==q['gst_cents']
    store.save_setting('qa','discount:one',10)
    q=store.quote('one',1,1)
    assert q['discount_cents']==8
    assert q['subtotal_cents']==7792 and q['gst_cents']==1403
    assert q['cgst_cents']+q['sgst_cents']==1403
    assert q['amount_cents']==9195
    inv=store.issue_invoice('one','2026-11',5,1,owners=1,expected_amount_cents=q['amount_cents'])
    snapshot=store.snapshot(inv['id'])
    assert snapshot['owner_charge_cents']==2900 and snapshot['resident_charge_cents']==4900
    assert snapshot['amount_cents']==inv['amount_cents']==9195
    store.save_setting('qa','discount:one',0)
    assert store.issue_invoice('one','2026-11',6,20,owners=4)['id']==inv['id']
    assert store.snapshot(inv['id'])==snapshot


def test_new_pdf_and_csv_snapshot_lines(tmp_path):
    store=BillingStore(str(tmp_path/'ledger.sqlite'),str(tmp_path/'media'))
    store.save_setting('qa','tax',config())
    store.save_profile('one',profile())
    inv=store.issue_invoice('one','2026-11',20,10,owners=1,expected_amount_cents=61242)
    snap=store.snapshot(inv['id'])
    doc=direct_upi.pdf_document(snap['invoice_number'],inv['created_at'],'QA subscription',snap,inv['status'])
    assert base64.b64decode(doc['data']).startswith(b'%PDF')
    report=direct_upi.csv_report([snap,{'invoice_number':'legacy','amount_cents':2900}])
    rows=list(csv.DictReader(io.StringIO(base64.b64decode(report['data']).decode())))
    assert rows[0]['owner_charge_cents']=='2900' and rows[0]['resident_charge_cents']=='49000'
    assert rows[0]['amount_cents']=='61242'
    assert rows[1]['owner_charge_cents']==rows[1]['resident_charge_cents']==''

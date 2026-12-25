import base64
from urllib.parse import urlsplit,parse_qs
import pytest
from fastapi import HTTPException
import direct_upi as d

def gstin(state='29'):
    prefix=state+'ABCDE1234F1Z';chars='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    total=sum(v//36+v%36 for i,c in enumerate(prefix) for v in [chars.index(c)*(1 if i%2==0 else 2)])
    return prefix+chars[(36-total%36)%36]

def config(inclusive=False):
    return d.tax_values(d.TaxConfig(enabled=True,gstin=gstin(),name='QA Supplier',address='QA test address',state='29',sac='998314',inclusive=inclusive))

def profile(state='29'):
    return d.profile_values(d.BillingProfile(name='QA Buyer',address='QA test address',state=state,gstin=gstin(state)))

def test_slab_boundaries():
    assert [d.resident_rate(x) for x in [0,1,60,61,150,151,250,251,500,501]]==[0,2900,2900,2600,2600,2300,2300,2000,2000,None]
    assert d.resident_rate(501,custom=1700)==1700

def test_intra_inter_and_listing():
    a=d.tax_breakdown(45*2900,config(),profile());assert (a['cgst_cents'],a['sgst_cents'],a['igst_cents'],a['amount_cents'])==(11745,11745,0,153990)
    b=d.tax_breakdown(45*2900,config(),profile('33'));assert (b['cgst_cents'],b['igst_cents'],b['amount_cents'])==(0,23490,153990)
    c=d.tax_breakdown(9900,config(),profile());assert c['amount_cents']==11682
    assert d.tax_breakdown(9900,config(True),profile())['amount_cents']==9900

def test_gst_fails_closed():
    with pytest.raises(HTTPException):d.tax_values(d.TaxConfig(enabled=True))
    with pytest.raises(HTTPException):d.tax_breakdown(9900,config())
    with pytest.raises(HTTPException):d.profile_values(d.BillingProfile(name='QA User',address='QA address',state='33',gstin=gstin()))
    assert d.tax_breakdown(9900,{'enabled':False})['gst_cents']==0

def test_checkout_and_pdf():
    tax=d.tax_breakdown(9900,config(),profile())
    result=d.checkout({'upi_id':'qa@example','payee':'QA only','enabled':True},'QA123456',tax['amount_cents'],'Listing')
    q=parse_qs(urlsplit(result['upi_uri']).query);assert q['am']==['116.82'] and q['tr']==['QA123456'] and q['pa']==['qa@example']
    assert base64.b64decode(result['qr_data'].split(',')[1]).startswith(b'\x89PNG')
    assert base64.b64decode(d.pdf_document('QA001','2026-12-17','Listing',tax,'paid')['data']).startswith(b'%PDF')
    with pytest.raises(HTTPException):d.checkout({'enabled':False},'QA123456',9900,'Listing')

def test_bank_reconciliation():
    payments=[{'reference':'QA123456','amount_paise':11682}]
    assert d.reconcile_statement('reference,amount_paise\nQA123456,11682',payments)['matched']==1
    assert d.reconcile_statement('reference,amount_paise\nQA123456,9900',payments)['rows'][0]['result']=='amount_mismatch'
    assert d.reconcile_statement('reference,amount_paise\nQA123456,11682\nQA123456,11682',payments)['matched']==0

def test_account_qr_preview_does_not_create_payment(monkeypatch):
    seen=[]
    monkeypatch.setattr(d,'qr_data',lambda uri:seen.append(uri) or 'data:image/png;base64,QA')
    cfg={'upi_id':'qa@example','payee':'QA only','enabled':True}
    preview=d.account_preview(cfg)
    assert preview['account_qr'] and 'account_qr' not in cfg
    q=parse_qs(urlsplit(seen[0]).query)
    assert q['pa']==['qa@example'] and 'am' not in q and 'tr' not in q
    assert 'account_qr' not in d.account_preview(cfg|{'enabled':False})


def test_previously_enabled_legacy_corporate_qr_and_explicit_disable(tmp_path,monkeypatch):
    from staysync_subscriptions import BillingStore
    store=BillingStore(str(tmp_path/'billing.db'),str(tmp_path/'media'))
    assert not store.upi()['enabled']
    monkeypatch.setattr(store,'qr',lambda:dict(enabled=True,beneficiary='QA recipient',upi_id='qa@example'))
    assert store.upi()['enabled'] and store.upi()['upi_id']=='qa@example'
    assert d.account_preview(store.upi())['account_qr'].startswith('data:image/png;base64,')
    store.save_setting('qa','upi',{'enabled':False,'upi_id':'qa@example','payee':'QA recipient'})
    assert not store.upi()['enabled']
    assert 'account_qr' not in d.account_preview(store.upi())

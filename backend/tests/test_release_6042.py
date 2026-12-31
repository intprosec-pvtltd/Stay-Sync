"""Volume price boundaries, actual menu snapshots and private complaint PDF."""
from datetime import datetime,timedelta
import asyncio,io
import pytest
from fastapi import HTTPException,UploadFile
from starlette.datastructures import Headers
from test_release_6041 import person
from main import SessionLocal,Tenant
from meal_polls import IST,PollInput,create_poll,vote,VoteInput,poll_detail
from staysync_subscriptions import BillingStore,calculate_invoice,resident_volume_rate
from test_direct_upi import config,profile
from v3_api import ComplaintInput,upload,download,create_entity,meta

@pytest.mark.parametrize('count,rate',[(0,0),(1,4900),(30,4900),(31,2900),(60,2900),(61,2600),(120,2600),(121,2300),(250,2300),(251,2300),(1000,2300)])
def test_volume_boundaries(count,rate):
    assert resident_volume_rate(count)==rate
    q=calculate_invoice(count,1)
    assert q['resident_charge_cents']==count*rate
    assert q['owner_charge_cents']==2900
    assert q['amount_cents']==q['subtotal_cents']+q['gst_cents']

def test_quote_invoice_and_legacy_amount(tmp_path):
    store=BillingStore(str(tmp_path/'ledger.db'),str(tmp_path/'media'))
    store.save_setting('qa','tax',config());store.save_profile('qa',profile())
    q=store.quote('qa',30,1,months=3)
    first=store.issue_invoice('qa','2026-10',30,30,owners=1,months=3,expected_amount_cents=q['amount_cents'])
    old=store.snapshot(first['id'])
    assert old['pricing_policy']=='resident_volume_6046' and old['resident_rate_cents']==4900
    assert store.issue_invoice('qa','2026-10',31,31,owners=1)['id']==first['id']
    assert store.snapshot(first['id'])==old
    assert store.quote('qa',31,1)['resident_rate_cents']==2900

def test_poll_menu_and_window():
    with SessionLocal() as s:
        t=Tenant(name='6042 meals');s.add(t);s.flush()
        owner=person(s,t,'owner');resident=person(s,t,'resident');s.commit()
        day=datetime.now(IST).date()+timedelta(days=1)
        with pytest.raises(HTTPException) as e:
            create_poll(PollInput(property_id=0,day=day,meal='breakfast',closes_at='07:00',serving_start='08:00'),owner,s)
        assert e.value.status_code==422;s.rollback()
        poll=create_poll(PollInput(property_id=0,day=day,meal='breakfast',closes_at='07:00',menu='Dosa and chutney',serving_start='07:30',serving_end='09:30'),owner,s)
        assert poll['menu']=='Dosa and chutney' and poll['serving_end']=='09:30'
        assert vote(poll['id'],VoteInput(attending=True),resident,s)['my_vote'] is True
        assert poll_detail(poll['id'],resident,s)['serving_start']=='07:30'

def test_complaint_pdf_and_default_priority():
    assert ComplaintInput(category='Fan',description='Fan not working').priority=='Medium'
    with SessionLocal() as s:
        t=Tenant(name='6042 attachment');s.add(t);s.flush()
        owner=person(s,t,'owner');resident=person(s,t,'resident');other=person(s,t,'resident');s.commit()
        f=UploadFile(io.BytesIO(b'%PDF-1.4\n%%EOF'),filename='complaint.pdf',headers=Headers({'content-type':'application/pdf'}))
        saved=asyncio.run(upload('complaint',f,resident,s))
        assert saved['content_type']=='application/pdf'
        complaint=create_entity('complaint',{'category':'Fan','description':'Fan not working','file_id':saved['id']},resident,s)
        record=meta(s,t.id,'ticket_meta',complaint['id'])
        assert record['file_id']==saved['id'] and record['priority']=='Medium'
        assert download(saved['id'],owner,s).media_type=='application/pdf'
        assert download(saved['id'],resident,s).media_type=='application/pdf'
        with pytest.raises(HTTPException) as e:download(saved['id'],other,s)
        assert e.value.status_code==403
        f=UploadFile(io.BytesIO(b'not a PDF'),filename='fake.pdf',headers=Headers({'content-type':'application/pdf'}))
        with pytest.raises(HTTPException) as e:asyncio.run(upload('complaint',f,resident,s))
        assert e.value.status_code==415

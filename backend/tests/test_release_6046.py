"""Isolated integration coverage for the new owner operations, no real SMS or payment."""
import io
from datetime import datetime,timedelta
from decimal import Decimal
from unittest.mock import patch
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from main import SessionLocal,Tenant,User,Invoice
from v2_api import Room
from v3_api import Document,OwnerResidentInvite,invite_resident,meta,put,delete_bed,Alert
from test_release_6041 import person
from resident_bulk import Batch,parse_file,validate_rows,import_batch,invitations,resend
from resident_deposits import DepositTransfer,record_transfer,get_deposit,list_deposits
from resident_invitation_sms import process_one
from owner_dashboard import dashboard
from owner_meal_reminders import run_once,missing
from meal_polls import IST
from account_deletion import owner_delete,EraseConfirm
from staysync_subscriptions import BillingStore,resident_volume_rate
from phone_auth import login_number

def test_four_tiers(tmp_path):
    store=BillingStore(str(tmp_path/'billing.db'),str(tmp_path/'media'))
    plans=store.plan_catalog('1')
    assert [(p['min_residents'],p['max_residents'],p['rate_cents']) for p in plans]==[(1,30,4900),(31,60,2900),(61,120,2600),(121,None,2300)]
    assert resident_volume_rate(1000)==2300

def test_csv_xlsx_parse_and_atomic_import(monkeypatch):
    from openpyxl import Workbook
    raw=b'name,phone,property_id,room,bed,monthly_rent,deposit_amount\nQA A,9000060461,0,A,1,5000,8000\nQA B,9000060462,0,A,2,5000,8000\n'
    rows=parse_file(raw,'residents.csv')
    wb=Workbook();wb.active.append(list(rows[0]));wb.active.append(list(rows[0].values()));buf=io.BytesIO();wb.save(buf)
    assert parse_file(buf.getvalue(),'residents.xlsx')[0]==rows[0]
    with pytest.raises(HTTPException):parse_file(raw,'residents.pdf')
    with SessionLocal() as s:
        t=Tenant(name='6046 bulk PG');s.add(t);s.flush();owner=person(s,t,'owner');s.add(Room(tenant_id=t.id,name='A',beds=2));s.commit()
        assert all(r['valid'] for r in validate_rows(s,owner,rows))
        assert not validate_rows(s,owner,[rows[0],{**rows[1],'bed':'1'}])[1]['valid']
        monkeypatch.setattr('resident_bulk.configured',lambda:False)
        with pytest.raises(HTTPException) as e:import_batch(Batch(rows=rows,operation_id='not-configured-6046'),owner,s)
        assert e.value.status_code==503;s.rollback()
        monkeypatch.setattr('resident_bulk.configured',lambda:True)
        monkeypatch.setattr('resident_invitation_sms.configured',lambda:True)
        with pytest.raises(HTTPException) as e:import_batch(Batch(rows=[rows[0],{**rows[1],'bed':'1'}],operation_id='invalid-batch-6046'),owner,s)
        assert e.value.status_code==409;s.rollback()
        assert not s.scalar(select(User).where(User.tenant_id==t.id,User.role=='resident'))
        batch=Batch(rows=rows,operation_id='valid-batch-6046-123')
        result=import_batch(batch,owner,s)
        assert result['created']==2 and result==import_batch(batch,owner,s)
        assert 'temporary_password' not in str(result)
        assert all(r['status']=='pending' for r in invitations(owner,s))
        assert all(row['required_paise']==800000 for row in list_deposits(owner,s))
        sent=[]
        monkeypatch.setattr('resident_invitation_sms.send',lambda phone,pg,password:sent.append((phone,pg,password)) or 'accepted')
        assert process_one() and process_one()
        assert len(sent)==2 and all(x[1]=='6046 bulk PG' and len(x[2])==20 for x in sent)
        s.expire_all()
        assert {r['status'] for r in invitations(owner,s)}=={'accepted'}
        for x in sent:
            assert all(x[2] not in str(d.payload) for d in s.scalars(select(Document).where(Document.tenant_id==t.id)))
        assert dashboard(None,'2026-12',owner,s)['assigned_beds']==2

def test_deposit_limits_and_resident_removal():
    with SessionLocal() as s:
        t=Tenant(name='6046 deposit');other=Tenant(name='6046 unrelated');s.add_all([t,other]);s.flush()
        owner=person(s,t,'owner');outsider=person(s,other,'owner');s.commit()
        result=invite_resident(OwnerResidentInvite(name='Deposit QA',phone='9000060463',deposit_amount=Decimal('5000.50'),monthly_rent=Decimal('9000')),owner,s)
        rid=result['id'];r=s.get(User,rid)
        def transfer(action,amount,op,ref,verified=True):
            return record_transfer(rid,DepositTransfer(action=action,amount=Decimal(amount),operation_id=op,reference=ref,verified=verified),owner,s)
        with pytest.raises(HTTPException):transfer('refund','1','refund-before-collect','REF-001')
        s.rollback()
        first=transfer('collect','5000.50','collect-6046-001','COLLECTION1')
        assert first['held_paise']==500050 and transfer('collect','5000.50','collect-6046-001','COLLECTION1')==first
        with pytest.raises(HTTPException):transfer('refund','5000.51','refund-over-limit','REF-002')
        s.rollback()
        assert get_deposit(rid,r,s)['held_paise']==500050
        with pytest.raises(HTTPException):get_deposit(rid,outsider,s)
        s.rollback()
        assert owner_delete(rid,EraseConfirm(confirm_phone=login_number(s,r)),owner,s)['history_retained']
        assert s.get(User,rid).role=='former_resident'
        assert transfer('refund','5000.50','refund-6046-0001','REFUND1')['held_paise']==0
        assert get_deposit(rid,owner,s)['status']=='refunded'

def test_meal_reminder_deduplicates_and_bed_unassigns():
    with SessionLocal() as s:
        t=Tenant(name='6046 meals and beds');s.add(t);s.flush();owner=person(s,t,'owner')
        r=Room(tenant_id=t.id,name='R',beds=2);s.add(r);s.flush()
        resident=person(s,t,'resident',r.name);put(s,t.id,'resident_meta',resident.id,{'property_id':0,'bed':2})
        s.commit()
        day=datetime.now(IST).date()
        moment=datetime.combine(day,datetime.min.time(),IST).replace(hour=6,minute=1)
        assert len(missing(s,owner,day))==6
        assert run_once(moment)>=1 and run_once(moment)==0
        alerts=s.scalars(select(Alert).where(Alert.user_id==owner.id,Alert.destination=='mealPolls')).all()
        assert len(alerts)==1 and '6:00 AM IST' in alerts[0].body
        with pytest.raises(HTTPException):delete_bed(r.id,1,owner,s)
        s.rollback()
        assert delete_bed(r.id,2,owner,s)['residents_unassigned']==1
        assert s.get(User,resident.id).room==''
        assert dashboard(None,'2026-12',owner,s)['beds']==1

def test_admin_accommodation_deletion_tenant_boundary():
    from admin_accommodation import remove,DeleteAccommodation
    from platform_api import AdminUser,AdminAudit
    from uuid import uuid4
    with SessionLocal() as s:
        t=Tenant(name='6046 admin target');other=Tenant(name='6046 admin unrelated');s.add_all([t,other]);s.flush()
        person(s,t,'owner');person(s,other,'owner')
        room=Room(tenant_id=t.id,name='Admin room',beds=2);foreign=Room(tenant_id=other.id,name='Admin room',beds=2)
        admin=AdminUser(name='QA Admin',email=uuid4().hex+'@example.test',password_hash='not-a-real-password',is_active=1)
        s.add_all([room,foreign,admin]);s.commit()
        payload=DeleteAccommodation(name='Admin room',organization=t.name,bed=2)
        with pytest.raises(HTTPException) as e:remove(t.id,'bed',foreign.id,payload,admin,s)
        assert e.value.status_code==404;s.rollback()
        assert remove(t.id,'bed',room.id,payload,admin,s)['beds']==1
        assert s.get(Room,foreign.id).beds==2
        assert s.scalar(select(AdminAudit).where(AdminAudit.admin_id==admin.id,AdminAudit.action=='admin_accommodation_delete'))

def test_import_limit():
    header='name,phone,property_id,room,bed,monthly_rent\n'
    def file(n):return (header+''.join(f'Resident {i},9006046{i:03},0,A,{i+1},5000\n' for i in range(n))).encode()
    assert len(parse_file(file(100),'100.csv'))==100
    with pytest.raises(HTTPException):parse_file(file(101),'101.csv')

def test_sms_uses_separate_exact_approved_template(monkeypatch):
    from urllib.parse import parse_qs
    from resident_invitation_sms import send,configured
    monkeypatch.setenv('RESIDENT_INVITE_SMS_ENABLED','1')
    monkeypatch.setenv('TWOFACTOR_RESIDENT_INVITE_CTID','123450604612345')
    monkeypatch.setenv('TWOFACTOR_RESIDENT_INVITE_TEXT','Welcome to {pg_name}. Mobile: {phone}. Temporary password: {password}.')
    monkeypatch.setattr('resident_invitation_sms.configuration',lambda:('qa-key','INPRSC','123450604600000'))
    class Reply:
        status=200
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def read(self,*args):return b'{"Status":"Success"}'
    def request(req,timeout):
        data=parse_qs(req.data.decode())
        assert data['ctid']==['123450604612345']
        assert data['module']==['TRANS_SMS']
        assert data['to']==['919000060464']
        assert data['msg']==['Welcome to QA {phone} PG. Mobile: +919000060464. Temporary password: Abcdef123456789ABCDE.']
        return Reply()
    monkeypatch.setattr('resident_invitation_sms.urlopen',request)
    assert configured() and send('+919000060464','QA {phone} PG','Abcdef123456789ABCDE')=='accepted'

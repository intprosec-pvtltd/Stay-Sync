"""Owner-only property deletion and default property UPI regression tests."""
import uuid
from test_v3 import client, login, req, create
from main import SessionLocal
from v3_api import doc, put

def new_owner():
    email=f'property-{uuid.uuid4().hex}@test.pg'
    r=client.post('/api/v3/register',json={'name':'Property Owner','email':email,
        'phone':'9876543210','password':'OwnerPass123!','role':'owner','property_name':'Primary PG'})
    assert r.status_code==201,r.text
    return login(email,'OwnerPass123!')

def test_empty_property_deletion_and_cross_tenant_boundary():
    owner=new_owner()
    other=new_owner()
    pid=create('property',{'name':'Extra PG','upi':'extra@upi'},owner)
    req('DELETE',f'/v3/entities/property/{pid}',other,expected=404)
    req('DELETE',f'/v3/entities/property/{pid}',login('resident@demo.pg'),expected=403)
    req('DELETE','/v3/entities/property/0',owner)
    assert 0 not in [p['id'] for p in req('GET','/v3/state',owner)['properties']]
    req('GET',f'/v3/joining-code?property_id={pid}',owner)
    from PIL import Image
    from io import BytesIO
    img=BytesIO()
    Image.new('RGB',(10,10),'purple').save(img,format='PNG')
    assert client.post(f'/api/identity/display-photos/property/{pid}',headers=owner,
        files={'file':('test.png',img.getvalue(),'image/png')}).status_code==200
    req('POST',f'/explore/owner/properties/{pid}/code',owner,expected=200)
    req('DELETE',f'/v3/entities/property/{pid}',owner)
    state=req('GET','/v3/state',owner)
    assert pid not in [p['id'] for p in state['properties']]
    assert pid not in [p['property_id'] for p in state['property_payment_methods']]
    req('GET',f'/v3/property-payment?property_id={pid}',owner,expected=404)
    req('DELETE',f'/v3/entities/property/{pid}',owner,expected=404)
    req('POST',f'/explore/owner/properties/{pid}/code',owner,expected=404)
    tid=state['profile']['tenant']['id']
    with SessionLocal() as s:
        assert doc(s,tid,'property',pid) is None
        assert doc(s,tid,'property_payment',pid) is None
        assert doc(s,tid,'property_joining_code',f'property:{pid}') is None
        from identity_api import display_photo
        from explore_bridge import LinkGrant
        from main import User
        from sqlalchemy import select
        assert display_photo(s,tid,'property',pid) is None
        assert s.scalar(select(LinkGrant).where(LinkGrant.property_id==pid,
            LinkGrant.owner_id.in_(select(User.id).where(User.tenant_id==tid)))) is None

def test_legacy_archived_can_be_deleted_but_not_reactivated():
    owner=new_owner()
    pid=create('property',{'name':'Old PG'},owner)
    tid=req('GET','/v3/state',owner)['profile']['tenant']['id']
    with SessionLocal() as s:
        row=doc(s,tid,'property',pid)
        put(s,tid,'property',pid,{**row.payload,'archived':True})
        s.commit()
    req('PUT',f'/v3/entities/property/{pid}',owner,{'name':'Old PG','archived':False},409)
    req('DELETE',f'/v3/entities/property/{pid}',owner)
    active=create('property',{'name':'New PG'},owner)
    req('PUT',f'/v3/entities/property/{active}',owner,{'name':'New PG','archived':True},409)
    req('POST','/v3/entities/property',owner,{'name':'New archived PG','archived':True},409)

def test_linked_business_data_cascades_without_erasing_history():
    owner=new_owner()
    pid=create('property',{'name':'Occupied PG','floor_count':2},owner)
    room=create('room',{'name':'101','beds':2,'floor':'Floor 1','property_id':pid},owner)
    other=create('room',{'name':'201','beds':2,'floor':'Floor 2','property_id':pid},owner)
    req('POST','/v3/residents/invite',owner,{'name':'Resident Example','email':f'res-{uuid.uuid4().hex}@test.pg','property_id':pid,'room':'101','bed':1},201)
    req('DELETE',f'/v3/entities/room/{room}',owner)
    state=req('GET','/v3/state',owner)
    assert room not in [r['id'] for r in state['rooms']]
    assert any(r['property_id']==pid and r['room']=='' and r['bed']==0 for r in state['residents'])
    req('DELETE',f'/v3/entities/property/{pid}/floors/Floor%202',owner)
    state=req('GET','/v3/state',owner)
    assert other not in [r['id'] for r in state['rooms']]
    assert 'Floor 2' not in next(p['floors'] for p in state['properties'] if p['id']==pid)
    req('POST','/v3/entities/room',owner,{'name':'New','beds':1,'floor':'Floor 2','property_id':pid},422)
    create('expense',{'property_id':pid,'period':'2026-12','amount':'100','description':'Test expense','category':'General'},owner)
    req('DELETE',f'/v3/entities/property/{pid}',owner)
    state=req('GET','/v3/state',owner)
    assert pid not in [p['id'] for p in state['properties']]
    assert any(r['property_id']==-1 and not r['is_active'] for r in state['residents'])
    assert any(e['property_id']==pid for e in state['expenses'])

def test_property_upi_consistent_in_trial_and_after_payment_edit(monkeypatch):
    owner=new_owner()
    req('POST','/trial/start',owner)
    monkeypatch.setenv('TRIAL_ENFORCEMENT_ENABLED','true')
    pid=create('property',{'name':'Trial PG','upi':'trial@upi'},owner)
    def destination():return req('GET',f'/v3/property-payment?property_id={pid}',owner)
    def property_row():return next(p for p in req('GET','/v3/state',owner)['properties'] if p['id']==pid)
    assert destination()['upi_id']=='trial@upi'
    assert destination()['configured'] is True
    assert destination()['account_qr'].startswith('data:image/png;base64,')
    req('PUT','/v3/property-payment',owner,{'property_id':pid,'upi_id':'updated@upi','bank_account':'123456789','bank_holder':'Owner'})
    assert property_row()['upi']=='updated@upi'
    req('PUT',f'/v3/entities/property/{pid}',owner,{'name':'Trial PG','upi':'final@upi'})
    assert destination()['upi_id']=='final@upi'
    assert destination()['bank_account']=='123456789'
    req('PUT',f'/v3/entities/property/{pid}',owner,{'name':'Renamed PG'})
    assert destination()['upi_id']=='final@upi'
    req('PUT','/v3/property-payment',owner,{'property_id':pid,'upi_id':'','bank_holder':'Owner'})
    assert destination()['upi_id']==''
    assert destination()['bank_account']=='123456789'
    assert property_row()['upi']==''
    # Simulate a verified paid entitlement in this isolated test database.
    from platform_api import Subscription
    tid=req('GET','/v3/state',owner)['profile']['tenant']['id']
    with SessionLocal() as s:
        s.get(Subscription,tid).status='active'
        s.commit()
    assert req('GET','/trial/me',owner)['status']=='paid'
    req('PUT','/v3/property-payment',owner,{'property_id':pid,'upi_id':'paid@upi'})
    assert destination()['upi_id']=='paid@upi'
    assert property_row()['upi']=='paid@upi'


def test_existing_property_upi_fallback_and_qr_only_settings():
    owner=new_owner()
    pid=create('property',{'name':'Legacy PG','upi':'legacy@upi'},owner)
    tid=req('GET','/v3/state',owner)['profile']['tenant']['id']
    with SessionLocal() as s:
        s.delete(doc(s,tid,'property_payment',pid))
        s.commit()
    assert req('GET',f'/v3/property-payment?property_id={pid}',owner)['upi_id']=='legacy@upi'
    with SessionLocal() as s:
        put(s,tid,'property_payment',pid,{'qr_file_id':None})
        s.commit()
    assert req('GET',f'/v3/property-payment?property_id={pid}',owner)['upi_id']=='legacy@upi'


def test_delete_occupied_short_stay_keeps_verified_refund_history():
    from short_stay import Booking, Inventory, Night, MealUpgrade
    from datetime import date, timedelta
    owner=new_owner()
    pid=create('property',{'name':'Short stay PG','floor_count':1},owner)
    rid=create('room',{'name':'Short stay 1','beds':2,'floor':'Ground','property_id':pid},owner)
    tid=req('GET','/v3/state',owner)['profile']['tenant']['id']
    bid=uuid.uuid4().hex
    arrival=date.today().isoformat()
    departure=(date.today()+timedelta(days=2)).isoformat()
    with SessionLocal() as s:
        s.add(Inventory(room_id=rid,tenant_id=tid,property_id=pid,nightly=25000,weekly=175000,food_daily=0,deposit=10000,capacity=2,min_nights=1,max_nights=30))
        s.add(Booking(id=bid,tenant_id=tid,room_id=rid,property_id=pid,room_name='Short stay 1',property_name='Short stay PG',name='Guest',email='guest@example.test',phone='9876543210',arrival=arrival,departure=departure,guests=1,food=False,nightly=25000,weekly=175000,food_daily=0,deposit=10000,total=60000,paid=20000,status='checked_in',session_hash='old',invitation_hash='old'))
        s.add(Night(room_id=rid,day=arrival,booking_id=bid))
        s.add(MealUpgrade(booking_id=bid,start=arrival,end=departure,amount=5000))
        s.commit()
    req('DELETE',f'/v3/entities/room/{rid}',owner)
    with SessionLocal() as s:
        b=s.get(Booking,bid)
        assert b.status=='cancelled' and b.room_id==-rid and b.paid==20000 and b.refunded==0
        assert not b.session_hash and not b.invitation_hash
        assert s.get(Inventory,rid) is None and s.get(Night,(rid,arrival)) is None
        assert s.get(MealUpgrade,bid).status=='rejected'
    req('POST',f'/v3/short-stay/bookings/{bid}/action',owner,{'action':'check_in'},409)
    req('POST',f'/v3/short-stay/bookings/{bid}/action',owner,{'action':'cancellation_refund','amount':10000,'reference':'QA-external-verified','response_note':'Room removed, refund confirmed'})
    with SessionLocal() as s:assert s.get(Booking,bid).refunded==10000


def test_delete_only_primary_and_start_new_property():
    owner=new_owner()
    req('DELETE','/v3/entities/property/0',owner)
    assert req('GET','/v3/state',owner)['properties']==[]
    req('POST','/v2/rooms',owner,{'name':'Deleted PG room','beds':1},404)
    pid=create('property',{'name':'Replacement','floor_count':1},owner)
    assert create('room',{'name':'New room','beds':2,'floor':'Ground','property_id':pid},owner)

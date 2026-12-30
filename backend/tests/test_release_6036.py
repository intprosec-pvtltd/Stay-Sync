"""Regression coverage for the cumulative 6036 mobile/backend changes."""
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from test_v3 import req, create, complete_identity_submission
from test_resident_access_private_chat import owner_account, new_phone, mobile
from main import SessionLocal, Invoice, User
from v3_api import Alert, meta
from meal_polls import IST
import monthly_rent
import rent_reminders


def test_phone_only_resident_first_password_property_counts_and_delete(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET','qa-only-6036-phone-key-1234567890123456789')
    owner,_=owner_account()
    other,_=owner_account()
    pid=create('property',{'name':'New Wing'},owner)
    phone=new_phone()
    resident=req('POST','/v3/residents/invite',owner,{'name':'New Resident','phone':phone,'property_id':pid},201)
    assert resident['email'].endswith('@staysync.invalid')
    auth=mobile(phone,resident['temporary_password'])
    h={'Authorization':'Bearer '+auth['token']}
    req('POST','/v3/password',{}, {'new_password':'ResidentPass123!'},401)
    req('POST','/v3/password',owner,{'new_password':'ResidentPass123!'},400)
    req('POST','/v3/password',h,{'new_password':'ResidentPass123!'})
    req('GET','/v3/state',h,expected=401)
    auth=mobile(phone,'ResidentPass123!')
    h={'Authorization':'Bearer '+auth['token']}
    req('POST','/v3/password',h,{'new_password':'OtherPass123!'},400)
    complete_identity_submission(h)
    state=req('GET','/v3/state',owner)
    assert next(p for p in state['properties'] if p['id']==pid)['active_residents']==1
    assert req('POST','/v3/copilot/ask',owner,{'question':'ಎಷ್ಟು ನಿವಾಸಿಗಳು','language':'kn'})['answer'].find('ಸಕ್ರಿಯ ನಿವಾಸಿಗಳು: 1')>=0
    req('DELETE',f"/v3/residents/{resident['id']}",other,{'confirm_phone':'+91'+phone},404)
    req('DELETE',f"/v3/residents/{resident['id']}",owner,{'confirm_phone':'+919000000000'},400)
    req('DELETE',f"/v3/residents/{resident['id']}",owner,{'confirm_phone':'+91'+phone})
    assert next(p for p in req('GET','/v3/state',owner)['properties'] if p['id']==pid)['active_residents']==0


def test_meals_one_alert_for_all_three_and_correct_scope(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET','qa-only-6036-meal-key-123456')
    owner,oid=owner_account()
    pid=create('property',{'name':'Meal Wing'},owner)
    day=(datetime.now(IST).date()+timedelta(days=1)).isoformat()
    for meal,cutoff in [('breakfast','07:00'),('lunch','11:00'),('dinner','17:00')]:
        req('POST','/v3/meal-polls',owner,{'property_id':pid,'day':day,'meal':meal,'closes_at':cutoff},201)
    with SessionLocal() as s:
        tenant=s.get(User,oid).tenant_id
        alerts=s.scalars(select(Alert).where(Alert.tenant_id==tenant,Alert.destination=='mealPolls')).all()
        # Each meal publication owns a distinct delivery ledger; retain one daily summary in the inbox.
        assert len(alerts)==3
        current=[a for a in alerts if not meta(s,tenant,'alert_meta',a.id).get('superseded')]
        assert len(current)==1
        assert all(meal in current[0].body for meal in ('Breakfast','Lunch','Dinner'))
        assert meta(s,tenant,'alert_meta',current[0].id)['property_id']==pid
    assert len(req('GET',f'/v3/meal-polls?property_id={pid}&day={day}',owner)['polls'])==3


def test_single_date_invoice_one_day_early_and_next_month(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET','qa-only-6036-rent-key-123456')
    owner,_=owner_account()
    create('room',{'name':'Rent Room','beds':2,'property_id':0},owner)
    # Accept a single date when no historical rent start date is supplied.
    monkeypatch.setattr(rent_reminders,'billing_today',lambda: date(2027,1,20))
    phone=new_phone()
    r=req('POST','/v3/residents/invite',owner,{'name':'Rent Resident','phone':phone,'property_id':0,
        'room':'Rent Room','bed':1,'monthly_rent':'7500','rent_due_day':1,'single_rent_date':True,'auto_monthly_rent':True},201)
    tid=r['tenant_id'];rid=r['id']
    with SessionLocal.begin() as s:
        assert meta(s,tid,'resident_meta',rid)['auto_billing_from_period']=='2027-02'
        monkeypatch.setattr(monthly_rent,'billing_today',lambda:date(2027,1,30))
        assert monthly_rent.generate_monthly_rent(s,tid,'2027-01',automatic=True)['created']==0
        monkeypatch.setattr(monthly_rent,'billing_today',lambda:date(2027,1,31))
        assert monthly_rent.automatic_periods(date(2027,1,31))==['2027-01','2027-02']
        assert monthly_rent.generate_monthly_rent(s,tid,'2027-02',automatic=True)['created']==1
        assert monthly_rent.generate_monthly_rent(s,tid,'2027-02',automatic=True)['created']==0
        invoice=s.scalar(select(Invoice).where(Invoice.resident_id==rid))
        assert invoice.due_date=='2027-02-01' and invoice.amount==Decimal('7500')
        alerts=s.scalars(select(Alert).where(Alert.tenant_id==tid,Alert.user_id==rid,Alert.destination=='rent')).all()
        assert len(alerts)==1 and '2027-02-01' in alerts[0].body
        assert not monthly_rent.automatic_invoice_ready('2027-02-28',date(2027,2,26))
        assert monthly_rent.automatic_invoice_ready('2027-02-28',date(2027,2,27))

def test_copilot_selected_language_and_privacy(monkeypatch):
    import copilot, json
    from io import BytesIO
    calls=[]
    monkeypatch.setattr(copilot,'model_config',lambda:('https://generativelanguage.googleapis.com/v1beta/openai/chat/completions','gemini-3.5-flash-lite','qa-only'))
    def fake_response(request,timeout):
        calls.append(json.loads(request.data))
        return BytesIO(json.dumps({'choices':[{'message':{'content':'வாடகை பக்கத்தைத் திறக்கவும்.'},'finish_reason':'stop'}]}).encode())
    monkeypatch.setattr(copilot,'urlopen',fake_response)
    r=copilot.grounded_answer('How can I pay rent?', 'resident', language='ta')
    assert r['answer']=='வாடகை பக்கத்தைத் திறக்கவும்.'
    assert 'Always answer in Tamil' in calls[0]['messages'][0]['content']
    assert 'at most 3 short bullets' in calls[0]['messages'][0]['content']
    p=copilot.grounded_answer('my password is Secret123','resident',language='ta')
    assert p['availability']=='private' and len(calls)==1
    assert copilot.grounded_answer('today','resident',language='ta')['answer'].startswith('இன்று:')

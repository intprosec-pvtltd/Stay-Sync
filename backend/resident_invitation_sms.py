"""Separate approved DLT invitation SMS. Never modify the existing OTP transport.

The queue stores no temporary password or rendered SMS. Claiming a pending item
rotates the hash, commits it and marks sending before the external request.
Uncertain deliveries are visible and never retried automatically.
"""
import json, logging, os, re, threading, time
from datetime import timedelta
from urllib.parse import urlencode
from urllib.request import Request
from sqlalchemy import select
from fastapi import HTTPException
from main import User, Tenant, SessionLocal, _platform_user_enabled
from v3_api import Document, doc, meta, put, issue_temporary_access, property_name, now
from phone_auth import login_number
from sms_transport import configuration, urlopen, SmsDeliveryError

log=logging.getLogger('staysync.invitation')
def config():
    key,sender,peid=configuration()
    ctid=os.getenv('TWOFACTOR_RESIDENT_INVITE_CTID','').strip()
    template=os.getenv('TWOFACTOR_RESIDENT_INVITE_TEXT','')
    if os.getenv('RESIDENT_INVITE_SMS_ENABLED')!='1' or not re.fullmatch(r'\d{10,25}',ctid):
        raise SmsDeliveryError('invitation_template_unconfigured')
    # Must use a separate approved CTID; never repurpose an OTP template.
    if ctid in {'1077473840027246015','1077391590000094674',*
            (os.getenv('TWOFACTOR_'+p+'_CTID','') for p in ('REGISTER','RESET','CHANGE','ENROLL','SUPPORT'))}:
        raise SmsDeliveryError('invitation_template_unconfigured')
    fields=('{pg_name}','{phone}','{password}')
    if any(template.count(x)!=1 for x in fields) or '{' in re.sub(r'\{(?:pg_name|phone|password)\}','',template):
        raise SmsDeliveryError('invitation_template_unconfigured')
    return key,sender,peid,ctid,template

def configured():
    try: config(); return True
    except SmsDeliveryError: return False

def send(phone,pg,password):
    key,sender,peid,ctid,template=config()
    if not re.fullmatch(r'\+91[6-9][0-9]{9}',phone) or not re.fullmatch(r'[A-Za-z0-9]{20}',password):
        raise SmsDeliveryError('invalid_destination')
    # Refuse unsupported control characters rather than silently changing a PG name.
    if not pg.strip() or any(ord(c)<32 for c in pg) or len(pg)>120:
        raise SmsDeliveryError('invalid_property_name')
    body=re.sub(r'\{(pg_name|phone|password)\}',lambda m:{'pg_name':pg,'phone':phone,'password':password}[m[1]],template)
    req=Request('https://2factor.in/API/R1/',data=urlencode({'module':'TRANS_SMS','apikey':key,
        'to':phone[1:],'from':sender,'msg':body,'peid':peid,'ctid':ctid}).encode(),
        headers={'Content-Type':'application/x-www-form-urlencoded','Accept':'application/json'},method='POST')
    try:
        with urlopen(req,timeout=15) as response:
            raw=response.read(65537)
            if len(raw)>65536 or not 200<=getattr(response,'status',200)<300:
                raise SmsDeliveryError('provider_rejected')
            if json.loads(raw).get('Status')!='Success':
                raise SmsDeliveryError('provider_rejected')
    except SmsDeliveryError:raise
    except Exception:raise SmsDeliveryError('delivery_unknown') from None
    return 'accepted'

def queue(s,owner,resident):
    previous=meta(s,owner.tenant_id,'resident_invitation',resident.id)
    if previous.get('status')=='pending' or (previous.get('status')=='sending' and now().timestamp()-previous.get('updated_at',0)<300):
        raise HTTPException(409,'An invitation is already queued or being sent.')
    if previous.get('updated_at',0)>now().timestamp()-60 and previous.get('status')!='not_configured':
        raise HTTPException(429,'Wait one minute before resending.')
    if not meta(s,owner.tenant_id,'onboarding',resident.id).get('must_change'):
        raise HTTPException(409,'This resident already changed their password. Use existing account recovery.')
    if not login_number(s,resident):
        raise HTTPException(422,'Resident login mobile is missing.')
    state={'status':'pending' if configured() else 'not_configured','owner_id':owner.id,
           'updated_at':now().timestamp(),'attempts':previous.get('attempts',0)}
    put(s,owner.tenant_id,'resident_invitation',resident.id,state)
    return state['status']

def process_one():
    with SessionLocal() as s:
        item=s.scalar(select(Document).where(Document.kind=='resident_invitation',
            Document.payload['status'].as_string()=='pending').order_by(Document.id).limit(1))
        if not item:return False
        tid,rid=item.tenant_id,int(item.key)
        # Serialize against deletion, password resets and resend.
        s.get(Tenant,tid,with_for_update=True)
        resident=s.get(User,rid,with_for_update=True,populate_existing=True)
        item=s.scalar(select(Document).where(Document.tenant_id==tid,Document.kind=='resident_invitation',
            Document.key==str(rid)).with_for_update().execution_options(populate_existing=True))
        if not item or item.payload.get('status')!='pending':return True
        state=dict(item.payload)
        owner=s.get(User,state['owner_id'])
        if not resident or resident.tenant_id!=tid or resident.role!='resident' or not _platform_user_enabled(s,rid) or not owner or owner.tenant_id!=tid or owner.role!='owner' or not _platform_user_enabled(s,owner.id) or not meta(s,tid,'onboarding',rid).get('must_change'):
            item.payload={**state,'status':'cancelled','updated_at':now().timestamp()};s.commit();return True
        try:
            phone=login_number(s,resident)
            pg=property_name(s,owner,int(meta(s,tid,'resident_meta',rid).get('property_id',0)))
            if not phone or not configured():raise SmsDeliveryError('invitation_template_unconfigured')
        except (SmsDeliveryError,HTTPException):
            item.payload={**state,'status':'not_configured' if not configured() else 'failed','updated_at':now().timestamp()};s.commit();return True
        password=issue_temporary_access(s,owner,resident)
        state.update(status='sending',updated_at=now().timestamp(),attempts=state.get('attempts',0)+1)
        item.payload=state
        s.commit()
        try: outcome=send(phone,pg,password)
        except SmsDeliveryError as e: outcome='unknown' if e.category=='delivery_unknown' else 'failed'
        except Exception: outcome='unknown'
        finally: password=None
        item=s.scalar(select(Document).where(Document.tenant_id==tid,Document.kind=='resident_invitation',
            Document.key==str(rid)).with_for_update().execution_options(populate_existing=True))
        if item and item.payload.get('status')=='sending' and item.payload.get('attempts')==state['attempts']:
            item.payload={**state,'status':outcome,'updated_at':now().timestamp()}
            s.commit()
        return True

def worker():
    while True:
        try:
            did=process_one()
            time.sleep(.2 if did else 5)
        except Exception:
            log.warning('Resident invitation worker deferred')
            time.sleep(5)

_started=False
def start_worker():
    global _started
    if not _started and os.getenv('RESIDENT_INVITE_SMS_ENABLED')=='1':
        _started=True
        threading.Thread(target=worker,daemon=True,name='ResidentInvitationSMS').start()

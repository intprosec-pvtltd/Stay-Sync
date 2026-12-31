"""Password login by assigned mobile; SMS recovery only for independently verified numbers."""
from password_policy import require_strong

import hashlib, hmac, logging, os, re, secrets, time
from sms_transport import SmsDeliveryError, submit_sms
from typing import Literal
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, String, Float, Integer, select, update, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column, Session
from main import Base, User, Tenant, current, db, passwords, _platform_user_enabled, issue_login
from v3_api import meta, put, commit, safe_email, audit, security_check

router = APIRouter(prefix='/api/v3/phone', tags=['Verified mobile authentication'])

class VerifiedPhone(Base):
    __tablename__ = 'staysync_verified_phones'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    phone: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    verified_at: Mapped[float] = mapped_column(Float)

class PhoneChallenge(Base):
    __tablename__ = 'staysync_phone_challenges'
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    digest: Mapped[str] = mapped_column(String(64))
    nonce: Mapped[str] = mapped_column(String(32))
    issued: Mapped[float] = mapped_column(Float)
    expires: Mapped[float] = mapped_column(Float)
    attempts: Mapped[int] = mapped_column(Integer)
    consumed: Mapped[int] = mapped_column(Integer)

class PhoneResetGrant(Base):
    __tablename__ = 'staysync_phone_reset_grants'
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    issued: Mapped[float] = mapped_column(Float)
    expires: Mapped[float] = mapped_column(Float)
    consumed: Mapped[int] = mapped_column(Integer)

class PhoneLimit(Base):
    __tablename__ = 'staysync_phone_rate_limits'
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    count: Mapped[int] = mapped_column(Integer)
    until: Mapped[float] = mapped_column(Float)

def normalize_phone(raw):
    value = re.sub(r'[\s()-]', '', str(raw).strip())
    if re.fullmatch(r'[6-9]\d{9}', value): value = '+91' + value
    elif re.fullmatch(r'91[6-9]\d{9}', value): value = '+' + value
    if not re.fullmatch(r'\+[1-9]\d{7,14}', value):
        raise HTTPException(422, 'Enter a valid mobile number with country code.')
    if value.startswith('+91') and not re.fullmatch(r'\+91[6-9]\d{9}', value):
        raise HTTPException(422, 'Enter a valid Indian mobile number.')
    return value

def secret():
    key = os.getenv('PHONE_OTP_SECRET', '')
    if len(key) < 32: raise HTTPException(503, 'Mobile verification is not configured. Contact support.')
    return key.encode()

def digest(value): return hmac.new(secret(), value.encode(), hashlib.sha256).hexdigest()

def sms_config():
    from sms_transport import configuration
    try:return configuration()
    except SmsDeliveryError:raise HTTPException(503,'SMS verification is not configured. Contact support.') from None

def send_sms(phone, code, *, body=None):
    from api_usage import record_attributed, _attribution
    from sms_transport import template
    started=time.monotonic()
    try:
        key,sender,peid=sms_config()
        purpose=_attribution.get()[0]
        ctid,message=template(purpose,code,body)
        submit_sms(key,sender,peid,ctid,phone,code,body=message)
    except SmsDeliveryError as exc:
        record_attributed('2factor','failed',latency_ms=(time.monotonic()-started)*1000)
        logging.getLogger(__name__).warning('SMS provider rejected request category=%s http_status=%s',exc.category,exc.http_status)
        raise HTTPException(503,'SMS could not be sent. Try again later.') from None
    record_attributed('2factor','accepted',latency_ms=(time.monotonic()-started)*1000)



def limit(s, key, maximum, window):
    key = digest('rate:'+key); now = time.time()
    # Conditional database updates are safe across workers; insert races fail closed.
    row = s.get(PhoneLimit, key)
    if row is None:
        s.add(PhoneLimit(key=key, count=1, until=now+window))
        try: s.commit()
        except IntegrityError:
            s.rollback(); raise HTTPException(429, 'Please try again shortly.')
        return
    changed = s.execute(update(PhoneLimit).where(PhoneLimit.key==key, PhoneLimit.until<=now).values(count=1, until=now+window)).rowcount
    if not changed:
        changed = s.execute(update(PhoneLimit).where(PhoneLimit.key==key, PhoneLimit.until>now, PhoneLimit.count<maximum).values(count=PhoneLimit.count+1)).rowcount
    s.commit()
    if not changed: raise HTTPException(429, 'Too many requests. Try again later.')

def monthly_reset_limit(s, phone):
    from datetime import datetime, timedelta, timezone

    ist = timezone(timedelta(hours=5, minutes=30))
    current = datetime.fromtimestamp(time.time(), tz=ist)

    if current.month == 12:
        next_month = current.replace(
            year=current.year + 1, month=1, day=1,
            hour=0, minute=0, second=0, microsecond=0
        )
    else:
        next_month = current.replace(
            month=current.month + 1, day=1,
            hour=0, minute=0, second=0, microsecond=0
        )

    period = current.strftime('%Y-%m')
    window = max(1, next_month.timestamp() - time.time())

    try:
        limit(s, f'password-reset:monthly:{period}:{phone}', 2, window)
    except HTTPException as exc:
        if exc.status_code == 429:
            raise HTTPException(
                429,
                'You have reached your monthly password reset OTP limit '
                '(2 requests). Try again next month or contact support.'
            ) from None
        raise


def throttle(s, request, phone, kind, maximum, window):
    # Do not trust client-supplied forwarding headers. Configure trusted proxy at deployment.
    ip = request.client.host if request.client else 'unknown'
    limit(s, f'{kind}:ip:{ip}', maximum*10, window)
    limit(s, f'{kind}:phone:{phone}', maximum, window)

def binding(s, phone): return s.scalar(select(VerifiedPhone).where(VerifiedPhone.phone==phone))
def verified_binding(s, phone):
    record = binding(s, phone)
    return record if record and record.verified_at > 0 else None

def assign_login_phone(s, user, raw):
    """Administrator/owner-assigned identifier, NOT evidence of phone ownership."""
    phone = normalize_phone(raw)
    current = s.get(VerifiedPhone, user.id)
    if current:
        if current.phone != phone:
            raise HTTPException(409, 'Login number is already assigned. Contact platform support to change it.')
        return phone
    if binding(s, phone):
        raise HTTPException(409, 'Mobile number is already assigned to another account.')
    s.add(VerifiedPhone(user_id=user.id, phone=phone, verified_at=0.0))
    prefs = meta(s,user.tenant_id,'profile',user.id); prefs['phone'] = phone
    put(s,user.tenant_id,'profile',user.id,prefs)
    try: s.flush()
    except IntegrityError:
        s.rollback(); raise HTTPException(409, 'Mobile number is already assigned to another account.')
    return phone

def repair_resident_login_phone(s,user,raw):
    """Owner-confirmed correction of an unverified resident identifier only."""
    if user.role != 'resident':
        raise HTTPException(403,'Only resident login numbers can be repaired.')
    phone=normalize_phone(raw)
    record=s.get(VerifiedPhone,user.id)
    if record and record.verified_at>0 and record.phone!=phone:
        raise HTTPException(409,'Verified login number cannot be changed by the PG owner.')
    existing=binding(s,phone)
    if existing and existing.user_id!=user.id:
        raise HTTPException(409,'Mobile number is already assigned to another account.')
    if record is None:
        return assign_login_phone(s,user,phone)
    record.phone=phone
    put(s,user.tenant_id,'profile',user.id,{**meta(s,user.tenant_id,'profile',user.id),'phone':phone})
    try:s.flush()
    except IntegrityError:
        s.rollback();raise HTTPException(409,'Mobile number is already assigned to another account.')
    return phone

def login_number(s,user):
    row = s.get(VerifiedPhone,user.id)
    return row.phone if row else ''

def strict_phone_login():
    return os.getenv('ALLOW_LEGACY_EMAIL_LOGIN','true').lower() != 'true'

def active(s, user): return user is not None and _platform_user_enabled(s,user.id)
def challenge_key(phone,purpose,subject=''): return digest(f'challenge:{purpose}:{phone}:{subject}')

def issue(s, request, phone, purpose, subject='', deliver=True, *, sender=None, usage_user_id=None):
    from api_usage import attribution
    secret(); sms_config()
    if os.getenv('STAYSYNC_ENV') == 'development':
        logging.getLogger('uvicorn.error.staysync.phone_auth').info(
            'OTP QA diagnostic purpose=%s matches_test_phone=%s eligible=%s phone_length=%s',
            purpose,
            phone == os.getenv('QA_EXPECTED_PHONE', ''),
            bool(deliver),
            len(phone)
        )
    throttle(s,request,phone,'send',5,3600)
    limit(s,'send:global',int(os.getenv('PHONE_SMS_DAILY_LIMIT','500')),86400)
    key=challenge_key(phone,purpose,subject); now=time.time()
    row=s.get(PhoneChallenge,key)

    if purpose == 'reset':
        if row is not None and row.issued > now - 30:
            raise HTTPException(
                429,
                'Wait 30 seconds before requesting another code.'
            )
        monthly_reset_limit(s, phone)

    code=f'{secrets.randbelow(1000000):06d}'; nonce=secrets.token_hex(16)
    values=dict(digest=digest(f'{key}:{nonce}:{code}'),nonce=nonce,issued=now,expires=now+300,attempts=0,consumed=0)
    if row is None:
        s.add(PhoneChallenge(key=key,**values))
        try: s.commit()
        except IntegrityError:
            s.rollback(); raise HTTPException(429,'Wait 30 seconds before requesting another code.')
    else:
        changed=s.execute(update(PhoneChallenge).where(PhoneChallenge.key==key,PhoneChallenge.issued<=now-30).values(**values)).rowcount
        s.commit()
        if not changed: raise HTTPException(429,'Wait 30 seconds before requesting another code.')
    if deliver:
        try:
            user_id = usage_user_id or (int(subject) if purpose in ('enroll', 'reset') and subject else None)
            with attribution(purpose, user_id):
                (sender or send_sms)(phone, code)
        except HTTPException:
            s.execute(update(PhoneChallenge).where(PhoneChallenge.key==key,PhoneChallenge.nonce==nonce).values(consumed=1));s.commit()
            logging.getLogger(__name__).warning('SMS verification delivery failed purpose=%s', purpose)
            # Enrollment already authenticated the existing account. Report a
            # provider rejection here without leaking public account eligibility.
            # Registration/reset retain their uniform anti-enumeration response.
            if sender is not None or purpose == 'enroll':
                raise
        else:
            logging.getLogger('uvicorn.error.staysync.phone_auth').info('SMS verification request accepted purpose=%s', purpose)
    else:
        # Ineligible account: same response and cooldown, never an actionable challenge.
        logging.getLogger('uvicorn.error.staysync.phone_auth').info('SMS verification skipped purpose=%s reason=ineligible', purpose)
        s.execute(update(PhoneChallenge).where(PhoneChallenge.key==key,PhoneChallenge.nonce==nonce).values(consumed=1));s.commit()
    return {'ok':True,'message':'If eligible, a verification code will be sent.','resend_after':30,'expires_in':300}

def consume(s, phone, purpose, code, subject=''):
    key=challenge_key(phone,purpose,subject); row=s.get(PhoneChallenge,key); now=time.time()
    bad=HTTPException(400,'The verification code is invalid or expired.')
    if not row or row.consumed or row.expires<=now or row.attempts>=5: raise bad
    valid=hmac.compare_digest(row.digest,digest(f'{key}:{row.nonce}:{code}'))
    where=(PhoneChallenge.key==key,PhoneChallenge.nonce==row.nonce,PhoneChallenge.consumed==0,PhoneChallenge.expires>now,PhoneChallenge.attempts<5)
    if not valid:
        s.execute(update(PhoneChallenge).where(*where).values(attempts=PhoneChallenge.attempts+1));s.commit();raise bad
    changed=s.execute(update(PhoneChallenge).where(*where).values(consumed=1)).rowcount
    if not changed: raise bad
    # Success consumption and account mutation commit together.

def bind(s,user,phone):
    s.add(VerifiedPhone(user_id=user.id,phone=phone,verified_at=time.time()))
    prefs=meta(s,user.tenant_id,'profile',user.id);prefs['phone']=phone
    put(s,user.tenant_id,'profile',user.id,prefs)

class PhoneIn(BaseModel):
    phone:str=Field(min_length=7,max_length=32)
class PhoneLogin(PhoneIn):
    password:str=Field(min_length=1,max_length=128)
    expected_role:Literal['owner','resident','staff']|None=None
class CodeIn(PhoneIn):
    code:str=Field(pattern=r'^\d{6}$')
class ResetIn(PhoneIn):
    reset_token:str=Field(min_length=40,max_length=128)
    new_password:str=Field(min_length=8,max_length=128)
class RegisterIn(CodeIn):
    name:str=Field(min_length=2,max_length=120)
    email:str=Field(max_length=160)
    password:str=Field(min_length=8,max_length=128)
    property_name:str|None=Field(default=None,min_length=2,max_length=120)
    role:str=Field(default='owner',pattern='^owner$')
    legal_version:str|None=Field(default=None,max_length=32)

@router.post('/login')
def phone_login(data:PhoneLogin,request:Request,s:Session=Depends(db)):
    phone=normalize_phone(data.phone);throttle(s,request,phone,'login',10,300)
    b=binding(s,phone)
    # Serialize login with number changes on PostgreSQL. A request waiting on a
    # changed binding must not authenticate the old number.
    u=s.get(User,b.user_id,populate_existing=True,with_for_update=True) if b else None
    assigned=s.get(VerifiedPhone,u.id,populate_existing=True,with_for_update=True) if u else None
    if not active(s,u) or not assigned or assigned.phone!=phone:
        raise HTTPException(401,'Invalid mobile number or password.')
    return issue_login(u,data.password,s,expected_role=data.expected_role)

class ChangeMobileRequest(PhoneIn):
    current_password:str=Field(min_length=1,max_length=128)

class ChangeMobileConfirm(ChangeMobileRequest):
    code:str=Field(pattern=r'^\d{6}$')


def change_actor(s,u,authorization,password,*,lock=False):
    """Re-authenticate after rate-limit commits; serialize account mutations."""
    import jwt
    from main import SECRET
    actor=s.get(User,u.id,populate_existing=True,with_for_update=lock)
    if not active(s,actor) or actor.role not in ('owner','manager','resident','staff'):
        raise HTTPException(403,'Account is not eligible for a mobile change.')
    try:
        claims=jwt.decode(authorization[7:],SECRET,algorithms=['HS256'])
    except jwt.PyJWTError:
        raise HTTPException(401,'Sign in again.') from None
    if claims.get('tenant')!=actor.tenant_id or str(claims.get('sub'))!=str(actor.id):
        raise HTTPException(401,'Sign in again.')
    security_check(actor,claims,authorization,s)
    if meta(s,actor.tenant_id,'onboarding',actor.id).get('must_change'):
        raise HTTPException(403,'Change your temporary password first.')
    if not passwords.verify(password,actor.password_hash):
        raise HTTPException(400,'Current password is incorrect.')
    record=s.get(VerifiedPhone,actor.id,populate_existing=True,with_for_update=lock)
    # Bind a code to this account, original phone binding, credential epoch and
    # sign-in session. Renewed JWTs retain the session id. A competing number
    # change or password reset invalidates all previously issued codes.
    epoch=meta(s,actor.tenant_id,'security',actor.id).get('changed_at',0)
    subject=digest(f"mobile-change:{actor.id}:{record.phone if record else ''}:{record.verified_at if record else 0}:{epoch}:{claims.get('jti','')}")
    return actor,record,subject


def check_change_destination(s,actor,record,phone):
    if record and record.phone==phone and record.verified_at>0:
        raise HTTPException(409,'This is already your verified login number.')
    other=binding(s,phone)
    if other and other.user_id!=actor.id:
        raise HTTPException(409,'Mobile number is already assigned to another account.')


@router.post('/change/request')
def change_mobile_request(data:ChangeMobileRequest, request:Request,
                          authorization:str=Header(...), u:User=Depends(current), s:Session=Depends(db)):
    phone=normalize_phone(data.phone)
    limit(s,f'mobile-change:request:user:{u.id}',5,3600)
    limit(s,f'mobile-change:request:ip:{request.client.host if request.client else "unknown"}',30,3600)
    actor,record,subject=change_actor(s,u,authorization,data.current_password)
    check_change_destination(s,actor,record,phone)
    # Explicit sender makes provider failure observable for this authenticated
    # flow without modifying the registration/reset enumeration protections.
    return issue(s,request,phone,'change',subject,sender=send_sms,usage_user_id=actor.id)


@router.post('/change/confirm')
def change_mobile_confirm(data:ChangeMobileConfirm, request:Request,
                          authorization:str=Header(...), u:User=Depends(current), s:Session=Depends(db)):
    phone=normalize_phone(data.phone)
    limit(s,f'mobile-change:confirm:user:{u.id}',10,300)
    throttle(s,request,phone,'mobile-change:confirm',10,300)
    actor,record,subject=change_actor(s,u,authorization,data.current_password,lock=True)
    check_change_destination(s,actor,record,phone)
    consume(s,phone,'change',data.code,subject)
    changed_at=time.time()
    original_phone=record.phone if record else ''
    try:
        if record is None:
            s.add(VerifiedPhone(user_id=actor.id,phone=phone,verified_at=changed_at))
        else:
            # A conditional update also protects the isolated SQLite QA store.
            changed=s.execute(update(VerifiedPhone).where(
                VerifiedPhone.user_id==actor.id,VerifiedPhone.phone==record.phone,
                VerifiedPhone.verified_at==record.verified_at
            ).values(phone=phone,verified_at=changed_at)).rowcount
            if not changed:
                s.rollback()
                raise HTTPException(409,'Mobile number changed. Sign in again.')
        prefs=meta(s,actor.tenant_id,'profile',actor.id)
        put(s,actor.tenant_id,'profile',actor.id,{**prefs,'phone':phone})
        s.execute(delete(PhoneResetGrant).where(PhoneResetGrant.user_id==actor.id))
        reset_keys={challenge_key(phone,'reset',str(actor.id))}
        if record is not None:
            reset_keys.add(challenge_key(original_phone,'reset',str(actor.id)))
        s.execute(delete(PhoneChallenge).where(PhoneChallenge.key.in_(reset_keys)))
        from push_notifications import PushDevice
        s.execute(update(PushDevice).where(PushDevice.user_id==actor.id).values(active=0))
        put(s,actor.tenant_id,'security',actor.id,{
            **meta(s,actor.tenant_id,'security',actor.id),'changed_at':changed_at})
        audit(s,actor,'login_mobile_change',{'verified':True})
        s.commit()
    except IntegrityError:
        s.rollback()
        raise HTTPException(409,'Mobile number is already assigned. Request a new code.') from None
    return {'ok':True,'login_phone':phone,'reauthenticate':True}


# Retire the legacy email+password enrollment flow, including for old clients.
@router.post('/enroll/request')
@router.post('/enroll/confirm')
def retired_enrollment():
    raise HTTPException(410,'Mobile login activation is no longer required. Contact support if your login number is not assigned.')

@router.post('/register/request')
def register_request(data:PhoneIn,request:Request,s:Session=Depends(db)):
    phone=normalize_phone(data.phone)
    return issue(s,request,phone,'register',deliver=binding(s,phone) is None)

@router.post('/register',status_code=201)
def register_phone(data:RegisterIn,request:Request,s:Session=Depends(db)):
    phone=normalize_phone(data.phone);throttle(s,request,phone,'verify',15,300)
    email=safe_email(data.email)
    if binding(s,phone) or s.scalar(select(User).where(User.email==email)):raise HTTPException(409,'Account already exists. Sign in with your mobile number.')
    if len(data.name.strip())<2:raise HTTPException(422,'Enter your name.')
    if os.getenv('STAYSYNC_ENV') == 'production' and data.legal_version != '2026-11-26-v1':
        raise HTTPException(422, 'Review and accept the current privacy policy and terms before registering.')
    require_strong(data.password)
    consume(s,phone,'register',data.code)
    t=Tenant(name=(data.property_name or '').strip() or 'Set up your PG',primary_color='#3B1E3F');s.add(t);s.flush()
    u=User(tenant_id=t.id,name=data.name.strip(),email=email,password_hash=passwords.hash(require_strong(data.password)),role='owner',room='');s.add(u)
    try:s.flush()
    except IntegrityError:s.rollback();raise HTTPException(409,'Account already exists.')
    bind(s,u,phone)
    if not (data.property_name or '').strip():
        put(s,u.tenant_id,'property_setup_required',u.id,{'required':True})
    if data.legal_version == '2026-11-26-v1':
        put(s,u.tenant_id,'legal_acceptance',u.id,{'version':data.legal_version,'accepted_at':time.time()})
    commit(s);return {'id':u.id,'message':'Owner account created. Sign in to continue.'}

@router.post('/forgot-password')
def forgot_phone(data:PhoneIn,request:Request,s:Session=Depends(db)):
    phone=normalize_phone(data.phone);b=verified_binding(s,phone);u=s.get(User,b.user_id) if b else None
    # Invited users must use their temporary access, not bypass onboarding.
    eligible=active(s,u) and not meta(s,u.tenant_id,'onboarding',u.id).get('must_change')
    result=issue(s,request,phone,'reset',str(u.id) if eligible else '',deliver=bool(eligible))
    # Same response for all accounts; no SMS is sent to absent/unverified/ineligible users.
    result['message']='If your number is eligible, a verification code will be sent. If no code arrives, check your registered mobile number or contact support.'
    return result

def locked_verified_user(s,phone):
    # Recovery and mobile changes serialize on the same account row. Recheck
    # the phone after acquiring it, not against a stale ORM binding.
    b=verified_binding(s,phone)
    u=s.get(User,b.user_id,populate_existing=True,with_for_update=True) if b else None
    assigned=s.get(VerifiedPhone,u.id,populate_existing=True,with_for_update=True) if u else None
    return u if assigned and assigned.phone==phone and assigned.verified_at>0 else None


@router.post('/reset/verify')
def verify_reset(data:CodeIn,request:Request,s:Session=Depends(db)):
    phone=normalize_phone(data.phone);throttle(s,request,phone,'verify',15,300)
    u=locked_verified_user(s,phone)
    if not active(s,u) or meta(s,u.tenant_id,'onboarding',u.id).get('must_change'):raise HTTPException(400,'The verification code is invalid or expired.')
    consume(s,phone,'reset',data.code,str(u.id))
    now=time.time();token=secrets.token_urlsafe(32)
    s.execute(delete(PhoneResetGrant).where(PhoneResetGrant.user_id==u.id))
    s.add(PhoneResetGrant(key=digest('grant:'+token),user_id=u.id,issued=now,expires=now+300,consumed=0));commit(s)
    return {'reset_token':token,'expires_in':300}

@router.post('/reset-password')
def reset_phone(data:ResetIn,request:Request,s:Session=Depends(db)):
    phone=normalize_phone(data.phone);throttle(s,request,phone,'reset',10,300)
    u=locked_verified_user(s,phone)
    bad=HTTPException(400,'Password reset authorization is invalid or expired.')
    if not active(s,u) or meta(s,u.tenant_id,'onboarding',u.id).get('must_change'):raise bad
    # The account lock is already held; claim the grant atomically.
    key=digest('grant:'+data.reset_token);grant=s.get(PhoneResetGrant,key);now=time.time()
    if not grant or grant.user_id!=u.id or grant.consumed or grant.expires<=now or meta(s,u.tenant_id,'security',u.id).get('changed_at',0)>grant.issued:raise bad
    require_strong(data.new_password)
    changed=s.execute(update(PhoneResetGrant).where(PhoneResetGrant.key==key,PhoneResetGrant.consumed==0,PhoneResetGrant.expires>now).values(consumed=1)).rowcount
    if not changed:raise bad
    u.password_hash=passwords.hash(require_strong(data.new_password));put(s,u.tenant_id,'security',u.id,{'changed_at':time.time()});commit(s)
    return {'ok':True}

"""FCM push outbox for committed PG-scoped V3 alerts.

No keys in source. Enable with PUSH_ENABLED=1, FIREBASE_SERVICE_ACCOUNT_JSON,
install firebase-admin. The outbox persists retries while the API is running.
"""
import json
import logging
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, String, Integer, UniqueConstraint, select, update
from sqlalchemy.orm import Mapped, mapped_column, Session

from main import Base, db, current, User, SessionLocal
from v3_api import Alert, meta
from platform_api import PlatformUserAccess, _requires_admin, AdminUser

logger = logging.getLogger('staysync.push')
router = APIRouter(prefix='/api/v3', tags=['Push notifications'])

class PushDevice(Base):
    __tablename__ = 'staysync_push_devices'
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey('tenants.id'), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    token: Mapped[str] = mapped_column(String(4096), unique=True)
    platform: Mapped[str] = mapped_column(String(20), default='android')
    active: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[str] = mapped_column(String(50), default=lambda: datetime.now(timezone.utc).isoformat())

class PushJob(Base):
    __tablename__ = 'staysync_push_jobs'
    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey('comein_v3_alerts.id'), unique=True)
    status: Mapped[str] = mapped_column(String(20), default='pending')
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    retry_after: Mapped[int] = mapped_column(Integer, default=0)
    delivered: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)

class PushDelivery(Base):
    __tablename__ = 'staysync_push_deliveries'
    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey('comein_v3_alerts.id'), index=True)
    device_id: Mapped[int] = mapped_column(ForeignKey('staysync_push_devices.id'), index=True)
    status: Mapped[str] = mapped_column(String(20), default='pending')
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (UniqueConstraint('alert_id','device_id'),)

class PushReceipt(Base):
    __tablename__ = 'staysync_push_receipts'
    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    usage_id: Mapped[int] = mapped_column(ForeignKey('platform_api_usage.id'), unique=True)


class ReceiptInput(BaseModel):
    key: str = Field(pattern=r'^[a-f0-9]{32}$')


@router.post('/push-receipts')
def acknowledge_push(data: ReceiptInput, u: User = Depends(current), s: Session = Depends(db)):
    from api_usage import UsageEvent

    usage_id = s.scalar(select(PushReceipt.usage_id).where(PushReceipt.key == data.key))
    row = s.get(UsageEvent, usage_id) if usage_id else None
    if not row or row.user_id != u.id or row.tenant_id != u.tenant_id:
        raise HTTPException(404, 'Push receipt not found')
    row.outcome = 'delivered'
    s.commit()
    return {'ok': True}


class TokenIn(BaseModel):
    token: str = Field(min_length=30, max_length=4096)
    platform: str = Field(default='android', pattern='^(android|ios)$')

@router.post('/push-tokens')
def register_token(data: TokenIn, u: User = Depends(current), s: Session = Depends(db)):
    # Token is unique: move it away from any previous signed-in account.
    row = s.scalar(select(PushDevice).where(PushDevice.token == data.token))
    if row is None:
        row = PushDevice(tenant_id=u.tenant_id, user_id=u.id, token=data.token, platform=data.platform)
        s.add(row)
    else:
        row.tenant_id, row.user_id, row.platform = u.tenant_id, u.id, data.platform
        row.active = 1
        row.updated_at = datetime.now(timezone.utc).isoformat()
    s.commit()
    return {'registered': True}

@router.delete('/push-tokens')
def unregister_token(data: TokenIn, u: User = Depends(current), s: Session = Depends(db)):
    row = s.scalar(select(PushDevice).where(PushDevice.token == data.token,
                                             PushDevice.user_id == u.id,
                                             PushDevice.tenant_id == u.tenant_id))
    if row:
        row.active = 0
        s.commit()
    return {'removed': True}

def eligible(s, alert, user):
    if user.tenant_id != alert.tenant_id: return False
    access = s.get(PlatformUserAccess, user.id)
    if access is not None and not access.is_active: return False
    if alert.user_id is not None and alert.user_id != user.id: return False
    if alert.audience == 'owners' and user.role not in ('owner','manager'): return False
    if alert.audience not in ('all','owners', user.role): return False
    md = meta(s, alert.tenant_id, 'alert_meta', alert.id)
    if md.get('created_by') == user.id and alert.user_id != user.id: return False
    if 'recipient_ids' in md and user.id not in md['recipient_ids']: return False
    if md.get('owner_meal_reminder'):
        from owner_meal_reminders import still_needed
        if not still_needed(s,user,md):return False
    if md.get('meal_reminder'):
        # A delayed retry must not disturb a resident who has since voted.
        from v3_api import Document
        from meal_polls import closed
        poll=s.get(Document,md.get('entity_id'))
        if (poll is None or poll.tenant_id!=alert.tenant_id or poll.kind!='meal_poll'
                or closed(poll.payload) or str(user.id) in poll.payload.get('votes',{})):
            return False
    pid = md.get('property_id')
    if pid is not None and user.role in ('resident','staff'):
        kind = 'resident_meta' if user.role == 'resident' else 'staff_meta'
        if int(meta(s, user.tenant_id, kind, user.id).get('property_id', 0 if getattr(alert,'destination',None)=='mealPolls' else -1)) != int(pid):
            return False
    return True

def _fcm():
    import firebase_admin
    from firebase_admin import credentials, messaging
    try:
        firebase_admin.get_app()
    except ValueError:
        raw=os.getenv('FIREBASE_SERVICE_ACCOUNT_JSON','')
        if raw:
            firebase_admin.initialize_app(credentials.Certificate(json.loads(raw)))
        else:
            firebase_admin.initialize_app(credentials.ApplicationDefault())
    return messaging

def _process_job(session, job, messaging):
    from api_usage import record
    alert = session.get(Alert, job.alert_id)
    if alert is None:
        job.status = 'done'; return
    md = meta(session, alert.tenant_id, 'alert_meta', alert.id)
    if md.get('festival_event'):
        from festival_greetings import process_push
        return process_push(session, job, alert, messaging, md['festival_event'])
    recipients = session.scalars(select(User).where(User.tenant_id == alert.tenant_id)).all()
    users = {u.id: u for u in recipients if eligible(session, alert, u)}
    devices = session.scalars(select(PushDevice).where(PushDevice.tenant_id == alert.tenant_id, PushDevice.active == 1)).all()
    any_failed=False
    for device in devices:
        if device.user_id not in users: continue
        delivery = session.scalar(select(PushDelivery).where(PushDelivery.alert_id == alert.id,
                                                              PushDelivery.device_id == device.id))
        if delivery is None:
            delivery=PushDelivery(alert_id=alert.id,device_id=device.id)
            session.add(delivery);session.flush()
        if delivery.status == 'sent': continue
        md=meta(session,alert.tenant_id,'alert_meta',alert.id)
        receipt_key = uuid.uuid4().hex
        started=time.monotonic()
        try:
            messaging.send(messaging.Message(
                token=device.token,
                notification=messaging.Notification(title=alert.title[:100], body=alert.body[:150]),
                data={'alert_id':str(alert.id), 'destination':str(alert.destination),'property_id':str(md['property_id']) if md.get('property_id') is not None else '', 'receipt_key': receipt_key, 'entity_id':str(md.get('entity_id') or '')},
                android=messaging.AndroidConfig(priority='high',
                    notification=messaging.AndroidNotification(channel_id='staysync_alerts_v2',sound='default',event_timestamp=datetime.fromisoformat(alert.created_at)))))
            delivery.status='sent';job.delivered += 1
        except Exception as e:
            delivery.status='failed';job.failed += 1;any_failed=True
            logger.warning('Push delivery failed: alert=%s device=%s type=%s',alert.id,device.id,type(e).__name__)
        finally:
            event = record('fcm', 'notification', 'accepted' if delivery.status == 'sent' else 'failed',
                           user_id=device.user_id, property_id=md.get('property_id'),
                           retry=delivery.attempts > 0, session=session, latency_ms=(time.monotonic()-started)*1000)
            if delivery.status == 'sent':
                session.flush()
                session.add(PushReceipt(key=receipt_key, usage_id=event.id))
            delivery.attempts += 1
    job.attempts += 1
    if any_failed and job.attempts < 5:
        job.status='retry'
        job.retry_after=int(time.time())+min(900, 20*(2**job.attempts))
    else: job.status='done'

def _worker():
    while True:
        try:
            messaging=_fcm()
            with SessionLocal() as s:
                ready = (PushJob.status.in_(['pending', 'retry']), PushJob.retry_after <= int(time.time()))
                ids = s.scalars(select(PushJob.id).where(*ready).order_by(PushJob.id).limit(25)).all()
                s.commit()
                for job_id in ids:
                    # Updating the eligible row acquires the write lock before sending.
                    claimed = s.execute(update(PushJob).where(PushJob.id == job_id, *ready)
                                        .values(status=PushJob.status)).rowcount
                    if claimed:
                        _process_job(s, s.get(PushJob, job_id), messaging)
                    s.commit()
        except Exception as e:
            logger.warning('Push worker deferred: %s',type(e).__name__)
        time.sleep(5)

_worker_started = False

def start_push_worker():
    global _worker_started
    if _worker_started: return
    if os.environ.get('PUSH_ENABLED') != '1' or not (os.environ.get('FIREBASE_SERVICE_ACCOUNT_JSON') or os.environ.get('GOOGLE_APPLICATION_CREDENTIALS')):
        logger.info('Push delivery disabled until Firebase credentials are configured')
        return
    _worker_started=True
    threading.Thread(target=_worker,name='StaySyncPushWorker',daemon=True).start()


class PushPermission(Base):
    __tablename__ = 'staysync_push_permissions'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), primary_key=True)
    status: Mapped[str] = mapped_column(String(20))
    updated_at: Mapped[str] = mapped_column(String(50))

class PermissionInput(BaseModel):
    status: str = Field(pattern='^(granted|denied|unknown|unconfigured)$')

@router.post('/push-permission')
def report_permission(data: PermissionInput, u: User = Depends(current), s: Session = Depends(db)):
    row = s.get(PushPermission,u.id)
    if row is None:
        row = PushPermission(user_id=u.id)
        s.add(row)
    row.status, row.updated_at = data.status, datetime.now(timezone.utc).isoformat()
    s.commit()
    return {'ok':True}

permission_router = APIRouter(prefix="/api/platform", tags=["Notification permissions"])

@permission_router.get('/notification-permissions')
def permission_report(admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    rows = s.execute(select(User, PushPermission).outerjoin(PushPermission, User.id == PushPermission.user_id).where(User.role.in_(['owner','resident'])).order_by(User.id.desc()).limit(500)).all()
    return [dict(user_id=u.id, role=u.role, name=u.name, tenant_id=u.tenant_id, status=p.status if p else 'unknown', updated_at=p.updated_at if p else None) for u,p in rows]

"""Platform-managed, consent-aware festival notifications (IST).

One durable inbox greeting and at most one FCM attempt per account/event.
A provider timeout is ambiguous and is deliberately not retried.
"""
import logging
import os
import secrets
import threading
import time
import uuid
from collections import defaultdict, Counter
from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import Integer, String, JSON, select, update
from sqlalchemy.orm import Mapped, mapped_column, Session

from main import Base, User, SessionLocal, db, _platform_user_enabled
from platform_api import AdminUser, _requires_admin, _audit
from v3_api import Document, alert, doc, put
from festival_calendar import CALENDAR, CALENDAR_YEAR

IST = timezone(timedelta(hours=5, minutes=30), "IST")
ROLES = ("owner", "manager", "resident", "staff")
log = logging.getLogger("staysync.festivals")
router = APIRouter(prefix="/api/platform/festival-greetings", tags=["Festival greetings"])

class FestivalSettings(Base):
    __tablename__ = "staysync_festival_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    enabled: Mapped[int] = mapped_column(Integer, default=0)

class FestivalEvent(Base):
    __tablename__ = "staysync_festival_events"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    day: Mapped[str] = mapped_column(String(10), index=True)
    local_time: Mapped[str] = mapped_column(String(5))
    title: Mapped[str] = mapped_column(String(100))
    messages: Mapped[list] = mapped_column(JSON)
    enabled: Mapped[int] = mapped_column(Integer, default=0)
    confirmed: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[str] = mapped_column(String(50), default="")
    completed_at: Mapped[str] = mapped_column(String(50), default="")
    last_user_id: Mapped[int] = mapped_column(Integer, default=0)

class SettingsInput(BaseModel):
    enabled: bool

class EventInput(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,70}-20[0-9]{2}$")
    day: date
    local_time: str = Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    title: str = Field(min_length=1, max_length=100)
    messages: list[str] = Field(min_length=5, max_length=5)
    enabled: bool = False
    confirmed: bool = False

    @model_validator(mode="after")
    def validate_event(self):
        self.title = self.title.strip()
        self.messages = [m.strip() for m in self.messages]
        if (not self.title or not self.key.endswith("-" + str(self.day.year))
                or any(not m or len(m)>150 for m in self.messages)
                or len({m.casefold() for m in self.messages}) != 5):
            raise ValueError("Use five distinct messages of 1–150 characters and a key ending with the event year.")
        if self.enabled and not self.confirmed:
            raise ValueError("Confirm the festival date before enabling it.")
        return self

def config_ready():
    return (os.getenv("FESTIVAL_GREETINGS_ENABLED") == "1"
            and os.getenv("PUSH_ENABLED") == "1"
            and bool(os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON") or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")))

def _insert_ignore(s, table, values):
    if s.bind.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    s.execute(insert(table).values(values).on_conflict_do_nothing())

def seed(s):
    _insert_ignore(s, FestivalSettings.__table__, {"id": 1, "enabled": 0})
    # Once seeded, never restore edited dates or settings.
    rows = [
        {"key": f"{slug}-{CALENDAR_YEAR}", "day": day, "local_time": "00:00" if slug=="new-year" else "08:00",
         "title": title, "messages": messages, "enabled": int(confirmed), "confirmed": int(confirmed),
         "started_at": "", "completed_at": "", "last_user_id": 0}
        for slug,day,title,confirmed,messages in CALENDAR
    ]
    _insert_ignore(s, FestivalEvent.__table__, rows)
    s.commit()

def lock_settings(s):
    # Acquire a single write lock before scheduling/admin edits on both SQLite and PostgreSQL.
    s.execute(update(FestivalSettings).where(FestivalSettings.id==1).values(enabled=FestivalSettings.enabled))
    return s.get(FestivalSettings, 1, populate_existing=True)

def utc(moment=None):
    return (moment or datetime.now(timezone.utc)).astimezone(timezone.utc)

def delivery_window(event):
    start = datetime.fromisoformat(event.day + "T" + event.local_time).replace(tzinfo=IST)
    end = min(start + timedelta(hours=6), datetime.combine(start.date()+timedelta(days=1), datetime.min.time(), IST))
    return start, end

def window(event, moment):
    start, end = delivery_window(event)
    return start <= moment.astimezone(IST) < end

def marker_key(user_id, event_key):
    return f"{user_id}:{event_key}"

def run_once(moment=None, batch=200):
    moment = utc(moment)
    if not config_ready():
        return 0
    total = 0
    with SessionLocal() as s:
        settings = lock_settings(s)
        if not settings or not settings.enabled:
            return 0
        events = s.scalars(select(FestivalEvent).where(
            FestivalEvent.day==moment.astimezone(IST).date().isoformat(),
            FestivalEvent.enabled==1, FestivalEvent.confirmed==1, FestivalEvent.completed_at==""
        ).order_by(FestivalEvent.key)).all()
        for event in events:
            if not window(event, moment):
                continue
            if not event.started_at:
                event.started_at = moment.isoformat()
            users = s.scalars(select(User).where(User.id>event.last_user_id, User.role.in_(ROLES))
                              .order_by(User.id).limit(batch).with_for_update()).all()
            for user in users:
                event.last_user_id = user.id
                if not _platform_user_enabled(s, user.id):
                    continue
                key = marker_key(user.id, event.key)
                if doc(s, user.tenant_id, "festival_delivery", key):
                    continue
                choice = secrets.randbelow(5)
                a = alert(s, user, event.title, event.messages[choice], "announcements", user_id=user.id)
                put(s, user.tenant_id, "alert_meta", a.id, {"festival_event": event.key})
                put(s, user.tenant_id, "festival_delivery", key,
                    {"event": event.key, "alert_id": a.id, "choice": choice, "state": "queued"})
                total += 1
            if len(users) < batch:
                event.completed_at = moment.isoformat()
        s.commit()
    return total

def process_push(s, job, a, messaging, event_key, moment=None):
    """Called after the normal outbox claims the job. Persist claim before FCM."""
    from push_notifications import PushDevice, PushDelivery, PushPermission, PushReceipt
    from api_usage import record
    if job.status not in ("pending", "retry"):
        return
    event = s.get(FestivalEvent, event_key)
    settings = s.get(FestivalSettings, 1)
    user = s.get(User, a.user_id) if a.user_id else None
    marker = doc(s, a.tenant_id, "festival_delivery", marker_key(a.user_id, event_key))
    if not marker or marker.payload.get("alert_id") != a.id or marker.payload.get("state") != "queued":
        job.status = "done"
        return
    def state(value):
        marker.payload = {**marker.payload, "state": value}
    permission = s.get(PushPermission, a.user_id) if user else None
    # Pause and disabled events stop queued sends; expired events never send late.
    valid = (config_ready() and settings and settings.enabled and event and event.enabled and event.confirmed
             and window(event, utc(moment)) and user and user.tenant_id==a.tenant_id
             and user.role in ROLES and _platform_user_enabled(s, user.id)
             and (not permission or permission.status not in ("denied", "unconfigured")))
    device = s.scalar(select(PushDevice).where(
        PushDevice.tenant_id==a.tenant_id, PushDevice.user_id==a.user_id, PushDevice.active==1
    ).order_by(PushDevice.updated_at.desc(), PushDevice.id.desc()).limit(1)) if valid else None
    if not device:
        state("skipped")
        job.status = "done"
        return
    delivery = PushDelivery(alert_id=a.id, device_id=device.id, status="sending", attempts=1)
    s.add(delivery)
    job.status = "done"
    job.attempts += 1
    state("sending")
    # Capture scalars before commit; no automatic retry after this point.
    expires = min(utc(moment) + timedelta(minutes=30), delivery_window(event)[1].astimezone(timezone.utc))
    aid, uid, did, token, title, body = a.id, user.id, device.id, device.token, a.title, a.body
    tid, marker_id, job_id = a.tenant_id, marker.id, job.id
    s.flush()
    delivery_id = delivery.id
    s.commit()
    receipt_key = uuid.uuid4().hex
    started = time.monotonic()
    result = "accepted"
    try:
        # Limit provider retention to the event window (and at most 30 min).
        ttl = max(0, int((expires - utc(moment)).total_seconds()))
        if not ttl:
            raise TimeoutError("Festival window ended before provider attempt")
        messaging.send(messaging.Message(
            token=token, notification=messaging.Notification(title=title, body=body),
            data={"alert_id": str(aid), "destination": "announcements", "receipt_key": receipt_key,
                  "festival": event_key, "property_id": "", "entity_id": ""},
            android=messaging.AndroidConfig(priority="high", ttl=ttl,
                notification=messaging.AndroidNotification(channel_id="staysync_alerts_v2",
                    sound="default", tag=f"festival-{event_key}", event_timestamp=utc(moment))),
            apns=messaging.APNSConfig(headers={"apns-expiration": str(int(expires.timestamp()))},
                payload=messaging.APNSPayload(aps=messaging.Aps(sound="default")))))
    except Exception as exc:
        result = "unknown"
        log.warning("Festival FCM attempt uncertain: alert=%s device=%s type=%s", aid, did, type(exc).__name__)
    # A concurrent erasure must not recreate deleted account data.
    delivery, job, marker = s.get(PushDelivery, delivery_id), s.get(type(job), job_id), s.get(Document, marker_id)
    if delivery and job and marker and marker.tenant_id==tid:
        delivery.status = "sent" if result=="accepted" else "unknown"
        job.delivered = int(result=="accepted")
        job.failed = int(result!="accepted")
        state(result)
        usage = record("fcm","notification","accepted" if result=="accepted" else "failed",
                       user_id=uid,session=s,latency_ms=(time.monotonic()-started)*1000)
        if result=="accepted":
            s.flush()
            s.add(PushReceipt(key=receipt_key, usage_id=usage.id))
    s.commit()

def festival_alert_ids(s, user):
    return [int(d.payload["alert_id"]) for d in s.scalars(select(Document).where(
        Document.tenant_id==user.tenant_id, Document.kind=="festival_delivery",
        Document.key.like(f"{user.id}:%")
    )) if d.payload.get("alert_id")]

@router.get("")
def overview(admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    settings = s.get(FestivalSettings, 1)
    counts = defaultdict(Counter)
    for d in s.scalars(select(Document).where(Document.kind=="festival_delivery")):
        counts[d.payload.get("event")][d.payload.get("state","queued")] += 1
    return {"enabled": bool(settings and settings.enabled), "configured": config_ready(), "timezone": "Asia/Kolkata",
            "events": [{"key": e.key, "day": e.day, "local_time": e.local_time, "title": e.title,
                "messages": e.messages, "enabled": bool(e.enabled), "confirmed": bool(e.confirmed),
                "started_at": e.started_at, "completed_at": e.completed_at, "counts": dict(counts[e.key])}
                for e in s.scalars(select(FestivalEvent).order_by(FestivalEvent.day,FestivalEvent.local_time,FestivalEvent.key))]}

@router.put("/settings")
def save_settings(data: SettingsInput, admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    settings = lock_settings(s)
    if not settings:
        raise HTTPException(503, "Festival calendar initialization pending.")
    if data.enabled and not config_ready():
        raise HTTPException(409, "Enable festival sending and Firebase in the backend environment first.")
    settings.enabled = int(data.enabled)
    _audit(s, admin, "festival_greetings_enabled" if data.enabled else "festival_greetings_paused", "festival-settings")
    s.commit()
    return {"enabled": data.enabled}

@router.put("/events")
def save_event(data: EventInput, admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    if not lock_settings(s):
        raise HTTPException(503, "Festival calendar initialization pending.")
    event = s.get(FestivalEvent, data.key)
    values = dict(day=data.day.isoformat(), local_time=data.local_time, title=data.title, messages=data.messages,
                  enabled=int(data.enabled), confirmed=int(data.confirmed))
    if event and event.started_at:
        if any(getattr(event, name)!=value for name,value in values.items() if name!="enabled"):
            raise HTTPException(409, "An event that has started cannot change its date, confirmation, title or messages.")
    if event is None:
        event = FestivalEvent(key=data.key, **values)
        s.add(event)
    else:
        for name,value in values.items():
            setattr(event,name,value)
    _audit(s,admin,"festival_event_saved",data.key)
    s.commit()
    return {"key": data.key}

_started = False
def start_worker():
    global _started
    with SessionLocal() as s:
        seed(s)
    if _started or os.getenv("STAYSYNC_QA_ONLY")=="1" or not config_ready():
        return
    _started = True
    def work():
        while True:
            try:
                run_once()
            except Exception:
                log.warning("Festival scheduling deferred", exc_info=True)
            time.sleep(10)
    threading.Thread(target=work, name="StaySyncFestivalGreetings", daemon=True).start()

"""Persist provider attempts and snapshot the customer attribution at submission."""
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone

from sqlalchemy import BigInteger, String, Float, ForeignKey, select
from sqlalchemy.orm import Mapped, mapped_column

from main import Base, SessionLocal

logger = logging.getLogger(__name__)
PROVIDERS = {'twilio': 'sms', 'fcm': 'push', 'mailjet': 'email', 'resend': 'email',
             'smtp': 'email', 'google_maps': 'request', 'payment_gateway': 'transaction',
             'digilocker': 'verification', '2factor': 'sms', 'aws_ses': 'email', 'cashfree_secure_id': 'verification'}


class UsageEvent(Base):
    __tablename__ = 'platform_api_usage'
    id: Mapped[int] = mapped_column(primary_key=True)
    month: Mapped[str] = mapped_column(String(7), index=True)
    occurred_at: Mapped[str] = mapped_column(String(35))
    provider: Mapped[str] = mapped_column(String(40))
    operation: Mapped[str] = mapped_column(String(40))
    outcome: Mapped[str] = mapped_column(String(16))
    units: Mapped[int]
    retry: Mapped[bool]
    user_id: Mapped[int | None]
    tenant_id: Mapped[int | None]
    property_id: Mapped[int | None]
    customer_status: Mapped[str] = mapped_column(String(24))


class ProviderConfig(Base):
    __tablename__ = 'platform_api_provider_config'
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(40))
    unit: Mapped[str] = mapped_column(String(30))
    website: Mapped[str] = mapped_column(String(250), default='')
    environment: Mapped[str] = mapped_column(String(16), default='production')
    credential_ref: Mapped[str] = mapped_column(String(100), default='')
    quota: Mapped[int | None] = mapped_column(BigInteger)
    archived: Mapped[bool] = mapped_column(default=False)
    description: Mapped[str] = mapped_column(String(500), default='')

class UsageTiming(Base):
    __tablename__ = 'platform_api_usage_timing'
    usage_id: Mapped[int] = mapped_column(ForeignKey('platform_api_usage.id', ondelete='CASCADE'), primary_key=True)
    latency_ms: Mapped[float] = mapped_column(Float)


def provider_units(s):
    return {**PROVIDERS, **{r.key:r.unit for r in s.scalars(select(ProviderConfig))}}


class ProviderRate(Base):
    __tablename__ = 'platform_api_provider_rates'
    month: Mapped[str] = mapped_column(String(7), primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), primary_key=True)
    unit_micros: Mapped[int] = mapped_column(BigInteger)
    free_units: Mapped[int]
    budget_micros: Mapped[int | None] = mapped_column(BigInteger)


class ProviderInvoice(Base):
    __tablename__ = 'platform_api_provider_invoices'
    month: Mapped[str] = mapped_column(String(7), primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), primary_key=True)
    reference: Mapped[str] = mapped_column(String(120))
    billed_micros: Mapped[int] = mapped_column(BigInteger)


def record(provider, operation, outcome, *, user_id=None, property_id=None,
           units=1, retry=False, session=None, latency_ms=None):
    """Record a provider attempt, excluding payloads, phone numbers and device tokens."""
    if provider=='twilio':raise ValueError('Retired SMS transport')
    if outcome not in {'accepted', 'delivered', 'failed'} or units < 1:
        raise ValueError('Invalid provider usage')
    if session is not None:
        return _add(session, provider, operation, outcome, user_id, property_id, units, retry, latency_ms)
    try:
        with SessionLocal.begin() as own:
            _add(own, provider, operation, outcome, user_id, property_id, units, retry, latency_ms)
    except Exception:
        logger.exception('Could not persist usage for provider=%s', provider)


def _add(s, provider, operation, outcome, user_id, property_id, units, retry, latency_ms):
    if provider not in PROVIDERS and not s.get(ProviderConfig,provider):
        raise ValueError('Unknown provider')
    from main import User
    from trial_api import state
    from v3_api import doc, meta

    now = datetime.now(timezone.utc)
    user = s.get(User, user_id) if user_id is not None else None
    tenant_id = user.tenant_id if user else None
    status = 'unattributed'
    if user:
        status = state(s, tenant_id)['status']
        if property_id is None and user.role == 'resident':
            property_id = meta(s, tenant_id, 'resident_meta', user.id).get('property_id')
        pg = doc(s, tenant_id, 'property', property_id) if property_id else None
        property_id = int(property_id) if pg and not pg.payload.get('archived') else None
    event = UsageEvent(month=now.strftime('%Y-%m'), occurred_at=now.isoformat(),
                     provider=provider, operation=operation, outcome=outcome, units=units,
                     retry=retry, user_id=user.id if user else None, tenant_id=tenant_id,
                     property_id=property_id if user else None, customer_status=status)
    s.add(event)
    if latency_ms is not None:
        s.flush()
        s.add(UsageTiming(usage_id=event.id,latency_ms=max(0,float(latency_ms))))
    return event


_attribution = ContextVar('provider_attribution', default=('verification', None, None))


@contextmanager
def attribution(operation, user_id, *, property_id=None):
    token = _attribution.set((operation, user_id, property_id))
    try:
        yield
    finally:
        _attribution.reset(token)


def record_attributed(provider, outcome, *, latency_ms=None):
    operation, user_id, property_id = _attribution.get()
    record(provider, operation, outcome, user_id=user_id, property_id=property_id, latency_ms=latency_ms)

"""Platform-only subscription revenue, API usage and monthly reconciliation."""
import csv
import io
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Path, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from api_usage import provider_units, ProviderConfig, ProviderInvoice, ProviderRate, UsageEvent
import main
from main import db
from platform_api import AdminUser, SubscriptionInvoice, _audit, _requires_admin

router = APIRouter(prefix='/api/platform/api-costs', tags=['API costs and revenue'])
Month = Annotated[str, Path(pattern=r'^[0-9]{4}-(0[1-9]|1[0-2])$')]
MICROS_PER_PAISE = 10000


class RateInput(BaseModel):
    unit_micros: int = Field(ge=0, le=10**10)
    free_units: int = Field(ge=0, le=10**9)
    budget_micros: int | None = Field(default=None, gt=0, le=10**15)


class InvoiceInput(BaseModel):
    reference: str = Field(min_length=1, max_length=120)
    billed_micros: int = Field(ge=0, le=10**15)


def _provider_row(s, model, month, provider, values):
    if provider not in provider_units(s):
        raise HTTPException(404, 'Provider not found')
    # Both supported engines provide an atomic upsert on the monthly composite key.
    if s.get_bind().dialect.name == 'postgresql':
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    statement = insert(model).values(month=month, provider=provider, **values)
    s.execute(statement.on_conflict_do_update(index_elements=['month', 'provider'], set_=values))


@router.put('/{month}/rates/{provider}')
def set_rate(month: Month, provider: str, data: RateInput,
             admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    _provider_row(s, ProviderRate, month, provider, data.model_dump())
    _audit(s, admin, 'api_provider_rate_saved', f'{month}:{provider}')
    s.commit()
    return {'ok': True}


@router.put('/{month}/invoices/{provider}')
def reconcile(month: Month, provider: str, data: InvoiceInput,
              admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    if not data.reference.strip():
        raise HTTPException(422, 'Enter an invoice reference')
    _provider_row(s, ProviderInvoice, month, provider,
                  {'reference': data.reference.strip(), 'billed_micros': data.billed_micros})
    _audit(s, admin, 'api_provider_invoice_reconciled', f'{month}:{provider}')
    s.commit()
    return {'ok': True}


def revenue(s, store, month):
    """Use pre-tax paid invoices. Legacy paid rows win overlapping tenant/month bills."""
    totals = {}
    legacy = s.scalars(select(SubscriptionInvoice).where(
        SubscriptionInvoice.period == month, SubscriptionInvoice.status == 'paid'))
    for invoice in legacy:
        totals[invoice.tenant_id] = int(invoice.subtotal * 100) * MICROS_PER_PAISE

    # Reads the exact ledger instance mounted for subscription billing.
    with store.connect() as ledger:
        rows = ledger.execute("""SELECT owner_id, amount_cents, gst_cents FROM ss_invoices
                                 WHERE period=? AND status='paid'""", (month,)).fetchall()
    for row in rows:
        if row['owner_id'].isdecimal():
            totals.setdefault(int(row['owner_id']),
                              (row['amount_cents'] - row['gst_cents']) * MICROS_PER_PAISE)
    return totals


def calculate(s, month, subscription_store):

    rates = {r.provider: r for r in s.scalars(select(ProviderRate).where(ProviderRate.month == month))}
    invoices = {i.provider: i for i in s.scalars(select(ProviderInvoice).where(ProviderInvoice.month == month))}
    providers = {}
    # Only manually registered providers and providers with real records for this month.
    # Keep historic usage and billing even when no registry entry exists.
    registered = set(s.scalars(select(ProviderConfig.key)))
    recorded = set(s.scalars(select(UsageEvent.provider).where(UsageEvent.month == month).distinct()))
    visible = registered | recorded | set(rates) | set(invoices)
    units = provider_units(s)
    for name in sorted(visible):
        unit = units.get(name, "request")
        r, i = rates.get(name), invoices.get(name)
        providers[name] = dict(provider=name, unit=unit, requests=0, accepted=0, delivered=0,
                               failed=0, retries=0, units=0, used_free_units=0,
                               free_units=r.free_units if r else None,
                               unit_micros=r.unit_micros if r else None,
                               budget_micros=r.budget_micros if r else None,
                               estimated_micros=0, billed_micros=i.billed_micros if i else None,
                               invoice_reference=i.reference if i else None)
    groups = {}
    operations = {}
    events = s.scalars(select(UsageEvent).where(UsageEvent.month == month)
                       .order_by(UsageEvent.occurred_at, UsageEvent.id)).yield_per(1000)
    for e in events:
        p = providers.get(e.provider)
        if p is None: continue
        p['requests'] += 1
        p[e.outcome] += 1
        p['retries'] += int(e.retry)
        rate = rates.get(e.provider)
        cost = 0
        if e.outcome != 'failed':
            p['units'] += e.units
            if rate:
                free = min(e.units, rate.free_units - p['used_free_units'])
                p['used_free_units'] += free
                cost = (e.units - free) * rate.unit_micros
            else:
                cost = None
        if cost is None:
            p['estimated_micros'] = None
        elif p['estimated_micros'] is not None:
            p['estimated_micros'] += cost
        op = operations.setdefault((e.provider,e.operation), dict(provider=e.provider, operation=e.operation, requests=0, failed=0, units=0, estimated_micros=0))
        op['requests'] += 1
        op['failed'] += int(e.outcome == 'failed')
        op['units'] += e.units if e.outcome != 'failed' else 0
        op['estimated_micros'] = None if None in (op['estimated_micros'],cost) else op['estimated_micros'] + cost
        key = (e.provider, e.user_id, e.tenant_id, e.property_id, e.customer_status)
        group = groups.setdefault(key, dict(provider=e.provider, user_id=e.user_id,
                                          tenant_id=e.tenant_id, property_id=e.property_id,
                                          customer_status=e.customer_status, requests=0, failed=0,
                                          estimated_micros=0))
        group['requests'] += 1
        group['failed'] += int(e.outcome == 'failed')
        if cost is None:
            group['estimated_micros'] = None
        elif group['estimated_micros'] is not None:
            group['estimated_micros'] += cost

    relevant = [p for p in providers.values() if p['requests'] or p['invoice_reference']]
    def total(field):
        values = [p[field] for p in relevant]
        return None if None in values else sum(values)
    for p in providers.values():
        estimate, billed = p['estimated_micros'], p['billed_micros']
        p['variance_micros'] = billed - estimate if billed is not None and estimate is not None else None
        p['budget_alert'] = p['budget_micros'] is not None and any(
            amount is not None and amount >= p['budget_micros'] for amount in (estimate, billed))

    revenue_by_tenant = revenue(s, subscription_store, month)
    earned = sum(revenue_by_tenant.values())
    estimated, billed = total('estimated_micros'), total('billed_micros')
    organizations = {tenant: dict(tenant_id=tenant, revenue_micros=amount, estimated_micros=0)
                     for tenant, amount in revenue_by_tenant.items()}
    for row in groups.values():
        tenant = row['tenant_id']
        org = organizations.setdefault(tenant, dict(tenant_id=tenant, revenue_micros=0, estimated_micros=0))
        cost = row['estimated_micros']
        org['estimated_micros'] = None if None in (org['estimated_micros'], cost) else org['estimated_micros'] + cost
    for org in organizations.values():
        cost = org['estimated_micros']
        org['estimated_margin_micros'] = org['revenue_micros'] - cost if cost is not None else None
    breakdowns = {}
    for dimension in ('user_id', 'customer_status', 'property'):
        entries = {}
        for row in groups.values():
            tenant = row['tenant_id']
            key = (tenant, row['property_id']) if dimension == 'property' else row[dimension]
            label = dict(tenant_id=tenant, property_id=row['property_id']) if dimension == 'property' else {dimension: key}
            entry = entries.setdefault(key, dict(**label, requests=0, failed=0, estimated_micros=0))
            entry['requests'] += row['requests']
            entry['failed'] += row['failed']
            cost = row['estimated_micros']
            entry['estimated_micros'] = None if None in (entry['estimated_micros'], cost) else entry['estimated_micros'] + cost
        breakdowns[dimension] = list(entries.values())
    return dict(month=month, currency='INR', providers=list(providers.values()),
                usage=list(groups.values()), organizations=list(organizations.values()),
                breakdowns=breakdowns, operations=list(operations.values()),
                revenue_micros=earned, estimated_micros=estimated, billed_micros=billed,
                estimated_margin_micros=earned-estimated if estimated is not None else None,
                actual_margin_micros=earned-billed if billed is not None else None)


@router.get('/months')
def history(admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    months = {datetime.now(timezone.utc).strftime('%Y-%m')}
    for column in (UsageEvent.month, ProviderRate.month, ProviderInvoice.month, SubscriptionInvoice.period):
        months.update(s.scalars(select(column).distinct()))
    with main.subscription_store.connect() as ledger:
        months.update(row[0] for row in ledger.execute('SELECT DISTINCT period FROM ss_invoices'))
    return sorted(months, reverse=True)


@router.get('/{month}')
def report(month: Month, admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    return calculate(s, month, main.subscription_store)


@router.get('/{month}/export')
def export(month: Month, admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    report = calculate(s, month, main.subscription_store)
    target = io.StringIO()
    writer = csv.writer(target)
    summary = {key: value for key, value in report.items() if not isinstance(value, (list, dict))}
    sections = {'summary': [summary], **{key: report[key] for key in ('providers', 'organizations', 'usage', 'operations')},
                **report['breakdowns']}
    for section, rows in sections.items():
        writer.writerow([section])
        if rows:
            fields = list(rows[0])
            writer.writerow(fields)
            for row in rows:
                writer.writerow([f"'{v}" if isinstance(v, str) and v.lstrip().startswith(
                    ('=', '+', '-', '@')) else v for v in (row[k] for k in fields)])
        writer.writerow([])
    return StreamingResponse(iter([target.getvalue()]), media_type='text/csv',
                             headers={'Content-Disposition': f'attachment; filename="api-costs-{month}.csv"'})


@router.post('/{month}/copy-rates/{source_month}')
def copy_rates(month: Month, source_month: Month, admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    if month==source_month:raise HTTPException(422,'Choose a different source month')
    source=s.scalars(select(ProviderRate).where(ProviderRate.month==source_month)).all()
    existing={r.provider for r in s.scalars(select(ProviderRate).where(ProviderRate.month==month))}
    copied=0
    for r in source:
        if r.provider not in existing:
            from sqlalchemy.dialects.postgresql import insert as pg_insert
            from sqlalchemy.dialects.sqlite import insert as sqlite_insert
            insert=pg_insert if s.get_bind().dialect.name=='postgresql' else sqlite_insert
            stmt=insert(ProviderRate).values(month=month,provider=r.provider,unit_micros=r.unit_micros,free_units=r.free_units,budget_micros=r.budget_micros)
            copied+=s.execute(stmt.on_conflict_do_nothing(index_elements=['month','provider'])).rowcount
    _audit(s,admin,'api_provider_rates_copied',f'{source_month}:{month}');s.commit()
    return {'copied':copied}

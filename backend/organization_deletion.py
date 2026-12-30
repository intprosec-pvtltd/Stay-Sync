"""Remove one organization and its operational data, not other tenants.

The separate immutable subscription ledger and platform audit/cost records
are not a part of this purge. Files are removed only after SQL commits.
"""
import logging
from pathlib import Path

from sqlalchemy import MetaData, delete, or_, select, update
from sqlalchemy.exc import SQLAlchemyError

from main import Tenant, User
from platform_api import _audit

log = logging.getLogger(__name__)

# Legacy tables with logical references but no SQL foreign key.
_LINKS = {
    'short_stay_room_sharing': [('room_id', 'pg_rooms', 'id')],
    'short_stay_reserved_nights': [('room_id', 'pg_rooms', 'id'), ('booking_id', 'short_stay_bookings', 'id')],
    'short_stay_booking_sharing': [('booking_id', 'short_stay_bookings', 'id')],
    'short_stay_meal_upgrades': [('booking_id', 'short_stay_bookings', 'id')],
    'short_stay_events': [('booking_id', 'short_stay_bookings', 'id')],
    'short_stay_service_messages': [('booking_id', 'short_stay_bookings', 'id')],
    'platform_help_messages': [('ticket_id', 'platform_help_tickets', 'id')],
    'platform_help_details': [('ticket_id', 'platform_help_tickets', 'id')],
    'platform_help_files': [('ticket_id', 'platform_help_tickets', 'id')],
    'platform_help_internal_notes': [('ticket_id', 'platform_help_tickets', 'id')],
    'platform_help_ratings': [('ticket_id', 'platform_help_tickets', 'id')],
    'platform_support_consent_requests': [('ticket_id', 'platform_support_tickets', 'id')],
}
# Retain anonymous aggregate metering and its provider receipts.
_COST_TABLES = {'platform_api_usage', 'platform_api_usage_timing', 'staysync_push_receipts'}


def organization_plan(session, tenant_id):
    metadata = MetaData()
    metadata.reflect(bind=session.connection())
    tables = metadata.tables
    conditions = {}
    links = {}
    for name, table in tables.items():
        if name in _COST_TABLES:
            continue
        if name == 'tenants':
            conditions[name] = table.c.id == tenant_id
        elif 'tenant_id' in table.c:
            conditions[name] = table.c.tenant_id == tenant_id
        edges = list(_LINKS.get(name, []))
        edges.extend((element.parent.name, element.column.table.name, element.column.name)
                     for constraint in table.foreign_key_constraints
                     for element in constraint.elements)
        links[name] = [edge for edge in edges if edge[1] in tables
                       and edge[0] in table.c and edge[2] in tables[edge[1]].c]
    # Tenant-scoped tables always use their own tenant_id, never another
    # tenant's indirect references. Scope unmarked child tables through known
    # parent references (push deliveries, help files, access bindings, etc.).
    pending = set(links) - set(conditions)
    while pending:
        found = []
        for name in sorted(pending):
            clauses = [tables[name].c[col].in_(select(tables[parent].c[key]).where(conditions[parent]))
                       for col, parent, key in links[name] if parent in conditions]
            if clauses:
                conditions[name] = or_(*clauses)
                found.append(name)
        if not found:
            break
        pending.difference_update(found)
    # Every matching child is removed before its parent rows. No DDL, foreign
    # key disabling, or cross-organization DELETE is used.
    ordered = []
    remaining = set(conditions)
    while remaining:
        leaves = sorted(name for name in remaining if not any(
            child != name and any(parent == name for _, parent, _ in links.get(child, []))
            for child in remaining))
        if not leaves:
            raise RuntimeError('Unexpected cyclic organization references; deletion not applied')
        ordered.extend(leaves)
        remaining.difference_update(leaves)
    return tables, conditions, ordered


def _safe_unlink(folder, key):
    # Both generated file keys and tenant-id directories must resolve inside
    # the configured private storage, never follow a symlink outside it.
    if not key or Path(key).name != key or key in ('.', '..'):
        raise ValueError('Invalid storage key')
    root = Path(folder).resolve()
    target = root / key
    if target.resolve().parent != root:
        raise ValueError('Unexpected storage path')
    target.unlink(missing_ok=True)


def erase_organization(session, target, actor):
    from api_usage import UsageEvent
    from v2_api import CHAT_STORAGE, ChatAttachment
    from v3_api import STORAGE, PrivateFile

    tid, uid = target.tenant_id, target.id
    session.get(Tenant, tid, with_for_update=True)
    # A single SQL transaction holds the tenant/user locks and removes all
    # operational references. Collect paths before their rows disappear.
    private = list(session.scalars(select(PrivateFile.key).where(PrivateFile.tenant_id == tid)))
    chat = list(session.scalars(select(ChatAttachment.storage_key).where(ChatAttachment.tenant_id == tid)))
    tables, conditions, order = organization_plan(session, tid)
    counts = {}
    try:
        session.execute(update(UsageEvent).where(UsageEvent.tenant_id == tid).values(
            tenant_id=None, user_id=None, property_id=None))
        for name in order:
            result = session.execute(delete(tables[name]).where(conditions[name]))
            if result.rowcount:
                counts[name] = result.rowcount
        _audit(session, actor, 'permanent_organization_deletion', f'tenant:{tid}/owner:{uid}')
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        raise
    errors = 0
    for folder, keys in ((STORAGE, private), (CHAT_STORAGE / str(tid), chat)):
        # Ensure tenant chat directory itself has not been redirected.
        if folder == CHAT_STORAGE / str(tid) and folder.resolve().parent != CHAT_STORAGE.resolve():
            errors += len(keys)
            continue
        for key in keys:
            try:
                _safe_unlink(folder, key)
            except (OSError, ValueError):
                errors += 1
                log.exception('Organization file cleanup failed for tenant %s', tid)
    return {'deleted': True, 'organization_deleted': True, 'user_id': uid,
            'tenant_id': tid, 'records_deleted': counts,
            'file_cleanup_pending': errors, 'subscription_ledger_retained': True}

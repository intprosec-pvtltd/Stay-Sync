"""Account removal with history retention and explicit last-owner organization deletion."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import MetaData, Table, select, func, delete, update, or_
from sqlalchemy.orm import Session
from main import db, current, Tenant, User
from platform_api import _requires_admin, PlatformUserAccess, AdminUser, _audit
from v3_api import Alert, Document, audit as owner_audit, now, put

router = APIRouter(tags=['Account erasure'])

# Only empty, pure access/assignment data is safe to delete with an account.
_SAFE_ROWS = {'platform_user_access', 'platform_resident_assignments',
              'platform_billing_exclusions', 'staysync_push_devices', 'staysync_verified_phones', 'staysync_phone_reset_grants', 'staysync_copilot_threads'}
# These documents store account-local preferences/metadata, not content history.
_SAFE_DOCUMENT_KINDS = {'profile', 'onboarding', 'resident_meta', 'security', 'staff_meta', 'app_feedback', 'legal_acceptance', 'home_tour', 'resident_invitation'}

class EraseConfirm(BaseModel):
    confirm_email: str = ""
    confirm_phone: str | None = None
    confirm_resident_name: str | None = None
    confirm_organization: bool = False


def review(session: Session, target: User):
    """Discover all physical SQL foreign keys rather than assuming a fixed schema."""
    blockers, technical = {}, []
    from festival_greetings import festival_alert_ids
    festival_ids = festival_alert_ids(session, target)
    metadata = MetaData()
    metadata.reflect(bind=session.connection())
    if 'users' not in metadata.tables:
        raise HTTPException(503, 'Database structure unavailable')
    for table in metadata.tables.values():
        if table.name == 'users':
            continue
        for fk in table.foreign_key_constraints:
            for element in fk.elements:
                if element.column.table.name != 'users':
                    continue
                column = element.parent
                condition = column == target.id
                if table.name == Alert.__tablename__ and column.name == 'user_id':
                    condition = condition & (~table.c.destination.in_(['supportAccess','support'])) & (~table.c.id.in_(festival_ids))
                count = session.scalar(select(func.count()).select_from(table).where(condition)) or 0
                if count:
                    if table.name in _SAFE_ROWS:
                        technical.append((table, column))
                    else:
                        blockers[table.name] = blockers.get(table.name, 0) + count
    # Deposit records are financial history even without a physical SQL FK.
    from resident_deposits import has_deposit
    if target.role=='resident' and has_deposit(session,target):
        blockers['resident_deposit_history']=1
    # Document JSON records have no formal foreign key: audit their known user keys.
    # Restrict key matching to user-owned kinds; generic document IDs (rooms, alerts)
    # can numerically collide with a user's ID.
    docs = session.scalars(select(Document).where(Document.tenant_id == target.tenant_id,
                                                    Document.kind.in_(_SAFE_DOCUMENT_KINDS),
                                                    Document.key == str(target.id))).all()
    # An owner cannot be removed if that would leave an organization without an owner.
    if target.role == 'owner':
        remaining = session.scalars(select(User).where(User.tenant_id == target.tenant_id,
                                       User.role == 'owner', User.id != target.id)).all()
        if not any((session.get(PlatformUserAccess, other.id) is None or
                    session.get(PlatformUserAccess, other.id).is_active) for other in remaining):
            blockers['last_active_pg_owner'] = 1
    return blockers, technical, docs


def preview_user(session, user):
    blockers, _, _ = review(session, user)
    return {'id': user.id, 'role': user.role,
            'eligible': not bool(blockers), 'blockers': blockers,
            'requires_deactivation': user.role not in ('resident', 'owner'),
            'message': ('Deletion blocked because this account has linked records.'
                        if blockers else 'Eligible for permanent deletion.')}


def erase(session, user, confirm_email, actor=None):
    if confirm_email.strip().lower() != user.email.lower():
        raise HTTPException(422, 'Enter the exact account email to confirm deletion')
    if user.role not in ('resident', 'owner'):
        access = session.get(PlatformUserAccess, user.id)
        if access is None or access.is_active:
            raise HTTPException(409, 'Deactivate this account before permanent deletion')
    if user.role == 'owner':
        session.get(Tenant, user.tenant_id, with_for_update=True)
    blockers, technical, safe_docs = review(session, user)
    if blockers:
        raise HTTPException(409, {'message': 'Cannot delete an account with linked records', 'blockers': blockers})
    # Device delivery receipts depend on device rows. Erase only this user's
    # delivery telemetry before their device registrations.
    from push_notifications import PushDevice, PushDelivery, PushJob, PushPermission
    session.execute(delete(PushPermission).where(PushPermission.user_id == user.id))
    devices = session.scalars(select(PushDevice).where(PushDevice.user_id == user.id)).all()
    for device in devices:
        session.execute(delete(PushDelivery).where(PushDelivery.device_id == device.id))
    from festival_greetings import festival_alert_ids
    festival_ids = festival_alert_ids(session, user)
    support_alerts = select(Alert.id).where(Alert.user_id == user.id, Alert.tenant_id == user.tenant_id,
        or_(Alert.destination.in_(['supportAccess','support']), Alert.id.in_(festival_ids)))
    session.execute(delete(Document).where(Document.tenant_id==user.tenant_id,
        Document.kind=='festival_delivery', Document.key.like(f'{user.id}:%')))
    session.execute(delete(Document).where(Document.tenant_id==user.tenant_id,
        Document.kind=='alert_meta', Document.key.in_([str(i) for i in festival_ids])))
    session.execute(delete(PushDelivery).where(PushDelivery.alert_id.in_(support_alerts)))
    session.execute(delete(PushJob).where(PushJob.alert_id.in_(support_alerts)))
    session.execute(delete(Alert).where(Alert.id.in_(support_alerts)))
    for table, column in technical:
        session.execute(delete(table).where(column == user.id))
    for document in safe_docs:
        session.delete(document)
    # A hidden notification is account-local data; do not inherit markers
    # or meal votes if a SQLite user ID is reused after an eligible erasure.
    session.execute(delete(Document).where(Document.tenant_id==user.tenant_id,
        Document.kind=='alert_hidden',Document.key.like(f'{user.id}:%')))
    for poll in session.scalars(select(Document).where(Document.tenant_id==user.tenant_id,
        Document.kind=='meal_poll').order_by(Document.id).with_for_update()):
        votes=dict(poll.payload.get('votes',{}))
        if str(user.id) in votes:
            votes.pop(str(user.id))
            poll.payload={**poll.payload,'votes':votes}
    from api_usage import UsageEvent
    from customer_support import SupportTicket, HelpTicket, HelpMessage, HelpDetails, SupportConsentRequest
    from account_assistance import Assistance
    session.execute(delete(Assistance).where(Assistance.user_id == user.id, Assistance.tenant_id == user.tenant_id))
    help_ids = select(HelpTicket.id).where(HelpTicket.user_id == user.id, HelpTicket.tenant_id == user.tenant_id)
    from help_extensions import HelpFile, HelpNote, HelpRating
    for model in (HelpFile,HelpNote,HelpRating):
        session.execute(delete(model).where(model.ticket_id.in_(help_ids)))
    session.execute(delete(HelpDetails).where(HelpDetails.ticket_id.in_(help_ids)))
    session.execute(delete(HelpMessage).where(HelpMessage.ticket_id.in_(help_ids)))
    session.execute(delete(HelpTicket).where(HelpTicket.user_id == user.id, HelpTicket.tenant_id == user.tenant_id))
    session.execute(delete(SupportConsentRequest).where(SupportConsentRequest.ticket_id.in_(select(SupportTicket.id).where(SupportTicket.user_id == user.id, SupportTicket.tenant_id == user.tenant_id))))
    session.execute(update(UsageEvent).where(UsageEvent.user_id == user.id).values(user_id=None))
    session.execute(update(SupportTicket).where(SupportTicket.user_id == user.id,
                    SupportTicket.tenant_id == user.tenant_id).values(
                    user_id=0, verified_at=0, status='closed', authorized_until=None,
                    issue='Account erased', resolution=''))
    from identity_api import DisplayPhoto
    session.execute(delete(DisplayPhoto).where(DisplayPhoto.tenant_id==user.tenant_id,DisplayPhoto.kind=='user',DisplayPhoto.subject_id==user.id))
    # Actor-only audit: no duplicate PII. The user ID is retained for accountability.
    if actor is not None:
        _audit(session, actor, 'permanent_account_deletion', f'user:{user.id}/tenant:{user.tenant_id}')
    put(session, user.tenant_id, 'deleted_account', user.id, {'deleted_at': now().timestamp()})
    session.delete(user)
    session.commit()
    return {'deleted': True, 'user_id': user.id}

def admin_review(session, target):
    result = preview_user(session, target)
    if target.role in ('owner','resident'):
        entire = target.role == 'owner' and 'last_active_pg_owner' in result['blockers']
        result.update(eligible=True, organization_deleted=entire,
                      requires_organization_confirmation=entire,
                      history_retained=bool(result['blockers']) and not entire,
                      message=('Delete the organization, all accounts and operational records. Separate subscription invoices remain in the billing ledger.'
                               if entire else 'Remove account access; linked history is retained.' if result['blockers'] else 'Permanently delete this account.'))
        from phone_auth import login_number
        result['confirmation_phone'] = login_number(session,target) if target.role=='resident' else ''
        result['confirmation_name'] = target.name if target.role=='resident' else ''
    return result

@router.get('/api/platform/users/{user_id}/deletion-review')
def admin_preview(user_id: int, admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    target = s.get(User, user_id)
    if not target: raise HTTPException(404, 'Account not found')
    return admin_review(s, target)

@router.delete('/api/platform/users/{user_id}')
def admin_delete(user_id: int, data: EraseConfirm, admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    target = s.get(User, user_id)
    if not target: raise HTTPException(404, 'Account not found')
    s.get(Tenant, target.tenant_id, with_for_update=True)
    target = s.scalar(select(User).where(User.id==user_id).with_for_update().execution_options(populate_existing=True))
    if not target: raise HTTPException(404, 'Account not found')
    confirmation=data.confirm_email
    if target.role=='resident' and (data.confirm_phone is not None or data.confirm_resident_name is not None):
        from phone_auth import login_number
        phone=login_number(s,target)
        if phone:
            if data.confirm_phone is None or data.confirm_phone.strip()!=phone:
                raise HTTPException(422,'Enter the exact resident mobile number')
        elif data.confirm_resident_name is None or data.confirm_resident_name.strip()!=target.name.strip():
            raise HTTPException(422,'Enter the exact resident name')
        confirmation=target.email
    if confirmation.strip().lower()!=target.email.lower():
        raise HTTPException(422,'Account confirmation does not match')
    result=admin_review(s,target)
    if result.get('requires_organization_confirmation'):
        if not data.confirm_organization:
            raise HTTPException(409,{'message':'Confirm deletion of the entire organization','blockers':result['blockers']})
        from organization_deletion import erase_organization
        return erase_organization(s,target,admin)
    if target.role in ('resident','owner') and result['blockers']:
        _audit(s,admin,'linked_account_removal',f'user:{target.id}/tenant:{target.tenant_id}')
        return remove_linked_resident(s,target,confirmation,allow_owner=True)
    return erase(s,target,confirmation,actor=admin)


def remove_linked_resident(session, user, confirm_email, allow_owner=False):
    """Remove active resident access while preserving referenced history."""
    from main import passwords
    from secrets import token_urlsafe

    if user.role != 'resident' and not (allow_owner and user.role=='owner'):
        raise HTTPException(404, 'Account not found')
    old_role=user.role

    if confirm_email.strip().lower() != user.email.lower():
        raise HTTPException(
            422, 'Enter the exact account email to confirm deletion'
        )

    access = session.get(PlatformUserAccess, user.id)

    if access is None:
        session.add(PlatformUserAccess(
            user_id=user.id, is_active=0
        ))
    else:
        access.is_active = 0

    # Release active allocation and authentication bindings.
    from platform_api import ResidentAssignment
    from phone_auth import VerifiedPhone, PhoneResetGrant
    from push_notifications import PushDevice, PushDelivery, PushPermission
    from v3_api import meta

    assignment = dict(meta(
        session, user.tenant_id, 'resident_meta', user.id
    ))

    assignment['bed'] = 0
    assignment['property_id'] = 0

    put(session, user.tenant_id, 'resident_meta', user.id, assignment)

    session.execute(delete(ResidentAssignment).where(
        ResidentAssignment.resident_id == user.id
    ))

    session.execute(delete(PhoneResetGrant).where(
        PhoneResetGrant.user_id == user.id
    ))

    session.execute(delete(VerifiedPhone).where(
        VerifiedPhone.user_id == user.id
    ))

    session.execute(delete(PushPermission).where(
        PushPermission.user_id == user.id
    ))

    devices = session.scalars(select(PushDevice).where(
        PushDevice.user_id == user.id
    )).all()

    for device in devices:
        session.execute(delete(PushDelivery).where(
            PushDelivery.device_id == device.id
        ))
        session.delete(device)

    # AI chat is account-local ephemeral data, not financial history.
    from copilot import CopilotThread
    session.execute(delete(CopilotThread).where(
        CopilotThread.user_id == user.id, CopilotThread.tenant_id == user.tenant_id))

    # Location snapshots are unnecessary after resident erasure. Keep complaint
    # history and property association, but remove the former room/bed identity.
    from main import Ticket
    ticket_ids=[str(v) for v in session.scalars(select(Ticket.id).where(
        Ticket.tenant_id==user.tenant_id,Ticket.resident_id==user.id))]
    if ticket_ids:
        for document in session.scalars(select(Document).where(Document.tenant_id==user.tenant_id,
            Document.kind=='ticket_meta',Document.key.in_(ticket_ids))):
            document.payload={k:v for k,v in document.payload.items() if k not in ('reported_room','reported_bed')}

    # Invalidate any pending invitation; never send credentials for removed accounts.
    from v3_api import doc
    invitation=doc(session,user.tenant_id,'resident_invitation',user.id)
    if invitation: invitation.payload={**invitation.payload,'status':'cancelled'}
    # Retain the user ID for existing financial and audit references.
    from uuid import uuid4

    # Release the original login email without changing historical IDs.
    user.email = f"removed-{user.id}-{uuid4().hex}@accounts.invalid"
    user.role = 'former_owner' if old_role=='owner' else 'former_resident'
    if old_role=='owner':
        from explore_bridge import LinkGrant
        session.execute(delete(LinkGrant).where(LinkGrant.owner_id==user.id))
    user.room = ''
    user.password_hash = passwords.hash(token_urlsafe(48))

    put(session, user.tenant_id, 'deleted_account', user.id, {
        'deleted_at': now().timestamp(),
        'retained_history': True
    })

    session.commit()

    return {
        'deleted': True,
        'user_id': user.id,
        'history_retained': True,
        'access_revoked': True
    }


@router.get('/api/v3/residents/{resident_id}/deletion-review')
def owner_preview(resident_id: int, u: User = Depends(current), s: Session = Depends(db)):
    if u.role != 'owner': raise HTTPException(403, 'PG owner access required')
    target = s.get(User, resident_id)
    if not target or target.tenant_id != u.tenant_id or target.role != 'resident':
        raise HTTPException(404, 'Resident not found')
    result = preview_user(s, target)
    result['eligible'] = True
    result['history_retained'] = bool(result['blockers'])
    from phone_auth import login_number
    result['confirmation_phone'] = login_number(s,target)
    result['confirmation_name'] = target.name
    result['message'] = (
        'Resident access will be revoked and linked history retained.'
        if result['blockers']
        else 'Eligible for permanent deletion.'
    )
    return result

@router.delete('/api/v3/residents/{resident_id}')
def owner_delete(resident_id: int, data: EraseConfirm, u: User = Depends(current), s: Session = Depends(db)):
    if u.role != 'owner': raise HTTPException(403, 'PG owner access required')
    target = s.scalar(select(User).where(User.id == resident_id, User.tenant_id == u.tenant_id,
                                         User.role == 'resident').with_for_update())
    if not target:
        raise HTTPException(404, 'Resident not found')
    confirmation=data.confirm_email
    if data.confirm_phone is not None:
        from phone_auth import login_number
        phone=login_number(s,target)
        if not phone or data.confirm_phone.strip()!=phone:
            raise HTTPException(400,'Resident mobile number does not match.')
        confirmation=target.email
    elif data.confirm_resident_name is not None:
        from phone_auth import login_number
        if login_number(s,target) or data.confirm_resident_name.strip()!=target.name.strip():
            raise HTTPException(400,'Resident name confirmation does not match or mobile confirmation is required.')
        confirmation=target.email
    owner_audit(s, u, 'permanent_resident_deletion', {'resident_id': target.id})
    blockers, _, _ = review(s, target)
    if blockers:
        return remove_linked_resident(s, target, confirmation)
    return erase(s, target, confirmation)

"""Ticket-bound customer authorization for narrowly scoped support diagnostics."""
import time
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, Query
from pydantic import BaseModel, Field
from sqlalchemy import Integer, Float, String, Text, func, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from main import Base, Invoice, Tenant, User, current, db, role
from phone_auth import VerifiedPhone, active, binding, consume, issue, normalize_phone, send_sms
from platform_api import AdminAudit, AdminUser, _audit, _requires_admin
from v3_api import alert, meta

router = APIRouter(prefix='/api/platform/support', tags=['Customer support'])
customer_router = APIRouter(prefix='/api/v3/support', tags=['Customer support consent'])
SESSION_SECONDS = 15 * 60
SCOPES = {'account': 'account status', 'billing': 'billing status'}


class SupportTicket(Base):
    __tablename__ = 'platform_support_tickets'
    id: Mapped[str] = mapped_column(String(12), primary_key=True)
    admin_id: Mapped[int] = mapped_column(index=True)
    user_id: Mapped[int] = mapped_column(index=True)
    tenant_id: Mapped[int]
    verified_at: Mapped[float] = mapped_column(Float)
    scope: Mapped[str] = mapped_column(String(16))
    issue: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default='open')
    created_at: Mapped[float] = mapped_column(Float, default=time.time)
    authorized_until: Mapped[float | None] = mapped_column(Float)
    authorized_at: Mapped[float | None] = mapped_column(Float)
    resolution: Mapped[str] = mapped_column(Text, default='')


class TicketInput(BaseModel):
    phone: str = Field(min_length=7, max_length=32)
    scope: Literal['account', 'billing']
    issue: str = Field(min_length=5, max_length=2000)


class CodeInput(BaseModel):
    code: str = Field(pattern=r'^[0-9]{6}$')


class ResolutionInput(BaseModel):
    resolution: str = Field(min_length=5, max_length=2000)


def ticket_out(ticket, *, for_customer=False):
    result = dict(id=ticket.id, scope=ticket.scope, status=ticket.status, created_at=ticket.created_at,
                  authorized_until=ticket.authorized_until,
                  access_active=ticket.status == 'open' and (ticket.authorized_until or 0) > time.time())
    if not for_customer:
        result.update(issue=ticket.issue, resolution=ticket.resolution, user_id=ticket.user_id,
                      tenant_id=ticket.tenant_id)
    result.update(issue=ticket.issue, resolution=ticket.resolution)
    return result


def locked_ticket(s, ticket_id, **owner):
    conditions = [SupportTicket.id == ticket_id]
    conditions.extend(getattr(SupportTicket, key) == value for key, value in owner.items())
    changed = s.execute(update(SupportTicket).where(*conditions)
                        .values(status=SupportTicket.status)).rowcount
    if not changed:
        raise HTTPException(404, 'Support ticket not found')
    return s.get(SupportTicket, ticket_id)


def current_customer(s, ticket):
    user = s.get(User, ticket.user_id)
    phone = s.get(VerifiedPhone, ticket.user_id)
    if (not active(s, user) or user.tenant_id != ticket.tenant_id or user.role not in ('owner', 'resident')
            or not phone or phone.verified_at <= 0 or phone.verified_at != ticket.verified_at):
        raise HTTPException(409, 'The verified customer account has changed')
    return user, phone


def require_open(ticket):
    if ticket.status != 'open':
        raise HTTPException(409, 'This support ticket is closed or revoked')


def notify(s, ticket, user, message):
    alert(s, user, 'Stay Sync Support', f'Ticket {ticket.id}: {message}', 'supportAccess', user_id=user.id)


@router.get('/tickets')
def tickets(admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    return [ticket_out(t) for t in s.scalars(select(SupportTicket)
            .where(SupportTicket.admin_id == admin.id).order_by(SupportTicket.created_at.desc()).limit(100))]


@router.post('/tickets', status_code=201)
def create_ticket(data: TicketInput, admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    if len(data.issue.strip()) < 5:
        raise HTTPException(422, 'Enter the customer issue')
    phone = binding(s, normalize_phone(data.phone))
    user = s.get(User, phone.user_id) if phone else None
    if not active(s, user) or user.role not in ('owner', 'resident') or phone.verified_at <= 0:
        raise HTTPException(404, 'No active owner or resident with this verified phone')
    item = SupportTicket(id=uuid.uuid4().hex[:12], admin_id=admin.id, user_id=user.id,
                         tenant_id=user.tenant_id, verified_at=phone.verified_at,
                         scope=data.scope, issue=data.issue.strip())
    s.add(item)
    _audit(s, admin, 'support_ticket_created', item.id)
    s.commit()
    return ticket_out(item)


@router.post('/tickets/{ticket_id}/send-code')
def send_code(ticket_id: str, request: Request,
              admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    item = locked_ticket(s, ticket_id, admin_id=admin.id)
    require_open(item)
    if item.authorized_at is not None:
        raise HTTPException(409, 'Create a new ticket to request additional access')
    user, verified = current_customer(s, item)
    _audit(s, admin, 'support_code_requested', item.id)
    s.commit()

    def send(phone, code):
        send_sms(phone, code, body=(
            f'Stay Sync Support {item.id}: code {code} grants 15 min access to '
            f'{SCOPES[item.scope]}. Share only with the agent you contacted. Expires in 5 min.'))

    issue(s, request, verified.phone, 'support', item.id, sender=send, usage_user_id=user.id)
    item = locked_ticket(s, ticket_id, admin_id=admin.id)
    if item.status == 'open':
        notify(s, item, user, f'Support requested access to your {SCOPES[item.scope]}.')
    s.commit()
    return {'ok': True, 'expires_in': 300}


@router.post('/tickets/{ticket_id}/authorize')
def authorize(ticket_id: str, data: CodeInput,
              admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    item = locked_ticket(s, ticket_id, admin_id=admin.id)
    require_open(item)
    if item.authorized_at is not None:
        raise HTTPException(409, 'This ticket has already been authorized')
    user, verified = current_customer(s, item)
    consume(s, verified.phone, 'support', data.code, item.id)
    item.authorized_at = time.time()
    item.authorized_until = item.authorized_at + SESSION_SECONDS
    notify(s, item, user, f'An agent now has 15 minutes of access to your {SCOPES[item.scope]}. '
                         'You can revoke access at any time.')
    _audit(s, admin, 'support_access_authorized', item.id)
    s.commit()
    return ticket_out(item)


@router.get('/tickets/{ticket_id}/diagnostics')
def diagnostics(ticket_id: str, response: Response, admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    from trial_api import state

    item = locked_ticket(s, ticket_id, admin_id=admin.id)
    if not ticket_out(item)['access_active']:
        raise HTTPException(403, 'Customer authorization is required')
    user, _ = current_customer(s, item)
    if item.scope == 'account':
        result = dict(role=user.role, verified_phone=True, account_active=True,
                      organization=s.get(Tenant, user.tenant_id).name,
                      password_change_required=bool(meta(s, user.tenant_id, 'onboarding', user.id).get('must_change')),
                      assigned_room=bool(user.room),
                      assigned_pg=bool(meta(s, user.tenant_id, 'resident_meta', user.id).get('property_id'))
                      if user.role == 'resident' else None)
    else:
        result = dict(subscription_status=state(s, user.tenant_id)['status'])
        if user.role == 'resident':
            result['outstanding_rent_invoices'] = s.scalar(select(func.count(Invoice.id)).where(
                Invoice.tenant_id == user.tenant_id, Invoice.resident_id == user.id, Invoice.paid < Invoice.amount))
    _audit(s, admin, 'support_' + item.scope + '_viewed', item.id)
    s.commit()
    response.headers['Cache-Control'] = 'no-store'
    return result


@router.get('/tickets/{ticket_id}/activity')
def activity(ticket_id: str, admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    item = s.get(SupportTicket, ticket_id)
    if not item or item.admin_id != admin.id:
        raise HTTPException(404, 'Support ticket not found')
    rows = s.scalars(select(AdminAudit).where(AdminAudit.target == item.id, AdminAudit.admin_id == admin.id)
                     .order_by(AdminAudit.id.desc()).limit(100))
    return [{'action': a.action, 'at': a.created_at.isoformat()} for a in rows]


@router.post('/tickets/{ticket_id}/revoke')
def admin_revoke(ticket_id: str, admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    item = locked_ticket(s, ticket_id, admin_id=admin.id)
    require_open(item)
    item.status = 'revoked'
    item.authorized_until = None
    user = s.get(User, item.user_id)
    if user and user.tenant_id == item.tenant_id:
        notify(s, item, user, 'Support ended access to your account for this ticket.')
    _audit(s, admin, 'support_access_revoked_by_admin', item.id)
    s.commit()
    return ticket_out(item)


@router.post('/tickets/{ticket_id}/close')
def close_ticket(ticket_id: str, data: ResolutionInput,
                 admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    if len(data.resolution.strip()) < 5:
        raise HTTPException(422, 'Enter resolution notes')
    item = locked_ticket(s, ticket_id, admin_id=admin.id)
    if item.status == 'closed':
        return ticket_out(item)
    item.status = 'closed'
    item.authorized_until = None
    item.resolution = data.resolution.strip()
    user = s.get(User, item.user_id)
    if user and user.tenant_id == item.tenant_id:
        notify(s, item, user, 'Your support ticket was closed and all support access ended.')
    _audit(s, admin, 'support_ticket_closed', item.id)
    s.commit()
    return ticket_out(item)


@customer_router.get('/tickets')
def customer_tickets(user: User = Depends(current), s: Session = Depends(db)):
    return [dict(ticket_out(t, for_customer=True), approval_pending=bool((pending := s.get(SupportConsentRequest, t.id)) and pending.expires_at > time.time() and t.status == 'open' and t.authorized_at is None)) for t in s.scalars(select(SupportTicket)
            .where(SupportTicket.user_id == user.id, SupportTicket.tenant_id == user.tenant_id)
            .order_by(SupportTicket.created_at.desc()).limit(100))]


@customer_router.post('/tickets/{ticket_id}/revoke')
def revoke(ticket_id: str, user: User = Depends(current), s: Session = Depends(db)):
    item = locked_ticket(s, ticket_id, user_id=user.id, tenant_id=user.tenant_id)
    require_open(item)
    item.status = 'revoked'
    item.authorized_until = None
    notify(s, item, user, 'You revoked all support access for this ticket.')
    s.add(AdminAudit(admin_id=item.admin_id, target=item.id, action='support_access_revoked_by_customer'))
    s.commit()
    return ticket_out(item, for_customer=True)


class SupportConsentRequest(Base):
    __tablename__ = 'platform_support_consent_requests'
    ticket_id: Mapped[str] = mapped_column(String(12), primary_key=True)
    expires_at: Mapped[float] = mapped_column(Float)

@router.post('/tickets/{ticket_id}/request-access')
def request_access(ticket_id: str, admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    item = locked_ticket(s, ticket_id, admin_id=admin.id)
    require_open(item)
    if item.authorized_at is not None:
        raise HTTPException(409, 'Create a new ticket for additional access')
    user, _ = current_customer(s, item)
    pending = s.get(SupportConsentRequest, item.id)
    if pending and pending.expires_at > time.time():
        raise HTTPException(409, 'A request is already pending')
    if pending:
        pending.expires_at = time.time() + 300
    else:
        s.add(SupportConsentRequest(ticket_id=item.id, expires_at=time.time()+300))
    notify(s, item, user, 'Review a request for 15-minute read-only support access in Support access.')
    _audit(s, admin, 'support_access_requested', item.id)
    s.commit()
    return ticket_out(item)

@customer_router.post('/tickets/{ticket_id}/approve')
def approve_access(ticket_id: str, user: User = Depends(current), s: Session = Depends(db)):
    item = locked_ticket(s, ticket_id, user_id=user.id, tenant_id=user.tenant_id)
    require_open(item)
    current_customer(s, item)
    pending = s.get(SupportConsentRequest, item.id)
    if not pending or pending.expires_at <= time.time() or item.authorized_at is not None:
        raise HTTPException(409, 'No current access request')
    item.authorized_at = time.time()
    item.authorized_until = item.authorized_at + SESSION_SECONDS
    s.delete(pending)
    s.add(AdminAudit(admin_id=item.admin_id, target=item.id, action='support_access_approved_in_app'))
    notify(s, item, user, 'Read-only support access granted for 15 minutes. You can revoke it at any time.')
    s.commit()
    return ticket_out(item, for_customer=True)

class HelpTicket(Base):
    __tablename__ = 'platform_help_tickets'
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    tenant_id: Mapped[int] = mapped_column(Integer, index=True)
    category: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default='open')
    created_at: Mapped[float] = mapped_column(Float, default=time.time)

class HelpMessage(Base):
    __tablename__ = 'platform_help_messages'
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[str] = mapped_column(String(32), index=True)
    sender: Mapped[str] = mapped_column(String(16))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)

# Additive metadata table: existing tickets remain readable without backfill.
class HelpDetails(Base):
    __tablename__ = 'platform_help_details'
    ticket_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    subject: Mapped[str] = mapped_column(String(160), default='')
    priority: Mapped[str] = mapped_column(String(16), default='normal')
    assignee_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[float] = mapped_column(Float, default=time.time)
    resolution: Mapped[str] = mapped_column(Text, default='')

class HelpInput(BaseModel):
    category: Literal['account', 'payment', 'technical', 'other']
    body: str = Field(min_length=5, max_length=2000)
    subject: str = Field(default='', max_length=160)

class HelpReply(BaseModel):
    body: str = Field(min_length=1, max_length=2000)

class HelpUpdate(BaseModel):
    status: Literal['open', 'in_progress', 'waiting_customer', 'closed'] | None = None
    priority: Literal['low', 'normal', 'high', 'urgent'] | None = None
    assign_to_me: bool | None = None
    resolution: str = Field(default='', max_length=2000)


def help_details(s, t):
    d = s.get(HelpDetails, t.id)
    if d is None:
        d = HelpDetails(ticket_id=t.id, subject='', priority='normal', updated_at=t.created_at, resolution='')
        s.add(d); s.flush()
    return d


def help_out(s, t, *, admin_view=False):
    messages = s.scalars(select(HelpMessage).where(HelpMessage.ticket_id == t.id).order_by(HelpMessage.id)).all()
    d = s.get(HelpDetails,t.id)
    from help_extensions import files, HelpRating
    rating=s.get(HelpRating,t.id)
    customer=s.get(User,t.user_id) if admin_view else None
    first_reply=next((m.created_at for m in messages if m.sender=='support'),None)
    return dict(id=t.id, user_id=t.user_id, tenant_id=t.tenant_id, category=t.category,
                **(dict(customer_name=customer.name,customer_email=customer.email,customer_role=customer.role) if customer else {}),
                attachments=files(s,t.id),rating=rating.rating if rating else None,
                first_response_seconds=first_reply-t.created_at if first_reply is not None else None,
                overdue=t.status!='closed' and (time.time()-t.created_at>72*3600 or (first_reply is None and time.time()-t.created_at>24*3600)),
                subject=(d.subject if d else '') or (messages[0].body[:100] if messages else t.category.title()),
                priority=d.priority if d else 'normal', assignee_id=d.assignee_id if d else None,
                resolution=d.resolution if d else '', status=t.status, created_at=t.created_at,
                updated_at=max(d.updated_at if d else t.created_at, messages[-1].created_at if messages else t.created_at),
                messages=[dict(sender=m.sender, body=m.body, created_at=m.created_at) for m in messages])


def help_get(s, ticket_id, user=None):
    q = select(HelpTicket).where(HelpTicket.id == ticket_id)
    if user is not None:
        q = q.where(HelpTicket.user_id == user.id, HelpTicket.tenant_id == user.tenant_id)
    t = s.scalar(q.with_for_update())
    if not t:
        raise HTTPException(404, 'Help ticket not found')
    return t


def help_message(s, t, body, sender):
    if t.status == 'closed':
        raise HTTPException(409, 'Ticket is closed. Reopen it to continue.')
    if not body.strip():
        raise HTTPException(422, 'Enter a message')
    s.add(HelpMessage(ticket_id=t.id, sender=sender, body=body.strip()))
    help_details(s,t).updated_at=time.time()
    if sender=='customer' and t.status=='waiting_customer': t.status='open'
    s.flush()


def help_notify(s,t,message):
    user=s.get(User,t.user_id)
    if user and user.tenant_id==t.tenant_id:
        alert(s,user,'Stay Sync Support',message,'support',user_id=user.id,entity_id=t.id)


@customer_router.get('/help')
def list_help(offset:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=100),user: User = Depends(current), s: Session = Depends(db)):
    return [help_out(s,t) for t in s.scalars(select(HelpTicket).where(HelpTicket.user_id==user.id, HelpTicket.tenant_id==user.tenant_id).order_by(HelpTicket.created_at.desc(),HelpTicket.id).offset(offset).limit(limit))]

@customer_router.get('/help/{ticket_id}/notification-target')
def help_notification_target(ticket_id:str,user:User=Depends(current),s:Session=Depends(db)):
    return help_out(s,help_get(s,ticket_id,user))

@customer_router.post('/help', status_code=201)
def create_help(data: HelpInput, user: User = Depends(current), s: Session = Depends(db)):
    if len(data.body.strip())<5: raise HTTPException(422,'Describe the issue in at least 5 characters')
    t = HelpTicket(id=uuid.uuid4().hex, user_id=user.id, tenant_id=user.tenant_id, category=data.category, status='open')
    s.add(t);s.flush()
    d=help_details(s,t);d.subject=data.subject.strip() or data.body.strip()[:100]
    help_message(s,t,data.body,'customer')
    s.commit()
    return help_out(s,t)

@customer_router.post('/help/{ticket_id}/reply')
def reply_help(ticket_id: str, data: HelpReply, user: User = Depends(current), s: Session = Depends(db)):
    t=help_get(s,ticket_id,user)
    help_message(s,t,data.body,'customer')
    s.commit()
    return help_out(s,t)

@customer_router.post('/help/{ticket_id}/reopen')
def reopen_help(ticket_id: str, data: HelpReply, user: User = Depends(current), s: Session = Depends(db)):
    t=help_get(s,ticket_id,user)
    if t.status!='closed': raise HTTPException(409,'Ticket is not closed')
    t.status='open';help_details(s,t).resolution=''
    help_message(s,t,data.body,'customer');s.commit()
    return help_out(s,t)

@router.get('/help')
def admin_help(offset:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=100),status:Literal['open','in_progress','waiting_customer','closed']|None=None,category:Literal['account','payment','technical','other']|None=None,search:str=Query('',max_length=160),admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    q=select(HelpTicket)
    if status: q=q.where(HelpTicket.status==status)
    if category: q=q.where(HelpTicket.category==category)
    if search.strip():
        from sqlalchemy import or_
        term=search.strip()
        q=q.outerjoin(HelpDetails,HelpDetails.ticket_id==HelpTicket.id).outerjoin(User,User.id==HelpTicket.user_id).where(or_(HelpTicket.id.contains(term,autoescape=True),HelpDetails.subject.contains(term,autoescape=True),User.name.contains(term,autoescape=True),User.email.contains(term,autoescape=True)))
    return [help_out(s,t,admin_view=True) for t in s.scalars(q.order_by(HelpTicket.created_at.desc(),HelpTicket.id).offset(offset).limit(limit))]

@router.get('/help/summary')
def help_summary(admin:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    return dict(s.execute(select(HelpTicket.status,func.count()).group_by(HelpTicket.status)).all())

@router.post('/help/{ticket_id}/reply')
def admin_reply_help(ticket_id: str, data: HelpReply, admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    t=help_get(s,ticket_id)
    help_message(s,t,data.body,'support')
    help_notify(s,t,'Support replied to your help ticket.')
    _audit(s,admin,'help_ticket_reply',t.id)
    s.commit()
    return help_out(s,t,admin_view=True)

@router.post('/help/{ticket_id}/update')
def update_help(ticket_id:str,data:HelpUpdate,admin:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    t=help_get(s,ticket_id);d=help_details(s,t)
    if data.priority is not None:d.priority=data.priority
    if data.assign_to_me is not None:
        if data.assign_to_me:d.assignee_id=admin.id
        elif d.assignee_id==admin.id:d.assignee_id=None
        else:raise HTTPException(409,'Only the assigned agent can release this ticket')
    if data.status is not None and data.status!=t.status:
        if data.status=='closed' and len(data.resolution.strip())<5:raise HTTPException(422,'Provide resolution notes')
        if t.status=='closed' and data.status!='open':raise HTTPException(409,'Reopen the ticket first')
        t.status=data.status;d.resolution=data.resolution.strip() if t.status=='closed' else ''
        help_notify(s,t,'Your ticket status changed to '+t.status.replace('_',' ')+'.')
    d.updated_at=time.time();_audit(s,admin,'help_ticket_updated',t.id);s.commit()
    return help_out(s,t,admin_view=True)

@router.post('/help/{ticket_id}/close')
def admin_close_help(ticket_id: str, admin: AdminUser = Depends(_requires_admin), s: Session = Depends(db)):
    t=help_get(s,ticket_id)
    if t.status!='closed':
        t.status='closed';help_details(s,t).updated_at=time.time()
        help_notify(s,t,'Your help ticket was closed.')
        _audit(s,admin,'help_ticket_closed',t.id)
        s.commit()
    return help_out(s,t,admin_view=True)

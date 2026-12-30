"""Direct, server-authorized owner/resident chat; never part of a community feed."""
from datetime import datetime, timezone
import time
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import Response
from pathlib import Path
from urllib.parse import quote
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, Float, Index, Text, LargeBinary, String, select, func, update
from sqlalchemy.orm import Mapped, mapped_column, Session
from main import Base, User, current, db, role, _platform_user_enabled
from v3_api import meta, property_exists, property_name, alert, commit

router = APIRouter(prefix='/api/v3/private-chat', tags=['Private PG messages'])


class PrivateChatMessage(Base):
    __tablename__ = 'private_chat_messages'
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey('tenants.id'), index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    resident_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    property_id: Mapped[int]
    sender_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    recipient_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)
    read_at: Mapped[float] = mapped_column(Float, default=0)
    __table_args__ = (
        Index('ix_private_chat_pair', 'tenant_id', 'owner_id', 'resident_id', 'id'),
        Index('ix_private_chat_unread', 'tenant_id', 'recipient_id', 'read_at'),
        Index('ix_private_chat_sender_time', 'tenant_id', 'sender_id', 'created_at'),
    )


class PrivateChatFile(Base):
    __tablename__ = 'private_chat_files'
    message_id: Mapped[int] = mapped_column(ForeignKey('private_chat_messages.id', ondelete='CASCADE'), primary_key=True)
    filename: Mapped[str] = mapped_column(String(200))
    mime: Mapped[str] = mapped_column(String(64))
    content: Mapped[bytes] = mapped_column(LargeBinary)


class MessageInput(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class ReadInput(BaseModel):
    up_to_id: int = Field(gt=0)


def pair(s, u, peer_id, lock=False):
    role(u, 'owner', 'resident')
    peer = s.scalar(select(User).where(User.id == peer_id, User.tenant_id == u.tenant_id,
                    User.role == ('resident' if u.role == 'owner' else 'owner')))
    if peer is None or not _platform_user_enabled(s, peer.id):
        raise HTTPException(404, 'Conversation not available')
    owner, resident = (u, peer) if u.role == 'owner' else (peer, u)
    pid = int(meta(s, u.tenant_id, 'resident_meta', resident.id).get('property_id', 0))
    # Property deletion and new sends serialize against the same property lock.
    property_exists(s, u, pid, lock=lock)
    if lock:
        # Recheck assignment and access after acquiring the lock.
        if int(meta(s, u.tenant_id, 'resident_meta', resident.id).get('property_id', 0)) != pid:
            raise HTTPException(409, 'Resident assignment changed. Refresh and retry.')
        if not _platform_user_enabled(s, resident.id) or not _platform_user_enabled(s, owner.id):
            raise HTTPException(404, 'Conversation not available')
    return owner, resident, pid, peer


def thread(tenant_id, owner, resident):
    return (PrivateChatMessage.tenant_id == tenant_id,
            PrivateChatMessage.owner_id == owner.id,
            PrivateChatMessage.resident_id == resident.id)


def iso_timestamp(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat()


def message_out(m, s=None, peer_id=None):
    attachment = s.execute(select(PrivateChatFile.filename,PrivateChatFile.mime).where(PrivateChatFile.message_id==m.id)).first() if s is not None else None
    return {'id': m.id, 'sender_id': m.sender_id, 'recipient_id': m.recipient_id,
            'body': m.body, 'created_at': iso_timestamp(m.created_at),
            'read': bool(m.read_at),
            'attachments': [{'id':m.id,'filename':attachment.filename,
              'content_type':attachment.mime,'url':f'/v3/private-chat/{peer_id}/attachments/{m.id}'}] if attachment else []}


@router.get('/contacts')
def contacts(u: User = Depends(current), s: Session = Depends(db)):
    role(u, 'owner', 'resident')
    peers = s.scalars(select(User).where(User.tenant_id == u.tenant_id,
                 User.role == ('resident' if u.role == 'owner' else 'owner')).order_by(User.name, User.id)).all()
    result = []
    for peer in peers:
        try:
            owner, resident, pid, _ = pair(s, u, peer.id)
        except HTTPException as e:
            if e.status_code == 404:
                continue
            raise
        filters = thread(u.tenant_id, owner, resident)
        last = s.scalar(select(PrivateChatMessage).where(*filters).order_by(PrivateChatMessage.id.desc()).limit(1))
        unread = s.scalar(select(func.count()).select_from(PrivateChatMessage).where(
            *filters, PrivateChatMessage.recipient_id == u.id, PrivateChatMessage.read_at == 0))
        result.append({'id': peer.id, 'name': peer.name, 'role': peer.role,
                       'property_id': pid, 'property_name': property_name(s, u, pid),
                       'room': resident.room if u.role == 'owner' else '',
                       'unread': unread or 0, 'last_message': last.body if last else '',
                       'last_at': iso_timestamp(last.created_at) if last else None})
    return sorted(result, key=lambda row: (row['last_at'] or '', -row['id']), reverse=True)


@router.get('/{peer_id}/messages')
def messages(peer_id: int, before_id: int | None = Query(None, gt=0),
             after_id: int | None = Query(None, ge=0), limit: int = Query(60, ge=1, le=100),
             u: User = Depends(current), s: Session = Depends(db)):
    owner, resident, _, _ = pair(s, u, peer_id)
    if before_id is not None and after_id is not None:
        raise HTTPException(422, 'Choose one message cursor')
    q = select(PrivateChatMessage).where(*thread(u.tenant_id, owner, resident))
    if before_id is not None: q = q.where(PrivateChatMessage.id < before_id)
    if after_id is not None: q = q.where(PrivateChatMessage.id > after_id)
    rows = list(s.scalars(q.order_by(PrivateChatMessage.id.asc() if after_id is not None
                                  else PrivateChatMessage.id.desc()).limit(limit+1)))
    more = len(rows) > limit
    rows = rows[:limit]
    if after_id is None: rows.reverse()
    return {'messages': [message_out(m,s,peer_id) for m in rows], 'has_more': more}


@router.post('/{peer_id}/messages', status_code=201)
def send(peer_id: int, data: MessageInput, u: User = Depends(current), s: Session = Depends(db)):
    return _send(peer_id,data.body,u,s)

def _send(peer_id, body, u, s, attachment=None):
    owner, resident, pid, peer = pair(s, u, peer_id, lock=True)
    body = body.strip()
    if not body: raise HTTPException(422, 'Enter a message')
    recent = s.scalar(select(func.count()).select_from(PrivateChatMessage).where(
        PrivateChatMessage.tenant_id == u.tenant_id, PrivateChatMessage.sender_id == u.id,
        PrivateChatMessage.created_at >= time.time()-60))
    if recent >= 40: raise HTTPException(429, 'Too many messages. Try again shortly.')
    unread = s.scalar(select(PrivateChatMessage.id).where(
        *thread(u.tenant_id, owner, resident), PrivateChatMessage.recipient_id == peer.id,
        PrivateChatMessage.read_at == 0).limit(1))
    m = PrivateChatMessage(tenant_id=u.tenant_id, owner_id=owner.id, resident_id=resident.id,
            property_id=pid, sender_id=u.id, recipient_id=peer.id, body=body)
    s.add(m); s.flush()
    if attachment is not None:
        s.add(PrivateChatFile(message_id=m.id, filename=attachment[0], mime=attachment[1], content=attachment[2]))
    # Target only this account. Never include private text in push notifications.
    if unread is None:
        alert(s, u, 'New private message', 'Open Stay Sync to read your message.',
              'privateChat', user_id=peer.id, audience=peer.role, property_id=pid, entity_id=u.id)
    commit(s)
    return message_out(m,s,peer_id)


@router.post('/{peer_id}/attachments',status_code=201)
async def send_attachment(peer_id:int,file:UploadFile=File(...),u:User=Depends(current),s:Session=Depends(db)):
    pair(s,u,peer_id)
    mime=(file.content_type or '').lower()
    data=await file.read(10*1024*1024+1)
    if not data or len(data)>10*1024*1024:raise HTTPException(413,'Choose a file up to 10 MB')
    valid = (mime=='image/jpeg' and data.startswith(b'\xff\xd8\xff') or
             mime=='image/png' and data.startswith(b'\x89PNG\r\n\x1a\n') or
             mime=='image/webp' and data[:4]==b'RIFF' and data[8:12]==b'WEBP' or
             mime=='application/pdf' and data.startswith(b'%PDF-'))
    if mime=='text/plain':
        try:data.decode('utf-8');valid=b'\x00' not in data
        except UnicodeDecodeError:valid=False
    if not valid:raise HTTPException(415,'Choose a valid image, PDF or TXT file')
    filename=Path((file.filename or 'attachment').replace('\\','/')).name[:200]
    return _send(peer_id,'Attachment: '+filename,u,s,(filename,mime,data))

@router.get('/{peer_id}/attachments/{message_id}')
def read_attachment(peer_id:int,message_id:int,u:User=Depends(current),s:Session=Depends(db)):
    owner,resident,_,_=pair(s,u,peer_id)
    message=s.scalar(select(PrivateChatMessage).where(*thread(u.tenant_id,owner,resident),PrivateChatMessage.id==message_id))
    item=s.get(PrivateChatFile,message_id) if message else None
    if item is None:raise HTTPException(404,'Attachment unavailable')
    return Response(item.content,media_type=item.mime,headers={
        'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff',
        'Content-Disposition':"attachment; filename*=UTF-8''"+quote(item.filename,safe='')})


@router.post('/{peer_id}/read')
def mark_read(peer_id: int, data: ReadInput, u: User = Depends(current), s: Session = Depends(db)):
    owner, resident, _, _ = pair(s, u, peer_id)
    changed = s.execute(update(PrivateChatMessage).where(*thread(u.tenant_id, owner, resident),
                  PrivateChatMessage.recipient_id == u.id, PrivateChatMessage.read_at == 0,
                  PrivateChatMessage.id <= data.up_to_id).values(read_at=time.time())).rowcount
    commit(s)
    return {'read': changed}

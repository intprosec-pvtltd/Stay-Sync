"""Additive customer ticket files, feedback and internal support timeline."""
import base64, binascii, csv, io, re, time, uuid
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import String, Text, Float, LargeBinary, select, func
from sqlalchemy.orm import Mapped, mapped_column, Session
from main import Base, User, current, db
from customer_support import HelpTicket, HelpDetails, HelpMessage, help_get, help_details, help_notify
from platform_api import AdminUser, AdminAudit, _requires_admin, _audit
customer=APIRouter(prefix='/api/v3/support/help',tags=['Help centre'])
admin=APIRouter(prefix='/api/platform/support/help',tags=['Help centre'])

class HelpFile(Base):
    __tablename__='platform_help_files'
    id:Mapped[str]=mapped_column(String(32),primary_key=True)
    ticket_id:Mapped[str]=mapped_column(String(32),index=True)
    name:Mapped[str]=mapped_column(String(120))
    mime:Mapped[str]=mapped_column(String(40))
    content:Mapped[bytes]=mapped_column(LargeBinary)
    sender:Mapped[str]=mapped_column(String(16))
    created_at:Mapped[float]=mapped_column(Float,default=time.time)
class HelpNote(Base):
    __tablename__='platform_help_internal_notes'
    id:Mapped[int]=mapped_column(primary_key=True)
    ticket_id:Mapped[str]=mapped_column(String(32),index=True)
    admin_id:Mapped[int]
    body:Mapped[str]=mapped_column(Text)
    created_at:Mapped[float]=mapped_column(Float,default=time.time)
class HelpRating(Base):
    __tablename__='platform_help_ratings'
    ticket_id:Mapped[str]=mapped_column(String(32),primary_key=True)
    rating:Mapped[int]
    comment:Mapped[str]=mapped_column(String(500),default='')
class FileInput(BaseModel):
    name:str=Field(min_length=1,max_length=120)
    content:str=Field(min_length=4,max_length=2800000)
class Rating(BaseModel):
    rating:int=Field(ge=1,le=5)
    comment:str=Field(default='',max_length=500)
class Note(BaseModel):
    body:str=Field(min_length=1,max_length=2000)
class Assignment(BaseModel):
    admin_id:int|None=None

def files(s,id):
    return [dict(id=key,name=name,mime=mime,size=size,sender=sender,created_at=created) for key,name,mime,size,sender,created in s.execute(select(HelpFile.id,HelpFile.name,HelpFile.mime,func.length(HelpFile.content),HelpFile.sender,HelpFile.created_at).where(HelpFile.ticket_id==id).order_by(HelpFile.created_at))]
def save_file(s,t,data,sender):
    if t.status=='closed':raise HTTPException(409,'Reopen this ticket before attaching files')
    if s.scalar(select(func.count()).select_from(HelpFile).where(HelpFile.ticket_id==t.id))>=10:raise HTTPException(409,'Maximum 10 attachments per ticket')
    try:raw=base64.b64decode(data.content,validate=True)
    except (ValueError,binascii.Error):raise HTTPException(422,'Invalid attachment encoding')
    if not raw or len(raw)>2*1024*1024:raise HTTPException(422,'Maximum attachment size is 2 MB')
    name=re.sub(r'[^a-zA-Z0-9._ -]','_',data.name).strip(' .')[:120]
    suffix=name.rsplit('.',1)[-1].lower()
    if suffix=='pdf' and raw.startswith(b'%PDF-'):mime='application/pdf'
    elif suffix=='png' and raw.startswith(b'\x89PNG\r\n\x1a\n'):mime='image/png'
    elif suffix in ('jpg','jpeg') and raw.startswith(b'\xff\xd8\xff'):mime='image/jpeg'
    else:raise HTTPException(422,'Only PDF, PNG and JPEG files are supported')
    f=HelpFile(id=uuid.uuid4().hex,ticket_id=t.id,name=name,mime=mime,content=raw,sender=sender)
    s.add(f);help_details(s,t).updated_at=time.time();s.flush();return f.id

def get_file(s,t,file_id):
    f=s.get(HelpFile,file_id)
    if not f or f.ticket_id!=t.id:raise HTTPException(404,'Attachment not found')
    return dict(name=f.name,mime=f.mime,content=base64.b64encode(f.content).decode('ascii'))
@customer.post('/{id}/attachments')
def customer_attach(id:str,data:FileInput,u:User=Depends(current),s:Session=Depends(db)):
    t=help_get(s,id,u);key=save_file(s,t,data,'customer');s.commit();return {'id':key}
@customer.get('/{id}/attachments/{file_id}')
def customer_file(id:str,file_id:str,u:User=Depends(current),s:Session=Depends(db)):return get_file(s,help_get(s,id,u),file_id)
@admin.post('/{id}/attachments')
def admin_attach(id:str,data:FileInput,a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    t=help_get(s,id);key=save_file(s,t,data,'support');help_notify(s,t,'Support attached a file to your ticket.');_audit(s,a,'help_attachment_added',id);s.commit();return {'id':key}
@admin.get('/{id}/attachments/{file_id}')
def admin_file(id:str,file_id:str,a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):return get_file(s,help_get(s,id),file_id)
@customer.post('/{id}/rating')
def rating(id:str,data:Rating,u:User=Depends(current),s:Session=Depends(db)):
    t=help_get(s,id,u)
    if t.status!='closed':raise HTTPException(409,'Rate the ticket after resolution')
    s.merge(HelpRating(ticket_id=id,**data.model_dump()));s.commit();return {'ok':True}
@admin.get('/agents')
def agents(a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    return [dict(id=r.id,name=r.name) for r in s.scalars(select(AdminUser).where(AdminUser.is_active==1).order_by(AdminUser.name))]
@admin.post('/{id}/assign')
def assign(id:str,data:Assignment,a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    t=help_get(s,id);d=help_details(s,t)
    if data.admin_id is not None:
        agent=s.get(AdminUser,data.admin_id)
        if not agent or not agent.is_active:raise HTTPException(404,'Agent not available')
    d.assignee_id=data.admin_id;d.updated_at=time.time();_audit(s,a,'help_ticket_assigned',id);s.commit();return {'ok':True}
@admin.post('/{id}/notes')
def note(id:str,data:Note,a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    t=help_get(s,id)
    if not data.body.strip():raise HTTPException(422,'Enter a note')
    s.add(HelpNote(ticket_id=id,admin_id=a.id,body=data.body.strip()));_audit(s,a,'help_internal_note',id);s.commit();return {'ok':True}
@admin.get('/{id}/timeline')
def timeline(id:str,a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    help_get(s,id)
    return {'notes':[dict(body=r.body,admin_id=r.admin_id,created_at=r.created_at) for r in s.scalars(select(HelpNote).where(HelpNote.ticket_id==id).order_by(HelpNote.id))], 'audit':[dict(action=r.action,admin_id=r.admin_id,at=r.created_at.isoformat()) for r in s.scalars(select(AdminAudit).where(AdminAudit.target==id).order_by(AdminAudit.id.desc()).limit(100))]}
@admin.get('/export')
def export(a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    def rows():
        buffer=io.StringIO();writer=csv.writer(buffer);writer.writerow(['Ticket ID','User ID','Organization ID','Category','Status','Subject','Priority','Assigned agent','Created UTC epoch','Updated UTC epoch'])
        yield buffer.getvalue();buffer.seek(0);buffer.truncate(0)
        for t,d in s.execute(select(HelpTicket,HelpDetails).outerjoin(HelpDetails,HelpDetails.ticket_id==HelpTicket.id).order_by(HelpTicket.created_at.desc())).yield_per(500):
            values=[t.id,t.user_id,t.tenant_id,t.category,t.status,d.subject if d else '',d.priority if d else 'normal',d.assignee_id if d else '',t.created_at,d.updated_at if d else t.created_at]
            writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for v in values]);yield buffer.getvalue();buffer.seek(0);buffer.truncate(0)
    # Materialize within the request's DB session; no deferred session use.
    return StreamingResponse(iter(list(rows())),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="support-tickets.csv"'})

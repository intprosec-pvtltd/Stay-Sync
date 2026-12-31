"""Atomic, owner-scoped resident import with CSV/XLSX preview and SMS status."""
import csv, io, zipfile
from collections import Counter
from pathlib import PurePath
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from main import User, Tenant, current, db, role, _platform_user_enabled
from v2_api import Room
from v3_api import (Document, OwnerResidentInvite, create_resident_account, allocation_check,
    property_exists, property_rows, rent_configuration, meta, safe_email, commit, put, now)
from phone_auth import normalize_phone, binding
from short_stay import guard_monthly
from resident_invitation_sms import queue, configured

router=APIRouter(prefix='/api/v3/resident-import',tags=['Resident bulk import'])
COLUMNS=('name','phone','property_id','room','bed','monthly_rent','deposit_amount','rent_due_day','email')
MAX_ROWS=100
MAX_BYTES=2*1024*1024

def parse_file(content,filename):
    if not content or len(content)>MAX_BYTES:raise HTTPException(413,'Choose a CSV or Excel workbook up to 2 MB.')
    ext=PurePath(filename or '').suffix.lower()
    try:
        if ext=='.csv':
            values=list(csv.reader(io.StringIO(content.decode('utf-8-sig')),strict=True))
        elif ext=='.xlsx':
            # Limits prevent decompression bombs and macro-enabled workbooks.
            with zipfile.ZipFile(io.BytesIO(content)) as z:
                if len(z.infolist())>500 or sum(x.file_size for x in z.infolist())>20*1024*1024 or any('vbaProject' in x.filename for x in z.infolist()):
                    raise ValueError()
            from openpyxl import load_workbook
            workbook=load_workbook(io.BytesIO(content),read_only=True,data_only=False,keep_links=False)
            try:
                sheet=workbook.active
                if (sheet.max_row or 0)>MAX_ROWS+1 or (sheet.max_column or 0)>len(COLUMNS):raise ValueError()
                values=[]
                for cells in sheet.iter_rows(max_row=min(MAX_ROWS+2,sheet.max_row or MAX_ROWS+2),max_col=min(len(COLUMNS)+1,sheet.max_column or len(COLUMNS)+1)):
                    if any(c.data_type=='f' for c in cells):raise ValueError()
                    values.append([c.value for c in cells])
            finally:workbook.close()
        else:raise HTTPException(415,'Upload .csv or .xlsx (not PDF or image files).')
    except HTTPException:raise
    except Exception:raise HTTPException(422,'Invalid workbook or CSV. Use the supplied template, without formulas.')
    if not values:raise HTTPException(422,'File is empty.')
    headers=[str(x or '').strip().lower() for x in values[0]]
    if len(set(headers))!=len(headers) or set(headers)-set(COLUMNS) or not {'name','phone','property_id','room','bed','monthly_rent'}.issubset(headers):
        raise HTTPException(422,'Use the template column names, including property ID, room and bed.')
    rows=[]
    for number,row in enumerate(values[1:],2):
        if not any(x is not None and str(x).strip() for x in row):continue
        if len(row)>len(headers):raise HTTPException(422,f'Unexpected extra columns on row {number}.')
        data={k:str(v).strip() for k,v in zip(headers,row) if v is not None and str(v).strip()}
        rows.append(data)
        if len(rows)>MAX_ROWS:raise HTTPException(422,'Import at most 100 residents per file.')
    if not rows:raise HTTPException(422,'No resident records found.')
    return rows

class Batch(BaseModel):
    rows:list[dict]=Field(min_length=1,max_length=MAX_ROWS)
    operation_id:str=Field(pattern=r'^[A-Za-z0-9_-]{16,80}$')

def validate_rows(s,u,rows):
    output=[]
    phones=set(); emails=set(); beds=set(); counts=Counter()
    rooms={(int(meta(s,u.tenant_id,'room_meta',r.id).get('property_id',0)),r.name):r for r in
        s.scalars(select(Room).where(Room.tenant_id==u.tenant_id))}
    occupants=Counter()
    for person in s.scalars(select(User).where(User.tenant_id==u.tenant_id,User.role=='resident')):
        md=meta(s,u.tenant_id,'resident_meta',person.id)
        key=(int(md.get('property_id',0)),person.room)
        occupants[key]+=1
        if md.get('bed',0):beds.add((*key,int(md['bed'])))
    for index,raw in enumerate(rows,2):
        try:
            if set(raw)-set(COLUMNS):raise HTTPException(422,'Unknown columns in this row.')
            data=OwnerResidentInvite.model_validate({**raw,'auto_monthly_rent':True if float(raw.get('monthly_rent') or 0)>0 else False,'single_rent_date':True})
            data.name=data.name.strip();data.phone=normalize_phone(data.phone);data.room=data.room.strip()
            if len(data.name)<2:raise HTTPException(422,'Resident name is required.')
            if 'property_id' not in raw or not data.room or not data.bed:raise HTTPException(422,'A valid property, room and specific vacant bed are required.')
            if binding(s,data.phone) or data.phone in phones:raise HTTPException(409,'Mobile number already assigned or duplicated in import.')
            if data.email:
                data.email=safe_email(data.email)
                if data.email in emails or s.scalar(select(User.id).where(User.email==data.email)):
                    raise HTTPException(409,'Email already registered or duplicated.')
            property_exists(s,u,data.property_id)
            allocation_check(s,u,data.room,data.bed,data.property_id)
            key=(data.property_id,data.room);room=rooms.get(key)
            if not room or data.bed>room.beds or (*key,data.bed) in beds or occupants[key]+counts[key]>=room.beds:
                raise HTTPException(409,'Bed is occupied, duplicated, or room capacity exceeded.')
            guard_monthly(s,u.tenant_id,data.room,data.property_id,additional=counts[key]+1)
            rent_configuration(data)
            phones.add(data.phone)
            if data.email:emails.add(data.email)
            beds.add((*key,data.bed));counts[key]+=1
            row={k:v for k,v in data.model_dump(mode='json').items() if k in COLUMNS}
            output.append({'row':index,'valid':True,'data':row})
        except (HTTPException,ValidationError,ValueError,TypeError) as e:
            message=e.detail if isinstance(e,HTTPException) else ('Invalid '+', '.join(str(x['loc'][0]) for x in e.errors()) if isinstance(e,ValidationError) else 'Invalid field value.')
            output.append({'row':index,'valid':False,'data':{k:str(v)[:160] for k,v in raw.items() if k in COLUMNS},'error':message})
    return output

@router.get('/template')
def template(u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner')
    return {'columns':COLUMNS,'max_rows':MAX_ROWS,'sms_configured':configured(),'properties':[
        {'id':p['id'],'name':p['name']} for p in property_rows(s,u) if not p.get('archived')]}

@router.post('/preview')
async def preview(file:UploadFile=File(...),u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner')
    raw=await file.read(MAX_BYTES+1)
    rows=parse_file(raw,file.filename)
    result=validate_rows(s,u,rows)
    return {'rows':result,'valid_count':sum(x['valid'] for x in result),'sms_configured':configured()}

@router.post('/commit',status_code=201)
def import_batch(batch:Batch,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner')
    s.get(Tenant,u.tenant_id,with_for_update=True)
    previous=meta(s,u.tenant_id,'resident_import_batch',batch.operation_id)
    if previous:
        # Keep only IDs in the idempotency marker, never a second copy of
        # names or phone numbers after account deletion.
        from phone_auth import login_number
        people=[s.get(User,rid) for rid in previous.get('resident_ids',[])]
        return {'created':previous['created'],'residents':[{'id':p.id,'name':p.name,'phone':login_number(s,p),'sms_status':'pending'} for p in people if p and p.tenant_id==u.tenant_id and p.role=='resident'],'operation_id':batch.operation_id}
    # Lock properties before room locks to serialize with property deletion.
    ids=set()
    for raw in batch.rows:
        try:ids.add(int(raw.get('property_id')))
        except (TypeError,ValueError):pass
    for pid in sorted(ids):
        property_exists(s,u,pid,lock=True)
    rows=validate_rows(s,u,batch.rows)
    if any(not x['valid'] for x in rows):
        raise HTTPException(409,{'message':'Import was not applied. Resolve the invalid rows and preview again.','rows':rows})
    # Do not create unusable bulk accounts if there is no approved SMS route.
    if not configured():raise HTTPException(503,'Resident invitation SMS template is not configured. Contact Manage Admin.')
    result=[]
    for row in rows:
        data=OwnerResidentInvite.model_validate({**row['data'],'auto_monthly_rent':float(row['data']['monthly_rent'])>0,'single_rent_date':True})
        record=create_resident_account(s,u,data)
        resident=s.get(User,record['id'])
        status=queue(s,u,resident)
        result.append({'id':resident.id,'name':resident.name,'phone':record['phone'],'sms_status':status})
    response={'created':len(result),'residents':result,'operation_id':batch.operation_id}
    put(s,u.tenant_id,'resident_import_batch',batch.operation_id,{'created':len(result),'resident_ids':[x['id'] for x in result]})
    commit(s)
    return response

@router.get('/invitations')
def invitations(u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner')
    result=[]
    for d in s.scalars(select(Document).where(
        Document.tenant_id==u.tenant_id,Document.kind=='resident_invitation')):
        from phone_auth import login_number
        person=s.get(User,int(d.key))
        if not person or person.tenant_id!=u.tenant_id or person.role!='resident':continue
        status=d.payload.get('status')
        if status=='sending' and d.payload.get('updated_at',0)<now().timestamp()-300:status='unknown'
        if not meta(s,u.tenant_id,'onboarding',person.id).get('must_change'):status='activated'
        result.append({'id':person.id,'name':person.name,'phone':login_number(s,person),'status':status,'attempts':d.payload.get('attempts',0)})
    return result

@router.post('/invitations/{resident_id}/resend')
def resend(resident_id:int,u:User=Depends(current),s:Session=Depends(db)):
    role(u,'owner')
    if not configured():raise HTTPException(503,'Resident invitation SMS template is not configured.')
    s.get(Tenant,u.tenant_id,with_for_update=True)
    person=s.get(User,resident_id,with_for_update=True)
    if not person or person.tenant_id!=u.tenant_id or person.role!='resident' or not _platform_user_enabled(s,person.id):
        raise HTTPException(404,'Active resident not found')
    status=queue(s,u,person);commit(s)
    return {'status':status}

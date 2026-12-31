"""Platform-admin destructive accommodation actions, with exact tenant scope."""
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from main import User,Tenant,db
from platform_api import AdminUser,_requires_admin,_audit
from v2_api import Room
from v3_api import property_name,delete_property,delete_room,delete_bed

router=APIRouter(prefix='/api/platform/owners',tags=['Admin accommodation deletion'])
class DeleteAccommodation(BaseModel):
    name:str=Field(min_length=1,max_length=160)
    bed:int|None=Field(default=None,ge=1)
    organization:str=Field(min_length=1,max_length=160)

@router.delete('/{tenant_id}/accommodation/{kind}/{identifier}')
def remove(tenant_id:int,kind:Literal['property','room','bed'],identifier:int,data:DeleteAccommodation,
           admin:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    tenant=s.get(Tenant,tenant_id,with_for_update=True)
    if not tenant:raise HTTPException(404,'Organization not found')
    if data.organization.strip()!=tenant.name.strip():raise HTTPException(422,'Organization confirmation does not match')
    # Reuse the same tenant-scoped operational deletion transaction as the
    # owner. An AdminAudit records the real authorized platform actor.
    owner=s.scalar(select(User).where(User.tenant_id==tenant_id,User.role=='owner').order_by(User.id).limit(1))
    if not owner:raise HTTPException(409,'Organization has no owner account.')
    if kind=='property':expected=property_name(s,owner,identifier)
    else:
        room=s.get(Room,identifier)
        if not room or room.tenant_id!=tenant_id:raise HTTPException(404,'Room not found')
        expected=room.name
    if data.name.strip()!=expected.strip():raise HTTPException(422,'Accommodation confirmation does not match')
    if kind=='bed' and data.bed is None:raise HTTPException(422,'A bed number is required.')
    _audit(s,admin,'admin_accommodation_delete',f'tenant:{tenant_id}/{kind}:{identifier}/bed:{data.bed or 0}')
    if kind=='property':return delete_property(identifier,owner,s)
    if kind=='room':return delete_room(identifier,owner,s)
    return delete_bed(identifier,data.bed,owner,s)

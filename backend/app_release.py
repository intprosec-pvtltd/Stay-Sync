"""Platform-controlled mobile release policy; public reads, admin-only writes."""
from datetime import datetime, timezone
from typing import Literal
import re
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import String, Integer
from sqlalchemy.orm import Mapped, mapped_column, Session
from main import Base, db
from platform_api import AdminUser, _requires_admin, _audit

router = APIRouter(tags=['Mobile releases'])
Platform = Literal['android', 'ios']
IOS_STORE = 'https://apps.apple.com/app/id6850074875'
ANDROID_STORE = 'https://play.google.com/store/apps/details?id=com.intprosec.pg_resident'

class MobileRelease(Base):
    __tablename__ = 'mobile_release_policy'
    platform: Mapped[str] = mapped_column(String(10), primary_key=True)
    latest_build: Mapped[int] = mapped_column(Integer)
    minimum_build: Mapped[int] = mapped_column(Integer)
    version: Mapped[str] = mapped_column(String(32))
    store_url: Mapped[str] = mapped_column(String(300))
    notes: Mapped[str] = mapped_column(String(500))
    updated_by: Mapped[str] = mapped_column(String(160))
    updated_at: Mapped[str] = mapped_column(String(40))

class ReleaseInput(BaseModel):
    latest_build: int = Field(ge=0, le=2147483647)
    minimum_build: int = Field(ge=0, le=2147483647)
    version: str = Field(default='', max_length=32, pattern=r'^(?:[0-9]+\.[0-9]+\.[0-9]+)?$')
    store_url: str = Field(default='', max_length=300)
    notes: str = Field(default='', max_length=500)
    @model_validator(mode='after')
    def validate_builds(self):
        if self.minimum_build > self.latest_build:
            raise ValueError('Minimum build cannot exceed latest build')
        if self.latest_build and not self.version:
            raise ValueError('Published version is required')
        return self

def policy(s, platform):
    row = s.get(MobileRelease, platform)
    if row:
        return {k: getattr(row, k) for k in ('platform','latest_build','minimum_build','version','store_url','notes','updated_by','updated_at')}
    return dict(platform=platform,latest_build=0,minimum_build=0,version='',store_url=ANDROID_STORE if platform=='android' else IOS_STORE,notes='',updated_by='',updated_at='')

@router.get('/api/v3/mobile-release/{platform}')
def public_policy(platform:Platform, response:Response, s:Session=Depends(db)):
    response.headers['Cache-Control']='no-store'
    data=policy(s,platform)
    return {k:v for k,v in data.items() if k not in ('updated_by','updated_at')}

@router.get('/api/platform/mobile-release/{platform}')
def admin_policy(platform:Platform, admin:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    return policy(s,platform)

@router.put('/api/platform/mobile-release/{platform}')
def save_policy(platform:Platform,data:ReleaseInput,admin:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    url=ANDROID_STORE if platform=='android' else (data.store_url.strip() or IOS_STORE)
    if platform=='ios' and (url or data.latest_build) and not re.fullmatch(r'https://apps\.apple\.com/(?:[a-z]{2}/)?app/(?:[a-zA-Z0-9-]+/)?id[0-9]+',url):
        raise HTTPException(422,'Use the published Apple App Store app URL (with numeric app ID)')
    values=data.model_dump()|dict(store_url=url,updated_by=admin.email,updated_at=datetime.now(timezone.utc).isoformat())
    row=s.get(MobileRelease,platform)
    if row is None:
        row=MobileRelease(platform=platform,**values);s.add(row)
    else:
        for k,v in values.items():setattr(row,k,v)
    _audit(s,admin,"mobile_release_policy",f"{platform}: latest={data.latest_build}, minimum={data.minimum_build}")
    s.commit()
    return policy(s,platform)

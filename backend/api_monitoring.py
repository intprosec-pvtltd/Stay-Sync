"""Read-only telemetry and provider registry. Never executes admin-supplied URLs."""
import os
from datetime import datetime, timedelta, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func, case
from sqlalchemy.orm import Session
from main import db
from platform_api import AdminUser, _requires_admin, _audit
from api_usage import PROVIDERS, ProviderConfig, UsageEvent, UsageTiming, provider_units
router=APIRouter(prefix='/api/platform/api-management',tags=['API management'])

NAMES={'google_maps':'Google Maps Platform','resend':'Resend','fcm':'Firebase Cloud Messaging','2factor':'2Factor','aws_ses':'Amazon SES','twilio':'Twilio','mailjet':'Mailjet','smtp':'SMTP','cashfree_secure_id':'Cashfree Secure ID','digilocker':'DigiLocker','payment_gateway':'Payment gateway'}
# Only known integrations can claim a configured transport. Registry entries do not activate code.
ENV={'resend':('RESEND_API_KEY',),'twilio':('TWILIO_ACCOUNT_SID','TWILIO_AUTH_TOKEN'),'mailjet':('MAILJET_API_KEY','MAILJET_SECRET_KEY','MAILJET_FROM_EMAIL'),'smtp':('SMTP_HOST',),'fcm':('FIREBASE_SERVICE_ACCOUNT_JSON',)}
class Config(BaseModel):
    name:str=Field(min_length=2,max_length=100)
    category:str=Field(min_length=2,max_length=40)
    unit:str=Field(pattern=r'^[a-zA-Z0-9 _-]{1,30}$')
    website:str=Field(default='',max_length=250)
    environment:Literal['sandbox','production']='production'
    credential_ref:str=Field(default='',pattern=r'^(|[A-Z][A-Z0-9_]{1,99})$')
    quota:int|None=Field(default=None,ge=1,le=10**12)
    description:str=Field(default='',max_length=500)
    archived:bool=False
class NewConfig(Config):
    key:str=Field(pattern=r'^[a-z0-9][a-z0-9_-]{1,39}$')

def catalog(s):
    configs={r.key:r for r in s.scalars(select(ProviderConfig))}
    result=[]
    for key,r in sorted(configs.items(), key=lambda item: (item[1].archived, item[1].name.casefold())):
        unit=r.unit
        known=key in ENV
        configured=known and all(bool(os.environ.get(k)) for k in ENV[key])
        if key=='aws_ses':
            host=os.getenv('SMTP_HOST','').strip().lower();known=True;configured=host.startswith('email-smtp.') and host.endswith(('.amazonaws.com','.amazonaws.com.cn'))
        if key=='fcm':configured=configured and os.getenv('PUSH_ENABLED')=='1'
        if key=='twilio':configured=configured and bool(os.getenv('TWILIO_FROM_NUMBER') or os.getenv('TWILIO_MESSAGING_SERVICE_SID'))
        last=s.scalar(select(func.max(UsageEvent.occurred_at)).where(UsageEvent.provider==key))
        result.append(dict(key=key,name=r.name if r else NAMES.get(key,key),unit=unit,category=r.category if r else unit,
            website=r.website if r else '',environment=r.environment if r else 'production',credential_ref=r.credential_ref if r else '',
            quota=r.quota if r else None,description=r.description if r else '',archived=r.archived if r else False,
            integration='configured' if configured else 'unconfigured' if known else 'registry_only',last_request=last))
    return result

@router.get('/providers')
def providers(a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):return catalog(s)

@router.post('/providers',status_code=201)
def create(data:NewConfig,a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    if s.get(ProviderConfig,data.key):raise HTTPException(409,'Provider already exists')
    save(s,data.key,data,a);return {'ok':True}

def save(s,key,data,a):
    if data.website and not data.website.startswith('https://'):raise HTTPException(422,'Use an HTTPS website reference')
    values=data.model_dump(exclude={'key'})
    # Built-in cost units must remain stable; editing metadata never changes the transport.
    if key in PROVIDERS:values['unit']=PROVIDERS[key]
    row=s.get(ProviderConfig,key)
    if row:
        if row.unit!=values['unit'] and s.scalar(select(func.count()).select_from(UsageEvent).where(UsageEvent.provider==key)):
            raise HTTPException(409,'Cannot change units with recorded usage')
        for k,v in values.items():setattr(row,k,v)
    else:s.add(ProviderConfig(key=key,**values))
    _audit(s,a,'api_provider_configuration_saved',key);s.commit()

@router.put('/providers/{key}')
def edit(key:str,data:Config,a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    if not s.get(ProviderConfig,key):raise HTTPException(404,'Provider not found')
    save(s,key,data,a);return {'ok':True}

@router.get('/usage')
def usage(provider:str='',hours:int=Query(24,ge=1,le=744),a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    start=(datetime.now(timezone.utc)-timedelta(hours=hours)).isoformat()
    filters=[UsageEvent.occurred_at>=start]
    if provider:
        if provider not in provider_units(s):raise HTTPException(404,'Provider not found')
        filters.append(UsageEvent.provider==provider)
    count=func.count(UsageEvent.id)
    failed=func.sum(case((UsageEvent.outcome=='failed',1),else_=0))
    delivered=func.sum(case((UsageEvent.outcome=='delivered',1),else_=0))
    accepted=func.sum(case((UsageEvent.outcome=='accepted',1),else_=0))
    rows=s.execute(select(UsageEvent.provider,count,failed,accepted,delivered,func.avg(UsageTiming.latency_ms),func.max(UsageEvent.occurred_at)).outerjoin(UsageTiming,UsageTiming.usage_id==UsageEvent.id).where(*filters).group_by(UsageEvent.provider)).all()
    bucket=func.substr(UsageEvent.occurred_at,1,13 if hours<=48 else 10)
    series=s.execute(select(bucket,UsageEvent.provider,count,failed).where(*filters).group_by(bucket,UsageEvent.provider).order_by(bucket)).all()
    ops=s.execute(select(UsageEvent.provider,UsageEvent.operation,count,failed).where(*filters).group_by(UsageEvent.provider,UsageEvent.operation).order_by(count.desc()).limit(100)).all()
    return dict(as_of=datetime.now(timezone.utc).isoformat(),hours=hours,providers=[dict(provider=p,requests=n,failed=f,accepted=ac,delivered=d,average_latency_ms=round(lat,1) if lat is not None else None,last_request=t) for p,n,f,ac,d,lat,t in rows],series=[dict(bucket=b,provider=p,requests=n,failed=f) for b,p,n,f in series],operations=[dict(provider=p,operation=o,requests=n,failed=f) for p,o,n,f in ops])

@router.get('/activity')
def activity(provider:str='',offset:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=100),a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    q=select(UsageEvent,UsageTiming.latency_ms).outerjoin(UsageTiming,UsageTiming.usage_id==UsageEvent.id)
    if provider:q=q.where(UsageEvent.provider==provider)
    return [dict(id=e.id,at=e.occurred_at,provider=e.provider,operation=e.operation,outcome=e.outcome,units=e.units,retry=e.retry,latency_ms=lat,user_id=e.user_id,tenant_id=e.tenant_id,property_id=e.property_id) for e,lat in s.execute(q.order_by(UsageEvent.id.desc()).offset(offset).limit(limit))]


@router.post('/providers/{key}/check')
def check_provider(key:str,a:AdminUser=Depends(_requires_admin),s:Session=Depends(db)):
    import base64, re, urllib.request, urllib.error
    from phone_auth import limit
    entry=next((p for p in catalog(s) if p['key']==key),None)
    if entry is None:raise HTTPException(404,'Provider not found')
    limit(s,f'provider-check:{a.id}:{key}',3,60)
    if entry['integration']!='configured':return {'status':'not_configured','message':'No configured transport was detected.'}
    if key=='resend':
        url='https://api.resend.com/domains';headers={'Authorization':'Bearer '+os.environ['RESEND_API_KEY']}
    elif key=='twilio':
        sid=os.environ['TWILIO_ACCOUNT_SID']
        if not re.fullmatch(r'AC[0-9a-fA-F]{32}',sid):return {'status':'invalid_config','message':'Check the Twilio account identifier.'}
        url=f'https://api.twilio.com/2010-04-01/Accounts/{sid}.json';headers={'Authorization':'Basic '+base64.b64encode((sid+':'+os.environ['TWILIO_AUTH_TOKEN']).encode()).decode()}
    else:return {'status':'configuration_only','message':'Configuration detected. No safe read-only connection probe is implemented for this transport.'}
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    started=__import__('time').monotonic()
    try:
        with urllib.request.build_opener(NoRedirect()).open(urllib.request.Request(url,headers=headers),timeout=8) as response:
            result={'status':'reachable','http_status':response.status,'message':'Read-only provider check succeeded.'}
    except urllib.error.HTTPError as e:
        result={'status':'rejected','http_status':e.code,'message':'Provider rejected this probe. A restricted API key may not allow this read-only endpoint.'}
    except (OSError,ValueError):
        result={'status':'unreachable','message':'Provider connection could not be established.'}
    result['latency_ms']=round((__import__('time').monotonic()-started)*1000)
    _audit(s,a,'api_provider_connection_check',key);s.commit();return result

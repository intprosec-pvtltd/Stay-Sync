"""Run in a new isolated test database; no real provider calls."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from test_platform_operations import actors, call, COSTS
from main import SessionLocal
from api_usage import ProviderConfig, UsageEvent, ProviderRate, ProviderInvoice, record
from short_stay import Switch, enabled

M='/api/platform/api-management'
S='/api/platform/short-stay'


def test_manual_registry_and_preserved_telemetry(actors):
    client,(admin,_,owner,_),_,_=actors
    month=datetime.now(timezone.utc).strftime('%Y-%m')
    # A fresh installation has no provider cards or empty cost rows.
    assert call(client,admin,'GET',M+'/providers').json()==[]
    assert call(client,admin,'GET',f'{COSTS}/{month}').json()['providers']==[]
    call(client,owner,'GET',M+'/providers',401)
    # Pre-registration usage and financial records remain available, without a provider card.
    record('resend','qa_mail','accepted',units=2,latency_ms=100)
    call(client,admin,'PUT',f'{COSTS}/{month}/rates/resend',json={'unit_micros':1000000,'free_units':0})
    call(client,admin,'PUT',f'{COSTS}/{month}/invoices/resend',json={'reference':'QA invoice','billed_micros':2000000})
    assert call(client,admin,'GET',M+'/providers').json()==[]
    assert call(client,admin,'GET',M+'/usage?provider=resend').json()['providers'][0]['requests']==1
    report=call(client,admin,'GET',f'{COSTS}/{month}').json()
    assert len(report['providers'])==1 and report['providers'][0]['provider']=='resend'
    assert report['estimated_micros']==2000000 and report['billed_micros']==2000000
    assert len(call(client,admin,'GET',M+'/activity?provider=resend').json())==1
    # A previously hardcoded key is now available for manual creation.
    config={'key':'resend','name':'My email provider','category':'Email','unit':'request'}
    call(client,owner,'POST',M+'/providers',401,json=config)
    call(client,admin,'POST',M+'/providers',201,json=config)
    call(client,admin,'POST',M+'/providers',409,json=config)
    providers=call(client,admin,'GET',M+'/providers').json()
    assert len(providers)==1 and providers[0]['key']=='resend' and providers[0]['unit']=='email'
    call(client,admin,'PUT',M+'/providers/google_maps',404,json={k:v for k,v in config.items() if k!='key'})
    call(client,admin,'PUT',M+'/providers/resend',json={**config,'archived':True})
    assert call(client,admin,'GET',M+'/providers').json()[0]['archived'] is True
    assert call(client,admin,'GET',f'{COSTS}/{month}').json()['estimated_micros']==2000000
    with SessionLocal() as db:
        assert db.get(ProviderConfig,'resend') is not None
        assert db.scalar(select(UsageEvent).where(UsageEvent.provider=='resend')) is not None
        assert db.get(ProviderRate,(month,'resend')) is not None
        assert db.get(ProviderInvoice,(month,'resend')) is not None


def test_short_stay_always_enabled_and_legacy_switch_ignored(actors):
    client,(admin,_,owner,_),_,_=actors
    with SessionLocal.begin() as db:
        assert enabled(db) is True
        assert db.get(Switch,1) is None
        db.add(Switch(id=1,enabled=False))
    assert call(client,admin,'GET',S).json()['enabled'] is True
    assert call(client,owner,'GET','/api/v3/short-stay/rooms').json()['platform_enabled'] is True
    call(client,owner,'PUT',S+'/settings',401,json={'enabled':False})
    call(client,admin,'PUT',S+'/settings',409,json={'enabled':False})
    assert call(client,admin,'PUT',S+'/settings',json={'enabled':True}).json()=={'enabled':True}
    assert call(client,admin,'GET',S).json()['enabled'] is True

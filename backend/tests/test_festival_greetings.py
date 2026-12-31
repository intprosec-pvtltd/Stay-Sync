"""Festival-only regression checks. All FCM calls use a fake transport."""
from datetime import datetime, timedelta
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from main import app, SessionLocal, User, Tenant
from v3_api import Document, Alert, meta, notification_rows
from platform_api import PlatformUserAccess
from push_notifications import PushDevice, PushJob, PushPermission, PushDelivery
from festival_greetings import (
    CALENDAR, IST, EventInput, FestivalSettings, FestivalEvent, seed, run_once,
    process_push, save_event, festival_alert_ids, marker_key, window
)
from test_release_6041 import person

MIDNIGHT = datetime(2027,1,1,0,0,tzinfo=IST)
KEY = "new-year-2027"

def test_calendar_integrity():
    assert len(CALENDAR)>=30
    assert len({r[0] for r in CALENDAR})==len(CALENDAR)
    for slug, day, title, confirmed, messages in CALENDAR:
        EventInput(key=slug+"-2027",day=day,local_time="08:00",title=title,
                   messages=messages,confirmed=confirmed,enabled=confirmed)
    with pytest.raises(ValueError):
        EventInput(key="new-year-2027",day="2027-01-01",local_time="00:00",
                   title="New Year",messages=["Same"]*5,enabled=True,confirmed=True)
    with pytest.raises(ValueError):
        EventInput(key="new-year-2028",day="2027-01-01",local_time="00:00",
                   title="New Year",messages=list("abcde"),enabled=True,confirmed=True)

def test_admin_guard():
    client = TestClient(app)
    assert client.get("/api/platform/festival-greetings").status_code==401
    assert client.put("/api/platform/festival-greetings/settings",json={"enabled":True}).status_code==401
    assert client.put("/api/platform/festival-greetings/events",json={}).status_code in (401,422)

def test_midnight_scheduler_and_delivery(monkeypatch):
    monkeypatch.setenv("PUSH_ENABLED","1")
    monkeypatch.setenv("FESTIVAL_GREETINGS_ENABLED","1")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS","qa-fake-not-a-real-key.json")
    with SessionLocal() as s:
        seed(s)
        assert not s.get(FestivalSettings,1).enabled
        event=s.get(FestivalEvent,KEY)
        assert event.local_time=="00:00" and event.enabled
        assert not window(event,MIDNIGHT-timedelta(seconds=1))
        assert window(event,MIDNIGHT)
        assert not window(event,MIDNIGHT+timedelta(hours=6))
        t=Tenant(name="Festival QA PG");other=Tenant(name="Festival Other PG");s.add_all([t,other]);s.flush()
        users=[person(s,t,"owner"),person(s,t,"resident"),person(s,t,"resident"),person(s,other,"resident"),person(s,other,"resident")]
        s.flush()
        ids=[u.id for u in users]
        s.add(PlatformUserAccess(user_id=ids[2],is_active=0))
        s.add(PushPermission(user_id=ids[3],status="denied",updated_at=MIDNIGHT.isoformat()))
        for i,u in enumerate(users):
            if i==4:continue
            s.add(PushDevice(tenant_id=u.tenant_id,user_id=u.id,token="test-token-"+str(u.id)+"x"*40,updated_at="2026-12-30T00:00:00+00:00"))
        s.add(PushDevice(tenant_id=t.id,user_id=ids[0],token="newest-token-"+"x"*40,updated_at="2026-12-31T00:00:00+00:00"))
        s.commit()
    assert run_once(MIDNIGHT)==0
    with SessionLocal() as s:
        s.get(FestivalSettings,1).enabled=1;s.commit()
    assert run_once(MIDNIGHT-timedelta(seconds=1))==0
    # Independent worker transactions serialize through the durable settings lock.
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(lambda _:run_once(MIDNIGHT),range(2)))>=4
    assert run_once(MIDNIGHT)==0
    with SessionLocal() as s:
        event=s.get(FestivalEvent,KEY)
        assert event.completed_at
        markers=[]
        for i,uid in enumerate(ids):
            u=s.get(User,uid);d=s.scalar(select(Document).where(Document.tenant_id==u.tenant_id,
                                                  Document.kind=="festival_delivery",Document.key==marker_key(uid,KEY)))
            if i==2:
                assert d is None;continue
            assert d
            a=s.get(Alert,d.payload["alert_id"])
            assert a.tenant_id==u.tenant_id and a.user_id==uid
            assert a.body==event.messages[d.payload["choice"]]
            assert a.destination=="announcements"
            assert a.id in festival_alert_ids(s,u)
            assert meta(s,u.tenant_id,"alert_meta",a.id)["festival_event"]==KEY
            assert a.id in {r["id"] for r in notification_rows(s,u)}
            markers.append((i,uid,a.id))
        # Five variations remain unchanged if the process restarts.
        seed(s)
        assert s.get(FestivalEvent,KEY).completed_at
        from firebase_admin import messaging
        transport=Mock(wraps=messaging)
        transport.send.return_value="fake-fcm-id"
        for i,uid,aid in markers:
            a=s.get(Alert,aid);job=s.scalar(select(PushJob).where(PushJob.alert_id==aid))
            if i==1:
                transport.send.side_effect=TimeoutError("ambiguous")
            else:
                transport.send.side_effect=None
            process_push(s,job,a,transport,KEY,MIDNIGHT)
            s.commit()
            process_push(s,job,a,transport,KEY,MIDNIGHT)
            s.commit()
        assert transport.send.call_count==2
        assert s.scalar(select(func.count()).select_from(PushDelivery).where(PushDelivery.alert_id==markers[0][2]))==1
        assert transport.Message.call_args_list[0].kwargs["token"].startswith("newest-token-")
        expected={0:"accepted",1:"unknown",3:"skipped",4:"skipped"}
        for i,uid,aid in markers:
            a=s.get(Alert,aid)
            assert meta(s,a.tenant_id,"festival_delivery",marker_key(uid,KEY))["state"]==expected[i]
        # Existing admin authentication and billing/deletion policies stay separate.
        from account_deletion import review
        blocked,_,_=review(s,s.get(User,ids[4]))
        assert "comein_v3_alerts" not in blocked
        event=s.get(FestivalEvent,KEY)
        fake=SimpleNamespace(id=1)
        data=EventInput(key=KEY,day=event.day,local_time="01:00",title=event.title,
                        confirmed=True,enabled=True,messages=event.messages)
        with pytest.raises(HTTPException) as e:save_event(data,fake,s)
        assert e.value.status_code==409
        s.rollback()
    with SessionLocal() as s:
        # Verify no implicit activation of tentative dates.
        assert not s.get(FestivalEvent,"eid-fitr-2027").confirmed
        s.get(FestivalSettings,1).enabled=0;s.commit()
    assert run_once(MIDNIGHT)==0

def test_authenticated_admin_controls(monkeypatch):
    from main import passwords
    from platform_api import AdminUser
    with SessionLocal() as s:
        seed(s)
        s.add(AdminUser(email="festival-admin@example.test",name="Festival QA",
                        password_hash=passwords.hash("Festival-QA-Password-2027!"),is_active=1))
        s.commit()
    c=TestClient(app)
    token=c.post("/api/platform/auth/login",json={"email":"festival-admin@example.test","password":"Festival-QA-Password-2027!"}).json()["access_token"]
    auth={"Authorization":"Bearer "+token}
    url="/api/platform/festival-greetings"
    data=c.get(url,headers=auth).json()
    assert not data["enabled"] and len(data["events"])>=30
    monkeypatch.setenv("FESTIVAL_GREETINGS_ENABLED","0")
    assert c.put(url+"/settings",headers=auth,json={"enabled":True}).status_code==409
    event=dict(key="regional-occasion-2028",day="2028-07-01",local_time="08:30",title="Regional celebration",
               messages=["Peace","Hope","Joy","Harmony","Kindness"],confirmed=False,enabled=True)
    assert c.put(url+"/events",headers=auth,json=event).status_code==422
    event["confirmed"]=True
    assert c.put(url+"/events",headers=auth,json=event).status_code==200
    assert any(e["key"]==event["key"] for e in c.get(url,headers=auth).json()["events"])
    monkeypatch.setenv("FESTIVAL_GREETINGS_ENABLED","1")
    monkeypatch.setenv("PUSH_ENABLED","1")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS","qa-only.json")
    assert c.put(url+"/settings",headers=auth,json={"enabled":True}).json()["enabled"]
    assert c.put(url+"/settings",headers=auth,json={"enabled":False}).json()=={"enabled":False}

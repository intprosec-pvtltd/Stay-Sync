"""One daily 06:00 IST reminder for owners missing today's/tomorrow's menus or polls.

Run inside the API process; tenant-level write locks and persistent daily markers
prevent duplicates after restart or with multiple processes. Catch-up 06–08 IST.
"""
import logging, os, threading, time
from datetime import datetime, timedelta
from sqlalchemy import select
from main import Tenant, User, SessionLocal, _platform_user_enabled
from v3_api import Document, property_rows, meal_rows, meta, put, alert, now
from meal_polls import IST, scheduled_menu

log=logging.getLogger('staysync.meal_reminders')
MEALS=('breakfast','lunch','dinner')

def pending(s,owner,day):
    properties=[p for p in property_rows(s,owner) if not p.get('archived')]
    days=(day.isoformat(),(day+timedelta(days=1)).isoformat())
    slots=[(p['id'],d,m) for p in properties for d in days for m in MEALS]
    if not slots:return []
    keys=[f'{pid}:{d}:{m}' for pid,d,m in slots]
    existing=set(s.scalars(select(Document.key).where(
        Document.tenant_id==owner.tenant_id,Document.kind=='meal_poll',Document.key.in_(keys))))
    menus=meal_rows(s,owner)
    return [(pid,d,m,poll_missing,menu_missing)
            for pid,d,m in slots
            for poll_missing,menu_missing in [(
                f'{pid}:{d}:{m}' not in existing,
                not bool(scheduled_menu(s,owner,pid,d,m,rows=menus)))]
            if poll_missing or menu_missing]

def missing(s,owner,day):
    # Keep the existing helper contract: one entry per incomplete meal slot.
    return [(pid,d,m) for pid,d,m,_,_ in pending(s,owner,day)]

def run_once(moment=None):
    moment=(moment or datetime.now(IST)).astimezone(IST)
    if not 6<=moment.hour<8:return 0
    count=0
    with SessionLocal() as s:
        tenants=list(s.scalars(select(Tenant.id)))
        for tid in tenants:
            s.get(Tenant,tid,with_for_update=True)
            owners=s.scalars(select(User).where(User.tenant_id==tid,User.role=='owner').order_by(User.id)).all()
            for owner in owners:
                if not _platform_user_enabled(s,owner.id):continue
                key=f'{owner.id}:{moment.date().isoformat()}'
                if meta(s,tid,'owner_meal_reminder',key):continue
                remaining=pending(s,owner,moment.date())
                if not remaining:continue
                def counts(day):
                    rows=[r for r in remaining if r[1]==day.isoformat()]
                    polls=sum(r[3] for r in rows)
                    menus=sum(r[4] for r in rows)
                    return f"{polls} {'poll' if polls==1 else 'polls'}, {menus} {'menu' if menus==1 else 'menus'}"
                a=alert(s,owner,"Time to plan today's meals!",
                    f'6:00 AM IST • Pending today: {counts(moment.date())}. Tomorrow: {counts(moment.date()+timedelta(days=1))}. Publish your food menu and meal polls.',
                    'mealPolls',user_id=owner.id,audience='owner')
                put(s,tid,'alert_meta',a.id,{'created_by':owner.id,'owner_meal_reminder':True,'reminder_day':moment.date().isoformat()})
                put(s,tid,'owner_meal_reminder',key,{'alert_id':a.id,'at':now().timestamp()})
                count+=1
            s.commit()
    return count

def still_needed(s,owner,md):
    # Suppress late push retries after publication, or after the reminder date.
    day=datetime.now(IST).date()
    return md.get('reminder_day')==day.isoformat() and bool(missing(s,owner,day))

_started=False
def start_worker():
    global _started
    if _started or os.getenv('PUSH_ENABLED')!='1' or os.getenv('OWNER_MEAL_REMINDERS_ENABLED','1')!='1':return
    _started=True
    def work():
        while True:
            try:run_once()
            except Exception:log.warning('Owner meal reminder pass deferred')
            time.sleep(60)
    threading.Thread(target=work,name='OwnerMealReminders',daemon=True).start()

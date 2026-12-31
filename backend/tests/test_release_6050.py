"""Food-menu / poll reminder tests run with isolated QA databases only."""
from datetime import datetime, timedelta
from sqlalchemy import select
from main import SessionLocal, Tenant
from test_release_6041 import person
from v3_api import Alert, Document, meta, put
from v2_api import Meal
from meal_polls import IST, scheduled_menu, out
from owner_meal_reminders import MEALS, pending, run_once, still_needed


def test_combined_reminder_owner_only_and_deduplicated():
    day=datetime.now(IST).date()
    next_day=day+timedelta(days=1)
    moment=datetime.combine(day,datetime.min.time(),IST).replace(hour=6)
    with SessionLocal() as s:
        t=Tenant(name='6050 menu QA')
        complete=Tenant(name='6050 complete QA')
        s.add_all([t,complete]);s.flush()
        owner=person(s,t,'owner')
        person(s,t,'resident')
        person(s,t,'manager')
        done=person(s,complete,'owner')
        oid=owner.id;tid=t.id
        # Property 0 is active. Archived and deleted properties cannot
        # create a reminder; unrelated tenant records cannot resolve it.
        put(s,tid,'property',7,{'name':'Archived PG','archived':True})
        for d in (day,next_day):
            for meal in MEALS:
                for tenant in (t,complete):
                    put(s,tenant.id,'meal_poll',f'0:{d.isoformat()}:{meal}',{
                        'property_id':0,'day':d.isoformat(),'meal':meal,
                        'menu':'','closes_at':moment.isoformat(),'votes':{}})
            s.add(Meal(tenant_id=complete.id,day=d.isoformat(),breakfast='Idli',lunch='Rice',dinner='Roti'))
        # Recurring weekday menu counts; leave tomorrow dinner empty.
        s.add(Meal(tenant_id=tid,day=day.strftime('%A'),breakfast='Idli',lunch='Rice',dinner='Roti'))
        tomorrow=Meal(tenant_id=tid,day=next_day.isoformat(),breakfast='Dosa',lunch='Rice',dinner='  ')
        s.add(tomorrow);s.commit()
        assert pending(s,owner,day)==[(0,next_day.isoformat(),'dinner',False,True)]
        assert not pending(s,done,day)
        assert run_once(moment.replace(hour=5))==0
        run_once(moment);assert run_once(moment)==0
        s.expire_all()
        alerts=s.scalars(select(Alert).where(Alert.tenant_id==tid,Alert.destination=='mealPolls')).all()
        assert len(alerts)==1 and alerts[0].user_id==oid and alerts[0].audience=='owner'
        assert alerts[0].title=="Time to plan today's meals!"
        assert '6:00 AM IST' in alerts[0].body and 'Tomorrow: 0 polls, 1 menu' in alerts[0].body
        assert s.scalar(select(Alert).where(Alert.user_id==done.id,Alert.destination=='mealPolls')) is None
        marker=meta(s,tid,'owner_meal_reminder',f'{oid}:{day.isoformat()}')
        md=meta(s,tid,'alert_meta',marker['alert_id'])
        assert still_needed(s,owner,md)
        assert not still_needed(s,owner,dict(md,reminder_day=(day-timedelta(days=1)).isoformat()))
        tomorrow.dinner='Chapati';s.commit()
        assert not pending(s,owner,day)
        assert not still_needed(s,owner,md)
        # A temporarily empty poll menu picks up a menu published later.
        poll=s.scalar(select(Document).where(Document.tenant_id==tid,Document.kind=='meal_poll',
            Document.key==f'0:{next_day.isoformat()}:dinner'))
        assert out(s,owner,poll,people=set())['menu']=='Chapati'
        # A missing poll on its own still needs a reminder, without duplicate push today.
        s.delete(poll);s.commit()
        assert pending(s,owner,day)==[(0,next_day.isoformat(),'dinner',True,False)]
        assert run_once(moment)==0


def test_date_specific_menu_has_priority_and_is_property_scoped():
    day='2027-01-01' # Friday
    rows=[
        {'property_id':0,'day':'Friday','breakfast':'Idli','lunch':'Rice'},
        {'property_id':0,'day':day,'breakfast':'Dosa','lunch':' '},
        {'property_id':9,'day':day,'lunch':'Not for this PG'},
    ]
    assert scheduled_menu(None,None,0,day,'breakfast',rows=rows)=='Dosa'
    assert scheduled_menu(None,None,0,day,'lunch',rows=rows)==''
    assert scheduled_menu(None,None,9,day,'lunch',rows=rows)=='Not for this PG'
    assert scheduled_menu(None,None,12,day,'lunch',rows=rows)==''

"""Dependency-free tests of actual live intent, date scope and aggregate math."""
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import copilot_operations as op
DAY=date(2026,12,26)
PROPS=[{'id':0,'name':'Sunrise PG'},{'id':91,'name':'Garden House'}]
DATA={
    'people':[
        {'id':1,'role':'resident','property_id':0,'room':'101','active':True},
        {'id':2,'role':'resident','property_id':0,'room':'101','active':False},
        {'id':3,'role':'resident','property_id':91,'room':'101','active':True},
        {'id':4,'role':'resident','property_id':91,'room':'','active':True},
        {'id':5,'role':'former_resident','property_id':-1,'room':'','active':True},
        {'id':6,'role':'resident','property_id':-1,'room':'','active':True},
    ],
    'rooms':[
        {'id':1,'property_id':0,'name':'101','beds':4},
        {'id':2,'property_id':0,'name':'102','beds':2},
        {'id':3,'property_id':91,'name':'101','beds':3},
        {'id':4,'property_id':91,'name':'103','beds':6},
    ],
    'dedicated':{4},
    'invoices':[{'resident_id':1,'period':'2026-12','amount':Decimal('1000.00'),'paid':Decimal('600.00')}],
    'expenses':[{'property_id':0,'period':'2026-12','category':'Electricity','amount':Decimal('120.50')}],
    'complaints':[{'property_id':0,'status':'submitted'},{'property_id':91,'status':'resolved'}],
    'short_stay':[{'property_id':91,'arrival':'2026-12-26','departure':'2026-12-28','status':'approved','guests':1}],
}
def plan(q,h=()):return op.plan_question(q,PROPS,DAY,h)
def answer(q):return op.render_answer(DATA,plan(q),PROPS,DAY)
assert plan('how many room are empty')['metrics']==['inventory']
assert plan('number of rooms in my PG')['metrics']==['inventory']
assert 'residents' in plan('how many people in my pg')['metrics']
assert 'Completely empty monthly rooms: 1' in answer('how many room are empty')
assert '6 vacant, 9 total' in answer('how many room are empty')
assert '3 occupied' in answer('how many room are empty')
assert 'Active residents: 3' in answer('how many resident in the pg')
assert 'not assigned to an active PG: 1' in answer('how many resident in the pg')
assert 'Active residents: 2' in answer('how many residents in Garden House')
assert '0 vacant' not in answer('vacant rooms in Garden House')
assert plan('show expenses in Sunrise PG last month')['start']=='2026-11-01'
assert plan('rent for 2026-11')['start']=='2026-11-01'
assert plan('expenses in 2026-12-01')['start']=='2026-12-01'
assert 'monthly' in answer('expense report today').lower() or 'month' in answer('expense report today').lower()
assert '₹120.50' in answer('expense report')
assert '₹400.00' in answer('how much rent is pending')
assert '₹479.50' in answer('net cash flow this month')
assert '1 unresolved' in answer('how many complaints are unresolved')
assert '1 approved' in answer('short stay bookings today')
assert plan('how to create a room') is None and plan('how can I pay rent today') is None
assert plan('how to find complent room details?') is None
last=plan('how many residents in Garden House')
assert plan('and vacant beds?', [{'live_plan':last}])['property_id']==91
assert plan('what about first PG?', [{'live_plan':last}])['property_id']==0
assert plan('what about all properties?', [{'live_plan':last}])['property_id'] is None
assert plan('show expenses this month', [{'live_plan':last}])['property_id']==91
assert plan('compare occupancy across PGs')['compare']
for q in ('how many residents in Unknown PG','how many rooms at Unknown House','rooms in third PG'):
    try:plan(q)
    except ValueError:pass
    else:raise AssertionError(q)
assert op.validate_plan({'metrics':['SELECT * FROM users'],'property_id':0}) is None
# No DB access even if a resident asks for totals.
res=op.operational_answer(None,SimpleNamespace(role='resident',tenant_id=1),'how many rooms are empty',[],330)
assert res['local_only'] and 'owner only' in res['answer']
# Call actual orchestration against a stub aggregate repository. No model is involved.
old_props,old_data=op.load_properties,op.load_snapshot
calls=[]
try:
    op.load_properties=lambda s,t: calls.append(t) or PROPS
    op.load_snapshot=lambda s,t,p,d: calls.append((t,p)) or DATA
    r=op.operational_answer(None,SimpleNamespace(role='owner',tenant_id=123),'how many rooms are vacant',[],330)
    assert r['mode']=='operations' and r['local_only'] and calls[0]==123 and calls[1][0]==123
    assert '6 vacant' in r['answer']
finally:
    op.load_properties,op.load_snapshot=old_props,old_data
print('PASS: operational intent, property and date scope, vacancy/active counts, expense/rent/complaint/short-stay aggregates, follow-up and owner-only gate.')

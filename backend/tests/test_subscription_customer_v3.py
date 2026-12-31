from fastapi import FastAPI
from fastapi.testclient import TestClient
from staysync_subscriptions import BillingStore,create_router
from test_direct_upi import config,profile

def setup(tmp_path,count=0):
    store=BillingStore(str(tmp_path/'billing.db'),str(tmp_path/'media'))
    app=FastAPI();app.include_router(create_router(store,lambda:{'role':'owner','id':'1','owner_id':'1'},lambda owner:(100,count),entitlement_provider=lambda owner:{'status':'pending','trial_days':15}))
    return store,TestClient(app)

def test_zero_count_catalog(tmp_path):
    store,c=setup(tmp_path);d=c.get('/api/owner-subscriptions/me').json()
    assert d['billable_residents']==0 and d['billable_users']==1 and d['estimate']['amount_cents']==3422
    assert d['plans'][0]['rate_cents']==4900 and len(d['plans'])==4
    assert d['plans'][0]['features']==d['plans'][3]['features']
    assert d['entitlement']['status']=='pending'
    assert c.post('/api/owner-subscriptions/me/invoice/'+d['current_period']).status_code==400
    assert not store.invoices('1')

def test_missing_profile_tax_quote_and_price_guard(tmp_path):
    store,c=setup(tmp_path,45);store.save_setting('admin','tax',config())
    prefix='/api/owner-subscriptions/me';d=c.get(prefix).json();period=d['current_period']
    assert d['estimate']['profile_required'] and d['estimate']['amount_cents']==46*3422
    assert c.post(prefix+'/billing-profile',json={'name':'','address':'','state':''}).status_code==422
    assert c.post(prefix+'/invoice/'+period).status_code==400
    assert not store.invoices('1')
    assert c.post(prefix+'/billing-profile',json=profile()).status_code==200
    q=c.get(prefix+'/quote?months=3').json();assert q['amount_cents']==472236
    assert c.post(prefix+'/invoice/'+period+'?months=3&expected_amount_cents=1').status_code==400
    assert not store.invoices('1')
    path=prefix+'/invoice/'+period+'?months=3&expected_amount_cents='+str(q['amount_cents'])
    inv=c.post(path);assert inv.status_code==200,inv.text
    assert c.post(path).json()['id']==inv.json()['id']
    assert c.post(prefix+'/invoice/'+period+'?months=1&expected_amount_cents=472236').status_code==400
    assert len(store.invoices('1'))==1
    snap=store.invoices('1')[0]['tax_snapshot'];assert snap['gst_cents']==72036 and snap['months']==3

def test_catalog_admin_rate_and_custom_owner_isolation(tmp_path):
    store,c=setup(tmp_path,501)
    assert not c.get('/api/owner-subscriptions/me').json()['estimate']['custom_required']
    store.save_setting('admin','slabs',[{'max':60,'rate':2500},{'max':150,'rate':2200},{'max':250,'rate':1900},{'max':500,'rate':1600}]);store.save_setting('admin','custom:1',1400)
    d=c.get('/api/owner-subscriptions/me').json()
    assert d['plans'][0]['rate_cents']==4900 and d['plans'][-1]['rate_cents']==2300
    assert d['estimate']['amount_cents']==(501*2300+2900)*118//100 and store.plan_catalog('2')[-1]['rate_cents']==2300

import ast,sys,tempfile,os,json
from pathlib import Path
root=Path(__file__).resolve().parents[1]/'backend'
sys.path.insert(0,str(root))
import direct_upi
def subset(name, select):
    path=root/name
    tree=ast.parse(path.read_text())
    nodes=[n for n in tree.body if select(n)]
    env={'__file__':str(path)}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),env)
    return env
def import_ok(n,skip):
    if isinstance(n,ast.Import):return all(a.name.split('.')[0] not in skip for a in n.names)
    if isinstance(n,ast.ImportFrom):return n.module.split('.')[0] not in skip
    return False
skip={'sqlalchemy','main','phone_auth','jwt'}
bill=subset('staysync_subscriptions.py',lambda n: import_ok(n,skip) or isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in {'MAX_IMAGE_BYTES','MAX_QR_BYTES','FIXED_OWNER_RATE_CENTS','FIXED_RESIDENT_RATE_CENTS','GST_BASIS_POINTS'} or isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in {'calculate_invoice','utcnow','cents','rupees','detected_image','BillingStore'})
def gstin(state='29'):
    prefix=state+'ABCDE1234F1Z';chars='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    total=sum(v//36+v%36 for i,c in enumerate(prefix) for v in [chars.index(c)*(1 if i%2==0 else 2)])
    return prefix+chars[(36-total%36)%36]
with tempfile.TemporaryDirectory() as d:
    store=bill['BillingStore'](d+'/billing.db',d+'/media')
    assert store.quote('1',0,1)['amount_cents']==3422
    assert store.quote('1',1,1)['amount_cents']==6844
    assert store.quote('1',501,2,months=3)['amount_cents']==503*3422*3
    try:store.issue_invoice('1','2026-11',0,0,owners=1);raise AssertionError('issued without profile')
    except ValueError:pass
    tax=direct_upi.tax_values(direct_upi.TaxConfig(enabled=True,gstin=gstin(),name='QA Supplier',address='QA test address',state='29',sac='998314'))
    buyer=direct_upi.profile_values(direct_upi.BillingProfile(name='QA buyer',address='QA buyer address',state='29'))
    store.save_setting('qa','tax',tax);store.save_profile('1',buyer)
    i=store.issue_invoice('1','2026-11',2,1,owners=1,expected_amount_cents=6844)
    assert i['amount_cents']==6844 and i['billable_users']==2
    assert store.issue_invoice('1','2026-11',100,20,owners=3)['amount_cents']==6844
    store.save_setting('qa','discount:1',1000)
    assert store.quote('1',1,1)['discount_cents']==580
    assert all(p['rate_cents']==2900 for p in store.plan_catalog('1'))
    # 6034: explicit owner and resident lines and stable combined GST.
    store.save_setting('qa','discount:1',0)
    for term in (1,3,12):
        q=store.quote('1',10,1,months=term)
        assert q['owner_charge_cents']==2900*term
        assert q['resident_charge_cents']==29000*term
        assert q['subtotal_cents']==31900*term
        assert q['gst_cents']==5742*term
        assert q['amount_cents']==37642*term
    store.save_setting('qa','discount:1',10)
    q=store.quote('1',1,1)
    assert q['discount_cents']==6 and q['subtotal_cents']==5794
    assert q['gst_cents']==1043 and q['cgst_cents']+q['sgst_cents']==1043
    assert q['amount_cents']==6837
    store.save_setting('qa','discount:1',0)
    invoice=store.issue_invoice('1','2026-12',20,10,owners=1,expected_amount_cents=37642)
    snap=store.snapshot(invoice['id'])
    assert snap['owner_charge_cents']==2900 and snap['resident_charge_cents']==29000
    assert snap['gst_cents']==5742 and invoice['amount_cents']==37642
    import base64,io,csv
    pdf=direct_upi.pdf_document(snap['invoice_number'],invoice['created_at'],'QA subscription',snap,invoice['status'])
    raw=base64.b64decode(pdf['data']);assert raw.startswith(b'%PDF')
    try:
        from pypdf import PdfReader
    except ImportError:
        pass
    else:
        contents=' '.join(p.extract_text() for p in PdfReader(io.BytesIO(raw)).pages)
        assert 'Owners (1 x 29.00 x 1 mo.)' in contents
        assert 'Residents (10 x 29.00 x 1 mo.)' in contents
        assert '376.42' in contents
    report=direct_upi.csv_report([snap,{'invoice_number':'legacy','amount_cents':2900}])
    rows=list(csv.DictReader(io.StringIO(base64.b64decode(report['data']).decode())))
    assert rows[0]['owner_charge_cents']=='2900' and rows[0]['resident_charge_cents']=='29000'
    assert rows[1]['owner_charge_cents']==rows[1]['resident_charge_cents']==''
    print('PASS: split billing for all periods, exact discounted GST, immutable PDF and CSV line items')
print('PASS: fixed billing, owner-only quote, scale/term, GST profile gate, immutable ledger, authorized discount')
funcs={'model_api','urlopen','model_config','tokens','retrieve','_follow_up','contextual_docs','_sources','_local_help','calendar_answer','grounded_answer','_NoRedirect'}
ai=subset('copilot.py',lambda n:import_ok(n,skip) or isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id not in {'router'} or isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in funcs)
for q,role in [('How can I pay rent?','resident'),('today day','owner'),('How to find complent room details?','owner'),('GST subscription pricing','owner'),('What is the capital of India?','owner'),('Residents','owner')]:
    print(q, [v['title'] for v in ai['retrieve'](q,role)])
assert ai['retrieve']('today day','owner')==[]
assert ai['retrieve']('What is the capital of India?','owner')==[]
assert any(d['route']=='complaints' for d in ai['retrieve']('How to find complent room details?','owner'))
assert any(d['route']=='ownerSubscription' for d in ai['retrieve']('GST subscription pricing','owner'))
assert any(d['route']=='rent' for d in ai['contextual_docs']('What next?','resident',[{'question':'How can I pay rent?','routes':['rent']}]))
os.environ.update(COPILOT_LLM_URL='https://generativelanguage.googleapis.com/v1beta/openai/chat/completions',COPILOT_LLM_MODEL='gemini-3.5-flash-lite',COPILOT_LLM_KEY='synthetic-qa-key',COPILOT_LLM_MODE='live')
calls=[]
class Response:
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def read(self,*args):return json.dumps({'choices':[{'finish_reason':'stop','message':{'content':'Open Complaints, then check Reported by.'}}]}).encode()
def fake(req,**kw):
    calls.append(json.loads(req.data))
    if len(calls)==1:raise ai['HTTPError'](req.full_url,503,'QA only',{},None)
    return Response()
ai['urlopen']=fake
result=ai['grounded_answer']('How to find complent room details?','owner')
assert result['mode']=='rag' and len(calls)==2
assert calls[-1]['reasoning_effort']=='none' and calls[-1]['max_tokens']==900
assert 'Reported by' in calls[-1]['messages'][0]['content']
print('PASS: typo-tolerant RAG, role scoped, contextual retrieval, Gemini mock retry and output')

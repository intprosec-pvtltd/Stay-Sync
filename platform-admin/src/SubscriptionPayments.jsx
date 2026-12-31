import {confirmAction,promptAction} from './ConfirmDialog.jsx';
import {AdminPaymentSettings,downloadDocument,StatementReview} from './PaymentForms.jsx';
import React,{useEffect,useState} from 'react';
import './subscription-payments.css';
import toast from 'react-hot-toast';

/** Mount only within the EXISTING authenticated platform-admin view. */
export default function SubscriptionPayments({apiBase='http://127.0.0.1:8000',token,refreshKey=0}){
  const [settings,setSettings]=useState(null);
  const [view,setView]=useState('account');
  const [invoices,setInvoices]=useState([]);
  const [payments,setPayments]=useState([]);
  const [error,setError]=useState('');
  const [notice,setNotice]=useState('');
  const [busy,setBusy]=useState(false);
  const root=apiBase.replace(/\/$/,'')+'/api/owner-subscriptions';
  const auth=()=>({'Authorization':`Bearer ${token}`});
  async function request(path,opts={}){
    const res=await fetch(root+path,{...opts,headers:{...auth(),...(opts.headers||{})}});
    if(!res.ok){let detail;try{detail=await res.json()}catch{}throw new Error(detail?.detail||`Request failed (${res.status})`)}
    return res.json();
  }
  async function refresh(){
    setError('');
    try{
      const [s,i,p]=await Promise.all([request('/admin/settings'),request('/admin/invoices'),request('/admin/payments')]);
      setSettings(s);setInvoices(i);setPayments(p);
    }catch(e){setError(e.message);toast.error(e.message)}
  }
  useEffect(()=>{if(token)refresh()},[token,apiBase,refreshKey]);
  async function act(fn){setBusy(true);setError('');setNotice('');try{const result=await fn();const msg=result?.activation?.status==='pending'?'Payment approved. Activation pending; use Retry activation after resolving the error.':'Saved successfully';setNotice(msg);toast.success(msg);await refresh()}catch(e){setError(e.message);toast.error(e.message)}finally{setBusy(false)}}
  const currency=v=>'₹'+(Number(v||0)/100).toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
  const pendingPayments=payments.filter(p=>p.status==='pending');
  const reviewedPayments=payments.filter(p=>p.status!=='pending');
  return <section className="ss-subscription-admin">
    <header className="ss-head"><div><h2>Subscription payments</h2><p>Receiving account, payment activity and accounting.</p></div></header>
    
    {error&&<p role="alert" className="ss-pay-error">{error}</p>}{notice&&<p role="status" className="ss-pay-notice">{notice}</p>}
    <div className="ss-pay-counters"><div><small>Pending payments</small><strong>{pendingPayments.length}</strong></div><div><small>Verified payments</small><strong>{payments.filter(p=>p.status==='approved').length}</strong></div><div><small>Invoices</small><strong>{invoices.length}</strong></div></div>
    <div className="ss-pay-tabs" aria-label="Subscription payment sections">{[['account','UPI account'],['review','Payments'],['history','Invoices & history'],['finance','Accounting']].map(([key,label])=><button type="button" key={key} aria-pressed={view===key} onClick={()=>setView(key)}>{label}</button>)}</div>
    {(view==='account'||view==='finance')&&settings&&<AdminPaymentSettings mode={view==='finance'?'finance':'account'} upi={settings.upi} tax={settings.tax} slabs={settings.pricing?.slabs} onSave={async(k,v)=>{await request('/admin/'+k,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(v)});await refresh()}} onSlabs={async rates=>{await request('/admin/slabs',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({rates})});await refresh()}} onReport={async()=>downloadDocument(await request('/admin/gst-report'))}/>}
    {view==='finance'&&<StatementReview onMatch={csv_text=>request('/admin/reconcile-statement',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({csv_text})})}/>}
    <div className="ss-pay-section" hidden={view!=='history'}>    <div className="ss-panel"><h3>Owner invoices</h3><p>Invoices issued by the owner-subscription payment system. Active owners and eligible residents determine new invoice totals; historical invoices remain unchanged.</p><div className="ss-scroll"><table><thead><tr><th>Owner ID</th><th>Billing month</th><th>Beds (capacity)</th><th>Residents</th><th>Owners</th><th>Resident charge</th><th>Owner charge</th><th>Discount</th><th>Subtotal</th><th>GST</th><th>Invoice amount</th><th>Payment status</th></tr></thead><tbody>{invoices.map(i=><tr key={i.id}><td>{i.owner_id}</td><td>{i.period}</td><td>{i.beds}</td><td>{i.residents}</td><td>{i.owners||0}</td><td>{i.tax_snapshot?.resident_charge_cents!=null?currency(i.tax_snapshot.resident_charge_cents):"—"}</td><td>{i.tax_snapshot?.owner_charge_cents!=null?currency(i.tax_snapshot.owner_charge_cents):"—"}</td><td>{i.tax_snapshot?.discount_cents!=null?currency(i.tax_snapshot.discount_cents):"—"}</td><td>{currency(i.subtotal_cents||i.amount_cents)}</td><td>{currency(i.gst_cents||0)}</td><td>{currency(i.amount_cents)}</td><td>{i.status}{i.tax_snapshot&&<button type="button" onClick={()=>act(async()=>downloadDocument(await request('/invoice/'+i.id+'/document')))}>Invoice PDF</button>}</td></tr>)}</tbody></table></div>{!invoices.length&&<p>No invoices issued yet.</p>}</div>
    </div><div className="ss-pay-section" hidden={view!=='review'}><div className="ss-panel"><h3>Payments waiting for review ({pendingPayments.length})</h3><p>Confirm receipt in the company bank/UPI account before approving an owner payment. A screenshot alone is not proof that money arrived.</p><div className="ss-scroll"><table><thead><tr><th>Owner</th><th>UTR</th><th>Submitted</th><th>Proof</th><th>Status</th><th>Actions</th></tr></thead><tbody>{pendingPayments.map(p=><tr key={p.id}><td>{p.owner_id}</td><td>{p.utr}<br/>Expected: {currency(invoices.find(i=>i.id===p.invoice_id)?.amount_cents)}</td><td>{p.submitted_at?.slice(0,10)}</td><td>{p.proof_media_type?<button className="ss-alt" type="button" onClick={async()=>{try{const r=await fetch(root+'/admin/payments/'+p.id+'/proof',{headers:auth()});if(!r.ok)throw new Error('Cannot load proof');const blob=await r.blob();const url=URL.createObjectURL(blob);window.open(url,'_blank','noopener');setTimeout(()=>URL.revokeObjectURL(url),60000)}catch(e){toast.error(e.message)}}}>View proof</button>:<span>Reference only</span>}</td><td>{p.status}{p.status==='approved'?' / '+p.activation_status:''}</td><td>{p.status==='approved'&&p.activation_status!=='activated'&&<button type="button" disabled={busy} onClick={()=>act(()=>request('/admin/payments/'+p.id+'/reconcile',{method:'POST'}))}>Retry activation</button>}{p.status==='pending'&&<div className="ss-actions"><button type="button" disabled={busy} onClick={async()=>{const remarks=await promptAction('Verified receipt reference / remarks','')??null;if(remarks!==null&&await confirmAction('I independently verified this exact bank/UPI credit in the beneficiary account. Activate the subscription?'))act(()=>request('/admin/payments/'+p.id+'/review',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({approve:true,bank_verified:true,remarks})}))}}>Approve</button><button className="ss-alt" type="button" disabled={busy} onClick={async()=>{const remarks=await promptAction('Reason for rejection','')??null;if(remarks!==null)act(()=>request('/admin/payments/'+p.id+'/review',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({approve:false,remarks})}))}}>Reject</button></div>}</td></tr>)}</tbody></table></div>{!pendingPayments.length&&<p>No payments are awaiting review.</p>}</div>
    </div><div className="ss-pay-section" hidden={view!=='history'}><div className="ss-panel"><h3>Reviewed payments ({reviewedPayments.length})</h3>
      <p>These payments were already processed. A reviewed transaction should not be approved again.</p>
      <div className="ss-scroll"><table><thead><tr><th>Owner</th><th>UTR</th><th>Status</th><th>Activation</th></tr></thead>
      <tbody>{reviewedPayments.map(p=><tr key={p.id}><td>{p.owner_id}</td><td>{p.utr}</td><td>{p.status}</td><td>{p.activation_status||'—'}{p.status==='approved'&&p.activation_status!=='activated'&&<button type="button" disabled={busy} onClick={()=>act(()=>request('/admin/payments/'+p.id+'/reconcile',{method:'POST'}))}>Retry activation</button>}</td></tr>)}</tbody></table></div>
      {!reviewedPayments.length&&<p>No payments reviewed yet.</p>}
    </div>
    </div>
  </section>
}

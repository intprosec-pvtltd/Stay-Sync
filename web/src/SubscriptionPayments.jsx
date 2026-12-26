import React,{useEffect,useRef,useState} from 'react';
import {Check,Wallet} from 'lucide-react';
import {money,downloadDocument} from './PaymentForms.jsx';
import './subscription-customer.css';
const states={'01':'Jammu and Kashmir','02':'Himachal Pradesh','03':'Punjab','04':'Chandigarh','05':'Uttarakhand','06':'Haryana','07':'Delhi','08':'Rajasthan','09':'Uttar Pradesh','10':'Bihar','11':'Sikkim','12':'Arunachal Pradesh','13':'Nagaland','14':'Manipur','15':'Mizoram','16':'Tripura','17':'Meghalaya','18':'Assam','19':'West Bengal','20':'Jharkhand','21':'Odisha','22':'Chhattisgarh','23':'Madhya Pradesh','24':'Gujarat','26':'Dadra and Nagar Haveli and Daman and Diu','27':'Maharashtra','29':'Karnataka','30':'Goa','31':'Lakshadweep','32':'Kerala','33':'Tamil Nadu','34':'Puducherry','35':'Andaman and Nicobar Islands','36':'Telangana','37':'Andhra Pradesh','38':'Ladakh'};
const termNames={1:'Monthly',3:'Quarterly',12:'Annual'};
const statusLabel=s=>({paid:'Paid',pending:'Under review',approved:'Verified',rejected:'Not verified',unpaid:'Payment due',trial_active:'Free trial',trial_expired:'Expired',paid_expired:'Expired',suspended:'Suspended'})[s]||'Not subscribed';
const readable=e=>{const m=e?.message||'';if(/String should|pattern|at least [25] characters|validation error|value error/i.test(m))return 'Please check your billing details and try again.';return m.length>0&&m.length<180&&!/Traceback|NetworkError|Failed to fetch/i.test(m)?m:'Could not complete the request. Please try again.'};
function ProfileForm({value,onSave,onCancel,busy}){
 const [v,setV]=useState(()=>({name:'',address:'',state:'',gstin:'',...value}));
 const [err,setErr]=useState('');
 const update=(k,value)=>setV(prev=>({...prev,[k]:value}));
 return <form className="ss-plan-form" onSubmit={e=>{e.preventDefault();setErr('');const p={name:v.name.trim(),address:v.address.trim(),state:v.state,gstin:v.gstin.trim().toUpperCase()};if(p.name.length<2||p.address.length<5||!states[p.state])return setErr('Enter your name, address and billing state.');if(p.gstin&&(!/^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]$/.test(p.gstin)||!p.gstin.startsWith(p.state)))return setErr('Check GSTIN and billing state.');onSave(p);}}>
 <h3>Billing details</h3><label>Name or business name<input required minLength={2} maxLength={160} value={v.name} onChange={e=>update('name',e.target.value)}/></label>
 <label>Billing address<textarea required minLength={5} maxLength={500} value={v.address} onChange={e=>update('address',e.target.value)}/></label>
 <label>Billing state<select required value={v.state} onChange={e=>update('state',e.target.value)}><option value="">Select state</option>{Object.entries(states).sort((a,b)=>a[1].localeCompare(b[1])).map(([k,l])=><option key={k} value={k}>{l}</option>)}</select></label>
 <label>GSTIN (optional for businesses)<input maxLength={15} value={v.gstin} onChange={e=>update('gstin',e.target.value.toUpperCase())}/></label>
 {err&&<p role="alert">{err}</p>}<div className="ss-plan-actions"><button disabled={busy}>Save billing details</button><button className="secondary" type="button" disabled={busy} onClick={onCancel}>Cancel</button></div></form>
}
function SubscriptionChargeBreakdown({value,showTotal=false}) {
 if(!value)return null;
 const split=value.owner_charge_cents!=null&&value.resident_charge_cents!=null;
 const term=value.months??1;
 const rows=[
  ...(split?[
   [`Owners (${value.owners} × ${money(value.owner_rate_cents)}${term>1?' × '+term+' months':''})`,value.owner_charge_cents],
   [`Residents (${value.residents} × ${money(value.resident_rate_cents)}${term>1?' × '+term+' months':''})`,value.resident_charge_cents]
  ]:[]),
  ...(value.discount_cents>0?[["Gross subtotal",value.gross_cents],["Approved discount",-value.discount_cents]]:[]),
  ['Subtotal before GST',value.subtotal_cents],
  ['GST (18%)',value.gst_cents],
  ...(showTotal?[['Total including GST',value.amount_cents]]:[])
 ];
 return <dl className="ss-charge-lines">{rows.map(([name,amount])=><div key={name}><dt>{name}</dt><dd>{money(amount)}</dd></div>)}</dl>;
}
export default function SubscriptionPayments({api}){
 const [data,setData]=useState(null),[quote,setQuote]=useState(null),[months,setMonths]=useState(1),[error,setError]=useState(''),[busy,setBusy]=useState(false),[edit,setEdit]=useState(false),[confirm,setConfirm]=useState(false),[order,setOrder]=useState(null),[ref,setRef]=useState('');
 const live=useRef(api);live.current=api;const lock=useRef(false),mounted=useRef(true),term=useRef(1);const paymentPanel=useRef(null);
 const get=path=>live.current('/owner-subscriptions'+path);
 const post=(path,body)=>live.current('/owner-subscriptions'+path,{method:'POST',body:JSON.stringify(body||{})});
 async function load(n=term.current){const d=await get('/me');const q=n===1?d.estimate:await get('/me/quote?months='+n);if(mounted.current){setData(d);setQuote(q);setConfirm(false);}}
 async function act(fn){if(lock.current)return;lock.current=true;setBusy(true);setError('');try{await fn()}catch(e){if(mounted.current)setError(readable(e))}finally{lock.current=false;if(mounted.current)setBusy(false)}}
 useEffect(()=>{mounted.current=true;act(()=>load());const refresh=()=>{if(document.visibilityState==='visible'&&!lock.current)act(()=>load())};document.addEventListener('visibilitychange',refresh);const timer=setInterval(refresh,30000);return()=>{mounted.current=false;clearInterval(timer);document.removeEventListener('visibilitychange',refresh)}},[]);
 useEffect(()=>{if(order)paymentPanel.current?.scrollIntoView({block:'nearest',behavior:'smooth'})},[order]);
 const changeTerm=n=>act(async()=>{const q=await get('/me/quote?months='+n);term.current=n;setMonths(n);setQuote(q);setConfirm(false)});
 const startPayment=id=>act(async()=>{setOrder({...await post('/me/direct-order/'+id),invoice_id:id});setRef('')});
 if(!data)return <section className="ss-plans"><h2>Subscription</h2><p role={error?'alert':'status'}>{error||'Loading your subscription…'}</p>{error&&<button disabled={busy} onClick={()=>act(()=>load())}>Try again</button>}</section>;
 const count=data.billable_users??0,plans=data.plans||[],current=data.current_period,invoices=data.invoices||[],payments=data.payments||[],entitlement=data.entitlement||{},legacy=data.legacy_invoice;
 const tier=plans.find(p=>count>=p.min_residents&&(p.max_residents==null||count<=p.max_residents))||plans[0];
 const covered=data.current_covered||invoices.some(i=>i.period===current)||legacy?.period===current;
 const pending=i=>payments.some(p=>p.invoice_id===i.id&&p.status==='pending');
 const saveProfile=p=>act(async()=>{await post('/me/billing-profile',p);setEdit(false);setConfirm(false);await load()});
 const issue=()=>act(async()=>{const i=await post('/me/invoice/'+current+'?months='+months+'&expected_amount_cents='+quote.amount_cents);setConfirm(false);await load();if(data.upi?.enabled&&i.status!=='paid'){setOrder({...await post('/me/direct-order/'+i.id),invoice_id:i.id});setRef('')}});
 return <section className="ss-plans" aria-label="Manage subscription">
 <div className="ss-plan-heading"><Wallet size={22}/><div><h2>Subscription</h2><p>Manage your plan and billing.</p></div></div>
 {error&&<div className="ss-plan-error" role="alert">{error} <button className="secondary" disabled={busy} onClick={()=>act(()=>load())}>Try again</button></div>}
 <div className="ss-current-plan"><div><small>YOUR PLAN</small><h2>{count===0?'Stay Sync Manage':tier?.name||'Stay Sync Manage'}</h2><p>{count} billable people ({data.billable_owners} owners + {data.billable_residents} residents)</p><span className="ss-plan-status">{entitlement.status==='paid'?'Active':statusLabel(entitlement.status)}</span>{entitlement.paid_until&&<p>Access until {entitlement.paid_until}</p>}{entitlement.status==='trial_active'&&<p>{entitlement.days_remaining} trial days remaining</p>}</div><div><strong>{tier?.rate_cents==null?'Custom pricing':money(tier.rate_cents)}</strong>{tier?.rate_cents!=null&&<p>per person / month + 18% GST</p>}</div></div>
 {(covered||entitlement.status==='suspended')&&data.estimate&&count>0&&<div className="ss-plan-checkout"><h3>Projected monthly charge</h3><SubscriptionChargeBreakdown value={data.estimate} showTotal/><p>Estimate only · not an issued bill</p></div>}{count===0&&<p className="ss-plan-note">Starting rate. No billable people; nothing to pay right now.</p>}
 {entitlement.status==='pending'&&<div className="ss-plan-checkout"><h3>Try Stay Sync free for {entitlement.trial_days||15} days</h3><p>One trial per organization. No automatic debit.</p><button disabled={busy} onClick={()=>act(async()=>{await live.current('/trial/start',{method:'POST',body:'{}'});await load()})}>Start free trial</button></div>}
 {quote?.custom_required&&<p>Contact support for an enterprise quotation.</p>}
 {!covered&&count>0&&entitlement.status!=='suspended'&&!quote?.custom_required&&<div className="ss-plan-checkout"><h3>Choose billing period</h3><div className="ss-plan-terms" role="group" aria-label="Billing period">{[1,3,12].map(n=><button key={n} type="button" className={months===n?'chosen':'secondary'} aria-pressed={months===n} disabled={busy} onClick={()=>changeTerm(n)}>{termNames[n]}</button>)}</div>
 <SubscriptionChargeBreakdown value={quote}/>{quote?.supplier_required?<><p>Estimated total {money(quote.amount_cents)}</p><p>Contact support: supplier tax registration is not configured.</p></>:quote?.profile_required?<><p>Estimated total {money(quote.amount_cents)}</p><p>Add billing details before issuing an invoice.</p><button disabled={busy} onClick={()=>setEdit(true)}>Continue</button></>:<><div className="ss-plan-total"><span>Total payable</span><strong>{money(quote?.amount_cents)}</strong></div><p>Manual renewal · no automatic debit</p><button disabled={busy||!quote?.amount_cents} onClick={()=>setConfirm(true)}>Continue to payment</button></>}
 {confirm&&!quote?.profile_required&&!quote?.supplier_required&&quote?.amount_cents>0&&<div className="ss-plan-confirm"><h3>Confirm subscription</h3><p>{termNames[months]} · {count} people</p><SubscriptionChargeBreakdown value={quote}/><strong>Total payable {money(quote.amount_cents)}</strong><div className="ss-plan-actions"><button disabled={busy} onClick={issue}>Confirm and continue</button><button className="secondary" disabled={busy} onClick={()=>setConfirm(false)}>Cancel</button></div></div>}</div>}
 {edit&&<ProfileForm value={data.billing_profile} onSave={saveProfile} onCancel={()=>setEdit(false)} busy={busy}/>}
 <div className="ss-plan-history"><h3>Billing history</h3>{invoices.length===0&&!legacy&&<p>No invoices yet.</p>}{legacy&&<p>{legacy.period} · {money(legacy.amount_cents)} · {statusLabel(legacy.status)}. Contact support for historical invoice assistance.</p>}
 {invoices.map(i=><article className="ss-plan-bill" key={i.id}><div className="ss-plan-bill-heading"><div><strong>{i.period}{i.tax_snapshot?.period_end&&i.tax_snapshot.period_end!==i.period?' – '+i.tax_snapshot.period_end:''}</strong><p>{pending(i)?'Under review':statusLabel(i.status)}</p></div><strong>{money(i.amount_cents)}</strong></div>{i.tax_snapshot?.owner_charge_cents!=null&&<SubscriptionChargeBreakdown value={i.tax_snapshot}/>}<div className="ss-plan-actions">{i.tax_snapshot&&<button className="secondary" disabled={busy} onClick={()=>act(async()=>downloadDocument(await get('/invoice/'+i.id+'/document')))}>Download invoice</button>}{!pending(i)&&i.status!=='paid'&&data.upi?.enabled&&<button disabled={busy} onClick={()=>startPayment(i.id)}>Pay now</button>}</div>
 {pending(i)?<p>We are verifying your payment. Please do not pay again.</p>:i.status!=='paid'&&!data.upi?.enabled?<p>Online payment is currently unavailable. Contact support.</p>:null}
 {order?.invoice_id===i.id&&!pending(i)&&i.status!=='paid'&&<div className="ss-direct-checkout" ref={paymentPanel}><h3>Scan and pay {money(order.amount_cents)}</h3><img src={order.qr_data} alt="Amount-specific UPI payment QR"/><strong>{order.payee}</strong><a className="ss-upi-link" href={order.upi_uri}>Pay using UPI app</a><button className="secondary" type="button" onClick={()=>navigator.clipboard.writeText(order.upi_id).catch(()=>setError('Could not copy UPI ID.'))}>Copy UPI ID</button><small>Verify the amount and payee. Your payment is confirmed after bank verification.</small><form className="ss-plan-form" onSubmit={e=>{e.preventDefault();act(async()=>{await post('/me/direct-payment',{invoice_id:i.id,utr:ref.trim()});setOrder(null);setRef('');await load()})}}><label>Transaction reference<input required minLength={6} maxLength={64} value={ref} onChange={e=>setRef(e.target.value)}/></label><button disabled={busy||ref.trim().length<6}>Submit payment</button></form></div>}</article>)}
 {payments.length>0&&<details><summary>Payment activity</summary>{payments.map(p=><p key={p.id}>{statusLabel(p.status)} · {p.submitted_at}</p>)}</details>}</div>
 <h3>Compare plans</h3><div className="ss-plan-grid">{plans.map(p=><article key={p.id} className={'ss-plan-card '+(p.id===tier?.id&&count>0?'current':'')}><div><h3>{p.name}</h3>{p.id===tier?.id&&count>0&&<span className="ss-plan-status">Your tier</span>}</div><p>{p.max_residents==null?p.min_residents+'+':p.min_residents+'–'+p.max_residents} people</p><strong>{p.rate_cents==null?'Contact sales':money(p.rate_cents)}</strong>{p.rate_cents!=null&&<small>per person / month + 18% GST</small>}<p>All included Manage features</p></article>)}</div>
 {plans.length>0&&<div className="ss-plan-features"><h3>Included in every plan</h3><div>{plans[0].features.map(f=><p key={f}><Check size={17}/>{f}</p>)}</div></div>}
 <small className="ss-plan-note">{data.pricing?.tax_enabled?(data.pricing?.prices_include_tax?'Displayed rates include applicable taxes.':'Applicable taxes are added at checkout.'):'Final payable amount is shown before payment.'}</small><div><button type="button" className="secondary" disabled={busy} onClick={()=>{setEdit(true);setConfirm(false)}}>Billing details</button></div>
 </section>
}

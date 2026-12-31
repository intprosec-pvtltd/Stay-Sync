import {ResidentWorkspace,DepositWorkspace} from './ResidentWorkspace.jsx';
import OwnerOverview from './OwnerOverview.jsx';
import OwnerRegistration from './OwnerRegistration.jsx';
import {MobileField,PasswordField} from './AuthFields.jsx';
import './auth-6048.css';
import {ConfirmDialogHost,confirmAction,promptAction} from './ConfirmDialog.jsx';
import RentLedger from './RentLedger.jsx';
import './rent-ledger.css';
import ResidentRentSettings from './ResidentRentSettings.jsx';
import React,{useEffect,useRef,useState} from 'react';import{createRoot}from'react-dom/client';import{BarChart3,Download,Trash2,Upload,LayoutDashboard,Users,Wallet,Megaphone,Wrench,LogOut,ChevronRight,Building2,BedDouble,CalendarDays,ClipboardList,Contact,Link2,HelpCircle,MessageCircle}from'lucide-react';import './style.css';
import {useBackgroundRefresh} from './useBackgroundRefresh.js';
import SupportAccess from './SupportAccess.jsx';
import HelpCenter from './HelpCenter.jsx';
import {OwnerOperations} from './OwnerOperations.jsx';
import PasswordRecovery from './PasswordRecovery.jsx';
import OwnerAccount from './OwnerAccount.jsx';
import PrivateChat from './PrivateChat.jsx';
import SubscriptionPayments from './SubscriptionPayments.jsx';
import OwnerReviews,{AppRating} from './OwnerReviews.jsx';
import './professional-ui.css';
import './resident-workspace.css';
const API=(import.meta.env.VITE_API_URL||'http://127.0.0.1:8000').replace(/\/$/, '');
const currency=new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR'});
const amount=value=>value==null?'—':currency.format(Number(value));
const month=()=>{const date=new Date();return `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}`};
const Attributions=({login=false})=> <div className="attribution"><span>by</span><img src={login?"/branding/intprosec_admin_signin.jpg":"/intprosec.webp"} alt="IntProSec"/></div>;
function App(){const[token,setToken]=useState(sessionStorage.getItem('pg_token')||'');const[me,setMe]=useState(null);const[error,setError]=useState('');const[tab,setTab]=useState('Overview');const[data,setData]=useState({});
const [signingIn,setSigningIn]=useState(false);
const [actionNotice,setActionNotice]=useState('');
const [propertySetup,setPropertySetup]=useState({name:'',city:'',address:'',floor_count:''});
const [chatPeer,setChatPeer]=useState(null);
const [loginStatus,setLoginStatus]=useState(null),[temporary,setTemporary]=useState(''),[newPassword,setNewPassword]=useState(''),[confirmPassword,setConfirmPassword]=useState('');
const [register,setRegister]=useState(false);
const [recover,setRecover]=useState(false),[loginNotice,setLoginNotice]=useState('');
const refreshSequence=useRef(0), writes=useRef(0);
const [period,setPeriod]=useState(month);
const [analysis,setAnalysis]=useState(null);
const [analysisError,setAnalysisError]=useState('');
const [downloading,setDownloading]=useState(false);
const [qr,setQr]=useState(null);
const [qrPreview,setQrPreview]=useState('');
const [savedQr,setSavedQr]=useState('');
const [uploading,setUploading]=useState(false);
const [paymentNotice,setPaymentNotice]=useState('');
const [savingPayment,setSavingPayment]=useState(false);
const[rentResident,setRentResident]=useState(null);
const[password,setPassword]=useState(''),[mobile,setMobile]=useState('');const[form,setForm]=useState({title:'',body:'',category:'general',reference:'',invoice_id:'',amount:''});
async function api(path,opts={}){const res=await fetch(API+'/api'+path,{...opts,headers:{'Content-Type':'application/json',Authorization:'Bearer '+token,...opts.headers}});const json=await res.json();if(!res.ok)throw Error(typeof json.detail==='string'?json.detail:Array.isArray(json.detail)?json.detail.map(x=>x.msg).join('; '):json.detail?.message||'Request failed');return json}
const renewedAt=useRef(0),renewing=useRef(false);
useEffect(()=>{if(!token)return;let stopped=false;async function renew(){if(document.visibilityState!=='visible'||renewing.current||Date.now()-renewedAt.current<60000)return;renewing.current=true;renewedAt.current=Date.now();try{const r=await fetch(API+'/api/v3/session/renew',{method:'POST',headers:{Authorization:'Bearer '+token}});if(stopped||sessionStorage.getItem('pg_token')!==token)return;if(r.status===401){sessionStorage.removeItem('pg_token');setToken('');setMe(null);setLoginStatus(null);return;}if(r.ok){const j=await r.json();if(!stopped&&sessionStorage.getItem('pg_token')===token&&j.token){sessionStorage.setItem('pg_token',j.token);setToken(j.token)}}}catch{}finally{renewing.current=false}};const events=['pointerdown','keydown','visibilitychange'];events.forEach(e=>document.addEventListener(e,renew));window.addEventListener('focus',renew);renew();return()=>{stopped=true;events.forEach(e=>document.removeEventListener(e,renew));window.removeEventListener('focus',renew)}},[token]);
async function login(e){e.preventDefault();setError('');setSigningIn(true);try{const r=await fetch(API+'/api/v3/phone/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({phone:mobile.trim(),password})});const j=await r.json();if(!r.ok)throw Error(j.detail||'Login failed');if(!['owner','manager'].includes(j.user?.role))throw Error('Sign in with an owner or manager account.');
sessionStorage.setItem('pg_token',j.token);setLoginStatus(null);setToken(j.token);setPassword('');
}catch(e){setError(e.message)}finally{setSigningIn(false)}}
async function refresh({quiet=false,signal}={}){
  if(!token||signal?.aborted||(quiet&&writes.current))return;
  const seq=++refreshSequence.current;
  const valid=()=>!signal?.aborted&&seq===refreshSequence.current&&sessionStorage.getItem('pg_token')===token;
  try{
    const status=await api('/v3/login-status',{signal});
    if(!valid())return;
    if(!['owner','manager'].includes(status.role))throw Error('Sign in with an owner or manager account.');
    setLoginStatus(status);
    if(status.must_change_password)return;
    if(status.property_setup_pending)return;
    const profile=await api('/me',{signal});
    if(!['owner','manager'].includes(profile.role))throw Error('Sign in with an owner or manager account.');
    if(!valid())return;
    setMe(profile);
    const endpoints={notices:'/notices',tickets:'/tickets',invoices:'/invoices',payments:'/payments',
      summary:'/summary',residents:'/v3/residents',bank:'/v3/property-payment?property_id=0',policy:'/owner-features'};
    const results=await Promise.all(Object.entries(endpoints).map(async ([key,path])=>{
      try{return [key,await api(path,{signal})]}catch{return null}
    }));
    if(valid())setData(previous=>({...previous,...Object.fromEntries(results.filter(Boolean))}));
  }catch(e){if(valid()&&!quiet)setError(e.message)}
}
useEffect(()=>{const request=new AbortController();refresh({signal:request.signal});return()=>request.abort()},[token,tab]);
useBackgroundRefresh(signal=>refresh({quiet:true,signal}),!!token,token);
useEffect(()=>{
  if(!token||tab!=='Expense Analysis'||!period)return;
  const request=new AbortController();
  setAnalysis(null);setAnalysisError('');
  api('/expense-analysis?'+new URLSearchParams({period}),{signal:request.signal})
    .then(setAnalysis).catch(e=>{if(e.name!=='AbortError')setAnalysisError(e.message)});
  return ()=>request.abort();
},[token,tab,period]);
useBackgroundRefresh(async signal=>{
  try{const next=await api('/expense-analysis?'+new URLSearchParams({period}),{signal});if(!signal.aborted){setAnalysis(next);setAnalysisError('')}}catch{/* Retain last successful report. */}
},!!token&&tab==='Expense Analysis'&&!!period,`${token}:${period}`);

useEffect(()=>{
  if(!qr){setQrPreview('');return;}
  const url=URL.createObjectURL(qr);
  setQrPreview(url);
  return ()=>URL.revokeObjectURL(url);
},[qr]);

useEffect(()=>{
  setSavedQr('');
  if(!token||!data.bank?.qr_file_id||tab!=='Settings')return;
  const request=new AbortController();
  let url;
  fetch(API+'/api/v3/files/'+data.bank.qr_file_id,{
    headers:{Authorization:'Bearer '+token},signal:request.signal
  }).then(response=>{
    if(!response.ok)throw Error('Unable to load the saved QR image.');
    return response.blob();
  }).then(blob=>{
    if(!request.signal.aborted){url=URL.createObjectURL(blob);setSavedQr(url);}
  }).catch(error=>{
    if(!request.signal.aborted)setError(error.message);
  });
  return ()=>{request.abort();if(url)URL.revokeObjectURL(url);};
},[token,tab,data.bank?.qr_file_id]);

async function uploadQr(){
  if(!qr)return;
  writes.current++;refreshSequence.current++;
  setUploading(true);setError('');setPaymentNotice('');
  try{
    const body=new FormData();
    body.append('file',qr);
    const response=await fetch(API+'/api/v3/files/owner_qr',{method:'POST',headers:{Authorization:'Bearer '+token},body});
    const result=await response.json();
    if(!response.ok)throw Error(result.detail||'QR upload failed.');
    await api('/v3/payment-qr',{method:'PUT',body:JSON.stringify({property_id:0,file_id:result.id})});
    setQr(null);
    setData(current=>({...current,bank:{...current.bank,qr_file_id:result.id}}));
    setPaymentNotice('Payment QR saved.');
  }catch(e){setError(e.message)}finally{writes.current--;setUploading(false)}
}

function selectQr(event){
  const selected=event.target.files?.[0];
  event.target.value='';
  if(!selected)return;
  setError('');setPaymentNotice('');
  if(!['image/png','image/jpeg','image/webp'].includes(selected.type)||!selected.size||selected.size>5*1024*1024){
    setError('Select a PNG, JPG, or WebP image up to 5 MB.');return;
  }
  setQr(selected);
}

async function savePayment(event){
  event.preventDefault();
  if(!data.bank)return;
  writes.current++;refreshSequence.current++;
  setSavingPayment(true);setError('');setPaymentNotice('');
  const fields=['upi_id','bank_holder','bank_name','ifsc'];
  const payload=Object.fromEntries(fields.map(key=>[key,form[key]??data.bank[key]??'']));
  if(form.bank_account?.trim())payload.bank_account=form.bank_account.trim();
  try{
    const bank=await api('/v3/property-payment',{method:'PUT',body:JSON.stringify({property_id:0,...payload})});
    setData(current=>({...current,bank}));
    setForm(current=>{
      const next={...current};
      for(const key of [...fields,'bank_account'])delete next[key];
      return next;
    });
    setPaymentNotice('Payment instructions saved.');
  }catch(e){setError(e.message)}finally{writes.current--;setSavingPayment(false)}
}

async function downloadExpenses(){
  setDownloading(true);setAnalysisError('');
  try{
    const response=await fetch(API+'/api/expense-analysis/export?'+new URLSearchParams({period}),
      {headers:{Authorization:'Bearer '+token}});
    if(!response.ok){
      const body=await response.json().catch(()=>({}));
      throw Error(body.detail||'Unable to export expenses.');
    }
    const url=URL.createObjectURL(await response.blob());
    const link=document.createElement('a');
    link.href=url;link.download=`expenses-${period}.csv`;
    document.body.append(link);link.click();link.remove();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }catch(e){setAnalysisError(e.message)}finally{setDownloading(false)}
}

async function deleteResident(resident){
  writes.current++;refreshSequence.current++;
  setError('');
  try{
    const path='/v3/residents/'+resident.id;
    const review=await api(path+'/deletion-review');
    if(!review.eligible)throw Error('This resident cannot be removed. Contact support if the issue persists.');
    const phone=review.confirmation_phone||'';
    const expected=phone||review.confirmation_name||resident.name;
    await confirmAction({title:'Delete resident?',target:resident.name,message:'Resident access will end and their bed will be released. Linked financial and deposit history will be retained. This cannot be undone.',danger:true,expected,label:phone?'Mobile number':'Resident name',onConfirm:async confirmation=>{
      await api(path,{method:'DELETE',body:JSON.stringify(phone?{confirm_phone:confirmation.trim()}:{confirm_resident_name:confirmation.trim()})});
      setData(old=>({...old,residents:(old.residents||[]).filter(r=>r.id!==resident.id)}));
      setActionNotice('Resident removed. Financial history is retained.');try{await refresh()}catch(_){setActionNotice('Resident removed. Refresh to load the latest data.')}
    }});
  }catch(e){setError(e.message)}finally{writes.current--}
}

function logout(){
  refreshSequence.current++;
  sessionStorage.removeItem('pg_token');
  setToken('');setLoginStatus(null);setPropertySetup({name:'',city:'',address:'',floor_count:''});setTemporary('');setNewPassword('');setConfirmPassword('');setMe(null);setData({});setForm({title:'',body:'',category:'general'});setQr(null);setPaymentNotice('');setAnalysis(null);setAnalysisError('');setError('');setTab('Overview');
}
async function send(path,payload,method='POST'){writes.current++;refreshSequence.current++;setError('');try{await api(path,{method,body:JSON.stringify(payload)});await refresh();return true}catch(e){setError(e.message);return false}finally{writes.current--}}
const input=(key,placeholder,type='text')=><input type={type} placeholder={placeholder} value={form[key]||''} onChange={e=>setForm({...form,[key]:e.target.value})}/>;
if(!token&&register)return <div className="loginwrap"><div className="login"><img className="login-logo" src="/branding/stay_sync_logo_original.png" alt="Stay Sync Manage"/><OwnerRegistration base={API} onBack={()=>{setRegister(false);setError('')}} onSuccess={phone=>{setRegister(false);setMobile(phone);setLoginNotice('Account created. Sign in to set up your PG.')}}/><Attributions login/></div></div>;
if(!token&&recover)return <div className="loginwrap"><div className="login"><img className="login-logo" src="/branding/stay_sync_logo_original.png" alt="Stay Sync Manage"/><PasswordRecovery base={API} onBack={()=>{setRecover(false);setError('')}} onSuccess={()=>{setRecover(false);setError('');setLoginNotice('Password updated. Sign in with your new password.')}}/><Attributions login/></div></div>;
if(!token)return <div className="loginwrap"><form className="login" onSubmit={login}>
  <img className="login-logo" src="/branding/stay_sync_logo_original.png" alt="Stay Sync Manage"/>
  <h1>Owner and manager sign-in</h1>
  <MobileField value={mobile} onChange={setMobile} autoComplete="username" disabled={signingIn}/>
  <PasswordField label="Password" value={password} onChange={setPassword} autoComplete="current-password" minLength={1} disabled={signingIn}/>
  {error&&<div className="error" role="alert">{error}</div>}
  {loginNotice&&<div className="ops-notice" role="status">{loginNotice}</div>}
  <button type="button" className="auth-link auth-forgot" disabled={signingIn} onClick={()=>{setRecover(true);setPassword('');setError('');setLoginNotice('')}}>Forgot password?</button>
  <button disabled={signingIn}>{signingIn?'Signing in…':'Sign in'}</button>
  <div className="auth-switch">New to Stay Sync? <button type="button" className="auth-link" disabled={signingIn} onClick={()=>{setRegister(true);setError('');setPassword('')}}>Sign up</button></div>
  <Attributions login/>
</form></div>;
if(token&&!loginStatus)return <div className="loginwrap"><div className="login"><h1>Checking account</h1>{error?<p role="alert">{error}</p>:<p>Loading your workspace…</p>}<button type="button" onClick={logout}>Back to sign in</button></div></div>;
if(token&&loginStatus?.must_change_password)return <div className="loginwrap"><form className="login" onSubmit={async e=>{e.preventDefault();if(signingIn)return;setError('');if(newPassword!==confirmPassword){setError('Passwords do not match.');return;}setSigningIn(true);try{await api('/v3/password',{method:'POST',body:JSON.stringify({current_password:temporary,new_password:newPassword})});logout();setLoginNotice('Password changed. Sign in with your mobile number and new password.')}catch(err){setError(err.message)}finally{setSigningIn(false)}}}><img className="login-logo" src="/branding/stay_sync_logo_original.png" alt="Stay Sync Manage"/><h1>Choose your password</h1><p>Change your temporary password before opening the dashboard.</p><label>Temporary password<input required type="password" autoComplete="current-password" value={temporary} onChange={e=>setTemporary(e.target.value)}/></label><label>New password<input required type="password" autoComplete="new-password" minLength={8} maxLength={128} value={newPassword} onChange={e=>setNewPassword(e.target.value)}/></label><label>Confirm new password<input required type="password" autoComplete="new-password" minLength={8} maxLength={128} value={confirmPassword} onChange={e=>setConfirmPassword(e.target.value)}/></label>{error&&<div className="error" role="alert">{error}</div>}<button disabled={signingIn}>Change password</button><button type="button" className="ops-link" onClick={logout}>Back to sign in</button><Attributions login/></form></div>;
if(token&&loginStatus?.property_setup_pending)return <div className="loginwrap"><form className="login" onSubmit={async e=>{e.preventDefault();if(signingIn)return;setSigningIn(true);setError('');try{await api('/v3/property-onboarding',{method:'PUT',body:JSON.stringify({...propertySetup,floor_count:Number(propertySetup.floor_count)})});await refresh()}catch(err){setError(err.message)}finally{setSigningIn(false)}}}><img className="login-logo" src="/branding/stay_sync_logo_original.png" alt="Stay Sync Manage"/><h1>Set up your PG</h1>{[['name','Property name',2],['city','City',2],['address','Full address',5]].map(([key,label,min])=><label key={key}>{label}<input required minLength={min} value={propertySetup[key]} onChange={e=>setPropertySetup(p=>({...p,[key]:e.target.value}))}/></label>)}<label>Floors above ground<input type="number" min="0" max="100" required value={propertySetup.floor_count} onChange={e=>setPropertySetup(p=>({...p,floor_count:e.target.value}))}/></label>{error&&<div role="alert" className="error">{error}</div>}<button disabled={signingIn}>Save and continue</button><button type="button" onClick={logout}>Sign out</button></form></div>;
const nav=[['Workspace',[['Overview',LayoutDashboard],['Properties',Building2],['Rooms & Beds',BedDouble],['Residents',Users],['Security deposits',Wallet],...(me?.role==='owner'?[['Private messages',MessageCircle]]:[]),['Reviews',ClipboardList]]],...(me?.role==='owner'?[['Short Stay',[['Short Stay',CalendarDays],['Bookings',ClipboardList],['Guests',Contact],['Explore Integration',Link2]]]]:[]),['Operations',[['Announcements',Megaphone],['Complaints',Wrench],['Rent & Dues',Wallet],['Expense Analysis',BarChart3]]],['Account',[['Help & support',HelpCircle],...(me?.role==='owner'?[['Subscription',Wallet],['Rate app',BarChart3]]:[])]]];
const exportAllowed=data.policy?.features?.some(feature=>feature.key==='expense_csv'&&feature.allowed);

return <div className="layout professional-owner"><aside className="owner-sidebar">
  <button className="brand" onClick={()=>setTab('Overview')} aria-label="Stay Sync Manage overview"><img src="/branding/stay_sync_logo_dark.png" alt="Stay Sync Manage"/></button>
  <nav aria-label="Owner dashboard">{nav.map(([group,items])=><React.Fragment key={group}><div className="ops-group">{group.toUpperCase()}</div>{items.map(([name,Icon])=><button className={tab===name?'active':''} aria-current={tab===name?'page':undefined} onClick={()=>setTab(name)} key={name}><Icon size={18}/>{name}</button>)}</React.Fragment>)}</nav>
  <div className="asideFoot"><button type="button" className={`account owner-profile-link ${tab==='Settings'?'selected':''}`} onClick={()=>setTab('Settings')} aria-label="Open account settings" aria-current={tab==='Settings'?'page':undefined} title="Account settings"><span className="owner-avatar" aria-hidden="true">{(me?.name||'P')[0].toUpperCase()}</span><div><strong>{me?.name||'PG team'}</strong><small>{me?.tenant?.name}</small></div><ChevronRight size={15} aria-hidden="true"/></button><button type="button" className="owner-signout" onClick={logout} aria-label="Sign out" title="Sign out"><LogOut size={19} aria-hidden="true"/></button></div>
  <Attributions/>
</aside><main>{tab!=='Subscription'&&<header><div><small>{me?.tenant?.name||'Owner dashboard'}</small><h1>{tab}</h1></div></header>}
{error&&<div className="error" role="alert">{error}</div>}
{actionNotice&&<div className="ops-notice" role="status">{actionNotice}<button type="button" className="secondary" onClick={()=>setActionNotice('')}>Dismiss</button></div>}
{['Properties','Rooms & Beds','Short Stay','Bookings','Guests','Explore Integration'].includes(tab)&&<OwnerOperations key={tab} tab={tab} api={api} base={API} token={token} me={me} setTab={setTab}/>}
{tab==='Overview'&&<OwnerOverview api={api} token={token} me={me} setTab={setTab}/>}
{tab==='Private messages'&&me?.role==='owner'&&<PrivateChat key={me.id} api={api} userId={me.id} initialPeerId={chatPeer}/>}
{tab==='Residents'&&rentResident&&
      <ResidentRentSettings
        resident={rentResident}
        api={api}
        onClose={()=>setRentResident(null)}
        onSaved={refresh}
      />
    }
    {tab==='Security deposits'&&<DepositWorkspace api={api} token={token} owner={me?.role==='owner'}/>}
{tab==='Residents'&&me?.role==='owner'&&<ResidentWorkspace api={api} base={API} token={token} onSaved={refresh}/>}
{tab==='Residents'&&<section><h2>Residents</h2><table><thead><tr><th>Name</th><th>Room</th><th>Mobile</th>{me?.role==='owner'&&<th>Action</th>}</tr></thead><tbody>{data.residents?.map(r=><tr key={r.id}><td>{r.name}</td><td>{r.room}</td><td>{r.login_phone||r.phone||"—"}</td>{me?.role==='owner'&&<td><button type="button" className="secondary" onClick={()=>{setChatPeer(r.id);setTab('Private messages')}}>Message</button> <button type="button" className="secondary"
      onClick={()=>setRentResident(r)}>Rent settings</button> <button type="button" className="secondary resident-delete" onClick={()=>deleteResident(r)}><Trash2 size={15}/> Delete permanently</button></td>}</tr>)}</tbody></table></section>}
{tab==='Announcements'&&<div className="two"><section><h2>Publish Announcement</h2>{input('title','Announcement title')}<textarea placeholder="Notice details" value={form.body} onChange={e=>setForm({...form,body:e.target.value})}/><select value={form.category} onChange={e=>setForm({...form,category:e.target.value})}>{['general','water','electricity','wifi','maintenance','emergency'].map(c=><option key={c}>{c}</option>)}</select><button onClick={()=>send('/notices',{title:form.title,body:form.body,category:form.category})}>Publish to residents</button></section><section><h2>Published Notices</h2>{data.notices?.map(n=><article key={n.id}><b>{n.title}</b><small>{n.category} • {n.status}</small><p>{n.body}</p></article>)}</section></div>}
{tab==='Complaints'&&<section><h2>Maintenance Tickets</h2><table><thead><tr><th>Ticket</th><th>Resident / room</th><th>Issue</th><th>Status</th><th>Action</th></tr></thead><tbody>{data.tickets?.map(t=><tr key={t.id}><td>#{t.id}</td><td><b>{t.resident_name||"Resident unavailable"}</b><br/>{t.resident_room?"Room "+t.resident_room:"Room unavailable"}{t.resident_bed?" · Bed "+t.resident_bed:""}<br/><small>{t.resident_property_name}</small></td><td><b>{t.category}</b><br/>{t.description}</td><td>{t.status}</td><td><select value={t.status} onChange={e=>send('/tickets/'+t.id,{status:e.target.value},'PATCH')}>{['submitted','assigned','in_progress','resolved','reopened'].map(s=><option key={s}>{s}</option>)}</select></td></tr>)}</tbody></table></section>}
{tab==='Rent & Dues'&&<><div className="two"><section><h2>Create Monthly Invoice</h2><select onChange={e=>setForm({...form,resident_id:Number(e.target.value)})}><option>Select resident</option>{data.residents?.map(r=><option value={r.id} key={r.id}>{r.name} • Room {r.room}</option>)}</select><input type="month" onChange={e=>setForm({...form,period:e.target.value})}/><input type="number" placeholder="Rent amount" onChange={e=>setForm({...form,invoice_amount:e.target.value})}/><input type="date" onChange={e=>setForm({...form,due_date:e.target.value})}/><button onClick={()=>send('/invoices',{resident_id:form.resident_id,period:form.period,amount:form.invoice_amount,due_date:form.due_date})}>Create invoice</button></section><section><h2>Payment Verification</h2>{data.payments?.filter(p=>p.status==='pending').map(p=><article key={p.id}><b>₹{p.amount} • Resident #{p.resident_id}</b><small>Reference: {p.reference} • Invoice #{p.invoice_id}</small><div className="actions"><button onClick={()=>send('/payments/'+p.id+'/verify',{decision:'approved'})}>Approve after bank check</button><button className="secondary" onClick={()=>send('/payments/'+p.id+'/verify',{decision:'rejected'})}>Reject</button></div></article>)}<p className="note">Never approve based only on submitted reference or screenshot.</p></section></div><RentLedger
        invoices={data.invoices||[]}
        payments={data.payments||[]}
        residents={data.residents||[]}
      /></>}
{tab==='Expense Analysis'&&<section>
  <div className="section-heading"><div><h2>Monthly expenses</h2><p>Total recorded: <strong>{amount(analysis?.total)}</strong></p></div>
    <label>Month<input type="month" value={period} onChange={e=>setPeriod(e.target.value)}/></label>
  </div>
  {analysisError&&<div className="error" role="alert">{analysisError}</div>}
  {period&&!analysis&&!analysisError&&<p role="status">Loading expenses…</p>}
  {analysis?.categories.length>0&&<table><thead><tr><th>Category</th><th>Entries</th><th>Amount</th></tr></thead><tbody>{analysis.categories.map(row=><tr key={row.category}><td>{row.category}</td><td>{row.entries}</td><td>{amount(row.amount)}</td></tr>)}</tbody></table>}
  {analysis?.categories.length===0&&<p>No expenses recorded for this month.</p>}
  <div className="actions">{exportAllowed
    ?<button className="secondary" disabled={!analysis||downloading} onClick={downloadExpenses}><Download size={16}/> {downloading?'Downloading…':'Download CSV'}</button>
    :data.policy&&<small>CSV export requires an active paid subscription and administrator access.</small>}</div>
</section>}
{tab==='Reviews'&&<OwnerReviews api={api}/>}
{tab==='Rate app'&&me?.role==='owner'&&<AppRating api={api}/>}
{tab==='Help & support'&&<><HelpCenter api={api}/>{me?.role==='owner'&&<SupportAccess api={api}/>}</>}
{tab==='Subscription'&&me?.role==='owner'&&<SubscriptionPayments api={api}/>}
{tab==='Settings'&&<><OwnerAccount api={api} onLogout={logout} onSaved={()=>refresh({quiet:true})}/><section className="payment-settings">
  <h2>Payment instructions</h2>
  {paymentNotice&&<p className="payment-notice" role="status">{paymentNotice}</p>}
  <div className="payment-settings-grid">
    <form className="payment-bank" onSubmit={savePayment}>
      <h3>UPI and bank details</h3>
      {Object.entries({upi_id:'UPI ID',bank_holder:'Account holder',bank_name:'Bank name',ifsc:'IFSC'}).map(([key,label])=>
        <label key={key}>{label}<input value={form[key]??data.bank?.[key]??''} onChange={e=>setForm({...form,[key]:e.target.value})}/></label>)}
      <label>Bank account number<input inputMode="numeric" autoComplete="off" value={form.bank_account??''}
        placeholder={data.bank?.bank_account_masked||'Enter new account number'}
        onChange={e=>setForm({...form,bank_account:e.target.value})}/></label>
      <small>Leave the account number blank to keep the saved number.</small>
      <button disabled={!data.bank||savingPayment||uploading}>{savingPayment?'Saving…':'Save payment instructions'}</button>
    </form>
    <div className="payment-qr">
      <h3>Rent payment QR</h3>
      <div className="qr-preview">
        {qrPreview||savedQr?<img src={qrPreview||savedQr} alt={qr?'Selected payment QR preview':'Saved payment QR'}/>:<><Upload size={25}/><span>No QR image uploaded</span></>}
      </div>
      <label htmlFor="payment-qr-file">Choose QR image</label>
      <input id="payment-qr-file" type="file" accept="image/png,image/jpeg,image/webp" onChange={selectQr} disabled={uploading}/>
      <small>{qr?qr.name:'PNG, JPG or WebP · up to 5 MB'}</small>
      <div className="actions">
        <button type="button" disabled={!qr||uploading||savingPayment} onClick={uploadQr}><Upload size={16}/>{uploading?'Uploading…':'Upload QR image'}</button>
        {qr&&<button className="secondary" type="button" disabled={uploading} onClick={()=>setQr(null)}>Cancel</button>}
      </div>
    </div>
  </div>
</section>

</>}
</main></div>}
createRoot(document.getElementById('root')).render(<><App/><ConfirmDialogHost/></>);

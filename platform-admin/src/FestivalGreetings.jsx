import React,{useEffect,useState} from 'react';
import {BellRing,CalendarDays,Plus,Save,ShieldCheck} from 'lucide-react';
import {confirmAction,ConfirmDialogHost} from './FestivalConfirmDialog.jsx';
import './festival-greetings.css';

const empty=(year)=>({key:'',day:year+'-01-01',local_time:'08:00',title:'',messages:Array(5).fill(''),enabled:false,confirmed:false});
const todayIST=()=>new Date(Date.now()+19800000).toISOString().slice(0,10);
const dateLabel=(value)=>new Date(value+'T00:00:00+05:30').toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Kolkata'});

export default function FestivalGreetings({request}){
  const [data,setData]=useState(null),[draft,setDraft]=useState(null),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false);
  const [year,setYear]=useState('all'),[query,setQuery]=useState('');
  async function load(){setData(await request('/festival-greetings'));}
  useEffect(()=>{let alive=true;request('/festival-greetings').then(r=>{if(alive)setData(r)}).catch(e=>{if(alive)setError(e.message)});return()=>{alive=false}},[]);
  async function toggle(){
    const enabled=!data.enabled;
    if(!await confirmAction({title:enabled?'Enable scheduled greetings?':'Pause festival greetings?',
      message:enabled?'Eligible users will receive scheduled greetings during their configured IST delivery windows. An event due now may start immediately.':'Stops new greeting batches and pending push attempts. A push already in flight cannot be recalled.',confirmLabel:enabled?'Enable greetings':'Pause greetings'}))return;
    setBusy(true);setError('');setNotice('');
    try{await request('/festival-greetings/settings',{method:'PUT',body:{enabled}});await load();setNotice(enabled?'Festival greetings enabled.':'Festival greetings paused.');}
    catch(e){setError(e.message)}finally{setBusy(false)}
  }
  function edit(e){setDraft({...e,existing:true,messages:[...e.messages]});setError('');setNotice('')}
  async function save(e){
    e.preventDefault();setBusy(true);setError('');setNotice('');
    try{
      const {key,day,local_time,title,messages,enabled,confirmed}=draft;
      if(!draft.existing&&data.events.some(e=>e.key===key))throw new Error('This festival key already exists. Edit the existing event instead.');
      if(new Set(messages.map(x=>x.trim().toLowerCase())).size!==5||messages.some(x=>!x.trim()))throw new Error('Enter five different, non-empty messages.');
      await request('/festival-greetings/events',{method:'PUT',body:{key,day,local_time,title,messages,enabled,confirmed}});
      setDraft(null);await load();setNotice('Festival saved.');
    }catch(e){setError(e.message)}finally{setBusy(false)}
  }
  return <div className="festival-workspace"><ConfirmDialogHost/>
    {error&&<div role="alert" className="festival-error">{error} <button type="button" className="bare" onClick={()=>{setError('');load().catch(e=>setError(e.message))}}>Reload</button></div>}
    {notice&&<p role="status" className="festival-notice">{notice}</p>}
    {!data?<section className="panel">Loading festival calendar…</section>:<>
    <section className="panel festival-control">
      <div className="festival-control-title"><span className="festival-symbol"><BellRing size={26}/></span><div><h2>Automatic festival wishes</h2><p>{data.enabled?'Scheduled greetings enabled':'Scheduled greetings paused'} · Indian Standard Time</p></div></div>
      <div><span className={'festival-pill '+(data.configured?'ready':'pending')}>{data.configured?'Push configuration available':'Backend configuration required'}</span><button type="button" className="primary" disabled={busy||(!data.configured&&!data.enabled)} onClick={toggle}>{data.enabled?'Pause greetings':'Enable greetings'}</button></div>
    </section>
    <section className="panel">
      <div className="festival-toolbar"><div><h2>Festival calendar</h2><p>Five greeting variations per festival. One randomly selected message per eligible account.</p></div><button type="button" className="primary" disabled={busy} onClick={()=>{setDraft(empty(year==='all'?String(new Date().getFullYear()):year));setError('')}}><Plus size={16}/> Add festival</button></div>
      <div className="festival-filters"><label>Year<select value={year} onChange={e=>setYear(e.target.value)}><option value="all">All years</option>{[...new Set(data.events.map(e=>e.day.slice(0,4)))].map(y=><option key={y}>{y}</option>)}</select></label><label>Search festivals<input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Festival name"/></label><button type="button" className="bare" disabled={busy} onClick={()=>load().catch(e=>setError(e.message))}>Update delivery counts</button></div>
      <div className="table-scroll"><table><thead><tr><th>Festival</th><th>Date & time (IST)</th><th>Status</th><th>Push delivery</th><th>Action</th></tr></thead><tbody>
      {data.events.filter(e=>(year==='all'||e.day.startsWith(year))&&e.title.toLowerCase().includes(query.toLowerCase())).map(e=>{
        const c=e.counts||{},total=Object.values(c).reduce((a,b)=>a+b,0);
        return <tr key={e.key}><td><strong>{e.title}</strong><small>5 messages</small></td><td>{dateLabel(e.day)}<small>{e.local_time} IST</small></td><td><span className={'festival-pill '+(!e.confirmed?'pending':e.enabled?'ready':'')}>{!e.confirmed?'Date review required':e.completed_at?'Batch complete':e.started_at?'Started':e.enabled?(e.day<todayIST()?'Date passed':'Scheduled'):'Disabled'}</span></td><td><strong>{total} inbox</strong><small>{c.accepted||0} FCM accepted · {c.queued||0} queued</small><small>{c.skipped||0} skipped · {(c.unknown||0)+(c.sending||0)} uncertain/in flight</small></td><td><button type="button" className="bare" onClick={()=>edit(e)}>Manage</button></td></tr>})}
      </tbody></table></div>
      <p className="festival-footnote"><ShieldCheck size={17}/> Provider acceptance is not handset delivery. Ambiguous attempts are not retried to avoid duplicate greetings. Check dates that vary by region or lunar observation before enabling.</p>
    </section></>}
    {draft&&<section className="panel festival-editor" aria-label="Festival editor"><form onSubmit={save}>
      <div className="festival-toolbar"><h2><CalendarDays size={20}/> {draft.started_at?'Manage started festival':'Edit festival'}</h2><button type="button" className="bare" onClick={()=>setDraft(null)}>Cancel</button></div>
      <div className="festival-fields">
      <label>Event key<input required pattern="[a-z0-9][a-z0-9-]{1,70}-20[0-9]{2}" value={draft.key} readOnly={!!draft.existing} onChange={e=>setDraft({...draft,key:e.target.value})} placeholder="festival-name-2028"/></label>
      <label>Festival date<input required type="date" value={draft.day} disabled={!!draft.started_at} onChange={e=>setDraft({...draft,day:e.target.value})}/></label>
      <label>Time (IST)<input required type="time" value={draft.local_time} disabled={!!draft.started_at} onChange={e=>setDraft({...draft,local_time:e.target.value})}/></label>
      </div>
      <label>Notification title<input required maxLength={100} value={draft.title} disabled={!!draft.started_at} onChange={e=>setDraft({...draft,title:e.target.value})}/></label>
      {draft.messages.map((m,i)=><label key={i}>Greeting {i+1} <small>{m.length}/150</small><textarea required maxLength={150} rows={2} value={m} disabled={!!draft.started_at} onChange={e=>setDraft({...draft,messages:draft.messages.map((v,j)=>j===i?e.target.value:v)})}/></label>)}
      <label className="festival-check"><input type="checkbox" checked={draft.confirmed} disabled={!!draft.started_at} onChange={e=>setDraft({...draft,confirmed:e.target.checked,enabled:e.target.checked&&draft.enabled})}/> I have verified the festival date.</label>
      <label className="festival-check"><input type="checkbox" checked={draft.enabled} disabled={!draft.confirmed} onChange={e=>setDraft({...draft,enabled:e.target.checked})}/> Enable this event</label>
      <button type="submit" className="primary" disabled={busy}><Save size={16}/> Save festival</button>
    </form></section>}
  </div>
}

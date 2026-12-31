import React,{useEffect,useState} from 'react';
import {ArrowUpRight,BedDouble,Building2,CalendarDays,CheckCircle2,ClipboardList,Clock,Plus,Users,Wallet,Wrench} from 'lucide-react';
import {useBackgroundRefresh} from './useBackgroundRefresh.js';
const cash=new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:2});
const fmt=v=>v===undefined||v===null?'—':cash.format(Number(v));
function monthLabel(value){return new Date(value+'-15T12:00:00Z').toLocaleDateString('en-IN',{month:'short',year:'2-digit',timeZone:'Asia/Kolkata'})}
function initialMonth(){const parts=new Intl.DateTimeFormat('en-IN',{month:'2-digit',year:'numeric',timeZone:'Asia/Kolkata'}).formatToParts(new Date());return parts.find(p=>p.type==='year').value+'-'+parts.find(p=>p.type==='month').value}
export default function OwnerOverview({api,setTab,me,token}){
  const [data,setData]=useState(null),[properties,setProperties]=useState([]),[error,setError]=useState(''),[property,setProperty]=useState('all'),[period,setPeriod]=useState(initialMonth);
  const path='/v3/owner-dashboard?'+new URLSearchParams({period,...(property==='all'?{}:{property_id:property})});
  async function load(signal){try{const d=await api(path,{signal});if(!signal?.aborted){setData(d);setProperties(d.properties||[]);setError('')}}catch(e){if(!signal?.aborted)setError(e.message)}}
  useEffect(()=>{setData(null);const c=new AbortController();load(c.signal);return()=>c.abort()},[path,token]);
  useBackgroundRefresh(signal=>load(signal),true,token+path);
  const occupied=data?.assigned_beds??0,capacity=data?.beds??0,percent=capacity?Math.min(100,Math.round(100*occupied/capacity)):0;
  const trend=data?.trend||[],max=Math.max(1,...trend.map(m=>Math.max(Number(m.billed),Number(m.collected))));
  const metrics=[['Residents',data?.active_residents,Users,'Residents'],['Monthly rent billed',fmt(data?.rent?.billed),ClipboardList,'Rent & Dues'],['Collected',fmt(data?.rent?.collected),Wallet,'Rent & Dues'],['Outstanding',fmt(data?.rent?.outstanding),Clock,'Rent & Dues']];
  return <div className="owner-overview">
    <div className="overview-toolbar"><div><h2>{me?.name?`Welcome, ${me.name.split(' ')[0]}`:'Your workspace'}</h2><small>{me?.tenant?.name||'Stay Sync Manage'}</small></div>
      <div className="overview-filters"><label><span>Property</span><select value={property} onChange={e=>setProperty(e.target.value)}><option value="all">All properties</option>{properties.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label><label><span>Billing month</span><input type="month" required value={period} onChange={e=>e.target.value&&setPeriod(e.target.value)}/></label></div>
    </div>
    {error&&<div className="error" role="alert">{error}<button className="secondary" onClick={()=>load()}>Retry</button></div>}
    <div className="overview-metrics">{metrics.map(([label,value,Icon,tab],i)=><button type="button" key={label} className={'overview-metric metric-'+i} onClick={()=>setTab(tab)}><span><Icon size={20}/><ArrowUpRight size={17}/></span><div><small>{label}</small><strong>{value??'—'}</strong></div></button>)}</div>
    <div className="overview-bento">
      <section className="overview-rent"><div className="overview-head"><div><h2>Rent performance</h2><small>Last 6 billing months</small></div><button className="overview-link" onClick={()=>setTab('Rent & Dues')}>Rent ledger <ArrowUpRight size={15}/></button></div>
        <div className="overview-chart-key"><span><i/> Billed</span><span><i/> Collected</span></div>
        {data?<div className="overview-chart" role="img" aria-label={trend.map(m=>`${m.period}: billed ${fmt(m.billed)}, collected ${fmt(m.collected)}`).join('; ')}>{trend.map(m=><div key={m.period} className="overview-bar-group"><div className="overview-bars"><div style={{height:100*Number(m.billed)/max+'%'}} title={fmt(m.billed)}/><div style={{height:100*Number(m.collected)/max+'%'}} title={fmt(m.collected)}/></div><small>{monthLabel(m.period)}</small></div>)}</div>:<p>Loading rent records…</p>}
        {data&&trend.every(m=>Number(m.billed)===0)&&<small>No rent billed in this period.</small>}
        {property!=='all'&&<small>Past rent is attributed to current resident assignments.</small>}
      </section>
      <section className="overview-occupancy"><div className="overview-head"><h2>Bed occupancy</h2><BedDouble size={21}/></div><div className="occupancy-ring" style={{'--occupancy':percent+'%'}}><div><strong>{data?percent+'%':'—'}</strong><small>Assigned</small></div></div>
        <dl><div><dt>Assigned beds</dt><dd>{data?.assigned_beds??'—'}</dd></div><div><dt>Unassigned beds</dt><dd>{data?.vacant_beds??'—'}</dd></div><div><dt>Rooms</dt><dd>{data?.rooms??'—'}</dd></div></dl><small>Monthly resident allocations; short-stay reservations are separate.</small>
        <button className="overview-link" onClick={()=>setTab('Rooms & Beds')}>Manage rooms <ArrowUpRight size={15}/></button>
      </section>
      <section className="overview-tasks"><h2>Needs attention</h2><button onClick={()=>setTab('Rent & Dues')}><span className="task-icon task-amber"><Wallet size={20}/></span><span>Payments to verify</span><b>{data?.pending_payments??'—'}</b><ArrowUpRight size={16}/></button><button onClick={()=>setTab('Complaints')}><span className="task-icon task-purple"><Wrench size={20}/></span><span>Open complaints</span><b>{data?.open_complaints??'—'}</b><ArrowUpRight size={16}/></button><button onClick={()=>setTab('Residents')}><span className="task-icon task-blue"><Users size={20}/></span><span>Unassigned residents</span><b>{data?.unassigned_residents??'—'}</b><ArrowUpRight size={16}/></button></section>
      <section className="overview-quick"><h2>Quick actions</h2><div>{[['Residents',Users,'Manage residents'],['Properties',Building2,'Properties'],['Rent & Dues',Wallet,'Rent & dues'],['Announcements',Plus,'Publish notice']].map(([key,Icon,label])=><button key={key} onClick={()=>setTab(key)}><Icon size={22}/>{label}<ArrowUpRight size={15}/></button>)}</div></section>
      <section className="overview-recent"><div className="overview-head"><h2>Recent payments</h2><button className="overview-link" onClick={()=>setTab('Rent & Dues')}>View ledger <ArrowUpRight size={15}/></button></div>{data?.recent_payments?.length?<div className="overview-table"><table><thead><tr><th>Resident</th><th>Date</th><th>Amount</th><th>Status</th></tr></thead><tbody>{data.recent_payments.map(p=><tr key={p.id}><td><strong>{p.name}</strong></td><td>{new Date(p.created_at+(p.created_at.endsWith('Z')||p.created_at.includes('+')?'':'Z')).toLocaleDateString('en-IN',{timeZone:'Asia/Kolkata'})}</td><td>{fmt(p.amount)}</td><td><span className={'overview-status '+p.status}>{p.status}</span></td></tr>)}</tbody></table></div>:<p>{data?'No payments recorded yet.':'Loading payment history…'}</p>}</section>
    </div>
  </div>;
}

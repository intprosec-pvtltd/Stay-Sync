import React,{useEffect,useMemo,useState,useRef} from 'react';
import {BedDouble,CalendarDays,Clock,Wallet,Search,AlertCircle,ArrowLeft,ArrowRight} from 'lucide-react';
import {useBackgroundRefresh} from './useBackgroundRefresh';
import './short-stay-admin.css';
import {bookingSummary,filterBookings,statusLabel,money} from './short-stay-admin.mjs';
const PAGE_SIZE=20;
const statuses=['requested','approved','checked_in','checkout_requested','completed','rejected','cancelled','no_show'];
export default function ShortStay({apiBase,token}){
 const [data,setData]=useState(null),[error,setError]=useState(''),[query,setQuery]=useState(''),[status,setStatus]=useState(''),[property,setProperty]=useState(''),[page,setPage]=useState(0);
 const seq=useRef(0);
 async function load(signal){const current=++seq.current;try{const r=await fetch(`${apiBase}/api/platform/short-stay`,{headers:{Authorization:`Bearer ${token}`},signal,cache:'no-store'});if(!r.ok)throw Error('Unable to load short-stay bookings.');const next=await r.json();if(!signal?.aborted&&seq.current===current){setData(next);setError('')}}catch(e){if(!signal?.aborted&&seq.current===current)setError(e.message)}}
 useEffect(()=>{const abort=new AbortController();setData(null);load(abort.signal);return()=>{abort.abort();seq.current++}},[apiBase,token]);
 useBackgroundRefresh(load,true,`${apiBase}:${token}`,30000);
 const rows=data?.bookings||[];
 const summary=bookingSummary(rows);
 const properties=useMemo(()=>[...new Set(rows.map(b=>b.property_name).filter(Boolean))].sort(),[data]);
 const filtered=filterBookings(rows,{query,status,property});
 const pages=Math.max(1,Math.ceil(filtered.length/PAGE_SIZE)),currentPage=Math.min(page,pages-1);
 const visible=filtered.slice(currentPage*PAGE_SIZE,(currentPage+1)*PAGE_SIZE);
 function change(setter,value){setter(value);setPage(0)}
 const metrics=[['Recent bookings',summary.total,CalendarDays,'Latest 1,000 records'],['Awaiting approval',summary.requested,Clock,'Requests for owner review'],['Currently staying',summary.staying,BedDouble,'Checked in / checkout requested'],['Overdue checkout',summary.overdue,AlertCircle,'Requires follow-up'],['Net collected',money(summary.net),Wallet,'Payments less refunds']];
 return <div className="ss-admin">
  {error&&<div className="panel ss-error" role="alert"><AlertCircle size={20}/><div><strong>Unable to update booking information</strong><p>{error} {data?'Showing the last successful update.':''} The dashboard will retry automatically.</p></div></div>}
  <div className="ss-metrics">{metrics.map(([label,value,Icon,help])=><article className="panel ss-metric" key={label}><div className="ss-metric-icon"><Icon size={20}/></div><span>{label}</span><strong>{data?value:'—'}</strong><small>{help}</small></article>)}</div>
  <section className="panel ss-bookings"><header className="ss-heading"><div><h2 title="Latest 1,000 bookings across all properties">Booking register</h2></div><span className="ss-count">{data?`${filtered.length} matching`:'Loading'}</span></header>
  <div className="ss-filters"><label>Search bookings<div className="ss-search"><Search size={18}/><input value={query} onChange={e=>change(setQuery,e.target.value)} placeholder="Booking ID, property or room"/></div></label><label>Booking status<select value={status} onChange={e=>change(setStatus,e.target.value)}><option value="">All statuses</option>{statuses.map(v=><option key={v} value={v}>{statusLabel(v)}</option>)}<option value="overdue">Overdue checkout</option></select></label><label>Property<select value={property} onChange={e=>change(setProperty,e.target.value)}><option value="">All properties</option>{properties.map(v=><option key={v}>{v}</option>)}</select></label><button className="outline" disabled={!query&&!status&&!property} onClick={()=>{setQuery('');setStatus('');setProperty('');setPage(0)}}>Clear filters</button></div>
  {!data&&!error?<div className="ss-empty" role="status">Loading bookings…</div>:data&&filtered.length===0?<div className="ss-empty"><div className="ss-empty-icon"><CalendarDays size={32}/></div><h3>{rows.length?'No matching bookings':'No short-stay bookings yet'}</h3><p>{rows.length?'Adjust your search or filters to see other bookings.':'New reservations will appear here after a request is received from Stay Sync Explore.'}</p></div>:data&&<div className="ss-table"><table><thead><tr>{['Booking','Property / room','Stay dates','Status','Total','Net paid','Email'].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{visible.map(b=><tr key={b.id}><td><strong className="ss-id">{b.id}</strong><small>{b.guests} guest{b.guests===1?'':'s'}</small></td><td><strong>{b.property_name}</strong><small>{b.room_name}</small></td><td><span>{b.arrival}</span><small>to {b.departure}</small></td><td><span className={`ss-status ss-${b.status}`}>{statusLabel(b.status)}</span>{b.overdue&&<small className="ss-overdue">Overdue checkout</small>}</td><td>{money(b.total)}</td><td>{money(Number(b.paid||0)-Number(b.refunded||0))}</td><td><span className={`ss-status ss-mail-${b.email_status}`}>{statusLabel(b.email_status)}</span></td></tr>)}</tbody></table></div>}
  {data&&filtered.length>0&&<div className="ss-pagination"><span>Showing {currentPage*PAGE_SIZE+1}–{Math.min((currentPage+1)*PAGE_SIZE,filtered.length)} of {filtered.length}</span><div><button className="outline" aria-label="Previous page" disabled={currentPage===0} onClick={()=>setPage(currentPage-1)}><ArrowLeft size={16}/> Previous</button><span>Page {currentPage+1} of {pages}</span><button className="outline" aria-label="Next page" disabled={currentPage+1>=pages} onClick={()=>setPage(currentPage+1)}>Next <ArrowRight size={16}/></button></div></div>}
  </section>
 </div>
}

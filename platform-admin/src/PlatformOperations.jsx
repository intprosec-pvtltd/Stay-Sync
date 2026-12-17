import React, {useEffect, useRef, useState} from 'react';
import {useBackgroundRefresh} from './useBackgroundRefresh';

async function platformRequest(apiBase, token, path, options = {}) {
  const {body, download, ...requestOptions} = options;
  const response = await fetch(`${apiBase}/api/platform${path}`, {
    ...requestOptions,
    headers: {Authorization: `Bearer ${token}`, ...(body ? {'Content-Type': 'application/json'} : {})},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (download && response.ok) return response.blob();
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check the fields and try again.');
  return data;
}

const inr = new Intl.NumberFormat('en-IN', {
  style: 'currency', currency: 'INR', maximumFractionDigits: 6,
});
const money = value => value == null ? 'Pending' : inr.format(value / 1000000);
const micros = value => Math.round(Number(value) * 1000000);
const major = value => value == null ? '' : String(value / 1000000);
const thisMonth = () => new Date().toISOString().slice(0, 7);

function DataTable({columns, rows, rowKey}) {
  return <div className="platform-operations-table"><table>
    <thead><tr>{columns.map(([label]) => <th key={label}>{label}</th>)}</tr></thead>
    <tbody>{rows.map(row => <tr key={rowKey(row)}>
      {columns.map(([label, render]) => <td key={label}>{render(row)}</td>)}
    </tr>)}</tbody>
  </table></div>;
}

function Amount({name, label, value, required = true, min = 0}) {
  return <label>{label}<input name={name} type="number" min={min} step="0.000001"
    defaultValue={major(value)} required={required}/></label>;
}

export function ApiCostManagement({apiBase, token, refreshKey}) {
  const [month, setMonth] = useState(thisMonth);
  const [months, setMonths] = useState([]);
  const [data, setData] = useState(null);
  const [provider, setProvider] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const [filter, setFilter] = useState('');
  const [groupBy, setGroupBy] = useState('detail');
  const [copyMonth,setCopyMonth]=useState('');
  const [notice,setNotice]=useState('');
  const request = (path, options) => platformRequest(apiBase, token, `/api-costs${path}`, options);

  useEffect(() => {
    let ignore = false;
    Promise.all([request('/months'), request(`/${month}`)]).then(([history, report]) => {
      if (!ignore) { setMonths(history); setData(report); }
    }).catch(err => { if (!ignore) setError(err.message); });
    return () => { ignore = true; };
  }, [apiBase, token, month, revision, refreshKey]);

  useBackgroundRefresh(async signal=>{if(busy||['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName))return;try{const [history,report]=await Promise.all([request('/months',{signal}),request(`/${month}`,{signal})]);if(!signal.aborted){setMonths(history);setData(report)}}catch{/* Keep last report */}},true,month,30000);

  async function run(action) {
    setError('');setNotice('');
    setBusy(true);
    try { await action(); } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  function save(event, kind) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const budget = fields.get('budget');
    const body = kind === 'rates'
      ? {unit_micros: micros(fields.get('unit')), free_units: Number(fields.get('free')),
        budget_micros: budget ? micros(budget) : null}
      : {billed_micros: micros(fields.get('billed')), reference: fields.get('reference')};
    return run(async () => {
      await request(`/${month}/${kind}/${provider}`, {method: 'PUT', body});
      setRevision(value => value + 1);
    });
  }

  function downloadCsv() {
    return run(async () => {
      const url = URL.createObjectURL(await request(`/${month}/export`, {download: true}));
      const link = document.createElement('a');
      link.href = url;
      link.download = `api-costs-${month}.csv`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
  }

  const report = data?.month === month ? data : null;
  const selected = report?.providers.find(row => row.provider === provider);
  const usage = ((groupBy === 'detail' ? report?.usage : report?.breakdowns[groupBy]) || []).filter(row => Object.values(row).some(
    value => String(value ?? 'unattributed').toLowerCase().includes(filter.toLowerCase())));
  return <div className="platform-operations">
    <section className="panel">
      <div className="platform-operations-controls">
        <label>Report month<input type="month" value={month} disabled={busy}
          onChange={event => { if (event.target.value) { setError(''); setMonth(event.target.value); } }}/></label>
        <label>Recorded history<select value={months.includes(month) ? month : ''} disabled={busy}
          onChange={event => { if (event.target.value) { setError(''); setMonth(event.target.value); } }}>
          <option value="">Choose a month</option>
          {months.map(value => <option key={value}>{value}</option>)}
        </select></label>
        
        <button type="button" disabled={!report || busy} onClick={downloadCsv}>Export CSV</button>
      </div>
      {error && <p role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}
      {!report && !error && <p>Loading report…</p>}
      {report && <div className="platform-operations-metrics">
        {[
          ['Paid subscription revenue', report.revenue_micros],
          ['Estimated API cost', report.estimated_micros],
          ['Reconciled API cost', report.billed_micros],
          ['Estimated contribution', report.estimated_margin_micros],
          ['Reconciled contribution', report.actual_margin_micros],
        ].map(([label, value]) => <div key={label}><span>{label}</span><strong>{money(value)}</strong></div>)}
      </div>}
    </section>
    {report && <>
      <section className="panel">
        <h2>Provider usage and budgets</h2>
        <p>Accepted requests include provider submissions awaiting delivery confirmation. The report uses INR and excludes GST from subscription revenue.</p>
        <DataTable rows={report.providers} rowKey={row => row.provider} columns={[
          ['Provider', row => row.provider], ['Requests', row => row.requests],
          ['Accepted', row => row.accepted], ['Delivered', row => row.delivered],
          ['Failed', row => row.failed], ['Retries', row => row.retries],
          ['Free allowance used', row => row.free_units == null ? '—' : `${row.used_free_units} / ${row.free_units}`],
          ['Estimate', row => money(row.estimated_micros)], ['Invoice', row => money(row.billed_micros)],
          ['Variance', row => money(row.variance_micros)],
          ['Budget', row => row.budget_alert ? <strong role="status">Threshold reached</strong> : row.budget_micros ? money(row.budget_micros) : '—'],
        ]}/>
      </section>
      <section className="panel">
        <h2>Rates and invoice reconciliation</h2>
        <p>Enter contracted provider rates and actual invoices. Listed providers are cost categories, not proof of an active integration. Copy rates only fills missing entries in this month.</p>
        <div className="platform-operations-controls"><label>Copy missing rates from<select value={copyMonth} onChange={e=>setCopyMonth(e.target.value)}><option value="">Choose month</option>{months.filter(m=>m!==month).map(m=><option key={m}>{m}</option>)}</select></label><button disabled={busy||!copyMonth||copyMonth===month} onClick={()=>run(async()=>{const result=await request(`/${month}/copy-rates/${copyMonth}`,{method:'POST'});setNotice(`${result.copied} rates copied.`);setRevision(v=>v+1);})}>Copy rates</button></div>
        {!report.providers.length&&<p className="mc-empty">No providers or billing records yet. Add a provider in the Configuration tab to get started.</p>}
        <label>Provider<select value={selected ? provider : ''} disabled={busy||!report.providers.length} onChange={event => setProvider(event.target.value)}>
          <option value="">Choose a provider</option>
          {report.providers.map(row => <option key={row.provider} value={row.provider}>{row.provider}</option>)}
        </select></label>
        {selected && <div className="platform-operations-forms" key={`${month}:${provider}:${revision}`}>
          <form onSubmit={event => save(event, 'rates')}>
            <Amount name="unit" label={`INR per ${selected.unit}`} value={selected.unit_micros}/>
            <label>Free monthly units<input name="free" type="number" min="0" step="1"
              defaultValue={selected.free_units ?? 0} required/></label>
            <Amount name="budget" label="Monthly budget threshold (INR)" value={selected.budget_micros} required={false} min={0.000001}/>
            <button disabled={busy}>Save rate</button>
          </form>
          <form onSubmit={event => save(event, 'invoices')}>
            <label>Invoice reference<input name="reference" maxLength="120" required defaultValue={selected.invoice_reference ?? ''}/></label>
            <Amount name="billed" label="Actual billed cost (INR)" value={selected.billed_micros}/>
            <button disabled={busy}>Reconcile invoice</button>
          </form>
        </div>}
      </section>
      <section className="panel"><h2>Usage by operation</h2><DataTable rows={report.operations||[]} rowKey={r=>`${r.provider}:${r.operation}`} columns={[["Provider",r=>r.provider],["Operation",r=>r.operation.replaceAll('_',' ')],["Requests",r=>r.requests],["Failed",r=>r.failed],["Billable estimate units",r=>r.units],["Estimated cost",r=>money(r.estimated_micros)]]}/>{!(report.operations||[]).length&&<p>No recorded operations for this month.</p>}</section>
      <section className="panel">
        <h2>Organization contribution</h2>
        <DataTable rows={report.organizations} rowKey={row => row.tenant_id} columns={[
          ['Organization ID', row => row.tenant_id ?? 'Unattributed'],
          ['Paid revenue', row => money(row.revenue_micros)], ['Estimated cost', row => money(row.estimated_micros)],
          ['Estimated contribution', row => money(row.estimated_margin_micros)],
        ]}/>
      </section>
      <section className="panel">
        <h2>Customer usage</h2>
        <label>Group by<select value={groupBy} onChange={event => setGroupBy(event.target.value)}>
          <option value="detail">Detailed usage</option><option value="user_id">User</option>
          <option value="property">PG property</option><option value="customer_status">Trial and paid status</option>
        </select></label>
        <label>Filter usage<input value={filter} onChange={event => setFilter(event.target.value)}
          placeholder="User, organization, PG, provider or plan status"/></label>
        <DataTable rows={usage} rowKey={row => [row.provider, row.user_id, row.tenant_id, row.property_id, row.customer_status].join(':')} columns={[
          ...(['detail', 'user_id'].includes(groupBy) ? [['User ID', row => row.user_id ?? 'Unattributed']] : []),
          ...(['detail', 'property'].includes(groupBy) ? [
            ['Organization ID', row => row.tenant_id ?? '—'], ['PG ID', row => row.property_id ?? '—'],
          ] : []),
          ...(['detail', 'customer_status'].includes(groupBy) ? [['Plan status', row => row.customer_status.replaceAll('_', ' ')]] : []),
          ...(groupBy === 'detail' ? [['Provider', row => row.provider]] : []), ['Requests', row => row.requests], ['Failed', row => row.failed],
          ['Estimated cost', row => money(row.estimated_micros)],
        ]}/>
        {!usage.length && <p>No usage records match.</p>}
      </section>
    </>}
  </div>;
}

export function LegacyCustomerSupport({apiBase, token, refreshKey}) {
  const [tickets, setTickets] = useState([]);
  const [selected, setSelected] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [diagnostics, setDiagnostics] = useState(null);
  const [activity, setActivity] = useState(null);
  const [clock, setClock] = useState(() => Date.now() / 1000);
  const request = (path = '', options) => platformRequest(apiBase, token, `/support/tickets${path}`, options);
  const item = tickets.find(ticket => ticket.id === selected);
  const active = item?.access_active && item.authorized_until > clock;

  useEffect(() => {
    let ignore = false;
    const load = () => request().then(rows => {
      if (!ignore) { setTickets(rows); setClock(Date.now() / 1000); }
    }).catch(err => { if (!ignore) setError(err.message); });
    load();
    const timer = setInterval(load, 10000);
    return () => { ignore = true; clearInterval(timer); };
  }, [apiBase, token, refreshKey]);

  function choose(id) {
    setSelected(id);
    setDiagnostics(null);
    setActivity(null);
    setNotice('');
    setError('');
  }

  async function run(operation) {
    setBusy(true);
    setError('');
    setNotice('');
    try { await operation(); }
    catch (err) { setError(err.message); } finally { setBusy(false); }
  }

  function create(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const body = Object.fromEntries(new FormData(form));
    return run(async () => {
      const ticket = await request('', {method: 'POST', body});
      setTickets(previous => [ticket, ...previous]);
      choose(ticket.id);
      form.reset();
    });
  }

  function update(event, action) {
    event.preventDefault();
    const form = event.currentTarget;
    const body = Object.fromEntries(new FormData(form));
    if (action === 'authorize') form.reset();
    return run(async () => {
      const read = action === 'diagnostics' || action === 'activity';
      const result = await request(`/${selected}/${action}`, {
        method: read ? 'GET' : 'POST',
        body: read ? undefined : body,
      });
      if (action === 'diagnostics') setDiagnostics({id: selected, result});
      else if (action === 'activity') setActivity(result);
      else if (action === 'request-access') setNotice('In-app approval requested. Expires in five minutes.');
      else if (action === 'send-code') setNotice('Support code sent. It expires in five minutes.');
      else {
        setTickets(previous => previous.map(ticket => ticket.id === result.id ? result : ticket));
        setClock(Date.now() / 1000);
        setDiagnostics(null);
        setActivity(null);
        setNotice({close: 'Ticket closed.', revoke: 'Support access revoked.',
          authorize: 'Customer authorization granted for 15 minutes.'}[action]);
      }
    });
  }

  return <div className="platform-operations">
    {error && <p role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    <HelpAndPermissions apiBase={apiBase} token={token}/>
    <section className="panel">
      <h2>Create a support access ticket</h2>
      <form onSubmit={create} className="platform-operations-controls">
        <label>Verified mobile<input name="phone" type="tel" autoComplete="off" required maxLength="32"/></label>
        <label>Access requested<select name="scope"><option value="account">Account status</option>
          <option value="billing">Billing status</option></select></label>
        <label>Customer issue<textarea name="issue" minLength="5" maxLength="2000" required/></label>
        <button disabled={busy}>Create ticket</button>
      </form>
    </section>
    <section className="panel">
      <h2>Your support tickets</h2>
      <label>Ticket<select value={selected} disabled={busy} onChange={event => choose(event.target.value)}>
        <option value="">Choose a ticket</option>
        {tickets.map(ticket => <option key={ticket.id} value={ticket.id}>{ticket.id} · {ticket.scope} · {ticket.status}</option>)}
      </select></label>
      {item && <div key={item.id}>
        <p>{item.issue}</p>
        <p>User {item.user_id || 'erased'} · Organization {item.tenant_id}</p>
        <p>{item.status === 'open' ? active ? `Access expires at ${new Date(item.authorized_until * 1000).toLocaleTimeString()}`
          : item.authorized_until ? 'Access expired' : 'Awaiting customer authorization' : item.status}</p>
        {item.status === 'open' && !item.authorized_until && <div className="platform-operations-forms">
          <form onSubmit={event => update(event, 'request-access')}><button disabled={busy}>Request in-app approval</button></form>
          <form onSubmit={event => update(event, 'send-code')}><button disabled={busy}>Send support code</button></form>
          <form onSubmit={event => update(event, 'authorize')}>
            <label>Customer support code<input name="code" autoComplete="off" inputMode="numeric" pattern="[0-9]{6}" maxLength="6" required/></label>
            <button disabled={busy}>Authorize access</button>
          </form>
        </div>}
        {active && <>
          <div className="platform-operations-controls">
            <form onSubmit={event => update(event, 'diagnostics')}><button disabled={busy}>View authorized diagnostics</button></form>
            <form onSubmit={event => update(event, 'revoke')}><button disabled={busy}>Revoke access</button></form>
          </div>
          {diagnostics?.id === item.id && <dl>{Object.entries(diagnostics.result).map(([key, value]) =>
            <React.Fragment key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{value == null ? '—' : typeof value === 'boolean' ? value ? 'Yes' : 'No' : value}</dd></React.Fragment>)}</dl>}
        </>}
        {item.status !== 'closed' && <form onSubmit={event => update(event, 'close')} className="platform-operations-controls">
          <label>Resolution notes<textarea name="resolution" required minLength="5" maxLength="2000"/></label>
          <button disabled={busy}>Close ticket</button>
        </form>}
        {item.resolution && <p>{item.resolution}</p>}
        <form onSubmit={event => update(event, 'activity')}><button disabled={busy}>View ticket activity</button></form>
        {activity && <ul>{activity.map((entry, index) => <li key={index}>
          {new Date(entry.at.endsWith('Z') || entry.at.includes('+') ? entry.at : entry.at + 'Z').toLocaleString()}
          {' · '}{entry.action.replaceAll('_', ' ')}
        </li>)}</ul>}
      </div>}
    </section>
  </div>;
}

export function CustomerSupport({apiBase, token}) {return <div className="platform-operations mc"><HelpAndPermissions apiBase={apiBase} token={token}/></div>}

function HelpAndPermissions({apiBase, token}) {
  const [tickets,setTickets]=useState([]), [permissions,setPermissions]=useState([]), [error,setError]=useState(''), [busy,setBusy]=useState(false),[notice,setNotice]=useState('');
  const [status,setStatus]=useState(''),[category,setCategory]=useState(''),[search,setSearch]=useState(''),[page,setPage]=useState(0),[selected,setSelected]=useState(''),[summary,setSummary]=useState({}),[revision,setRevision]=useState(0);
  const [agents,setAgents]=useState([]),[timeline,setTimeline]=useState(null);
  const refreshing=useRef(false), ticketSeq=useRef(0);
  const request=(path,options)=>platformRequest(apiBase,token,path,options);
  const label=v=>String(v??'').replaceAll('_',' '),when=v=>v?new Date(v*1000).toLocaleString():'—';
  const item=tickets.find(t=>t.id===selected);
  useEffect(()=>{let ignore=false;setBusy(true);setError('');const q=new URLSearchParams({offset:String(page),limit:'50',...(status?{status}:{}),...(category?{category}:{}),...(search?{search}:{})});Promise.all([request(`/support/help?${q}`),request('/support/help/summary')]).then(([t,s])=>{if(!ignore){setTickets(t);setSummary(s);}}).catch(e=>{if(!ignore)setError(e.message);}).finally(()=>{if(!ignore)setBusy(false);});return()=>{ignore=true;};},[apiBase,token,status,category,page,revision,search]);
  useEffect(()=>{let ignore=false;request('/notification-permissions').then(p=>{if(!ignore)setPermissions(p);}).catch(e=>{if(!ignore)setError(`Notification permissions: ${e.message}`);});return()=>{ignore=true;};},[apiBase,token,revision]);
  useEffect(()=>{let ignore=false;request('/support/help/agents').then(r=>{if(!ignore)setAgents(r)}).catch(e=>{if(!ignore)setError(e.message)});return()=>{ignore=true}},[apiBase,token]);
  useEffect(()=>{let ignore=false;setTimeline(null);if(selected)request(`/support/help/${selected}/timeline`).then(r=>{if(!ignore)setTimeline(r)}).catch(e=>{if(!ignore)setError(e.message)});return()=>{ignore=true}},[apiBase,token,selected,revision]);
  useBackgroundRefresh(async signal=>{if(busy||refreshing.current||page!==0||['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName))return;const seq=++ticketSeq.current;const q=new URLSearchParams({offset:'0',limit:'50',...(status?{status}:{}),...(category?{category}:{}),...(search?{search}:{})});refreshing.current=true;try{const [r,s]=await Promise.all([request(`/support/help?${q}`,{signal}),request('/support/help/summary',{signal})]);if(!signal.aborted&&seq===ticketSeq.current){setTickets(r);setSummary(s)}}catch{/* retain list */}finally{refreshing.current=false}},true,`${status}:${category}:${search}:${page}:${revision}`,15000);
  async function extra(action,body){if(!item||busy)return;setBusy(true);ticketSeq.current++;try{await request(`/support/help/${item.id}/${action}`,{method:'POST',body});setRevision(v=>v+1);setNotice('Ticket updated.');return true}catch(e){setError(e.message);return false}finally{setBusy(false)}}
  async function attach(e){const f=e.target.files?.[0];e.target.value='';if(!f)return;if(f.size>2*1024*1024){setError('Choose a file up to 2 MB.');return}const reader=new FileReader();reader.onload=()=>extra('attachments',{name:f.name,content:String(reader.result).split(',')[1]});reader.onerror=()=>setError('Could not read file');reader.readAsDataURL(f)}
  async function downloadFile(f){try{const r=await request(`/support/help/${item.id}/attachments/${f.id}`);const b=Uint8Array.from(atob(r.content),c=>c.charCodeAt(0));const url=URL.createObjectURL(new Blob([b],{type:r.mime}));const a=document.createElement('a');a.href=url;a.download=r.name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){setError(e.message)}}
  async function exportTickets(){try{const blob=await request('/support/help/export',{download:true});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='support-tickets.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){setError(e.message)}}
  async function act(action,body){if(!item||busy)return;ticketSeq.current++;setBusy(true);setError('');setNotice('');try{const result=await request(`/support/help/${item.id}/${action}`,{method:'POST',body});setTickets(old=>old.map(t=>t.id===result.id?result:t));setNotice('Ticket updated.');setRevision(v=>v+1);return true;}catch(e){setError(e.message);return false;}finally{setBusy(false);}}
  return <><section className="panel help-desk"><header><div><p className="help-kicker">CUSTOMER SERVICE</p><h2>Ticket management</h2><p>Track customer requests, assign ownership, respond and resolve issues. Account Assistance is managed separately using customer consent.</p></div><button className="primary" disabled={busy} onClick={exportTickets}>Export tickets</button></header>
  {error&&<p role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}
  <div className="platform-operations-metrics">{['open','in_progress','waiting_customer','closed'].map(s=><div key={s}><span>{label(s)}</span><strong>{summary[s]??0}</strong></div>)}</div>
  <div className="platform-operations-controls"><label>Status<select value={status} onChange={e=>{setStatus(e.target.value);setPage(0);setSelected('');}}><option value="">All statuses</option>{['open','in_progress','waiting_customer','closed'].map(s=><option key={s} value={s}>{label(s)}</option>)}</select></label><label>Category<select value={category} onChange={e=>{setCategory(e.target.value);setPage(0);setSelected('');}}><option value="">All categories</option>{['account','payment','technical','other'].map(s=><option key={s}>{s}</option>)}</select></label><label>Search tickets<input value={search} onChange={e=>{setSearch(e.target.value);setPage(0);setSelected('')}} placeholder="Ticket ID, subject, name, email"/></label></div>
  {busy&&<p role="status">Updating tickets…</p>}
  <DataTable rows={tickets} rowKey={t=>t.id} columns={[["Ticket",t=><button className="help-link" onClick={()=>setSelected(t.id)}>{t.subject||t.id}</button>],["Status",t=><span className={`help-pill status-${t.status}`}>{label(t.status)}</span>],["Priority",t=>label(t.priority)],["Customer",t=><><strong>{t.customer_name||`User ${t.user_id}`}</strong><small>{t.customer_role||''} · PG {t.tenant_id}</small></>],["Assigned agent",t=>agents.find(a=>a.id===t.assignee_id)?.name||'Unassigned'],["SLA",t=>t.overdue?'Overdue':'—'],["Updated",t=>when(t.updated_at)]]}/>
  {!busy&&!tickets.length&&<p>No tickets match this page.</p>}<div className="platform-operations-controls"><button disabled={busy||page===0} onClick={()=>{setPage(Math.max(0,page-50));setSelected('');}}>Previous</button><button disabled={busy||tickets.length<50} onClick={()=>{setPage(page+50);setSelected('');}}>Next</button></div>
  {item&&<article className="help-detail" key={item.id}><div className="ui-detail-heading"><span className="ui-eyebrow">TICKET DETAILS</span><h3>{item.subject}</h3></div><p>{item.customer_name} · {item.customer_email} · {item.customer_role}</p><p>Ticket {item.id} · {label(item.category)} · {label(item.status)}</p><div className="platform-operations-controls"><label>Assigned engineer<select value={item.assignee_id??''} disabled={busy} onChange={e=>extra('assign',{admin_id:e.target.value?Number(e.target.value):null})}><option value="">Unassigned</option>{agents.map(a=><option value={a.id} key={a.id}>{a.name}</option>)}</select></label>{item.assignee_id&&<button disabled={busy} onClick={()=>act('update',{assign_to_me:false})}>Release assignment</button>}<label>Priority<select disabled={busy} value={item.priority||'normal'} onChange={e=>act('update',{priority:e.target.value})}>{['low','normal','high','urgent'].map(p=><option key={p}>{p}</option>)}</select></label>{item.status==='closed'?<button disabled={busy} onClick={()=>act('update',{status:'open'})}>Reopen</button>:<><button disabled={busy} onClick={()=>act('update',{status:'in_progress'})}>In progress</button><button disabled={busy} onClick={()=>act('update',{status:'waiting_customer'})}>Waiting for customer</button></>}</div>
  <div className="help-thread">{item.messages.map((m,i)=><div key={i} className={`help-message ${m.sender==='support'?'agent':''}`}><strong>{m.sender==='support'?'Support':'Customer'}</strong><small>{when(m.created_at)}</small><p>{m.body}</p></div>)}</div>{item.resolution&&<p><strong>Resolution:</strong> {item.resolution}</p>}<p>First response: {item.first_response_seconds==null?'Awaiting reply':`${Math.round(item.first_response_seconds/60)} min`} · Rating: {item.rating==null?'Not rated':`${item.rating}/5`}</p><h4>Attachments</h4>{(item.attachments||[]).map(f=><button key={f.id} className="outline" onClick={()=>downloadFile(f)}>{f.name}</button>)}{item.status!=='closed'&&<label>Attach PDF or screenshot (2 MB)<input type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={attach}/></label>}<h4>Internal engineering notes</h4>{(timeline?.notes||[]).map((n,i)=><p key={i}>{n.body} — {when(n.created_at)}</p>)}<form onSubmit={async e=>{e.preventDefault();const form=e.currentTarget;if(await extra('notes',{body:new FormData(form).get('body')}))form.reset()}}><label>Private note<textarea required name="body" maxLength={2000}/></label><button disabled={busy}>Add internal note</button></form><h4>Activity timeline</h4>{(timeline?.audit||[]).map((a,i)=><p key={i}>{label(a.action)} · {new Date(a.at).toLocaleString()}</p>)}
  {item.status!=='closed'&&<div className="platform-operations-forms"><form onSubmit={async e=>{e.preventDefault();const f=e.currentTarget;const body=new FormData(f).get('body');if(await act('reply',{body}))f.reset();}}><label>Reply<textarea name="body" required maxLength="2000"/></label><button disabled={busy}>Send reply</button></form><form onSubmit={async e=>{e.preventDefault();const f=e.currentTarget;const resolution=new FormData(f).get('resolution');if(await act('update',{status:'closed',resolution}))f.reset();}}><label>Resolution notes<textarea name="resolution" required minLength="5" maxLength="2000"/></label><button disabled={busy}>Resolve & close</button></form></div>}</article>}
  </section><section className="panel"><h2>Notification permission — last reported</h2><p>Device settings may change after reporting. Unknown means no report; unconfigured means Firebase unavailable in the build.</p><DataTable rows={permissions} rowKey={p=>p.user_id} columns={[["User",p=>`${p.name} (${p.user_id})`],["Role",p=>p.role],["PG",p=>p.tenant_id],["Status",p=>p.status],["Reported",p=>p.updated_at?new Date(p.updated_at).toLocaleString():'—']]}/></section></>;
}

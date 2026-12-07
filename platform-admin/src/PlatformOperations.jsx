import React, {useEffect, useState} from 'react';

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
  const [provider, setProvider] = useState('twilio');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const [filter, setFilter] = useState('');
  const [groupBy, setGroupBy] = useState('detail');
  const request = (path, options) => platformRequest(apiBase, token, `/api-costs${path}`, options);

  useEffect(() => {
    let ignore = false;
    Promise.all([request('/months'), request(`/${month}`)]).then(([history, report]) => {
      if (!ignore) { setMonths(history); setData(report); }
    }).catch(err => { if (!ignore) setError(err.message); });
    return () => { ignore = true; };
  }, [apiBase, token, month, revision, refreshKey]);

  async function run(action) {
    setError('');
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
      {error && <p role="alert">{error}</p>}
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
        <label>Provider<select value={provider} disabled={busy} onChange={event => setProvider(event.target.value)}>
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

export function CustomerSupport({apiBase, token, refreshKey}) {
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

function HelpAndPermissions({apiBase, token}) {
  const [tickets,setTickets]=useState([]), [permissions,setPermissions]=useState([]), [error,setError]=useState(''), [busy,setBusy]=useState(false);
  const request=(path,options)=>platformRequest(apiBase,token,path,options);
  async function load(){try {const [t,p]=await Promise.all([request('/support/help'),request('/notification-permissions')]);setTickets(t);setPermissions(p);setError('');}catch(e){setError(e.message);}}
  useEffect(()=>{load();const id=setInterval(load,15000);return ()=>clearInterval(id);},[apiBase,token]);
  async function act(event,id,action){event.preventDefault();const form=event.currentTarget;const body=Object.fromEntries(new FormData(form));setBusy(true);try{await request(`/support/help/${id}/${action}`,{method:'POST',body});form.reset();await load();}catch(e){setError(e.message);}finally{setBusy(false);}}
  return <><section className="panel"><h2>Customer help tickets</h2>{error&&<p role="alert">{error}</p>}<button onClick={load}>Refresh</button>{tickets.length===0&&<p>No tickets.</p>}{tickets.map(t=><details key={t.id}><summary>{t.category} · {t.status} · User {t.user_id} / PG {t.tenant_id} · {t.id}</summary>{t.messages.map((m,i)=><p key={i}><strong>{m.sender}: </strong>{m.body}</p>)}{t.status==='open'&&<><form onSubmit={e=>act(e,t.id,'reply')}><textarea name="body" required maxLength="2000"/><button disabled={busy}>Reply</button></form><form onSubmit={e=>act(e,t.id,'close')}><button disabled={busy}>Close ticket</button></form></>}</details>)}</section><section className="panel"><h2>Notification permission — last reported</h2><p>Device settings may change after reporting. Unknown means no report; unconfigured means Firebase unavailable in the build.</p><div style={{overflowX:'auto'}}><table><thead><tr><th>User</th><th>Role</th><th>PG</th><th>Status</th><th>Reported</th></tr></thead><tbody>{permissions.map(p=><tr key={p.user_id}><td>{p.name} ({p.user_id})</td><td>{p.role}</td><td>{p.tenant_id}</td><td>{p.status}</td><td>{p.updated_at?new Date(p.updated_at).toLocaleString():'—'}</td></tr>)}</tbody></table></div></section></>;
}

import React, {useEffect, useState} from 'react';

const base = '/v3/support/tickets';

export default function SupportAccess({api}) {
  const [tickets, setTickets] = useState(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let mounted = true;
    api(base).then(rows => { if (mounted) setTickets(rows); })
      .catch(err => { if (mounted) setError(err.message); })
      .finally(() => { if (mounted) setBusy(false); });
    return () => { mounted = false; };
  }, []);

  async function load(revoke) {
    if (revoke && !window.confirm('Revoke access for this support ticket?')) return;
    setBusy(true);
    setError('');
    try {
      if (revoke) await api(`${base}/${encodeURIComponent(revoke)}/revoke`, {method: 'POST'});
      setTickets(await api(base));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return <section>
    <div className="section-heading">
      <h2>Support access</h2>
      <button className="secondary" onClick={() => load()} disabled={busy}>Refresh tickets</button>
    </div>
    {error && <div className="error" role="alert">{error}</div>}
    {busy && <p role="status">Updating support tickets…</p>}
    {tickets?.length === 0 && <p>No support access requests.</p>}
    {tickets?.map(ticket => <article key={ticket.id}>
      <strong>Ticket {ticket.id}</strong>
      <p>{ticket.scope === 'billing' ? 'Billing status' : 'Account status'} · {ticket.status !== 'open'
        ? ticket.status : ticket.access_active
          ? `Authorized until ${new Date(ticket.authorized_until * 1000).toLocaleTimeString()}`
          : ticket.authorized_until ? 'Access expired' : 'Awaiting authorization'}</p>
      {ticket.status === 'open' && <button className="secondary" disabled={busy}
        onClick={() => load(ticket.id)}>Revoke access</button>}
    </article>)}
  </section>;
}

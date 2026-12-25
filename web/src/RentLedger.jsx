import React,{useState} from 'react';
import {Wallet,CheckCircle,Clock,AlertCircle} from 'lucide-react';

const currency=new Intl.NumberFormat('en-IN',{
  style:'currency',
  currency:'INR'
});

const money=value=>currency.format(Number(value||0));

const labels={
  paid:'Paid',
  upcoming:'Upcoming',
  due_today:'Due today',
  partially_paid:'Partial',
  overdue:'Overdue',
  invalid_due_date:'Invalid due date',
  verification_pending:'Verification pending',
  unknown:'Status unavailable'
};

export default function RentLedger({invoices=[],payments=[],residents=[]}){

  const [filter,setFilter]=useState('all');

  const pending=new Set(
    payments.filter(p=>p.status==='pending')
      .map(p=>Number(p.invoice_id))
  );

  const names=new Map(
    residents.map(r=>[Number(r.id),r.name])
  );

  const rows=invoices.map(i=>({
    ...i,
    balance:Math.max(0,Number(i.outstanding||0)),
    status:Number(i.outstanding)<=0
      ?'paid'
      :pending.has(Number(i.id))
        ?'verification_pending'
        :i.rent_status||'unknown'
  }));

  const total=rows.reduce((a,i)=>a+Number(i.amount||0),0);
  const paid=rows.reduce((a,i)=>a+Number(i.paid||0),0);
  const outstanding=rows.reduce((a,i)=>a+i.balance,0);

  const overdue=rows
    .filter(i=>i.rent_status==='overdue')
    .reduce((a,i)=>a+i.balance,0);

  const visible=rows.filter(i=>
    filter==='all'||i.status===filter
  );

  const metrics=[
    ['Total billed',total,Wallet],
    ['Collected',paid,CheckCircle],
    ['Outstanding',outstanding,Clock],
    ['Overdue balance',overdue,AlertCircle]
  ];

  return <>
    <div className="rent-metrics">
      {metrics.map(([label,value,Icon])=>
        <div className="rent-metric" key={label}>
          <Icon size={20}/>
          <small>{label}</small>
          <strong>{money(value)}</strong>
        </div>
      )}
    </div>

    <section>
      <div className="rent-ledger-header">
        <div>
          <h2>Rent Ledger</h2>
          <small>All recorded billing periods</small>
        </div>

        <select
          aria-label="Filter invoice status"
          value={filter}
          onChange={e=>setFilter(e.target.value)}
        >
          <option value="all">All invoices</option>
          {Object.entries(labels).map(([key,label])=>
            <option key={key} value={key}>{label}</option>
          )}
        </select>
      </div>

      <div className="rent-table-scroll">
        <table>
          <thead>
            <tr>
              <th>Invoice</th>
              <th>Resident</th>
              <th>Period</th>
              <th>Due date</th>
              <th>Billed</th>
              <th>Paid</th>
              <th>Outstanding</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {visible.map(i=>
              <tr key={i.id}>
                <td>#{i.id}</td>
                <td>{i.resident_name||
                  names.get(Number(i.resident_id))||
                  'Resident #'+i.resident_id}</td>
                <td>{i.period}</td>
                <td>{i.due_date}</td>
                <td>{money(i.amount)}</td>
                <td>{money(i.paid)}</td>
                <td>{money(i.balance)}</td>
                <td>
                  <span className={'rent-status rent-'+i.status}>
                    {labels[i.status]||labels.unknown}
                  </span>
                </td>
              </tr>
            )}
            {!visible.length&&
              <tr>
                <td colSpan={8}>No matching invoices.</td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    </section>
  </>;
}

import React,{useEffect,useRef,useState} from 'react';
import {Wallet,CalendarDays} from 'lucide-react';

export default function ResidentRentSettings({
  resident,api,onClose,onSaved
}){
  const dialog=useRef(null);
  const lock=useRef(false);
  const [draft,setDraft]=useState(null);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);

  const path='/v3/residents/'+resident.id+'/rent-settings';

  useEffect(()=>{
    let active=true;
    dialog.current.showModal();

    api(path).then(result=>{
      if(active)setDraft(result);
    }).catch(e=>{
      if(active)setError(e.message);
    });

    return()=>{active=false};
  },[path]);

  function field(key,value){
    setDraft(old=>({...old,[key]:value}));
  }

  async function save(e){
    e.preventDefault();

    if(lock.current||!draft)return;

    if(draft.auto_monthly_rent&&
      (!draft.rent_start_date||Number(draft.monthly_rent)<=0)){
      setError('Enter a valid start date and positive monthly rent.');
      return;
    }

    lock.current=true;
    setBusy(true);
    setError('');

    try{
      await api(path,{
        method:'PUT',
        body:JSON.stringify({
          monthly_rent:draft.monthly_rent,
          rent_due_day:Number(draft.rent_due_day),
          rent_start_date:draft.rent_start_date||null,
          auto_monthly_rent:draft.auto_monthly_rent
        })
      });

      await onSaved();
      onClose();

    }catch(e){
      setError(e.message);
    }finally{
      lock.current=false;
      setBusy(false);
    }
  }

  return <dialog
    ref={dialog}
    className="ops-modal"
    onCancel={e=>{
      e.preventDefault();
      if(!busy)onClose();
    }}
  >
    <form className="ops-form" onSubmit={save}>

      <h2><Wallet size={20}/> Rent settings</h2>
      <p>{resident.name} - Room {resident.room||'Unallocated'}</p>

      {error&&<div className="error" role="alert">{error}</div>}

      {!draft&&!error&&<p>Loading rent settings...</p>}

      {draft&&<>
        <label>Monthly rent (INR)
          <input
            type="number"
            min="0"
            max="10000000"
            step="0.01"
            required
            value={draft.monthly_rent}
            onChange={e=>field('monthly_rent',e.target.value)}
          />
        </label>

        <label>Monthly due day
          <select
            value={draft.rent_due_day}
            onChange={e=>field('rent_due_day',e.target.value)}
          >
            {Array.from({length:31},(_,i)=>i+1).map(day=>
              <option key={day} value={day}>{day}</option>
            )}
          </select>
        </label>

        <small>For shorter months, rent is due on the last day.</small>

        <label><CalendarDays size={16}/> Rent start date
          <input
            type="date"
            value={draft.rent_start_date||''}
            required={draft.auto_monthly_rent}
            onChange={e=>field('rent_start_date',e.target.value)}
          />
        </label>

        <label>
          <input
            type="checkbox"
            checked={!!draft.auto_monthly_rent}
            onChange={e=>field('auto_monthly_rent',e.target.checked)}
          />
          Enable automatic monthly rent
        </label>

        <small>
          First-month rent is billed manually.
          New automatic billing starts from the next eligible month.
        </small>

        {draft.auto_monthly_rent&&draft.auto_billing_from_period&&
          <p>Configured billing activation: {draft.auto_billing_from_period}</p>
        }
      </>}

      <div className="actions">
        <button type="button" className="secondary"
          disabled={busy} onClick={onClose}>Cancel</button>

        <button type="submit" disabled={busy||!draft}>
          {busy?'Saving...':'Save rent settings'}
        </button>
      </div>

    </form>
  </dialog>
}

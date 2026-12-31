import {confirmAction,promptAction} from './ConfirmDialog.jsx';
import React,{useEffect,useState} from 'react';
import {Smartphone} from 'lucide-react';
export default function MobileRelease({request}){
  const [platform,setPlatform]=useState('android'),[draft,setDraft]=useState(null),[error,setError]=useState(''),[status,setStatus]=useState(''),[busy,setBusy]=useState(false);
  useEffect(()=>{let live=true;setDraft(null);setError('');setStatus('');request('/mobile-release/'+platform).then(r=>{if(live)setDraft(r)}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[platform]);
  const field=(key,value)=>setDraft(d=>({...d,[key]:value}));
  async function save(e){e.preventDefault();if(busy)return;const latest=Number(draft.latest_build),minimum=Number(draft.minimum_build);
    if(minimum>latest){setError('Minimum build cannot exceed latest build.');return}
    if(minimum>0&&!await confirmAction('Confirm the minimum supported build is already available in the public store. Older supported app versions will be blocked.'))return;
    setBusy(true);setError('');setStatus('');
    try{setDraft(await request('/mobile-release/'+platform,{method:'PUT',body:{latest_build:latest,minimum_build:minimum,version:draft.version,store_url:draft.store_url,notes:draft.notes}}));setStatus('Release policy saved.')}
    catch(err){setError(err.message)}finally{setBusy(false)}
  }
  return <section className="panel"><h2><Smartphone size={22}/> Mobile app updates</h2><p>Publish a policy only after the build is available in the public store. Build 0 disables that threshold. Only installed clients that already support the update policy can show the in-app prompt.</p>
    <div className="actions">{['android','ios'].map(p=><button key={p} type="button" className={p===platform?'':'secondary'} disabled={busy} onClick={()=>setPlatform(p)}>{p==='android'?'Android':'iOS'}</button>)}</div>
    {error&&<p className="error" role="alert">{error}</p>}{status&&<p role="status">{status}</p>}
    {draft?<form onSubmit={save} style={{display:'grid',gap:14,maxWidth:580,marginTop:20}}>
      <label>Published version<input value={draft.version} placeholder="1.0.6" onChange={e=>field('version',e.target.value)} maxLength={32}/></label>
      <label>Latest build (optional update)<input type="number" min="0" max="2147483647" step="1" required value={draft.latest_build} onChange={e=>field('latest_build',e.target.value)}/></label>
      <label>Minimum build (mandatory update)<input type="number" min="0" max="2147483647" step="1" required value={draft.minimum_build} onChange={e=>field('minimum_build',e.target.value)}/></label>
      <label>Store URL<input type="url" readOnly={platform==='android'} value={draft.store_url} onChange={e=>field('store_url',e.target.value)} placeholder="https://apps.apple.com/app/id6850074875"/></label>
      <label>Release notes<textarea maxLength={500} value={draft.notes} onChange={e=>field('notes',e.target.value)}/></label>
      <button disabled={busy}>{busy?'Saving…':'Save update policy'}</button>
      {draft.updated_at&&<small>Last updated: {new Date(draft.updated_at).toLocaleString()} · {draft.updated_by}</small>}
    </form>:!error&&<p>Loading release policy…</p>}
  </section>;
}

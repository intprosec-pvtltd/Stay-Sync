import React,{useEffect,useRef,useState} from 'react';
import {ShieldAlert,Trash2,X} from 'lucide-react';
import './festival-confirm-dialog.css';
let openRequest=null,active=false;
function ask(options){
  if(active||!openRequest)return Promise.resolve(null);
  active=true;
  return new Promise(resolve=>openRequest({...options,resolve}));
}
export const confirmAction=(config)=>ask(typeof config==='string'?{message:config}:config);
export const promptAction=(message,initial='')=>ask({title:'Enter details',message,input:true,initial,confirmLabel:'Continue'});
export function ConfirmDialogHost(){
  const [request,setRequest]=useState(null);
  useEffect(()=>{openRequest=setRequest;return()=>{openRequest=null;active=false}},[]);
  function done(result){if(!request)return;active=false;request.resolve(result);setRequest(null)}
  return request?<Dialog key={request.title||request.message} request={request} done={done}/>:null;
}
function Dialog({request,done}){
  const ref=useRef(null),lock=useRef(false);
  const [value,setValue]=useState(request.initial||''),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const typed=request.expected!==undefined;
  const normalize=x=>request.caseInsensitive?String(x).trim().toLowerCase():String(x).trim();
  const valid=(!typed||normalize(value)===normalize(request.expected))&&(!request.input||value.trim().length>=(request.minLength||0));
  useEffect(()=>{const el=ref.current;el.showModal();return()=>{if(el.open)el.close()}},[]);
  async function submit(e){
    e.preventDefault();if(!valid||lock.current)return;
    lock.current=true;setBusy(true);setError('');
    try{const result=typed||request.input?value.trim():true;if(request.onConfirm)await request.onConfirm(result);done(result)}
    catch(e){setError(e.message||'Request failed. Please try again.');lock.current=false;setBusy(false)}
  }
  return <dialog ref={ref} className="ss-confirm" aria-labelledby="ss-confirm-title" onCancel={e=>{e.preventDefault();if(!lock.current)done(null)}}>
    <form onSubmit={submit}>
      <div className="ss-confirm-top"><div className={'ss-confirm-icon '+(request.danger?'danger':'')}>{request.danger?<Trash2 size={23}/>:<ShieldAlert size={23}/>}</div><button className="ss-confirm-close" type="button" aria-label="Close confirmation" disabled={busy} onClick={()=>done(null)}><X size={19}/></button></div>
      <h2 id="ss-confirm-title">{request.title||'Confirm action'}</h2>
      {request.target&&<strong className="ss-confirm-target">{request.target}</strong>}
      <p>{request.message}</p>
      {(typed||request.input)&&<label>{request.label||'Confirmation'}{typed&&<small>Enter <b>{request.expected}</b> to confirm.</small>}<input autoFocus value={value} autoComplete="off" placeholder={request.label||'Enter details'} onChange={e=>setValue(e.target.value)} disabled={busy} maxLength={250}/></label>}
      {error&&<p className="ss-confirm-error" role="alert">{error}</p>}
      <div className="ss-confirm-actions"><button autoFocus={!typed&&!request.input} type="button" className="ss-confirm-cancel" disabled={busy} onClick={()=>done(null)}>Cancel</button><button type="submit" className={'ss-confirm-submit '+(request.danger?'danger':'')} disabled={!valid||busy}>{busy?'Working…':request.confirmLabel||(request.danger?'Delete permanently':'Confirm')}</button></div>
    </form>
  </dialog>;
}

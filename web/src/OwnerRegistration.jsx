import React,{useState,useRef,useEffect} from 'react';
import {MobileField,PasswordField} from './AuthFields.jsx';
const version='2026-11-26-v1';
const privacy=[
 ['Who operates the app','IntProSec Private Limited, Bengaluru, India, operates Stay Sync Manage. Contact info@intprosec.com for privacy questions and account or data requests.'],
 ['Information we use','We use account names, contact and verified mobile details, organization roles, property and room assignments, rent records, payment references and proof, complaints, messages, attachments, notification preferences, and private app feedback to operate the service. If you submit identity proof or a photograph, it is used for manual review by authorized staff for your PG. Use masked Aadhaar or another accepted document.'],
 ['Who can see your data','Access depends on your account role and PG. Authorized PG users see information needed for accommodation and service administration. Authorized IntProSec personnel can access records to operate and support the platform. Feedback is stored within the service for product improvement.'],
 ['Service providers','When configured, 2Factor handles SMS delivery using the destination number and verification message. Firebase Cloud Messaging handles push delivery using device registration tokens and notification data. Email delivery uses the configured Mailjet, Resend, or SMTP provider and receives the recipient address and message. The configured hosting and storage providers process application records on behalf of IntProSec.'],
 ['Storage and account requests','We keep records while they are needed to operate your account, resolve disputes or meet applicable obligations. Contact info@intprosec.com to request access, correction or deletion. We may need to verify your identity and coordinate with your PG. Records required for accounting, security or other obligations may be retained for the applicable period.']
];
const terms=[
 ['Use of Stay Sync Manage','Stay Sync Manage helps PG owners and residents handle accommodation, notices, rent records and service requests. Provide accurate account information, keep your password and verification codes private, and use only the account and PG access you are authorized to use.'],
 ['Rent and verification','Verify the payment recipient and amount in your bank or UPI app before paying. PG operators are responsible for checking received payments and reviewing resident documents. A manual review status does not establish government verification or certify authenticity.'],
 ['Content and support','Upload only documents and messages you have permission to share. Avoid sending passwords, OTPs or unnecessary sensitive data in messages and feedback. For account or service questions, contact info@intprosec.com.']
];
export default function OwnerRegistration({base,onBack,onSuccess}){
  const [data,setData]=useState({name:'',email:'',phone:'',password:'',confirm:'',code:''});
  const [accepted,setAccepted]=useState(false),[step,setStep]=useState(1),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[until,setUntil]=useState(0),[now,setNow]=useState(Date.now());
  const lock=useRef(false);
  const [legalSection,setLegalSection]=useState(null);
  const legalDialog=useRef(null);
  useEffect(()=>{
    if(legalSection && legalDialog.current && !legalDialog.current.open)legalDialog.current.showModal();
  },[legalSection]);
  useEffect(()=>{const id=setInterval(()=>setNow(Date.now()),1000);return()=>clearInterval(id)},[]);
  const field=(key,label,type='text',props={})=><label>{label}<input {...props} type={type} required value={data[key]} onChange={e=>setData(d=>({...d,[key]:e.target.value}))}/></label>;
  const seconds=Math.max(0,Math.ceil((until-now)/1000));
  async function call(path,body){const r=await fetch(base+'/api/v3/phone'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const j=await r.json();if(!r.ok)throw Error(typeof j.detail==='string'?j.detail:Array.isArray(j.detail)?j.detail.map(x=>x.msg).join('; '):'Request failed.');return j}
  async function run(fn){if(lock.current)return;lock.current=true;setBusy(true);setError('');try{await fn()}catch(e){setError(e.message)}finally{lock.current=false;setBusy(false)}}
  async function send(){await run(async()=>{if(data.password!==data.confirm)throw Error('Passwords do not match.');if(!accepted)throw Error('Review and accept the privacy policy and terms.');const r=await call('/register/request',{phone:data.phone.trim()});setStep(2);setUntil(Date.now()+1000*(r.resend_after||30));setNotice(r.message||'Enter the verification code sent to your mobile.');setData(d=>({...d,code:''}))})}
  async function submit(e){e.preventDefault();if(step===1)return send();await run(async()=>{if(!accepted)throw Error('Review and accept the privacy policy and terms.');await call('/register',{name:data.name.trim(),email:data.email.trim(),phone:data.phone.trim(),password:data.password,code:data.code,role:'owner',legal_version:version});onSuccess(data.phone.trim());setData({name:'',email:'',phone:'',password:'',confirm:'',code:''})})}
  return <form className="owner-registration" onSubmit={submit}>
    <h1>{step===1?'Create owner account':'Verify mobile number'}</h1>
    {step===1?<>{field('name','Full name','text',{autoComplete:'name',minLength:2,maxLength:120})}{field('email','Email','email',{autoComplete:'email',maxLength:160})}<MobileField value={data.phone} onChange={phone=>setData(d=>({...d,phone}))} disabled={busy}/>
    <PasswordField label="Password" value={data.password} onChange={password=>setData(d=>({...d,password}))} disabled={busy}/>
    <PasswordField label="Confirm password" value={data.confirm} onChange={confirm=>setData(d=>({...d,confirm}))} disabled={busy}/>
    <div className="signup-accept">
      <input id="signup-consent" type="checkbox" required checked={accepted} onChange={e=>setAccepted(e.target.checked)} aria-labelledby="signup-consent-copy"/>
      <span id="signup-consent-copy"><label htmlFor="signup-consent">I agree to the </label><button type="button" className="legal-link" onClick={()=>setLegalSection('privacy')}>Privacy Policy</button> and <button type="button" className="legal-link" onClick={()=>setLegalSection('terms')}>Terms &amp; Conditions</button>.</span>
    </div>
    <dialog ref={legalDialog} className="signup-legal-dialog" aria-labelledby="signup-legal-title" onClose={()=>setLegalSection(null)}>
      {legalSection&&<>
        <header><h2 id="signup-legal-title">{legalSection==='privacy'?'Privacy Policy':'Terms & Conditions'}</h2><button type="button" className="legal-close" aria-label="Close legal document" onClick={()=>legalDialog.current.close()}>×</button></header>
        <div className="legal-scroll"><small>Version {version}</small>{(legalSection==='privacy'?privacy:terms).map(([heading,body])=><section key={heading}><h3>{heading}</h3><p>{body}</p></section>)}</div>
        <footer><button type="button" onClick={()=>legalDialog.current.close()}>Close</button></footer>
      </>}
    </dialog></>:<><p>Verification code sent to {data.phone}.</p>{field('code','Six-digit OTP','text',{inputMode:'numeric',pattern:'[0-9]{6}',maxLength:6,autoComplete:'one-time-code'})}<button className="secondary" type="button" disabled={busy||seconds>0} onClick={send}>{seconds>0?`Resend in ${seconds}s`:'Resend OTP'}</button><button type="button" className="ops-link" disabled={busy} onClick={()=>{setStep(1);setNotice('');setError('')}}>Edit account details</button></>}
    {error&&<p className="error" role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}
    <button type="submit" disabled={busy}>{busy?'Please wait…':step===1?'Send verification code':'Create account'}</button>
    <div className="auth-switch">Already registered? <button type="button" className="auth-link" disabled={busy} onClick={onBack}>Sign in</button></div>
  </form>;
}

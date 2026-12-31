import React,{useState} from 'react';
import {Eye,EyeOff,LockKeyhole,Smartphone} from 'lucide-react';
export function MobileField({value,onChange,label='Mobile number',autoComplete='tel',disabled=false}){
 const international=value.startsWith('+')&&!value.startsWith('+91');
 const [other,setOther]=useState(international);
 const useOther=other||international;
 const shown=useOther?value:value.replace(/^\+91/,'').replace(/^91(?=[6-9]\d{9}$)/,'');
 return <label className="auth-field"><span>{label}</span><span className="auth-phone">
 <span className="auth-prefix"><Smartphone size={16}/><select aria-label="Country calling code" value={useOther?'other':'IN'} disabled={disabled} onChange={e=>{setOther(e.target.value==='other');onChange('')}}><option value="IN">+91</option><option value="other">Other</option></select></span>
 <input type="tel" inputMode="tel" required autoComplete={autoComplete} disabled={disabled} pattern={useOther?'\\+[1-9][0-9]{7,14}':'[6-9][0-9]{9}'} maxLength={16} placeholder={useOther?'+ country code and number':'10-digit mobile number'} value={shown} onChange={e=>{
 const raw=e.target.value.replace(/[\s()-]/g,'');
 if(raw.startsWith('+')&&!raw.startsWith('+91')&&!useOther){setOther(true);onChange(raw);return;}
 onChange(useOther?raw:raw.replace(/^\+91/,'').replace(/[^0-9]/g,'').slice(0,10));
 }}/></span></label>
}
export function PasswordField({label,value,onChange,autoComplete='new-password',minLength=8,disabled=false}){
 const [shown,setShown]=useState(false);
 return <label className="auth-field"><span>{label}</span><span className="auth-password"><LockKeyhole size={17} aria-hidden="true"/><input type={shown?'text':'password'} autoComplete={autoComplete} required minLength={minLength} maxLength={128} disabled={disabled} value={value} onChange={e=>onChange(e.target.value)}/><button type="button" className="auth-eye" disabled={disabled} aria-label={(shown?'Hide ':'Show ')+label.toLowerCase()} aria-pressed={shown} onClick={()=>setShown(v=>!v)}>{shown?<EyeOff size={18}/>:<Eye size={18}/>}</button></span></label>
}

export const money=v=>v==null?'—':new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR'}).format(v/100);
export function paise(v){if(String(v).trim()===''||!/^\d+(\.\d{1,2})?$/.test(String(v)))throw Error('Enter a valid rupee amount with up to two decimal places.');const n=Math.round(Number(v)*100);if(!Number.isSafeInteger(n)||n<0)throw Error('Invalid amount');return n}
const integer=(v,min,max)=>{const n=Number(v);if(String(v).trim()===''||!Number.isSafeInteger(n)||n<min||n>max)throw Error('Invalid numeric value');return n};
export const propertyPayload=d=>({name:d.name.trim(),city:d.city||'',address:d.address||'',upi:d.upi||'',...(d.floor_count==null||String(d.floor_count).trim()===''?{}:{floor_count:integer(d.floor_count,0,100)})});
export const roomPayload=d=>({name:d.name.trim(),floor:d.floor||'Ground',beds:integer(d.beds,1,100),property_id:integer(d.property_id,0,2**31-1)});
export function inventoryPayload(d){const p={enabled:d.enabled!==false,nightly:paise(d.nightly),weekly:paise(d.weekly),food_daily:paise(d.food_daily),deposit:paise(d.deposit),capacity:integer(d.capacity,1,100),min_nights:integer(d.min_nights,1,90),max_nights:integer(d.max_nights,1,90)};if(!p.nightly||p.nightly>10000000||p.weekly>70000000||p.food_daily>10000000||p.deposit>10000000||p.min_nights>p.max_nights)throw Error('Invalid short stay rates or duration');return p}
export const depositLimit=b=>b.status==='completed'?Math.max(0,Math.min(Number(b.refundable_deposit??Infinity),Number(b.deposit||0)-Number(b.refunded||0),Number(b.paid||0)-Number(b.refunded||0)-Math.max(0,Number(b.total||0)-Number(b.deposit||0)))):0;
export const cancellationLimit=b=>['cancelled','no_show','rejected'].includes(b.status)?Math.max(0,Number(b.cancellation_refund_limit??(b.paid-b.refunded))):0;
export const actionLimit=(b,a)=>a==='refund'?depositLimit(b):a==='cancellation_refund'?cancellationLimit(b):Math.max(0,Number(b.total)-Number(b.paid)+Number(b.refunded));
export function bookingActions(b){const active=['approved','checked_in','checkout_requested'].includes(b.status),terminal=['completed','cancelled','no_show','rejected'].includes(b.status),a=[];if(b.status==='requested')a.push('approve','reject','cancel');if(b.status==='approved')a.push('check_in','cancel','no_show');if(active)a.push(b.guest_activated===true?'reset_guest_access':'invite');if(active&&b.total-b.paid+b.refunded>0)a.push('payment');if(['checked_in','checkout_requested'].includes(b.status))a.push('check_out');if(b.extension&&b.status==='checked_in')a.push('approve_extension','reject_extension');if(b.status==='completed'&&depositLimit(b)>0)a.push('refund');if(terminal&&b.status!=='completed'&&cancellationLimit(b)>0)a.push('cancellation_refund');return a}

export function propertyStayPayload(d){
 const p=inventoryPayload({...d,capacity:1,weekly:0});
 return {enabled:p.enabled,nightly:p.nightly,food_daily:p.food_daily,deposit:p.deposit,min_nights:p.min_nights,max_nights:p.max_nights};
}

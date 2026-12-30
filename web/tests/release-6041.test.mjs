import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {propertyStayPayload} from '../src/owner-contract.mjs';
const sample={enabled:true,nightly:'450.50',food_daily:'80',deposit:'500',min_nights:1,max_nights:30};
test('property short-stay rate has no room capacity or private-room toggle',()=>{
 assert.deepEqual(propertyStayPayload(sample),{enabled:true,nightly:45050,food_daily:8000,deposit:50000,min_nights:1,max_nights:30});
 assert.throws(()=>propertyStayPayload({...sample,nightly:'0'}));
 assert.throws(()=>propertyStayPayload({...sample,max_nights:91}));
 assert.equal(propertyStayPayload({...sample,enabled:false}).enabled,false);
});
test('resident directory uses mobile rather than internal email for confirmations',()=>{
 const s=readFileSync(new URL('../src/main.jsx',import.meta.url),'utf8');
 assert.ok(s.includes("residents:'/v3/residents'"));
 assert.ok(s.includes('review.confirmation_phone'));
 assert.ok(s.includes('confirm_resident_name'));
});
test('administrator requires explicit whole organization confirmation',()=>{
 const s=readFileSync(new URL('../../platform-admin/src/main.jsx',import.meta.url),'utf8');
 for(const term of ['requires_organization_confirmation','confirm_organization:entire','confirmation_phone','ALL linked operational data'])assert.ok(s.includes(term));
});

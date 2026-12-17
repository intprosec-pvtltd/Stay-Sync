import test from 'node:test';import assert from 'node:assert/strict';import {paise,money,bookingActions,propertyPayload,roomPayload,inventoryPayload} from '../src/owner-contract.mjs';import {readFileSync} from 'node:fs';
const valid={nightly:'499.50',weekly:'3000',food_daily:'50',deposit:'1000',capacity:2,min_nights:1,max_nights:30};
test('currency conversion exact',()=>{assert.equal(paise('499.50'),49950);assert.equal(paise('0.01'),1);assert.equal(paise(0),0);assert.match(money(49950),/499.50/)});
test('bad currency rejected',()=>{for(const v of ['',-1,'0.001','NaN','1e4','Infinity'])assert.throws(()=>paise(v))});
test('inventory matches paise API',()=>assert.deepEqual(inventoryPayload(valid),{enabled:true,nightly:49950,weekly:300000,food_daily:5000,deposit:100000,capacity:2,min_nights:1,max_nights:30}));
test('inventory rejects invalid limits',()=>{for(const d of [{nightly:0},{capacity:0},{capacity:2.5},{min_nights:31},{max_nights:91},{weekly:700001}])assert.throws(()=>inventoryPayload({...valid,...d}))});
test('disable preserves rates',()=>assert.equal(inventoryPayload({...valid,enabled:false}).enabled,false));
test('primary property id zero accepted',()=>assert.equal(roomPayload({name:'SS-101',beds:2,property_id:0}).property_id,0));
test('invalid capacity rejected',()=>assert.throws(()=>roomPayload({name:'SS-101',beds:0,property_id:0})));
test('property archive payload preserves fields',()=>assert.deepEqual(propertyPayload({name:' QA ',city:'Bengaluru',address:'Test',upi:'',archived:true}),{name:'QA',city:'Bengaluru',address:'Test',upi:'',archived:true}));
const booking={paid:0,refunded:0,total:10000,deposit:1000,email_status:'accepted'};
test('pending permits decision only',()=>assert.deepEqual(bookingActions({...booking,status:'requested'}),['approve','reject','cancel']));
test('approved permits arrival and payment',()=>assert.deepEqual(bookingActions({...booking,status:'approved'}),['check_in','cancel','no_show','invite','payment']));
test('checked-in permits extension',()=>assert.deepEqual(bookingActions({...booking,status:'checked_in',extension:'2026-12-15'}),['invite','payment','check_out','approve_extension','reject_extension']));
test('failed invitation can retry',()=>assert.ok(bookingActions({...booking,status:'approved',email_status:'failed'}).includes('invite')));
test('completed permits only refundable deposit',()=>{assert.deepEqual(bookingActions({...booking,status:'completed',paid:10000}),['refund']);assert.deepEqual(bookingActions({...booking,status:'completed',paid:10000,refunded:1000}),[])});
test('cancelled never allows checkin',()=>assert.deepEqual(bookingActions({...booking,status:'cancelled'}),[]));
test('existing navigation retained and new modules linked',()=>{const s=readFileSync(new URL('../src/main.jsx',import.meta.url),'utf8');for(const name of ['Overview','Residents','Announcements','Complaints','Rent & Dues','Expense Analysis','Settings','Properties','Rooms & Beds','Short Stay','Bookings','Guests','Explore Integration'])assert.ok(s.includes(name));assert.ok(s.includes('OwnerOperations key={tab}'));assert.ok(s.includes('/api/v3/phone/login'))});
test('recovery uses OTP grant, not direct password change',()=>{const s=readFileSync(new URL('../src/PasswordRecovery.jsx',import.meta.url),'utf8');for(const a of ['/forgot-password','/reset/verify','/reset-password','reset_token:grant','new_password:password'])assert.ok(s.includes(a));assert.ok(!s.includes('localStorage'))});
test('property and booking endpoints present',()=>{const s=readFileSync(new URL('../src/OwnerOperations.jsx',import.meta.url),'utf8');for(const a of ['/v3/state','/v3/entities/property','/v3/entities/room','/identity/display-photos/property/','/explore/owner/properties','/availability','/action','/messages','/activity','/ready'])assert.ok(s.includes(a));assert.ok(!s.includes('window.prompt'))});

test('activated guest receives reset action, not invitation resend',()=>{const a=bookingActions({...booking,status:'approved',guest_activated:true});assert.ok(a.includes('reset_guest_access'));assert.ok(!a.includes('invite'));});

test('property floor count is included when set and rejects fractions',()=>{assert.equal(propertyPayload({name:'QA',floor_count:0}).floor_count,0);assert.equal(propertyPayload({name:'QA',floor_count:'6'}).floor_count,6);assert.throws(()=>propertyPayload({name:'QA',floor_count:1.5}));assert.throws(()=>propertyPayload({name:'QA',floor_count:-1}));});

import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8');
const customer=read('../src/SubscriptionPayments.jsx');
const admin=read('../../platform-admin/src/main.jsx');
const payment=read('../../platform-admin/src/SubscriptionPayments.jsx');
test('customer quote and invoice use the server owner/resident charge lines',()=>{
  for(const name of ['owner_charge_cents','resident_charge_cents','owner_rate_cents','resident_rate_cents','subtotal_cents','gst_cents'])assert.ok(customer.includes(name));
  assert.match(customer,/SubscriptionChargeBreakdown value=\{i\.tax_snapshot\}/);
  assert.match(customer,/i\.tax_snapshot\?\.owner_charge_cents!=null/);
});
test('admin projected charge and invoice history use separate amounts, not inferred legacy charges',()=>{
  assert.match(admin,/estimated_owner_charge/);
  assert.match(admin,/estimated_resident_charge/);
  assert.match(admin,/estimated_gst/);
  assert.match(payment,/i\.tax_snapshot\?\.resident_charge_cents!=null/);
  assert.match(payment,/i\.tax_snapshot\?\.owner_charge_cents!=null/);
});

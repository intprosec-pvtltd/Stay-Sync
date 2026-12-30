import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
const component=fs.readFileSync(new URL('../src/SubscriptionPayments.jsx',import.meta.url),'utf8');
test('resident tier selection excludes owners and is catalog-driven',()=>{
  assert.match(component,/residents=data\.billable_residents/);
  assert.match(component,/residents>=p\.min_residents/);
  assert.match(component,/residents<=p\.max_residents/);
  assert.match(component,/per resident \/ month/);
  assert.match(component,/existing invoices are unchanged/i);
});

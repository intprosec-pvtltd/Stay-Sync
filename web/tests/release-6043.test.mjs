import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const source=readFileSync(new URL('../src/SubscriptionPayments.jsx',import.meta.url),'utf8');
test('pricing cards show base rates without GST wording or redundant feature copy',()=>{
  const catalog=source.slice(source.indexOf('<h3>Compare resident plans'),source.indexOf('All four plans include the same features.'));
  assert.match(catalog,/per resident \/ month/);
  assert.match(catalog,/residents>0/);
  assert.doesNotMatch(catalog,/GST|Existing rate retained above 250|All Manage features included/);
  assert.doesNotMatch(source,/per resident \/ month \+ 18% GST/);
  assert.match(source,/SubscriptionChargeBreakdown value=\{quote\}/);
  assert.match(source,/SubscriptionChargeBreakdown value=\{i.tax_snapshot\}/);
});

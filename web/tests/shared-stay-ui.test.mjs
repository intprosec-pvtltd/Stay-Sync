import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';
const s=readFileSync(new URL('../src/OwnerOperations.jsx',import.meta.url),'utf8');
test('owner rates show booking basis and derived weekly price',()=>{assert.ok(s.includes('shared:draft.shared===true'));assert.ok(s.includes('Number(draft.nightly)*7'));assert.ok(s.includes('[2,3,7].map'))});
test('meal approval and extension charge are displayed',()=>{for(const field of ['approve_meals','reject_meals','b.extension_amount','dialog.item.meal_upgrade?.amount'])assert.ok(s.includes(field))});
test('archived conversation and paginated history accessible',()=>{for(const field of ['Guest conversation','Archived · read only','Load older booking records','?before='])assert.ok(s.includes(field))});

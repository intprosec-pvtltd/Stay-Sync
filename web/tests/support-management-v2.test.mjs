import {test} from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';
const file=p=>readFileSync(new URL(p,import.meta.url),'utf8');
const nav=file('../../platform-admin/src/main.jsx');const centre=file('../../platform-admin/src/ManagementCentre.jsx');const assistance=file('../src/SupportAccess.jsx');const help=file('../../platform-admin/src/PlatformOperations.jsx');
test('one API sidebar entry and separate assistance entry',()=>{assert.match(nav,/\['API Management',IndianRupee\]/);assert.doesNotMatch(nav,/\['API Cost & Revenue Management',/);assert.match(nav,/\['Account Assistance',ShieldCheck\]/)});
test('all six API tabs and real telemetry fetches',()=>{for(const s of ['Overview','API Providers','Live Usage','Cost & Revenue','Activity Logs','Configuration'])assert.ok(centre.includes(s));assert.match(centre,/request\(`\/usage\?/);assert.match(centre,/request\(`\/activity\?/)});
test('customer-generated code uses assistance route, not standard login or SMS',()=>{assert.match(assistance,/const base='\/v3\/support\/assistance'/);assert.match(assistance,/consent:f\.get/);assert.doesNotMatch(assistance,/\/send-code|\/api\/v3\/support/)});
test('help desk and secure assistance are separate',()=>{assert.match(help,/export function CustomerSupport\([^\n]+<HelpAndPermissions/);assert.match(centre,/\/redeem/);assert.match(centre,/\/workspace/)});
test('attachments and private notes are distinct routes',()=>{assert.match(help,/extra\('attachments'/);assert.match(help,/extra\('notes'/);assert.match(help,/\/timeline/)});

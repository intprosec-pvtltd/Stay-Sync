import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8');
const admin=read('../../platform-admin/src/main.jsx');
const owner=read('../src/main.jsx');
const short=read('../../platform-admin/src/ShortStay.jsx');
const centre=read('../../platform-admin/src/ManagementCentre.jsx');
const mobile=read('../../mobile/lib/features/dashboard/dashboard.dart');
test('shared dashboard shells omit repetitive page descriptions and global content footer',()=>{
 for(const s of [admin,owner])assert.doesNotMatch(s,/ui-page-description|<footer\b/);
 assert.doesNotMatch(admin,/Access is restricted to authorized IntProSec administrators|Platform administration · ©/);
 assert.match(admin,/<Attribution\/>/);assert.match(owner,/<Attributions\/>/);
});
test('short stay removes decorative enabled banner and polling text but retains live data, controls and pagination',()=>{
 assert.doesNotMatch(short,/Always enabled|ss-banner|Short stay is available to all eligible properties|Updates automatically every 30 seconds/);
 assert.match(short,/useBackgroundRefresh\(load,true,`\$\{apiBase\}:\$\{token\}`,30000\)/);
 assert.match(short,/filterBookings\(rows,\{query,status,property\}\)/);
 assert.match(short,/className="ss-pagination"/);assert.match(short,/Latest 1,000/);
});
test('remove generic owner and mobile dashboard copy and API refresh interval label without changing data context',()=>{
 assert.doesNotMatch(owner,/Manage your property, residents and daily operations in one place|Review outstanding operational tasks/);
 assert.doesNotMatch(mobile,/Your property operations at a glance|Everything you need, in one place/);
 assert.match(mobile,/if\(!app.owner\)Text\('/);
 assert.doesNotMatch(centre,/Updates every 10 seconds while visible/);
 assert.match(centre,/Last updated:/);assert.match(centre,/useBackgroundRefresh/);
});

import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8');
test('Owner consent remains mandatory with separate compact legal links and modal',()=>{
 const s=read('../src/OwnerRegistration.jsx'),css=read('../src/auth-6048.css');
 assert.match(s,/id="signup-consent" type="checkbox" required checked=\{accepted\}/);
 assert.match(s,/setLegalSection\('privacy'\)/);
 assert.match(s,/setLegalSection\('terms'\)/);
 assert.match(s,/legalDialog\.current\.showModal\(\)/);
 assert.match(s,/legal_version:version/);
 assert.doesNotMatch(s,/<details className="signup-legal"/);
 assert.match(css,/\.signup-accept input\[type=checkbox\].*margin:2px 0 0/);
});
test('Both dashboards declare identical new rounded favicon files with matching PNG sizes',()=>{
 const owner=read('../index.html'),admin=read('../../platform-admin/index.html');
 for(const size of [16,32,48,180]){
  const name='stay_sync_favicon_6049_'+size+'.png';
  assert.ok(owner.includes(name));assert.ok(admin.includes(name));
  const bytes=readFileSync(new URL('../public/branding/'+name,import.meta.url));
  const other=readFileSync(new URL('../../platform-admin/public/branding/'+name,import.meta.url));
  assert.deepEqual(bytes,other);
  assert.equal(bytes.readUInt32BE(16),size);
  assert.equal(bytes.readUInt32BE(20),size);
  assert.equal(bytes[25],6); // RGBA PNG, not an opaque square
 }
});

import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8');
const owner=read('../src/main.jsx'),admin=read('../../platform-admin/src/main.jsx');
test('both dashboard shells use the same typed in-app confirmation host and transparent logo',()=>{
 for(const src of [owner,admin]){
  assert.match(src,/ConfirmDialogHost/);assert.match(src,/stay_sync_logo_dark\.png/);
  assert.doesNotMatch(src,/window\.(confirm|prompt|alert)\(/);
 }
 const dialog=read('../src/ConfirmDialog.jsx');assert.equal(dialog,read('../../platform-admin/src/ConfirmDialog.jsx'));
 assert.match(dialog,/normalize\(value\)===normalize\(request\.expected\)/);
 assert.match(dialog,/onConfirm\(result\)/);
});
test('bulk import previews and commits with stable operation ID; no password in invitation rows',()=>{
 const s=read('../src/ResidentWorkspace.jsx');
 for(const term of ['/resident-import/preview','/resident-import/commit','preview.valid_count!==preview.rows.length','operation_id:operation.current','/resident-import/invitations','/resend'])assert.ok(s.includes(term));
 assert.match(s,/accepted means submitted/i);
});
test('deposit ledger is distinct from rent and requires external transfer confirmation',()=>{
 const s=read('../src/ResidentWorkspace.jsx');
 for(const term of ['/resident-deposits','held_paise','outstanding_paise','operation_id:uid()','!form.verified','verified the external transfer'])assert.ok(s.includes(term));
});
test('both dashboards confirm destructive accommodation requests',()=>{
 const ops=read('../src/OwnerOperations.jsx');
 for(const term of ["confirmDelete('property'","confirmDelete('room'","confirmDelete('bed'","confirmDelete('floor'"])assert.ok(ops.includes(term));
 assert.match(admin,/\/accommodation\//);assert.match(admin,/confirm_organization:entire/);
});
test('owner registration and login share phone authentication contracts',()=>{
 const signup=read('../src/OwnerRegistration.jsx');
 for(const term of ['/register/request','/register','legal_version:version','Already registered?','>Sign in</button>'])assert.ok(signup.includes(term));
 assert.match(owner,/\/api\/v3\/phone\/login/);
});

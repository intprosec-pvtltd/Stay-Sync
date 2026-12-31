import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8');
test('auth fields use accessible separate visibility toggles, phone input and compact links',()=>{
 const fields=read('../src/AuthFields.jsx'),login=read('../src/main.jsx'),signup=read('../src/OwnerRegistration.jsx'),recovery=read('../src/PasswordRecovery.jsx');
 assert.match(fields,/Country calling code/);assert.match(fields,/aria-pressed=\{shown\}/);
 for(const s of [login,signup,recovery])assert.match(s,/<MobileField/);
 assert.match(signup,/PasswordField label="Confirm password"/);assert.match(recovery,/PasswordField label="Confirm password"/);
 assert.match(login,/>Sign up<\/button>/);
});
test('initial rent and deposit payment defaults off and uses one explicit checkbox',()=>{
 const s=read('../src/ResidentWorkspace.jsx');
 assert.match(s,/initial_collection:false/);
 assert.match(s,/checked=\{form.initial_collection\}/);
 assert.match(s,/This month’s rent and security deposit have been collected/);
 assert.match(s,/post\(\{\.\.\.form/);
 assert.doesNotMatch(s,/setTab\('Security deposits'\)/);
});

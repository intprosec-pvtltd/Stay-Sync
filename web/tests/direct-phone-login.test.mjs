import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const source=readFileSync(new URL('../src/main.jsx',import.meta.url),'utf8');
test('owner login sends phone and password only',()=>{assert.match(source,/API\+'\/api\/v3\/phone\/login'/);assert.match(source,/JSON.stringify\(\{phone:mobile.trim\(\),password\}\)/);assert.doesNotMatch(source,/loginMode|ops-login-modes/)});
test('temporary password gate precedes protected dashboard',()=>{assert.match(source,/api\('\/v3\/login-status'/);assert.match(source,/if\(status.must_change_password\)return/);assert.match(source,/loginStatus\?\.must_change_password/)});

import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const main=readFileSync(new URL('../src/main.jsx',import.meta.url),'utf8');
const chat=readFileSync(new URL('../src/PrivateChat.jsx',import.meta.url),'utf8');
test('private inbox is owner-only and linked from the resident directory',()=>{
  assert.match(main,/tab==='Private messages'&&me\?\.role==='owner'&&<PrivateChat/);
  assert.match(main,/setChatPeer\(r.id\);setTab\('Private messages'\)/);
});
test('private chat uses dedicated routes and handles polling cleanup',()=>{
  assert.match(chat,/\/v3\/private-chat\/contacts/);
  assert.match(chat,/\/messages\?before_id=/);
  assert.match(chat,/\/read/);
  assert.match(chat,/clearInterval\(timer\)/);
  assert.doesNotMatch(chat,/\/v3\/messages/);
  assert.doesNotMatch(chat,/dangerouslySetInnerHTML/);
});

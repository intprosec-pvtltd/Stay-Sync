import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {startBackgroundRefresh,OWNER_REFRESH_MS} from '../src/background-refresh.mjs';
function environment(){
 const win=new EventTarget(),doc=new EventTarget();doc.hidden=false;let tick,cleared=false;
 win.setInterval=(fn,ms)=>{assert.equal(ms,30000);tick=fn;return 1};win.clearInterval=id=>{assert.equal(id,1);cleared=true};
 return {win,doc,tick:()=>tick(),cleared:()=>cleared};
}
test('refresh cadence is thirty seconds',()=>assert.equal(OWNER_REFRESH_MS,30000));
test('refreshes only while visible and on returning focus',async()=>{
 const e=environment();let calls=0;const stop=startBackgroundRefresh(async()=>{calls++},e);
 await e.tick();assert.equal(calls,1);e.doc.hidden=true;await e.tick();assert.equal(calls,1);
 e.doc.hidden=false;e.doc.dispatchEvent(new Event('visibilitychange'));await Promise.resolve();assert.equal(calls,2);
 e.win.dispatchEvent(new Event('focus'));await Promise.resolve();assert.equal(calls,3);stop();assert.ok(e.cleared());await e.tick();assert.equal(calls,3);
});
test('overlap is skipped and cleanup aborts outstanding request',async()=>{
 const e=environment();let calls=0,signal,finish;const stop=startBackgroundRefresh(s=>{calls++;signal=s;return new Promise(r=>{finish=r})},e);
 const first=e.tick();await e.tick();e.win.dispatchEvent(new Event('focus'));assert.equal(calls,1);stop();assert.equal(signal.aborted,true);finish();await first;await e.tick();assert.equal(calls,1);
});
test('temporary failure does not stop future refreshes',async()=>{
 const e=environment();let calls=0;const stop=startBackgroundRefresh(async()=>{if(++calls===1)throw Error('offline')},e);await e.tick();await e.tick();assert.equal(calls,2);stop();
});
const source=name=>readFileSync(new URL('../src/'+name,import.meta.url),'utf8');
test('settings accessible from profile only and logout is icon-only',()=>{
 const s=source('main.jsx');assert.doesNotMatch(s,/\['Settings',/);assert.match(s,/owner-profile-link[^>]*onClick=\{\(\)=>setTab\('Settings'\)\}/);assert.match(s,/aria-label="Open account settings"/);assert.match(s,/owner-signout[^>]*aria-label="Sign out"[^>]*><LogOut[^>]*\/><\/button>/);assert.match(s,/tab==='Settings'&&<><OwnerAccount/);
});
test('all five refresh controls removed and background reads retained',()=>{
 for(const name of ['main.jsx','OwnerOperations.jsx','OwnerReviews.jsx','HelpCenter.jsx','SupportAccess.jsx']){const s=source(name);assert.doesNotMatch(s,/RefreshCw|>\s*Refresh(?: tickets)?\s*<|className="refresh"/);assert.match(s,/useBackgroundRefresh\(/);}
});
test('background reads preserve existing data and avoid resetting editable views',()=>{
 const s=source('main.jsx');assert.match(s,/\.\.\.previous,\.\.\.Object\.fromEntries\(results\.filter\(Boolean\)\)/);assert.match(s,/quiet&&writes\.current/);assert.match(s,/sessionStorage\.getItem\('pg_token'\)===token/);
 assert.match(source('OwnerOperations.jsx'),/!lock\.current&&!dialog&&historyPage===0/);assert.match(source('OwnerAccount.jsx'),/if\(!dirty\.current\)setName\(p\.name\)/);assert.match(source('HelpCenter.jsx'),/!reply\.trim\(\)&&page===0/);
});

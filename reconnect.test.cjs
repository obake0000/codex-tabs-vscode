'use strict';
const test=require('node:test'), assert=require('node:assert/strict');
const {phoneControls}=require('./chat-list');
const start=['この窓で開始','開始する'], retry=['この窓につなぎ直す','つなぎ直す'], pair=['接続コードを表示','本人の端末用に発行','登録を確認'];
function setup(){
 const c={id:'A',env:{installationId:'i',status:'disabled',serverName:'obake',environmentId:null},calls:[],dialogs:[],todo:[],claimed:true,devices:[]};
 const dialog=async(t,o,...buttons)=>{
   c.dialogs.push([t,o.detail,buttons]);if(!buttons.length)return;
   const next=c.todo.shift();const a=typeof next==='function'?next():next;
   if(a&&!buttons.includes(a)){c.bad=a;throw Error('invalid action');}
   return a;
 };
 const rpc=async(m,p)=>{
   c.calls.push([m,p]);
   if(c.fail===m)throw Error('private');
   if(m==='remoteControl/enable')Object.assign(c.env,{status:'connected',environmentId:'e'});
   if(m==='remoteControl/disable')Object.assign(c.env,{status:'disabled',environmentId:null});
   if(m==='remoteControl/client/list')return {data:c.devices};
   if(m==='remoteControl/pairing/start')return {environmentId:'e',manualPairingCode:'TEST-1234'};
   if(m==='remoteControl/pairing/status')return {claimed:c.claimed};
   return {...c.env};
 };
 const run=phoneControls({showInformationMessage:dialog,showWarningMessage:dialog},rpc,async()=>true,async()=>{},()=>c.id,()=>'pm');
 c.run=async(...actions)=>{c.todo.push(...actions);await run();assert(!c.bad);assert.equal(c.todo.length,0);};
 c.count=m=>c.calls.filter(([n])=>n==='remoteControl/'+m).length;
 return c;
}
for(const state of ['errored','connected'])test('本人が開始した窓だけ再接続 '+state,async()=>{
 const c=setup();await c.run(...start);c.env.status=state;await c.run(...retry);
 assert.equal(c.count('enable'),2);assert.equal(c.count('disable'),1);assert.equal(c.env.status,'connected');
 assert(c.calls.filter(([m])=>/enable|disable/.test(m)).every(([,p])=>p.ephemeral===true));
});
test('中止または接続先変更で切断しない',async()=>{
 const c=setup();await c.run(...start,retry[0]);await c.run(retry[0],()=>{c.env.environmentId='y';return retry[1]});assert.equal(c.count('disable'),0);
});
test('別アカウントの接続を操作しない',async()=>{
 const c=setup();await c.run(...start);c.id='B';await c.run();assert.deepEqual(c.dialogs.at(-1)[2],[]);
});
test('停止失敗時は重複して開始しない',async()=>{
 const c=setup();c.fail='remoteControl/disable';await c.run(...start,...retry);assert.equal(c.count('enable'),1);
});
for(const claimed of [true,false])test('登録確認は実際の回答に従う '+claimed,async()=>{
 const c=setup();c.claimed=claimed;await c.run(...start,...pair);
 assert.equal(c.count('pairing/status'),1);assert.equal(c.dialogs.at(-1)[0].startsWith('登録を確認しました'),claimed);
 assert.equal(c.dialogs.filter(d=>JSON.stringify(d).includes('TEST-1234')).length,1);
});
for(const result of ['empty','known','unavailable'])test('端末の一覧 '+result,async()=>{
 const c=setup();if(result==='known')c.devices=[{clientId:'private'}];if(result==='unavailable')c.fail='remoteControl/client/list';
 await c.run(...start,'登録端末を確認');assert.equal(c.count('client/list'),1);
 assert.match(c.dialogs.at(-2)[0],{empty:/登録端末はありません/,known:/登録端末があります/,unavailable:/確認できません/}[result]);
 assert(!JSON.stringify(c.dialogs).includes('private'));
});

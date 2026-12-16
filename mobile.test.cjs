"use strict";
const test=require("node:test"), assert=require("node:assert/strict");
const {phoneControls}=require("./chat-list.js");
function setup(state="disabled") {
  const calls=[],dialogs=[],choices=[];
  const env={status:state,installationId:"win-A",environmentId:"env",serverName:"Lab"};
  const control={trusted:true,fail:"",conflict:false};
  const dialog=async (title,o,...actions)=>{
    dialogs.push({title,o,actions});if(!actions.length)return;
    const result=choices.shift();if(typeof result==="function")return result();
    if(result && !actions.includes(result))throw Error("invalid choice");
    return result;
  };
  async function rpc(method,params){
    calls.push({method,params});if(method===control.fail)throw Error("simulated, never display this");
    if(method==="remoteControl/pairing/start")return {environmentId:control.conflict?"other":"env",manualPairingCode:"DEMO-0000",pairingCode:"not-for-display"};
    if(method==="remoteControl/enable")env.status="connected";
    if(method==="remoteControl/disable")env.status="disabled";
    return {...env};
  }
  const phone=phoneControls({showWarningMessage:dialog,showInformationMessage:dialog},rpc,async()=>control.trusted,async()=>{});
  return {phone,choices,calls,dialogs,control,env};
}
const start=["この窓で開始","開始する"], pair=["接続コードを表示","本人の端末用に発行"],stop=["この窓で停止","停止する"];
test("no start on install, dismissal, refusal or missing account",async()=>{
 const x=setup();assert.equal(x.calls.length,0);
 await x.phone();x.choices.push(start[0]);await x.phone();x.control.trusted=false;await x.phone();
 assert(x.calls.every(c=>c.method==="remoteControl/status/read"));assert.equal(x.env.status,"disabled");
});
test("explicit enable and confirmed disable use only ephemeral mode",async()=>{
 const x=setup();x.choices.push(...start);await x.phone();assert.equal(x.env.status,"connected");
 x.choices.push(...stop);await x.phone();assert.equal(x.env.status,"disabled");
 assert.deepEqual(x.calls.filter(c=>!c.method.endsWith("/read")),["enable","disable"].map(m=>({method:"remoteControl/"+m,params:{ephemeral:true}})));
});
test("existing connection cannot be taken over, stopped or paired",async()=>{
 const x=setup("connected");await x.phone();assert.equal(x.calls.length,1);assert.deepEqual(x.dialogs[0].actions,[]);
});
test("manual code is only shown locally after two user choices",async()=>{
 const x=setup();x.choices.push(...start,...pair);await x.phone();
 assert.equal(x.calls.filter(c=>c.method.endsWith("pairing/start")).length,1);
 assert(x.dialogs.at(-1).o.detail.includes("DEMO-0000"));assert(!JSON.stringify(x.dialogs).includes("not-for-display"));
});
test("no code for a different environment and no credentials in errors",async()=>{
 const x=setup();x.control.conflict=true;x.choices.push(...start,...pair);await x.phone();
 assert(!JSON.stringify(x.dialogs).includes("DEMO-0000"));
 x.control.fail="remoteControl/status/read";await x.phone();assert(!JSON.stringify(x.dialogs).includes("simulated"));
});
test("switching account or server while a prompt is open cancels mutation",async()=>{
 for(const kind of ["account","server"]){
  const x=setup();x.choices.push(start[0],()=>{if(kind==="account")x.control.trusted=false;else x.env.installationId="switched";return start[1]});
  await x.phone();assert.equal(x.env.status,"disabled");
 }
});
test("parallel clicks don't cause a second request, timeout is never retried",async()=>{
 const x=setup();x.control.fail="remoteControl/enable";x.choices.push(...start);
 await Promise.all([x.phone(),x.phone()]);assert.equal(x.calls.filter(c=>c.method==="remoteControl/enable").length,1);
});
test("disconnect without confirmation leaves active service intact",async()=>{
 const x=setup();x.choices.push(...start,stop[0]);await x.phone();assert.equal(x.env.status,"connected");
});

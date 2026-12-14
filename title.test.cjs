"use strict";
const assert = require("node:assert/strict");
const {bindTitle}=require("./chat-list");
const ids=[1,2,3].map(i=>"00000000-0000-7000-8000-00000000000"+i);
const listeners=new Set(),reads=[];
const server={registerInternalNotificationHandler(f){listeners.add(f);return{dispose(){listeners.delete(f)}}}};
function panel(){return {title:"Codex",onDidDispose(fn){this.close=fn;return {dispose(){}}}}}
const a=panel(),b=panel();
const bind=(p,i)=>bindTitle(p,ids[i],server,(_,id)=>new Promise(done=>reads.push({id,done})),()=>true);
function rename(i,name){for(const fn of listeners) fn({method:"thread/name/updated",params:{threadId:ids[i],threadName:name}})}
(async()=>{
 bind(a,0);bind(b,1);bind(a,0);
 assert.equal(reads.length,2);
 rename(1,"Second");rename(0,"First");rename(0,"  ");rename(2,"unrelated");
 reads[1].done("late B");reads[0].done("late A");await Promise.resolve();
 assert.deepEqual([a.title,b.title],["First","Second"]);
 rename(0,"変更後");assert.equal(a.title,"変更後");
 bind(a,2);rename(0,"old");reads[2].done("再表示");await Promise.resolve();
 assert.equal(a.title,"再表示");assert.equal(listeners.size,2);
 b.close();rename(1,"after close");assert.equal(b.title,"Second");
 rename(2,"😀".repeat(32));assert.equal(a.title,"😀".repeat(30)+"…");
 a.close();assert.equal(listeners.size,0);
 const c=panel();bind(c,0);reads[3].done("");await Promise.resolve();
 for(const fn of listeners)fn({method:"turn/completed",params:{threadId:ids[0]}});
 await new Promise(r=>setTimeout(r,720));reads[4].done("通知なし");await Promise.resolve();
 assert.equal(c.title,"通知なし");c.close();
 console.log("OK: reverse order, rebind, stale lookup, rename, empty, closed, Unicode, completion fallback");
})().catch(e=>{console.error(e);process.exitCode=1});

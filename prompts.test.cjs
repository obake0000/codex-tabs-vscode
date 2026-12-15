"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { bindTitle, prompts } = require("./chat-list.js");

const id1 = "11111111-1111-4111-8111-111111111111";
const id2 = "22222222-2222-4222-8222-222222222222";
function fixture() {
    const calls = [], replies = [], pending = [], handlers = new Set();
    const panel = {
        visible: true, title: "Codex", webview: { async postMessage(message) { replies.push(message); } },
        onDidDispose(fn) { this.disposeHandler = fn; return { dispose() {} }; },
        close() { this.visible = false; this.disposeHandler?.(); }
    };
    const otherWebview = { async postMessage(message) { replies.push(message); } };
    const server = {
        request(method, params) {
            calls.push({ method, params });
            return new Promise((resolve, reject) => pending.push({ resolve, reject }));
        },
        registerInternalNotificationHandler(fn) { handlers.add(fn); return { dispose() { handlers.delete(fn); } }; }
    };
    const bind = (threadId=id1, target=panel) => bindTitle(target, threadId, server, async()=>"Test", ()=>true);
    function resolve(index, data, nextCursor=null) {
        pending[index].resolve({ result: { data, nextCursor } });
    }
    async function flush() { await new Promise(resolve => setImmediate(resolve)); }
    return { panel, otherWebview, server, calls, replies, pending, bind, resolve, flush };
}
const user = (text, extras=[]) => ({ type:"userMessage", content:[{type:"text",text},...extras] });

test("prompts uses only the thread bound to the same live panel and webview", async () => {
    const h=fixture();h.bind(id1);
    await prompts(h.panel,h.panel.webview,h.server,{id:id2,seq:1});
    await prompts(h.panel,h.otherWebview,h.server,{id:id1,seq:2});
    h.panel.visible=false;
    await prompts(h.panel,h.panel.webview,h.server,{id:id1,seq:3});
    h.panel.visible=true;
    await prompts(h.panel,h.panel.webview,h.server,{id:id1,seq:1.5});
    assert.equal(h.calls.length,0);
});

test("requests descending summaries in pages of twenty and returns the next cursor", async () => {
    const h=fixture();h.bind(id1);
    const first=prompts(h.panel,h.panel.webview,h.server,{id:id1,seq:10});
    assert.deepEqual(h.calls[0],{method:"thread/turns/list",params:{threadId:id1,limit:20,sortDirection:"desc",itemsView:"summary",cursor:null}});
    h.resolve(0,Array.from({length:20},(_,i)=>({items:[user(`new-${i}`)]})),"cursor-1");
    await first;await h.flush();
    assert.equal(h.replies[0].texts.length,20);assert.equal(h.replies[0].more,true);
    const second=prompts(h.panel,h.panel.webview,h.server,{id:id1,seq:11,more:true});
    assert.equal(h.calls[1].params.cursor,"cursor-1");
    h.resolve(1,[{items:[user("older-20")]},{items:[user("older-21")]}],null);
    await second;await h.flush();
    assert.deepEqual(h.replies[1].texts,["older-20","older-21"]);assert.equal(h.replies[1].more,false);
});

test("extracts only user text parts and skips blank or internal prompt markers", async () => {
    const h=fixture();h.bind(id1);
    const run=prompts(h.panel,h.panel.webview,h.server,{id:id1,seq:4});
    h.resolve(0,[
        {items:[user(" newest ",[{type:"image",data:"private"}])]},
        {items:[{type:"assistantMessage",content:[{type:"text",text:"assistant"}]},user("older",[{type:"text",text:"second part"}])]},
        {items:[user("  ")]},
        {items:[user("<environment_context>hidden") ]},
        {items:[user("# AGENTS.md instructions\n<INSTRUCTIONS>hidden")]}
    ]);
    await run;await h.flush();
    assert.deepEqual(h.replies[0].texts,[" newest ","older\nsecond part"]);
});

test("reports server errors and malformed responses, while ignoring a request after disposal", async () => {
    const h=fixture();h.bind(id1);
    const fail=prompts(h.panel,h.panel.webview,h.server,{id:id1,seq:1});
    h.pending[0].resolve({error:{message:"private server detail"}});await fail;await h.flush();
    assert.deepEqual(h.replies[0],{type:"codex-tabs-prompts-result",id:id1,seq:1,failed:true});
    const malformed=prompts(h.panel,h.panel.webview,h.server,{id:id1,seq:2});
    h.pending[1].resolve({result:{data:null}});await malformed;await h.flush();
    assert.equal(h.replies[1].failed,true);assert.equal(JSON.stringify(h.replies[1]).includes("private server detail"),false);
    const delayed=prompts(h.panel,h.panel.webview,h.server,{id:id1,seq:3});
    h.panel.close();h.resolve(2,[{items:[user("late")] }]);await delayed;await h.flush();
    assert.equal(h.replies.length,2);
});

test("a newer same-panel binding rejects the previous thread and stale request completion", async () => {
    const h=fixture();h.bind(id1);
    const delayed=prompts(h.panel,h.panel.webview,h.server,{id:id1,seq:1});
    h.bind(id2);
    await prompts(h.panel,h.panel.webview,h.server,{id:id1,seq:2});
    const current=prompts(h.panel,h.panel.webview,h.server,{id:id2,seq:3});
    h.resolve(1,[{items:[user("current thread")]}]);await current;await h.flush();
    h.resolve(0,[{items:[user("stale thread")]}]);await delayed;await h.flush();
    assert.deepEqual(h.calls.map(c=>c.params.threadId),[id1,id2]);
    assert.equal(h.replies.length,1);assert.deepEqual(h.replies[0].texts,["current thread"]);
});

test("rapid overlapping requests return only the latest sequence", async () => {
    const h=fixture();h.bind(id1);
    const first=prompts(h.panel,h.panel.webview,h.server,{id:id1,seq:1});
    const latest=prompts(h.panel,h.panel.webview,h.server,{id:id1,seq:2});
    h.resolve(1,[{items:[user("second request")] }]);await latest;await h.flush();
    h.resolve(0,[{items:[user("first request")] }]);await first;await h.flush();
    assert.equal(h.replies.length,1);assert.deepEqual(h.replies[0].texts,["second request"]);
});

test("prompt-history VM recalls, pages, and restores a draft without submitting", async () => {
    const listeners=new Map();
    const dom={isContentEditable:true,attrs:{},addEventListener(type,fn){listeners.set(`dom:${type}`,fn);},removeEventListener(type){listeners.delete(`dom:${type}`);},
        getAttribute(name){return this.attrs[name]??null;},closest(){return {};}};
    const win={addEventListener(type,fn){listeners.set(`window:${type}`,fn);},removeEventListener(type){listeners.delete(`window:${type}`);}};
    const document={activeElement:dom,querySelector(){return null;}};
    const posted=[];let text="draft",restored;
    const editor={view:{dom,state:{selection:{empty:true,from:1},doc:{childCount:1},isDestroyed:false}},
        getText(){return text;},setText(next){text=next;},restoreDocument(doc,plain){restored={doc,plain};text='draft';},
        dictation:{document:{snapshot:true},isActive:false},persistedTextFormat:"plain"};
    const sandbox={window:win,document,setTimeout,clearTimeout,Math};
    vm.runInNewContext(fs.readFileSync(require("node:path").join(__dirname,"prompt-history.js"),"utf8"),sandbox);
    const dispose=sandbox.tabsPromptHistory(editor,id1,()=>({postMessage:m=>posted.push(m)}));
    function key(key){let prevented=false,stopped=false;listeners.get("window:keydown")({target:dom,key,preventDefault(){prevented=true;},stopImmediatePropagation(){stopped=true;}});return{prevented,stopped};}
    const up=key("ArrowUp");assert.deepEqual(up,{prevented:true,stopped:true});assert.equal(posted[0].more,false);
    listeners.get("window:message")({data:{type:"codex-tabs-prompts-result",id:id1,seq:posted[0].seq,texts:["latest","older"],more:true}});
    assert.equal(text,"latest");key("ArrowUp");assert.equal(text,"older");
    key("ArrowUp");assert.equal(posted[1].more,true);
    listeners.get("window:message")({data:{type:"codex-tabs-prompts-result",id:id1,seq:posted[1].seq,texts:["oldest"],more:false}});
    assert.equal(text,"oldest");key("ArrowDown");assert.equal(text,"older");key("ArrowDown");assert.equal(text,"latest");key("ArrowDown");
    assert.equal(text,"draft");assert.deepEqual(restored,{doc:{snapshot:true},plain:true});
    dispose();assert.equal(listeners.has("window:keydown"),false);
});

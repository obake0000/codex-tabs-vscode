"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const { registerAccount } = require("./chat-list.js");

const emailA = "alice.longname@example.com";
const emailB = "bob.second@example.net";

function makeHarness({ account = { type: "chatgpt", email: emailA, planType: "plus", workspaceName: "Personal" }, sessions, fail = {}, loginResult, accountDelay } = {}) {
    let provider;
    const calls = [];
    const handlers = new Set();
    const commands = new Map();
    const picks = [];
    const warnings = [];
    const opened = [];
    let pickMatcher;
    let warningChoice;
    let disposed = false;
    const server = {
        async request(method, params) {
            calls.push({ method, params });
            if (fail[method]) throw fail[method];
            if (method === "account/read") {
                if (accountDelay) await accountDelay;
                return { result: { account, userId: account?.type === "chatgpt" ? "user-a" : null, requiresOpenaiAuth: false, workspaceRouting: null } };
            }
            if (method === "account/rateLimits/read") return {result:{rateLimits:{
                primary:{windowDurationMins:300,usedPercent:10},secondary:{windowDurationMins:10080,usedPercent:11}
            }}};
            if (method === "accountSession/list") return { result: sessions ?? { activeSessionId: null, sessions: [] } };
            if (method === "accountSession/switch") return { result: sessions ?? { activeSessionId: params.sessionId, sessions: [] } };
            if (method === "account/login/start") return { result: loginResult ?? { type: "chatgpt", loginId: "login-1", authUrl: "https://auth.openai.com/codex/login" } };
            return { result: {} };
        },
        registerInternalNotificationHandler(fn) {
            handlers.add(fn);
            return { dispose() { handlers.delete(fn); } };
        }
    };
    const status = {
        text: "", tooltip: "", command: undefined, visible: false,
        show() { this.visible = true; }, hide() { this.visible = false; }, dispose() { disposed = true; }
    };
    const vscode = {
        workspace: {isTrusted:true},
        StatusBarAlignment: { Left: 1 },
        window: {
            registerWebviewViewProvider(id,p) {
                assert.equal(id,"chatgpt.accountSettings");
                provider=p;
                return {dispose(){}};
            },
            createStatusBarItem() { return status; },
            async showQuickPick(items, options) {
                picks.push({ items, options });
                if (!pickMatcher) return undefined;
                return pickMatcher(items, options);
            },
            async showWarningMessage(message, options, ...choices) {
                warnings.push({ message, options, choices });
                return warningChoice;
            },
            async showInformationMessage() {},
            async showErrorMessage() {}
        },
        commands: {
            registerCommand(name, fn) {
                commands.set(name, fn);
                return { dispose() { commands.delete(name); } };
            }
        },
        env: { async openExternal(uri) { opened.push(String(uri)); return true; } },
        Uri: { parse(value) { return { toString: () => value, value }; } }
    };
    const subscriptions = [];
    const api = registerAccount(vscode, subscriptions, server);
    const choose = matcher => { pickMatcher = matcher; };
    const chooseLabel = text => choose(items => items.find(item => String(item.label).includes(text)));
    const notify = method => { for (const fn of [...handlers]) fn({ method, params: {} }); };
    async function panel(){
        let handle;
        const events=[];
        const sub=()=>({dispose(){}});
        const webview={
            onDidReceiveMessage(fn){handle=fn;return sub();},
            postMessage(msg){events.push(msg);return true;}
        };
        const view={visible:true,webview,onDidDispose:sub,onDidChangeVisibility:sub};
        provider.resolveWebviewView(view);
        assert(!webview.html.includes(emailA));
        await handle({action:"ready"});
        await new Promise(resolve=>setImmediate(resolve));
        return {view,latest:()=>events.at(-1),send:(action,revision=events.at(-1).revision)=>handle({action,revision})};
    }
    return { vscode, server, panel,setAccount(a){account=a;},api, status, calls, handlers, commands, picks, warnings, opened, subscriptions, choose, chooseLabel,
        setWarningChoice(value) { warningChoice = value; }, notify, get disposed() { return disposed; } };
}

function session(sessionId, email, active, workspaces) {
    return { sessionId, email, userId: `id-${sessionId}`, displayName: null, imageUrl: null,
        lastUsedAt: 1n, isActive: active, selectedWorkspaceAccountId: workspaces?.[0]?.accountId ?? null,
        workspaces: workspaces ?? [] };
}

test("shows a masked current account and registers the account command", async () => {
    const h = makeHarness();
    assert.equal(typeof h.api.refresh, "function");
    assert.equal(typeof h.api.menu, "function");
    assert.equal(h.status.text.includes(emailA), false);
    await h.api.refresh();
    assert.match(h.status.text, /\$\(account\).*Codex/i);
    assert.match(h.status.text, /a[^\s@]*@example\.com/i);
    assert.equal(h.status.text.includes(emailA), false);
    assert.equal(h.status.command, "chatgpt.history.account");
    assert.equal(h.commands.has("chatgpt.history.account"), true);
    assert(h.calls.some(c => c.method === "account/read"));
});

test("account command reloads current data and offers login, logout, refresh, and other identities", async () => {
    const h = makeHarness({ sessions: { activeSessionId: "s1", sessions: [
        session("s1", emailA, true, [{ accountId: "ws-a", name: "Personal", kind: "personal" }]),
        session("s2", emailB, false, [{ accountId: "ws-b", name: "Work space", kind: null }])
    ] } });
    h.choose(() => undefined);
    await h.api.menu();
    assert.deepEqual(h.calls.slice(-2).map(c => c.method), ["account/read", "accountSession/list"]);
    const labels = h.picks.at(-1).items.flatMap(x => [String(x.label), String(x.description ?? "")]);
    assert.match(h.picks.at(-1).options.title, new RegExp(emailA.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
    for (const expected of [emailB, "ログイン", "ログアウト", "更新", "Work space"])
        assert(labels.some(label => label.includes(expected)), `missing menu item: ${expected}`);
    await h.api.menu();
    assert.deepEqual(h.calls.slice(-2).map(c => c.method), ["account/read", "accountSession/list"]);
});

test("notifies refresh account state; unauthenticated state remains usable", async () => {
    const h = makeHarness({ account: null, sessions: { activeSessionId: null, sessions: [] } });
    await h.api.refresh();
    assert.match(h.status.text, /Codex/i);
    assert.equal(h.status.text.includes("undefined"), false);
    const before = h.calls.length;
    h.notify("account/updated");
    await new Promise(resolve => setImmediate(resolve));
    assert(h.calls.length > before);
    assert.equal(h.handlers.size, 1);
});

test("refresh failure does not expose an address or throw", async () => {
    const h = makeHarness({ fail: { "account/read": new Error("offline-secret") } });
    await assert.doesNotReject(h.api.refresh());
    assert.equal(h.status.text.includes(emailA), false);
    assert.equal(h.status.text.includes("offline-secret"), false);
});

test("switch is cancelled without mutation when the confirmation is declined", async () => {
    const h = makeHarness({ sessions: { activeSessionId: "s1", sessions: [
        session("s1", emailA, true, [{ accountId: "ws-a", name: "Personal", kind: null }]),
        session("s2", emailB, false, [{ accountId: "ws-b", name: "Work", kind: null }])
    ] } });
    h.chooseLabel(emailB);
    h.setWarningChoice(undefined);
    await h.api.menu();
    assert.equal(h.calls.some(c => c.method === "accountSession/switch"), false);
});

test("switch targets the selected session and workspace pair only after confirmation", async () => {
    const h = makeHarness({ sessions: { activeSessionId: "s1", sessions: [
        session("s1", emailA, true, [{ accountId: "ws-a", name: "Personal", kind: null }]),
        session("s2", emailB, false, [
            { accountId: "ws-b", name: "Work", kind: null },
            { accountId: "ws-c", name: "Other workspace", kind: null }
        ]),
        session("s3", emailB, false, [{ accountId: "ws-d", name: "Other login", kind: null }])
    ] } });
    h.choose(items => items.find(item => item.sessionId === "s2" && item.accountId === "ws-c")
        ?? items.find(item => String(item.label).includes("Other workspace"))
        ?? items.find(item => String(item.label).includes(emailB)));
    h.setWarningChoice("切り替える");
    await h.api.menu();
    const call = h.calls.find(c => c.method === "accountSession/switch");
    assert.deepEqual(call?.params, { sessionId: "s2", accountId: "ws-c", allowBrowserLogin: true });
});

test("logout is confirmed before request; cancelling leaves server untouched", async () => {
    const h = makeHarness();
    h.chooseLabel("ログアウト");
    h.setWarningChoice(undefined);
    await h.api.menu();
    assert.equal(h.calls.some(c => c.method === "account/logout"), false);
    assert.equal(h.warnings.length, 1);
});

test("logout executes only after explicit confirmation", async () => {
    const h = makeHarness();
    h.chooseLabel("ログアウト");
    h.setWarningChoice("ログアウト");
    await h.api.menu();
    assert.equal(h.calls.some(c => c.method === "account/logout"), true);
});

test("login opens only the official OpenAI auth URL", async () => {
    const h = makeHarness();
    h.chooseLabel("ログイン");
    h.setWarningChoice("ログイン");
    await h.api.menu();
    assert.deepEqual(h.opened, ["https://auth.openai.com/codex/login"]);
    assert(h.calls.some(c => c.method === "account/login/start" && c.params?.type === "chatgpt"));
    for (const fn of [...h.handlers]) fn({ method: "account/login/completed", params: { loginId: "login-1", success: true } });
});

test("login refuses a non-OpenAI or malformed URL", async () => {
    const h = makeHarness({ loginResult: { type: "chatgpt", loginId: "login-evil", authUrl: "https://auth.openai.com.attacker.invalid/" } });
    h.chooseLabel("ログイン");
    h.setWarningChoice("ログイン");
    await h.api.menu();
    assert.deepEqual(h.opened, []);
});

test("notification and stale delayed refresh cannot replace newer account state", async () => {
    let release;
    const delayed = new Promise(resolve => { release = resolve; });
    const h = makeHarness({ accountDelay: delayed });
    const pending = h.api.refresh();
    await new Promise(resolve => setImmediate(resolve));
    h.notify("account/login/completed");
    release();
    await pending;
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(h.status.text.includes("undefined"), false);
    assert(h.calls.filter(c => c.method === "account/read").length >= 2);
});

test("settings show exact identity and usage, block invalid or stale requests, confirm before logout", async()=>{
    const h=makeHarness();
    const p=await h.panel();
    assert.equal(p.latest().email,emailA);
    assert.deepEqual(p.latest().usage,[{label:"5時間",percent:10},{label:"週間",percent:11}]);
    await p.send("login");
    await p.send("logout",p.latest().revision-1);
    assert.equal(h.warnings.length,0);
    await p.send("logout");
    assert.equal(h.warnings.length,1);
    assert(!h.calls.some(c=>c.method==="account/logout"));
    h.setWarningChoice("ログアウト");
    h.setAccount({type:"chatgpt",email:emailB});
    await p.send("logout");
    assert(!h.calls.some(c=>c.method==="account/logout"));
    assert.equal(p.latest().email,emailB);
    await p.send("logout");
    assert.equal(h.calls.filter(c=>c.method==="account/logout").length,1);
    assert.equal(h.picks.length,0);
});

test("settings switch offers only saved sessions and browser login",async()=>{
    const h=makeHarness({sessions:{activeSessionId:"s1",sessions:[
        session("s1",emailA,true),session("s2",emailB,false,[{accountId:"ws-b",name:"Work",kind:null}])
    ]}});
    const p=await h.panel();
    h.choose(items=>items.find(i=>i.kind==="switch"));
    h.setWarningChoice("切り替える");
    await p.send("switch");
    assert.deepEqual(h.picks.at(-1).items.map(i=>i.kind),["switch","login"]);
    assert(h.calls.some(c=>c.method==="accountSession/switch"&&c.params.sessionId==="s2"));
});

test("signed out settings start login and can cancel only this login",async()=>{
    const h=makeHarness({account:null});
    const p=await h.panel();
    assert.equal(p.latest().state,"signedOut");
    h.setWarningChoice("ログイン");
    await p.send("login");
    assert.equal(h.opened.length,1);
    assert.equal(p.latest().state,"waiting");
    await p.send("cancel");
    assert(h.calls.some(c=>c.method==="account/login/cancel"&&c.params.loginId==="login-1"));
    assert.equal(p.latest().state,"signedOut");
});

test("settings omit unavailable limits and ignore hidden view messages",async()=>{
    const h=makeHarness({fail:{"account/rateLimits/read":new Error()}});
    const p=await h.panel();
    assert.deepEqual(p.latest().usage,[]);
    assert.equal(p.latest().email,emailA);
    p.view.visible=false;
    await p.send("logout");
    assert.equal(h.warnings.length,0);
});

test("phone action in the signed-in account panel reaches the current server only",async()=>{
 const h=makeHarness(); const p=await h.panel();const dialogs=[];
 const previous=h.server.request.bind(h.server);
 h.server.request=async(m,params)=>{
   if(!m.startsWith('remoteControl/'))return previous(m,params);
   dialogs.push(m);return {result:{installationId:'test',status:'disabled',serverName:'test'}};
 };
 assert(p.view.webview.html.includes('スマホ接続'));
 h.vscode.window.showInformationMessage=async(t,o,...buttons)=>{dialogs.push(buttons[0])};
 await p.send('phone');assert.deepEqual(dialogs,['remoteControl/status/read','この窓で開始']);
 h.vscode.workspace.isTrusted=false;await p.send('phone');assert.equal(dialogs.length,2);
 h.vscode.workspace.isTrusted=true;h.vscode.env.remoteName='ssh-remote';await p.send('phone');assert.equal(dialogs.length,2);
});

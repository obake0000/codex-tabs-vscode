"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const { registerAccount } = require("./chat-list.js");

const emailA = "alice.longname@example.com";
const emailB = "bob.second@example.net";

function makeHarness({ account = { type: "chatgpt", email: emailA, planType: "plus", workspaceName: "Personal" }, sessions, fail = {}, loginResult, accountDelay } = {}) {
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
        StatusBarAlignment: { Left: 1 },
        window: {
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
    return { api, status, calls, handlers, commands, picks, warnings, opened, subscriptions, choose, chooseLabel,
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

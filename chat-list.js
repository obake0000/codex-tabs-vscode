"use strict";

const openCommand = "chatgpt.history.open";
const refreshCommand = "chatgpt.history.refresh";
const moreCommand = "chatgpt.history.more";
const pageSize = 100;
const changes = new Set([
    "thread/started", "thread/name/updated", "thread/archived",
    "thread/unarchived", "turn/started", "turn/completed", "account/updated"
]);

// Reuse formatters across rows and refreshes.
const clock = new Intl.DateTimeFormat("ja-JP", { hour: "2-digit", minute: "2-digit" });
const calendar = new Intl.DateTimeFormat("ja-JP", { month: "numeric", day: "numeric" });
const stamp = new Intl.DateTimeFormat("ja-JP", {dateStyle:"short", timeStyle:"medium"});

function chatItem(vscode, thread) {
    const label = (thread.name?.trim() || thread.preview?.trim() || "新しいチャット")
        .replace(/\s+/g, " ").slice(0, 160);
    const item = new vscode.TreeItem(label);
    const time = new Date(thread.updatedAt * 1000);
    const today = time.toDateString() === new Date().toDateString();
    item.id = thread.id;
    item.description = today
        ? clock.format(time)
        : calendar.format(time);
    item.tooltip = [label, thread.cwd, stamp.format(time)].filter(Boolean).join("\n");
    item.iconPath = new vscode.ThemeIcon(thread.status?.type === "active" ? "sync~spin" : "comment");
    item.command = { command: openCommand, title: "タブで開く", arguments: [thread.id] };
    return item;
}

module.exports = function registerChatList(vscode, subscriptions, server, conversationUri) {
    const changed = new vscode.EventEmitter();
    let items = [];
    let pages = 1;
    let revision = 0;
    let timer;
    let signature;
    const view = vscode.window.createTreeView("chatgpt.history", {
        treeDataProvider: {
            onDidChangeTreeData: changed.event,
            getTreeItem: item => item,
            getChildren: () => items
        }
    });

    async function refresh() {
        clearTimeout(timer);
        const request = ++revision;
        const rows = new Map();
        let cursor = null;
        try {
            for (let page = 0; page < pages; page++) {
                const { result, error } = await server.request("thread/list", {
                    cursor, limit: pageSize, sortKey: "updated_at", modelProviders: [],
                    archived: false, sourceKinds: [], useStateDbOnly: true
                });
                if (request !== revision) return;
                if (error || !result) throw new Error(error?.message || "履歴を取得できませんでした");
                for (const thread of result.data) {
                    if (thread.ephemeral || thread.attachedToThreadId || thread.source?.subAgent) continue;
                    rows.set(thread.id, chatItem(vscode, thread));
                }
                cursor = result.nextCursor;
                if (!cursor) break;
            }
            const next = JSON.stringify([!!cursor, ...Array.from(rows.values(), x =>
                [x.id, x.label, x.description, x.tooltip, x.iconPath.id])]);
            if (signature === next && items.length && !view.message) return;
            signature = next;
            items = [...rows.values()];
            if (cursor) {
                const more = new vscode.TreeItem("以前のチャットを表示");
                more.command = { command: moreCommand, title: more.label };
                items.push(more);
            }
            view.message = items.length ? undefined : "チャット履歴はまだありません。";
            changed.fire();
        } catch (error) {
            if (request !== revision) return;
            view.message = "履歴を読み込めませんでした。更新ボタンで再試行してください。";
            console.warn("Codex チャット一覧", error.message);
        }
    }

    async function openChat(id) {
        if (!items.some(item => item.id === id && id)) return;
        const uri = conversationUri(id);
        const group = vscode.window.tabGroups.all.find(group => group.tabs.some(tab =>
            tab.input instanceof vscode.TabInputCustom && tab.input.uri.toString() === uri.toString()
        ));
        await vscode.commands.executeCommand("vscode.openWith", uri, "chatgpt.conversationEditor", {
            viewColumn: group?.viewColumn ?? vscode.ViewColumn.Active, preserveFocus: false, preview: false
        });
    }

    subscriptions.push(
        view, changed,
        vscode.commands.registerCommand("chatgpt.history.new", () =>
            vscode.commands.executeCommand("chatgpt.newCodexPanel")),
        vscode.commands.registerCommand(openCommand, openChat),
        vscode.commands.registerCommand(refreshCommand, refresh),
        vscode.commands.registerCommand(moreCommand, () => {
            pages++;
            return refresh();
        }),
        view.onDidChangeVisibility(({ visible }) => {
            if (visible) void refresh();
            else { clearTimeout(timer); revision++; }
        }),
        server.registerInternalNotificationHandler(({ method }) => {
            if (!view.visible || !changes.has(method)) return;
            clearTimeout(timer);
            timer = setTimeout(refresh, 350);
        }),
        { dispose() { revision++; clearTimeout(timer); } }
    );
    if (view.visible) void refresh();
};
const panelStates = new WeakMap();
const validId = id => typeof id === "string" && /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(id);
const cleanTitle = value => typeof value === "string"
    ? value.replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, " ").replace(/\s+/g," ").trim() : "";

// The view that owns the conversation identifies itself. Never guess from focus.
module.exports.bindTitle = function(panel, id, server, lookup, alive) {
    if (!validId(id) || !alive()) return;
    const previous = panelStates.get(panel);
    if (previous?.id === id) return;
    previous?.dispose();
    let token = 0, timer, closed = false, settled = false;
    const active = () => !closed && alive() && panelStates.get(panel)?.id === id;
    function show(value) {
        const title = cleanTitle(value);
        if (!title || !active()) return;
        const chars = Array.from(title);
        panel.title = chars.length > 30 ? chars.slice(0,30).join("")+"…" : title;
    }
    async function read() {
        if (!active()) return;
        const seq = ++token;
        try {
            const title = await lookup(server,id);
            if (active() && seq === token && !settled) show(title);
        } catch { /* Keep the existing tab name until the next matching update. */ }
    }
    function retry(ms) {
        clearTimeout(timer);
        if (!settled) timer = setTimeout(read,ms);
    }
    const sub = server.registerInternalNotificationHandler(({method,params}) => {
        if (!active() || (params?.threadId ?? params?.thread?.id) !== id) return;
        const title = method === "thread/name/updated" ? cleanTitle(params.threadName) : "";
        if (title) {
            ++token; settled = true; clearTimeout(timer); show(title);
        } else if (!settled && (method === "turn/completed" || method === "turn/started" || method === "thread/started")) {
            retry(method === "turn/completed" ? 650 : 220);
        }
    });
    const close = panel.onDidDispose(dispose);
    function dispose() {
        if (closed) return;
        closed = true; ++token; clearTimeout(timer);
        sub.dispose(); close.dispose(); panelStates.delete(panel);
    }
    panelStates.set(panel,{id,dispose});
    void read();
    retry(1600);
};

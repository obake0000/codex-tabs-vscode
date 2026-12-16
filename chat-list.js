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
    const accounts = module.exports.registerAccount(vscode, subscriptions, server);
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
        vscode.commands.registerCommand(refreshCommand, () => Promise.all([refresh(), accounts.refresh()])),
        vscode.commands.registerCommand(moreCommand, () => {
            pages++;
            return refresh();
        }),
        view.onDidChangeVisibility(({ visible }) => {
            if (visible) { void refresh(); void accounts.refresh(); }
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
// Read on demand. Resolve the thread from this panel's binding, never from
// an arbitrary thread id or an editor that merely happens to have focus.
module.exports.prompts = async function prompts(panel, webview, server, request) {
    const state = panelStates.get(panel);
    if (!state || !panel.visible || panel.webview !== webview ||
        state.id !== request.id || !Number.isSafeInteger(request.seq)) return;
    const reply = {type:"codex-tabs-prompts-result",id:state.id,seq:request.seq};
    try {
        const cursor = request.more ? state.cursor : null;
        if (request.more && !cursor) return;
        state.seq = request.seq;
        const {result,error} = await server.request("thread/turns/list", {
            threadId:state.id,limit:20,sortDirection:"desc",itemsView:"summary",cursor
        });
        if (error || !Array.isArray(result?.data)) throw new Error("unavailable");
        if (panelStates.get(panel)!==state || state.seq!==request.seq) return;
        const texts=[];
        for (const turn of result.data) {
            for (const item of [...(turn.items || [])].reverse()) {
                if (item.type !== "userMessage" || !Array.isArray(item.content)) continue;
                const text=item.content.filter(p=>p.type==="text" && typeof p.text==="string")
                    .map(p=>p.text).join("\n");
                if (!text.trim() || /^\s*(?:<send_user_message_question_reply>|<turn_aborted>|<environment_context>|# AGENTS\.md instructions[^\n]*\n\s*<INSTRUCTIONS>)/.test(text)) continue;
                texts.push(text);
            }
        }
        state.cursor = result.nextCursor || null;
        Object.assign(reply,{texts,more:!!state.cursor});
    } catch { reply.failed=true; }
    if (panelStates.get(panel)===state && panel.visible && state.seq===request.seq)
        await webview.postMessage(reply).catch(()=>{});
};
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

// This is the same connection as the official editor. No credential files,
// secondary CLI profiles, cached email addresses or extension access tokens.
module.exports.registerAccount = function registerAccount(vscode, subscriptions, server) {
    const command = "chatgpt.history.account";
    const ui = vscode.window;
    const settingsId = "chatgpt.accountSettings";
    let lastIdentity, usage = [], fetched = 0, usageSeq = 0;
    const settings = ui.registerWebviewViewProvider ? require("./account-panel").register(vscode,subscriptions,{
        id:settingsId, brand:"Codex", run:action=>menu(action),refresh:()=>refresh(true)
    }) : null;
    const bar = ui.createStatusBarItem(command, vscode.StatusBarAlignment.Left, 86);
    bar.name = "Codex のアカウント";
    bar.command = command;
    const active = new Set();
    let revision = 0, closed = false, choosing = false, waiting = null, expiry;
    const plain = value => cleanTitle(value).replace(/\$\(/g,"＄(").slice(0,250);
    function short(value) {
        const [name, domain] = plain(value).split("@");
        if (!name || !domain) return "ログイン中";
        return name.slice(0,Math.min(3, Math.max(1,name.length-1))) + "…" +
            (name.length>5 ? name.slice(-2) : "") + "@" + domain.slice(0,12);
    }
    const modes = { apiKey:"API キー", amazonBedrock:"Amazon Bedrock", gcp:"Google Cloud" };
    function describe(a) {
        if (!a) return "未ログイン";
        if (a.type !== "chatgpt") return modes[a.type] || "メール不明";
        return [plain(a.email) || "メール不明", plain(a.workspaceName), plain(a.planType)]
            .filter(Boolean).join("  /  ");
    }
    function render(label) {
        bar.text = "$(account) Codex " + label;
        bar.tooltip = "Codex 拡張のアカウントを確認・切り替え・ログイン・ログアウト";
        bar.show();
    }
    function display(r) {
        const a=r?.account;
        settings?.update({
            state:waiting?"waiting":!r?"unknown":a?"signedIn":"signedOut",
            email:a?.type==="chatgpt"?plain(a.email):"",
            details:waiting?"ブラウザーでログインを完了してください。":!a?"":
                a.type==="chatgpt"?[!a.email?"メール不明":"",plain(a.workspaceName),
                    plain(a.planType)].filter(Boolean).join(" · "):describe(a),
            canSwitch:a?.type==="chatgpt",usage
        });
    }
    function meters(limits) {
        return [limits?.primary,limits?.secondary].filter(w=>w &&
            Number.isFinite(w.usedPercent)&&w.windowDurationMins>0).map(w=>{
            const n=w.windowDurationMins;
            return {label:n===10080?"週間":n%1440===0?n/1440+"日":n%60===0?n/60+"時間":n+"分",percent:w.usedPercent};
        });
    }
    async function call(method, params) {
        let timer;
        try {
            const r = await Promise.race([server.request(method, params), new Promise((_,reject) => {
                timer = setTimeout(() => reject(new Error("timeout")), 15000);
            })]);
            if (!r || r.error || !Object.hasOwn(r, "result")) throw new Error("request failed");
            return r.result;
        } finally { clearTimeout(timer); }
    }
    async function read() {
        const r = await call("account/read", {refreshToken:false});
        if (!r || !Object.hasOwn(r, "account") ||
            (r.account !== null && !r.account?.type)) throw new Error("account unavailable");
        return r;
    }
    async function refresh(force=false) {
        const seq = ++revision;
        try {
            const r = await read();
            if (closed || seq !== revision) return;
            const a = r.account;
            const key=identity(r);
            if (key!==lastIdentity) {
                usage=[]; fetched=0; usageSeq++; lastIdentity=key;
            }
            render(waiting ? "認証待ち" : a?.type === "chatgpt" ? short(a.email) : describe(a));
            display(r);
            if (settings?.visible && a?.type==="chatgpt" && !waiting &&
                (force || Date.now()-fetched>60000)) {
                const ticket=++usageSeq;
                fetched=Date.now();
                void call("account/rateLimits/read",{}).then(data=>{
                    if (!closed && usageSeq===ticket && lastIdentity===key) {
                        usage=meters(data?.rateLimits);display(r);
                    }
                }).catch(()=>{if (!closed && usageSeq===ticket) {usage=[];display(r);}});
            }
            return r;
        } catch {
            if (!closed && seq === revision) {
                usageSeq++;lastIdentity=undefined;usage=[];
                render("確認できません");display(null);
            }
        }
    }
    async function sessions() {
        try {
            const r = await call("accountSession/list", {refreshWorkspaceMetadata:false});
            if (Array.isArray(r?.sessions)) return r;
        } catch { /* Listing is optional on older connections. */ }
    }
    function choices(data) {
        const result = [];
        for (const s of data?.sessions || []) {
            if (!s.sessionId || !Array.isArray(s.workspaces)) continue;
            const current = data.activeSessionId ? data.activeSessionId === s.sessionId : s.isActive;
            for (const w of s.workspaces) {
                if (!w.accountId || (current && (!s.selectedWorkspaceAccountId ||
                    w.accountId === s.selectedWorkspaceAccountId))) continue;
                const who = plain(s.email) || plain(s.displayName);
                if (!who) continue;
                const workspace = plain(w.name) || (w.kind === "personal" ? "個人用" : "ワークスペース");
                result.push({label:"$(arrow-swap) " + who, description:workspace+" に切り替え",
                    who, workspace, kind:"switch", sessionId:s.sessionId, accountId:w.accountId});
            }
        }
        return result;
    }
    function stopWaiting() {
        clearTimeout(expiry);
        waiting = null;
    }
    async function browser(login) {
        const id = login?.loginId;
        if (!id) throw new Error("missing login");
        waiting = id;
        try {
            const url = new URL(login.authUrl);
            if (url.origin !== "https://auth.openai.com" || url.username || url.password ||
                url.protocol !== "https:") throw new Error("untrusted login host");
            if (!await vscode.env.openExternal(vscode.Uri.parse(url.href,true))) throw new Error("open failed");
        } catch {
            if (waiting === id) {
                stopWaiting();
                await call("account/login/cancel",{loginId:id}).catch(()=>{});
            }
            throw new Error("login unavailable");
        }
        if (waiting !== id || closed) return;
        render("認証待ち");
        display(null);
        expiry = setTimeout(() => {
            if (waiting !== id || closed) return;
            stopWaiting();
            void refresh();
        }, 10*60*1000);
        void ui.showInformationMessage("ブラウザーでCodexに使うアカウントを選び、ログインしてください。");
    }
    function identity(r) {
        const a = r.account;
        return JSON.stringify([r.userId,a?.type,a?.email,a?.workspaceName]);
    }
    let expectedPhoneAccount;
    const phone=phoneControls(ui,call,async()=>{
        if(closed || waiting || !vscode.workspace?.isTrusted || vscode.env?.remoteName) return false;
        const state=await read();
        return !closed && !waiting && state?.account?.type==="chatgpt" &&
            expectedPhoneAccount===lastIdentity && identity(state)===expectedPhoneAccount;
    });
    async function menu(action) {
        if (choosing || closed) return;
        const prior=lastIdentity;
        choosing = true;
        try {
            const r = await refresh();
            if (closed) return;
            if (action && (!r || prior!==identity(r))) {
                void ui.showWarningMessage("現在のアカウントを再確認してください。変更はしていません。");
                return;
            }
            if(action==="phone"){
                expectedPhoneAccount=prior;
                try { await phone(); } finally { expectedPhoneAccount=undefined; }
                return;
            }
            const a = r?.account;
            const list = (!action || action==="switch") && (a?.type === "chatgpt" || a === null) ? await sessions() : undefined;
            const options = [];
            if (waiting) {
                options.push({label:"$(close) 今回のログインを中止",kind:"cancel",id:waiting});
            } else if (r) {
                options.push(...choices(list));
                if (!a || a.type === "chatgpt") options.push({
                    label: a ? "$(sign-in) 別のアカウントでログイン" : "$(sign-in) ChatGPT にログイン",
                    description:"ブラウザーで本人確認",kind:"login"
                });
                if (a) options.push({label:"$(sign-out) ログアウト", kind:"logout"});
            }
            options.push({label:"$(refresh) 表示を更新", kind:"refresh"});
            const pick = action && action!=="switch" ? options.find(x=>x.kind===action) :
                await ui.showQuickPick(action==="switch" ? options.filter(x=>["switch","login"].includes(x.kind)) : options, {
                title:"Codex のアカウント設定  ·  " + (r ? describe(a) : "確認できません"),
                placeHolder: waiting ? "ブラウザーでの本人確認を待っています" :
                    "このPCのCodexで使うアカウントを選択", matchOnDescription:true
            });
            if (!pick || closed) return;
            if (pick.kind === "refresh") { await refresh(); return; }
            if (pick.kind === "cancel") {
                if (waiting === pick.id) {
                    await call("account/login/cancel",{loginId:pick.id});
                    if (waiting === pick.id) stopWaiting();
                    await refresh();
                }
                return;
            }
            if (!r || waiting || !["switch","login","logout"].includes(pick.kind)) return;
            if (active.size) {
                void ui.showWarningMessage("Codex が作業中です。完了してからアカウントを変更してください。");
                return;
            }
            const buttonLabel = {switch:"切り替える",login:"ログイン",logout:"ログアウト"}[pick.kind];
            const question = pick.kind === "switch" ? pick.who+"（"+pick.workspace+"）に切り替えますか？" :
                pick.kind === "login" ? "ブラウザーでChatGPTにログインしますか？" : "Codexからログアウトしますか？";
            const ok = await ui.showWarningMessage(question, {modal:true,
                detail:"現在  "+describe(a)+"\nこのPCで同じ認証を使うCodexの全タブ・別のウィンドウ・CLIにも影響します。作業を保存してから進めてください。履歴はPCに残ります。"
            },buttonLabel);
            if (ok !== buttonLabel || closed) return;
            // A second window may have switched while the picker was open.
            const fresh = await read();
            const updated = list ? await sessions() : undefined;
            const stillListed = pick.kind !== "switch" || choices(updated).some(p =>
                p.sessionId === pick.sessionId && p.accountId === pick.accountId && p.who === pick.who &&
                p.workspace === pick.workspace);
            if (closed || active.size || identity(fresh) !== identity(r) || !stillListed ||
                (list && (!updated || list.activeSessionId !== updated.activeSessionId))) {
                await refresh();
                void ui.showWarningMessage("作業状況かアカウントが変わりました。もう一度選び直してください。");
                return;
            }
            if (pick.kind === "login") {
                await browser(await call("account/login/start",{type:"chatgpt"}));
                return;
            }
            if (pick.kind === "logout") {
                await call("account/logout",undefined);
                const after = await refresh();
                if (!after || after.account) void ui.showWarningMessage("ログアウト後の状態を確認してください。");
                else void ui.showInformationMessage("Codexからログアウトしました。");
                return;
            }
            const switched = await call("accountSession/switch",{
                sessionId:pick.sessionId,accountId:pick.accountId,allowBrowserLogin:true
            });
            if (switched?.loginId) { await browser(switched); return; }
            const after = await refresh();
            const selected = await sessions();
            if (after?.account?.type === "chatgpt" && selected?.activeSessionId === pick.sessionId &&
                selected.sessions.some(s => s.sessionId === pick.sessionId &&
                    s.selectedWorkspaceAccountId === pick.accountId &&
                    (!s.email || !after.account.email || s.email === after.account.email))) {
                void ui.showInformationMessage("Codexのアカウントを切り替えました。");
            } else void ui.showWarningMessage("切り替え先を確認できません。Codex のアカウント設定で更新してください。");
        } catch {
            await refresh();
            void ui.showErrorMessage("Codex のアカウント設定で現在の状態を確認してください。");
        } finally { choosing = false; }
    }
    subscriptions.push(bar, vscode.commands.registerCommand(command,()=>menu()),
        vscode.commands.registerCommand("chatgpt.history.showSettings",()=>
            vscode.commands.executeCommand(settingsId+".focus")),
        server.registerInternalNotificationHandler(({method,params}) => {
            if (closed) return;
            const id = params?.threadId;
            if (id && (method === "turn/started" ||
                (method === "thread/status/changed" && params.status?.type === "active"))) active.add(id);
            if (id && (method === "turn/completed" || method === "thread/closed" ||
                (method === "thread/status/changed" && params.status?.type !== "active"))) active.delete(id);
            if (method === "account/login/completed" && waiting && params?.loginId === waiting) {
                stopWaiting();
                if (!params.success) void ui.showWarningMessage("ログインが完了しませんでした。");
            }
            if (method === "account/updated" || method === "account/login/completed") {
                usageSeq++;usage=[];fetched=0;void refresh();
            }
        }),
        {dispose(){ closed = true; revision++; stopWaiting(); active.clear(); }}
    );
    if (ui.onDidChangeWindowState) subscriptions.push(ui.onDidChangeWindowState(e => {
        if (e.focused) void refresh();
    }));
    render("確認中…");
    void refresh();
    return {refresh,menu};
};

// Use the server that owns the editor's live threads. No second process, public
// listener, thread duplication, or edits to persistent remote-control preferences.
function phoneControls(ui, call, check, pause = ms=>new Promise(done=>setTimeout(done,ms))) {
    let owned=null, running=false;
    const notice=text=>ui.showInformationMessage(text,{modal:true});
    const warn=text=>ui.showWarningMessage(text,{modal:true});
    async function status() {
        const s=await call("remoteControl/status/read",{});
        if(!s || !s.installationId || !["disabled","connecting","connected","errored"].includes(s.status)) throw Error();
        if(owned!==s.installationId || s.status==="disabled") owned=null;
        return s;
    }
    async function confirm(text,detail,label) {
        return await ui.showWarningMessage(text,{modal:true,detail},label)===label;
    }
    async function show(s) {
        const name=String(s.serverName||"このPC").replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g,"").slice(0,96);
        const label={disabled:"停止中",connecting:"接続を準備中",connected:"接続先の準備ができました",errored:"接続できませんでした"}[s.status];
        const start="この窓で開始",stop="この窓で停止",pair="接続コードを表示";
        const choices=[];
        if(s.status==="disabled")choices.push(start);
        if(owned && s.status==="connected")choices.push(pair);
        if(owned)choices.push(stop);
        const detail=s.status==="disabled"?
            "このウィンドウのCodexをスマホから操作できるようにします。接続したスマホから、このPCのファイルやツールを使えるようになります。本人の端末だけで使ってください。":
            s.status==="connected"?
            "スマホのChatGPTで「Codex」または「Remote」を開き、この接続先と同じ会話を選びます。まだ送信は確認していません。"+
            (owned?" 新しい端末の登録が必要な場合だけ、接続コードを表示します。":" すでにある接続の設定は変更しません。"):
            "通信とChatGPTへのログインを確認して、もう一度「スマホ接続」を開いてください。";
        return ui.showInformationMessage("スマホ接続（試験版）　"+name+"　"+label,{modal:true,detail},...choices);
    }
    return async function phone() {
        if(running)return;
        running=true;
        try {
            if(!await check())return await warn("ChatGPTのアカウントを確認してください。");
            let s=await status(), action=await show(s);
            if(!action)return;
            if(action==="この窓で開始" && s.status==="disabled"){
                if(!await confirm("このPCをスマホから操作できるようにしますか？",
                    "信頼する本人の端末だけを接続してください。このウィンドウを閉じるまで、または「この窓で停止」を押すまで有効です。","開始する"))return;
                if(!await check())throw Error();
                const now=await status();
                if(now.installationId!==s.installationId || now.status!=="disabled")throw Error();
                owned=s.installationId;
                const result=await call("remoteControl/enable",{ephemeral:true});
                if(result.installationId!==owned)throw Error();
                s=await status();
                for(let i=0;i<7 && s.status==="connecting";i++){
                    await pause(650);
                    if(!await check())throw Error();
                    s=await status();
                }
                if(s.status==="disabled" || !owned)throw Error();
                action=await show(s);
            }
            if(!action || !owned || owned!==s.installationId)return;
            if(action==="この窓で停止"){
                if(!await confirm("この窓のスマホ接続を止めますか？",
                    "この接続を使っている端末が切断されます。端末の登録は別に管理されます。","停止する"))return;
                if(!await check())throw Error();
                const now=await status();
                if(!owned || now.installationId!==owned)throw Error();
                await call("remoteControl/disable",{ephemeral:true});
                const after=await status();
                if(after.status!=="disabled")return await warn("停止を確認できません。スマホ接続を開き直して状態を確認してください。");
                return await notice("この窓のスマホ接続を停止しました。");
            }
            if(action!=="接続コードを表示" || s.status!=="connected")return;
            if(!await confirm("本人のスマホを登録しますか？",
                "画面共有や録画を止めてください。次の画面のコードは本人のChatGPTアプリだけに入力し、他人には渡さないでください。端末の登録はこの窓を閉じた後も残ることがあります。","本人の端末用に発行"))return;
            if(!await check())throw Error();
            const current=await status();
            if(!owned || current.installationId!==owned || current.status!=="connected" ||
                !current.environmentId || current.environmentId!==s.environmentId)throw Error();
            const pair=await call("remoteControl/pairing/start",{manualCode:true});
            if(!pair || pair.environmentId!==current.environmentId || !await check() ||
                typeof pair.manualPairingCode!=="string" || !/^[A-Za-z0-9 -]{4,64}$/.test(pair.manualPairingCode))throw Error();
            // Only the native modal receives the one-time manual code. Never send it
            // to the account webview, clipboard, output channels or extension storage.
            await ui.showInformationMessage("本人のスマホで入力する一時コード",
                {modal:true,detail:pair.manualPairingCode+"\n\nスマホのChatGPTで接続先の追加から手入力を選んでください。入力後にこの画面を閉じてください。"});
        } catch {
            await warn("スマホ接続を確認できません。ChatGPTのログインと対応バージョンを確認し、「スマホ接続」を開き直してください。自動での再送はしません。");
        } finally {running=false;}
    };
}
module.exports.phoneControls=phoneControls;

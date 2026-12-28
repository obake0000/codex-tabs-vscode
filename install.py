"""VS Code の有効な Codex 拡張にタブと履歴を追加する。--restore で元に戻す。"""
import argparse
import json
import os
import re
import subprocess
from pathlib import Path


def update_manifest(original, with_account=True, settings=True, queue_version=True, previous=False, drafts=False, mobile=False, audit=False, v190=False, v1100=False):
    package = json.loads(original)
    contributions = package["contributes"]
    commands = {item["command"]: item for item in contributions["commands"]}
    new_tab = commands["chatgpt.newCodexPanel"]
    new_tab["icon"] = commands["chatgpt.openSidebar"]["icon"]
    new_tab["title"] = "新しいチャットをタブで開く"
    button, = (item for item in contributions["menus"]["editor/title"]
               if item["command"] == "chatgpt.openSidebar")
    button["command"] = new_tab["command"]

    container = "codexChatHistory"
    view = "chatgpt.history"
    contributions["viewsContainers"]["activitybar"].append({
        "id": container, "title": "Codex チャット", "icon": new_tab["icon"]["dark"]
    })
    contributions["views"][container] = [{"id": view, "name": "チャット一覧"}]
    if settings and with_account:
        ver_label = " v1.5.0" if previous else (" v1.6.0" if drafts else (" v1.7.0" if mobile else (" v1.8.0" if audit else " v1.9.0" if v190 else " v1.10.0" if v1100 else " v1.10.1")))
        contributions["views"][container] = [
            {"id":"chatgpt.accountSettings","name":"Codex のアカウント設定" + (ver_label if queue_version else ""),
             "type":"webview","initialSize":2,"visibility":"visible"},
            {"id":view,"name":"チャット一覧","initialSize":5}
        ]
        settings_cmd = "chatgpt.history.showSettings"
        contributions["commands"].append({"command": settings_cmd, "title":"Codex 設定",
                                          "category":"Codex","icon":"$(gear)"})
        contributions["menus"].setdefault("view/title", []).append({
            "command":settings_cmd, "group":"navigation@0",
            "when":"view == chatgpt.sidebarView || view == chatgpt.sidebarSecondaryView || view == chatgpt.history"
        })
        contributions["menus"]["editor/title"].append({
            "command":settings_cmd,"group":"navigation@98",
            "when":"activeCustomEditorId == chatgpt.conversationEditor || activeEditor == chatgpt.conversationEditor"
        })
    actions = [("new", "新しいチャットをタブで開く", "plus"), ("refresh", "一覧を更新", "refresh")]
    if settings and with_account and queue_version and not previous and not drafts and not mobile:
        actions.append(("auditQueue", "未着の追加入力を確認", "checklist"))
    if with_account:
        actions.insert(0, ("account", "アカウントを確認・切り替え・ログイン・ログアウト", "account"))
    for order, (name, title, icon) in enumerate(actions):
        command = f"{view}.{name}"
        contributions["commands"].append({
            "command": command, "title": title, "category": "Codex", "icon": f"$({icon})"
        })
        if name != "account" or not settings:
            contributions["menus"].setdefault("view/title", []).append({
                "command": command, "when": f"view == {view}", "group": f"navigation@{order + 1}"
            })
        if name not in ("account", "auditQueue"):
            contributions["menus"].setdefault("commandPalette", []).append({
                "command": command, "when": "false"
            })
    return (json.dumps(package, ensure_ascii=False, indent="\t") + "\n").encode()


def update_host(original):
    source = original.decode()
    # 配布版では識別子が版ごとに変わるため、登録箇所と URI 関数を照合する。
    anchor = r'(\w+)\.push\((\w+)\.commands\.registerCommand\("chatgpt\.openSidebar",\w+\)\)'
    match, = re.finditer(anchor, source)
    subscriptions, api = match.groups()
    provider, = re.findall(r'registerCustomEditorProvider\(\w+\.customEditorViewType,([\w$]+),', source)
    (uri, _), = re.findall(r'function (\w+)\((\w+)\)\{return \w+\(`/local/\$\{\2\}`\)\}', source)
    if "this.codexMcpConnection=" not in source or "registerInternalNotificationHandler(" not in source:
        raise ValueError("Codex の履歴取得処理が変わったため適用を中止しました")
    hook = (f'require("./chat-list.js")({api},{subscriptions},'
            f'{provider}.codexMcpConnection,{uri}),')
    return (source[:match.start()] + hook + source[match.start():]).encode()


def independent_tabs(host):
    """新規だけ別の文書にする。会話画面には元のルートを渡す。"""
    source = host.decode()
    create = r'async createNewPanel\(\)\{let \w+=\w+\("/extension/panel/new"\)'
    resolve = r'async resolveCustomEditor\((\w+),\w+,\w+\)\{let \w+=\w+\((\1\.uri)\)'
    panel, = re.finditer(create, source)
    editor, = re.finditer(resolve, source)
    # VS Code は同じ URI のエディターを再利用する。履歴用 URI は変更しない。
    key = '.with({query:"codexTabs="+require("crypto").randomUUID()})'
    uri = editor.group(2)
    clean = (f'{uri}.path==="/extension/panel/new"&&{uri}.query.startsWith("codexTabs=")'
             f'?{uri}.with({{query:""}}):{uri}')
    for start, end, value in sorted([
        (panel.end(), panel.end(), key),
        (editor.start(2), editor.end(2), clean),
    ], reverse=True):
        source = source[:start] + value + source[end:]
    return source.encode()


def visible_timeout(host):
    """復元時に非表示のタブは描画されないことがある。表示中だけ起動を監視する。"""
    source = host.decode()
    start = source.index("async initializeWebview(")
    end = source.index("}onPanelReady(", start)
    body = source[start:end]
    (panel, sidebar, timer, cls), = re.findall(
        r'async initializeWebview\((\w+)\).*?,(\w+)="onDidChangeVisibility"in \1,.*?let (\w+)=new (\w+)\(',
        body, re.S)
    if not body.endswith("," + timer + ".start()"):
        raise ValueError("起動監視の開始箇所が変わりました")
    marker = cls + "=class{constructor(t){this.onTimeout=t}timeout;disposed=!1;"
    if source.count(marker) != 1 or "handleStartupPhase(t)" not in source:
        raise ValueError("起動監視の形式が変わりました")
    watch = (
        f'if({sidebar}){{{timer}.start();return}}'
        f'{timer}.watchPanel({panel})'
    )
    source = source[:end-len(timer+".start()")-1] + ";" + watch + source[end:]
    methods = (
        'watchPanel(panel){if(this.disposed)return;'
        'const sync=()=>{if(panel.visible)this.start();'
        'else if(this.timeout!=null){clearTimeout(this.timeout);this.timeout=void 0}};'
        'this.visibilityListener=panel.onDidChangeViewState(sync);sync()}'
    )
    source = source.replace(marker, marker + methods)
    pos = source.index("dispose(){this.disposed=!0,", source.index(marker))
    if pos - source.index(marker) > 1200:
        raise ValueError("起動監視の解除箇所が変わりました")
    pos += len("dispose(){")
    return (source[:pos] + "this.visibilityListener?.dispose();this.visibilityListener=void 0;" + source[pos:]).encode()


def title_tracking(host, prompts=True):
    source = host.decode()
    # Replace the one-time preview lookup with a disposable, per-editor binding.
    start = source.index("await this.initializeWebview(r),i!=null&&(async()=>{")
    end = source.index("}registerOnDidDisposeForWebviewPanel(", start)
    # 会話名を取る関数と受信の判定は版ごとに名前が変わる。形が同じ時だけ拾う。
    found = re.findall(r"await (\w+)\(this\.codexMcpConnection,i\)", source[start:end])
    if len(found) != 1:
        raise RuntimeError("タブ名の取得方法が変わりました")
    preview = found[0]
    register = 'require("./chat-list.js").bindTitle'
    source = source[:start] + (
        'i!=null&&'+register+'(r,i,this.codexMcpConnection,'+preview+',()=>this.isPanelAlive(r)),'
        'await this.initializeWebview(r)') + source[end:]
    anchors = re.findall(r"async handleMessage\(t,r\)\{if\(!\w+\(r\)\)switch\(r\.type\)\{", source)
    if len(anchors) != 1:
        raise RuntimeError("メッセージ受信部分が変わりました")
    anchor = anchors[0]
    handler = ('if(r?.type==="codex-tabs-active-id"||'
               '(r?.type==="mcp-request"&&r.request?.method==="turn/start"&&r.hostId==="local")){'
               'const panel=this.findPanelByWebview(t);'
               'if(panel&&this.editorPanels.get(panel)?.isChat)'+register+
               '(panel,r.type==="codex-tabs-active-id"?r.id:r.request.params?.threadId,'
               'this.codexMcpConnection,'+preview+',()=>this.isPanelAlive(panel));'
               'if(r.type==="codex-tabs-active-id")return;}')
    if prompts:
        handler += ('if(r?.type==="codex-tabs-prompts"){const panel=this.findPanelByWebview(t);'
                    'if(panel&&this.editorPanels.get(panel)?.isChat)'
                    'return require("./chat-list.js").prompts(panel,t,this.codexMcpConnection,r);return;}')
    return source.replace(anchor,anchor.split("{")[0]+"{"+handler+anchor.split("{",1)[1]).encode()


def queue_host(host, v180=True):
    """Recheck native admission, log queue audit events, never submit from a timer or take another writer's lock."""
    source = host.decode()
    current = 'let E=n.tryAcquireStartTurn(r);if(l=typeof E=="boolean"' in source
    newest = 'y=this.#v(r),g=(E=!0)=>{let C=o==null?this.#g(r)' in source
    if newest and not v180:
        raise RuntimeError("26.1215 には v1.8.0 より前の形はありません")
    def change(old, new, adapt_i=True):
        nonlocal source
        if current and adapt_i:
            old, new = (re.sub(r"\bI\b", "E", text) for text in (old, new))
        if source.count(old) != 1:
            raise RuntimeError(f"キューの構成が変わりました。変更を中止します: {old[:60]}")
        source = source.replace(old, new)

    if not v180:
        methods = """
    tabsWakeups=new Map;
    tabsCancelWake(thread){
      const entry=this.tabsWakeups.get(thread);
      if(entry)clearTimeout(entry.timer);
      this.tabsWakeups.delete(thread);
    }
    tabsRecheck(thread,row=this.#v(thread)){
      if(this.disposed||!row?.id||row.pausedReason!=null||
         row.preparation!=null||row.submission!=null&&row.submission.status!=="queued")return false;
      let entry=this.tabsWakeups.get(thread);
      if(entry?.id!==row.id){
        this.tabsCancelWake(thread);
        entry={id:row.id,count:0,timer:null};
        this.tabsWakeups.set(thread,entry);
      }
      if(entry.timer!=null)return true;
      const delays=[350,1200,3500,9000,20000];
      if(entry.count>=delays.length)return false;
      entry.timer=setTimeout(()=>{
        if(this.tabsWakeups.get(thread)!==entry)return;
        entry.timer=null;
        const next=this.#v(thread);
        if(this.disposed||!next||next.id!==entry.id||next.pausedReason!=null||
           next.preparation!=null||next.submission!=null&&next.submission.status!=="queued"){
          this.tabsCancelWake(thread);return;
        }
        this.#l(thread);
        if(entry.count<delays.length)this.tabsRecheck(thread,next);
      },delays[entry.count++]);
      entry.timer.unref?.();
      return true;
    }
    """
        change('automaticTurnDeferrals=new Map;preparedSends=',methods+'automaticTurnDeferrals=new Map;preparedSends=')
        change('this.receiptChecks.clear(),this.checkSendingReceipt.clear()',
               'this.receiptChecks.clear();'
               'for(const thread of this.tabsWakeups.keys())this.tabsCancelWake(thread);this.checkSendingReceipt.clear()')
        change('this.checkSendingReceipt.get(n)?.(),this.#l(n))',
               'this.checkSendingReceipt.get(n)?.(),this.#l(n),o==="completed"&&this.tabsRecheck(n))')
        change('let o=this.#v(r);if(o?.submission?.status==="outcome-unknown"',
               'let o=this.#v(r);if(this.tabsWakeups.has(r)&&this.tabsWakeups.get(r).id!==o?.id)this.tabsCancelWake(r);'
               'if(o?.submission?.status==="outcome-unknown"')
        change('if(!c&&d&&i!=null)try{m.onError?.(r,i,I)}',
               'if(o==null&&!c&&!d&&i!=null&&i.submission==null&&'
               '/already has (?:an active|a live local) writer/i.test(String(I?.message))&&'
               'this.tabsRecheck(r,i))return;'
               'if(!c&&d&&i!=null)try{m.onError?.(r,i,I)}')
        change('if(l=typeof I=="boolean"?I:await I,!l||!g()',
               'if(l=typeof I=="boolean"?I:await I,!l&&o==null&&this.tabsRecheck(r,i),!l||!g()')
        change('if(u=await n.acquireSendLock(r,i.id),u==null||!g())return;',
               'if(u=await n.acquireSendLock(r,i.id),u==null||!g()){if(u==null&&o==null)this.tabsRecheck(r,i);return;}')
        change('let i=r.filter(u=>u.id!==n.id),s=i.findIndex(u=>u.id===o.nextMessageId)',
               'const prior=r.find(u=>u.id===o.messageId);'
               'if(prior&&(prior.pausedReason!=null||prior.preparation!=null||prior.submission!=null&&prior.submission.status!=="queued"))'
               'throw new Error("編集元の状態が変わりました。順番待ちを確認してください。");'
               'let i=r.filter(u=>u.id!==n.id&&u.id!==o.messageId),s=i.findIndex(u=>u.id===o.nextMessageId)')
        return source.encode()

    methods = """
    tabsWakeups=new Map;
    tabsAudit(event,thread,row,reason="",extra={}){
      try{
        const payload={event,threadId:thread,row,reason,...extra};
        this.options?.tabsAudit?.(payload);
        if(typeof require==="function"){require("./chat-list.js").audit?.(payload);}
      }catch{}
    }
    tabsCancelWake(thread){
      const entry=this.tabsWakeups.get(thread);
      if(entry)clearTimeout(entry.timer);
      this.tabsWakeups.delete(thread);
    }
    tabsRecheck(thread,row=this.#v(thread),reason="recheck"){
      const st=row?.submission?.status;
      if(this.disposed||!row?.id||row.pausedReason!=null||
         row.preparation!=null||(st!=null&&st!=="queued"&&st!=="pending"))return false;
      let entry=this.tabsWakeups.get(thread);
      if(entry?.id!==row.id){
        this.tabsCancelWake(thread);
        entry={id:row.id,count:0,timer:null};
        this.tabsWakeups.set(thread,entry);
      }
      if(entry.timer!=null)return true;
      const delays=[350,1200,3500,9000,20000];
      if(entry.count>=delays.length){
        if(!entry.exhausted){entry.exhausted=true;this.tabsAudit("recheck-exhausted",thread,row,reason,{attempts:entry.count});}
        return false;
      }
      const nextAttempt=entry.count+1;
      this.tabsAudit("recheck",thread,row,reason,{attempt:nextAttempt});
      entry.timer=setTimeout(()=>{
        if(this.tabsWakeups.get(thread)!==entry)return;
        entry.timer=null;
        const next=this.#v(thread);
        const nst=next?.submission?.status;
        if(this.disposed||!next||next.id!==entry.id||next.pausedReason!=null||
           next.preparation!=null||(nst!=null&&nst!=="queued"&&nst!=="pending")){
          this.tabsCancelWake(thread);return;
        }
        this.#l(thread);
        if(entry.count<delays.length)this.tabsRecheck(thread,next,reason);
        else if(!entry.exhausted){entry.exhausted=true;this.tabsAudit("recheck-exhausted",thread,next,reason,{attempts:entry.count});}
      },delays[entry.count++]);
      entry.timer.unref?.();
      return true;
    }
    """
    if newest:
        return queue_host_1215(source, methods)
    change('automaticTurnDeferrals=new Map;preparedSends=',methods+'automaticTurnDeferrals=new Map;preparedSends=')
    change('this.receiptChecks.clear(),this.checkSendingReceipt.clear()',
           'this.receiptChecks.clear();'
           'for(const thread of this.tabsWakeups.keys())this.tabsCancelWake(thread);this.checkSendingReceipt.clear()')
    change('this.checkSendingReceipt.get(n)?.(),this.#l(n))',
           'this.checkSendingReceipt.get(n)?.(),this.#l(n),o==="completed"&&this.tabsRecheck(n,void 0,"turn-completed"))')
    change('let o=this.#v(r);if(o?.submission?.status==="outcome-unknown"',
           'let o=this.#v(r);if(this.tabsWakeups.has(r)&&this.tabsWakeups.get(r).id!==o?.id)this.tabsCancelWake(r);'
           'if(o?.submission?.status==="outcome-unknown"')
    change('async#r(r,n,o,i,s,a,l=n){',
           'async#r(r,n,o,i,s,a,l=n){this.tabsAudit("enqueue",r,n,"queue-add");', adapt_i=False)
    eq_mod = 'bo' if current else 'go'
    guard_old = f'if(!g()||i==null||f!=null&&!(0,{eq_mod}.default)(i,f)||o?.expected&&!(0,{eq_mod}.default)(i,o.expected))return;'
    guard_new = (
        'if(o==null&&i!=null&&!g()){'
        'const why=!this.options.canSend(r,i)?"canSend-false":this.automaticTurnDeferrals.has(r)?"deferred":'
        '!n.isClientReady(r,i)?"not-ready":"guard-false";'
        'this.tabsAudit("defer",r,i,why);this.tabsRecheck(r,i,why);}'
        + guard_old
    )
    change(guard_old, guard_new, adapt_i=False)
    change('if(!c&&d&&i!=null)try{m.onError?.(r,i,I)}',
           'if(o==null&&!c&&!d&&i!=null&&i.submission==null&&'
           '/already has (?:an active|a live local) writer/i.test(String(I?.message))&&'
           '(this.tabsAudit("defer",r,i,"active-writer"),this.tabsRecheck(r,i,"active-writer")))return;'
           'if(!c&&d&&i!=null)try{m.onError?.(r,i,I)}')
    change('if(l=typeof I=="boolean"?I:await I,!l||!g()',
           'if(l=typeof I=="boolean"?I:await I,!l&&o==null&&(this.tabsAudit("defer",r,i,"start-race"),this.tabsRecheck(r,i,"start-race")),!l||!g()')
    change('if(u=await n.acquireSendLock(r,i.id),u==null||!g())return;',
           'if(u=await n.acquireSendLock(r,i.id),u==null||!g()){if(u==null&&o==null){this.tabsAudit("defer",r,i,"lock-busy");this.tabsRecheck(r,i,"lock-busy");}return;}')
    if current:
        change('if(c=W.status==="sent"||W.serverAccepted===!0||this.serverQueue?.findByClientMessageId(r,G.id)!=null,d&&m.onResult?.(r,G,W),c){',
               'if(c=W.status==="sent"||W.serverAccepted===!0||this.serverQueue?.findByClientMessageId(r,G.id)!=null,d&&m.onResult?.(r,G,W),c){this.tabsAudit("sent",r,G,"dispatched");', adapt_i=False)
        change('return B.status==="sent"&&(c=!0,this.disposed||this.mutate(r,G=>G.filter($=>!(0,bo.default)($,i)),y)),m.onResult?.(r,i,B)',
               'return B.status==="sent"&&(c=!0,this.tabsAudit("sent",r,i,"dispatched"),this.disposed||this.mutate(r,G=>G.filter($=>!(0,bo.default)($,i)),y)),m.onResult?.(r,i,B)', adapt_i=False)
        change('if(E instanceof cl||o==null&&E instanceof gi){if(a!=null)return a;i?.submission?.status==="sending"&&this.options.hasLocalHistorySubscription(r)&&await v(i,f??{...i,submission:{...i.submission,status:"pending"}}),d&&i!=null&&m.onResult?.(r,i,{status:"deferred"});return}',
               'if(E instanceof cl||o==null&&E instanceof gi){if(a!=null)return a;if(i?.submission?.status==="sending"&&this.options.hasLocalHistorySubscription(r)){await v(i,f??{...i,submission:{...i.submission,status:"pending"}});if(o==null){this.tabsAudit("defer",r,i,"aborted-retry");this.tabsRecheck(r,this.#v(r),"aborted-retry");}}d&&i!=null&&m.onResult?.(r,i,{status:"deferred"});return}', adapt_i=False)
        change('if(i?.submission!=null&&!this.disposed){let _=f?.submission?.status==="outcome-unknown"||i.submission.status==="sending"&&!(E instanceof Fr)&&!(E instanceof Ir&&E.delivery.stage==="not-sent");',
               'if(i?.submission!=null&&!this.disposed){let _=f?.submission?.status==="outcome-unknown"||i.submission.status==="sending"&&!(E instanceof Fr)&&!(E instanceof Ir&&E.delivery.stage==="not-sent");this.tabsAudit(_?"outcome-unknown":"error",r,i,String(E?.message||"submission-error"));', adapt_i=False)
    else:
        change('if(c=U.status==="sent"||U.serverAccepted===!0||this.serverQueue?.findByClientMessageId(r,$.id)!=null,d&&m.onResult?.(r,$,U),c){',
               'if(c=U.status==="sent"||U.serverAccepted===!0||this.serverQueue?.findByClientMessageId(r,$.id)!=null,d&&m.onResult?.(r,$,U),c){this.tabsAudit("sent",r,$,"dispatched");', adapt_i=False)
        change('return q.status==="sent"&&(c=!0,this.disposed||this.mutate(r,$=>$.filter(j=>!(0,go.default)(j,i)),y)),m.onResult?.(r,i,q)',
               'return q.status==="sent"&&(c=!0,this.tabsAudit("sent",r,i,"dispatched"),this.disposed||this.mutate(r,$=>$.filter(j=>!(0,go.default)(j,i)),y)),m.onResult?.(r,i,q)', adapt_i=False)
        change('if(I instanceof Ya||o==null&&I instanceof ci){if(a!=null)return a;i?.submission?.status==="sending"&&this.options.hasLocalHistorySubscription(r)&&await v(i,f??{...i,submission:{...i.submission,status:"pending"}}),d&&i!=null&&m.onResult?.(r,i,{status:"deferred"});return}',
               'if(I instanceof Ya||o==null&&I instanceof ci){if(a!=null)return a;if(i?.submission?.status==="sending"&&this.options.hasLocalHistorySubscription(r)){await v(i,f??{...i,submission:{...i.submission,status:"pending"}});if(o==null){this.tabsAudit("defer",r,i,"aborted-retry");this.tabsRecheck(r,this.#v(r),"aborted-retry");}}d&&i!=null&&m.onResult?.(r,i,{status:"deferred"});return}', adapt_i=False)
        change('if(i?.submission!=null&&!this.disposed){let P=f?.submission?.status==="outcome-unknown"||i.submission.status==="sending"&&!(I instanceof wr)&&!(I instanceof mr&&I.delivery.stage==="not-sent");',
               'if(i?.submission!=null&&!this.disposed){let P=f?.submission?.status==="outcome-unknown"||i.submission.status==="sending"&&!(I instanceof wr)&&!(I instanceof mr&&I.delivery.stage==="not-sent");this.tabsAudit(P?"outcome-unknown":"error",r,i,String(I?.message||"submission-error"));', adapt_i=False)
    change('if(this.options.logger.warning("Failed to execute queued message",{safe:{},sensitive:{conversationId:r,error:I}})',
           'this.tabsAudit("error",r,i,String(I?.message||"error"));if(this.options.logger.warning("Failed to execute queued message",{safe:{},sensitive:{conversationId:r,error:I}})')
    change('for(let c of u)this.#T(r,c.id);',
           'for(let c of u){this.tabsAudit("cleared",r,c,"queue-cleared");this.#T(r,c.id);}', adapt_i=False)
    change('return!u||m==null?null:(this.#T(r,n),',
           'return!u||m==null?null:(this.tabsAudit("removed",r,m,"user-removed"),this.#T(r,n),', adapt_i=False)
    # A concurrent refresh can put the original row back after beginEdit removed it.
    # Only replace the row referenced by this edit. Identical independent prompts survive.
    change('let i=r.filter(u=>u.id!==n.id),s=i.findIndex(u=>u.id===o.nextMessageId)',
           'const prior=r.find(u=>u.id===o.messageId);'
           'if(prior&&(prior.pausedReason!=null||prior.preparation!=null||prior.submission!=null&&prior.submission.status!=="queued"))'
           'throw new Error("編集元の状態が変わりました。順番待ちを確認してください。");'
           'let i=r.filter(u=>u.id!==n.id&&u.id!==o.messageId),s=i.findIndex(u=>u.id===o.nextMessageId)')
    return source.encode()


def queue_host_1215(source, methods):
    """26.1215.40051 用。クラスの中の名前が入れ替わった（先頭の行は #g、送信の本体は #w、操作は p）。"""
    def change(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise RuntimeError(f"キューの構成が変わりました。変更を中止します: {old[:60]}")
        source = source.replace(old, new)

    if methods.count("this.#v(thread)") != 2:
        raise RuntimeError("追加する処理の形が変わりました")
    methods = methods.replace("this.#v(thread)", "this.#g(thread)")
    change('automaticTurnDeferrals=new Map;preparedSends=',methods+'automaticTurnDeferrals=new Map;preparedSends=')
    change('this.receiptChecks.clear(),this.checkSendingReceipt.clear()',
           'this.receiptChecks.clear();'
           'for(const thread of this.tabsWakeups.keys())this.tabsCancelWake(thread);this.checkSendingReceipt.clear()')
    change('this.checkSendingReceipt.get(o)?.(),this.#l(o))',
           'this.checkSendingReceipt.get(o)?.(),this.#l(o),i==="completed"&&this.tabsRecheck(o,void 0,"turn-completed"))')
    change('let i=this.#g(r);if(i?.submission?.status==="outcome-unknown"',
           'let i=this.#g(r);if(this.tabsWakeups.has(r)&&this.tabsWakeups.get(r).id!==i?.id)this.tabsCancelWake(r);'
           'if(i?.submission?.status==="outcome-unknown"')
    change('async#r(r,n,o,i,s,a,l=n){',
           'async#r(r,n,o,i,s,a,l=n){this.tabsAudit("enqueue",r,n,"queue-add");')
    guard = 'if(!g()||i==null||f!=null&&!(0,Lo.default)(i,f)||o?.expected&&!(0,Lo.default)(i,o.expected))return;'
    change(guard,
           'if(o==null&&i!=null&&!g()){'
           'const why=!this.options.canSend(r,i)?"canSend-false":this.automaticTurnDeferrals.has(r)?"deferred":'
           '!n.isClientReady(r,i)?"not-ready":"guard-false";'
           'this.tabsAudit("defer",r,i,why);this.tabsRecheck(r,i,why);}' + guard)
    change('if(!c&&d&&i!=null)try{p.onError?.(r,i,E)}',
           'if(o==null&&!c&&!d&&i!=null&&i.submission==null&&'
           '/already has (?:an active|a live local) writer/i.test(String(E?.message))&&'
           '(this.tabsAudit("defer",r,i,"active-writer"),this.tabsRecheck(r,i,"active-writer")))return;'
           'if(!c&&d&&i!=null)try{p.onError?.(r,i,E)}')
    change('if(l=typeof E=="boolean"?E:await E,!l||!g()',
           'if(l=typeof E=="boolean"?E:await E,!l&&o==null&&(this.tabsAudit("defer",r,i,"start-race"),this.tabsRecheck(r,i,"start-race")),!l||!g()')
    change('if(u=await n.acquireSendLock(r,i.id),u==null||!g())return;',
           'if(u=await n.acquireSendLock(r,i.id),u==null||!g()){if(u==null&&o==null){this.tabsAudit("defer",r,i,"lock-busy");this.tabsRecheck(r,i,"lock-busy");}return;}')
    change('if(c=J.status==="sent"||J.serverAccepted===!0||this.serverQueue?.findByClientMessageId(r,H.id)!=null,d&&p.onResult?.(r,H,J),c){',
           'if(c=J.status==="sent"||J.serverAccepted===!0||this.serverQueue?.findByClientMessageId(r,H.id)!=null,d&&p.onResult?.(r,H,J),c){this.tabsAudit("sent",r,H,"dispatched");')
    change('return j.status==="sent"&&(c=!0,this.disposed||this.mutate(r,H=>H.filter(Z=>!(0,Lo.default)(Z,i)),y)),p.onResult?.(r,i,j)',
           'return j.status==="sent"&&(c=!0,this.tabsAudit("sent",r,i,"dispatched"),this.disposed||this.mutate(r,H=>H.filter(Z=>!(0,Lo.default)(Z,i)),y)),p.onResult?.(r,i,j)')
    change('if(E instanceof dl||o==null&&E instanceof Ci){if(a!=null)return a;i?.submission?.status==="sending"&&this.options.hasLocalHistorySubscription(r)&&await S(i,f??{...i,submission:{...i.submission,status:"pending"}}),d&&i!=null&&p.onResult?.(r,i,{status:"deferred"});return}',
           'if(E instanceof dl||o==null&&E instanceof Ci){if(a!=null)return a;if(i?.submission?.status==="sending"&&this.options.hasLocalHistorySubscription(r)){await S(i,f??{...i,submission:{...i.submission,status:"pending"}});if(o==null){this.tabsAudit("defer",r,i,"aborted-retry");this.tabsRecheck(r,this.#g(r),"aborted-retry");}}d&&i!=null&&p.onResult?.(r,i,{status:"deferred"});return}')
    change('if(i?.submission!=null&&!this.disposed){let C=f?.submission?.status==="outcome-unknown"||i.submission.status==="sending"&&!(E instanceof Yr)&&!(E instanceof Mr&&E.delivery.stage==="not-sent");',
           'if(i?.submission!=null&&!this.disposed){let C=f?.submission?.status==="outcome-unknown"||i.submission.status==="sending"&&!(E instanceof Yr)&&!(E instanceof Mr&&E.delivery.stage==="not-sent");this.tabsAudit(C?"outcome-unknown":"error",r,i,String(E?.message||"submission-error"));')
    # この版は「止めた理由を書く」と「警告を出す」が1つの if にまとまっている。その手前で記録する。
    failed = 'if(!c&&!this.disposed&&i!=null&&(o!=null||this.options.hasLocalHistorySubscription(r))&&v(i,n.errorReason(E)),this.options.logger.warning("Failed to execute queued message"'
    change(failed, 'this.tabsAudit("error",r,i,String(E?.message||"error"));' + failed)
    change('for(let c of u)this.#T(r,c.id);',
           'for(let c of u){this.tabsAudit("cleared",r,c,"queue-cleared");this.#T(r,c.id);}')
    change('return!u||p==null?null:(this.#T(r,n),',
           'return!u||p==null?null:(this.tabsAudit("removed",r,p,"user-removed"),this.#T(r,n),')
    change('let i=r.filter(u=>u.id!==n.id),s=i.findIndex(u=>u.id===o.nextMessageId)',
           'const prior=r.find(u=>u.id===o.messageId);'
           'if(prior&&(prior.pausedReason!=null||prior.preparation!=null||prior.submission!=null&&prior.submission.status!=="queued"))'
           'throw new Error("編集元の状態が変わりました。順番待ちを確認してください。");'
           'let i=r.filter(u=>u.id!==n.id&&u.id!==o.messageId),s=i.findIndex(u=>u.id===o.nextMessageId)')
    return source.encode()


def panel_drafts(host):
    """Only pass our new-editor UUID to the webview. Never forward arbitrary query text."""
    source = host.decode()
    anchor = "pendingMessages:[],initialRoute:o.path}"
    meta = 'return n?`<meta name="initial-route"'
    if source.count(anchor) != 1 or source.count(meta) != 1:
        raise RuntimeError("新規タブの識別方法が変わりました")
    source = source.replace(anchor,
        'pendingMessages:[],initialRoute:o.path,tabsDraftId:t.uri.path==="/extension/panel/new"?'
        '/^codexTabs=([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})$/i.exec(t.uri.query)?.[1]:void 0}')
    return source.replace(meta,
        'const id=this.editorPanels.get(t)?.tabsDraftId;'
        'return n?`${id?`<meta name="codex-tabs-draft" content="${id}">`:""}<meta name="initial-route"').encode()


def replace_file(path, data):
    temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        temp.write_bytes(data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restore", action="store_true")
    args = parser.parse_args()
    base = Path.home() / ".vscode" / "extensions"
    records = json.loads((base / "extensions.json").read_bytes())
    record, = (entry for entry in records if entry["identifier"]["id"] == "openai.chatgpt")
    root = base / record["relativeLocation"]
    if root.name not in ("openai.chatgpt-26.1209.32027-win32-x64", "openai.chatgpt-26.1212.42035-win32-x64",
                         "openai.chatgpt-26.1215.40051-win32-x64") or root.parent != base:
        raise RuntimeError("対象は Codex 26.1215.40051 / 26.1212.42035 / 26.1209.32027 Windows x64 です。変更はありません")
    newest = "26.1215." in root.name
    backup = Path(os.environ["LOCALAPPDATA"]) / "CodexTabs" / root.name
    host = root / "out" / "extension.js"
    manifest = root / "package.json"
    module = host.with_name("chat-list.js")
    panel = host.with_name("account-panel.js")
    if not backup.exists():
        if args.restore or module.exists() or panel.exists():
            raise RuntimeError("元ファイルの控えを確認してください")
        backup.mkdir(parents=True)
        for path in (host, manifest):
            (backup / path.name).write_bytes(path.read_bytes())

    originals = {path: (backup / path.name).read_bytes() for path in (host, manifest)}
    previous_host = update_host(originals[host])
    tabs_host = independent_tabs(previous_host)
    monitored = visible_timeout(tabs_host)
    spinner = b'async createNewPanel(){'
    api = b"Ct" if newest else b"gt" if "26.1212." in root.name else b"mt"
    if monitored.count(spinner) != 1 or api+b'.commands.executeCommand("vscode.openWith",t,e.customEditorViewType' not in monitored:
        raise RuntimeError("未検証のタブ構成です")
    fast = monitored.replace(spinner,spinner+api+'.window.setStatusBarMessage("$(loading~spin) Codex を開いています…",1200);'.encode())
    patched = {
        panel: Path(__file__).with_name(panel.name).read_bytes(),
        module: Path(__file__).with_name(module.name).read_bytes(),
        host: panel_drafts(queue_host(title_tracking(fast))),
        manifest: update_manifest(originals[manifest]),
    }
    for path in (host, manifest):
        known = (originals[path], patched[path])
        if path == host:
            known += (queue_host(title_tracking(fast)), previous_host, tabs_host, monitored, fast, title_tracking(fast), title_tracking(fast, prompts=False))
            if not newest:
                old_q = queue_host(title_tracking(fast), v180=False)
                known += (panel_drafts(old_q), old_q)
        else:
            known += (update_manifest(originals[manifest], v1100=True), update_manifest(originals[manifest], v190=True), update_manifest(originals[manifest], audit=True), update_manifest(originals[manifest], mobile=True), update_manifest(originals[manifest], drafts=True), update_manifest(originals[manifest], previous=True), update_manifest(originals[manifest], queue_version=False), update_manifest(originals[manifest], with_account=False),
                      update_manifest(originals[manifest], settings=False))
        if path.read_bytes() not in known:
            raise RuntimeError(f"別の変更を検出しました {path}")
    import hashlib
    if panel.exists() and hashlib.sha256(panel.read_bytes().replace(b"\r\n",b"\n")).hexdigest() not in (
        "64887a2e439648436eb8fda040a0b331cd1ac73795fbb6847e4a0c936bc2550d",
        "28b082e122af8b2c0eb89b55577fa54d0b79e7c7aa7eda0bbd313c55c15ec310",
    ) and panel.read_bytes().replace(b"\r\n",b"\n") != patched[panel].replace(b"\r\n",b"\n"):
        raise RuntimeError("別の設定画面があるため中止しました")
    for path in (host, module, panel):
        subprocess.run(["node", "--check"], input=patched[path], check=True)

    import compact
    if module.exists() and module.read_bytes() != patched[module]:
        digest = hashlib.sha256(module.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
        if digest not in ("40ff570f1311897ddd4e8cab87a1bd4899f44f972f0d880f8d5eb42809c09576", "7dc4bcec6d4ff7e292f50b9b1079f71890dbdd2bbc9d7d38600b4a5172a97e59", "02bce873af36ca59892dd104effd68d3625c17b7d8bc8c71ca5c620143d0b493", "2e604b6a76c25eb38e1b7ea49003999877e479c8d7e5a3be1cb37d6c75111214",
                          "853162437df38f5c7fd971072f19d5c5c1c1d7c0a2455eb9da27752c7b9ef5c6",
                          "74ef25a57fe27a3818a2bd75504531c387db463c492f63763e590da814e49613",
                          "af11c5963cadd0e5d29835af5cb22c3164735c842eb8265079dbfa57b31c7cc1",
                          "2a90ea59210ff5db8638a17f8d024632b3b8a43c3ddc7a0b891ccb80ac01fbbd"):
            raise RuntimeError("別の履歴修正があるため処理を止めました")
    ui = compact.prepare(root, backup.parent / "compact-ui" / root.name, args.restore)
    patched.update(ui)
    if args.restore:
        originals.update(ui)
    before = {path: path.read_bytes() if path.exists() else None for path in patched}
    written = []
    try:
        for path, data in (originals if args.restore else patched).items():
            if (path.read_bytes() if path.exists() else None) != before[path]:
                raise RuntimeError("適用中にファイルが変更されました")
            if before[path] != data:
                replace_file(path, data)
                written.append(path)
        if args.restore:
            for path in (module, panel):
                if before[path] is not None:
                    if path.read_bytes()!=before[path]:
                        raise RuntimeError("復元中にファイルが変更されました")
                    path.unlink()
                    written.append(path)
    except Exception:
        for path in reversed(written):
            if before[path] is None:
                path.unlink(missing_ok=True)
            else:
                replace_file(path, before[path])
        raise
    print("復元済み" if args.restore else "適用済み", root)
    print("控え", backup)


if __name__ == "__main__":
    main()

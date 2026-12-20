"""26.1215.40051 / 26.1212.42035 / 26.1209.32027 用の表示差分。承認、送信、読み出しの処理は公式版を使う。"""
from hashlib import sha256
from pathlib import Path
import argparse
import os
import json
import subprocess
from install import replace_file

FILES = {
    "assets/async/545142.39c740fd11.js": "E269AB7714821767DCD851F58133978A4C19D094B29DCCFDDFDE71627A0BD2EE",
    "assets/async/405566.0c7afa2c71.js": "3C34BEB0C9BA1D1824017FB3FF486613403F3C62B0D1D9FC8E021F805E3AE9EB",
    "assets/async/639387.b117cce47e.js": "8E1A639FBC6F9D70E1C351BA46183C0AB28832DA7830EE7D68AF990F5DBA9B30",
    "index.html": "BC525C37762FE41F7B995F5F762359B1E5F648ABF2D0869B9FA73592B32142BB",
    "assets/async/307804.d142693aa4.js": "41592A381BE7BF4EAC8FA000B4FEC31F6EA50363AE11787414449CDEC2A8F247",
    "assets/async/420138.cd81963769.js": "318DC9F6593593D130C382FBCE48555F0F10B78AFB947A689CDD6F91F7428E3C",
    "assets/async/199201.1ab03b878d.js": "C85BC8774E19FBA7A34CADBE12CF1ACFB57981B8DB6C97E1CE11BC195C7BC760",
}


LATEST = {
    "assets/async/341294.845c2e1f22.js": "ECD9D6522138B28D5BA66B8F0957C614EF593A9C24FE6DAACC3CEC1274C8F7DB",
    "assets/async/933384.bc164342c1.js": "11839FE63C44C90FEC300471DD7DF2FAC022DBCD9C62AB37E5F873DB8E7DA947",
    "assets/async/953752.29c777b977.js": "4F8D2E379200EDCEAC8EA8E2623758184B1DFA2A1397EB6CF26A756F86580313",
    "assets/async/307804.b6c686c54e.js": "0106E646CFF200BB5C056877542436CA292CF55656ACA72DE831C9E5AB703676",
    "assets/async/420138.f54f78493a.js": "ACCDEF7316690E27584B9FA5828A1CD67ABDB9BD78CFF0D49C121179678DA2E9",
    "assets/async/825400.cff447cf50.js": "8B9FF70C4C21CD27D231B39CCDC5200A1C75265971697148C014754989B40039",
    "index.html": "4CD9ED125D03055CA76A28E96DF8C3095521D76A0AE62121B509A126EEEDC8CB"
}


# 26.1215.40051。部品の番号が全部変わり、実行権限の部品は1つにまとまった。
NEWEST = {
    "assets/async/381003.37239bdf01.js": "CEFE37BCA1B94564FB640F4526D3E7C1D6350A083EB74C3979BC3B6859DF68F6",
    "assets/async/752753.e8e1981423.js": "A40FCEA4F0E63FEACAC0BA65E64314671FFFCB35F70D5F8206B02945F54F1394",
    "assets/async/576436.73d7d11825.js": "9E2BAF7F26D532D3E8FC1BB070B82E9A8D51749B1B9D6FCF13C0DAAC710BCC84",
    "assets/async/613960.91c66e2f8f.js": "B47A6EB43DD5B1438DB73A80086CE6951634E73C9536758C687863BD3BC351D2",
    "index.html": "5E789044D593181F64A3D8D0A71E5EA1DAB748692E3148215CEEB9ABBB60A1EA"
}


def files_for(name):
    return NEWEST if "26.1215." in name else LATEST if "26.1212." in name else FILES


def once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"表示部品の構成が変わりました {old[:60]}")
    return source.replace(old, new)


def permissions(source, second, current=False, newest=False):
    # Bind the badge to the same resolved selection as the native warning icon.
    # Never infer permissions from config.toml or localized DOM text.
    mode = "J" if second else "Q"
    override = "F" if second else "O"
    native = '"data-composer-navigation-target":"permissions"'
    state = f'null=={override}&&!T&&{mode}?.kind==="agent-mode"?{mode}.agentMode:void 0'
    trigger = '"aria-label":ef,' + native
    if current:
        mode, override, loading, label = ("G","q","V","ed") if second else ("H","W","R","ec")
        trigger = f'"aria-label":{label},' + native
        state = f'null=={override}&&!{loading}&&{mode}?.kind==="agent-mode"?{mode}.agentMode:void 0'
    if newest:
        # labelOverride はこの版で無くなった。読み込み中（S）でない時の選択（B）だけを見る。
        trigger = '"aria-label":Q,' + native
        state = '!S&&B?.kind==="agent-mode"?B.agentMode:void 0'
    source = once(source, trigger, trigger + ',"data-mae-mode":' + state)
    if second:
        selected = "!e$&&null==eG?eV" if newest else "!e$&&null==eY?eZ" if current else "!e0&&null==eQ?eZ"
        source = once(source, native + ',color:', native + ',"data-mae-mode":'+selected+':void 0,color:')
    labels = {
        "title": ("How should Codex actions be approved?", "実行前の確認"),
        "trigger.tooltip": ("Change permissions", "実行権限を変更"),
        "default.shortLabel": ("Ask for approval", "通常"),
        "default.approvalOptionLabel": ("Ask for approval", "通常（確認あり）"),
        "default.description": ("Always ask to edit external files and use the internet", "作業フォルダー外の編集やネット利用の前に確認"),
        "guardianApproval.optionLabel": ("Approve for me", "自動審査"),
        "guardianApproval.triggerLabel": ("Approve for me", "自動審査"),
        "guardianApproval.description": ("Only ask for actions detected as potentially unsafe", "危険な可能性があると判定された操作だけ確認"),
        "fullAccess.shortLabel": ("Full access", "デンジャラス"),
        "fullAccess.description": ("Unrestricted access to the internet and any file on your computer", "確認なしで全ファイルの編集、コマンド実行、ネット利用を許可"),
    }
    for key, (old, new) in labels.items():
        prefix = f'id:"composer.permissionsDropdown.{key}",defaultMessage:'
        source = source.replace(prefix + json.dumps(old), prefix + json.dumps(new, ensure_ascii=False))
    # Preserve the native warning, confirmation, disabled state, and menu callbacks.
    option = ('(0,i.jsx)(f.A,{id:"composer.permissionsDropdown.fullAccess.optionLabel",'
              'defaultMessage:"Full access",description:"Dropdown option for the full access permissions mode"})')
    if newest:
        option = option.replace("f.A", "c.s")
    elif current:
        option = option.replace("f.A", "m.A" if second else "u.A")
    return once(source, option, '"デンジャラス（フルアクセス）"')


def activity(source):
    # Only commands that the native renderer allows the user to see are labelled.
    # Expand current foreground commands. Never fetch old, collapsed logs on load.
    source = once(source, '[el,eo]=(0,u.useState)("details"===Q)',
                  '[el,eo]=(0,u.useState)("details"===Q||(!z&&ee&&q&&null==V))')
    source = once(source, 'className:"min-w-0 truncate",children:ea?ew:',
                  'className:"min-w-0 truncate mae-exec","data-shell":z?void 0:maeShell(O.cmd),'
                  '"data-state":et?"stopped":ee?"running":X===0?"ok":X!=null?"error":"idle",children:ea?ew:')
    source = once(source, '"content-oxuumP","text-text/60', '"content-oxuumP mae-thought","text-text/60')
    return source + '\n' + Path(__file__).with_name("shell.js").read_text(encoding="utf8")


def title_bridge(source, second, current=False, newest=False):
    # Report only the committed local composer ID through the existing VS Code API.
    def hook(text, module, component, react, more=()):
        header = module + '(e,s,o){'
        text = once(text, header, header+'const tabsApi=()=>o("QxyQ").F;')
        effect = ('(0,' + react + '.useEffect)(()=>{const id=e.conversationId;'
                  'if(typeof id==="string"&&(e.hostId==null||e.hostId==="local"))'
                  'tabsApi().postMessage({type:"codex-tabs-active-id",id})},[e.conversationId,e.hostId]);')
        for extra in more:
            text = once(text, "function "+extra+"(e){let ", "function "+extra+"(e){"+effect+"let ")
        marker = "function " + component + "(e){let "
        if current:
            start=text.index(header)
            end = text.find("},M3Cr(e,s,o){", start) if module == "r0sx" and second else len(text)
            if end < start:
                raise RuntimeError("見出しの部品が変わりました")
            return text[:start]+once(text[start:end],marker,"function "+component+"(e){"+effect+"let ")+text[end:]
        return once(text, marker, "function "+component+"(e){"+effect+"let ")
    if newest:
        # 2つの部品（mlEH の中の eA と eW）が1つのモジュールにまとまった。
        return hook(source, "mlEH", "eA", "d", more=("eW",))
    if current:
        source = hook(source, "r0sx", "$" if second else "K", "p" if second else "m")
        return hook(source, "M3Cr","K","d") if second else source
    source = hook(source, "r0sx", "ee", "m" if second else "u")
    if second:
        source = hook(source, "M3Cr", "$", "n")
    return source


def render_1215(relative, source):
    """26.1215.40051 の部品に当てる。働きは前の版と同じで、目印と中の名前だけがこの版の物。"""
    here = Path(__file__)
    name = Path(relative).name
    if relative == "index.html":
        css = here.with_name("compact.css").read_text(encoding="utf8")
        source = once(source, "</head>", '<style id="mae-compact">\n' + css + '\n</style></head>')
        links = "".join(f'<link rel="modulepreload" href="./{f}">' for f in NEWEST if f.startswith("assets/async/576436."))
        return once(source, "</head>", links + "</head>").encode()
    if name.startswith("381003."):
        # 新規タブごとの下書き。元の経路・会話の識別・既存の会話は変えない。
        marker = 'case"panel":return a.w({entrypoint:e.entrypoint});'
        start = source.index("function h(e){switch(e.kind)", source.index("Sd8U(e,t,n){"))
        end = source.index('case"pull-request-review"', start)
        if end-start > 650:
            raise RuntimeError("下書き保存先の構成が変わりました")
        key = '''case"panel":{const id=document.querySelector('meta[name="codex-tabs-draft"]')?.content;'''
        key += 'return id?"codex-tabs:"+id:' + marker.split("return")[1].strip() + '}'
        source = source[:start] + once(source[start:end], marker, key) + source[end:]
    elif name.startswith("752753."):
        # 順番待ちの編集。保存の時に同じ編集（C）かを確かめ、二重の保存を1回にする。
        source = "const tabsSavingEdits=new WeakSet();\n" + source
        source = once(source, 'handleEditedMessageSubmitted:async(t,n)=>{x?.retainSubmittedFiles(t)',
                      'handleEditedMessageSubmitted:async(t,n,pos)=>{const x=e.get(mu);'
                      'if(!pos||x?.position!==pos)return;x.retainSubmittedFiles(t)')
        source = once(source, 'tv()?()=>l(eg):void 0)),t7=', 'tv()?()=>l(eg):void 0,C)),t7=')
        anchor = 'let el={stack:[],error:void 0,hasError:!1};try{let o,ep,eh,eg,ef,ev='
        source = once(source, anchor, 'if(C!=null){if(e.get(mu)?.position!==C||tabsSavingEdits.has(C))return;tabsSavingEdits.add(C)}' + anchor)
        source = once(source, 'finally{ti._(el)}}({scope:l,autoReviewDefault:',
                      'finally{if(C!=null)tabsSavingEdits.delete(C);ti._(el)}}({scope:l,autoReviewDefault:')
        source = once(source, 'nn=async()=>{P(),K?.(!0);',
                      'nn=async()=>{if(C!=null&&e.get(mu)?.position!==C)throw new DOMException("Edit changed","AbortError");P(),K?.(!0);')
        # ↑↓で前の入力を呼び出す。VS Code のタブが実際に読むのはこの部品（ComposerContent）。
        # 前の版で当てていた別の入力欄（EBUo）はタブでは読み込まれず、↑が効いていなかった。
        # 関数の中では n と p が別の物を指すので、モジュールの頭で受け渡しの口と React を取っておく。
        header = 'aAgP(e,t,n){'
        source = once(source, header, header + 'const tabsPromptApi=()=>n("QxyQ").F,tabsEffect=(f,d)=>n("PsLZ").useEffect(f,d);')
        marker = 'L=ol.a(),D=d.L(r.L(td.V)),O=d.L(r.L(mu))?.position??null;'
        source = once(source, marker, marker + 'tabsEffect(()=>tabsPromptHistory(L,I,tabsPromptApi),[L,I,L.view]);')
        source += '\n;' + here.with_name("prompt-history.js").read_text(encoding="utf-8")
    elif name.startswith("613960."):
        # 実行中のコマンドを開いて見せ、見出しにシェルの種類と状態を付ける。まとめ表示（summary）は触らない。
        source = once(source, 'h.i(z,t,!1,K?', 'h.i(z,t,!O&&Z&&L&&null==V,K?')
        source = once(source, 'let eh=y,eg=!E&&',
                      'let eh=Q?(0,a.jsx)("span",{className:"min-w-0 truncate mae-exec","data-shell":maeShell(R.cmd),'
                      '"data-state":J?"stopped":Z?"running":V===0?"ok":V!=null?"error":"idle",children:y}):y,eg=!E&&')
        source = once(source, '"content-oxuumP","text-text/60', '"content-oxuumP mae-thought","text-text/60')
        source += "\n" + here.with_name("shell.js").read_text(encoding="utf8")
    elif name.startswith("576436."):
        source = title_bridge(permissions(source, True, newest=True), True, newest=True)
        source += "\n;" + here.with_name("feedback.js").read_text(encoding="utf8")
    else:
        raise RuntimeError(f"未検証の部品です {relative}")
    subprocess.run(["node", "--input-type=module", "--check"], input=source.encode(), check=True)
    return source.encode()


def new_tab_default(source):
    # The first three choices are required mode, saved choice and configured profile.
    # Only a new Tabs draft may use a full-access choice already offered by Codex.
    tail = '??n.find(e=>"profile"===e.kind)??I(n,"read-only")??I(n,"full-access")??{kind:"server-default"}'
    choices = ('D=A??R??M??', 'N=A??M??R??', 'N=A??j??M??')
    prefix, = (key for key in choices if key in source and tail in source.split(key, 1)[1][:200])
    default = ('(null==k&&null==_?.defaultPermissions&&'
               'document.querySelector("meta[name=codex-tabs-draft]")?.content?I(n,"full-access"):null)??')
    return once(source, prefix, prefix + default)


def render(relative, original, legacy=False, v110=False):
    source = original.decode()
    if not legacy and not v110 and Path(relative).name.startswith(("381003.", "341294.", "545142.")):
        source = new_tab_default(source)
    if relative in NEWEST and sha256(original).hexdigest().upper() == NEWEST[relative]:
        return render_1215(relative, source)
    current = relative in LATEST and sha256(original).hexdigest().upper() == LATEST[relative]
    if Path(relative).name.startswith(("341294.", "545142.")):
        # ComposerScope.h is used for prompt drafts AND retained documents.
        # Keep the original route, thread identity, sidebar and existing chats intact.
        marker = 'case"panel":return' + (' i.w' if current else '(0,i.w9)') + '({entrypoint:e.entrypoint});'
        start = source.index("function h(e){switch(e.kind)", source.index("Sd8U(e,t,n){"))
        end = source.index('case"pull-request-review"',start)
        if end-start>650:
            raise RuntimeError("下書き保存先の構成が変わりました")
        key = '''case"panel":{const id=document.querySelector('meta[name="codex-tabs-draft"]')?.content;'''
        key += 'return id?"codex-tabs:"+id:'+marker.split("return")[1].strip()+'}'
        source = source[:start]+once(source[start:end],marker,key)+source[end:]
        subprocess.run(["node","--input-type=module","--check"],input=source.encode(),check=True)
        return source.encode()
    if relative.startswith("assets/async/933384."):
        source = "const tabsSavingEdits=new WeakSet();\n" + source
        source = once(source, 'handleEditedMessageSubmitted:async(t,n)=>{w?.retainSubmittedFiles(t)',
                      'handleEditedMessageSubmitted:async(t,n,pos)=>{const w=e.get(mC);'
                      'if(!pos||w?.position!==pos)return;w.retainSubmittedFiles(t)')
        source = once(source, 'ta()?()=>l(eu):void 0)),tX=', 'ta()?()=>l(eu):void 0,I)),tX=')
        anchor='let es={stack:[],error:void 0,hasError:!1};try{let o,ed,ec,eu,em,ep='
        source=once(source,anchor,'if(I!=null){if(e.get(mC)?.position!==I||tabsSavingEdits.has(I))return;tabsSavingEdits.add(I)}'+anchor)
        source=once(source,'finally{th._(es)}}({scope:l,autoReviewDefault:',
                    'finally{if(I!=null)tabsSavingEdits.delete(I);th._(es)}}({scope:l,autoReviewDefault:')
        source=once(source,'t2=async()=>{P(),G?.(!0);',
                    't2=async()=>{if(I!=null&&e.get(mC)?.position!==I)throw new DOMException("Edit changed","AbortError");P(),G?.(!0);')
        subprocess.run(["node","--input-type=module","--check"],input=source.encode(),check=True)
        return source.encode()
    if Path(relative).name.startswith("405566."):
        if legacy or v110:
            return original
        # A cached handler can predate beginEdit. Resolve the same edit at commit,
        # even if saving overlaps a turn-completed render or a second Enter.
        source = "const tabsSavingEdits=new WeakSet();\n" + source
        source = once(source, 'handleEditedMessageSubmitted:async(t,n)=>{w?.retainSubmittedFiles(t)',
                      'handleEditedMessageSubmitted:async(t,n,pos)=>{const w=e.get(ma);'
                      'if(!pos||w?.position!==pos)return;w.retainSubmittedFiles(t)')
        source = once(source, 'ti()?()=>l(em):void 0)),tV=', 'ti()?()=>l(em):void 0,I)),tV=')
        source = once(source, 'let el={stack:[],error:void 0,hasError:!1};try{let o,ec,eu,em,ep,eh=',
                      'if(I!=null){if(e.get(ma)?.position!==I||tabsSavingEdits.has(I))return;tabsSavingEdits.add(I)}'
                      'let el={stack:[],error:void 0,hasError:!1};try{let o,ec,eu,em,ep,eh=')
        source = once(source, 'finally{(0,eV._)(el)}}({scope:l,autoReviewDefault:',
                      'finally{if(I!=null)tabsSavingEdits.delete(I);(0,eV._)(el)}}({scope:l,autoReviewDefault:')
        source = once(source, 'tY=async()=>{R(),G?.(!0);',
                      'tY=async()=>{if(I!=null&&e.get(ma)?.position!==I)throw new DOMException("Edit changed","AbortError");R(),G?.(!0);')
        subprocess.run(["node","--input-type=module","--check"],input=source.encode(),check=True)
        return source.encode()
    if Path(relative).name.startswith(("639387.", "953752.")):
        if legacy or v110:
            return original
        header = 'EBUo(e,t,n){n.d(t,{A:()=>tv});'
        source = once(source, header, header+'const tabsPromptApi=()=>n("QxyQ").F;')
        marker = 'let tW=n,tH=U.a();' if current else 'let tG=n,tH=(0,P.a$)();'
        source = once(source, marker, marker+
            '(0,d.useEffect)(()=>tabsPromptHistory(tH,tk,tabsPromptApi),[tH,tk,tH.view]);'.replace('tk','tR' if current else 'tk'))
        source += '\n;' + Path(__file__).with_name("prompt-history.js").read_text(encoding="utf-8")
        subprocess.run(["node","--input-type=module","--check"],input=source.encode(),check=True)
        return source.encode()
    if relative == "index.html":
        css = Path(__file__).with_name("compact.css").read_text(encoding="utf8")
        source = once(source, "</head>", '<style id="mae-compact">\n' + css + '\n</style></head>')
    else:
        name = Path(relative).name
        if name.startswith("825400."):
            source = once(source,'v.i(z,t,"details"===G,K?', 'v.i(z,t,"details"===G||(!O&&Y&&L&&null==V),K?')
            source = once(source,'let ef=g,eh=!E&&','let ef=O?g:(0,a.jsx)("span",{className:"min-w-0 truncate mae-exec","data-shell":maeShell(_.cmd),"data-state":Z?"stopped":Y?"running":V===0?"ok":V!=null?"error":"idle",children:g}),eh=!E&&')
            source = once(source, '"content-oxuumP","text-text/60', '"content-oxuumP mae-thought","text-text/60')
            source += "\n" + Path(__file__).with_name("shell.js").read_text(encoding="utf8")
        else:
            source = activity(source) if name.startswith("199201.") else permissions(source, name.startswith("420138."),current)
        if not legacy and not v110 and not name.startswith(("199201.","825400.")):
            source = title_bridge(source, name.startswith("420138."),current)
        subprocess.run(["node", "--input-type=module", "--check"], input=source.encode(), check=True)
    if not legacy:
        if relative == "index.html":
            # Load the two small composer modules while the application shell starts.
            links = "".join(f'<link rel="modulepreload" href="./{f}">' for f in (LATEST if current else FILES) if f.startswith(("assets/async/307804.", "assets/async/420138.")))
            source = once(source, "</head>", links + "</head>")
        elif not name.startswith(("199201.","825400.")):
            source += "\n;" + Path(__file__).with_name("feedback.js").read_text(encoding="utf8")
    return source.encode()


def prepare(root, backup, restore=False):
    targets = {}
    for relative, digest in files_for(root.name).items():
        path = root / "webview" / relative
        copy = backup / "webview" / relative
        live = path.read_bytes()
        original = copy.read_bytes() if copy.exists() else live
        if sha256(original).hexdigest().upper() != digest:
            raise RuntimeError(f"未検証の版または別の変更があります {path}")
        changed = render(relative, original)
        if live not in (original, changed) and live != render(relative, original, legacy=True) and live != render(relative, original, v110=True):
            raise RuntimeError(f"別の変更を検出しました {path}")
        if not copy.exists():
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(original)
        targets[path] = original if restore else changed
    return targets


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restore", action="store_true", help="表示だけを元に戻す")
    base = Path.home() / ".vscode/extensions"
    records = json.loads((base / "extensions.json").read_bytes())
    record, = (r for r in records if r["identifier"]["id"] == "openai.chatgpt")
    if record["relativeLocation"] not in ("openai.chatgpt-26.1209.32027-win32-x64","openai.chatgpt-26.1212.42035-win32-x64",
                                          "openai.chatgpt-26.1215.40051-win32-x64"):
        raise RuntimeError("未検証の拡張バージョンです")
    root = base / record["relativeLocation"]
    backup = Path(os.environ["LOCALAPPDATA"]) / "CodexTabs" / "compact-ui" / root.name
    restore = parser.parse_args().restore
    before = {root/"webview"/name:(root/"webview"/name).read_bytes() for name in files_for(root.name)}
    targets = prepare(root, backup, restore)
    written = []
    try:
        for path, data in targets.items():
            if path.read_bytes()!=before[path]:
                raise RuntimeError(f"検証後の変更を検出しました {path}")
            if data!=before[path]:
                replace_file(path, data)
                written.append(path)
    except Exception:
        for path in reversed(written):
            replace_file(path, before[path])
        raise
    print("UI復元済み" if restore else "UI適用済み", root, len(written))

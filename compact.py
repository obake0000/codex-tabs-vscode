"""26.1209.32027 用の表示差分。承認、送信、読み出しの処理は公式版を使う。"""
from hashlib import sha256
from pathlib import Path
import argparse
import os
import json
import subprocess
from install import replace_file

FILES = {
    "assets/async/405566.0c7afa2c71.js": "3C34BEB0C9BA1D1824017FB3FF486613403F3C62B0D1D9FC8E021F805E3AE9EB",
    "assets/async/639387.b117cce47e.js": "8E1A639FBC6F9D70E1C351BA46183C0AB28832DA7830EE7D68AF990F5DBA9B30",
    "index.html": "BC525C37762FE41F7B995F5F762359B1E5F648ABF2D0869B9FA73592B32142BB",
    "assets/async/307804.d142693aa4.js": "41592A381BE7BF4EAC8FA000B4FEC31F6EA50363AE11787414449CDEC2A8F247",
    "assets/async/420138.cd81963769.js": "318DC9F6593593D130C382FBCE48555F0F10B78AFB947A689CDD6F91F7428E3C",
    "assets/async/199201.1ab03b878d.js": "C85BC8774E19FBA7A34CADBE12CF1ACFB57981B8DB6C97E1CE11BC195C7BC760",
}


def once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"表示部品の構成が変わりました {old[:60]}")
    return source.replace(old, new)


def permissions(source, second):
    # Bind the badge to the same resolved selection as the native warning icon.
    # Never infer permissions from config.toml or localized DOM text.
    mode = "J" if second else "Q"
    override = "F" if second else "O"
    native = '"data-composer-navigation-target":"permissions"'
    state = f'null=={override}&&!T&&{mode}?.kind==="agent-mode"?{mode}.agentMode:void 0'
    trigger = '"aria-label":ef,' + native
    source = once(source, trigger, trigger + ',"data-mae-mode":' + state)
    if second:
        source = once(source, native + ',color:', native + ',"data-mae-mode":!e0&&null==eQ?eZ:void 0,color:')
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


def title_bridge(source, second):
    # Report only the committed local composer ID through the existing VS Code API.
    def hook(text, module, component, react):
        header = module + '(e,s,o){'
        text = once(text, header, header+'const tabsApi=()=>o("QxyQ").F;')
        effect = ('(0,' + react + '.useEffect)(()=>{const id=e.conversationId;'
                  'if(typeof id==="string"&&(e.hostId==null||e.hostId==="local"))'
                  'tabsApi().postMessage({type:"codex-tabs-active-id",id})},[e.conversationId,e.hostId]);')
        marker = "function " + component + "(e){let "
        return once(text, marker, "function "+component+"(e){"+effect+"let ")
    source = hook(source, "r0sx", "ee", "m" if second else "u")
    if second:
        source = hook(source, "M3Cr", "$", "n")
    return source


def render(relative, original, legacy=False, v110=False):
    source = original.decode()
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
    if Path(relative).name.startswith("639387."):
        if legacy or v110:
            return original
        header = 'EBUo(e,t,n){n.d(t,{A:()=>tv});'
        source = once(source, header, header+'const tabsPromptApi=()=>n("QxyQ").F;')
        marker = 'let tG=n,tH=(0,P.a$)();'
        source = once(source, marker, marker+
            '(0,d.useEffect)(()=>tabsPromptHistory(tH,tk,tabsPromptApi),[tH,tk,tH.view]);')
        source += '\n;' + Path(__file__).with_name("prompt-history.js").read_text(encoding="utf-8")
        subprocess.run(["node","--input-type=module","--check"],input=source.encode(),check=True)
        return source.encode()
    if relative == "index.html":
        css = Path(__file__).with_name("compact.css").read_text(encoding="utf8")
        source = once(source, "</head>", '<style id="mae-compact">\n' + css + '\n</style></head>')
    else:
        name = Path(relative).name
        source = activity(source) if name.startswith("199201.") else permissions(source, name.startswith("420138."))
        if not legacy and not v110 and not name.startswith("199201."):
            source = title_bridge(source, name.startswith("420138."))
        subprocess.run(["node", "--input-type=module", "--check"], input=source.encode(), check=True)
    if not legacy:
        if relative == "index.html":
            # Load the two small composer modules while the application shell starts.
            links = "".join(f'<link rel="modulepreload" href="./{f}">' for f in FILES if f.startswith(("assets/async/307804.", "assets/async/420138.")))
            source = once(source, "</head>", links + "</head>")
        elif not name.startswith("199201."):
            source += "\n;" + Path(__file__).with_name("feedback.js").read_text(encoding="utf8")
    return source.encode()


def prepare(root, backup, restore=False):
    targets = {}
    for relative, digest in FILES.items():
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
    if record["relativeLocation"] != "openai.chatgpt-26.1209.32027-win32-x64":
        raise RuntimeError("未検証の拡張バージョンです")
    root = base / record["relativeLocation"]
    backup = Path(os.environ["LOCALAPPDATA"]) / "CodexTabs" / "compact-ui" / root.name
    restore = parser.parse_args().restore
    before = {root/"webview"/name:(root/"webview"/name).read_bytes() for name in FILES}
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

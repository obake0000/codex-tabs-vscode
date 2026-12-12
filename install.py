"""VS Code の有効な Codex 拡張にタブと履歴を追加する。--restore で元に戻す。"""
import argparse
import json
import os
import re
import subprocess
from pathlib import Path


def update_manifest(original):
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
    actions = [("new", "新しいチャットをタブで開く", "plus"), ("refresh", "一覧を更新", "refresh")]
    for order, (name, title, icon) in enumerate(actions):
        command = f"{view}.{name}"
        contributions["commands"].append({
            "command": command, "title": title, "category": "Codex", "icon": f"$({icon})"
        })
        contributions["menus"].setdefault("view/title", []).append({
            "command": command, "when": f"view == {view}", "group": f"navigation@{order + 1}"
        })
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
    provider, = re.findall(r'registerCustomEditorProvider\(\w+\.customEditorViewType,(\w+),', source)
    (uri, _), = re.findall(r'function (\w+)\((\w+)\)\{return \w+\(`/local/\$\{\2\}`\)\}', source)
    if "this.codexMcpConnection=" not in source or "registerInternalNotificationHandler(" not in source:
        raise ValueError("Codex の履歴取得処理が変わったため適用を中止しました")
    hook = (f'require("./chat-list.js")({api},{subscriptions},'
            f'{provider}.codexMcpConnection,{uri}),')
    return (source[:match.start()] + hook + source[match.start():]).encode()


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
    backup = Path(os.environ["LOCALAPPDATA"]) / "CodexTabs" / root.name
    host = root / "out" / "extension.js"
    manifest = root / "package.json"
    module = host.with_name("chat-list.js")
    if not backup.exists():
        if args.restore or module.exists():
            raise RuntimeError("元ファイルの控えを確認してください")
        backup.mkdir(parents=True)
        for path in (host, manifest):
            (backup / path.name).write_bytes(path.read_bytes())

    originals = {path: (backup / path.name).read_bytes() for path in (host, manifest)}
    patched = {
        module: Path(__file__).with_name(module.name).read_bytes(),
        host: update_host(originals[host]),
        manifest: update_manifest(originals[manifest]),
    }
    for path in (host, manifest):
        if path.read_bytes() not in (originals[path], patched[path]):
            raise RuntimeError(f"別の変更を検出しました {path}")
    for path in (host, module):
        subprocess.run(["node", "--check"], input=patched[path], check=True)

    before = {path: path.read_bytes() if path.exists() else None for path in patched}
    written = []
    try:
        for path, data in (originals if args.restore else patched).items():
            if before[path] != data:
                replace_file(path, data)
                written.append(path)
        if args.restore and before[module] == patched[module]:
            module.unlink()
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

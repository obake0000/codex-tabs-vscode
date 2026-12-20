"""配布前テスト。実際の拡張の控えを一時ディレクトリで検証する。"""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import sys
import install
import compact

def verify_timer(host):
    source = host.decode()
    start = source.index("class{constructor(t){this.onTimeout=t}timeout;disposed=!1;watchPanel")
    end = source.index("};var ", start) + 1
    assert ".watchPanel(" in source
    subprocess.run(["node"], input=("const Timer="+source[start:end]+";"+r"""
const assert = require('node:assert/strict');
const timers = new Set();
const setTimeout = (fn, ms) => {assert.equal(ms,30000); timers.add(fn); return fn};
const clearTimeout = fn => timers.delete(fn);
let failures = 0;
function make(visible) {
  const panel = {visible, onDidChangeViewState(fn) {
    this.change = fn; return {dispose:()=>delete this.change};
  }};
  const timer = new Timer(()=>failures++);
  timer.watchPanel(panel);
  return {panel,timer};
}
const tabs = [make(false),make(false),make(false)];
assert.equal(timers.size,0);
for (const {panel,timer} of tabs) {
  panel.visible=true; panel.change(); assert.equal(timers.size,1);
  panel.visible=false; panel.change(); assert.equal(timers.size,0);
  panel.visible=true; panel.change();
  timer.handleStartupPhase("renderer_ready");
  assert.equal(timers.size,0); assert.equal(panel.change,undefined);
}
assert.equal(failures,0);
const stuck = make(true);
for (const fn of timers) {timers.delete(fn); fn()}
assert.equal(failures,1); stuck.timer.dispose();
const closing=make(false); closing.timer.dispose();
assert.equal(closing.panel.change,undefined);
""").encode(), check=True)

def verify_defaults(source):
    import re
    expr, = re.findall(r'(A\?\?\w\?\?\w\?\?\(null==k.*?\?\?)\(',source)
    subprocess.run(["node"], input=("const select=(A,R,M,j,k,_,draft,allowed)=>{"
        "const document={querySelector:()=>draft?{content:'new'}:null},n=allowed,I=(a,m)=>a.includes(m)?m:null;"
        "return "+expr+"'normal'};"+r"""
const assert=require('node:assert/strict');
const check=(expected,options={})=>{
 const {required,saved,profile,configured,policy,draft=true,allowed=['full-access']}=options;
 assert.equal(select(required,saved,profile,saved,configured,policy,draft,allowed),expected);
};
check('full-access');
check('normal',{draft:false});
check('normal',{allowed:[]});
check('normal',{configured:':workspace'});
check('normal',{policy:{defaultPermissions:':read-only'}});
check('auto',{saved:'auto'});
check('restricted',{profile:'restricted'});
check('read-only',{required:'read-only',saved:'full-access'});
""").encode(),check=True)


def verify(root):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        env = dict(os.environ, USERPROFILE=tmp, HOME=tmp, LOCALAPPDATA=str(base/'local'))
        ext = base/'.vscode/extensions'
        target = ext/root.name
        (target/'out').mkdir(parents=True)
        (ext/'extensions.json').write_text(json.dumps([{
            'identifier': {'id':'openai.chatgpt'}, 'relativeLocation':root.name
        }]))
        def run(*args):
            subprocess.run([sys.executable, '-X', 'utf8', str(Path(install.__file__)), *args],
                           env=env, check=True, stdout=subprocess.DEVNULL)
        src = (root/'extension.js').read_bytes()
        manifest = (root/'package.json').read_bytes()
        host = target/'out/extension.js'
        package = target/'package.json'
        module = target/'out/chat-list.js'
        host.write_bytes(src)
        package.write_bytes(manifest)
        ui = {}
        if root.name in ("openai.chatgpt-26.1209.32027-win32-x64", "openai.chatgpt-26.1212.42035-win32-x64",
                         "openai.chatgpt-26.1215.40051-win32-x64"):
            for name in compact.files_for(root.name):
                original = root.parent/'compact-ui'/root.name/'webview'/name
                if not original.exists():
                    original = Path.home()/'.vscode/extensions'/root.name/'webview'/name
                copy = target/'webview'/name
                copy.parent.mkdir(parents=True, exist_ok=True)
                ui[copy] = original.read_bytes()
                copy.write_bytes(ui[copy])
        if ui:
            def apply_ui(*args):
                subprocess.run([sys.executable,'-X','utf8',compact.__file__,*args],env=env,check=True,stdout=subprocess.DEVNULL)
            apply_ui()
            apply_ui()
            assert all(p.read_bytes()!=data for p,data in ui.items())
            assert b'mae-compact' in (target/'webview/index.html').read_bytes()
            assert host.read_bytes()==src and package.read_bytes()==manifest
            chunk, = (p for p in ui if p.name.startswith(("381003.", "341294.", "545142.")))
            verify_defaults(chunk.read_text('utf8'))
            apply_ui('--restore')
            assert all(p.read_bytes()==data for p,data in ui.items())
        run()
        expected = host.read_bytes()
        assert b"setStatusBarMessage" in expected
        assert b"modulepreload" in (target/"webview/index.html").read_bytes()
        for path in ui:
            if path.name.startswith(("307804.","420138.","576436.")):
                assert "デンジャラス（フルアクセス）" in path.read_text(encoding="utf8")
                assert "data-tabs-keys" in path.read_text(encoding="utf8")
        verify_timer(expected)
        assert expected.count(b'codexTabs=') == 3 and b'codex-tabs-draft' in expected
        assert b'createNewPanel()' in expected
        assert json.loads(package.read_bytes())['contributes']['menus']['editor/title'][0]['command']=='chatgpt.newCodexPanel'
        host.write_bytes(install.update_host(src))
        run()
        assert host.read_bytes()==expected
        host.write_bytes(install.independent_tabs(install.update_host(src)))
        run()
        assert host.read_bytes()==expected
        run()
        assert host.read_bytes()==expected
        run('--restore')
        assert host.read_bytes()==src and package.read_bytes()==manifest and not module.exists()
        assert all(p.read_bytes()==data for p,data in ui.items())
        print(root.name, '新規・旧版更新・再適用・復元 OK')

if __name__=='__main__':
    verify(Path(sys.argv[1]).resolve())

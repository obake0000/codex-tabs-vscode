"""配布前テスト。実際の拡張の控えを一時ディレクトリで検証する。"""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import sys
import install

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
        run()
        expected = host.read_bytes()
        assert expected.count(b'codexTabs=') == 2
        assert b'createNewPanel()' in expected
        assert json.loads(package.read_bytes())['contributes']['menus']['editor/title'][0]['command']=='chatgpt.newCodexPanel'
        host.write_bytes(install.update_host(src))
        run()
        assert host.read_bytes()==expected
        run()
        assert host.read_bytes()==expected
        run('--restore')
        assert host.read_bytes()==src and package.read_bytes()==manifest and not module.exists()
        print(root.name, '新規・旧版更新・再適用・復元 OK')

if __name__=='__main__':
    verify(Path(sys.argv[1]).resolve())

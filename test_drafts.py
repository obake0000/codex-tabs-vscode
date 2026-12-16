"""Exercise the actual bundled key function, with a previous unsent draft present."""
from pathlib import Path
import subprocess
import sys

import compact
import install


def test(root):
    latest = '26.1212.' in root.name
    files = compact.LATEST if latest else compact.FILES
    name, = (n for n in files if Path(n).name.startswith(('341294.', '545142.')))
    raw = (root/'webview'/name).read_bytes()
    source = raw.decode()
    patched = compact.render(name, raw).decode()
    host = install.panel_drafts(install.independent_tabs((root/'out/extension.js').read_bytes())).decode()
    start = host.index('tabsDraftId:t.uri.path')
    key = host[start:host.index('}),i!=null&&',start)]
    start = host.index('initialRouteMetaTag(t){')
    meta = host[start:host.index('}dispose(){',start)+1]

    def function(js):
        begin = js.index('function h(e){switch(e.kind)',js.index('Sd8U(e,t,n){'))
        return js[begin:js.index('function f(',begin)]
    harness = """
    const assert=require("node:assert/strict");
    const crypto=require("node:crypto");
    const i={w:()=> 'panel-new-conversation', w9:()=> 'panel-new-conversation'};
    let id;
    const document={querySelector:()=>id?{content:id}:null};
    const panel={kind:'new',entrypoint:'panel'}, local={kind:'local',clientThreadId:'existing'};
    const before=(()=>{BEFORE;return h})(), after=(()=>{AFTER;return h})();
    const api={editorPanels:new Map(),META};
    const fc=s=>s, Ku=fc;
    function tab(query,path='/extension/panel/new'){
      const t={uri:{path,query}},p={initialRoute:path,KEY};
      api.editorPanels.set(t,p);
      return api.initialRouteMetaTag(t).match(/codex-tabs-draft" content="([^"]+)"/)?.[1];
    }
    const one='codexTabs='+crypto.randomUUID(), two='codexTabs='+crypto.randomUUID();
    const drafts=new Map([['panel-new-conversation','previous'],['existing','saved']]);
    assert.equal(drafts.get(before(panel)),'previous');
    id=tab(one);assert.ok(id);assert.equal(drafts.get(after(panel)),undefined);
    drafts.set(after(panel),'writing');
    id=tab(two);assert.ok(id);assert.equal(drafts.get(after(panel)),undefined);
    assert.equal(drafts.get(after(local)),'saved');
    id=tab(one);assert.equal(drafts.get(after(panel)),'writing');
    assert.equal(tab(one,'/local/history'),undefined);
    assert.equal(tab(one+'<invalid>'),undefined);
    id=undefined;assert.equal(drafts.get(after(panel)),'previous');
    console.log('saved draft: baseline previous, new empty, second empty, original writing, existing saved');
    """.replace('BEFORE',function(source)).replace('AFTER',function(patched)).replace('META',meta).replace('KEY',key)
    result=subprocess.run(['node'],input=harness.encode(),capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.decode('utf8','replace')[-650:])
    print(root.name,result.stdout.decode().strip())


if __name__ == '__main__':
    for folder in sys.argv[1:]:
        test(Path(folder))

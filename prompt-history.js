// One editor, one conversation. Never submit, paste, or restore attachments.
function tabsPromptHistory(editor,id,getApi) {
  const view=editor?.view, dom=view?.dom;
  if (!dom || typeof id!=="string" ||
      !/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(id)) return;
  let rows=[], index=-1, more=false, draft, current, pending, timer, composing=false;
  let seq=Math.floor(Math.random()*100000000);
  function cancel() {
    clearTimeout(timer);
    pending=null; rows=[]; index=-1; more=false; draft=current=undefined;
  }
  function write(next) {
    if (next<0) {
      const original=draft;
      cancel();
      if (original.document && typeof editor.restoreDocument==="function") {
        editor.restoreDocument(original.document,original.plain);
      } else editor.setText(original.text);
      return;
    }
    if (next>=rows.length) return;
    editor.setText(rows[next]);
    current=editor.getText();
    index=next;
  }
  function ask(page) {
    pending={seq:++seq,text:editor.getText(),from:view.state.selection.from};
    clearTimeout(timer);
    timer=setTimeout(cancel,6000);
    try { getApi().postMessage({type:"codex-tabs-prompts",id,seq,more:page}); }
    catch { cancel(); }
  }
  function unavailable() {
    return view.isDestroyed || dom!==document.activeElement || !dom.isContentEditable ||
      !dom.closest("[data-codex-composer-root]") || dom.getAttribute("aria-expanded")==="true" ||
      composing || view.composing || editor.dictation?.isActive || !view.state.selection.empty ||
      document.querySelector('[role="listbox"]:not([hidden]):not([aria-hidden="true"]),[role="menu"][data-state="open"],[role="dialog"][data-state="open"]');
  }
  function receive(event) {
    const r=event.data;
    if (!pending || r?.type!=="codex-tabs-prompts-result" || r.id!==id || r.seq!==pending.seq) return;
    if (r.failed || unavailable() || pending.text!==editor.getText() ||
        pending.from!==view.state.selection.from || !Array.isArray(r.texts)) return cancel();
    clearTimeout(timer);
    pending=null;
    for (const text of r.texts) if (typeof text==="string" && text.trim()) rows.push(text);
    more=r.more===true;
    if (index+1<rows.length) write(index+1);
    else if (index<0) cancel();
  }
  function key(event) {
    if (event.target!==dom || event.defaultPrevented) return;
    if (event.key!=="ArrowUp" && event.key!=="ArrowDown") {
      if (!["Shift","Alt","Control","Meta"].includes(event.key)) cancel();
      return;
    }
    if (event.isComposing || event.keyCode===229 || event.shiftKey || event.metaKey ||
        event.altKey || event.ctrlKey || unavailable()) return;
    const up=event.key==="ArrowUp", text=editor.getText();
    if (index>=0 && current!==text) cancel();
    if (!pending && index<0 && (!up || view.state.selection.from>1 ||
        (!text && view.state.doc?.childCount>1))) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (event.repeat) return;
    if (pending) {
      if (!up) {
        clearTimeout(timer);pending=null;
        if (index<0) cancel();
        else write(index-1);
      }
      return;
    }
    if (index<0) {
      draft={text,document:editor.dictation?.document,plain:editor.persistedTextFormat==="plain"};
      ask(false);
    } else if (!up) write(index-1);
    else if (index+1<rows.length) write(index+1);
    else if (more) ask(true);
  }
  function start(){composing=true;cancel();}
  function end(){composing=false;}
  const events=[[window,"message",receive],[window,"keydown",key],[dom,"compositionstart",start],
    [dom,"compositionend",end],[dom,"beforeinput",cancel],[dom,"pointerdown",cancel],[dom,"blur",cancel]];
  for (const [target,type,fn] of events) target.addEventListener(type,fn,true);
  return ()=>{cancel();for (const [target,type,fn] of events) target.removeEventListener(type,fn,true);};
}

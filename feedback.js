/* Feedback for a keypress only. Never read the draft or change native handling. */
if (typeof document !== "undefined" && !document.documentElement.hasAttribute("data-tabs-keys")) {
  document.documentElement.setAttribute("data-tabs-keys","1");
  document.addEventListener("keydown", event => {
    if (event.key !== "Enter" || event.isComposing || event.keyCode === 229 ||
        event.repeat || event.shiftKey || event.altKey || event.metaKey || event.ctrlKey) return;
    const editor = event.target.closest?.('.ProseMirror[contenteditable="true"]');
    const body = editor?.closest('[data-codex-composer-root]')?.querySelector('[data-composer-body]');
    if (!body || !body.animate) return;
    body.animate([{outline:"2px solid var(--vscode-focusBorder,#478dde)"},
                  {outline:"2px solid transparent"}], {duration:420});
  }, true);
}

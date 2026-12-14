function maeShell(value) {
  const cmd = String(value || '').trim();
  const exe = /^(?:&\s*)?(?:"([^"]+)"|'([^']+)'|(\S+))/.exec(cmd);
  const name = (exe?.slice(1).find(Boolean) || '').split(/[\\/]/).pop().toLowerCase().replace(/\.exe$/, '');
  if (/^(py|python[0-9.]*)$/.test(name)) return 'Python';
  if (name === 'node') return 'Node.js';
  if (name === 'cmd') return 'CMD';
  if (name === 'bash') return 'Bash';
  if (['sh','zsh','wsl'].includes(name)) return name;
  if (/^(pwsh|powershell)$/.test(name) || /^(?:[a-z]+-[a-z]+|\$[\w:]+)\b/i.test(cmd)) return 'PowerShell';
  return 'Terminal';
}

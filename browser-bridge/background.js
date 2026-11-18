const DEFAULTS = {
  bridgeUrl: 'http://127.0.0.1:8931',
  token: '',
  autoRun: false
};

async function getConfig() {
  const data = await chrome.storage.local.get(DEFAULTS);
  return {
    bridgeUrl: String(data.bridgeUrl || DEFAULTS.bridgeUrl).replace(/\/+$/, ''),
    token: String(data.token || '').trim(),
    autoRun: Boolean(data.autoRun)
  };
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  (async () => {
    const cfg = await getConfig();
    if (msg.type === 'BRIDGE_GET_CONFIG') {
      sendResponse({ ok: true, config: cfg });
      return;
    }
    if (msg.type === 'BRIDGE_PING') {
      const rHealth = await fetch(`${cfg.bridgeUrl}/healthz`);
      const health = await rHealth.json();
      let state = null;
      if (cfg.token) {
        const rState = await fetch(`${cfg.bridgeUrl}/ui/api/state`, {
          headers: { Authorization: `Bearer ${cfg.token}` }
        });
        if (rState.ok) state = await rState.json();
        else state = { authError: `HTTP ${rState.status}` };
      }
      sendResponse({ ok: rHealth.ok, health, state });
      return;
    }
    if (msg.type === 'BRIDGE_SKILL') {
      if (!cfg.token) throw new Error('Chưa cấu hình MUSE_BRIDGE_TOKEN trong popup Muse Bridge');
      const res = await fetch(`${cfg.bridgeUrl}/ui/api/skill.md`, {
        headers: { Authorization: `Bearer ${cfg.token}` }
      });
      const text = await res.text();
      sendResponse({ ok: res.ok, status: res.status, text });
      return;
    }
    if (msg.type === 'BRIDGE_CALL') {
      if (!cfg.token) throw new Error('Chưa cấu hình MUSE_BRIDGE_TOKEN trong popup Muse Bridge');
      const tool = encodeURIComponent(String(msg.tool || ''));
      const res = await fetch(`${cfg.bridgeUrl}/ui/api/tools/${tool}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${cfg.token}`
        },
        body: JSON.stringify(msg.arguments || {})
      });
      const data = await res.json();
      sendResponse({ ok: res.ok && Boolean(data.ok), status: res.status, data });
      return;
    }
    sendResponse({ ok: false, error: 'Unknown message type' });
  })().catch((err) => {
    sendResponse({ ok: false, error: err?.message || String(err) });
  });
  return true;
});

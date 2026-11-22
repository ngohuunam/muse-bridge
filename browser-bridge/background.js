const DEFAULTS = {
  bridgeUrl: 'http://127.0.0.1:8931',
  token: '',
  autoRun: false
};

function validateBridgeUrl(raw) {
  const parsed = new URL(String(raw || DEFAULTS.bridgeUrl));
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new Error('Bridge URL phải dùng http:// hoặc https://');
  }
  return parsed.origin;
}

async function fetchWithTimeout(url, options = {}, timeoutMs = 60000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

async function parseJsonSafe(res) {
  const txt = await res.text();
  try { return JSON.parse(txt || '{}'); }
  catch { return { ok: false, error: txt || `HTTP ${res.status}` }; }
}

async function getConfig() {
  const data = await chrome.storage.local.get(DEFAULTS);
  return {
    bridgeUrl: validateBridgeUrl(data.bridgeUrl || DEFAULTS.bridgeUrl),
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
      const rHealth = await fetchWithTimeout(`${cfg.bridgeUrl}/healthz`, {}, 10000);
      const health = await parseJsonSafe(rHealth);
      let state = null;
      if (cfg.token) {
        const rState = await fetchWithTimeout(`${cfg.bridgeUrl}/ui/api/state`, {
          headers: { Authorization: `Bearer ${cfg.token}` }
        }, 10000);
        if (rState.ok) state = await parseJsonSafe(rState);
        else state = { authError: `HTTP ${rState.status}` };
      }
      sendResponse({ ok: rHealth.ok, health, state });
      return;
    }
    if (msg.type === 'BRIDGE_SKILL') {
      if (!cfg.token) throw new Error('Chưa cấu hình MUSE_BRIDGE_TOKEN trong popup Muse Bridge');
      const res = await fetchWithTimeout(`${cfg.bridgeUrl}/ui/api/skill.md`, {
        headers: { Authorization: `Bearer ${cfg.token}` }
      }, 15000);
      const text = await res.text();
      sendResponse({ ok: res.ok, status: res.status, text });
      return;
    }
    if (msg.type === 'BRIDGE_CALL') {
      if (!cfg.token) throw new Error('Chưa cấu hình MUSE_BRIDGE_TOKEN trong popup Muse Bridge');
      const tool = encodeURIComponent(String(msg.tool || ''));
      const res = await fetchWithTimeout(`${cfg.bridgeUrl}/ui/api/tools/${tool}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${cfg.token}`
        },
        body: JSON.stringify(msg.arguments || {})
      }, 60000);
      const data = await parseJsonSafe(res);
      sendResponse({ ok: res.ok && Boolean(data.ok), status: res.status, data });
      return;
    }
    sendResponse({ ok: false, error: 'Unknown message type' });
  })().catch((err) => {
    sendResponse({ ok: false, error: err?.message || String(err) });
  });
  return true;
});

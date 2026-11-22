const $ = (id) => document.getElementById(id);

chrome.storage.local.get(
  { bridgeUrl: 'http://127.0.0.1:8931', token: '', autoRun: false },
  (cfg) => {
    $('bridgeUrl').value = cfg.bridgeUrl;
    $('token').value = cfg.token;
    $('autoRun').checked = Boolean(cfg.autoRun);
  }
);

$('presetLocal').addEventListener('click', () => {
  $('bridgeUrl').value = 'http://127.0.0.1:8931';
});
$('presetFunnel').addEventListener('click', () => {
  $('bridgeUrl').value = 'https://nhn-lenovo.tail2f8d1e.ts.net';
});

function cleanTok(s) {
  const raw = String(s || '').trim();
  for (const line of raw.split(/\r?\n/)) {
    let it = line.trim().replace(/^["']+|["']+$/g, '').trim();
    if (!it || it.startsWith('#')) continue;
    if (/^bearer\s+/i.test(it)) it = it.replace(/^bearer\s+/i, '').trim().replace(/^["']+|["']+$/g, '').trim();
    const m = it.match(/muse_bridge_token\s*=\s*(.+)$/i);
    if (m) return m[1].trim().replace(/^["']+|["']+$/g, '').trim();
  }
  const hex = raw.match(/\b([0-9a-fA-F]{64})\b/);
  if (hex) return hex[1];
  let v = raw.replace(/^["']+|["']+$/g, '').trim();
  if (/^bearer\s+/i.test(v)) v = v.replace(/^bearer\s+/i, '').trim().replace(/^["']+|["']+$/g, '').trim();
  return v;
}

function save(cb) {
  const clean = cleanTok($('token').value);
  $('token').value = clean;
  chrome.storage.local.set(
    {
      bridgeUrl: $('bridgeUrl').value.trim().replace(/\/+$/, '') || 'http://127.0.0.1:8931',
      token: clean,
      autoRun: Boolean($('autoRun').checked)
    },
    cb
  );
}

$('saveBtn').addEventListener('click', () => {
  save(() => {
    $('status').textContent = '✔ Đã lưu cấu hình.';
  });
});

$('pingBtn').addEventListener('click', () => {
  save(() => {
    $('status').textContent = 'Đang kiểm tra kết nối...';
    chrome.runtime.sendMessage({ type: 'BRIDGE_PING' }, (res) => {
      if (chrome.runtime.lastError) {
        $('status').textContent = '✖ Lỗi Extension: ' + chrome.runtime.lastError.message;
        return;
      }
      if (!res || !res.ok) {
        $('status').textContent = '✖ Lỗi kết nối: ' + (res?.error || 'Không phản hồi');
        return;
      }
      const ver = res.health?.version || '?';
      if (res.state?.authError) {
        $('status').textContent = `⚠ Server v${ver} sống, nhưng Token sai (${res.state.authError}).`;
        return;
      }
      const active = (res.state?.profiles || []).filter((p) => p.enabled).map((p) => '@' + p.id);
      $('status').textContent = `✔ Đã nối v${ver}! Đích mở: ${active.join(', ') || 'chưa có'}`;
    });
  });
});

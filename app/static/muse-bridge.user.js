// ==UserScript==
// @name         Muse Bridge — Gemini & AI Web File Agent
// @namespace    muse-bridge
// @version      0.6.2
// @description  Kết nối gemini.google.com / aistudio / chatgpt / claude / deepseek / grok với muse-bridge trên máy Windows qua GM_xmlhttpRequest (vượt CSP).
// @match        https://gemini.google.com/*
// @match        https://aistudio.google.com/*
// @match        https://chatgpt.com/*
// @match        https://claude.ai/*
// @match        https://claude.com/*
// @match        https://chat.deepseek.com/*
// @match        https://grok.com/*
// @grant        GM_xmlhttpRequest
// @grant        GM_getValue
// @grant        GM_setValue
// @connect      127.0.0.1
// @connect      localhost
// @connect      *.ts.net
// ==/UserScript==
(function () {
  'use strict';
  const TOOLS_RE = /^(repo_list|repo_read|repo_grep|repo_status|repo_diff|repo_write|repo_replace|repo_patch|repo_test|repo_delete|repo_commit|repo_push|repo_move|repo_restore|repo_read_many|repo_write_many|repo_read_binary|repo_write_binary)$/;
  const TOOL_ALIASES = {
    repo_search: 'repo_grep', search: 'repo_grep', grep: 'repo_grep', find_in_files: 'repo_grep', repo_find: 'repo_grep',
    list: 'repo_list', ls: 'repo_list', dir: 'repo_list', list_dir: 'repo_list', list_files: 'repo_list', repo_ls: 'repo_list', repo_dir: 'repo_list',
    read: 'repo_read', read_file: 'repo_read', cat: 'repo_read', view_file: 'repo_read', open_file: 'repo_read', repo_cat: 'repo_read', repo_view: 'repo_read',
    write: 'repo_write', write_file: 'repo_write', create_file: 'repo_write', save_file: 'repo_write',
    replace: 'repo_replace', edit: 'repo_replace', edit_file: 'repo_replace', str_replace: 'repo_replace', repo_edit: 'repo_replace',
    patch: 'repo_patch', apply_patch: 'repo_patch', git_apply: 'repo_patch', apply_diff: 'repo_patch',
    status: 'repo_status', git_status: 'repo_status',
    diff: 'repo_diff', git_diff: 'repo_diff',
    test: 'repo_test', pytest: 'repo_test', run_tests: 'repo_test', run_test: 'repo_test',
    delete: 'repo_delete', delete_file: 'repo_delete', remove: 'repo_delete', rm: 'repo_delete', unlink: 'repo_delete', repo_remove: 'repo_delete',
    commit: 'repo_commit', git_commit: 'repo_commit',
    push: 'repo_push', git_push: 'repo_push',
    move: 'repo_move', rename: 'repo_move', mv: 'repo_move', repo_rename: 'repo_move',
    restore: 'repo_restore', undelete: 'repo_restore', repo_undelete: 'repo_restore',
    read_many: 'repo_read_many', repo_read_batch: 'repo_read_many',
    write_many: 'repo_write_many', repo_write_batch: 'repo_write_many',
    read_binary: 'repo_read_binary', repo_download: 'repo_read_binary',
    write_binary: 'repo_write_binary', repo_upload: 'repo_write_binary', upload: 'repo_write_binary',
  };
  const PATH_ALIAS_KEYS = ['file_path', 'filepath', 'file', 'dir', 'directory', 'folder', 'root', 'target_path', 'repo'];
  const PARAM_ALIASES = {
    repo_grep: { path: PATH_ALIAS_KEYS, pattern: ['query', 'regex', 'search', 'q', 'keyword', 'term'], glob: ['include', 'file_pattern', 'filter'], max_results: ['limit', 'max_matches', 'top_k'] },
    repo_list: { path: PATH_ALIAS_KEYS, depth: ['max_depth', 'levels'] },
    repo_read: { path: PATH_ALIAS_KEYS, offset: ['start_line', 'start', 'from_line', 'line_start'], limit: ['max_lines', 'count', 'lines'] },
    repo_write: { path: PATH_ALIAS_KEYS, content: ['text', 'body', 'data', 'new_content'], expected_sha256: ['sha256', 'hash'] },
    repo_replace: { path: PATH_ALIAS_KEYS, old: ['old_str', 'old_text', 'search', 'target', 'find'], new: ['new_str', 'new_text', 'replace', 'replacement'], expected_sha256: ['sha256', 'hash'] },
    repo_patch: { diff: ['patch', 'unified_diff', 'changes'], repo: ['path', 'project', 'repository'] },
    repo_status: { repo: ['path', 'project', 'repository'] },
    repo_diff: { repo: ['path', 'project', 'repository'] },
    repo_test: { repo: ['path', 'project', 'repository'] },
    repo_delete: { path: PATH_ALIAS_KEYS, expected_sha256: ['sha256', 'hash'], recursive: ['force', 'recurse'] },
    repo_commit: { repo: ['project', 'repository'], message: ['msg', 'commit_message'], exclude: ['excludes', 'skip'] },
    repo_push: { repo: ['project', 'repository'], remote: ['upstream'], branch: ['ref'] },
    repo_move: { path: PATH_ALIAS_KEYS, new_path: ['dest', 'destination', 'target', 'new_name'], expected_sha256: ['sha256', 'hash'] },
    repo_restore: { trash_name: ['name', 'trash', 'entry'], dest_path: ['dest', 'destination', 'target', 'path'] },
    repo_read_many: { paths: ['files', 'path', 'file_paths'] },
    repo_write_many: { files: ['items', 'batch'] },
    repo_read_binary: { path: PATH_ALIAS_KEYS, offset: ['start', 'byte_offset'], chunk_bytes: ['chunk', 'size', 'length'] },
    repo_write_binary: { path: PATH_ALIAS_KEYS, data_base64: ['data', 'base64', 'content_base64'], expected_sha256: ['sha256', 'hash'] },
  };
  function normalizeToolAndArgs(rawTool, rawArgs) {
    const clean = String(rawTool || '').trim().toLowerCase();
    const tool = TOOL_ALIASES[clean] || clean;
    const src = (rawArgs && typeof rawArgs === 'object' && !Array.isArray(rawArgs)) ? rawArgs : {};
    const out = { ...src };
    const rules = PARAM_ALIASES[tool];
    if (rules) {
      for (const [canon, aliases] of Object.entries(rules)) {
        if (!(canon in out)) {
          for (const a of aliases) {
            if (a in out) { out[canon] = out[a]; break; }
          }
        }
      }
    }
    if (tool === 'repo_read' && !('limit' in out)) {
      for (const ek of ['end_line', 'to_line', 'line_end', 'end']) {
        if (ek in out && Number.isFinite(Number(out[ek]))) {
          const st = Math.max(1, Number(out.offset || 1) || 1);
          out.limit = Math.max(1, Math.trunc(Number(out[ek]) - st + 1));
          break;
        }
      }
    }
    if (tool === 'repo_read_many' && typeof out.paths === 'string') {
      out.paths = [out.paths];
    }
    return { tool, args: out };
  }
  const TURN_SEL = '[data-message-author-role="user"], [data-message-author-role="assistant"], [data-turn="user"], [data-turn="assistant"], [data-testid="user-message"], [data-testid="assistant-message"], .font-user-message, .font-claude-message, .font-claude-response, user-query, model-response';
  const ASST_SEL = '[data-message-author-role="assistant"], [data-testid="assistant-message"], .font-claude-message, .font-claude-response, model-response, [data-turn="assistant"], article';
  const STOP_SEL = 'button[data-testid="stop-button"], button[aria-label*="Stop streaming" i], button[aria-label*="Stop generating" i], button[aria-label*="Dừng tạo" i], button[aria-label*="Dừng phát" i], .result-streaming, [data-is-streaming="true"]';
  const SIDEBAR_SEL = 'nav, aside, mat-sidenav, bard-sidenav, [role="navigation"], [class*="sidebar" i], [class*="sidenav" i], [id*="sidebar" i]';
  const DEF_URL = '__DEFAULT_BRIDGE_URL__';
  const STORE_KEY = 'mb_executed_calls_v1';
  const executed = new Set();
  try { JSON.parse(sessionStorage.getItem(STORE_KEY) || '[]').forEach((k) => executed.add(String(k))); } catch (_) {}
  function markExec(key) {
    executed.add(key);
    try { sessionStorage.setItem(STORE_KEY, JSON.stringify(Array.from(executed).slice(-200))); } catch (_) {}
  }
  let latestPageCall = null;
  let scanTimer = null;
  let lastTurnSig = '';
  let lastTurnChangeAt = 0;
  let lastScrolledKey = '';

  const getCfg = () => ({
    url: (GM_getValue('mb_url', DEF_URL) || 'http://127.0.0.1:8931').replace(/\/+$/, ''),
    token: GM_getValue('mb_token', ''),
    autoRun: Boolean(GM_getValue('mb_auto', false)),
  });

  function callBridge(tool, args) {
    const cfg = getCfg();
    return new Promise((resolve, reject) => {
      if (!cfg.token) return reject(new Error('Chưa nhập MUSE_BRIDGE_TOKEN trong bảng Muse Bridge'));
      GM_xmlhttpRequest({
        method: 'POST',
        url: `${cfg.url}/ui/api/tools/${encodeURIComponent(tool)}`,
        headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${cfg.token}` },
        data: JSON.stringify(args || {}),
        timeout: 60000,
        onload: (r) => {
          try { resolve({ status: r.status, body: JSON.parse(r.responseText || '{}') }); }
          catch (e) { resolve({ status: r.status, body: { ok: false, error: r.responseText } }); }
        },
        onerror: () => reject(new Error('Không kết nối được tới ' + cfg.url)),
        ontimeout: () => reject(new Error('Hết thời gian kết nối tới ' + cfg.url)),
        onabort: () => reject(new Error('Kết nối tới ' + cfg.url + ' bị huỷ')),
      });
    });
  }

  function findComposer() {
    for (const sel of ['div.ql-editor[contenteditable="true"]', 'rich-textarea [contenteditable="true"]', '#prompt-textarea', 'div[contenteditable="true"].ProseMirror', 'fieldset div[contenteditable="true"]', 'div[contenteditable="true"]', 'textarea']) {
      const el = document.querySelector(sel);
      if (el && el.offsetParent !== null) return el;
    }
    return null;
  }

  function isInLeftSidebar(el) {
    if (!el || el.nodeType !== 1) return false;
    if (el.closest?.(SIDEBAR_SEL)) return true;
    try {
      if (typeof window !== 'undefined' && window.innerWidth > 600 && typeof el.getBoundingClientRect === 'function') {
        const rect = el.getBoundingClientRect();
        if (rect && rect.right > 0 && rect.right <= window.innerWidth * 0.5) return true;
      }
    } catch (_) {}
    return false;
  }

  function findScrollParent(el) {
    const roots = typeof findMsgRoots === 'function' ? findMsgRoots() : [];
    const lastMsg = roots.length ? roots[roots.length - 1] : null;
    let cur = (el && el.nodeType === 1 && el.closest?.('[data-message-author-role="assistant"], [data-testid="assistant-message"], .font-claude-message, .font-claude-response, model-response, chat-window, [data-turn="assistant"], .markdown'))
      ? el
      : (lastMsg || el || document.querySelector('main') || document.body);
    while (cur && cur !== document.body && cur !== document.documentElement) {
      try {
        if (!isInLeftSidebar(cur)) {
          const st = window.getComputedStyle(cur);
          if ((st.overflowY === 'auto' || st.overflowY === 'scroll') && cur.clientWidth > 380 && cur.scrollHeight > cur.clientHeight + 20) return cur;
        }
      } catch (_) {}
      cur = cur.parentElement;
    }
    const candidates = document.querySelectorAll('chat-window infinite-scroller, chat-window .chat-history, main [class*="react-scroll-to-bottom"], main [class*="overflow-y-auto"], div[class*="overflow-y-auto"], chat-window, main');
    for (const c of candidates) {
      if (!isInLeftSidebar(c) && c.clientWidth > 380 && c.scrollHeight > c.clientHeight + 20) return c;
    }
    return document.scrollingElement || document.documentElement;
  }

  function scrollChatToBottom(targetEl) {
    try {
      const roots = typeof findMsgRoots === 'function' ? findMsgRoots() : [];
      const focusEl = (targetEl && targetEl.closest?.('[data-message-author-role="assistant"], [data-testid="assistant-message"], .font-claude-message, .font-claude-response, model-response, chat-window, .markdown'))
        ? targetEl
        : (roots.length ? roots[roots.length - 1] : null);
      const box = findScrollParent(focusEl);
      if (box && typeof box.scrollTo === 'function') box.scrollTo({ top: box.scrollHeight, behavior: 'auto' });
      else if (box) box.scrollTop = box.scrollHeight;
      if (focusEl && !focusEl.closest?.(SIDEBAR_SEL) && typeof focusEl.scrollIntoView === 'function') focusEl.scrollIntoView({ block: 'nearest', behavior: 'auto' });
    } catch (_) {}
  }

  function hasStopStreamingIndicator() {
    for (const n of document.querySelectorAll(STOP_SEL)) {
      if (n.offsetParent !== null || n.classList?.contains('result-streaming') || n.getAttribute?.('data-is-streaming') === 'true') return true;
    }
    return false;
  }

  function isAiStreaming() {
    const roots = findMsgRoots();
    const lastRoot = roots.length ? roots[roots.length - 1] : null;
    const sig = lastRoot ? `${lastRoot.dataset?.messageId || roots.length}:${(lastRoot.innerText || '').length}` : '';
    if (sig !== lastTurnSig) { lastTurnSig = sig; lastTurnChangeAt = Date.now(); }
    if (hasStopStreamingIndicator()) return true;
    return Boolean(lastTurnChangeAt && Date.now() - lastTurnChangeAt < 700);
  }

  function findComposerBox(composerEl) {
    if (!composerEl) return null;
    let cur = composerEl.parentElement || composerEl;
    let best = null;
    for (let i = 0; i < 5 && cur && cur !== document.body && cur !== document.documentElement && cur.tagName !== 'MAIN'; i++) {
      if (isInLeftSidebar(cur)) break;
      const h = cur.clientHeight || 0;
      if (h >= 520) break;
      const hasBtns = cur.querySelectorAll && cur.querySelectorAll('button').length > 0;
      if (hasBtns) {
        best = cur;
        if (cur.tagName === 'FORM' || cur.tagName === 'FIELDSET') return cur;
      }
      cur = cur.parentElement;
    }
    return best || composerEl.parentElement || composerEl;
  }

  function isNonSendUtilBtn(btn) {
    if (!btn || btn.closest?.('#mb-ext-dock, #mb-dock, .mb-call-bar') || isInLeftSidebar(btn)) return true;
    if (btn.getAttribute?.('aria-haspopup') || btn.hasAttribute?.('aria-expanded')) return true;
    const label = `${btn.getAttribute?.('aria-label') || ''} ${btn.getAttribute?.('title') || ''} ${btn.getAttribute?.('data-testid') || ''}`;
    return /(?:attach|add|plus|upload|file|image|photo|micro|\bmic\b|voice|dictat|audio|record|speech|model|menu|more|options|settings|connector|close|stop|cancel|đính kèm|tệp|ghi âm|giọng nói|mô hình|tùy chọn)/i.test(label);
  }

  function isBtnReady(btn) {
    return !!btn && !btn.disabled && btn.getAttribute?.('aria-disabled') !== 'true' && btn.getAttribute?.('aria-hidden') !== 'true' && btn.offsetParent !== null;
  }

  function tryClickSend(composerEl = null, attempt = 0) {
    if (hasStopStreamingIndicator()) {
      if (attempt < 15) setTimeout(() => tryClickSend(composerEl, attempt + 1), 300);
      return;
    }
    const targetComposer = composerEl || findComposer();
    const box = findComposerBox(targetComposer);
    if (box) {
      const explicitBtns = box.querySelectorAll('button[data-testid="send-button"], button.send-button, button[type="submit"], button[aria-label^="Send" i], button[aria-label^="Submit" i], button[aria-label^="Gửi" i]');
      for (const btn of explicitBtns) {
        if (!isNonSendUtilBtn(btn) && isBtnReady(btn)) {
          btn.click();
          setTimeout(() => scrollChatToBottom(null), 450);
          return;
        }
      }
    }
    if (targetComposer) {
      const readComposerVal = () => String(targetComposer.value ?? targetComposer.innerText ?? targetComposer.textContent ?? '');
      const beforeText = readComposerVal();
      targetComposer.focus?.();
      for (const evtName of ['keydown', 'keypress', 'keyup']) {
        try {
          targetComposer.dispatchEvent?.(new KeyboardEvent(evtName, {
            key: 'Enter',
            code: 'Enter',
            keyCode: 13,
            which: 13,
            bubbles: true,
            cancelable: true,
          }));
        } catch (_) {}
      }
      setTimeout(() => {
        const curText = readComposerVal();
        const stillUnsent = curText.includes('[MUSE_BRIDGE_RESULT') || (beforeText.length > 0 && curText === beforeText);
        if (!stillUnsent) {
          setTimeout(() => scrollChatToBottom(null), 300);
          return;
        }
        const curBox = box || findComposerBox(targetComposer);
        if (curBox) {
          const allBtns = Array.from(curBox.querySelectorAll('button')).filter((b) => !isNonSendUtilBtn(b) && isBtnReady(b));
          if (allBtns.length > 0) {
            allBtns[allBtns.length - 1].click();
            setTimeout(() => scrollChatToBottom(null), 450);
            return;
          }
        }
        if (attempt < 10) setTimeout(() => tryClickSend(targetComposer, attempt + 1), 300);
      }, 220);
      return;
    }
    if (attempt < 10) setTimeout(() => tryClickSend(composerEl, attempt + 1), 300);
  }

  function sendToChat(text, autoSubmit) {
    const el = findComposer();
    if (!el) return alert('Không tìm thấy ô chat — kết quả đã copy vào clipboard.'), navigator.clipboard?.writeText(text);
    el.focus();
    if (el.tagName === 'TEXTAREA') {
      const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
      setter.call(el, text);
      el.dispatchEvent(new Event('input', { bubbles: true }));
    } else {
      document.execCommand('selectAll', false, null);
      document.execCommand('insertText', false, text);
      if (!(el.innerText || '').includes(text.slice(0, 18))) el.textContent = text;
      el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: text }));
    }
    scrollChatToBottom(null);
    if (autoSubmit) setTimeout(() => tryClickSend(el, 0), 300);
  }

  const TAG_RE = /\[MUSE_BRIDGE_CALL\s+tool\s*=\s*["']?([a-z_]+)["']?\s*\]([\s\S]*?)\[\/MUSE_BRIDGE_CALL\]/gi;
  const OPEN_TAG_RE = /\[MUSE_BRIDGE_CALL\s+tool\s*=\s*["']?([a-z_]+)["']?\s*\]/gi;
  const TOOL_HINT_RE = /(MUSE_BRIDGE_CALL|bridge-call|\brepo_(?:list|read|grep|status|diff|write|replace|patch|test|delete|commit|push|move|restore|read_many|write_many|read_binary|write_binary|search|find|ls|dir|cat|view|edit)\b|\b(?:read_file|write_file|edit_file|delete_file|list_files|list_dir|find_in_files)\b)/i;
  const isUser = (el) => Boolean(el.closest('[data-message-author-role="user"], [data-turn="user"], [data-testid="user-message"], .font-user-message, user-query, .user-message, #mb-dock, textarea, [contenteditable="true"]'));

  const normText = (s) => String(s || '')
    .replace(/[\u200B-\u200D\uFEFF]/g, '')
    .replace(/[\u201c\u201d\u201e\u00ab\u00bb]/g, '"')
    .replace(/[\u2018\u2019]/g, "'")
    .replace(/\u00a0/g, ' ');

  function sanitizeJsonControls(slice) {
    let out = '', inStr = false, esc = false;
    for (let k = 0; k < slice.length; k++) {
      const ch = slice[k];
      if (esc) { out += ch; esc = false; continue; }
      if (ch === '\\' && inStr) {
        const nx = slice[k + 1] || '';
        const validEsc = '"\\/bfnrt'.includes(nx) || (nx === 'u' && /^[0-9a-fA-F]{4}$/.test(slice.slice(k + 2, k + 6)));
        out += validEsc ? '\\' : '\\\\';
        esc = true;
        continue;
      }
      if (ch === '"') { inStr = !inStr; out += ch; continue; }
      if (inStr) {
        if (ch === '\r') { out += '\\r'; continue; }
        if (ch === '\n') { out += '\\n'; continue; }
        if (ch === '\t') { out += '\\t'; continue; }
      }
      out += ch;
    }
    return out;
  }

  function readNodeTextWithBackticks(root) {
    if (!root) return '';
    if (!root.childNodes || !root.childNodes.length || !root.querySelector) return root.innerText || root.textContent || '';
    const codes = Array.from(root.querySelectorAll('code'));
    const hasInlineCode = codes.some((c) => !(c.closest && c.closest('pre, code-block')));
    if (!hasInlineCode) return root.innerText || root.textContent || '';
    const BLOCK_RE = /^(P|DIV|PRE|BLOCKQUOTE|LI|H[1-6]|TR|SECTION|ARTICLE)$/;
    const walk = (node) => {
      if (!node) return '';
      if (node.nodeType === 3) return node.nodeValue || '';
      if (node.nodeType !== 1) return '';
      const tag = (node.tagName || '').toUpperCase();
      if (tag === 'SCRIPT' || tag === 'STYLE' || tag === 'BUTTON' || node.classList?.contains('mb-call-bar')) return '';
      if (tag === 'BR') return '\n';
      let inner = '';
      for (const ch of (node.childNodes || [])) inner += walk(ch);
      if (tag === 'CODE' && !(node.closest && node.closest('pre, code-block'))) {
        const t = inner.trim();
        if (t && !inner.includes('`') && !t.startsWith('{') && !t.startsWith('[MUSE_BRIDGE')) return '`' + inner + '`';
        return inner;
      }
      if (BLOCK_RE.test(tag)) return inner.endsWith('\n') ? inner : inner + '\n';
      return inner;
    };
    return walk(root);
  }

  function extractFirstJson(str, startAt = 0) {
    const s = String(str || '');
    for (let i = Math.max(0, startAt); i < s.length; i++) {
      if (s[i] !== '{') continue;
      let depth = 0, inStr = false, esc = false;
      for (let j = i; j < s.length; j++) {
        const ch = s[j];
        if (esc) { esc = false; continue; }
        if (ch === '\\' && inStr) { esc = true; continue; }
        if (ch === '"') { inStr = !inStr; continue; }
        if (inStr) continue;
        if (ch === '{') depth++;
        else if (ch === '}') {
          depth--;
          if (depth === 0) {
            const slice = s.slice(i, j + 1);
            let obj = null;
            try { obj = JSON.parse(slice); }
            catch (_) { try { obj = JSON.parse(sanitizeJsonControls(slice)); } catch (_2) {} }
            if (obj && typeof obj === 'object' && !Array.isArray(obj)) return { jsonText: slice, obj, start: i, end: j };
            break;
          }
        }
      }
    }
    return null;
  }

  function inferToolFromObj(obj, ctxText = '', isMarked = false) {
    if (!obj || typeof obj !== 'object' || Array.isArray(obj)) return null;
    if ('ok' in obj || 'entries' in obj || 'sha256' in obj || 'new_sha256' in obj || 'total_lines' in obj) return null;
    const rawTool = String(obj.tool || '').trim();
    const rawPayload = (obj.arguments && typeof obj.arguments === 'object' && !Array.isArray(obj.arguments))
      ? obj.arguments
      : ((obj.args && typeof obj.args === 'object' && !Array.isArray(obj.args)) ? obj.args : null);
    if (rawTool) {
      const canon = normalizeToolAndArgs(rawTool, {}).tool;
      if (!TOOLS_RE.test(canon)) return null;
      if (rawPayload) return normalizeToolAndArgs(canon, rawPayload);
      const flat = { ...obj }; delete flat.tool;
      if (!isMarked && Object.keys(flat).length === 0 && canon !== 'repo_status') return null;
      return normalizeToolAndArgs(canon, flat);
    }
    const ctx = normText(ctxText);
    let lastTagTool = null;
    OPEN_TAG_RE.lastIndex = 0;
    let tm;
    while ((tm = OPEN_TAG_RE.exec(ctx)) !== null) {
      const cand = normalizeToolAndArgs(tm[1] || '', {}).tool;
      if (TOOLS_RE.test(cand)) lastTagTool = cand;
    }
    if (lastTagTool) return normalizeToolAndArgs(lastTagTool, rawPayload || obj);
    if (!isMarked && !TOOL_HINT_RE.test(ctx)) return null;
    const probe = rawPayload || obj;
    const hasPathLike = 'path' in probe || 'file_path' in probe || 'filepath' in probe || 'file' in probe;
    let inferred = null;
    if ('edits' in probe || (('old' in probe || 'old_str' in probe || 'old_text' in probe) && hasPathLike)) inferred = 'repo_replace';
    else if ('data_base64' in probe && hasPathLike) inferred = 'repo_write_binary';
    else if ('chunk_bytes' in probe && hasPathLike) inferred = 'repo_read_binary';
    else if ('files' in probe && Array.isArray(probe.files)) inferred = 'repo_write_many';
    else if ('new_path' in probe && hasPathLike) inferred = 'repo_move';
    else if ('trash_name' in probe || 'dest_path' in probe) inferred = 'repo_restore';
    else if (('content' in probe || 'text' in probe) && hasPathLike) inferred = 'repo_write';
    else if (('diff' in probe && typeof probe.diff === 'string') || ('patch' in probe && typeof probe.patch === 'string')) inferred = 'repo_patch';
    else if (('pattern' in probe && typeof probe.pattern === 'string') || ('query' in probe && typeof probe.query === 'string') || ('regex' in probe && typeof probe.regex === 'string')) inferred = 'repo_grep';
    else if (('paths' in probe || 'timeout_s' in probe) && !hasPathLike) inferred = 'repo_test';
    else if ((hasPathLike || 'dir' in probe || 'directory' in probe) && (probe.path === '@profiles' || 'depth' in probe || 'max_entries' in probe || 'dir' in probe || 'directory' in probe)) inferred = 'repo_list';
    else if (hasPathLike && typeof (probe.path ?? probe.file_path ?? probe.filepath ?? probe.file) === 'string') inferred = 'repo_read';
    return inferred ? normalizeToolAndArgs(inferred, probe) : null;
  }

  function getCanonicalTurns() {
    const raw = Array.from(document.querySelectorAll(TURN_SEL));
    return raw.filter((el) => !raw.some((other) => other !== el && el.contains(other)));
  }

  function findMsgRoots() {
    let roots = Array.from(document.querySelectorAll('[data-message-author-role="assistant"], [data-testid="assistant-message"], .font-claude-message, .font-claude-response, model-response'));
    if (roots.length === 0) roots = Array.from(document.querySelectorAll('[data-turn="assistant"], article, .markdown, .prose, .message-content'));
    roots = roots.filter((el) => !isUser(el));
    return roots.filter((el) => !roots.some((other) => other !== el && el.contains(other)));
  }

  function isStrictlyLatestTurn(node) {
    if (!node || !node.isConnected || isUser(node)) return false;
    const msgEl = node.closest(ASST_SEL) || node;
    const turns = Array.from(document.querySelectorAll(TURN_SEL));
    for (const other of turns) {
      if (other === msgEl || msgEl.contains(other) || other.contains(msgEl)) continue;
      if ((msgEl.compareDocumentPosition(other) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0) return false;
    }
    const containerText = normText((document.querySelector('main') || document.body)?.innerText || '');
    const lastResIdx = containerText.lastIndexOf('[MUSE_BRIDGE_RESULT');
    const lastCallIdx = Math.max(containerText.lastIndexOf('[MUSE_BRIDGE_CALL'), containerText.lastIndexOf('"tool"'));
    if (lastResIdx !== -1 && lastCallIdx !== -1 && lastResIdx > lastCallIdx) return false;
    const msgText = normText(msgEl.innerText || '').trim();
    if (lastResIdx !== -1 && msgText) {
      const msgPos = containerText.lastIndexOf(msgText.slice(0, 60));
      if (msgPos !== -1 && lastResIdx > msgPos) return false;
    }
    return true;
  }

  function getMsgCtx(node) {
    const msgEl = node.closest(ASST_SEL) || node;
    const turns = getCanonicalTurns();
    if (turns.length) {
      let aCount = 0, uCount = 0;
      for (const t of turns) {
        if (isUser(t)) uCount++;
        else aCount++;
        if (t === msgEl || t.contains(msgEl) || msgEl.contains(t)) return { id: `turn:a${aCount}:u${uCount}`, isLatest: isStrictlyLatestTurn(node) };
      }
    }
    const msgs = findMsgRoots();
    const idx = msgs.indexOf(msgEl);
    return { id: `turn:idx:${idx >= 0 ? idx : 0}`, isLatest: isStrictlyLatestTurn(node) };
  }

  const specKey = (spec) => (spec ? `${spec.tool}::${JSON.stringify(spec.args || {})}` : '');

  function parseCallText(raw, isMarked = false, ctxText = '') {
    const text = normText(raw).trim();
    TAG_RE.lastIndex = 0;
    const m = TAG_RE.exec(text);
    if (m) {
      const rawTagTool = String(m[1] || '').trim();
      const baseCheck = normalizeToolAndArgs(rawTagTool, {});
      if (!TOOLS_RE.test(baseCheck.tool)) return null;
      const bodyStr = String(m[2] || '').trim();
      if (!bodyStr) return { raw: m[0].trim(), tool: baseCheck.tool, args: {} };
      const j = extractFirstJson(bodyStr);
      if (!j) return null;
      const normCall = normalizeToolAndArgs(rawTagTool, j.obj.arguments || j.obj.args || j.obj);
      return { raw: m[0].trim(), tool: normCall.tool, args: normCall.args, jsonHint: j.jsonText };
    }
    OPEN_TAG_RE.lastIndex = 0;
    const om = OPEN_TAG_RE.exec(text);
    if (om) {
      const baseCheck = normalizeToolAndArgs(om[1] || '', {});
      if (TOOLS_RE.test(baseCheck.tool)) {
        const j = extractFirstJson(text, om.index + om[0].length);
        if (j && j.start - (om.index + om[0].length) <= 300) {
          const normCall = normalizeToolAndArgs(om[1], j.obj.arguments || j.obj.args || j.obj);
          return { raw: text.slice(om.index, j.end + 1).trim(), tool: normCall.tool, args: normCall.args, jsonHint: j.jsonText, unclosed: true };
        }
      }
    }
    const j = extractFirstJson(text);
    if (j && j.start === 0 && !text.slice(j.end + 1).trim()) {
      const res = inferToolFromObj(j.obj, ctxText, isMarked);
      if (res) return { raw: text, tool: res.tool, args: res.args, jsonHint: j.jsonText };
    }
    return null;
  }

  function extractSpecsFromText(rawText) {
    const norm = normText(rawText);
    const found = [], ranges = [];
    const covered = (idx) => ranges.some(([s, e]) => idx >= s && idx <= e);
    TAG_RE.lastIndex = 0;
    let m;
    while ((m = TAG_RE.exec(norm)) !== null) {
      const spec = parseCallText(m[0], true);
      if (spec) { found.push({ index: m.index, spec, unclosed: false }); ranges.push([m.index, m.index + m[0].length]); }
    }
    OPEN_TAG_RE.lastIndex = 0;
    while ((m = OPEN_TAG_RE.exec(norm)) !== null) {
      if (covered(m.index)) continue;
      const baseCheck = normalizeToolAndArgs(m[1] || '', {});
      if (!TOOLS_RE.test(baseCheck.tool)) continue;
      const after = m.index + m[0].length;
      const j = extractFirstJson(norm, after);
      if (j && j.start - after <= 300) {
        const rawBlock = norm.slice(m.index, j.end + 1).trim();
        const normCall = normalizeToolAndArgs(m[1], j.obj.arguments || j.obj.args || j.obj);
        found.push({ index: m.index, spec: { raw: rawBlock, tool: normCall.tool, args: normCall.args, jsonHint: j.jsonText, unclosed: true }, unclosed: true });
        ranges.push([m.index, j.end + 1]);
      }
    }
    const toolJsonRe = /\{[\s\S]{0,120}"tool"\s*:\s*"([a-z_]+)"/gi;
    while ((m = toolJsonRe.exec(norm)) !== null) {
      if (covered(m.index)) continue;
      const j = extractFirstJson(norm, m.index);
      if (!j || j.start !== m.index) continue;
      const res = inferToolFromObj(j.obj, norm, true);
      if (res) { found.push({ index: j.start, spec: { raw: j.jsonText, tool: res.tool, args: res.args, jsonHint: j.jsonText }, unclosed: false }); ranges.push([j.start, j.end + 1]); }
    }
    found.sort((a, b) => a.index - b.index);
    return found;
  }

  function extractCall(codeEl) {
    if (isUser(codeEl)) return null;
    const raw = normText(readNodeTextWithBackticks(codeEl)).trim();
    const boxText = normText(codeEl.closest('code-block, pre')?.innerText || '').toLowerCase();
    const cls = (codeEl.className || '').toLowerCase();
    const msgRoot = codeEl.closest(ASST_SEL) || codeEl.parentElement;
    const pText = normText(readNodeTextWithBackticks(msgRoot));
    const direct = parseCallText(raw, cls.includes('bridge-call') || boxText.includes('bridge-call'), pText);
    if (direct) return direct;
    if (!raw.startsWith('{') || !raw.endsWith('}') || !pText.includes('[MUSE_BRIDGE_CALL')) return null;
    TAG_RE.lastIndex = 0;
    let m;
    while ((m = TAG_RE.exec(pText)) !== null) {
      const baseCheck = normalizeToolAndArgs(m[1], {});
      if (TOOLS_RE.test(baseCheck.tool) && (m[2] || '').includes(raw)) {
        const j = extractFirstJson(raw);
        if (j) {
          const normCall = normalizeToolAndArgs(m[1], j.obj.arguments || j.obj.args || j.obj);
          return { raw: `${normCall.tool}::${raw}`, tool: normCall.tool, args: normCall.args, jsonHint: raw };
        }
      }
    }
    return null;
  }

  async function runBlock(spec, statusEl) {
    const dockSt = document.getElementById('mb-status');
    if (statusEl) statusEl.textContent = 'Đang chạy ' + spec.tool + '...';
    if (dockSt) dockSt.textContent = 'Đang chạy ' + spec.tool + '...';
    try {
      const res = await callBridge(spec.tool, spec.args);
      const compact = JSON.stringify(res.body);
      const trimmed = compact.length > 18000 ? compact.slice(0, 18000) + '...(truncated)' : compact;
      const msg = `[MUSE_BRIDGE_RESULT tool="${spec.tool}" ok=${Boolean(res.body?.ok)}]\n${trimmed}\n[/MUSE_BRIDGE_RESULT]\n(Tiếp tục gọi tool bằng [MUSE_BRIDGE_CALL tool="..."]{...}[/MUSE_BRIDGE_CALL] hoặc khối \`\`\`bridge-call {"tool":"...","arguments":{...}}\`\`\` ở cuối tin nhắn)`;
      const label = (res.body?.ok ? '✔ ' : '✖ ') + spec.tool;
      if (statusEl) statusEl.textContent = label;
      if (dockSt) dockSt.textContent = label;
      sendToChat(msg, getCfg().autoRun);
    } catch (err) {
      if (statusEl) statusEl.textContent = '✖ ' + err.message;
      if (dockSt) dockSt.textContent = '✖ ' + err.message;
    }
  }

  function makeBar(spec, key, anchorNode, getLatest) {
    const bar = document.createElement('div');
    bar.className = 'mb-call-bar';
    bar.dataset.mbKey = key;
    bar.style.cssText = 'display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:6px 0;padding:6px 10px;background:#eff6ff;border:1px solid #bfdbfe;border-radius:8px;font:600 12px system-ui;color:#1e40af';
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = '▶ Chạy trên máy (' + spec.tool + ')';
    btn.style.cssText = 'background:#2563eb;color:#fff;border:none;border-radius:6px;padding:4px 10px;cursor:pointer;font-weight:600';
    const st = document.createElement('span');
    btn.onclick = async () => {
      if (btn.disabled) return;
      btn.disabled = true;
      try { await runBlock(getLatest() || spec, st); }
      finally { btn.disabled = false; }
    };
    bar.append(btn, st);
    bar._mbSpec = spec;
    bar._mbStatus = st;
    const ctx = getMsgCtx(anchorNode);
    const runKey = `${ctx.id}::${key}`;
    if (getCfg().autoRun && ctx.isLatest && !executed.has(runKey)) {
      const waitAndRun = (prevRaw, attempts = 0) => {
        setTimeout(() => {
          if (!bar.isConnected || !getCfg().autoRun) return;
          const cur = getLatest();
          if (!cur) return;
          if (cur.raw !== prevRaw) return waitAndRun(cur.raw, 0);
          if (isAiStreaming() && attempts < 70) return waitAndRun(cur.raw, attempts + 1);
          updateDockQuick();
          const c2 = getMsgCtx(anchorNode);
          const k2 = `${c2.id}::${specKey(cur)}`;
          const isLastOnPage = latestPageCall && specKey(cur) === specKey(latestPageCall.spec);
          if (c2.isLatest && isLastOnPage && !executed.has(k2)) {
            scrollChatToBottom(bar);
            markExec(k2);
            runBlock(cur, st);
          }
        }, 380);
      };
      waitAndRun(spec.raw, 0);
    }
    return bar;
  }

  function findBestAnchor(msgRoot, item) {
    const container = msgRoot.querySelector('.markdown, .model-response-text, .message-content') || msgRoot;
    const needle = (item.spec.jsonHint || '').trim();
    const candidates = Array.from(container.querySelectorAll('p, pre, blockquote, li, div')).filter(
      (n) => !n.classList?.contains('mb-call-bar') && !n.closest('.mb-call-bar')
    );
    const matching = candidates.filter((el) => {
      const t = normText(el.innerText || '');
      return (needle && t.includes(needle)) || t.includes('[MUSE_BRIDGE_CALL');
    });
    return matching.find((n) => !matching.some((other) => other !== n && n.contains(other))) || container;
  }

  function findLatestSpecAcrossPage() {
    const roots = findMsgRoots();
    for (let i = roots.length - 1; i >= 0; i--) {
      const items = extractSpecsFromText(readNodeTextWithBackticks(roots[i]));
      if (items.length) {
        const spec = items[items.length - 1].spec;
        const k = specKey(spec);
        const rootBars = Array.from(roots[i].querySelectorAll('.mb-call-bar')).filter((b) => b.dataset.mbKey === k);
        return { spec, st: rootBars.length ? rootBars[rootBars.length - 1]._mbStatus : null };
      }
    }
    const cleanBlocks = Array.from(document.querySelectorAll('main p, main pre, main blockquote, main code'))
      .filter((el) => !isUser(el) && !el.closest('#mb-dock') && !el.closest('.mb-call-bar'))
      .map((el) => normText(readNodeTextWithBackticks(el)))
      .filter((t) => !t.includes('[MUSE_BRIDGE_RESULT'));
    for (let i = cleanBlocks.length - 1; i >= 0; i--) {
      const items = extractSpecsFromText(cleanBlocks[i]);
      if (items.length) return { spec: items[items.length - 1].spec, st: null };
    }
    const rawBody = normText((document.querySelector('main') || document.body)?.innerText || '')
      .replace(/\[MUSE_BRIDGE_RESULT[\s\S]*?\[\/MUSE_BRIDGE_RESULT\]/gi, '');
    const fallbackItems = extractSpecsFromText(rawBody);
    if (fallbackItems.length) return { spec: fallbackItems[fallbackItems.length - 1].spec, st: null };
    return null;
  }

  function updateDockQuick() {
    const found = findLatestSpecAcrossPage();
    latestPageCall = found;
    const btn = document.getElementById('mb-run-last');
    if (btn) btn.textContent = found ? `▶ Chạy lệnh cuối (${found.spec.tool})` : '▶ Quét & chạy lệnh cuối';
  }

  function scan() {
    const streaming = isAiStreaming();
    const roots = findMsgRoots();
    const latestRoot = roots.length ? roots[roots.length - 1] : null;

    document.querySelectorAll('pre code, code-block code').forEach((el) => {
      const inLatestRoot = Boolean(latestRoot && latestRoot.contains(el));
      if (streaming && inLatestRoot) return;
      const spec = extractCall(el);
      if (!spec || (streaming && spec.unclosed)) return;
      const key = specKey(spec);
      const host = el.closest('code-block, pre') || el;
      const prev = host.previousElementSibling;
      if (prev && prev.classList?.contains('mb-call-bar') && prev.dataset.mbKey === key) return;
      if (prev && prev.classList?.contains('mb-call-bar')) prev.remove();
      const bar = makeBar(spec, key, host, () => extractCall(el));
      host.before(bar);
      if (inLatestRoot && lastScrolledKey !== `${getMsgCtx(bar).id}::${key}`) {
        lastScrolledKey = `${getMsgCtx(bar).id}::${key}`;
        scrollChatToBottom(bar);
      }
    });
    roots.forEach((msgRoot) => {
      const isLatest = msgRoot === latestRoot;
      if (streaming && isLatest) return;
      const items = extractSpecsFromText(readNodeTextWithBackticks(msgRoot));
      if (!items.length) return;
      const domCounts = new Map();
      msgRoot.querySelectorAll('.mb-call-bar').forEach((b) => {
        const k = b.dataset.mbKey || '';
        domCounts.set(k, (domCounts.get(k) || 0) + 1);
      });
      const seenCounts = new Map();
      for (const item of items) {
        if (streaming && item.unclosed) continue;
        const key = specKey(item.spec);
        const nth = (seenCounts.get(key) || 0) + 1;
        seenCounts.set(key, nth);
        if ((domCounts.get(key) || 0) >= nth) continue;
        const anchor = findBestAnchor(msgRoot, item);
        const bar = makeBar(item.spec, key, anchor, () => item.spec);
        if (anchor && anchor !== msgRoot && anchor.parentElement) anchor.before(bar);
        else anchor.prepend(bar);
        domCounts.set(key, (domCounts.get(key) || 0) + 1);
        if (isLatest && lastScrolledKey !== `${getMsgCtx(bar).id}::${key}`) {
          lastScrolledKey = `${getMsgCtx(bar).id}::${key}`;
          scrollChatToBottom(bar);
        }
      }
    });
    if (!streaming) {
      document.querySelectorAll('p, pre, blockquote').forEach((el) => {
        if (isUser(el) || el.closest('.mb-call-bar')) return;
        const t = normText(readNodeTextWithBackticks(el));
        if (!t.includes('[MUSE_BRIDGE_CALL') || el.querySelector('p, pre, blockquote')) return;
        const items = extractSpecsFromText(t);
        if (!items.length) return;
        const key = specKey(items[0].spec);
        const prev = el.previousElementSibling;
        if (prev && prev.classList?.contains('mb-call-bar') && prev.dataset.mbKey === key) return;
        const outer = el.closest(ASST_SEL);
        if (outer && Array.from(outer.querySelectorAll('.mb-call-bar')).some((b) => b.dataset.mbKey === key)) return;
        el.before(makeBar(items[0].spec, key, el, () => items[0].spec));
      });
    }
    updateDockQuick();
  }

  function mountPanel() {
    if (document.getElementById('mb-dock') || !document.body) return;
    const cfg = getCfg();
    const dock = document.createElement('div');
    dock.id = 'mb-dock';
    dock.style.cssText = 'position:fixed;right:14px;bottom:14px;z-index:99999;background:#fff;color:#0f172a;border:1px solid #cbd5e1;border-radius:12px;padding:10px 12px;box-shadow:0 8px 24px rgba(15,23,42,.12);font:12px system-ui;width:270px';
    dock.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px"><b>🔌 Muse Bridge <span style="color:#64748b;font-weight:500">v0.6.2</span></b><label style="cursor:pointer"><input id="mb-auto" type="checkbox"> Auto-Run</label></div>
      <input id="mb-url" placeholder="Bridge URL" style="width:100%;box-sizing:border-box;padding:5px;margin-bottom:5px;border:1px solid #cbd5e1;border-radius:6px">
      <input id="mb-tok" type="password" placeholder="MUSE_BRIDGE_TOKEN" style="width:100%;box-sizing:border-box;padding:5px;margin-bottom:6px;border:1px solid #cbd5e1;border-radius:6px">
      <button id="mb-run-last" style="width:100%;background:#16a34a;color:#fff;border:none;border-radius:6px;padding:6px;margin-bottom:5px;font-weight:600;cursor:pointer">▶ Quét &amp; chạy lệnh cuối</button>
      <button id="mb-save" style="width:100%;background:#2563eb;color:#fff;border:none;border-radius:6px;padding:6px;font-weight:600;cursor:pointer">Lưu cấu hình Bridge</button>
      <div id="mb-status" style="color:#64748b;font-size:11px;margin-top:4px"></div>`;
    document.body.appendChild(dock);
    dock.querySelector('#mb-url').value = cfg.url;
    dock.querySelector('#mb-tok').value = cfg.token;
    dock.querySelector('#mb-auto').checked = Boolean(cfg.autoRun);
    dock.querySelector('#mb-run-last').onclick = () => {
      scan();
      if (!latestPageCall) {
        dock.querySelector('#mb-status').textContent = 'Chưa thấy lệnh [MUSE_BRIDGE_CALL] trong trang.';
        return;
      }
      runBlock(latestPageCall.spec, latestPageCall.st);
    };
    dock.querySelector('#mb-save').onclick = () => {
      GM_setValue('mb_url', dock.querySelector('#mb-url').value.trim());
      GM_setValue('mb_token', dock.querySelector('#mb-tok').value.trim());
      GM_setValue('mb_auto', dock.querySelector('#mb-auto').checked);
      dock.querySelector('#mb-save').textContent = '✔ Đã lưu!';
      setTimeout(() => (dock.querySelector('#mb-save').textContent = 'Lưu cấu hình Bridge'), 1500);
    };
  }

  mountPanel();
  scan();
  const obs = new MutationObserver(() => {
    mountPanel();
    if (!scanTimer) {
      scanTimer = setTimeout(() => { scanTimer = null; scan(); }, 150);
    }
  });
  obs.observe(document.documentElement, { childList: true, subtree: true });
  setInterval(() => { mountPanel(); scan(); }, 1000);
})();

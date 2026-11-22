"""Test-First (TDD RED -> GREEN) cho Vòng 2 Audit & Review (20 Bugs + 20 Improvements)."""
from __future__ import annotations

import base64
import json
import os
import subprocess
from pathlib import Path

import pytest
from starlette.testclient import TestClient

import app.admin_atoms.sandbox_and_backups as sb_admin_mod
import app.admin_atoms.users_admin as users_admin_mod
import app.auth as auth_mod
import app.config as cfg_mod
import app.main as main_mod
import app.sandbox as sb_mod
from app.auth import BridgeAuthGuard
from app.config import BASE_DIR, BridgeSettings, load_dotenv_file
from app.main import (
    repo_commit,
    repo_push,
    repo_read_binary,
    repo_replace,
    repo_restore,
    repo_write,
    repo_write_binary,
)
from app.sandbox import PathSandbox


def test_r2_js_clients_syntax_18_tools_xss_timeout_and_url_validation() -> None:
    files = [
        BASE_DIR / "browser-bridge" / "content.js",
        BASE_DIR / "browser-bridge" / "background.js",
        BASE_DIR / "browser-bridge" / "popup.js",
        BASE_DIR / "app" / "static" / "muse-bridge.user.js",
    ]
    for f in files:
        chk = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True, timeout=15)
        assert chk.returncode == 0, f"{f.name}: {chk.stderr}"

    # Verify both content.js and muse-bridge.user.js support all 18 tools + aliases + repo_read offset/limit
    node_script = r"""
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');

function checkClient(filePath, isUserscript) {
  const src = fs.readFileSync(filePath, 'utf8');
  const start = src.indexOf('const TOOLS_RE =');
  const end = src.indexOf('const TURN_SEL =');
  assert.ok(start >= 0 && end > start, 'Missing TOOLS_RE..TURN_SEL block in ' + filePath);
  const snippet = src.slice(start, end) + '\nmodule.exports = { TOOLS_RE, normalizeToolAndArgs };';
  const mod = { exports: {} };
  vm.runInNewContext(snippet, { module: mod, exports: mod.exports });
  const { TOOLS_RE, normalizeToolAndArgs } = mod.exports;

  const all18 = [
    'repo_list', 'repo_read', 'repo_grep', 'repo_status', 'repo_diff',
    'repo_write', 'repo_replace', 'repo_patch', 'repo_test',
    'repo_delete', 'repo_commit', 'repo_push', 'repo_move', 'repo_restore',
    'repo_read_many', 'repo_write_many', 'repo_read_binary', 'repo_write_binary',
  ];
  for (const t of all18) {
    assert.ok(TOOLS_RE.test(t), filePath + ' missing tool in TOOLS_RE: ' + t);
  }
  const pairs = [
    ['delete_file', 'repo_delete'],
    ['git_commit', 'repo_commit'],
    ['git_push', 'repo_push'],
    ['rename', 'repo_move'],
    ['undelete', 'repo_restore'],
    ['read_many', 'repo_read_many'],
    ['write_many', 'repo_write_many'],
    ['read_binary', 'repo_read_binary'],
    ['upload', 'repo_write_binary'],
  ];
  for (const [alias, canon] of pairs) {
    const out = normalizeToolAndArgs(alias, { file_path: '@demo/a.txt' });
    assert.equal(out.tool, canon, filePath + ' alias failed: ' + alias);
    assert.ok(TOOLS_RE.test(out.tool), 'Normalized tool rejected: ' + out.tool);
  }
  const rd = normalizeToolAndArgs('repo_read', { file_path: '@demo/a.py', start_line: 10, end_line: 15 });
  const rdArgs = rd.arguments || rd.args;
  assert.equal(rdArgs.offset, 10, filePath + ' start_line should map to offset');
  assert.equal(rdArgs.limit, 6, filePath + ' end_line should compute limit');
}

checkClient(process.argv[1], false);
checkClient(process.argv[2], true);
console.log('JS_18_TOOLS_OK');
"""
    res = subprocess.run(
        ["node", "-e", node_script, str(files[0]), str(files[3])],
        capture_output=True, text=True, encoding="utf-8", timeout=15,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert "JS_18_TOOLS_OK" in res.stdout

    userscript_src = files[3].read_text(encoding="utf-8")
    assert 'value="${cfg.url}"' not in userscript_src
    assert 'value="${cfg.token}"' not in userscript_src
    assert "ontimeout" in userscript_src and "onabort" in userscript_src

    bg_src = files[1].read_text(encoding="utf-8")
    assert "AbortController" in bg_src
    assert "https:" in bg_src and "http:" in bg_src

    popup_src = files[2].read_text(encoding="utf-8")
    assert "chrome.runtime.lastError" in popup_src


def test_r2_config_bom_export_quotes_blank_token_and_port_clamp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_p = tmp_path / ".env"
    env_p.write_bytes(
        "\ufeffexport MUSE_BRIDGE_TOKEN=tok-from-bom-env\nINNER_Q=\"a'b\"\nUNMATCHED=foo'bar\n".encode("utf-8")
    )
    monkeypatch.delenv("MUSE_BRIDGE_TOKEN", raising=False)
    monkeypatch.delenv("INNER_Q", raising=False)
    monkeypatch.delenv("UNMATCHED", raising=False)
    loaded = load_dotenv_file(env_p)
    assert loaded["MUSE_BRIDGE_TOKEN"] == "tok-from-bom-env"
    assert loaded["INNER_Q"] == "a'b"
    assert loaded["UNMATCHED"] == "foo'bar"

    cfg_p = tmp_path / "config.json"
    cfg_p.write_bytes(json.dumps({"token": "   ", "port": 99999}).encode("utf-8-sig"))
    cfg = BridgeSettings.load(config_path=cfg_p, env_path=env_p)
    assert cfg.token == "tok-from-bom-env"
    assert 1 <= cfg.port <= 65535


def test_r2_binary_move_write_git_tools_validation_and_audits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "code"
    repo = root / "demo"
    logs_dir = tmp_path / "logs"
    repo.mkdir(parents=True)
    (logs_dir / "backups").mkdir(parents=True)
    (logs_dir / "trash").mkdir(parents=True)

    subprocess.run(["git", "init", "--template="], cwd=repo, check=True, capture_output=True)
    (repo / "sample.txt").write_text("line1\n", encoding="utf-8")

    cfg = BridgeSettings(
        read_roots=[str(root)],
        write_roots=[str(repo)],
        default_profile="demo",
        profiles=[{"id": "demo", "name": "Demo", "path": str(repo), "mode": "rwd", "enabled": True, "is_default": True}],
        logs_dir=logs_dir,
        token="r2-tok",
    )
    monkeypatch.setattr(sb_mod, "sandbox", PathSandbox(cfg))
    monkeypatch.setattr(auth_mod, "auth_guard", BridgeAuthGuard(cfg))

    # binary_tools: expected_sha256 on non-existent file -> sha256_mismatch + audit
    b64 = base64.b64encode(b"abc").decode("ascii")
    with pytest.raises(ValueError, match="sha256_mismatch"):
        repo_write_binary("@demo/new.bin", b64, expected_sha256="a" * 64)

    # binary_tools: negative offset -> invalid_offset; overwrite records sha256_before
    w1 = repo_write_binary("@demo/b.bin", b64)
    with pytest.raises(ValueError, match="invalid_offset"):
        repo_read_binary("@demo/b.bin", offset=-1)
    repo_write_binary("@demo/b.bin", base64.b64encode(b"def").decode("ascii"), expected_sha256=w1["sha256"])
    audit_recs = [json.loads(ln) for ln in (logs_dir / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
    assert any(r["tool"] == "repo_write_binary" and r["status"] == "ok" and r["sha256_before"] == w1["sha256"] for r in audit_recs)

    # move_tools.repo_restore: reject invalid trash_name (colon, trailing dot, symlink)
    for bad_name in ("bad:name", "name.", "name ", "a\x00b"):
        with pytest.raises(ValueError, match="invalid_trash_name"):
            repo_restore(bad_name, "@demo/out.txt")

    link_entry = logs_dir / "trash" / "sym_trash.txt"
    try:
        os.symlink(repo / "sample.txt", link_entry)
    except OSError:
        pass
    if link_entry.is_symlink():
        with pytest.raises(ValueError, match="symlink_escape"):
            repo_restore("sym_trash.txt", "@demo/restored_sym.txt")

    # write_tools: repo_write non-string content, repo_replace bad edits
    with pytest.raises(ValueError, match="invalid_argument"):
        repo_write("@demo/bad.txt", 12345)  # type: ignore[arg-type]
    meta = repo_replace("@demo/sample.txt", expected_sha256=sb_mod.sandbox.compute_file_meta(repo / "sample.txt")["sha256"], old="line1", new="line2")
    with pytest.raises(ValueError, match="invalid_edit"):
        repo_replace("@demo/sample.txt", expected_sha256=meta["new_sha256"], edits=["not-a-dict"])  # type: ignore[list-item]
    with pytest.raises(ValueError, match="invalid_edit"):
        repo_replace("@demo/sample.txt", expected_sha256=meta["new_sha256"], edits=[{"old": "line2", "new": "x", "count": "bad"}])

    # git_write_tools: audit on failed push
    with pytest.raises(ValueError, match="git_error"):
        repo_push(repo="demo", remote="nonexistent_remote", branch="main")
    audit_recs = [json.loads(ln) for ln in (logs_dir / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
    assert any(r["tool"] == "repo_push" and r["status"] in ("error", "failed") for r in audit_recs)
    assert repo_commit is not None


def test_r2_admin_rest_bool_parsing_error_code_retry_after_binary_preview_and_ui(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "code"
    repo = root / "alpha"
    logs_dir = tmp_path / "logs"
    repo.mkdir(parents=True)
    (logs_dir / "backups").mkdir(parents=True)
    (repo / "demo.py").write_text("hello = 1\n", encoding="utf-8")
    (repo / ".env").write_text("SECRET=topsecret\n", encoding="utf-8")
    (logs_dir / "backups" / "20261122_000001_bin.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\xff")

    cfg = BridgeSettings(
        read_roots=[str(root)],
        write_roots=[str(repo)],
        default_profile="alpha",
        profiles=[{"id": "alpha", "name": "Alpha", "path": str(repo), "mode": "rw", "enabled": True, "is_default": True}],
        logs_dir=logs_dir,
        rate_limit_per_minute=3,
        token="r2-admin-tok",
    )
    monkeypatch.setattr(cfg_mod, "settings", cfg)
    monkeypatch.setattr(sb_mod, "sandbox", PathSandbox(cfg))
    monkeypatch.setattr(auth_mod, "auth_guard", BridgeAuthGuard(cfg))
    monkeypatch.setattr(sb_admin_mod, "DEFAULT_CONFIG_PATH", tmp_path / "config.json", raising=False)

    funnel_calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs):
        funnel_calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "ok", "")

    monkeypatch.setattr(subprocess, "run", fake_run)

    # Preview binary backup safely
    prev = sb_admin_mod.list_and_preview_backups("20261122_000001_bin.png")
    assert prev["preview"]["is_binary"] is True

    # update_user rejects blank name
    created = users_admin_mod.create_user({"name": "Tester", "role": "guest", "allowed_profiles": ["alpha"]})
    with pytest.raises(ValueError, match="invalid_user"):
        users_admin_mod.update_user(created["user"]["id"], {"name": "   "})

    headers = {"Authorization": "Bearer r2-admin-tok"}
    with TestClient(main_mod.app, base_url="http://127.0.0.1:8931") as client:
        # "false" string must disable funnel (not bool("false") == True!)
        rf = client.post("/ui/api/funnel", headers=headers, json={"target": "mcp", "enable": "false"})
        assert rf.status_code == 200
        assert rf.json()["enabled"] is False
        assert any("off" in c for c in funnel_calls)

        # repo_read_many accepts string path alias -> wraps in list
        rm = client.post("/ui/api/tools/repo_read_many", headers=headers, json={"path": "@alpha/demo.py"})
        assert rm.status_code == 200
        assert rm.json()["result"]["succeeded"] == 1

        # Error includes error_code
        rerr = client.post("/ui/api/tools/repo_read", headers=headers, json={"path": "@alpha/.env"})
        assert rerr.status_code == 400
        assert rerr.json().get("error_code") == "denied_path"

        # Exceed rate limit (2 req/min) -> 429 with Retry-After header
        r429 = client.get("/ui/api/state", headers=headers)
        assert r429.status_code == 429
        assert r429.headers.get("retry-after") is not None

    html = (BASE_DIR / "app" / "static" / "index.html").read_text(encoding="utf-8")
    assert "l.user" in html
    assert '<option>error</option>' in html or 'value="error"' in html


def test_r2_scripts_arch_guard_cmd_and_tray_program_cs() -> None:
    guard_src = (BASE_DIR / "scripts" / "check_atomic_arch.py").read_text(encoding="utf-8")
    for t in ("repo_delete", "repo_commit", "repo_push", "repo_move", "repo_restore",
              "repo_read_many", "repo_write_many", "repo_read_binary", "repo_write_binary"):
        assert t in guard_src, f"check_atomic_arch.py missing tool: {t}"

    for cmd_name in ("start.cmd", "start-bg.cmd", "stop-and-revoke.cmd"):
        txt = (BASE_DIR / cmd_name).read_text(encoding="utf-8")
        assert "%~dp0" in txt, f"{cmd_name} should use %~dp0 instead of hardcoded path"
        assert "D:\\Code\\muse-bridge" not in txt, f"{cmd_name} still hardcodes path"

    stop_txt = (BASE_DIR / "stop-and-revoke.cmd").read_text(encoding="utf-8")
    assert "--set-path /ui off" in stop_txt

    cs_txt = (BASE_DIR / "src_tray" / "Program.cs").read_text(encoding="utf-8")
    assert "D:/Code/muse-bridge/.env" not in cs_txt
    assert "Mutex" in cs_txt
    assert '"/mcp", "/ui"' in cs_txt and "--set-path " in cs_txt
    assert "config.json" in cs_txt
    assert "63" in cs_txt

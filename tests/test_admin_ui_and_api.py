"""Test-First (TDD) cho Web UI (/ui) và Admin API (v0.2.0)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from starlette.testclient import TestClient

import app.admin_atoms.domain_and_funnel as domain_mod
import app.admin_atoms.sandbox_and_backups as sb_admin_mod
import app.auth as auth_mod
import app.config as cfg_mod
import app.main as main_mod
import app.sandbox as sb_mod
from app.auth import BridgeAuthGuard
from app.config import BridgeSettings
from app.sandbox import PathSandbox


@pytest.fixture
def admin_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[TestClient, dict[str, str], Path, Path]:
    code_root = tmp_path / "code"
    repo_a = code_root / "repo-alpha"
    repo_b = code_root / "repo-beta"
    logs_dir = tmp_path / "logs"
    for d in (repo_a, repo_b, logs_dir / "backups"):
        d.mkdir(parents=True, exist_ok=True)

    target_file = repo_a / "demo.py"
    target_file.write_text("x = 1\n", encoding="utf-8")

    tmp_cfg_path = tmp_path / "config.json"
    tmp_env_path = tmp_path / ".env"
    tmp_env_path.write_text("MUSE_BRIDGE_TOKEN=admin-test-token-123\n", encoding="utf-8")

    orig_hosts = list(main_mod.mcp.settings.transport_security.allowed_hosts)
    cfg = BridgeSettings(
        read_roots=[str(code_root)],
        write_roots=[str(repo_a)],
        denied_repos=[],
        tailscale_domain="nhn-lenovo.tail2f8d1e.ts.net",
        allowed_hosts=list(orig_hosts),
        logs_dir=logs_dir,
        token="admin-test-token-123",
    )

    monkeypatch.setattr(cfg_mod, "settings", cfg)
    monkeypatch.setattr(sb_mod, "sandbox", PathSandbox(cfg))
    monkeypatch.setattr(auth_mod, "auth_guard", BridgeAuthGuard(cfg))
    monkeypatch.setattr(sb_admin_mod, "DEFAULT_CONFIG_PATH", tmp_cfg_path, raising=False)
    monkeypatch.setattr(domain_mod, "DEFAULT_ENV_PATH", tmp_env_path, raising=False)

    # Giả lập tailscale status --json và tailscale funnel status cho test offline
    orig_run = subprocess.run

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if cmd and cmd[0] == "rg":
            return orig_run(cmd, **kwargs)  # type: ignore[arg-type]
        if cmd[:3] == ["tailscale", "status", "--json"]:
            payload = {
                "Self": {
                    "DNSName": "auto-box.tail1234.ts.net.",
                    "TailscaleIPs": ["100.64.0.10", "fd7a:115c::10"],
                },
                "CertDomains": ["auto-box.tail1234.ts.net"],
            }
            return subprocess.CompletedProcess(cmd, 0, json.dumps(payload), "")
        if cmd[:3] == ["tailscale", "funnel", "status"]:
            return subprocess.CompletedProcess(
                cmd,
                0,
                "https://auto-box.tail1234.ts.net (Funnel on)\n|-- / proxy http://127.0.0.1:8788\n|-- /mcp proxy http://127.0.0.1:8931/mcp\n",
                "",
            )
        return subprocess.CompletedProcess(cmd, 0, "Funnel updated", "")

    monkeypatch.setattr(subprocess, "run", fake_run)

    headers = {
        "Authorization": "Bearer admin-test-token-123",
        "Content-Type": "application/json",
    }
    try:
        with TestClient(main_mod.app, base_url="http://127.0.0.1:8931", follow_redirects=False) as client:
            yield client, headers, tmp_path, target_file
    finally:
        main_mod.mcp.settings.transport_security.allowed_hosts[:] = orig_hosts


def test_ui_html_accessible_without_token_and_api_requires_auth(
    admin_client: tuple[TestClient, dict[str, str], Path, Path]
) -> None:
    client, headers, _, _ = admin_client
    r_root = client.get("/")
    assert r_root.status_code in (302, 307)
    assert r_root.headers["location"].endswith("/ui")

    r_ui = client.get("/ui")
    assert r_ui.status_code == 200
    assert (cfg_mod.BASE_DIR / "app" / "static" / "index.html").is_file()
    assert "--bg: #f8fafc" in r_ui.text
    assert "Muse Bridge" in r_ui.text
    assert "v0.4.0" in r_ui.text
    assert '<body data-local-token="admin-test-token-123">' in r_ui.text
    assert r_ui.headers.get("access-control-allow-origin") is None
    for tab in ("connect", "repos", "logs", "backups"):
        assert f'data-tab="{tab}"' in r_ui.text
    assert "Tailscale" in r_ui.text

    # Qua Funnel / Host từ xa hoặc có X-Forwarded-For tuyệt đối không nhúng token vào HTML
    r_remote_host = client.get("/ui", headers={"Host": "nhn-lenovo.tail2f8d1e.ts.net"}).text
    r_xff = client.get("/ui", headers={"X-Forwarded-For": "203.0.113.5"}).text
    assert '<body data-local-token="' not in r_remote_host and "admin-test-token-123" not in r_remote_host
    assert '<body data-local-token="' not in r_xff and "admin-test-token-123" not in r_xff

    r_fav = client.get("/favicon.ico")
    assert r_fav.status_code == 204

    r_unauth = client.get("/ui/api/state")
    assert r_unauth.status_code == 401

    r_state = client.get("/ui/api/state", headers=headers)
    assert r_state.status_code == 200

    # Dán cả dòng MUSE_BRIDGE_TOKEN=... từ .env vẫn xác thực thành công
    r_env_line = client.get(
        "/ui/api/state",
        headers={"Authorization": "Bearer MUSE_BRIDGE_TOKEN=admin-test-token-123"},
    )
    assert r_env_line.status_code == 200
    data = r_state.json()
    assert data["version"] == cfg_mod.VERSION
    assert any(r["name"] == "repo-alpha" and r["in_write"] for r in data["discovered_repos"])


def test_domain_live_update_and_auto_detect_unblocks_new_host(
    admin_client: tuple[TestClient, dict[str, str], Path, Path]
) -> None:
    client, headers, tmp_path, _ = admin_client

    # Cập nhật domain thủ công -> mở khóa ngay cho /mcp mà không cần restart
    r_upd = client.post(
        "/ui/api/domain",
        headers=headers,
        json={"domain": "custom-box.tail9999.ts.net"},
    )
    assert r_upd.status_code == 200
    assert r_upd.json()["tailscale_domain"] == "custom-box.tail9999.ts.net"
    assert "custom-box.tail9999.ts.net" in r_upd.json()["allowed_hosts"]

    saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert saved["tailscale_domain"] == "custom-box.tail9999.ts.net"

    r_mcp = client.post(
        "/mcp",
        headers={
            **headers,
            "Accept": "application/json, text/event-stream",
            "Host": "custom-box.tail9999.ts.net",
        },
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
    )
    assert r_mcp.status_code == 200

    # Auto-detect domain từ tailscale status --json
    r_auto = client.post(
        "/ui/api/domain",
        headers=headers,
        json={"auto_detect": True},
    )
    assert r_auto.status_code == 200
    assert r_auto.json()["tailscale_domain"] == "auto-box.tail1234.ts.net"
    assert "100.64.0.10:*" in r_auto.json()["allowed_hosts"]


def test_sandbox_update_audit_unlock_backup_restore_and_token_rotate(
    admin_client: tuple[TestClient, dict[str, str], Path, Path]
) -> None:
    client, headers, tmp_path, target_file = admin_client
    code_root = tmp_path / "code"
    repo_b = code_root / "repo-beta"

    # 1. Cập nhật Sandbox (thêm repo-beta vào denied_repos, đổi rate limit)
    r_sb = client.post(
        "/ui/api/sandbox",
        headers=headers,
        json={
            "read_roots": [str(code_root)],
            "write_roots": [str(code_root / "repo-alpha")],
            "denied_repos": [str(repo_b)],
            "rate_limit_per_minute": 120,
        },
    )
    assert r_sb.status_code == 200
    assert r_sb.json()["rate_limit_per_minute"] == 120
    assert len(sb_mod.sandbox.settings.denied_repos) == 1

    # 2. Tạo backup và ghi đè file qua sandbox, sau đó preview và restore lại
    meta_before = sb_mod.sandbox.compute_file_meta(target_file)
    sb_mod.sandbox.atomic_write_text(
        target_file, "x = 999\n", expected_sha256=meta_before["sha256"], create_backup=True
    )
    assert target_file.read_text(encoding="utf-8") == "x = 999\n"

    r_bks = client.get("/ui/api/backups", headers=headers)
    assert r_bks.status_code == 200
    backups = r_bks.json()["backups"]
    assert len(backups) >= 1
    bk_name = backups[0]["name"]

    r_prev = client.get(f"/ui/api/backups?preview={bk_name}", headers=headers)
    assert r_prev.status_code == 200
    assert "x = 1" in r_prev.json()["preview"]["content"]

    r_rest = client.post(
        "/ui/api/backups/restore",
        headers=headers,
        json={"backup_name": bk_name, "target_path": str(target_file)},
    )
    assert r_rest.status_code == 200
    assert target_file.read_text(encoding="utf-8") == "x = 1\n"

    # 3. Khoá IP thử nghiệm -> kiểm tra logs API -> mở khoá IP
    for _ in range(5):
        auth_mod.auth_guard.record_auth_failure("198.51.100.88")
    r_logs = client.get("/ui/api/logs", headers=headers)
    assert r_logs.status_code == 200
    assert any(item["ip"] == "198.51.100.88" for item in r_logs.json()["locked_ips"])

    r_unlock = client.post("/ui/api/unlock-ip", headers=headers, json={"ip": "198.51.100.88"})
    assert r_unlock.status_code == 200
    assert auth_mod.auth_guard.is_ip_locked("198.51.100.88") is False

    # 4. Xoay token mới & Funnel / Kill switch
    r_funnel = client.post("/ui/api/funnel", headers=headers, json={"target": "ui", "enable": True})
    assert r_funnel.status_code == 200

    r_rot = client.post("/ui/api/token/rotate", headers=headers, json={})
    assert r_rot.status_code == 200
    new_tok = r_rot.json()["token"]
    assert len(new_tok) == 64
    assert new_tok in (tmp_path / ".env").read_text(encoding="utf-8")
    assert client.get("/ui/api/state", headers=headers).status_code == 401
    assert client.get(
        "/ui/api/state", headers={"Authorization": f"Bearer {new_tok}"}
    ).status_code == 200


def test_multi_profile_routing_pause_resume_and_folder_browser(
    admin_client: tuple[TestClient, dict[str, str], Path, Path]
) -> None:
    from app.main import repo_list, repo_read, repo_status, repo_write

    client, headers, tmp_path, _ = admin_client
    extra_dir = tmp_path / "custom_project"
    extra_dir.mkdir(parents=True, exist_ok=True)
    (extra_dir / "note.txt").write_text("from custom profile\n", encoding="utf-8")

    # 1. Tạo profile mới cho thư mục bên ngoài read_roots ban đầu & đặt mặc định
    r_add = client.post(
        "/ui/api/profiles",
        headers=headers,
        json={
            "id": "custom-app",
            "name": "Custom App",
            "path": str(extra_dir),
            "mode": "rw",
            "is_default": True,
            "description": "Custom target folder",
        },
    )
    assert r_add.status_code == 200
    assert r_add.json()["default_profile"] == "custom-app"

    # 2. Agent tự khám phá profiles qua repo_list("@profiles") & gọi qua @alias hoặc relative path
    prof_list = repo_list("@profiles")
    assert prof_list["default_profile"] == "custom-app"
    assert any(p["id"] == "custom-app" for p in prof_list["profiles"])

    r_alias = repo_read("@custom-app/note.txt")
    assert "from custom profile" in r_alias["content"]
    r_rel = repo_read("note.txt")
    assert "from custom profile" in r_rel["content"]
    w_alias = repo_write("@custom-app/created.txt", "hello multi\n")
    assert w_alias["created"] is True

    # 3. Tạm dừng (Pause) profile -> chặn tức thì với [profile_paused]
    r_pause = client.post(
        "/ui/api/profiles/toggle",
        headers=headers,
        json={"id": "custom-app", "enabled": False},
    )
    assert r_pause.status_code == 200
    with pytest.raises(ValueError) as exc_paused:
        repo_read("@custom-app/note.txt")
    assert "profile_paused" in str(exc_paused.value)
    with pytest.raises(ValueError) as exc_paused_abs:
        repo_read(str(extra_dir / "note.txt"))
    assert "profile_paused" in str(exc_paused_abs.value)

    # 4. Tiếp tục (Resume) profile -> gọi lại bình thường
    r_res = client.post(
        "/ui/api/profiles/toggle",
        headers=headers,
        json={"id": "custom-app", "enabled": True},
    )
    assert r_res.status_code == 200
    assert "from custom profile" in repo_read("@custom-app/note.txt")["content"]
    st_res = repo_status(repo="default")
    assert st_res["default_profile"] == "custom-app"

    # 5. API duyệt thư mục ổ đĩa cho Folder Browser UI
    r_br = client.get(f"/ui/api/browse?path={tmp_path.as_posix()}", headers=headers)
    assert r_br.status_code == 200
    assert any(d["name"] == "custom_project" for d in r_br.json()["dirs"])

    # 6. Xoá profile custom-app
    r_del = client.post("/ui/api/profiles/delete", headers=headers, json={"id": "custom-app"})
    assert r_del.status_code == 200
    assert all(p["id"] != "custom-app" for p in r_del.json()["profiles"])


@pytest.mark.parametrize("mode", ["gemini", "mcp", "openapi"])
def test_prompt_endpoint_derives_from_skill_md_single_source(
    admin_client: tuple[TestClient, dict[str, str], Path, Path], mode: str
) -> None:
    client, headers, tmp_path, _ = admin_client
    extra_dir = tmp_path / "code" / "repo-alpha"
    extra_dir.mkdir(parents=True, exist_ok=True)
    client.post(
        "/ui/api/profiles",
        headers=headers,
        json={"id": "alpha", "name": "Alpha", "path": str(extra_dir), "mode": "rw", "is_default": True},
    )
    r = client.get("/ui/api/prompt", params={"mode": mode}, headers=headers)
    assert r.status_code == 200
    content = r.json()["content"]
    # Nguồn duy nhất: nội dung onboarding phải đến từ docs/AGENT-SKILL.md (Kịch bản 3)
    assert "Kịch bản 3" in content
    assert "HƯỚNG DẪN TẠO USER & PROFILE" not in content  # chuỗi hardcode JS cũ đã xoá
    assert "Trạng Thái Live Trên Máy Hiện Tại" in content
    assert "@alpha" in content  # profile live của fixture, lọc theo scope
    assert "admin-test-token-123" not in content  # credential không lọt prompt
    assert "repo_list" in content
    if mode == "gemini":
        assert "```bridge-call" in content
        assert content.rstrip().endswith("```")
        assert "CUỐI tin nhắn" in content
    elif mode == "mcp":
        assert "/mcp" in content and "2025-06-18" in content
    else:
        assert "openapi.json" in content and "/ui/api/tools" in content


def test_prompt_endpoint_rejects_unknown_mode_and_requires_auth(
    admin_client: tuple[TestClient, dict[str, str], Path, Path]
) -> None:
    client, headers, _, _ = admin_client
    assert client.get("/ui/api/prompt").status_code == 401
    r = client.get("/ui/api/prompt", params={"mode": "bogus"}, headers=headers)
    assert r.status_code == 400
    assert "invalid_prompt_mode" in r.json()["error"]


def test_ui_prompt_filled_from_endpoint_and_not_hardcoded() -> None:
    html = (cfg_mod.BASE_DIR / "app" / "static" / "index.html").read_text(encoding="utf-8")
    # Hồi quy một nguồn: text hướng dẫn không được hardcode trong JS của index.html
    assert "HƯỚNG DẪN TẠO USER & PROFILE" not in html
    assert "allowed_profiles là membership" not in html
    script = r"""
const { readFileSync } = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const html = readFileSync(0, 'utf8');
const elements = new Map();
const $ = id => {
  if (!elements.has(id)) elements.set(id, { value: '', innerHTML: '', className: '' });
  return elements.get(id);
};
let fetches = 0;
const context = vm.createContext({
  $, AGENT_MODE: 'gemini', STATE: { default_profile: 'demo-app' },
  api: async path => {
    fetches += 1;
    assert.ok(path.startsWith('/ui/api/prompt?mode='), 'unexpected path: ' + path);
    if (fetches === 1) {
      assert.ok(path.endsWith('gemini'), 'lượt đầu phải nạp mode hiện tại');
      return { mode: 'gemini', content: 'PROMPT_FROM_SERVER_V1' };
    }
    throw new Error('HTTP 500');
  },
});
vm.runInContext(html.slice(html.indexOf('const PROMPT_CACHE'), html.indexOf('function renderProfiles(')), context);
(async () => {
  await vm.runInContext('renderAgentGuide()', context);
  assert.equal($('agentGuide').value, 'PROMPT_FROM_SERVER_V1');
  await vm.runInContext('renderAgentGuide()', context);
  assert.equal(fetches, 1, 'cache phải chặn fetch lặp lại cùng mode');
  vm.runInContext("AGENT_MODE = 'mcp'", context);
  await vm.runInContext('renderAgentGuide()', context);
  assert.ok($('agentGuide').value.includes('Copy SKILL.md'), 'lỗi fetch phải dẫn về Copy SKILL.md (Live)');
  console.log('UI_PROMPT_FROM_ENDPOINT_OK');
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    result = subprocess.run(
        ["node", "-e", script],
        input=html,
        capture_output=True, text=True, encoding="utf-8", timeout=15,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "UI_PROMPT_FROM_ENDPOINT_OK" in result.stdout


def test_universal_rest_tools_openapi_and_skill_kit(
    admin_client: tuple[TestClient, dict[str, str], Path, Path]
) -> None:
    client, headers, tmp_path, _ = admin_client

    # 1. CORS & Private Network Access preflight OPTIONS (không cần Bearer token)
    r_opt = client.options(
        "/ui/api/tools",
        headers={
            "Origin": "https://gemini.google.com",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Private-Network": "true",
        },
    )
    assert r_opt.status_code == 204
    assert r_opt.headers.get("access-control-allow-origin") == "*"
    assert r_opt.headers.get("access-control-allow-private-network") == "true"

    # 2. OpenAPI 3.1.0 schema công khai (không đòi token) cho ChatGPT Actions / HTTP Agents
    r_oa = client.get("/ui/api/openapi.json")
    assert r_oa.status_code == 200
    oa = r_oa.json()
    assert oa["openapi"] == "3.1.0"
    assert "/tools/repo_read" in oa["paths"]
    assert "/tools/repo_replace" in oa["paths"]

    # 3. REST Tool Dispatcher: POST /ui/api/tools & POST /ui/api/tools/{tool_name}
    extra_dir = tmp_path / "code" / "repo-alpha"
    client.post(
        "/ui/api/profiles",
        headers=headers,
        json={"id": "alpha", "name": "Alpha", "path": str(extra_dir), "mode": "rw", "is_default": True},
    )
    r_disp = client.post(
        "/ui/api/tools",
        headers=headers,
        json={"tool": "repo_list", "arguments": {"path": "@profiles"}},
    )
    assert r_disp.status_code == 200
    assert r_disp.json()["ok"] is True
    assert r_disp.json()["tool"] == "repo_list"
    assert any(p["id"] == "alpha" for p in r_disp.json()["result"]["profiles"])

    r_direct = client.post(
        "/ui/api/tools/repo_read",
        headers=headers,
        json={"path": "@alpha/demo.py"},
    )
    assert r_direct.status_code == 200
    assert "x = 1" in r_direct.json()["result"]["content"]

    r_alias_disp = client.post(
        "/ui/api/tools",
        headers=headers,
        json={"tool": "repo_search", "arguments": {"path": "@alpha", "query": "x = 1"}},
    )
    assert r_alias_disp.status_code == 200
    assert r_alias_disp.json()["ok"] is True
    assert r_alias_disp.json()["tool"] == "repo_grep"
    assert r_alias_disp.json()["result"]["count"] >= 1

    r_alias_direct = client.post(
        "/ui/api/tools/repo_search",
        headers=headers,
        json={"path": "@alpha", "query": "x = 1"},
    )
    assert r_alias_direct.status_code == 200
    assert r_alias_direct.json()["ok"] is True
    assert r_alias_direct.json()["tool"] == "repo_grep"
    assert r_alias_direct.json()["result"]["count"] >= 1

    r_alias_read = client.post(
        "/ui/api/tools",
        headers=headers,
        json={"tool": "read_file", "arguments": {"file_path": "@alpha/demo.py"}},
    )
    assert r_alias_read.status_code == 200
    assert r_alias_read.json()["tool"] == "repo_read"
    assert "x = 1" in r_alias_read.json()["result"]["content"]

    r_unknown = client.post("/ui/api/tools/not_a_tool", headers=headers, json={})
    assert r_unknown.status_code == 404
    assert r_unknown.json()["ok"] is False

    r_denied = client.post(
        "/ui/api/tools/repo_read",
        headers=headers,
        json={"path": "C:/Users/ngohu/.ssh/id_rsa"},
    )
    assert r_denied.status_code == 400
    assert r_denied.json()["ok"] is False

    # 4. SKILL.md & Tampermonkey Userscript endpoints (yêu cầu auth)
    assert client.get("/ui/api/skill.md").status_code == 401
    r_skill = client.get("/ui/api/skill.md", headers=headers)
    assert r_skill.status_code == 200
    assert "bridge-call" in r_skill.text
    assert "@alpha" in r_skill.text

    r_us = client.get("/ui/api/userscript.user.js", headers=headers)
    assert r_us.status_code == 200
    assert "==UserScript==" in r_us.text
    assert "gemini.google.com" in r_us.text
    assert "MUSE_BRIDGE_CALL" in r_us.text
    assert "MUSE_BRIDGE_CALL" in (cfg_mod.BASE_DIR / "browser-bridge" / "content.js").read_text(encoding="utf-8")

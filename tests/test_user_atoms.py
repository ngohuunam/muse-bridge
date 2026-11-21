"""Test-First (TDD) cho Multi-User & Guest Access (v0.6.0): user_store, users_admin, identity & middleware."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from starlette.testclient import TestClient

import app.admin_atoms.sandbox_and_backups as sb_admin_mod
import app.admin_atoms.users_admin as users_admin_mod
import app.auth as auth_mod
import app.auth_atoms.user_store as user_store_mod
import app.config as cfg_mod
import app.main as main_mod
import app.sandbox as sb_mod
from app.auth import BridgeAuthGuard, CURRENT_USER
from app.config import BridgeSettings
from app.sandbox import PathSandbox

GUEST_TOKEN = "mb_g_" + "a" * 32
USER_TOKEN = "mb_u_" + "b" * 32
OWNER_TOKEN = "owner-env-token-" + "c" * 16


def _make_guard(tmp_path: Path, users: list[dict] | None = None) -> BridgeAuthGuard:
    cfg = BridgeSettings(
        token=OWNER_TOKEN,
        rate_limit_per_minute=60,
        logs_dir=tmp_path / "logs",
        users=users or [],
    )
    return BridgeAuthGuard(cfg)


# ---------------------------------------------------------------- identity


def test_resolve_token_identity_owner_env(tmp_path: Path) -> None:
    guard = _make_guard(tmp_path)
    identity = guard.resolve_token_identity(f"Bearer {OWNER_TOKEN}")
    assert identity["ok"] is True
    assert identity["user"]["id"] == "owner"
    assert identity["user"]["role"] == "admin"
    assert identity["reason"] is None


def test_resolve_token_identity_user_and_unknown(tmp_path: Path) -> None:
    users = [
        {"id": "guest-review", "role": "guest", "token": GUEST_TOKEN,
         "allowed_profiles": ["demo"], "enabled": True, "expires_at": None},
        {"id": "dev", "role": "user", "token": USER_TOKEN,
         "allowed_profiles": [], "enabled": True, "expires_at": None},
    ]
    guard = _make_guard(tmp_path, users)
    guest = guard.resolve_token_identity(f"Bearer {GUEST_TOKEN}")
    assert guest["ok"] is True and guest["user"]["role"] == "guest"
    dev = guard.resolve_token_identity(f"Bearer {USER_TOKEN}")
    assert dev["ok"] is True and dev["user"]["role"] == "user"
    bad = guard.resolve_token_identity("Bearer not-a-token")
    assert bad["ok"] is False and bad["user"] is None


def test_resolve_token_identity_rejects_expired_and_disabled(tmp_path: Path) -> None:
    users = [
        {"id": "expired", "role": "guest", "token": GUEST_TOKEN,
         "allowed_profiles": ["demo"], "enabled": True, "expires_at": "2020-01-01T00:00:00Z"},
        {"id": "paused", "role": "guest", "token": USER_TOKEN,
         "allowed_profiles": ["demo"], "enabled": False, "expires_at": None},
    ]
    guard = _make_guard(tmp_path, users)
    expired = guard.resolve_token_identity(f"Bearer {GUEST_TOKEN}")
    assert expired["ok"] is False and expired["reason"] == "user_expired"
    paused = guard.resolve_token_identity(f"Bearer {USER_TOKEN}")
    assert paused["ok"] is False and paused["reason"] == "user_disabled"


def test_resolve_token_identity_rejects_invalid_expiry(tmp_path: Path) -> None:
    """Fail-closed: expires_at sai định dạng KHÔNG được coi là còn hạn."""
    users = [{"id": "bad-date", "role": "guest", "token": GUEST_TOKEN,
              "allowed_profiles": ["demo"], "enabled": True, "expires_at": "2026-13-45"}]
    guard = _make_guard(tmp_path, users)
    identity = guard.resolve_token_identity(f"Bearer {GUEST_TOKEN}")
    assert identity["ok"] is False
    assert identity["reason"] == "invalid_expires_at"


def test_verify_bearer_token_still_backward_compatible(tmp_path: Path) -> None:
    users = [{"id": "guest-review", "role": "guest", "token": GUEST_TOKEN,
              "allowed_profiles": ["demo"], "enabled": True, "expires_at": None}]
    guard = _make_guard(tmp_path, users)
    assert guard.verify_bearer_token(f"Bearer {OWNER_TOKEN}") is True
    assert guard.verify_bearer_token(f"Bearer {GUEST_TOKEN}") is True
    assert guard.verify_bearer_token("Bearer wrong") is False
    assert guard.verify_bearer_token(None) is False


# ---------------------------------------------------------------- role gate


def _guest() -> dict:
    return {"id": "guest-review", "role": "guest", "allowed_profiles": ["demo"]}


def test_assert_tool_allowed_guest_read_only(tmp_path: Path) -> None:
    guard = _make_guard(tmp_path)
    for tool in ("repo_list", "repo_read", "repo_grep", "repo_read_many", "repo_read_binary"):
        assert guard.assert_tool_allowed(_guest(), tool) is None
    for tool in ("repo_write", "repo_delete", "repo_status", "repo_diff"):
        with pytest.raises(ValueError, match="tool_denied_for_role"):
            guard.assert_tool_allowed(_guest(), tool)


def test_role_limits_host_side_effects(tmp_path: Path) -> None:
    guard = _make_guard(tmp_path)
    user = {"id": "dev", "role": "user", "allowed_profiles": []}
    for tool in ("repo_write", "repo_replace", "repo_write_many", "repo_write_binary"):
        assert guard.assert_tool_allowed(user, tool) is None
    for tool in ("repo_test", "repo_move", "repo_restore", "repo_delete", "repo_commit",
                 "repo_push", "repo_status", "repo_diff", "repo_patch"):
        with pytest.raises(ValueError, match="tool_denied_for_role"):
            guard.assert_tool_allowed(user, tool)
        assert guard.assert_tool_allowed({"role": "admin"}, tool) is None


# ---------------------------------------------------------------- admin paths & rate limit


def test_is_admin_api_path() -> None:
    for path in (
        "/api/admin/state", "/api/admin/logs", "/ui/api/domain", "/ui/api/funnel",
        "/ui/api/sandbox", "/ui/api/profiles", "/ui/api/profiles/toggle", "/ui/api/browse",
        "/ui/api/token/rotate", "/ui/api/kill-switch", "/ui/api/unlock-ip",
        "/ui/api/logs", "/ui/api/backups", "/ui/api/backups/restore",
        "/ui/api/users",
    ):
        assert user_store_mod.is_admin_api_path(path) is True, path
    for path in ("/ui/api/state", "/ui/api/tools", "/ui/api/tools/repo_read",
                 "/ui/api/openapi.json", "/ui/api/skill.md", "/ui/api/userscript.user.js",
                 "/healthz", "/mcp", "/", "/ui"):
        assert user_store_mod.is_admin_api_path(path) is False, path


def test_check_rate_limit_per_user_override(tmp_path: Path) -> None:
    guard = _make_guard(tmp_path)
    t0 = 5000.0
    for i in range(3):
        assert guard.check_rate_limit("guest-review", now=t0 + i, limit=3) is True
    assert guard.check_rate_limit("guest-review", now=t0 + 10, limit=3) is False
    # user khác không bị ảnh hưởng, vẫn dùng limit mặc định của settings
    assert guard.check_rate_limit("owner", now=t0 + 10) is True


def test_normalize_users_schema() -> None:
    cleaned = user_store_mod.normalize_users([
        {"id": "Guest Review", "name": "Guest", "role": "GUEST", "token": "t1",
         "allowed_profiles": "demo", "enabled": 1, "expires_at": ""},
        {"id": "dev-2", "role": "user", "token": "t2", "allowed_profiles": ["a", "a", "b"]},
        None,
        "junk",
        {"role": "guest", "token": "no-id"},
    ])
    assert len(cleaned) == 2
    assert cleaned[0]["id"] == "guest-review"
    assert cleaned[0]["role"] == "guest"
    assert cleaned[0]["allowed_profiles"] == ["demo"]
    assert cleaned[0]["enabled"] is True
    assert cleaned[0]["expires_at"] is None
    assert cleaned[1]["allowed_profiles"] == ["a", "b"]


def test_audit_log_records_user_field(tmp_path: Path) -> None:
    guard = _make_guard(tmp_path)
    guard.log_tool_call(tool="repo_read", status="ok", ip="203.0.113.9", user="guest-review")
    guard.log_auth_event(ip="203.0.113.9", status="auth_failed", reason="invalid_token")
    lines = (guard.settings.logs_dir / "calls.jsonl").read_text(encoding="utf-8").splitlines()
    rec0, rec1 = json.loads(lines[0]), json.loads(lines[1])
    assert rec0["user"] == "guest-review"
    assert rec1["user"] is None


# ---------------------------------------------------------------- users CRUD


@pytest.fixture
def crud_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[BridgeSettings, Path]:
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir(parents=True)
    cfg_path = tmp_path / "config.json"
    cfg = BridgeSettings(
        token=OWNER_TOKEN,
        logs_dir=logs_dir,
        default_profile="demo",
        profiles=[{"id": "demo", "name": "Demo", "path": str(tmp_path / "demo"),
                   "mode": "ro", "enabled": True, "is_default": True, "description": ""}],
        users=[],
    )
    monkeypatch.setattr(cfg_mod, "settings", cfg)
    monkeypatch.setattr(sb_admin_mod, "DEFAULT_CONFIG_PATH", str(cfg_path))
    return cfg, cfg_path


def test_users_admin_crud_roundtrip(crud_env: tuple[BridgeSettings, Path]) -> None:
    cfg, cfg_path = crud_env
    created = users_admin_mod.create_user(
        {"name": "Guest Review", "role": "guest", "allowed_profiles": ["demo"]}
    )
    assert created["created"] is True
    user = created["user"]
    assert user["id"] == "guest-review"
    assert user["token"].startswith("mb_g_")
    assert user["role"] == "guest"
    uid = user["id"]

    disk = json.loads(cfg_path.read_text(encoding="utf-8"))["users"]
    assert disk[0]["token"] == user["token"]

    with pytest.raises(ValueError) as dup:
        users_admin_mod.create_user({"name": "Guest Review", "role": "guest"})
    assert "duplicate_user" in str(dup.value)

    rotated = users_admin_mod.rotate_user_token(uid)
    assert rotated["user"]["token"] != user["token"]
    assert rotated["user"]["token"].startswith("mb_g_")

    updated = users_admin_mod.update_user(uid, {"enabled": False, "expires_at": "2027-01-01T00:00:00Z"})
    assert updated["user"]["enabled"] is False
    assert updated["user"]["expires_at"] == "2027-01-01T00:00:00Z"

    users_admin_mod.create_user({"name": "Dev", "role": "user", "allowed_profiles": []})
    listed = users_admin_mod.list_users()
    assert listed["count"] == 2

    assert users_admin_mod.delete_user(uid)["deleted"] is True
    assert users_admin_mod.list_users()["count"] == 1
    with pytest.raises(ValueError) as missing:
        users_admin_mod.rotate_user_token(uid)
    assert "user_not_found" in str(missing.value)


def test_users_admin_validates_role_and_profiles(crud_env: tuple[BridgeSettings, Path]) -> None:
    with pytest.raises(ValueError) as role_err:
        users_admin_mod.create_user({"name": "X", "role": "admin", "allowed_profiles": []})
    assert "invalid_user" in str(role_err.value)
    with pytest.raises(ValueError) as prof_err:
        users_admin_mod.create_user({"name": "Y", "role": "guest", "allowed_profiles": ["nope"]})
    assert "invalid_user" in str(prof_err.value)
    with pytest.raises(ValueError) as empty_err:
        users_admin_mod.create_user({"name": "Z", "role": "guest", "allowed_profiles": []})
    assert "invalid_user" in str(empty_err.value)


def test_users_admin_rejects_invalid_expires_at(crud_env: tuple[BridgeSettings, Path]) -> None:
    with pytest.raises(ValueError) as create_err:
        users_admin_mod.create_user(
            {"name": "Bad Date", "role": "guest", "allowed_profiles": ["demo"], "expires_at": "abc"}
        )
    assert "invalid_user" in str(create_err.value)
    created = users_admin_mod.create_user({"name": "Ok Date", "role": "guest", "allowed_profiles": ["demo"]})
    with pytest.raises(ValueError) as update_err:
        users_admin_mod.update_user(created["user"]["id"], {"expires_at": "31/12/2026"})
    assert "invalid_user" in str(update_err.value)


# ---------------------------------------------------------------- middleware & REST integration


@pytest.fixture
def user_e2e_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[TestClient, dict[str, str], dict[str, str], Path]:
    root = tmp_path / "code"
    repo = root / "demo"
    logs_dir = tmp_path / "logs"
    repo.mkdir(parents=True)
    (logs_dir / "backups").mkdir(parents=True)
    other = root / "other"
    other.mkdir()
    (other / "notes.txt").write_text("private notes", encoding="utf-8")
    target = repo / "notes.txt"
    target.write_text("hello users\n", encoding="utf-8")

    cfg = BridgeSettings(
        read_roots=[str(root)],
        write_roots=[str(repo)],
        default_profile="demo",
        profiles=[{"id": "demo", "name": "Demo", "path": str(repo),
                   "mode": "rw", "enabled": True, "is_default": True, "description": ""},
                  {"id": "other", "name": "Other", "path": str(other), "mode": "ro"}],
        logs_dir=logs_dir,
        token=OWNER_TOKEN,
        rate_limit_per_minute=60,
        users=[{"id": "guest-review", "name": "Guest", "role": "guest",
                "token": GUEST_TOKEN, "allowed_profiles": ["demo"],
                "enabled": True, "expires_at": None}],
    )
    cfg_path = tmp_path / "config.json"
    monkeypatch.setattr(sb_mod, "sandbox", PathSandbox(cfg))
    monkeypatch.setattr(auth_mod, "auth_guard", BridgeAuthGuard(cfg))
    monkeypatch.setattr(cfg_mod, "settings", cfg)
    monkeypatch.setattr(sb_admin_mod, "DEFAULT_CONFIG_PATH", str(cfg_path))

    admin_headers = {"Authorization": f"Bearer {OWNER_TOKEN}"}
    guest_headers = {"Authorization": f"Bearer {GUEST_TOKEN}"}
    with TestClient(main_mod.app, base_url="http://127.0.0.1:8931") as client:
        yield client, admin_headers, guest_headers, target


def test_middleware_admin_gate_403_for_guest_and_user(
    user_e2e_env: tuple[TestClient, dict[str, str], dict[str, str], Path],
) -> None:
    client, _, guest_headers, _ = user_e2e_env
    res = client.get("/ui/api/logs", headers=guest_headers)
    assert res.status_code == 403
    assert res.json()["error"] == "admin_required"


def test_middleware_state_returns_role_and_filters_guest_payload(
    user_e2e_env: tuple[TestClient, dict[str, str], dict[str, str], Path],
) -> None:
    client, admin_headers, guest_headers, _ = user_e2e_env
    guest_state = client.get("/ui/api/state", headers=guest_headers).json()
    assert guest_state["is_admin"] is False
    assert guest_state["role"] == "guest"
    assert [p["id"] for p in guest_state["profiles"]] == ["demo"]
    assert all("path" not in p for p in guest_state["profiles"])

    admin_state = client.get("/ui/api/state", headers=admin_headers).json()
    assert admin_state["is_admin"] is True
    assert admin_state["role"] == "admin"


def test_guest_rest_read_ok_write_denied_role_gate(
    user_e2e_env: tuple[TestClient, dict[str, str], dict[str, str], Path],
) -> None:
    client, _, guest_headers, target = user_e2e_env
    read_res = client.post(
        "/ui/api/tools",
        json={"tool": "repo_read", "arguments": {"path": "@demo/notes.txt"}},
        headers=guest_headers,
    )
    assert read_res.status_code == 200
    assert read_res.json()["ok"] is True

    write_res = client.post(
        "/ui/api/tools",
        json={"tool": "repo_write", "arguments": {"path": "@demo/notes.txt",
                                                   "content": "hack\n", "expected_sha256": None}},
        headers=guest_headers,
    )
    assert write_res.status_code == 400
    assert "tool_denied_for_role" in write_res.json()["error"]

    outside_res = client.post(
        "/ui/api/tools",
        json={"tool": "repo_read", "arguments": {"path": "@other/notes.txt"}},
        headers=guest_headers,
    )
    assert outside_res.status_code == 400
    assert "profile_not_allowed" in outside_res.json()["error"]


def test_admin_users_rest_crud_with_admin_token_and_guest_forbidden(
    user_e2e_env: tuple[TestClient, dict[str, str], dict[str, str], Path],
) -> None:
    client, admin_headers, guest_headers, _ = user_e2e_env
    created = client.post(
        "/ui/api/users",
        json={"action": "create", "name": "Dev", "role": "user", "allowed_profiles": []},
        headers=admin_headers,
    )
    assert created.status_code == 200
    body = created.json()
    assert body["created"] is True and body["user"]["token"].startswith("mb_u_")

    listed = client.get("/ui/api/users", headers=admin_headers).json()
    assert listed["count"] == 2

    denied = client.get("/ui/api/users", headers=guest_headers)
    assert denied.status_code == 403
    assert denied.json()["error"] == "admin_required"


def test_repo_read_many_blocks_outside_allowlist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Hồi quy: guest bị giới hạn profile không đọc được file ngoài allowlist qua repo_read_many."""
    from app.tool_atoms.batch_tools import repo_read_many

    root = tmp_path / "code"
    demo, other = root / "demo", root / "other"
    logs_dir = tmp_path / "logs"
    (logs_dir / "backups").mkdir(parents=True)
    demo.mkdir(parents=True)
    other.mkdir(parents=True)
    (demo / "ok.txt").write_text("hello demo\n", encoding="utf-8")
    (other / "secret.txt").write_text("TOP SECRET\n", encoding="utf-8")

    cfg = BridgeSettings(
        read_roots=[str(root)], write_roots=[str(demo)], default_profile="demo",
        profiles=[
            {"id": "demo", "name": "Demo", "path": str(demo), "mode": "rw",
             "enabled": True, "is_default": True, "description": ""},
            {"id": "other", "name": "Other", "path": str(other), "mode": "rw",
             "enabled": True, "is_default": False, "description": ""},
        ],
        logs_dir=logs_dir, token=OWNER_TOKEN,
    )
    monkeypatch.setattr(sb_mod, "sandbox", PathSandbox(cfg))
    monkeypatch.setattr(auth_mod, "auth_guard", BridgeAuthGuard(cfg))
    tok = CURRENT_USER.set({"id": "guest-review", "role": "guest", "allowed_profiles": ["demo"]})
    try:
        res = repo_read_many(["@demo/ok.txt", "@other/secret.txt", "other:secret.txt", str(other / "secret.txt"), "other/secret.txt"])
        assert res["results"][0]["ok"] is True
        for bad in res["results"][1:]:
            assert bad["ok"] is False
            assert "profile_not_allowed" in bad["error"]
        assert all("TOP SECRET" not in (r.get("content") or "") for r in res["results"])
    finally:
        CURRENT_USER.reset(tok)


def test_audit_records_guest_user_after_rest_call(
    user_e2e_env: tuple[TestClient, dict[str, str], dict[str, str], Path],
) -> None:
    client, _, guest_headers, _ = user_e2e_env
    client.post(
        "/ui/api/tools",
        json={"tool": "repo_read", "arguments": {"path": "@demo/notes.txt"}},
        headers=guest_headers,
    )
    audit_path = Path(auth_mod.auth_guard.settings.logs_dir) / "calls.jsonl"
    lines = audit_path.read_text(encoding="utf-8").strip().splitlines()
    rec = json.loads(lines[-1])
    assert rec["user"] == "guest-review"



def test_canonical_profile_and_metadata(user_e2e_env):
    client, _, guest, target = user_e2e_env
    cfg = sb_mod.sandbox.settings
    nested = target.parent / "private"
    nested.mkdir()
    (nested / "notes.txt").write_text("private notes", encoding="utf-8")
    cfg.profiles.append({"id": "nested", "name": "Nested", "path": str(nested), "mode": "ro"})
    for path in (str(target.parent.parent / "other" / "notes.txt"), "@demo/private/notes.txt"):
        r = client.post("/ui/api/tools/repo_read", json={"path": path}, headers=guest)
        assert r.status_code == 400 and "profile_not_allowed" in r.json()["error"]
    r = client.post("/ui/api/tools/repo_list", json={"path": "@demo", "depth": 2}, headers=guest)
    assert r.status_code == 200
    result = r.json()["result"]
    assert [p["id"] for p in result["profiles"]] == ["demo"]
    assert all(p["name"] != "private" for p in result["entries"])
    r = client.post("/ui/api/tools/repo_grep", json={"path": "@demo", "pattern": "private notes"}, headers=guest)
    assert r.status_code == 200 and not r.json()["result"]["matches"]
    assert "@nested" not in client.get("/ui/api/skill.md", headers=guest).text
    assert "@nested" not in client.get("/ui/api/openapi.json").text
    assert "@demo" not in client.get("/ui/api/openapi.json").text


def test_empty_guest_scope_and_state_is_read_only(user_e2e_env):
    client, _, guest, target = user_e2e_env
    cfg = sb_mod.sandbox.settings
    cfg.users[0]["allowed_profiles"] = []
    cfg.default_profile = "other"
    cfg.profiles[0]["is_default"] = False
    r = client.get("/ui/api/state", headers=guest)
    assert r.status_code == 200 and r.json()["profiles"] == []
    assert r.json()["default_profile"] is None
    assert cfg.default_profile == "other"
    r = client.post("/ui/api/tools/repo_read", json={"path": str(target)}, headers=guest)
    assert r.status_code == 400 and "profile_not_allowed" in r.json()["error"]


def test_non_admin_cannot_read_internal_storage_or_write_install(user_e2e_env, monkeypatch):
    client, owner, _, target = user_e2e_env
    cfg = sb_mod.sandbox.settings
    monkeypatch.setattr("app.sandbox_atoms.ntfs_and_roots.BASE_DIR", target.parent, raising=False)
    cfg.logs_dir = target.parent / "internal"
    cfg.logs_dir.mkdir()
    (cfg.logs_dir / "snapshot.txt").write_text("internal data", encoding="utf-8")
    created = client.post("/ui/api/users", headers=owner, json={"action": "create", "name": "Scoped dev",
                          "role": "user", "allowed_profiles": ["demo"]})
    headers = {"Authorization": "Bearer " + created.json()["user"]["token"]}
    read = client.post("/ui/api/tools/repo_read", headers=headers, json={"path": "@demo/internal/snapshot.txt"})
    assert read.status_code == 400 and "denied_path" in read.json()["error"]
    write = client.post("/ui/api/tools/repo_write", headers=headers, json={"path": "@demo/new.txt", "content": "test"})
    assert write.status_code == 400 and "denied_path" in write.json()["error"]
    assert not (target.parent / "new.txt").exists()



def test_resolved_link_and_traversal_scope(user_e2e_env, monkeypatch):
    client, _, guest, target = user_e2e_env
    outside = target.parent.parent / "other" / "notes.txt"
    original = Path.resolve
    link = target.parent / "linked.txt"

    def resolve(path, *args, **kwargs):
        return outside if path == link else original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", resolve)
    for path in ("@demo/../other/notes.txt", "@demo/linked.txt", "other/notes.txt", "other:notes.txt"):
        r = client.post("/ui/api/tools/repo_read", headers=guest, json={"path": path})
        assert r.status_code == 400 and "profile_not_allowed" in r.json()["error"]


def test_user_write_scope_modes_and_admin_only_tools(user_e2e_env):
    client, owner, _, target = user_e2e_env
    cfg = sb_mod.sandbox.settings
    created = client.post("/ui/api/users", headers=owner, json={"action": "create", "name": "Dev",
                          "role": "user", "allowed_profiles": ["demo"]})
    headers = {"Authorization": "Bearer " + created.json()["user"]["token"]}
    r = client.post("/ui/api/tools/repo_write", headers=headers, json={"path": "@demo/new.txt", "content": "ok"})
    assert r.status_code == 200 and (target.parent / "new.txt").read_text() == "ok"
    outside = target.parent.parent / "other" / "new.txt"
    r = client.post("/ui/api/tools/repo_write_many", headers=headers,
                    json={"files": [{"path": "@demo/batch.txt", "content": "ok"},
                                    {"path": str(outside), "content": "forbidden"}]})
    assert r.status_code == 400 and "profile_not_allowed" in r.json()["error"]
    assert not outside.exists() and not (target.parent / "batch.txt").exists()
    cfg.profiles[0]["mode"] = "ro"
    r = client.post("/ui/api/tools/repo_write", headers=headers, json={"path": "@demo/ro.txt", "content": "blocked"})
    assert r.status_code == 400 and not (target.parent / "ro.txt").exists()
    for tool, arguments in (("repo_test", {"repo": "demo"}), ("repo_restore", {}),
                            ("repo_move", {"path": "@demo", "new_path": "@other/moved"}),
                            ("repo_delete", {"path": "@demo", "recursive": True}),
                            ("repo_status", {"repo": "demo"}), ("repo_diff", {"repo": "demo"}),
                            ("repo_commit", {"repo": "demo", "message": "test"}),
                            ("repo_push", {"repo": "demo"}), ("repo_patch", {"repo": "demo", "diff": "test"})):
        r = client.post("/ui/api/tools/" + tool, headers=headers, json=arguments)
        assert r.status_code == 400 and "tool_denied_for_role" in r.json()["error"]


def test_mcp_canonical_scope_and_side_effect_gate(user_e2e_env):
    client, _, guest, target = user_e2e_env
    headers = {**guest, "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18"}
    for tool, args in (("repo_read", {"path": str(target.parent.parent / "other" / "notes.txt")}),
                       ("repo_test", {"repo": "demo"})):
        r = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                         "params": {"name": tool, "arguments": args}})
        assert r.status_code == 200 and r.json()["result"]["isError"] is True
        assert "private notes" not in r.text



def test_no_scope_existence_or_grep_input_leak(user_e2e_env, monkeypatch):
    from types import SimpleNamespace
    import app.tool_atoms.search_tools as search
    client, _, guest, target = user_e2e_env
    nested = target.parent / "private"
    nested.mkdir()
    (nested / "secret.txt").write_text("private", encoding="utf-8")
    cfg = sb_mod.sandbox.settings
    cfg.profiles.append({"id": "private", "path": str(nested), "mode": "ro"})
    r = client.post("/ui/api/tools/repo_read", headers=guest,
                    json={"path": str(target.parent.parent / "other" / "missing.txt")})
    assert r.status_code == 400 and "profile_not_allowed" in r.json()["error"]
    def run(cmd, **kwargs):
        targets = cmd[cmd.index("--") + 1:]
        assert str(target.parent) not in targets
        assert str(nested) not in targets
        assert str(nested / "secret.txt") not in targets
        assert str(target.resolve()) in targets
        return SimpleNamespace(returncode=1, stdout="", stderr="")
    monkeypatch.setattr(search.subprocess, "run", run)
    r = client.post("/ui/api/tools/repo_grep", headers=guest, json={"path": "@demo", "pattern": "hello"})
    assert r.status_code == 200


def test_settings_save_preserves_log_directory(crud_env):
    cfg, cfg_path = crud_env
    sb_admin_mod.save_settings_to_disk(cfg)
    assert json.loads(cfg_path.read_text(encoding="utf-8"))["logs_dir"] == str(cfg.logs_dir)

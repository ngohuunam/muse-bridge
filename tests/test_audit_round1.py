"""Test-First (TDD RED -> GREEN) cho Vòng 1 Audit & Review (20 Bugs + 20 Improvements)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

import app.admin_atoms.domain_and_funnel as domain_mod
import app.admin_atoms.profiles_and_browser as prof_mod
import app.admin_atoms.prompt_builder as prompt_mod
import app.admin_atoms.sandbox_and_backups as sb_admin_mod
import app.admin_atoms.users_admin as users_admin_mod
import app.auth as auth_mod
import app.config as cfg_mod
import app.main as main_mod
import app.sandbox as sb_mod
from app.auth import BridgeAuthGuard, CURRENT_USER
from app.config import BridgeSettings
from app.main import (
    repo_commit,
    repo_delete,
    repo_diff,
    repo_grep,
    repo_move,
    repo_patch,
    repo_read,
    repo_read_many,
    repo_status,
    repo_test,
    repo_write,
    repo_write_many,
)
from app.sandbox import PathSandbox, SandboxError


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


@pytest.fixture
def r1_sb(tmp_path: Path) -> PathSandbox:
    root = tmp_path / "code"
    demo = root / "demo"
    other = root / "other"
    logs_dir = tmp_path / "logs"
    for d in (demo, other, logs_dir / "backups"):
        d.mkdir(parents=True, exist_ok=True)
    cfg = BridgeSettings(
        read_roots=[str(root)],
        write_roots=[str(demo)],
        default_profile="demo",
        profiles=[
            {"id": "demo", "name": "Demo", "path": str(demo), "mode": "rwd", "enabled": True, "is_default": True},
            {"id": "other", "name": "Other", "path": str(other), "mode": "ro", "enabled": True, "is_default": False},
        ],
        logs_dir=logs_dir,
        token="r1-owner-secret-token-1234567890",
    )
    return PathSandbox(cfg)


def test_r1_diff_validator_blocks_escapes_binary_160000_and_allows_timestamps(r1_sb: PathSandbox) -> None:
    repo = Path(r1_sb.settings.write_roots[0])

    for label, diff_txt in (
        ("new_mode_120000", "diff --git a/l b/l\nnew mode 120000\n--- /dev/null\n+++ b/l\n@@ -0,0 +1 @@\n+/etc/passwd\n"),
        ("old_mode_120000", "diff --git a/l b/l\nold mode 120000\nnew mode 100644\n--- a/l\n+++ b/l\n@@ -1 +1 @@\n-x\n+y\n"),
        ("gitlink_160000", "diff --git a/sub b/sub\nnew file mode 160000\nindex 0000000..1111111\n--- /dev/null\n+++ b/sub\n"),
        ("binary_patch", "diff --git a/a.bin b/a.bin\nGIT binary patch\nliteral 1\nIc${MZ000310RR91\n\n"),
        ("binary_files", "diff --git a/a.bin b/a.bin\nBinary files a/a.bin and b/a.bin differ\n"),
        ("c_escaped_env", 'diff --git "a/ok.txt" "b/\\056env"\n--- "a/ok.txt"\n+++ "b/\\056env"\n@@ -1 +1 @@\n-a\n+b\n'),
    ):
        with pytest.raises(SandboxError, match=".") as exc:
            r1_sb.validate_unified_diff(diff_txt, repo)
        assert exc.value.code in {"symlink_escape", "invalid_diff", "denied_path"}, f"{label}: {exc.value.code}"

    ts_diff = (
        "--- a/hello.py\t2026-11-22 00:00:00 +0700\n"
        "+++ b/hello.py\t2026-11-22 00:00:01 +0700\n"
        "@@ -1 +1 @@\n-x = 1\n+x = 2\n"
    )
    resolved = r1_sb.validate_unified_diff(ts_diff, repo)
    assert resolved == [(repo / "hello.py").resolve(strict=False)]


def test_r1_ntfs_blocks_profile_drive_escape_reserved_names_ctrl_and_leading_space_unc(r1_sb: PathSandbox) -> None:
    demo = Path(r1_sb.settings.write_roots[0])

    # @demo//foo không được trỏ ra gốc ổ đĩa (D:/foo)
    res_double_slash = r1_sb.resolve_safe_path("@demo//sub_ok.txt", mode="read", must_exist=False)
    assert str(res_double_slash).lower().startswith(str(demo.resolve()).lower())

    for bad in (
        "@demo/C:/Windows/win.ini",
        "demo:C:/Windows/win.ini",
        f"{demo}/CON",
        f"{demo}/NUL.txt",
        f"{demo}/aux.py",
        f"{demo}/COM1",
        f"{demo}/bad\x07name.txt",
        f"{demo}/bad\nname.txt",
        "  //evil-server/share/file.txt",
        "\t\\\\evil-server\\share\\file.txt",
    ):
        with pytest.raises(SandboxError) as exc:
            r1_sb.resolve_safe_path(bad, mode="read", must_exist=False)
        assert exc.value.code in {"invalid_ntfs_path", "outside_allowed_roots"}, f"Failed for {bad!r}"

    # Profile hỏng trong settings không làm sập scope check của profile hợp lệ
    r1_sb.settings.profiles.append({"id": "broken", "name": "Broken", "path": "bad\x00path", "mode": "ro"})
    assert r1_sb.resolve_safe_path("@demo/ok.txt", mode="read", must_exist=False) == (demo / "ok.txt").resolve(strict=False)

    # Non-admin existence oracle check qua resolve_repo_root
    tok = CURRENT_USER.set({"id": "guest-1", "role": "guest", "allowed_profiles": ["demo"]})
    try:
        with pytest.raises(SandboxError) as e_exist:
            r1_sb.resolve_repo_root("other", mode="read")
        with pytest.raises(SandboxError) as e_miss:
            r1_sb.resolve_repo_root("other_nonexistent", mode="read")
        assert e_exist.value.code == e_miss.value.code == "profile_not_allowed"
    finally:
        CURRENT_USER.reset(tok)

    r1_sb.settings.default_profile = ""
    r1_sb.settings.profiles = []
    with pytest.raises(SandboxError) as e_nodef:
        r1_sb.resolve_repo_root("", mode="read")
    assert e_nodef.value.code == "outside_allowed_roots"


def test_r1_deny_policy_complete_and_nested_git_excludes(r1_sb: PathSandbox) -> None:
    demo = Path(r1_sb.settings.write_roots[0])
    for name in (".npmrc", ".pypirc", ".netrc", "app.jks", "android.keystore", "prod.env.local"):
        with pytest.raises(SandboxError) as exc:
            r1_sb.resolve_safe_path(str(demo / name), mode="read", must_exist=False)
        assert exc.value.code == "denied_path", name

    specs = r1_sb.build_git_exclude_pathspecs()
    for expected in (
        ":(exclude,glob)**/secrets/**",
        ":(exclude,glob)**/credentials/**",
        ":(exclude,glob)**/.zcode/**",
        ":(exclude,glob)*oauth*.yaml",
        ":(exclude,glob)*token*.yml",
        ":(exclude,glob).npmrc",
    ):
        assert expected in specs, f"Missing git exclude pathspec: {expected}"


def test_r1_auth_xff_validation_cors_html_lockout_shortcircuit_and_eviction(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = BridgeSettings(
        token="owner-tok-123",
        logs_dir=tmp_path / "logs",
        max_auth_failures=3,
        auth_lockout_seconds=60,
        rate_limit_per_minute=10,
    )
    guard = BridgeAuthGuard(cfg)

    assert guard.extract_client_ip({"x-forwarded-for": "');alert(1);//"}, "127.0.0.1") == "127.0.0.1"
    assert guard.extract_client_ip({"x-forwarded-for": "not-an-ip, 10.0.0.1"}, "127.0.0.1") == "127.0.0.1"
    assert guard.extract_client_ip({"x-forwarded-for": "203.0.113.9, 10.0.0.1"}, "127.0.0.1") == "203.0.113.9"

    # Eviction khi vượt quá 256 keys stale
    for i in range(300):
        guard.record_auth_failure(f"198.51.100.{i % 250}-{i}", now=10.0)
        guard.check_rate_limit(f"u-{i}", now=10.0)
    guard.record_auth_failure("203.0.113.1", now=200.0)
    guard.check_rate_limit("u-fresh", now=200.0)
    assert len(guard._failures) < 260
    assert len(guard._rate_hits) < 260

    # Short-circuit khi IP remote đang bị khóa (không quét token user)
    called = {"count": 0}
    orig_find = guard.find_user_by_token

    def spy_find(tok: str):
        called["count"] += 1
        return orig_find(tok)

    monkeypatch.setattr(guard, "find_user_by_token", spy_find)
    for _ in range(3):
        guard.record_auth_failure("203.0.113.77")
    from app.auth_atoms.token_and_rate import authorize_request

    verdict = authorize_request(
        guard,
        {"type": "http", "client": ("203.0.113.77", 12345)},
        "/ui/api/state",
        {"authorization": "Bearer some-user-token"},
    )
    assert verdict["status"] == 429 and verdict["payload"]["error"] == "ip_locked"
    assert called["count"] == 0

    # CORS disabled on /ui, /ui/, / and OPTIONS /ui
    monkeypatch.setattr(auth_mod, "auth_guard", guard)
    monkeypatch.setattr(cfg_mod, "settings", cfg)
    with TestClient(main_mod.app, base_url="http://127.0.0.1:8931", follow_redirects=False) as client:
        for path in ("/", "/ui", "/ui/"):
            r_opt = client.options(path)
            assert r_opt.status_code == 204
            assert r_opt.headers.get("access-control-allow-origin") is None
            assert r_opt.headers.get("access-control-allow-private-network") is None
        r_ui_slash = client.get("/ui/")
        assert r_ui_slash.headers.get("access-control-allow-origin") is None


def test_r1_user_store_fail_closed_owner_reserved_and_rate_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.auth_atoms.user_store import normalize_users

    cleaned = normalize_users([
        {"id": "bad-role", "role": "readonly", "token": "t1"},
        {"id": "admin-spoof", "role": "admin", "token": "t2"},
        {"id": "owner", "role": "user", "token": "t3"},
        {"id": "bool-rate", "role": "guest", "token": "t4", "rate_limit_per_minute": True},
        {"id": "neg-rate", "role": "guest", "token": "t5", "rate_limit_per_minute": -10},
    ])
    by_id = {u["id"]: u for u in cleaned}
    assert "owner" not in by_id
    assert by_id["bad-role"]["role"] == "guest"
    assert by_id["admin-spoof"]["role"] == "guest"
    assert by_id["bool-rate"]["rate_limit_per_minute"] is None
    assert by_id["neg-rate"]["rate_limit_per_minute"] is None

    logs_dir = tmp_path / "logs"
    logs_dir.mkdir(parents=True)
    demo = tmp_path / "demo"
    demo.mkdir()
    cfg = BridgeSettings(
        token="owner-tok",
        logs_dir=logs_dir,
        profiles=[{"id": "demo", "name": "Demo", "path": str(demo), "mode": "rw", "enabled": True}],
        users=[],
    )
    guard = BridgeAuthGuard(cfg)
    sb = PathSandbox(cfg)
    monkeypatch.setattr(cfg_mod, "settings", cfg)
    monkeypatch.setattr(auth_mod, "auth_guard", guard)
    monkeypatch.setattr(sb_mod, "sandbox", sb)
    monkeypatch.setattr(sb_admin_mod, "DEFAULT_CONFIG_PATH", tmp_path / "config.json")

    with pytest.raises(ValueError, match="invalid_user"):
        users_admin_mod.create_user({"name": "Owner", "role": "user"})
    for bad_rate in (0, -5, True, 99999, "abc"):
        with pytest.raises(ValueError, match="invalid_user"):
            users_admin_mod.create_user({"name": "Reviewer", "role": "user", "rate_limit_per_minute": bad_rate})

    res = users_admin_mod.create_user({"name": "Sync User", "role": "user", "allowed_profiles": ["demo"], "rate_limit_per_minute": 30})
    assert any(u["id"] == res["user"]["id"] for u in guard.settings.users)


def test_r1_delete_and_move_block_nested_git_secrets_and_parent_roots(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "code"
    repo = root / "repo"
    child_prof = repo / "child-prof"
    logs_dir = tmp_path / "logs"
    (repo / "has_git" / ".git").mkdir(parents=True)
    (repo / "has_env").mkdir(parents=True)
    (repo / "has_env" / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (repo / "has_cfg").mkdir(parents=True)
    (repo / "has_cfg" / "config.json").write_text("{}\n", encoding="utf-8")
    child_prof.mkdir(parents=True)
    (logs_dir / "backups").mkdir(parents=True)

    cfg = BridgeSettings(
        read_roots=[str(root)],
        write_roots=[str(repo)],
        profiles=[
            {"id": "repo", "path": str(repo), "mode": "rwd", "enabled": True, "is_default": True},
            {"id": "child-prof", "path": str(child_prof), "mode": "ro", "enabled": True},
        ],
        logs_dir=logs_dir,
        token="tok",
    )
    monkeypatch.setattr(sb_mod, "sandbox", PathSandbox(cfg))
    monkeypatch.setattr(auth_mod, "auth_guard", BridgeAuthGuard(cfg))

    for bad_dir in ("has_git", "has_env", "has_cfg"):
        with pytest.raises(ValueError) as exc_del:
            repo_delete(str(repo / bad_dir), recursive=True)
        assert any(c in str(exc_del.value) for c in ("denied_path", "git_write_forbidden"))
        with pytest.raises(ValueError) as exc_mv:
            repo_move(str(repo / bad_dir), str(repo / (bad_dir + "_moved")))
        assert any(c in str(exc_mv.value) for c in ("denied_path", "git_write_forbidden"))

    # Nếu target là thư mục cha chứa một profile/root khác (vd root chứa repo & child_prof)
    cfg.write_roots = [str(root)]
    cfg.profiles[0]["path"] = str(root)
    monkeypatch.setattr(sb_mod, "sandbox", PathSandbox(cfg))
    with pytest.raises(ValueError, match="delete_root_forbidden"):
        repo_delete(str(repo), recursive=True)
    with pytest.raises(ValueError, match="move_root_forbidden"):
        repo_move(str(repo), str(root / "repo2"))


def test_r1_git_commit_subdir_excludes_secrets_and_unborn_head_unstage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "code"
    repo = root / "git-repo"
    logs_dir = tmp_path / "logs"
    (repo / "subdir").mkdir(parents=True)
    (logs_dir / "backups").mkdir(parents=True)

    _git(repo, "init", "--template=")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "Test")

    # Unborn HEAD: giả lập .env đã lỡ bị staged từ trước -> repo_commit vẫn phải chặn & unstage được!
    (repo / ".env").write_text("SECRET=1\n", encoding="utf-8")
    _git(repo, "add", "-f", ".env")
    (repo / "ok.txt").write_text("ok\n", encoding="utf-8")

    cfg = BridgeSettings(read_roots=[str(root)], write_roots=[str(repo)], logs_dir=logs_dir, token="tok")
    monkeypatch.setattr(sb_mod, "sandbox", PathSandbox(cfg))
    monkeypatch.setattr(auth_mod, "auth_guard", BridgeAuthGuard(cfg))

    with pytest.raises(ValueError, match="denied_path"):
        repo_commit("unborn sensitive", repo="git-repo", paths=["ok.txt"])
    staged_after = _git(repo, "diff", "--cached", "--name-only").stdout.strip()
    assert ".env" not in staged_after

    # Commit paths=["subdir"] không được stage subdir/.env
    (repo / "subdir" / "good.txt").write_text("hi\n", encoding="utf-8")
    (repo / "subdir" / ".env").write_text("SUB_SECRET=1\n", encoding="utf-8")
    res = repo_commit("add subdir", repo="git-repo", paths=["subdir"])
    assert res["files"] == ["subdir/good.txt"] or "subdir/good.txt" in res["files"]
    assert "subdir/.env" not in res["files"]


def test_r1_repo_diff_preserves_diff_git_in_content_and_status_respects_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "code"
    repo = root / "diff-repo"
    logs_dir = tmp_path / "logs"
    repo.mkdir(parents=True)
    (logs_dir / "backups").mkdir(parents=True)

    _git(repo, "init", "--template=")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "Test")
    (repo / "doc.md").write_text("intro\n", encoding="utf-8")
    _git(repo, "add", "doc.md")
    _git(repo, "commit", "-m", "init")
    (repo / "doc.md").write_text("intro\ndiff --git a/.env b/.env\n", encoding="utf-8")

    cfg = BridgeSettings(
        read_roots=[str(root)],
        write_roots=[str(repo)],
        default_profile="diff-repo",
        profiles=[{"id": "diff-repo", "name": "Diff", "path": str(repo), "mode": "rw", "enabled": True, "is_default": True}],
        logs_dir=logs_dir,
        token="tok",
    )
    monkeypatch.setattr(sb_mod, "sandbox", PathSandbox(cfg))
    monkeypatch.setattr(auth_mod, "auth_guard", BridgeAuthGuard(cfg))

    df = repo_diff(repo="diff-repo")
    assert "diff --git a/.env b/.env" in df["diff"]
    st = repo_status(repo="diff-repo")
    assert st["default_profile"] == "diff-repo"


def test_r1_read_fs_grep_batch_patch_test_hardening(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "code"
    repo = root / "demo"
    logs_dir = tmp_path / "logs"
    (repo / "tests").mkdir(parents=True)
    (logs_dir / "backups").mkdir(parents=True)
    _git(repo, "init", "--template=")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "Test")
    (repo / "a.txt").write_text("hello\n", encoding="utf-8")
    (repo / "vn.txt").write_text(("Xin chào thế giới tiếng Việt rất dài\n") * 200, encoding="utf-8")
    (repo / "tests" / "test_out.py").write_text(
        "import os\n"
        "def test_big():\n"
        "    assert 'AWS_CREDENTIAL' not in os.environ\n"
        "    assert 'DB_PASSWD' not in os.environ\n"
        "    assert 'SESSION_COOKIE' not in os.environ\n"
        "    assert 'GITHUB_AUTH' not in os.environ\n"
        "    print('HEAD_MARKER')\n"
        "    for i in range(400):\n"
        "        print(f'LINE_{i}_' + 'X' * 50)\n"
        "    print('TAIL_MARKER')\n"
        "    assert False, 'FAIL_SUMMARY_MARKER'\n",
        encoding="utf-8",
    )
    _git(repo, "add", "a.txt", "vn.txt")
    _git(repo, "commit", "-m", "init")

    cfg = BridgeSettings(
        read_roots=[str(root)],
        write_roots=[str(repo)],
        default_profile="demo",
        profiles=[{"id": "demo", "name": "Demo", "path": str(repo), "mode": "rw", "enabled": True, "is_default": True}],
        logs_dir=logs_dir,
        max_response_bytes=4096,
        token="tok",
    )
    monkeypatch.setattr(sb_mod, "sandbox", PathSandbox(cfg))
    monkeypatch.setattr(auth_mod, "auth_guard", BridgeAuthGuard(cfg))
    monkeypatch.setenv("AWS_CREDENTIAL", "1")
    monkeypatch.setenv("DB_PASSWD", "1")
    monkeypatch.setenv("SESSION_COOKIE", "1")
    monkeypatch.setenv("GITHUB_AUTH", "1")

    # repo_read: reject non-int offset & file > 20MB
    with pytest.raises(ValueError, match="invalid_argument"):
        repo_read("@demo/a.txt", offset="bad")  # type: ignore[arg-type]
    big = repo / "huge.txt"
    with big.open("wb") as fh:
        fh.seek(21 * 1024 * 1024)
        fh.write(b"x")
    with pytest.raises(ValueError, match="file_too_large"):
        repo_read("@demo/huge.txt")

    # repo_write_many: reject duplicate paths
    with pytest.raises(ValueError, match="invalid_batch"):
        repo_write_many([
            {"path": "@demo/dup.txt", "content": "1"},
            {"path": str(repo / "dup.txt"), "content": "2"},
        ])

    # repo_read_many: UTF-8 byte budget enforced (tiếng Việt 3-4 bytes/char)
    rm = repo_read_many(["@demo/vn.txt"])
    returned_bytes = len((rm["results"][0]["content"] or "").encode("utf-8"))
    assert returned_bytes <= 4096 - 512

    # repo_patch: failed check creates NO backup
    before_bks = list((logs_dir / "backups").iterdir())
    with pytest.raises(ValueError, match="invalid_diff"):
        repo_patch("diff --git a/a.txt b/a.txt\n--- a/a.txt\n+++ b/a.txt\n@@ -1 +1 @@\n-NOPE\n+YES\n", repo="demo")
    after_bks = list((logs_dir / "backups").iterdir())
    assert len(after_bks) == len(before_bks)

    # repo_test: scrub new secret markers + keep head & tail when truncated
    rt = repo_test(paths=["tests/test_out.py"], repo="demo", timeout_s=30)
    assert rt["passed"] is False
    assert rt["truncated"] is True
    assert "FAIL_SUMMARY_MARKER" in rt["output"] or "short test summary" in rt["output"]

    # repo_grep: empty authorized targets for restricted user still logs audit
    empty_dir = repo / "empty_sub"
    empty_dir.mkdir()
    tok = CURRENT_USER.set({"id": "guest-1", "role": "guest", "allowed_profiles": ["demo"]})
    try:
        res_empty = repo_grep("hello", path="@demo/empty_sub")
        assert res_empty["count"] == 0
    finally:
        CURRENT_USER.reset(tok)
    audit_lines = (logs_dir / "calls.jsonl").read_text(encoding="utf-8").splitlines()
    assert any(json.loads(ln).get("tool") == "repo_grep" and json.loads(ln).get("user") == "guest-1" for ln in audit_lines)

    # repo_grep: missing rg binary -> clean [rg_error] + audit
    def missing_rg(*args, **kwargs):
        raise FileNotFoundError("rg not found")

    monkeypatch.setattr(subprocess, "run", missing_rg)
    with pytest.raises(ValueError, match="rg_error"):
        repo_grep("hello", path="@demo")


def test_r1_rest_aliases_openapi_schema_and_prompt_bom(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "code"
    repo = root / "alpha"
    logs_dir = tmp_path / "logs"
    repo.mkdir(parents=True)
    (logs_dir / "backups").mkdir(parents=True)
    (repo / "demo.py").write_bytes(b"L1\nL2\nL3\nL4\n")

    cfg = BridgeSettings(
        read_roots=[str(root)],
        write_roots=[str(repo)],
        default_profile="alpha",
        profiles=[{"id": "alpha", "name": "Alpha", "path": str(repo), "mode": "rw", "enabled": True, "is_default": True}],
        tailscale_domain="",
        logs_dir=logs_dir,
        token="rest-tok",
    )
    monkeypatch.setattr(cfg_mod, "settings", cfg)
    monkeypatch.setattr(sb_mod, "sandbox", PathSandbox(cfg))
    monkeypatch.setattr(auth_mod, "auth_guard", BridgeAuthGuard(cfg))

    with TestClient(main_mod.app, base_url="http://127.0.0.1:8931") as client:
        r_read = client.post(
            "/ui/api/tools/repo_read",
            headers={"Authorization": "Bearer rest-tok"},
            json={"path": "@alpha/demo.py", "start_line": 2, "end_line": 3},
        )
        assert r_read.status_code == 200
        res = r_read.json()["result"]
        assert res["offset"] == 2
        assert res["limit"] == 2
        assert res["content"] == "L2\nL3\n"

        oa = client.get("/ui/api/openapi.json").json()
        edits_schema = oa["paths"]["/tools/repo_replace"]["post"]["requestBody"]["content"]["application/json"]["schema"]["properties"]["edits"]
        files_schema = oa["paths"]["/tools/repo_write_many"]["post"]["requestBody"]["content"]["application/json"]["schema"]["properties"]["files"]
        assert edits_schema["items"]["type"] == "object"
        assert files_schema["items"]["type"] == "object"

    # BOM + CRLF frontmatter stripping & empty domain fallback
    (tmp_path / "docs").mkdir(exist_ok=True)
    skill_tmp = tmp_path / "docs" / "AGENT-SKILL.md"
    skill_tmp.write_text("\ufeff---\r\nname: test\r\n---\r\n\r\nIntro body\r\n", encoding="utf-8")
    import app.admin_atoms.agent_kit_and_rest as kit_mod
    monkeypatch.setattr(kit_mod, "BASE_DIR", tmp_path, raising=False)
    out_prompt = prompt_mod.build_agent_prompt("mcp")
    assert not out_prompt.startswith("---")
    assert "name: test" not in out_prompt
    assert "http://127.0.0.1:8931" in out_prompt


def test_r1_binary_backup_restore_browse_unc_kill_switch_ui_hardening(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "code"
    repo = root / "alpha"
    logs_dir = tmp_path / "logs"
    (repo).mkdir(parents=True)
    (logs_dir / "backups").mkdir(parents=True)
    bin_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\xff\xfe\xfd"
    (logs_dir / "backups" / "20261122_000000_000000_img.png").write_bytes(bin_bytes)

    cfg = BridgeSettings(
        read_roots=[str(root)],
        write_roots=[str(repo)],
        default_profile="alpha",
        profiles=[{"id": "alpha", "name": "Alpha", "path": str(repo), "mode": "rw", "enabled": True, "is_default": True}],
        logs_dir=logs_dir,
        token="ui-tok-123",
    )
    monkeypatch.setattr(cfg_mod, "settings", cfg)
    monkeypatch.setattr(sb_mod, "sandbox", PathSandbox(cfg))
    monkeypatch.setattr(auth_mod, "auth_guard", BridgeAuthGuard(cfg))
    monkeypatch.setattr(domain_mod, "DEFAULT_ENV_PATH", tmp_path / ".env", raising=False)
    monkeypatch.setattr(sb_admin_mod, "DEFAULT_CONFIG_PATH", tmp_path / "config.json", raising=False)

    # Restore binary backup lossless
    target_png = repo / "img.png"
    res_restore = sb_admin_mod.restore_backup_file("20261122_000000_000000_img.png", str(target_png))
    assert target_png.read_bytes() == bin_bytes
    assert len(res_restore["new_sha256"]) == 64
    with pytest.raises(ValueError):
        sb_admin_mod.restore_backup_file("bad:name.png", str(target_png))

    # Browse UNC blocked
    with pytest.raises(ValueError):
        prof_mod.browse_directories("//evil/share")

    # Kill switch turns off BOTH /mcp and /ui + detect_tailscale_info per-line check
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs):
        calls.append(cmd)
        if cmd[:3] == ["tailscale", "status", "--json"]:
            return subprocess.CompletedProcess(cmd, 0, '{"Self":{"DNSName":"box.ts.net.","TailscaleIPs":[]}}', "")
        if cmd[:3] == ["tailscale", "funnel", "status"]:
            return subprocess.CompletedProcess(
                cmd, 0,
                "https://box.ts.net (Funnel on)\n|-- / proxy http://127.0.0.1:8788\n|-- /ui proxy http://127.0.0.1:8788/ui\n",
                "",
            )
        return subprocess.CompletedProcess(cmd, 0, "ok", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    ts_info = domain_mod.detect_tailscale_info()
    assert ts_info["funnel_ui_on"] is False  # port 8788, NOT 8931!

    ks = domain_mod.execute_kill_switch(rotate_token=False)
    assert ks["funnel_mcp_disabled"] is True
    assert ks["funnel_ui_disabled"] is True
    assert any("/mcp" in c and "off" in c for c in calls)
    assert any("/ui" in c and "off" in c for c in calls)

    # UI routes: IPv6 loopback host, security headers, bad limit -> 400
    with TestClient(main_mod.app, base_url="http://127.0.0.1:8931") as client:
        r_v6 = client.get("/ui", headers={"Host": "[::1]:8931"})
        assert r_v6.status_code == 200
        assert '<body data-local-token="ui-tok-123">' in r_v6.text
        assert r_v6.headers.get("x-content-type-options") == "nosniff"
        assert r_v6.headers.get("x-frame-options") == "DENY"
        assert r_v6.headers.get("referrer-policy") == "no-referrer"

        r_bad_log = client.get("/ui/api/logs?limit=abc", headers={"Authorization": "Bearer ui-tok-123"})
        assert r_bad_log.status_code == 400

    # index.html XSS & polling checks
    html = (cfg_mod.BASE_DIR / "app" / "static" / "index.html").read_text(encoding="utf-8")
    assert "onclick=\"unlockIp('" not in html
    assert "onclick=\"browsePath(${" not in html
    assert 'data-path="${esc(x.path)}"' in html
    assert 'data-ip="${esc(x.ip)}"' in html
    assert "PROMPT_CACHE.clear()" in html
    assert "document.hidden" in html

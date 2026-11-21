"""Test-First (TDD) cho 4 Sandbox Atoms: ntfs_and_roots, deny_policy, diff_validator, atomic_io_and_backup."""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from app.config import BridgeSettings
from app.sandbox import PathSandbox, SandboxError


@pytest.fixture
def sb(tmp_path: Path) -> PathSandbox:
    read_root = tmp_path / "code"
    write_repo = read_root / "writable-repo"
    secret_repo = read_root / "client-secret-repo"
    other_repo = read_root / "readonly-repo"
    logs_dir = tmp_path / "logs"
    for d in (write_repo, secret_repo, other_repo, logs_dir / "backups"):
        d.mkdir(parents=True, exist_ok=True)
    cfg = BridgeSettings(
        read_roots=[str(read_root)],
        write_roots=[str(write_repo)],
        denied_repos=[str(secret_repo)],
        logs_dir=logs_dir,
        max_backups=5,
    )
    return PathSandbox(cfg)


def test_ntfs_blocks_null_byte_ads_and_trailing_dot_space(sb: PathSandbox) -> None:
    write_repo = Path(sb.settings.write_roots[0])
    (write_repo / "ok.txt").write_text("hello", encoding="utf-8")

    with pytest.raises(SandboxError) as exc1:
        sb.resolve_safe_path(f"{write_repo}/ok.txt\x00.py", mode="read")
    assert exc1.value.code == "invalid_ntfs_path"

    with pytest.raises(SandboxError) as exc2:
        sb.resolve_safe_path(f"{write_repo}/providers.json::$DATA", mode="read")
    assert exc2.value.code == "invalid_ntfs_path"

    with pytest.raises(SandboxError) as exc3:
        sb.resolve_safe_path(f"{write_repo}/providers.json.", mode="read")
    assert exc3.value.code == "invalid_ntfs_path"

    with pytest.raises(SandboxError) as exc4:
        sb.resolve_safe_path(f"{write_repo}/providers.json ", mode="read")
    assert exc4.value.code == "invalid_ntfs_path"


def test_read_write_roots_denied_repo_and_traversal(sb: PathSandbox, tmp_path: Path) -> None:
    read_root = Path(sb.settings.read_roots[0])
    write_repo = Path(sb.settings.write_roots[0])
    ro_file = read_root / "readonly-repo" / "readme.md"
    ro_file.write_text("hi", encoding="utf-8")
    denied_file = Path(sb.settings.denied_repos[0]) / "app.py"
    denied_file.write_text("secret client", encoding="utf-8")
    outside_file = tmp_path / "outside.txt"
    outside_file.write_text("outside", encoding="utf-8")

    assert sb.resolve_safe_path(str(ro_file), mode="read", must_exist=True) == ro_file.resolve()

    with pytest.raises(SandboxError) as exc_w:
        sb.resolve_safe_path(str(ro_file), mode="write")
    assert exc_w.value.code == "outside_allowed_roots"

    with pytest.raises(SandboxError) as exc_d:
        sb.resolve_safe_path(str(denied_file), mode="read")
    assert exc_d.value.code == "denied_repo"

    with pytest.raises(SandboxError) as exc_t:
        sb.resolve_safe_path(f"{write_repo}/../../outside.txt", mode="read")
    assert exc_t.value.code == "outside_allowed_roots"


def test_symlink_escape_blocked(sb: PathSandbox, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_repo = Path(sb.settings.write_roots[0])
    outside = tmp_path / "outside_secret.txt"
    outside.write_text("topsecret", encoding="utf-8")
    link_path = write_repo / "escape_link.txt"

    try:
        os.symlink(outside, link_path)
        with pytest.raises(SandboxError) as exc:
            sb.resolve_safe_path(str(link_path), mode="read")
        assert exc.value.code in {"outside_allowed_roots", "symlink_escape"}
    except OSError:
        orig_resolve = Path.resolve

        def fake_resolve(self_path: Path, strict: bool = False) -> Path:
            if self_path.name == "escape_link.txt":
                return outside
            return orig_resolve(self_path, strict=strict)

        monkeypatch.setattr(Path, "resolve", fake_resolve)
        with pytest.raises(SandboxError) as exc:
            sb.resolve_safe_path(str(link_path), mode="read")
        assert exc.value.code == "outside_allowed_roots"


def test_deny_list_and_git_protection(sb: PathSandbox) -> None:
    write_repo = Path(sb.settings.write_roots[0])
    sensitive_paths = [
        write_repo / ".env",
        write_repo / ".env.production",
        write_repo / "providers.json",
        write_repo / "oauth_token_cache.json",
        write_repo / "user_cookies.txt",
        write_repo / "secrets" / "api.txt",
        write_repo / "id_rsa",
        write_repo / "cert.pem",
        write_repo / "data.sqlite3",
        write_repo / "app.db",
        write_repo / ".zcode" / "state.json",
    ]
    for p in sensitive_paths:
        with pytest.raises(SandboxError) as exc:
            sb.resolve_safe_path(str(p), mode="read")
        assert exc.value.code == "denied_path"

    with pytest.raises(SandboxError) as exc_gw:
        sb.resolve_safe_path(str(write_repo / ".git" / "hooks" / "pre-commit"), mode="write")
    assert exc_gw.value.code == "git_write_forbidden"

    with pytest.raises(SandboxError) as exc_gr1:
        sb.resolve_safe_path(str(write_repo / ".git" / "config"), mode="read")
    assert exc_gr1.value.code == "git_read_forbidden"

    with pytest.raises(SandboxError) as exc_gr2:
        sb.resolve_safe_path(str(write_repo / ".git" / "hooks" / "post-checkout"), mode="read")
    assert exc_gr2.value.code == "git_read_forbidden"

    specs = sb.build_git_exclude_pathspecs()
    assert any(".env" in s for s in specs)
    assert any("providers.json" in s for s in specs)


def test_diff_validator_blocks_sensitive_and_symlinks(sb: PathSandbox) -> None:
    write_repo = Path(sb.settings.write_roots[0])
    good_diff = (
        "diff --git a/app/hello.py b/app/hello.py\n"
        "--- a/app/hello.py\n"
        "+++ b/app/hello.py\n"
        "@@ -1 +1 @@\n-print(1)\n+print(2)\n"
    )
    paths = sb.validate_unified_diff(good_diff, write_repo)
    assert paths == [(write_repo / "app" / "hello.py").resolve()]

    symlink_diff = (
        "diff --git a/link b/link\n"
        "new file mode 120000\n"
        "--- /dev/null\n"
        "+++ b/link\n"
        "@@ -0,0 +1 @@\n+../../outside\n"
    )
    with pytest.raises(SandboxError) as exc_sym:
        sb.validate_unified_diff(symlink_diff, write_repo)
    assert exc_sym.value.code == "symlink_escape"

    hook_diff = (
        "diff --git a/.git/hooks/pre-commit b/.git/hooks/pre-commit\n"
        "--- a/.git/hooks/pre-commit\n"
        "+++ b/.git/hooks/pre-commit\n"
        "@@ -1 +1 @@\n+echo pwn\n"
    )
    with pytest.raises(SandboxError) as exc_git:
        sb.validate_unified_diff(hook_diff, write_repo)
    assert exc_git.value.code == "git_write_forbidden"

    rename_secret_diff = (
        "diff --git a/tmp.txt b/providers.json\n"
        "rename from tmp.txt\n"
        "rename to providers.json\n"
    )
    with pytest.raises(SandboxError) as exc_ren:
        sb.validate_unified_diff(rename_secret_diff, write_repo)
    assert exc_ren.value.code == "denied_path"


def test_atomic_io_preserves_crlf_lf_checks_sha_and_prunes_backups(sb: PathSandbox) -> None:
    write_repo = Path(sb.settings.write_roots[0])
    crlf_file = write_repo / "win.txt"
    crlf_file.write_bytes(b"line1\r\nline2\r\n")

    meta = sb.compute_file_meta(crlf_file)
    assert meta["newline"] == "CRLF"
    assert meta["total_lines"] == 2

    with pytest.raises(SandboxError) as exc_missing:
        sb.atomic_write_text(crlf_file, "line1\nline3\n", expected_sha256=None)
    assert exc_missing.value.code == "sha256_mismatch"

    with pytest.raises(SandboxError) as exc_wrong:
        sb.atomic_write_text(crlf_file, "line1\nline3\n", expected_sha256="0" * 64)
    assert exc_wrong.value.code == "sha256_mismatch"

    res = sb.atomic_write_text(crlf_file, "line1\nline3\n", expected_sha256=meta["sha256"])
    assert crlf_file.read_bytes() == b"line1\r\nline3\r\n"
    assert res["new_sha256"] != meta["sha256"]
    assert res["backup_path"] is not None

    # Kiểm tra rotation max_backups=5
    cur_sha = res["new_sha256"]
    for i in range(7):
        time.sleep(0.01)
        out = sb.atomic_write_text(crlf_file, f"line1\nline{i + 10}\n", expected_sha256=cur_sha)
        cur_sha = out["new_sha256"]
    backups = list((sb.settings.logs_dir / "backups").iterdir())
    assert len(backups) <= sb.settings.max_backups


def test_profile_mode_levels_read_rw_rwd(tmp_path: Path) -> None:
    root = tmp_path / "code"
    repo = root / "level-repo"
    logs_dir = tmp_path / "logs"
    repo.mkdir(parents=True)
    (logs_dir / "backups").mkdir(parents=True)
    (repo / "a.txt").write_text("x\n", encoding="utf-8")

    def make(mode: str) -> PathSandbox:
        cfg = BridgeSettings(
            read_roots=[str(root)],
            write_roots=[str(repo)] if mode != "ro" else [],
            logs_dir=logs_dir,
            profiles=[{"id": "level-repo", "name": "level", "path": str(repo), "mode": mode, "enabled": True, "is_default": True}],
            default_profile="level-repo",
        )
        return PathSandbox(cfg)

    target = repo / "a.txt"

    # RO: đọc được, ghi/xoá bị chặn
    sb_ro = make("ro")
    assert sb_ro.resolve_safe_path(str(target), mode="read", must_exist=True) == target.resolve()
    for mode in ("write", "delete"):
        with pytest.raises(SandboxError) as exc:
            sb_ro.resolve_safe_path(str(target), mode=mode, must_exist=True)
        assert exc.value.code in ("outside_allowed_roots", "delete_not_allowed")

    # RW: đọc + ghi được, xoá bị chặn với mã riêng
    sb_rw = make("rw")
    assert sb_rw.resolve_safe_path(str(target), mode="read", must_exist=True) == target.resolve()
    assert sb_rw.resolve_safe_path(str(target), mode="write", must_exist=True) == target.resolve()
    with pytest.raises(SandboxError) as exc_del:
        sb_rw.resolve_safe_path(str(target), mode="delete", must_exist=True)
    assert exc_del.value.code == "delete_not_allowed"

    # RWD: đủ 3 cấp
    sb_rwd = make("rwd")
    for mode in ("read", "write", "delete"):
        assert sb_rwd.resolve_safe_path(str(target), mode=mode, must_exist=True) == target.resolve()


def test_deny_policy_blocks_config_json_read_write_and_git(sb: PathSandbox, tmp_path: Path) -> None:
    """v0.6.0: config.json chứa token plaintext của users — phải bị chặn đọc & ghi qua bridge."""
    write_repo = Path(sb.settings.write_roots[0])
    (write_repo / "config.json").write_text("{}", encoding="utf-8")

    for mode in ("read", "write", "delete"):
        with pytest.raises(SandboxError) as exc:
            sb.resolve_safe_path(str(write_repo / "config.json"), mode=mode, must_exist=(mode == "read"))
        assert exc.value.code == "denied_path"
    # Ở bất kỳ repo nào trong allowlist cũng bị chặn
    with pytest.raises(SandboxError) as exc2:
        sb.resolve_safe_path(str(tmp_path / "code" / "other" / "config.json"), mode="read")
    assert exc2.value.code == "denied_path"
    # git exclude pathspecs phải loại config.json
    specs = sb.build_git_exclude_pathspecs()
    assert any("config.json" in s for s in specs)

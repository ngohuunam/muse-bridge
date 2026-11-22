"""Tool atoms ghi Git an toàn: repo_commit và repo_push (v0.4.3).

Chỉ chạy git qua subprocess trong repo thuộc allowlist, ở chế độ write
(profile RW/RWD). Không có shell tự do: message/remote/branch/path đều
được kiểm tra, file nhạy cảm theo deny policy không bao giờ được stage.
"""
from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

import app.auth as _auth_mod
import app.sandbox as _sb_mod
from app.sandbox_atoms.ntfs_and_roots import SandboxError

_SECRET_ENV_MARKERS = ("TOKEN", "KEY", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL", "COOKIE", "AUTH")
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")


def _clean_env(for_push: bool = False) -> dict[str, str]:
    """Môi trường cho git: commit xoá mọi biến secret; push chỉ xoá token của bridge."""
    if for_push:
        return {k: v for k, v in os.environ.items() if k.upper() != "MUSE_BRIDGE_TOKEN"}
    return {
        k: v
        for k, v in os.environ.items()
        if not any(marker in k.upper() for marker in _SECRET_ENV_MARKERS)
    }


def _run_git(repo_root: Path, args: list[str], timeout: int = 60, for_push: bool = False) -> subprocess.CompletedProcess[str]:
    """Chạy một lệnh git (không qua shell) và chuẩn hoá lỗi thành [git_error]/[timeout_killed]."""
    try:
        proc = subprocess.run(
            ["git", "-c", "core.quotepath=false", "-C", str(repo_root), *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, check=False, env=_clean_env(for_push=for_push),
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"[timeout_killed] git {' '.join(args[:2])} exceeded {timeout}s") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "git command failed").strip()
        if len(detail) > 1000:
            detail = detail[:400] + "\n...[truncated]...\n" + detail[-500:]
        raise ValueError(f"[git_error] exit={proc.returncode} {detail}")
    return proc


def _validate_message(message: str) -> str:
    clean = (message or "").strip()
    if not clean or "\x00" in clean:
        raise SandboxError("invalid_commit_message", "Commit message must be a non-empty string")
    if len(clean) > 500:
        raise SandboxError("invalid_commit_message", "Commit message exceeds 500 characters")
    return clean


def _validate_name(value: str, code: str, label: str) -> str:
    clean = (value or "").strip()
    if (
        not clean or not _NAME_RE.match(clean) or ".." in clean or "//" in clean
        or clean.endswith("/") or clean.endswith(".") or clean.startswith("-")
    ):
        raise SandboxError(code, f"Invalid {label}: {value!r}")
    return clean


def _validate_rel_path(sb: Any, repo_root: Path, raw: str) -> str:
    """Kiểm tra path tương đối trong repo: chặn .., flag, .git và deny list."""
    item = (raw or "").strip().replace("\\", "/")
    if not item or item.startswith("-") or item.startswith("/"):
        raise SandboxError("invalid_git_path", f"Invalid repo-relative path: {raw!r}")
    sb.validate_raw_path(item)
    parts = [p for p in item.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise SandboxError("invalid_git_path", f"Path escapes the repo: {raw!r}")
    rel = "/".join(parts)
    target = repo_root / rel
    if sb.is_git_write_forbidden(target) or sb.is_denied_path(target) or sb.is_denied_repo(target):
        raise SandboxError("denied_path", f"Path matches security deny policy: {raw!r}")
    return rel


def _is_staged_sensitive(sb: Any, repo_root: Path, rel_path: str) -> bool:
    target = repo_root / rel_path
    return (
        sb.is_denied_path(target)
        or sb.is_denied_repo(target)
        or sb.is_git_write_forbidden(target)
    )


def repo_commit(
    message: str,
    repo: str = "smart-ai-router",
    paths: list[str] | str | None = None,
    exclude: list[str] | str | None = None,
) -> dict[str, Any]:
    """Stage (mặc định toàn bộ thay đổi, trừ deny list + exclude) rồi git commit -m message."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_commit")
    try:
        repo_root = sb.resolve_repo_root(repo, mode="write")
        clean_message = _validate_message(message)
        raw_paths = [paths] if isinstance(paths, str) else list(paths or [])
        raw_excl = [exclude] if isinstance(exclude, str) else list(exclude or [])
        safe_paths = [_validate_rel_path(sb, repo_root, p) for p in raw_paths]
        safe_excl = [_validate_rel_path(sb, repo_root, p) for p in raw_excl]
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_commit", status="denied", repo=repo, reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    specs = sb.build_git_exclude_pathspecs()
    specs += [f":(exclude){p}" for p in safe_excl]
    try:
        if safe_paths:
            _run_git(repo_root, ["add", "--", *safe_paths, *specs])
        else:
            _run_git(repo_root, ["add", "-A", "--", ".", *specs])

        staged_proc = _run_git(repo_root, ["diff", "--cached", "--name-only"])
        staged = [ln.strip().replace("\\", "/") for ln in staged_proc.stdout.splitlines() if ln.strip()]
        if not staged:
            ag.log_tool_call(
                tool="repo_commit", status="failed", repo=repo, path=str(repo_root),
                reason="nothing_to_commit", duration_ms=(time.perf_counter() - t0) * 1000,
            )
            raise ValueError("[nothing_to_commit] No staged changes to commit")
        sensitive = [p for p in staged if _is_staged_sensitive(sb, repo_root, p)]
        if sensitive:
            has_head = subprocess.run(
                ["git", "-C", str(repo_root), "rev-parse", "--verify", "HEAD"],
                capture_output=True, text=True, check=False,
            ).returncode == 0
            if has_head:
                _run_git(repo_root, ["reset", "--quiet", "HEAD", "--", *sensitive])
            else:
                _run_git(repo_root, ["rm", "--cached", "--quiet", "--", *sensitive])
            ag.log_tool_call(
                tool="repo_commit", status="denied", repo=repo, path=str(repo_root),
                reason="denied_path", duration_ms=(time.perf_counter() - t0) * 1000,
            )
            raise ValueError(f"[denied_path] Refusing to commit sensitive paths: {sensitive}")

        _run_git(repo_root, ["commit", "-m", clean_message])
        head = _run_git(repo_root, ["rev-parse", "HEAD"]).stdout.strip()
        short = _run_git(repo_root, ["rev-parse", "--short", "HEAD"]).stdout.strip()
    except ValueError as exc:
        msg = str(exc)
        if not ("[nothing_to_commit]" in msg or "[denied_path]" in msg):
            is_to = "[timeout_killed]" in msg
            ag.log_tool_call(
                tool="repo_commit", status="timeout" if is_to else "error",
                repo=repo, path=str(repo_root),
                reason="timeout_killed" if is_to else "git_error",
                duration_ms=(time.perf_counter() - t0) * 1000,
            )
        raise
    duration_ms = int((time.perf_counter() - t0) * 1000)
    ag.log_tool_call(
        tool="repo_commit", status="ok", repo=repo, path=str(repo_root),
        size_bytes=len(staged), reason=short, duration_ms=float(duration_ms),
    )
    return {
        "repo": repo,
        "committed": True,
        "commit": head,
        "short": short,
        "message": clean_message,
        "files": staged,
        "file_count": len(staged),
    }


def repo_push(
    repo: str = "smart-ai-router",
    remote: str = "origin",
    branch: str | None = None,
    timeout_s: int = 120,
) -> dict[str, Any]:
    """Đẩy branch hiện tại (hoặc branch chỉ định) lên remote bằng git push, timeout tối đa 300s."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_push")
    try:
        repo_root = sb.resolve_repo_root(repo, mode="write")
        clean_remote = _validate_name(remote, "invalid_remote", "remote")
        clean_branch = (
            _validate_name(branch, "invalid_branch", "branch") if branch else None
        )
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_push", status="denied", repo=repo, reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    try:
        if clean_branch is None:
            clean_branch = _run_git(repo_root, ["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
            if not clean_branch or clean_branch == "HEAD":
                raise ValueError("[git_error] Detached HEAD; pass branch explicitly to push")
        clamped = max(10, min(int(timeout_s), 300))
        proc = _run_git(
            repo_root, ["push", clean_remote, clean_branch], timeout=clamped, for_push=True
        )
    except ValueError as exc:
        is_to = "[timeout_killed]" in str(exc)
        ag.log_tool_call(
            tool="repo_push", status="timeout" if is_to else "error",
            repo=repo, path=str(repo_root),
            reason="timeout_killed" if is_to else "git_error",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise
    output = ((proc.stdout or "") + (proc.stderr or "")).strip()
    duration_ms = int((time.perf_counter() - t0) * 1000)
    ag.log_tool_call(
        tool="repo_push", status="ok", repo=repo, path=str(repo_root),
        size_bytes=len(output.encode("utf-8")), reason=f"{clean_remote}/{clean_branch}",
        duration_ms=float(duration_ms),
    )
    return {
        "repo": repo,
        "pushed": True,
        "remote": clean_remote,
        "branch": clean_branch,
        "output": output[:2000],
        "duration_ms": duration_ms,
    }

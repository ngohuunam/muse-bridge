"""Tool atoms đọc trạng thái Git an toàn: repo_status và repo_diff."""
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
_DIFF_SPLIT_RE = re.compile(r"(?m)^(?=diff --git )")


def _clean_git_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if not any(m in k.upper() for m in _SECRET_ENV_MARKERS)}


def _run_git_read(
    ag: Any, tool: str, repo: str, repo_root: Path, args: list[str], timeout: int, t0: float
) -> subprocess.CompletedProcess[str]:
    cmd = ["git", "-c", "core.quotepath=false", "-C", str(repo_root), *args]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, check=False, env=_clean_git_env(),
        )
    except subprocess.TimeoutExpired as exc:
        ag.log_tool_call(
            tool=tool, status="timeout", repo=repo, path=str(repo_root),
            reason="timeout_killed", duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(f"[timeout_killed] git {args[0]} exceeded {timeout}s") from exc
    except OSError as exc:
        ag.log_tool_call(
            tool=tool, status="error", repo=repo, path=str(repo_root),
            reason="git_error", duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(f"[git_error] {exc}") from exc
    if proc.returncode != 0:
        ag.log_tool_call(
            tool=tool, status="error", repo=repo, path=str(repo_root),
            reason="git_error", duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(f"[git_error] {proc.stderr.strip() or f'git {args[0]} failed'}")
    return proc


def _is_rel_sensitive(sb: Any, repo_root: Path, rel_path: str) -> bool:
    clean = rel_path.strip().strip('"').rstrip("/")
    if not clean:
        return True
    target = repo_root / clean
    return (
        sb.is_denied_path(target)
        or sb.is_denied_repo(target)
        or sb.is_git_read_forbidden(target)
    )


def repo_status(repo: str = "smart-ai-router") -> dict[str, Any]:
    """Chạy git status --short --branch trong repo thuộc allowlist, lọc deny list."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_status")

    try:
        repo_root = sb.resolve_repo_root(repo, mode="read")
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_status", status="denied", repo=repo, reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    specs = sb.build_git_exclude_pathspecs()
    proc = _run_git_read(ag, "repo_status", repo, repo_root, ["status", "--short", "--branch", "--", ".", *specs], 15, t0)

    branch = ""
    entries: list[dict[str, str]] = []
    for raw_line in proc.stdout.splitlines():
        if raw_line.startswith("## "):
            branch = raw_line[3:].strip()
            continue
        if len(raw_line) < 4:
            continue
        xy = raw_line[:2]
        raw_path = raw_line[3:].strip()
        parts = [p.strip() for p in raw_path.split(" -> ")]
        if any(_is_rel_sensitive(sb, repo_root, p) for p in parts):
            continue
        entries.append({"status": xy.strip() or xy, "path": parts[-1].replace("\\", "/")})
        if len(entries) >= 500:
            break

    ag.log_tool_call(
        tool="repo_status", status="ok", repo=repo, path=str(repo_root),
        size_bytes=len(proc.stdout.encode("utf-8")),
        duration_ms=(time.perf_counter() - t0) * 1000,
    )
    return {
        "repo": repo,
        "repo_root": str(repo_root).replace("\\", "/"),
        "default_profile": sb.visible_default_profile(),
        "profiles": sb.list_profiles(),
        "branch": branch,
        "entries": entries,
        "clean": len(entries) == 0,
    }


def repo_diff(
    repo: str = "smart-ai-router",
    path: str | None = None,
    staged: bool = False,
) -> dict[str, Any]:
    """Chạy git diff kèm pathspec loại trừ deny list và cắt output <= 64 KB."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_diff")

    try:
        repo_root = sb.resolve_repo_root(repo, mode="read")
        target_arg = "."
        if path:
            raw = path if Path(path).is_absolute() else str(repo_root / path)
            resolved_target = sb.resolve_safe_path(raw, mode="read", must_exist=False)
            Path(os.path.normcase(str(resolved_target))).relative_to(Path(os.path.normcase(str(repo_root))))
            target_arg = os.path.relpath(str(resolved_target), str(repo_root)).replace("\\", "/")
    except (SandboxError, ValueError) as exc:
        reason = exc.code if isinstance(exc, SandboxError) else "outside_allowed_roots"
        ag.log_tool_call(
            tool="repo_diff", status="denied", repo=repo, path=path, reason=reason,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    specs = sb.build_git_exclude_pathspecs()
    args = ["diff"]
    if staged:
        args.append("--cached")
    args.extend(["--", target_arg, *specs])
    proc = _run_git_read(ag, "repo_diff", repo, repo_root, args, 20, t0)

    raw_diff = proc.stdout
    safe_blocks: list[str] = []
    for block in _DIFF_SPLIT_RE.split(raw_diff):
        if not block.strip():
            continue
        block_paths = sb.extract_diff_paths(block)
        if any(_is_rel_sensitive(sb, repo_root, p) for p in block_paths):
            continue
        safe_blocks.append(block)

    filtered_diff = "".join(safe_blocks)
    budget = max(512, int(sb.settings.max_response_bytes) - 512)
    encoded = filtered_diff.encode("utf-8")
    truncated = len(encoded) > budget
    if truncated:
        filtered_diff = encoded[:budget].decode("utf-8", errors="ignore")
        encoded = filtered_diff.encode("utf-8")

    ag.log_tool_call(
        tool="repo_diff", status="ok", repo=repo, path=path or str(repo_root),
        size_bytes=len(encoded), duration_ms=(time.perf_counter() - t0) * 1000,
    )
    return {
        "repo": repo,
        "staged": bool(staged),
        "diff": filtered_diff,
        "bytes_returned": len(encoded),
        "truncated": truncated,
    }

"""Tool atoms đọc trạng thái Git an toàn: repo_status và repo_diff."""
from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Any

import app.auth as _auth_mod
import app.sandbox as _sb_mod
from app.sandbox_atoms.ntfs_and_roots import SandboxError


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
    cmd = ["git", "-C", str(repo_root), "status", "--short", "--branch", "--", ".", *specs]
    proc = subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15, check=False
    )
    if proc.returncode != 0:
        raise ValueError(f"[git_error] {proc.stderr.strip() or 'git status failed'}")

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
        "default_profile": sb.settings.default_profile,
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
            target_arg = resolved_target.relative_to(repo_root).as_posix()
    except (SandboxError, ValueError) as exc:
        reason = exc.code if isinstance(exc, SandboxError) else "outside_allowed_roots"
        ag.log_tool_call(
            tool="repo_diff", status="denied", repo=repo, path=path, reason=reason,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    specs = sb.build_git_exclude_pathspecs()
    cmd = ["git", "-C", str(repo_root), "diff"]
    if staged:
        cmd.append("--cached")
    cmd.extend(["--", target_arg, *specs])

    proc = subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20, check=False
    )
    if proc.returncode != 0:
        raise ValueError(f"[git_error] {proc.stderr.strip() or 'git diff failed'}")

    raw_diff = proc.stdout
    chunks = raw_diff.split("diff --git ")
    safe_blocks: list[str] = []
    for idx, chunk in enumerate(chunks):
        if idx == 0 and not chunk.strip():
            continue
        block = f"diff --git {chunk}" if idx > 0 else chunk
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

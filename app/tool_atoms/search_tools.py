"""Tool atom tìm kiếm mã nguồn qua ripgrep: repo_grep."""
from __future__ import annotations

import json
import re
import subprocess
import time
from typing import Any

import app.auth as _auth_mod
import app.sandbox as _sb_mod
from app.sandbox_atoms.ntfs_and_roots import SandboxError

_RG_LINE_RE = re.compile(r"^(.+?):(\d+):(.*)$")


def repo_grep(
    pattern: str,
    path: str = "D:/Code",
    glob: str | None = None,
    max_results: int = 50,
) -> dict[str, Any]:
    """Tìm regex bằng ripgrep trong read_roots, hậu kiểm sandbox và giới hạn <= 64 KB."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_grep")

    if not pattern:
        raise ValueError("[invalid_ntfs_path] Search pattern must not be empty")

    try:
        root = sb.resolve_safe_path(path, mode="read", must_exist=True)
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_grep", status="denied", path=path, reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    user = _auth_mod.CURRENT_USER.get()
    restricted = user is not None and user.get("role") != "admin"
    targets = [str(root)]
    if restricted and root.is_dir():
        targets = []
        pending = [root]
        visited = set()
        arg_size = 0
        while pending:
            directory = pending.pop()
            if directory in visited:
                continue
            visited.add(directory)
            try:
                children = sorted(directory.iterdir())
            except OSError:
                continue
            for child in children:
                if child.name.lower() in (".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache"):
                    continue
                try:
                    safe = sb.resolve_safe_path(str(child), mode="read", must_exist=True)
                except SandboxError:
                    continue
                if safe.is_dir():
                    pending.append(safe)
                elif safe.is_file():
                    targets.append(str(safe))
                    arg_size += len(str(safe)) + 3
                    if arg_size > 24_000:
                        raise ValueError("[search_scope_too_large] Search a narrower authorized directory")
        if not targets:
            ag.log_tool_call(
                tool="repo_grep", status="ok", path=str(root), size_bytes=0,
                duration_ms=(time.perf_counter() - t0) * 1000,
            )
            return {"pattern": pattern, "root": str(root).replace("\\", "/"), "matches": [], "count": 0, "truncated": False}

    if isinstance(max_results, bool):
        raise ValueError("[invalid_argument] max_results must be an integer")
    try:
        limit = max(1, min(int(max_results), 200))
    except (TypeError, ValueError) as exc:
        raise ValueError("[invalid_argument] max_results must be an integer") from exc
    cmd = [
        "rg",
        "--line-number",
        "--with-filename",
        "--no-heading",
        "--color=never",
        "--max-filesize",
        "2M",
        "--max-count",
        str(limit + 1),
        "--glob",
        "!.git/**",
        "--glob",
        "!node_modules/**",
        "--glob",
        "!.venv/**",
        "--glob",
        "!venv/**",
        "--glob",
        "!__pycache__/**",
        "--glob",
        "!.pytest_cache/**",
    ]
    if glob:
        cmd.extend(["--glob", glob])
    cmd.extend(["-e", pattern, "--", *targets])

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=float(sb.settings.grep_timeout_seconds),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        ag.log_tool_call(
            tool="repo_grep", status="timeout", path=str(root), reason="timeout_killed",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError("[timeout_killed] ripgrep exceeded timeout") from exc
    except OSError as exc:
        ag.log_tool_call(
            tool="repo_grep", status="error", path=str(root), reason="rg_error",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(f"[rg_error] ripgrep failed to start: {exc}") from exc

    if proc.returncode not in (0, 1):
        err_msg = "ripgrep failed" if restricted else (proc.stderr.strip() or f"ripgrep failed with code {proc.returncode}")
        ag.log_tool_call(
            tool="repo_grep", status="error", path=str(root), reason="rg_error",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(f"[rg_error] {err_msg}")

    budget = max(512, int(sb.settings.max_response_bytes) - 512)
    matches: list[dict[str, Any]] = []
    used_bytes = 2
    truncated = False

    for raw_line in proc.stdout.splitlines():
        m = _RG_LINE_RE.match(raw_line)
        if not m:
            continue
        file_str, line_no_str, snippet = m.group(1), m.group(2), m.group(3)
        try:
            safe_file = sb.resolve_safe_path(file_str, mode="read", must_exist=True)
        except SandboxError:
            continue
        item = {
            "path": str(safe_file).replace("\\", "/"),
            "line": int(line_no_str),
            "text": snippet[:400],
        }
        item_bytes = len(json.dumps(item, ensure_ascii=False).encode("utf-8")) + 2
        if len(matches) >= limit or used_bytes + item_bytes > budget:
            truncated = True
            break
        matches.append(item)
        used_bytes += item_bytes

    ag.log_tool_call(
        tool="repo_grep", status="ok", path=str(root), size_bytes=used_bytes,
        duration_ms=(time.perf_counter() - t0) * 1000,
    )
    return {
        "pattern": pattern,
        "root": str(root).replace("\\", "/"),
        "matches": matches,
        "count": len(matches),
        "truncated": truncated,
    }

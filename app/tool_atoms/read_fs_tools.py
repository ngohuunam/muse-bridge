"""Tool atoms đọc hệ thống tệp: repo_list và repo_read."""
from __future__ import annotations

import json
import time
from collections import deque
from pathlib import Path
from typing import Any

import app.auth as _auth_mod
import app.sandbox as _sb_mod
from app.sandbox_atoms.ntfs_and_roots import SandboxError


def _budget_bytes(sb: Any) -> int:
    return max(512, int(sb.settings.max_response_bytes) - 512)


def repo_list(path: str = "D:/Code", depth: int = 1) -> dict[str, Any]:
    """Liệt kê tệp và thư mục trong read_roots (hoặc '@profiles' để xem danh sách đích)."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_list")
    clamped_depth = max(1, min(int(depth), 4))

    if str(path).strip().lower() in ("@profiles", "profiles"):
        profiles = sb.list_profiles()
        entries = [
            {"name": p["id"], "path": p.get("path", "@" + p["id"]), "type": "profile", "mode": p["mode"], "is_default": p["is_default"]}
            for p in profiles
        ]
        ag.log_tool_call(tool="repo_list", status="ok", path="@profiles", duration_ms=(time.perf_counter() - t0) * 1000)
        return {
            "path": "@profiles",
            "depth": 1,
            "default_profile": sb.visible_default_profile(),
            "profiles": profiles,
            "entries": entries,
            "total_listed": len(entries),
            "truncated": False,
        }

    try:
        root = sb.resolve_safe_path(path, mode="read", must_exist=True)
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_list", status="denied", path=path, reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    if not root.is_dir():
        msg = f"[invalid_ntfs_path] Not a directory: {root}"
        ag.log_tool_call(
            tool="repo_list", status="denied", path=str(root), reason="not_a_directory",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(msg)

    entries: list[dict[str, Any]] = []
    truncated = False
    budget = _budget_bytes(sb)
    used_bytes = 2
    queue: deque[tuple[Path, int]] = deque([(root, 1)])

    while queue and not truncated:
        cur_dir, cur_depth = queue.popleft()
        try:
            children = sorted(cur_dir.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            continue
        for child in children:
            if child.name == ".git":
                continue
            try:
                resolved_child = sb.resolve_safe_path(str(child), mode="read", must_exist=True)
            except SandboxError:
                continue
            is_dir = resolved_child.is_dir()
            entry = {
                "name": child.name,
                "path": str(resolved_child).replace("\\", "/"),
                "type": "dir" if is_dir else "file",
                "size_bytes": None if is_dir else resolved_child.stat().st_size,
            }
            entry_bytes = len(json.dumps(entry, ensure_ascii=False).encode("utf-8")) + 2
            if len(entries) >= 500 or used_bytes + entry_bytes > budget:
                truncated = True
                break
            entries.append(entry)
            used_bytes += entry_bytes
            if is_dir and cur_depth < clamped_depth:
                queue.append((resolved_child, cur_depth + 1))

    ag.log_tool_call(
        tool="repo_list", status="ok", path=str(root), size_bytes=used_bytes,
        duration_ms=(time.perf_counter() - t0) * 1000,
    )
    return {
        "path": str(root).replace("\\", "/"),
        "depth": clamped_depth,
        "default_profile": sb.visible_default_profile(),
        "profiles": sb.list_profiles(),
        "entries": entries,
        "total_listed": len(entries),
        "truncated": truncated,
    }


def repo_read(path: str, offset: int = 1, limit: int = 400) -> dict[str, Any]:
    """Đọc nội dung tệp kèm metadata sha256, total_lines, size_bytes, truncated."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_read")

    try:
        resolved = sb.resolve_safe_path(path, mode="read", must_exist=True)
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_read", status="denied", path=path, reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    if not resolved.is_file():
        ag.log_tool_call(
            tool="repo_read", status="denied", path=str(resolved), reason="not_a_file",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(f"[invalid_ntfs_path] Not a regular file: {resolved}")

    meta = sb.compute_file_meta(resolved)
    raw_text = resolved.read_bytes().decode("utf-8", errors="replace")
    all_lines = raw_text.splitlines(keepends=True)
    total_lines = len(all_lines)

    start_idx = max(0, int(offset) - 1)
    clamped_limit = max(1, min(int(limit), 2000))
    end_idx = min(total_lines, start_idx + clamped_limit)
    selected = all_lines[start_idx:end_idx]

    budget = _budget_bytes(sb)
    kept: list[str] = []
    used = 0
    truncated = end_idx < total_lines

    for line in selected:
        lb = len(line.encode("utf-8"))
        if used + lb > budget:
            if not kept:
                clipped = line.encode("utf-8")[:budget].decode("utf-8", errors="ignore")
                kept.append(clipped)
                used += len(clipped.encode("utf-8"))
            truncated = True
            break
        kept.append(line)
        used += lb

    content = "".join(kept)
    ag.log_tool_call(
        tool="repo_read", status="ok", path=str(resolved),
        size_bytes=used, sha256_after=meta["sha256"],
        duration_ms=(time.perf_counter() - t0) * 1000,
    )
    return {
        "path": str(resolved).replace("\\", "/"),
        "sha256": meta["sha256"],
        "total_lines": total_lines,
        "size_bytes": meta["size_bytes"],
        "offset": start_idx + 1,
        "limit": clamped_limit,
        "lines_returned": len(kept),
        "truncated": truncated,
        "newline": meta["newline"],
        "content": content,
    }

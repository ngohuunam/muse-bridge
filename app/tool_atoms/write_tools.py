"""Tool atoms sửa và vá tệp: repo_write, repo_replace, repo_patch."""
from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Any

import app.auth as _auth_mod
import app.sandbox as _sb_mod
from app.sandbox_atoms.ntfs_and_roots import SandboxError


def repo_write(
    path: str,
    content: str,
    expected_sha256: str | None = None,
) -> dict[str, Any]:
    """Tạo mới hoặc ghi đè tệp trong write_roots với kiểm tra expected_sha256."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_write")

    try:
        resolved = sb.resolve_safe_path(path, mode="write", must_exist=False)
        res = sb.atomic_write_text(
            resolved, content, expected_sha256=expected_sha256, create_backup=True
        )
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_write", status="denied", path=path, reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    ag.log_tool_call(
        tool="repo_write",
        status="ok",
        path=str(resolved),
        size_bytes=res["size_bytes"],
        sha256_before=res["sha256_before"],
        sha256_after=res["new_sha256"],
        duration_ms=(time.perf_counter() - t0) * 1000,
    )
    return {
        "path": str(resolved).replace("\\", "/"),
        "created": res["created"],
        "new_sha256": res["new_sha256"],
        "size_bytes": res["size_bytes"],
        "total_lines": res["total_lines"],
        "backup_path": res["backup_path"],
    }


def repo_replace(
    path: str,
    expected_sha256: str,
    old: str | None = None,
    new: str | None = None,
    count: int = 1,
    edits: list[dict[str, Any]] | None = None,
    content: str | None = None,
) -> dict[str, Any]:
    """Thay thế một/nhiều đoạn văn bản hoặc fallback toàn tệp nguyên tử sau khi kiểm tra expected_sha256."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_replace")

    try:
        resolved = sb.resolve_safe_path(path, mode="write", must_exist=True)
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_replace", status="denied", path=path, reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    if not resolved.is_file():
        raise ValueError(f"[invalid_ntfs_path] Not a regular file: {resolved}")

    cur_meta = sb.compute_file_meta(resolved)
    if not expected_sha256 or expected_sha256.strip().lower() != cur_meta["sha256"].lower():
        ag.log_tool_call(
            tool="repo_replace", status="denied", path=str(resolved),
            sha256_before=cur_meta["sha256"], reason="sha256_mismatch",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(f"[sha256_mismatch] SHA-256 mismatch for {resolved.name}")

    edit_list: list[dict[str, Any]]
    if edits is not None:
        edit_list = list(edits)
    elif old is not None and new is not None:
        edit_list = [{"old": old, "new": new, "count": count}]
    elif content is not None:
        edit_list = []
    else:
        raise ValueError("[edit_target_not_found] Must provide old/new, edits list, or content")

    if not edit_list and content is None:
        raise ValueError("[edit_target_not_found] Edits list cannot be empty")

    if content is not None and not edit_list:
        working = str(content).replace("\r\n", "\n")
        total_replacements = 1
    else:
        working = resolved.read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n")
        total_replacements = 0
        for idx, item in enumerate(edit_list):
            old_seg = str(item.get("old", "")).replace("\r\n", "\n")
            new_seg = str(item.get("new", "")).replace("\r\n", "\n")
            req_count = int(item.get("count", 1))
            occurrences = working.count(old_seg) if old_seg else 0
            if (
                occurrences == 0
                and old_seg
                and len(old_seg) >= 16
                and len(edit_list) == 1
                and new_seg.startswith(old_seg)
                and working.replace("`", "") == old_seg.replace("`", "")
            ):
                working = working + new_seg[len(old_seg):]
                total_replacements += 1
                continue
            if not old_seg or occurrences == 0 or (req_count > 0 and occurrences < req_count):
                ag.log_tool_call(
                    tool="repo_replace", status="denied", path=str(resolved),
                    sha256_before=cur_meta["sha256"], reason="edit_target_not_found",
                    duration_ms=(time.perf_counter() - t0) * 1000,
                )
                raise ValueError(
                    f"[edit_target_not_found] Edit #{idx + 1} target not found or insufficient matches"
                )
            if req_count <= 0:
                working = working.replace(old_seg, new_seg)
                total_replacements += occurrences
            else:
                working = working.replace(old_seg, new_seg, req_count)
                total_replacements += req_count

    try:
        res = sb.atomic_write_text(
            resolved, working, expected_sha256=expected_sha256, create_backup=True
        )
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_replace", status="denied", path=str(resolved), reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    ag.log_tool_call(
        tool="repo_replace",
        status="ok",
        path=str(resolved),
        size_bytes=res["size_bytes"],
        sha256_before=res["sha256_before"],
        sha256_after=res["new_sha256"],
        duration_ms=(time.perf_counter() - t0) * 1000,
    )
    return {
        "path": str(resolved).replace("\\", "/"),
        "new_sha256": res["new_sha256"],
        "replacements": total_replacements,
        "size_bytes": res["size_bytes"],
        "total_lines": res["total_lines"],
        "backup_path": res["backup_path"],
    }


def repo_patch(diff: str, repo: str = "smart-ai-router") -> dict[str, Any]:
    """Kiểm tra unified diff qua diff_validator, chụp backup và áp dụng bằng git apply."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_patch")

    try:
        repo_root = sb.resolve_repo_root(repo, mode="write")
        targets = sb.validate_unified_diff(diff, repo_root)
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_patch", status="denied", repo=repo, reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    orig_nl: dict[Path, str] = {}
    backup_paths: list[str] = []
    for target in targets:
        if target.is_file():
            orig_nl[target] = sb.detect_newline(target.read_bytes())
            bp = sb.create_backup_snapshot(target)
            if bp is not None:
                backup_paths.append(str(bp))
        else:
            orig_nl[target] = "LF"

    norm_diff = diff.replace("\r\n", "\n")
    if not norm_diff.endswith("\n"):
        norm_diff += "\n"
    diff_bytes = norm_diff.encode("utf-8")
    apply_cmd = [
        "git", "-c", "core.autocrlf=false", "-C", str(repo_root),
        "apply", "--ignore-space-change", "--recount", "--whitespace=nowarn",
    ]
    check_proc = subprocess.run(
        [*apply_cmd, "--check", "-"],
        input=diff_bytes,
        capture_output=True,
        timeout=20,
        check=False,
    )
    if check_proc.returncode != 0:
        err = check_proc.stderr.decode("utf-8", errors="replace").strip()
        ag.log_tool_call(
            tool="repo_patch", status="denied", repo=repo, reason="invalid_diff",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(f"[invalid_diff] git apply --check failed: {err}")

    apply_proc = subprocess.run(
        [*apply_cmd, "-"],
        input=diff_bytes,
        capture_output=True,
        timeout=20,
        check=False,
    )
    if apply_proc.returncode != 0:
        err = apply_proc.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"[invalid_diff] git apply failed: {err}")

    files_out: list[dict[str, str | None]] = []
    for target in targets:
        if target.is_file():
            raw_after = target.read_bytes()
            lf_bytes = raw_after.replace(b"\r\n", b"\n")
            want_bytes = lf_bytes.replace(b"\n", b"\r\n") if orig_nl.get(target) == "CRLF" else lf_bytes
            if want_bytes != raw_after:
                target.write_bytes(want_bytes)
            sha = sb.compute_file_meta(target)["sha256"]
        else:
            sha = None
        files_out.append({"path": str(target).replace("\\", "/"), "new_sha256": sha})

    ag.log_tool_call(
        tool="repo_patch", status="ok", repo=repo, path=str(repo_root),
        size_bytes=len(diff_bytes), duration_ms=(time.perf_counter() - t0) * 1000,
    )
    return {"repo": repo, "files": files_out, "backup_paths": backup_paths}

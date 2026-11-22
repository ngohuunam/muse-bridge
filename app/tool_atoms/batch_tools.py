"""Tool atoms theo lô: repo_read_many và repo_write_many (1 lần gọi cho nhiều file, tránh rate limit)."""
from __future__ import annotations

import os
import time
from typing import Any

import app.auth as _auth_mod
import app.sandbox as _sb_mod
from app.sandbox_atoms.ntfs_and_roots import SandboxError
from app.tool_atoms.read_fs_tools import repo_read

_MAX_FILES = 20
_MAX_TOTAL_WRITE_CHARS = 400_000
_MAX_TOTAL_READ_BYTES = 56_000


def repo_read_many(paths: list[str]) -> dict[str, Any]:
    """Đọc tối đa 20 file trong 1 lần gọi; lỗi của từng file được báo riêng, không làm hỏng cả lô."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_read_many")
    if not isinstance(paths, list) or not paths:
        raise ValueError("[invalid_batch] paths must be a non-empty list")
    if len(paths) > _MAX_FILES:
        raise ValueError(f"[invalid_batch] At most {_MAX_FILES} files per call")

    max_bytes = min(_MAX_TOTAL_READ_BYTES, max(512, int(sb.settings.max_response_bytes) - 512))
    results: list[dict[str, Any]] = []
    used_bytes = 0
    ok_count = 0
    for raw in paths:
        if not isinstance(raw, str) or not raw.strip():
            results.append({"path": str(raw), "ok": False, "error": "[invalid_batch] path must be a non-empty string"})
            continue
        try:
            res = repo_read(raw)
        except ValueError as exc:
            results.append({"path": raw, "ok": False, "error": str(exc)})
            continue
        content = res.get("content", "")
        encoded = content.encode("utf-8")
        remaining = max(0, max_bytes - used_bytes)
        truncated = bool(res.get("truncated"))
        if len(encoded) > remaining:
            content = encoded[:remaining].decode("utf-8", errors="ignore")
            encoded = content.encode("utf-8")
            truncated = True
        used_bytes += len(encoded)
        ok_count += 1
        results.append({
            "path": res.get("path"),
            "ok": True,
            "sha256": res.get("sha256"),
            "size_bytes": res.get("size_bytes"),
            "total_lines": res.get("total_lines"),
            "truncated": truncated,
            "content": content,
        })

    ag.log_tool_call(
        tool="repo_read_many", status="ok", size_bytes=used_bytes,
        duration_ms=(time.perf_counter() - t0) * 1000,
    )
    return {
        "results": results,
        "count": len(results),
        "succeeded": ok_count,
        "failed": len(results) - ok_count,
        "bytes_returned": used_bytes,
    }


def repo_write_many(files: list[dict[str, Any]]) -> dict[str, Any]:
    """Ghi tối đa 20 file trong 1 lần gọi, kiểm tra toàn bộ expected_sha256 TRƯỚC khi ghi bất kỳ file nào."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_write_many")
    if not isinstance(files, list) or not files:
        raise ValueError("[invalid_batch] files must be a non-empty list")
    if len(files) > _MAX_FILES:
        raise ValueError(f"[invalid_batch] At most {_MAX_FILES} files per call")

    total_chars = 0
    prepared: list[tuple[Any, str, str | None]] = []
    seen_paths: set[str] = set()
    try:
        for item in files:
            if not isinstance(item, dict) or "path" not in item or "content" not in item:
                raise SandboxError("invalid_batch", f"Each file item needs 'path' and 'content': {item!r}")
            content = item["content"]
            if not isinstance(content, str):
                raise SandboxError("invalid_batch", f"content must be a string for {item['path']!r}")
            total_chars += len(content)
            if total_chars > _MAX_TOTAL_WRITE_CHARS:
                raise SandboxError("invalid_batch", f"Total content exceeds {_MAX_TOTAL_WRITE_CHARS} characters")
            expected = item.get("expected_sha256")
            resolved = sb.resolve_safe_path(str(item["path"]), mode="write", must_exist=False)
            norm_key = os.path.normcase(str(resolved))
            if norm_key in seen_paths:
                raise SandboxError("invalid_batch", f"Duplicate target path in batch: {resolved.name}")
            seen_paths.add(norm_key)
            if resolved.exists():
                if not resolved.is_file():
                    raise SandboxError("invalid_ntfs_path", f"Target exists and is not a regular file: {resolved}")
                cur = sb.compute_file_meta(resolved)["sha256"]
                if not expected or str(expected).strip().lower() != cur.lower():
                    raise SandboxError("sha256_mismatch", f"expected_sha256 mismatch for {resolved.name}")
            elif expected:
                raise SandboxError("sha256_mismatch", f"expected_sha256 provided for non-existent file: {resolved}")
            prepared.append((resolved, content, str(expected) if expected else None))
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_write_many", status="denied", reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    results: list[dict[str, Any]] = []
    try:
        for resolved, content, expected in prepared:
            res = sb.atomic_write_text(resolved, content, expected_sha256=expected, create_backup=True)
            results.append({
                "path": str(resolved).replace("\\", "/"),
                "ok": True,
                "created": res["created"],
                "new_sha256": res["new_sha256"],
                "size_bytes": res["size_bytes"],
            })
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_write_many", status="denied", path=str(resolved), reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    ag.log_tool_call(
        tool="repo_write_many", status="ok", size_bytes=total_chars,
        duration_ms=(time.perf_counter() - t0) * 1000,
    )
    return {"results": results, "count": len(results), "succeeded": len(results), "failed": 0}

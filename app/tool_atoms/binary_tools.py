"""Tool atoms nhị phân theo chunk: repo_read_binary và repo_write_binary (base64, vượt giới hạn 64 KB text)."""
from __future__ import annotations

import base64
import binascii
import hashlib
import os
import tempfile
import time
from pathlib import Path
from typing import Any

import app.auth as _auth_mod
import app.sandbox as _sb_mod
from app.sandbox_atoms.ntfs_and_roots import SandboxError

_MAX_CHUNK_BYTES = 45_000


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def repo_read_binary(
    path: str,
    offset: int = 0,
    chunk_bytes: int = 32768,
) -> dict[str, Any]:
    """Đọc 1 chunk bytes của file bất kỳ (kể cả nhị phân) dưới dạng base64, kèm sha256 toàn file."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_read_binary")
    try:
        resolved = sb.resolve_safe_path(path, mode="read", must_exist=True)
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_read_binary", status="denied", path=path, reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc
    if not resolved.is_file():
        raise ValueError(f"[invalid_ntfs_path] Not a regular file: {resolved}")

    size = resolved.stat().st_size
    start = max(0, int(offset))
    want = max(1, min(int(chunk_bytes), _MAX_CHUNK_BYTES))
    if start > size:
        raise ValueError(f"[invalid_offset] offset {start} exceeds file size {size}")
    with resolved.open("rb") as fh:
        fh.seek(start)
        data = fh.read(want)
    end = start + len(data)
    ag.log_tool_call(
        tool="repo_read_binary", status="ok", path=str(resolved), size_bytes=len(data),
        duration_ms=(time.perf_counter() - t0) * 1000,
    )
    return {
        "path": str(resolved).replace("\\", "/"),
        "size_bytes": size,
        "sha256": _sha256_file(resolved),
        "offset": start,
        "bytes_returned": len(data),
        "next_offset": end,
        "eof": end >= size,
        "data_base64": base64.b64encode(data).decode("ascii"),
    }


def repo_write_binary(
    path: str,
    data_base64: str,
    append: bool = False,
    expected_sha256: str | None = None,
) -> dict[str, Any]:
    """Ghi 1 chunk base64: append=False tạo/ghi đè nguyên tử (kiểm expected_sha256 + backup), append=True nối tiếp."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_write_binary")
    try:
        data = base64.b64decode(str(data_base64), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"[invalid_base64] data_base64 is not valid base64: {exc}") from exc
    if len(data) > _MAX_CHUNK_BYTES:
        raise ValueError(f"[chunk_too_large] One chunk is at most {_MAX_CHUNK_BYTES} bytes, got {len(data)}")

    try:
        resolved = sb.resolve_safe_path(path, mode="write", must_exist=False)
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_write_binary", status="denied", path=path, reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    existed = resolved.exists()
    if existed and not resolved.is_file():
        raise ValueError(f"[invalid_ntfs_path] Target exists and is not a regular file: {resolved}")
    if append and not existed:
        raise ValueError("[append_requires_existing] append=true needs an existing file; send the first chunk with append=false")
    if existed and expected_sha256 is not None:
        cur = _sha256_file(resolved)
        if expected_sha256.strip().lower() != cur.lower():
            ag.log_tool_call(
                tool="repo_write_binary", status="denied", path=str(resolved),
                sha256_before=cur, reason="sha256_mismatch",
                duration_ms=(time.perf_counter() - t0) * 1000,
            )
            raise ValueError(f"[sha256_mismatch] SHA-256 mismatch for {resolved.name}")
    if existed and not append and expected_sha256 is None:
        raise ValueError(f"[sha256_mismatch] expected_sha256 is required to overwrite {resolved.name}")

    backup_path: Path | None = None
    if existed and not append:
        backup_path = sb.create_backup_snapshot(resolved)

    resolved.parent.mkdir(parents=True, exist_ok=True)
    if append:
        with resolved.open("ab") as fh:
            fh.write(data)
    else:
        tmp_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=str(resolved.parent),
                prefix=f".{resolved.name}.", suffix=".tmp", delete=False,
            ) as handle:
                tmp_name = handle.name
                handle.write(data)
            os.replace(tmp_name, resolved)
        except Exception:
            if tmp_name and os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    new_size = resolved.stat().st_size
    new_sha = _sha256_file(resolved)
    ag.log_tool_call(
        tool="repo_write_binary", status="ok", path=str(resolved), size_bytes=new_size,
        sha256_after=new_sha, duration_ms=(time.perf_counter() - t0) * 1000,
    )
    return {
        "path": str(resolved).replace("\\", "/"),
        "created": not existed,
        "appended": bool(append),
        "size_bytes": new_size,
        "sha256": new_sha,
        "backup_path": str(backup_path).replace("\\", "/") if backup_path else None,
    }

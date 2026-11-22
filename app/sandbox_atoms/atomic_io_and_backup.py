"""Atom tính metadata hash, chụp backup snapshot và ghi file nguyên tử giữ CRLF/LF."""
from __future__ import annotations

import hashlib
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.sandbox_atoms.ntfs_and_roots import SandboxError


def detect_newline(self: Any, raw_bytes: bytes) -> str:
    """Phát hiện chuẩn xuống dòng ('CRLF', 'LF' hoặc 'NONE') từ bytes gốc."""
    if b"\r\n" in raw_bytes:
        return "CRLF"
    if b"\n" in raw_bytes:
        return "LF"
    return "NONE"


def compute_file_meta(self: Any, path: Path) -> dict[str, Any]:
    """Tính sha256, size_bytes, total_lines và kiểu xuống dòng của file hiện có."""
    raw = path.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    return {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "size_bytes": len(raw),
        "total_lines": len(text.splitlines()),
        "newline": self.detect_newline(raw),
    }


def prune_backups(self: Any) -> int:
    """Xoay vòng thư mục backup, chỉ giữ tối đa settings.max_backups file mới nhất."""
    backup_dir = Path(self.settings.logs_dir) / "backups"
    if not backup_dir.is_dir():
        return 0
    files = [p for p in backup_dir.iterdir() if p.is_file()]
    limit = max(0, int(self.settings.max_backups))
    if len(files) <= limit:
        return 0
    stamped: list[tuple[int, str, Path]] = []
    for p in files:
        try:
            stamped.append((p.stat().st_mtime_ns, p.name, p))
        except FileNotFoundError:
            continue
    if len(stamped) <= limit:
        return 0
    stamped.sort(key=lambda item: (item[0], item[1]))
    removed = 0
    for _, _, old_file in stamped[: len(stamped) - limit]:
        old_file.unlink(missing_ok=True)
        removed += 1
    return removed


def create_backup_snapshot(self: Any, path: Path) -> Path | None:
    """Lưu bản sao snapshot vào logs/backups/ trước khi sửa hoặc ghi đè file."""
    if not path.is_file():
        return None
    backup_dir = Path(self.settings.logs_dir) / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    raw = path.read_bytes()
    sha8 = hashlib.sha256(raw).hexdigest()[:8]
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    safe_name = path.name.replace(":", "_")
    backup_path = backup_dir / f"{ts}_{sha8}_{safe_name}"
    backup_path.write_bytes(raw)
    self.prune_backups()
    return backup_path


def atomic_write_text(
    self: Any,
    path: Path,
    content: str,
    expected_sha256: str | None = None,
    create_backup: bool = True,
) -> dict[str, Any]:
    """Kiểm optimistic lock expected_sha256, backup và ghi nguyên tử bằng os.replace."""
    existed = path.exists()
    sha_before: str | None = None
    backup_path: Path | None = None
    target_newline = "NONE"

    if existed:
        if not path.is_file():
            raise SandboxError("invalid_ntfs_path", f"Target exists and is not a regular file: {path}")
        cur_meta = self.compute_file_meta(path)
        sha_before = cur_meta["sha256"]
        if not expected_sha256 or expected_sha256.strip().lower() != sha_before.lower():
            raise SandboxError(
                "sha256_mismatch",
                f"expected_sha256 mismatch for {path.name}: expected={expected_sha256!r}, actual={sha_before!r}",
            )
        target_newline = cur_meta["newline"]
        if create_backup:
            backup_path = self.create_backup_snapshot(path)
    elif expected_sha256:
        raise SandboxError(
            "sha256_mismatch",
            f"expected_sha256 provided for non-existent file: {path}",
        )

    normalized = content
    if target_newline == "CRLF":
        normalized = content.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")
    elif target_newline == "LF":
        normalized = content.replace("\r\n", "\n").replace("\r", "\n")

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_name = handle.name
            handle.write(normalized.encode("utf-8"))
        for attempt in range(3):
            try:
                os.replace(tmp_name, path)
                break
            except PermissionError:
                if attempt == 2:
                    raise
                time.sleep(0.025)
    except Exception:
        if tmp_name and os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise

    new_meta = self.compute_file_meta(path)
    return {
        "path": str(path),
        "created": not existed,
        "sha256_before": sha_before,
        "new_sha256": new_meta["sha256"],
        "size_bytes": new_meta["size_bytes"],
        "total_lines": new_meta["total_lines"],
        "backup_path": str(backup_path) if backup_path else None,
    }

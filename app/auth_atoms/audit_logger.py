"""Atom ghi audit log JSONL mọi lượt gọi tool và sự kiện từ chối xác thực."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _resolve_ip(explicit_ip: str | None) -> str:
    if explicit_ip:
        return explicit_ip
    try:
        from app.auth import CURRENT_CLIENT_IP

        return CURRENT_CLIENT_IP.get()
    except Exception:
        return "127.0.0.1"


def _resolve_user(explicit_user: str | None) -> str | None:
    if explicit_user:
        return explicit_user
    try:
        from app.auth import CURRENT_USER

        current = CURRENT_USER.get()
        return str(current.get("id")) if current else None
    except Exception:
        return None


def log_tool_call(
    self: Any,
    *,
    tool: str,
    status: str,
    ip: str | None = None,
    user: str | None = None,
    repo: str | None = None,
    path: str | None = None,
    size_bytes: int = 0,
    sha256_before: str | None = None,
    sha256_after: str | None = None,
    reason: str | None = None,
    duration_ms: float = 0.0,
) -> dict[str, Any]:
    """Ghi 1 bản ghi JSONL vào logs/calls.jsonl (không chứa secret hoặc nội dung file)."""
    record: dict[str, Any] = {
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ip": _resolve_ip(ip),
        "user": _resolve_user(user),
        "tool": tool,
        "repo": repo,
        "path": path,
        "bytes": int(size_bytes),
        "sha256_before": sha256_before,
        "sha256_after": sha256_after,
        "status": status,
        "reason": reason,
        "duration_ms": max(0.0, round(float(duration_ms), 2)),
    }
    log_dir = Path(self.settings.logs_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "calls.jsonl"
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with self._log_lock:
        with log_path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(line)
    return record


def log_auth_event(
    self: Any,
    *,
    ip: str,
    status: str,
    reason: str,
    user: str | None = None,
    duration_ms: float = 0.0,
) -> dict[str, Any]:
    """Ghi sự kiện auth_failed / ip_locked / rate_limited / admin_required vào logs/calls.jsonl."""
    return self.log_tool_call(
        tool="auth",
        status=status,
        ip=ip,
        user=user,
        reason=reason,
        duration_ms=duration_ms,
    )

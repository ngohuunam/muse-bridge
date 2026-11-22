"""Atom quản lý cấu hình Sandbox, Audit Log, IP Lockouts và Backup/Restore."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import app.auth as _auth_mod
import app.config as _cfg_mod
import app.sandbox as _sb_mod
from app.config import BASE_DIR, BridgeSettings

DEFAULT_CONFIG_PATH = BASE_DIR / "config.json"
_CONFIG_SAVE_LOCK = threading.Lock()


def _is_rel_ci(child: Path, parent: Path) -> bool:
    try:
        Path(os.path.normcase(str(child))).relative_to(Path(os.path.normcase(str(parent))))
        return True
    except ValueError:
        return False


def _validate_backup_filename(name: str) -> str:
    if (
        not name or Path(name).name != name
        or any(ch in name for ch in ("/", "\\", ":", "\x00"))
        or name in (".", "..")
    ):
        raise ValueError("Invalid backup filename")
    return name


def save_settings_to_disk(cfg: BridgeSettings, config_path: Path | None = None) -> Path:
    """Lưu cấu hình BridgeSettings hiện hành ra config.json (atomic, không ghi token admin)."""
    target = Path(config_path or DEFAULT_CONFIG_PATH)
    data = {
        "host": cfg.host,
        "port": int(cfg.port),
        "logs_dir": str(cfg.logs_dir),
        "read_roots": list(cfg.read_roots),
        "write_roots": list(cfg.write_roots),
        "denied_repos": list(cfg.denied_repos),
        "default_profile": cfg.default_profile,
        "profiles": [dict(p) for p in cfg.profiles],
        "users": [dict(u) for u in getattr(cfg, "users", [])],
        "tailscale_domain": cfg.tailscale_domain,
        "allowed_hosts": list(cfg.allowed_hosts),
        "rate_limit_per_minute": int(cfg.rate_limit_per_minute),
        "max_auth_failures": int(cfg.max_auth_failures),
        "auth_lockout_seconds": int(cfg.auth_lockout_seconds),
        "max_response_bytes": int(cfg.max_response_bytes),
        "max_backups": int(cfg.max_backups),
        "grep_timeout_seconds": int(cfg.grep_timeout_seconds),
        "default_test_timeout_seconds": int(cfg.default_test_timeout_seconds),
    }
    payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    with _CONFIG_SAVE_LOCK:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=str(target.parent),
                prefix=f".{target.name}.", suffix=".tmp", delete=False, newline="\n",
            ) as fh:
                tmp_name = fh.name
                fh.write(payload)
            os.replace(tmp_name, target)
        except Exception:
            if tmp_name and os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
    return target


def list_discovered_repos(cfg: BridgeSettings) -> list[dict[str, Any]]:
    """Quét thư mục con cấp 1 trong read_roots kèm trạng thái write/denied."""
    write_paths = [Path(p).resolve(strict=False) for p in cfg.write_roots]
    denied_paths = [Path(p).resolve(strict=False) for p in cfg.denied_repos]
    repos: list[dict[str, Any]] = []
    seen: set[str] = set()

    for root_str in cfg.read_roots:
        root_p = Path(root_str)
        if not root_p.is_dir():
            continue
        try:
            children = sorted(root_p.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for child in children:
            if not child.is_dir() or child.name.startswith("."):
                continue
            resolved = child.resolve(strict=False)
            key = os.path.normcase(str(resolved))
            if key in seen:
                continue
            seen.add(key)
            repos.append({
                "name": child.name,
                "path": str(resolved).replace("\\", "/"),
                "in_write": any(_is_rel_ci(resolved, wp) for wp in write_paths),
                "in_denied": any(_is_rel_ci(resolved, dp) for dp in denied_paths),
            })
    return repos


def _clean_path_list(items: Any) -> list[str]:
    if not isinstance(items, list):
        raise ValueError("Path list must be a JSON array")
    cleaned: list[str] = []
    for x in items:
        s = str(x).strip().replace("\\", "/")
        if s:
            _sb_mod.sandbox.validate_raw_path(s)
            cleaned.append(s)
    return cleaned


def update_sandbox_config(payload: dict[str, Any]) -> dict[str, Any]:
    """Cập nhật read_roots, write_roots, denied_repos và thông số bảo vệ."""
    cfg = _cfg_mod.settings
    if "read_roots" in payload:
        cfg.read_roots = _clean_path_list(payload["read_roots"])
    if "write_roots" in payload:
        cfg.write_roots = _clean_path_list(payload["write_roots"])
    if "denied_repos" in payload:
        cfg.denied_repos = _clean_path_list(payload["denied_repos"])
    for int_field, lo, hi in (
        ("rate_limit_per_minute", 1, 5000),
        ("max_auth_failures", 1, 100),
        ("auth_lockout_seconds", 5, 86400),
        ("max_backups", 5, 2000),
    ):
        if int_field in payload:
            setattr(cfg, int_field, max(lo, min(int(payload[int_field]), hi)))

    for target_cfg in (_sb_mod.sandbox.settings, _auth_mod.auth_guard.settings):
        target_cfg.read_roots = list(cfg.read_roots)
        target_cfg.write_roots = list(cfg.write_roots)
        target_cfg.denied_repos = list(cfg.denied_repos)
        target_cfg.rate_limit_per_minute = cfg.rate_limit_per_minute
        target_cfg.max_auth_failures = cfg.max_auth_failures
        target_cfg.auth_lockout_seconds = cfg.auth_lockout_seconds
        target_cfg.max_backups = cfg.max_backups

    save_settings_to_disk(cfg)
    _auth_mod.auth_guard.log_tool_call(tool="admin_update_sandbox", status="ok")
    return {
        "read_roots": list(cfg.read_roots),
        "write_roots": list(cfg.write_roots),
        "denied_repos": list(cfg.denied_repos),
        "rate_limit_per_minute": cfg.rate_limit_per_minute,
        "max_auth_failures": cfg.max_auth_failures,
        "auth_lockout_seconds": cfg.auth_lockout_seconds,
        "max_backups": cfg.max_backups,
        "discovered_repos": list_discovered_repos(cfg),
    }


def query_audit_logs(
    limit: int = 100,
    status_filter: str = "",
    tool_filter: str = "",
    search: str = "",
) -> dict[str, Any]:
    """Đọc logs/calls.jsonl, tính KPI và danh sách IP đang bị khoá."""
    ag = _auth_mod.auth_guard
    log_path = Path(ag.settings.logs_dir) / "calls.jsonl"
    stats = {"total": 0, "ok": 0, "denied": 0, "auth_failed": 0, "ip_locked": 0, "rate_limited": 0, "other": 0}
    matched: list[dict[str, Any]] = []
    q = search.strip().lower()
    st_f = status_filter.strip().lower()
    tl_f = tool_filter.strip().lower()
    try:
        clamped_limit = max(1, min(int(limit), 500))
    except (TypeError, ValueError):
        clamped_limit = 100
    buf: deque[dict[str, Any]] = deque(maxlen=clamped_limit)

    if log_path.is_file():
        with log_path.open("r", encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                if not raw.strip():
                    continue
                try:
                    rec = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                stats["total"] += 1
                st_val = str(rec.get("status", "")).lower()
                if st_val in stats:
                    stats[st_val] += 1
                else:
                    stats["other"] += 1
                if st_f and st_val != st_f:
                    continue
                if tl_f and str(rec.get("tool", "")).lower() != tl_f:
                    continue
                if q and q not in raw.lower():
                    continue
                buf.append(rec)
    matched = list(reversed(buf))

    now = time.time()
    locked_ips: list[dict[str, Any]] = []
    with ag._state_lock:
        for ip, unlock_at in list(ag._lockouts.items()):
            rem = round(unlock_at - now, 1)
            if rem > 0:
                locked_ips.append({
                    "ip": ip,
                    "remaining_seconds": rem,
                    "failures": len(ag._failures.get(ip, [])),
                })

    return {"logs": matched, "stats": stats, "locked_ips": locked_ips}


def unlock_client_ip(ip: str) -> dict[str, Any]:
    """Mở khoá IP đang bị brute-force lock (hoặc '*' cho toàn bộ)."""
    ag = _auth_mod.auth_guard
    clean_ip = (ip or "").strip()
    if not clean_ip:
        raise ValueError("IP must not be empty")
    if clean_ip == "*":
        with ag._state_lock:
            count = len(ag._lockouts)
            ag._lockouts.clear()
            ag._failures.clear()
        ag.log_tool_call(tool="admin_unlock_ip", status="ok", path="*")
        return {"unlocked": "*", "cleared_count": count}
    ag.clear_auth_failures(clean_ip)
    ag.log_tool_call(tool="admin_unlock_ip", status="ok", path=clean_ip)
    return {"unlocked": clean_ip, "cleared_count": 1}


def list_and_preview_backups(preview_name: str | None = None) -> dict[str, Any]:
    """Liệt kê snapshot trong logs/backups/ và xem trước nội dung khi truyền preview_name."""
    backup_dir = Path(_sb_mod.sandbox.settings.logs_dir) / "backups"
    backups: list[dict[str, Any]] = []
    if backup_dir.is_dir():
        stamped: list[tuple[int, str, Path, os.stat_result]] = []
        for p in backup_dir.iterdir():
            if not p.is_file():
                continue
            try:
                st = p.stat()
                stamped.append((st.st_mtime_ns, p.name, p, st))
            except FileNotFoundError:
                continue
        stamped.sort(key=lambda item: (item[0], item[1]), reverse=True)
        for _, name, _, st in stamped[:200]:
            backups.append({
                "name": name,
                "size_bytes": st.st_size,
                "modified_utc": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            })

    preview: dict[str, Any] | None = None
    if preview_name:
        _validate_backup_filename(preview_name)
        target = backup_dir / preview_name
        if not target.is_file():
            raise ValueError(f"Backup not found: {preview_name}")
        raw = target.read_bytes()
        is_bin = b"\x00" in raw[:8192]
        preview = {
            "name": preview_name,
            "size_bytes": len(raw),
            "is_binary": is_bin,
            "content": (
                f"[binary_preview_disabled] Binary file ({len(raw)} bytes) cannot be previewed as UTF-8 text."
                if is_bin
                else raw[:65536].decode("utf-8", errors="replace")
            ),
            "truncated": False if is_bin else len(raw) > 65536,
        }
    return {"backups": backups, "preview": preview}


def restore_backup_file(backup_name: str, target_path: str) -> dict[str, Any]:
    """Khôi phục nguyên tử (lossless bytes) một bản snapshot từ logs/backups/ vào target_path hợp lệ."""
    sb = _sb_mod.sandbox
    _validate_backup_filename(backup_name)
    backup_file = Path(sb.settings.logs_dir) / "backups" / backup_name
    if not backup_file.is_file():
        raise ValueError(f"Backup file not found: {backup_name}")

    safe_target = sb.resolve_safe_path(target_path, mode="write", must_exist=False)
    if safe_target.exists() and not safe_target.is_file():
        raise ValueError(f"Target exists and is not a regular file: {safe_target}")

    sha_before: str | None = None
    backup_path: Path | None = None
    if safe_target.is_file():
        sha_before = sb.compute_file_meta(safe_target)["sha256"]
        backup_path = sb.create_backup_snapshot(safe_target)

    raw = backup_file.read_bytes()
    safe_target.parent.mkdir(parents=True, exist_ok=True)
    tmp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=str(safe_target.parent),
            prefix=f".{safe_target.name}.", suffix=".tmp", delete=False,
        ) as fh:
            tmp_name = fh.name
            fh.write(raw)
        os.replace(tmp_name, safe_target)
    except Exception:
        if tmp_name and os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise

    new_sha = hashlib.sha256(raw).hexdigest()
    _auth_mod.auth_guard.log_tool_call(
        tool="admin_restore", status="ok", path=str(safe_target),
        size_bytes=len(raw), sha256_before=sha_before, sha256_after=new_sha,
    )
    return {
        "restored_from": backup_name,
        "path": str(safe_target).replace("\\", "/"),
        "new_sha256": new_sha,
        "backup_path": str(backup_path) if backup_path else None,
    }

"""Atom Multi-User & Guest (v0.6.0): role gate, allowlist profile, lookup token, kiểm hạn user."""
from __future__ import annotations

import hmac
import re
import time
from datetime import datetime, timezone
from typing import Any

READ_TOOLS: frozenset[str] = frozenset({
    "repo_list", "repo_read", "repo_grep",
    "repo_read_many", "repo_read_binary",
})

_USER_TOOLS = READ_TOOLS | {"repo_write", "repo_replace", "repo_write_many", "repo_write_binary"}

ADMIN_API_PATHS: frozenset[str] = frozenset({
    "/ui/api/domain", "/api/admin/domain",
    "/ui/api/funnel", "/api/admin/funnel",
    "/ui/api/sandbox", "/api/admin/sandbox",
    "/ui/api/profiles", "/api/admin/profiles",
    "/ui/api/profiles/toggle", "/api/admin/profiles/toggle",
    "/ui/api/profiles/delete", "/api/admin/profiles/delete",
    "/ui/api/browse", "/api/admin/browse",
    "/ui/api/token/rotate", "/api/admin/token/rotate",
    "/ui/api/kill-switch", "/api/admin/kill-switch",
    "/ui/api/unlock-ip", "/api/admin/unlock-ip",
    "/ui/api/logs", "/api/admin/logs",
    "/ui/api/backups", "/api/admin/backups",
    "/ui/api/backups/restore", "/api/admin/backups/restore",
    "/ui/api/users", "/api/admin/users",
})

_ID_RE = re.compile(r"[^a-z0-9_-]+")


def slugify_id(raw: str) -> str:
    """Chuẩn hoá id user/profile về [a-z0-9_-]."""
    s = _ID_RE.sub("-", str(raw or "").strip().lower()).strip("-_")
    return s or "user"


def is_admin_api_path(path: str) -> bool:
    """Path Admin API đòi role admin (cả alias /api/admin/** và các path /ui/api/* nhóm admin)."""
    p = (path or "").split("?", 1)[0].rstrip("/")
    return p in ADMIN_API_PATHS or p.startswith("/api/admin/")


def owner_identity() -> dict[str, Any]:
    """Danh tính ngầm định cho token MUSE_BRIDGE_TOKEN trong .env (tương thích ngược)."""
    return {
        "id": "owner", "name": "Owner", "role": "admin",
        "allowed_profiles": [], "rate_limit_per_minute": None,
    }


def normalize_users(raw: Any) -> list[dict[str, Any]]:
    """Dọn schema mảng users từ config.json: id slug, role guest|user, allowlist list, enabled bool."""
    cleaned: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw or []:
        if not isinstance(item, dict) or not item.get("token"):
            continue
        if not (str(item.get("id") or "").strip() or str(item.get("name") or "").strip()):
            continue
        uid = slugify_id(str(item.get("id") or item.get("name")))
        if uid in seen or uid == "owner":
            continue
        seen.add(uid)
        role = "user" if str(item.get("role") or "guest").strip().lower() == "user" else "guest"
        allowed_raw = item.get("allowed_profiles")
        if isinstance(allowed_raw, str):
            allowed_raw = [allowed_raw]
        profiles: list[str] = []
        for pid in allowed_raw or []:
            pid = slugify_id(str(pid))
            if pid and pid not in profiles:
                profiles.append(pid)
        rate = item.get("rate_limit_per_minute")
        parsed_rate: int | None = None
        if rate is not None and not isinstance(rate, bool) and str(rate).strip() != "":
            try:
                rv = int(rate)
                if rv > 0:
                    parsed_rate = min(rv, 5000)
            except (TypeError, ValueError):
                parsed_rate = None
        cleaned.append({
            "id": uid,
            "name": str(item.get("name") or uid).strip(),
            "role": role,
            "token": str(item["token"]).strip(),
            "allowed_profiles": profiles,
            "rate_limit_per_minute": parsed_rate,
            "expires_at": str(item.get("expires_at") or "").strip() or None,
            "enabled": bool(item.get("enabled", True)),
            "created_at": str(item.get("created_at") or "").strip() or None,
        })
    return cleaned


def find_user_by_token(self: Any, provided: str) -> dict[str, Any] | None:
    """Tìm user có token khớp provided (so sánh constant-time từng token trong settings.users)."""
    if not provided:
        return None
    for user in normalize_users(getattr(self.settings, "users", None)):
        if hmac.compare_digest(str(user["token"]).encode("utf-8"), provided.encode("utf-8")):
            return user
    return None


def assert_user_active(user: dict[str, Any], now: float | None = None) -> str | None:
    """Trả None nếu user enabled và chưa hết hạn; ngược lại 'user_disabled' / 'user_expired' / 'invalid_expires_at'."""
    if not user.get("enabled", True):
        return "user_disabled"
    expires = str(user.get("expires_at") or "").strip()
    if expires:
        try:
            exp = datetime.fromisoformat(expires.replace("Z", "+00:00"))
        except ValueError:
            return "invalid_expires_at"  # fail-closed: hạn sửa/gõ sai KHÔNG được coi là vô hạn
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        ts = time.time() if now is None else float(now)
        if ts >= exp.timestamp():
            return "user_expired"
    return None


def profile_allowed(user: dict[str, Any] | None, profile_id: str) -> bool:
    """Kiểm membership theo ID của profile trong cấu hình, không suy ra từ path thô."""
    if user is None or user.get("role") == "admin":
        return True
    allowed = user.get("allowed_profiles") or []
    return profile_id.lower() in allowed or (user.get("role") == "user" and not allowed)


def assert_tool_allowed(self: Any, user: dict[str, Any] | None, tool: str) -> None:
    """Gate theo role; kiểm quyền path riêng trong resolver canonical."""
    if user is None or user.get("role") == "admin":
        return
    tools = _USER_TOOLS if user.get("role") == "user" else READ_TOOLS
    if tool not in tools:
        _deny(self, user, tool, "tool_denied_for_role")
        raise ValueError(f"[tool_denied_for_role] Tool `{tool}` is not allowed for this role.")


def _deny(guard: Any, user: dict[str, Any], tool: str, reason: str) -> None:
    """Ghi audit log khi gate từ chối (best-effort, không làm gãy luồng raise)."""
    try:
        guard.log_tool_call(tool=tool, status="denied", reason=reason, user=str(user.get("id")))
    except Exception:
        pass

__all__ = [
    "READ_TOOLS", "ADMIN_API_PATHS", "slugify_id", "is_admin_api_path",
    "owner_identity", "normalize_users", "find_user_by_token",
    "assert_user_active", "profile_allowed", "assert_tool_allowed",
]

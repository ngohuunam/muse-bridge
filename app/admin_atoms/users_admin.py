"""Atom quản lý user/guest qua Admin API (v0.6.0): CRUD users, token plaintext lưu config.json."""
from __future__ import annotations

import secrets
import time
from datetime import datetime
from typing import Any

import app.auth as _auth_mod
import app.config as _cfg_mod
import app.sandbox as _sb_mod
from app.admin_atoms.sandbox_and_backups import save_settings_to_disk
from app.auth_atoms.user_store import normalize_users, slugify_id

_VALID_ROLES = ("guest", "user")


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _get_cfg(cfg: Any = None) -> Any:
    return cfg or _cfg_mod.settings


def _gen_token(role: str) -> str:
    return f"mb_{role[0]}_{secrets.token_hex(16)}"


def _persist(cfg: Any) -> None:
    cfg.users = normalize_users(cfg.users)
    if cfg is _cfg_mod.settings:
        users_copy = [dict(u) for u in cfg.users]
        _auth_mod.auth_guard.settings.users = users_copy
        _sb_mod.sandbox.settings.users = [dict(u) for u in cfg.users]
    save_settings_to_disk(cfg)


def _parse_rate(value: Any) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    if isinstance(value, bool):
        raise ValueError("[invalid_user] rate_limit_per_minute must be an integer between 1 and 5000.")
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("[invalid_user] rate_limit_per_minute must be an integer between 1 and 5000.") from exc
    if parsed < 1 or parsed > 5000:
        raise ValueError("[invalid_user] rate_limit_per_minute must be between 1 and 5000.")
    return parsed


def _audit(reason: str, user_id: str | None = None) -> None:
    _auth_mod.auth_guard.log_tool_call(tool="admin_users", status="ok", reason=reason, user=user_id)


def _parse_expiry(value: Any) -> str | None:
    """Chuẩn hoá `expires_at`: rỗng → None; sai ISO-8601 → `[invalid_user]` (chặn từ nguồn)."""
    text = str(value or "").strip()
    if not text:
        return None
    try:
        datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"[invalid_user] expires_at must be ISO-8601 (got `{text}`).") from None
    return text


def _validate_profiles(cfg: Any, allowed: list[str]) -> list[str]:
    known = {str(p.get("id")).lower() for p in cfg.profiles}
    for pid in allowed:
        if pid not in known:
            raise ValueError(f"[invalid_user] Unknown profile `{pid}` in allowed_profiles.")
    return allowed


def list_users(cfg: Any = None) -> dict[str, Any]:
    """Liệt kê toàn bộ user (đủ trường kể cả token — chỉ role admin gọi được qua middleware)."""
    users = normalize_users(_get_cfg(cfg).users)
    return {"users": users, "count": len(users)}


def create_user(body: dict[str, Any], cfg: Any = None) -> dict[str, Any]:
    """Tạo user mới (role guest|user), sinh token `mb_<r>_<32hex>` và lưu ngay vào config.json."""
    target = _get_cfg(cfg)
    name = str(body.get("name") or "").strip()
    role = str(body.get("role") or "guest").strip().lower()
    if not name or role not in _VALID_ROLES:
        raise ValueError("[invalid_user] `name` is required and `role` must be guest|user.")
    users = normalize_users(target.users)
    uid = slugify_id(str(body.get("id") or name))
    if uid == "owner":
        raise ValueError("[invalid_user] User id `owner` is reserved.")
    if any(u["id"] == uid for u in users):
        raise ValueError(f"[duplicate_user] User id `{uid}` already exists.")
    allowed_raw = body.get("allowed_profiles")
    if isinstance(allowed_raw, str):
        allowed_raw = [allowed_raw]
    profiles = _validate_profiles(target, [slugify_id(p) for p in (allowed_raw or []) if slugify_id(p)])
    if role == "guest" and not profiles:
        raise ValueError("[invalid_user] guest requires at least one profile in allowed_profiles.")
    rate = _parse_rate(body.get("rate_limit_per_minute"))
    user = {
        "id": uid,
        "name": name,
        "role": role,
        "token": _gen_token(role),
        "allowed_profiles": profiles,
        "rate_limit_per_minute": rate,
        "expires_at": _parse_expiry(body.get("expires_at")),
        "enabled": bool(body.get("enabled", True)),
        "created_at": _now_iso(),
    }
    users.append(user)
    target.users = users
    _persist(target)
    _audit("create", uid)
    return {"created": True, "user": dict(user)}


def rotate_user_token(user_id: str, cfg: Any = None) -> dict[str, Any]:
    """Sinh token mới cho user (token cũ hết hiệu lực ngay)."""
    target = _get_cfg(cfg)
    users = normalize_users(target.users)
    for u in users:
        if u["id"] == slugify_id(user_id):
            u["token"] = _gen_token(u["role"])
            target.users = users
            _persist(target)
            _audit("rotate", u["id"])
            return {"rotated": True, "user": dict(u)}
    raise ValueError(f"[user_not_found] No user with id `{user_id}`.")


def update_user(user_id: str, body: dict[str, Any], cfg: Any = None) -> dict[str, Any]:
    """Sửa thuộc tính user: name, allowed_profiles, expires_at, rate_limit_per_minute, enabled."""
    target = _get_cfg(cfg)
    users = normalize_users(target.users)
    for u in users:
        if u["id"] != slugify_id(user_id):
            continue
        if "name" in body:
            clean_name = str(body.get("name") or "").strip()
            if not clean_name:
                raise ValueError("[invalid_user] `name` must not be empty.")
            u["name"] = clean_name
        if "allowed_profiles" in body:
            allowed_raw = body.get("allowed_profiles")
            if isinstance(allowed_raw, str):
                allowed_raw = [allowed_raw]
            profiles = _validate_profiles(
                target, [slugify_id(p) for p in (allowed_raw or []) if slugify_id(p)]
            )
            if u["role"] == "guest" and not profiles:
                raise ValueError("[invalid_user] guest requires at least one profile.")
            u["allowed_profiles"] = profiles
        if "expires_at" in body:
            u["expires_at"] = _parse_expiry(body.get("expires_at"))
        if "rate_limit_per_minute" in body:
            u["rate_limit_per_minute"] = _parse_rate(body.get("rate_limit_per_minute"))
        if "enabled" in body:
            u["enabled"] = bool(body.get("enabled"))
        target.users = users
        _persist(target)
        _audit("update", u["id"])
        return {"updated": True, "user": dict(u)}
    raise ValueError(f"[user_not_found] No user with id `{user_id}`.")


def delete_user(user_id: str, cfg: Any = None) -> dict[str, Any]:
    """Xoá user khỏi config.json (token của user đó hết hiệu lực ngay)."""
    target = _get_cfg(cfg)
    users = normalize_users(target.users)
    uid = slugify_id(user_id)
    remaining = [u for u in users if u["id"] != uid]
    if len(remaining) == len(users):
        raise ValueError(f"[user_not_found] No user with id `{user_id}`.")
    target.users = remaining
    _persist(target)
    _audit("delete", uid)
    return {"deleted": True, "id": uid}

__all__ = ["list_users", "create_user", "rotate_user_token", "update_user", "delete_user"]

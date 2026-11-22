"""Atom quản lý Multi-Profile đích cho Agent và trình duyệt thư mục ổ đĩa cho UI."""
from __future__ import annotations

import os
import re
import string
from pathlib import Path
from typing import Any

import app.auth as _auth_mod
import app.config as _cfg_mod
import app.sandbox as _sb_mod
from app.admin_atoms.sandbox_and_backups import save_settings_to_disk
from app.auth_atoms.user_store import normalize_users
from app.config import BridgeSettings

_ID_RE = re.compile(r"[^a-z0-9_-]+")


def _slugify(raw: str) -> str:
    s = _ID_RE.sub("-", raw.strip().lower()).strip("-_")
    return s or "target"


def _norm_dir(raw_path: str) -> str:
    return str(Path(raw_path).resolve(strict=False)).replace("\\", "/")


def _norm_mode(raw: Any) -> str:
    """Chuẩn hoá mode profile về 'ro' | 'rw' | 'rwd' (đọc / đọc+ghi / đọc+ghi+xoá)."""
    text = str(raw or "rw").strip().lower()
    if text in ("rwd", "rw+d", "rwx", "delete", "full"):
        return "rwd"
    if text in ("ro", "read", "readonly", "r"):
        return "ro"
    return "rw"


def ensure_default_profiles(cfg: BridgeSettings) -> list[dict[str, Any]]:
    """Đảm bảo danh sách profiles được khởi tạo sạch từ cấu hình hiện tại."""
    cleaned: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    if not cfg.profiles:
        for idx, wr in enumerate(cfg.write_roots):
            norm_p = _norm_dir(wr)
            pid = _slugify(Path(norm_p).name)
            if pid in seen_ids:
                pid = f"{pid}-{idx + 1}"
            seen_ids.add(pid)
            cleaned.append({
                "id": pid,
                "name": Path(norm_p).name or pid,
                "path": norm_p,
                "mode": "rw",
                "enabled": True,
                "is_default": pid == cfg.default_profile or (not cfg.default_profile and idx == 0),
                "description": "",
            })
    else:
        for item in cfg.profiles:
            if not isinstance(item, dict) or not item.get("path"):
                continue
            pid = _slugify(str(item.get("id") or Path(str(item["path"])).name))
            if pid in seen_ids:
                continue
            seen_ids.add(pid)
            mode = _norm_mode(item.get("mode"))
            cleaned.append({
                "id": pid,
                "name": str(item.get("name") or pid).strip(),
                "path": _norm_dir(str(item["path"])),
                "mode": mode,
                "enabled": bool(item.get("enabled", True)),
                "is_default": bool(item.get("is_default", pid == cfg.default_profile)),
                "description": str(item.get("description") or "").strip(),
            })

    default_assigned = False
    for p in cleaned:
        if p["is_default"] and not default_assigned:
            default_assigned = True
            cfg.default_profile = p["id"]
        else:
            p["is_default"] = False
    if cleaned and not default_assigned:
        cleaned[0]["is_default"] = True
        cfg.default_profile = cleaned[0]["id"]

    cfg.profiles = cleaned
    return cleaned


def sync_roots_from_profiles(cfg: BridgeSettings) -> None:
    """Đồng bộ read_roots, write_roots và lưu config.json khi thay đổi profiles."""
    ensure_default_profiles(cfg)
    from app.sandbox_atoms.ntfs_and_roots import _profile_level

    read_norm = [_norm_dir(r) for r in cfg.read_roots]
    write_norm = [_norm_dir(w) for w in cfg.write_roots]

    def _is_under_any(target: str, roots: list[str]) -> bool:
        t_ci = os.path.normcase(target)
        for rt in roots:
            r_ci = os.path.normcase(rt)
            if t_ci == r_ci or t_ci.startswith(r_ci.rstrip("/\\") + os.sep):
                return True
        return False

    for p in cfg.profiles:
        p_path = p["path"]
        p_ci = os.path.normcase(p_path)
        if p["enabled"]:
            if not _is_under_any(p_path, read_norm):
                read_norm.append(p_path)
            if _profile_level(p) >= 1 and not _is_under_any(p_path, write_norm):
                write_norm.append(p_path)
            elif _profile_level(p) < 1:
                write_norm = [w for w in write_norm if os.path.normcase(w) != p_ci]
        else:
            write_norm = [w for w in write_norm if os.path.normcase(w) != p_ci]

    cfg.read_roots = [r.replace("\\", "/") for r in dict.fromkeys(read_norm)]
    cfg.write_roots = [w.replace("\\", "/") for w in dict.fromkeys(write_norm)]

    for target_cfg in (_sb_mod.sandbox.settings, _auth_mod.auth_guard.settings):
        target_cfg.read_roots = list(cfg.read_roots)
        target_cfg.write_roots = list(cfg.write_roots)
        target_cfg.default_profile = cfg.default_profile
        target_cfg.profiles = [dict(x) for x in cfg.profiles]

    save_settings_to_disk(cfg)


def upsert_profile(payload: dict[str, Any]) -> dict[str, Any]:
    """Thêm mới hoặc cập nhật một Profile đích cho Agent và lưu config.json."""
    cfg = _cfg_mod.settings
    ensure_default_profiles(cfg)

    raw_path = str(payload.get("path") or "").strip()
    if not raw_path:
        raise ValueError("Profile path must not be empty")
    _sb_mod.sandbox.validate_raw_path(raw_path)
    resolved = Path(raw_path).resolve(strict=False)
    if not resolved.is_dir():
        raise ValueError(f"Target folder does not exist: {raw_path}")

    norm_p = str(resolved).replace("\\", "/")
    pid = _slugify(str(payload.get("id") or resolved.name))
    name = str(payload.get("name") or resolved.name or pid).strip()
    mode = _norm_mode(payload.get("mode"))
    enabled = bool(payload.get("enabled", True))
    is_default = bool(payload.get("is_default", False))
    desc = str(payload.get("description") or "").strip()

    new_item = {
        "id": pid, "name": name, "path": norm_p, "mode": mode,
        "enabled": enabled, "is_default": is_default, "description": desc,
    }
    replaced = False
    for i, existing in enumerate(cfg.profiles):
        if existing["id"] == pid:
            cfg.profiles[i] = new_item
            replaced = True
            break
    if not replaced:
        cfg.profiles.append(new_item)

    if is_default or len(cfg.profiles) == 1:
        for p in cfg.profiles:
            p["is_default"] = (p["id"] == pid)
        cfg.default_profile = pid

    sync_roots_from_profiles(cfg)
    _auth_mod.auth_guard.log_tool_call(tool="admin_upsert_profile", status="ok", repo=pid, path=norm_p)
    return {
        "profile": new_item,
        "profiles": list(cfg.profiles),
        "default_profile": cfg.default_profile,
        "read_roots": list(cfg.read_roots),
        "write_roots": list(cfg.write_roots),
    }


def toggle_profile_state(profile_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Tạm dừng/Tiếp tục (enabled), đổi quyền (rw/ro) hoặc đặt mặc định cho Profile."""
    cfg = _cfg_mod.settings
    ensure_default_profiles(cfg)
    pid = _slugify(profile_id)
    found: dict[str, Any] | None = None
    for p in cfg.profiles:
        if p["id"] == pid:
            found = p
            break
    if found is None:
        raise ValueError(f"Profile not found: {profile_id}")

    if "enabled" in payload:
        found["enabled"] = bool(payload["enabled"])
    if "mode" in payload:
        found["mode"] = _norm_mode(payload["mode"])
    if payload.get("is_default"):
        for p in cfg.profiles:
            p["is_default"] = (p["id"] == pid)
        cfg.default_profile = pid

    sync_roots_from_profiles(cfg)
    _auth_mod.auth_guard.log_tool_call(
        tool="admin_toggle_profile", status="ok", repo=pid,
        path=f"enabled={found['enabled']},mode={found['mode']}",
    )
    return {"profile": found, "profiles": list(cfg.profiles), "default_profile": cfg.default_profile}


def delete_profile(profile_id: str) -> dict[str, Any]:
    """Xoá một Profile đích khỏi danh sách và lưu config.json."""
    cfg = _cfg_mod.settings
    ensure_default_profiles(cfg)
    pid = _slugify(profile_id)
    before = len(cfg.profiles)
    removed = [p for p in cfg.profiles if p["id"] == pid]
    cfg.profiles = [p for p in cfg.profiles if p["id"] != pid]
    if len(cfg.profiles) == before:
        raise ValueError(f"Profile not found: {profile_id}")

    for rem in removed:
        rem_ci = os.path.normcase(rem["path"])
        cfg.write_roots = [w for w in cfg.write_roots if os.path.normcase(_norm_dir(w)) != rem_ci]

    if cfg.default_profile == pid:
        cfg.default_profile = cfg.profiles[0]["id"] if cfg.profiles else ""
        if cfg.profiles:
            cfg.profiles[0]["is_default"] = True

    sync_roots_from_profiles(cfg)
    referenced_by = [
        u["id"] for u in normalize_users(getattr(cfg, "users", []))
        if pid in (u.get("allowed_profiles") or [])
    ]
    _auth_mod.auth_guard.log_tool_call(tool="admin_delete_profile", status="ok", repo=pid)
    return {
        "deleted": pid,
        "profiles": list(cfg.profiles),
        "default_profile": cfg.default_profile,
        "referenced_by_users": referenced_by,
    }


def browse_directories(raw_path: str | None = None) -> dict[str, Any]:
    """Liệt kê ổ đĩa Windows hoặc các thư mục con để chọn làm folder đích trên UI."""
    clean = (raw_path or "").strip()
    if not clean or clean in ("@drives", "drives"):
        if os.name == "nt":
            drives = [f"{ch}:/" for ch in string.ascii_uppercase if os.path.exists(f"{ch}:\\")]
        else:
            drives = ["/"]
        return {"current": "", "parent": None, "dirs": [{"name": d, "path": d} for d in drives]}

    _sb_mod.sandbox.validate_raw_path(clean)
    target = Path(clean).resolve(strict=False)
    if not target.is_dir():
        raise ValueError(f"Directory does not exist: {clean}")

    dirs: list[dict[str, str]] = []
    skip_names = {"$recycle.bin", "system volume information", "recovery"}
    try:
        children = sorted(target.iterdir(), key=lambda p: p.name.lower())
    except OSError as exc:
        raise ValueError(f"Cannot list directory {clean}: {exc}") from exc

    for child in children:
        if child.name.lower() in skip_names:
            continue
        try:
            if child.is_dir():
                dirs.append({"name": child.name, "path": str(child).replace("\\", "/")})
        except OSError:
            continue
        if len(dirs) >= 200:
            break

    parent_str = "" if target.parent == target else str(target.parent).replace("\\", "/")
    return {"current": str(target).replace("\\", "/"), "parent": parent_str, "dirs": dirs}

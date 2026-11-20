"""Atom chuẩn hóa đường dẫn Windows NTFS, định tuyến Profile đích và kiểm tra read/write roots."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any


class SandboxError(ValueError):
    """Lỗi vi phạm ranh giới sandbox kèm mã lỗi chuẩn."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"[{code}] {message}")


def _is_relative_ci(child: Path, parent: Path) -> bool:
    """So sánh quan hệ cha-con không phân biệt hoa thường trên Windows."""
    c_norm = Path(os.path.normcase(str(child)))
    p_norm = Path(os.path.normcase(str(parent)))
    try:
        c_norm.relative_to(p_norm)
        return True
    except ValueError:
        return False


def _find_profile_by_id(self: Any, pid: str) -> dict[str, Any] | None:
    target = pid.strip().lower()
    for p in getattr(self.settings, "profiles", []) or []:
        if str(p.get("id", "")).lower() == target:
            return p
    return None


def _get_default_profile(self: Any) -> dict[str, Any] | None:
    profiles = list(getattr(self.settings, "profiles", []) or [])
    def_id = str(getattr(self.settings, "default_profile", "") or "").lower()
    for p in profiles:
        if p.get("is_default") or (def_id and str(p.get("id", "")).lower() == def_id):
            return p
    return profiles[0] if profiles else None


MODE_LEVELS: dict[str, int] = {"read": 0, "write": 1, "delete": 2}
_PROFILE_MODE_LEVEL: dict[str, int] = {"ro": 0, "rw": 1, "rwd": 2}


def _profile_level(prof: dict[str, Any]) -> int:
    """Quy đổi mode của profile ('ro' | 'rw' | 'rwd') thành cấp quyền số."""
    return _PROFILE_MODE_LEVEL.get(str(prof.get("mode", "rw")).lower(), 1)


def _assert_profile_allows(prof: dict[str, Any], mode: str) -> None:
    """Chặn nếu profile đang tạm dừng hoặc không đủ cấp quyền cho hành động."""
    if not prof.get("enabled", True):
        raise SandboxError("profile_paused", f"Target profile {prof.get('id')!r} is currently paused")
    need = MODE_LEVELS.get(mode, 0)
    have = _profile_level(prof)
    if need > have:
        label = str(prof.get("mode", "rw")).upper()
        raise SandboxError(
            "delete_not_allowed" if mode == "delete" else "outside_allowed_roots",
            f"Target profile {prof.get('id')!r} is {label}; '{mode}' operation requires a higher level",
        )


def list_profiles(self: Any) -> list[dict[str, Any]]:
    """Trả danh sách các profile đích hiện đang bật trong cấu hình."""
    return [
        {
            "id": p.get("id"),
            "name": p.get("name"),
            "path": p.get("path"),
            "mode": p.get("mode", "rw"),
            "is_default": bool(p.get("is_default", False)),
            "description": p.get("description", ""),
        }
        for p in (getattr(self.settings, "profiles", []) or [])
        if p.get("enabled", True)
    ]


def resolve_profile_or_path(self: Any, raw_path: str, mode: str = "read") -> str:
    """Giải mã alias @profile / relative path thành đường dẫn tuyệt đối và kiểm tra pause."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        return raw_path
    if "\x00" in raw_path:
        raise SandboxError("invalid_ntfs_path", "Null byte forbidden in path")

    text = raw_path.lstrip()
    profiles = list(getattr(self.settings, "profiles", []) or [])
    expanded = raw_path

    if text.startswith("@"):
        rest = text[1:]
        pid, _, sub = rest.replace("\\", "/").partition("/")
        prof = _find_profile_by_id(self, pid)
        if prof is None:
            raise SandboxError("outside_allowed_roots", f"Unknown target profile: @{pid}")
        _assert_profile_allows(prof, mode)
        expanded = str(Path(prof["path"]) / sub) if sub else str(Path(prof["path"]))
    elif not Path(text).is_absolute():
        norm_rel = text.replace("\\", "/")
        if ":" in norm_rel and not norm_rel.split(":", 1)[0].isdigit():
            pid, sub = norm_rel.split(":", 1)
            prof = _find_profile_by_id(self, pid)
            if prof is not None:
                _assert_profile_allows(prof, mode)
                sub = sub.lstrip("/")
                expanded = str(Path(prof["path"]) / sub) if sub else str(Path(prof["path"]))
        if expanded == raw_path and profiles:
            head, _, tail = norm_rel.partition("/")
            prof = _find_profile_by_id(self, head)
            if prof is not None:
                _assert_profile_allows(prof, mode)
                expanded = str(Path(prof["path"]) / tail) if tail else str(Path(prof["path"]))
            elif not norm_rel.startswith(".."):
                def_prof = _get_default_profile(self)
                if def_prof is not None:
                    _assert_profile_allows(def_prof, mode)
                    expanded = str(Path(def_prof["path"]) / norm_rel)

    if profiles and Path(expanded).is_absolute() and ":" not in expanded[2:]:
        cand_resolved = Path(expanded).resolve(strict=False)
        best_prof: dict[str, Any] | None = None
        best_len = -1
        for p in profiles:
            p_path = Path(str(p.get("path", ""))).resolve(strict=False)
            if _is_relative_ci(cand_resolved, p_path) and len(str(p_path)) > best_len:
                best_prof = p
                best_len = len(str(p_path))
        if best_prof is not None:
            _assert_profile_allows(best_prof, mode)

    return expanded


def validate_raw_path(self: Any, raw_path: str) -> str:
    """Kiểm tra đường dẫn thô chống null byte, NTFS ADS ::$DATA và trailing dot/space."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise SandboxError("invalid_ntfs_path", "Path must be a non-empty string")
    if "\x00" in raw_path:
        raise SandboxError("invalid_ntfs_path", "Null byte forbidden in path")
    if raw_path.startswith("\\\\") or raw_path.startswith("//"):
        raise SandboxError("invalid_ntfs_path", "UNC network paths are forbidden")

    has_drive = len(raw_path) >= 2 and raw_path[0].isalpha() and raw_path[1] == ":"
    remainder = raw_path[2:] if has_drive else raw_path
    if ":" in remainder:
        raise SandboxError("invalid_ntfs_path", "Colon outside drive prefix (NTFS Alternate Data Streams) is forbidden")

    for seg in re.split(r"[\\/]+", remainder):
        if not seg or seg in (".", ".."):
            continue
        if seg.endswith(".") or seg.endswith(" "):
            raise SandboxError("invalid_ntfs_path", f"Trailing dot or space forbidden in NTFS segment: {seg!r}")
    return raw_path


def is_denied_repo(self: Any, resolved_path: Path) -> bool:
    """Kiểm tra đường dẫn có nằm trong danh sách repo bị cấm đọc/ghi hay không."""
    return any(_is_relative_ci(resolved_path, Path(r).resolve(strict=False)) for r in self.settings.denied_repos)


def check_read_root(self: Any, resolved_path: Path) -> Path:
    """Xác nhận đường dẫn thuộc read_roots và không nằm trong denied_repos."""
    if self.is_denied_repo(resolved_path):
        raise SandboxError("denied_repo", f"Access denied for restricted repo: {resolved_path}")
    for root in list(self.settings.read_roots) + list(self.settings.write_roots):
        if _is_relative_ci(resolved_path, Path(root).resolve(strict=False)):
            return resolved_path
    raise SandboxError("outside_allowed_roots", f"Path outside allowed read_roots: {resolved_path}")


def check_write_root(self: Any, resolved_path: Path) -> Path:
    """Xác nhận đường dẫn thuộc write_roots và không nằm trong denied_repos."""
    if self.is_denied_repo(resolved_path):
        raise SandboxError("denied_repo", f"Write denied for restricted repo: {resolved_path}")
    for root in self.settings.write_roots:
        if _is_relative_ci(resolved_path, Path(root).resolve(strict=False)):
            return resolved_path
    raise SandboxError("outside_allowed_roots", f"Path outside allowed write_roots: {resolved_path}")


def resolve_safe_path(self: Any, raw_path: str, mode: str = "read", must_exist: bool = False) -> Path:
    """Chuẩn hóa path, giải mã profile, chống symlink escape / 8.3, kiểm tra quyền đọc/ghi."""
    if mode not in MODE_LEVELS:
        raise SandboxError("outside_allowed_roots", f"Unsupported sandbox mode: {mode}")
    expanded = self.resolve_profile_or_path(raw_path, mode=mode)
    clean = self.validate_raw_path(expanded)
    p = Path(clean)
    if not p.is_absolute():
        raise SandboxError("outside_allowed_roots", f"Path must be absolute: {raw_path}")

    try:
        resolved = p.resolve(strict=must_exist)
    except FileNotFoundError as exc:
        raise SandboxError("outside_allowed_roots", f"Target path does not exist: {raw_path}") from exc
    except OSError as exc:
        raise SandboxError("invalid_ntfs_path", f"Failed to resolve path {raw_path}: {exc}") from exc

    if mode in ("write", "delete"):
        self.check_write_root(resolved)
        if self.is_git_write_forbidden(resolved):
            raise SandboxError("git_write_forbidden", f"Writing inside .git is forbidden: {resolved}")
    else:
        self.check_read_root(resolved)
        if self.is_git_read_forbidden(resolved):
            raise SandboxError("git_read_forbidden", f"Reading sensitive .git file is forbidden: {resolved}")

    if self.is_denied_path(resolved):
        raise SandboxError("denied_path", f"Path matches security deny policy: {resolved}")
    return resolved


def resolve_repo_root(self: Any, repo: str, mode: str = "read") -> Path:
    """Tìm và xác thực thư mục gốc của một repo hoặc profile theo chế độ read/write."""
    raw = (repo or "").strip()
    if raw.lower() in ("", "default"):
        def_prof = _get_default_profile(self)
        if def_prof is not None:
            _assert_profile_allows(def_prof, mode)
            return self.resolve_safe_path(def_prof["path"], mode=mode, must_exist=True)
    key = raw[1:] if raw.startswith("@") else raw
    prof = _find_profile_by_id(self, key)
    if prof is not None:
        _assert_profile_allows(prof, mode)
        return self.resolve_safe_path(prof["path"], mode=mode, must_exist=True)

    clean = self.validate_raw_path(raw)
    p = Path(clean)
    candidates: list[Path] = [p] if p.is_absolute() else []
    if not candidates:
        roots = list(self.settings.write_roots) if mode == "write" else list(self.settings.write_roots) + list(self.settings.read_roots)
        for root_str in roots:
            rp = Path(root_str).resolve(strict=False)
            if rp.name.lower() == clean.lower():
                candidates.append(rp)
            candidates.append(rp / clean)

    for cand in candidates:
        if cand.is_dir():
            return self.resolve_safe_path(str(cand), mode=mode, must_exist=True)
    raise SandboxError("outside_allowed_roots", f"Repository {repo!r} not found in allowed {mode} roots")

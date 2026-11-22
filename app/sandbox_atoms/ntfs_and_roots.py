"""Atom chuẩn hóa đường dẫn Windows NTFS, định tuyến Profile đích và kiểm tra read/write roots."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from app.auth_atoms.user_store import profile_allowed
from app.config import BASE_DIR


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
_RESERVED_WIN_NAMES: frozenset[str] = frozenset({
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
})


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


def _current_user() -> dict[str, Any] | None:
    from app.auth import CURRENT_USER

    return CURRENT_USER.get()


def _is_restricted(user: dict[str, Any] | None) -> bool:
    return user is not None and user.get("role") != "admin"


def _assert_profile_scope(user: dict[str, Any] | None, profile: dict[str, Any], mode: str) -> None:
    if not profile_allowed(user, str(profile.get("id", ""))):
        raise SandboxError("profile_not_allowed", "Target is outside the caller's profile scope")
    _assert_profile_allows(profile, mode)


def _check_canonical_scope(self: Any, resolved: Path, mode: str, user: dict[str, Any] | None) -> None:
    restricted = _is_restricted(user)
    if restricted:
        if (_is_relative_ci(resolved, Path(self.settings.logs_dir).resolve())
                or (mode != "read" and _is_relative_ci(resolved, BASE_DIR.resolve()))):
            raise SandboxError("denied_path", "Bridge runtime storage and installation are protected")
        try:
            links = resolved.stat().st_nlink
        except FileNotFoundError:
            links = 0
        except OSError as exc:
            raise SandboxError("invalid_ntfs_path", "Cannot verify target metadata") from exc
        if resolved.is_file() and links > 1:
            raise SandboxError("denied_path", "Files with multiple hard links are protected")

    deepest = 0
    matches = []
    for profile in self.settings.profiles:
        raw_prof_path = str(profile.get("path") or "").strip()
        if not raw_prof_path:
            continue
        try:
            root = Path(raw_prof_path).resolve(strict=False)
        except (OSError, ValueError):
            continue
        if _is_relative_ci(resolved, root):
            depth = len(root.parts)
            if depth > deepest:
                deepest, matches = depth, []
            if depth == deepest:
                matches.append(profile)
    if restricted and not matches:
        raise SandboxError("profile_not_allowed", "Target is outside the caller's profile scope")
    for profile in matches:
        _assert_profile_scope(user, profile, mode)


def visible_default_profile(self: Any) -> str | None:
    """Chỉ trả ID profile mặc định nếu metadata được cấp cho caller."""
    user = _current_user()
    if not _is_restricted(user):
        return self.settings.default_profile
    profile = _get_default_profile(self)
    if profile and profile.get("enabled", True) and profile_allowed(user, profile["id"]):
        return profile["id"]
    return None


def list_profiles(self: Any) -> list[dict[str, Any]]:
    """Trả metadata profile đang bật trong scope của caller."""
    user = _current_user()
    restricted = _is_restricted(user)
    default = self.visible_default_profile()
    return [
        {
            "id": p.get("id"),
            "name": p.get("name"),
            **({"path": p.get("path"), "description": p.get("description", "")} if not restricted else {}),
            "mode": "ro" if restricted and user.get("role") == "guest" else p.get("mode", "rw"),
            "is_default": p.get("id") == default,
        }
        for p in self.settings.profiles
        if p.get("enabled", True) and profile_allowed(user, str(p.get("id", "")))
    ]


def _join_profile_sub(prof_path: str, sub: str) -> str:
    """Nối subpath tương đối vào profile path, chặn drive-root escape (`//`) & ký tự `:`."""
    s = sub.lstrip("/")
    if s and (":" in s or Path(s).is_absolute()):
        raise SandboxError("invalid_ntfs_path", "Profile subpath must be relative")
    return str(Path(prof_path) / s) if s else str(Path(prof_path))


def resolve_profile_or_path(self: Any, raw_path: str, mode: str = "read") -> str:
    """Giải mã alias @profile / relative path thành đường dẫn tuyệt đối và kiểm tra pause."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        return raw_path
    if "\x00" in raw_path or any(ord(ch) < 32 for ch in raw_path):
        raise SandboxError("invalid_ntfs_path", "Control characters forbidden in path")

    text = raw_path.lstrip()
    profiles = list(getattr(self.settings, "profiles", []) or [])
    expanded = raw_path
    user = _current_user()

    if text.startswith("@"):
        rest = text[1:]
        pid, _, sub = rest.replace("\\", "/").partition("/")
        prof = _find_profile_by_id(self, pid)
        if prof is None:
            if _is_restricted(user):
                raise SandboxError("profile_not_allowed", "Target is outside the caller's profile scope")
            raise SandboxError("outside_allowed_roots", f"Unknown target profile: @{pid}")
        _assert_profile_scope(user, prof, mode)
        expanded = _join_profile_sub(prof["path"], sub)
    elif not Path(text).is_absolute():
        norm_rel = text.replace("\\", "/")
        if ":" in norm_rel and not norm_rel.split(":", 1)[0].isdigit():
            pid, sub = norm_rel.split(":", 1)
            prof = _find_profile_by_id(self, pid)
            if prof is not None:
                _assert_profile_scope(user, prof, mode)
                expanded = _join_profile_sub(prof["path"], sub)
        if expanded == raw_path and profiles:
            head, _, tail = norm_rel.partition("/")
            prof = _find_profile_by_id(self, head)
            if prof is not None:
                _assert_profile_scope(user, prof, mode)
                expanded = _join_profile_sub(prof["path"], tail)
            elif not norm_rel.startswith(".."):
                def_prof = _get_default_profile(self)
                if def_prof is not None:
                    _assert_profile_scope(_current_user(), def_prof, mode)
                    expanded = _join_profile_sub(def_prof["path"], norm_rel)

    return expanded


def validate_raw_path(self: Any, raw_path: str) -> str:
    """Kiểm tra đường dẫn thô chống null byte, control char, UNC, NTFS ADS, reserved name và trailing dot/space."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise SandboxError("invalid_ntfs_path", "Path must be a non-empty string")
    if "\x00" in raw_path or any(ord(ch) < 32 for ch in raw_path):
        raise SandboxError("invalid_ntfs_path", "Control characters forbidden in path")
    stripped = raw_path.lstrip()
    if stripped.startswith("\\\\") or stripped.startswith("//"):
        raise SandboxError("invalid_ntfs_path", "UNC network paths are forbidden")

    has_drive = len(stripped) >= 2 and stripped[0].isalpha() and stripped[1] == ":"
    remainder = stripped[2:] if has_drive else stripped
    if ":" in remainder:
        raise SandboxError("invalid_ntfs_path", "Colon outside drive prefix (NTFS Alternate Data Streams) is forbidden")

    for seg in re.split(r"[\\/]+", remainder):
        if not seg or seg in (".", ".."):
            continue
        if seg.endswith(".") or seg.endswith(" "):
            raise SandboxError("invalid_ntfs_path", f"Trailing dot or space forbidden in NTFS segment: {seg!r}")
        if seg.split(".", 1)[0].lower() in _RESERVED_WIN_NAMES:
            raise SandboxError("invalid_ntfs_path", f"Reserved Windows device name forbidden: {seg!r}")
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
        resolved = p.resolve(strict=False)
        _check_canonical_scope(self, resolved, mode, _current_user())
        if must_exist:
            resolved = p.resolve(strict=True)
    except FileNotFoundError as exc:
        raise SandboxError("outside_allowed_roots", f"Target path does not exist: {raw_path}") from exc
    except OSError as exc:
        raise SandboxError("invalid_ntfs_path", f"Failed to resolve path {raw_path}: {exc}") from exc

    _check_canonical_scope(self, resolved, mode, _current_user())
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
    user = _current_user()
    raw = (repo or "").strip()
    if raw.lower() in ("", "default"):
        def_prof = _get_default_profile(self)
        if def_prof is None:
            raise SandboxError("outside_allowed_roots", "No default profile configured")
        _assert_profile_scope(_current_user(), def_prof, mode)
        resolved = self.resolve_safe_path(def_prof["path"], mode=mode, must_exist=True)
        if not resolved.is_dir():
            raise SandboxError("outside_allowed_roots", f"Profile target is not a directory: {repo!r}")
        return resolved
    key = raw[1:] if raw.startswith("@") else raw
    prof = _find_profile_by_id(self, key)
    if prof is not None:
        _assert_profile_scope(user, prof, mode)
        resolved = self.resolve_safe_path(prof["path"], mode=mode, must_exist=True)
        if not resolved.is_dir():
            raise SandboxError("outside_allowed_roots", f"Profile target is not a directory: {repo!r}")
        return resolved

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

    first_scope_err: SandboxError | None = None
    for cand in candidates:
        try:
            resolved = self.resolve_safe_path(str(cand), mode=mode, must_exist=True)
        except SandboxError as exc:
            if first_scope_err is None and (
                exc.code != "outside_allowed_roots" or "does not exist" not in exc.message
            ):
                first_scope_err = exc
            continue
        if resolved.is_dir():
            return resolved
    if first_scope_err is not None:
        raise first_scope_err
    raise SandboxError("outside_allowed_roots", f"Repository {repo!r} not found in allowed {mode} roots")

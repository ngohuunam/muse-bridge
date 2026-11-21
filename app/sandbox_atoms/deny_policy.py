"""Atom kiểm soát danh sách tệp nhạy cảm và bảo vệ thư mục .git."""
from __future__ import annotations

import fnmatch
from pathlib import Path
from typing import Any

_DENIED_DIR_SEGMENTS = {"secrets", "credentials", ".zcode"}

_DENIED_FILE_PATTERNS = (
    ".env",
    "*.env",
    ".env.*",
    "providers.json",
    "config.json",
    "*oauth*.json",
    "*token*.json",
    "*oauth*.txt",
    "*token*.txt",
    "*oauth*.yaml",
    "*token*.yaml",
    "*oauth*.yml",
    "*token*.yml",
    "*cookie*",
    "*.pem",
    "*.key",
    "*.pfx",
    "*.p12",
    "id_rsa*",
    "id_ed25519*",
    "*.sqlite",
    "*.sqlite3",
    "*.db",
    "*.db-wal",
    "*.db-shm",
)

_GIT_EXCLUDE_PATTERNS = (
    ".env",
    "*.env",
    ".env.*",
    "providers.json",
    "config.json",
    "*oauth*.json",
    "*token*.json",
    "*oauth*.txt",
    "*token*.txt",
    "*cookie*",
    "*.pem",
    "*.key",
    "*.pfx",
    "*.p12",
    "id_rsa*",
    "id_ed25519*",
    "*.sqlite",
    "*.sqlite3",
    "*.db",
    "*.db-wal",
    "*.db-shm",
    "secrets/**",
    "credentials/**",
    ".zcode/**",
)


def is_denied_path(self: Any, resolved_path: Path) -> bool:
    """Kiểm tra file/thư mục có khớp danh sách chặn secrets hoặc database hay không."""
    parts_lower = [part.lower() for part in resolved_path.parts]
    if any(seg in _DENIED_DIR_SEGMENTS for seg in parts_lower):
        return True
    name_lower = resolved_path.name.lower()
    return any(fnmatch.fnmatch(name_lower, pat) for pat in _DENIED_FILE_PATTERNS)


def is_git_write_forbidden(self: Any, resolved_path: Path) -> bool:
    """Kiểm tra đường dẫn có nằm bên trong .git/** (cấm mọi thao tác ghi) hay không."""
    return any(part.lower() == ".git" for part in resolved_path.parts)


def is_git_read_forbidden(self: Any, resolved_path: Path) -> bool:
    """Kiểm tra đường dẫn có phải .git/config hoặc .git/hooks/** (cấm đọc) hay không."""
    parts_lower = [part.lower() for part in resolved_path.parts]
    if ".git" not in parts_lower:
        return False
    idx = parts_lower.index(".git")
    sub = parts_lower[idx + 1 :]
    if not sub:
        return False
    return sub[0] in ("config", "hooks")


def build_git_exclude_pathspecs(self: Any) -> list[str]:
    """Tạo danh sách pathspec :(exclude) cho lệnh git status / git diff."""
    specs: list[str] = []
    for pat in _GIT_EXCLUDE_PATTERNS:
        specs.append(f":(exclude,glob){pat}")
        if not pat.startswith("**/") and not pat.endswith("/**"):
            specs.append(f":(exclude,glob)**/{pat}")
    return specs

"""Facade PathSandbox (Rules A1, A3, A6: <= 100 dòng)."""
from __future__ import annotations

from app.config import BridgeSettings
from app.config import settings as default_settings
from app.sandbox_atoms import (
    atomic_io_and_backup as _atomic_io,
    deny_policy as _deny_policy,
    diff_validator as _diff_validator,
    ntfs_and_roots as _ntfs_and_roots,
)
from app.sandbox_atoms.ntfs_and_roots import SandboxError


class PathSandbox:
    """Ranh giới kiểm soát đường dẫn đọc/ghi trên Windows NTFS."""

    def __init__(self, settings: BridgeSettings | None = None) -> None:
        self.settings = settings or default_settings


def _attach_atoms() -> None:
    """Gắn trực tiếp các hàm từ sandbox_atoms lên PathSandbox (không dùng wrapper)."""
    for mod, names in (
        (
            _ntfs_and_roots,
            (
                "validate_raw_path",
                "is_denied_repo",
                "check_read_root",
                "check_write_root",
                "resolve_safe_path",
                "resolve_repo_root",
                "list_profiles",
                "visible_default_profile",
                "resolve_profile_or_path",
            ),
        ),
        (
            _deny_policy,
            (
                "is_denied_path",
                "is_git_write_forbidden",
                "is_git_read_forbidden",
                "build_git_exclude_pathspecs",
            ),
        ),
        (
            _diff_validator,
            (
                "extract_diff_paths",
                "validate_unified_diff",
            ),
        ),
        (
            _atomic_io,
            (
                "compute_file_meta",
                "detect_newline",
                "create_backup_snapshot",
                "prune_backups",
                "atomic_write_text",
            ),
        ),
    ):
        for name in names:
            setattr(PathSandbox, name, getattr(mod, name))


_attach_atoms()
sandbox = PathSandbox(default_settings)

__all__ = ["PathSandbox", "SandboxError", "sandbox"]

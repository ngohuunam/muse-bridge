"""Tool atom xoá tệp/thư mục an toàn: repo_delete (đưa vào logs/trash, không xoá vĩnh viễn)."""
from __future__ import annotations

import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import app.auth as _auth_mod
import app.sandbox as _sb_mod
from app.sandbox_atoms.ntfs_and_roots import SandboxError

_KEEP_TRASH_ENTRIES = 100


def _is_same_path(a: Path, b: Path) -> bool:
    return os.path.normcase(str(a)) == os.path.normcase(str(b))


def _is_within(child: Path, parent: Path) -> bool:
    try:
        Path(os.path.normcase(str(child))).relative_to(Path(os.path.normcase(str(parent))))
        return True
    except ValueError:
        return False


def _assert_not_root(sb: Any, resolved: Path) -> None:
    """Chặn xoá chính root/profile hoặc thư mục cha chứa bất kỳ root/profile nào."""
    guarded: list[Path] = []
    for root in [*sb.settings.write_roots, *sb.settings.read_roots, *sb.settings.denied_repos]:
        try:
            guarded.append(Path(root).resolve(strict=False))
        except (OSError, ValueError):
            continue
    for prof in list(getattr(sb.settings, "profiles", []) or []):
        raw_p = str(prof.get("path") or "").strip()
        if not raw_p:
            continue
        try:
            guarded.append(Path(raw_p).resolve(strict=False))
        except (OSError, ValueError):
            continue
    for root in guarded:
        if _is_same_path(resolved, root) or _is_within(root, resolved):
            raise SandboxError(
                "delete_root_forbidden",
                f"Refusing to delete a configured root/profile directory or its parent: {resolved}",
            )


def _assert_dir_safe_to_delete(sb: Any, resolved: Path) -> None:
    """Chặn xoá đệ quy thư mục có chứa .git, symlink trỏ ngoài hoặc tệp nhạy cảm."""
    for dirpath, dirnames, filenames in os.walk(resolved, followlinks=False):
        cur_dir = Path(dirpath)
        for dname in dirnames:
            sub = cur_dir / dname
            if dname.lower() == ".git":
                raise SandboxError("git_write_forbidden", f"Directory contains .git metadata: {sub}")
            if sub.is_symlink():
                sb.resolve_safe_path(str(sub), mode="delete", must_exist=True)
            if sb.is_denied_path(sub) or sb.is_denied_repo(sub):
                raise SandboxError("denied_path", f"Directory contains protected path: {sub.name}")
            sb.resolve_safe_path(str(sub), mode="delete", must_exist=False)
        for fname in filenames:
            fp = cur_dir / fname
            if fp.is_symlink():
                sb.resolve_safe_path(str(fp), mode="delete", must_exist=True)
            if sb.is_denied_path(fp):
                raise SandboxError("denied_path", f"Directory contains protected file: {fname}")
            sb.resolve_safe_path(str(fp), mode="delete", must_exist=False)


def _prune_trash(trash_dir: Path) -> int:
    """Giữ tối đa _KEEP_TRASH_ENTRIES mục mới nhất trong logs/trash."""
    if not trash_dir.is_dir():
        return 0
    stamped: list[tuple[int, str, Path]] = []
    for p in trash_dir.iterdir():
        try:
            stamped.append((p.lstat().st_mtime_ns, p.name, p))
        except FileNotFoundError:
            continue
    stamped.sort(key=lambda item: (item[0], item[1]))
    extra = len(stamped) - _KEEP_TRASH_ENTRIES
    removed = 0
    for _, _, old in stamped[: max(0, extra)]:
        try:
            if old.is_dir():
                shutil.rmtree(old, ignore_errors=True)
            else:
                old.unlink(missing_ok=True)
            removed += 1
        except OSError:
            continue
    return removed


def repo_delete(
    path: str,
    expected_sha256: str | None = None,
    recursive: bool = False,
) -> dict[str, Any]:
    """Đưa tệp/thư mục vào logs/trash (phục hồi được), chặn xoá root & kiểm expected_sha256."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_delete")

    try:
        resolved = sb.resolve_safe_path(path, mode="delete", must_exist=True)
        _assert_not_root(sb, resolved)
        if resolved.is_dir() and not recursive:
            raise SandboxError(
                "recursive_required",
                f"{resolved.name!r} is a directory; pass recursive=true to move the whole tree",
            )
        if resolved.is_dir():
            _assert_dir_safe_to_delete(sb, resolved)
        if not resolved.is_file() and not resolved.is_dir():
            raise SandboxError("invalid_ntfs_path", f"Not a regular file or directory: {resolved}")
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_delete", status="denied", path=path, reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    sha_before: str | None = None
    size_bytes = 0
    if resolved.is_file():
        meta = sb.compute_file_meta(resolved)
        cur = meta["sha256"]
        if expected_sha256 is not None and expected_sha256.strip().lower() != cur.lower():
            ag.log_tool_call(
                tool="repo_delete", status="denied", path=str(resolved),
                sha256_before=cur, reason="sha256_mismatch",
                duration_ms=(time.perf_counter() - t0) * 1000,
            )
            raise ValueError(f"[sha256_mismatch] SHA-256 mismatch for {resolved.name}")
        sha_before = cur
        size_bytes = meta["size_bytes"]

    trash_dir = Path(sb.settings.logs_dir) / "trash"
    trash_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    safe_name = resolved.name.replace(":", "_") or "deleted"
    target = trash_dir / f"{ts}_{safe_name}"
    counter = 1
    while target.exists():
        target = trash_dir / f"{ts}_{counter}_{safe_name}"
        counter += 1

    try:
        shutil.move(str(resolved), str(target))
    except OSError as exc:
        ag.log_tool_call(
            tool="repo_delete", status="failed", path=str(resolved), reason="move_failed",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(f"[move_failed] Cannot move target to trash: {exc}") from exc

    _prune_trash(trash_dir)

    ag.log_tool_call(
        tool="repo_delete",
        status="ok",
        path=str(resolved),
        size_bytes=size_bytes,
        sha256_before=sha_before,
        reason="moved_to_trash",
        duration_ms=(time.perf_counter() - t0) * 1000,
    )
    return {
        "path": str(resolved).replace("\\", "/"),
        "deleted": True,
        "kind": "dir" if target.is_dir() else "file",
        "trashed_to": str(target).replace("\\", "/"),
        "size_bytes": size_bytes,
        "sha256_before": sha_before,
        "recoverable": True,
    }

"""Tool atoms di chuyển & khôi phục: repo_move (đổi tên/di chuyển) và repo_restore (từ logs/trash)."""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path
from typing import Any

import app.auth as _auth_mod
import app.sandbox as _sb_mod
from app.sandbox_atoms.ntfs_and_roots import SandboxError


def _is_same_path(a: Path, b: Path) -> bool:
    return os.path.normcase(str(a)) == os.path.normcase(str(b))


def _is_within(child: Path, parent: Path) -> bool:
    try:
        Path(os.path.normcase(str(child))).relative_to(Path(os.path.normcase(str(parent))))
        return True
    except ValueError:
        return False


def _assert_not_root(sb: Any, resolved: Path) -> None:
    """Chặn di chuyển chính root/profile hoặc thư mục cha chứa bất kỳ root/profile nào."""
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
                "move_root_forbidden",
                f"Refusing to move a configured root/profile directory or its parent: {resolved}",
            )


def _assert_dir_safe_to_move(sb: Any, src: Path) -> None:
    """Chặn di chuyển thư mục có chứa .git, symlink trỏ ngoài hoặc tệp nhạy cảm."""
    if not src.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(src, followlinks=False):
        cur_dir = Path(dirpath)
        for dname in dirnames:
            sub = cur_dir / dname
            if dname.lower() == ".git":
                raise SandboxError("git_write_forbidden", f"Directory contains .git metadata: {sub}")
            if sub.is_symlink():
                sb.resolve_safe_path(str(sub), mode="write", must_exist=True)
            if sb.is_denied_path(sub) or sb.is_denied_repo(sub):
                raise SandboxError("denied_path", f"Directory contains protected path: {sub.name}")
            sb.resolve_safe_path(str(sub), mode="write", must_exist=False)
        for fname in filenames:
            fp = cur_dir / fname
            if fp.is_symlink():
                sb.resolve_safe_path(str(fp), mode="write", must_exist=True)
            if sb.is_denied_path(fp):
                raise SandboxError("denied_path", f"Directory contains protected file: {fname}")
            sb.resolve_safe_path(str(fp), mode="write", must_exist=False)


def repo_move(
    path: str,
    new_path: str,
    expected_sha256: str | None = None,
) -> dict[str, Any]:
    """Đổi tên hoặc di chuyển tệp/thư mục trong write_roots; đích phải chưa tồn tại."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_move")
    try:
        src = sb.resolve_safe_path(path, mode="write", must_exist=True)
        dst = sb.resolve_safe_path(new_path, mode="write", must_exist=False)
        _assert_not_root(sb, src)
        if _is_same_path(src, dst):
            raise SandboxError("invalid_move", "Source and destination are the same path")
        if src.is_dir() and _is_within(dst, src):
            raise SandboxError("invalid_move", "Cannot move a directory into itself")
        if src.is_dir():
            _assert_dir_safe_to_move(sb, src)
        if dst.exists():
            raise SandboxError("target_exists", f"Destination already exists: {dst}")
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_move", status="denied", path=path, reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    sha_before: str | None = None
    size_bytes = 0
    if src.is_file():
        meta = sb.compute_file_meta(src)
        sha_before = meta["sha256"]
        size_bytes = meta["size_bytes"]
        if expected_sha256 is not None and expected_sha256.strip().lower() != sha_before.lower():
            ag.log_tool_call(
                tool="repo_move", status="denied", path=str(src),
                sha256_before=sha_before, reason="sha256_mismatch",
                duration_ms=(time.perf_counter() - t0) * 1000,
            )
            raise ValueError(f"[sha256_mismatch] SHA-256 mismatch for {src.name}")

    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
    except OSError as exc:
        ag.log_tool_call(
            tool="repo_move", status="failed", path=str(src), reason="move_failed",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(f"[move_failed] Cannot move {src} -> {dst}: {exc}") from exc

    ag.log_tool_call(
        tool="repo_move", status="ok", path=str(src), size_bytes=size_bytes,
        sha256_before=sha_before, sha256_after=sha_before,
        duration_ms=(time.perf_counter() - t0) * 1000,
    )
    return {
        "path": str(src).replace("\\", "/"),
        "new_path": str(dst).replace("\\", "/"),
        "moved": True,
        "kind": "dir" if dst.is_dir() else "file",
        "size_bytes": size_bytes,
        "sha256": sha_before,
    }


def repo_restore(
    trash_name: str | None = None,
    dest_path: str | None = None,
) -> dict[str, Any]:
    """Liệt kê logs/trash (khi không truyền trash_name) hoặc khôi phục 1 mục về dest_path."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_restore")
    trash_dir = Path(sb.settings.logs_dir) / "trash"

    if trash_name is None:
        entries: list[dict[str, Any]] = []
        if trash_dir.is_dir():
            stamped: list[tuple[int, str, Path, os.stat_result]] = []
            for p in trash_dir.iterdir():
                try:
                    st = p.lstat()
                    stamped.append((st.st_mtime_ns, p.name, p, st))
                except FileNotFoundError:
                    continue
            stamped.sort(key=lambda item: (item[0], item[1]), reverse=True)
            for _, name, item, st in stamped[:100]:
                entries.append({
                    "trash_name": name,
                    "kind": "dir" if item.is_dir() else "file",
                    "size_bytes": st.st_size if item.is_file() else None,
                    "trashed_to": str(item).replace("\\", "/"),
                })
        ag.log_tool_call(
            tool="repo_restore", status="ok", path=str(trash_dir),
            size_bytes=len(entries), duration_ms=(time.perf_counter() - t0) * 1000,
        )
        return {"entries": entries, "count": len(entries), "trash_dir": str(trash_dir).replace("\\", "/")}

    clean = str(trash_name).strip()
    if (
        not clean or clean in (".", "..")
        or any(ch in clean for ch in ("/", "\\", ":", "\x00"))
        or str(trash_name).endswith((".", " "))
    ):
        ag.log_tool_call(
            tool="repo_restore", status="denied", path=str(trash_name), reason="invalid_trash_name",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(f"[invalid_trash_name] trash_name must be a plain file name from the trash listing: {trash_name!r}")
    entry = trash_dir / clean
    if entry.is_symlink():
        ag.log_tool_call(
            tool="repo_restore", status="denied", path=clean, reason="symlink_escape",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(f"[symlink_escape] Refusing to restore symlink trash entry: {clean!r}")
    if not entry.exists():
        ag.log_tool_call(
            tool="repo_restore", status="denied", path=clean, reason="trash_not_found",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(f"[trash_not_found] No trash entry named {clean!r}")
    if not _is_within(entry.resolve(strict=False), trash_dir.resolve(strict=False)):
        ag.log_tool_call(
            tool="repo_restore", status="denied", path=clean, reason="symlink_escape",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(f"[symlink_escape] Trash entry escapes trash directory: {clean!r}")
    if not dest_path:
        ag.log_tool_call(
            tool="repo_restore", status="denied", path=clean, reason="dest_required",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError("[dest_required] Pass dest_path (inside a write root) to restore the trash entry to")

    try:
        dst = sb.resolve_safe_path(dest_path, mode="write", must_exist=False)
        if dst.exists():
            raise SandboxError("target_exists", f"Destination already exists: {dst}")
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_restore", status="denied", path=dest_path, reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(entry), str(dst))
    except OSError as exc:
        ag.log_tool_call(
            tool="repo_restore", status="failed", path=str(entry), reason="move_failed",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(f"[move_failed] Cannot restore {entry} -> {dst}: {exc}") from exc

    ag.log_tool_call(
        tool="repo_restore", status="ok", path=str(dst),
        duration_ms=(time.perf_counter() - t0) * 1000,
    )
    return {
        "trash_name": clean,
        "restored_to": str(dst).replace("\\", "/"),
        "restored": True,
        "kind": "dir" if dst.is_dir() else "file",
    }

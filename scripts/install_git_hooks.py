#!/usr/bin/env python
"""Cài hoặc gỡ git hooks chuẩn của muse-bridge (core.hooksPath = scripts/git-hooks).

Cách dùng:
    python scripts/install_git_hooks.py
    python scripts/install_git_hooks.py --uninstall
"""
from __future__ import annotations

import argparse
import os
import stat
import subprocess
import sys
from pathlib import Path

HOOKS_DIRNAME = Path("scripts") / "git-hooks"


def _git(*args: str) -> str:
    result = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} thất bại: {result.stderr.strip()}")
    return result.stdout.strip()


def _repo_root() -> Path:
    return Path(_git("rev-parse", "--show-toplevel")).resolve()


def _make_executable(path: Path) -> None:
    mode = path.stat().st_mode
    path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def install() -> int:
    root = _repo_root()
    hooks_dir = root / HOOKS_DIRNAME
    if not hooks_dir.is_dir():
        print(f"✖ Không tìm thấy thư mục hooks: {hooks_dir}", file=sys.stderr)
        return 1

    hooks = sorted(p for p in hooks_dir.iterdir() if p.is_file())
    if not hooks:
        print(f"✖ Thư mục {hooks_dir} rỗng.", file=sys.stderr)
        return 1

    for hook in hooks:
        if os.name != "nt":
            _make_executable(hook)
        print(f"  • {hook.name}")

    _git("config", "core.hooksPath", HOOKS_DIRNAME.as_posix())
    print(f"\n✔ Đã kích hoạt core.hooksPath = {HOOKS_DIRNAME.as_posix()}")
    return 0


def uninstall() -> int:
    try:
        _git("config", "--unset", "core.hooksPath")
        print("✔ Đã gỡ core.hooksPath.")
    except SystemExit:
        print("ℹ  core.hooksPath vốn chưa được thiết lập.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uninstall", action="store_true", help="Gỡ core.hooksPath")
    args = parser.parse_args()

    try:
        _git("rev-parse", "--is-inside-work-tree")
    except SystemExit:
        print("✖ Không phải git repository.", file=sys.stderr)
        return 1

    return uninstall() if args.uninstall else install()


if __name__ == "__main__":
    raise SystemExit(main())

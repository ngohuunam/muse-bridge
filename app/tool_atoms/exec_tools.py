"""Tool atom chạy kiểm thử an toàn: repo_test."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import app.auth as _auth_mod
import app.sandbox as _sb_mod
from app.sandbox_atoms.ntfs_and_roots import SandboxError

_SECRET_ENV_MARKERS = ("TOKEN", "KEY", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL", "COOKIE", "AUTH")


def _is_within_dir(child: Path, parent: Path) -> bool:
    c_norm = Path(os.path.normcase(str(child)))
    p_norm = Path(os.path.normcase(str(parent)))
    try:
        c_norm.relative_to(p_norm)
        return True
    except ValueError:
        return False


def _validate_test_targets(sb: Any, repo_root: Path, paths: list[str] | str) -> list[str]:
    tests_dir = (repo_root / "tests").resolve(strict=False)
    if not tests_dir.is_dir():
        raise SandboxError("invalid_test_path", f"No tests/ directory in repo: {repo_root}")

    if isinstance(paths, str):
        raw_list = [paths]
    elif isinstance(paths, (list, tuple)):
        raw_list = list(paths)
    else:
        raise SandboxError("invalid_test_path", "paths must be a string or list of strings")
    if not raw_list:
        raw_list = ["tests"]

    safe_paths: list[str] = []
    for raw_p in raw_list:
        if not isinstance(raw_p, str) or not raw_p.strip():
            raise SandboxError("invalid_test_path", "Empty test path forbidden")
        item = raw_p.strip()
        if item.startswith("-"):
            raise SandboxError("invalid_test_path", f"CLI option flag forbidden in paths: {item!r}")
        sb.validate_raw_path(item)
        cand = Path(item) if Path(item).is_absolute() else (repo_root / item)
        try:
            resolved = sb.resolve_safe_path(str(cand), mode="read", must_exist=True)
        except SandboxError as exc:
            raise SandboxError("invalid_test_path", f"Invalid test path {item!r}: {exc.message}") from exc
        if not _is_within_dir(resolved, tests_dir):
            raise SandboxError("invalid_test_path", f"Test path must stay inside tests/: {item!r}")
        safe_paths.append(str(resolved))
    return safe_paths


def repo_test(
    paths: list[str] | str = "tests",
    repo: str = "smart-ai-router",
    timeout_s: int = 300,
) -> dict[str, Any]:
    """Chạy pytest trong thư mục tests/ của repo với env sạch và diệt cây tiến trình khi timeout."""
    t0 = time.perf_counter()
    sb = _sb_mod.sandbox
    ag = _auth_mod.auth_guard
    ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "repo_test")

    try:
        repo_root = sb.resolve_repo_root(repo, mode="read")
        safe_paths = _validate_test_targets(sb, repo_root, paths)
    except SandboxError as exc:
        ag.log_tool_call(
            tool="repo_test", status="denied", repo=repo, reason=exc.code,
            duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(str(exc)) from exc

    clean_env = {
        k: v
        for k, v in os.environ.items()
        if not any(marker in k.upper() for marker in _SECRET_ENV_MARKERS)
    }
    if isinstance(timeout_s, bool):
        raise ValueError("[invalid_argument] timeout_s must be an integer")
    try:
        clamped_timeout = max(1, min(int(timeout_s), 900))
    except (TypeError, ValueError) as exc:
        raise ValueError("[invalid_argument] timeout_s must be an integer") from exc
    cmd = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *safe_paths]

    proc = subprocess.Popen(
        cmd,
        cwd=str(repo_root),
        env=clean_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    try:
        stdout, _ = proc.communicate(timeout=float(clamped_timeout))
    except subprocess.TimeoutExpired as exc:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                text=True,
                check=False,
            )
        else:
            proc.kill()
        try:
            proc.communicate(timeout=2)
        except Exception:
            pass
        ag.log_tool_call(
            tool="repo_test", status="timeout", repo=repo, path=str(repo_root),
            reason="timeout_killed", duration_ms=(time.perf_counter() - t0) * 1000,
        )
        raise ValueError(
            f"[timeout_killed] pytest exceeded {clamped_timeout}s and process tree was killed"
        ) from exc
    except BaseException:
        try:
            proc.kill()
        except Exception:
            pass
        raise

    output_str = stdout or ""
    budget = max(512, int(sb.settings.max_response_bytes) - 512)
    encoded = output_str.encode("utf-8")
    truncated = len(encoded) > budget
    if truncated:
        marker = b"\n...[output truncated]...\n"
        head_budget = max(64, (budget - len(marker)) // 4)
        tail_budget = max(64, budget - len(marker) - head_budget)
        head = encoded[:head_budget].decode("utf-8", errors="ignore")
        tail = encoded[-tail_budget:].decode("utf-8", errors="ignore")
        output_str = head + marker.decode("ascii") + tail
        encoded = output_str.encode("utf-8")

    duration_ms = int((time.perf_counter() - t0) * 1000)
    passed = proc.returncode == 0
    ag.log_tool_call(
        tool="repo_test", status="ok" if passed else "failed", repo=repo,
        path=str(repo_root), size_bytes=len(encoded), duration_ms=float(duration_ms),
    )
    return {
        "repo": repo,
        "exit_code": int(proc.returncode),
        "passed": passed,
        "duration_ms": duration_ms,
        "output": output_str,
        "truncated": truncated,
    }

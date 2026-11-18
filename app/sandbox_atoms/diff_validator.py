"""Atom phân tích và kiểm tra an toàn unified diff trước khi chạy git apply."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from app.sandbox_atoms.ntfs_and_roots import SandboxError

_SYMLINK_MODE_RE = re.compile(
    r"^(?:(?:new|old|deleted)\s+file\s+mode\s+120000|index\s+[0-9a-f]+\.\.[0-9a-f]+\s+120000)\b"
)
_DIFF_GIT_RE = re.compile(r'^diff --git "?a/(.+?)"? "?b/(.+?)"?$')


def _strip_diff_prefix(raw: str) -> str:
    cleaned = raw.strip().strip('"')
    if cleaned.startswith("a/") or cleaned.startswith("b/"):
        return cleaned[2:]
    return cleaned


def extract_diff_paths(self: Any, diff_text: str) -> list[str]:
    """Trích toàn bộ đường dẫn bị chạm trong một chuỗi unified diff."""
    paths: list[str] = []
    for raw_line in diff_text.splitlines():
        line = raw_line.rstrip("\r\n")
        m = _DIFF_GIT_RE.match(line)
        if m:
            paths.extend((m.group(1).strip('"'), m.group(2).strip('"')))
            continue
        for prefix in ("--- ", "+++ ", "rename from ", "rename to ", "copy from ", "copy to "):
            if line.startswith(prefix):
                candidate = line[len(prefix) :].strip()
                if candidate and candidate != "/dev/null":
                    paths.append(_strip_diff_prefix(candidate))
                break
    return list(dict.fromkeys(paths))


def validate_unified_diff(self: Any, diff_text: str, repo_root: Path) -> list[Path]:
    """Xác thực diff không chứa symlink 120000, không đụng .git/** hay deny list."""
    if not isinstance(diff_text, str) or not diff_text.strip():
        raise SandboxError("invalid_diff", "Unified diff must be non-empty")

    for raw_line in diff_text.splitlines():
        if _SYMLINK_MODE_RE.match(raw_line.strip()):
            raise SandboxError("symlink_escape", "Git symlink mode 120000 is forbidden in patches")

    rel_paths = self.extract_diff_paths(diff_text)
    if not rel_paths:
        raise SandboxError("invalid_diff", "No target file paths found in unified diff")

    repo_resolved = repo_root.resolve(strict=True)
    validated: list[Path] = []
    for rel in rel_paths:
        self.validate_raw_path(rel)
        if Path(rel).is_absolute():
            raise SandboxError("outside_allowed_roots", f"Diff path must be relative: {rel}")
        resolved = self.resolve_safe_path(str(repo_resolved / rel), mode="write", must_exist=False)
        resolved_ci = Path(os.path.normcase(str(resolved)))
        repo_ci = Path(os.path.normcase(str(repo_resolved)))
        try:
            resolved_ci.relative_to(repo_ci)
        except ValueError as exc:
            raise SandboxError("outside_allowed_roots", f"Diff path escapes repository: {rel}") from exc
        if resolved not in validated:
            validated.append(resolved)
    return validated

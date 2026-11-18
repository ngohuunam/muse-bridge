#!/usr/bin/env python
"""Đồng bộ AGENTS.md ra các file rule AI Agent trong repo muse-bridge.

Nguồn sự thật: ``d:/Code/muse-bridge/AGENTS.md``
Đích đồng bộ (tại thư mục gốc repo):
    .clinerules   Cline / Roo Code workspace rules
    .cursorrules  Cursor workspace rules
    CLAUDE.md     Claude Code workspace rules
    GEMINI.md     Gemini / Antigravity workspace rules

Cách dùng:
    python scripts/sync_repo_rules.py          # ghi đè các file đích từ AGENTS.md
    python scripts/sync_repo_rules.py --check  # exit 1 nếu thiếu hoặc lệch nội dung
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE = REPO_ROOT / "AGENTS.md"
BODY_START = "## 0."
MARKER = "AUTO-GENERATED-FROM: d:/Code/muse-bridge/AGENTS.md"

TARGETS: list[tuple[Path, str, str]] = [
    (REPO_ROOT / ".clinerules", "Cline / Roo Code", "Cline workspace rules"),
    (REPO_ROOT / ".cursorrules", "Cursor", "Cursor workspace rules"),
    (REPO_ROOT / "CLAUDE.md", "Claude Code", "Claude Code workspace rules"),
    (REPO_ROOT / "GEMINI.md", "Gemini / Antigravity", "Gemini workspace rules"),
]


def extract_body(source_text: str) -> str:
    """Trích phần quy tắc từ mục ``## 0.`` trở đi trong AGENTS.md."""
    idx = source_text.find(BODY_START)
    if idx == -1:
        raise ValueError(f"Không tìm thấy mục '{BODY_START}' trong {SOURCE}")
    return source_text[idx:].strip("\n")


def render(source_text: str, agent_name: str, scope: str) -> str:
    """Render nội dung tất định (không chứa timestamp) cho một file rule đích."""
    body = extract_body(source_text)
    header = (
        f"<!-- {MARKER} -->\n"
        f"<!-- agent: {agent_name} | scope: {scope} -->\n"
        f"<!-- KHÔNG SỬA TRỰC TIẾP FILE NÀY. Sửa AGENTS.md rồi chạy "
        f"`python scripts/sync_repo_rules.py`. -->\n\n"
        f"# 🤖 PROJECT AGENT RULES — {agent_name} ({scope})\n\n"
        f"> Bản triển khai tự động từ `AGENTS.md` của repo `muse-bridge`.\n"
        f"> Áp dụng cùng `~/.agent-rules/GLOBAL-RULES.md`; không được nới lỏng mục 0.\n\n"
        f"---\n\n"
    )
    footer = (
        f"\n\n---\n*{scope} — sinh từ `d:/Code/muse-bridge/AGENTS.md`. "
        f"Không sửa trực tiếp file này.*\n"
    )
    return header + body + footer


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Chỉ kiểm tra đồng bộ, exit 1 nếu lệch"
    )
    args = parser.parse_args()

    if not SOURCE.is_file():
        print(f"✖ Không tìm thấy nguồn: {SOURCE}", file=sys.stderr)
        return 1

    try:
        source_text = SOURCE.read_text(encoding="utf-8")
        extract_body(source_text)
    except (OSError, ValueError) as exc:
        print(f"✖ Nguồn AGENTS.md không hợp lệ: {exc}", file=sys.stderr)
        return 1

    stale: list[Path] = []
    for path, agent_name, scope in TARGETS:
        desired = render(source_text, agent_name, scope)
        current = _read_text(path)
        if current == desired:
            print(f"  ✔ {agent_name:20s} {path.name:12s} — đã đồng bộ")
            continue

        stale.append(path)
        status = "THIẾU FILE" if not current else "LỆCH NỘI DUNG"
        if args.check:
            print(f"  ✖ {agent_name:20s} {path.name:12s} — {status}")
            continue

        path.write_text(desired, encoding="utf-8", newline="\n")
        print(f"  ✔ {agent_name:20s} {path.name:12s} — đã cập nhật")

    if args.check and stale:
        print(
            f"\n✖ {len(stale)}/{len(TARGETS)} file rule chưa đồng bộ. "
            f"Chạy: python scripts/sync_repo_rules.py",
            file=sys.stderr,
        )
        return 1

    print("\n✔ REPO_RULES_SYNC_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

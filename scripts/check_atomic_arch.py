#!/usr/bin/env python
"""Kiểm chứng Rule Cứng 2 Cổng & Kiến Trúc Nguyên Tử (Rules A1–A6) cho muse-bridge.

Cách dùng:
    python scripts/check_atomic_arch.py
    python scripts/check_atomic_arch.py --strict-code
    python scripts/check_atomic_arch.py --require-docs-touched
"""
from __future__ import annotations

import argparse
import ast
import importlib
import inspect
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import sync_repo_rules  # noqa: E402

FACADE_LIMITS: dict[str, int] = {
    "server.py": 35,
    "app/config.py": 90,
    "app/sandbox.py": 100,
    "app/auth.py": 90,
    "app/main.py": 140,
}

ATOM_DIRS: tuple[str, ...] = (
    "app/sandbox_atoms",
    "app/auth_atoms",
    "app/tool_atoms",
    "app/admin_atoms",
)
ATOM_MAX_LINES = 400

REQUIRED_TOOLS: tuple[str, ...] = (
    "repo_list",
    "repo_read",
    "repo_grep",
    "repo_status",
    "repo_diff",
    "repo_write",
    "repo_replace",
    "repo_patch",
    "repo_test",
    "repo_delete",
    "repo_commit",
    "repo_push",
    "repo_move",
    "repo_restore",
    "repo_read_many",
    "repo_write_many",
    "repo_read_binary",
    "repo_write_binary",
)

REQUIRED_DOCS_ON_CODE_CHANGE: tuple[str, ...] = (
    "SPEC.md",
    "CHANGELOG.md",
    "README.md",
    "AGENTS.md",
    "docs/ATOMIC-ARCHITECTURE-GUIDE.md",
)


def check_rule_sync(errors: list[str]) -> None:
    """Kiểm tra bộ rule gốc và đồng bộ 4 file rule đa agent từ AGENTS.md."""
    for rel in ("AGENTS.md", "docs/ATOMIC-ARCHITECTURE-GUIDE.md", "PLAN.md"):
        if not (REPO_ROOT / rel).is_file():
            errors.append(f"VIOLATION: Thiếu tài liệu nền tảng bắt buộc: {rel}")

    agents_path = REPO_ROOT / "AGENTS.md"
    if not agents_path.is_file():
        return

    try:
        source_text = agents_path.read_text(encoding="utf-8")
        sync_repo_rules.extract_body(source_text)
    except (OSError, ValueError) as exc:
        errors.append(f"VIOLATION: AGENTS.md không hợp lệ: {exc}")
        return

    for path, agent_name, scope in sync_repo_rules.TARGETS:
        desired = sync_repo_rules.render(source_text, agent_name, scope)
        try:
            current = path.read_text(encoding="utf-8")
        except OSError:
            current = ""
        if current != desired:
            errors.append(
                f"VIOLATION: Rule file {path.name} ({agent_name}) chưa đồng bộ với AGENTS.md. "
                "Chạy: python scripts/sync_repo_rules.py"
            )


def _check_facade_ast_no_wrappers(rel: str, cls_name: str, errors: list[str]) -> None:
    """Cấm định nghĩa method nghiệp vụ hoặc wrapper 2 dòng trực tiếp trong class Facade."""
    path = REPO_ROOT / rel
    if not path.is_file():
        return
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == cls_name:
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name != "__init__":
                    errors.append(
                        f"VIOLATION: Facade {rel} định nghĩa method `{cls_name}.{item.name}` trực tiếp "
                        "(vi phạm A1/A3 — phải gắn trong `_attach_atoms()` từ *_atoms/)."
                    )


def _extract_version_from_doc(rel: str) -> str | None:
    path = REPO_ROOT / rel
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    patterns = (
        r"\*\*Phiên bản:\*\*\s*`?v?(\d+\.\d+\.\d+)`?",
        r"^##\s*\[v?(\d+\.\d+\.\d+)\]",
        r"version[:\s-]+v?(\d+\.\d+\.\d+)",
    )
    for pat in patterns:
        m = re.search(pat, text, flags=re.IGNORECASE | re.MULTILINE)
        if m:
            return m.group(1)
    return None


def check_version_sync(errors: list[str]) -> None:
    """Kiểm tra đồng bộ VERSION giữa app/config.py, app/__init__.py và các tài liệu."""
    try:
        cfg_mod = importlib.import_module("app.config")
        app_mod = importlib.import_module("app")
    except Exception as exc:
        errors.append(f"VIOLATION: Không import được app.config / app để kiểm VERSION: {exc}")
        return

    code_ver = getattr(cfg_mod, "VERSION", None)
    init_ver = getattr(app_mod, "__version__", None)
    if not code_ver:
        errors.append("VIOLATION: app/config.py thiếu hằng số VERSION.")
        return
    if init_ver != code_ver:
        errors.append(
            f"VIOLATION: app/__init__.py (__version__={init_ver!r}) lệch app/config.py (VERSION={code_ver!r})."
        )

    for doc in ("SPEC.md", "README.md", "CHANGELOG.md", "AGENTS.md"):
        doc_path = REPO_ROOT / doc
        if not doc_path.is_file():
            errors.append(f"VIOLATION: Thiếu tài liệu bắt buộc {doc} khi kiểm đồng bộ phiên bản.")
            continue
        doc_ver = _extract_version_from_doc(doc)
        if doc_ver != code_ver:
            errors.append(
                f"VIOLATION: Phiên bản trong {doc} ({doc_ver!r}) != app/config.py VERSION ({code_ver!r})."
            )


def check_code_architecture(errors: list[str]) -> None:
    """Kiểm tra Rules A1–A6 trên server.py, 4 Facades và 11 Atom Modules."""
    for rel, limit in FACADE_LIMITS.items():
        p = REPO_ROOT / rel
        if not p.is_file():
            errors.append(f"VIOLATION: Thiếu Facade/Entrypoint bắt buộc: {rel}")
            continue
        n = len(p.read_text(encoding="utf-8").splitlines())
        print(f"[FACADE] {rel:18s}: {n:3d} / {limit:3d} lines")
        if n > limit:
            errors.append(f"VIOLATION: Facade {rel} có {n} dòng (trần cứng {limit})")

    for d in ATOM_DIRS:
        dir_path = REPO_ROOT / d
        if not dir_path.is_dir():
            errors.append(f"VIOLATION: Thiếu thư mục Atom: {d}")
            continue
        py_files = [p for p in sorted(dir_path.glob("*.py")) if p.name != "__init__.py"]
        if not py_files:
            errors.append(f"VIOLATION: Thư mục Atom {d} chưa có file Atom nào.")
        for p in py_files:
            n = len(p.read_text(encoding="utf-8").splitlines())
            rel = p.relative_to(REPO_ROOT).as_posix()
            print(f"[ATOM]   {rel:42s}: {n:3d} / {ATOM_MAX_LINES:3d} lines")
            if n > ATOM_MAX_LINES:
                errors.append(f"VIOLATION: Atom {rel} có {n} dòng (trần cứng {ATOM_MAX_LINES})")

    _check_facade_ast_no_wrappers("app/sandbox.py", "PathSandbox", errors)
    _check_facade_ast_no_wrappers("app/auth.py", "BridgeAuthGuard", errors)

    try:
        sb_mod = importlib.import_module("app.sandbox")
        auth_mod = importlib.import_module("app.auth")
        main_mod = importlib.import_module("app.main")
    except Exception as exc:
        errors.append(f"VIOLATION: Không import được Facade để kiểm inspect: {exc}")
        return

    for cls_obj, prefix, label in (
        (getattr(sb_mod, "PathSandbox", None), "app.sandbox_atoms.", "PathSandbox"),
        (getattr(auth_mod, "BridgeAuthGuard", None), "app.auth_atoms.", "BridgeAuthGuard"),
    ):
        if cls_obj is None:
            errors.append(f"VIOLATION: Thiếu class {label}.")
            continue
        attached = [
            name for name, val in vars(cls_obj).items()
            if not name.startswith("__") and callable(val)
        ]
        if not attached:
            errors.append(f"VIOLATION: {label} chưa gắn method nào từ {prefix}*.")
        for name in attached:
            fn = getattr(cls_obj, name)
            mod = inspect.getmodule(fn)
            mod_name = mod.__name__ if mod else "<unknown>"
            if not mod_name.startswith(prefix):
                errors.append(
                    f"VIOLATION: {label}.{name} định nghĩa ở {mod_name}, kỳ vọng {prefix}*"
                )

    main_all = getattr(main_mod, "__all__", [])
    for tool_name in REQUIRED_TOOLS:
        if tool_name not in main_all:
            errors.append(f"VIOLATION: app/main.py __all__ thiếu tool `{tool_name}` (A6).")
            continue
        fn = getattr(main_mod, tool_name, None)
        if fn is None:
            errors.append(f"VIOLATION: app/main.py thiếu biểu tượng `{tool_name}`.")
            continue
        mod = inspect.getmodule(fn)
        mod_name = mod.__name__ if mod else "<unknown>"
        if not mod_name.startswith("app.tool_atoms."):
            errors.append(
                f"VIOLATION: Tool `{tool_name}` định nghĩa ở {mod_name}, kỳ vọng app.tool_atoms.*"
            )

    check_version_sync(errors)


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=False
    )


def check_handoff_protocol(errors: list[str]) -> None:
    """Kiểm tra đồng bộ Checklist Mục 7 & Handoff Log Mục 13 trong PLAN.md."""
    plan_path = REPO_ROOT / "PLAN.md"
    if not plan_path.is_file():
        errors.append("VIOLATION: Thiếu PLAN.md để kiểm tra Handoff Protocol.")
        return

    text = plan_path.read_text(encoding="utf-8")
    handoff_marker = "## 13. 📝 Nhật Ký Thực Thi (Handoff Log)"
    if handoff_marker not in text:
        errors.append(
            f"VIOLATION: PLAN.md thiếu mục bắt buộc `{handoff_marker}`."
        )
        return

    task_re = re.compile(
        r"^-\s+\[(x| )\]\s+\*{0,2}(Task\s+\d+\.\d+)\b", re.IGNORECASE
    )
    tasks: list[tuple[bool, str, str]] = []
    for raw_line in text.splitlines():
        m = task_re.match(raw_line.strip())
        if m:
            done = m.group(1).lower() == "x"
            task_id = re.sub(r"\s+", " ", m.group(2)).strip()
            tasks.append((done, task_id, raw_line.strip()))

    if not tasks:
        errors.append("VIOLATION: PLAN.md Mục 7 chưa có danh sách Task `- [ ]` / `- [x]`.")
        return

    handoff_section = text.split(handoff_marker, 1)[1]
    log_re = re.compile(r"^-\s+`?\[\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}\].+")
    log_lines = [
        ln.strip() for ln in handoff_section.splitlines() if log_re.match(ln.strip())
    ]
    if not log_lines:
        errors.append(
            "VIOLATION: PLAN.md Mục 13 (Handoff Log) chưa có dòng log `- [YYYY-MM-DD HH:MM]` nào."
        )
        return

    last_log = log_lines[-1]
    done_tasks = [t for t in tasks if t[0]]
    pending_tasks = [t for t in tasks if not t[0]]
    next_task_id = pending_tasks[0][1] if pending_tasks else "ALL_DONE"
    next_task_line = pending_tasks[0][2] if pending_tasks else "ALL_DONE"

    next_match = re.search(
        r"\bNext:\s*(Task\s+\d+\.\d+|ALL_DONE)\b", last_log, flags=re.IGNORECASE
    )
    if not next_match:
        errors.append(
            "VIOLATION: Dòng cuối Handoff Log trong PLAN.md thiếu `Next: Task X.Y` hoặc `Next: ALL_DONE`."
        )
    else:
        recorded_next = re.sub(r"\s+", " ", next_match.group(1)).strip()
        if recorded_next.lower() != next_task_id.lower():
            errors.append(
                f"VIOLATION: Handoff Log trong PLAN.md lệch với Checklist Mục 7 "
                f"(Handoff Next={recorded_next!r}, nhưng Task [ ] đầu tiên là {next_task_id!r})."
            )

    if done_tasks:
        last_done_id = done_tasks[-1][1]
        log_task_match = re.search(
            r"\]\s*(Task\s+\d+\.\d+)\s*:", last_log, flags=re.IGNORECASE
        )
        if log_task_match:
            logged_done = re.sub(r"\s+", " ", log_task_match.group(1)).strip()
            if logged_done.lower() != last_done_id.lower():
                errors.append(
                    f"VIOLATION: Handoff Log trong PLAN.md lệch với Checklist Mục 7 "
                    f"(Handoff ghi {logged_done!r}, nhưng Task [x] cuối cùng là {last_done_id!r})."
                )

    print(f"[STATE]  LAST_HANDOFF: {last_log}")
    print(f"[STATE]  NEXT_TASK   : {next_task_line}")


def check_docs_touched(errors: list[str]) -> None:
    """Khi là git repo và có thay đổi ở app/ hoặc tests/, kiểm tra cập nhật đủ 5 tài liệu."""
    if not (REPO_ROOT / ".git").exists():
        print("[SKIP]   Chưa khởi tạo .git trong repo — bỏ qua kiểm tra git diff cho docs.")
        return

    status_proc = _git("status", "--porcelain")
    if status_proc.returncode != 0:
        errors.append(f"VIOLATION: git status thất bại: {status_proc.stderr.strip()}")
        return

    changed_paths: list[str] = []
    for line in status_proc.stdout.splitlines():
        if len(line) > 3:
            p = line[3:].strip().split(" -> ")[-1].replace("\\", "/")
            if p:
                changed_paths.append(p)

    code_touched = [
        p for p in changed_paths
        if p == "server.py"
        or p == "tray.py"
        or p.startswith("app/")
        or p.startswith("tests/")
        or p.startswith("browser-bridge/")
        or p.startswith("src_tray/")
    ]
    if not code_touched:
        print("[DOCS]   Không phát hiện thay đổi ở app/, tests/ hoặc server.py.")
        return

    changed_set = set(changed_paths)
    has_head = _git("rev-parse", "--verify", "HEAD").returncode == 0

    for doc in REQUIRED_DOCS_ON_CODE_CHANGE:
        doc_path = REPO_ROOT / doc
        if not doc_path.is_file():
            errors.append(f"VIOLATION: Thay đổi code nhưng thiếu tài liệu bắt buộc: {doc}")
            continue
        if doc not in changed_set:
            errors.append(
                f"VIOLATION: Đã sửa code ({', '.join(code_touched[:3])}) nhưng {doc} chưa có thay đổi."
            )
            continue
        if has_head and doc in set(_git("ls-files", doc).stdout.splitlines()):
            diff_out = _git("diff", "HEAD", "-U0", "--", doc).stdout
            added = [
                ln[1:].strip()
                for ln in diff_out.splitlines()
                if ln.startswith("+") and not ln.startswith("+++")
            ]
            if not any(ln for ln in added):
                errors.append(
                    f"VIOLATION: {doc} chỉ có thay đổi rỗng/whitespace — bắt buộc ghi nội dung thật."
                )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--strict-code",
        action="store_true",
        help="Bắt buộc thư mục app/ đã tồn tại và kiểm tra đầy đủ Rules A1–A6.",
    )
    parser.add_argument(
        "--require-docs-touched",
        action="store_true",
        help="Khi là git repo và có đổi app/ hoặc tests/, bắt buộc đã cập nhật 5 docs chính.",
    )
    args = parser.parse_args()

    errors: list[str] = []
    check_rule_sync(errors)
    check_handoff_protocol(errors)

    app_exists = (REPO_ROOT / "app" / "__init__.py").is_file()
    if app_exists or args.strict_code:
        check_code_architecture(errors)
    else:
        print("[SKIP]   Thư mục app/ chưa tạo (Pha 1) — bỏ qua kiểm tra Python Facade/Atom.")

    if args.require_docs_touched:
        check_docs_touched(errors)

    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1

    print("ATOMIC_ARCHITECTURE_GUARD_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

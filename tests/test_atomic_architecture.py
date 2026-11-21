"""Kiểm thử tự động Kiến Trúc Nguyên Tử (Rules A1–A6), trần dòng, inspect.getmodule và đồng bộ VERSION."""
from __future__ import annotations

import ast
import importlib
import inspect
import re
from pathlib import Path

import app
import app.auth as auth_mod
import app.config as config_mod
import app.main as main_mod
import app.sandbox as sandbox_mod

REPO_ROOT = Path(__file__).resolve().parent.parent

FACADE_LIMITS = {
    "server.py": 35,
    "app/config.py": 90,
    "app/sandbox.py": 100,
    "app/auth.py": 90,
    "app/main.py": 140,
}

ATOM_MODULES = {
    "app/sandbox_atoms/ntfs_and_roots.py",
    "app/sandbox_atoms/deny_policy.py",
    "app/sandbox_atoms/diff_validator.py",
    "app/sandbox_atoms/atomic_io_and_backup.py",
    "app/auth_atoms/token_and_rate.py",
    "app/auth_atoms/audit_logger.py",
    "app/auth_atoms/user_store.py",
    "app/tool_atoms/read_fs_tools.py",
    "app/tool_atoms/search_tools.py",
    "app/tool_atoms/git_read_tools.py",
    "app/tool_atoms/write_tools.py",
    "app/tool_atoms/delete_tools.py",
    "app/tool_atoms/git_write_tools.py",
    "app/tool_atoms/move_tools.py",
    "app/tool_atoms/batch_tools.py",
    "app/tool_atoms/binary_tools.py",
    "app/tool_atoms/exec_tools.py",
    "app/admin_atoms/domain_and_funnel.py",
    "app/admin_atoms/sandbox_and_backups.py",
    "app/admin_atoms/ui_routes.py",
    "app/admin_atoms/profiles_and_browser.py",
    "app/admin_atoms/agent_kit_and_rest.py",
    "app/admin_atoms/users_admin.py",
    "app/admin_atoms/prompt_builder.py",
}

REQUIRED_TOOLS = (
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


def test_facade_and_entrypoint_line_ceilings() -> None:
    for rel, max_lines in FACADE_LIMITS.items():
        path = REPO_ROOT / rel
        assert path.is_file(), f"Thiếu file bắt buộc {rel}"
        lines = len(path.read_text(encoding="utf-8").splitlines())
        assert lines <= max_lines, f"{rel} có {lines} dòng, vượt trần {max_lines}"


def test_all_fifteen_atom_modules_exist_and_under_400_lines() -> None:
    found: set[str] = set()
    for folder in ("app/sandbox_atoms", "app/auth_atoms", "app/tool_atoms", "app/admin_atoms"):
        for py in (REPO_ROOT / folder).glob("*.py"):
            if py.name != "__init__.py":
                found.add(py.relative_to(REPO_ROOT).as_posix())
    assert found == ATOM_MODULES
    for rel in sorted(ATOM_MODULES):
        lines = len((REPO_ROOT / rel).read_text(encoding="utf-8").splitlines())
        assert lines <= 400, f"Atom {rel} có {lines} dòng (> 400)"


def test_facades_have_no_inline_wrapper_methods() -> None:
    for rel, cls_name in (("app/sandbox.py", "PathSandbox"), ("app/auth.py", "BridgeAuthGuard")):
        tree = ast.parse((REPO_ROOT / rel).read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name == cls_name:
                methods = [
                    n.name for n in node.body
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name != "__init__"
                ]
                assert methods == [], f"{rel}::{cls_name} không được định nghĩa wrapper {methods}"


def test_bound_methods_and_tools_resolve_to_atom_modules() -> None:
    for cls_obj, prefix in (
        (sandbox_mod.PathSandbox, "app.sandbox_atoms."),
        (auth_mod.BridgeAuthGuard, "app.auth_atoms."),
    ):
        attached = [k for k, v in vars(cls_obj).items() if not k.startswith("__") and callable(v)]
        assert attached, f"{cls_obj.__name__} chưa được gắn method nào"
        for name in attached:
            fn = getattr(cls_obj, name)
            mod = inspect.getmodule(fn)
            assert mod is not None and mod.__name__.startswith(prefix), (
                f"{cls_obj.__name__}.{name} phải thuộc {prefix}*, thực tế: {mod}"
            )
            src = inspect.getsource(fn)
            assert "def " in src

    for tool_name in REQUIRED_TOOLS:
        assert tool_name in main_mod.__all__, f"app/main.py __all__ thiếu {tool_name}"
        fn = getattr(main_mod, tool_name)
        mod = inspect.getmodule(fn)
        assert mod is not None and mod.__name__.startswith("app.tool_atoms."), (
            f"Tool {tool_name} phải thuộc app.tool_atoms.*, thực tế: {mod}"
        )


def test_all_exports_and_version_sync() -> None:
    assert app.__version__ == config_mod.VERSION
    assert set(sandbox_mod.__all__) >= {"PathSandbox", "SandboxError", "sandbox"}
    assert set(auth_mod.__all__) >= {"CURRENT_CLIENT_IP", "BridgeAuthGuard", "BridgeAuthMiddleware", "auth_guard"}
    for doc_name in ("SPEC.md", "README.md", "CHANGELOG.md", "AGENTS.md"):
        text = (REPO_ROOT / doc_name).read_text(encoding="utf-8")
        m = re.search(
            r"(?:\*\*Phiên bản:\*\*\s*`?v?(\d+\.\d+\.\d+)`?|^##\s*\[v?(\d+\.\d+\.\d+)\])",
            text,
            flags=re.MULTILINE,
        )
        assert m is not None, f"Không tìm thấy phiên bản trong {doc_name}"
        doc_ver = m.group(1) or m.group(2)
        assert doc_ver == config_mod.VERSION, f"{doc_name} ghi {doc_ver} != {config_mod.VERSION}"


def test_server_module_imports_cleanly() -> None:
    srv = importlib.import_module("server")
    assert "main" in srv.__all__ and callable(srv.main)

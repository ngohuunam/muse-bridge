"""Atom Universal Multi-Agent Kit: REST Tool Dispatcher, OpenAPI 3.1, SKILL.md & Userscript."""
from __future__ import annotations

import inspect
import re
from typing import Any

from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse

from app.config import BASE_DIR
from app.sandbox_atoms.ntfs_and_roots import SandboxError

TOOL_NAMES: tuple[str, ...] = (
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

_TOOL_ALIASES: dict[str, str] = {
    "repo_search": "repo_grep", "search": "repo_grep", "grep": "repo_grep",
    "find_in_files": "repo_grep", "repo_find": "repo_grep",
    "list": "repo_list", "ls": "repo_list", "dir": "repo_list",
    "list_dir": "repo_list", "list_files": "repo_list", "repo_ls": "repo_list", "repo_dir": "repo_list",
    "read": "repo_read", "read_file": "repo_read", "cat": "repo_read",
    "view_file": "repo_read", "open_file": "repo_read", "repo_cat": "repo_read", "repo_view": "repo_read",
    "write": "repo_write", "write_file": "repo_write", "create_file": "repo_write", "save_file": "repo_write",
    "replace": "repo_replace", "edit": "repo_replace", "edit_file": "repo_replace",
    "str_replace": "repo_replace", "repo_edit": "repo_replace",
    "patch": "repo_patch", "apply_patch": "repo_patch", "git_apply": "repo_patch", "apply_diff": "repo_patch",
    "status": "repo_status", "git_status": "repo_status",
    "diff": "repo_diff", "git_diff": "repo_diff",
    "test": "repo_test", "pytest": "repo_test", "run_tests": "repo_test", "run_test": "repo_test",
    "delete": "repo_delete", "delete_file": "repo_delete", "remove": "repo_delete",
    "rm": "repo_delete", "unlink": "repo_delete", "repo_remove": "repo_delete",
    "commit": "repo_commit", "git_commit": "repo_commit",
    "push": "repo_push", "git_push": "repo_push",
    "move": "repo_move", "rename": "repo_move", "mv": "repo_move", "repo_rename": "repo_move",
    "restore": "repo_restore", "undelete": "repo_restore", "repo_undelete": "repo_restore",
    "read_many": "repo_read_many", "repo_read_batch": "repo_read_many",
    "write_many": "repo_write_many", "repo_write_batch": "repo_write_many",
    "read_binary": "repo_read_binary", "repo_download": "repo_read_binary",
    "write_binary": "repo_write_binary", "repo_upload": "repo_write_binary",
}

_PATH_KEYS: tuple[str, ...] = ("file_path", "filepath", "file", "dir", "directory", "folder", "root", "target_path", "repo")
_PARAM_ALIASES: dict[str, dict[str, tuple[str, ...]]] = {
    "repo_grep": {"path": _PATH_KEYS, "pattern": ("query", "regex", "search", "q", "keyword", "term"), "glob": ("include", "file_pattern", "filter"), "max_results": ("limit", "max_matches", "top_k")},
    "repo_list": {"path": _PATH_KEYS, "depth": ("max_depth", "levels")},
    "repo_read": {"path": _PATH_KEYS, "offset": ("start_line", "start", "from_line", "line_start"), "limit": ("max_lines", "count", "lines")},
    "repo_write": {"path": _PATH_KEYS, "content": ("text", "body", "data", "new_content"), "expected_sha256": ("sha256", "hash")},
    "repo_replace": {"path": _PATH_KEYS, "old": ("old_str", "old_text", "search", "target", "find"), "new": ("new_str", "new_text", "replace", "replacement"), "expected_sha256": ("sha256", "hash")},
    "repo_patch": {"diff": ("patch", "unified_diff", "changes"), "repo": ("path", "project", "repository")},
    "repo_status": {"repo": ("path", "project", "repository")},
    "repo_diff": {"repo": ("path", "project", "repository")},
    "repo_test": {"repo": ("path", "project", "repository")},
    "repo_delete": {"path": _PATH_KEYS, "expected_sha256": ("sha256", "hash"), "recursive": ("force", "recurse")},
    "repo_commit": {"repo": ("project", "repository"), "message": ("msg", "commit_message"), "exclude": ("excludes", "skip")},
    "repo_push": {"repo": ("project", "repository"), "remote": ("upstream",), "branch": ("ref",)},
    "repo_move": {"path": _PATH_KEYS, "new_path": ("dest", "destination", "target", "new_name"), "expected_sha256": ("sha256", "hash")},
    "repo_restore": {"trash_name": ("name", "trash", "entry"), "dest_path": ("dest", "destination", "target", "path")},
    "repo_read_many": {"paths": ("files", "path", "file_paths")},
    "repo_write_many": {"files": ("items", "batch")},
    "repo_read_binary": {"path": _PATH_KEYS, "offset": ("start", "byte_offset"), "chunk_bytes": ("chunk", "size", "length")},
    "repo_write_binary": {"path": _PATH_KEYS, "data_base64": ("data", "base64", "content_base64"), "expected_sha256": ("sha256", "hash")},
}


def _normalize_tool_and_args(tool_name: str, arguments: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Ánh xạ tên tool alias (vd repo_search -> repo_grep) và tên tham số phổ biến (vd query -> pattern)."""
    clean_name = str(tool_name or "").strip().lower()
    canonical = _TOOL_ALIASES.get(clean_name, clean_name)
    out = dict(arguments) if isinstance(arguments, dict) else {}
    for target_key, alias_keys in _PARAM_ALIASES.get(canonical, {}).items():
        if target_key not in out:
            for ak in alias_keys:
                if ak in out:
                    out[target_key] = out[ak]
                    break
    if canonical == "repo_read_many" and isinstance(out.get("paths"), str) and out["paths"].strip():
        out["paths"] = [out["paths"].strip()]
    if canonical == "repo_read" and "limit" not in out:
        for end_k in ("end_line", "to_line", "line_end", "end"):
            if end_k in out:
                try:
                    start_v = max(1, int(out.get("offset", 1)))
                    out["limit"] = max(1, int(out[end_k]) - start_v + 1)
                except (TypeError, ValueError):
                    pass
                break
    return canonical, out


def _error_payload(tool_name: str, msg: Any) -> dict[str, Any]:
    text = str(msg)
    payload: dict[str, Any] = {"ok": False, "tool": tool_name, "error": text}
    m = re.match(r"^\s*\[([a-zA-Z0-9_.:-]+)\]", text)
    if m:
        payload["error_code"] = m.group(1)
    return payload


def _json_type_for_annotation(annotation: Any) -> dict[str, Any]:
    text = str(annotation).lower()
    if "int" in text:
        return {"type": "integer"}
    if "bool" in text:
        return {"type": "boolean"}
    if "list" in text and "dict" in text:
        return {"type": "array", "items": {"type": "object"}}
    if "list" in text:
        return {"type": "array", "items": {"type": "string"}}
    if "dict" in text:
        return {"type": "object"}
    return {"type": "string"}


def execute_rest_tool(tool_name: str, arguments: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """Thực thi 1 trong 18 MCP tool qua REST và trả mã HTTP + payload JSON."""
    import app.main as _main_mod

    tool_name, arguments = _normalize_tool_and_args(tool_name, arguments)
    if tool_name not in TOOL_NAMES:
        return 404, {"ok": False, "error": f"Unknown tool: {tool_name}"}
    fn = getattr(_main_mod, tool_name, None)
    if not callable(fn):
        return 404, {"ok": False, "error": f"Tool not callable: {tool_name}"}

    sig = inspect.signature(fn)
    call_kwargs = {k: v for k, v in arguments.items() if k in sig.parameters}
    try:
        result = fn(**call_kwargs)
    except (ValueError, SandboxError, TypeError) as exc:
        return 400, _error_payload(tool_name, exc)
    except Exception as exc:
        return 500, _error_payload(tool_name, exc)

    if isinstance(result, str) and result.lstrip().startswith("["):
        return 400, _error_payload(tool_name, result)
    return 200, {"ok": True, "tool": tool_name, "result": result}


def build_openapi_spec() -> dict[str, Any]:
    """Sinh schema OpenAPI 3.1.0 cho ChatGPT Custom GPT Actions & HTTP Agents."""
    import app.config as _cfg_mod
    import app.main as _main_mod

    cfg = _cfg_mod.settings
    err_responses = {
        "400": {"description": "Invalid argument, sandbox denial, or tool execution error"},
        "401": {"description": "Unauthorized: missing or invalid Bearer token"},
        "403": {"description": "Forbidden: role permission denied or host rejected"},
        "429": {"description": "Rate limit exceeded or IP temporarily locked (see Retry-After header)"},
    }

    paths: dict[str, Any] = {
        "/tools": {
            "post": {
                "operationId": "dispatchTool",
                "summary": "Gọi bất kỳ tool nào trong 18 tools của muse-bridge",
                "description": "Gọi repo_list với path=@profiles để xem các đích được cấp.",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["tool"],
                                "properties": {
                                    "tool": {"type": "string", "enum": list(TOOL_NAMES)},
                                    "arguments": {"type": "object", "default": {}},
                                },
                            }
                        }
                    },
                },
                "responses": {"200": {"description": "Tool execution result"}, **err_responses},
            }
        }
    }

    for name in TOOL_NAMES:
        fn = getattr(_main_mod, name)
        sig = inspect.signature(fn)
        props: dict[str, Any] = {}
        required: list[str] = []
        for pname, param in sig.parameters.items():
            schema = _json_type_for_annotation(param.annotation)
            if param.default is inspect.Parameter.empty:
                required.append(pname)
            elif param.default is not None:
                schema["default"] = param.default
            props[pname] = schema
        paths[f"/tools/{name}"] = {
            "post": {
                "operationId": name,
                "summary": (inspect.getdoc(fn) or name).splitlines()[0],
                "description": "Tool access depends on the bearer token and profile permissions.",
                "requestBody": {
                    "required": bool(required),
                    "content": {
                        "application/json": {
                            "schema": {"type": "object", "properties": props, **({"required": required} if required else {})}
                        }
                    },
                },
                "responses": {"200": {"description": f"Output from {name}"}, **err_responses},
            }
        }

    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Muse Bridge Universal Tool API",
            "version": _cfg_mod.VERSION,
            "description": "Workspace bridge. Active profile metadata requires authentication.",
        },
        "servers": [
            {"url": f"https://{cfg.tailscale_domain}/ui/api", "description": "Tailscale Funnel HTTPS"},
            {"url": f"http://{cfg.host}:{cfg.port}/ui/api", "description": "Localhost HTTP"},
        ],
        "components": {
            "securitySchemes": {
                "BearerAuth": {"type": "http", "scheme": "bearer"},
            }
        },
        "security": [{"BearerAuth": []}],
        "paths": paths,
    }


def build_agent_skill_markdown() -> str:
    """Nạp docs/AGENT-SKILL.md kèm bảng trạng thái @profiles live."""
    import app.config as _cfg_mod
    import app.sandbox as _sb_mod

    cfg = _cfg_mod.settings
    skill_file = BASE_DIR / "docs" / "AGENT-SKILL.md"
    base_md = skill_file.read_text(encoding="utf-8") if skill_file.is_file() else "# Muse Bridge Skill\n"
    profiles = _sb_mod.sandbox.list_profiles()
    default = _sb_mod.sandbox.visible_default_profile()
    base_url = f"https://{cfg.tailscale_domain}" if cfg.tailscale_domain else f"http://{cfg.host}:{cfg.port}"
    lines = [
        "\n\n---\n\n## Trạng Thái Live Trên Máy Hiện Tại",
        f"- **Default Profile:** {f'`@{default}`' if default else 'Không có trong scope'}",
        f"- **REST Endpoint:** `{base_url}/ui/api/tools`",
        f"- **MCP Endpoint:** `{base_url}/mcp`",
        f"- **OpenAPI Schema:** `{base_url}/ui/api/openapi.json`",
        "- **Các `@profiles` đang bật:**",
    ]
    for p in profiles:
        path_hint = f" -> `{p['path']}`" if "path" in p else ""
        lines.append(f"  - `@{p['id']}` ({str(p.get('mode', 'rw')).upper()}){path_hint}")
    if not profiles:
        lines.append("  - *(Chưa có profile nào đang bật)*")
    return base_md.rstrip() + "\n" + "\n".join(lines) + "\n"


def build_userscript_js() -> str:
    """Sinh Tampermonkey Userscript vượt CSP cho gemini.google.com và các web chat AI."""
    import app.config as _cfg_mod

    cfg = _cfg_mod.settings
    us_path = BASE_DIR / "app" / "static" / "muse-bridge.user.js"
    raw = us_path.read_text(encoding="utf-8")
    default_url = f"https://{cfg.tailscale_domain}" if cfg.tailscale_domain else f"http://{cfg.host}:{cfg.port}"
    return raw.replace("__DEFAULT_BRIDGE_URL__", default_url)


def register_agent_kit_routes(mcp_instance: FastMCP) -> None:
    """Đăng ký các endpoint /ui/api/tools, /ui/api/openapi.json, /ui/api/skill.md, userscript."""

    async def _post_tool_dispatch(request: Request) -> JSONResponse:
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "error": "Invalid JSON body"}, status_code=400)
        if not isinstance(body, dict):
            return JSONResponse({"ok": False, "error": "JSON body must be an object"}, status_code=400)
        path_tool = request.path_params.get("tool_name")
        tool_name = str(path_tool or body.get("tool", "")).strip()
        if path_tool:
            args = body.get("arguments") if isinstance(body.get("arguments"), dict) else body
        else:
            args = body.get("arguments") if isinstance(body.get("arguments"), dict) else {}
        code, payload = execute_rest_tool(tool_name, args)
        return JSONResponse(payload, status_code=code)

    async def _get_openapi(_request: Request) -> JSONResponse:
        return JSONResponse(build_openapi_spec())

    async def _get_skill(request: Request) -> Any:
        text = build_agent_skill_markdown()
        if request.query_params.get("format") == "json":
            return JSONResponse({"filename": "SKILL.md", "content": text})
        return PlainTextResponse(text, media_type="text/markdown; charset=utf-8")

    async def _get_userscript(_request: Request) -> PlainTextResponse:
        return PlainTextResponse(
            build_userscript_js(),
            media_type="application/javascript; charset=utf-8",
            headers={"Content-Disposition": 'inline; filename="muse-bridge.user.js"'},
        )

    for path, handler, methods in (
        ("/ui/api/tools", _post_tool_dispatch, ["POST"]),
        ("/api/tools", _post_tool_dispatch, ["POST"]),
        ("/ui/api/tools/{tool_name}", _post_tool_dispatch, ["POST"]),
        ("/api/tools/{tool_name}", _post_tool_dispatch, ["POST"]),
        ("/ui/api/openapi.json", _get_openapi, ["GET"]),
        ("/openapi.json", _get_openapi, ["GET"]),
        ("/ui/api/skill.md", _get_skill, ["GET"]),
        ("/api/admin/skill.md", _get_skill, ["GET"]),
        ("/ui/api/userscript.user.js", _get_userscript, ["GET"]),
        ("/api/admin/userscript.user.js", _get_userscript, ["GET"]),
    ):
        mcp_instance.custom_route(path, methods=methods)(handler)

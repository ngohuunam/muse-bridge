"""Atom giao diện Web Dashboard (/ui) và các endpoint Admin API (/ui/api/*)."""
from __future__ import annotations

import html
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from app.config import BASE_DIR

_UI_HTML_PATH = BASE_DIR / "app" / "static" / "index.html"


def _load_ui_html() -> str:
    return _UI_HTML_PATH.read_text(encoding="utf-8")


ADMIN_UI_HTML = _load_ui_html() if _UI_HTML_PATH.is_file() else ""


def _err(exc: Exception, status_code: int = 400) -> JSONResponse:
    return JSONResponse({"error": str(exc)}, status_code=status_code)


def _parse_bool(val: Any, default: bool = False) -> bool:
    """Chuyển đổi giá trị JSON/query sang bool chặt chẽ (tránh bool('false') == True)."""
    if isinstance(val, bool):
        return val
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return val != 0
    if isinstance(val, str):
        norm = val.strip().lower()
        if norm in {"true", "1", "yes", "on"}:
            return True
        if norm in {"false", "0", "no", "off", ""}:
            return False
    return bool(val)


async def _json_body(request: Request) -> dict[str, Any]:
    raw = await request.body()
    if not raw.strip():
        return {}
    data = await request.json()
    if not isinstance(data, dict):
        raise ValueError("JSON body must be an object")
    return data


def register_admin_routes(mcp_instance: FastMCP) -> None:
    """Đăng ký trang /ui (nạp từ app/static/index.html) và các endpoint Admin API lên FastMCP."""

    @mcp_instance.custom_route("/", methods=["GET"])
    async def _root_redirect(_request: Request) -> RedirectResponse:
        return RedirectResponse(url="/ui", status_code=307)

    @mcp_instance.custom_route("/ui", methods=["GET"])
    async def _ui_page(request: Request) -> HTMLResponse:
        import app.config as _cfg_mod

        html_text = _load_ui_html()
        client_host = request.client.host if request.client else ""
        raw_host = (request.headers.get("host") or "").strip()
        host_name = (urlparse(f"//{raw_host}").hostname or "").lower() if raw_host else ""
        is_direct_local = (
            client_host in ("127.0.0.1", "::1", "testclient")
            and host_name in ("127.0.0.1", "localhost", "::1")
            and not request.headers.get("x-forwarded-for")
            and not request.headers.get("forwarded")
            and not request.headers.get("x-real-ip")
            and request.headers.get("sec-fetch-site", "").lower() != "cross-site"
        )
        local_tok = (_cfg_mod.settings.token or "").strip() if is_direct_local else ""
        if local_tok:
            escaped = html.escape(local_tok, quote=True)
            html_text = html_text.replace("<body>", f'<body data-local-token="{escaped}">', 1)
        return HTMLResponse(
            html_text,
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
            },
        )

    @mcp_instance.custom_route("/favicon.ico", methods=["GET"])
    async def _favicon(_request: Request) -> Response:
        return Response(status_code=204)

    async def _get_state(_request: Request) -> JSONResponse:
        import app.auth as _auth_mod
        import app.config as _cfg_mod
        import app.sandbox as _sb_mod
        from app.admin_atoms.domain_and_funnel import detect_tailscale_info
        from app.admin_atoms.profiles_and_browser import ensure_default_profiles
        from app.admin_atoms.sandbox_and_backups import list_discovered_repos, query_audit_logs

        cfg = _cfg_mod.settings
        cur_user = _auth_mod.CURRENT_USER.get() or {}
        role = str(cur_user.get("role") or "admin")
        if role != "admin":
            return JSONResponse({
                "version": _cfg_mod.VERSION,
                "role": role,
                "is_admin": False,
                "user_id": cur_user.get("id"),
                "default_profile": _sb_mod.sandbox.visible_default_profile(),
                "profiles": _sb_mod.sandbox.list_profiles(),
                "mode_legend": {
                    "ro": {"label": "Chỉ đọc", "level": 0},
                    "rw": {"label": "Đọc & Ghi", "level": 1},
                    "rwd": {"label": "Đọc, Ghi & Xoá", "level": 2},
                },
            })
        ensure_default_profiles(cfg)
        ts_info = detect_tailscale_info()
        audit_info = query_audit_logs(limit=25)
        return JSONResponse({
            "version": _cfg_mod.VERSION,
            "role": role,
            "is_admin": True,
            "host": cfg.host,
            "port": cfg.port,
            "tailscale_domain": cfg.tailscale_domain,
            "allowed_hosts": list(cfg.allowed_hosts),
            "read_roots": list(cfg.read_roots),
            "write_roots": list(cfg.write_roots),
            "denied_repos": list(cfg.denied_repos),
            "default_profile": cfg.default_profile,
            "profiles": list(cfg.profiles),
            "mode_legend": {
                "ro": {"label": "Chỉ đọc", "level": 0, "tools": ["repo_list", "repo_read", "repo_grep", "repo_status", "repo_diff", "repo_read_many", "repo_read_binary"]},
                "rw": {"label": "Đọc & Ghi", "level": 1, "tools": ["repo_write", "repo_replace", "repo_patch", "repo_commit", "repo_push", "repo_move", "repo_restore", "repo_write_many", "repo_write_binary"]},
                "rwd": {"label": "Đọc, Ghi & Xoá", "level": 2, "tools": ["repo_delete"]},
            },
            "rate_limit_per_minute": cfg.rate_limit_per_minute,
            "max_auth_failures": cfg.max_auth_failures,
            "auth_lockout_seconds": cfg.auth_lockout_seconds,
            "max_backups": cfg.max_backups,
            "tailscale": ts_info,
            "discovered_repos": list_discovered_repos(cfg),
            "stats": audit_info["stats"],
            "locked_ips": audit_info["locked_ips"],
        })

    async def _post_domain(request: Request) -> JSONResponse:
        from app.admin_atoms.domain_and_funnel import update_tailscale_domain

        try:
            body = await _json_body(request)
            return JSONResponse(update_tailscale_domain(
                domain=body.get("domain"),
                auto_detect=_parse_bool(body.get("auto_detect"), False),
                extra_hosts=body.get("extra_hosts"),
            ))
        except Exception as exc:
            return _err(exc)

    async def _post_funnel(request: Request) -> JSONResponse:
        from app.admin_atoms.domain_and_funnel import control_funnel

        try:
            body = await _json_body(request)
            return JSONResponse(control_funnel(str(body.get("target", "mcp")), _parse_bool(body.get("enable"), True)))
        except Exception as exc:
            return _err(exc)

    async def _post_sandbox(request: Request) -> JSONResponse:
        from app.admin_atoms.sandbox_and_backups import update_sandbox_config

        try:
            return JSONResponse(update_sandbox_config(await _json_body(request)))
        except Exception as exc:
            return _err(exc)

    async def _post_rotate(_request: Request) -> JSONResponse:
        from app.admin_atoms.domain_and_funnel import rotate_bridge_token

        try:
            return JSONResponse(rotate_bridge_token())
        except Exception as exc:
            return _err(exc)

    async def _post_kill(request: Request) -> JSONResponse:
        from app.admin_atoms.domain_and_funnel import execute_kill_switch

        try:
            body = await _json_body(request)
            return JSONResponse(execute_kill_switch(_parse_bool(body.get("rotate_token"), True)))
        except Exception as exc:
            return _err(exc)

    async def _post_unlock(request: Request) -> JSONResponse:
        from app.admin_atoms.sandbox_and_backups import unlock_client_ip

        try:
            body = await _json_body(request)
            return JSONResponse(unlock_client_ip(str(body.get("ip", ""))))
        except Exception as exc:
            return _err(exc)

    async def _get_logs(request: Request) -> JSONResponse:
        from app.admin_atoms.sandbox_and_backups import query_audit_logs

        qp = request.query_params
        try:
            limit_val = int(qp.get("limit", "100"))
        except ValueError as exc:
            return _err(exc)
        return JSONResponse(query_audit_logs(
            limit=limit_val,
            status_filter=qp.get("status", ""),
            tool_filter=qp.get("tool", ""),
            search=qp.get("search", ""),
        ))

    async def _get_backups(request: Request) -> JSONResponse:
        from app.admin_atoms.sandbox_and_backups import list_and_preview_backups

        try:
            return JSONResponse(list_and_preview_backups(request.query_params.get("preview")))
        except Exception as exc:
            return _err(exc)

    async def _post_restore(request: Request) -> JSONResponse:
        from app.admin_atoms.sandbox_and_backups import restore_backup_file

        try:
            body = await _json_body(request)
            return JSONResponse(restore_backup_file(str(body.get("backup_name", "")), str(body.get("target_path", ""))))
        except Exception as exc:
            return _err(exc)

    async def _post_profiles(request: Request) -> JSONResponse:
        from app.admin_atoms.profiles_and_browser import upsert_profile

        try:
            return JSONResponse(upsert_profile(await _json_body(request)))
        except Exception as exc:
            return _err(exc)

    async def _post_profiles_toggle(request: Request) -> JSONResponse:
        from app.admin_atoms.profiles_and_browser import toggle_profile_state

        try:
            body = await _json_body(request)
            return JSONResponse(toggle_profile_state(str(body.get("id", "")), body))
        except Exception as exc:
            return _err(exc)

    async def _post_profiles_delete(request: Request) -> JSONResponse:
        from app.admin_atoms.profiles_and_browser import delete_profile

        try:
            body = await _json_body(request)
            return JSONResponse(delete_profile(str(body.get("id", ""))))
        except Exception as exc:
            return _err(exc)

    async def _get_browse(request: Request) -> JSONResponse:
        from app.admin_atoms.profiles_and_browser import browse_directories

        try:
            return JSONResponse(browse_directories(request.query_params.get("path")))
        except Exception as exc:
            return _err(exc)

    async def _get_users(_request: Request) -> JSONResponse:
        from app.admin_atoms.users_admin import list_users

        return JSONResponse(list_users())

    async def _post_users(request: Request) -> JSONResponse:
        from app.admin_atoms import users_admin

        try:
            body = await _json_body(request)
            action = str(body.get("action") or "")
            if action == "create":
                return JSONResponse(users_admin.create_user(body))
            if action == "rotate":
                return JSONResponse(users_admin.rotate_user_token(str(body.get("id") or "")))
            if action == "update":
                return JSONResponse(users_admin.update_user(str(body.get("id") or ""), body))
            if action == "delete":
                return JSONResponse(users_admin.delete_user(str(body.get("id") or "")))
            return JSONResponse({"error": "invalid_action"}, status_code=400)
        except Exception as exc:
            return _err(exc)

    async def _get_prompt(request: Request) -> JSONResponse:
        from app.admin_atoms.prompt_builder import build_agent_prompt

        try:
            mode = request.query_params.get("mode", "gemini")
            return JSONResponse({"mode": mode, "content": build_agent_prompt(mode)})
        except Exception as exc:
            return _err(exc)

    for path, handler, methods in (
        ("/ui/api/state", _get_state, ["GET"]),
        ("/api/admin/state", _get_state, ["GET"]),
        ("/ui/api/domain", _post_domain, ["POST"]),
        ("/api/admin/domain", _post_domain, ["POST"]),
        ("/ui/api/funnel", _post_funnel, ["POST"]),
        ("/api/admin/funnel", _post_funnel, ["POST"]),
        ("/ui/api/sandbox", _post_sandbox, ["POST"]),
        ("/api/admin/sandbox", _post_sandbox, ["POST"]),
        ("/ui/api/profiles", _post_profiles, ["POST"]),
        ("/api/admin/profiles", _post_profiles, ["POST"]),
        ("/ui/api/profiles/toggle", _post_profiles_toggle, ["POST"]),
        ("/api/admin/profiles/toggle", _post_profiles_toggle, ["POST"]),
        ("/ui/api/profiles/delete", _post_profiles_delete, ["POST"]),
        ("/api/admin/profiles/delete", _post_profiles_delete, ["POST"]),
        ("/ui/api/browse", _get_browse, ["GET"]),
        ("/api/admin/browse", _get_browse, ["GET"]),
        ("/ui/api/token/rotate", _post_rotate, ["POST"]),
        ("/api/admin/token/rotate", _post_rotate, ["POST"]),
        ("/ui/api/kill-switch", _post_kill, ["POST"]),
        ("/api/admin/kill-switch", _post_kill, ["POST"]),
        ("/ui/api/unlock-ip", _post_unlock, ["POST"]),
        ("/api/admin/unlock-ip", _post_unlock, ["POST"]),
        ("/ui/api/logs", _get_logs, ["GET"]),
        ("/api/admin/logs", _get_logs, ["GET"]),
        ("/ui/api/backups", _get_backups, ["GET"]),
        ("/api/admin/backups", _get_backups, ["GET"]),
        ("/ui/api/backups/restore", _post_restore, ["POST"]),
        ("/api/admin/backups/restore", _post_restore, ["POST"]),
        ("/ui/api/users", _get_users, ["GET"]),
        ("/api/admin/users", _get_users, ["GET"]),
        ("/ui/api/users", _post_users, ["POST"]),
        ("/api/admin/users", _post_users, ["POST"]),
        ("/ui/api/prompt", _get_prompt, ["GET"]),
    ):
        mcp_instance.custom_route(path, methods=methods)(handler)

    from app.admin_atoms.agent_kit_and_rest import register_agent_kit_routes

    register_agent_kit_routes(mcp_instance)

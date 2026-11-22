"""Facade Auth & Audit Middleware (Rules A1, A3, A6: <= 90 dòng)."""
from __future__ import annotations

import threading
from contextvars import ContextVar
from typing import Any

from starlette.types import ASGIApp, Receive, Scope, Send

from app.auth_atoms import audit_logger as _audit_logger, token_and_rate as _token_and_rate
from app.auth_atoms import user_store as _user_store
from app.config import BridgeSettings, settings as default_settings

CURRENT_CLIENT_IP: ContextVar[str] = ContextVar("muse_bridge_client_ip", default="127.0.0.1")
CURRENT_USER: ContextVar[dict[str, Any] | None] = ContextVar("muse_bridge_current_user", default=None)


class BridgeAuthGuard:
    """Kiểm soát Bearer token, rate limit, IP lockout, role gate và audit JSONL."""

    def __init__(self, settings: BridgeSettings | None = None) -> None:
        self.settings = settings or default_settings
        self._failures: dict[str, list[float]] = {}
        self._lockouts: dict[str, float] = {}
        self._rate_hits: dict[str, list[float]] = {}
        self._state_lock = threading.Lock()
        self._log_lock = threading.Lock()


def _attach_atoms() -> None:
    """Gắn trực tiếp các hàm từ auth_atoms lên BridgeAuthGuard."""
    for mod, names in (
        (_token_and_rate, ("extract_client_ip", "verify_bearer_token", "resolve_token_identity",
                           "is_ip_locked", "record_auth_failure", "clear_auth_failures", "check_rate_limit")),
        (_user_store, ("find_user_by_token", "assert_tool_allowed")),
        (_audit_logger, ("log_tool_call", "log_auth_event")),
    ):
        for name in names:
            setattr(BridgeAuthGuard, name, getattr(mod, name))


class BridgeAuthMiddleware:
    """ASGI middleware bảo vệ /mcp & Admin/REST trực tiếp trên Starlette app (giữ nguyên lifespan)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        send = _token_and_rate.wrap_cors_send(send, path)
        if scope.get("method") == "OPTIONS":
            await _token_and_rate.send_cors_preflight(send, path)
            return
        if path in _token_and_rate.PUBLIC_PATHS:
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        verdict = _token_and_rate.authorize_request(auth_guard, scope, path, headers)
        if verdict.get("status"):
            await _token_and_rate.send_json_error(scope, receive, send, verdict["payload"], verdict["status"])
            return
        tok_ip = CURRENT_CLIENT_IP.set(verdict["ip"])
        tok_user = CURRENT_USER.set(verdict["user"])
        try:
            await self.app(scope, receive, send)
        finally:
            CURRENT_CLIENT_IP.reset(tok_ip)
            CURRENT_USER.reset(tok_user)


_attach_atoms()
auth_guard = BridgeAuthGuard(default_settings)

__all__ = ["CURRENT_CLIENT_IP", "CURRENT_USER", "BridgeAuthGuard", "BridgeAuthMiddleware", "auth_guard"]

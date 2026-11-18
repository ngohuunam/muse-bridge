"""Facade Auth & Audit Middleware (Rules A1, A3, A6: <= 90 dòng)."""
from __future__ import annotations

import threading
from contextvars import ContextVar

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.auth_atoms import audit_logger as _audit_logger, token_and_rate as _token_and_rate
from app.config import BridgeSettings
from app.config import settings as default_settings

CURRENT_CLIENT_IP: ContextVar[str] = ContextVar("muse_bridge_client_ip", default="127.0.0.1")


class BridgeAuthGuard:
    """Kiểm soát Bearer token, rate limit, IP lockout và audit JSONL."""

    def __init__(self, settings: BridgeSettings | None = None) -> None:
        self.settings = settings or default_settings
        self._failures: dict[str, list[float]] = {}
        self._lockouts: dict[str, float] = {}
        self._rate_hits: dict[str, list[float]] = {}
        self._state_lock = threading.Lock()
        self._log_lock = threading.Lock()


def _attach_atoms() -> None:
    """Gắn trực tiếp các hàm từ auth_atoms lên BridgeAuthGuard."""
    token_methods = (
        "extract_client_ip", "verify_bearer_token", "is_ip_locked",
        "record_auth_failure", "clear_auth_failures", "check_rate_limit",
    )
    for name in token_methods:
        setattr(BridgeAuthGuard, name, getattr(_token_and_rate, name))
    for name in ("log_tool_call", "log_auth_event"):
        setattr(BridgeAuthGuard, name, getattr(_audit_logger, name))


class BridgeAuthMiddleware:
    """ASGI middleware bảo vệ /mcp & Admin/REST trực tiếp trên Starlette app (giữ nguyên lifespan)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        send = _token_and_rate.wrap_cors_send(send, scope.get("path", ""))
        if scope.get("method") == "OPTIONS":
            await _token_and_rate.send_cors_preflight(send)
            return
        if scope.get("path") in _token_and_rate.PUBLIC_PATHS:
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        client = scope.get("client")
        ip = auth_guard.extract_client_ip(headers, client[0] if client else None)
        token_ok = auth_guard.verify_bearer_token(headers.get("authorization"))
        if auth_guard.is_ip_locked(ip) and not (ip in ("127.0.0.1", "::1") and token_ok):
            auth_guard.log_auth_event(ip=ip, status="ip_locked", reason="ip_locked")
            await JSONResponse({"error": "ip_locked", "detail": "IP temporarily locked"}, status_code=429)(scope, receive, send)
            return
        if not token_ok:
            auth_guard.record_auth_failure(ip)
            auth_guard.log_auth_event(ip=ip, status="auth_failed", reason="invalid_token")
            await JSONResponse(
                {"error": "auth_failed", "detail": "Unauthorized"}, status_code=401, headers={"WWW-Authenticate": "Bearer"}
            )(scope, receive, send)
            return
        auth_guard.clear_auth_failures(ip)
        if not auth_guard.check_rate_limit("default"):
            auth_guard.log_auth_event(ip=ip, status="rate_limited", reason="rate_limit_exceeded")
            await JSONResponse({"error": "rate_limited", "detail": "Rate limit exceeded"}, status_code=429)(scope, receive, send)
            return
        tok = CURRENT_CLIENT_IP.set(ip)
        try:
            await self.app(scope, receive, send)
        finally:
            CURRENT_CLIENT_IP.reset(tok)


_attach_atoms()
auth_guard = BridgeAuthGuard(default_settings)

__all__ = ["CURRENT_CLIENT_IP", "BridgeAuthGuard", "BridgeAuthMiddleware", "auth_guard"]

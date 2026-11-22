"""Atom xác thực Bearer token constant-time, rate limit và khoá IP chống brute-force."""
from __future__ import annotations

import hmac
import ipaddress
import os
import re
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from starlette.responses import JSONResponse
from starlette.types import Receive, Scope, Send

from app.auth_atoms import user_store as _user_store

_TRUSTED_PROXY_HOSTS = {None, "", "127.0.0.1", "::1", "localhost", "testclient"}
PUBLIC_PATHS: tuple[str, ...] = ("/healthz", "/", "/ui", "/favicon.ico", "/openapi.json", "/ui/api/openapi.json")

CORS_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"access-control-allow-origin", b"*"),
    (b"access-control-allow-methods", b"GET, POST, OPTIONS"),
    (b"access-control-allow-headers", b"Authorization, Content-Type, Accept, Mcp-Session-Id"),
    (b"access-control-allow-private-network", b"true"),
)


def _is_html_ui_path(path: str) -> bool:
    return path.rstrip("/") in ("", "/ui")


def wrap_cors_send(
    send: Callable[[dict[str, Any]], Awaitable[None]],
    path: str = "",
) -> Callable[[dict[str, Any]], Awaitable[None]]:
    """Bọc ASGI send để gắn CORS & PNA lên API (tắt ACAO: * trên HTML / và /ui)."""
    if _is_html_ui_path(path):
        return send
    cors_map = {k.lower(): (k, v) for k, v in CORS_HEADERS}

    async def _send_with_cors(message: dict[str, Any]) -> None:
        if message.get("type") == "http.response.start":
            existing = list(message.get("headers", []))
            present = {k.lower() for k, _ in existing}
            for lk, pair in cors_map.items():
                if lk not in present:
                    existing.append(pair)
            message = {**message, "headers": existing}
        await send(message)

    return _send_with_cors


async def send_cors_preflight(
    send: Callable[[dict[str, Any]], Awaitable[None]],
    path: str = "",
) -> None:
    """Trả ngay HTTP 204 cho CORS preflight OPTIONS (tắt CORS trên HTML / và /ui)."""
    headers = [] if _is_html_ui_path(path) else list(CORS_HEADERS)
    await send({"type": "http.response.start", "status": 204, "headers": headers})
    await send({"type": "http.response.body", "body": b""})


def client_ip_from_scope(scope: Scope, headers: Mapping[str, str]) -> str:
    """Trích IP client từ ASGI scope + headers (tiện dùng trong middleware facade)."""
    client = scope.get("client")
    return extract_client_ip(None, headers, client[0] if client else None)


async def send_json_error(
    scope: Scope, receive: Receive, send: Send, payload: dict[str, Any], status: int
) -> None:
    """Gửi JSON response lỗi (kèm WWW-Authenticate khi 401, Retry-After khi 429) trực tiếp qua ASGI."""
    headers: dict[str, str] | None = None
    if status == 401:
        headers = {"WWW-Authenticate": "Bearer"}
    elif status == 429:
        retry = payload.get("retry_after")
        retry_val = max(1, int(retry)) if isinstance(retry, (int, float)) and not isinstance(retry, bool) and retry > 0 else 60
        headers = {"Retry-After": str(retry_val)}
    await JSONResponse(payload, status_code=status, headers=headers)(scope, receive, send)


def authorize_request(
    guard: Any, scope: Scope, path: str, headers: Mapping[str, str]
) -> dict[str, Any]:
    """Quyết định truy cập HTTP: trả {'ip','user'} nếu ĐẠT, ngược lại {'status','payload'} chặn.

    Thứ tự kiểm: IP lockout (remote chặn ngay trước khi quét token) → Bearer identity
    → gate Admin API (403) → rate limit theo user. Mọi nhánh chặn đều ghi audit log.
    """
    ip = client_ip_from_scope(scope, headers)
    is_loopback = ip in ("127.0.0.1", "::1")
    if not is_loopback and guard.is_ip_locked(ip):
        guard.log_auth_event(ip=ip, status="ip_locked", reason="ip_locked", user=None)
        return {"status": 429, "payload": {"error": "ip_locked", "detail": "IP temporarily locked"}}
    identity = guard.resolve_token_identity(headers.get("authorization"))
    user, token_ok = identity.get("user"), bool(identity.get("ok"))
    uid = str(user.get("id")) if user else None
    if guard.is_ip_locked(ip) and not (is_loopback and token_ok):
        guard.log_auth_event(ip=ip, status="ip_locked", reason="ip_locked", user=uid)
        return {"status": 429, "payload": {"error": "ip_locked", "detail": "IP temporarily locked"}}
    if not token_ok:
        guard.record_auth_failure(ip)
        reason = str(identity.get("reason") or "invalid_token")
        guard.log_auth_event(ip=ip, status="auth_failed", reason=reason, user=uid)
        return {"status": 401, "payload": {"error": "auth_failed", "detail": reason}}
    guard.clear_auth_failures(ip)
    if _user_store.is_admin_api_path(path) and str(user.get("role")) != "admin":
        guard.log_tool_call(tool="admin", status="denied", ip=ip, user=uid, reason="admin_required")
        return {"status": 403, "payload": {"error": "admin_required", "detail": "Admin role required"}}
    if not guard.check_rate_limit(str(user.get("id")), limit=user.get("rate_limit_per_minute")):
        guard.log_auth_event(ip=ip, status="rate_limited", reason="rate_limit_exceeded", user=uid)
        return {"status": 429, "payload": {"error": "rate_limited", "detail": "Rate limit exceeded"}}
    return {"ip": ip, "user": user}


def extract_client_ip(
    self: Any,
    headers: Mapping[str, str],
    client_host: str | None = None,
) -> str:
    """Trích IP client thực (chỉ tin X-Forwarded-For từ loopback và phải parse được ipaddress)."""
    if client_host in _TRUSTED_PROXY_HOSTS:
        xff = ""
        for k, v in headers.items():
            if k.lower() == "x-forwarded-for":
                xff = v
                break
        if xff:
            first = xff.split(",")[0].strip()
            if first:
                try:
                    return str(ipaddress.ip_address(first))
                except ValueError:
                    pass
    return client_host or "127.0.0.1"


_HEX_64_RE = re.compile(r"\b([0-9a-fA-F]{64})\b")


def _clean_token_value(raw: str) -> str:
    """Chuẩn hoá token: trích dòng MUSE_BRIDGE_TOKEN= từ chuỗi nhiều dòng, cắt Bearer & dấu nháy."""
    text = raw.strip()
    for line in text.splitlines():
        item = line.strip().strip('"').strip("'").strip()
        if not item or item.startswith("#"):
            continue
        if item.lower().startswith("bearer "):
            item = item[7:].strip().strip('"').strip("'").strip()
        if "muse_bridge_token=" in item.lower():
            idx = item.lower().find("muse_bridge_token=")
            return item[idx + len("muse_bridge_token="):].strip().strip('"').strip("'").strip()
    m = _HEX_64_RE.search(text)
    if m:
        return m.group(1)
    val = text.strip('"').strip("'").strip()
    if val.lower().startswith("bearer "):
        val = val[7:].strip().strip('"').strip("'").strip()
    return val


def verify_bearer_token(self: Any, auth_header: str | None) -> bool:
    """So sánh constant-time Authorization: Bearer <token> với owner token hoặc token user."""
    return bool(self.resolve_token_identity(auth_header)["ok"])


def resolve_token_identity(self: Any, auth_header: str | None) -> dict[str, Any]:
    """Resolve Bearer token → {'ok', 'reason', 'user'}: owner (.env) hoặc user trong config.json."""
    provided = ""
    if auth_header:
        parts = auth_header.strip().split(None, 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            provided = _clean_token_value(parts[1])
    if provided:
        expected = (self.settings.token or os.environ.get("MUSE_BRIDGE_TOKEN", "")).strip()
        if expected and hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8")):
            return {"ok": True, "reason": None, "user": _user_store.owner_identity()}
        user = self.find_user_by_token(provided)
        if user is not None:
            reason = _user_store.assert_user_active(user)
            if reason:
                return {"ok": False, "reason": reason, "user": user}
            return {"ok": True, "reason": None, "user": user}
    return {"ok": False, "reason": None, "user": None}


def is_ip_locked(self: Any, ip: str, now: float | None = None) -> bool:
    """Kiểm tra IP có đang trong thời gian khoá tạm do brute-force hay không."""
    ts = time.time() if now is None else float(now)
    with self._state_lock:
        unlock_at = self._lockouts.get(ip)
        if unlock_at is None:
            return False
        if ts < unlock_at:
            return True
        self._lockouts.pop(ip, None)
        self._failures.pop(ip, None)
        return False


def _prune_dict_window(bucket: dict[str, list[float]], cutoff: float) -> None:
    if len(bucket) <= 256:
        return
    for key in [k for k, vals in bucket.items() if not any(t > cutoff for t in vals)]:
        bucket.pop(key, None)


def record_auth_failure(self: Any, ip: str, now: float | None = None) -> int:
    """Ghi nhận 1 lần sai token cho IP và kích hoạt khoá nếu đạt ngưỡng."""
    ts = time.time() if now is None else float(now)
    ttl = float(self.settings.auth_lockout_seconds)
    limit = int(self.settings.max_auth_failures)
    with self._state_lock:
        _prune_dict_window(self._failures, ts - ttl)
        if len(self._lockouts) > 256:
            for k in [key for key, u in self._lockouts.items() if ts >= u]:
                self._lockouts.pop(k, None)
        hist = [t for t in self._failures.get(ip, []) if ts - t < ttl]
        hist.append(ts)
        self._failures[ip] = hist
        if len(hist) >= limit:
            self._lockouts[ip] = ts + ttl
        return len(hist)


def clear_auth_failures(self: Any, ip: str) -> None:
    """Xoá bộ đếm sai token của IP khi xác thực thành công."""
    with self._state_lock:
        self._failures.pop(ip, None)
        self._lockouts.pop(ip, None)


def check_rate_limit(
    self: Any,
    token_key: str = "default",
    now: float | None = None,
    limit: int | None = None,
) -> bool:
    """Giới hạn tốc độ tối đa `limit` (mặc định rate_limit_per_minute) request trong cửa sổ trượt 60 giây."""
    ts = time.time() if now is None else float(now)
    effective = int(limit) if limit else int(self.settings.rate_limit_per_minute)
    with self._state_lock:
        _prune_dict_window(self._rate_hits, ts - 60.0)
        hits = [t for t in self._rate_hits.get(token_key, []) if ts - t < 60.0]
        if len(hits) >= effective:
            self._rate_hits[token_key] = hits
            return False
        hits.append(ts)
        self._rate_hits[token_key] = hits
        return True

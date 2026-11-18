"""Atom xác thực Bearer token constant-time, rate limit và khoá IP chống brute-force."""
from __future__ import annotations

import hmac
import os
import re
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

_TRUSTED_PROXY_HOSTS = {None, "", "127.0.0.1", "::1", "localhost", "testclient"}
PUBLIC_PATHS: tuple[str, ...] = ("/healthz", "/", "/ui", "/favicon.ico", "/openapi.json", "/ui/api/openapi.json")

CORS_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"access-control-allow-origin", b"*"),
    (b"access-control-allow-methods", b"GET, POST, OPTIONS"),
    (b"access-control-allow-headers", b"Authorization, Content-Type, Accept, Mcp-Session-Id"),
    (b"access-control-allow-private-network", b"true"),
)


def wrap_cors_send(
    send: Callable[[dict[str, Any]], Awaitable[None]],
    path: str = "",
) -> Callable[[dict[str, Any]], Awaitable[None]]:
    """Bọc ASGI send để gắn CORS & PNA lên API (tắt ACAO: * trên HTML / và /ui)."""
    if path in ("/", "/ui"):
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


async def send_cors_preflight(send: Callable[[dict[str, Any]], Awaitable[None]]) -> None:
    """Trả ngay HTTP 204 cho CORS preflight OPTIONS (kể cả Chrome Private Network Access)."""
    await send({"type": "http.response.start", "status": 204, "headers": list(CORS_HEADERS)})
    await send({"type": "http.response.body", "body": b""})


def extract_client_ip(
    self: Any,
    headers: Mapping[str, str],
    client_host: str | None = None,
) -> str:
    """Trích IP client thực (chỉ tin X-Forwarded-For khi kết nối trực tiếp từ loopback)."""
    if client_host in _TRUSTED_PROXY_HOSTS:
        xff = ""
        for k, v in headers.items():
            if k.lower() == "x-forwarded-for":
                xff = v
                break
        if xff:
            first = xff.split(",")[0].strip()
            if first:
                return first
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
    """So sánh constant-time Authorization: Bearer <token> với MUSE_BRIDGE_TOKEN."""
    expected = (self.settings.token or os.environ.get("MUSE_BRIDGE_TOKEN", "")).strip()
    if not expected or not auth_header:
        return False
    parts = auth_header.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return False
    provided = _clean_token_value(parts[1])
    if not provided:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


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


def record_auth_failure(self: Any, ip: str, now: float | None = None) -> int:
    """Ghi nhận 1 lần sai token cho IP và kích hoạt khoá nếu đạt ngưỡng."""
    ts = time.time() if now is None else float(now)
    ttl = float(self.settings.auth_lockout_seconds)
    limit = int(self.settings.max_auth_failures)
    with self._state_lock:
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
) -> bool:
    """Giới hạn tốc độ tối đa rate_limit_per_minute request trong cửa sổ trượt 60 giây."""
    ts = time.time() if now is None else float(now)
    limit = int(self.settings.rate_limit_per_minute)
    with self._state_lock:
        hits = [t for t in self._rate_hits.get(token_key, []) if ts - t < 60.0]
        if len(hits) >= limit:
            self._rate_hits[token_key] = hits
            return False
        hits.append(ts)
        self._rate_hits[token_key] = hits
        return True

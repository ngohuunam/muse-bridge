"""Atom quản lý tên miền Tailscale live, Funnel routes, xoay token và kill switch."""
from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import app.auth as _auth_mod
import app.config as _cfg_mod
import app.main as _main_mod
import app.sandbox as _sb_mod
from app.admin_atoms.sandbox_and_backups import save_settings_to_disk
from app.config import BASE_DIR

DEFAULT_ENV_PATH = BASE_DIR / ".env"
_HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.\-:\[\]]{1,250}$")
_ENV_LOCK = threading.Lock()
_ENV_TOK_LINE_RE = re.compile(r"^\s*(?:export\s+)?MUSE_BRIDGE_TOKEN\s*=")


def _normalize_host_input(raw: str) -> str:
    val = (raw or "").strip()
    if not val:
        return ""
    if "://" in val:
        parsed = urlparse(val)
        val = parsed.netloc or parsed.path
    val = val.split("/", 1)[0].strip().rstrip(".")
    if not val or not _HOST_RE.match(val):
        raise ValueError(f"Invalid Tailscale domain or host: {raw!r}")
    return val


def detect_tailscale_info() -> dict[str, Any]:
    """Đọc DNSName, Tailscale IPs và trạng thái Tailscale Funnel từ CLI local."""
    dns_name = ""
    tailscale_ips: list[str] = []
    cert_domains: list[str] = []
    tailscale_ok = False
    funnel_raw = ""

    try:
        st = subprocess.run(
            ["tailscale", "status", "--json"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=6, check=False,
        )
        if st.returncode == 0 and st.stdout.strip():
            data = json.loads(st.stdout)
            self_node = data.get("Self") or {}
            dns_name = str(self_node.get("DNSName") or "").strip().rstrip(".")
            tailscale_ips = [str(ip) for ip in (self_node.get("TailscaleIPs") or []) if ip]
            cert_domains = [str(d).rstrip(".") for d in (data.get("CertDomains") or []) if d]
            tailscale_ok = True
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass

    try:
        fn = subprocess.run(
            ["tailscale", "funnel", "status"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=6, check=False,
        )
        funnel_raw = (fn.stdout or "").strip()
    except (OSError, subprocess.TimeoutExpired):
        pass

    port_str = str(_cfg_mod.settings.port)
    funnel_lines = funnel_raw.splitlines()
    return {
        "tailscale_ok": tailscale_ok,
        "dns_name": dns_name,
        "tailscale_ips": tailscale_ips,
        "cert_domains": cert_domains,
        "funnel_mcp_on": any("/mcp" in ln and port_str in ln for ln in funnel_lines),
        "funnel_ui_on": any("/ui" in ln and port_str in ln for ln in funnel_lines),
        "funnel_status_raw": funnel_raw,
    }


def update_tailscale_domain(
    domain: str | None = None,
    auto_detect: bool = False,
    extra_hosts: list[str] | None = None,
) -> dict[str, Any]:
    """Cập nhật nóng tên miền Tailscale & allowed_hosts vào RAM và config.json."""
    cfg = _cfg_mod.settings
    ts_info = detect_tailscale_info()

    if auto_detect:
        candidate = ts_info.get("dns_name") or cfg.tailscale_domain
    else:
        candidate = domain if domain is not None else cfg.tailscale_domain

    clean_domain = _normalize_host_input(candidate)
    if not clean_domain:
        raise ValueError("Tailscale domain must not be empty")

    hosts: list[str] = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
    for ts_ip in ts_info.get("tailscale_ips", []):
        if ":" not in ts_ip:
            hosts.extend((ts_ip, f"{ts_ip}:*"))

    host_only = clean_domain.split(":", 1)[0] if clean_domain.count(":") == 1 else clean_domain
    for entry in (host_only, f"{host_only}:*", clean_domain):
        if entry not in hosts:
            hosts.append(entry)

    for extra in extra_hosts or []:
        norm_extra = _normalize_host_input(extra)
        if norm_extra and norm_extra not in hosts:
            hosts.append(norm_extra)

    cfg.tailscale_domain = host_only
    cfg.allowed_hosts = list(hosts)
    _sb_mod.sandbox.settings.tailscale_domain = host_only
    _sb_mod.sandbox.settings.allowed_hosts = list(hosts)
    _auth_mod.auth_guard.settings.tailscale_domain = host_only
    _auth_mod.auth_guard.settings.allowed_hosts = list(hosts)

    mcp_inst = _main_mod.mcp
    if mcp_inst.settings.transport_security is not None:
        mcp_inst.settings.transport_security.allowed_hosts[:] = list(hosts)
    if mcp_inst._session_manager is not None and mcp_inst._session_manager.security_settings is not None:
        mcp_inst._session_manager.security_settings.allowed_hosts[:] = list(hosts)

    save_settings_to_disk(cfg)
    _auth_mod.auth_guard.log_tool_call(
        tool="admin_update_domain", status="ok", path=host_only,
    )
    return {
        "tailscale_domain": cfg.tailscale_domain,
        "allowed_hosts": list(cfg.allowed_hosts),
        "tailscale": ts_info,
    }


def control_funnel(target: str = "mcp", enable: bool = True) -> dict[str, Any]:
    """Bật hoặc tắt đường dẫn Tailscale Funnel (/mcp hoặc /ui) mà giữ nguyên / -> 8788."""
    clean_target = target.strip().lower()
    if clean_target not in ("mcp", "ui"):
        raise ValueError(f"Unsupported funnel target: {target!r} (expected 'mcp' or 'ui')")

    port = int(_cfg_mod.settings.port)
    route_path = f"/{clean_target}"
    if enable:
        cmd = ["tailscale", "funnel", "--bg", "--set-path", route_path, f"http://127.0.0.1:{port}{route_path}"]
    else:
        cmd = ["tailscale", "funnel", "--set-path", route_path, "off"]

    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15, check=False,
        )
        rc = proc.returncode
        output = (proc.stdout or proc.stderr or "").strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        rc = -1
        output = str(exc)
    _auth_mod.auth_guard.log_tool_call(
        tool="admin_funnel",
        status="ok" if rc == 0 else "error",
        path=f"{route_path}:{'on' if enable else 'off'}",
        reason=None if rc == 0 else output[:120],
    )
    return {
        "target": clean_target,
        "enabled": bool(enable),
        "returncode": rc,
        "output": output,
        "funnel": detect_tailscale_info(),
    }


def rotate_bridge_token() -> dict[str, Any]:
    """Sinh MUSE_BRIDGE_TOKEN 32-byte hex mới, lưu nguyên tử .env và cập nhật nóng trong RAM."""
    new_token = secrets.token_hex(32)
    env_path = Path(DEFAULT_ENV_PATH)
    with _ENV_LOCK:
        lines: list[str] = []
        if env_path.is_file():
            lines = [
                ln for ln in env_path.read_text(encoding="utf-8-sig").splitlines()
                if not _ENV_TOK_LINE_RE.match(ln)
            ]
        lines.append(f"MUSE_BRIDGE_TOKEN={new_token}")
        env_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=str(env_path.parent),
                prefix=".env.", suffix=".tmp", delete=False, newline="\n",
            ) as fh:
                tmp_name = fh.name
                fh.write("\n".join(lines) + "\n")
            os.replace(tmp_name, env_path)
        except Exception:
            if tmp_name and os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    os.environ["MUSE_BRIDGE_TOKEN"] = new_token
    _cfg_mod.settings.token = new_token
    _auth_mod.auth_guard.settings.token = new_token
    _auth_mod.auth_guard.log_tool_call(tool="admin_rotate_token", status="ok")
    return {"token": new_token}


def execute_kill_switch(rotate_token: bool = True) -> dict[str, Any]:
    """Tắt cả Funnel /mcp và /ui, tuỳ chọn xoay token mới và ghi audit log."""
    funnel_mcp = control_funnel(target="mcp", enable=False)
    funnel_ui = control_funnel(target="ui", enable=False)
    rotated: dict[str, Any] = {}
    if rotate_token:
        rotated = rotate_bridge_token()
    _auth_mod.auth_guard.log_tool_call(tool="admin_kill_switch", status="ok")
    return {
        "funnel_mcp_disabled": funnel_mcp["returncode"] == 0,
        "funnel_ui_disabled": funnel_ui["returncode"] == 0,
        "funnel_output": "\n".join(x for x in (funnel_mcp["output"], funnel_ui["output"]) if x),
        "token_rotated": bool(rotate_token),
        "new_token": rotated.get("token"),
        "funnel": funnel_ui["funnel"],
    }

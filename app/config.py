"""Cấu hình mỏng cho muse-bridge (Facade A1: <= 90 dòng)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VERSION = "0.6.2"
BASE_DIR = Path(__file__).resolve().parent.parent


def load_dotenv_file(env_path: Path | None = None) -> dict[str, str]:
    """Nạp biến môi trường từ file .env nếu tồn tại (không ghi đè env đã set)."""
    target = env_path or (BASE_DIR / ".env")
    loaded: dict[str, str] = {}
    if not target.is_file():
        return loaded
    for raw in target.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if k.startswith("export "):
            k = k[7:].strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ('"', "'"):
            v = v[1:-1]
        if k:
            os.environ.setdefault(k, v)
            loaded[k] = v
    return loaded


@dataclass
class BridgeSettings:
    """Cấu hình runtime của muse-bridge đọc từ config.json và .env."""

    host: str = "127.0.0.1"
    port: int = 8931
    read_roots: list[str] = field(default_factory=lambda: ["D:/Code"])
    write_roots: list[str] = field(default_factory=lambda: ["D:/Code/smart-ai-router", "D:/Code/muse-bridge"])
    denied_repos: list[str] = field(default_factory=list)
    default_profile: str = "smart-ai-router"
    profiles: list[dict[str, Any]] = field(default_factory=list)
    users: list[dict[str, Any]] = field(default_factory=list)
    tailscale_domain: str = "nhn-lenovo.tail2f8d1e.ts.net"
    allowed_hosts: list[str] = field(default_factory=lambda: [
        "127.0.0.1:*", "localhost:*", "[::1]:*",
        "nhn-lenovo.tail2f8d1e.ts.net", "nhn-lenovo.tail2f8d1e.ts.net:*",
    ])
    rate_limit_per_minute: int = 60
    max_auth_failures: int = 5
    auth_lockout_seconds: int = 60
    max_response_bytes: int = 65536
    max_backups: int = 100
    grep_timeout_seconds: int = 10
    default_test_timeout_seconds: int = 300
    token: str = ""
    logs_dir: Path = field(default_factory=lambda: BASE_DIR / "logs")

    @classmethod
    def load(cls, config_path: Path | None = None, env_path: Path | None = None) -> BridgeSettings:
        """Tạo BridgeSettings từ file config JSON và .env."""
        load_dotenv_file(env_path)
        cfg_file = config_path or (BASE_DIR / "config.json")
        if not cfg_file.is_file():
            cfg_file = BASE_DIR / "config.example.json"
        data: dict[str, Any] = json.loads(cfg_file.read_text(encoding="utf-8-sig")) if cfg_file.is_file() else {}
        valid_keys = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        if "logs_dir" in filtered:
            filtered["logs_dir"] = Path(filtered["logs_dir"])
        if "port" in filtered:
            filtered["port"] = max(1, min(int(filtered["port"]), 65535))
        if not str(filtered.get("token") or "").strip():
            filtered["token"] = os.environ.get("MUSE_BRIDGE_TOKEN", "")
        return cls(**filtered)


settings = BridgeSettings.load()
__all__ = ["VERSION", "BASE_DIR", "BridgeSettings", "load_dotenv_file", "settings"]

"""Test-First (TDD) cho 2 Auth & Audit Atoms: token_and_rate, audit_logger."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.auth import BridgeAuthGuard
from app.config import BridgeSettings


@pytest.fixture
def guard(tmp_path: Path) -> BridgeAuthGuard:
    cfg = BridgeSettings(
        token="super_secret_test_token_123456",
        rate_limit_per_minute=5,
        max_auth_failures=5,
        auth_lockout_seconds=60,
        logs_dir=tmp_path / "logs",
    )
    return BridgeAuthGuard(cfg)


def test_extract_client_ip_trusts_xff_only_from_loopback(guard: BridgeAuthGuard) -> None:
    assert guard.extract_client_ip({"x-forwarded-for": "203.0.113.9, 10.0.0.1"}, "127.0.0.1") == "203.0.113.9"
    assert guard.extract_client_ip({"x-forwarded-for": "203.0.113.9"}, "198.51.100.7") == "198.51.100.7"
    assert guard.extract_client_ip({}, "127.0.0.1") == "127.0.0.1"


def test_verify_bearer_token_constant_time(guard: BridgeAuthGuard) -> None:
    assert guard.verify_bearer_token("Bearer super_secret_test_token_123456") is True
    assert guard.verify_bearer_token("bearer super_secret_test_token_123456") is True
    assert guard.verify_bearer_token("Bearer MUSE_BRIDGE_TOKEN=super_secret_test_token_123456") is True
    assert guard.verify_bearer_token('Bearer "MUSE_BRIDGE_TOKEN=super_secret_test_token_123456"') is True
    assert guard.verify_bearer_token(
        "Bearer # comment\nMUSE_BRIDGE_TOKEN=super_secret_test_token_123456\nOTHER=1"
    ) is True
    assert guard.verify_bearer_token("Bearer wrong_token") is False
    assert guard.verify_bearer_token("Basic dXNlcjpwYXNz") is False
    assert guard.verify_bearer_token(None) is False
    assert guard.verify_bearer_token("") is False


def test_ip_lockout_after_five_failures_and_unlock_after_ttl(guard: BridgeAuthGuard) -> None:
    ip = "198.51.100.42"
    t0 = 1000.0
    for i in range(4):
        assert guard.record_auth_failure(ip, now=t0 + i) == i + 1
        assert guard.is_ip_locked(ip, now=t0 + i) is False

    assert guard.record_auth_failure(ip, now=t0 + 4) == 5
    assert guard.is_ip_locked(ip, now=t0 + 5) is True
    assert guard.is_ip_locked(ip, now=t0 + 63) is True
    assert guard.is_ip_locked(ip, now=t0 + 65) is False

    guard.record_auth_failure(ip, now=t0 + 70)
    guard.clear_auth_failures(ip)
    assert guard.is_ip_locked(ip, now=t0 + 71) is False


def test_rate_limit_sliding_window(guard: BridgeAuthGuard) -> None:
    t0 = 2000.0
    for i in range(5):
        assert guard.check_rate_limit("default", now=t0 + i) is True
    assert guard.check_rate_limit("default", now=t0 + 10) is False
    assert guard.check_rate_limit("default", now=t0 + 61) is True


def test_audit_logger_writes_jsonl_without_secrets(guard: BridgeAuthGuard) -> None:
    guard.log_tool_call(
        tool="repo_write",
        status="ok",
        ip="203.0.113.9",
        repo="muse-bridge",
        path="D:/Code/muse-bridge/app/demo.py",
        size_bytes=120,
        sha256_before="a" * 64,
        sha256_after="b" * 64,
        duration_ms=5.4,
    )
    guard.log_auth_event(ip="203.0.113.9", status="auth_failed", reason="invalid_token")

    log_file = guard.settings.logs_dir / "calls.jsonl"
    assert log_file.is_file()
    lines = log_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    rec0 = json.loads(lines[0])
    rec1 = json.loads(lines[1])
    assert rec0["tool"] == "repo_write" and rec0["status"] == "ok" and rec0["bytes"] == 120
    assert rec1["status"] == "auth_failed" and rec1["ip"] == "203.0.113.9"
    assert "super_secret_test_token_123456" not in log_file.read_text(encoding="utf-8")

"""Test-First (TDD) cho MCP Streamable HTTP End-to-End qua Starlette TestClient."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from starlette.testclient import TestClient

import app.auth as auth_mod
import app.main as main_mod
import app.sandbox as sb_mod
from app.auth import BridgeAuthGuard
from app.config import VERSION, BridgeSettings
from app.sandbox import PathSandbox

MCP_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}


@pytest.fixture
def e2e_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, dict[str, str], Path]:
    root = tmp_path / "code"
    repo = root / "e2e-repo"
    logs_dir = tmp_path / "logs"
    repo.mkdir(parents=True)
    (logs_dir / "backups").mkdir(parents=True)
    (repo / "notes.txt").write_text("hello e2e\n", encoding="utf-8")

    cfg = BridgeSettings(
        read_roots=[str(root)],
        write_roots=[str(repo)],
        logs_dir=logs_dir,
        token="e2e-test-bearer-token-value",
        max_auth_failures=5,
        auth_lockout_seconds=60,
        rate_limit_per_minute=60,
    )
    monkeypatch.setattr(sb_mod, "sandbox", PathSandbox(cfg))
    monkeypatch.setattr(auth_mod, "auth_guard", BridgeAuthGuard(cfg))
    headers = {**MCP_HEADERS, "Authorization": "Bearer e2e-test-bearer-token-value"}
    with TestClient(main_mod.app, base_url="http://127.0.0.1:8931") as client:
        yield client, headers, repo


def test_healthz_is_open_and_reports_eighteen_tools(e2e_env: tuple[TestClient, dict[str, str], Path]) -> None:
    client, _, _ = e2e_env
    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "version": VERSION, "tools": 18}


def test_auth_401_bruteforce_lockout_and_host_security(
    e2e_env: tuple[TestClient, dict[str, str], Path]
) -> None:
    client, headers, _ = e2e_env
    payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}

    # Thiếu token -> 401
    r_no_auth = client.post("/mcp", headers=MCP_HEADERS, json=payload)
    assert r_no_auth.status_code == 401

    # Sai token thêm 4 lần -> tổng 5 lần sai -> khoá IP 429
    bad_headers = {**MCP_HEADERS, "Authorization": "Bearer wrong", "X-Forwarded-For": "203.0.113.55"}
    for _ in range(5):
        client.post("/mcp", headers=bad_headers, json=payload)
    r_locked = client.post(
        "/mcp",
        headers={**headers, "X-Forwarded-For": "203.0.113.55"},
        json=payload,
    )
    assert r_locked.status_code == 429
    assert r_locked.json()["error"] == "ip_locked"

    # Host lạ bị TransportSecuritySettings từ chối 421
    r_bad_host = client.post(
        "/mcp",
        headers={**headers, "Host": "evil.attacker.com"},
        json=payload,
    )
    assert r_bad_host.status_code == 421


def test_funnel_host_initialize_tools_list_and_call_flow(
    e2e_env: tuple[TestClient, dict[str, str], Path]
) -> None:
    client, headers, repo = e2e_env
    funnel_headers = {**headers, "Host": "nhn-lenovo.tail2f8d1e.ts.net"}

    init_res = client.post(
        "/mcp",
        headers=funnel_headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "pytest", "version": "1.0"},
            },
        },
    )
    assert init_res.status_code == 200
    assert init_res.json()["result"]["serverInfo"]["name"] == "muse-bridge"

    list_res = client.post(
        "/mcp",
        headers=funnel_headers,
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    )
    assert list_res.status_code == 200
    tools = list_res.json()["result"]["tools"]
    assert len(tools) == 18
    by_name = {t["name"]: t for t in tools}
    assert by_name["repo_read"]["annotations"]["readOnlyHint"] is True
    assert by_name["repo_write"]["annotations"]["destructiveHint"] is True
    assert by_name["repo_test"]["annotations"]["idempotentHint"] is True
    assert by_name["repo_delete"]["annotations"]["destructiveHint"] is True
    assert by_name["repo_commit"]["annotations"]["destructiveHint"] is True
    assert by_name["repo_push"]["annotations"]["destructiveHint"] is True
    assert by_name["repo_read_many"]["annotations"]["readOnlyHint"] is True
    assert by_name["repo_read_binary"]["annotations"]["readOnlyHint"] is True
    assert by_name["repo_move"]["annotations"]["destructiveHint"] is True
    assert by_name["repo_write_binary"]["annotations"]["destructiveHint"] is True

    notes = repo / "notes.txt"
    call_read = client.post(
        "/mcp",
        headers=funnel_headers,
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "repo_read", "arguments": {"path": str(notes)}},
        },
    )
    assert call_read.status_code == 200
    read_data = json.loads(call_read.json()["result"]["content"][0]["text"])
    sha = read_data["sha256"]

    call_replace = client.post(
        "/mcp",
        headers=funnel_headers,
        json={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "repo_replace",
                "arguments": {
                    "path": str(notes),
                    "expected_sha256": sha,
                    "old": "hello e2e",
                    "new": "hello muse",
                },
            },
        },
    )
    assert call_replace.status_code == 200
    rep_data = json.loads(call_replace.json()["result"]["content"][0]["text"])
    assert rep_data["new_sha256"] != sha
    assert notes.read_text(encoding="utf-8") == "hello muse\n"
    assert (auth_mod.auth_guard.settings.logs_dir / "calls.jsonl").is_file()

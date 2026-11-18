"""Test-First (TDD) cho 3 Read/Search/Git Tool Atoms: repo_list, repo_read, repo_grep, repo_status, repo_diff."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import app.auth as auth_mod
import app.sandbox as sb_mod
from app.auth import BridgeAuthGuard
from app.config import BridgeSettings
from app.main import repo_diff, repo_grep, repo_list, repo_read, repo_status
from app.sandbox import PathSandbox


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "code"
    repo = root / "demo-repo"
    secret_repo = root / "secret-client"
    logs_dir = tmp_path / "logs"
    repo.mkdir(parents=True)
    secret_repo.mkdir(parents=True)
    (logs_dir / "backups").mkdir(parents=True)

    (repo / "hello.py").write_text("alpha = 1\nbeta = 2\ngamma = 3\n", encoding="utf-8")
    (repo / "providers.json").write_text('{"api_key":"TOP_SECRET_KEY"}\n', encoding="utf-8")
    (repo / ".env").write_text("MUSE_SECRET=DO_NOT_LEAK\n", encoding="utf-8")
    (secret_repo / "customer.py").write_text("secret = True\n", encoding="utf-8")

    _git(repo, "init", "--template=")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")
    _git(repo, "add", "hello.py")
    _git(repo, "commit", "-m", "init")

    (repo / "hello.py").write_text("alpha = 1\nbeta = 999\ngamma = 3\n", encoding="utf-8")
    (repo / "providers.json").write_text('{"api_key":"CHANGED_SECRET_KEY"}\n', encoding="utf-8")

    cfg = BridgeSettings(
        read_roots=[str(root)],
        write_roots=[str(repo)],
        denied_repos=[str(secret_repo)],
        logs_dir=logs_dir,
        max_response_bytes=4096,
    )
    monkeypatch.setattr(sb_mod, "sandbox", PathSandbox(cfg))
    monkeypatch.setattr(auth_mod, "auth_guard", BridgeAuthGuard(cfg))
    return root


def test_repo_list_hides_denied_files_and_repos(workspace: Path) -> None:
    root_listing = repo_list(str(workspace), depth=1)
    root_names = {e["name"] for e in root_listing["entries"]}
    assert "demo-repo" in root_names
    assert "secret-client" not in root_names

    repo_listing = repo_list(str(workspace / "demo-repo"), depth=1)
    names = {e["name"] for e in repo_listing["entries"]}
    assert "hello.py" in names
    assert "providers.json" not in names
    assert ".env" not in names


def test_repo_read_returns_metadata_and_enforces_64kb_cap(workspace: Path) -> None:
    hello = workspace / "demo-repo" / "hello.py"
    res = repo_read(str(hello), offset=1, limit=2)
    assert res["total_lines"] == 3
    assert res["lines_returned"] == 2
    assert len(res["sha256"]) == 64
    assert res["truncated"] is True
    assert "beta = 999" in res["content"]

    big_file = workspace / "demo-repo" / "big.txt"
    big_file.write_text(("X" * 100 + "\n") * 200, encoding="utf-8")
    big_res = repo_read(str(big_file), offset=1, limit=200)
    assert big_res["truncated"] is True
    assert len(big_res["content"].encode("utf-8")) <= 4096

    with pytest.raises(ValueError):
        repo_read(str(workspace / "demo-repo" / "providers.json"))


def test_repo_grep_excludes_sensitive_files(workspace: Path) -> None:
    res = repo_grep(r"beta|TOP_SECRET_KEY|DO_NOT_LEAK|CHANGED_SECRET_KEY", path=str(workspace / "demo-repo"))
    matched_files = {Path(m["path"]).name for m in res["matches"]}
    assert "hello.py" in matched_files
    assert "providers.json" not in matched_files
    assert ".env" not in matched_files


def test_repo_status_and_diff_never_leak_sensitive_files(workspace: Path) -> None:
    st = repo_status(repo="demo-repo")
    status_paths = {e["path"] for e in st["entries"]}
    assert "hello.py" in status_paths
    assert "providers.json" not in status_paths
    assert ".env" not in status_paths

    df = repo_diff(repo="demo-repo")
    assert "beta = 999" in df["diff"]
    assert "CHANGED_SECRET_KEY" not in df["diff"]
    assert "providers.json" not in df["diff"]

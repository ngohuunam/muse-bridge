"""Test-First (TDD) cho Write & Exec Tool Atoms: repo_write, repo_replace, repo_patch, repo_test."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

import app.auth as auth_mod
import app.sandbox as sb_mod
from app.auth import BridgeAuthGuard
from app.config import BridgeSettings
from app.main import (
    repo_commit,
    repo_delete,
    repo_move,
    repo_patch,
    repo_push,
    repo_read,
    repo_read_binary,
    repo_read_many,
    repo_replace,
    repo_restore,
    repo_test,
    repo_write,
    repo_write_binary,
    repo_write_many,
)
from app.sandbox import PathSandbox


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


@pytest.fixture
def write_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "code"
    repo = root / "writable-repo"
    ro_repo = root / "readonly-repo"
    logs_dir = tmp_path / "logs"
    (repo / "tests").mkdir(parents=True)
    ro_repo.mkdir(parents=True)
    (logs_dir / "backups").mkdir(parents=True)

    (repo / "mod.py").write_bytes(b"a = 1\r\nb = 2\r\nc = 3\r\n")
    (repo / "providers.json").write_text('{"k":"v"}\n', encoding="utf-8")
    (repo / "tests" / "test_sample.py").write_text(
        "import os\n"
        "def test_env_clean():\n"
        "    assert 'MUSE_BRIDGE_TOKEN' not in os.environ\n"
        "    assert 'SECRET_API_KEY' not in os.environ\n",
        encoding="utf-8",
    )
    (ro_repo / "other.py").write_text("x = 1\n", encoding="utf-8")

    _git(repo, "init", "--template=")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")
    _git(repo, "add", "mod.py", "tests/test_sample.py")
    _git(repo, "commit", "-m", "init")

    cfg = BridgeSettings(
        read_roots=[str(root)],
        write_roots=[str(repo)],
        logs_dir=logs_dir,
        token="secret-bridge-token",
    )
    monkeypatch.setenv("MUSE_BRIDGE_TOKEN", "secret-bridge-token")
    monkeypatch.setenv("SECRET_API_KEY", "secret-key-leak-check")
    monkeypatch.setattr(sb_mod, "sandbox", PathSandbox(cfg))
    monkeypatch.setattr(auth_mod, "auth_guard", BridgeAuthGuard(cfg))
    return root


def test_repo_write_create_and_sha_concurrency(write_env: Path) -> None:
    new_file = write_env / "writable-repo" / "fresh.txt"
    w1 = repo_write(str(new_file), "hello\nworld\n")
    assert w1["created"] is True
    assert len(w1["new_sha256"]) == 64

    with pytest.raises(ValueError) as exc_bad:
        repo_write(str(new_file), "overwrite without sha\n")
    assert "sha256_mismatch" in str(exc_bad.value)

    w2 = repo_write(str(new_file), "hello\nupdated\n", expected_sha256=w1["new_sha256"])
    assert w2["created"] is False
    assert w2["new_sha256"] != w1["new_sha256"]

    with pytest.raises(ValueError):
        repo_write(str(write_env / "readonly-repo" / "other.py"), "hack")


def test_repo_replace_single_and_atomic_multi_edit(write_env: Path) -> None:
    mod = write_env / "writable-repo" / "mod.py"
    meta = repo_read(str(mod))

    with pytest.raises(ValueError) as exc_atomic:
        repo_replace(
            str(mod),
            expected_sha256=meta["sha256"],
            edits=[
                {"old": "a = 1", "new": "a = 10", "count": 1},
                {"old": "NON_EXISTENT", "new": "x = 9", "count": 1},
            ],
        )
    assert "edit_target_not_found" in str(exc_atomic.value)
    assert mod.read_bytes() == b"a = 1\r\nb = 2\r\nc = 3\r\n"

    ok = repo_replace(
        str(mod),
        expected_sha256=meta["sha256"],
        edits=[
            {"old": "a = 1", "new": "a = 10", "count": 1},
            {"old": "c = 3", "new": "c = 30", "count": 1},
        ],
    )
    assert ok["replacements"] == 2
    assert mod.read_bytes() == b"a = 10\r\nb = 2\r\nc = 30\r\n"

    # Fallback content toàn tệp (với expected_sha256 đúng) & khôi phục khi web chat mất dấu backtick
    md = write_env / "writable-repo" / "chat_note.md"
    w_md = repo_write(str(md), "Line 1 with `muse-bridge` ok.\r\n")
    r_md = repo_replace(
        str(md),
        expected_sha256=w_md["new_sha256"],
        content="Line 1 with `muse-bridge` ok.\r\nLine 2\r\n",
    )
    assert r_md["replacements"] == 1
    stripped_old = "Line 1 with muse-bridge ok.\r\nLine 2\r\n"
    r_bt = repo_replace(
        str(md),
        expected_sha256=r_md["new_sha256"],
        old=stripped_old,
        new=stripped_old + "Line 3 — ChatGPT",
    )
    assert r_bt["replacements"] == 1
    final_txt = md.read_text(encoding="utf-8")
    assert "`muse-bridge`" in final_txt
    assert final_txt.endswith("Line 3 — ChatGPT")


def test_repo_patch_validates_diff_and_applies(write_env: Path) -> None:
    good_diff = (
        "diff --git a/mod.py b/mod.py\n"
        "--- a/mod.py\n"
        "+++ b/mod.py\n"
        "@@ -1,3 +1,3 @@\n"
        "-a = 1\r\n"
        "+a = 42\r\n"
        " b = 2\r\n"
        " c = 3\r\n"
    )
    res = repo_patch(good_diff, repo="writable-repo")
    assert res["files"][0]["path"].endswith("mod.py")
    assert len(res["files"][0]["new_sha256"]) == 64

    # Unified diff LF thiếu newline cuối + lệch hunk count vẫn vá được file CRLF và giữ nguyên CRLF
    crlf_mod = write_env / "writable-repo" / "mod.py"
    lf_on_crlf_diff = (
        "diff --git a/mod.py b/mod.py\n"
        "--- a/mod.py\n"
        "+++ b/mod.py\n"
        "@@ -1,2 +1,2 @@\n"
        "-a = 42\n"
        "+a = 99\n"
        " b = 2"
    )
    res_crlf = repo_patch(lf_on_crlf_diff, repo="writable-repo")
    assert b"\r\n" in crlf_mod.read_bytes()
    assert res_crlf["files"][0]["new_sha256"] != res["files"][0]["new_sha256"]

    # File LF thuần khi vá qua repo_patch không bị Windows autocrlf chuyển thành CRLF
    lf_file = write_env / "writable-repo" / "lf_notes.txt"
    lf_file.write_bytes(b"line1\nline2\n")
    lf_diff = (
        "diff --git a/lf_notes.txt b/lf_notes.txt\n"
        "--- a/lf_notes.txt\n"
        "+++ b/lf_notes.txt\n"
        "@@ -1,2 +1,3 @@\n"
        " line1\n"
        " line2\n"
        "+line3"
    )
    repo_patch(lf_diff, repo="writable-repo")
    lf_bytes = lf_file.read_bytes()
    assert b"line3" in lf_bytes and b"\r\n" not in lf_bytes

    bad_diff = (
        "diff --git a/providers.json b/providers.json\n"
        "--- a/providers.json\n"
        "+++ b/providers.json\n"
        "@@ -1 +1 @@\n-{\"k\":\"v\"}\n+{\"k\":\"pwn\"}\n"
    )
    with pytest.raises(ValueError):
        repo_patch(bad_diff, repo="writable-repo")


def test_repo_test_strips_secrets_blocks_invalid_paths_and_kills_timeout(
    write_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    res = repo_test(paths=["tests/test_sample.py"], repo="writable-repo", timeout_s=30)
    assert res["passed"] is True
    assert res["exit_code"] == 0

    with pytest.raises(ValueError) as exc_flag:
        repo_test(paths=["--version"], repo="writable-repo")
    assert "invalid_test_path" in str(exc_flag.value)

    with pytest.raises(ValueError) as exc_outside:
        repo_test(paths=["mod.py"], repo="writable-repo")
    assert "invalid_test_path" in str(exc_outside.value)

    # Giả lập timeout để kiểm tra taskkill /F /T /PID trên Windows
    killed_cmds: list[list[str]] = []

    class FakeProc:
        pid = 999999

        def communicate(self, timeout: float | None = None) -> tuple[str, str]:
            raise subprocess.TimeoutExpired(cmd="pytest", timeout=timeout or 1)

        def kill(self) -> None:
            pass

    def fake_popen(*_args: object, **_kwargs: object) -> FakeProc:
        return FakeProc()

    def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        killed_cmds.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(ValueError) as exc_to:
        repo_test(paths=["tests/test_sample.py"], repo="writable-repo", timeout_s=1)
    assert "timeout_killed" in str(exc_to.value)
    if os.name == "nt":
        assert any("taskkill" in c[0].lower() and "999999" in c for c in killed_cmds)
    assert sys.executable  # keep import clean


def test_repo_delete_moves_to_trash_guards_root_and_sha(write_env: Path) -> None:
    repo = write_env / "writable-repo"
    target = repo / "trash_me.txt"
    w = repo_write(str(target), "bye\n")
    assert target.is_file()

    with pytest.raises(ValueError) as exc_sha:
        repo_delete(str(target), expected_sha256="0" * 64)
    assert "sha256_mismatch" in str(exc_sha.value)
    assert target.is_file()

    deleted = repo_delete(str(target), expected_sha256=w["new_sha256"])
    assert deleted["deleted"] is True and deleted["recoverable"] is True
    assert not target.exists()
    trashed = Path(deleted["trashed_to"])
    assert trashed.is_file() and trashed.name.endswith("trash_me.txt")

    # Không xoá được thư mục gốc của profile/write_root
    with pytest.raises(ValueError) as exc_root:
        repo_delete(str(repo))
    assert "delete_root_forbidden" in str(exc_root.value)

    # Thư mục con cần recursive=true
    sub = repo / "subdir"
    sub.mkdir()
    (sub / "inner.txt").write_text("x\n", encoding="utf-8")
    with pytest.raises(ValueError) as exc_dir:
        repo_delete(str(sub))
    assert "recursive_required" in str(exc_dir.value)
    res_dir = repo_delete(str(sub), recursive=True)
    assert res_dir["kind"] == "dir" and not sub.exists()

    # Deny list vẫn chặn xoá file nhạy cảm
    with pytest.raises(ValueError) as exc_deny:
        repo_delete(str(repo / "providers.json"))
    assert "denied_path" in str(exc_deny.value)
    assert (repo / "providers.json").is_file()

def test_repo_commit_and_push_to_local_bare(write_env: Path) -> None:
    repo = write_env / "writable-repo"
    bare = write_env / "remote.git"
    _git(write_env, "init", "--bare", str(bare))
    _git(repo, "remote", "add", "origin", str(bare))
    branch = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=repo, check=True, capture_output=True, text=True,
    ).stdout.strip()

    with pytest.raises(ValueError) as exc_empty:
        repo_commit("   ", repo="writable-repo")
    assert "invalid_commit_message" in str(exc_empty.value)

    with pytest.raises(ValueError) as exc_none:
        repo_commit("nothing changed", repo="writable-repo")
    assert "nothing_to_commit" in str(exc_none.value)

    with pytest.raises(ValueError) as exc_deny:
        repo_commit("bad", repo="writable-repo", paths=["providers.json"])
    assert "denied_path" in str(exc_deny.value)

    (repo / "feature.txt").write_text("hello commit\n", encoding="utf-8")
    res = repo_commit(
        "feat: add feature", repo="writable-repo",
        exclude=["MuseBridgeTray.exe.old"],
    )
    assert res["committed"] is True
    assert len(res["commit"]) == 40
    assert "feature.txt" in res["files"]
    assert "providers.json" not in res["files"]

    (repo / "second.txt").write_text("second\n", encoding="utf-8")
    res2 = repo_commit("feat: second", repo="writable-repo", paths=["second.txt"])
    assert res2["files"] == ["second.txt"]

    with pytest.raises(ValueError) as exc_remote:
        repo_push(repo="writable-repo", remote="-bad")
    assert "invalid_remote" in str(exc_remote.value)

    pushed = repo_push(repo="writable-repo", remote="origin", branch=branch)
    assert pushed["pushed"] is True and pushed["branch"] == branch
    bare_head = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=bare, check=True, capture_output=True, text=True,
    ).stdout.strip()
    assert bare_head == res2["commit"]

def test_repo_move_and_restore_trash(write_env: Path) -> None:
    repo = write_env / "writable-repo"
    src = repo / "old_name.txt"
    dst = repo / "sub" / "new_name.txt"
    w = repo_write(str(src), "move me\n")

    with pytest.raises(ValueError) as exc_root:
        repo_move(str(repo), str(repo / "elsewhere"))
    assert "move_root_forbidden" in str(exc_root.value)

    moved = repo_move(str(src), str(dst), expected_sha256=w["new_sha256"])
    assert moved["moved"] is True and moved["kind"] == "file"
    assert not src.exists() and dst.read_text(encoding="utf-8") == "move me\n"

    blocker = repo / "blocker.txt"
    repo_write(str(blocker), "occupied\n")
    with pytest.raises(ValueError) as exc_exists:
        repo_move(str(dst), str(blocker))
    assert "target_exists" in str(exc_exists.value)

    deleted = repo_delete(str(dst))
    listing = repo_restore()
    names = [e["trash_name"] for e in listing["entries"]]
    assert deleted["trashed_to"].replace("\\", "/").split("/")[-1] in names
    trash_name = [n for n in names if n.endswith("new_name.txt")][0]

    restored = repo_restore(trash_name, str(src))
    assert restored["restored"] is True
    assert src.read_text(encoding="utf-8") == "move me\n"

    with pytest.raises(ValueError) as exc_missing:
        repo_restore("no_such_entry.txt", str(repo / "x.txt"))
    assert "trash_not_found" in str(exc_missing.value)


def test_repo_read_write_many(write_env: Path) -> None:
    repo = write_env / "writable-repo"
    f1 = repo / "batch1.txt"
    f2 = repo / "batch2.txt"
    res = repo_write_many([
        {"path": str(f1), "content": "one\n"},
        {"path": str(f2), "content": "two\n"},
    ])
    assert res["succeeded"] == 2 and res["failed"] == 0
    assert f1.read_text(encoding="utf-8") == "one\n"

    read = repo_read_many([str(f1), str(f2), str(repo / "missing.txt"), str(repo / "providers.json")])
    assert read["succeeded"] == 2 and read["failed"] == 2
    by_ok = [r["ok"] for r in read["results"]]
    assert by_ok == [True, True, False, False]
    assert read["results"][0]["content"] == "one\n"

    f3 = repo / "batch3.txt"
    with pytest.raises(ValueError) as exc_atomic:
        repo_write_many([
            {"path": str(f3), "content": "three\n"},
            {"path": str(f1), "content": "overwrite without sha\n"},
        ])
    assert "sha256_mismatch" in str(exc_atomic.value)
    assert not f3.exists()
    assert f1.read_text(encoding="utf-8") == "one\n"


def test_repo_binary_roundtrip_chunks(write_env: Path) -> None:
    import base64
    import hashlib

    repo = write_env / "writable-repo"
    target = repo / "blob.bin"
    data = bytes(range(256)) * 300
    first, rest = data[:45000], data[45000:]

    w1 = repo_write_binary(str(target), base64.b64encode(first).decode("ascii"))
    assert w1["created"] is True and w1["size_bytes"] == len(first)
    w2 = repo_write_binary(
        str(target), base64.b64encode(rest).decode("ascii"),
        append=True, expected_sha256=w1["sha256"],
    )
    assert w2["size_bytes"] == len(data)
    assert w2["sha256"] == hashlib.sha256(data).hexdigest()
    assert target.read_bytes() == data

    assembled = bytearray()
    offset = 0
    while True:
        chunk = repo_read_binary(str(target), offset=offset, chunk_bytes=32768)
        assembled.extend(base64.b64decode(chunk["data_base64"]))
        offset = chunk["next_offset"]
        if chunk["eof"]:
            assert chunk["sha256"] == hashlib.sha256(data).hexdigest()
            break
    assert bytes(assembled) == data

    with pytest.raises(ValueError) as exc_b64:
        repo_write_binary(str(repo / "bad.bin"), "!!!not-base64!!!")
    assert "invalid_base64" in str(exc_b64.value)

    with pytest.raises(ValueError) as exc_sha:
        repo_write_binary(str(target), base64.b64encode(b"x").decode("ascii"))
    assert "sha256_mismatch" in str(exc_sha.value)



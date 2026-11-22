# SPEC — Đặc Tả Kỹ Thuật & Hợp Đồng Bảo Mật (`muse-bridge`)

- **Phiên bản:** 0.6.2
- **Cập nhật:** 2026-11-22
- **Giao thức:** MCP Streamable HTTP (`stateless_http=True`, `json_response=True`, protocol `2025-06-18`) trên `mcp==1.26.0` + REST/OpenAPI HTTP Bridge (`CORS` + `Private-Network-Access`)
- **Kiến trúc:** Atomic Architecture — `server.py` (≤ 35 dòng) + 4 Thin Facades (`app/config.py`, `app/sandbox.py`, `app/auth.py`, `app/main.py`) + 24 Atom Modules (`≤ 400` dòng/file)

---

## 11. System Tray & Windows Autostart (`MuseBridgeTray.exe` / `tray.py`, v0.4.2)

- **Entrypoint:** ưu tiên **`MuseBridgeTray.exe`** (Win32/C# native, `src_tray/Program.cs`) — không cần Python, không xung đột event loop; fallback `tray.py` chạy qua `pythonw.exe tray.py` hoặc `tray.cmd` (ẩn console).
- **Hiển thị phiên bản trên tooltip:** `DisplayName = "Muse Bridge v" + BuildInfo.Version`, trong đó `BuildInfo.Version` nằm ở `src_tray/Version.g.cs` — file **auto-generated** do `build_tray.cmd` sinh từ `VERSION` trong `app/config.py`. Nhờ vậy chỉ cần sửa `config.py` rồi build lại là tooltip đổi theo, không hard-code ở đâu nữa.
- **Đồng bộ runtime:** `RefreshServerVersion()` gọi `GET /healthz` (timeout 800ms, regex `x.y.z`) và cập nhật tooltip khi: khởi động, mỗi 60 giây (`System.Windows.Forms.Timer` — chạy trên UI thread), và mỗi lần mở menu chuột phải. Nếu exe cũ hơn server thì tooltip vẫn hiển thị đúng version server đang chạy.
- **Quy trình build:** `build_tray.cmd` → `taskkill` exe đang chạy → sinh `Version.g.cs` → `csc.exe /target:winexe` → đổi tên `.old` làm fallback → log `logs/build_tray.log`.
- **Kiến trúc quản lý tiến trình:**
  - `tray.py` chạy vòng lặp sự kiện Windows Win32 message loop (`pystray.Icon.run()`).
  - `server.py` được quản lý độc lập trong tiến trình con bằng `subprocess.Popen([python_exe, "server.py"], creationflags=CREATE_NO_WINDOW)` kèm I/O redirection sang `logs/bridge.log`, tránh xung đột event loop giữa `asyncio/uvicorn` và Win32 dispatcher.
- **Menu tương tác:**
  - `🌐 Mở Web UI` (`default=True`): click đúp chuột trái vào icon khay hệ thống sẽ tự khởi chạy server (nếu chưa chạy) và mở trình duyệt tới `http://127.0.0.1:8931/ui`.
  - `▶ Start Server` / `⏹ Stop Server`: bật/tắt server ngầm (diệt đúng tiến trình lắng nghe port cấu hình và bỏ qua self-PID).
  - `📋 Xem Log`: mở file nhật ký `logs/bridge.log`.
  - `🔗 Funnel /mcp: ON/OFF`: bật/tắt Tailscale Funnel truy cập từ xa.
  - `🚀 Khởi động cùng Windows`: tích chọn bật/tắt tự động khởi động cùng hệ thống.
  - `🛑 Kill Switch`: ngắt Funnel **cả `/mcp` lẫn `/ui`**, dừng server, xoay token `.env` nguyên tử (giữ nguyên các biến khác).
  - `❌ Thoát (Exit)`: dừng server và dọn dẹp icon khỏi khay.
- **Bảo vệ Win32 Tray (`src_tray/Program.cs`, 601 dòng C#):** dùng `Mutex` đơn thực thể (`Local\MuseBridgeTray_SingleInstance`), đọc `port` từ `config.json` (`LoadPortFromConfig`), kẹp `NotifyIcon.Text` tối đa `63` ký tự (`ApplyDisplayName`), không hardcode đường dẫn `.env`.
- **Scripts `.cmd` portable:** `start.cmd`, `start-bg.cmd`, `stop-and-revoke.cmd` dùng `%~dp0` (tắt cả `/mcp` & `/ui` trong `stop-and-revoke.cmd`).
- **Cơ chế Autostart song song 2 tầng:**
  1. **Startup Folder Shortcut:** `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Muse Bridge.lnk` trỏ đến `pythonw.exe "d:\Code\muse-bridge\tray.py"`, gắn icon `app/static/tray_icon.ico` và Working Directory `d:\Code\muse-bridge`.
  2. **Registry:** `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\muse-bridge` = `"C:\Python314\pythonw.exe" "D:\Code\muse-bridge\tray.py"`.
  - CLI quản lý: `python scripts/setup_autostart.py [enable|disable|status]`.

```
Muse (Secure VM của Meta, internet)
   │  HTTPS POST /mcp + Authorization: Bearer <token>
   ▼
Tailscale Funnel: https://nhn-lenovo.tail2f8d1e.ts.net/mcp (port 443, TLS cert thật)
   │  tailscale funnel --bg --set-path /mcp http://127.0.0.1:8931/mcp
   │  (giữ nguyên path / -> http://127.0.0.1:8788)
   ▼
127.0.0.1:8931 (uvicorn + Starlette do FastMCP.streamable_http_app() trả về)
   ├─ GET /healthz ──► JSON {"status":"ok","version":"0.6.2","tools":18} (không cần auth)
   └─ POST /mcp    ──► BridgeAuthMiddleware (gắn trực tiếp lên app, bảo toàn lifespan)
                         ├─ Host check (TransportSecuritySettings: 127.0.0.1:*, localhost:*, [::1]:*, nhn-lenovo.tail2f8d1e.ts.net[:*])
                         ├─ IP Lockout check (60s sau 5 lần sai liên tiếp)
                         ├─ Bearer constant-time check (hmac.compare_digest)
                         ├─ Rate limit check (60 req/phút/token)
                         └─ FastMCP Tool Router (18 tools) ──► PathSandbox (fail-closed) ──► Audit JSONL (logs/calls.jsonl)
```

---

## 2. Hợp Đồng 4 Thin Facades, Entrypoint & 24 Atom Modules

### 2.1. Entrypoint & 4 Thin Facades (Rule A1)
| File | Vai trò | Số dòng thực / Trần | Biểu tượng xuất (`__all__`) |
|---|---|---|---|
| `server.py` | Nạp `.env`, chạy `uvicorn.run("app.main:app", host=settings.host, port=settings.port)` | 23 / ≤ 35 | `main` |
| `app/config.py` | `VERSION = "0.6.2"`, `BridgeSettings` (UTF-8 BOM, `export `, kẹp port `1–65535`, fallback token env) | 83 / ≤ 90 | `VERSION`, `BASE_DIR`, `BridgeSettings`, `load_dotenv_file`, `settings` |
| `app/sandbox.py` | `PathSandbox`, `_attach_atoms()`, singleton `sandbox`, re-export `SandboxError` | 73 / ≤ 100 | `PathSandbox`, `SandboxError`, `sandbox` |
| `app/auth.py` | `CURRENT_CLIENT_IP`, `CURRENT_USER`, `BridgeAuthGuard`, `BridgeAuthMiddleware` (tắt CORS HTML UI + gọi `authorize_request`), `_attach_atoms()`, singleton `auth_guard` | 77 / ≤ 90 | `CURRENT_CLIENT_IP`, `CURRENT_USER`, `BridgeAuthGuard`, `BridgeAuthMiddleware`, `auth_guard` |
| `app/main.py` | Khởi tạo `FastMCP`, `GET /healthz` (`_REGISTERED_TOOLS` 18 tools), gắn 18 tools + `ToolAnnotations`, đăng ký `/ui` & Admin API, `app` | 128 / ≤ 140 | `mcp`, `app`, `create_app`, `healthz`, `register_admin_routes`, và đủ 18 tools (`repo_list` … `repo_write_binary`) |

### 2.2. 24 Atom Modules (Rules A2–A6, trần cứng `≤ 400` dòng/file)
| Atom Module | Số dòng thực / Trần | Hàm & Hợp đồng |
|---|---|---|
| `app/sandbox_atoms/ntfs_and_roots.py` | 345 / ≤ 400 | `SandboxError`, `validate_raw_path` (chặn `\x00`, `< 32`, `_RESERVED_WIN_NAMES`, UNC có leading space), `_join_profile_sub`, `resolve_safe_path`, `check_read_root`, `check_write_root`, `is_denied_repo`, `resolve_repo_root`, `list_profiles`, `visible_default_profile`, `resolve_profile_or_path` |
| `app/sandbox_atoms/deny_policy.py` | 82 / ≤ 400 | `is_denied_path` (thêm `*.env.*`, `.npmrc`, `.pypirc`, `.netrc`, `*.jks`, `*.keystore`, `config.json`), `is_git_write_forbidden`, `is_git_read_forbidden`, `build_git_exclude_pathspecs` (`**/secrets/**`, `**/credentials/**`, `**/.zcode/**`) |
| `app/sandbox_atoms/diff_validator.py` | 87 / ≤ 400 | `extract_diff_paths`, `validate_unified_diff` (chặn `120000`/`160000`, binary patch, đường dẫn C-escaped; cắt `\t<timestamp>`) |
| `app/sandbox_atoms/atomic_io_and_backup.py` | 149 / ≤ 400 | `compute_file_meta`, `detect_newline`, `create_backup_snapshot`, `prune_backups` (chống race `FileNotFoundError`), `atomic_write_text` (retry 3x `PermissionError`) |
| `app/auth_atoms/token_and_rate.py` | 252 / ≤ 400 | `PUBLIC_PATHS`, `CORS_HEADERS` (tắt trên HTML `/` & `/ui`), `wrap_cors_send`, `send_cors_preflight`, `client_ip_from_scope`, `send_json_error` (gắn `Retry-After` khi 429), `authorize_request` (short-circuit locked remote IP), `extract_client_ip` (validate XFF qua `ipaddress`), `verify_bearer_token`, `resolve_token_identity`, `_prune_dict_window`, `is_ip_locked`, `record_auth_failure`, `clear_auth_failures`, `check_rate_limit` |
| `app/auth_atoms/audit_logger.py` | 90 / ≤ 400 | `log_tool_call`, `log_auth_event` (kẹp `duration_ms >= 0.0`, field `user`) |
| `app/auth_atoms/user_store.py` | 159 / ≤ 400 | `READ_TOOLS`, `ADMIN_API_PATHS`, `is_admin_api_path`, `slugify_id`, `owner_identity`, `normalize_users` (fail-closed role về `guest`, cấm `uid=="owner"`, strict `_parse_rate`), `find_user_by_token`, `assert_user_active`, `profile_allowed`, `assert_tool_allowed` |
| `app/tool_atoms/read_fs_tools.py` | 213 / ≤ 400 | `repo_list`, `repo_read` (`_parse_int`, lọc `.git` case-insensitive, giới hạn 20 MB `[file_too_large]`, đọc 1 lần `read_bytes()`) |
| `app/tool_atoms/search_tools.py` | 179 / ≤ 400 | `repo_grep` (`--max-count (limit+1)`, lọc skip dirs case-insensitive, audit khi restricted scope rỗng, `[rg_error]`) |
| `app/tool_atoms/git_read_tools.py` | 179 / ≤ 400 | `repo_status` (dùng `visible_default_profile()`), `repo_diff` (`_clean_git_env()`, `-c core.quotepath=false`, regex split `(?m)^(?=diff --git )`) |
| `app/tool_atoms/write_tools.py` | 327 / ≤ 400 | `repo_write` (`isinstance(content, str)`), `repo_replace` (single-read, validate `edits` & int `count`), `repo_patch` (backup **sau** `git apply --check`, `_atomic_write_bytes`) |
| `app/tool_atoms/exec_tools.py` | 161 / ≤ 400 | `repo_test` (xoá env secret mở rộng, head+tail truncation, diệt cây tiến trình khi timeout/exception) |
| `app/tool_atoms/delete_tools.py` | 184 / ≤ 400 | `repo_delete` (chặn xoá thư mục cha của root/profile/denied_repo hoặc chứa `.git`/symlink/denied file, `_prune_trash` dùng `lstat()`) |
| `app/tool_atoms/git_write_tools.py` | 240 / ≤ 400 | `repo_commit` (pass `*specs` exclude cho `paths`, xử lý unborn HEAD `git rm --cached`, audit fail/timeout), `repo_push` (audit fail/timeout) |
| `app/tool_atoms/move_tools.py` | 245 / ≤ 400 | `repo_move` (cùng bảo vệ thư mục cha/chứa `.git`/denied file như delete), `repo_restore` (`[invalid_trash_name]`, `lstat()` + kiểm symlink `_is_within`) |
| `app/tool_atoms/batch_tools.py` | 143 / ≤ 400 | `repo_read_many` (kiểm từng phần tử non-empty str, ngân sách UTF-8 bytes, trả `bytes_returned`), `repo_write_many` (chống trùng path trong lô) |
| `app/tool_atoms/binary_tools.py` | 204 / ≤ 400 | `repo_read_binary` (`offset < 0` → `[invalid_offset]`, single-open `fstat` + sha256), `repo_write_binary` (`expected_sha256` trên file chưa tồn tại → `sha256_mismatch`, ghi `sha256_before`, 3x `os.replace`) |
| `app/admin_atoms/domain_and_funnel.py` | 229 / ≤ 400 | `detect_tailscale_info`, `update_tailscale_domain`, `control_funnel`, `rotate_bridge_token` (atomic lock), `execute_kill_switch` (tắt cả `/mcp` & `/ui`) |
| `app/admin_atoms/sandbox_and_backups.py` | 334 / ≤ 400 | `save_settings_to_disk` (`_CONFIG_SAVE_LOCK`), `list_discovered_repos`, `update_sandbox_config`, `query_audit_logs` (stream `deque`), `unlock_client_ip`, `list_and_preview_backups` (`is_binary`), `restore_backup_file` (raw lossless) |
| `app/admin_atoms/ui_routes.py` | 346 / ≤ 400 | `ADMIN_UI_HTML`, `register_admin_routes` (`_parse_bool`, `_is_direct_loopback` `[::1]` + `forwarded`, security headers, HTTP 400 khi `?limit=` sai) |
| `app/admin_atoms/prompt_builder.py` | 91 / ≤ 400 | `VALID_MODES`, `build_agent_prompt(mode)` (strip BOM + CRLF frontmatter từ `docs/AGENT-SKILL.md`) |
| `app/admin_atoms/profiles_and_browser.py` | 283 / ≤ 400 | `ensure_default_profiles`, `sync_roots_from_profiles`, `upsert_profile` (1 `is_default`), `toggle_profile_state`, `delete_profile` (`referenced_by_users`), `browse_directories` |
| `app/admin_atoms/agent_kit_and_rest.py` | 333 / ≤ 400 | `_normalize_tool_and_args` (`start_line`/`end_line`, wrap `repo_read_many`), `_error_payload` (`error_code`), `execute_rest_tool`, `build_openapi_spec` (`400`/`401`/`403`/`429` + HTTP fallback), `build_agent_skill_markdown`, `build_userscript_js` |
| `app/admin_atoms/users_admin.py` | 183 / ≤ 400 | `list_users`, `create_user`, `rotate_user_token`, `update_user` (chặn `name` rỗng `[invalid_user]`, `_persist` đồng bộ RAM), `delete_user` |

---

## 3. Hợp Đồng 18 MCP Tools (`ToolAnnotations` chuẩn `2025-06-18`)

Mọi output từ tool đều bị giới hạn dung lượng response tối đa **65,536 bytes (64 KB)**.

### 3.1. Nhóm Read (`readOnlyHint=True`, `destructiveHint=False`, `idempotentHint=True`, `openWorldHint=False`)
1. **`repo_list(path: str = "D:/Code", depth: int = 1) -> dict[str, Any]`**
   - `depth` giới hạn `[1, 4]`, tối đa `500` entries.
   - Ẩn toàn bộ file/thư mục khớp `deny_policy` và `denied_repos`.
   - Trả về: `{"path": str, "depth": int, "entries": list[{"name": str, "path": str, "type": "dir"|"file", "size_bytes": int | None}], "truncated": bool, "total_listed": int}`.
2. **`repo_read(path: str, offset: int = 1, limit: int = 400) -> dict[str, Any]`**
   - `offset >= 1`, `limit` kẹp `[1, 2000]`.
   - Trả về: `{"path": str, "sha256": str, "total_lines": int, "size_bytes": int, "offset": int, "limit": int, "lines_returned": int, "truncated": bool, "newline": "CRLF"|"LF"|"NONE", "content": str}`.
3. **`repo_grep(pattern: str, path: str = "D:/Code", glob: str | None = None, max_results: int = 50) -> dict[str, Any]`**
   - Chạy `rg --line-number --with-filename --no-heading --color=never --max-filesize 2M` (loại trừ `.git`, `node_modules`, `.venv`, `venv`, `__pycache__`, `.pytest_cache`), timeout `10s`.
   - `max_results` kẹp `[1, 200]`. Hậu kiểm từng đường dẫn qua `sandbox.resolve_safe_path(..., mode="read")`.
   - Trả về: `{"pattern": str, "root": str, "matches": list[{"path": str, "line": int, "text": str}], "count": int, "truncated": bool}`.
4. **`repo_status(repo: str = "smart-ai-router") -> dict[str, Any]`**
   - Chạy `git status --short --branch` trong `sandbox.resolve_repo_root(repo, mode="read")`, lọc bỏ mọi entry thuộc deny list.
   - Trả về: `{"repo": str, "repo_root": str, "branch": str, "entries": list[{"status": str, "path": str}], "clean": bool}`.
5. **`repo_diff(repo: str = "smart-ai-router", path: str | None = None, staged: bool = False) -> dict[str, Any]`**
   - Chạy `git diff` kèm pathspecs `:(exclude)...` loại trừ file nhạy cảm + hậu kiểm cắt bỏ mọi hunk `diff --git` chạm deny list; cắt ở ngưỡng `64 KB`.
   - Trả về: `{"repo": str, "staged": bool, "diff": str, "truncated": bool, "bytes_returned": int}`.

### 3.2. Nhóm Write (`readOnlyHint=False`, `destructiveHint=True`, `idempotentHint=False`, `openWorldHint=False`)
6. **`repo_write(path: str, content: str, expected_sha256: str | None = None) -> dict[str, Any]`**
   - Chỉ cho phép trong `write_roots` và cấm ghi `.git/**`.
   - Nếu file đã tồn tại: **bắt buộc** truyền `expected_sha256` khớp với SHA-256 hiện tại trên đĩa (lệch hoặc thiếu → lỗi `sha256_mismatch`). Nếu file chưa tồn tại: chỉ tạo mới khi `expected_sha256 is None` (hoặc `""`).
   - Lưu backup snapshot vào `logs/backups/` trước khi ghi đè; ghi atomic (`NamedTemporaryFile` + `os.replace`) giữ nguyên `CRLF`/`LF`.
   - Trả về: `{"path": str, "created": bool, "new_sha256": str, "size_bytes": int, "total_lines": int, "backup_path": str | None}`.
7. **`repo_replace(path: str, expected_sha256: str, old: str | None = None, new: str | None = None, count: int = 1, edits: list[dict[str, Any]] | None = None, content: str | None = None) -> dict[str, Any]`**
   - Hỗ trợ single edit (`old`/`new`/`count`), multi-edit nguyên tử (`edits=[{"old": str, "new": str, "count": int}]`), hoặc fallback `content` toàn tệp (bắt buộc kèm `expected_sha256` khớp với tệp hiện có).
   - Kiểm tra `expected_sha256` khớp file hiện tại; thực thi toàn bộ edits trên bản sao trong RAM (hỗ trợ khôi phục khi web chat Markdown ăn mất dấu backtick `` ` `` trên `old` với điều kiện `len(old) >= 16`, `working.replace("`", "") == old.replace("`", "")` và `new.startswith(old)` — chỉ nối phần hậu tố mới mà vẫn giữ nguyên backtick gốc; nếu không khớp → raise `edit_target_not_found`, giữ nguyên đĩa).
   - Lưu backup snapshot + ghi atomic giữ `CRLF`/`LF`.
   - Trả về: `{"path": str, "new_sha256": str, "replacements": int, "size_bytes": int, "total_lines": int, "backup_path": str | None}`.
8. **`repo_patch(diff: str, repo: str = "smart-ai-router") -> dict[str, Any]`**
   - Parse toàn bộ đường dẫn (`--- a/`, `+++ b/`, `rename from`, `rename to`, `copy from/to`, `diff --git`) trong `diff_validator.py`.
   - Chặn ngay nếu chứa `new file mode 120000` / `120000` (symlink), hoặc bất kỳ path nào chạm deny list, `.git/**`, hay thoát ra ngoài `repo_root` (`write_roots`).
   - Lưu backup snapshot cho các file đích đang tồn tại → chạy `git apply --check` → `git apply`.
   - Trả về: `{"repo": str, "files": list[{"path": str, "new_sha256": str | None}], "backup_paths": list[str]}`.

### 3.3. Nhóm Exec (`readOnlyHint=False`, `destructiveHint=False`, `idempotentHint=True`, `openWorldHint=False`)
9. **`repo_test(paths: list[str] | str = "tests", repo: str = "smart-ai-router", timeout_s: int = 300) -> dict[str, Any]`**
   - `repo` phải thuộc `read_roots` (không nằm trong `denied_repos`).
   - Mọi phần tử trong `paths` không được bắt đầu bằng `-`, phải resolve nằm gọn bên trong `<repo_root>/tests` (hoặc chính là `tests`).
   - Làm sạch `env` con: xoá `MUSE_BRIDGE_TOKEN` và mọi biến môi trường có tên chứa `TOKEN`, `KEY`, `SECRET`, `PASSWORD` (không phân biệt hoa thường).
   - Chạy `[sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *safe_paths]`; khi quá `timeout_s` trên Windows thực hiện `taskkill /F /T /PID <pid>` và raise/trả lỗi `timeout_killed`.
   - Trả về: `{"repo": str, "exit_code": int, "passed": bool, "duration_ms": int, "output": str, "truncated": bool}`.

### 3.4. Nhóm Write/Xoá (`repo_delete`)
10. **`repo_delete(path: str, expected_sha256: str | None = None, recursive: bool = False) -> dict[str, Any]`**
   - Resolve qua `resolve_safe_path(mode="delete", must_exist=True)`; profile phải ở cấp `rwd`; áp nguyên deny list, chặn `.git/**`.
   - Chặn xoá chính `write_roots` hoặc thư mục gốc một `@profile` → `delete_root_forbidden`.
   - Thư mục chỉ xoá khi `recursive=true`, nếu không trả `recursive_required`.
   - Nếu truyền `expected_sha256` thì phải khớp SHA-256 hiện tại (`sha256_mismatch`).
   - Không xoá vĩnh viễn: `shutil.move` sang `<logs_dir>/trash/<ts>_<name>` và xoay vòng 100 mục.
   - Trả về: `{"path": str, "deleted": True, "kind": "file"|"dir", "trashed_to": str, "size_bytes": int, "sha256_before": str|None, "recoverable": True}`.

### 3.5. Nhóm Git Write (`repo_commit`, `repo_push`) — v0.4.3
11. **`repo_commit(message: str, repo: str = "smart-ai-router", paths: list[str] | str | None = None, exclude: list[str] | str | None = None) -> dict[str, Any]`**
   - Resolve repo qua `resolve_repo_root(mode="write")` — profile phải `rw`/`rwd`. Message rỗng hoặc > 500 ký tự → `invalid_commit_message`.
   - Không truyền `paths`: `git add -A -- .` kèm pathspec loại trừ deny list (`build_git_exclude_pathspecs`) + từng mục `exclude` thành `:(exclude)<path>`; truyền `paths` thì chỉ stage đúng các path đó (mỗi path được kiểm tra `..`, `.git/**`, deny list → `denied_path`/`invalid_git_path`).
   - Sau khi stage, nếu danh sách staged rỗng → `nothing_to_commit`; nếu còn file nhạy cảm lọt staged → `git reset` riêng các file đó và trả `denied_path`.
   - Chạy git bằng subprocess không qua shell, env đã xoá biến chứa `TOKEN`/`KEY`/`SECRET`/`PASSWORD`. Trả về: `{"repo", "committed": True, "commit": <sha đầy đủ>, "short", "message", "files", "file_count"}`.
12. **`repo_push(repo: str = "smart-ai-router", remote: str = "origin", branch: str | None = None, timeout_s: int = 120) -> dict[str, Any]`**
   - Cùng điều kiện `mode="write"`; `remote`/`branch` phải khớp `^[A-Za-z0-9][A-Za-z0-9._/-]*$`, không chứa `..`/`//`, không bắt đầu bằng `-` → `invalid_remote`/`invalid_branch`. Thiếu `branch` thì lấy branch hiện tại; detached HEAD → `git_error`.
   - `git push <remote> <branch>` với timeout kẹp 10–300s; env chỉ xoá riêng `MUSE_BRIDGE_TOKEN` (giữ credential helper của git). Trả về: `{"repo", "pushed": True, "remote", "branch", "output", "duration_ms"}`.

### 3.6. Nhóm Di Chuyển, Theo Lô & Nhị Phân (v0.5.0)
13. **`repo_move(path: str, new_path: str, expected_sha256: str | None = None)`** — cả nguồn và đích resolve ở `mode="write"`; chặn di chuyển gốc profile/write_root (`move_root_forbidden`), di chuyển thư mục vào chính nó (`invalid_move`), đích đã tồn tại (`target_exists`); thư mục cha của đích được tạo nếu thiếu.
14. **`repo_restore(trash_name: str | None = None, dest_path: str | None = None)`** — không truyền `trash_name`: trả danh sách tối đa 100 mục mới nhất trong `logs/trash/`; có `trash_name` (chỉ tên thuần, không chứa `/`): bắt buộc `dest_path` trong write_roots và chưa tồn tại, rồi di chuyển mục trở lại.
15. **`repo_read_many(paths: list[str])`** — tối đa 20 file; gọi `repo_read` cho từng file, lỗi từng file trả riêng trong `results[].error` mà không hỏng cả lô; tổng nội dung trả về cắt ở 56.000 ký tự.
16. **`repo_write_many(files: list[dict])`** — tối đa 20 file, tổng ≤ 400.000 ký tự; tiền kiểm toàn bộ (resolve + `expected_sha256`) trước khi ghi: một file sai là cả lô bị từ chối, không file nào bị ghi.
17. **`repo_read_binary(path: str, offset: int = 0, chunk_bytes: int = 32768)`** — đọc chunk bytes (kẹp 1–45.000) trả `data_base64` + `sha256` toàn file (hash theo luồng 1 MB) + `next_offset`/`eof` để đọc tiếp.
18. **`repo_write_binary(path: str, data_base64: str, append: bool = False, expected_sha256: str | None = None)`** — chunk giải mã ≤ 45.000 bytes (`chunk_too_large`), base64 sai → `invalid_base64`; `append=false` ghi nguyên tử qua file tạm + backup snapshot và bắt buộc `expected_sha256` khi ghi đè; `append=true` yêu cầu file đã tồn tại (`append_requires_existing`).

---

## 4. Quy Tắc Windows NTFS, Deny List & Mã Lỗi Chuẩn

### 4.1. Chuẩn Hoá & Chống Bypass Windows NTFS
- Từ chối ngay mọi đường dẫn rỗng, chứa ký tự null `\x00`, hoặc có ký tự `:` ở bất kỳ vị trí nào ngoài ký tự ổ đĩa đầu chuỗi (`^[A-Za-z]:`) để chặn Alternate Data Streams (`::$DATA`, `:Zone.Identifier`).
- Từ chối mọi thành phần path (segment) kết thúc bằng dấu chấm `.` hoặc khoảng trắng (ngoại trừ `.` và `..` hợp lệ trước resolve) để chặn lỗi ép cắt hậu tố trên Windows Win32 API.
- Thực thi `Path.resolve(strict=must_exist)` nhằm khử hoàn toàn `..`, tên ngắn 8.3 (như `PROVID~1.JSO` → `providers.json`), và symlink/junction trước khi đối chiếu với `read_roots`, `write_roots`, `denied_repos` và `deny_policy`.
- Nếu path chưa tồn tại (`must_exist=False`), resolve cha gần nhất tồn tại rồi kiểm tra symlink escape tại toàn bộ tiền tố hiện hữu.

### 4.2. Deny List Mặc Định (So Khớp Sau `Path.resolve()`)
- **Secrets & Credential files:** `.env`, `*.env`, `.env.*`, `providers.json`, `*oauth*.json`, `*token*.json`, `*oauth*.txt`, `*token*.txt`, `*cookie*`, `*.pem`, `*.key`, `*.pfx`, `*.p12`, `id_rsa*`, `id_ed25519*`, bất kỳ file nào nằm trong thư mục `secrets/`, `credentials/`, `.zcode/`.
- **Database files:** `*.sqlite`, `*.sqlite3`, `*.db`, `*.db-wal`, `*.db-shm`.
- **Git internals:** Cấm tuyệt đối mọi thao tác **ghi** vào `.git/**`; cấm **đọc** `.git/config` và `.git/hooks/**`.

### 4.3. Bảng Mã Lỗi Chuẩn
| Mã lỗi (`code`) | Tầng phát sinh | Ý nghĩa & Hành động |
|---|---|---|
| `invalid_ntfs_path` | `ntfs_and_roots` | Chứa `\x00`, `:` sau ổ đĩa (`::$DATA`), hoặc segment kết thúc bằng `.`/khoảng trắng |
| `outside_allowed_roots` | `ntfs_and_roots` | Đường dẫn ngoài `read_roots` (đọc) hoặc ngoài `write_roots` (ghi) |
| `denied_repo` | `ntfs_and_roots` | Đường dẫn nằm trong `denied_repos` của `config.json` |
| `denied_path` | `deny_policy` | Đường dẫn khớp danh sách chặn secrets/DB |
| `git_write_forbidden` | `deny_policy` | Cố tình ghi/patch vào `.git/**` |
| `git_read_forbidden` | `deny_policy` | Cố tình đọc `.git/config` hoặc `.git/hooks/**` |
| `symlink_escape` | `ntfs_and_roots` / `diff_validator` | Symlink trỏ ra ngoài root hoặc diff chứa mode `120000` |
| `invalid_diff` | `diff_validator` | Unified diff rỗng hoặc không hợp lệ |
| `sha256_mismatch` | `atomic_io_and_backup` | Thiếu hoặc sai `expected_sha256` khi ghi đè/sửa file |
| `edit_target_not_found` | `write_tools` | Chuỗi `old` trong `repo_replace` không khớp nội dung hoặc số lần kỳ vọng |
| `invalid_test_path` | `exec_tools` | Path trong `repo_test` chứa cờ `-*` hoặc thoát khỏi thư mục `tests/` của repo |
| `delete_not_allowed` | `ntfs_and_roots` | Profile chưa ở cấp `rwd` nhưng gọi `repo_delete` |
| `invalid_commit_message` | `git_write_tools` | Message commit rỗng hoặc > 500 ký tự |
| `invalid_git_path` / `invalid_remote` / `invalid_branch` | `git_write_tools` | Path/remote/branch không hợp lệ (chứa `..`, bắt đầu bằng `-`, ký tự lạ) |
| `nothing_to_commit` | `git_write_tools` | Không có thay đổi nào được staged khi gọi `repo_commit` |
| `move_root_forbidden` / `invalid_move` / `target_exists` | `move_tools` | Di chuyển gốc profile, di chuyển thư mục vào chính nó, hoặc đích đã tồn tại |
| `trash_not_found` / `invalid_trash_name` / `dest_required` | `move_tools` | Mục trash không tồn tại, tên trash không hợp lệ, hoặc thiếu `dest_path` khi khôi phục |
| `invalid_batch` | `batch_tools` | Lô rỗng, > 20 file, hoặc tổng nội dung vượt giới hạn |
| `invalid_base64` / `chunk_too_large` / `append_requires_existing` / `invalid_offset` | `binary_tools` | Base64 sai, chunk > 45 KB, append vào file chưa có, hoặc offset vượt kích thước file |
| `delete_root_forbidden` | `delete_tools` | Cố xoá `write_root` hoặc thư mục gốc profile |
| `recursive_required` | `delete_tools` | Xoá thư mục mà không truyền `recursive=true` |
| `timeout_killed` | `search_tools` / `exec_tools` | Tiến trình con quá timeout và đã bị tiêu diệt cây tiến trình |
| `profile_paused` | `ntfs_and_roots` | Profile đích đang ở trạng thái tạm dừng (`enabled=false`) trên Admin UI |
| `auth_failed` | `auth` (HTTP 401) | Thiếu hoặc sai `Authorization: Bearer <token>` |
| `rate_limited` | `auth` (HTTP 429) | Vượt quá 60 request/phút |
| `ip_locked` | `auth` (HTTP 429) | IP bị khoá tạm 60 giây do sai token 5 lần liên tiếp |
| `admin_required` | `auth` (HTTP 403) | Truy cập Admin API (`/api/admin/**` hoặc path `/ui/api/*` thuộc nhóm admin) nhưng token không thuộc role `admin` |
| `tool_denied_for_role` | `user_store` | Gọi tool không nằm trong nhóm được phép của role (tool ngoài ma trận guest 5 / user 9 / admin 18) |
| `profile_not_allowed` | `ntfs_and_roots` | Đích canonical ngoài profile được cấp, hoặc guest có scope rỗng |
| `search_scope_too_large` | `search_tools` | Danh sách file pre-authorized vượt 24.000 ký tự argument; thu hẹp thư mục tìm kiếm |
| `user_expired` / `user_disabled` | `auth` (HTTP 401) | Token khớp một user trong `config.json` nhưng đã quá `expires_at` hoặc `enabled=false` |
| `invalid_expires_at` | `user_store` / `users_admin` (HTTP 401) | `expires_at` không parse được ISO-8601 → **fail-closed** khi xác thực (401); `users_admin` chặn ngay khi tạo/sửa với `[invalid_user]` |
| `invalid_user` / `duplicate_user` | `users_admin` | Tạo/sửa user không hợp lệ (id/role sai, id trùng, `allowed_profiles` chứa profile không tồn tại) |

---

## 5. Schema Audit Log (`logs/calls.jsonl`)

Mỗi dòng là một JSON object chứa tối đa các trường sau (tuyệt đối **không** ghi Bearer token hoặc nội dung file):
```json
{"ts":"2026-11-18T10:30:00Z","ip":"127.0.0.1","user":"owner","tool":"repo_replace","repo":"smart-ai-router","path":"D:/Code/smart-ai-router/app/main.py","bytes":1284,"sha256_before":"...","sha256_after":"...","status":"ok","reason":null,"duration_ms":14.2}
```
- Từ `v0.6.0`, trường `user` ghi danh tính đã resolve từ Bearer token: `"owner"` (token `.env`), hoặc `id` của user trong `config.json`; `null` nếu sự kiện xảy ra trước khi resolve được danh tính.

---

## 6. Bug Fix Matrix (Khóa Cứng 12 Lỗi Thiết Kế Đã Audit)

| Mã | Vấn đề đã phát hiện | Giải pháp đặc tả trong code & test |
|---|---|---|
| `SAI-01` | `FastMCP` tự bật `allowed_hosts` chỉ cho loopback → `HTTP 421` qua Tailscale Funnel | Cấu hình tường minh `TransportSecuritySettings` gồm `nhn-lenovo.tail2f8d1e.ts.net[:*]` trong `app/main.py` |
| `SAI-02` | `tailscale funnel --set-path /mcp http://127.0.0.1:8931` thiếu `/mcp` gây `404` | Giữ hậu tố đích `http://127.0.0.1:8931/mcp` |
| `SAI-03` | `stateless_http=False, json_response=False` đòi `Mcp-Session-Id` gây `400` | Bắt buộc `stateless_http=True, json_response=True` trong `app/main.py` |
| `SAI-04` | Tên class/method sai (`MCPServer` / tham số `streamable_http_app`) | Dùng `FastMCP(..., streamable_http_path="/mcp").streamable_http_app()` |
| `SAI-05` | Bọc Starlette app mới ngoài `streamable_http_app()` làm mất `lifespan` | Gắn `BridgeAuthMiddleware` trực tiếp lên `app = mcp.streamable_http_app()` |
| `SAI-06` | Chạy `git`/`pytest` ở `D:/Code` chết vì không phải git repo | Bắt buộc tham số `repo` và kiểm tra qua `resolve_repo_root` |
| `SAI-07` | Ghi đè file thiếu `expected_sha256` | `repo_read` trả `sha256`, `repo_write`/`repo_replace` check `expected_sha256`, mọi tool ghi trả `new_sha256` |
| `SAI-08` | `repo_patch` đưa thẳng diff vào `git apply` | Parse & kiểm tra mọi path + cấm mode `120000` trong `diff_validator.py` |
| `SAI-09` | `repo_diff`/`repo_status` rò rỉ file nhạy cảm | Pathspecs loại trừ + lọc hậu kiểm output theo `deny_policy` |
| `SAI-10` | Lách deny list qua NTFS ADS `::$DATA`, 8.3 short name, trailing dot, `.git/hooks` | Chặn `\x00`, `:` sau ổ đĩa, trailing dot/space, `Path.resolve()`, cấm ghi `.git/**` |
| `SAI-11` | Đếm nhầm số tool (8/9 vs 10) | Khóa cứng đúng 18 tools ở `/healthz`, `app/main.py` `__all__` và `test_mcp_http_e2e.py` |
| `SAI-12` | Ghi nhầm phiên bản SDK là `"MCP 2.0.0"` | Chốt đúng `mcp==1.26.0` (protocol `2025-06-18`) |
| `SAI-13` | Dán cả dòng/nhiều dòng `.env` (hoặc copy thiếu ký tự) vào `/ui` + `/favicon.ico` + `loadAll()` song song gây tự khoá `127.0.0.1` (`429 ip_locked`) | Hỗ trợ trích dòng `MUSE_BRIDGE_TOKEN=` (cả nội dung nhiều dòng), miễn auth `GET /favicon.ico -> 204`, tuần tự `loadAll()`, chỉ nhúng `data-local-token` khi truy cập trực tiếp từ loopback `127.0.0.1`/`localhost` (tắt `ACAO: *` trên HTML `/` & `/ui`) và hiển thị nút `📋 Copy Token` |
| `SAI-14` | `repo_patch` trên Windows từ chối unified diff có context (`patch does not apply`) và đổi `LF` sang `CRLF` khi dùng `git apply` | Chuẩn hoá `\n` cuối diff, dùng `git -c core.autocrlf=false apply --ignore-space-change --recount --whitespace=nowarn`, khôi phục kiểu xuống dòng `CRLF`/`LF` gốc trước khi tính `new_sha256` |
| `SAI-16` | Chỉ sửa file skill MD nhưng prompt Copy trên UI vẫn cũ và đòi agent đọc file trong profile bridge | `renderAgentGuide()` nhúng hướng dẫn User/Profile ở cả 3 mode; `copyGuide()` chờ clipboard rồi báo kết quả. Test Node `test_ui_copy_prompt_includes_user_profile_guidance` chạy renderer/copy với fixture giả; không đổi endpoint/schema. |
| `SAI-15` | Raw alias gate không kiểm đích canonical và metadata vượt scope | Kiểm membership trên canonical root sâu nhất; pre-authorize đầu vào rg; lọc discovery/state/skill; tool có host-side effects chỉ admin. Hồi quy REST/MCP trong `tests/test_user_atoms.py`. |
| `SAI-18` | Windows NTFS nối `@profile//outside`, reserved device names (`CON`/`NUL`...), leading-space UNC, binary/submodule diff (`160000`) và thư mục con lồng nhạy cảm lọt `git add`/sandbox | Chặn drive-root escape trong `_join_profile_sub`, reserved names & control chars `< 32` trong `validate_raw_path`, chặn `120000`/`160000`/binary/escaped paths trong `diff_validator`, bổ sung `*.env.*`/`.npmrc`/`.pypirc`/`.netrc`/`*.jks`/`*.keystore` + `**/secrets/**` trong `deny_policy` (`test_audit_round1.py`). |
| `SAI-19` | `repo_delete` / `repo_move` có thể chạm thư mục cha chứa root/profile khác hoặc cây chứa `.git`/file nhạy cảm/symlink ngoài scope | Chặn `_is_within(root, resolved)` và quét nội bộ trước move/delete; `repo_restore` kiểm `[invalid_trash_name]` & `lstat()`/`_is_within` (`test_audit_round1.py`, `test_audit_round2.py`). |
| `SAI-20` | `bool("false") == True` trong Admin JSON body + DOM XSS `onclick="...('...')"` trên UI & attribute XSS trên userscript + Kill Switch quên `/ui` | `_parse_bool()` chặt chẽ trong `ui_routes.py`; gán `data-ip`/`data-path` trên `index.html` và `.value` trên `muse-bridge.user.js`; tắt cả `/mcp` & `/ui` trong `execute_kill_switch`, `Program.cs`, `tray.py`, `stop-and-revoke.cmd`. |
| `SAI-21` | `X-Forwarded-For` chưa validate IP, HTML `/` & `/ui` gắn CORS/PNA header, thiếu `Retry-After` khi 429 | Parse XFF bằng `ipaddress.ip_address()`, tắt CORS/PNA trên `_is_html_ui_path` (kể cả `OPTIONS`), gắn `Retry-After` cho HTTP `429`, short-circuit IP bị khoá trước tra token & cắt RAM `_prune_dict_window`. |
| `SAI-22` | Chrome Extension & Userscript chỉ nhận 9/18 tools; `Program.cs` thiếu `Mutex` đơn thực thể, hardcode `.env`/port & `cmd` hardcode `D:\Code\muse-bridge` | Mở rộng `TOOLS_RE`/`TOOL_ALIASES`/`PARAM_ALIASES` đủ **18 tools** + `start_line`/`end_line` + timeout/URL scheme guard; thêm `Local\MuseBridgeTray_SingleInstance` `Mutex`, `LoadPortFromConfig()`, `%~dp0` trên `.cmd`, mở rộng `REQUIRED_TOOLS` (18) & `code_touched` trong `check_atomic_arch.py`. |

---

## 7. Trạng Thái Kiểm Chứng Hạ Tầng (Đo 2026-11-22)

- **Test suite:** **`89/89 PASSED`** (`python -m pytest -v`, `32.15s`, `2026-11-22`), 0 skipped/errors, gồm 73 baseline + 11 test Vòng 1 (`tests/test_audit_round1.py`) + 5 test Vòng 2 (`tests/test_audit_round2.py`); `csc.exe` biên dịch `MuseBridgeTray.exe` exit 0; `node --check` 4/4 file JS client exit 0; xem chi tiết [`docs/AUDIT-REPORT-2026-11-22.md`](file:///d:/Code/muse-bridge/docs/AUDIT-REPORT-2026-11-22.md). *(Chưa chạy live browser Extension, live Tray GUI mới, hay Tailscale Funnel từ VM ngoài sau 2 vòng vá.)*
- **Local HTTP (`127.0.0.1:8931`):** `/healthz` (`200`, `v0.4.0`), `/mcp` (`initialize` `102.64 ms`, `tools/list` `26.27 ms`), `/ui` auto-login loopback (`data-local-token`, `Cache-Control: no-store`, không `ACAO: *`), chặn sandbox & brute-force ghi đủ vào `logs/calls.jsonl`.
- **Tailscale Funnel & Nghiệm thu ĐỦ 9/9 Tools từ Meta Muse VM (`https://nhn-lenovo.tail2f8d1e.ts.net/mcp`):**
  - `/` → `http://127.0.0.1:8788` giữ nguyên; `/ui` & `/mcp` → `127.0.0.1:8931` (REST `/ui/api/tools/repo_list` `5.3 ms`, OpenAPI `3.1.0` `200 OK`).
  - **Kết nối thực tế từ Meta Muse VM (`2026-11-18 14:10–14:26`, `logs/calls.jsonl` dòng 53–91):** **Đủ 9/9 tools `status="ok"`** (`repo_list` `0.29–3366.45 ms`, `repo_read` `2.49–52.63 ms`, `repo_grep` `984.51 ms`, `repo_status` `300.99 ms`, `repo_diff` `239.43 ms`, `repo_write` `65.54 ms`, `repo_replace` `29.24 ms`, `repo_patch` `282.27 ms`, `repo_test` `7741.0 ms` / pytest `4.10s` PASS 6/6) + chặn thành công `@muse-bridge/.env` (`[denied_path]`, `3.39 ms`) và `@smart-ai-router/providers.json` (`[denied_path]`, `1.84 ms`).
  - **Lưu ý vận hành Tunnel:** Lượt gọi đầu tiên khi Tailscale Funnel mới kết nối (cold-start) có thể timeout ở tầng tunnel; thử lại lần 2 chạy bình thường (~2s ở phía VM). Lỗi `repo_patch` với diff có context & `CRLF`/`LF` đã vá trong `SAI-14`.
- **Nghiệm thu thực tế Web Chat `chatgpt.com`, `gemini.google.com` & `claude.com` (`2026-11-18 16:13–17:36`, `logs/calls.jsonl` dòng 95–123):** Chrome Extension `browser-bridge/` (`v0.4.1` → `v0.4.6`) đạt mục tiêu trên cả **`chatgpt.com`** (`repo_list` `0.28–0.69 ms`, `repo_replace` `34.88 ms` chặn `sha256_mismatch` & `147.93 ms` OK, `repo_read` `15.3 ms`), **`gemini.google.com`** (**9 lệnh Auto-Run liên tiếp trong 61 giây**: `repo_list` `0.17–144.24 ms`, `repo_read` `2.92–10.05 ms`), và **`claude.com`** (`Auto-Run` `repo_list @profiles` `0.22 ms`, `repo_list` `11.17–197.84 ms`, `repo_read` `4.01–15.97 ms`, `repo_search`/`query` tự ánh xạ sang `repo_grep` `146.28 ms`, gửi bằng nút `↵` trong `findComposerBox`).
- **Chưa verify:** Chỉ còn các trang phụ (`aistudio.google.com`, `chat.deepseek.com`, `grok.com`) chưa bấm thử trực tiếp trên trình duyệt; đã khởi tạo Git repository + `pre-commit` hook.

---

## 8. Đặc Tả Web UI Quản Trị (`/ui`) & Admin API (`v0.2.1`)

- **Truy cập UI:** `GET /` (redirect sang `/ui`) và `GET /ui` nạp HTML từ `app/static/index.html` (Fresh Daylight UI, 4 tab điều hướng `connect`, `repos`, `logs`, `backups`), mở miễn phí khi tải trang HTML shell để truy cập từ `http://127.0.0.1:8931/ui`, Tailscale IP, hoặc Tailscale Funnel `https://<tailscale-domain>/ui`.
- **Bảo vệ Admin API:** Toàn bộ `/ui/api/*` và `/api/admin/*` đi qua `BridgeAuthMiddleware`, bắt buộc `Authorization: Bearer <MUSE_BRIDGE_TOKEN>` constant-time + brute-force lockout 60s sau 5 lỗi. Từ `v0.6.0`, các path Admin API (toàn bộ `/api/admin/**` và các path `/ui/api/*` liệt kê trong `ADMIN_API_PATHS` của `user_store.py`) **chỉ cho phép role `admin`** — role `user`/`guest` nhận HTTP `403` `{"error": "admin_required"}`; riêng `/ui/api/state` cho mọi role đã đăng nhập nhưng payload lọc theo role.
- **Endpoints Admin API:**
  - `GET /ui/api/state` (và `/api/admin/state`): Trả cấu hình (`version`, `tailscale_domain`, `allowed_hosts`, `read_roots`, `write_roots`, `denied_repos`, `rate_limit_per_minute`, `max_auth_failures`, `auth_lockout_seconds`, `max_backups`), thông tin Tailscale live (`detect_tailscale_info`), danh sách repo phát hiện (`discovered_repos`), KPI & IP đang bị khoá.
  - `POST /ui/api/domain`: Body `{"domain": str?, "auto_detect": bool?, "extra_hosts": list[str]?}` → cập nhật tên miền Tailscale mới, **cập nhật nóng** `mcp.settings.transport_security.allowed_hosts[:]` ngay trong RAM (không cần restart server), và lưu bền vững vào `config.json`.
  - `POST /ui/api/funnel`: Body `{"target": "mcp"|"ui", "enable": bool}` → bật/tắt `tailscale funnel --bg --set-path /<target> http://127.0.0.1:8931/<target>` (giữ nguyên `/` → `8788`).
  - `POST /ui/api/sandbox`: Cập nhật `read_roots`, `write_roots`, `denied_repos`, `rate_limit_per_minute`, `max_auth_failures`, `auth_lockout_seconds`, `max_backups` vào RAM + `config.json`.
  - `GET /ui/api/logs`: Truy vấn luồng `logs/calls.jsonl` qua `deque(maxlen)` (hỗ trợ `limit` `1–500` — HTTP 400 nếu sai kiểu, `status` gồm cả `error`/`failed`/`timeout`, `tool`, `search`) + KPI + danh sách IP đang bị khoá.
  - `POST /ui/api/unlock-ip`: Body `{"ip": str}` (`"*"` mở khoá tất cả).
  - `GET /ui/api/backups`: Liệt kê snapshot trong `logs/backups/` + đọc trước nội dung khi truyền `?preview=<name>` (tự phát hiện file nhị phân `is_binary=true` → trả placeholder an toàn `[binary_preview_disabled]`).
  - `POST /ui/api/backups/restore`: Body `{"backup_name": str, "target_path": str}` → khôi phục nguyên tử lossless raw bytes qua `sandbox.resolve_safe_path(..., mode="write")`.
  - `POST /ui/api/token/rotate`: Sinh token 32-byte hex mới, cập nhật `.env` nguyên tử (giữ nguyên các biến khác) + RAM + audit log.
  - `POST /ui/api/kill-switch`: Tắt Tailscale Funnel **cả `/mcp` lẫn `/ui`** (+ tuỳ chọn `_parse_bool(rotate_token)`).

---

## 9. Đặc Tả Multi-Profile Đích & Định Tuyến Agent (`v0.3.0`)

- **Cấu hình Profile:** Danh sách `profiles` trong `config.json` với schema `{id, name, path, mode ("ro"|"rw"|"rwd"), enabled (bool), is_default (bool), description}` và `default_profile`.
  - **3 cấp quyền (`MODE_LEVELS`):** `ro` = 0 (đọc), `rw` = 1 (đọc + ghi), `rwd` = 2 (đọc + ghi + xoá).
  - `_assert_profile_allows(profile, mode)` so cấp yêu cầu với cấp profile; thiếu cấp → `[outside_allowed_roots]`, riêng xoá → `[delete_not_allowed]`.
- **Self-Discovery cho Agent:** `repo_list` và `repo_status` luôn trả kèm `default_profile` và danh sách `profiles` đang bật (`enabled=True`). `repo_list(path="@profiles")` trả trực tiếp danh sách các profile đích đang hoạt động mà không duyệt đĩa.
- **Định tuyến linh hoạt:** `resolve_profile_or_path` hỗ trợ `@<id>/...`, `<id>:...`, `<id>/...`, đường dẫn tương đối (nối vào `default_profile`), hoặc đường dẫn tuyệt đối. `repo_status`/`repo_diff`/`repo_patch`/`repo_test` chấp nhận `repo="<id>"` hoặc `"default"`/`""`.
- **Pause / Resume tức thì:** Khi `enabled=False`, mọi tool truy cập vào profile đó bị chặn ngay với lỗi `profile_paused`.
- **Admin Endpoints bổ sung (`/ui/api/*` và `/api/admin/*`):**
  - `POST /ui/api/profiles`: Tạo mới hoặc cập nhật profile đích.
  - `POST /ui/api/profiles/toggle`: Đổi `enabled` (Tạm dừng/Tiếp tục), `mode` (`ro`/`rw`/`rwd`), hoặc `is_default`.
  - `POST /ui/api/profiles/delete`: Xoá profile đích khỏi danh sách.
  - `GET /ui/api/browse?path=...`: Duyệt ổ đĩa và thư mục trên máy phục vụ Folder Browser modal trên UI.

---

## 10. Đặc Tả Universal Multi-Agent Kit: REST, OpenAPI, `SKILL.md` & Chrome Bridge (`v0.4.0`)

- **CORS & Private Network Access (`app/auth.py` + `app/auth_atoms/token_and_rate.py`):**
  - Xử lý preflight `OPTIONS` cho API endpoint trả về `204 No Content` (không yêu cầu Bearer token) kèm `Access-Control-Allow-Origin: *` và `Access-Control-Allow-Private-Network: true`; riêng HTML shell UI (`/`, `/ui`, `/ui/`) **không** gắn CORS/PNA header kể cả `OPTIONS` (`_is_html_ui_path`).
  - Mọi HTTP response ngoài HTML shell đều đính kèm CORS/PNA; phản hồi `429` tự gắn header `Retry-After`.
  - Danh sách path công khai (không đòi Bearer token): `/healthz`, `/`, `/ui`, `/favicon.ico`, `/openapi.json`, `/ui/api/openapi.json`.
- **REST Tool Dispatcher & OpenAPI 3.1.0 (`app/admin_atoms/agent_kit_and_rest.py`):**
  - `POST /ui/api/tools` (alias `POST /api/tools`): nhận `{"tool": "<tên_tool>", "arguments": {...}}` (yêu cầu Bearer token). Hỗ trợ chuẩn hoá `_normalize_tool_and_args(tool_name, arguments)` cho đủ 18 tools & alias (kể cả `start_line`/`end_line` → `offset`/`limit` của `repo_read`, bọc chuỗi `path` thành list cho `repo_read_many`). Trả `(200, {"ok": True, "tool": ..., "result": ...})`, `(404, {"ok": False, "error": "Unknown tool: ..."})`, hoặc `(400|500, {"ok": False, "tool": ..., "error": "...", "error_code": "..."})`.
  - `POST /ui/api/tools/{tool_name}` (alias `POST /api/tools/{tool_name}`): nhận thẳng dict `arguments` (hoặc `{"arguments": {...}}`), chuẩn hoá alias và thực thi cùng pipeline với `/ui/api/tools`.
  - `GET /ui/api/openapi.json` (alias `GET /openapi.json`): trả về OpenAPI `3.1.0` schema (công khai để ChatGPT Custom GPT Actions / HTTP Agents nhập trực tiếp), gồm servers `https://<tailscale_domain>/ui/api` (bỏ qua nếu rỗng) và `http://<host>:<port>/ui/api`, `BearerAuth`, mô tả responses `200`/`400`/`401`/`403`/`429` và endpoint `/tools` + `/tools/{tool_name}` cho đủ 18 tools; không tiết lộ profile live qua schema công khai.
  - `GET /ui/api/skill.md` (alias `GET /api/admin/skill.md`, yêu cầu Bearer token): đọc `docs/AGENT-SKILL.md` và chèn bảng trạng thái live (`tailscale_domain`, `default_profile`, `@profiles` đang bật), hỗ trợ `?format=json` trả `{"filename": "SKILL.md", "content": ...}`.
  - **Prompt UI một nguồn (2026-11-21, thay thế bản hardcode JS):** nguồn duy nhất là `docs/AGENT-SKILL.md`. Atom mới `app/admin_atoms/prompt_builder.py::build_agent_prompt(mode)` tái dùng `build_agent_skill_markdown()` (kèm trạng thái live lọc theo scope caller), tách `base`/`live` bằng marker `## Trạng Thái Live Trên Máy Hiện Tại`, rồi trích 3 đoạn bằng tiêu đề: intro (đến trước `## ⭐`), Mục 0 (`## 0. Giao Thức` → `## 1. Xác Định`), Mục 1 (`## 1. Xác Định` → `## 2. Quy Trình`); thiếu marker → fail-open trả toàn bộ base (không bao giờ prompt cụt). Ghép thêm khối kết nối ngắn theo `mode` (`gemini|mcp|openapi`, kèm domain live); mode lạ → `400 [invalid_prompt_mode]`. Endpoint `GET /ui/api/prompt?mode=` (Bearer, mọi role, profile role-aware; **không** nằm trong `ADMIN_API_PATHS`). `renderAgentGuide()` trong `app/static/index.html` chỉ fetch endpoint + cache theo mode + fallback thông báo dùng "Copy SKILL.md (Live)"; **cấm** chứa text hướng dẫn hardcode (test hồi quy khẳng định chuỗi onboarding không còn trong HTML). Sửa nội dung prompt chỉ cần sửa `docs/AGENT-SKILL.md` + reload `/ui`, không restart bridge.
  - **Hợp đồng hướng dẫn hội thoại (2026-11-21, docs-only):** `docs/AGENT-SKILL.md` Mục 0/Kịch bản 3 là nguồn hướng dẫn agent dẫn chính người dùng tạo Profile/User, liên kết từ `AGENT-GUIDE.md` và `HUMAN-GUIDE.md`. Phân biệt profile đích/user/membership; mặc định admin tự thao tác UI, tạo profile có thư mục tồn tại trước khi gán ID cho user, cảnh báo user scope rỗng bao gồm profile thêm sau. Không yêu cầu token trong chat hay giả lập Admin API thành tool `bridge-call`. Chỉ xác minh bằng kết nối user được cấp (`repo_list("@profiles")`, thêm state nếu có HTTP); không đọc/ghi/Git/pytest chỉ để kiểm onboarding. Luồng hội thoại chưa nghiệm thu UI/connector thật; không thêm endpoint hay đổi schema runtime.
  - **Prompt copy/paste trên UI (2026-11-21):** `renderAgentGuide()` trong `app/static/index.html` phải nhúng hướng dẫn User/Profile tự đủ vào textarea `agentGuide` cho cả Web Chat/MCP/REST. `copyGuide()` copy đúng `.value`, chờ Clipboard API thành công mới báo đã copy; lỗi thì báo rõ và cho người dùng chọn/copy tay. Không phụ thuộc đính kèm MD; dùng chung các bước làm rõ nhu cầu → admin tạo đích có sẵn → tạo/gán user bằng ID → tự cấu hình credential → kiểm scope bằng kết nối mới. Không tự Git/pytest hoặc đọc file skill trong profile cài bridge. Không thêm endpoint/schema.
  - `GET /ui/api/userscript.user.js` (alias `GET /api/admin/userscript.user.js`, yêu cầu Bearer token): xuất Tampermonkey Userscript (`GM_xmlhttpRequest` vượt CSP) cho `gemini.google.com`, `aistudio.google.com`, `chatgpt.com`, `claude.ai`, `claude.com`, `chat.deepseek.com`, `grok.com`.
- **Chrome Extension MV3 (`d:\Code\muse-bridge\browser-bridge\`) & Giao thức `bridge-call`:**
  - Giao thức khối lệnh dành cho web chat không có MCP/HTTP outbound: Agent xuất khối ```` ```bridge-call {"tool": "...", "arguments": {...}} ``` ````.
  - `background.js` (Service Worker) kiểm tra `validateBridgeUrl` (`http:`/`https:`), chạy `fetchWithTimeout` (`AbortController`), và parse phản hồi qua `parseJsonSafe`; `content.js` & `muse-bridge.user.js` (`v0.6.2`) hỗ trợ đủ **18 tools** + aliases + `start_line`/`end_line` cho `repo_read`, bọc chuỗi `path` cho `repo_read_many`, khoá nút chống double-click, gán `.value` an toàn trên panel userscript (`ontimeout`/`onabort`), chuẩn hoá smart quotes/zero-width, khôi phục backtick inline `<code>`, tự escape control chars & regex single-backslash không hợp lệ trong JSON (như `\[`, `\]`, `\s`), theo dõi `isAiStreaming()` trước khi gắn `.mb-call-bar[data-mb-key]`, tự cuộn `scrollChatToBottom()` loại trừ `isInLeftSidebar()`, hỗ trợ DOM selectors của Claude, định danh lượt `turn:a<N>:u<M>`, và dùng `tryClickSend(composerEl)` cô lập trong `findComposerBox(composerEl)`.

---

## 12. Đặc Tả Auth Multi-User & Guest (`v0.6.0`)

### 12.1. Mô hình danh tính & lưu trữ token

- **Nguồn danh tính:** `BridgeAuthMiddleware` resolve Bearer token theo thứ tự:
  1. Khớp `MUSE_BRIDGE_TOKEN` trong `.env` (constant-time) → danh tính ngầm định `{"id": "owner", "name": "Owner", "role": "admin", "allowed_profiles": [], "rate_limit_per_minute": null}`. Token `.env` **không đổi**, tương thích ngược 100%.
  2. Khớp `token` của một user trong mảng `users` của `config.json` (so từng user bằng `hmac.compare_digest`) → dùng user đó. Không khớp gì → `401 auth_failed`.
- **Schema user trong `config.json`:**
  ```json
  {
    "id": "guest-review",
    "name": "Guest review code",
    "role": "guest",
    "token": "mb_g_<32_hex>",
    "allowed_profiles": ["smart-ai-router"],
    "rate_limit_per_minute": null,
    "expires_at": null,
    "enabled": true,
    "created_at": "2026-11-20T09:00:00Z"
  }
  ```
- **Token plaintext (quyết định thiết kế của owner, 2026-11-20):** token user lưu **dạng gốc** trong `config.json` để owner xem lại bất cứ lúc nào qua tab 👥 trên `/ui` (không dùng cơ chế "hiện 1 lần"). Điều kiện bảo mật bắt buộc đi kèm: `config.json` được thêm vào `_DENIED_FILE_PATTERNS` & `_GIT_EXCLUDE_PATTERNS` của `deny_policy.py` — **chặn đọc/ghi file trực tiếp qua sandbox** (`[denied_path]`), tránh (a) agent đọc chéo token của user khác, (b) agent ghi đè `read_roots`/`write_roots` chờ server restart để leo thang. Owner vẫn đọc/sửa file trực tiếp bằng editor; Admin API server-side vẫn đọc/ghi config bình thường (không đi qua sandbox resolve).
- **Giới hạn đã biết:** admin dùng Git/pytest có quyền của tài khoản server, không bị cách ly OS; không coi deny list là biện pháp kiểm soát code do admin thực thi. File ghi bởi user phải review trước khi admin chạy. Plaintext trong file = ai đọc được ổ đĩa máy là đọc được token. Mô hình tin cậy: máy cá nhân, owner = người quản trị. Nếu sau này triển khai trên máy không thuộc sở hữu owner → nâng cấp lên lưu sha256(token).
- **Tạo token mới:** `mb_<r>_<secrets.token_hex(16)>` với `<r>` = `g` (guest) / `u` (user). Không tạo user role `admin` qua API — admin duy nhất là token `.env`.
- **Chỉ role `admin` được tạo user.** `allowed_profiles` rỗng `[]` = được mọi profile (chỉ áp dụng cho role `user`; guest bắt buộc khai báo ít nhất 1 profile).

### 12.2. Ma trận quyền theo role

| Role | Tools | Admin API | Profile | Rate limit mặc định |
|---|---|---|---|---|
| `admin` (owner) | đủ 18 tool, mọi cấp quyền profile | ✅ toàn bộ | mọi profile | `rate_limit_per_minute` toàn cục (config.json) |
| `user` | 5 tool đọc của guest + `repo_write`, `repo_replace`, `repo_write_many`, `repo_write_binary` (ghi cần RW/RWD) | ❌ `403 admin_required` | mọi profile enabled, hoặc chỉ `allowed_profiles` nếu khai báo | riêng từng user (`rate_limit_per_minute` user, null = dùng toàn cục) |
| `guest` | **5 tool đọc:** `repo_list`, `repo_read`, `repo_grep`, `repo_read_many`, `repo_read_binary` | ❌ `403 admin_required` | **chỉ `allowed_profiles`** (bắt buộc khai báo) | riêng từng user, gợi ý đặt thấp hơn (vd 30/phút) |

### 12.3. Điểm thực thi (khớp Rules A1–A6)

- **`app/auth_atoms/user_store.py`:** `assert_tool_allowed(user, tool)` chỉ kiểm role; `profile_allowed(user, profile_id)` kiểm membership theo ID cấu hình. Admin hoặc lời gọi nội bộ không có identity giữ quyền cũ; guest không có allowlist không có quyền profile nào. REST trả `400` kèm `[tool_denied_for_role]` với tool ngoài ma trận; MCP trả tool error. Git, pytest, patch, move/delete/restore chỉ admin: không có cách ly tiến trình theo profile.
- **`app/sandbox_atoms/ntfs_and_roots.py`:** `resolve_safe_path` kiểm caller sau `Path.resolve()`, trước I/O đọc/ghi. Profile lồng nhau chọn root sâu nhất; nếu nhiều profile trùng root thì tất cả phải cho phép. Non-admin cần một profile đã cấp, đang bật, đúng mode; đích ngoài profile trả `[profile_not_allowed]`. Chặn truy cập thư mục log, ghi vào thư mục cài bridge và sử dụng file nhiều hard link qua token non-admin (`[denied_path]`). `list_profiles()` lọc theo caller (không trả đường dẫn cấu hình cho non-admin); `visible_default_profile()` chỉ trả ID mặc định nếu caller nhìn thấy, ngược lại `null`. `GET /ui/api/state` không chuẩn hóa hoặc ghi cấu hình khi caller non-admin. OpenAPI công khai không chứa danh sách profile live; skill tải có token chỉ hiện profiles được cấp.
- **`app/auth_atoms/token_and_rate.py`:** thêm `resolve_token_identity(auth_header) -> dict` trả `{"ok": bool, "reason": str|None, "user": dict|None}` (owner qua token `.env` hoặc user qua `find_user_by_token` + `assert_user_active`); `verify_bearer_token` giữ nguyên chữ ký để tương thích test cũ, triển khai lại bằng `resolve_token_identity(...)["ok"]`; `check_rate_limit` thêm tham số `limit: int | None = None` (override theo user).
- **`app/auth.py`:** ContextVar mới `CURRENT_USER: ContextVar[dict]` (đặt sau khi auth OK, reset trong `finally`); middleware dùng `resolve_token_identity`, gate Admin API qua `is_admin_api_path` (403 `admin_required`), rate limit theo `user["id"]` với limit riêng, ghi `log_auth_event` kèm `user`.
- **`app/auth_atoms/audit_logger.py`:** `log_tool_call`/`log_auth_event` thêm tham số `user: str | None = None`, ghi trường `"user"` (fallback đọc `CURRENT_USER` qua `app.auth`).
- **18 tool atoms:** tool kiểm `ag.assert_tool_allowed(user, tool)` trước khi resolve sandbox; `repo_read_many` kiểm từng phần tử qua `repo_read`; log `status="denied"` với `reason` tương ứng khi bị từ chối.
- **`app/config.py`:** field mới `users: list[dict[str, Any]] = field(default_factory=list)`; `save_settings_to_disk` (sandbox_and_backups) ghi thêm `"users"`.

### 12.4. Admin API Quản lý user (`users_admin.py`, role `admin`)

- `GET /ui/api/users` (alias `/api/admin/users`): trả `{"users": [...đủ trường kể cả token...], "count"}`.
- `POST /ui/api/users` (alias `/api/admin/users`), body `{"action": "...", ...}`:
  - `create`: `{name, role ("guest"|"user"), allowed_profiles?, expires_at?, rate_limit_per_minute?}` → sinh id slug + token, trả về user mới **kèm token**.
  - `rotate`: `{id}` → token mới cho user đó.
  - `update`: `{id, name?, allowed_profiles?, expires_at?, rate_limit_per_minute?, enabled?}` → sửa thuộc tính.
  - `delete`: `{id}` → xoá user.
- Mọi thao tác lưu ngay vào `config.json` qua `save_settings_to_disk` + audit log `tool="admin_users"`.
- Lỗi: `[invalid_user]`, `[duplicate_user]`, `[user_not_found]`, `[admin_required]` (middleware).

### 12.5. Web UI & `/ui/api/state` theo role

- `GET /ui/api/state` thêm `{"role", "is_admin"}`; với role != `admin`, payload chỉ còn `{"version", "role", "is_admin": false, "profiles": [profile trong allowed_profiles, chỉ metadata không path đĩa]}`.
- Tab mới **👥 Người dùng & Token** (ẩn khi `is_admin=false`): bảng user (name, role badge, token có nút 👁 hiện/ẩn + 📋 copy, profiles, expiry, enabled), form tạo user (chọn role, profiles, hạn, rate limit), nút rotate/pause/delete từng dòng. **Chưa có nút sửa membership/hạn dùng/rate của user đã tạo**; các thay đổi đó dùng Admin API `action="update"` (§12.4), không hướng dẫn nút UI không tồn tại. Update trả user kèm token, client/hướng dẫn phải lọc bỏ token khi báo cáo; ví dụ PowerShell cục bộ nằm ở `docs/HUMAN-GUIDE.md` §7.2.
- Đăng nhập `/ui` bằng token guest/user: chỉ thấy tab `🎯 Đích` (chỉ đọc, profile lọc theo allowlist) + banner quyền; các tab admin ẩn; `data-local-token` trên loopback vẫn chỉ nhúng khi role `admin`.

### 12.6. Hoàn thiện trust boundary trước publish (2026-11-21)

- Resolve canonical không strict và kiểm scope trước lỗi tồn tại file; khi cần tồn tại, strict resolve và kiểm scope lại. Non-admin grep dùng danh sách file đã resolve/authorize trước khi gọi rg, tối đa tổng argument 24.000 ký tự; vượt trả `[search_scope_too_large]`, không mở rộng scope. Không trả stderr thô cho non-admin. `save_settings_to_disk` giữ `logs_dir` để bảo vệ runtime storage không đổi sau restart.

# Báo Cáo Code Review & Security Audit 2 Vòng — `muse-bridge` (`v0.6.2`)

> **Ngày thực hiện & đo đạc:** `2026-11-22`
> **Phạm vi:** Toàn bộ backend Python (`server.py`, 4 Facades, 24 Atoms), Web UI (`app/static/index.html`), Chrome Extension (`browser-bridge/`), Tampermonkey Userscript (`app/static/muse-bridge.user.js`), System Tray (`src_tray/Program.cs`, `tray.py`), scripts vận hành (`*.cmd`, `scripts/check_atomic_arch.py`), và bộ test (`tests/`).
> **Phương pháp:** Review tĩnh + Security Audit (skill `code-review-ai-ai-review`) 2 vòng liên tiếp, mỗi vòng xác định **20 lỗi (Bugs)** + **20 cải tiến (Improvements)**, thực hiện TDD RED → Fix → GREEN, và kiểm chứng bằng `check_atomic_arch.py`, `csc.exe`, `node --check`, `pytest`.

---

## 1. Tóm Tắt Điều Hành & Số Liệu Kiểm Chứng

| Mốc | Lệnh kiểm chứng (tại `d:\Code\muse-bridge`) | Kết quả thực đo | Ghi chú |
|---|---|---|---|
| **Baseline (trước audit)** | `python -m pytest -q` | **73 passed** (`25.65s`, 0 skipped) | 8 file test ban đầu |
| **Vòng 1 — TDD RED** | `python -m pytest tests/test_audit_round1.py -q` | **11 failed** (`6.77s`) | Đúng 11 test mới đỏ trước khi vá |
| **Vòng 1 — GREEN** | `python scripts/check_atomic_arch.py --strict-code && python -m pytest -q` | **84 passed** (`25.33s`, 0 failed/skipped) | `ATOMIC_ARCHITECTURE_GUARD_OK` |
| **Vòng 2 — TDD RED** | `python -m pytest tests/test_audit_round2.py -q` | **5 failed** (`5.78s`) | Đúng 5 test mới đỏ trước khi vá |
| **Vòng 2 — Tray Win32 Build** | `csc.exe /target:winexe ... src_tray\Program.cs src_tray\Version.g.cs` | **Exit code `0`** → `MuseBridgeTray.exe` | Biên dịch sạch bằng .NET Framework v4.0.30319 |
| **Vòng 2 — JS Syntax** | `node --check` cho 4 file `.js` client | **Exit code `0`** (4/4) | `content.js`, `background.js`, `popup.js`, `muse-bridge.user.js` |
| **Vòng 2 — GREEN** | `python -m pytest -v` | **89 passed** (`32.15s`, 0 failed/skipped) | Thêm 16 test mới tổng cộng (73 → 89) |

### Lệnh tái kiểm chứng copy-paste (tại `d:\Code\muse-bridge`)

```powershell
python d:\Code\muse-bridge\scripts\sync_repo_rules.py --check
python d:\Code\muse-bridge\scripts\check_atomic_arch.py --strict-code --require-docs-touched
python -m pytest -v
```

---

## 2. Điều Đã Nói SAI → Số Đúng (Phát Hiện Khi Audit)

| Mã phát hiện | Điều đã ghi / hiểu SAI trước audit | Số đúng / Hành vi đúng (`2026-11-22`) | File liên quan |
|---|---|---|---|
| **AUDIT-SAI-01** | Tưởng Chrome Extension & Userscript đã hỗ trợ đủ 18 tools vì `manifest` ghi `v0.6.1` | Trước Vòng 2, `TOOLS_RE` và `TOOL_ALIASES` trong `content.js` & `muse-bridge.user.js` mới hỗ trợ **9 tools** (thiếu 9 tools từ v0.4.2–v0.5.0). Đã mở rộng đủ **18 tools** + `start_line`/`end_line` cho `repo_read`. | `d:\Code\muse-bridge\browser-bridge\content.js`, `d:\Code\muse-bridge\app\static\muse-bridge.user.js` |
| **AUDIT-SAI-02** | Tưởng `scripts/check_atomic_arch.py` kiểm toàn bộ 18 MCP tools và mọi thay đổi code | `REQUIRED_TOOLS` trước Vòng 2 chỉ liệt kê **9 tools** và `code_touched` bỏ sót `tray.py`, `browser-bridge/`, `src_tray/`. Đã mở rộng đủ **18 tools** và 3 vùng code client/tray. | `d:\Code\muse-bridge\scripts\check_atomic_arch.py` |
| **AUDIT-SAI-03** | Tưởng Kill Switch tắt hết Tailscale Funnel | `execute_kill_switch`, `Program.cs`, `tray.py`, và `stop-and-revoke.cmd` trước audit chỉ tắt `/mcp` và bỏ quên `/ui`. Đã vá để tắt **cả `/mcp` và `/ui`**. | `d:\Code\muse-bridge\app\admin_atoms\domain_and_funnel.py`, `d:\Code\muse-bridge\src_tray\Program.cs`, `d:\Code\muse-bridge\tray.py`, `d:\Code\muse-bridge\stop-and-revoke.cmd` |
| **AUDIT-SAI-04** | Tưởng `bool(body.get("enable"))` trong Admin API nhận đúng `"false"` | Trong Python `bool("false") == True`. Đã thêm `_parse_bool()` chặt chẽ trong `ui_routes.py` cho `/ui/api/domain`, `/ui/api/funnel`, `/ui/api/kill-switch`. | `d:\Code\muse-bridge\app\admin_atoms\ui_routes.py` |
| **AUDIT-SAI-05** | `SPEC.md` §1 vẫn vẽ sơ đồ `/healthz` trả `"version":"0.1.0","tools":10`, `AGENTS.md` §1 ghi `VERSION = "0.1.0"` | Runtime thực tế từ `app/config.py` & `app/main.py` là `VERSION = "0.6.1"` và `tools = 18` (trích từ `_REGISTERED_TOOLS`). Đã đồng bộ trong đợt cập nhật docs. | `d:\Code\muse-bridge\SPEC.md`, `d:\Code\muse-bridge\AGENTS.md`, `d:\Code\muse-bridge\app\main.py` |

---

## 3. Vòng 1 Audit: 20 Bugs Đã Vá & 20 Cải Tiến

Tất cả 11 test hồi quy Vòng 1 nằm trong `d:\Code\muse-bridge\tests\test_audit_round1.py` (`84 passed` sau Vòng 1; tiếp tục `89 passed` sau Vòng 2).

### 3.1. Vòng 1 — 20 Bugs Đã Phát Hiện & Vá

| # | Mức | File Atom & Hàm | Lỗi (Root Cause) | Cách vá & Kiểm chứng (`test_audit_round1.py`) |
|---|---|---|---|---|
| **R1-B01** | High | `d:\Code\muse-bridge\app\sandbox_atoms\ntfs_and_roots.py` (`_join_profile_sub`) | Nối `@demo//outside` hoặc `@demo/C:/Windows` qua `Path(base) / sub` trên Windows làm rơi base path, thoát ra ổ đĩa gốc | Viết `_join_profile_sub` chặn `sub` bắt đầu bằng `/` hoặc drive letter `[A-Za-z]:` (`test_r1_ntfs_blocks_...`) |
| **R1-B02** | High | `d:\Code\muse-bridge\app\sandbox_atoms\ntfs_and_roots.py` (`validate_raw_path`) | Cho phép Windows reserved device names (`CON`, `NUL`, `AUX`, `COM1–9`, `LPT1–9`), control chars `< 32`, và UNC có khoảng trắng đầu (` //host/share`) | Thêm `_RESERVED_WIN_NAMES`, kiểm `ord(ch) < 32`, và `raw_path.lstrip()` trước khi kiểm `\\` / `//` (`test_r1_ntfs_blocks_...`) |
| **R1-B03** | Medium | `d:\Code\muse-bridge\app\sandbox_atoms\ntfs_and_roots.py` (`resolve_repo_root`) | Kiểm tra tồn tại đĩa trước scope trong một số nhánh có thể tạo existence oracle; không chặn rõ ràng default profile rỗng | Chuẩn hoá kiểm `_assert_profile_scope` trước I/O & xử lý fallback profile mặc định rỗng (`test_r1_ntfs_blocks_...`) |
| **R1-B04** | High | `d:\Code\muse-bridge\app\sandbox_atoms\diff_validator.py` (`extract_diff_paths`, `validate_unified_diff`) | Không chặn mode `160000` (submodule) / `GIT binary patch` / `Binary files ... differ`; không từ chối đường dẫn C-escaped (`"..."`, `\`) có thể giấu ký tự thoát sandbox | Chặn `120000`/`160000`, binary patch, đường dẫn C-escaped/quote; đồng thời tách sạch `\t<timestamp>` hợp lệ (`test_r1_diff_validator_...`) |
| **R1-B05** | High | `d:\Code\muse-bridge\app\sandbox_atoms\deny_policy.py` (`build_git_exclude_pathspecs`) | Thiếu nhiều mẫu nhạy cảm (`*.env.*`, `.npmrc`, `.pypirc`, `.netrc`, `*.jks`, `*.keystore`); `build_git_exclude_pathspecs` thiếu mẫu thư mục lồng `**/secrets/**`, `**/credentials/**`, `**/.zcode/**` | Thống nhất `_GIT_EXCLUDE_PATTERNS` từ `_DENIED_FILE_PATTERNS` + dir segments dạng `**/<dir>/**` (`test_r1_deny_policy_...`) |
| **R1-B06** | High | `d:\Code\muse-bridge\app\auth_atoms\token_and_rate.py` (`extract_client_ip`) | Tin `X-Forwarded-For` dạng chuỗi bất kỳ từ loopback mà không kiểm parse IP hợp lệ (có thể bơm chuỗi rác giả IP vào audit/lockout) | Bắt buộc parse qua `ipaddress.ip_address()`, bỏ qua nếu parse lỗi (`test_r1_auth_xff_...`) |
| **R1-B07** | High | `d:\Code\muse-bridge\app\auth_atoms\token_and_rate.py` & `d:\Code\muse-bridge\app\auth.py` | Gắn `Access-Control-Allow-Origin: *` và `Access-Control-Allow-Private-Network: true` lên cả HTML UI (`/`, `/ui`, `/ui/`, gồm `OPTIONS`) | Thêm `_is_html_ui_path` + `send_cors_preflight(send, path)` để tắt CORS/PNA trên HTML shell UI (`test_r1_auth_xff_...`) |
| **R1-B08** | Medium | `d:\Code\muse-bridge\app\auth_atoms\token_and_rate.py` (`authorize_request`) | Không loại trừ vòng lặp brute-force token trước khi tra cứu danh sách user với IP remote đang bị khoá | Short-circuit kiểm tra `not is_loopback and guard.is_ip_locked(ip)` trước `resolve_token_identity` (`test_r1_auth_xff_...`) |
| **R1-B09** | High | `d:\Code\muse-bridge\app\auth_atoms\user_store.py` (`normalize_users`) & `users_admin.py` | Role lạ trong `config.json` không fail-closed về `"guest"`; có thể tạo/nhầm `id == "owner"`; `rate_limit_per_minute` nhận `bool` hoặc `<= 0` / `> 5000`; `_persist` không đồng bộ `cfg.users` về `auth_guard` & `sandbox` | Fail-closed role lạ → `"guest"`, cấm `uid == "owner"`, `_parse_rate` chặt, đồng bộ `cfg.users` trong `_persist` (`test_r1_user_store_...`) |
| **R1-B10** | Critical | `d:\Code\muse-bridge\app\tool_atoms\delete_tools.py` & `move_tools.py` | Cho phép xoá/di chuyển thư mục cha chứa một `read_root`/`write_root`/`denied_repo`/profile khác, hoặc thư mục chứa `.git`, file nhạy cảm trong deny list, hay symlink trỏ ra ngoài | Kiểm `_is_within(root, resolved)` với mọi root/profile/denied_repo và quét nội bộ cây thư mục trước khi cho move/delete (`test_r1_delete_and_move_...`) |
| **R1-B11** | High | `d:\Code\muse-bridge\app\tool_atoms\git_write_tools.py` (`repo_commit`) | Stage thư mục con kèm `paths` bỏ qua pathspec loại trừ deny list (lọt `.env` trong subdir); `git reset HEAD` lỗi khi repo chưa có commit đầu tiên (unborn HEAD) | Truyền `*specs` loại trừ deny list khi `safe_paths` được truyền; kiểm unborn HEAD để dùng `git rm --cached` khi chưa có HEAD (`test_r1_git_commit_...`) |
| **R1-B12** | Medium | `d:\Code\muse-bridge\app\tool_atoms\git_read_tools.py` (`repo_diff`, `repo_status`) | `raw_diff.split("diff --git ")` tách sai nếu nội dung code chứa chuỗi `"diff --git "`; `repo_status` không dùng `visible_default_profile()` theo caller scope | Dùng `re.split(r"(?m)^(?=diff --git )", raw_diff)` và `visible_default_profile()` (`test_r1_repo_diff_...`) |
| **R1-B13** | Medium | `d:\Code\muse-bridge\app\tool_atoms\read_fs_tools.py` (`repo_read`, `repo_list`) | Bỏ lọc `.git` theo chữ hoa/thường (`GIT`); đọc file không giới hạn kích thước trước khi đọc bytes; nguy cơ TOCTOU khi stat rồi mới đọc | Lọc `.git` không phân biệt hoa thường, giới hạn 20 MB (`[file_too_large]`), đọc `read_bytes()` một lần (`test_r1_read_fs_grep_...`) |
| **R1-B14** | Medium | `d:\Code\muse-bridge\app\tool_atoms\write_tools.py` (`repo_patch`) | Chụp backup snapshot trước `git apply --check`, để lại backup rác khi patch không hợp lệ; norm CRLF không ghi atomic | Chuyển `create_backup_snapshot` xuống **sau** `git apply --check`; dùng `_atomic_write_bytes` (`test_r1_read_fs_grep_...`) |
| **R1-B15** | Medium | `d:\Code\muse-bridge\app\tool_atoms\batch_tools.py` (`repo_write_many`) | Không kiểm trùng đường dẫn trong cùng một lô (dẫn tới check SHA ban đầu pass cả hai rồi mục sau đè mục trước) | Từ chối danh sách có 2 mục trỏ cùng đường dẫn canonical; ghi audit lỗi nguyên tử (`test_r1_read_fs_grep_...`) |
| **R1-B16** | Medium | `d:\Code\muse-bridge\app\admin_atoms\agent_kit_and_rest.py` & `prompt_builder.py` | OpenAPI schema thiếu `items` cho `list[dict]`; `servers` bị sai URL khi `tailscale_domain` rỗng; `prompt_builder` không bóc frontmatter có BOM UTF-8 hoặc CRLF | Sửa `_json_type_for_annotation` (`{"type":"array","items":{"type":"object"}}`), fallback HTTP khi domain rỗng, strip BOM+CRLF frontmatter (`test_r1_rest_aliases_...`) |
| **R1-B17** | High | `d:\Code\muse-bridge\app\admin_atoms\domain_and_funnel.py` (`execute_kill_switch`) | Kill switch chỉ tắt Funnel `/mcp`, để hở Funnel `/ui` ra internet | Tắt cả `/mcp` và `/ui`; kiểm `OSError`/`TimeoutExpired` trong `control_funnel` (`test_r1_binary_backup_restore_...`) |
| **R1-B18** | High | `d:\Code\muse-bridge\app\admin_atoms\sandbox_and_backups.py` (`restore_backup_file`, `save_settings_to_disk`) | `restore_backup_file` đọc/ghi qua text mất dữ liệu file nhị phân/line endings; `save_settings_to_disk` không khoá lock dễ race khi lưu config; `backup_name` thiếu kiểm ký tự đường dẫn chặt | Dùng `_CONFIG_SAVE_LOCK` + atomic replace cho config; `_validate_backup_filename` + ghi raw binary lossless (`test_r1_binary_backup_restore_...`) |
| **R1-B19** | High | `d:\Code\muse-bridge\app\admin_atoms\ui_routes.py` (`_is_direct_loopback`) | Kiểm tra loopback host bỏ sót IPv6 `[::1]`; thiếu kiểm tra header `forwarded` / `x-real-ip` từ reverse proxy trước khi cấp `data-local-token` | Dùng `urlparse` hỗ trợ `[::1]` và kiểm thêm `forwarded` / `x-real-ip` (`test_r1_binary_backup_restore_...`) |
| **R1-B20** | High | `d:\Code\muse-bridge\app\static\index.html` (`unlockIp`, `browsePath`) | Nội suy trực tiếp `ip` và `path` vào chuỗi `onclick="...('${...}')"` tạo nguy cơ DOM XSS khi tên thư mục hoặc chuỗi có dấu nháy/HTML | Chuyển sang `data-ip` / `data-path` + đọc attribute từ `this.dataset` (`test_r1_binary_backup_restore_...`) |

### 3.2. Vòng 1 — 20 Cải Tiến Đã Triển Khai

1. **`atomic_io_and_backup.py`:** Retry 3 lần (25ms) khi `os.replace` dính `PermissionError` (AV/indexer Windows giữ file lock thoáng qua).
2. **`atomic_io_and_backup.py`:** Chống race `FileNotFoundError` trong `prune_backups`.
3. **`ntfs_and_roots.py`:** Bảo vệ malformed profile path với `(OSError, ValueError)` thay vì văng traceback chưa kiểm soát.
4. **`token_and_rate.py`:** Thêm `_prune_dict_window` dọn khóa cũ khi `_failures`, `_lockouts`, `_rate_hits` vượt 256 IP/user, chống phình RAM dài hạn.
5. **`search_tools.py`:** Loại trừ skip dirs không phân biệt hoa thường; ghi audit khi `targets` đã lọc scope rỗng.
6. **`search_tools.py`:** Truyền `--max-count (limit + 1)` xuống `rg` để dừng sớm và bắt `OSError` trả `[rg_error]`.
7. **`git_read_tools.py` & `write_tools.py` & `git_write_tools.py`:** Dùng `_clean_git_env()` + `-c core.quotepath=false` và ghi audit `TimeoutExpired`/`OSError`.
8. **`read_fs_tools.py`:** Thêm `_parse_int` cho `offset`/`limit` và bắt `OSError` an toàn khi `stat`/sort entry.
9. **`batch_tools.py`:** Áp ngân sách 56 KB tính theo **UTF-8 bytes** thực tế trong `repo_read_many` thay vì chỉ đếm `len(str)`.
10. **`exec_tools.py`:** Mở rộng từ khoá secret env cần xoá (`ACCESS`, `AUTH`, `CREDENTIAL`, `PASS`, `COOKIE`...), validate `paths`/`timeout_s`, giết cây tiến trình khi có exception bất ngờ.
11. **`exec_tools.py`:** Cắt output dạng **head + tail** để không làm mất dòng tóm tắt `N passed / M failed` cuối log `pytest`.
12. **`delete_tools.py`:** Tái sử dụng `sb.compute_file_meta` thay vì tự tính lặp SHA-256 & đếm kích thước.
13. **`agent_kit_and_rest.py`:** Tự động ánh xạ alias `start_line` → `offset` và tính `limit` từ `end_line` khi gọi `repo_read` qua REST.
14. **`domain_and_funnel.py`:** Kiểm tra từng dòng theo port (`:8931` / `/mcp` / `/ui`) trong `detect_tailscale_info`, đồng bộ khoá nguyên tử khi xoay token `.env`.
15. **`sandbox_and_backups.py`:** Chuẩn hoá so sánh path không phân biệt hoa thường `_is_rel_ci` trong `list_discovered_repos` và dùng `validate_raw_path` trong `update_sandbox_config`.
16. **`profiles_and_browser.py`:** Giữ bất biến **duy nhất 1 `is_default`** giữa các profiles, báo `referenced_by_users` khi `delete_profile`, kiểm `validate_raw_path` trong `browse_directories`.
17. **`ui_routes.py`:** Gắn các header bảo mật (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`), trả HTTP 400 nếu `?limit=` không hợp lệ.
18. **`index.html`:** Tự động gọi `PROMPT_CACHE.clear()` mỗi khi tạo/sửa/xoá profile hoặc đổi domain để prompt luôn tươi.
19. **`index.html`:** Tự kiểm tra `document.hidden` cho polling 5s (giảm tải lúc ẩn tab) và bổ sung tự làm mới `loadLogs()`.
20. **`index.html`:** Bọc `try/catch` cho Clipboard API, parse JSON an toàn trong `api()`, và thêm nút toggle xem/ẩn token user (`revealUserTok`).

---

## 4. Vòng 2 Audit: 20 Bugs Đã Vá & 20 Cải Tiến

Tất cả 5 test hồi quy Vòng 2 nằm trong `d:\Code\muse-bridge\tests\test_audit_round2.py` (5/5 passed; tổng suite `89 passed`).

### 4.1. Vòng 2 — 20 Bugs Đã Phát Hiện & Vá

| # | Mức | File & Hàm / Vùng | Lỗi (Root Cause) | Cách vá & Kiểm chứng (`test_audit_round2.py`) |
|---|---|---|---|---|
| **R2-B01** | High | `browser-bridge/content.js` & `app/static/muse-bridge.user.js` (`TOOLS_RE`, `TOOL_ALIASES`, `PARAM_ALIASES`) | Chỉ nhận 9/18 MCP tools — 9 tools v0.4.2–v0.5.0 (`repo_delete`, `repo_commit`, `repo_push`, `repo_move`, `repo_restore`, `repo_read_many`, `repo_write_many`, `repo_read_binary`, `repo_write_binary`) bị regex từ chối không thực thi được trên Web Chat | Mở rộng `TOOLS_RE`, `TOOL_ALIASES`, `PARAM_ALIASES`, `TOOL_HINT_RE`, `inferToolFromObj`, `normalizeToolAndArgs` hỗ trợ đủ **18 tools** + aliases (`test_r2_js_clients_syntax_...`) |
| **R2-B02** | High | `app/static/muse-bridge.user.js` (panel HTML) | Nội suy trực tiếp `cfg.url` và `cfg.token` vào HTML attribute `value="${cfg.url}"` tạo DOM XSS trên userscript panel | Xoá nội suy attribute, gán giá trị sau render qua `.value` DOM property (`test_r2_js_clients_syntax_...`) |
| **R2-B03** | Medium | `browser-bridge/background.js` & `app/static/muse-bridge.user.js` | `fetch` / `GM_xmlhttpRequest` không có timeout có thể treo vô hạn worker/dock; cho phép URL scheme lạ ngoài `http:`/`https:` | Thêm `validateBridgeUrl` (`http:`/`https:`), `fetchWithTimeout` (`AbortController`), và `ontimeout`/`onabort` trong userscript (`test_r2_js_clients_syntax_...`) |
| **R2-B04** | High | `src_tray/Program.cs` (global) | Không có `Mutex` đơn thực thể nên mở nhiều icon tray trùng port; hardcode đường dẫn `D:/Code/muse-bridge/.env` và port `8931`; không giữ non-token lines khi xoay `.env`; Kill Switch chỉ tắt `/mcp` | Thêm `Local\MuseBridgeTray_SingleInstance` `Mutex`, `LoadPortFromConfig()`, xoay `.env` bảo toàn các dòng khác qua `RNGCryptoServiceProvider`, tắt cả `/mcp` & `/ui` (`test_r2_scripts_arch_guard_...`) |
| **R2-B05** | Medium | `tray.py` & `stop-and-revoke.cmd` & `start*.cmd` | `start.cmd`, `start-bg.cmd`, `stop-and-revoke.cmd` hardcode `D:\Code\muse-bridge`; `tray.py` & `stop-and-revoke.cmd` quên tắt Funnel `/ui` và chưa bảo toàn dòng `.env` khác; `tray.py` mở `LOG_FILE` không qua `with` | Chuyển sang `%~dp0`, tắt `/mcp` + `/ui` trong `tray.py` & `stop-and-revoke.cmd`, giữ các dòng `.env` khác (`test_r2_scripts_arch_guard_...`) |
| **R2-B06** | Medium | `app/config.py` (`load_dotenv_file`, `BridgeSettings.load`) | Không đọc được `.env` có UTF-8 BOM hoặc tiền tố `export `; strip ngoáy cắt nhầm ký tự lẻ không đối xứng; token cấu hình toàn khoảng trắng không fallback env; không kẹp port `[1, 65535]` | Dùng `utf-8-sig`, bóc `export `, chỉ cắt ngoặc kép/đơn khớp đầu-cuối, fallback env khi token rỗng, kẹp port (`test_r2_config_bom_...`) |
| **R2-B07** | High | `app/tool_atoms/binary_tools.py` (`repo_write_binary`, `repo_read_binary`) | `offset < 0` không bị từ chối rõ ràng; `repo_write_binary` với `expected_sha256` trên file chưa tồn tại không báo `sha256_mismatch`; không ghi `sha256_before` vào audit; hash & đọc tách 2 lần mở file | Chặn `offset < 0` (`[invalid_offset]`), bắt buộc `expected_sha256` khớp kể cả file chưa tồn tại (`sha256_mismatch`), ghi `sha256_before`, đọc+hash trong 1 handle (`test_r2_binary_move_write_...`) |
| **R2-B08** | High | `app/tool_atoms/move_tools.py` (`repo_restore`) | `repo_restore` chưa chặn tên trash có `:`, `\x00`, dấu chấm/khoảng trắng cuối trên Windows NTFS; chưa chặn symlink trong `logs/trash/` thoát ra ngoài thư mục trash | Chặn `:`/`\x00`/trailing dot+space (`[invalid_trash_name]`), dùng `lstat()` + kiểm symlink nằm gọn `_is_within` (`[symlink_escape]`) (`test_r2_binary_move_write_...`) |
| **R2-B09** | Medium | `app/tool_atoms/delete_tools.py` (`_prune_trash`) | Gọi `prune_backups()` thừa; không dùng `lstat()` nên gặp broken symlink khi dọn trash có thể lỗi hoặc đọc nhầm | Bỏ `prune_backups()` thừa và dùng `lstat()` an toàn |
| **R2-B10** | Medium | `app/tool_atoms/write_tools.py` (`repo_write`, `repo_replace`) | `repo_write` không kiểm `isinstance(content, str)`; `repo_replace` không validate từng dict trong `edits` (thiếu dict hoặc `count` kiểu `str`/`bool`) | Trả `[invalid_argument]` khi `content` không phải `str`; trả `[invalid_edit]` khi phần tử `edits` hoặc `count` sai kiểu (`test_r2_binary_move_write_...`) |
| **R2-B11** | Medium | `app/tool_atoms/git_write_tools.py` (`repo_commit`, `repo_push`) | Lệnh git thất bại hoặc timeout (`CalledProcessError`/`TimeoutExpired`) văng `ValueError` nhưng quên ghi bản ghi `error`/`timeout` vào `logs/calls.jsonl` | Bổ sung `ag.log_tool_call(..., status="error"/"timeout")` ở mọi nhánh fail của `repo_commit` và `repo_push` (`test_r2_binary_move_write_...`) |
| **R2-B12** | Medium | `app/tool_atoms/batch_tools.py` (`repo_read_many`) | Phần tử rỗng hoặc không phải `str` trong `paths` gây lỗi muộn không đồng nhất; thiếu trường thống kê `bytes_returned` | Tiền kiểm từng mục phải là chuỗi không rỗng, trả thêm `bytes_returned` |
| **R2-B13** | Medium | `app/auth_atoms/token_and_rate.py` (`send_json_error`) | HTTP `429` (`rate_limited` / `ip_locked`) không đính kèm chuẩn HTTP header `Retry-After` để HTTP client/GPT Actions biết thời gian chờ | Tự gắn `Retry-After: <seconds>` (mặc định `60` nếu thiếu) cho status `429` (`test_r2_admin_rest_...`) |
| **R2-B14** | Low | `app/auth_atoms/audit_logger.py` (`build_audit_record`) | `duration_ms` có thể nhận giá trị âm nếu clock jitter hoặc truyền sai | Kẹp `max(0.0, round(float(duration_ms), 2))` |
| **R2-B15** | High | `app/admin_atoms/ui_routes.py` (`_post_domain`, `_post_funnel`, `_post_kill`) | Dùng `bool(body.get("enable"))` khiến chuỗi JSON `"false"` hoặc `"0"` bị ép thành `True` — bật nhầm Funnel thay vì tắt! | Thêm `_parse_bool()` chặt chẽ xử lý `"false"`, `"0"`, `"no"`, `"off"` → `False` (`test_r2_admin_rest_...`) |
| **R2-B16** | Medium | `app/admin_atoms/agent_kit_and_rest.py` (`_normalize_tool_and_args`, `execute_rest_tool`) | Gọi REST `/ui/api/tools/repo_read_many` với `{"path": "@alpha/demo.py"}` (chuỗi đơn) bị lỗi type thay vì bọc thành list; JSON lỗi 400/500 thiếu trường `error_code` có cấu trúc | Tự bọc chuỗi `paths` thành `[paths]` cho `repo_read_many`; trích `[code]` thành `error_code` qua `_error_payload` (`test_r2_admin_rest_...`) |
| **R2-B17** | Medium | `app/admin_atoms/sandbox_and_backups.py` (`list_and_preview_backups`) | Preview file backup nhị phân (ảnh PNG/sqlite...) cố decode UTF-8 `errors="replace"` trả dữ liệu rác ra UI | Phát hiện null-byte ở 8 KB đầu (`is_binary: True`) và trả placeholder an toàn `[binary_preview_disabled]` (`test_r2_admin_rest_...`) |
| **R2-B18** | Low | `app/admin_atoms/users_admin.py` (`update_user`) | `update_user(uid, {"name": "   "})` âm thầm bỏ qua thay vì báo lỗi validation rõ ràng | Trả `ValueError("[invalid_user] \`name\` must not be empty.")` khi truyền `"name"` rỗng/toàn khoảng trắng (`test_r2_admin_rest_...`) |
| **R2-B19** | Medium | `app/static/index.html` (Tab Nhật ký) | Bảng Audit Log trên UI không hiển thị cột `User` (dù backend v0.6.0+ đã ghi) và dropdown lọc trạng thái `#fStatus` thiếu `error`, `failed`, `timeout` | Thêm `<option>` `error`/`failed`/`timeout` và cột `User` (`l.user`) trong `loadLogs()` (`test_r2_admin_rest_...`) |
| **R2-B20** | Medium | `scripts/check_atomic_arch.py` (`REQUIRED_TOOLS`, `code_touched`) | Guard kiến trúc chỉ kiểm 9 tools cũ (bỏ lọt nếu mất 9 tools mới) và không kích hoạt `--require-docs-touched` khi chỉ sửa `tray.py`/`browser-bridge/`/`src_tray/` | Mở rộng `REQUIRED_TOOLS` lên đủ 18 tools và bổ sung `tray.py`, `browser-bridge/`, `src_tray/` vào `code_touched` (`test_r2_scripts_arch_guard_...`) |

### 4.2. Vòng 2 — 20 Cải Tiến Đã Triển Khai

1. **`app/main.py`:** Khai báo `_REGISTERED_TOOLS` tuple một nguồn sự thật và dùng `"tools": len(_REGISTERED_TOOLS)` ở `GET /healthz`.
2. **`browser-bridge/content.js`:** Khử double-click nút chạy thủ công với `btn.disabled = true` trong lúc request đang bay.
3. **`app/static/muse-bridge.user.js`:** Tự động ánh xạ `start_line`/`end_line` sang `offset`/`limit` của `repo_read` ngay ở phía Web Chat client.
4. **`browser-bridge/content.js`:** Tự động bọc `path`/`paths` chuỗi đơn thành mảng cho `repo_read_many` ngay ở phía Extension.
5. **`browser-bridge/background.js`:** Parse JSON trả về qua `parseJsonSafe` (tránh crash Worker khi nhận HTML error page 502/504 từ proxy).
6. **`browser-bridge/popup.js`:** Kiểm tra `chrome.runtime.lastError` sau mỗi lời gọi message/storage API của Chrome.
7. **`src_tray/Program.cs`:** Giới hạn `NotifyIcon.Text` ở tối đa **63 ký tự** (`ApplyDisplayName`) tránh exception WinForms `ArgumentOutOfRangeException`.
8. **`src_tray/Program.cs`:** Chuyển hướng log con (`RedirectStandardOutput`/`Error`) sang `logs/bridge.log` và hiện balloon tip rõ ràng khi tiến trình server tự ngắt.
9. **`src_tray/Program.cs`:** Khi `StopServer()` chỉ diệt tiến trình lắng nghe đúng port cấu hình & bỏ qua self-PID (tránh tray tự kill chính nó hoặc nhầm process).
10. **`src_tray/Program.cs`:** Giới hạn `WaitForExit` khi gọi `tailscale funnel status` / `tailscale funnel`, tránh treo UI thread của WinForms tray.
11. **`src_tray/Program.cs`:** Loại bỏ hoàn toàn đường dẫn ổ cứng tĩnh khỏi mã C#, dùng `baseDir` theo vị trí exe.
12. **`app/config.py`:** Dùng `Path.resolve()` chuẩn khi load roots fallback và hỗ trợ parse `.env` có dấu `#` comment cuối/nội dung UTF-8 BOM.
13. **`app/tool_atoms/binary_tools.py`:** Retry 3 lần `os.replace` khi Windows giữ khoá file ngắn lúc ghi atomic binary chunk đầu.
14. **`app/tool_atoms/write_tools.py`:** Đọc file 1 lần duy nhất (`single-read`) trong `repo_replace` thay vì đọc kiểm sha rồi đọc lại sửa nội dung.
15. **`app/admin_atoms/agent_kit_and_rest.py`:** Khai báo đầy đủ phản hồi `400`, `401`, `403`, `429` (nhắc `Retry-After`) trong schema OpenAPI `3.1.0` ở `/tools` và `/tools/{name}`.
16. **`app/admin_atoms/sandbox_and_backups.py`:** Đổi `query_audit_logs` sang đọc luồng từng dòng qua `collections.deque(maxlen=clamped_limit)` (O(1) bộ nhớ cho danh sách trả về thay vì `splitlines()` toàn tệp vào RAM).
17. **`app/admin_atoms/sandbox_and_backups.py`:** Clamp `limit` trong `query_audit_logs` với try/except an toàn kể cả khi truyền giá trị không phải số.
18. **`app/tool_atoms/move_tools.py`:** Dùng `lstat()` khi liệt kê `logs/trash/` để hiển thị/phát hiện an toàn entry bất thường mà không theo symlink.
19. **`tests/test_atomic_architecture.py`:** Đổi tên hàm `test_all_fifteen_atom_modules_exist_and_under_400_lines` → `test_all_atom_modules_exist_and_under_400_lines` cho khớp thực tế 24 atoms.
20. **Kiểm tra chéo client ↔ server:** Đồng bộ cùng lúc 18 tools & alias trên Python REST (`agent_kit_and_rest.py`), Chrome Extension (`content.js`), và Tampermonkey (`muse-bridge.user.js`).

---

## 5. Phần Chưa Làm / Chưa Verify

1. **Chưa chạy live browser E2E với Chrome Extension & Userscript mới:** Sau khi nâng `content.js` & `muse-bridge.user.js` lên 18 tools ở Vòng 2, mới kiểm tra bằng `node --check` + Node VM unit test (`test_r2_js_clients_syntax_...`); **chưa** bấm chạy live trên tab `gemini.google.com` / `chatgpt.com` / `claude.com`.
2. **Chưa chạy tương tác GUI mới của `MuseBridgeTray.exe`:** Đã biên dịch thành công `MuseBridgeTray.exe` từ `src_tray/Program.cs` (exit 0 bằng `csc.exe`); **chưa** bật trực tiếp exe mới để bấm thử Start/Stop/Funnel/Kill Switch trên khay Windows hoặc chạy `build_tray.cmd` (vì có `pause`).
3. **Chưa kiểm Tailscale Funnel từ VM bên ngoài sau bản vá Vòng 1–2:** Mới kiểm qua `Starlette TestClient` ở `tests/test_mcp_http_e2e.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py`.
4. **Chưa `git commit` / `git push`:** Chủ động giữ thay đổi ở working tree theo đúng quy tắc chỉ commit khi người dùng yêu cầu.

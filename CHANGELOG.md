# Changelog — `muse-bridge`

Mọi thay đổi quan trọng của dự án được ghi nhận tại đây theo chuẩn [Keep a Changelog](https://keepachangelog.com/).

## [0.6.2] - 2026-11-22

### Security & Fixed — Code Review & Security Audit 2 Vòng (`2026-11-22`, 40 Bugs + 40 Cải Tiến)

> Xem báo cáo chi tiết đầy đủ tại [`docs/AUDIT-REPORT-2026-11-22.md`](file:///d:/Code/muse-bridge/docs/AUDIT-REPORT-2026-11-22.md).

- **Sandbox & NTFS (`app/sandbox_atoms/`):**
  - `ntfs_and_roots.py`: thêm `_join_profile_sub` chặn `@profile//outside` và `@profile/C:/...` (lỗi ghép path ổ đĩa trên Windows); chặn reserved Windows device names (`CON`, `NUL`, `AUX`, `COM1–9`, `LPT1–9`), control chars `< 32`, và UNC có khoảng trắng đầu (`validate_raw_path`); bọc `(OSError, ValueError)` cho path cấu hình hỏng; chuẩn hoá kiểm scope trước existence trong `resolve_repo_root`.
  - `deny_policy.py`: bổ sung `*.env.*`, `.npmrc`, `.pypirc`, `.netrc`, `*.jks`, `*.keystore`; thống nhất `_GIT_EXCLUDE_PATTERNS` từ `_DENIED_FILE_PATTERNS` + thư mục lồng (`**/secrets/**`, `**/credentials/**`, `**/.zcode/**`) cho `build_git_exclude_pathspecs`.
  - `diff_validator.py`: chặn `mode 160000` (submodule), `GIT binary patch`, `Binary files ... differ`, và đường dẫn C-escaped (`"..."` / `\`); cắt `\t<timestamp>` hợp lệ ở dòng `---`/`+++`.
  - `atomic_io_and_backup.py`: retry 3 lần (25ms) khi `os.replace` gặp `PermissionError` trên Windows; chống race `FileNotFoundError` trong `prune_backups`.
- **Auth, Config & Audit (`app/config.py`, `app/auth.py`, `app/auth_atoms/`):**
  - `config.py`: hỗ trợ UTF-8 BOM (`utf-8-sig`) và tiền tố `export ` trong `.env`, chỉ bóc ngoặc khớp đầu-cuối, fallback về biến môi trường khi `token` trong `config.json` toàn khoảng trắng, kẹp `port` `[1, 65535]`.
  - `token_and_rate.py` + `auth.py`: kiểm parse `X-Forwarded-For` qua `ipaddress.ip_address()`, tắt CORS/PNA header trên HTML UI shell (`/`, `/ui`, `/ui/` kể cả `OPTIONS` qua `_is_html_ui_path` & `send_cors_preflight`), short-circuit IP remote bị khoá trước khi tra token, dọn `_failures`/`_lockouts`/`_rate_hits` khi vượt 256 khoá (`_prune_dict_window`), gắn HTTP header `Retry-After` cho phản hồi `429`.
  - `user_store.py` & `audit_logger.py`: fail-closed role lạ về `"guest"`, cấm tạo/đặt `id == "owner"`, strict `_parse_rate` (từ chối `bool`/âm/`>5000`), kẹp `duration_ms >= 0.0`.
- **18 MCP Tools (`app/main.py`, `app/tool_atoms/`):**
  - `main.py`: chốt `_REGISTERED_TOOLS` tuple một nguồn cho `/healthz` (`"tools": 18`).
  - `delete_tools.py` & `move_tools.py`: cấm xoá/di chuyển thư mục cha của mọi root/profile/denied_repo (`_is_within`), thư mục chứa `.git`, symlink thoát scope hoặc file nhạy cảm; `repo_restore` chặn `:`, `\x00`, trailing `.`/space (`[invalid_trash_name]`), kiểm `lstat()` + symlink (`[symlink_escape]`); dọn `_prune_trash` dùng `lstat()`.
  - `write_tools.py` & `binary_tools.py`: kiểm `isinstance(content, str)` (`[invalid_argument]`), validate `edits` dict + int `count` (`[invalid_edit]`), đọc file 1 lần trong `repo_replace`, dời `create_backup_snapshot` xuống **sau** `git apply --check`, `_clean_git_env()` + ghi `_atomic_write_bytes`; `binary_tools.py` chặn `offset < 0` (`[invalid_offset]`), bắt buộc `expected_sha256` fail trên file chưa có (`[sha256_mismatch]`), đọc+hash trong 1 file handle, ghi `sha256_before`, retry 3x `os.replace`.
  - `git_read_tools.py` & `git_write_tools.py`: `_clean_git_env()`, `-c core.quotepath=false`, tách diff bằng regex `(?m)^(?=diff --git )`, truyền `*specs` exclude deny list khi stage subdir, hỗ trợ unstage khi repo unborn HEAD (`git rm --cached`), ghi audit `error`/`timeout` khi `repo_commit`/`repo_push` thất bại.
  - `read_fs_tools.py`, `search_tools.py`, `batch_tools.py`, `exec_tools.py`: lọc `.git` không phân biệt hoa thường, giới hạn 20 MB (`[file_too_large]`), đọc `read_bytes()` 1 lần; `--max-count (limit+1)` + audit khi scope rg rỗng; ngân sách UTF-8 bytes & chống trùng đường dẫn + `bytes_returned` trong `*_many`; mở rộng danh sách env secret cần xoá + head+tail truncation giữ tóm tắt pytest + diệt cây tiến trình khi exception bất ngờ.
- **Admin API, REST & Web UI (`app/admin_atoms/`, `app/static/index.html`):**
  - `ui_routes.py`: sửa lỗi `bool("false") == True` bằng `_parse_bool()`, thêm IPv6 `[::1]` + `forwarded`/`x-real-ip` check ở `_is_direct_loopback`, header bảo mật (`nosniff`, `DENY`, `no-referrer`), trả 400 cho `?limit=` sai.
  - `agent_kit_and_rest.py` & `prompt_builder.py`: ánh xạ `start_line`/`end_line` → `offset`/`limit` (`repo_read`), bọc chuỗi `paths` cho `repo_read_many`, trích `"error_code"` có cấu trúc qua `_error_payload`, khai báo `400`/`401`/`403`/`429` trong OpenAPI, strip BOM+CRLF frontmatter.
  - `domain_and_funnel.py`, `sandbox_and_backups.py`, `profiles_and_browser.py`, `users_admin.py`: Kill Switch tắt **cả `/mcp` và `/ui`**, khoá nguyên tử `_CONFIG_SAVE_LOCK` cho `config.json` & `.env`, `query_audit_logs` đọc luồng bằng `deque(maxlen=clamped)` (O(1) RAM cho kết quả), phát hiện file nhị phân trong backup preview (`is_binary`, `[binary_preview_disabled]`) và restore binary lossless, giữ bất biến duy nhất 1 `is_default`, đồng bộ `cfg.users` ngay sau CRUD, từ chối `update_user` với `name` rỗng (`[invalid_user]`).
  - `app/static/index.html`: vá DOM XSS (`data-ip` / `data-path` thay cho inline string interpolation), `PROMPT_CACHE.clear()` khi sửa profile/domain, polling theo `document.hidden`, thêm cột `User` (`l.user`) và `<option>error/failed/timeout</option>` trong tab Nhật ký.
- **Web Chat Extension, Userscript, Tray Win32 & Scripts (`browser-bridge/`, `muse-bridge.user.js`, `src_tray/`, `tray.py`, `*.cmd`, `scripts/`):**
  - `content.js` & `muse-bridge.user.js`: nâng cấp từ 9 lên **đủ 18 MCP tools** + alias + `start_line`/`end_line` + bọc `repo_read_many`, chống double-click, vá DOM XSS gán `.value` trên panel userscript + `ontimeout`/`onabort`.
  - `background.js` & `popup.js`: thêm `validateBridgeUrl`, `fetchWithTimeout` (`AbortController`), `parseJsonSafe`, kiểm `chrome.runtime.lastError`.
  - `src_tray/Program.cs` (601 dòng) & `tray.py` & `*.cmd`: thêm `Mutex` đơn thực thể (`Local\MuseBridgeTray_SingleInstance`), đọc port động từ `config.json`, kẹp tooltip `≤ 63` ký tự, xoá hardcode đường dẫn `.env` / `%~dp0`, xoay token `.env` giữ nguyên các biến khác, Kill Switch tắt **cả `/mcp` & `/ui`**.
  - `scripts/check_atomic_arch.py`: mở rộng `REQUIRED_TOOLS` lên đủ 18 tools và theo dõi thêm `tray.py`, `browser-bridge/`, `src_tray/` trong `code_touched`.
- **Tests (`tests/`):** bổ sung `tests/test_audit_round1.py` (11 tests) và `tests/test_audit_round2.py` (5 tests), đổi tên `test_all_atom_modules_exist_and_under_400_lines` (`test_atomic_architecture.py`). Chạy sau bản vá cuối: **`python -m pytest -v` → 89 passed (`28.57s`, 0 skipped/errors)**; `csc.exe` build `MuseBridgeTray.exe` exit 0; `node --check` 4/4 JS files exit 0; `check_atomic_arch.py --strict-code` PASS.
- **Version bump 0.6.1 → 0.6.2 (2026-11-22):** đồng bộ `app/config.py` `VERSION = "0.6.2"`, `src_tray/Version.g.cs` + build `MuseBridgeTray.exe`, client cosmetic (`browser-bridge/manifest.json`, `browser-bridge/content.js`, `app/static/muse-bridge.user.js`), và toàn bộ docs (`CHANGELOG.md`, `README.md`, `SPEC.md`, `AGENTS.md`, `PLAN.md`, `docs/*`).

## [0.6.1] - 2026-11-21

### Changed — Prompt UI một nguồn từ `docs/AGENT-SKILL.md` (2026-11-21)

- **Atom mới `app/admin_atoms/prompt_builder.py`** (84 dòng): `build_agent_prompt(mode)` tái dùng `build_agent_skill_markdown()` (một nguồn duy nhất), tách base/live bằng marker `## Trạng Thái Live Trên Máy Hiện Tại`, trích intro (trước `## ⭐`) + Mục 0 + Mục 1 theo tiêu đề, fail-open trả nguyên base nếu thiếu marker, ghép khối kết nối ngắn theo `mode` (`gemini|mcp|openapi`, dùng `replace("{domain}", ...)` thay `format()` vì JSON braces). Mode lạ → `[invalid_prompt_mode]`.
- **Endpoint `GET /ui/api/prompt?mode=`** (`ui_routes.py` 303 → 313 dòng): Bearer, mọi role (không nằm trong `ADMIN_API_PATHS`), profile live lọc theo scope caller như `skill.md`; trả `{"mode", "content"}`.
- **`app/static/index.html`:** xoá toàn bộ text hướng dẫn hardcode trong `renderAgentGuide()` (~45 dòng JS) — giờ chỉ fetch endpoint + cache theo mode + đặt placeholder trong lúc nạp + fallback thông báo dùng "Copy SKILL.md (Live)" khi fetch lỗi. Hint trên UI ghi rõ cơ chế một nguồn. Hồi quy một nguồn: test khẳng định chuỗi onboarding **không còn** trong HTML.
- **Bugs sửa trong quá trình làm (SAI-17):** (1) `str.format()` nuốt JSON braces trong khối gemini → `KeyError '"tool"'`, đổi sang `replace`; (2) `str.partition()` không giữ heading marker trong phần sau → live block mất tiêu đề "Trạng Thái Live", ghép lại `_LIVE_MARKER + after`.
- **Tests:** thay 3 test cũ bằng 5 test (`test_prompt_endpoint_derives_from_skill_md_single_source[3 mode]`, `test_prompt_endpoint_rejects_unknown_mode_and_requires_auth`, `test_ui_prompt_filled_from_endpoint_and_not_hardcoded` — Node với mock `api`, cache chặn fetch lặp, lỗi fetch dẫn về Copy SKILL.md); thêm `prompt_builder.py` vào `ATOM_MODULES` (`test_atomic_architecture.py`). Full suite **73/73 passed trong 16.96s**, 0 skipped/errors.
- **Docs đồng bộ:** AGENTS.md + ATOMIC-ARCHITECTURE-GUIDE (bảng Atom + số dòng), SPEC §2.2/§10, README badge `73/73`, AGENT-SKILL/HUMAN-GUIDE/AGENT-GUIDE ghi cơ chế một nguồn, PLAN Task 7.7.
- **Lưu ý vận hành:** daemon đang chạy bản cũ sẽ trả `404` cho `/ui/api/prompt` cho tới khi restart tray; UI reload vẫn nạp JS mới và hiển thị fallback "Copy SKILL.md (Live)" — không mất chức năng. Chưa nghiệm thu UI live sau restart và hội thoại agent ngoài. Không đổi version `0.6.0`, không đổi auth/tool/tool schema; `MuseBridgeTray.exe` là thay đổi có sẵn từ trước, không chạm.

- **Version bump 0.6.0 → 0.6.1 theo quy tắc bump-on-commit của owner (2026-11-21):** mỗi commit bump patch +1, không phân biệt loại thay đổi (`0.6.9` → `0.7.0`, `0.9.9` → `1.0.0`). Đồng bộ: `app/config.py` VERSION, `src_tray/Version.g.cs` + tray exe qua `build_tray.cmd`, client cosmetic (`browser-bridge/manifest.json`, `muse-bridge.user.js` @version + dock, `content.js` dock), ví dụ `/healthz` hiện hành trong README/HUMAN-GUIDE/AGENT-GUIDE. Chưa commit — bump nằm trong commit khi được lệnh.

### Fixed — Prompt copy/paste trên Dashboard (2026-11-21)

- `app/static/index.html::renderAgentGuide()`: nhúng hướng dẫn tạo đích/user/membership tự đủ vào textarea `agentGuide` cho cả Web Chat/MCP/OpenAPI; không chỉ cập nhật file MD, không đòi agent đọc profile cài bridge hoặc tự Git/pytest. Giữ metadata live và coi đó không phải bằng chứng scope của token agent. Hỗ trợ Muse custom REST connector khi không có native MCP.
- UI thêm nhãn textarea, tăng khung đọc lên 230 px và ghi rõ nút **Copy cấu hình / Prompt (kèm User/Profile)**. `copyGuide()` chờ Clipboard API hoàn tất mới báo thành công; từ chối/không có clipboard báo copy tay, không dùng execCommand. Hint dùng textContent thay HTML parser.
- `tests/test_admin_ui_and_api.py`: thêm 3 test renderer/copy chạy Node với fixture giả (RED missing onboarding → GREEN), kiểm đủ bước quản trị, không lộ token, Web Chat kết thúc ở code fence và clipboard success/denied/unavailable. Full suite **71/71 passed trong 28.41s**, 0 skipped/errors ngày 2026-11-21; Node.js cần trong PATH cho test, không thêm package runtime.
- Đồng bộ README/SPEC/PLAN, 3 guide, AGENTS và architecture guide; cập nhật số dòng routing đo lại và sync 4 rule sinh. Đính chính: nút Copy SKILL.md (Live) và Copy cấu hình / Prompt có nguồn khác nhau; sửa MD không tự cập nhật prompt UI. Không đổi version `0.6.0`, endpoint/schema, auth, token/profile thật, Extension hay requirements.txt. `MuseBridgeTray.exe` đã có thay đổi từ trước, không chạm.
- Đã xem render Dashboard live localhost; không tạo user/profile thật. Chưa nghiệm thu hội thoại agent ngoài. Clipboard đã kiểm bằng mock trong Node; click browser MCP bị timeout trong công cụ, không coi là pass tương tác mọi chế độ.

### Docs — Hướng dẫn agent dẫn người dùng tạo User & Profile (2026-11-21)

- `docs/AGENT-SKILL.md` Mục 0/Kịch bản 3: thêm luồng hội thoại phân biệt profile đích/user/membership, làm rõ nhu cầu, hướng dẫn admin tạo profile trước rồi user/gán ID, người dùng tự cấu hình credential và xác minh bằng chính kết nối được cấp. Cảnh báo user scope rỗng bao gồm profile thêm sau; không tự nâng quyền, đổi default, gọi admin qua `bridge-call`, đọc/ghi/Git/pytest để kiểm onboarding hoặc yêu cầu token trong chat.
- Sửa metadata skill: đưa blockquote bản vá cách ly ra khỏi YAML frontmatter để giữ `name`/`description` hợp lệ; description nhận diện nhu cầu tạo User/Profile, giữ version runtime `0.6.0` và 18 tool.
- Đính chính hướng dẫn `/ui` (non-admin có bản rút gọn) và gia hạn/sửa membership/rate (chưa có nút UI, dùng Admin API `action="update"`, thay thế toàn allowlist; không xoá/tạo lại hay rotate để sửa hạn). API trả token plaintext nên yêu cầu lọc output, không gửi raw response vào chat.
- `docs/HUMAN-GUIDE.md` §7.2: đồng bộ thứ tự tạo đích/user và thêm ví dụ PowerShell cục bộ nhập credential qua prompt ẩn, chỉ in trạng thái/ID. `docs/AGENT-GUIDE.md`, `README.md` trỏ tới quy trình skill duy nhất; `SPEC.md` §10/§12.5 ghi hợp đồng hướng dẫn và giới hạn UI; `PLAN.md` Task 7.5 ghi phạm vi và phần chưa verify.
- Không đổi `AGENTS.md`, các rule sinh (`CLAUDE.md`, `GEMINI.md`, `.clinerules`, `.cursorrules`) hoặc `docs/ATOMIC-ARCHITECTURE-GUIDE.md`: không đổi code, Atom, chữ ký public hay quy tắc kiến trúc; không cập nhật lại số dòng không bị tác động. `requirements.txt` không đổi vì không thêm dependency. Không sửa UI, Extension, endpoint/schema hoặc token/runtime config.
- Kiểm chứng ngày 2026-11-21: `python -m pytest -v` → **68 passed trong 57.11s**, 0 skipped/errors; architecture guard PASS. Dry-run 3 prompt giả (guest review, thêm scope/gia hạn, guest gửi token) phát hiện và đã sửa xung đột Handshake/onboarding, suy role từ lỗi và tham chiếu sandbox không tồn tại. Chưa verify UI/connector/hội thoại agent bên ngoài hay chạy ví dụ PowerShell với token thật; kiểm tự động không thay cho nghiệm thu onboarding live.

## [0.6.0] - 2026-11-20

### Added — Multi-User & Guest Access

- **`app/auth_atoms/user_store.py`** (187 dòng): mô hình danh tính nhiều user.
  - `READ_TOOLS` — 7 tool đọc mà role `guest` được phép (`repo_list`, `repo_read`, `repo_grep`, `repo_status`, `repo_diff`, `repo_read_many`, `repo_read_binary`).
  - `ADMIN_API_PATHS` + `is_admin_api_path(path)` — toàn bộ `/api/admin/**` + các path admin dạng `/ui/api/*` (domain, funnel, sandbox, profiles, browse, token/rotate, kill-switch, unlock-ip, logs, backups, users).
  - `normalize_users(raw)` — dọn schema mảng `users` từ `config.json` (slug id, role `guest|user`, allowlist unique, `expires_at` ISO, `enabled` bool).
  - `find_user_by_token(self, provided)` — so sánh constant-time (`hmac.compare_digest`) từng token user.
  - `assert_user_active(user)` — từ chối `user_disabled` / `user_expired`.
  - `assert_tool_allowed(self, user, tool, target=None, repo=None)` — gate role (guest chỉ 7 tool đọc → `[tool_denied_for_role]`) + allowlist profile (→ `[profile_not_allowed]`), ghi audit `status="denied"` qua `_deny()`. Cho phép `repo_list("@profiles")` với mọi role (chỉ metadata).
- **`app/admin_atoms/users_admin.py`** (147 dòng): CRUD user qua Admin API — `list_users`, `create_user` (id slug từ name, chặn `duplicate_user`, role `admin` bị cấm vì admin chỉ là token `.env`, guest bắt buộc có allowlist), `rotate_user_token`, `update_user` (name/profiles/expiry/rate/enabled), `delete_user`; token sinh `mb_<g|u>_<secrets.token_hex(16)>`, lưu **plaintext** vào `config.json` qua `save_settings_to_disk` (owner xem lại mọi lúc theo yêu cầu, không dùng cơ chế "hiện 1 lần").

### Changed

- **`app/auth_atoms/token_and_rate.py`** (157 → 218 dòng): thêm `resolve_token_identity(self, auth_header)` trả `{ok, reason, user}` (khớp token `.env` → danh tính `owner/admin`, khớp user trong `config.json` → user đó); `verify_bearer_token` viết lại để gọi `resolve_token_identity` (tương thích 100% test cũ); `check_rate_limit(..., limit=None)` nhận override rate theo user; thêm `client_ip_from_scope` + `send_json_error` + `authorize_request(guard, scope, path, headers)` — toàn bộ chuỗi kiểm IP lockout → identity → gate admin (403) → rate limit theo user chuyển vào atom để facade mỏng (A1).
- **`app/auth.py`** (77 dòng, ≤ 90): thêm `CURRENT_USER` ContextVar (set/reset song song `CURRENT_CLIENT_IP`), middleware gọi `authorize_request`, giữ CORS/OPTIONS; `_attach_atoms()` gắn thêm `resolve_token_identity`, `find_user_by_token`, `assert_tool_allowed` từ đúng module nguồn.
- **`app/auth_atoms/audit_logger.py`** (74 → 90 dòng): mọi bản ghi JSONL có thêm field `"user"` (id của identity đã resolve, fallback đọc `CURRENT_USER`).
- **18 tool atoms**: mỗi tool thêm 1 dòng `ag.assert_tool_allowed(_auth_mod.CURRENT_USER.get(), "<tool>", <path|repo>)` ngay đầu hàm (trước khi resolve sandbox); `repo_move` kiểm cả `path` và `new_path`; `repo_write_many` kiểm từng file trong lô (`repo_read_many` được gate gián tiếp qua từng `repo_read` bên trong).
- **`app/config.py`** (77 dòng): thêm field `users: list[dict]`; **`app/admin_atoms/sandbox_and_backups.py`**: `save_settings_to_disk` ghi thêm mảng `users`.
- **`app/admin_atoms/ui_routes.py`** (251 → 308 dòng): `_get_state` role-aware — guest/user chỉ nhận `{version, role, is_admin:false, user_id, default_profile, profiles (lọc allowlist, ẩn path đĩa)}`; admin nhận payload cũ + `role`/`is_admin`; routes mới `GET/POST /ui/api/users` (+ alias `/api/admin/users`).
- **Client bump (cosmetic) 0.4.6 → 0.6.0:** `browser-bridge/manifest.json`, `app/static/muse-bridge.user.js` (`@version` + nhãn dock), `browser-bridge/content.js` (nhãn dock), README/SPEC (mô tả bản hiện hành). Hợp đồng endpoint không đổi — chỉ đồng bộ số phiên bản với server.
- **`docs/AGENT-SKILL.md`** (agent prompt kết nối lần đầu + agent đã từng kết nối): thêm bước nhận diện role trong Handshake, giải thích các mã lỗi quyền và hết hạn, phân biệt phần REST đã kiểm chứng local với phần MCP/UI chưa kiểm chứng trực tiếp. §6 ghi nhận tray đã build lại và cách đối chiếu version qua log build và `/healthz`.
- **Tài liệu hướng dẫn đầy đủ (mới):** `docs/HUMAN-GUIDE.md` (12 mục cho người vận hành: cài đặt, tray/Funnel, tour 5 tab UI, Multi-Profile, Users/Guest, kết nối 6 nền tảng agent, audit/backup, troubleshooting 14 tình huống, checklist an toàn) và `docs/AGENT-GUIDE.md` (11 mục cho AI agent: 3 phương thức kết nối, role tự nhận biết, hợp đồng đầy đủ 18 tool, routing `@profiles`, workflow sửa/kiểm/commit, giới hạn & bảo mật, 22 mã lỗi + hành động, giao thức `bridge-call`, quy tắc vàng, smoke test, checklist báo xong). README gốc + `AGENT-SKILL.md` thêm liên kết tới 2 tài liệu này.
- **`app/static/index.html`**: tab **👥 Người dùng & Token** (tạo guest/user, bảng token có 👁 Xem / 📋 Copy bất kỳ lúc nào, rotate/pause/delete, expiry, rate); UI degradation cho guest (ẩn 4 tab admin, banner quyền + danh sách profile được cấp, không gọi `/logs` `/backups` `/users`).

### Security

- **Hardening trước phát hành (2026-11-21):** `ntfs_and_roots.resolve_safe_path` kiểm membership trên đích canonical sau `Path.resolve`, chọn root sâu nhất (root trùng phải cùng cho phép), kiểm pause/mode và guest scope rỗng. `user_store.assert_tool_allowed` chỉ kiểm role, không đoán profile từ input. Guest có 5 tool đọc, user thêm 4 tool ghi file (9); Git, pytest, patch, move/delete/restore chỉ admin do không có cách ly OS. Chặn non-admin đọc logs/backups/trash, ghi thư mục cài bridge và dùng file nhiều hard link.
- **Metadata:** `list_profiles`/`visible_default_profile` lọc scope và bỏ path cấu hình cho non-admin; `/ui/api/state` không sửa profiles cho caller non-admin; OpenAPI công khai không chứa profile live; skill có token chỉ hiện scope. README/SPEC, human/agent guides, skill và thông báo UI đồng bộ ma trận guest 5/user 9/admin 18. Admin và code được admin chạy là trust boundary, không tuyên bố OS sandbox.
- **Final closure:** non-admin `repo_grep` chỉ nhận file đã authorize, không đưa directory chưa lọc cho rg và không trả stderr thô; giới hạn argument 24.000 ký tự với `[search_scope_too_large]`. Resolve kiểm scope trước lỗi tồn tại file; `save_settings_to_disk` giữ `logs_dir` sau restart.
- **Regression:** absolute/bare/colon/traversal/resolved-link, nested profile, atomic batch denial, scope rỗng, metadata, state/OpenAPI/skill, internal storage/install và MCP tool errors. `python -m pytest -v`: **68/68 passed**, **24.01s**, 0 skipped (2026-11-21). Các nghiệm thu live 2026-11-20 phía dưới là lịch sử, chưa restart/check live bản vá mới.
- **Docs audit:** không đổi `requirements.txt` vì không thêm dependency; architecture/routing/rule files đồng bộ với bản vá. Không sửa/bỏ qua hook; đã báo biến môi trường bypass có sẵn.
- **Giới hạn công cụ kiểm docs:** `check_docs_sync.py --all` đọc diff chưa stage để xác minh nội dung CHANGELOG, nên báo false-negative sau khi stage toàn bộ. Đã kiểm `--all` trước stage và chế độ staged sau stage; không sửa checker/hook hoặc bật bypass.

- **Fail-closed `expires_at` (bản vá sau khi tự đánh giá):** `user_store.assert_user_active` trả `invalid_expires_at` khi `expires_at` không parse được ISO-8601 (trước đó bỏ qua → coi như còn hạn vĩnh viễn — fail-open); `users_admin._parse_expiry` chặn ngay dữ liệu sai ở `create_user`/`update_user` với `[invalid_user]`; middleware trả `401 {"error":"auth_failed","detail":"invalid_expires_at"}` và audit ghi reason tương ứng. Thêm test `test_resolve_token_identity_rejects_invalid_expiry` + `test_users_admin_rejects_invalid_expires_at`.
- **Cảnh báo plaintext trên UI:** tab 👥 hiển thị cảnh báo `config.json` chứa token gốc (rủi ro backup/cloud-sync/AV đọc được file) — ghi nhận đây là tradeoff đã chốt của owner, giảm thiểu bằng `.gitignore` + deny list.
- **Chặn leo thang qua `config.json`:** file này giờ chứa token plaintext của mọi user nên được thêm vào `_DENIED_FILE_PATTERNS` + `_GIT_EXCLUDE_PATTERNS` của `deny_policy.py` — mọi tool bridge bị chặn **đọc lẫn ghi** (`[denied_path]`), chặn 2 kịch bản: agent đọc token của user khác, và agent sửa `read_roots`/`write_roots` chờ server restart. Owner vẫn mở file trực tiếp bằng editor; Admin API ghi config server-side không qua sandbox.
- **Admin API tách khỏi token agent:** trước đây bất kỳ ai cầm token đều gọi được `/ui/api/admin/*` (rotate token, kill switch, duyệt ổ đĩa). Nay role != `admin` nhận `403 {"error":"admin_required"}` — token guest/user dùng chung định dạng Bearer với connector MCP/REST nhưng không chạm được cấu hình.
- **Rate limit đúng per-user:** khắc phục lỗi cũ `check_rate_limit("default")` dùng một bucket chung cho toàn server (SPEC ghi "60/phút/token" nhưng thực tế toàn cục) — nay bucket theo `user.id`, guest có thể đặt rate riêng thấp hơn.

### Tests

- **`tests/test_user_atoms.py`** (mới, 22 test): identity resolve (owner/env, user, expired/disabled, backward-compat `verify_bearer_token`), role gate (guest read-only, user/admin đủ tool, allowlist profile kể cả relative-path theo default profile), `is_admin_api_path`, rate limit per-user override, `normalize_users`, audit field `user`, CRUD users (roundtrip persit `config.json`, duplicate, validate role/profile), middleware E2E qua `TestClient` (403 admin gate, state role-aware cho guest, REST read OK/write denied `[tool_denied_for_role]`, profile ngoài allowlist `[profile_not_allowed]`, users CRUD admin-only, audit ghi `user`).
- **`tests/test_sandbox_atoms.py`**: thêm test deny `config.json` (read/write/delete + git exclude pathspec).
- **`tests/test_user_atoms.py`**: thêm test hồi quy `test_repo_read_many_blocks_outside_allowlist` — guest bị giới hạn profile gọi `repo_read_many` nhận lỗi riêng từng file `[profile_not_allowed]`, không lộ nội dung (khoá hành vi phụ thuộc gate bên trong `repo_read`).
- **`tests/test_atomic_architecture.py`**: thêm 2 Atom mới vào `ATOM_MODULES` (23 atom, 18 tool).

### Verified

- `pytest`: **62/62 passed**, 0 skipped.
- **Live E2E `127.0.0.1:8931` (2026-11-20 10:53, admin token thật):** tạo guest `tmp-live-check` → guest `/ui/api/logs` `403 admin_required`; `repo_list @profiles` `200`; `repo_write` `400 [tool_denied_for_role]`; `repo_read @muse-bridge/README.md` `400 [profile_not_allowed]`; `/ui/api/state` = `role=guest, is_admin=false, profiles=[nh-router]`; xoá guest → count 0. Audit `calls.jsonl` ghi đúng `user` cho cả 6 dòng. `/healthz` live = `{"version":"0.6.0","tools":18}`.
- **Tray rebuild:** `build_tray.cmd` → `src_tray/Version.g.cs` + `MuseBridgeTray.exe` `BuildInfo.Version=0.6.0` (`24576` bytes; exe cũ `24576` bytes lưu `.old`), khởi động lại 1 instance (đã dọn 2 tray trùng và server cũ v0.4.3 trước đó). `check_atomic_arch.py`: `ATOMIC_ARCHITECTURE_GUARD_OK` — facade `auth.py` 77/90, các Atom mới `user_store.py` 187/220 & `users_admin.py` 147/220.

## [0.5.0] - 2026-11-20

### Added
- **Tools thứ 13–18 — Di chuyển, khôi phục, theo lô & nhị phân** (3 atom mới):
  - `repo_move` + `repo_restore` (`app/tool_atoms/move_tools.py`, 183 dòng): đổi tên/di chuyển trong write_roots (chặn gốc profile, đích phải chưa tồn tại, `expected_sha256`); `repo_restore()` liệt kê `logs/trash/`, `repo_restore(trash_name, dest_path)` khôi phục file đã xoá mềm — trước đây chỉ làm được qua Web UI.
  - `repo_read_many` + `repo_write_many` (`app/tool_atoms/batch_tools.py`, 120 dòng): tối đa 20 file/lần gọi; read báo lỗi riêng từng file, write tiền kiểm toàn bộ `expected_sha256` trước khi ghi (một file sai = cả lô bị từ chối). Giải quyết lỗi 429 rate limit khi phải đồng bộ hàng chục file bằng các lần gọi lẻ.
  - `repo_read_binary` + `repo_write_binary` (`app/tool_atoms/binary_tools.py`, 152 dòng): truyền file nhị phân/file lớn theo chunk base64 ≤ 45 KB, kèm `sha256` toàn file; ghi đè nguyên tử + backup, nối chunk bằng `append=true` — đọc/ghi được ảnh PNG và file vượt giới hạn 64 KB của tool text.
  - Đăng ký MCP (read tools dùng `_READ_ANN`, write tools `_WRITE_ANN`), REST aliases (`move`/`rename`/`restore`/`undelete`/`read_many`/`write_many`/`read_binary`/`write_binary`...), OpenAPI tự sinh thêm 6 path, `/healthz` báo `tools: 18`, `mode_legend` cập nhật.

### Changed
- `app/main.py`: import + đăng ký 6 tool mới, thêm vào `__all__` (110 → 122 dòng, vẫn ≤ 140).
- Docs đồng bộ: `README.md`, `SPEC.md` (§3.6), `docs/AGENT-SKILL.md` (Bước 3d), `AGENTS.md` + 4 file rule sync, `docs/ATOMIC-ARCHITECTURE-GUIDE.md`.
- **Quy tắc quyền commit/push (chủ máy đặt 2026-11-20):** ghi vào `docs/AGENT-SKILL.md` Bước 3c + mục ⭐ — mọi agent KHÔNG tự ý `repo_commit`/`repo_push`; chỉ chạy khi chủ máy ra lệnh trực tiếp hoặc đã hỏi ý kiến và được đồng ý; agent chuẩn bị sẵn thay đổi + test + diff + message đề xuất rồi chờ lệnh.
- `docs/AGENT-SKILL.md`: tích hợp mục **⭐ CẬP NHẬT BẢN MỚI** ngay đầu file — bảng thay đổi theo phiên bản (0.4.2/0.4.3/0.5.0) + thói quen cần đổi cho agent đã từng kết nối, dùng chung một file/prompt duy nhất với agent mới; sửa luôn dòng version đầu file (0.4.0 → 0.5.0) và mục Đã verify (18 tools, 39/39 pytest).

### Verified
- `pytest`: **39/39 passed** — thêm `test_repo_move_and_restore_trash`, `test_repo_read_write_many` (kèm kiểm chứng tính nguyên tử tiền kiểm của lô), `test_repo_binary_roundtrip_chunks` (roundtrip 76.800 bytes qua chunk, đối chiếu sha256); cập nhật `test_atomic_architecture` (21 atoms, 18 tools) và `test_mcp_http_e2e` (`tools: 18`).

## [0.4.3] - 2026-11-20

### Added
- **Tools thứ 11 & 12 — `repo_commit` + `repo_push`** (`app/tool_atoms/git_write_tools.py`, 207 dòng):
  - `repo_commit(message, repo, paths?, exclude?)`: resolve repo ở `mode="write"` (profile `rw`/`rwd`); stage toàn bộ bằng `git add -A` kèm pathspec loại trừ deny list và `:(exclude)` cho từng mục `exclude`, hoặc chỉ stage các `paths` đã kiểm tra (`..`, `.git/**`, deny list bị chặn); staged rỗng → `[nothing_to_commit]`; file nhạy cảm lọt staged bị `git reset` riêng và trả `[denied_path]`; env của tiến trình git được xoá biến secret như `repo_test`.
  - `repo_push(repo, remote="origin", branch?, timeout_s=120)`: remote/branch kiểm tra bằng regex chặt (`[invalid_remote]`/`[invalid_branch]`), thiếu branch thì dùng branch hiện tại, timeout kẹp 10–300s, env chỉ xoá `MUSE_BRIDGE_TOKEN` để giữ git credential helper.
  - Đăng ký MCP với `_WRITE_ANN` (`destructiveHint=true`), REST aliases `commit`/`git_commit`/`push`/`git_push`, OpenAPI tự sinh thêm 2 path, `/healthz` báo `tools: 12`, `mode_legend` RW liệt kê thêm 2 tool.

### Changed
- `app/main.py`: import + đăng ký `repo_commit`, `repo_push`, thêm vào `__all__`.
- Docs đồng bộ: `README.md`, `SPEC.md` (§3.5 Git Write), `docs/AGENT-SKILL.md` (Bước 3c), `AGENTS.md`.

### Verified
- `pytest`: **36/36 passed** — bổ sung `test_repo_commit_and_push_to_local_bare` (commit thật + push vào bare repo local, guard `invalid_commit_message`/`nothing_to_commit`/`denied_path`/`invalid_remote`) và cập nhật `test_atomic_architecture` (18 atoms, 12 tools), `test_mcp_http_e2e` (`tools: 12`).

## [0.4.2] - 2026-11-19

### Added
- **Tool thứ 10 — `repo_delete`** (`app/tool_atoms/delete_tools.py`, 147 dòng):
  - Xoá an toàn kiểu "trash": `shutil.move` sang `<logs_dir>/trash/<ts>_<name>`, **không xoá vĩnh viễn**, xoay vòng 100 mục mới nhất.
  - Chặn xoá `write_root` hoặc thư mục gốc của `@profile` → `[delete_root_forbidden]`.
  - Thư mục chỉ xoá khi `recursive=true`, nếu không trả `[recursive_required]`.
  - Hỗ trợ optimistic lock `expected_sha256` cho file (`[sha256_mismatch]`).
  - Áp nguyên deny list hiện có (`.env`, `providers.json`, `*.sqlite*`…) và chặn ghi `.git/**`.
  - Đăng ký MCP với `_WRITE_ANN` (`destructiveHint=true`), thêm vào `TOOL_NAMES` + `_TOOL_ALIASES` (`delete`, `rm`, `unlink`, `remove`, `delete_file`, `repo_remove`) của REST dispatcher.
  - `/healthz` báo `tools: 10`; OpenAPI tự sinh thêm path `/tools/repo_delete`.

### Changed — Mô hình quyền 3 cấp (RO / RW / RWD)
- Trước đây profile chỉ có `ro` | `rw`, nên `repo_delete` dùng chung quyền `write` — không thể cho phép ghi mà cấm xoá.
- Nay `mode` nhận **3 giá trị**: `ro` (đọc), `rw` (đọc+ghi), `rwd` (đọc+ghi+xoá), ánh xạ sang 3 cấp `_assert_profile_allows(profile, "read"|"write"|"delete")`.
- `PathSandbox.resolve_safe_path` nhận thêm `mode="delete"`; `repo_delete` gọi đúng mode này nên chỉ chạy trên profile `rwd`.
- Mã lỗi mới `[delete_not_allowed]` khi profile chưa đủ cấp (phân biệt với `[outside_allowed_roots]`).
- `write_roots` vẫn chỉ phụ thuộc cấp ≥ 1 (rw/rwd) → không đổi hành vi cũ; ai đang để `rw` sẽ **không** xoá được cho tới khi đổi sang `rwd`.

### Changed — UI quản lý đích
- Form thêm chọn 3 mức: 👁 Chỉ đọc / ✏️ Đọc & Ghi / 🗑 Đọc, Ghi & Xoá, kèm dòng chú thích tool nào thuộc cấp nào.
- Mỗi thẻ profile có bộ chọn 3 nút `RO / RW / RWD` (thay nút toggle nhị phân), badge hiển thị đúng cấp.
- Đổi sang `RWD` phải xác nhận trong hộp thoại (cảnh báo agent được phép `repo_delete`).
- `/ui/api/state` trả thêm `mode_legend` (label, level, danh sách tool) để UI/agent tự mô tả quyền.

### Fixed
- **System Tray hiển thị sai phiên bản:** `src_tray/Program.cs` hard-code `DisplayName = "Muse Bridge v0.4.1"` — chuỗi này nằm trong binary nên restart server không đổi được.
  - **Version nhúng lúc build:** `src_tray/Version.g.cs` (auto-generated) chứa `BuildInfo.Version`, được `build_tray.cmd` sinh ra từ `VERSION` trong `app/config.py`. `DisplayVersion = BuildInfo.Version` → exe luôn mang đúng version của source, không cần sửa tay chỗ nào.
  - Vẫn giữ `RefreshServerVersion()` đọc `/healthz` để tooltip khớp server **đang chạy** kể cả khi exe cũ hơn server.
  - `RefreshServerVersion()` đọc `"version"` từ `GET /healthz` (timeout 800ms, regex `x.y.z`) và gọi `ApplyDisplayName()`.
  - Refresh tự động: lúc khởi động, mỗi 60s (`System.Windows.Forms.Timer` chạy trên UI thread), và mỗi lần mở menu chuột phải.
  - Balloon "đang chạy" dời sang `bootTimer` 2s trên UI thread (trước đây gọi từ worker → có thể ném lỗi cross-thread và làm tray chết sớm).
- **Tooltip không hiện số version dù đã build:** `DisplayName` vẫn khởi tạo bằng chuỗi cứng `"Muse Bridge"` nên lần set đầu tiên (`trayIcon.Text = DisplayName`) không có số. Nay khởi tạo bằng `"Muse Bridge v" + BuildInfo.Version` → có version ngay từ mili-giây đầu, trước cả khi gọi `/healthz`.

- **`build_tray.cmd` viết lại** — bản cũ fail im lặng khi exe đang chạy:
  - `taskkill /F /IM MuseBridgeTray.exe` trước khi build, chờ 2s.
  - Đổi tên exe cũ thành `MuseBridgeTray.exe.old` (fallback khôi phục nếu build lỗi).
  - Ghi toàn bộ output `csc.exe` vào `logs\build_tray.log` và `type` ra màn hình.
  - `pause` ở cả nhánh thành công và thất bại → không còn cửa sổ tự đóng.
  - Sinh `src_tray/Version.g.cs` từ `VERSION` trong `app/config.py` trước khi biên dịch, và in version đó ra khi build xong.

### Changed
- `app/main.py` (105/140 dòng) re-export `repo_delete` trong `__all__`.
- `app/admin_atoms/agent_kit_and_rest.py` (279/320 dòng): `TOOL_NAMES` 10 tool, alias + param alias cho `repo_delete`.
- Docs đồng bộ: `AGENTS.md` (17 atom modules, bảng định tuyến), `README.md` (bảng tool + `/healthz`), `SPEC.md` (§3 Hợp đồng 10 MCP Tools, §3.4 `repo_delete`, bảng mã lỗi).

### Verified
- `pytest`: **35/35 passed** (thêm `test_repo_delete_moves_to_trash_guards_root_and_sha`, `test_profile_mode_levels_read_rw_rwd`).
- `test_healthz_is_open_and_reports_ten_tools`, `tools/list` = 10 tool, `repo_delete.annotations.destructiveHint = true`.

---

## [0.4.1] - 2026-11-18

### Added
- Triển khai **Native Windows System Tray Controller** (`MuseBridgeTray.exe` & `src_tray/Program.cs` — ứng dụng Win32/C# .NET siêu nhẹ ~23KB, biên dịch qua `csc.exe` tích hợp sẵn trong Windows):
  - Nhúng icon chính thức [app/static/tray_icon.ico](file:///d:/Code/muse-bridge/app/static/tray_icon.ico) trực tiếp vào PE binary resources.
  - Sử dụng trực tiếp `System.Windows.Forms.NotifyIcon` chuẩn của Windows, khắc phục triệt để lỗi `0x80004005 (E_FAIL)` khi gọi `Shell_NotifyIconW` từ Python ctypes/pystray trên Windows 11.
  - Tự động thiết lập `IsPromoted = 1` trong Windows 11 Registry (`HKCU\Control Panel\NotifyIconSettings`) để icon tự đẩy ra thanh Taskbar ngoài (không bị ẩn sau menu `^`).
  - Menu tray: **🌐 Mở Web UI** (click đúp hoặc chọn từ menu, tự bật server nếu chưa chạy và mở `http://127.0.0.1:8931/ui`), **▶ Start / ⏹ Stop Server**, **📋 Xem Log** (mở `logs/bridge.log`), **🔗 Funnel /mcp: ON/OFF** (bật/tắt `tailscale funnel --bg --set-path /mcp`), **🚀 Khởi động cùng Windows** (tích hợp song song Startup Shortcut & Registry), **🛑 Kill Switch** (tắt Funnel + dừng server + xoay token `.env`), **❌ Thoát (Exit)**.
  - Cập nhật [tray.cmd](file:///d:/Code/muse-bridge/tray.cmd) để mở thẳng `MuseBridgeTray.exe`.
  - Giữ lại [tray.py](file:///d:/Code/muse-bridge/tray.py) (pystray fallback) và script CLI [scripts/setup_autostart.py](file:///d:/Code/muse-bridge/scripts/setup_autostart.py).
- Hỗ trợ **tự khởi động cùng Windows** song song qua 2 cơ chế:
  1. Shortcut Windows `.lnk`: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Muse Bridge.lnk` trỏ vào `d:\Code\muse-bridge\MuseBridgeTray.exe`.
  2. Registry `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\muse-bridge` = `"D:\Code\muse-bridge\MuseBridgeTray.exe"`.

### Fixed
- Khắc phục triệt để lỗi không thấy icon trên Windows 11 (nguyên nhân do `pystray._win32` bị Shell từ chối `0x80004005` và tiến trình bị dính Job Object của terminal) bằng việc chuyển sang ứng dụng Win32 Native `MuseBridgeTray.exe`.

### Verified
- `python -m pytest -v`: **33/33 PASSED** (33 items, 0 skipped, 0 errors).
- `check_atomic_arch.py` PASS (`ATOMIC_ARCHITECTURE_GUARD_OK`, 16 Atoms).
- Kiểm chứng thực tế: `MuseBridgeTray.exe` (PID 26600) đang chạy trong Session 1, `IsPromoted = 1` trong Registry Windows 11, `/healthz` trả `{"status":"ok","version":"0.4.1","tools":9}`.

## [0.4.0] - 2026-11-18

### Added
- Triển khai **Universal Multi-Agent Kit** hỗ trợ đồng thời **Cách 1 (MCP + OpenAPI/REST)** và **Cách 2 (Web Chat `gemini.google.com` Chrome Bridge + `SKILL.md`)**:
  - Atom mới `app/admin_atoms/agent_kit_and_rest.py` (`231` dòng): `execute_rest_tool`, `build_openapi_spec` (`OpenAPI 3.1.0` tại `GET /ui/api/openapi.json` & `/openapi.json`), `build_agent_skill_markdown` (`GET /ui/api/skill.md`), `build_userscript_js` (`GET /ui/api/userscript.user.js`), `register_agent_kit_routes` (`POST /ui/api/tools` và `POST /ui/api/tools/{tool_name}` cho đủ 9 tools).
  - Bổ sung CORS & Private Network Access (`OPTIONS -> 204`, `Access-Control-Allow-Origin: *`, `Access-Control-Allow-Private-Network: true`) trong `app/auth.py` (`90` dòng) và `app/auth_atoms/token_and_rate.py` (`126` dòng); đăng ký route qua `app/admin_atoms/ui_routes.py` (`231` dòng).
  - Tạo tài liệu Skill nguồn sự thật `docs/AGENT-SKILL.md` (gồm **Giao thức Hội thoại Bắt tay & Tự chẩn đoán kiểu Muse** + quy trình 4 bước & bảng xử lý lỗi `SAI-01`–`SAI-14`) kèm con trỏ `~/.gemini/config/skills/muse-bridge/SKILL.md`.
  - Tạo **Chrome Extension MV3 (`browser-bridge/`)** (`manifest.json`, `background.js`, `content.js`, `popup.html`, `popup.js`) và Tampermonkey Userscript (`app/static/muse-bridge.user.js`) vượt CSP của `gemini.google.com`, `aistudio.google.com`, `chatgpt.com`, `claude.ai`, `chat.deepseek.com`, `grok.com` để tự bắt khối `bridge-call`, JSON phẳng `{"tool":"...","path":...}`, và thẻ `[MUSE_BRIDGE_CALL tool="..."]...[/MUSE_BRIDGE_CALL]` (cắt sạch nhãn `json / Sao chép mã` của ChatGPT, ghép `<code>` nằm giữa cặp thẻ `[MUSE_BRIDGE_CALL]`, lưu `sessionStorage` + chỉ Auto-Run trên tin nhắn cuối cùng để không chạy lại lệnh cũ khi F5, bỏ qua khung chat user), gọi `/ui/api/tools` và chèn `[MUSE_BRIDGE_RESULT]` vào ô chat.
  - Nâng cấp Web UI `app/static/index.html` với **Bộ Kết Nối Đa Agent** (3 tab Gemini.com / MCP / OpenAPI) kèm nút Copy/Tải `SKILL.md` và `muse-bridge.user.js`.
  - Viết lại hoàn chỉnh `README.md` thành tài liệu hướng dẫn từ A–Z (cài đặt, lấy token `.env`, kết nối Muse AI MCP, ChatGPT Actions OpenAPI, `gemini.google.com` Chrome Extension/Userscript, quản lý `@profiles` trên Web UI `/ui`, Backup/Kill Switch).
- Nâng hằng số `VERSION = "0.4.0"` trong `app/config.py` và bổ sung test `test_universal_rest_tools_openapi_and_skill_kit` trong `tests/test_admin_ui_and_api.py`.

### Fixed
- Khắc phục triệt để lỗi đăng nhập trên Web UI (`/ui`) khi dán nội dung `.env` (dán cả dòng/nhiều dòng hoặc copy thiếu 16 ký tự cuối) và lỗi tự khoá IP `127.0.0.1` (`429 ip_locked`) (`SAI-13`):
  - Chuẩn hoá token (`_clean_token_value` trong `app/auth_atoms/token_and_rate.py` `157` dòng, `cleanTok` trong `app/static/index.html` và `browser-bridge/popup.js`) tự trích `MUSE_BRIDGE_TOKEN=` từ chuỗi `.env` nhiều dòng, cắt `Bearer `, dấu nháy và khoảng trắng.
  - Tự động nạp token hợp lệ (`<body data-local-token="...">`) **chỉ** khi truy cập trực tiếp từ loopback (`127.0.0.1` / `localhost`, không có `X-Forwarded-For`, `Sec-Fetch-Site != cross-site`) kèm `Cache-Control: no-store` trong `app/admin_atoms/ui_routes.py` (`251` dòng) và tắt `Access-Control-Allow-Origin: *` trên HTML `/` & `/ui` (`token_and_rate.py`).
  - Thêm nút **`📋 Copy Token`** trên thanh tiêu đề `/ui`, nút `👁` ẩn/hiện token, và cảnh báo rõ số ký tự thực tế nếu nhập thiếu (cần đủ `64` ký tự hex).
  - Miễn auth cho `GET /favicon.ico` (`204 No Content`), tuần tự hoá `loadState()` trước `loadLogs()`/`loadBackups()` trong `loadAll()`, và cho phép token hợp lệ từ loopback tự mở khoá (`app/auth.py` `88` dòng).
- Vá lỗi Web AI tự suy diễn tên tool/tham số alias (`repo_search`/`query` → `repo_grep`/`pattern`) & lỗi regex single-backslash trong JSON (**`v0.4.6`** — `app/admin_atoms/agent_kit_and_rest.py` `275` dòng, `browser-bridge/content.js`, `browser-bridge/manifest.json` `0.4.6`, `app/static/muse-bridge.user.js` `@version 0.4.6`, `tests/test_admin_ui_and_api.py`):
  - **Backend (`agent_kit_and_rest.py`):** Bổ sung `_TOOL_ALIASES`, `_PARAM_ALIASES` và `_normalize_tool_and_args(tool_name, arguments)` ở đầu `execute_rest_tool` để tự ánh xạ `repo_search`/`search`/`grep`/`find_in_files` → `repo_grep`, `list_files`/`ls`/`dir` → `repo_list`, `read_file`/`cat`/`view_file` → `repo_read`, `write_file` → `repo_write`, `edit_file`/`replace`/`str_replace` → `repo_replace`, `apply_patch`/`patch` → `repo_patch`, `git_status`/`status` → `repo_status`, `git_diff`/`diff` → `repo_diff`, `run_tests`/`pytest`/`test` → `repo_test` cùng các tham số alias (`query`/`regex` → `pattern`, `file_path`/`directory` → `path`, `old_str`/`new_str` → `old`/`new`, `limit` → `max_results`/`max_entries`...).
  - **Extension/Userscript (`content.js` & `muse-bridge.user.js` `v0.4.6`):** Đồng bộ `TOOL_ALIASES` + `normalizeToolAndArgs`, mở rộng `inferToolFromObj`/`parseCallText`/`extractSpecsFromText`/`parseCallBlock` để nhận diện alias trong cả `obj.arguments`/`obj.args` (như `{"tool":"repo_search","arguments":{"path":"...","query":"..."}}`) và chuẩn hoá regex escape không hợp lệ (`\[`, `\]`, `\s`, `\d`...) trong nhánh fallback `sanitizeJsonControls`.
- Vá lỗi Extension/Userscript bấm nhầm nút `...` ở lịch sử chat bên trái & tăng cường nhận diện nút Gửi cho `claude.com` (**`v0.4.5`** — `browser-bridge/content.js`, `browser-bridge/manifest.json` `0.4.5`, `app/static/muse-bridge.user.js` `@version 0.4.5`):
  - Cô lập hoàn toàn `tryClickSend(composerEl, attempt)` vào vùng `findComposerBox(composerEl)` (tối đa 5 cấp cha `< 520px`, ưu tiên `<form>`/`<fieldset>`, loại bỏ hoàn toàn `document.querySelectorAll` toàn trang để tránh selector `[aria-label*="Gửi" i]` bấm nhầm vào dòng lịch sử chat có chữ *"gửi"* ở sidebar như `"Hermes agent gửi hình ảnh tới..."`).
  - Hỗ trợ nút gửi dạng icon `↵` không có label `"Send"`/`"Gửi"` bằng quy trình 2 bước: Bước 1 tìm nút gửi tường minh (`data-testid="send-button"`, `.send-button`, `type="submit"`, `aria-label^="Send"/"Submit"/"Gửi"`) loại trừ nút tiện ích (`isNonSendUtilBtn`); Bước 2 dispatch `KeyboardEvent('Enter')` (`keydown`/`keypress`/`keyup`) trên `composerEl`, nếu sau `220ms` vẫn còn `[MUSE_BRIDGE_RESULT` mới click nút `<button>` cuối cùng không phải nút tiện ích trong `composerBox`.
  - Bổ sung `isInLeftSidebar(el)` theo hình học `getBoundingClientRect().right <= window.innerWidth * 0.5` (kèm ngưỡng `clientWidth > 380`) vào `findScrollParent` và `findComposerBox` để chống cuộn hoặc bấm nhầm vào thanh lịch sử chat bên trái (`Chats and tasks`).
- Bổ sung hỗ trợ chuyên biệt cho **`claude.ai` / `claude.com`** & nâng Extension/Userscript lên **`v0.4.4`** (`browser-bridge/content.js`, `browser-bridge/manifest.json` `0.4.4`, `app/static/muse-bridge.user.js` `@version 0.4.4` & `app/static/index.html`):
  - Bổ sung domain `https://claude.com/*` (bên cạnh `https://claude.ai/*`) trong `manifest.json` và `@match` của `muse-bridge.user.js`.
  - Bổ sung selector tin nhắn Claude (`[data-testid="user-message"]`, `.font-user-message` vào `isUserNode`/`TURN_SEL`; `.font-claude-message`, `.font-claude-response`, `[data-testid="assistant-message"]` vào `findMsgRoots`/`ASST_SEL`/`findScrollParent`) kèm `fieldset div[contenteditable="true"]` trong `findComposer()`.
  - Nâng cấp prompt tại **Tab 2 (`MCP`)** & **Tab 3 (`OpenAPI`)** trên `app/static/index.html` bổ sung chỉ dẫn tự fallback sang Chế độ B (`bridge-call`) ngay nếu phiên chat không thấy native tool `repo_list`.
- Sửa lỗi tự cuộn nhầm thanh lịch sử chat bên trái trên `gemini.google.com` & nâng Extension/Userscript lên **`v0.4.3`** (`browser-bridge/content.js`, `browser-bridge/manifest.json` `0.4.3`, `app/static/muse-bridge.user.js` `@version 0.4.3`):
  - Bổ sung `SIDEBAR_SEL` (`nav, aside, mat-sidenav, bard-sidenav, [role="navigation"], *sidebar*, *sidenav*`) và lọc `clientWidth > 300` trong `findScrollParent` / `scrollChatToBottom` để loại trừ tuyệt đối thẻ `<infinite-scroller>` của thanh lịch sử chat bên trái, luôn dò ngược từ tin nhắn Assistant cuối cùng lên đúng khung cuộn cuộc hội thoại chính (`chat-window infinite-scroller`).
- Nâng cấp Chrome Extension & Userscript lên **`v0.4.2`** (`browser-bridge/content.js`, `browser-bridge/manifest.json` `0.4.2`, `app/static/muse-bridge.user.js` `@version 0.4.2`) cùng `docs/AGENT-SKILL.md` và `app/static/index.html` để giải quyết triệt để **Auto-Run 100%** và lỗi **trang chat mất tự cuộn xuống khi AI đang trả lời**:
  - Thêm `isAiStreaming()` kiểm tra nút dừng stream (`Stop streaming`) & chu kỳ ổn định 700ms của tin nhắn cuối: trì hoãn gắn `.mb-call-bar` cho tới khi AI gõ xong để không làm giật `scrollHeight` làm tắt chế độ auto-scroll của `chatgpt.com`/`gemini.google.com`.
  - Thêm `scrollChatToBottom()` tự dò đúng khung cuộn `overflow-y: auto/scroll` (React scroll container trên ChatGPT, `infinite-scroller` trên Gemini) để cuộn xuống đáy khi gắn nút mới, khi `Auto-Run` chạy, và ngay sau khi gửi `[MUSE_BRIDGE_RESULT]`.
  - Sửa `getMsgContext` dùng ID lượt đối thoại `turn:a<N>:u<M>` (cho phép tự chạy lại `repo_read` ở lượt mới nhưng không chạy lại khi `F5`), và thêm `tryClickSend()` thử bấm nút Send tối đa 10 lần sau khi nút `Stop` biến mất.
  - Cập nhật `docs/AGENT-SKILL.md` & `renderAgentGuide()` trong `app/static/index.html` với **4 Quy Tắc Vàng Cho Web Chat (`Chế độ B`)**: bọc code fence đặt ở cuối cùng tin nhắn (không viết chữ phía sau), mỗi lượt 1 lệnh, `repo_replace` chỉ neo 1–2 dòng, và gặp `[sha256_mismatch]` thì gọi lại `repo_read`.
- Khắc phục triệt để lỗi nút **`▶ Chạy trên máy (repo_read)`** không hiện, bị biến mất sau khi `F5`, hoặc chạy lại nhầm `repo_list` cũ ở đầu hội thoại trên `chatgpt.com` (`browser-bridge/content.js`, `browser-bridge/manifest.json` `0.4.1` & `app/static/muse-bridge.user.js` `@version 0.4.1`):
  - Chuyển sang kiểm tra sự tồn tại thực tế của `.mb-call-bar[data-mb-key]` ngay trong DOM thay vì chỉ nhớ `msgRoot._mbTags` / `el.dataset.mbHooked` trong RAM, tự động gắn lại ngay lập tức khi React hydration / re-render trên `chatgpt.com` xoá node chèn vào `.markdown`, kèm Pass 3 quét trực tiếp `p, pre, blockquote` chứa `[MUSE_BRIDGE_CALL`.
  - Bổ sung `isStrictlyLatestAssistantTurn` (kiểm tra `Node.DOCUMENT_POSITION_FOLLOWING` với các turn hội thoại phía sau + vị trí `[MUSE_BRIDGE_RESULT`) và `findLatestSpecAcrossPage` (quét ngược từ tin nhắn cuối cùng lên, loại `[MUSE_BRIDGE_RESULT`) để `Auto-Run` và nút **`▶ Chạy: <tool>`** / **`▶ Chạy lệnh cuối`** không bao giờ chạy nhầm lệnh cũ khi `F5`.
  - Chuẩn hoá dấu ngoặc kép cong (`“...”`), khoảng trắng không ngắt (`\u00a0`), zero-width spaces, dùng parser cân bằng ngoặc `{...}` (`sanitizeJsonControls` tự escape `\r`/`\n`/`\t` nằm trong chuỗi JSON), `readNodeTextWithBackticks` khôi phục dấu `` ` `` của thẻ inline `<code>`, hỗ trợ `[MUSE_BRIDGE_CALL]` chưa đóng thẻ, suy luận tự động tên tool từ JSON arguments (`{"path": "..."}` → `repo_read`, v.v.), và hiển thị nhãn **`🔌 Muse Bridge v0.4.1`** trên widget góc phải dưới để nhận biết ngay bản mới sau khi Reload Extension.
- Hỗ trợ LLM web chat gọi `repo_replace` linh hoạt và an toàn hơn (`app/tool_atoms/write_tools.py` `249` dòng & `tests/test_write_and_exec_tools.py`):
  - Bổ sung tham số `content: str | None = None` cho `repo_replace` làm fallback ghi toàn tệp (vẫn bắt buộc `expected_sha256` khớp với đĩa và lưu backup snapshot).
  - Bổ sung cơ chế khôi phục an toàn khi Markdown web chat lược mất dấu `` ` `` ở tham số `old` (chỉ áp dụng khi `len(old) >= 16`, `working.replace("`", "") == old.replace("`", "")` và `new.startswith(old)` — giữ nguyên toàn bộ backtick gốc trong file và chỉ nối hậu tố mới).
  - Nghiệm thu `repo_replace` từ ChatGPT trên `D:\Code\smart-ai-router\museai.md` thành công (`14` dòng, `1492` bytes, `new_sha256: 44838cd294bc7ce27c6086ba7d86468ce52425b4fdee18062b23615eed1fba3d`, backup `20261118_090737_483235_50a9c6a4_museai.md`).
- Khắc phục lỗi `repo_patch` (`SAI-14`) do Muse AI phát hiện khi áp unified diff có dòng context trên Windows:
  - Trong `app/tool_atoms/write_tools.py` (`231` dòng): tự bổ sung `\n` cuối diff, chuẩn hoá diff `\r\n -> \n`, gọi `git -c core.autocrlf=false apply --ignore-space-change --recount --whitespace=nowarn -` và khôi phục chuẩn xuống dòng `CRLF`/`LF` gốc trước khi tính `new_sha256` (bổ sung test LF/CRLF vào `tests/test_write_and_exec_tools.py`).

### Verified
- Chạy full test suite `python -m pytest -v`: **33/33 PASSED** (`25.50s`, 0 skipped, 0 errors, gồm cả alias REST tool `repo_search` → `repo_grep`), `sync_repo_rules.py --check` (`REPO_RULES_SYNC_OK`) và `check_atomic_arch.py --strict-code --require-docs-touched` (`ATOMIC_ARCHITECTURE_GUARD_OK`, `16` Atoms).
- Kiểm chứng live qua Tailscale Funnel `v0.4.0`: `OPTIONS /ui/api/tools` (`204`, CORS+PNA), `GET /ui/api/openapi.json` (`200`, `10` paths), `POST /ui/api/tools/repo_list` (`200`, `5.3 ms`), `GET /ui/api/skill.md` (`200`, `7325` B), `GET /ui/api/userscript.user.js` (`200`, `7524` B), `GET /ui` (`200`, `40020` B), `POST /mcp tools/list` (`200`, `9` tools).
- **Nghiệm thu Auto-Run Web Chat `claude.com` qua Chrome Extension `v0.4.5` → `v0.4.6` (`2026-11-18 17:06–17:36`, `logs/calls.jsonl` dòng 112–123):** Tự động đọc `museai.md`, `AGENTS.md`, liệt kê `docs/plans`, ánh xạ thành công `repo_search` + `query` → `repo_grep` (`146.28 ms`, `2368` bytes) và đọc 2 file plan (`4.01–15.97 ms`), gửi tự động bằng nút `↵` trong `findComposerBox` tới khi Claude hoàn tất đối chiếu checklist.
- **Nghiệm thu Web Chat `chatgpt.com` qua Chrome Extension `browser-bridge/` `v0.4.1` (`2026-11-18 16:07–16:13`, `logs/calls.jsonl` dòng 95–102):** ChatGPT đọc OpenAPI `3.1.0`, chạy thật qua Extension `repo_list @profiles` (`0.28–0.69 ms`), `repo_replace` dài có `\r\n` + backtick (`34.88 ms` chặn `sha256_mismatch` & `147.93 ms` ghi dòng 14 trên `D:/Code/smart-ai-router/museai.md`, `sha256: 44838cd294bc7ce27c6086ba7d86468ce52425b4fdee18062b23615eed1fba3d`), và `repo_read` (`15.3 ms`) xác nhận đủ chữ ký `Muse AI` + `Antigravity` + `ChatGPT`.
- **Nghiệm thu Auto-Run Web Chat `gemini.google.com` qua Chrome Extension (`2026-11-18 16:47–16:48`, `logs/calls.jsonl` dòng 103–111):** Gemini chạy tự động **9 lệnh liên tiếp trong 61 giây** (`repo_list` `0.17–144.24 ms`, `repo_read` `2.92–10.05 ms`) đọc sạch `proxy_endpoints.py`, `router.py` và `route_decider.py` trong `D:/Code/smart-ai-router`.
- **Nghiệm thu Task 5.1 ĐỦ 9/9 TOOLS từ Meta Muse AI VM (`2026-11-18 14:10–14:26`, `logs/calls.jsonl` dòng 53–91):**
  - Toàn bộ 9 tools PASS: `repo_list` (`0.29–3366.45 ms`), `repo_read` (`2.49–52.63 ms`), `repo_grep` (`984.51 ms`), `repo_status` (`300.99 ms`), `repo_diff` (`239.43 ms`), `repo_write` (`65.54 ms`), `repo_replace` (`29.24 ms`), `repo_patch` (`282.27 ms`), `repo_test` (`7741.0 ms`, `6 passed`), và chặn `.env`/`providers.json` với `[denied_path]` (`3.39 ms` / `1.84 ms`).
- **Khởi tạo Git repository (`main`) + kích hoạt `scripts/install_git_hooks.py` (`core.hooksPath = scripts/git-hooks`):** Hoàn tất chuẩn bị commit & push `v0.4.0` (kèm Extension/Userscript `v0.4.6`). Hoàn tất `ALL_DONE`.

## [0.3.0] - 2026-11-18

### Added
- Triển khai hệ thống **Multi-Profile Đích cho Agent** (`app/admin_atoms/profiles_and_browser.py` 256 dòng, `app/config.py`, `app/sandbox_atoms/ntfs_and_roots.py` 231 dòng):
  - Hỗ trợ tạo/sửa/xoá nhiều profile đích tới bất kỳ thư mục nào, đặt profile mặc định (`default_profile`), chuyển quyền `rw`/`ro`, và **Tạm dừng / Tiếp tục (`enabled`)** tức thì từ UI (profile đang tạm dừng bị chặn ngay với lỗi `[profile_paused]`).
  - Hỗ trợ Agent tự khám phá danh sách đích qua `repo_list("@profiles")`, `repo_list()` và `repo_status()` (luôn trả kèm `default_profile` & `profiles`), đồng thời gọi theo alias `@<profile_id>/...`, `<profile_id>:...`, hoặc đường dẫn tương đối tới `default_profile`.
- Bổ sung API duyệt cây thư mục ổ đĩa (`GET /ui/api/browse`) và modal **📂 Duyệt Folder** + thẻ quản lý Profiles + hộp **🤖 Chỉ dẫn tự động cho Muse** trên giao diện sáng `app/static/index.html`.

### Verified
- Chạy full test suite `python -m pytest -v`: **32/32 PASSED** (`44.22s`, 0 skipped, 0 errors) và `check_atomic_arch.py --strict-code` PASS (`15` Atoms).

## [0.2.1] - 2026-11-18

### Changed
- Tái thiết kế toàn bộ Web Control Center (`/ui`) sang phong cách **Fresh Daylight UI** sáng sủa, tươi mới và đơn giản tại `app/static/index.html` (nền sáng `#f8fafc`, thẻ trắng bo góc mềm, 4 tab điều hướng `Tên miền & Kết nối` / `Phân quyền Repo` / `Nhật ký hoạt động` / `Khôi phục File`, switch bật/tắt Funnel `/mcp` & `/ui`, chọn quyền từng repo 1 chạm, ẩn cấu hình nâng cao trong thẻ gập `<details>`, escape HTML chống XSS).
- Rút gọn `app/admin_atoms/ui_routes.py` từ `301` dòng xuống còn `181` dòng bằng cách nạp động `app/static/index.html`.

### Verified
- Chạy full test suite `python -m pytest -v`: **31/31 PASSED** (`14.99s`, 0 skipped, 0 errors).

## [0.2.0] - 2026-11-18

### Added
- Thêm gói Atom `app/admin_atoms/` (`domain_and_funnel.py` 202 dòng, `sandbox_and_backups.py` 249 dòng, `ui_routes.py` 301 dòng) và test suite `tests/test_admin_ui_and_api.py`.
- Bổ sung **Web Control Center (`/ui`)** và Admin API (`/ui/api/*`, `/api/admin/*`) truy cập qua cả localhost lẫn Tailscale (`https://nhn-lenovo.tail2f8d1e.ts.net/ui`):
  - Cập nhật nóng tên miền Tailscale & `allowed_hosts` (thủ công hoặc Auto-Detect qua `tailscale status --json`) mà không cần restart server.
  - Bật/tắt Tailscale Funnel `/mcp` và `/ui` (giữ nguyên `/` → `8788`), xoay `MUSE_BRIDGE_TOKEN` trên `.env` + RAM, và nút Kill Switch khẩn cấp.
  - Quản lý cấu hình Sandbox (`read_roots`, `write_roots`, `denied_repos`, quét danh sách repo trong `read_roots`), xem/lọc Audit Log + mở khoá IP bị lockout, xem trước & khôi phục snapshot trong `logs/backups/`.
- Bổ sung `tailscale_domain` trong `app/config.py` / `config.json` và mở route HTML `GET /`, `GET /ui` qua `app/auth.py` (giữ nguyên Bearer auth bắt buộc trên `/mcp` và toàn bộ `/ui/api/*`).

### Verified
- Chạy `python -m pytest -v`: **31/31 PASSED** (`50.92s`, 0 skipped, 0 errors).
- Mở Tailscale Funnel `/ui` → `http://127.0.0.1:8931/ui` song song với `/mcp`; kiểm chứng `GET /ui` (`200 OK`, `161.99 ms`), `GET /ui/api/state` (`401` ẩn danh, `200` khi có token trong `221.99 ms`, phát hiện `24` repos), và `POST /mcp tools/list` (`200 OK`, 9 tools).

## [0.1.0] - 2026-11-18

### Added
- Khởi tạo kiến trúc Atomic Architecture cho `muse-bridge` gồm `server.py`, 4 Thin Facades (`app/config.py`, `app/sandbox.py`, `app/auth.py`, `app/main.py`) và 11 Atom Modules (`app/sandbox_atoms/`, `app/auth_atoms/`, `app/tool_atoms/`).
- Thiết lập hệ thống Rule Cứng 2 Cổng (Pre-Code Gate & Post-Code Gate) trong `AGENTS.md` và đồng bộ ra `.clinerules`, `.cursorrules`, `CLAUDE.md`, `GEMINI.md` qua `scripts/sync_repo_rules.py`.
- Tạo `scripts/check_atomic_arch.py` kiểm chứng tự động Rules A1–A6, trần dòng, `inspect.getmodule`, `__all__`, Handoff Log và đồng bộ tài liệu.
- Tạo bộ tài liệu cốt lõi `SPEC.md` (hợp đồng 9 MCP tools, `ToolAnnotations`, quy tắc Windows NTFS, mã lỗi chuẩn, audit schema, Bug Fix Matrix) và `README.md`.
- Tạo cấu trúc thư mục dự án (`app/sandbox_atoms`, `app/auth_atoms`, `app/tool_atoms`, `tests`, `scripts/git-hooks`, `logs/backups`).
- Tạo bộ file cấu hình nền tảng (`.gitignore`, `.env.example`, `.env`, `config.example.json`, `config.json`, `pytest.ini`, `requirements.txt`) và công cụ bảo vệ git commit (`scripts/install_git_hooks.py`, `scripts/git-hooks/pre-commit`).
- Tạo `app/__init__.py`, `server.py`, 4 Thin Facades (`app/config.py`, `app/sandbox.py`, `app/auth.py`, `app/main.py`) và 11 Atom Module skeletons cho pha TDD RED.
- Viết 6 file test TDD trong `tests/` (28 test cases: `test_atomic_architecture.py` PASS 6/6, 5 file nghiệp vụ xác nhận TDD RED với 21 `NotImplementedError`, 0 setup errors).
- Triển khai hoàn chỉnh 4 Sandbox Atoms (`ntfs_and_roots.py`, `deny_policy.py`, `diff_validator.py`, `atomic_io_and_backup.py`) — chặn `\x00`, NTFS ADS `::$DATA`, trailing dot/space, symlink escape, `.git/**` write, `mode 120000` diff, bảo toàn `CRLF`/`LF` và backup rotation.
- Triển khai hoàn chỉnh 2 Auth & Audit Atoms (`token_and_rate.py`, `audit_logger.py`) — xác thực Bearer token constant-time (`hmac.compare_digest`), IP lockout 60s sau 5 lỗi, rate limit sliding window 60/phút, và audit JSONL an toàn.
- Triển khai hoàn chỉnh 3 Read/Search/Git Tool Atoms (`read_fs_tools.py`, `search_tools.py`, `git_read_tools.py`) — `repo_list`, `repo_read`, `repo_grep`, `repo_status`, `repo_diff` với lọc deny list 2 lớp và giới hạn payload `≤ 64 KB`.
- Triển khai hoàn chỉnh 2 Write & Exec Tool Atoms (`write_tools.py`, `exec_tools.py`) — `repo_write`, `repo_replace` (single & multi-edit nguyên tử), `repo_patch`, `repo_test` (làm sạch env `TOKEN`/`KEY`/`SECRET`/`PASSWORD` & `taskkill /F /T /PID` khi timeout).
- Tạo 3 script vận hành Windows (`start.cmd`, `start-bg.cmd`, `stop-and-revoke.cmd`).
- Xác nhận toàn bộ test suite **28/28 PASSED** (`39.10s`, 0 skipped, 0 errors) và `check_atomic_arch.py --strict-code` PASS.
- Hoàn tất Pha 4 kiểm chứng runtime thực tế:
  - Chạy daemon local trên `127.0.0.1:8931/mcp`, xác nhận `/healthz` (`200`), `initialize` (`102.64 ms`), `tools/list` (`26.27 ms`, 9 tools), chặn toàn bộ probes (`outside_allowed_roots`, `NTFS ::$DATA`, `.git/hooks/pre-commit`, 8.3 short path của `providers.json`, brute-force `[401x5, 429]`), và ghi log vào `logs/calls.jsonl`.
  - Mở Tailscale Funnel path riêng `/mcp` → `http://127.0.0.1:8931/mcp` (giữ nguyên `/` → `8788`), kiểm chứng HTTPS công khai `https://nhn-lenovo.tail2f8d1e.ts.net/mcp` trả `401` khi thiếu token và `200` với token (`66.02 ms` / `18.85 ms` / `174.36 ms`).

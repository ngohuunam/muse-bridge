<!-- SOURCE-OF-TRUTH: d:/Code/muse-bridge/AGENTS.md -->
<!-- Mọi thay đổi quy tắc chỉ sửa file này, sau đó chạy `python scripts/sync_repo_rules.py` để đồng bộ ra .clinerules, .cursorrules, CLAUDE.md, GEMINI.md -->

# 🤖 AGENTS.md — Quy Tắc Cứng & Bản Đồ Định Tuyến Cho AI Agents (`muse-bridge`)

- **Phiên bản:** 0.6.2
- **Cập nhật:** 2026-11-22
- **UI prompt một nguồn (2026-11-21):** prompt copy/paste trên UI được dựng từ `docs/AGENT-SKILL.md` qua Atom `app/admin_atoms/prompt_builder.py` + `GET /ui/api/prompt?mode=`; `renderAgentGuide()` chỉ fetch + cache, **cấm hardcode text hướng dẫn trong JS** (test hồi quy trong `tests/test_admin_ui_and_api.py -k prompt`, cần Node.js trong PATH). Sửa nội dung prompt → sửa file skill + reload `/ui`; đổi Atom phải cập nhật bảng Mục 2 + `sync_repo_rules.py`. Chưa nghiệm thu UI live sau restart daemon.
- **Tài liệu thiết kế tổng thể:** [PLAN.md](file:///d:/Code/muse-bridge/PLAN.md)
- **Tài liệu kiến trúc chuẩn Agent-Read:** [ATOMIC-ARCHITECTURE-GUIDE.md](file:///d:/Code/muse-bridge/docs/ATOMIC-ARCHITECTURE-GUIDE.md)

---

## 0. QUY TẮC CỨNG 2 CỔNG: TRƯỚC KHI CODE (PRE-CODE GATE) & SAU KHI CODE XONG (POST-CODE GATE)

> **BẤT DI BẤT DỊCH — ÁP DỤNG CHO MỌI AI AGENT & DEVELOPER KHI LÀM VIỆC TRÊN `d:\Code\muse-bridge`:**
>
> **Không một dòng code nghiệp vụ nào được phép viết trước khi qua CỔNG 1 (Pre-Code Gate).**
> **Không một thay đổi nào được phép coi là "xong" hoặc báo cáo/commit trước khi qua CỔNG 2 (Post-Code Gate).**
> Quy tắc repo có thể siết chặt hơn nhưng **không bao giờ nới lỏng** `~/.agent-rules/GLOBAL-RULES.md` mục 0 & mục 2.

### 0.0. GIAO THỨC TỰ HÀNH KHI MỞ SESSION MỚI ("tiếp tục", "làm tiếp", "next", "continue")

Vì `AGENTS.md` / `GEMINI.md` / `CLAUDE.md` / `.clinerules` / `.cursorrules` được nạp tự động vào System Prompt ở đầu mỗi session mới, khi người dùng gõ `"tiếp tục"`, `"làm tiếp"`, `"next"` hoặc `"continue"`:

1. **TUYỆT ĐỐI KHÔNG HỎI LẠI** người dùng ("bạn muốn làm gì?", "bắt đầu từ bước nào?").
2. Chạy ngay `python d:\Code\muse-bridge\scripts\check_atomic_arch.py` (hoặc đọc trực tiếp `d:\Code\muse-bridge\PLAN.md` Mục 7 & Mục 13) để lấy `LAST_HANDOFF` và **`NEXT_TASK`** (Task đầu tiên còn dấu `- [ ]`).
3. Thực thi ngay **`NEXT_TASK`** theo đúng quy trình **Cổng 1 (Pre-Code Gate) → Thực thi → Cổng 2 (Post-Code Gate)**.
4. Trong **Cổng 2 (Bước S3)**, bắt buộc đổi `- [ ]` → `- [x]` cho Task vừa xong tại **Mục 7** và ghi thêm 1 dòng vào cuối **Mục 13 (`Handoff Log`)** của `d:\Code\muse-bridge\PLAN.md` để bàn giao trạng thái cho session kế tiếp.

### 0.1. CỔNG 1 — TRƯỚC KHI CODE (PRE-CODE GATE)

Bắt buộc thực hiện tuần tự **P1 → P2 → P3** mỗi khi chuẩn bị viết mới hoặc sửa bất kỳ file `.py` nào trong `app/`:

1. **P1 — Định vị Atom & Kiểm trần dòng:**
   - Tra **Bảng Định Tuyến (Mục 2)** và `d:\Code\muse-bridge\docs\ATOMIC-ARCHITECTURE-GUIDE.md`.
   - Xác định **đúng file Atom đích** trong `app/sandbox_atoms/`, `app/auth_atoms/`, hoặc `app/tool_atoms/`.
   - Kiểm tra số dòng hiện tại của file Atom đích. Nếu phần sắp thêm dự kiến khiến file vượt **400 dòng**, **BẮT BUỘC** lập phương án tách thành 2 file Atom nhỏ hơn trước khi viết code.
   - **CẤM** đặt logic nghiệp vụ (SQL, kiểm NTFS, rate limit, gọi `rg`/`git`/`pytest`, I/O file) vào `server.py` hoặc 4 file Facade (`app/config.py`, `app/sandbox.py`, `app/auth.py`, `app/main.py`).
2. **P2 — Cập nhật Tài Liệu Thiết Kế Trước (Document-First):**
   - Trước khi tạo hoặc sửa code trong `app/`, **BẮT BUỘC cập nhật trước** các tài liệu đặc tả bị ảnh hưởng:
     - `d:\Code\muse-bridge\PLAN.md`: cập nhật trạng thái pha/bước đang thực hiện hoặc điều chỉnh thiết kế nếu phạm vi đổi.
     - `d:\Code\muse-bridge\SPEC.md`: khai báo trước chữ ký hàm, tham số, schema JSON-RPC, mã lỗi, giới hạn byte, hoặc quy tắc bảo mật sắp viết.
     - `d:\Code\muse-bridge\docs\ATOMIC-ARCHITECTURE-GUIDE.md` & `d:\Code\muse-bridge\AGENTS.md`: cập nhật bảng phân rã Atom nếu thêm/xóa/tách file Atom hoặc đổi hàm public, rồi chạy `python scripts/sync_repo_rules.py`.
3. **P3 — Viết / Cập Nhật Test Đỏ Trước (Test-First / TDD RED):**
   - Viết hoặc cập nhật test case tương ứng trong `d:\Code\muse-bridge\tests\test_*.py` mô tả đúng hành vi và điều kiện biên (security/NTFS/concurrency/E2E) sắp code.
   - Chạy `python -m pytest <file_test> -q` để xác nhận bài test **FAIL ĐỎ (RED)** đúng lý do trước khi viết thân hàm trong `app/*_atoms/`.

### 0.2. CỔNG 2 — SAU KHI CODE XONG (POST-CODE GATE)

Bắt buộc thực hiện tuần tự **S1 → S2 → S3 → S4 → S5** ngay khi vừa viết xong code, **trước khi báo cáo hoàn thành cho người dùng hoặc `git commit`**:

1. **S1 — Chạy Guard Kiến Trúc Nguyên Tử:**
   ```bash
   python d:\Code\muse-bridge\scripts\check_atomic_arch.py
   ```
   - Kết quả bắt buộc: in `ATOMIC_ARCHITECTURE_GUARD_OK` (exit code `0`). Nếu có bất kỳ `VIOLATION` nào (quá trần dòng Facade/Atom, wrapper 2 dòng làm hỏng `inspect.getmodule`/`inspect.getsource`, thiếu `__all__`, lệch rule file), phải sửa ngay lập tức.
2. **S2 — Chạy Toàn Bộ Test Suite 100% PASS:**
   ```bash
   python -m pytest -v
   ```
   - Kết quả bắt buộc: **100% PASS**, `0 skipped`, `0 errors`, `collected > 0`. Ghi nhận chính xác con số `N passed` thực vừa chạy. CẤM xóa/hạ/skip test để làm xanh suite.
3. **S3 — Cập nhật Đầy Đủ Toàn Bộ Tài Liệu Sau Khi Code Xong:**
   - Quét danh sách tài liệu thực có của repo (khi repo đã khởi tạo git):
     ```bash
     git ls-files | grep -iE '(^|/)(docs?|documentation)/|\.(md|rst|adoc|txt)$'
     ```
   - **`d:\Code\muse-bridge\CHANGELOG.md`:** Ghi chi tiết thay đổi vừa thực hiện (**cái gì đổi, ở file Atom nào, hàm nào, vì sao**) dưới phiên bản tương ứng (`Added` / `Changed` / `Fixed` / `Security` / `Docs` / `Tests`).
   - **`d:\Code\muse-bridge\SPEC.md`:** Cập nhật phiên bản, ngày, Bug Fix Matrix (nếu sửa bug), và đối chiếu schema/mã lỗi thực tế khớp 100% với code vừa triển khai.
   - **`d:\Code\muse-bridge\README.md`:** Cập nhật hướng dẫn cài đặt/chạy lệnh/cấu hình (nếu đổi), kết quả đo thực tế (latency, số call, số lần chặn), và đồng bộ badge `Tests: N/N Passing` khớp đúng con số ở Bước S2.
   - **`d:\Code\muse-bridge\docs\ATOMIC-ARCHITECTURE-GUIDE.md` & `d:\Code\muse-bridge\AGENTS.md`:** Cập nhật số dòng thực tế của từng Facade/Atom trong bảng định tuyến, ghi vào Mục 0 *"Điều đã nói SAI → Số đúng"* nếu phát hiện sai lệch trong lúc làm, và cập nhật Mục *"Chưa làm / Chưa verify"*.
   - **`d:\Code\muse-bridge\PLAN.md`:** Đánh dấu `[x]` cho Task vừa xong tại Mục 7, ghi 1 dòng nối tiếp vào cuối Mục 13 (`Handoff Log`), và cập nhật Mục 11 (*Chưa verify*).
4. **S4 — Đồng Bộ Rule Đa Agent & Hằng Số Phiên Bản:**
   - Chạy `python d:\Code\muse-bridge\scripts\sync_repo_rules.py` để đồng bộ `AGENTS.md` ra `.clinerules`, `.cursorrules`, `CLAUDE.md`, `GEMINI.md`.
   - Đảm bảo hằng số `VERSION` trong `app/config.py` và `__version__` trong `app/__init__.py` khớp 100% với `SPEC.md`, `README.md`, `CHANGELOG.md`, `AGENTS.md`.
5. **S5 — Kiểm Chứng Đồng Bộ Cuối Cùng:**
   ```bash
   python d:\Code\muse-bridge\scripts\check_atomic_arch.py --require-docs-touched
   ```
   Và khi repo đã có git:
   ```bash
   python ~/.agent-rules/check_docs_sync.py --all
   ```
   Cả hai lệnh bắt buộc trả về exit code `0` trước khi kết thúc lượt làm việc.

---

## 1. SÁU QUY TẮC KIẾN TRÚC NGUYÊN TỬ BẮT BUỘC (RULES A1–A6)

> Nguồn giải thích đầy đủ và ví dụ ĐÚNG/CẤM xem tại `d:\Code\muse-bridge\docs\ATOMIC-ARCHITECTURE-GUIDE.md`.

1. **A1 — CẤM viết logic nghiệp vụ vào Entrypoint và 4 file Facade gốc:**
   - `d:\Code\muse-bridge\server.py` (**≤ 35 dòng**): chỉ nạp `.env` và chạy `uvicorn.run("app.main:app", host="127.0.0.1", port=...)`.
   - `d:\Code\muse-bridge\app\config.py` (**≤ 90 dòng**): khai báo `VERSION = "0.6.2"`, `BridgeSettings` nạp từ `config.json` & `.env`.
   - `d:\Code\muse-bridge\app\sandbox.py` (**≤ 100 dòng**): khai báo `PathSandbox`, gắn method bằng `_attach_atoms()`, khởi tạo singleton `sandbox`, re-export `__all__`.
   - `d:\Code\muse-bridge\app\auth.py` (**≤ 90 dòng**): khai báo `BridgeAuthGuard` + ASGI middleware gắn trực tiếp lên `Starlette` app (bảo toàn `lifespan`), gắn method bằng `_attach_atoms()`, khởi tạo singleton `auth_guard`, re-export `__all__`.
   - `d:\Code\muse-bridge\app\main.py` (**≤ 140 dòng**): khởi tạo `FastMCP("muse-bridge", ...)`, giữ tĩnh route `GET /healthz`, đăng ký 18 tools từ `app/tool_atoms/` kèm `ToolAnnotations`, xuất `app = mcp.streamable_http_app()`, và re-export cả 18 hàm tool trong `__all__`.
2. **A2 — Trần kích thước mỗi file Atom ≤ 400 dòng (lý tưởng 80–280 dòng):**
   - Mọi file trong `app/sandbox_atoms/`, `app/auth_atoms/`, `app/tool_atoms/` phải đọc trọn vẹn trong **1 lần gọi `read_file`**. Vượt 400 dòng → **bắt buộc tách đôi thành 2 file Atom**.
3. **A3 — Bound Method Assignment (`cls.m = atom_mod.m`), CẤM bọc Wrapper 2 dòng:**
   - Gắn trực tiếp method từ Atom vào `PathSandbox` và `BridgeAuthGuard` trong `_attach_atoms()`. Tuyệt đối không viết hàm bọc `def m(self, ...): return atom.m(self, ...)` vì sẽ làm gãy `inspect.getsource()` và `inspect.getmodule()`.
4. **A4 — Gọi nội bộ qua `self.<method>()`:**
   - Bên trong method của `PathSandbox` hoặc `BridgeAuthGuard`, khi gọi method khác của cùng class (dù cùng hay khác file Atom) **bắt buộc gọi qua `self.<method>(...)`** để không làm trượt `monkeypatch.setattr`.
5. **A5 — Truy xuất Singleton qua Module Facade Gốc:**
   - Trong `app/tool_atoms/*.py`, bắt buộc truy xuất singleton qua module Facade (`import app.sandbox as _sb_mod; _sb_mod.sandbox...` và `import app.auth as _auth_mod; _auth_mod.auth_guard...`), **cấm** `from app.sandbox import sandbox` ở cấp module.
6. **A6 — Tự import đủ stdlib & Re-export tại Facade:**
   - Mỗi file Atom tự `import` đủ thư viện chuẩn (`hashlib`, `os`, `re`, `json`, `hmac`, `time`, `subprocess`...). Khi thêm/xóa/đổi tên hàm public hoặc tool, phải cập nhật import và `__all__` tại Facade tương ứng.

---

## 2. BẢN ĐỒ ĐỊNH TUYẾN NHANH CHO AGENT (23 ATOM MODULES)

> **Quy tắc tra cứu:** Muốn sửa gì ➔ Mở đúng Atom + Test + Doc trong bảng dưới đây. Không đọc lan man.

| Khu vực cần sửa | File Atom đích (Đường dẫn tuyệt đối) | Thực / Trần | File Test (TDD) | Mục Doc phải cập nhật trước & sau |
|---|---|---|---|---|
| Chuẩn hoá path Windows, chống `\x00` / NTFS ADS `::$DATA` / trailing dot / 8.3 / symlink / reserved device names, kiểm `read_roots`/`write_roots`/`denied_repos` & định tuyến `@profile` | `d:\Code\muse-bridge\app\sandbox_atoms\ntfs_and_roots.py` | 345 / ≤ 400 | `tests/test_sandbox_atoms.py`, `tests/test_audit_round1.py` | `SPEC.md` (NTFS & Root Rules), `CHANGELOG.md`, `ATOMIC-ARCHITECTURE-GUIDE.md` |
| Danh sách deny (`.env`, `*.env.*`, `.npmrc`, `.pypirc`, `.netrc`, `providers.json`, `config.json`, `*oauth*.json`, `*token*.json`, `*cookie*`, `*.sqlite*`, `*.jks`, `*.keystore`), chặn ghi `.git/**` & đọc `.git/config`/`hooks`, git exclude pathspecs | `d:\Code\muse-bridge\app\sandbox_atoms\deny_policy.py` | 82 / ≤ 400 | `tests/test_sandbox_atoms.py`, `tests/test_audit_round1.py` | `SPEC.md` (Deny List), `CHANGELOG.md`, `ATOMIC-ARCHITECTURE-GUIDE.md` |
| Parse đường dẫn unified diff (`--- a/`, `+++ b/`, `rename`, cắt `\t<ts>`), chặn `mode 120000`/`160000`/binary/C-escaped paths trước `git apply` | `d:\Code\muse-bridge\app\sandbox_atoms\diff_validator.py` | 87 / ≤ 400 | `tests/test_sandbox_atoms.py`, `tests/test_audit_round1.py` | `SPEC.md` (`repo_patch` & Diff Parser), `CHANGELOG.md` |
| Tính `{sha256, total_lines, size_bytes}`, giữ nguyên `CRLF`/`LF`, backup snapshot xoay vòng ≤ 100 trong `logs/backups/`, `NamedTemporaryFile` + `os.replace` retry 3x `PermissionError` | `d:\Code\muse-bridge\app\sandbox_atoms\atomic_io_and_backup.py` | 149 / ≤ 400 | `tests/test_sandbox_atoms.py`, `tests/test_audit_round1.py` | `SPEC.md` (Atomic I/O & Concurrency), `CHANGELOG.md` |
| Trích IP nguồn (`X-Forwarded-For` parse `ipaddress`), `hmac.compare_digest` bearer token, rate limit 60 req/phút + header `Retry-After` khi 429, khoá IP 60s sau 5 lỗi + eviction `_prune_dict_window`, tắt CORS HTML UI | `d:\Code\muse-bridge\app\auth_atoms\token_and_rate.py` | 252 / ≤ 400 | `tests/test_auth_atoms.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` | `SPEC.md` (Auth & Rate Limit), `CHANGELOG.md` |
| Audit log JSONL (`logs/calls.jsonl`: `ts`, `ip`, `user`, `tool`, `repo`, `path`, `bytes`, `sha256_*`, `status`, `reason`, `duration_ms >= 0`) | `d:\Code\muse-bridge\app\auth_atoms\audit_logger.py` | 90 / ≤ 400 | `tests/test_auth_atoms.py`, `tests/test_audit_round2.py` | `SPEC.md` (Audit Schema), `CHANGELOG.md` |
| Multi-User & Guest: hằng `READ_TOOLS`, `ADMIN_API_PATHS` + `is_admin_api_path`, `normalize_users` (fail-closed `guest`, cấm `owner`, strict `_parse_rate`), `find_user_by_token`, `assert_user_active`, `assert_tool_allowed`, `profile_allowed` | `d:\Code\muse-bridge\app\auth_atoms\user_store.py` | 159 / ≤ 400 | `tests/test_user_atoms.py`, `tests/test_audit_round1.py` | `SPEC.md` (§12 Multi-User), `CHANGELOG.md`, `ATOMIC-ARCHITECTURE-GUIDE.md` |
| Tools `repo_list` & `repo_read` (ẩn deny list, cắt `≤ 64 KB`, giới hạn 20 MB, đọc 1 lần `read_bytes()`, trả metadata hash & `profiles`) | `d:\Code\muse-bridge\app\tool_atoms\read_fs_tools.py` | 213 / ≤ 400 | `tests/test_read_and_search_tools.py`, `tests/test_audit_round1.py` | `SPEC.md` (Tool Contracts), `README.md`, `CHANGELOG.md` |
| Tool `repo_grep` (chạy `rg --max-filesize 2M --max-count`, hậu kiểm sandbox, timeout `10s`, `≤ 64 KB`) | `d:\Code\muse-bridge\app\tool_atoms\search_tools.py` | 179 / ≤ 400 | `tests/test_read_and_search_tools.py`, `tests/test_audit_round1.py` | `SPEC.md` (Tool Contracts), `README.md`, `CHANGELOG.md` |
| Tools `repo_status` (`visible_default_profile`) & `repo_diff` (`_clean_git_env()`, `-c core.quotepath=false`, regex split `diff --git`, `≤ 64 KB`) | `d:\Code\muse-bridge\app\tool_atoms\git_read_tools.py` | 179 / ≤ 400 | `tests/test_read_and_search_tools.py`, `tests/test_audit_round1.py` | `SPEC.md` (Tool Contracts), `README.md`, `CHANGELOG.md` |
| Tools `repo_write`, `repo_replace` (single-read, validate `edits` & int `count`, fallback `content` & backtick recovery), `repo_patch` (backup sau `--check`, giữ `CRLF`/`LF`) | `d:\Code\muse-bridge\app\tool_atoms\write_tools.py` | 327 / ≤ 400 | `tests/test_write_and_exec_tools.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` | `SPEC.md` (Write Contracts), `README.md`, `CHANGELOG.md` |
| Tool `repo_test` (chỉ `tests/` của `repo`, `pytest -p no:cacheprovider`, env xoá secret mở rộng, head+tail truncation, timeout `300s` + `taskkill /F /T /PID`) | `d:\Code\muse-bridge\app\tool_atoms\exec_tools.py` | 161 / ≤ 400 | `tests/test_write_and_exec_tools.py`, `tests/test_audit_round1.py` | `SPEC.md` (Exec Contracts), `README.md`, `CHANGELOG.md` |
| Tool `repo_delete` (**chỉ profile `rwd`**; move → `logs/trash/`, cấm xoá root/parent/chứa `.git`/denied/symlink, `_prune_trash` `lstat()`, `recursive=true`, `expected_sha256`) | `d:\Code\muse-bridge\app\tool_atoms\delete_tools.py` | 184 / ≤ 400 | `tests/test_write_and_exec_tools.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` | `SPEC.md` (Delete Contracts), `README.md`, `CHANGELOG.md` |
| Tools `repo_commit` & `repo_push` (**profile `rw`+**, pass `*specs` exclude cho `paths`, unborn HEAD `git rm --cached`, audit fail/timeout) | `d:\Code\muse-bridge\app\tool_atoms\git_write_tools.py` | 240 / ≤ 400 | `tests/test_write_and_exec_tools.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` | `SPEC.md` (§3.5 Git Write), `README.md`, `CHANGELOG.md` |
| Tools `repo_move` (cấm move parent root/chứa `.git`/denied) & `repo_restore` (`[invalid_trash_name]`, `lstat()` + `_is_within`) | `d:\Code\muse-bridge\app\tool_atoms\move_tools.py` | 245 / ≤ 400 | `tests/test_write_and_exec_tools.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` | `SPEC.md` (§3.6), `README.md`, `CHANGELOG.md` |
| Tools `repo_read_many` (UTF-8 budget + `bytes_returned`) & `repo_write_many` (≤ 20 file, chống trùng path, tiền kiểm sha) | `d:\Code\muse-bridge\app\tool_atoms\batch_tools.py` | 143 / ≤ 400 | `tests/test_write_and_exec_tools.py`, `tests/test_audit_round1.py` | `SPEC.md` (§3.6), `README.md`, `CHANGELOG.md` |
| Tools `repo_read_binary` (`offset < 0`, single-open `fstat`) & `repo_write_binary` (`expected_sha256` fail khi file chưa có, `sha256_before`, 3x `os.replace`) | `d:\Code\muse-bridge\app\tool_atoms\binary_tools.py` | 204 / ≤ 400 | `tests/test_write_and_exec_tools.py`, `tests/test_audit_round2.py` | `SPEC.md` (§3.6), `README.md`, `CHANGELOG.md` |
| Cập nhật nóng tên miền Tailscale & `allowed_hosts`, bật/tắt Funnel `/mcp` & `/ui`, xoay token `.env` có lock, kill switch tắt cả `/mcp` & `/ui` | `d:\Code\muse-bridge\app\admin_atoms\domain_and_funnel.py` | 229 / ≤ 400 | `tests/test_admin_ui_and_api.py`, `tests/test_audit_round1.py` | `SPEC.md` (§8 Admin API), `README.md`, `CHANGELOG.md` |
| Cập nhật Sandbox (`config.json` `_CONFIG_SAVE_LOCK`), quét repo `_is_rel_ci`, Audit Log stream `deque`, mở khoá IP, xem (`is_binary`) & restore lossless `logs/backups/` | `d:\Code\muse-bridge\app\admin_atoms\sandbox_and_backups.py` | 334 / ≤ 400 | `tests/test_admin_ui_and_api.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` | `SPEC.md` (§8 Admin API), `README.md`, `CHANGELOG.md` |
| Giao diện HTML Web Dashboard (`/ui`, nạp `app/static/index.html`) & routes (`/`, `/ui`, `/favicon.ico`, `/ui/api/*`, `_parse_bool`, security headers, `[::1]` loopback check) | `d:\Code\muse-bridge\app\admin_atoms\ui_routes.py` | 346 / ≤ 400 | `tests/test_admin_ui_and_api.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` | `SPEC.md` (§8 Admin API), `README.md`, `CHANGELOG.md` |
| Quản lý Multi-Profile đích (1 `is_default`, `referenced_by_users`) & API duyệt thư mục ổ đĩa | `d:\Code\muse-bridge\app\admin_atoms\profiles_and_browser.py` | 283 / ≤ 400 | `tests/test_admin_ui_and_api.py`, `tests/test_audit_round1.py` | `SPEC.md` (§9 Multi-Profile), `README.md`, `CHANGELOG.md` |
| Cổng REST `/ui/api/tools` (`start_line`/`end_line`, wrap `repo_read_many`, `error_code`), OpenAPI `3.1.0` (`400`/`401`/`403`/`429`), render `SKILL.md` & Userscript | `d:\Code\muse-bridge\app\admin_atoms\agent_kit_and_rest.py` | 333 / ≤ 400 | `tests/test_admin_ui_and_api.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` | `SPEC.md` (§10 Universal Kit), `README.md`, `CHANGELOG.md` |
| Quản lý user/guest qua Admin API (list/create/rotate/update — chặn `name` rỗng/delete, đồng bộ `cfg.users`, chỉ role `admin`) | `d:\Code\muse-bridge\app\admin_atoms\users_admin.py` | 183 / ≤ 400 | `tests/test_user_atoms.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` | `SPEC.md` (§12.4), `README.md`, `CHANGELOG.md` |
| Dựng prompt copy/paste một nguồn từ `docs/AGENT-SKILL.md` (strip BOM + CRLF frontmatter) cho `GET /ui/api/prompt?mode=` | `d:\Code\muse-bridge\app\admin_atoms\prompt_builder.py` | 91 / ≤ 400 | `tests/test_admin_ui_and_api.py`, `tests/test_audit_round1.py` | `SPEC.md` (§10), `README.md`, `CHANGELOG.md` |
| System Tray Windows (`MuseBridgeTray.exe`, `Mutex` đơn thực thể, `LoadPortFromConfig()`, kẹp tooltip `≤ 63` chars, xoay `.env` & Kill Switch `/mcp` + `/ui`) | `d:\Code\muse-bridge\src_tray\Program.cs` (+ `Version.g.cs` auto-generated) | 601 dòng C# | `tests/test_audit_round2.py` (`csc.exe` exit 0) | `README.md` (§1.2), `CHANGELOG.md` |
| Script build tray: đọc `VERSION` từ `app/config.py` → sinh `src_tray/Version.g.cs` → `taskkill` exe cũ → rename `.old` → `csc` → log `logs/build_tray.log` | `d:\Code\muse-bridge\build_tray.cmd` | 84 dòng | — | `README.md` (§1.2), `CHANGELOG.md` |

---

## 3. QUY TẮC COMMIT (MANDATORY COMMIT RULE) & GIAO THỨC TỰ HÀNH

1. **Mandatory Commit Rule (`~/.agent-rules/GLOBAL-RULES.md` §0):**
   - **Bộ 3 tài liệu cốt lõi (`CHANGELOG.md`, `README.md`, `SPEC.md`) + `AGENTS.md` + `docs/ATOMIC-ARCHITECTURE-GUIDE.md`** là bắt buộc; mọi `git commit` chạm code/test/config đều phải cập nhật nội dung thực ở `CHANGELOG.md` và các tài liệu bị ảnh hưởng.
   - **CẤM** `--no-verify`, **CẤM** sửa/xoá hook, **CẤM** skip test hoặc sửa test cho qua lỗi.
   - Pre-commit hook tại `scripts/git-hooks/pre-commit` (cài bằng `python scripts/install_git_hooks.py`) sẽ tự động chạy `check_atomic_arch.py --require-docs-touched`, `check_docs_sync.py`, và `pytest`.
2. **Giao thức phục hồi phiên ("tiếp tục", "làm tiếp", "next", "continue"):**
   - Khi người dùng ra lệnh tiếp tục (xem chi tiết tại Mục `0.0`), Agent **TUYỆT ĐỐI KHÔNG hỏi lại ngữ cảnh** mà chạy ngay `python d:\Code\muse-bridge\scripts\check_atomic_arch.py` (hoặc đọc `d:\Code\muse-bridge\PLAN.md` Mục 7 & Mục 13), lấy Task `- [ ]` đầu tiên chưa hoàn tất và thực thi ngay theo quy trình 2 Cổng (Pre-Code Gate → Thực thi → Post-Code Gate).

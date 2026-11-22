# ⚛️ QUY TẮC & HƯỚNG DẪN KIẾN TRÚC NGUYÊN TỬ (`muse-bridge`)

> **Loại tài liệu:** Quy chuẩn bắt buộc dành cho AI Coding Agents khi đọc, thêm, sửa, xóa code trong `d:\Code\muse-bridge` (tuân thủ Global Rule §2).  
> **Ngày đo đạc & xác thực trên máy:** `2026-11-22` — `mcp 1.26.0` (protocol `2025-06-18`), `uvicorn 0.41.0`, `pytest 9.0.2`, `ripgrep 15.2.0`, Tailscale Funnel `/` → `http://127.0.0.1:8788`, `:8999` (tailnet only).  
> **Nguyên lý cốt lõi:** `server.py` (Entrypoint) và 4 file Facade (`app/config.py`, `app/sandbox.py`, `app/auth.py`, `app/main.py`) **CHỈ LÀ DÂY NỐI**. **100% logic nghiệp vụ nằm trong 24 file Atom** (`4 sandbox_atoms + 3 auth_atoms + 10 tool_atoms + 7 admin_atoms`), được kiểm soát bởi **Rule Cứng 2 Cổng (Pre-Code Gate & Post-Code Gate)** và **10 file Test TDD (`89/89 PASS`)**.  
> **Báo cáo Audit 2 Vòng (`2026-11-22`):** Xem [`AUDIT-REPORT-2026-11-22.md`](file:///d:/Code/muse-bridge/docs/AUDIT-REPORT-2026-11-22.md) (40 bugs + 40 improvements đã vá & kiểm chứng `89/89`).

---

> **Điều đã nói SAI → Đúng (UI prompt 2026-11-21):** (1) sửa `docs/AGENT-SKILL.md` chỉ cập nhật nút Copy SKILL.md (Live), không tự cập nhật prompt UI — Task 7.6 từng vá bằng hardcode JS, Task 7.7 đã bỏ hẳn: `renderAgentGuide()` fetch `GET /ui/api/prompt` do Atom `prompt_builder.py` dựng từ chính file skill; text hướng dẫn hardcode trong HTML bị test hồi quy chặn. Hai bug đã gặp khi làm: `str.format()` nuốt JSON braces (`KeyError`) → dùng `replace("{domain}", ...)`; `str.partition()` không giữ heading marker → ghép lại `_LIVE_MARKER + after`. Test renderer/copy dùng Node.js trong PATH: `python -m pytest tests/test_admin_ui_and_api.py -q -k prompt`. Full suite **73/73 (16.96s)**. Không đổi tool/auth.

## 0. Mười hai ĐIỀU ĐÃ NÓI / LÀM SAI (2026-11-18) và Số Đúng

Mọi Agent vào sau **BẮT BUỘC** đọc bảng này trước khi chạm vào bất kỳ file `.py` hoặc cấu hình Funnel nào để không lặp lại đúng các lỗi đã phát hiện khi audit `PLAN.md` v1 → v3:

| Mã | Điều đã làm / đã nói (SAI) | Số đúng / Cách đúng (Đo ngày 2026-11-18) | Vì sao sai & Hậu quả thực tế |
|---|---|---|---|
| **SAI-01** | Khởi tạo `FastMCP` với `host="127.0.0.1"` mà để `transport_security=None` | Khai báo tường minh `TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=["127.0.0.1:*", "localhost:*", "nhn-lenovo.tail2f8d1e.ts.net", "nhn-lenovo.tail2f8d1e.ts.net:*"])` | `FastMCP.__init__` tự giới hạn `allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"]` → request qua Tailscale Funnel (`Host: nhn-lenovo.tail2f8d1e.ts.net`) bị chặn `HTTP 421 Invalid Host header` |
| **SAI-02** | Chạy `tailscale funnel --bg --set-path /mcp http://127.0.0.1:8931` (thiếu `/mcp` ở đích) | Phải giữ hậu tố `/mcp`: `tailscale funnel --bg --set-path /mcp http://127.0.0.1:8931/mcp` | Tailscale cắt bỏ prefix `/mcp` nếu đích không có `/mcp`, biến thành `POST /` → app chạy tại `/mcp` trả `404 Not Found` |
| **SAI-03** | Khởi tạo `FastMCP` mặc định (`stateless_http=False, json_response=False`) | Bắt buộc đặt `stateless_http=True, json_response=True` | Muse custom connector hoặc `curl` 1-request không gửi `Mcp-Session-Id` sẽ bị lỗi `400 Bad Request: Missing session ID` |
| **SAI-04** | Gọi `mcp.server.mcpserver.MCPServer` và `streamable_http_app(streamable_http_path="/mcp")` | Không tồn tại `MCPServer`; class thật là `mcp.server.fastmcp.FastMCP(..., streamable_http_path="/mcp")` và gọi `.streamable_http_app()` (không tham số) | Gây `ImportError` / `TypeError` ngay khi import |
| **SAI-05** | Bọc Starlette/ASGI middleware auth bên ngoài app do `streamable_http_app()` trả về | Gắn middleware trực tiếp lên instance `Starlette` do `mcp.streamable_http_app()` trả về (hoặc dùng `token_verifier`) | Bọc app mới bên ngoài làm đứt `lifespan=lambda app: self.session_manager.run()` → nổ `RuntimeError: Task group is not initialized` |
| **SAI-06** | Gọi `git status` / `git diff` / `git apply` / `pytest` trực tiếp tại `D:/Code` | 4 tool `repo_status`, `repo_diff`, `repo_patch`, `repo_test` bắt buộc nhận tham số `repo="smart-ai-router"` | `D:/Code` là thư mục cha chứa nhiều repo, không phải git repo → chết `fatal: not a git repository` |
| **SAI-07** | `repo_read` không trả `sha256`; `repo_replace` không kiểm `expected_sha256` | `repo_read` luôn trả `{sha256, total_lines, size_bytes, truncated}`; cả `repo_write` (khi file đã tồn tại) và `repo_replace` bắt buộc `expected_sha256` và trả `new_sha256` | Muse không có hash để truyền vào write và dễ ghi đè thay đổi của agent khác |
| **SAI-08** | Truyền thẳng chuỗi `diff` vào `git apply` trong `repo_patch` | Parse toàn bộ `--- a/`, `+++ b/`, `rename from/to`, chặn `new file mode 120000` trong `diff_validator.py` trước khi `git apply --check` | Kẻ gọi có thể vá `.env`, `providers.json`, `.git/hooks/*` hoặc tạo symlink trỏ ra ngoài sandbox |
| **SAI-09** | Chạy `repo_diff` / `repo_status` không lọc deny list | Truyền pathspec `:(exclude)...` loại trừ deny list vào `git` và lọc output trước khi trả về | Làm rò rỉ nội dung `providers.json` hoặc `.env` nếu đang có thay đổi chưa commit |
| **SAI-10** | Chỉ kiểm tra tên file bằng string trên Windows NTFS | Cấm ghi `.git/**`, cấm đọc `.git/config` & `.git/hooks/**`, chặn `\x00` và dấu `:` sau ổ đĩa (`::$DATA`), chặn trailing dot/space, chạy `Path.resolve()` khử 8.3 (`PROVID~1.JSO`) & symlink trước khi kiểm deny list | Bị lách sandbox đọc API key hoặc ghi `.git/hooks/pre-commit` dẫn tới RCE khi gọi `git`/`pytest` |
| **SAI-11** | Đếm sai số tool trong Plan v1 (`8 tool`) | Đếm thực tế hiện tại là **18 tool** (`7 Read + 10 Write + 1 Exec`); `v0.4.2` thêm `repo_delete`, `v0.4.3` thêm `repo_commit` + `repo_push`, `v0.5.0` thêm `repo_move`, `repo_restore`, `repo_read_many`, `repo_write_many`, `repo_read_binary`, `repo_write_binary` | Gây sai lệch test `tools/list` và `/healthz` |
| **SAI-12** | Bản nháp v2 ghi `ToolAnnotations` của **"MCP 2.0.0"** | Kiểm tra trên system Python lúc `2026-11-18 09:50`: phiên bản thật là **`mcp 1.26.0`**, protocol **`2025-06-18`** | Dùng nhầm số version không tồn tại trên môi trường thật; có thể dẫn tới dùng API sai phiên bản |

---

## 1. Sáu Quy Tắc Bất Biến (Mandatory Rules A1–A6)

Khi thực hiện bất kỳ thao tác **thêm, sửa, xóa hoặc refactor** code trong `d:\Code\muse-bridge\app\`, Agent **BẮT BUỘC** tuân thủ 6 quy tắc cứng sau:

### Quy tắc A1: CẤM viết logic nghiệp vụ vào Entrypoint và 4 file Facade
| File (Đường dẫn tuyệt đối) | Vai trò | Trần cứng tối đa |
|---|---|---|
| `d:\Code\muse-bridge\server.py` | Entrypoint: nạp `.env`, gọi `uvicorn.run("app.main:app", ...)` | **≤ 35 dòng** |
| `d:\Code\muse-bridge\app\config.py` | `VERSION = "0.6.2"`, `BridgeSettings` đọc `config.json` & `.env` | **≤ 90 dòng** |
| `d:\Code\muse-bridge\app\sandbox.py` | Khai báo `PathSandbox`, `_attach_atoms()`, singleton `sandbox`, `__all__` | **≤ 100 dòng** |
| `d:\Code\muse-bridge\app\auth.py` | Khai báo `BridgeAuthGuard`, ASGI middleware giữ nguyên `lifespan`, `_attach_atoms()`, singleton `auth_guard`, `__all__` | **≤ 90 dòng** |
| `d:\Code\muse-bridge\app\main.py` | Khởi tạo `FastMCP`, route `/healthz`, gắn 18 tools + `ToolAnnotations`, xuất `app` & `__all__` | **≤ 140 dòng** |

### Quy tắc A2: Trần kích thước mỗi file Atom ≤ 400 dòng (lý tưởng 80–280 dòng)
- Mỗi file trong `app/sandbox_atoms/`, `app/auth_atoms/`, `app/tool_atoms/` phải đọc trọn vẹn trong **1 lần gọi `read_file`**.
- Nếu thêm code làm bất kỳ Atom nào vượt **400 dòng**, **bắt buộc tách thành 2 file Atom** nhỏ hơn và gắn lại vào Facade.

### Quy tắc A3: Bound Method Assignment — CẤM bọc Wrapper 2 dòng
```python
# ĐÚNG (trong _attach_atoms() của app/sandbox.py hoặc app/auth.py):
PathSandbox.resolve_safe_path = _ntfs_and_roots.resolve_safe_path

# CẤM TUYỆT ĐỐI (gãy inspect.getsource và inspect.getmodule):
def resolve_safe_path(self, *args, **kwargs):
    return _ntfs_and_roots.resolve_safe_path(self, *args, **kwargs)
```

### Quy tắc A4: Gọi nội bộ qua `self.<method>()`
- Trong các method của `PathSandbox` hoặc `BridgeAuthGuard`, mọi lời gọi method khác của cùng class (dù nằm cùng file Atom hay khác file Atom) **bắt buộc dùng `self.<method>(...)`** để giữ nguyên hiệu lực của `monkeypatch.setattr`.

### Quy tắc A5: Truy xuất Singleton qua Module Facade Gốc
```python
# ĐÚNG (bảo toàn monkeypatch trong tests/test_*_tools.py):
import app.sandbox as _sb_mod
import app.auth as _auth_mod

def repo_read(...):
    meta = _sb_mod.sandbox.resolve_safe_path(path, mode="read")
    _auth_mod.auth_guard.log_tool_call(...)

# CẤM (đóng băng tham chiếu tại thời điểm import):
from app.sandbox import sandbox
```

### Quy tắc A6: Tự import đủ stdlib & Re-export `__all__`
- Mỗi file Atom tự `import` đủ các module chuẩn (`hashlib`, `os`, `re`, `json`, `hmac`, `time`, `subprocess`...).
- Thêm, đổi tên hoặc xóa hàm public / tool trong Atom phải cập nhật import & `__all__` tại Facade tương ứng (`app/sandbox.py`, `app/auth.py`, `app/main.py`).

---

## 2. Bản Đồ Chi Tiết 4 Facades + 24 Atom Modules

> **Đo 2026-11-22:** 24 atoms (`≤ 400` dòng/atom), 18 registered tools (`_REGISTERED_TOOLS`); ma trận guest 5/user 9/admin 18. Full suite **89/89 PASS (32.15s)** sau 2 vòng Audit (`tests/test_audit_round1.py` + `tests/test_audit_round2.py`), `csc.exe` & `node --check` exit 0.
> **Điều đã nói SAI → Đúng (`2026-11-22`):** Extension/Userscript trước Vòng 2 chỉ nhận 9/18 tools (vì `TOOLS_RE` cũ); `check_atomic_arch.py` trước Vòng 2 chỉ kiểm 9 tools; `bool("false") == True` trong `ui_routes.py`; Kill Switch quên tắt Funnel `/ui`; gate theo alias không chứng minh cách ly phải authorize canonical trước I/O.

### 2.1. Tầng Sandbox (`d:\Code\muse-bridge\app\sandbox_atoms\`) — Facade: `app/sandbox.py` (73 / ≤ 100 dòng)
| File Atom (Đường dẫn tuyệt đối) | Thực tế / Trần | Các hàm chính | File Test |
|---|---|---|---|
| `d:\Code\muse-bridge\app\sandbox_atoms\ntfs_and_roots.py` | 345 / ≤ 400 | `validate_raw_path`, `_join_profile_sub`, `resolve_safe_path`, `check_read_root`, `check_write_root`, `is_denied_repo`, `resolve_repo_root`, `list_profiles`, `visible_default_profile`, `resolve_profile_or_path` | `tests/test_sandbox_atoms.py`, `tests/test_audit_round1.py` |
| `d:\Code\muse-bridge\app\sandbox_atoms\deny_policy.py` | 82 / ≤ 400 | `is_denied_path`, `is_git_write_forbidden`, `is_git_read_forbidden`, `build_git_exclude_pathspecs` | `tests/test_sandbox_atoms.py`, `tests/test_audit_round1.py` |
| `d:\Code\muse-bridge\app\sandbox_atoms\diff_validator.py` | 87 / ≤ 400 | `extract_diff_paths`, `validate_unified_diff` | `tests/test_sandbox_atoms.py`, `tests/test_audit_round1.py` |
| `d:\Code\muse-bridge\app\sandbox_atoms\atomic_io_and_backup.py` | 149 / ≤ 400 | `compute_file_meta`, `detect_newline`, `create_backup_snapshot`, `prune_backups`, `atomic_write_text` | `tests/test_sandbox_atoms.py`, `tests/test_audit_round1.py` |

### 2.2. Tầng Auth & Audit (`d:\Code\muse-bridge\app\auth_atoms\`) — Facade: `app/auth.py` (77 / ≤ 90 dòng)
| File Atom (Đường dẫn tuyệt đối) | Thực tế / Trần | Các hàm chính | File Test |
|---|---|---|---|
| `d:\Code\muse-bridge\app\auth_atoms\token_and_rate.py` | 252 / ≤ 400 | `PUBLIC_PATHS`, `CORS_HEADERS`, `wrap_cors_send`, `send_cors_preflight`, `send_json_error` (`Retry-After` 429), `extract_client_ip`, `verify_bearer_token`, `resolve_token_identity`, `check_rate_limit`, `record_auth_failure`, `clear_auth_failures`, `is_ip_locked`, `_prune_dict_window` | `tests/test_auth_atoms.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` |
| `d:\Code\muse-bridge\app\auth_atoms\audit_logger.py` | 90 / ≤ 400 | `log_tool_call`, `log_auth_event` (`duration_ms >= 0.0`, field `user`) | `tests/test_auth_atoms.py`, `tests/test_audit_round2.py` |
| `d:\Code\muse-bridge\app\auth_atoms\user_store.py` | 159 / ≤ 400 | `READ_TOOLS`, `ADMIN_API_PATHS`, `is_admin_api_path`, `normalize_users`, `find_user_by_token`, `assert_user_active`, `assert_tool_allowed` | `tests/test_user_atoms.py`, `tests/test_audit_round1.py` |

### 2.3. Tầng MCP Tools (`d:\Code\muse-bridge\app\tool_atoms\`) — Facade: `app/main.py` (128 / ≤ 140 dòng)
| File Atom (Đường dẫn tuyệt đối) | Thực tế / Trần | Các tool / hàm chính | File Test |
|---|---|---|---|
| `d:\Code\muse-bridge\app\tool_atoms\read_fs_tools.py` | 213 / ≤ 400 | `repo_list`, `repo_read` (`_parse_int`, 20 MB limit, single read) | `tests/test_read_and_search_tools.py`, `tests/test_audit_round1.py` |
| `d:\Code\muse-bridge\app\tool_atoms\search_tools.py` | 179 / ≤ 400 | `repo_grep` (`--max-count`, skip dirs case-insensitive) | `tests/test_read_and_search_tools.py`, `tests/test_audit_round1.py` |
| `d:\Code\muse-bridge\app\tool_atoms\git_read_tools.py` | 179 / ≤ 400 | `repo_status`, `repo_diff` | `tests/test_read_and_search_tools.py`, `tests/test_audit_round1.py` |
| `d:\Code\muse-bridge\app\tool_atoms\write_tools.py` | 327 / ≤ 400 | `repo_write`, `repo_replace`, `repo_patch` | `tests/test_write_and_exec_tools.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` |
| `d:\Code\muse-bridge\app\tool_atoms\exec_tools.py` | 161 / ≤ 400 | `repo_test` | `tests/test_write_and_exec_tools.py`, `tests/test_audit_round1.py` |
| `d:\Code\muse-bridge\app\tool_atoms\delete_tools.py` | 184 / ≤ 400 | `repo_delete` (move → `logs/trash/`, chặn parent roots/cây `.git`/denied) | `tests/test_write_and_exec_tools.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` |
| `d:\Code\muse-bridge\app\tool_atoms\git_write_tools.py` | 240 / ≤ 400 | `repo_commit`, `repo_push` | `tests/test_write_and_exec_tools.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` |
| `d:\Code\muse-bridge\app\tool_atoms\move_tools.py` | 245 / ≤ 400 | `repo_move`, `repo_restore` | `tests/test_write_and_exec_tools.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` |
| `d:\Code\muse-bridge\app\tool_atoms\batch_tools.py` | 143 / ≤ 400 | `repo_read_many`, `repo_write_many` | `tests/test_write_and_exec_tools.py`, `tests/test_audit_round1.py` |
| `d:\Code\muse-bridge\app\tool_atoms\binary_tools.py` | 204 / ≤ 400 | `repo_read_binary`, `repo_write_binary` | `tests/test_write_and_exec_tools.py`, `tests/test_audit_round2.py` |

### 2.4. Tầng Web UI & Admin API (`d:\Code\muse-bridge\app\admin_atoms\`) — Facade: `app/main.py` (128 / ≤ 140 dòng)
| File Atom (Đường dẫn tuyệt đối) | Thực tế / Trần | Các hàm chính | File Test |
|---|---|---|---|
| `d:\Code\muse-bridge\app\admin_atoms\domain_and_funnel.py` | 229 / ≤ 400 | `detect_tailscale_info`, `update_tailscale_domain`, `control_funnel`, `rotate_bridge_token`, `execute_kill_switch` | `tests/test_admin_ui_and_api.py`, `tests/test_audit_round1.py` |
| `d:\Code\muse-bridge\app\admin_atoms\sandbox_and_backups.py` | 334 / ≤ 400 | `save_settings_to_disk`, `list_discovered_repos`, `update_sandbox_config`, `query_audit_logs` (`deque`), `unlock_client_ip`, `list_and_preview_backups` (`is_binary`), `restore_backup_file` | `tests/test_admin_ui_and_api.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` |
| `d:\Code\muse-bridge\app\admin_atoms\ui_routes.py` | 346 / ≤ 400 | `ADMIN_UI_HTML`, `register_admin_routes` (`_parse_bool`, security headers, `[::1]` loopback check) | `tests/test_admin_ui_and_api.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` |
| `d:\Code\muse-bridge\app\admin_atoms\profiles_and_browser.py` | 283 / ≤ 400 | `ensure_default_profiles`, `sync_roots_from_profiles`, `upsert_profile`, `toggle_profile_state`, `delete_profile`, `browse_directories` | `tests/test_admin_ui_and_api.py`, `tests/test_audit_round1.py` |
| `d:\Code\muse-bridge\app\admin_atoms\agent_kit_and_rest.py` | 333 / ≤ 400 | `_normalize_tool_and_args`, `_error_payload`, `execute_rest_tool`, `build_openapi_spec`, `build_agent_skill_markdown`, `build_userscript_js`, `register_agent_kit_routes` | `tests/test_admin_ui_and_api.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` |
| `d:\Code\muse-bridge\app\admin_atoms\users_admin.py` | 183 / ≤ 400 | `list_users`, `create_user`, `rotate_user_token`, `update_user`, `delete_user` | `tests/test_user_atoms.py`, `tests/test_audit_round1.py`, `tests/test_audit_round2.py` |
| `d:\Code\muse-bridge\app\admin_atoms\prompt_builder.py` | 91 / ≤ 400 | `VALID_MODES`, `build_agent_prompt(mode)` (strip BOM + CRLF frontmatter) | `tests/test_admin_ui_and_api.py`, `tests/test_audit_round1.py` |

---

## 3. Quy Trình Cứng 2 Cổng Khi Code & Tự Động Phục Hồi Phiên

### 3.0. Giao thức phục hồi phiên tự động (`tiếp tục` / `làm tiếp` / `next` / `continue`)
1. Chạy ngay `python d:\Code\muse-bridge\scripts\check_atomic_arch.py` (hoặc đọc `d:\Code\muse-bridge\PLAN.md` Mục 7 & Mục 13).
2. Lấy dòng cuối `LAST_HANDOFF` và **`NEXT_TASK`** (Task `- [ ]` đầu tiên chưa hoàn tất).
3. Thực thi ngay **`NEXT_TASK`** theo quy trình 2 Cổng bên dưới — **không hỏi lại người dùng**.

### 3.1. CỔNG 1 — Trước khi code (Pre-Code Gate)
1. **P1 (Định vị & Trần dòng):** Xác định đúng Atom trong Mục 2, kiểm tra số dòng hiện tại (< 400 dòng). Không viết nghiệp vụ vào Facade.
2. **P2 (Document-First):** Cập nhật trước vào `PLAN.md`, `SPEC.md` (signature/schema/mã lỗi), và `ATOMIC-ARCHITECTURE-GUIDE.md`/`AGENTS.md` (nếu đổi bảng Atom).
3. **P3 (Test-First / TDD RED):** Viết/sửa test trong `tests/test_*.py`, chạy `python -m pytest <file_test> -q` xác nhận fail đỏ đúng lý do trước khi viết code vào `app/*_atoms/`.

### 3.2. CỔNG 2 — Sau khi code xong (Post-Code Gate)
1. **S1:** Chạy `python d:\Code\muse-bridge\scripts\check_atomic_arch.py` → bắt buộc `ATOMIC_ARCHITECTURE_GUARD_OK` (đồng thời xác nhận `Handoff Log` khớp với Checklist).
2. **S2:** Chạy `python -m pytest -v` → bắt buộc `100% PASS`, `0 skipped`, `0 errors`.
3. **S3:** Cập nhật đầy đủ `CHANGELOG.md`, `SPEC.md`, `README.md` (badge `Tests: N/N Passing` khớp S2 + số đo thật), `docs/ATOMIC-ARCHITECTURE-GUIDE.md` & `AGENTS.md` (cập nhật số dòng thực tế của từng Atom), và **`PLAN.md`** (tick `[x]` cho Task vừa xong ở Mục 7, ghi 1 dòng nối tiếp vào cuối Mục 13 `Handoff Log`, cập nhật Mục 11).
4. **S4:** Chạy `python d:\Code\muse-bridge\scripts\sync_repo_rules.py` để đồng bộ `AGENTS.md` ra `.clinerules`, `.cursorrules`, `CLAUDE.md`, `GEMINI.md`; khớp `VERSION` mọi nơi.
5. **S5:** Chạy `python d:\Code\muse-bridge\scripts\check_atomic_arch.py --require-docs-touched` (và `python ~/.agent-rules/check_docs_sync.py --all` khi có git) → exit `0`.

### 3.3. Kịch bản tách Atom khi vượt trần 400 dòng
1. Tạo file Atom mới cùng thư mục (`app/<nhom>_atoms/<ten_moi>.py`) và chuyển nhóm hàm liên kết chặt chẽ sang, giữ đủ stdlib `import` ở đầu file.
2. Cập nhật `_attach_atoms()` + `__all__` tại Facade gốc (`app/sandbox.py`, `app/auth.py`, hoặc `app/main.py`).
3. Cập nhật bảng Atom trong `docs/ATOMIC-ARCHITECTURE-GUIDE.md` và `AGENTS.md`, chạy `python scripts/sync_repo_rules.py`, rồi chạy `python scripts/check_atomic_arch.py`.

---

## 4. Lệnh Kiểm Chứng Copy-Paste & Điều Kiện Dừng

### 4.1. Lệnh kiểm chứng hàng ngày (chạy tại `d:\Code\muse-bridge`)

```powershell
python d:\Code\muse-bridge\scripts\sync_repo_rules.py --check
python d:\Code\muse-bridge\scripts\check_atomic_arch.py
python -m pytest -v
```

Khi đã code xong chuẩn bị báo cáo / commit:

```powershell
python d:\Code\muse-bridge\scripts\check_atomic_arch.py --require-docs-touched
```

### 4.2. Điều kiện dừng (Stop Conditions)
- **DỪNG NGAY** nếu `sync_repo_rules.py --check` báo `LỆCH NỘI DUNG` hoặc `THIẾU FILE`: chạy lại `python scripts/sync_repo_rules.py` (cấm sửa tay `.clinerules`, `.cursorrules`, `CLAUDE.md`, `GEMINI.md`).
- **DỪNG NGAY** nếu `check_atomic_arch.py` in `VIOLATION: Facade ...` hoặc `VIOLATION: Atom ... > 400 lines`: chuyển logic vào Atom hoặc tách đôi Atom trước khi tiếp tục.
- **DỪNG NGAY** nếu `check_atomic_arch.py` in `VIOLATION: inspect.getmodule ...` hoặc `2-line wrapper`: bỏ wrapper, gắn trực tiếp `cls.m = atom_mod.m` trong `_attach_atoms()`.
- **DỪNG NGAY** nếu `check_atomic_arch.py --require-docs-touched` báo thiếu cập nhật docs sau khi chạm `app/` hoặc `tests/`.

---

## 5. Phần Chưa Làm / Chưa Verify

- **Audit & Hardening 2 Vòng (`2026-11-22`, [`AUDIT-REPORT-2026-11-22.md`](file:///d:/Code/muse-bridge/docs/AUDIT-REPORT-2026-11-22.md)):** full suite **89/89 PASS** trong **32.15s** (`0 skipped/errors`), `csc.exe` biên dịch `MuseBridgeTray.exe` exit 0, `node --check` 4/4 file JS exit 0, `check_atomic_arch.py --strict-code` PASS. **Chưa verify:** chạy thử Chrome Extension/Userscript mới (18 tools) trực tiếp trên tab chat, mở thử GUI `MuseBridgeTray.exe` mới trên Windows Tray, kiểm Funnel từ VM ngoài sau đợt vá, và chưa `git commit`/`git push`.
0. **UI prompt User/Profile (2026-11-21):** full suite **71/71 PASS** trong **28.41s**, 0 skipped/errors; test Node cần trong PATH (mốc lịch sử). Đã xem render prompt trên Dashboard localhost; clipboard chỉ kiểm mock, browser click MCP timeout nên chưa nghiệm thu mọi thao tác/chế độ hoặc hội thoại agent bên ngoài. Số dòng routing được đo lại từ source, không đổi Atom.
1. **Git repository & Pre-commit Hook:** Đã khởi tạo Git (`main`) tại `d:\Code\muse-bridge`, cài `scripts/install_git_hooks.py` (`core.hooksPath = scripts/git-hooks` chạy `check_atomic_arch.py --strict-code --require-docs-touched`, `check_docs_sync.py`, badge `README.md` và `pytest`), và sẵn sàng commit/push.
2. **Đã nghiệm thu đa Agent & Web Chat (đủ 4 nền tảng chính):** Meta Muse VM qua Tailscale Funnel `/mcp` PASS 9/9 tools + chặn `.env`/`providers.json`; ChatGPT Web (`chatgpt.com`) PASS `repo_list`/`repo_replace`/`repo_read`; Gemini Web (`gemini.google.com`) PASS **9 lệnh Auto-Run liên tiếp trong 61 giây** (`logs/calls.jsonl` dòng 103–111); Claude Web (`claude.com`, `v0.4.6`) PASS **Auto-Run hoàn chỉnh** gồm `repo_list`, `repo_read`, và ánh xạ `repo_search`/`query` → `repo_grep` (`logs/calls.jsonl` dòng 112–123); chỉ còn `aistudio.google.com`, `chat.deepseek.com`, `grok.com` chưa bấm thử trực tiếp trên trình duyệt.
3. **System Tray & Windows Autostart (`v0.4.1`):** Thêm `tray.py` (entrypoint pystray + uvicorn thread), `tray.cmd`, `app/static/tray_icon.png` (64×64), `pystray>=0.19.5` & `Pillow>=12.0.0` trong `requirements.txt`. Menu tray: Start/Stop Server, Open Web UI, View Logs, Funnel ON/OFF, Auto-start with Windows (registry `HKCU\...\Run`), Kill Switch, Exit.

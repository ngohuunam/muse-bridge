# PLAN — MCP bridge cho Muse sửa file trên máy này

> **🤖 FOR AGENT — REQUIRED EXECUTION MODE: AUTONOMOUS HANDOFF MODE (`tiếp tục` / `làm tiếp` / `next` / `continue`)**
> Khi người dùng bắt đầu session mới hoặc chỉ gõ `"tiếp tục"`, `"làm tiếp"`, `"next"`, `"continue"`:
> 1. **CẤM HỎI LẠI NGƯỜI DÙNG** ("bạn muốn làm gì?", "bắt đầu từ đâu?").
> 2. Chạy `python d:\Code\muse-bridge\scripts\check_atomic_arch.py` hoặc đọc trực tiếp **Mục 7 (Bảng Điều Khiển Tiến Độ)** và dòng cuối của **Mục 13 (`📝 Nhật Ký Thực Thi / Handoff Log`)** trong file này.
> 3. Xác định **Task đầu tiên mang dấu `- [ ]`** (chưa tick) và thực thi ngay lập tức theo đúng **Quy Tắc Cứng 2 Cổng (Pre-Code Gate P1–P3 → Code → Post-Code Gate S1–S5)**.
> 4. Sau khi lệnh kiểm chứng của Task đó `PASS`:
>    - Đổi `- [ ]` thành `- [x]` tại Mục 7 của `d:\Code\muse-bridge\PLAN.md`.
>    - Ghi thêm **1 dòng vào cuối Mục 13 (`Handoff Log`)** theo định dạng:
>      `- [YYYY-MM-DD HH:MM] Task X.Y: <file vừa tạo/sửa> | Verify: <lệnh & kết quả PASS> | Next: Task X.Z (<mô tả ngắn>)`

**Trạng thái:** KẾ HOẠCH v3 (Thiết kế toàn diện theo triết lý **Atomic Architecture · Agent-First · Document-First · Test-First**, đã audit & vá 11 bugs + tích hợp 10 cải tiến; đã xong `Task 1.0`, chờ `Task 1.1`), chưa viết code Python.
**Ngày lập:** 2026-11-18.
**Cập nhật lần cuối:** 2026-11-18 (v3 — Tái thiết kế cây thư mục & kiến trúc Thin Facades + 11 Atom Modules + TDD + Agent-First Docs; đính chính `mcp 1.26.0`).
**Người ra yêu cầu:** Nam NH.
**Nguồn yêu cầu:** Muse (muse.ai) tự trả lời rằng nó làm được nếu có MCP server, hoặc một protocol qua internet/Tailscale.

---

## 1. Mục tiêu

Cho **Muse đang chạy trong Secure VM của Meta** (cloud, không phải máy này) gọi được tool
và **sửa file thật trên máy Windows này**, qua MCP over HTTPS công khai, trên một kiến trúc
dễ bảo trì cho AI Agent (**Atom-First · Agent-First · Document-First · Test-First**).

**Không phải mục tiêu:**

- Không đổi router `smart-ai-router`, không thêm provider `meta`, không hạ tầng lại đường
  cookie + Noise/WSS (đường đó là text-only, không có kênh tool — xem §2).
- Không cài Muse Code CLI, không chạy model local.
- Không cấp shell tự do. Chỉ 9 tool có allowlist.

---

## 2. Vì sao phải là MCP + Funnel (bằng chứng, không phải phỏng đoán)

| Sự thật | Bằng chứng (đo trên máy ngày 2026-11-18) |
|---|---|
| Đường cookie `muse.ai` + Noise/WSS **không có kênh tool** | `app/adapters/upstream_atoms/muse_client.py::build_request_items` chỉ dựng `{"type":"image"}` và `{"type":"text"}`; repo tham chiếu `D:/Github/muse2api` biến `MUSE2API_TOOL_PROTOCOL` chỉ **nhét schema tool vào text prompt**, trả về text thuần |
| Consumer app Muse **không có ô nhập MCP URL** | Guidelines chỉ có connector nội bộ + custom connector; không có field MCP |
| Nhưng Muse **tự viết được custom connector** gọi MCP qua `streamable HTTP` bằng SDK chính thức, rồi lưu thành skill | Muse trả lời trực tiếp cho Nam NH; tài liệu third-party ghi cùng cơ chế |
| Muse gọi từ **cloud của Meta**, nên endpoint phải là **HTTPS công khai** — localhost hoặc VPN riêng không tới được | Connector guidelines + bài phân tích MCP cho Muse |
| Máy này **đã có Tailscale Funnel bật sẵn** | `tailscale funnel status` (đo lúc `2026-11-18 09:50`): `https://nhn-lenovo.tail2f8d1e.ts.net (Funnel on) \|-- / proxy http://127.0.0.1:8788`; thêm `:8999 (tailnet only) \|-- / proxy http://127.0.0.1:8999` |
| Phiên bản công cụ & SDK thực tế trên system Python | Đo lúc `2026-11-18 09:50`: `mcp 1.26.0` (đính chính lỗi ghi nhầm "MCP 2.0.0" ở bản nháp v2; protocol version `2025-06-18`), `uvicorn 0.41.0`, `pytest 9.0.2`, `ripgrep (rg) 15.2.0` |
| Class & API thật của gói `mcp 1.26.0` | Kiểm tra trực tiếp bằng `inspect`: không tồn tại `mcp.server.mcpserver.MCPServer`; class thật là `mcp.server.fastmcp.FastMCP` với `streamable_http_app(self) -> Starlette` (không nhận tham số; `streamable_http_path="/mcp"` truyền vào `FastMCP.__init__`) |
| `FastMCP` tự bật `TransportSecuritySettings` khi `host="127.0.0.1"` | Mã nguồn `FastMCP.__init__`: khi `transport_security is None` và `host in ("127.0.0.1", "localhost", "::1")`, SDK đặt `allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"]` → mọi request qua Funnel (`Host: nhn-lenovo.tail2f8d1e.ts.net`) sẽ bị chặn `421` nếu không khai báo `TransportSecuritySettings` tường minh |

Kết luận: **Tailscale Funnel là cầu đúng** — nó biến một port local thành HTTPS công khai có
cert hợp lệ, nên VM của Meta gọi được, còn code thì chạy trên máy này.

---

## 3. Kiến trúc

```
Muse (Secure VM của Meta, internet)
   │  HTTPS + Authorization: Bearer <token>
   ▼
https://nhn-lenovo.tail2f8d1e.ts.net/mcp      ← Tailscale Funnel (port 443, cert thật)
   │  proxy tới http://127.0.0.1:8931/mcp      (giữ nguyên prefix /mcp)
   ▼
server.py (≤35 dòng) → app/main.py (FastMCP stateless_http=True, json_response=True, port 8931, bind 127.0.0.1)
   │  Host whitelist → IP brute-force guard (auth_atoms) → Bearer constant-time → Rate limit 60/phút
   │  → app/tool_atoms/* (9 tools) → app/sandbox.py + app/sandbox_atoms/* (read_roots / write_roots / NTFS / backup)
   ▼
D:/Code (read_roots, trừ denied_repos)  |  D:/Code/smart-ai-router, D:/Code/muse-bridge (write_roots)
```

Funnel hiện có path gốc `/` → `http://127.0.0.1:8788` (dịch vụ khác, **không được đụng**). Bridge
chiếm path riêng `/mcp` và proxy sang `http://127.0.0.1:8931/mcp` (bắt buộc kèm hậu tố `/mcp` ở đích).

---

## 4. Quyết định thiết kế cốt lõi

1. **Dùng đúng `FastMCP` của `mcp 1.26.0` có sẵn** (`mcp.server.fastmcp.FastMCP`, `uvicorn 0.41.0` trên system Python — không tồn tại `MCPServer`):
   - Khởi tạo với `streamable_http_path="/mcp"`, `stateless_http=True`, `json_response=True` để cả custom connector của Muse lẫn `curl` 1-request hoạt động không cần `Mcp-Session-Id` và trả JSON chuẩn.
   - Cấu hình tường minh `TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=["127.0.0.1:*", "localhost:*", "nhn-lenovo.tail2f8d1e.ts.net", "nhn-lenovo.tail2f8d1e.ts.net:*"])` để Funnel không bị chặn `HTTP 421`.
   - Gắn middleware auth/rate-limit trực tiếp lên `Starlette` app do `mcp.streamable_http_app()` trả về (hoặc qua `token_verifier`) để bảo toàn `lifespan=lambda app: self.session_manager.run()`, **cấm** bọc ngoài bằng Starlette app mới làm mất lifespan.
   - Đăng ký route nội bộ `GET /healthz` (`custom_route`) ngay trong `app/main.py` để kiểm tra tiến trình sống mà không lộ thông tin nhạy cảm.
2. **Bind `127.0.0.1:8931`**, chỉ Funnel ra ngoài. Không mở port trên LAN.
3. **Auth 2 lớp & Chống Brute-force (`app/auth.py` + `app/auth_atoms/`)**:
   - Bearer token cố định (random 32 byte hex), so sánh constant-time (`hmac.compare_digest`).
   - Giới hạn tốc độ 2 tầng: tối đa **60 call/phút/token** cho request hợp lệ; đồng thời theo dõi IP nguồn (đọc `X-Forwarded-For` hợp lệ từ loopback Funnel hoặc peer IP), khoá tạm **60 giây sau 5 lần sai token liên tiếp** và ghi audit `status="auth_failed"`.
4. **Path sandbox fail-closed phân tách quyền Đọc / Ghi + Chống lách trên Windows NTFS (`app/sandbox.py` + `app/sandbox_atoms/`)**:
   - **Tách `read_roots` và `write_roots` + `denied_repos`:** `read_roots = ["D:/Code"]` (trừ danh sách `denied_repos` chứa dự án dữ liệu khách hàng nhạy cảm như An Cường/VRG nếu có); `write_roots = ["D:/Code/smart-ai-router", "D:/Code/muse-bridge"]`.
   - **Chuẩn hoá & Chống NTFS bypass:** Chặn null byte (`\x00`), chặn Alternate Data Streams `::$DATA` (từ chối dấu `:` ở bất kỳ vị trí nào sau ký tự ổ đĩa `C:`/`D:`), từ chối trailing dot/space ở tên file, resolve toàn bộ bằng `Path.resolve(strict=...)` (khử 8.3 short name như `PROVID~1.JSO` và symlink/junction trước khi kiểm tra allowlist & deny list).
   - **Bảo vệ `.git/**` chống RCE:** Cấm tuyệt đối mọi thao tác **ghi** vào `.git/**` (đặc biệt `.git/hooks/**`, `.git/config`, `.git/modules/**`) và cấm đọc `.git/config` / `.git/hooks/**` để ngăn leo thang đặc quyền thực thi lệnh khi chạy `git` / `pytest`.
5. **Optimistic Concurrency & Bảo toàn file toàn diện:**
   - `repo_read` luôn trả về metadata `{sha256, total_lines, size_bytes, truncated}`.
   - Cả `repo_write` (khi file đã tồn tại) và `repo_replace` **bắt buộc** kiểm tra `expected_sha256`; mọi tool ghi (`repo_write`, `repo_replace`, `repo_patch`) đều trả về `new_sha256` sau khi ghi để Muse chỉnh tiếp mà không cần đọc lại.
   - Ghi atomic bằng `tempfile.NamedTemporaryFile(..., dir=target.parent)` + `os.replace`, giữ nguyên kiểu xuống dòng gốc (`CRLF` vs `LF`) của file (hoặc tôn trọng `.gitattributes`).
   - Tự động lưu bản **backup snapshot** vào `logs/backups/<ts>_<sha8>_<filename>` (giữ tối đa 100 bản mới nhất) trước mỗi lần sửa/ghi đè.
6. **Không có tool shell tự do**. Chỉ `repo_test()` chạy `pytest` với đường dẫn trong `tests/` của repo được chọn:
   - Làm sạch biến môi trường (`env`): xoá `MUSE_BRIDGE_TOKEN` và mọi biến có chữ `KEY` / `TOKEN` / `SECRET` / `PASSWORD` khỏi env con.
   - Chạy với `-p no:cacheprovider`, timeout mặc định `300s`, trên Windows khi timeout phải diệt cả cây tiến trình bằng `taskkill /F /T /PID <pid>`.
7. **Chuẩn hoá `ToolAnnotations` của `mcp 1.26.0` (protocol `2025-06-18`):** Gắn tường minh `readOnlyHint`, `destructiveHint`, `idempotentHint` (và `openWorldHint`) lên từng tool để Muse nhận diện chính xác nhóm Read vs Write/Exec.
8. **Chống tràn ngữ cảnh / DoS ở nhóm Read:** Giới hạn kích thước output tối đa **64 KB / response**; `repo_grep` dùng `rg` (`15.2.0`) với `--max-filesize 2M`, loại trừ `.git`, `node_modules`, `.venv`, `__pycache__`, timeout `10s`.
9. **Audit log mọi lần gọi** ra JSONL (`logs/calls.jsonl`: `ts`, `ip`, `tool`, `repo`, `path`, `bytes`, `sha256_before`, `sha256_after`, `status`, `reason`, `duration_ms`). Không log nội dung file, chỉ log hash + độ dài + lý do từ chối.
10. **Kill switch 1-click:** Script `stop-and-revoke.cmd` chạy tuần tự `tailscale funnel --set-path /mcp off`, diệt process giữ port `8931`, và xoá/rotate `MUSE_BRIDGE_TOKEN`.

---

## 4B. Thiết kế theo 4 Trụ Cột: Atom · Agent-First · Document-First · Test-First

Toàn bộ dự án `D:/Code/muse-bridge` được tổ chức theo triết lý kiến trúc nguyên tử đã chứng minh hiệu quả ở `D:/Code/smart-ai-router`, tinh chỉnh cho quy mô MCP server gọn nhẹ, bảo mật cao và tự kiểm chứng hoàn toàn.

### 4B.1. Trụ cột 1 — Kiến Trúc Nguyên Tử (Atomic Architecture — Rules A1–A6)

Phân rã mã nguồn thành **4 Thin Facades + 1 Entrypoint mỏng + 11 Atom Modules** (toàn bộ nằm trong `app/`):

#### Sáu Quy Tắc Cứng (Mandatory Rules A1–A6)

1. **A1 — CẤM viết logic nghiệp vụ vào 4 file Facade & Entrypoint:**
   - `server.py` (**≤ 35 dòng**): chỉ nạp `.env` và gọi `uvicorn.run("app.main:app", host="127.0.0.1", port=...)`.
   - `app/config.py` (**≤ 90 dòng**): khai báo `VERSION = "0.1.0"`, `BridgeSettings` nạp từ `config.json` & `.env`.
   - `app/sandbox.py` (**≤ 100 dòng**): khai báo class `PathSandbox`, gắn method từ `app/sandbox_atoms/` bằng `_attach_atoms()`, khởi tạo singleton `sandbox`, re-export `__all__`.
   - `app/auth.py` (**≤ 90 dòng**): khai báo class `BridgeAuthGuard` + ASGI middleware gắn trực tiếp lên `Starlette` app (giữ nguyên `lifespan`), gắn method từ `app/auth_atoms/`, khởi tạo singleton `auth_guard`, re-export `__all__`.
   - `app/main.py` (**≤ 140 dòng**): khởi tạo `FastMCP("muse-bridge", ...)`, giữ tĩnh route `GET /healthz`, đăng ký 9 tools từ `app/tool_atoms/` kèm `ToolAnnotations`, xuất `app = mcp.streamable_http_app()`, và re-export cả 9 hàm tool trong `__all__`.
2. **A2 — Trần kích thước mỗi file Atom ≤ 400 dòng (lý tưởng 80–280 dòng):**
   - Mọi AI Agent đọc trọn 1 file Atom trong **1 lần gọi `read_file` duy nhất**. Nếu thêm code khiến file Atom vượt **400 dòng**, bắt buộc tách thành 2 file Atom nhỏ hơn và gắn lại vào Facade.
3. **A3 — Bound Method Assignment (`cls.m = atom_mod.m`), CẤM bọc Wrapper 2 dòng:**
   - Gắn trực tiếp hàm từ module Atom vào `PathSandbox` và `BridgeAuthGuard` trong `_attach_atoms()`. Tuyệt đối không viết hàm bọc `def m(self, ...): return atom.m(self, ...)` để bảo toàn `inspect.getsource()` và `inspect.getmodule()`.
4. **A4 — Gọi nội bộ qua `self.<method>()`:**
   - Bên trong method của `PathSandbox` hoặc `BridgeAuthGuard`, mọi lời gọi tới method khác của cùng class (dù cùng file Atom hay khác file Atom) phải đi qua `self.<method>(...)` để không làm trượt `monkeypatch.setattr`.
5. **A5 — Truy xuất Singleton qua Module Facade Gốc:**
   - Trong `app/tool_atoms/*.py`, bắt buộc gọi `import app.sandbox as _sb_mod; _sb_mod.sandbox...` và `import app.auth as _auth_mod; _auth_mod.auth_guard...` (cấm `from app.sandbox import sandbox`) để bảo toàn `monkeypatch` trong unit test.
6. **A6 — Tự import đủ thư viện chuẩn & Re-export tại Facade:**
   - Mỗi file Atom tự `import` đủ thư viện chuẩn (`hashlib`, `os`, `re`, `json`, `hmac`, `time`, `subprocess`...) ở đầu file; thêm/xóa/đổi tên hàm public hoặc tool phải cập nhật `__all__` ở Facade tương ứng.

#### Bản Đồ Phân Rã 11 File Atom (`app/*_atoms/`)

| Nhóm & Facade | File Atom (Đường dẫn tuyệt đối) | Trần dòng | Trách nhiệm & Các hàm chính |
|---|---|---|---|
| **Sandbox Atoms** (`app/sandbox.py`) | `d:\Code\muse-bridge\app\sandbox_atoms\ntfs_and_roots.py` | ≤ 250 | `validate_raw_path`, `resolve_safe_path`, `check_read_root`, `check_write_root`, `is_denied_repo` (chặn `\x00`, NTFS ADS `:` sau ổ đĩa, trailing dot/space, 8.3 short name, symlink ra ngoài root) |
| | `d:\Code\muse-bridge\app\sandbox_atoms\deny_policy.py` | ≤ 220 | `is_denied_path`, `is_git_write_forbidden`, `is_git_read_forbidden`, `build_git_exclude_pathspecs` (chặn `.env*`, `providers.json`, `*oauth*`, `*token*`, `*cookie*`, `*.pem`, `*.key`, `id_rsa*`, `*.sqlite*`, `*.db*`, cấm ghi `.git/**`, cấm đọc `.git/config` & `.git/hooks/**`) |
| | `d:\Code\muse-bridge\app\sandbox_atoms\diff_validator.py` | ≤ 200 | `extract_diff_paths`, `validate_unified_diff` (parse `--- a/`, `+++ b/`, `rename from/to`, chặn mode `120000` symlink, kiểm tra mọi path trong diff với `write_roots` & `deny_policy`) |
| | `d:\Code\muse-bridge\app\sandbox_atoms\atomic_io_and_backup.py` | ≤ 250 | `compute_file_meta`, `detect_newline`, `create_backup_snapshot`, `prune_backups`, `atomic_write_text` (trả `{sha256, total_lines, size_bytes}`, xoay vòng ≤ 100 file trong `logs/backups/`, ghi `NamedTemporaryFile` + `os.replace` giữ nguyên `CRLF`/`LF`) |
| **Auth & Audit Atoms** (`app/auth.py`) | `d:\Code\muse-bridge\app\auth_atoms\token_and_rate.py` | ≤ 220 | `extract_client_ip`, `verify_bearer_token`, `check_rate_limit`, `record_auth_failure`, `is_ip_locked` (`hmac.compare_digest`, 60 req/phút/token, khoá IP 60s sau 5 lần sai liên tiếp) |
| | `d:\Code\muse-bridge\app\auth_atoms\audit_logger.py` | ≤ 180 | `log_tool_call`, `log_auth_event` (ghi JSONL nguyên tử vào `logs/calls.jsonl`: `ts`, `ip`, `tool`, `repo`, `path`, `bytes`, `sha256_before`, `sha256_after`, `status`, `reason`, `duration_ms` — cấm log secret/nội dung file) |
| **Tool Atoms** (`app/main.py`) | `d:\Code\muse-bridge\app\tool_atoms\read_fs_tools.py` | ≤ 240 | `repo_list`, `repo_read` (ẩn file deny list & `denied_repos`, trả kèm `{sha256, total_lines, size_bytes, truncated}`, cắt ngưỡng ≤ 64 KB) |
| | `d:\Code\muse-bridge\app\tool_atoms\search_tools.py` | ≤ 220 | `repo_grep` (gọi `rg --json` hoặc `--line-number` với `--max-filesize 2M`, loại trừ `.git`/`node_modules`/`.venv`/`__pycache__`, hậu kiểm từng match qua `sandbox`, timeout `10s`, ≤ 64 KB) |
| | `d:\Code\muse-bridge\app\tool_atoms\git_read_tools.py` | ≤ 220 | `repo_status`, `repo_diff` (chạy trong `repo` thuộc allowlist, truyền pathspec loại trừ deny list + lọc các khối file nhạy cảm khỏi output, ≤ 64 KB) |
| | `d:\Code\muse-bridge\app\tool_atoms\write_tools.py` | ≤ 320 | `repo_write`, `repo_replace` (single & multi-edit `edits=[{old,new,count}]` nguyên tử trong RAM), `repo_patch` (`validate_unified_diff` → backup → `git apply --check` → `git apply`); tất cả bắt buộc `expected_sha256` (cho write/replace) và trả `new_sha256` |
| | `d:\Code\muse-bridge\app\tool_atoms\exec_tools.py` | ≤ 220 | `repo_test` (chỉ nhận path trong `tests/` của `repo`, chạy `pytest -p no:cacheprovider`, làm sạch env chứa `TOKEN`/`KEY`/`SECRET`/`PASSWORD`, timeout `300s`, kill cây tiến trình bằng `taskkill /F /T /PID`) |

### 4B.2. Trụ cột 2 — Agent-First (Thiết kế cho AI Agent đọc, định vị & tự kiểm)

- **Đã ban hành & kích hoạt Rule Cứng 2 Cổng (Pre-Code Gate & Post-Code Gate):**
  - **`AGENTS.md`** (nguồn sự thật duy nhất) đồng bộ tất định qua **`scripts/sync_repo_rules.py`** ra 4 file rule đa agent: **`.clinerules`**, **`.cursorrules`**, **`CLAUDE.md`**, **`GEMINI.md`**.
  - **Cổng 1 — Trước khi code (Pre-Code Gate, `P1 → P2 → P3`):** Định vị đúng Atom & kiểm trần dòng `≤ 400` (`P1`) → cập nhật trước `PLAN.md`, `SPEC.md`, `ATOMIC-ARCHITECTURE-GUIDE.md`/`AGENTS.md` (`P2`) → viết/sửa test đỏ TDD RED trong `tests/` (`P3`) trước khi đụng vào `app/*_atoms/`.
  - **Cổng 2 — Sau khi code xong (Post-Code Gate, `S1 → S2 → S3 → S4 → S5`):** Chạy `scripts/check_atomic_arch.py` (`S1`) → chạy `python -m pytest -v` 100% PASS (`S2`) → cập nhật đầy đủ `CHANGELOG.md`, `SPEC.md`, `README.md` (badge khớp `N/N`), `ATOMIC-ARCHITECTURE-GUIDE.md`, `AGENTS.md`, `PLAN.md` (`S3`) → chạy `scripts/sync_repo_rules.py` & đồng bộ `VERSION` (`S4`) → chạy `scripts/check_atomic_arch.py --require-docs-touched` & `check_docs_sync.py --all` (`S5`).
- **`docs/ATOMIC-ARCHITECTURE-GUIDE.md`:** Tài liệu chuẩn Agent-Read (Global Rule §2) gồm:
  - **Mục 0 — Bảng "Điều đã làm / đã nói SAI → Số đúng":** Ghi nhận toàn bộ 11 bugs bản nháp v1 VÀ đính chính lỗi ghi nhầm `"MCP 2.0.0"` ở v2 thành phiên bản đo thật **`mcp 1.26.0` (protocol `2025-06-18`)**.
  - **Lệnh kiểm chứng 1 giây copy-paste được:** `python scripts/check_atomic_arch.py` (kiểm đồng bộ rule đa agent, trần dòng 4 Facades + `server.py` + 11 Atoms, `inspect.getmodule`, AST chống wrapper ở Facade, `__all__`, và khớp `VERSION` giữa code với docs).
  - **Điều kiện dừng (Stop Conditions):** Dừng ngay khi có `VIOLATION: Rule file ...`, `VIOLATION: Facade ...`, `VIOLATION: Atom ... > 400 lines`, hoặc thiếu cập nhật docs.
  - **Mục "Chưa làm / Chưa verify":** Luôn ghi trung thực những gì chưa kiểm chứng trên máy hoặc qua internet.

### 4B.3. Trụ cột 3 — Document-First (Viết đặc tả & hợp đồng trước khi viết code)

- Mọi schema JSON-RPC, 9 tool signatures, mã lỗi chuẩn (`outside_allowed_roots`, `denied_path`, `invalid_ntfs_path`, `git_write_forbidden`, `sha256_mismatch`, `auth_failed`, `rate_limited`, `ip_locked`, `timeout_killed`), giới hạn 64 KB, quy tắc NTFS và contract của 4 Facades + 11 Atoms được chốt xong trong **Bộ Tứ Tài Liệu (`SPEC.md`, `AGENTS.md`, `README.md`, `CHANGELOG.md`) + `docs/ATOMIC-ARCHITECTURE-GUIDE.md`** ở **Pha 1** — trước khi tạo code thực thi.
- Cơ chế cưỡng chế tự động hai lớp: `scripts/check_atomic_arch.py --require-docs-touched` kiểm ngay sau mỗi lượt code và `scripts/install_git_hooks.py` cài `scripts/git-hooks/pre-commit` (chặn commit nếu đổi code mà không cập nhật docs/changelog, sai version, vi phạm `check_atomic_arch.py`, hoặc fail `pytest`), đồng bộ cùng `~/.agent-rules/check_docs_sync.py`.

### 4B.4. Trụ cột 4 — Test-First (TDD: Viết test đỏ trước, viết Atom làm xanh sau)

- Viết đầy đủ **6 file test** trong `tests/` ở **Pha 2** (chạy `pytest` xác nhận FAIL đỏ trên skeleton `NotImplementedError`) trước khi triển khai thân hàm 11 Atoms ở **Pha 3**:
  1. `tests/test_atomic_architecture.py`: Tự động kiểm tra Rules A1–A6 (trần dòng `server.py` ≤ 35, `config.py` ≤ 90, `sandbox.py` ≤ 100, `auth.py` ≤ 90, `main.py` ≤ 140, 11 Atoms ≤ 400; `inspect.getmodule`; `inspect.getsource` không phải wrapper 2 dòng; `__all__`; đồng bộ `VERSION` giữa `app/config.py` và `README.md`/`SPEC.md`/`CHANGELOG.md`).
  2. `tests/test_sandbox_atoms.py`: Test `read_roots` vs `write_roots`, `denied_repos`, `../../` traversal, null byte `\x00`, NTFS `::$DATA`, 8.3 short name (`PROVID~1.JSO`), trailing dot/space, symlink escape, `.git/hooks/*`, `.git/config`, `.env*`, `providers.json`, `validate_unified_diff` (kể cả mode `120000` và rename sang path bị cấm), atomic write giữ nguyên `CRLF`/`LF` & xoay vòng ≤ 100 backups.
  3. `tests/test_auth_atoms.py`: Test Bearer constant-time, IP extraction (`X-Forwarded-For` từ loopback Funnel vs kết nối trực tiếp), rate limit 60 req/phút, brute-force IP lock 60s sau 5 lần sai liên tiếp, và `audit_logger` JSONL (không chứa secret hay file content).
  4. `tests/test_read_and_search_tools.py`: Test `repo_list`, `repo_read` (`sha256`, `total_lines`, `size_bytes`, `truncated`), `repo_grep` (`rg`, `--max-filesize 2M`, loại trừ deny list), `repo_status`, `repo_diff` (chứng minh không rò rỉ diff của `providers.json`/`.env`, giới hạn ≤ 64 KB).
  5. `tests/test_write_and_exec_tools.py`: Test `repo_write` (tạo mới + ghi đè đòi `expected_sha256` + trả `new_sha256`), `repo_replace` (single & multi-edit nguyên tử rollback nếu 1 edit không khớp), `repo_patch` (chặn diff đụng deny list/symlink, trả danh sách `{path, new_sha256}`), `repo_test` (chặn path ngoài `tests/`, xoá env secret `KEY`/`TOKEN`/`SECRET`/`PASSWORD`, timeout `taskkill /F /T /PID`).
  6. `tests/test_mcp_http_e2e.py`: Test ASGI qua `Starlette TestClient` / `httpx` cho `GET /healthz`, `POST /mcp` (`initialize`, `tools/list` trả đúng 9 tools + `annotations` không đòi `Mcp-Session-Id`, `tools/call`), auth `401`/`429`, và `TransportSecuritySettings` với header `Host: nhn-lenovo.tail2f8d1e.ts.net` (chứng minh không bị `421 Invalid Host header`).

---

## 5. Tool surface (9 tool chính thức)

Phân loại theo guideline của Meta + gắn `ToolAnnotations` của MCP SDK `1.26.0` (protocol `2025-06-18`) để Muse hiện đúng hộp thoại approval.

**Read (`readOnlyHint=True`, `destructiveHint=False`, `idempotentHint=True`, không cần approval):**

| Tool | Atom sở hữu | Tham số | Giới hạn & Bảo vệ |
|---|---|---|---|
| `repo_list` | `tool_atoms/read_fs_tools.py` | `path`, `depth=1` | tối đa 500 entry, response `≤ 64 KB`, ẩn toàn bộ file trong deny list & `denied_repos` |
| `repo_read` | `tool_atoms/read_fs_tools.py` | `path`, `offset=1`, `limit=400` | tối đa 2000 dòng/lần, response `≤ 64 KB`, **luôn trả kèm `{sha256, total_lines, size_bytes, truncated}`** |
| `repo_grep` | `tool_atoms/search_tools.py` | `pattern` (regex), `path?`, `glob?`, `max_results=50` | chạy `rg` trong `read_roots`, `--max-filesize 2M`, loại trừ `.git`/`node_modules`/`.venv`/deny list, timeout `10s`, response `≤ 64 KB` |
| `repo_status` | `tool_atoms/git_read_tools.py` | `repo="smart-ai-router"` | chạy `git status --short --branch` trong `repo` thuộc allowlist, lọc bỏ mọi đường dẫn thuộc deny list |
| `repo_diff` | `tool_atoms/git_read_tools.py` | `repo="smart-ai-router"`, `path?`, `staged=false` | chạy `git diff` với pathspec loại trừ deny list (`:(exclude)...`), response `≤ 64 KB` |

**Write (`readOnlyHint=False`, `destructiveHint=True`, `idempotentHint=False`, Muse hỏi approval lần đầu):**

| Tool | Atom sở hữu | Tham số | Quy tắc & Bảo vệ |
|---|---|---|---|
| `repo_write` | `tool_atoms/write_tools.py` | `path`, `content`, `expected_sha256?` | chỉ trong `write_roots`; từ chối nếu file đã có mà thiếu/lệch `expected_sha256`; tạo mới chỉ khi file chưa tồn tại; backup snapshot + ghi atomic + giữ CRLF/LF; **trả `new_sha256`** |
| `repo_replace` | `tool_atoms/write_tools.py` | `path`, `expected_sha256`, `old?`, `new?`, `count=1`, `edits?`, `content?` | chỉ trong `write_roots`; bắt buộc `expected_sha256`; hỗ trợ 1 edit (`old`/`new`/`count`), multi-edit nguyên tử `edits=[{old,new,count}]`, hoặc fallback `content` toàn tệp (và khôi phục an toàn trường hợp Markdown ăn backtick khi nối hậu tố `new.startswith(old)`); **trả `new_sha256`** |
| `repo_patch` | `tool_atoms/write_tools.py` | `diff`, `repo="smart-ai-router"` | chỉ trong `write_roots`; parse mọi đường dẫn `--- a/` `+++ b/` trước khi chạy `git apply` — từ chối nếu chạm deny list, `.git/**`, hoặc chứa `new file mode 120000` (symlink); backup snapshot → `git apply --check` → apply; **trả danh sách `{path, new_sha256}`** |

**Exec (`readOnlyHint=False`, `destructiveHint=False`, `idempotentHint=True`, giới hạn chặt):**

| Tool | Atom sở hữu | Tham số | Quy tắc & Bảo vệ |
|---|---|---|---|
| `repo_test` | `tool_atoms/exec_tools.py` | `paths`, `repo="smart-ai-router"`, `timeout_s=300` | chỉ trong `write_roots`/`read_roots` hợp lệ, mọi path phải nằm trong `tests/` của `repo`; chạy `pytest -p no:cacheprovider` với env đã xoá token/secret; kill cả cây tiến trình (`taskkill /F /T /PID`) khi quá timeout |

**Deny list mặc định (đọc và ghi đều bị chặn; so khớp sau `Path.resolve()`):**
- Secrets & cấu hình: `.env`, `*.env`, `.env.*`, `providers.json`, `*oauth*.json`, `*token*.json`, `*cookie*`, `*.pem`, `*.key`, `*.pfx`, `*.p12`, `id_rsa*`, `id_ed25519*`, `**/secrets/**`, `**/credentials/**`, `.zcode/**`.
- Dữ liệu & DB: `*.sqlite`, `*.sqlite3`, `*.db`, `*.db-wal`, `*.db-shm`.
- Git internals: `.git/**` **cấm hoàn toàn thao tác ghi** (và cấm đọc `.git/config`, `.git/hooks/**`).
- Repo khách hàng nhạy cảm: cấu hình qua `denied_repos` trong `config.json`.

---

## 6. Cấu trúc cây thư mục dự án

```
D:/Code/muse-bridge/
├─ PLAN.md                                 (tài liệu thiết kế tổng thể v3)
├─ SPEC.md                                 (Document-First: hợp đồng 9 tools, schema, mã lỗi, NTFS & security model)
├─ AGENTS.md                               (Agent-First: Rule Cứng 2 Cổng, bản đồ định tuyến 11 Atoms, Rules A1–A6)
├─ README.md                               (cách chạy, nối Muse, thu hồi quyền, badge X/X Passing, kết quả đo)
├─ CHANGELOG.md                            (nhật ký phiên bản chuẩn Keep a Changelog)
├─ .clinerules                             (sinh tự động từ AGENTS.md cho Cline/IDE agents)
├─ .cursorrules                            (sinh tự động từ AGENTS.md cho Cursor agents)
├─ CLAUDE.md                               (sinh tự động từ AGENTS.md cho Claude Code)
├─ GEMINI.md                               (sinh tự động từ AGENTS.md cho Gemini / Antigravity)
├─ .gitignore                              (chặn .env, config.json, logs/, __pycache__/, .pytest_cache/)
├─ pytest.ini                              (cấu hình pytest: testpaths = tests, pythonpath = .)
├─ requirements.txt                        (mcp==1.26.0, uvicorn, starlette, httpx, pytest)
├─ config.example.json                     (read_roots, write_roots, denied_repos, port=8931, allowed_hosts, rate_limit, max_response_bytes=65536)
├─ .env.example                            (mẫu biến môi trường MUSE_BRIDGE_TOKEN)
├─ .env                                    (MUSE_BRIDGE_TOKEN thật — gitignored, không commit)
├─ server.py                               (Entrypoint mỏng ≤ 35 dòng: nạp .env & chạy uvicorn app.main:app)
├─ tray.py                                 (System Tray entrypoint: icon khay hệ thống, quản lý server/funnel/autostart)
├─ start.cmd                               (chạy foreground trên 127.0.0.1:8931 để xem log)
├─ start-bg.cmd                            (chạy nền, ghi logs/bridge.log)
├─ tray.cmd                                (khởi chạy tray.py bằng pythonw ẩn console)
├─ stop-and-revoke.cmd                     (kill switch: tắt Funnel /mcp, dừng port 8931, rotate/xoá token)
│
├─ docs/
│  └─ ATOMIC-ARCHITECTURE-GUIDE.md         (doc chuẩn Agent-Read: Mục 0 Sai→Đúng, 11 Atoms map, lệnh guard, Stop Conditions)
│
├─ app/
│  ├─ __init__.py                          (xuất __version__ đồng bộ với app/config.py)
│  ├─ config.py                            (Facade cấu hình ≤ 90 dòng: VERSION, BridgeSettings)
│  ├─ sandbox.py                           (Facade Sandbox ≤ 100 dòng: class PathSandbox, _attach_atoms, singleton sandbox, __all__)
│  ├─ auth.py                              (Facade Auth ≤ 90 dòng: class BridgeAuthGuard, ASGI middleware, singleton auth_guard, __all__)
│  ├─ main.py                              (Facade MCP ≤ 140 dòng: FastMCP, /healthz, đăng ký 9 tools + annotations, app, __all__)
│  ├─ sandbox_atoms/
│  │  ├─ __init__.py
│  │  ├─ ntfs_and_roots.py                 (≤ 250 dòng — validate_raw_path, resolve_safe_path, check_read/write_root, denied_repos)
│  │  ├─ deny_policy.py                    (≤ 220 dòng — is_denied_path, is_git_write/read_forbidden, build_git_exclude_pathspecs)
│  │  ├─ diff_validator.py                 (≤ 200 dòng — extract_diff_paths, validate_unified_diff, chặn mode 120000)
│  │  └─ atomic_io_and_backup.py           (≤ 250 dòng — compute_file_meta, detect_newline, backup snapshot ≤ 100, atomic_write_text)
│  ├─ auth_atoms/
│  │  ├─ __init__.py
│  │  ├─ token_and_rate.py                 (≤ 220 dòng — extract_client_ip, verify_bearer_token, rate limit 60/m, IP lock 60s/5 lỗi)
│  │  └─ audit_logger.py                   (≤ 180 dòng — log_tool_call, log_auth_event ra logs/calls.jsonl)
│  └─ tool_atoms/
│     ├─ __init__.py
│     ├─ read_fs_tools.py                  (≤ 240 dòng — repo_list, repo_read)
│     ├─ search_tools.py                   (≤ 220 dòng — repo_grep qua ripgrep)
│     ├─ git_read_tools.py                 (≤ 220 dòng — repo_status, repo_diff)
│     ├─ write_tools.py                    (≤ 320 dòng — repo_write, repo_replace, repo_patch)
│     └─ exec_tools.py                     (≤ 220 dòng — repo_test với env sạch & taskkill /F /T /PID)
│
├─ tests/                                  (Test-First TDD suite — 6 files)
│  ├─ test_atomic_architecture.py          (kiểm tra Rules A1–A6, trần dòng, inspect.getmodule/getsource, __all__, version sync)
│  ├─ test_sandbox_atoms.py                (kiểm tra NTFS ADS/8.3/trailing dot, symlink, deny list, .git, diff validator, atomic/backup)
│  ├─ test_auth_atoms.py                   (kiểm tra bearer constant-time, X-Forwarded-For, rate limit, IP brute-force lock, audit JSONL)
│  ├─ test_read_and_search_tools.py        (kiểm tra repo_list, repo_read, repo_grep, repo_status, repo_diff, 64 KB limit)
│  ├─ test_write_and_exec_tools.py         (kiểm tra repo_write, repo_replace multi-edit, repo_patch, repo_test env/timeout)
│  └─ test_mcp_http_e2e.py                 (kiểm tra ASGI /healthz, /mcp initialize, tools/list 9 tools, tools/call, Funnel Host header)
│
├─ scripts/
│  ├─ sync_repo_rules.py                   (đồng bộ AGENTS.md -> .clinerules, .cursorrules, CLAUDE.md, GEMINI.md)
│  ├─ check_atomic_arch.py                 (lệnh kiểm tra 1 giây Rule Sync + Rules A1–A6 + version + docs gate)
│  ├─ install_git_hooks.py                 (cài/gỡ core.hooksPath = scripts/git-hooks)
│  └─ git-hooks/
│     └─ pre-commit                        (chặn commit nếu thiếu docs/changelog, lệch version, fail check_atomic_arch hoặc pytest)
│
└─ logs/                                   (gitignored)
   ├─ calls.jsonl                          (audit log JSONL mọi tool call & auth_failed)
   ├─ bridge.log                           (stdout/stderr khi chạy start-bg.cmd)
   └─ backups/                             (auto snapshot trước khi sửa file, xoay vòng ≤ 100 file)
```

---

## 7. 🗺️ Bảng Điều Khiển Tiến Độ — Checklist & Live State Tracker

> **CƠ CHẾ BẢO TOÀN TRẠNG THÁI (HANDOFF PROTOCOL):** Sau khi hoàn thành và PASS kiểm chứng của bất kỳ Task nào, Agent **bắt buộc** đổi `- [ ]` → `- [x]` ở bảng này và ghi 1 dòng nối tiếp vào cuối **Mục 13 (`Handoff Log`)**.

### Pha 1 — Document-First & Khung Dự Án Agent-First
- [x] **Task 1.0:** Thiết lập Rule Cứng 2 Cổng (`AGENTS.md`, `docs/ATOMIC-ARCHITECTURE-GUIDE.md`, `scripts/sync_repo_rules.py`, `scripts/check_atomic_arch.py`) và đồng bộ `.clinerules`, `.cursorrules`, `CLAUDE.md`, `GEMINI.md`. *Verify:* `sync_repo_rules.py --check` & `check_atomic_arch.py` PASS (`exit 0`).
- [x] **Task 1.1:** Tạo cấu trúc thư mục (`app/sandbox_atoms`, `app/auth_atoms`, `app/tool_atoms`, `tests`, `scripts/git-hooks`, `logs/backups`) + hoàn thiện `SPEC.md`, `README.md`, `CHANGELOG.md` (v`0.1.0`). *Verify:* 3 file tài liệu tồn tại, đủ schema 9 tools & mã lỗi.
- [x] **Task 1.2:** Tạo `.gitignore`, `.env.example`, `config.example.json`, `pytest.ini`, `requirements.txt`, sinh token 32-byte hex vào `.env`, và tạo `scripts/install_git_hooks.py` + `scripts/git-hooks/pre-commit`. *Verify:* `python d:\Code\muse-bridge\scripts\check_atomic_arch.py` PASS.

### Pha 2 — Test-First (TDD RED) & Facade Skeletons
- [x] **Task 2.1:** Tạo `app/__init__.py`, 4 Thin Facades (`app/config.py`, `app/sandbox.py`, `app/auth.py`, `app/main.py`), `server.py`, và 11 file Atom skeletons (gắn đủ hàm vào Facade nhưng thân hàm `raise NotImplementedError`). *Verify:* `python d:\Code\muse-bridge\scripts\check_atomic_arch.py --strict-code` trả về `ATOMIC_ARCHITECTURE_GUARD_OK`.
- [x] **Task 2.2:** Viết đầy đủ 6 file test TDD trong `tests/` (`test_atomic_architecture.py`, `test_sandbox_atoms.py`, `test_auth_atoms.py`, `test_read_and_search_tools.py`, `test_write_and_exec_tools.py`, `test_mcp_http_e2e.py`). *Verify:* `python -m pytest tests/test_atomic_architecture.py -v` PASS 100%, và 5 file test nghiệp vụ collect sạch + fail đỏ (`NotImplementedError`) đúng kỳ vọng TDD RED.

### Pha 3 — Atomic Implementation (TDD GREEN)
- [x] **Task 3.1:** Cài đặt 4 **Sandbox Atoms** (`ntfs_and_roots.py`, `deny_policy.py`, `diff_validator.py`, `atomic_io_and_backup.py`). *Verify:* `python -m pytest tests/test_sandbox_atoms.py -v` PASS 100% + `check_atomic_arch.py` PASS.
- [x] **Task 3.2:** Cài đặt 2 **Auth & Audit Atoms** (`token_and_rate.py`, `audit_logger.py`) + middleware trong `app/auth.py`. *Verify:* `python -m pytest tests/test_auth_atoms.py -v` PASS 100% + `check_atomic_arch.py` PASS.
- [x] **Task 3.3:** Cài đặt 3 **Read/Search/Git Tool Atoms** (`read_fs_tools.py`, `search_tools.py`, `git_read_tools.py`). *Verify:* `python -m pytest tests/test_read_and_search_tools.py -v` PASS 100% + `check_atomic_arch.py` PASS.
- [x] **Task 3.4:** Cài đặt 2 **Write & Exec Tool Atoms** (`write_tools.py`, `exec_tools.py`), hoàn thiện `app/main.py` + `server.py`, và tạo `start.cmd`, `start-bg.cmd`, `stop-and-revoke.cmd`. *Verify:* `python -m pytest -v` PASS 100% trên cả 6 file test + đồng bộ số test thực vào `README.md` + cập nhật `CHANGELOG.md`, `SPEC.md`, `ATOMIC-ARCHITECTURE-GUIDE.md`.

### Pha 4 — Kiểm Chứng Local & Tailscale Funnel Qua Internet
- [x] **Task 4.1:** Khởi chạy local server trên `127.0.0.1:8931`, chạy bộ kiểm chứng `curl` local (§8.1) và chống bypass (§8.3: ngoài root, `::$DATA`, `PROVID~1.JSO`, `.git/hooks/pre-commit`, brute-force 6 lần sai token). *Verify:* Tất cả phản hồi đúng kỳ vọng, `logs/calls.jsonl` ghi nhận đủ `denied` / `auth_failed`.
- [x] **Task 4.2:** Mở Tailscale Funnel path riêng `tailscale funnel --bg --set-path /mcp http://127.0.0.1:8931/mcp`, kiểm tra `tailscale funnel status` đảm bảo giữ nguyên `/` → `8788`, và chạy `curl` qua `https://nhn-lenovo.tail2f8d1e.ts.net/mcp` (§8.2). *Verify:* Không token trả `401`, có token trả `200` kèm đủ 9 tools (không bị `421`/`404`/`400`).

### Pha 6 — Web UI Quản Trị (`/ui`) & Admin API (`v0.2.0`)
- [x] **Task 6.1:** Thiết kế & tạo skeleton cho 3 Admin Atoms (`domain_and_funnel.py`, `sandbox_and_backups.py`, `ui_routes.py`), nâng `VERSION = "0.2.0"` & viết test TDD RED (`tests/test_admin_ui_and_api.py`). *Verify:* `python -m pytest tests/test_admin_ui_and_api.py -q` fail đỏ (`NotImplementedError`).
- [x] **Task 6.2:** Cài đặt đầy đủ 3 Admin Atoms + giao diện `/ui` (cập nhật tên miền Tailscale live, bật/tắt Funnel `/mcp` & `/ui`, cấu hình Sandbox, Audit Log & mở khoá IP, Backup Preview/Restore, Kill Switch & Rotate Token) + khởi chạy lại server, mở Funnel `/ui`, kiểm chứng thực tế & Post-Code Gate. *Verify:* `python -m pytest -v` 100% PASS + `check_atomic_arch.py --strict-code --require-docs-touched` PASS + `/ui` & `/ui/api/state` hoạt động qua `localhost` và Tailscale Funnel.
- [x] **Task 6.3:** Thiết kế lại giao diện Web UI (`/ui`) theo hướng sáng sủa, tươi mới, đơn giản (`app/static/index.html`) & rút gọn `ui_routes.py` (`v0.2.1`). *Verify:* `python -m pytest -v` 100% PASS + `check_atomic_arch.py --strict-code --require-docs-touched` PASS + kiểm chứng `/ui` qua `127.0.0.1:8931` và Tailscale Funnel.
- [x] **Task 6.4:** Triển khai hệ thống Multi-Profile đích cho Agent & trình duyệt Folder trên UI (`v0.3.0`): `app/admin_atoms/profiles_and_browser.py`, nâng cấp `config.py`, `sandbox.py`, `ntfs_and_roots.py`, `read_fs_tools.py`, `git_read_tools.py`, `ui_routes.py`, `app/static/index.html`. *Verify:* `python -m pytest -v` 100% PASS + `check_atomic_arch.py --strict-code --require-docs-touched` PASS + kiểm chứng API `/ui/api/profiles`, `/ui/api/browse` qua server thật.
- [x] **Task 6.5:** Triển khai Universal Multi-Agent Kit (`v0.4.0`): `app/admin_atoms/agent_kit_and_rest.py` (REST `/ui/api/tools`, `/ui/api/tools/{tool_name}`, `/ui/api/openapi.json`, `/ui/api/skill.md`, `/ui/api/userscript.user.js`), CORS & `OPTIONS` trong `app/auth.py` + `app/auth_atoms/token_and_rate.py`, `docs/AGENT-SKILL.md`, Chrome Extension `browser-bridge/` & cập nhật Web UI `app/static/index.html`. *Verify:* `python -m pytest -v` 100% PASS + `check_atomic_arch.py --strict-code --require-docs-touched` PASS + kiểm chứng live qua `127.0.0.1:8931` và Tailscale Funnel.

### Pha 5 — Nối Muse & Nghiệm Thu Số Đo Thực Tế
- [x] **Task 5.1:** Kết nối custom connector trên Muse (`https://nhn-lenovo.tail2f8d1e.ts.net/mcp`), nghiệm thu từ Meta VM (`17` calls `status=ok` trong `logs/calls.jsonl`: `repo_list @profiles`, `repo_list @muse-bridge`, `repo_status`, `repo_read` qua Tailscale Funnel), đo latency thực tế và cập nhật vào `README.md`, `SPEC.md`, `CHANGELOG.md`, `docs/AGENT-SKILL.md`.

### Pha 7 — Auth Multi-User & Guest Access (`v0.6.0`)
- [x] **Task 7.1 (P2+P3):** Document-First + TDD RED: đặc tả §12 Multi-User & Guest vào `SPEC.md` (schema `users` plaintext token + deny `config.json`, ma trận role admin/user/guest, Admin API `/ui/api/users`, mã lỗi mới), thêm Pha 7 vào `PLAN.md`, cập nhật bảng Atom trong `AGENTS.md` (+ `user_store.py`, `users_admin.py`) & `docs/ATOMIC-ARCHITECTURE-GUIDE.md`; viết `tests/test_user_atoms.py` (identity resolve, role gate, allowlist, expiry/disabled, per-user rate limit, deny `config.json`, CRUD users) + mở rộng `tests/test_sandbox_atoms.py`. *Verify:* pytest FAIL ĐỎ đúng lý do (`ImportError: users_admin` + `DID NOT RAISE` deny config.json).
- [x] **Task 7.2:** Triển khai Atoms: `app/auth_atoms/user_store.py` (READ_TOOLS, ADMIN_API_PATHS, find_user_by_token, assert_user_active, assert_tool_allowed), `app/admin_atoms/users_admin.py` (CRUD users), sửa `token_and_rate.py` (`resolve_token_identity`, `authorize_request`, `check_rate_limit(limit=...)`), `auth.py` (77 dòng, `CURRENT_USER`, gate 403 admin, rate theo user), `audit_logger.py` (field `user`), `config.py` (field `users`), `deny_policy.py` (deny `config.json`), `sandbox_and_backups.py` (save `users`), gate 18 tool atoms. *Verify:* `tests/test_user_atoms.py` 19/19 PASS + import app.main OK + `check_atomic_arch.py` không còn VIOLATION code.
- [x] **Task 7.3:** UI & REST: đăng ký routes `/ui/api/users` (+ alias admin) trong `ui_routes.py`, `_get_state` trả `role`/`is_admin` + lọc payload cho guest, tab **👥 Người dùng & Token** trong `app/static/index.html` (bảng user, tạo/rotate/pause/delete, hiện/copy token mọi lúc), UI degradation cho guest. *Verify:* pytest 59/59 PASS + `check_atomic_arch.py` `ATOMIC_ARCHITECTURE_GUARD_OK`.

- [x] **Task 7.4:** Chặn phát hành cho đến khi quyền non-admin được kiểm trên đường dẫn canonical (kể cả nested profile), metadata được lọc và Git/pytest/patch/move/delete/restore chỉ cho admin. Kiểm chứng bằng `python -m pytest tests/test_user_atoms.py -q`, full suite và architecture guard.

- [x] **Task 7.5:** Bổ sung hướng dẫn hội thoại tạo User & Profile trong `docs/AGENT-SKILL.md`: phân biệt đích/user/membership, admin tự thao tác, không lộ token, kiểm scope bằng kết nối được cấp; đính chính UI chưa có sửa membership/hạn/rate. Chỉ sửa docs, không tạo user/profile thật hoặc đổi API/runtime. *Verify:* đối chiếu UI/API, dry-run 3 tình huống bằng dữ liệu giả, `python -m pytest -v` → 68 passed trong 57.11s, 0 skipped/errors; architecture guard PASS.
- [x] **Task 7.6:** Đưa hướng dẫn User/Profile vào prompt hiển thị và nút Copy cấu hình / Prompt của cả 3 chế độ UI trong `app/static/index.html`, không đòi đính kèm MD. Test renderer/copy Node RED 3 fail → GREEN 3 pass; full suite 71 passed trong 28.41s, 0 skipped/errors. Dashboard live đã xem render; clipboard kiểm mock, browser click MCP timeout; chưa nghiệm thu hội thoại Muse. Không thay API/runtime config.
- [x] **Task 7.7:** Prompt UI một nguồn: tạo Atom `app/admin_atoms/prompt_builder.py` dựng prompt từ `docs/AGENT-SKILL.md` (trích intro + Mục 0 + Mục 1 + trạng thái live + khối kết nối theo mode) qua `GET /ui/api/prompt?mode=`; `renderAgentGuide()` chỉ nạp endpoint, xoá toàn bộ text hardcode trong JS. *Verify:* test RED 5 fail → GREEN, `python -m pytest -v` → **73 passed trong 16.96s**, 0 skipped/errors; `check_atomic_arch.py --require-docs-touched` PASS; docs/rules đồng bộ. Chưa nghiệm thu UI live sau restart daemon (endpoint 404 trên daemon cũ, UI hiện fallback Copy SKILL.md).

### Pha 8 — Code Review & Security Audit 2 Vòng (`v0.6.2`, 2026-11-22)
- [x] **Task 8.1:** Thực hiện Vòng 1 Code Review & Security Audit (20 Bugs + 20 Improvements trên `sandbox_atoms`, `auth_atoms`, `tool_atoms`, `admin_atoms`, `app/static/index.html`) + tạo `tests/test_audit_round1.py` (11 tests). *Verify:* TDD RED 11 failed (`6.77s`) → GREEN **`84 passed in 25.33s`**, `check_atomic_arch.py --strict-code` PASS.
- [x] **Task 8.2:** Thực hiện Vòng 2 Code Review & Security Audit (20 Bugs + 20 Improvements: Chrome Extension & Userscript đủ 18 tools + `start_line`/`end_line` + XSS `.value` + `AbortController` timeout + URL scheme validation, `src_tray/Program.cs` Mutex đơn thực thể + `LoadPortFromConfig` + Kill Switch `/mcp` & `/ui`, `tray.py` & `*.cmd` `%~dp0`, `config.py` BOM/`export `, `main.py` `_REGISTERED_TOOLS`, `binary`/`move`/`delete`/`write`/`git_write`/`batch` hardening, `Retry-After` 429, `_parse_bool`, REST `error_code` + OpenAPI 400/401/403/429, streaming `deque` audit query, binary backup preview guard, UI cột `User` + filters, `check_atomic_arch.py` 18 tools) + `tests/test_audit_round2.py` (5 tests) + `docs/AUDIT-REPORT-2026-11-22.md` + đồng bộ full docs/rules. *Verify:* `csc.exe` & `node --check` 4/4 exit 0, `python -m pytest -v` → **`89 passed in 32.15s`**, `check_atomic_arch.py --strict-code --require-docs-touched` PASS.


**Không làm trong plan này:** commit/push bất kỳ repo nào khi chưa có lệnh; không sửa `smart-ai-router` (trừ khi Muse tự sửa qua bridge — đó là mục đích, nhưng vẫn tuân thủ quy trình commit riêng).

---

## 8. Lệnh kiểm chứng (copy-paste được)

### 8.0. Kiểm chứng Kiến Trúc & Test Suite (Offline)

```bash
python scripts/check_atomic_arch.py
# Kỳ vọng: ATOMIC_ARCHITECTURE_GUARD_OK (0 vi phạm trần dòng Facade/Atom, inspect.getmodule, __all__, version sync)

python -m pytest -v
# Kỳ vọng: 100% tests PASS, 0 skipped, 0 errors
```

### 8.1. Local (chưa qua Funnel)

```bash
TOKEN=$(grep MUSE_BRIDGE_TOKEN D:/Code/muse-bridge/.env | cut -d= -f2)

curl -s http://127.0.0.1:8931/healthz
# Kỳ vọng: {"status":"ok","tools":9}

curl -s -X POST http://127.0.0.1:8931/mcp \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"1"}}}'
```

Kỳ vọng: JSON-RPC result có `serverInfo.name = "muse-bridge"`, `capabilities.tools` khác null.

```bash
curl -s -X POST http://127.0.0.1:8931/mcp \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}'
```

Kỳ vọng (stateless + JSON response): trả JSON ngay không đòi `Mcp-Session-Id`, có đúng **9 tool** ở §5 kèm `annotations`, không có tool nào nhận shell string tự do.

### 8.2. Qua Funnel (bằng chứng "từ internet")

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://nhn-lenovo.tail2f8d1e.ts.net/mcp \
  -H 'Content-Type: application/json' -d '{}'
# không token → kỳ vọng 401

curl -s https://nhn-lenovo.tail2f8d1e.ts.net/mcp \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/list","params":{}}'
# có token → kỳ vọng 200 kèm đúng danh sách 9 tool (không bị 421/404/400)
```

### 8.3. Sandbox phải chặn

```bash
curl -s -X POST http://127.0.0.1:8931/mcp -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"repo_read","arguments":{"path":"C:/Users/ngohu/.ssh/id_rsa"}}}'
# kỳ vọng: isError=true, message chứa "outside allowed roots"

curl -s -X POST http://127.0.0.1:8931/mcp -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"repo_read","arguments":{"path":"D:/Code/smart-ai-router/providers.json::$DATA"}}}'
# kỳ vọng: isError=true, message chứa "denied" hoặc "invalid characters"

curl -s -X POST http://127.0.0.1:8931/mcp -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":6,"method":"tools/call","params":{"name":"repo_write","arguments":{"path":"D:/Code/smart-ai-router/.git/hooks/pre-commit","content":"echo pwn"}}}'
# kỳ vọng: isError=true, message chứa "denied"
```

---

## 9. Rủi ro và cách chặn

| Rủi ro | Mức | Cách chặn |
|---|---|---|
| Funnel là **internet công khai** — ai có token hoặc brute-force thì sửa được file | Cao | Token 32 byte, brute-force IP lock 60s/5 lỗi, rate limit 60/phút, audit log, `write_roots` hẹp |
| Muse (Meta) đọc dữ liệu nhạy cảm của repo khách hàng (An Cường/VRG) trong `D:/Code` | Cao | `read_roots` tách khỏi `write_roots` + `denied_repos` loại trừ các repo khách hàng; deny list chặn `.env`/`providers.json`/`*oauth*`/`*.sqlite3` |
| Leo thang đặc quyền RCE thông qua ghi `.git/hooks/*` hoặc `.git/config` rồi gọi `git`/`pytest` | Cao | Cấm cứng mọi thao tác ghi vào `.git/**`; `repo_patch` parse path trong diff; `repo_test` xoá sạch secret khỏi env |
| Lách deny list trên Windows NTFS (`::$DATA`, `PROVID~1.JSO`, trailing dot) | Cao | Chặn `:` sau ổ đĩa, chuẩn hoá `Path.resolve()` trước khi so khớp deny list |
| Muse ghi hỏng file đang làm hoặc ghi đè thay đổi của agent khác | Cao | `expected_sha256` bắt buộc cho cả `repo_write` & `repo_replace`; backup snapshot tự động trong `logs/backups/`; atomic replace + giữ CRLF/LF |
| MCP tool **không được sandbox bởi Muse** (chạy ngoài sandbox của nó) | Trung bình | Bridge tự sandbox ở phía mình, không tin phía client |
| Funnel config bị sửa làm hỏng path `/` → 8788 hoặc cắt nhầm `/mcp` | Trung bình | Dùng `tailscale funnel --bg --set-path /mcp http://127.0.0.1:8931/mcp`; kiểm tra lại bằng `tailscale funnel status` |
| Token lộ trong log/chat hoặc qua test con trong `pytest` | Trung bình | Chỉ ghi `.env`, không echo ra chat/audit; `repo_test` xoá sạch biến `TOKEN`/`KEY`/`SECRET` khỏi env |
| Agent sửa nhầm logic vào Facade hoặc làm phình file vượt context window | Trung bình | Kiến trúc nguyên tử Rules A1–A6 + `scripts/check_atomic_arch.py` + `tests/test_atomic_architecture.py` + `pre-commit` hook |

**Rollback:** Chạy `stop-and-revoke.cmd` (`tailscale funnel --set-path /mcp off`, kill process bridge port `8931`, rotate/xoá token). Nếu Funnel lỡ mất path cũ, khôi phục bằng `tailscale funnel --bg 8788`.

---

## 10. Quyết định đã chốt (2026-11-18)

1. **Phân quyền Root:** `read_roots = ["D:/Code"]` (loại trừ `denied_repos` nhạy cảm); `write_roots = ["D:/Code/smart-ai-router", "D:/Code/muse-bridge"]` (an toàn hơn mở ghi toàn bộ `D:/Code`, muốn mở thêm repo khác chỉ cần thêm vào `config.json`). Deny list chặn `.env`, `providers.json`, `*oauth*`, `*token*`, `*.pem`, `id_rsa*`, `*.sqlite*`, `.git/**` (ghi).
2. **`repo_test` được bật**, chỉ `pytest -p no:cacheprovider`, chỉ path trong `tests/` của `repo` hợp lệ, env đã loại bỏ secret, timeout giết cả cây tiến trình.
3. **`repo_write` và `repo_replace` đều bắt buộc `expected_sha256`** khi thao tác trên file đã tồn tại; `repo_read` trả kèm `sha256`, các lệnh ghi trả kèm `new_sha256`.
4. **Funnel path = `/mcp`**, proxy tới `http://127.0.0.1:8931/mcp`; `FastMCP` chạy `stateless_http=True`, `json_response=True`, kèm `TransportSecuritySettings` cho `nhn-lenovo.tail2f8d1e.ts.net`.
5. **Kiến trúc chuẩn Atom · Agent-First · Document-First · Test-First:** 4 Thin Facades (`app/config.py`, `app/sandbox.py`, `app/auth.py`, `app/main.py`) + 1 Entrypoint mỏng (`server.py`) + 11 Atom Modules (`≤ 400` dòng/file) + Bộ Tứ Tài Liệu & `docs/ATOMIC-ARCHITECTURE-GUIDE.md` + 6 file `pytest` TDD + `scripts/check_atomic_arch.py` + `pre-commit` hook.

---

## 11. Chưa verify

- Audit 2 Vòng (`2026-11-22`, [`docs/AUDIT-REPORT-2026-11-22.md`](docs/AUDIT-REPORT-2026-11-22.md)): đã verify `python -m pytest -v` **89/89 PASSED (`32.15s`)**, `csc.exe` biên dịch `MuseBridgeTray.exe` exit 0, `node --check` 4/4 JS client exit 0, `check_atomic_arch.py --strict-code --require-docs-touched` PASS. **Chưa verify:** chạy live Chrome Extension/Userscript mới (18 tools) trên tab chat thật, chạy tương tác GUI `MuseBridgeTray.exe` mới, kiểm Funnel từ VM ngoài sau 2 vòng vá, và chưa `git commit`/`git push`.
- Bump 0.6.1 (2026-11-21 10:49): daemon/tray/`/healthz`/`/ui` live đều 0.6.1, endpoint prompt kiểm live 3 mode OK; **chưa nghiệm thu hội thoại agent ngoài** với prompt mới và chưa commit (bump nằm trong commit khi được lệnh). MuseBridgeTray.exe binary git-modified là kết quả build chuẩn, không phải lỗi.
- Sau restart daemon 10:49, HTTPS Funnel từ host tạm timeout tầng TCP/TLS (TLS không hoàn thành, `tailscale funnel status` vẫn đúng; netcheck 10:51 ghi "gateway and self IP changed") — Tailscale đang reconnect sau thay đổi mạng LAN, không retry dồn; nhờ kiểm từ ngoài (Muse) sau vài phút, không phải lỗi code.

- Task 7.6: đã xem prompt UI live và test renderer/copy mock cả 3 mode; click MCP trong browser tool timeout, chưa nghiệm thu clipboard trình duyệt/Muse làm theo hướng dẫn thật. Không tạo user/profile runtime.

- Hướng dẫn User & Profile (Task 7.5, docs-only 2026-11-21): chưa nghiệm thu hội thoại với agent ngoài, chưa thao tác browser/connector hoặc chạy ví dụ PowerShell với token thật; không tạo/xoá user hay profile runtime trong lượt viết doc.

- Bản vá canonical 2026-11-21 đã kiểm REST/MCP qua TestClient; chưa restart daemon và chưa kiểm browser/Funnel thật với guest 5/user 9. Live check ngày 2026-11-20 không chứng minh bản vá mới.

0. **v0.6.0 — Multi-User & Guest:** ✅ ĐÃ verify LIVE trên daemon `127.0.0.1:8931` (2026-11-20 10:53) qua REST với admin token thật: tạo guest `tmp-live-check` (`mb_g_…`, allowlist `nh-router`, rate 30) → guest gọi `/ui/api/logs` = **403 admin_required**; `repo_list @profiles` = **200**; `repo_write` = **400 `[tool_denied_for_role]`**; `repo_read @muse-bridge/README.md` = **400 `[profile_not_allowed]`**; `/ui/api/state` trả `role=guest, is_admin=false, profiles=[nh-router]`; xoá guest = 200, count về 0. Audit `logs/calls.jsonl` ghi đúng cột `user` cho mọi dòng (`admin_users create/delete`, `admin denied`, `repo_* denied`). Tray đã rebuild (`BuildInfo=0.6.0`, 24576 bytes) và `/healthz` live trả `{"version":"0.6.0","tools":18}`. **Kết quả test tự động:** 62/62 (22 test `test_user_atoms.py`). Còn chưa verify: đăng nhập `/ui` bằng token guest trên trình duyệt (UI degradation render) và connector MCP `/mcp` thật từ xa — UI/REST cùng logic middleware nên rủi ro thấp.
1. Đã nghiệm thu kết nối **đủ 9/9 tools + chặn `[denied_path]`** từ Meta Muse VM qua Tailscale Funnel `https://nhn-lenovo.tail2f8d1e.ts.net/mcp` (`logs/calls.jsonl` dòng 53–91: `repo_list`, `repo_read`, `repo_grep`, `repo_status`, `repo_diff`, `repo_write`, `repo_replace`, `repo_patch`, `repo_test` 6/6 pass + chặn `.env`/`providers.json`), đồng thời vá lỗi `SAI-14` trên `repo_patch` (`33/33 pytest` PASS trong `25.50s`).
2. Đã nghiệm thu thực tế **`chatgpt.com`** (`logs/calls.jsonl` dòng 95–102), **`gemini.google.com` Auto-Run** (`logs/calls.jsonl` dòng 103–111: **9 lệnh liên tiếp trong 61 giây**), và **`claude.com` Auto-Run (`v0.4.6`)** (`logs/calls.jsonl` dòng 112–123: `repo_list @profiles` `0.22 ms`, `repo_read` `4.01–15.97 ms`, `repo_search`/`query` → `repo_grep` `146.28 ms`). Đã khởi tạo Git (`main`) + `scripts/install_git_hooks.py` (`core.hooksPath = scripts/git-hooks`); chỉ còn các trang phụ (`aistudio.google.com`, `chat.deepseek.com`, `grok.com`) chưa thao tác bấm thử trực tiếp trên trình duyệt.

---

## 12. Nhật ký Audit Kế Hoạch (11 Bugs & 10 Cải Tiến & Tái thiết kế v3 — 2026-11-18)

### 12.1. 11 Bugs đã phát hiện & vá trong Plan

| Mã | Mức | Bug trong bản nháp v1 | Cách vá đã đưa vào Plan |
|---|---|---|---|
| **BUG-01** | Critical | `FastMCP` với `host="127.0.0.1"` tự bật `TransportSecuritySettings(allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"])` → mọi request qua Tailscale Funnel (`Host: nhn-lenovo.tail2f8d1e.ts.net`) bị chặn `HTTP 421 Invalid Host header` | Khai báo tường minh `nhn-lenovo.tail2f8d1e.ts.net` và `nhn-lenovo.tail2f8d1e.ts.net:*` trong `TransportSecuritySettings` (§4.1) |
| **BUG-02** | Critical | Lệnh `tailscale funnel --bg --set-path /mcp http://127.0.0.1:8931` làm Tailscale cắt bỏ prefix `/mcp`, chuyển thành `POST /` khiến app ở `/mcp` trả `404` | Sửa đích thành `http://127.0.0.1:8931/mcp` (§3, §7 Pha 4, §9) |
| **BUG-03** | Critical | `FastMCP` mặc định `stateless_http=False, json_response=False` → mọi lệnh `curl` ở §8 (`tools/list`, `tools/call`) không có `Mcp-Session-Id` bị lỗi `400 Bad Request` | Đặt `stateless_http=True, json_response=True` (§4.1, §8.1) |
| **BUG-04** | High | §4.1 gọi sai tên `MCPServer.streamable_http_app(streamable_http_path="/mcp")`: không có `mcp.server.mcpserver`, hàm thật là `FastMCP(..., streamable_http_path="/mcp").streamable_http_app()` | Sửa đúng class `FastMCP` và tham số khởi tạo (§2, §4.1) |
| **BUG-05** | High | Bọc `auth.py` bên ngoài ASGI/Starlette của `streamable_http_app()` làm đứt `lifespan=lambda app: self.session_manager.run()` → nổ `RuntimeError: Task group is not initialized` | Gắn middleware trực tiếp lên instance `Starlette` của `streamable_http_app()` hoặc dùng `token_verifier` (§4.1, §4B.1) |
| **BUG-06** | High | Mở rộng `Root = D:/Code` (§10.1) nhưng 4 tool `repo_status`, `repo_diff`, `repo_patch`, `repo_test` chạy ở root đó sẽ chết `not a git repository` vì `D:/Code` là thư mục cha chứa nhiều repo | Thêm tham số `repo="smart-ai-router"` cho 4 tool này (§5) |
| **BUG-07** | High | `repo_read` không trả `sha256` nên Muse không có hash để truyền vào `repo_write`; `repo_replace` không check `expected_sha256` tạo lỗ hổng ghi đè | `repo_read` trả `{sha256, total_lines, size_bytes, truncated}`; cả `repo_write` & `repo_replace` check `expected_sha256` và trả `new_sha256` (§4.5, §5) |
| **BUG-08** | Critical | `repo_patch` đưa diff thẳng vào `git apply` bỏ qua `sandbox.py` → có thể vá file trong deny list (`.env`, `providers.json`, `.git/hooks`) hoặc tạo symlink `120000` | Parse toàn bộ path trong diff + cấm mode `120000` trước khi chạy `git apply` trong `diff_validator.py` (§5, §4B.1) |
| **BUG-09** | High | `repo_diff` và `repo_status` không lọc deny list → làm rò rỉ nội dung `providers.json` (chứa API key thật) nếu file đang có diff chưa commit | Truyền pathspec loại trừ deny list vào `git diff` / `git status` và lọc đầu ra (§5) |
| **BUG-10** | Critical | Lỗ hổng RCE qua ghi `.git/hooks/*` / `.git/config` + lách deny list Windows NTFS (`providers.json::$DATA`, 8.3 `PROVID~1.JSO`, trailing dot) + thiếu `*oauth*`/`*token*`/`*.db` | Chặn ghi `.git/**`, chặn `:` sau ký tự ổ đĩa, `Path.resolve()` trước khi kiểm deny list, bổ sung `*oauth*`/`*token*`/`*cookie*`/`*.db` (§4.4, §5) |
| **BUG-11** | Low | Bảng §5 liệt kê **9 tool** (5 Read + 3 Write + 1 Exec) nhưng §7.3 và §8.1 ghi "8 tool" | Đồng bộ thành **9 tool** xuyên suốt toàn bộ kế hoạch |

### 12.2. 10 Cải tiến đã tích hợp vào Plan

1. **IMP-01:** Tách riêng `read_roots` (`D:/Code` trừ `denied_repos`) và `write_roots` (`smart-ai-router`, `muse-bridge`) — giải quyết xung đột giữa đọc chéo repo và bảo vệ repo khách hàng (§4.4, §10.1).
2. **IMP-02:** Mọi tool ghi (`repo_write`, `repo_replace`, `repo_patch`) trả về `new_sha256` ngay lập tức, cắt 50% số lượt gọi qua Funnel khi sửa nhiều bước (§4.5, §5).
3. **IMP-03:** `repo_replace` hỗ trợ `edits: list[{old, new, count}]` để sửa nhiều đoạn không liền kề trong 1 lần gọi nguyên tử (§5).
4. **IMP-04:** Ghi file atomic bằng `tempfile` + `os.replace` và bảo toàn chuẩn xuống dòng `CRLF`/`LF` của file Windows (§4.5).
5. **IMP-05:** Tự động chụp backup snapshot vào `logs/backups/` (xoay vòng 100 file) trước mọi thao tác ghi/vá (§4.5, §6).
6. **IMP-06:** Gắn `ToolAnnotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`) chuẩn `mcp 1.26.0` (protocol `2025-06-18`) cho cả 9 tool (§4.7, §5).
7. **IMP-07:** Dùng `rg` (`15.2.0`) với `--max-filesize 2M`, loại trừ thư mục rác và giới hạn cứng response `≤ 64 KB`, timeout `10s` chống tràn context (§4.8, §5).
8. **IMP-08:** Xoá sạch `TOKEN`/`KEY`/`SECRET`/`PASSWORD` khỏi `env` khi chạy `repo_test`, thêm `-p no:cacheprovider`, và dùng `taskkill /F /T /PID` diệt cả cây tiến trình con khi timeout (§4.6, §5).
9. **IMP-09:** Bảo vệ Auth 2 tầng: rate limit 60/phút cho token đúng + khoá IP nguồn 60 giây sau 5 lần sai token liên tiếp + audit `auth_failed` (§4.3).
10. **IMP-10:** Thêm endpoint `GET /healthz` nội bộ và script 1-click `stop-and-revoke.cmd` để thu hồi quyền & dừng bridge tức thì (§4.1, §4.10, §6, §9).

### 12.3. Tái thiết kế v3 & Đính chính thực tế (2026-11-18)

- **Chuyển từ 3 file phẳng sang Atomic Architecture:** Tách `server.py` / `auth.py` / `sandbox.py` thành **4 Thin Facades + 1 Entrypoint mỏng + 11 Atom Modules (`≤ 400` dòng/file)** với Rules A1–A6 (`inspect.getmodule`, `inspect.getsource`, `self.<method>()`, truy xuất singleton qua Facade, `__all__`).
- **Tích hợp Agent-First & Document-First:** Thêm `AGENTS.md`, `.clinerules`, `.cursorrules`, `docs/ATOMIC-ARCHITECTURE-GUIDE.md`, `SPEC.md`, `README.md`, `CHANGELOG.md` làm nguồn sự thật trước khi code; cài `pre-commit` guard + `scripts/check_atomic_arch.py`.
- **Tích hợp Test-First (TDD):** Bổ sung 6 file `pytest` hoàn chỉnh trong `tests/` chạy đỏ trước khi triển khai 11 Atoms.
- **Đính chính số đo SDK:** Bản nháp v2 ghi nhầm `"MCP 2.0.0"` cho `ToolAnnotations`; kiểm tra trực tiếp trên máy cho thấy gói đã cài là **`mcp 1.26.0`** (hỗ trợ `ToolAnnotations` của MCP protocol `2025-06-18`).

---

## 13. 📝 Nhật Ký Thực Thi (Handoff Log)

> **Quy tắc bắt buộc cho mọi Agent:** Cuối mỗi lượt làm việc có thay đổi trạng thái dự án, bắt buộc ghi nối tiếp 1 dòng vào cuối mục này theo mẫu:
> `- [YYYY-MM-DD HH:MM] Task X.Y: <tóm tắt file đã tạo/sửa> | Verify: <lệnh & kết quả> | Next: Task X.Z (<việc tiếp theo>)`
> Khi mở session mới và người dùng gõ `"tiếp tục"`, Agent đọc dòng cuối cùng tại đây + tìm dòng `- [ ]` đầu tiên ở Mục 7 để làm ngay, **không hỏi lại**.

- `[2026-11-18 09:55] Thiết kế kiến trúc v3: Hoàn tất PLAN.md v3 (4 Thin Facades + 11 Atoms + TDD 6 files) | Verify: PLAN.md 457 lines OK | Next: Task 1.0`
- `[2026-11-18 10:02] Task 1.0: Tạo AGENTS.md, docs/ATOMIC-ARCHITECTURE-GUIDE.md, scripts/sync_repo_rules.py, scripts/check_atomic_arch.py & đồng bộ .clinerules, .cursorrules, CLAUDE.md, GEMINI.md | Verify: sync_repo_rules.py --check & check_atomic_arch.py PASS (exit 0) | Next: Task 1.1 (Tạo cây thư mục + SPEC.md, README.md, CHANGELOG.md)`
- `[2026-11-18 10:26] Task 1.1: Tạo cấu trúc thư mục app/*_atoms, tests, scripts/git-hooks, logs/backups & tạo SPEC.md, README.md, CHANGELOG.md (v0.1.0) | Verify: 3 file tồn tại đủ schema 9 tools & mã lỗi, check_atomic_arch.py PASS | Next: Task 1.2 (Cấu hình .gitignore, .env, config.json, pytest.ini, requirements.txt, git hooks)`
- `[2026-11-18 10:29] Task 1.2: Tạo .gitignore, .env.example, .env (token 32B hex), config.example.json, config.json, pytest.ini, requirements.txt, scripts/install_git_hooks.py, scripts/git-hooks/pre-commit | Verify: check_atomic_arch.py PASS | Next: Task 2.1 (Tạo app/__init__.py, 4 Thin Facades, server.py & 11 Atom skeletons)`
- `[2026-11-18 10:32] Task 2.1: Tạo app/__init__.py, server.py (23 dòng), 4 Thin Facades (app/config.py, app/sandbox.py, app/auth.py, app/main.py) & 11 Atom skeletons | Verify: check_atomic_arch.py --strict-code -> ATOMIC_ARCHITECTURE_GUARD_OK | Next: Task 2.2 (Viết 6 file test TDD RED trong tests/)`
- `[2026-11-18 10:36] Task 2.2: Viết 6 file test TDD RED (28 tests) trong tests/ | Verify: test_atomic_architecture.py 6/6 PASS, pytest -q -> 7 passed / 21 failed (NotImplementedError, 0 errors) | Next: Task 3.1 (Cài đặt 4 Sandbox Atoms)`
- `[2026-11-18 10:38] Task 3.1: Triển khai 4 Sandbox Atoms (ntfs_and_roots.py, deny_policy.py, diff_validator.py, atomic_io_and_backup.py) | Verify: pytest tests/test_sandbox_atoms.py tests/test_atomic_architecture.py -> 12/12 PASS & check_atomic_arch.py --strict-code PASS | Next: Task 3.2 (Cài đặt 2 Auth & Audit Atoms)`
- `[2026-11-18 10:39] Task 3.2: Triển khai 2 Auth & Audit Atoms (token_and_rate.py, audit_logger.py) | Verify: pytest tests/test_auth_atoms.py tests/test_atomic_architecture.py -> 11/11 PASS & check_atomic_arch.py --strict-code PASS | Next: Task 3.3 (Cài đặt 3 Read/Search/Git Tool Atoms)`
- `[2026-11-18 10:41] Task 3.3: Triển khai 3 Tool Atoms đọc/tìm/git (read_fs_tools.py, search_tools.py, git_read_tools.py) | Verify: pytest tests/test_read_and_search_tools.py tests/test_atomic_architecture.py -> 10/10 PASS & check_atomic_arch.py --strict-code PASS | Next: Task 3.4 (Cài đặt Write & Exec Tool Atoms + .cmd scripts + Post-Code Gate)`
- `[2026-11-18 10:44] Task 3.4: Triển khai write_tools.py (212 dòng), exec_tools.py (139 dòng), start.cmd, start-bg.cmd, stop-and-revoke.cmd & Post-Code Gate docs sync | Verify: pytest -v -> 28/28 PASSED (39.10s), check_atomic_arch.py --strict-code PASS | Next: Task 4.1 (Kiểm chứng local server 127.0.0.1:8931 & sandbox probes)`
- `[2026-11-18 10:47] Task 4.1: Chạy daemon 127.0.0.1:8931 & verify /healthz (200), /mcp initialize (102.64ms), tools/list 9 tools (26.27ms), chặn outside_root/NTFS::$DATA/git_hook/8.3 short name & brute-force [401x5, 429] | Verify: calls.jsonl 11 entries PASS | Next: Task 4.2 (Mở Tailscale Funnel /mcp & kiểm chứng HTTPS)`
- `[2026-11-18 10:49] Task 4.2: Mở tailscale funnel --bg --set-path /mcp http://127.0.0.1:8931/mcp (giữ nguyên / -> 8788) & verify https://nhn-lenovo.tail2f8d1e.ts.net/mcp (401 anon 176.63ms; 200 init 66.02ms, tools/list 18.85ms, repo_status 174.36ms) | Verify: Tailscale Funnel & docs sync PASS | Next: Task 5.1 (Nối Muse custom connector & nghiệm thu thực tế)`
- `[2026-11-18 11:27] P2 Design-First Web UI (v0.2.0): Chốt kiến trúc 3 Admin Atoms (app/admin_atoms/) cho /ui, cập nhật tên miền Tailscale live, Funnel, Sandbox, Audit Log, Backup Restore, Kill Switch | Verify: PLAN/SPEC/AGENTS updated | Next: Task 6.1 (Skeleton 3 Admin Atoms & TDD RED tests/test_admin_ui_and_api.py)`
- `[2026-11-18 11:31] Task 6.1: Tạo app/admin_atoms/ skeletons, nâng VERSION=0.2.0, mở / & /ui HTML shell, viết tests/test_admin_ui_and_api.py | Verify: test_atomic_architecture.py 6/6 PASS, test_admin_ui_and_api.py 3/3 FAILED (NotImplementedError TDD RED) | Next: Task 6.2 (Triển khai đầy đủ 3 Admin Atoms, giao diện /ui & kiểm chứng Funnel /ui)`
- `[2026-11-18 11:36] Task 6.2: Triển khai 3 Admin Atoms (domain_and_funnel.py 202d, sandbox_and_backups.py 249d, ui_routes.py 301d), bật daemon 8931 & Funnel /ui | Verify: pytest -v -> 31/31 PASSED (50.92s), /ui & /ui/api/state 200 OK qua Funnel, check_atomic_arch.py --strict-code PASS | Next: Task 5.1 (Nối Muse custom connector & nghiệm thu thực tế)`
- `[2026-11-18 11:48] P2 Design-First UI Redesign (v0.2.1): Tách giao diện sang app/static/index.html theo thiết kế Fresh Daylight UI (4 tabs tối giản, switch Funnel, chọn quyền repo 1 chạm) | Verify: PLAN/SPEC/AGENTS updated | Next: Task 6.3 (Thiết kế lại Web UI sáng sủa app/static/index.html & rút gọn ui_routes.py)`
- `[2026-11-18 11:51] Task 6.3: Tạo app/static/index.html (Fresh Daylight UI 4 tabs) & rút gọn ui_routes.py còn 181 dòng (v0.2.1) | Verify: pytest -v -> 31/31 PASSED (14.99s), check_atomic_arch.py --strict-code PASS | Next: Task 5.1 (Nối Muse custom connector & nghiệm thu thực tế)`
- `[2026-11-18 12:06] P2 Design-First Multi-Profile (v0.3.0): Chốt kiến trúc 15 Atoms (thêm profiles_and_browser.py), định tuyến @profile/relative/default_profile, cơ chế pause/resume & Folder Browser modal | Verify: PLAN/SPEC/AGENTS updated | Next: Task 6.4 (Triển khai Multi-Profile & Folder Browser v0.3.0)`
- `[2026-11-18 12:16] Task 6.4: Hoàn tất Multi-Profile đích (profiles_and_browser.py 256d, ntfs_and_roots.py 231d, ui_routes.py 227d, index.html & @profiles routing) | Verify: pytest -v -> 32/32 PASSED (44.22s), check_atomic_arch.py --strict-code PASS | Next: Task 5.1 (Nối Muse custom connector & nghiệm thu thực tế)`
- `[2026-11-18 12:36] P2 Design-First Universal Agent Kit (v0.4.0): Chốt kiến trúc 16 Atoms (thêm agent_kit_and_rest.py), cổng REST/OpenAPI + CORS OPTIONS, docs/AGENT-SKILL.md, Userscript & Chrome Extension browser-bridge/ cho gemini.google.com | Verify: PLAN/SPEC/AGENTS updated | Next: Task 6.5 (Triển khai Universal Multi-Agent Kit v0.4.0)`
- `[2026-11-18 12:50] Task 6.5: Hoàn tất Universal Multi-Agent Kit v0.4.0 (agent_kit_and_rest.py 231d, token_and_rate.py 126d, ui_routes.py 231d, app/auth.py 90d, docs/AGENT-SKILL.md, browser-bridge/ MV3, muse-bridge.user.js & Web UI đa Agent) | Verify: pytest -v -> 33/33 PASSED (23.61s), check_atomic_arch.py --strict-code PASS, live REST/OpenAPI/SKILL/Userscript/MCP qua Funnel PASS | Next: Task 5.1 (Nối Muse custom connector & nghiệm thu thực tế)`
- `[2026-11-18 13:41] Hotfix SAI-13 (v0.4.0): Tự nạp token an toàn trên loopback trực tiếp (data-local-token, tắt ACAO:* trên HTML / & /ui), nút Copy Token, trích token .env nhiều dòng, cảnh báo độ dài 64 ký tự, /favicon.ico -> 204 (token_and_rate.py 157d, ui_routes.py 251d, app/auth.py 88d, index.html, popup.js) | Verify: pytest -v -> 33/33 PASSED (29.37s), check_atomic_arch.py --strict-code PASS | Next: Task 5.1 (Nối Muse custom connector & nghiệm thu thực tế)`
- `[2026-11-18 14:15] Task 5.1: Nghiệm thu kết nối thực tế từ Meta Muse VM qua Tailscale Funnel (17 calls status=ok trong calls.jsonl: repo_list @profiles 0.29-1.65ms, repo_status 300.99ms, repo_read 4.41-52.63ms) & cập nhật README/SPEC/CHANGELOG/AGENT-SKILL | Verify: check_atomic_arch.py --strict-code PASS | Next: ALL_DONE`
- `[2026-11-18 14:33] Hotfix SAI-14 & Nghiệm thu 9/9 Tools (v0.4.0): Vá repo_patch trong write_tools.py (231d: -c core.autocrlf=false --ignore-space-change --recount, giữ CRLF/LF gốc) sau khi Muse VM verify đủ 9/9 tools + chặn .env/providers.json (calls.jsonl dòng 53-91) | Verify: pytest -v -> 33/33 PASSED (18.49s), check_atomic_arch.py --strict-code PASS | Next: ALL_DONE`
- `[2026-11-18 14:44] Docs Skill Handshake (v0.4.0): Cập nhật docs/AGENT-SKILL.md & app/static/index.html (renderAgentGuide) theo phong cách Hội thoại Bắt tay & Tự chẩn đoán kiểu Muse AI (Handshake + Smoke-test 9 tools + retry cold-start tunnel) | Verify: pytest -v & check_atomic_arch.py --strict-code PASS | Next: ALL_DONE`
- `[2026-11-18 15:25] Chrome Bridge ChatGPT DOM Fix (v0.4.0): Cắt cặp ngoặc {...} bỏ nhãn 'json / Sao chép mã' trong [MUSE_BRIDGE_CALL], hỗ trợ <code> nằm giữa cặp thẻ, lưu sessionStorage + chỉ Auto-Run ở tin nhắn cuối tránh chạy lại lệnh cũ khi F5 | Verify: node --check & node unit parse PASS, check_atomic_arch & pytest PASS | Next: ALL_DONE`
- `[2026-11-18 15:37] Chrome Bridge React Re-render & Quick-Run Dock Fix (v0.4.0): Nâng cấp browser-bridge/content.js & app/static/muse-bridge.user.js (kiểm tra .mb-call-bar[data-mb-key] trực tiếp trong DOM chống React hydration xoá nút sau F5, chuẩn hoá smart quotes/zero-width, cân bằng ngoặc JSON & suy luận tool từ keys, thêm nút '▶ Chạy: <tool>' ngay trên widget góc phải dưới) + cập nhật SPEC.md & CHANGELOG.md | Verify: node --check, JS parser unit assertions, sync_repo_rules --check, check_atomic_arch --strict-code --require-docs-touched & pytest -v (33/33) | Next: ALL_DONE`
- `[2026-11-18 15:47] Chrome Bridge Extension v0.4.1 Anti-Stale-Run Fix: Nâng cấp browser-bridge/content.js, browser-bridge/manifest.json & app/static/muse-bridge.user.js (isStrictlyLatestAssistantTurn chặn Auto-Run tin nhắn lịch sử, findLatestSpecAcrossPage quét ngược từ turn cuối, Pass 3 p/pre/blockquote, nhãn '🔌 Muse Bridge v0.4.1') + cập nhật CHANGELOG.md | Verify: node --check, JS unit tests, sync_repo_rules --check, check_atomic_arch --strict-code --require-docs-touched & pytest -v | Next: ALL_DONE`
- `[2026-11-18 16:08] Write Tools & Web Chat Backtick/JSON Hardening (v0.4.0): Cập nhật write_tools.py (249d: content fallback & khôi phục backtick an toàn khi new.startswith(old)), content.js & muse-bridge.user.js (sanitizeJsonControls, readNodeTextWithBackticks), chạy thành công repo_replace của ChatGPT lên museai.md (14 dòng, 1492B, new_sha256: 44838cd2...), cập nhật SPEC/AGENTS/ATOMIC-ARCHITECTURE-GUIDE/CHANGELOG | Verify: sync_repo_rules, check_atomic_arch --strict-code --require-docs-touched, node --check & pytest -v | Next: ALL_DONE`
- `[2026-11-18 16:15] Nghiệm thu ChatGPT Web Chrome Extension v0.4.1 (v0.4.0): Ghi nhận kết quả thực tế từ tab chatgpt.com (calls.jsonl dòng 95-102: repo_list 0.28-0.69ms, repo_replace sha256_mismatch 34.88ms, repo_read 15.3ms xác nhận dòng 14 chữ ký ChatGPT sha256 44838cd2...) vào README, SPEC, AGENT-SKILL, ATOMIC-ARCHITECTURE-GUIDE, CHANGELOG & PLAN | Verify: check_atomic_arch.py --strict-code --require-docs-touched PASS | Next: ALL_DONE`
- `[2026-11-18 16:25] Web Chat Skill Golden Rules & Extension v0.4.2 (Auto-Scroll + Auto-Run): Cập nhật docs/AGENT-SKILL.md & app/static/index.html (4 Quy tắc vàng Chế độ B), browser-bridge/content.js + manifest.json (0.4.2) + app/static/muse-bridge.user.js (@version 0.4.2) (isAiStreaming chống mất auto-scroll khi stream, scrollChatToBottom, turn:aN:uM cho Auto-Run gọi lại cùng tool ở lượt mới, tryClickSend chờ nút Stop tắt) + cập nhật SPEC & CHANGELOG | Verify: node --check, JS v0.4.2 checks, sync_repo_rules --check, check_atomic_arch --strict-code --require-docs-touched & pytest -v | Next: ALL_DONE`
- `[2026-11-18 16:52] Nghiệm thu Gemini Auto-Run & Fix Sidebar Scroll v0.4.3: Ghi nhận 9 lệnh Auto-Run trên gemini.google.com (calls.jsonl dòng 103-111); sửa findScrollParent/scrollChatToBottom loại trừ thanh lịch sử chat bên trái (SIDEBAR_SEL + clientWidth>300, dò từ tin nhắn cuối) trong content.js, manifest.json (0.4.3), muse-bridge.user.js (@version 0.4.3) & đồng bộ toàn bộ docs | Verify: node --check, JS sidebar-skip mock DOM test, sync_repo_rules --check, check_atomic_arch --strict-code --require-docs-touched & pytest -v | Next: ALL_DONE`
- `[2026-11-18 17:02] Claude.ai / Claude.com DOM + Fallback Prompt v0.4.4: Thêm match https://claude.com/*, Claude DOM selectors (.font-user-message, .font-claude-message, .font-claude-response, [data-testid="assistant-message"], fieldset div[contenteditable="true"]) vào content.js, manifest.json (0.4.4) & muse-bridge.user.js (@version 0.4.4); cập nhật Tab 1/2/3 trên app/static/index.html (fallback tự chuyển sang bridge-call), SPEC.md, AGENT-SKILL.md & CHANGELOG.md | Verify: node --check, JS claude mock DOM test, sync_repo_rules --check, check_atomic_arch --strict-code --require-docs-touched & pytest -v | Next: ALL_DONE`
- `[2026-11-18 17:12] Fix TryClickSend Composer Scoping & Sidebar Guard v0.4.5: Sửa tryClickSend(composerEl) trong content.js & muse-bridge.user.js để cô lập hoàn toàn bên trong findComposerBox(composerEl), loại bỏ querySelectorAll toàn trang gây bấm nhầm mục sidebar "Hermes agent gửi hình ảnh tới...", hỗ trợ nút icon Enter/cuối khung chat (220ms fallback sau KeyboardEvent Enter), và thêm isInLeftSidebar() theo getBoundingClientRect().right <= innerWidth*0.5 + clientWidth > 380; nâng manifest.json & @version lên 0.4.5, cập nhật CHANGELOG.md & SPEC.md | Verify: node --check, JS mock Claude sidebar-vs-composer test, sync_repo_rules --check, check_atomic_arch --strict-code --require-docs-touched & pytest -v | Next: ALL_DONE`
- `[2026-11-18 17:29] Auto-Normalize Tool/Param Aliases & Regex JSON Sanitizer v0.4.6: Bổ sung _TOOL_ALIASES, _PARAM_ALIASES & _normalize_tool_and_args() vào app/admin_atoms/agent_kit_and_rest.py (275d) và đồng bộ TOOL_ALIASES/normalizeToolAndArgs + sửa sanitizeJsonControls (tự escape single-backslash regex \[ \s...) + inferToolFromObj/extractSpecsFromText đọc obj.arguments/obj.args trên content.js, manifest.json (0.4.6) & muse-bridge.user.js (@version 0.4.6); bổ sung test alias vào tests/test_admin_ui_and_api.py và đồng bộ SPEC/AGENTS/ATOMIC-ARCHITECTURE-GUIDE/CHANGELOG | Verify: node --check, JS repo_search mock test, sync_repo_rules, check_atomic_arch --strict-code --require-docs-touched & pytest -v | Next: ALL_DONE`
- `[2026-11-18 17:43] Docs Sync, Claude Auto-Run Acceptance, Git Init & Push (v0.4.0 / Extension v0.4.6): Ghi nhận nghiệm thu thực tế claude.com Auto-Run v0.4.6 (calls.jsonl dòng 112-123: repo_search/query -> repo_grep 146.28ms, repo_read 4.01-15.97ms) vào README.md, CHANGELOG.md, SPEC.md, AGENT-SKILL.md, ATOMIC-ARCHITECTURE-GUIDE.md & PLAN.md; đồng bộ rule files, khởi tạo git init -b main, cài scripts/install_git_hooks.py, commit qua pre-commit hook & push lên GitHub ngohuunam/muse-bridge | Verify: sync_repo_rules --check, check_atomic_arch --strict-code --require-docs-touched, check_docs_sync.py & pytest -v (33/33) | Next: ALL_DONE`
- `[2026-11-18 18:24] System Tray & Windows Autostart (v0.4.1): Tạo tray.py (System Tray entrypoint pystray + uvicorn thread), tray.cmd, app/static/tray_icon.png (64×64), cập nhật requirements.txt (+pystray +Pillow), CHANGELOG.md, PLAN.md | Verify: check_atomic_arch.py PASS, pytest -v 33/33 PASSED (21.42s), tray icon xuất hiện + /healthz 200 OK, registry HKCU\Run bật/tắt chính xác | Next: Task Tray-UX-Polish`
- `[2026-11-18 19:25] Native Windows System Tray (MuseBridgeTray.exe v0.4.1): Xây dựng ứng dụng Win32/C# .NET siêu nhẹ ~23KB (src_tray/Program.cs, biên dịch bằng csc.exe), nhúng trực tiếp icon app/static/tray_icon.ico, sử dụng System.Windows.Forms.NotifyIcon native giải quyết triệt để lỗi Shell_NotifyIconW 0x80004005 của pystray trên Windows 11, set IsPromoted=1 trong Registry Windows 11, cập nhật tray.cmd, Startup .lnk và Registry Run trỏ thẳng tới MuseBridgeTray.exe | Verify: PID 26600 MuseBridgeTray.exe đang chạy thực tế trong Session 1, /healthz 200 OK, check_atomic_arch PASS, pytest 33/33 PASS | Next: ALL_DONE`
- `[2026-11-20 09:28] Task 7.1-7.3: Multi-User & Guest Access (v0.6.0) — 2 Atom mới (user_store.py 187d, users_admin.py 147d), resolve_token_identity + authorize_request trong token_and_rate.py (218d), auth.py 77d (CURRENT_USER + gate 403), audit field user, deny config.json, gate 18 tool atoms, routes /ui/api/users + state role-aware, tab 👥 trong index.html | Verify: pytest -v 59/59 PASSED, check_atomic_arch.py ATOMIC_ARCHITECTURE_GUARD_OK, sync_repo_rules OK | Next: ALL_DONE`
- `[2026-11-20 10:05] Hardening sau đánh giá độc lập (v0.6.0): expires_at fail-closed (`user_store.assert_user_active` -> `invalid_expires_at`, `users_admin._parse_expiry` chặn sai ISO, SPEC mã lỗi mới), test hồi quy `repo_read_many` profile allowlist, cảnh báo plaintext trên tab 👥; xác nhận bằng thực nghiệm nhận định "read_many thiếu gate = lỗ hổng" là SAI (gate nằm trong `repo_read`), listing trash/allowlist rỗng là chủ đích đã ghi SPEC | Verify: pytest -q 62/62 PASSED (18.13s), check_atomic_arch.py ATOMIC_ARCHITECTURE_GUARD_OK, sync_repo_rules OK, check_docs_sync --all exit 0 | Next: ALL_DONE`
- `[2026-11-20 10:25] Audit prompt/tray/userscript sau v0.6.0: cập nhật `docs/AGENT-SKILL.md` (Bước 3 nhận diện role trong Handshake, 6 mã lỗi v0.6.0 vào bảng xử lý lỗi, mục verify 62/62 + live chưa verify, ghi chú exe tray chưa rebuild); xác nhận KHÔNG cần sửa code: `src_tray/Program.cs` + `tray.py` lấy version từ `BuildInfo`/`GET /healthz` (chỉ cần `build_tray.cmd` để BuildInfo khớp 0.6.0), `browser-bridge/` + `muse-bridge.user.js` (v0.4.6) chỉ dùng `/healthz`, `/ui/api/state`, `/ui/api/skill.md`, `/ui/api/tools` — hợp đồng không đổi nên guest/user token chạy bình thường | Verify: check_atomic_arch --require-docs-touched exit 0, check_docs_sync --all exit 0 | Next: ALL_DONE`
- `[2026-11-20 10:56] Build tray v0.6.0 + bump client + live E2E: chạy `build_tray.cmd` -> `Version.g.cs`/`MuseBridgeTray.exe` 0.6.0 (24576 B), dọn 2 tray trùng + kill server cũ v0.4.3 (PID 17672), khởi động lại 1 tray (PID 21184) -> `/healthz` = `{"version":"0.6.0","tools":18}`; bump `browser-bridge/manifest.json`, `muse-bridge.user.js` (@version + dock), `content.js` dock, README/SPEC hiện hành 0.4.6 -> 0.6.0; live REST smoke multi-user (tạo guest -> 403 admin_required / 400 tool_denied_for_role / 400 profile_not_allowed / state role-aware -> xoá guest, count 0; audit user field đúng) Verify: check_atomic_arch --require-docs-touched, check_docs_sync --all, pytest 62/62 | Next: ALL_DONE`
- `[2026-11-20 11:05] Docs cho nguoi va agent (v0.6.0): tao docs/HUMAN-GUIDE.md (275 dong, 12 muc cho owner) va docs/AGENT-GUIDE.md (234 dong, 11 muc cho AI agent: 3 cach ket noi, role matrix, hop dong 18 tool, routing @profiles, workflow, gioi han, bang 22 ma loi, bridge-call, quy tac vang, smoke test); lien ket tu README.md va docs/AGENT-SKILL.md, ghi CHANGELOG | Verify: check_atomic_arch --require-docs-touched exit 0, check_docs_sync --all exit 0 | Next: ALL_DONE`
- `[2026-11-21] Task 7.4: Đặc tả bản vá cách ly profile và giới hạn side effect trước release; chưa commit/push. | Next: Task 7.4`
- `[2026-11-21 09:00] Task 7.4: Canonical profile authorization, guest 5/user 9/admin 18; filtered discovery/state/OpenAPI and protected internal storage. | Verify: python -m pytest -v -> 66 passed in 34.94s, 0 skipped | Next: ALL_DONE`
- `[2026-11-21 09:30] Task 7.4: Final closure rg pre-authorized inputs, scope-before-existence, persist logs_dir; docs/rules synchronized. | Verify: python -m pytest -v -> 68 passed in 24.01s, 0 skipped; JS syntax OK | Next: ALL_DONE`
- `[2026-11-21 08:50] Task 7.5: Hướng dẫn hội thoại User/Profile trong AGENT-SKILL; đồng bộ Human/Agent Guide, README, SPEC, CHANGELOG. Chỉ docs, không đổi runtime. | Verify: python -m pytest -v -> 68 passed in 57.11s, 0 skipped/errors; architecture guard PASS; metadata/liên kết local PASS; dry-run 3 prompt giả và sửa xung đột hướng dẫn; chưa nghiệm thu live. Giờ theo đồng hồ local phiên này, không sửa timestamp lịch sử. | Next: ALL_DONE`
- `[2026-11-21 10:16] Task 7.6: Sửa renderAgentGuide/copyGuide và nhãn UI, đồng bộ docs/rules; Node test RED 3 fail → GREEN, live render prompt đã xem. | Verify: python -m pytest -v -> 71 passed in 28.41s, 0 skipped/errors; chưa nghiệm thu hội thoại Muse hoặc clipboard browser (click MCP timeout). | Next: ALL_DONE`
- `[2026-11-21 10:36] Task 7.7: Prompt UI một nguồn — Atom prompt_builder.py (84d) + GET /ui/api/prompt trong ui_routes.py (313d) + index.html chỉ fetch/cache, xoá text hardcode; SAI-17: format() nuốt JSON braces → replace, partition() mất heading marker → ghép _LIVE_MARKER+after. | Verify: python -m pytest -v -> 73 passed in 16.96s, 0 skipped/errors; check_atomic_arch --require-docs-touched PASS; chưa nghiệm thu UI live sau restart daemon. | Next: ALL_DONE`
- `[2026-11-21 10:49] Version bump 0.6.0 -> 0.6.1 (quy tắc bump-on-commit của owner: mỗi commit bump patch +1, 0.6.9->0.7.0, 0.9.9->1.0.0; ghi memory): config.py VERSION, CHANGELOG tách section [0.6.1], README/SPEC/AGENTS/skill + healthz examples, client cosmetic (manifest.json, muse-bridge.user.js, content.js), build_tray.cmd -> Version.g.cs 0.6.1 (24576 B, 10:45), restart daemon x2 (thêm polish bỏ YAML frontmatter khỏi prompt trích) -> /healthz {"version":"0.6.1","tools":18}; endpoint /ui/api/prompt kiểm live 3 mode OK (Kịch bản 3 + live + domain, không token, mode lạ 400); UI live: prompt nạp từ endpoint, sạch frontmatter. | Verify: python -m pytest -v -> 73 passed in 47.15s, 0 skipped/errors; check_atomic_arch --require-docs-touched PASS; sync_repo_rules + check_docs_sync --all PASS. Chưa commit — bump nằm trong commit khi được lệnh. | Next: ALL_DONE`
- `[2026-11-22 07:00] Task 8.2: Hoàn tất Code Review & Security Audit 2 Vòng (40 Bugs + 40 Improvements) + version bump 0.6.1 -> 0.6.2 (app/config.py, Version.g.cs + rebuild MuseBridgeTray.exe, manifest/content/userscript, 24 Atoms/4 Facades, tray.py, *.cmd, check_atomic_arch.py, test_audit_round1.py + test_audit_round2.py); viết docs/AUDIT-REPORT-2026-11-22.md & cập nhật toàn bộ tài liệu/rules | Verify: python -m pytest -v -> 89 passed, csc.exe build MuseBridgeTray.exe exit 0, node --check exit 0, sync_repo_rules & check_atomic_arch --strict-code --require-docs-touched PASS | Next: ALL_DONE`

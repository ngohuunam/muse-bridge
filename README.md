# `muse-bridge` — Cầu Nối Đa AI Agent (Muse AI, Gemini Web, ChatGPT, Claude) Trên Windows

[![Version](https://img.shields.io/badge/Version-0.6.2-blue)](file:///d:/Code/muse-bridge/CHANGELOG.md)
[![Tests](https://img.shields.io/badge/Tests-89%2F89%20Passing-brightgreen)](file:///d:/Code/muse-bridge/tests/)
[![MCP](https://img.shields.io/badge/MCP-1.26.0%20(2025--06--18)-purple)](file:///d:/Code/muse-bridge/SPEC.md)

- **Phiên bản:** 0.6.2
- **📚 Tài liệu:** [Hướng dẫn Người dùng](file:///d:/Code/muse-bridge/docs/HUMAN-GUIDE.md) · [Hướng dẫn Agent đầy đủ](file:///d:/Code/muse-bridge/docs/AGENT-GUIDE.md) · [AGENT-SKILL live](file:///d:/Code/muse-bridge/docs/AGENT-SKILL.md) · [SPEC](file:///d:/Code/muse-bridge/SPEC.md) · [Audit Report 2026-11-22](file:///d:/Code/muse-bridge/docs/AUDIT-REPORT-2026-11-22.md)
- **Kho mã nguồn:** `d:\Code\muse-bridge`
- **Mục đích:** Cho phép AI Agent từ xa hoặc nền web đọc, tìm regex (`ripgrep`), xem `git status`/`git diff`, sửa file nguyên tử (`expected_sha256` + backup snapshot) và chạy `pytest` an toàn trên máy Windows thông qua:
  - **Cách 1 (MCP & OpenAPI/REST):** MCP Streamable HTTP (`POST /mcp`) cho **Muse AI**, Claude Web, Antigravity, Cursor; và REST/OpenAPI `3.1.0` (`GET /ui/api/openapi.json`, `POST /ui/api/tools`) cho **ChatGPT Custom GPT Actions** & HTTP Agents.
  - **Cách 2 (Web Chat bị khoá mạng):** **Chrome Extension MV3** (`v0.6.2`, [browser-bridge](file:///d:/Code/muse-bridge/browser-bridge/manifest.json)) + **Tampermonkey Userscript** (`v0.6.2`, [muse-bridge.user.js](file:///d:/Code/muse-bridge/app/static/muse-bridge.user.js)) + [AGENT-SKILL.md](file:///d:/Code/muse-bridge/docs/AGENT-SKILL.md) giúp **`gemini.google.com`**, ChatGPT Web, **Claude Web (`claude.ai` / `claude.com`)**, AI Studio, DeepSeek và Grok sửa file qua khối `bridge-call` (hỗ trợ đủ **18 tools** + alias + `start_line`/`end_line`).
  - **Web Control Center (`/ui`):** Giao diện quản trị sáng, đơn giản để quản lý **Multi-Profile đích (`@profiles`)**, duyệt thư mục (`📂 Duyệt Folder`), tạm dừng/tiếp tục tức thì, đổi quyền `RO`/`RW`, cập nhật nóng tên miền Tailscale, bật/tắt Funnel, xem Audit Log, mở khoá IP và khôi phục Backup.
  - **Multi-User & Guest (v0.6.0):** Cấp **token riêng** cho từng người/agent qua tab **👥 Người dùng & Token** — role `guest` **chỉ đọc 5 tool** trên các profile được chọn (không chạm Admin API), role `user` 9 tool đọc/ghi file theo cấp `RO/RW` của profile. Token lưu plaintext trong `config.json` để owner xem/copy lại mọi lúc; rate limit tính riêng từng user; audit log ghi cột `user`.
- **Kiến trúc:** Atomic Architecture — [server.py](file:///d:/Code/muse-bridge/server.py) (23/35 dòng) + 4 Thin Facades ([config.py](file:///d:/Code/muse-bridge/app/config.py), [sandbox.py](file:///d:/Code/muse-bridge/app/sandbox.py), [auth.py](file:///d:/Code/muse-bridge/app/auth.py), [main.py](file:///d:/Code/muse-bridge/app/main.py)) + 24 Atom Modules (`≤ 400` dòng/file). Xem [ATOMIC-ARCHITECTURE-GUIDE.md](file:///d:/Code/muse-bridge/docs/ATOMIC-ARCHITECTURE-GUIDE.md) và [SPEC.md](file:///d:/Code/muse-bridge/SPEC.md).

> **Bản vá cách ly 2026-11-21:** Guest chỉ 5 tool đọc file/tìm kiếm; user thêm `repo_write`, `repo_replace`, `repo_write_many`, `repo_write_binary` (9 tool). Git (`status/diff/commit/push`), pytest, patch, move/delete/restore chỉ admin vì chưa có cách ly OS. Quyền kiểm trên đường dẫn canonical, không suy ra từ alias. Guest allowlist rỗng không có quyền; user allowlist rỗng vẫn chỉ vào các profile đã cấu hình và đang bật. Token non-admin không ghi thư mục cài bridge hoặc đọc thư mục log; các tool ghi vẫn có backup do server quản lý. Không chạy Git/pytest trên code không tin cậy kể cả bằng token admin.

---

## 1. Cài Đặt, Lấy Token & Khởi Chạy Server

### 1.1. Cài phụ thuộc & tạo cấu hình (chỉ làm 1 lần)
```powershell
pip install -r d:\Code\muse-bridge\requirements.txt
copy d:\Code\muse-bridge\config.example.json d:\Code\muse-bridge\config.json
python -c "import secrets; print('MUSE_BRIDGE_TOKEN=' + secrets.token_hex(32))"
```
- Lưu `MUSE_BRIDGE_TOKEN=<64_hex_chars>` vào [`.env`](file:///d:/Code/muse-bridge/.env) (dựa theo [`.env.example`](file:///d:/Code/muse-bridge/.env.example)). Không chia sẻ hoặc commit file `.env`.
- Kiểm tra danh sách thư mục ban đầu trong [config.json](file:///d:/Code/muse-bridge/config.json) (hoặc thêm/sửa trực tiếp bằng Web UI sau khi bật server).

### 1.2. Bật server & lấy token
- **Chạy với System Tray (khuyến nghị cho Windows):** chạy `d:\Code\muse-bridge\tray.cmd` ([tray.cmd](file:///d:/Code/muse-bridge/tray.cmd)) hoặc `pythonw tray.py` — icon cầu nối hiện trên khay hệ thống (nếu không thấy, bấm **mũi tên `^` ở góc phải thanh Taskbar**), tự khởi chạy server ngầm, double-click mở Web UI, menu chuột phải để Start/Stop, bật/tắt Funnel, bật autostart cùng Windows, và Kill Switch.
- **Tự khởi động cùng Windows:** Ứng dụng đã tự động cài đặt song song vào thư mục `Startup` (`Muse Bridge.lnk`) và Registry `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`. Quản lý qua CLI: `python scripts/setup_autostart.py [enable|disable|status]`.
- **Build lại `MuseBridgeTray.exe` sau khi đổi version:** chạy `d:\Code\muse-bridge\build_tray.cmd`.
  - Script tự đọc `VERSION` trong `app/config.py`, sinh `src_tray/Version.g.cs`, biên dịch bằng `csc.exe` có sẵn trong Windows (không cần Visual Studio) và in ra `version x.y.z` khi xong.
  - Tooltip tray hiển thị `Muse Bridge v<version>`: lấy từ `BuildInfo.Version` (nhúng lúc build), sau đó tự cập nhật theo `GET /healthz` mỗi 60 giây và mỗi lần mở menu chuột phải.
  - Script tự `taskkill` tray đang chạy trước khi build, đổi exe cũ thành `MuseBridgeTray.exe.old` (khôi phục nếu build lỗi), ghi log vào `logs\build_tray.log` và `pause` để đọc kết quả.
- **Chạy trước mặt (xem log trực tiếp):** nhấn đúp hoặc chạy `d:\Code\muse-bridge\start.cmd` ([start.cmd](file:///d:/Code/muse-bridge/start.cmd)).
- **Chạy nền độc lập (không tắt khi đóng cửa sổ chat/IDE):** chạy `d:\Code\muse-bridge\start-bg.cmd` ([start-bg.cmd](file:///d:/Code/muse-bridge/start-bg.cmd)).
- Kiểm tra server đang sống tại cổng `8931`:
  ```powershell
  curl.exe -s http://127.0.0.1:8931/healthz
  # Kỳ vọng: {"status":"ok","version":"0.6.2","tools":18}
  ```
- Mở [`.env`](file:///d:/Code/muse-bridge/.env) để copy giá trị `MUSE_BRIDGE_TOKEN=...` (dùng cho bước đăng nhập UI và cấu hình Agent).

### 1.3. Mở Tailscale Funnel công khai (giữ nguyên dịch vụ gốc ở `/`)
```powershell
tailscale funnel --bg --set-path /mcp http://127.0.0.1:8931/mcp
tailscale funnel --bg --set-path /ui http://127.0.0.1:8931/ui
tailscale funnel status
```
- **Lưu ý đường dẫn:** Trên `nhn-lenovo.tail2f8d1e.ts.net`, `/` trỏ sang `http://127.0.0.1:8788`, chỉ `/mcp` và `/ui` (bao gồm `/ui/api/*`) trỏ vào `muse-bridge` (`127.0.0.1:8931`). Không chạy `tailscale funnel --bg 8931` lên root `/` nếu đang chạy dịch vụ ở port `8788`.

---

## 2. Hướng Dẫn Kết Nối Cho Từng Loại AI Agent

### 2.1. Kết nối **Muse AI** (hoặc Claude Web / Antigravity / Cursor) qua MCP
1. **Cách A — Custom MCP Connector (Khuyên dùng):**
   - Trong Muse AI, vào mục **Connectors / Integrations → Add Custom MCP Connector**.
   - **Name:** `muse-bridge`
   - **URL / Endpoint:** `https://nhn-lenovo.tail2f8d1e.ts.net/mcp`
   - **Authentication / Header:**
     - Nếu chọn *Bearer Token*: dán giá trị `MUSE_BRIDGE_TOKEN` trong [`.env`](file:///d:/Code/muse-bridge/.env).
     - Nếu chọn *Custom Header*: `Authorization` = `Bearer <MUSE_BRIDGE_TOKEN>`.
   - Đính kèm hoặc dán nội dung file [AGENT-SKILL.md](file:///d:/Code/muse-bridge/docs/AGENT-SKILL.md) (hoặc tải bản có sẵn danh sách `@profiles` từ nút **⬇ Tải `SKILL.md`** trên `/ui`) vào System Instructions / phiên chat của Muse. *(Từ v0.5.0, file skill này tích hợp sẵn mục ⭐ CẬP NHẬT BẢN MỚI cho agent đã từng kết nối — một file duy nhất cho cả agent mới và agent cũ, không có prompt cập nhật riêng.)*
2. **Câu lệnh test đầu tiên gửi cho Muse AI:**
   ```text
   Hãy gọi repo_list với path="@profiles" để xem các đích đang mở trên máy tôi, sau đó đọc file @muse-bridge/README.md và kiểm tra repo_status của @smart-ai-router.
   ```
3. *(Nếu dùng giao diện web chat của AI không có mục Custom MCP Connector)*: dùng ngay **Mục 2.3 (Chrome Extension)** bên dưới.

### 2.2. Kết nối **ChatGPT Custom GPT Actions** / HTTP Agents (OpenAPI `3.1.0` & REST)
1. Trong phần **Configure → Actions → Import from URL**, dán schema công khai:
   ```text
   https://nhn-lenovo.tail2f8d1e.ts.net/ui/api/openapi.json
   ```
2. Đặt **Authentication** = `API Key` → `Auth Type: Bearer` → dán `MUSE_BRIDGE_TOKEN`.
3. Agent HTTP/Python cũng có thể gọi thẳng REST Endpoint:
   ```bash
   curl -s -X POST "https://nhn-lenovo.tail2f8d1e.ts.net/ui/api/tools/repo_read" \
     -H "Authorization: Bearer $MUSE_BRIDGE_TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"path": "@smart-ai-router/README.md", "offset": 1, "limit": 100}'
   ```

### 2.3. Kết nối **`gemini.google.com`**, **`claude.com`** & Web Chat (AI Studio, ChatGPT Free, DeepSeek, Grok)
1. Mở Chrome tới `chrome://extensions`, bật **Developer mode** (góc trên bên phải), bấm **Load unpacked** và chọn thư mục `d:\Code\muse-bridge\browser-bridge` ([manifest.json](file:///d:/Code/muse-bridge/browser-bridge/manifest.json), phiên bản `v0.6.2`, hỗ trợ đủ 18 tools).
   - *(Thay thế nếu dùng Tampermonkey)*: vào Web UI `/ui` → bấm **🧩 Tải Userscript** (hoặc `GET /ui/api/userscript.user.js`) để cài `muse-bridge.user.js` (`v0.6.2`, hỗ trợ đủ 18 tools).
2. Bấm icon **Muse Bridge** trên thanh công cụ Chrome:
   - Chọn **Bridge URL**: `Localhost :8931` (`http://127.0.0.1:8931`) nếu chạy cùng máy, hoặc `Tailscale Funnel` (`https://nhn-lenovo.tail2f8d1e.ts.net`).
   - Dán `MUSE_BRIDGE_TOKEN` → bật **Auto-Run** (nếu muốn tự chạy & tự gửi kết quả lại cho Web AI) → bấm **Lưu** & **Kiểm tra kết nối**.
3. Mở `https://gemini.google.com`, `https://claude.com` hoặc `https://chatgpt.com`, mở tiện ích **🔌 Muse Bridge** ở góc phải dưới → bấm **📋 Nạp `SKILL.md` vào ô chat** (hoặc đính kèm file [AGENT-SKILL.md](file:///d:/Code/muse-bridge/docs/AGENT-SKILL.md)) và gửi cho Agent để bắt đầu đọc/sửa code.

---

## 3. Quản Trị Qua Web Control Center (`/ui`) & Multi-Profile (`@profiles`)

Truy cập `http://127.0.0.1:8931/ui` (hoặc `https://nhn-lenovo.tail2f8d1e.ts.net/ui`) và đăng nhập bằng `MUSE_BRIDGE_TOKEN`:

- **Tab 🌐 Tên miền & Kết nối:**
  - Gạt công tắc bật/tắt **MCP Endpoint (`/mcp`)** và **Web UI Funnel (`/ui`)** mà không ảnh hưởng port `8788`.
  - Cập nhật nóng tên miền Tailscale (`tailscale_domain`) & `allowed_hosts` (nhập tay hoặc bấm **✨ Tự động lấy từ Tailscale**) áp dụng ngay trong RAM không cần restart.
  - **Xoay Token Mới** và nút khẩn cấp **🚨 Kill Switch** (ngắt **cả `/mcp` lẫn `/ui`** + xoay token mới).
- **Tab 🎯 Đích & Phân quyền (Multi-Profile):**
  - Thêm/Sửa/Xoá nhiều thư mục đích (`profiles`), bấm **📂 Duyệt Folder** để chọn trực quan từng ổ đĩa/thư mục.
  - Chuyển tức thì **⏸ Tạm dừng / ▶ Tiếp tục** (khi tạm dừng, mọi lệnh của Agent vào đích đó bị chặn ngay với lỗi `[profile_paused]`), đổi **Đọc & Ghi (RW) / Chỉ đọc (RO)**, hoặc **⭐ Mặc định**.
  - Khung **🤖 Bộ Kết Nối Đa Agent & Tải `SKILL.md`**: chọn nhanh cấu hình cho Gemini Web / MCP / OpenAPI kèm nút copy/tải `SKILL.md` live và Userscript.
- **Tab 👥 Người dùng & Token (v0.6.0):**
  - Tạo **guest** (bắt buộc chọn ≥ 1 profile; chỉ dùng 5 tool đọc) hoặc **user** (9 tool đọc/ghi file, profile `[]` = tất cả) kèm hạn dùng ISO và rate/phút tuỳ chọn.
  - Token dạng `mb_g_<32hex>` / `mb_u_<32hex>`, lưu plaintext trong `config.json` — nút **👁 Xem** và **📋 Copy** lấy lại token bất kỳ lúc nào; **🔑** xoay token, **⏸/▶** tạm dừng, **🗑** xoá (hiệu lực ngay).
  - Agent/cộng sự dán token riêng vào connector MCP/REST như token admin; Admin API (rotate token, kill-switch, duyệt ổ đĩa…) chỉ role `admin` (token `.env`) gọi được, role khác nhận `403 admin_required`. Guest đăng nhập `/ui` chỉ thấy danh sách profile được cấp (ẩn 4 tab admin).
  - **Hướng dẫn User & Profile cho agent (2026-11-21):** [AGENT-SKILL.md — Kịch bản 3](docs/AGENT-SKILL.md#kịch-bản-3--hướng-dẫn-chính-người-sử-dụng-tạo-user--profile) có lời thoại làm rõ nhu cầu, tạo đích → tạo user/gán ID → người dùng tự cấu hình token → kiểm `repo_list("@profiles")` bằng đúng kết nối được cấp. Không yêu cầu dán token vào chat. UI chưa có nút sửa membership/hạn dùng/rate cho user cũ; xem [Human Guide §7.2](docs/HUMAN-GUIDE.md#72-tạo--quản-lý) về Admin API `action="update"`.
  - **Copy trực tiếp trên UI:** vào tab **Đích & Phân quyền** → **Bộ Kết Nối Đa Agent** → chọn Web Chat/MCP/OpenAPI → bấm **Copy cấu hình / Prompt (kèm User/Profile)**. Prompt được dựng **tự động từ `docs/AGENT-SKILL.md` (một nguồn duy nhất)** qua `GET /ui/api/prompt?mode=` — có hướng dẫn tạo đích/user và kiểm quyền, dán thẳng cho agent, không cần đính kèm file MD. Đổi nội dung prompt chỉ cần sửa file skill + reload `/ui`, không sửa JS, không restart bridge. **Sau khi cập nhật code cần restart tray** để endpoint mới sống; trước khi restart UI sẽ hiện gợi ý dùng "Copy SKILL.md (Live)".
- **Tab 📜 Nhật ký hoạt động & Tab 🕒 Khôi phục File:**
  - Xem real-time mọi lệnh từ Agent (`logs/calls.jsonl`, kèm cột `User` và lọc `error`/`failed`/`timeout`), mở khoá IP bị chặn brute-force (`429 ip_locked`).
  - Xem lại và khôi phục nguyên tử lossless các bản backup snapshot tự động trong `logs/backups/` (chặn preview rác nếu là file nhị phân).
- **Ngắt khẩn cấp bằng 1 click từ máy:** chạy `d:\Code\muse-bridge\stop-and-revoke.cmd` ([stop-and-revoke.cmd](file:///d:/Code/muse-bridge/stop-and-revoke.cmd)).

### Cách Agent định tuyến thư mục đích (`@profiles`)
- `repo_list(path="@profiles")`: trả danh sách profile đang bật (`enabled=true`) kèm `default_profile` mà không quét đĩa.
- Truy cập file trong profile bất kỳ: **`@<profile_id>/đường/dẫn`** (ví dụ `@muse-bridge/app/config.py`).
- Đường dẫn tương đối (`app/config.py`): tự trỏ vào `default_profile`.
- Với 4 tool git/test (`repo_status`, `repo_diff`, `repo_patch`, `repo_test`): truyền `repo="<profile_id>"` (hoặc `"default"`).

---

## 4. Danh Sách 18 Tools Chính Thức

| Nhóm | Tool | Mô tả |
|---|---|---|
| Read | `repo_list` | Liệt kê cây thư mục (≤ 500 entry) hoặc `@profiles` để tự khám phá đích |
| Read | `repo_read` | Đọc file kèm `{sha256, total_lines, size_bytes, truncated}`, ẩn deny list |
| Read | `repo_grep` | Tìm regex bằng `ripgrep` (`--max-filesize 2M`, timeout `10s`, hậu kiểm sandbox) |
| Read | `repo_status` | Chạy `git status --short --branch` trong `repo` (`@id` hoặc `default`), lọc deny list |
| Read | `repo_diff` | Chạy `git diff` đã loại trừ file nhạy cảm, giới hạn `≤ 64 KB` |
| Write | `repo_write` | Tạo file mới hoặc ghi đè bắt buộc `expected_sha256`, backup snapshot + atomic write |
| Write | `repo_replace` | Sửa 1 đoạn hoặc multi-edit nguyên tử bắt buộc `expected_sha256`, trả `new_sha256` |
| Write | `repo_patch` | Parse & xác thực unified diff (`diff_validator`), backup snapshot, `git apply` |
| Exec | `repo_test` | Chạy `pytest -p no:cacheprovider` chỉ trong `tests/` của `repo`, env đã xoá secret |
| Write | `repo_delete` | **Chỉ profile `rwd`.** Đưa tệp/thư mục vào `logs/trash/` (phục hồi được), chặn xoá root/profile, `recursive=true` cho thư mục |
| Write | `repo_commit` — ⛔ chỉ chạy khi chủ máy ra lệnh hoặc đã được hỏi ý kiến (quy tắc ở `docs/AGENT-SKILL.md` Bước 3c) | **Profile `rw` trở lên.** Stage thay đổi (trừ deny list + `exclude`) rồi `git commit -m`; chặn commit file nhạy cảm, `[nothing_to_commit]` khi không có gì staged |
| Write | `repo_push` | **Profile `rw` trở lên.** `git push <remote> <branch>` (mặc định branch hiện tại), remote/branch được kiểm tra chặt, timeout tối đa 300s |
| Write | `repo_move` | Đổi tên/di chuyển tệp/thư mục trong `write_roots` (đích phải chưa tồn tại, chặn di chuyển gốc profile, hỗ trợ `expected_sha256`) |
| Write | `repo_restore` | Liệt kê `logs/trash/` hoặc khôi phục 1 mục đã xoá mềm về `dest_path` chỉ định |
| Read | `repo_read_many` | Đọc tối đa 20 file trong 1 lần gọi (lỗi từng file báo riêng) — tránh dính rate limit khi đồng bộ nhiều file |
| Write | `repo_write_many` | Ghi tối đa 20 file trong 1 lần gọi, kiểm tra toàn bộ `expected_sha256` trước khi ghi bất kỳ file nào |
| Read | `repo_read_binary` | Đọc 1 chunk của file bất kỳ dạng base64 (mặc định 32 KB, tối đa 45 KB/chunk), kèm `sha256` toàn file — đọc được ảnh/file lớn theo chunk |
| Write | `repo_write_binary` | Ghi 1 chunk base64 (`append=false` ghi nguyên tử + backup, `append=true` nối tiếp) — tải file nhị phân/file lớn lên theo chunk |

### Cấp quyền Profile (`mode`)

| Mode | Cấp | Tool được phép |
|---|---|---|
| `ro` — Chỉ đọc | 0 | `repo_list`, `repo_read`, `repo_grep`, `repo_status`, `repo_diff` |
| `rw` — Đọc & Ghi | 1 | + `repo_write`, `repo_replace`, `repo_patch`, `repo_commit`, `repo_push`, `repo_move`, `repo_restore`, `repo_write_many`, `repo_write_binary` |
| `rwd` — Đọc, Ghi & Xoá | 2 | + `repo_delete` (chuyển vào `logs/trash/`) |

Cấu hình tại `/ui` → tab **Đích làm việc**, hoặc qua `POST /ui/api/profiles|toggle` với `mode` = `ro` / `rw` / `rwd`.

---

## 5. Kiểm Thử (`89/89 Passing`) & Kết Quả Đo Thực Tế

- **Audit & Hardening 2 Vòng (`2026-11-22`, 40 bugs + 40 improvements):** `python -m pytest -v` → **89 passed trong 32.15s**, 0 skipped/errors (73 baseline + 11 test `tests/test_audit_round1.py` + 5 test `tests/test_audit_round2.py`); `csc.exe` biên dịch `MuseBridgeTray.exe` exit 0; `node --check` 4/4 file JS exit 0; `check_atomic_arch.py --strict-code` PASS. Chi tiết xem [`docs/AUDIT-REPORT-2026-11-22.md`](file:///d:/Code/muse-bridge/docs/AUDIT-REPORT-2026-11-22.md). *Chưa kiểm live Extension 18 tools trên trình duyệt, Tray GUI mới hoặc Tailscale Funnel sau đợt vá.*

- **Prompt UI một nguồn (2026-11-21):** `python -m pytest -v` → **73 passed trong 16.96s**, 0 skipped/errors (mốc lịch sử trước đợt Audit).

- **Hồi quy UI prompt hardcode (Task 7.6, cùng ngày trước khi tách một nguồn):** `python -m pytest -v` → **71 passed trong 28.41s** tại thời điểm đó; số liệu này là lịch sử, bản hiện hành là 73/73 phía trên.

- **Hồi quy UI prompt User/Profile (2026-11-21):** `python -m pytest -v` → **71 passed trong 28.41s**, 0 skipped/errors. Thông tin Task 7.5 cùng ngày (trước khi sửa UI) ghi 68 passed; bảng bên dưới giữ các phép đo lịch sử ngày 2026-11-18, không phải số đo lại trong lượt này.

```powershell
python d:\Code\muse-bridge\scripts\sync_repo_rules.py --check
python d:\Code\muse-bridge\scripts\check_atomic_arch.py --strict-code
python -m pytest -v
```

| Phép đo | Kết quả quan sát |
|---|---|
| `python -m pytest -v` (toàn suite 7 files) | **33/33 PASSED** (`25.50s`, 0 skipped, 0 errors, đã kiểm cả `repo_replace` fallback/backtick, `SAI-14` & REST tool alias `repo_search` → `repo_grep`) |
| `GET http://127.0.0.1:8931/healthz` | `200 OK` (`{"status":"ok","version":"0.6.2","tools":18}`) |
| `OPTIONS https://nhn-lenovo.tail2f8d1e.ts.net/ui/api/tools` | `204 No Content` (`access-control-allow-origin: *`, `access-control-allow-private-network: true`) |
| `GET https://nhn-lenovo.tail2f8d1e.ts.net/ui/api/openapi.json` | `200 OK` (`openapi: 3.1.0`, `10` paths công khai) |
| `POST https://nhn-lenovo.tail2f8d1e.ts.net/ui/api/tools/repo_list` (`@profiles`) | `200 OK` (`5.3 ms`, `ok: True`, `["smart-ai-router", "muse-bridge"]`) |
| `GET https://nhn-lenovo.tail2f8d1e.ts.net/ui/api/skill.md` & `userscript.user.js` | `200 OK` (`7325` bytes & `7524` bytes) |
| `GET https://nhn-lenovo.tail2f8d1e.ts.net/ui` | `200 OK` (`40020` bytes, Bộ Kết Nối Đa Agent + Multi-Profile + Folder Browser) |
| `POST https://nhn-lenovo.tail2f8d1e.ts.net/mcp` (`tools/list`) | `200 OK` (đủ `9` tools) |
| `tailscale funnel status` | `/` → `http://127.0.0.1:8788` (còn nguyên); `/ui` → `http://127.0.0.1:8931/ui`; `/mcp` → `http://127.0.0.1:8931/mcp`; `:8999` → `http://127.0.0.1:8999` |
| **Nghiệm thu thực tế từ Meta Muse AI VM (Task 5.1)** | **ĐỦ 9/9 TOOLS + SANDBOX PASS:** `repo_list` (`0.29–3366.45 ms`), `repo_read` (`2.49–52.63 ms`), `repo_grep` (`984.51 ms`), `repo_status` (`300.99 ms`), `repo_diff` (`239.43 ms`), `repo_write` (`65.54 ms`), `repo_replace` (`29.24 ms`), `repo_patch` (`282.27 ms`, đã vá thêm `SAI-14` để nhận context LF & giữ nguyên LF/CRLF), `repo_test` (`7741.0 ms`, `6 passed`); chặn `@muse-bridge/.env` (`3.39 ms`) & `@smart-ai-router/providers.json` (`1.84 ms`) với `[denied_path]`. |
| **Nghiệm thu Web Chat `chatgpt.com` (Chrome Extension `v0.4.1`)** | **Đạt mục tiêu (`2026-11-18 16:13`, `calls.jsonl` dòng 95–102):** ChatGPT đọc OpenAPI `3.1.0`, chạy thật qua Extension trên Chrome `repo_list @profiles` (`0.28–0.69 ms`), `repo_replace` dài có `\r\n` + backtick (`34.88 ms` chặn chuẩn `sha256_mismatch`; `147.93 ms` OK ghi dòng 14 của `D:/Code/smart-ai-router/museai.md`, `1492` bytes, `sha256: 44838cd2...`), và `repo_read` (`15.3 ms`) xác nhận đủ chữ ký của cả 3 agent (`Muse AI` + `Antigravity` + `ChatGPT`). |
| **Nghiệm thu Auto-Run `gemini.google.com` (`v0.4.2` → `v0.4.3`)** | **Đạt mục tiêu (`2026-11-18 16:47–16:48`, `calls.jsonl` dòng 103–111):** `Auto-Run` tự chạy **9 lệnh liên tiếp trong 61 giây** (`repo_list` `0.17–144.24 ms`, `repo_read` `2.92–10.05 ms`), lập bản đồ kiến trúc `D:/Code/smart-ai-router` chính xác 100%; đã vá triệt để lỗi cuộn nhầm sidebar lịch sử chat bên trái trong `v0.4.3`. |
| **Nghiệm thu Auto-Run `claude.com` (`v0.4.4` → `v0.4.6`)** | **Đạt mục tiêu (`2026-11-18 17:06–17:36`, `calls.jsonl` dòng 112–123):** Chạy tự động mạch lạc tới khi hoàn tất phân tích `smart-ai-router`: `repo_list @profiles` (`0.22 ms`), `repo_list` (`11.17–197.84 ms`), `repo_read` (`4.01–15.97 ms`), và `repo_search` + `query` tự ánh xạ sang `repo_grep` (`146.28 ms`, `2368` bytes) + tự động gửi bằng nút `↵` cô lập trong `findComposerBox`. |
| **Chưa kiểm chứng** | Đã nghiệm thu đủ 4 nền tảng (`Muse AI VM`, `chatgpt.com`, `gemini.google.com`, `claude.com`) và khởi tạo Git + `pre-commit` hook; chỉ còn các trang phụ (`aistudio.google.com`, `chat.deepseek.com`, `grok.com`) chưa bấm thử trực tiếp trên trình duyệt. |

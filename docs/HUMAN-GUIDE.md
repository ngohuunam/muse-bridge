# 📘 muse-bridge — Hướng Dẫn Sử Dụng Cho NGƯỜI DÙNG (Human Guide)

> **Phiên bản:** `0.6.2` — cập nhật `2026-11-22`
> Tài liệu dành cho **người vận hành** (owner máy Windows). Hướng dẫn cho **AI Agent** xem [`AGENT-GUIDE.md`](AGENT-GUIDE.md);
> skill live (kèm danh sách `@profiles` hiện tại) tải từ `/ui` hoặc `GET /ui/api/skill.md`.
> Kiến trúc kỹ thuật chi tiết: [`SPEC.md`](../SPEC.md) · [`ATOMIC-ARCHITECTURE-GUIDE.md`](ATOMIC-ARCHITECTURE-GUIDE.md) · [`AUDIT-REPORT-2026-11-22.md`](AUDIT-REPORT-2026-11-22.md).

> **Bản vá cách ly 2026-11-21:** Guest chỉ 5 tool đọc file/tìm kiếm; user thêm `repo_write`, `repo_replace`, `repo_write_many`, `repo_write_binary` (9 tool). Git (`status/diff/commit/push`), pytest, patch, move/delete/restore chỉ admin vì chưa có cách ly OS. Quyền kiểm trên đường dẫn canonical, không suy ra từ alias. Guest allowlist rỗng không có quyền; user allowlist rỗng vẫn chỉ vào các profile đã cấu hình và đang bật. Token non-admin không ghi thư mục cài bridge hoặc đọc thư mục log; các tool ghi vẫn có backup do server quản lý. Không chạy Git/pytest trên code không tin cậy kể cả bằng token admin.

---

## 0. TL;DR — 5 phút để có bridge chạy

```powershell
# 1) Cài phụ thuộc + tạo token + copy config (chỉ làm 1 lần)
pip install -r d:\Code\muse-bridge\requirements.txt
copy d:\Code\muse-bridge\config.example.json d:\Code\muse-bridge\config.json
python -c "import secrets; print('MUSE_BRIDGE_TOKEN=' + secrets.token_hex(32))"
#    -> dán dòng vừa in vào d:\Code\muse-bridge\.env

# 2) Chạy bằng System Tray (khuyến nghị)
d:\Code\muse-bridge\tray.cmd

# 3) Kiểm tra sống
curl.exe -s http://127.0.0.1:8931/healthz
#    Kỳ vọng: {"status":"ok","version":"0.6.2","tools":18}
```

Mở `http://127.0.0.1:8931/ui` → dán token `.env` để vào Web UI.

---

## 1. muse-bridge là gì (và KHÔNG là gì)

**Là:** một cầu nối MCP/REST chạy trên máy Windows của bạn, cho phép AI Agent (Muse AI trên cloud, ChatGPT, Gemini Web, Claude Web, Cursor, Antigravity…) **đọc / tìm / sửa / chạy test** trên các thư mục code bạn mở, an toàn và có nhật ký.

**KHÔNG là:**
- Không có tool shell tự do. Tuy nhiên `repo_test` thực thi code pytest và Git có thể gọi helper/hook: các tool này chỉ dành cho admin và repo tin cậy.
- Không mở port ra LAN — chỉ bind `127.0.0.1:8931`, ra ngoài qua **Tailscale Funnel** có HTTPS thật.
- Không phải dịch vụ port 8788 ở Funnel `/` — bridge chiếm riêng path `/mcp` và `/ui`.

**4 lớp bảo vệ:** Bearer token (constant-time) → rate limit + khoá IP → path sandbox (chặn NTFS ADS/8.3/symlink/deny list) → optimistic lock `expected_sha256` + backup tự động.

---

## 2. Yêu cầu hệ thống

| Thành phần | Yêu cầu | Ghi chú |
|---|---|---|
| OS | Windows 10/11 | NTFS; đường dẫn hỗ trợ `D:/...` |
| Python | 3.12+ | `mcp==1.26.0`, `uvicorn`, `pytest` theo `requirements.txt` |
| ripgrep | `rg` trong PATH | `repo_grep` dùng; thiếu thì tool tìm kiếm lỗi |
| git | trong PATH | cho `repo_status/diff/commit/push` |
| Tailscale | tuỳ chọn | chỉ cần khi muốn agent cloud (Muse VM) gọi vào |
| .NET Framework 4.x | có sẵn trên Windows | để build tray bằng `csc.exe` |

---

## 3. Cài đặt lần đầu (chi tiết)

### 3.1. Cấu hình định danh bảo mật (`.env`)
```powershell
python -c "import secrets; print('MUSE_BRIDGE_TOKEN=' + secrets.token_hex(32))"
```
- Copy `d:\Code\muse-bridge\.env.example` → `.env`, dán dòng `MUSE_BRIDGE_TOKEN=<64 hex>` vào.
- Token này là **admin duy nhất**. Từ v0.6.0 có thể tạo thêm token `guest`/`user` trong tab 👥 (mục 8).
- **Không** chia sẻ/commit `.env`. `.gitignore` đã chặn `.env` và `config.json`.

### 3.2. Cấu hình thư mục đích (`config.json`)
```powershell
copy d:\Code\muse-bridge\config.example.json d:\Code\muse-bridge\config.json
```
Các khoá chính:
| Khoá | Ý nghĩa |
|---|---|
| `read_roots` | gốc được **đọc** (vd `["D:/Code"]`) |
| `write_roots` | gốc được **ghi/xoá** (vd `["D:/Code/smart-ai-router", "D:/Code/muse-bridge"]`) |
| `denied_repos` | repo con bị chặn hẳn (dữ liệu khách hàng nhạy cảm…) |
| `default_profile` | profile mặc định cho đường dẫn tương đối |
| `profiles` | danh sách đích: `{id, name, path, mode (ro/rw/rwd), enabled, is_default, description}` |
| `users` | (v0.6.0) mảng user/guest — **quản lý bằng UI**, không sửa tay |
| `rate_limit_per_minute` | trần request/phút toàn cục (user có thể có trần riêng) |
| `allowed_hosts` | whitelist Host cho TransportSecurity (giữ domain Tailscale) |

Có thể sửa toàn bộ profile/rate trong Web UI (tab 🎯 và ⚙ nâng cao) — **không cần restart**.

### 3.3. Thư mục log
`logs/` tự tạo: `calls.jsonl` (audit), `backups/` (snapshot trước mỗi lần sửa), `trash/` (file bị `repo_delete`), `build_tray.log`.

---

## 4. Khởi chạy & quản lý

### 4.1. Các cách chạy
| Cách | Lệnh | Khi nào dùng |
|---|---|---|
| **System Tray (khuyến nghị)** | `d:\Code\muse-bridge\tray.cmd` (hoặc `pythonw tray.py`) | Chạy nền, có icon khay, menu Start/Stop/Funnel/Kill Switch |
| Chạy trước mặt (xem log) | `d:\Code\muse-bridge\start.cmd` | Debug, xem log trực tiếp |
| Chạy nền độc lập | `d:\Code\muse-bridge\start-bg.cmd` | Không muốn tray, vẫn tách khỏi cửa sổ chat/IDE |

- Icon tray nằm ở khay hệ thống (bấm mũi tên `^` cạnh Taskbar nếu không thấy). **Double-click = mở Web UI.**
- Menu chuột phải: `🌐 Mở Web UI` · `▶ Start Server` / `⏹ Stop Server` · `📋 Xem Log` · `🔗 Funnel /mcp ON/OFF` · `🚀 Khởi động cùng Windows` · `🛑 Kill Switch` · `❌ Exit`.

### 4.2. Tự khởi động cùng Windows
- Ứng dụng tự cài **2 tầng**: shortcut trong Startup (`Muse Bridge.lnk`) + Registry `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`.
- Quản lý bằng CLI: `python scripts/setup_autostart.py [enable|disable|status]`.

### 4.3. Build / cập nhật tray sau khi đổi version
```powershell
d:\Code\muse-bridge\build_tray.cmd
```
- Script đọc `VERSION` trong `app/config.py` → sinh `src_tray/Version.g.cs` → `taskkill` tray cũ → build bằng `csc.exe` → log `logs/build_tray.log`, in `version x.y.z`.
- **Tooltip tray** hiển thị `Muse Bridge v<version>`: lấy `BuildInfo` nhúng lúc build (kẹp ≤ 63 ký tự), sau đó tự cập nhật theo `GET /healthz` mỗi 60 giây → server mới hơn exe vẫn hiện đúng version runtime.
- Tray dùng `Mutex` đơn thực thể (`Local\MuseBridgeTray_SingleInstance`) chống mở trùng nhiều icon, tự đọc `port` từ `config.json` (không hardcode `.env`), và Kill Switch tắt **cả `/mcp` lẫn `/ui`**. Tray không liên quan tới logic tool — không cần build lại khi chỉ sửa Python.

### 4.4. Kiểm tra sức khoẻ
```powershell
curl.exe -s http://127.0.0.1:8931/healthz
# {"status":"ok","version":"0.6.2","tools":18}
```
`tools` = số tool server đang phục vụ (`9` ≤ v0.4.1 · `10` v0.4.2 · `12` v0.4.3 · `18` v0.5.0+). Nếu nhỏ hơn mong đợi → server đang chạy bản cũ, restart qua tray.

### 4.5. Mở ra internet bằng Tailscale Funnel (tuỳ chọn)
```powershell
tailscale funnel --bg --set-path /mcp http://127.0.0.1:8931/mcp
tailscale funnel --bg --set-path /ui  http://127.0.0.1:8931/ui
tailscale funnel status
```
- `/` (root) vẫn trỏ dịch vụ khác ở port `8788` — **không đụng**. Chỉ `/mcp` và `/ui` (gồm `/ui/api/*`) vào `8931`.
- Cập nhật domain mới trong UI tab 🌐 (áp dụng nóng trong RAM, không cần restart).

---

## 5. Web Control Center (`/ui`) — tour 5 tab

Truy cập `http://127.0.0.1:8931/ui` (hoặc `https://<domain>/ui`), dán `MUSE_BRIDGE_TOKEN` (hoặc mở từ loopback sẽ tự điền token owner).

| Tab | Việc bạn làm được |
|---|---|
| 🌐 **Tên miền & Kết nối** | Đổi `tailscale_domain` + `allowed_hosts` (nút ✨ tự lấy từ Tailscale); bật/tắt Funnel `/mcp` & `/ui` bằng công tắc; **🔑 Xoay Token Mới**; **🚨 Kill Switch** (tắt **cả `/mcp` lẫn `/ui`** + xoay token ngay) |
| 🎯 **Đích & Phân quyền** | Thêm/sửa/xoá profile; 📂 Duyệt Folder chọn thư mục trực quan; đổi cấp **RO/RW/RWD**; ⏸ Tạm dừng / ▶ Tiếp tục; ⭐ đặt mặc định; khung 🤖 Bộ Kết Nối Đa Agent (copy prompt/SKILL.md, tải Userscript); ⚙ cấu hình nâng cao `read_roots`/`write_roots`/`denied_repos`/rate |
| 👥 **Người dùng & Token** (v0.6.0) | Tạo **guest/user**, xem/copy token bất kỳ lúc nào, rotate/pause/xoá, đặt hạn dùng + rate riêng (mục 8) |
| 📜 **Nhật ký hoạt động** | Xem realtime `calls.jsonl` (hiển thị cả cột **User**, lọc `error`/`failed`/`timeout`/tool/từ khoá), KPI, **mở khoá IP** bị brute-force |
| 🕒 **Khôi phục File** | Liệt kê snapshot trong `logs/backups/`, xem trước nội dung text (tự chặn preview rác nếu file nhị phân), khôi phục nguyên tử lossless về file đích |

- Đăng nhập bằng token **guest/user** → chỉ thấy tab 🎯 ở chế độ rút gọn (chỉ profile được cấp, ẩn 4 tab admin).
- Ngắt khẩn cấp 1 click từ máy: `d:\Code\muse-bridge\stop-and-revoke.cmd`.

---

## 6. Multi-Profile — cách Agent định tuyến thư mục

- `repo_list(path="@profiles")` → danh sách profile đang bật + `default_profile` (không quét đĩa).
- Cú pháp truy cập: **`@<profile_id>/đường/dẫn`** (vd `@smart-ai-router/app/main.py`); đường dẫn tương đối (`app/config.py`) rơi vào `default_profile`.
- 4 tool git/test nhận `repo="<profile_id>"` hoặc `"default"`.
- **Mode 3 cấp:** `ro` = đọc · `rw` = đọc+ghi · `rwd` = đọc+ghi+xoá (`repo_delete` chỉ chạy trên `rwd`).
- Khi profile `enabled=false` (⏸) mọi lệnh vào đó bị chặn ngay `[profile_paused]`.

**Gợi ý tổ chức:** 1 profile cho mỗi repo bạn muốn agent sửa (`rw`/`rwd`), các repo chỉ để đọc để `ro` (nếu không muốn đưa vào `write_roots`).

---

## 7. Người dùng & Guest (v0.6.0)

### 7.1. Ba role
| Role | Token | Quyền |
|---|---|---|
| **admin** | `MUSE_BRIDGE_TOKEN` trong `.env` (64 hex) | Toàn bộ 18 tool + toàn bộ Admin API + mọi profile |
| **user** | `mb_u_<32hex>` (tạo trên tab 👥) | 9 tool đọc/ghi file theo cấp RO/RW từng profile; **không** chạm Admin API (403) |
| **guest** | `mb_g_<32hex>` | **5 tool đọc** (`repo_list`, `repo_read`, `repo_grep`, `repo_read_many`, `repo_read_binary`), chỉ trên `allowed_profiles` bắt buộc khai báo |

### 7.2. Tạo & quản lý

**Copy/paste từ Dashboard:** tab **Đích & Phân quyền** → **Bộ Kết Nối Đa Agent** → chọn kiểu kết nối → **Copy cấu hình / Prompt (kèm User/Profile)**. Nội dung do server dựng **trực tiếp từ `docs/AGENT-SKILL.md`** (một nguồn duy nhất, kèm trạng thái live và khối kết nối theo kiểu) — không cần tải hay gửi file MD riêng. Nút **Copy SKILL.md (Live)** vẫn là bản tham khảo đầy đủ. Sửa quy trình: chỉ sửa file skill + reload `/ui`, không sửa JS. **Sau khi cập nhật code cần restart tray** để endpoint mới sống; UI sẽ tự gợi ý dùng Copy SKILL.md (Live) nếu endpoint chưa có.

**Phân biệt:** Profile là thư mục/repo cho agent làm việc; User là danh tính/token; `allowed_profiles` gán user vào các **ID profile**. Nếu nhờ agent hướng dẫn, agent dùng [AGENT-SKILL.md — Kịch bản 3](AGENT-SKILL.md#kịch-bản-3--hướng-dẫn-chính-người-sử-dụng-tạo-user--profile), không cần bạn gửi token trong chat.

1. Nếu chưa có đích: admin vào tab **🎯 Đích & Phân quyền** → nhập Mã đích, Tên, chọn thư mục **đã tồn tại trên máy bridge** bằng **📂 Duyệt Folder**, chọn RO (xem) hoặc RW (sửa file) → **+ Lưu Đích**. Chỉ chọn RWD khi cần xoá bằng admin; không tự bật quyền xoá cho guest/user. ID trùng sẽ sửa đích cũ; chỉ đặt mặc định khi thực sự muốn đổi cách phân giải đường dẫn tương đối.
2. Tab **👥 Người dùng & Token** → nhập Tên, Role, các **ID profile không có `@`** cách nhau dấu phẩy (ví dụ `demo-app,docs-review`), hạn dùng ISO tương lai có múi giờ (tuỳ chọn), rate/phút (tuỳ chọn) → **+ Tạo User**. Guest cần ≥ 1 profile; user để trống = mọi profile đã cấu hình và bật, kể cả đích thêm sau — nên nhập rõ ID để giới hạn scope.
3. Token hiện ở cột Token (đang mask) — bấm **👁 Xem** hoặc **📋 Copy** để lấy lại **bất cứ lúc nào** (không phải "chỉ hiện 1 lần").
4. Người được cấp tự dán token riêng vào trường credential của connector/Extension, **không vào chat với AI**, không dùng/chia sẻ token admin thay thế. Nhờ agent gọi `repo_list("@profiles")` bằng kết nối mới để kiểm đúng đích; list không chứng minh đã đọc/ghi file.
5. **🔑** rotate token (token cũ chết ngay), **⏸/▶** tạm dừng/tiếp tục, **🗑** xoá. Không xoá/tạo lại để sửa quyền; nếu lỡ lộ token, xoay đúng token đã lộ và cập nhật connector.

**Đã nói SAI → Đúng (đối chiếu code 2026-11-21):** trước đây troubleshooting bảo gia hạn ngay trên tab 👥; thực tế UI **chưa có nút sửa membership/hạn dùng/rate** của user đã tạo. Backend hỗ trợ `POST /ui/api/users` với `action="update"`, chỉ admin. Ví dụ dưới đây để **chủ máy chạy trong PowerShell cục bộ**, không cần gửi secret/response cho agent; thay `reviewer` và danh sách ID bằng dữ liệu đã chốt:

```powershell
# Nhập token admin vào prompt ẩn tại máy của bạn; không chép token vào lệnh/chat.
$credential = Get-Credential -UserName 'owner' -Message 'Nhập token admin vào ô Password'
$headers = @{ Authorization = 'Bearer ' + $credential.GetNetworkCredential().Password }
$body = @{ action = 'update'; id = 'reviewer'; allowed_profiles = @('demo-app', 'docs-review') } | ConvertTo-Json
try {
    $result = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8931/ui/api/users' -Headers $headers -ContentType 'application/json' -Body $body
    $result | Select-Object updated, @{Name='user_id';Expression={$_.user.id}}
} finally {
    Remove-Variable credential, headers, result -ErrorAction SilentlyContinue
}
```

- `allowed_profiles` thay thế **toàn bộ** danh sách, không nối thêm. Gia hạn: thay field đó trong `$body` bằng `expires_at` với thời điểm ISO tương lai đã chốt; `null` = không hết hạn, chỉ dùng khi chủ động muốn bỏ hạn. Có thể đặt `rate_limit_per_minute`; update không đổi role/token.
- API trả user **kèm token plaintext**, nên ví dụ chỉ in `updated`/ID; không in raw response. Không có khả năng gọi API → dừng, không tìm nút UI không tồn tại hay sửa tay `config.json`.
- **Chưa verify:** quy trình và ví dụ PowerShell mới được đối chiếu mã UI/API ngày 2026-11-21, chưa chạy với token thật hoặc nghiệm thu bằng trình duyệt/connector.

### 7.3. Hành vi & mã lỗi họ sẽ thấy
| Tình huống | Phản hồi |
|---|---|
| guest gọi tool ghi/xoá | `400 [tool_denied_for_role]` (bình thường) |
| truy cập profile ngoài allowlist | `400 [profile_not_allowed]` |
| gọi Admin API (`/ui/api/admin/*`, rotate, kill-switch…) | `403 admin_required` |
| token bị pause | `401 user_disabled` |
| token quá hạn / `expires_at` sai ISO | `401 user_expired` / `invalid_expires_at` |
| vượt rate riêng | `429 rate_limited` |

### 7.4. Bảo mật token (quan trọng)
- Token **lưu plaintext** trong `config.json` (để bạn xem/copy lại). Vì vậy:
  - `config.json` đã nằm trong `.gitignore` **và** trong deny list của bridge. Admin được tin cậy với các tool thực thi; đây không phải OS sandbox.
  - Nhưng **bất kỳ phần mềm backup / cloud sync / AV / process nào đọc được file trên máy** cũng đọc được token. Đừng chia sẻ máy hoặc thư mục repo cho người khác.
  - Audit log `logs/calls.jsonl` có cột `user` để biết ai gọi gì.
- Admin API chỉ role admin gọi được. Không cho admin thực thi code do người khác ghi khi chưa review.
- Xoay token admin ≠ xoay token user (độc lập từng người).

---

## 8. Kết nối từng loại AI Agent

### 8.1. Muse AI / Claude Web / Cursor / Antigravity (MCP)
1. Connector/Integrations → Add Custom MCP → URL `https://<tailscale_domain>/mcp`, Auth `Bearer <token của bạn>`.
2. Dán nội dung `docs/AGENT-SKILL.md` (hoặc tải bản live có `@profiles` từ nút **⬇ Tải SKILL.md** trên `/ui`) vào System Instructions.
3. Câu test: `Hãy gọi repo_list với path="@profiles" rồi đọc @<profile>/README.md.`

### 8.2. ChatGPT Custom GPT / HTTP Agents (OpenAPI & REST)
- Import schema `https://<domain>/ui/api/openapi.json`; Auth API Key → Bearer → token.
- REST trực tiếp: `POST /ui/api/tools/<tên_tool>` body JSON arguments; hoặc `POST /ui/api/tools` body `{"tool": "...", "arguments": {...}}`.

### 8.3. Web Chat bị khoá mạng (gemini.google.com, chatgpt.com, claude.com, AI Studio, DeepSeek, Grok)
1. **Chrome Extension:** `chrome://extensions` → Developer mode → Load unpacked → chọn `d:\Code\muse-bridge\browser-bridge` (`v0.6.2`, hỗ trợ đủ **18 tools** + aliases).
   - *(Hoặc Tampermonkey:* `/ui` → **🧩 Tải Userscript** → cài `muse-bridge.user.js` `v0.6.2`, hỗ trợ đủ 18 tools.)*
2. Bấm icon **Muse Bridge** → chọn Bridge URL (`Localhost :8931` hoặc Funnel), dán token → **Lưu & Kiểm tra kết nối** → bật **Auto-Run** nếu muốn.
3. Mở trang chat → bấm **📋 Nạp SKILL.md vào ô chat** để agent bắt đầu.

> Token guest/user hoạt động với cả 3 cách trên — Extension/userscript đã tương thích v0.6.0 (status/ping dùng `/healthz` + `/ui/api/state`, gọi tool qua `/ui/api/tools`).

---

## 9. Giám sát, bảo mật & khôi phục

- **Audit log:** `logs/calls.jsonl` — mỗi dòng: `ts, ip, user, tool, repo, path, bytes, sha256_before/after, status, reason, duration_ms`. Không lưu nội dung file, không lưu token.
- **IP bị khoá:** 5 lần sai token liên tiếp → khoá 60s; mở trong tab 📜 (nút Mở) hoặc `POST /ui/api/unlock-ip`.
- **Rate limit:** mặc định 60/phút (config hiện 600); per-user có thể đặt riêng.
- **Kill Switch:** tab 🌐, menu tray, hoặc `stop-and-revoke.cmd` (tất cả script `.cmd` dùng `%~dp0` portable) — tắt Funnel **cả `/mcp` lẫn `/ui`** + xoay token admin ngay (giữ nguyên các dòng `.env` khác).
- **Backup tự động:** `repo_write`/`repo_replace`/`repo_patch` lưu snapshot trước khi ghi đè vào `logs/backups/` (giữ 100 bản mới nhất) — khôi phục lossless ở tab 🕒.
- **Trash:** `repo_delete` **không xoá vĩnh viễn** — chuyển vào `logs/trash/` (xoay 100 mục); khôi phục bằng tool `repo_restore` hoặc agent.
- **Deny list:** `.env`, `config.json`, `providers.json`, `*oauth*`, `*token*.json`, `*cookie*`, `*.sqlite*`, `*.pem`, `*.key`, `id_rsa*`… và mọi thao tác ghi `.git/**` — chặn cứng ở sandbox.

---

## 10. Troubleshooting

| Triệu chứng | Nguyên nhân & cách xử lý |
|---|---|
| `/healthz` không trả lời | Server chưa chạy / port bị chiếm. Mở tray → Start; hoặc `netstat -ano | findstr :8931` xem PID rồi kill tiến trình cũ. |
| `HTTP 421` khi gọi qua Funnel | Host không nằm trong `allowed_hosts` → tab 🌐 cập nhật domain (✨ tự lấy), hoặc sửa `config.json`. |
| `401 Unauthorized` | Token sai/thiếu. Dán lại đúng `MUSE_BRIDGE_TOKEN` (64 ký tự) hoặc token user tương ứng. |
| `401 user_disabled` / `user_expired` | User bị ⏸ → tab 👥 bấm ▶; quá hạn → Admin API `action="update"` (mục 7.2), UI chưa có nút Gia hạn. |
| `403 admin_required` | Đang dùng token guest/user cho endpoint admin → dùng token admin `.env`. |
| `429 ip_locked` | Nhập sai token 5 lần → chờ 60s hoặc mở khoá ở tab 📜. |
| `429 rate_limited` | Vượt rate/phút → giảm tần suất, dùng tool lô (`*_many`), hoặc tăng rate trong ⚙. |
| `[profile_paused]` | Profile đang ⏸ → tab 🎯 bấm ▶. |
| `[denied_path]` với `.env`/`config.json` | Thiết kế chặn — dùng `repo_list("@profiles")` thay vì đọc file cấu hình. |
| `[sha256_mismatch]` | File đổi trên đĩa sau khi agent đọc → cho agent đọc lại rồi sửa tiếp. |
| Funnel lượt đầu timeout | Tailscale cold-start — thử lại 1 lần (lượt 2 bình thường). |
| Tray không hiện icon | Bấm `^` (khay ẩn); nếu mất hẳn: chạy `MuseBridgeTray.exe` lại; kiểm `logs/build_tray.log`. |
| Tooltip hiện version cũ | Exe chưa rebuild → chạy `build_tray.cmd`; hoặc chờ ≤60s để refresh từ `/healthz`. |
| Build tray lỗi | Exe đang chạy bị khoá → script tự taskkill; nếu vẫn lỗi xem `logs/build_tray.log`, restore `MuseBridgeTray.exe.old`. |

---

## 11. Checklist vận hành an toàn

- [ ] `.env` và `config.json` **không** bao giờ được commit/push (đã có `.gitignore`).
- [ ] `write_roots` chỉ chứa repo bạn thật sự muốn agent sửa; repo dữ liệu khách hàng → `denied_repos` hoặc `ro`.
- [ ] Guest chỉ cấp đúng profile cần xem + hạn dùng + rate thấp (30/phút khuyến nghị).
- [ ] Định kỳ xem tab 📜; lạ thì bấm 🚨 Kill Switch + xoay token.
- [ ] Sau mỗi phiên agent sửa code: nhờ agent gọi `repo_diff` để xem thay đổi và `repo_test` để chạy test trước khi commit.
- [ ] Cập nhật version: sửa `VERSION` trong `app/config.py` → chạy `python -m pytest -q` → `build_tray.cmd` → restart tray.

---

## 12. Bản đồ file quan trọng

| File / thư mục | Vai trò |
|---|---|
| `.env` | `MUSE_BRIDGE_TOKEN` (admin duy nhất) — **không commit** |
| `config.json` | profiles, users (token plaintext), roots, rate — **không commit** |
| `app/static/index.html` | Web UI (`/ui`) |
| `docs/AGENT-SKILL.md` | Skill live cho agent (kèm trạng thái `@profiles`) |
| `docs/AGENT-GUIDE.md` | Hướng dẫn đầy đủ cho agent (bản tĩnh) |
| `docs/HUMAN-GUIDE.md` | Tài liệu này |
| `logs/calls.jsonl` | Audit log |
| `logs/backups/`, `logs/trash/` | Snapshot & thùng rác phục hồi được |
| `scripts/setup_autostart.py`, `build_tray.cmd`, `tray.cmd` | Vận hành tray/autostart/build |

*Audit 2 Vòng (`2026-11-22`): `89/89` pass trong `32.15s` (`0 skipped`), `csc.exe` & `node --check` 4/4 exit 0; xem [`AUDIT-REPORT-2026-11-22.md`](AUDIT-REPORT-2026-11-22.md). Chưa kiểm live Extension 18 tools trên trình duyệt, Tray GUI mới hoặc Tailscale Funnel từ VM ngoài sau đợt vá.*

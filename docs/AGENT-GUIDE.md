# 🤖 muse-bridge — Hướng Dẫn Đầy Đủ Cho AI AGENT (Agent Guide)

> **Phiên bản:** `0.6.2` — cập nhật `2026-11-22`
> Đây là **bản tĩnh đầy đủ** để một agent chưa từng biết gì về máy này đọc xong là làm việc được.
> Bản **live** (kèm danh sách `@profiles` hiện tại) tải từ `GET /ui/api/skill.md` hoặc nút **⬇ Tải SKILL.md** trên `/ui` — nếu hai bản khác nhau về profile, tin bản live.
> Hướng dẫn cho **người vận hành**: [`HUMAN-GUIDE.md`](HUMAN-GUIDE.md). Đặc tả kỹ thuật: [`SPEC.md`](../SPEC.md).

> **Bản vá cách ly 2026-11-21:** Guest chỉ 5 tool đọc file/tìm kiếm; user thêm `repo_write`, `repo_replace`, `repo_write_many`, `repo_write_binary` (9 tool). Git (`status/diff/commit/push`), pytest, patch, move/delete/restore chỉ admin vì chưa có cách ly OS. Quyền kiểm trên đường dẫn canonical, không suy ra từ alias. Guest allowlist rỗng không có quyền; user allowlist rỗng vẫn chỉ vào các profile đã cấu hình và đang bật. Token non-admin không ghi thư mục cài bridge hoặc đọc thư mục log; các tool ghi vẫn có backup do server quản lý. Không chạy Git/pytest trên code không tin cậy kể cả bằng token admin.

---

## 1. Kết nối — 3 phương thức, cùng một công thức auth

| Phương thức | Client điển hình | Cách gọi |
|---|---|---|
| **MCP Streamable HTTP** | Muse AI, Claude, Cursor, Antigravity | `POST https://<domain>/mcp` (hoặc `http://127.0.0.1:8931/mcp`), header `Authorization: Bearer <token>`, protocol `2025-06-18`, stateless — **không cần** `Mcp-Session-Id` |
| **REST / OpenAPI 3.1** | ChatGPT Custom GPT Actions, HTTP agent | `POST /ui/api/tools/<tên_tool>` body = arguments; hoặc `POST /ui/api/tools` body `{"tool": "...", "arguments": {...}}`; schema: `GET /ui/api/openapi.json` |
| **`bridge-call` (web chat bị khoá mạng)** | gemini.google.com, chatgpt.com, claude.com, AI Studio, DeepSeek, Grok (qua Chrome Extension/Tampermonkey) | Xuất khối lệnh trong tin nhắn — xem mục 8 |

**Token bạn được cấp quyết định role** (mục 2). Không cần biết token admin của chủ máy — dùng token riêng của bạn.

**Kiểm tra nhanh (không cần token):** `GET /healthz` → `{"status":"ok","version":"0.6.2","tools":18}`. `tools` = số tool server đang phục vụ; nếu nhỏ hơn 18 → server đang chạy bản cũ, báo người dùng restart.

---

## 2. Role & quyền — tự nhận biết mình là ai

| Role | Callable tools | Admin API | Profile nhìn thấy |
|---|---|---|---|
| `admin` | đủ 18 | ✅ toàn bộ | tất cả |
| `user` | 9 tool đọc/ghi file (ghi cần RW/RWD) | ❌ `403 admin_required` | tất cả profile bật, hoặc chỉ `allowed_profiles` |
| `guest` | **5 tool đọc**: `repo_list`, `repo_read`, `repo_grep`, `repo_read_many`, `repo_read_binary` | ❌ `403 admin_required` | **chỉ** `allowed_profiles` |

**Cách tự nhận biết:** `/ui/api/state` trả role sau khi xác thực.
- Gọi `GET /ui/api/state` kèm Bearer token để biết `role` và các profile được cấp; không suy ra danh tính chỉ từ lỗi.
- Nhận `400 [tool_denied_for_role]` → tool nằm ngoài quyền của token (guest hoặc user): **đây là bình thường, không phải lỗi kết nối**. Dừng và báo người dùng cấp token `user`/`admin` nếu cần sửa file.
- Gọi Admin API mà nhận `403 admin_required` → bạn không phải admin. Không retry.

### 2.1. Khi người dùng cần tạo User & Profile

Người dùng có thể copy ngay prompt tự đủ từ `/ui` → Đích & Phân quyền → Bộ Kết Nối Đa Agent → **Copy cấu hình / Prompt (kèm User/Profile)** cho cả 3 chế độ; nội dung do server dựng trực tiếp từ `docs/AGENT-SKILL.md` qua `GET /ui/api/prompt` (một nguồn duy nhất, không hardcode JS). Không yêu cầu gửi MD hay đọc skill trong thư mục cài bridge. Bản đầy đủ dưới đây vẫn là tài liệu tham khảo.

Dùng **[AGENT-SKILL.md — Mục 0, Kịch bản 3](AGENT-SKILL.md#kịch-bản-3--hướng-dẫn-chính-người-sử-dụng-tạo-user--profile)** làm nguồn quy trình/lời thoại, không cần prompt thứ hai: làm rõ profile đích hay user/token → admin tạo/chọn đích → gán ID profile cho user → người dùng tự lưu credential → kiểm `repo_list("@profiles")` bằng kết nối vừa cấp. Chỉ xác nhận role từ state nếu có HTTP capability. Không yêu cầu token trong chat, không dùng `bridge-call` để giả lập Admin API và không tự nâng quyền.

**Đính chính 2026-11-21:** `/ui` vẫn có bản rút gọn cho guest/user. UI chưa có nút sửa membership/hạn dùng/rate cho user đã tạo; phần đó cần admin gọi REST `action="update"`, không chỉ người dùng bấm “Sửa/Gia hạn”. User bị pause có thể bật lại bằng ▶. Luồng mới đã đối chiếu mã nguồn, **chưa verify hội thoại/UI/connector thật**.

---

## 3. Bản đồ 18 tool (hợp đồng đầy đủ)

> Quy ước: `repo` = `"<profile_id>"` hoặc `"default"`. Luôn truyền rõ `repo`/`@profile` thay vì dựa vào mặc định của máy.
> Mọi tool chạy trong `read_roots`/`write_roots` của profile; ghi/xoá bị kiểm cấp `ro/rw/rwd`.

### 3.1. Nhóm đọc (`readOnlyHint=true`)
| Tool | Tham số | Trả về | Ghi chú |
|---|---|---|---|
| `repo_list` | `path="@profiles"` hoặc thư mục, `depth=1..4` | `default_profile`, `profiles`, `entries[]` (name/path/type/size), `truncated` | `@profiles` = chỉ metadata, không quét đĩa; **luôn gọi đầu tiên** |
| `repo_read` | `path`, `offset=1`, `limit=400` (≤2000) | `content`, `sha256`, `total_lines`, `size_bytes`, `newline` (`CRLF`/`LF`), `truncated` | Cắt ≤ 64 KB; **phải** dùng `sha256` này cho lần sửa kế tiếp |
| `repo_grep` | `pattern` (regex ripgrep), `path`, `glob`, `max_results=50` | kết quả match (file/line/text) | `rg` với `--max-filesize 2M`, loại `.git`/`node_modules`/`.venv`/`__pycache__`, timeout 10s, ≤ 64 KB |
| `repo_status` | `repo` | git status ngắn gọn (branch + changes) | pathspec loại trừ deny list |
| `repo_diff` | `repo`, `path=None`, `staged=False` | unified diff | file nhạy cảm bị lọc khỏi output, ≤ 64 KB |
| `repo_read_many` | `paths: list[str]` (≤ 20) | `results[]` từng file (`ok`, `content`/`error`) | Tổng content ≤ 56 KB; lỗi từng file báo riêng — **dùng khi ≥ 3 file** |
| `repo_read_binary` | `path`, `offset=0`, `chunk_bytes=32768` | `data_base64`, `sha256` toàn file, kích thước/offset | Chunk base64 ≤ 45 KB; đọc được ảnh/file lớn |

### 3.2. Nhóm ghi / sửa (`destructiveHint=true`)
| Tool | Tham số | Trả về | Bắt buộc |
|---|---|---|---|
| `repo_write` | `path`, `content`, `expected_sha256?` | `new_sha256`, `size_bytes`, `total_lines`, `backup_path` | File **đã tồn tại** → bắt buộc `expected_sha256` (đang có). Tạo mới → bỏ trống |
| `repo_replace` | `path`, `expected_sha256` (**required**), `old`+`new`+`count=1` **hoặc** `edits=[{old,new,count}]` **hoặc** fallback `content` | `new_sha256`, `replacements`, `backup_path` | `old` phải khớp **đúng** nội dung hiện tại; `old` không được rỗng |
| `repo_patch` | `diff` (unified), `repo` | `new_sha256`, `backup_path` | Diff chỉ được chạm đường dẫn trong `write_roots`; **cấm** mode `120000` (symlink); tự giữ `CRLF/LF` |
| `repo_write_many` | `files: [{path, content, expected_sha256?}]` (≤ 20) | `results[]` từng file | **Tiền kiểm toàn bộ `expected_sha256` trước khi ghi** — 1 file sai = cả lô từ chối |
| `repo_write_binary` | `path`, `data_base64`, `append=false`, `expected_sha256?` | `new_sha256`, `size_bytes` | Chunk ≤ 45 KB; `append=true` nối vào file đã có; tạo mới = ghi đè nguyên tử + backup |
| `repo_move` | `path`, `new_path`, `expected_sha256?` | đường dẫn mới | Đích phải **chưa tồn tại**; chặn di chuyển gốc profile |
| `repo_restore` | `trash_name` (bỏ trống = liệt kê trash), `dest_path` | danh sách trash hoặc kết quả khôi phục | Trash nằm ở `logs/trash/`, xoay 100 mục |
| `repo_delete` | `path`, `expected_sha256?`, `recursive=false` | tên mục trong trash | **Chỉ** profile `rwd`; thư mục cần `recursive=true`; không xoá vĩnh viễn |

### 3.3. Git ghi (`rw` trở lên)
| Tool | Tham số | Hành vi |
|---|---|---|
| `repo_commit` | `message` (≤ 500 ký tự, không rỗng), `repo`, `paths?`, `exclude?` | Stage mặc định toàn bộ (git add -A) trừ deny list + `exclude`; file nhạy cảm lọt staged bị `git reset` và trả `[denied_path]`; không có gì staged → `[nothing_to_commit]` |
| `repo_push` | `repo`, `remote="origin"`, `branch?` (mặc định branch hiện tại), `timeout_s=120` (kẹp 10–300) | Remote/branch kiểm regex (`[invalid_remote]`/`[invalid_branch]`) |

### 3.4. Exec
| Tool | Tham số | Hành vi |
|---|---|---|
| `repo_test` | `paths="tests"` (list/str, **chỉ trong `tests/` của repo**), `repo`, `timeout_s=300` | `pytest -p no:cacheprovider`, env con **xoá** biến chứa TOKEN/KEY/SECRET/PASSWORD; timeout → diệt cây tiến trình (`taskkill /F /T`) |

---

## 4. Định tuyến đường dẫn

- `@<profile_id>/<đường_dẫn_tương_đối>` — vd `@smart-ai-router/app/main.py`, `@muse-bridge/README.md`.
- Đường dẫn tương đối (`app/config.py`) → nối vào `default_profile` (rủi ro nếu bạn không biết default là gì → **ưu tiên cú pháp `@profile`**).
- Đường dẫn tuyệt đối (`D:/Code/...`) chỉ hợp lệ nếu nằm trong `read_roots`/`write_roots` của profile tương ứng.
- `repo="default"` cho 4 tool git/test = profile mặc định; tốt nhất luôn truyền id cụ thể lấy từ `repo_list("@profiles")`.
- Khi profile bị tạm dừng: `[profile_paused]`; chế độ chỉ đọc: `[outside_allowed_roots]` / `[delete_not_allowed]` (config **hiện tại** của máy quyết định mode).

---

## 5. Workflow chuẩn (sửa code an toàn)

### 5.1. Khám phá (luôn làm đầu phiên)
1. `repo_list(path="@profiles")` → id/mode/path/default của từng đích.
2. `repo_status(repo="<id>")` → git sạch hay đang sửa dở.
3. `repo_read(path="@<id>/<file>")` → lấy `sha256` + `total_lines`.

### 5.2. Sửa file
- Ưu tiên **`repo_replace`** (thay khối nhỏ): `old` lấy 1–2 dòng neo gần chỗ sửa, `expected_sha256` từ lần đọc gần nhất; nhiều chỗ → `edits=[...]` (một lần gọi, nguyên tử).
- File mới / ghi đè toàn bộ → `repo_write` (kèm `expected_sha256` nếu file đã tồn tại).
- Thay đổi nhiều file → **`repo_write_many`** (1 lần cho ≤ 20 file; tiền kiểm sha toàn lô).
- Nội dung lớn/nhị phân → chunk `repo_write_binary` (`append=true` cho các chunk sau).
- Diff từ nguồn khác → `repo_patch` (đã tự chuẩn hoá CRLF/LF).

### 5.3. Kiểm chứng trước khi báo xong
1. `repo_diff(repo="<id>")` → đọc lại đúng thay đổi.
2. `repo_test(repo="<id>", paths="tests")` (hoặc file test cụ thể) → exit 0.
3. Chỉ commit khi người dùng yêu cầu: `repo_commit(message=..., repo=...)` (≤ 500 ký tự, mô tả đủ thay đổi) → `repo_push` nếu được yêu cầu.

### 5.4. Xoá / di chuyển / khôi phục
- Xoá: đọc sha → `repo_delete(path=..., expected_sha256=...)` (profile `rwd`); thư mục `recursive=true`.
- Khôi phục đã xoá: `repo_restore(trash_name=..., dest_path=...)`.
- Di chuyển/đổi tên: `repo_move(path=..., new_path=...)` (đích chưa tồn tại).

---

## 6. Giới hạn & bảo mật (phải thuộc)

| Giới hạn | Con số / quy tắc |
|---|---|
| Response tối đa | 64 KB/lần (read → dùng `offset/limit`; nhiều file → `repo_read_many`) |
| Batch | `repo_read_many` ≤ 20 file / ≤ 56 KB tổng; `repo_write_many` ≤ 20 file / ≤ 400 K ký tự |
| Binary chunk | base64 ≤ 45 KB/lần (`chunk_bytes` mặc định 32768) |
| grep | `--max-filesize 2M`, timeout 10s, `max_results` mặc định 50 |
| test | timeout 300s, chỉ path trong `tests/` của repo, không nhận cờ `-*` |
| Optimistic lock | File có sẵn: ghi/sửa **phải** kèm `expected_sha256` đúng; sai → `[sha256_mismatch]` |
| Deny list | `.env`, `config.json`, `providers.json`, `*oauth*`, `*token*.json`, `*cookie*`, `*.sqlite*`, `*.pem`, `*.key`, `id_rsa*` → `[denied_path]`; ghi `.git/**` bị cấm; đọc `.git/config`/`hooks` bị cấm |
| Backup | Các tool ghi file tự chụp `logs/backups/` (100 bản) và trả `backup_path` |
| Rate limit | Mặc định 60/phút (máy này có thể cấu hình khác); **per-user** có thể có trần riêng → ưu tiên tool lô thay vì gọi lẻ |
| Path an toàn | Chặn `\x00`, NTFS ADS `::$DATA`, trailing dot/space, 8.3 short name, symlink escape |

---

## 7. Bảng mã lỗi & hành động đúng

| Mã | Ý nghĩa | Bạn phải làm |
|---|---|---|
| `[tool_denied_for_role]` (400) | Tool ngoài ma trận role | **Dừng** thao tác đó, báo người dùng; không retry |
| `[profile_not_allowed]` (400) | Profile ngoài `allowed_profiles` của bạn | Chỉ dùng `@profile` thấy trong `repo_list("@profiles")` của chính bạn |
| `403 admin_required` | Không phải role admin | Bỏ qua thao tác admin, không retry |
| `401 invalid_expires_at` / `user_expired` / `user_disabled` | Token hết hạn / sai hạn / bị pause | **Dừng ngay**; nhờ admin bật lại bằng ▶; gia hạn/sửa ISO cần Admin API `update`, chưa có nút trên UI (mục 2.1) |
| `[profile_paused]` | Profile đang ⏸ trên `/ui` | Dừng với profile đó, báo người dùng; không lặp |
| `[sha256_mismatch]` | File đổi trên đĩa sau lần đọc | `repo_read` lại → lấy sha mới → sửa lại 1 lần |
| `[denied_path]` | File nhạy cảm / `config.json` | Không đọc file đó; dùng `repo_list("@profiles")` |
| `[outside_allowed_roots]` / `[delete_not_allowed]` / `[read_only_violation]` | Ngoài roots hoặc profile `ro`/`rw` không đủ cấp | Báo người dùng đổi cấp (tab 🎯) hoặc dùng đường dẫn khác |
| `[invalid_ntfs_path]` | Path có `\x00`, ADS, trailing dot… | Sửa path theo dạng `@profile/...` |
| `[invalid_diff]` / `git_write_forbidden` / `[symlink_escape]` | Diff bẩn hoặc chạm `.git/**`/symlink | Viết lại diff thủ công hoặc dùng `repo_replace` |
| `[edit_target_not_found]` | `old` không khớp / sai `count` | Đọc lại file, lấy đúng đoạn neo |
| `[nothing_to_commit]` / `[invalid_commit_message]` / `[invalid_remote]` / `[invalid_branch]` | Commit/push chưa hợp lệ | Sửa message ≤ 500 ký tự / kiểm remote/branch |
| `[delete_root_forbidden]` / `[recursive_required]` / `[target_exists]` / `[invalid_move]` / `[move_root_forbidden]` | Xoá/di chuyển vi phạm | Không xoá gốc profile; thư mục phải `recursive=true`; đích phải trống |
| `[trash_not_found]` / `[invalid_trash_name]` / `[dest_required]` | Restore sai | Liệt kê trash trước (`repo_restore()` không dest) rồi truyền đúng tên |
| `[invalid_batch]` | Lô rỗng/quá 20 file/quá trọng lượng | Chia lô nhỏ hơn |
| `[invalid_base64]` / `[chunk_too_large]` / `[append_requires_existing]` / `[invalid_offset]` | Chunk binary sai | Kiểm base64, chunk ≤ 45 KB, append chỉ khi file đã có |
| `[invalid_test_path]` / `[timeout_killed]` | `repo_test` path/cờ sai hoặc quá lâu | Chỉ path trong `tests/`; chia nhỏ test |
| `429 ip_locked` | IP bị khoá do sai token 5 lần | Chờ 60s / nhờ owner mở khoá — **không** tự retry dồn |
| `429 rate_limited` | Vượt rate/phút | Đọc header `Retry-After`, giảm tần suất, gom lô, chờ |
| REST `400` / `500` (`error_code`) | Payload lỗi REST trả kèm `error_code` có cấu trúc | Đọc trường `error_code` (như `denied_path`, `sha256_mismatch`) để rẽ nhánh đúng |
| Cold-start timeout lượt gọi đầu qua Funnel | Tunnel chưa thức | Thử lại **1 lần**; lượt 2 bình thường |

**Nguyên tắc:** lỗi `denied`/`403`/`401` = **không retry**; lỗi mạng/timeout cold-start = retry 1 lần; lỗi sha = đọc lại rồi sửa 1 lần.

---

## 8. Giao thức `bridge-call` cho Web Chat (không có HTTP outbound)

Khi bạn chat trên `gemini.google.com` / `chatgpt.com` / `claude.com`… với Chrome Extension / Tampermonkey:

````
```bridge-call
{"tool": "repo_list", "arguments": {"path": "@profiles"}}
```
````

**Quy tắc bắt buộc:**
1. Khối lệnh đặt **ở cuối cùng** tin nhắn, không viết thêm chữ phía sau (Extension Auto-Run gửi kết quả ngay).
2. Mỗi lượt **đúng 1 khối lệnh** → dừng chờ `[MUSE_BRIDGE_RESULT]` → rồi mới làm tiếp.
3. `old` của `repo_replace` chỉ lấy 1–2 dòng neo (không chép cả file dài).
4. Alias được tự chuẩn hoá trên cả REST lẫn Extension/Userscript (`v0.6.2`, đủ 18 tools): `repo_search`/`search`/`grep` → `repo_grep`, `list_files`/`ls` → `repo_list`, `read_file`/`cat` → `repo_read` (`start_line`/`end_line` → `offset`/`limit`), `edit_file`/`replace` → `repo_replace`, `delete_file`/`rm` → `repo_delete`, `git_commit` → `repo_commit`, `git_push` → `repo_push`, `rename`/`mv` → `repo_move`, `undelete` → `repo_restore`, `read_many` → `repo_read_many` (hỗ trợ chuỗi đơn), `write_many` → `repo_write_many`, `read_binary` → `repo_read_binary`, `upload`/`write_binary` → `repo_write_binary`.
5. Gặp `[sha256_mismatch]` → gọi `repo_read` lấy sha mới rồi sửa lại (không bỏ qua).

---

## 9. Quy tắc vàng (Do / Don't)

**DO**
- Gọi `repo_list("@profiles")` đầu phiên; luôn dùng `@profile` rõ ràng.
- Đọc `sha256` trước khi sửa; sửa xong kiểm `repo_diff` + `repo_test`.
- Gom ≥ 3 file vào `repo_read_many`/`repo_write_many`; file lớn/nhị phân dùng chunk binary.
- Báo cáo trung thực: nêu rõ tool nào lỗi, mã nào, đã thử gì.
- Commit chỉ khi được yêu cầu; message mô tả đúng thay đổi (≤ 500 ký tự).

**DON'T**
- Không dùng đường dẫn tuyệt đối mơ hồ ngoài roots; không bịa path.
- Không đọc `.env`, `config.json`, `providers.json`, `.git/config` — đã bị chặn (và `config.json` chứa token người khác).
- Không ghi `.git/**`, không tự tạo symlink/hook.
- Không retry các lỗi `denied`/`403`/`401`; không spam để né rate limit.
- Không tự ý thêm dependency/gói ngoài phạm vi yêu cầu.

---

## 10. Smoke test copy-paste (REST)

```bash
# 1) Sống? (không cần token)
curl -s http://127.0.0.1:8931/healthz
# {"status":"ok","version":"0.6.2","tools":18}

# 2) Danh sách đích (thay $TOKEN bằng token của bạn)
curl -s -X POST "http://127.0.0.1:8931/ui/api/tools/repo_list" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"path": "@profiles"}'

# 3) Đọc file kèm sha256
curl -s -X POST "http://127.0.0.1:8931/ui/api/tools/repo_read" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"path": "@muse-bridge/README.md", "offset": 1, "limit": 60}'

# 4) Kiểm chứng sandbox chặn đúng (kỳ vọng 400 [denied_path])
curl -s -X POST "http://127.0.0.1:8931/ui/api/tools/repo_read" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"path": "@muse-bridge/.env"}'
```

MCP (nếu client hỗ trợ): `initialize` → `tools/list` (18 tool) → `tools/call` với `{"name":"repo_list","arguments":{"path":"@profiles"}}`.

---

## 11. Checklist trước khi báo “xong” cho người dùng

- [ ] Đã nêu rõ: đọc/sửa **file nào của profile nào**, sha trước/sau (nếu có).
- [ ] Đã chạy `repo_diff` + `repo_test` (hoặc giải thích vì sao chưa chạy được).
- [ ] Không còn lỗi chưa xử lý; nếu có lỗi `denied`/`403` → đã báo đúng bản chất (role/quyền, không phải kết nối).
- [ ] Không đụng file ngoài phạm vi; không thêm dependency; không commit khi chưa được yêu cầu.
- [ ] Nếu là guest/user: chỉ tuyên bố những gì thực sự gọi được bằng token của mình.

*Cập nhật theo server `v0.6.2` (18 tool, `89/89` test, xem [`AUDIT-REPORT-2026-11-22.md`](AUDIT-REPORT-2026-11-22.md)). Nếu `/healthz` báo `tools` nhỏ hơn 18 → bạn đang nói chuyện với bản cũ; báo người dùng restart tray.*

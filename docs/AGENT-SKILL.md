---
name: muse-bridge
description: "Universal Multi-Agent skill để bắt tay, tự chẩn đoán, hướng dẫn người dùng tạo User & Profile, và đọc/tìm/sửa file nguyên tử, chạy pytest theo quyền trên máy Windows qua muse-bridge (MCP /mcp, REST /ui/api/tools, hoặc khối bridge-call trên web chat)."
---

> **Bản vá cách ly 2026-11-21:** Guest chỉ 5 tool đọc file/tìm kiếm; user thêm `repo_write`, `repo_replace`, `repo_write_many`, `repo_write_binary` (9 tool). Git (`status/diff/commit/push`), pytest, patch, move/delete/restore chỉ admin vì chưa có cách ly OS. Quyền kiểm trên đường dẫn canonical, không suy ra từ alias. Guest allowlist rỗng không có quyền; user allowlist rỗng vẫn chỉ vào các profile đã cấu hình và đang bật. Token non-admin không ghi thư mục cài bridge hoặc đọc thư mục log; các tool ghi vẫn có backup do server quản lý. Không chạy Git/pytest trên code không tin cậy kể cả bằng token admin.

# `muse-bridge` — Agent Skill Chuẩn Hội Thoại Bắt Tay & Điều Khiển Code

- **Phiên bản:** `0.6.2` (cập nhật `2026-11-22`)
  - Bản **tĩnh đầy đủ** (không kèm profiles live): [`AGENT-GUIDE.md`](AGENT-GUIDE.md) — bảng hợp đồng 18 tool + workflow chi tiết.
- **Kho mã nguồn:** `d:\Code\muse-bridge`
- **Public HTTPS (Tailscale Funnel):** `https://nhn-lenovo.tail2f8d1e.ts.net` (`/mcp`, `/ui`, `/ui/api/*`, bảo toàn `/` → `http://127.0.0.1:8788`)
- **Local HTTP:** `http://127.0.0.1:8931`

---

## ⭐ CẬP NHẬT BẢN MỚI — AGENT ĐÃ TỪNG KẾT NỐI ĐỌC MỤC NÀY TRƯỚC (agent mới đọc luôn một thể, KHÔNG có prompt thứ hai)

> **Thiết kế 1 file duy nhất:** File skill này phục vụ cả hai đối tượng trong **cùng một prompt** — agent mới kết nối lần đầu (đọc toàn bộ từ Mục 0 trở đi) và agent đã từng làm việc với bản cũ (chỉ cần đọc mục này để nắm phần thay đổi, phần thân skill phía dưới đã tích hợp sẵn mọi nội dung mới). **Không tồn tại file/prompt "cập nhật" riêng** — đừng đi tìm, đừng yêu cầu người dùng gửi thêm.

**Bạn đang ở bản nào?** Gọi `GET /healthz` (không cần token): trường `tools` cho biết số tool của server đang chạy — `9` = v0.4.1 trở xuống, `10` = v0.4.2, `12` = v0.4.3, `18` = **v0.5.0+ (bản skill này: v0.6.2)**. Từ v0.6.0 server hỗ trợ **Multi-User & Guest**: token của bạn có thể là role `guest` — khi đó chỉ 5 tool ĐỌC chạy được, các tool ghi/xoá trả `[tool_denied_for_role]` và Admin API trả `403 admin_required` (bình thường, không phải lỗi). Nếu số tool của server nhỏ hơn của skill, báo người dùng restart bridge trên System Tray rồi mới dùng tool mới.

| Phiên bản | Thay đổi agent cần biết |
|---|---|
| **v0.6.2** (2026-11-22) | **Không thêm tool** (vẫn 18): **Audit & Hardening 2 Vòng** (40 bugs + 40 cải tiến) — Chrome Extension & Userscript hỗ trợ đủ **18 tools** (+ alias & `start_line`/`end_line` cho `repo_read`, bọc chuỗi `path` cho `repo_read_many`), REST trả thêm `error_code` có cấu trúc, HTTP `429` gắn header `Retry-After`, Kill Switch tắt cả `/mcp` & `/ui`. `/healthz` báo `version 0.6.2`, `tools 18`. |
| **v0.6.1** (2026-11-21) | **Không thêm tool** (vẫn 18): thêm endpoint `GET /ui/api/prompt?mode=` — prompt copy/paste trên `/ui` được dựng tự động từ chính file skill này (một nguồn, không hardcode JS); server hỗ trợ Muse custom connector gọi REST khi không có native MCP. `/healthz` báo `version 0.6.1`. |
| **v0.4.2** (2026-11-19) | Thêm tool thứ 10 `repo_delete` (xoá mềm vào `logs/trash/`, xem Bước 3b) + **mô hình quyền 3 cấp `ro`/`rw`/`rwd`**: xoá cần profile `rwd`, ở `rw` sẽ nhận `[delete_not_allowed]`. `/healthz` báo 10 tools. |
| **v0.4.3** (2026-11-20) | Thêm `repo_commit` + `repo_push` (Bước 3c) — agent **tự commit/push được**, không cần nhờ người dùng gõ git nữa. Profile `rw` là đủ. Lưu ý repo `muse-bridge` có pre-commit guard: commit tự chạy kiểm tra kiến trúc + full pytest, và badge Tests trong README phải khớp số test thật thì commit mới qua. |
| **v0.6.0** (2026-11-20) | **Không thêm tool** (vẫn 18) nhưng có **role theo token**: `guest` chỉ 5 tool đọc + chỉ profile được cấp (lỗi `[tool_denied_for_role]` / `[profile_not_allowed]`), `user` 9 tool đọc/ghi file theo cấp RO/RW; Admin API chỉ dành cho `admin` (token `.env`); guest/user vẫn mở `/ui` ở chế độ rút gọn, gọi endpoint quản trị mới nhận `403 admin_required`. Audit log có thêm cột `user`; `config.json` nằm trong deny list (`[denied_path]`); `expires_at` sai định dạng → `401 invalid_expires_at` (fail-closed). pytest **68/68** sau bản vá canonical 2026-11-21. |
| **v0.5.0** (2026-11-20) | Thêm 6 tools (Bước 3d): `repo_move`, `repo_restore` (khôi phục từ trash qua tool — **khỏi vào Web UI**), `repo_read_many`/`repo_write_many` (**ưu tiên dùng khi đụng ≥ 3 file** — gọi lẻ từng file rất dễ dính rate limit 60/phút → `429`), `repo_read_binary`/`repo_write_binary` (file nhị phân & file > 64 KB, truyền chunk base64 ≤ 45 KB). `/healthz` báo 18 tools; pytest **39/39**. |

**Bổ sung hướng dẫn 2026-11-21 (không đổi version/tool):** Khi người dùng nói *"tạo profile user"*, *"cấp tài khoản"*, *"thêm thư mục"* hoặc *"cấp thêm quyền"*, dùng **Kịch bản 3 ở Mục 0**: phân biệt User/Profile, dẫn admin thao tác UI, để người dùng tự cấu hình token và xác minh lại scope. `/ui` mở được với guest/user ở chế độ rút gọn; chỉ các chức năng quản trị đòi admin. UI hiện chưa có nút sửa membership/hạn dùng/rate của user đã tạo.

**Thói quen cần đổi nếu bạn quen bản cũ:** (1) cần đọc/ghi nhiều file → dùng bản `_many` trước, chỉ dùng bản đơn khi đúng 1–2 file; (2) file ảnh/nhị phân → dùng bản `_binary`, đừng cố `repo_read`/`repo_write` (chỉ text, cắt ở 64 KB); (3) xoá nhầm → `repo_restore`, đừng báo người dùng tự vào UI; (4) xong việc trong repo có git → chuẩn bị sẵn sàng rồi **hỏi ý kiến chủ máy** trước khi `repo_commit` + `repo_push` (xem quy tắc bắt buộc ở Bước 3c) — tuyệt đối không tự ý commit/push.

---

## 0. Giao Thức Hội Thoại Bắt Tay & Tự Chẩn Đoán (Kiểu Muse AI)

> **Quy tắc mở đầu phiên:** Ngay khi người dùng gửi Skill này hoặc nhắn *"kết nối"*, *"kiểm tra"*, *"test bridge"*, *"debug"*, hãy hành xử như một đồng đội kỹ thuật — **thử gọi tool thật trước rồi báo cáo lại rõ ràng bằng tiếng Việt**, không trả lời suông lý thuyết. **Ngoại lệ ưu tiên:** yêu cầu tạo/cấp/sửa User & Profile dùng Kịch bản 3 trước; không tự chạy Handshake/Debug bằng kết nối admin cũ để xác minh quyền user mới.

### Kịch bản 1 — Bắt tay làm quen ngay khi mới kết nối (`Handshake`)
1. Gọi `repo_list` với `path: "@profiles"` (nếu lượt gọi đầu qua Tailscale Funnel bị cold-start timeout ở tầng mạng, tự động thử lại 1 lần — lượt thứ 2 chạy bình thường). Nếu ở Chế độ B (`gemini.google.com`), xuất 1 khối `bridge-call` và dừng chờ `[MUSE_BRIDGE_RESULT]`.
2. Phản hồi thân thiện cho người dùng theo mẫu ngắn gọn:
   - Xác nhận kết nối thông suốt (`URL` đang dùng / latency nếu thấy).
   - Liệt kê **từng `@profile`** đang bật (`id`, `mode` RW/RO, `path`) và cho biết đích nào là mặc định (`default_profile`).
   - Đề xuất: *"Bạn muốn mình bắt đầu ở đích nào, hay chạy nhanh 1 vòng tự chẩn đoán (`repo_read` / `repo_status` / `repo_test`) trước?"*
3. **Nhận diện giới hạn quyền (từ v0.6.0):** `[tool_denied_for_role]` chỉ cho biết tool ngoài quyền, không đủ phân biệt guest/user; Git/pytest/patch/move/delete/restore yêu cầu admin. `403 admin_required` chỉ cho biết không phải admin. **Đây không phải lỗi kết nối** — báo đúng giới hạn, tiếp tục ở các tool được cấp phép, không thử lặp (tránh `429`). Chỉ báo role chính xác khi có `GET /ui/api/state` đã xác thực qua HTTP; không giả lập `state` thành tool MCP/`bridge-call`.

### Kịch bản 2 — Tự chẩn đoán & Debug khi người dùng bảo *"test"* hoặc *"debug"*
Chạy lần lượt (hoặc theo từng bước nếu dùng `bridge-call`) và **báo cáo từng gạch đầu dòng** kèm `sha256`, số dòng/bytes và mọi lỗi/bẫy gặp phải:
1. **`repo_list("@profiles")`** → xác nhận các profile đang mở.
2. **`repo_status`** & **`repo_diff`** (trên `repo` chỉ định hoặc `"default"`) → kiểm tra tình trạng git sạch/đang sửa dở.
3. **`repo_read`** (ví dụ đọc `@muse-bridge/README.md` hoặc file đích) → kiểm tra lấy được `sha256` & số dòng.
4. *(Nếu người dùng cho phép test ghi)* **`repo_write` → `repo_replace` → `repo_patch` → `repo_grep`** trên 1 file nháp (ví dụ `museai.md` hoặc `agent_handshake.md` kèm `expected_sha256`) → xác nhận ghi nguyên tử, có backup snapshot và tìm lại được bằng `ripgrep`.
5. **`repo_test`** (ví dụ `repo="muse-bridge"`, `paths="tests/test_atomic_architecture.py"`) → xác nhận pytest chạy xanh (`exit code 0`).
6. **Kiểm tra Sandbox:** Thử `repo_read("@muse-bridge/.env")` để xác nhận cầu nối **chặn đúng thiết kế với `[denied_path]`** (nếu không bị chặn phải cảnh báo khẩn cấp ngay).

### Kịch bản 3 — Hướng dẫn chính người sử dụng tạo User & Profile

**Phân phối qua UI (một nguồn):** `/ui` → Đích & Phân quyền → Bộ Kết Nối Đa Agent → **Copy cấu hình / Prompt (kèm User/Profile)** lấy nội dung do server dựng **trực tiếp từ chính file skill này** (`GET /ui/api/prompt?mode=`, Atom `prompt_builder.py`): trích intro + Mục 0 (Handshake + Kịch bản 3) + Mục 1, kèm trạng thái live lọc theo scope và khối kết nối Web Chat/MCP/REST. **Nút Copy SKILL.md (Live)** trả toàn bộ file. Sửa quy trình chỉ cần sửa file này + reload `/ui` — JS không hardcode text. **Khi dùng:** người dùng muốn “tạo profile user”, cấp tài khoản/token cho cộng sự, thêm thư mục làm việc hoặc đổi profile được cấp. Đây là luồng hướng dẫn quản trị, **không tự chạy smoke test đọc/ghi/Git/pytest** ở Kịch bản 2.

#### 3.1. Làm rõ nhu cầu & người thực hiện

- **Profile đích** = thư mục/repo trên máy chạy bridge, có ID và mode `ro/rw/rwd`; không phải tài khoản.
- **User** = danh tính có token riêng, role `guest` hoặc `user`; `allowed_profiles` là danh sách **ID profile** được cấp, không phải tên hiển thị hay đường dẫn.
- Tận dụng thông tin đã có; chỉ hỏi phần còn thiếu: tạo đích, tạo user mới hay sửa scope user hiện có; thư mục/ID nào; chỉ đọc hay cần ghi. Nếu chưa rõ, nói:
  > “Bạn muốn thêm thư mục làm việc cho agent, tạo user/token riêng, hay cấp thêm profile cho user hiện có? Việc quản trị cần chủ máy/admin thực hiện. Bạn không cần gửi token vào cuộc trò chuyện.”
- Chủ máy mở `http://127.0.0.1:8931/ui` **trên máy chạy bridge**, hoặc `/ui` tại Bridge URL họ đang dùng. Dùng token admin trong giao diện của họ; không yêu cầu họ gửi token cho agent. Guest/user chỉ thấy UI rút gọn, cần liên hệ admin, không có nút tự nâng quyền.
- Nếu agent có HTTP tool đã xác thực, `GET /ui/api/state` cho biết `role`/`is_admin`; không in toàn payload. Chỉ có MCP/`bridge-call` thì không bịa role chính xác từ lỗi hoặc giả lập tool `state`. Cả 18 tool `repo_*` đều **không tạo user/profile**; không xuất Admin API thành `bridge-call`.
- Mặc định hướng dẫn người dùng tự thao tác. Chỉ agent có HTTP capability và credential admin đã cấu hình mới có thể gọi Admin API, sau khi được người dùng cho phép rõ thao tác, user/đích và quyền cụ thể; không dò token hay sửa `.env`/`config.json` để đi vòng.

#### 3.2. Nhánh A — Tạo profile đích (bỏ qua nếu đã có đúng đích)

1. Admin vào tab **🎯 Đích & Phân quyền** → **Thêm / Sửa Đích làm việc cho Agent (Profiles)**.
2. Nhập **Mã đích** (ví dụ `demo-app`), **Tên hiển thị**, **Đường dẫn thư mục** hoặc bấm **📂 Duyệt Folder**. Thư mục phải **đã tồn tại trên máy chạy bridge**; không dùng đường dẫn trên máy cloud/agent. Nếu chưa có, dừng và nhờ chủ máy tạo/chọn thư mục trước.
3. Chọn **RO** nếu chỉ xem, **RW** nếu cần sửa file; chỉ chọn **RWD** khi thật sự cần xoá bằng token admin. RWD không mở tool xoá cho guest/user. Không mở cả ổ đĩa/thư mục cha chỉ để tránh lỗi quyền; non-admin cũng không được ghi thư mục cài bridge.
4. Nhập mô tả nếu cần; chỉ tick **Đặt làm mặc định** khi được yêu cầu vì ảnh hưởng đường dẫn tương đối của các phiên khác. Kiểm tra Mã đích chưa thuộc đích khác: **Lưu Đích với ID đã có sẽ cập nhật đích cũ**, không tạo bản sao.
5. Bấm **+ Lưu Đích**, ghi lại đúng ID `demo-app`, kiểm tra profile đang bật. Khi cần tạo user giới hạn scope, tạo profile trước rồi mới gán user.

#### 3.3. Nhánh B — Tạo user và gán profile

1. Admin vào tab **👥 Người dùng & Token** → nhập **Tên**, chọn role:
   - `guest`: chỉ 5 tool đọc; bắt buộc chọn ít nhất một profile tồn tại.
   - `user`: 9 tool đọc/ghi file; ghi vẫn cần profile RW/RWD. Git, pytest, patch, move/delete/restore **chỉ admin**, không đề nghị chia sẻ token admin để vượt lỗi.
2. Ô **Profiles cho phép** nhập các **ID không có dấu `@`**, cách nhau dấu phẩy, ví dụ `demo-app,docs-review`. Với `user`, để trống = mọi profile đã cấu hình và đang bật, **kể cả profile thêm sau này** (vẫn chịu mode và sandbox); không có nghĩa là “không có quyền”. Ưu tiên chỉ định ID cần dùng, không tự chọn scope toàn bộ.
3. Hạn dùng ISO và Rate/phút là tuỳ chọn; hỏi/áp dụng theo nhu cầu đã chốt. Nếu có hạn, dùng thời điểm tương lai kèm múi giờ (`Z` hoặc `+07:00`), không sao chép ngày mẫu đã hết hạn. Không hứa cấp thêm role `admin` qua form/API này.
4. Bấm **+ Tạo User**. Nếu `[duplicate_user]`, kiểm tra user hiện có hoặc chọn tên/ID khác; không xoá user cũ để tạo lại cho nhanh.
5. Người dùng tự bấm **📋 Copy** ở dòng user mới rồi dán vào **trường credential** của connector MCP/REST hoặc token trong popup Extension/Userscript. Token xem/copy lại được bất cứ lúc nào, không phải chỉ hiện một lần. Cấp cho người khác qua kênh riêng đáng tin cậy, không qua cuộc trò chuyện với AI.

#### 3.4. Nhánh C — User đã có: bật lại, sửa membership hoặc gia hạn

- **Đã nói SAI → Đúng (đối chiếu code 2026-11-21):** UI hiện chỉ có xem/copy token, rotate, pause/resume và delete cho user đã tạo; **chưa có nút sửa membership/hạn dùng/rate**. Không chỉ người dùng bấm “Sửa/Gia hạn” không tồn tại.
- User bị tạm dừng: admin bấm **▶** tại dòng user. User hết hạn/sai hạn hoặc muốn đổi membership/rate: admin dùng `POST /ui/api/users` với `action="update"` qua REST client cục bộ đã cấu hình Bearer admin. Nếu người dùng không có khả năng gọi API, dừng và nói rõ giới hạn UI; không tự xoá/tạo lại hoặc sửa file cấu hình.
- Mẫu body **không chứa secret** (chỉ là ví dụ, thay ID và giữ đủ profile còn cần):
  ```json
  {"action":"update","id":"reviewer","allowed_profiles":["demo-app","docs-review"]}
  ```
  `allowed_profiles` **thay thế toàn danh sách**, không nối thêm; phải xác nhận danh sách đầy đủ. Gia hạn dùng field `expires_at` với ISO tương lai đã chốt; `null` bỏ hạn dùng nên chỉ dùng khi người dùng chủ động yêu cầu. Update không đổi role/token; rotate không sửa scope/hạn và làm token cũ mất hiệu lực ngay.
- API list/create/update/rotate có thể trả token plaintext. Không yêu cầu gửi raw response vào chat; nếu agent được phép gọi, lọc bỏ token trước khi hiển thị/lưu kết quả và không sao chép toàn response vào báo cáo. Không gọi `GET /ui/api/users` chỉ để chẩn đoán kết nối.

#### 3.5. Kiểm chứng bằng chính kết nối được cấp & lời thoại mẫu

Sau khi người dùng xác nhận đã lưu credential, gọi bằng **token user vừa cấu hình**, không dùng kết nối admin cũ để kết luận thay:

```json
{"tool":"repo_list","arguments":{"path":"@profiles"}}
```

- Có HTTP tool: có thể đọc thêm `GET /ui/api/state` để xác nhận role, chỉ báo role/ID/profile metadata cần thiết. Chỉ có `bridge-call`: gọi `repo_list` rồi dừng chờ kết quả theo quy tắc Chế độ B, không tự thêm tool `state`.
- Đối chiếu ID/mode nhìn thấy với scope đã chốt. Chưa thấy đích → nhờ admin kiểm tra profile đã lưu/bật, đúng ID membership và connector có đang dùng đúng token; không thử đường dẫn tuyệt đối hoặc đoán alias để vượt scope.
- **Chỉ list thành công chưa chứng minh quyền đọc/ghi file.** Không tự đọc file, ghi nháp hay chạy Git/pytest; chỉ kiểm thêm hành vi đó khi được yêu cầu và role cho phép. Gặp `401`/`403`/lỗi denied thì dừng nhánh lỗi, không retry dồn.
- Báo cáo mẫu sau kết quả thật:
  > “Kết nối hiện thấy `@demo-app` ở mode RW. Tôi mới kiểm tra danh sách đích, chưa đọc/ghi file. [Chỉ nếu đã đọc state: Role hiện tại là user.] Bạn muốn bắt đầu ở file nào?”
- **Quy tắc token trong hội thoại:** không hỏi, nhắc lại, trích một phần token hoặc đưa token vào lệnh mẫu, file dự án, screenshot hay báo cáo. Nếu người dùng lỡ gửi token vào chat, không lặp lại; nhờ admin xoay **đúng token đã lộ** và cập nhật connector. Không tự xoay/revoke khi chưa được yêu cầu.
- **Chưa verify:** luồng hội thoại này được đối chiếu mã UI/API ngày 2026-11-21; chưa nghiệm thu bằng trình duyệt/connector thật, không coi test tự động là bằng chứng người dùng đã tạo tài khoản thành công.

---

## 1. Xác Định Chế Độ Hoạt Động Của Bạn

1. **Chế độ A — Agent có MCP hoặc HTTP Tool (Meta Muse, Claude Web, ChatGPT Custom GPT Actions, Antigravity, Cursor):**
   - **MCP Streamable HTTP:** `POST https://nhn-lenovo.tail2f8d1e.ts.net/mcp` (`stateless_http=True`, `json_response=True`, header `Authorization: Bearer <TOKEN>`, `Accept: application/json, text/event-stream`).
   - **REST / OpenAPI 3.1.0:**
     - Schema OpenAPI công khai: `GET https://nhn-lenovo.tail2f8d1e.ts.net/ui/api/openapi.json`
     - Gọi tool trực tiếp: `POST https://nhn-lenovo.tail2f8d1e.ts.net/ui/api/tools/<tool_name>` (hoặc `POST .../ui/api/tools` với body `{"tool": "...", "arguments": {...}}`).
2. **Chế độ B — Web Chat bị khoá mạng outbound (`gemini.google.com`, `chatgpt.com`, `claude.ai`, `claude.com`, `chat.deepseek.com`, `grok.com` chạy trong Chrome với Extension `d:\Code\muse-bridge\browser-bridge\` hoặc Userscript):**
   - Nếu bạn không có tool HTTP POST trực tiếp tới `nhn-lenovo.tail2f8d1e.ts.net` (kể cả khi người dùng có gửi kèm link OpenAPI để tham khảo schema), **lập tức chuyển sang Chế độ B**: xuất khối `bridge-call` hoặc `[MUSE_BRIDGE_CALL tool="..."] ... [/MUSE_BRIDGE_CALL]`:

````markdown
```bridge-call
{"tool": "repo_list", "arguments": {"path": "@profiles"}}
```
````

   - Hoặc bọc thẻ `[MUSE_BRIDGE_CALL]` trong fenced block để bảo toàn tuyệt đối dấu backtick và xuống dòng:
````markdown
```text
[MUSE_BRIDGE_CALL tool="repo_read"]
{"path": "@smart-ai-router/README.md"}
[/MUSE_BRIDGE_CALL]
```
````

   - **4 Quy Tắc Vàng Cho Web Chat (Chế độ B — BẮT BUỘC):**
     1. **Bọc trong code fence (```` ``` ````) & đặt khối lệnh ở CUỐI CÙNG tin nhắn — KHÔNG viết thêm câu kết phía sau:** Giúp Markdown không nuốt dấu backtick `` ` `` bên trong JSON và giúp Extension biết AI đã xong stream để `Auto-Run` bấm Gửi tức thì.
     2. **Mỗi lượt chỉ xuất ĐÚNG 1 khối lệnh** rồi dừng lại chờ `[MUSE_BRIDGE_RESULT]` (tuyệt đối không bịa nội dung file hay hash `sha256`).
     3. **`repo_replace` gọn nhẹ:** Chỉ trích **1–2 dòng neo duy nhất** gần điểm sửa vào `"old"` (KHÔNG chép lại cả file dài vào `"old"`/`"new"`); chỉ dùng `content` + `expected_sha256` khi muốn ghi đè toàn bộ file.
     4. **Gặp `[sha256_mismatch]`:** Luôn gọi lại `repo_read` để kiểm tra xem nội dung vừa rồi đã được ghi ở lượt trước chưa trước khi sửa tiếp.

   - Trình duyệt Chrome phía người dùng sẽ tự bắt khối lệnh, gọi `muse-bridge` trên máy thật, rồi dán phản hồi `[MUSE_BRIDGE_RESULT tool="..." ok=...]` vào ô chat kế tiếp.

---

## 2. Quy Trình Làm Việc 4 Bước (Sửa Code Hàng Ngày)

### Bước 1 — Tự khám phá đích đang mở (`@profiles`)
```json
{"tool": "repo_list", "arguments": {"path": "@profiles"}}
```
- Truy cập file trong profile: **`@<profile_id>/đường/dẫn`** (ví dụ `@muse-bridge/app/config.py`).
- Dùng đường dẫn tương đối (`app/config.py`) để trỏ vào `default_profile`.
- Với 4 tool git/test (`repo_status`, `repo_diff`, `repo_patch`, `repo_test`), truyền `repo: "<profile_id>"` (hoặc `"default"`).

### Bước 2 — Đọc file & lấy `sha256` trước khi sửa
```json
{"tool": "repo_read", "arguments": {"path": "@smart-ai-router/src/main.py", "offset": 1, "limit": 400}}
```
Lưu lại giá trị `"sha256"` trả về. CẤM đoán mò hash hoặc nội dung file.

### Bước 3 — Sửa file nguyên tử (`repo_replace` ưu tiên hơn `repo_write`)
- **Sửa từng phần / nhiều đoạn (ưu tiên):** gọi `repo_replace` kèm `expected_sha256`, truyền `old`/`new` ngắn gọn (**chỉ 1–2 dòng neo** ở `"old"`, tránh chép nguyên tệp) hoặc `edits: [{"old": "...", "new": "...", "count": 1}]`; hoặc dùng fallback `content` toàn tệp (vẫn bắt buộc `expected_sha256`).
- **Tạo mới hoặc ghi lại toàn bộ file:** gọi `repo_write` (bắt buộc `expected_sha256` nếu file đã tồn tại).
- **Vá git diff:** gọi `repo_patch` kèm `diff` unified hợp lệ và `repo: "<profile_id>"`.
- Mỗi lệnh ghi đều trả về `new_sha256` mới nhất để sửa tiếp bước sau không cần đọc lại file.

### Bước 3b — Xoá an toàn (`repo_delete`, chỉ profile `RWD`)
- **Điều kiện tiên quyết:** profile đích phải ở mode `rwd` (Đọc, Ghi & Xoá). Ở `rw` sẽ nhận `[delete_not_allowed]`; ở `ro` là `[outside_allowed_roots]`. Chủ máy bật tại `/ui` → tab Đích làm việc → chọn 🗑 RWD.
- `repo_delete(path, expected_sha256?, recursive?)` **không xoá vĩnh viễn**: chuyển vào `<repo>/logs/trash/<ts>_<name>`, trả `trashed_to` để phục hồi.
- Chặn xoá `write_root`/thư mục gốc `@profile` → `[delete_root_forbidden]`; thư mục cần `recursive=true` → `[recursive_required]`.
- Truyền `expected_sha256` khi xoá file đã đọc để tránh xoá nhầm phiên bản.

### Bước 3c — Commit & Push (`repo_commit`, `repo_push`, từ v0.4.3, profile `RW` trở lên)

> ⛔ **QUY TẮC BẮT BUỘC CỦA CHỦ MÁY (2026-11-20) — ÁP DỤNG CHO MỌI AGENT:** **KHÔNG BAO GIỜ tự ý chạy `repo_commit` / `repo_push`** — kể cả khi công việc đã hoàn tất, test xanh, diff sạch. Chỉ chạy khi: (1) chủ máy **ra lệnh trực tiếp** ("commit đi", "push lên"...), hoặc (2) agent **đã hỏi ý kiến và được đồng ý**. Nhiệm vụ của agent là chuẩn bị sẵn mọi thứ — thay đổi hoàn chỉnh + `repo_test` xanh + `repo_diff` + message commit đề xuất — rồi **dừng lại chờ lệnh**. Lưu ý: lệnh "làm tính năng X" hoặc "sửa file Y" **không** bao hàm quyền commit/push; quyền đó phải được cấp riêng, từng lần.
- `repo_commit(message, repo?, paths?, exclude?)`: stage toàn bộ thay đổi (tự loại trừ deny list + các path trong `exclude`, ví dụ file build cũ) rồi commit; không có gì staged → `[nothing_to_commit]`; file nhạy cảm không bao giờ được commit.
- `repo_push(repo?, remote="origin", branch?)`: đẩy branch hiện tại lên remote. Chỉ gọi push sau khi `repo_commit` thành công và đã xem `repo_diff`/`repo_status`.

### Bước 3d — Di chuyển, khôi phục, theo lô & nhị phân (từ v0.5.0)
- **Đổi tên/di chuyển:** `repo_move(path, new_path, expected_sha256?)` — đích phải chưa tồn tại; chặn di chuyển gốc profile.
- **Khôi phục file đã xoá:** gọi `repo_restore()` để xem danh sách `logs/trash/`, rồi `repo_restore(trash_name, dest_path)` để đưa file về vị trí mong muốn.
- **Theo lô (tránh rate limit):** `repo_read_many(paths[])` đọc tối đa 20 file/lần gọi; `repo_write_many(files[{path, content, expected_sha256?}])` ghi tối đa 20 file/lần gọi và tiền kiểm sha toàn lô trước khi ghi.
- **File nhị phân / file lớn:** `repo_read_binary(path, offset, chunk_bytes)` đọc từng chunk base64 (≤ 45 KB/chunk) kèm sha256 toàn file; `repo_write_binary(path, data_base64, append, expected_sha256?)` ghi chunk đầu với `append=false`, các chunk sau `append=true` kèm sha của bước trước.

### Bước 4 — Chạy kiểm thử (`repo_test`) & xem diff (`repo_diff`) trước khi chốt
```json
{"tool": "repo_test", "arguments": {"repo": "smart-ai-router", "paths": "tests"}}
```
Chỉ chạy test trong `tests/` của `repo` cho phép; env đã được xoá sạch biến chứa `TOKEN`/`KEY`/`SECRET`/`PASSWORD`.

---

## 3. Lệnh Copy-Paste Kiểm Chứng (REST & MCP)

```bash
# Kiểm tra REST Tool Dispatcher (cần Bearer token):
curl -s -X POST "https://nhn-lenovo.tail2f8d1e.ts.net/ui/api/tools/repo_list" \
  -H "Authorization: Bearer $MUSE_BRIDGE_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"path": "@profiles"}'

# Kiểm tra OpenAPI schema (công khai):
curl -s "https://nhn-lenovo.tail2f8d1e.ts.net/ui/api/openapi.json" | head -c 400
```

---

## 4. Điều Đã Nói SAI → Số Đúng & Bảng Xử Lý Lỗi

| Điều dễ sai / Mã lỗi | Cách xử lý đúng (Đo 2026-11-18) |
|---|---|
| `SAI-01`: Gửi `OPTIONS` / `fetch` từ trình duyệt bị CORS hoặc thiếu `Private-Network` | Phải gọi `/ui/api/tools` (đã mở `Access-Control-Allow-Origin: *` và `Access-Control-Allow-Private-Network: true`). Trên Tailscale Funnel, `/` trỏ port `8788`, chỉ `/ui/*` và `/mcp` trỏ vào `muse-bridge` (`8931`). |
| `SAI-02`: Bịa đường dẫn Windows hoặc gọi `providers.json`, `.env`, `.git/hooks/*` | Sandbox chặn cứng (`denied_path` / `git_write_forbidden`). Chỉ gọi qua `@<profile_id>/...` lấy từ `repo_list("@profiles")`. |
| `SAI-03`: Ghi file thiếu `expected_sha256` hoặc dùng phiên bản `"MCP 2.0.0"` | SDK thật là `mcp 1.26.0` (`2025-06-18`); luôn truyền `expected_sha256` khi sửa/ghi đè file cũ. |
| `[profile_paused]` | Chủ máy vừa bấm **Tạm dừng** profile trên `/ui`. **DỪNG NGAY** với profile đó và báo người dùng (không thử lặp để tránh bị `ip_locked`). |
| `[sha256_mismatch]` | File trên đĩa vừa thay đổi: gọi lại `repo_read` để lấy `sha256` mới nhất rồi thử lại 1 lần. |
| `[read_only_violation]` / `[outside_allowed_roots]` | Profile đang ở chế độ Chỉ đọc (`ro`) hoặc đường dẫn nằm ngoài `read_roots`/`write_roots`. Báo người dùng bật RW trên `/ui`. |
| `[tool_denied_for_role]` (v0.6.0) | Tool không thuộc role hiện tại; guest chỉ có 5 tool đọc: `repo_list`, `repo_read`, `repo_grep`, `repo_read_many`, `repo_read_binary`. Không thử lặp tool ghi/xoá — báo người dùng cấp token role `user`/`admin` nếu cần. |
| `[profile_not_allowed]` (v0.6.0) | Profile nằm ngoài scope token. Chỉ dùng đích thấy trong `repo_list("@profiles")`; nếu cần cấp thêm, hướng dẫn admin theo Kịch bản 3.4 (UI chưa có nút sửa membership). |
| `403 admin_required` (v0.6.0) | Token không phải role `admin`. Dừng thao tác quản trị, không retry/đòi token admin trong chat; hướng dẫn chủ máy tự thao tác theo Kịch bản 3. |
| `401 invalid_expires_at` / `user_expired` / `user_disabled` (v0.6.0) | **Dừng ngay**; bị pause → admin bấm ▶ trên tab 👥; hết hạn/sai ISO → Admin API `action="update"` theo Kịch bản 3.4, không có nút Gia hạn trên UI hiện tại. |
| `[denied_path]` với `config.json` (v0.6.0) | `config.json` chứa token plaintext của users nên bị chặn đọc/ghi qua mọi tool — không cần đọc file này, dùng `repo_list("@profiles")` thay thế. |
| **Tunnel Cold-Start Timeout** (lượt gọi đầu từ VM bị timeout) | Đo thực tế từ Meta Muse VM (`2026-11-18`): cú gọi đầu tiên khi Tailscale Funnel mới đánh thức có thể timeout ở tầng mạng. **Hãy thử gọi lại (retry) 1 lần** — lượt thứ 2 sẽ phản hồi bình thường (`2.49–52.63 ms` cho `repo_read`, ~2s cả vòng VM). |
| `repo_patch` trên Windows (`SAI-14`) | Đã vá từ `2026-11-18 14:33`: `repo_patch` tự thêm `\n` cuối diff, chạy `-c core.autocrlf=false apply --ignore-space-change --recount` và khôi phục chuẩn `CRLF`/`LF` gốc của file nên áp được bình thường cả diff có dòng context. |

---

## 5. Điều Kiện Dừng & Chưa Verify

- **Điều kiện dừng:** Dừng ngay và báo cho người dùng nếu gặp `[profile_paused]`, `[ip_locked]`, `[denied_path]` (trừ khi đang chủ động chạy bài test sandbox Kịch bản 2, bước 6; bài test đó không thuộc luồng tạo User/Profile) hoặc `pytest` fail mà không thể sửa trong `write_roots`. Tuyệt đối không vòng qua `.git/hooks`, NTFS ADS `::$DATA`, hay cài gói mới ngoài phạm vi yêu cầu.
- **Đã verify / Chưa verify (tính tới `2026-11-20 10:20`):** Đã nghiệm thu **12/12 tools tới v0.4.3** trên production (`repo_delete` ở `v0.4.2`: xoá thật → `logs/trash/`, guard `sha256_mismatch`/`delete_root_forbidden`/`recursive_required`/`delete_not_allowed`/`denied_path` đều chạy đúng; `repo_commit`/`repo_push` ở `v0.4.3`: commit thật `354dae8` + push lên GitHub thành công), **6 tools của v0.5.0** (`repo_move`, `repo_restore`, `repo_read_many`, `repo_write_many`, `repo_read_binary`, `repo_write_binary`) pass test tự động (bộ 39/39 tại thời điểm v0.5.0, gồm roundtrip binary 76.800 bytes + vòng tròn move → delete → restore), nghiệm thu live **ChatGPT Web (`chatgpt.com`)**, **`gemini.google.com` Auto-Run** (**9 lệnh liên tiếp trong 61 giây**: `repo_list` `0.17–144.24 ms`, `repo_read` `2.92–10.05 ms`) và **`claude.com` Auto-Run (`v0.4.6`)** (`repo_list @profiles` `0.22 ms`, `repo_search`/`query` → `repo_grep` `146.28 ms`).
- **Audit & Hardening 2 Vòng (`2026-11-22`, [`AUDIT-REPORT-2026-11-22.md`](AUDIT-REPORT-2026-11-22.md)):** full suite **`89/89 PASSED`** (`32.15s`, 0 skipped/errors — 73 baseline + 11 test Vòng 1 + 5 test Vòng 2), `csc.exe` biên dịch `MuseBridgeTray.exe` exit 0, `node --check` 4/4 JS client exit 0, `check_atomic_arch.py --strict-code` PASS. **Chưa verify live sau đợt vá 2026-11-22:** chạy Chrome Extension/Userscript 18 tools trực tiếp trên tab chat, mở GUI `MuseBridgeTray.exe` mới, và gọi Funnel từ VM ngoài.
- **v0.6.0 (Multi-User & Guest):** pass **62/62 pytest** (mốc lịch sử `2026-11-20`, gồm live REST smoke `127.0.0.1:8931`). Chưa verify đăng nhập `/ui` bằng token guest trên trình duyệt và các trang phụ (`aistudio.google.com`, `chat.deepseek.com`, `grok.com`).

---

## 6. System Tray & Version (Windows)

- **File nguồn:** `src_tray/Program.cs` (C# WinForms, `601` dòng — có `Mutex` đơn thực thể `Local\MuseBridgeTray_SingleInstance`, đọc `port` động từ `config.json`, kẹp tooltip `≤ 63` ký tự, Kill Switch tắt cả `/mcp` & `/ui`) + `src_tray/Version.g.cs` (**auto-generated**, không sửa tay).
- **Nguồn version duy nhất:** `VERSION` trong `app/config.py`. `build_tray.cmd` đọc giá trị đó và sinh `Version.g.cs` với `public const string Version = "<x.y.z>";`.
- **Tooltip:** `DisplayName = "Muse Bridge v" + BuildInfo.Version` → có số ngay từ lần chạy đầu, không phụ thuộc server. Sau đó `RefreshServerVersion()` gọi `GET /healthz` mỗi 60s và mỗi lần mở menu chuột phải để tooltip khớp server đang chạy.
- **Build:** chạy `build_tray.cmd` ở thư mục gốc repo. Script tự `taskkill /F /IM MuseBridgeTray.exe`, đổi exe cũ thành `MuseBridgeTray.exe.old`, biên dịch bằng `csc.exe` có sẵn trong Windows, ghi `logs/build_tray.log`, in `version x.y.z` khi xong và `pause` ở cả hai nhánh.
- **Bẫy đã gặp (quan trọng):**
  - `csc.exe` **không ghi đè được exe đang chạy** → luôn `taskkill` trước khi build. Nếu quên, build fail mà không rõ lý do.
  - Cửa sổ `.cmd` **tự đóng** khi lỗi nếu thiếu `pause` → kiểm tra `logs/build_tray.log` và `BuildInfo.Version`. Kích thước exe không đủ để nhận biết bản build: cả bản cũ và bản 0.6.0 đều có kích thước 24.576 byte trong lần build ngày `2026-11-20`.
  - Hard-code version ở 2 chỗ (`DisplayName = "Muse Bridge v0.4.1"`) là nguyên nhân tooltip đứng ở ver cũ. Chỉ được để version ở `config.py`.
- **Tray v0.6.0 đã build:** `src_tray/Version.g.cs` có `BuildInfo.Version = "0.6.0"`; xác nhận log build và `/healthz` của tiến trình đã khởi động lại, như ghi ở §5.

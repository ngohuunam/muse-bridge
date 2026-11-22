"""Atom dựng prompt copy/paste cho UI từ docs/AGENT-SKILL.md — một nguồn duy nhất (Task 7.7).

`renderAgentGuide()` trên UI không hardcode text hướng dẫn nữa; nó fetch
`GET /ui/api/prompt?mode=...` và atom này trích phần cần thiết từ skill MD
(intro + Mục 0 + Mục 1) kèm trạng thái live và khối kết nối theo mode.
Sửa nội dung prompt chỉ cần sửa `docs/AGENT-SKILL.md` rồi reload `/ui`.
"""
from __future__ import annotations

import app.config as _cfg_mod

VALID_MODES: tuple[str, ...] = ("gemini", "mcp", "openapi")

# Marker phân tách phần trạng thái live do build_agent_skill_markdown() nối vào cuối.
_LIVE_MARKER = "## Trạng Thái Live Trên Máy Hiện Tại"

# Marker cắt theo tiêu đề Mục trong docs/AGENT-SKILL.md; thiếu marker → fail-open trả nguyên base.
_VERSION_SECTION = "## ⭐ CẬP NHẬT BẢN MỚI"
_MUC0_START = "## 0. Giao Thức"
_MUC1_START = "## 1. Xác Định"
_MUC2_START = "## 2. Quy Trình"

_MODE_BLOCKS: dict[str, str] = {
    "gemini": (
        "CHẾ ĐỘ HIỆN TẠI — WEB CHAT (bridge-call): agent không có HTTP outbound; mọi lệnh gửi về máy qua "
        "Chrome Extension/Userscript Muse Bridge đã cấu hình URL + credential. Mỗi lượt chỉ xuất ĐÚNG 1 khối "
        "```bridge-call``` trong code fence, đặt CUỐI tin nhắn rồi dừng chờ [MUSE_BRIDGE_RESULT]; không bịa kết quả. "
        "Nếu tôi chỉ yêu cầu kết nối: xuất đúng khối dưới đây rồi chờ (nếu tôi yêu cầu tạo User/Profile, làm theo "
        "Kịch bản 3 ở trên trước, không tự chạy khối):\n\n"
        "```bridge-call\n"
        '{"tool":"repo_list","arguments":{"path":"@profiles"}}\n'
        "```"
    ),
    "mcp": (
        "CHẾ ĐỘ HIỆN TẠI — MCP: connector đã trỏ tới {domain}/mcp (Streamable HTTP, stateless JSON, protocol "
        "2025-06-18, Bearer credential đã cấu hình). Nếu connector không có native MCP tool nhưng hỗ trợ HTTP/REST "
        "(ví dụ Muse custom connector), POST {domain}/ui/api/tools/repo_list với body "
        '{{"path":"@profiles"}} — đây vẫn là kết nối bình thường, không phải mất kết nối. '
        'Nếu tôi chỉ yêu cầu kết nối: gọi repo_list(path="@profiles"), chờ kết quả rồi báo các đích thấy được; '
        "không tự chạy Git/pytest hoặc đọc file."
    ),
    "openapi": (
        "CHẾ ĐỘ HIỆN TẠI — REST/OpenAPI: schema {domain}/ui/api/openapi.json; gọi POST {domain}/ui/api/tools/repo_list "
        'với body {{"path":"@profiles"}} (hoặc POST {domain}/ui/api/tools với body {{"tool":"repo_list",'
        '"arguments":{{"path":"@profiles"}}}}), Bearer credential đã cấu hình. '
        "Nếu tôi chỉ yêu cầu kết nối: gọi repo_list rồi báo kết quả thật. Không có HTTP tool nhưng đã cấu hình "
        "Extension: xuất đúng 1 khối bridge-call ở cuối tin nhắn rồi chờ [MUSE_BRIDGE_RESULT]; không có phương tiện "
        "gọi thì báo rõ, không tự nhận đã kết nối."
    ),
}


def _between(text: str, start_marker: str, end_marker: str) -> str | None:
    start = text.find(start_marker)
    if start < 0:
        return None
    end = text.find(end_marker, start)
    return None if end < 0 else text[start:end]


def build_agent_prompt(mode: str) -> str:
    """Trích prompt onboarding từ AGENT-SKILL.md + trạng thái live + khối kết nối theo mode."""
    if mode not in VALID_MODES:
        raise ValueError(f"[invalid_prompt_mode] mode must be one of {'|'.join(VALID_MODES)}.")
    from app.admin_atoms.agent_kit_and_rest import build_agent_skill_markdown

    full = build_agent_skill_markdown()
    base, sep, after = full.partition(_LIVE_MARKER)
    live = (_LIVE_MARKER + after) if sep else ""
    # Bỏ YAML frontmatter của file skill (hỗ trợ cả BOM UTF-8 và CRLF).
    base = base.lstrip("\ufeff").replace("\r\n", "\n")
    if base.startswith("---\n"):
        fm_end = base.find("\n---", 3)
        if fm_end >= 0:
            base = base[fm_end + 4:].lstrip("\n")

    intro = base[: base.find(_VERSION_SECTION)] if _VERSION_SECTION in base else base
    muc0 = _between(base, _MUC0_START, _MUC1_START)
    muc1 = _between(base, _MUC1_START, _MUC2_START)
    body = intro + muc0 + muc1 if muc0 is not None and muc1 is not None else base

    cfg = _cfg_mod.settings
    domain = f"https://{cfg.tailscale_domain}" if cfg.tailscale_domain else f"http://{cfg.host}:{cfg.port}"
    parts = [body.rstrip()]
    if live:
        parts.append(live.strip())
    parts.append(_MODE_BLOCKS[mode].replace("{domain}", domain))
    return "\n\n".join(parts) + "\n"


__all__ = ["VALID_MODES", "build_agent_prompt"]

"""Thiết lập tự động khởi động Muse Bridge cùng Windows (Startup shortcut & Registry)."""
import os
import sys
from pathlib import Path

# Đảm bảo đường dẫn gốc của dự án
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from tray import _set_autostart, _is_autostart_enabled, STARTUP_LNK_PATH

def main() -> None:
    action = sys.argv[1].lower() if len(sys.argv) > 1 else "enable"
    if action in ("enable", "on", "install"):
        _set_autostart(True)
        print(f"[OK] Đã bật tự động khởi động cùng Windows!")
        print(f"     - Shortcut: {STARTUP_LNK_PATH}")
        print(f"     - Trạng thái hiện tại: {'BẬT' if _is_autostart_enabled() else 'TẮT'}")
    elif action in ("disable", "off", "uninstall"):
        _set_autostart(False)
        print(f"[OK] Đã tắt tự động khởi động cùng Windows!")
        print(f"     - Trạng thái hiện tại: {'BẬT' if _is_autostart_enabled() else 'TẮT'}")
    else:
        print(f"Trạng thái tự khởi động: {'BẬT' if _is_autostart_enabled() else 'TẮT'}")
        print(f"Dùng: python scripts/setup_autostart.py [enable|disable|status]")

if __name__ == "__main__":
    main()

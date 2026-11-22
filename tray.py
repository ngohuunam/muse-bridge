"""System Tray entrypoint cho muse-bridge (Windows).

Khởi chạy MCP server (server.py) trong tiến trình con độc lập, hiện icon trên
khay hệ thống với menu: Start/Stop server, Open UI, View Logs, Funnel on/off,
Kill Switch, Auto-start cùng Windows, và Exit.

Chạy: ``python tray.py`` hoặc ``pythonw tray.py`` (ẩn console).
"""
from __future__ import annotations

import io
import logging
import os
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
import winreg
from pathlib import Path
from typing import Any

_CURRENT_DIR = Path(__file__).resolve().parent
if str(_CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(_CURRENT_DIR))

import pystray
from PIL import Image

from app.config import BASE_DIR, VERSION, load_dotenv_file, settings

# ---------------------------------------------------------------------------
# Constants & Logging redirection for pythonw (sys.stdout is None)
# ---------------------------------------------------------------------------
APP_NAME = "muse-bridge"
DISPLAY_NAME = f"Muse Bridge v{VERSION}"
REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
ICON_PATH = BASE_DIR / "app" / "static" / "tray_icon.png"
LOG_DIR = BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "bridge.log"

LOG_DIR.mkdir(parents=True, exist_ok=True)
if sys.stdout is None:
    sys.stdout = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
if sys.stderr is None:
    sys.stderr = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
if sys.stdin is None:
    sys.stdin = io.StringIO()

logger = logging.getLogger(APP_NAME)

# ---------------------------------------------------------------------------
# Subprocess server management (rock-solid, zero asyncio/Win32 conflict)
# ---------------------------------------------------------------------------
_server_proc: subprocess.Popen[Any] | None = None
_proc_lock = threading.Lock()


def _hide_console() -> None:
    """Tự động ẩn cửa sổ console nếu chạy qua python.exe trên Windows."""
    if sys.platform == "win32":
        try:
            import ctypes
            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd:
                ctypes.windll.user32.ShowWindow(hwnd, 0)  # 0 = SW_HIDE
        except Exception:
            pass


def _get_python_runner() -> Path:
    """Tìm đường dẫn python.exe (có đầy đủ I/O streams cho uvicorn logging)."""
    p = Path(sys.executable).parent / "python.exe"
    if p.exists():
        return p
    return Path(sys.executable)


def _probe_healthz() -> bool:
    """Kiểm tra server có phản hồi 200 trên port 8931 hay không."""
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{settings.port}/healthz")
        with urllib.request.urlopen(req, timeout=1.2) as resp:
            return resp.status == 200
    except Exception:
        return False


def _is_server_running() -> bool:
    global _server_proc
    if _server_proc is not None and _server_proc.poll() is None:
        return True
    return _probe_healthz()


def _start_server() -> bool:
    """Khởi chạy server.py qua subprocess ngầm."""
    global _server_proc
    with _proc_lock:
        if _is_server_running():
            return True
        load_dotenv_file()
        flags = 0
        if sys.platform == "win32":
            flags = subprocess.CREATE_NO_WINDOW
        with open(LOG_FILE, "a", encoding="utf-8") as log_fp:
            _server_proc = subprocess.Popen(
                [str(_get_python_runner()), "server.py"],
                cwd=str(BASE_DIR),
                stdout=log_fp,
                stderr=subprocess.STDOUT,
                creationflags=flags,
            )
        for _ in range(40):
            if _probe_healthz():
                return True
            time.sleep(0.1)
        return _probe_healthz()


def _stop_server() -> None:
    """Dừng tiến trình server."""
    global _server_proc
    with _proc_lock:
        if _server_proc is not None and _server_proc.poll() is None:
            try:
                _server_proc.terminate()
                _server_proc.wait(timeout=3)
            except Exception:
                _server_proc.kill()
            _server_proc = None
        # Quét và dừng mọi process còn lắng nghe trên port 8931
        try:
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            out = subprocess.run(
                ["netstat", "-ano"],
                capture_output=True, text=True, timeout=3,
                creationflags=flags,
            )
            for line in out.stdout.splitlines():
                if f":{settings.port} " in line and "LISTENING" in line:
                    parts = line.strip().split()
                    pid = parts[-1]
                    if pid.isdigit() and int(pid) > 0 and int(pid) != os.getpid():
                        subprocess.run(
                            ["taskkill", "/F", "/T", "/PID", pid],
                            capture_output=True,
                            creationflags=flags,
                        )
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Windows autostart (HKCU registry)
# ---------------------------------------------------------------------------
STARTUP_LNK_PATH = (
    Path(os.environ.get("APPDATA", ""))
    / r"Microsoft\Windows\Start Menu\Programs\Startup\Muse Bridge.lnk"
)


def _get_python_gui_runner() -> Path:
    """Tìm pythonw.exe (không mở cửa sổ console) để chạy tray ngầm."""
    p = Path(sys.executable).parent / "pythonw.exe"
    if p.exists():
        return p
    return Path(sys.executable)


def _get_autostart_command() -> str:
    """Trả lệnh khởi chạy ẩn console cho Windows Startup registry."""
    python_exe = _get_python_gui_runner()
    tray_script = BASE_DIR / "tray.py"
    return f'"{python_exe}" "{tray_script}"'


def _create_startup_shortcut(enable: bool) -> None:
    """Tạo hoặc xoá file shortcut .lnk trong thư mục Startup của Windows."""
    try:
        if enable:
            python_gui = str(_get_python_gui_runner())
            tray_script = str(BASE_DIR / "tray.py")
            work_dir = str(BASE_DIR)
            ico_path = str(BASE_DIR / "app" / "static" / "tray_icon.ico")
            ps_script = (
                f'$WshShell = New-Object -ComObject WScript.Shell; '
                f'$Shortcut = $WshShell.CreateShortcut("{STARTUP_LNK_PATH}"); '
                f'$Shortcut.TargetPath = "{python_gui}"; '
                f'$Shortcut.Arguments = \'"{tray_script}"\'; '
                f'$Shortcut.WorkingDirectory = "{work_dir}"; '
                f'$Shortcut.IconLocation = "{ico_path},0"; '
                f'$Shortcut.Description = "Muse Bridge Tray Controller"; '
                f'$Shortcut.Save()'
            )
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                capture_output=True,
                timeout=5,
                creationflags=flags,
            )
        else:
            if STARTUP_LNK_PATH.exists():
                STARTUP_LNK_PATH.unlink(missing_ok=True)
    except Exception as exc:
        logger.warning("Không thể cập nhật startup shortcut: %s", exc)


def _is_autostart_enabled() -> bool:
    if STARTUP_LNK_PATH.exists():
        return True
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, APP_NAME)
            return bool(val)
    except FileNotFoundError:
        return False
    except OSError:
        return False


def _set_autostart(enable: bool) -> None:
    _create_startup_shortcut(enable)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enable:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, _get_autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
    except OSError as exc:
        logger.error("Failed to update autostart registry: %s", exc)


# ---------------------------------------------------------------------------
# Tailscale Funnel helpers
# ---------------------------------------------------------------------------
def _is_funnel_active() -> bool:
    try:
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        out = subprocess.run(
            ["tailscale", "funnel", "status"],
            capture_output=True, text=True, timeout=5,
            creationflags=flags,
        )
        return "/mcp" in out.stdout
    except Exception:
        return False


def _toggle_funnel(enable: bool, route_path: str = "/mcp") -> str:
    try:
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        if enable:
            cmd = [
                "tailscale", "funnel", "--bg",
                "--set-path", route_path,
                f"http://127.0.0.1:{settings.port}{route_path}",
            ]
        else:
            cmd = ["tailscale", "funnel", "--set-path", route_path, "off"]
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=10,
            creationflags=flags,
        )
        return result.stdout + result.stderr
    except Exception as exc:
        return str(exc)


# ---------------------------------------------------------------------------
# Kill Switch
# ---------------------------------------------------------------------------
def _kill_switch() -> None:
    """Tắt Funnel /mcp & /ui, dừng server, xoay token (giữ biến .env khác)."""
    _toggle_funnel(False, "/mcp")
    _toggle_funnel(False, "/ui")
    _stop_server()
    try:
        import re as _re
        import secrets as _secrets
        import tempfile as _tempfile
        env_path = BASE_DIR / ".env"
        lines: list[str] = []
        if env_path.is_file():
            lines = [
                ln for ln in env_path.read_text(encoding="utf-8-sig").splitlines()
                if not _re.match(r"^\s*(?:export\s+)?MUSE_BRIDGE_TOKEN\s*=", ln)
            ]
        lines.append(f"MUSE_BRIDGE_TOKEN={_secrets.token_hex(32)}")
        with _tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=str(env_path.parent),
            prefix=".env.", suffix=".tmp", delete=False, newline="\n",
        ) as fh:
            tmp_name = fh.name
            fh.write("\n".join(lines) + "\n")
        os.replace(tmp_name, env_path)
    except Exception:
        logger.exception("Failed to rotate token")


# ---------------------------------------------------------------------------
# Tray icon & menu
# ---------------------------------------------------------------------------
def _create_icon() -> Image.Image:
    if ICON_PATH.exists():
        return Image.open(ICON_PATH)
    return Image.new("RGBA", (64, 64), (79, 70, 229, 255))


def _notify(icon: pystray.Icon, title: str, msg: str) -> None:
    """Gửi balloon notification trên Windows."""
    try:
        icon.notify(msg, title)
    except Exception:
        pass


def _build_menu(icon: pystray.Icon) -> pystray.Menu:
    """Xây menu tray động."""

    def on_start_stop(icon_ref: pystray.Icon, _item: Any) -> None:
        if _is_server_running():
            _stop_server()
            _notify(icon_ref, APP_NAME, "Server đã dừng.")
        else:
            ok = _start_server()
            _notify(icon_ref, APP_NAME, "Server đã khởi chạy." if ok else "Khởi chạy server thất bại!")
        icon_ref.update_menu()

    def on_open_ui(icon_ref: pystray.Icon, _item: Any) -> None:
        if not _is_server_running():
            _start_server()
            icon_ref.update_menu()
        webbrowser.open(f"http://127.0.0.1:{settings.port}/ui")

    def on_open_logs(_icon: pystray.Icon, _item: Any) -> None:
        log_file = str(LOG_FILE)
        if LOG_FILE.exists():
            os.startfile(log_file)  # type: ignore[attr-defined]  # noqa: S606
        else:
            os.startfile(str(LOG_DIR))  # type: ignore[attr-defined]  # noqa: S606

    def on_funnel_toggle(icon_ref: pystray.Icon, _item: Any) -> None:
        active = _is_funnel_active()
        result = _toggle_funnel(not active)
        new_state = "BẬT" if not active else "TẮT"
        _notify(icon_ref, APP_NAME, f"Tailscale Funnel /mcp: {new_state}\n{result[:100]}")
        icon_ref.update_menu()

    def on_autostart_toggle(icon_ref: pystray.Icon, _item: Any) -> None:
        current = _is_autostart_enabled()
        _set_autostart(not current)
        new_state = "bật" if not current else "tắt"
        _notify(icon_ref, APP_NAME, f"Tự khởi động cùng Windows: {new_state}.")
        icon_ref.update_menu()

    def on_kill_switch(icon_ref: pystray.Icon, _item: Any) -> None:
        _kill_switch()
        _notify(icon_ref, APP_NAME, "Kill Switch kích hoạt!\nFunnel TẮT, server dừng, token đã xoay.")
        icon_ref.update_menu()

    def on_exit(icon_ref: pystray.Icon, _item: Any) -> None:
        _stop_server()
        icon_ref.stop()

    return pystray.Menu(
        pystray.MenuItem("🌐 Mở Web UI", on_open_ui, default=True),
        pystray.MenuItem(
            lambda _item: "⏹ Stop Server" if _is_server_running() else "▶ Start Server",
            on_start_stop,
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("📋 Xem Log", on_open_logs),
        pystray.MenuItem(
            lambda _item: "🔗 Funnel /mcp: ON" if _is_funnel_active() else "🔗 Funnel /mcp: OFF",
            on_funnel_toggle,
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(
            "🚀 Khởi động cùng Windows",
            on_autostart_toggle,
            checked=lambda _item: _is_autostart_enabled(),
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("🛑 Kill Switch", on_kill_switch),
        pystray.MenuItem("❌ Thoát (Exit)", on_exit),
    )


def main() -> None:
    """Entry point: tạo tray icon và tự khởi chạy server."""
    _hide_console()
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=str(LOG_FILE),
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
    )
    logger.info("Tray main() started, PID=%s", os.getpid())

    icon = pystray.Icon(
        APP_NAME,
        icon=_create_icon(),
        title=DISPLAY_NAME,
    )
    icon.menu = _build_menu(icon)
    logger.info("Tray icon and menu initialized")

    def on_ready(icon_ref: pystray.Icon) -> None:
        logger.info("on_ready callback entered")
        icon_ref.visible = True
        logger.info("icon_ref.visible set to True")
        ok = _start_server()
        logger.info("Server started status: %s", ok)
        icon_ref.update_menu()
        _notify(
            icon_ref,
            DISPLAY_NAME,
            f"Server đang chạy tại http://127.0.0.1:{settings.port}/ui\nChuột phải vào icon trên khay hệ thống để mở menu.",
        )
        logger.info("on_ready callback finished")

    logger.info("Calling icon.run(setup=on_ready)...")
    icon.run(setup=on_ready)
    logger.info("icon.run() returned, exiting main()")


__all__ = ["main"]

if __name__ == "__main__":
    try:
        main()
    except BaseException:
        import traceback
        with open(BASE_DIR / "logs" / "tray_crash.log", "w", encoding="utf-8") as f:
            traceback.print_exc(file=f)
        raise

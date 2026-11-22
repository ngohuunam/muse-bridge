@echo off
setlocal EnableDelayedExpansion
cd /d %~dp0

echo [1/3] Turning off Tailscale Funnel /mcp and /ui routes...
tailscale funnel --set-path /mcp off
tailscale funnel --set-path /ui off

echo [2/3] Stopping any process listening on TCP port 8931...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8931 " ^| findstr "LISTENING"') do (
    echo Killing PID %%a...
    taskkill /F /T /PID %%a >nul 2>&1
)

echo [3/3] Rotating MUSE_BRIDGE_TOKEN in .env...
python -c "import re, secrets, pathlib; p = pathlib.Path('.env'); lines = [ln for ln in p.read_text(encoding='utf-8-sig').splitlines() if not re.match(r'^\s*(?:export\s+)?MUSE_BRIDGE_TOKEN\s*=', ln)] if p.is_file() else []; lines.append('MUSE_BRIDGE_TOKEN=' + secrets.token_hex(32)); p.write_text('\n'.join(lines) + '\n', encoding='utf-8')"
echo Kill switch complete: Funnel /mcp & /ui disabled, port 8931 stopped, token rotated.
endlocal

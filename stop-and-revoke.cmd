@echo off
setlocal EnableDelayedExpansion
cd /d D:\Code\muse-bridge

echo [1/3] Turning off Tailscale Funnel /mcp route...
tailscale funnel --set-path /mcp off

echo [2/3] Stopping any process listening on TCP port 8931...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8931 " ^| findstr "LISTENING"') do (
    echo Killing PID %%a...
    taskkill /F /T /PID %%a >nul 2>&1
)

echo [3/3] Rotating MUSE_BRIDGE_TOKEN in .env...
python -c "import secrets, pathlib; p = pathlib.Path('.env'); p.write_text('MUSE_BRIDGE_TOKEN=' + secrets.token_hex(32) + '\n', encoding='utf-8')"
echo Kill switch complete: Funnel /mcp disabled, port 8931 stopped, token rotated.
endlocal

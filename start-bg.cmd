@echo off
cd /d D:\Code\muse-bridge
if not exist logs mkdir logs
echo Launching muse-bridge in background (log: D:\Code\muse-bridge\logs\bridge.log)...
start "muse-bridge" /B cmd /c "python server.py >> logs\bridge.log 2>&1"

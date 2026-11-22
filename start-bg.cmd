@echo off
cd /d %~dp0
if not exist logs mkdir logs
echo Launching muse-bridge in background (log: %~dp0logs\bridge.log)...
start "muse-bridge" /B cmd /c "python server.py >> logs\bridge.log 2>&1"

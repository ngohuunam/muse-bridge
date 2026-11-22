@echo off
cd /d %~dp0
echo Starting muse-bridge on http://127.0.0.1:8931/mcp ...
python server.py

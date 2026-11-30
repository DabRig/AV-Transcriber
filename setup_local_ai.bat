@echo off
rem Double-click to set up LOCAL briefs (optional, one time). Safe to run again.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_local_ai.ps1"

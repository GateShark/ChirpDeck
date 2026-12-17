@echo off
setlocal EnableExtensions
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-shortcut-windows.ps1"
set "RC=%ERRORLEVEL%"
exit /b %RC%

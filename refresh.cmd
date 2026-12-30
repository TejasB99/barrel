@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0refresh.ps1" %*
if errorlevel 1 pause

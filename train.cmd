@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0train.ps1" %*
if errorlevel 1 pause

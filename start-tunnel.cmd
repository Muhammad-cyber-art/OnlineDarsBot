@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\local.ps1" -Action tunnel -NoBrowser
if errorlevel 1 pause

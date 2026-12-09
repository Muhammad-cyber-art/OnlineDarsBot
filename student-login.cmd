@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\local.ps1" -Action student -NoBrowser
echo Open the printed link in an Incognito window or another browser.
pause

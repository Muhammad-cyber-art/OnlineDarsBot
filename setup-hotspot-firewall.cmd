@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$script=Join-Path (Get-Location) 'scripts\hotspot-firewall.ps1'; $argsText='-NoProfile -ExecutionPolicy Bypass -File '+[char]34+$script+[char]34+' -Action enable'; Start-Process powershell.exe -Verb RunAs -WindowStyle Hidden -ArgumentList $argsText -Wait"
echo Firewall status:
type ".local\hotspot-firewall.json"
pause

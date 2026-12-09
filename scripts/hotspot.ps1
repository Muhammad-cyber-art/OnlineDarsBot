param([switch]$NoBrowser)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $root
$python=Join-Path $root '.venv\Scripts\python.exe'
& $python scripts/env_config.py hotspot
if ($LASTEXITCODE -ne 0) {throw 'Could not enable hotspot mode. Start start-tunnel.cmd first.'}
& (Join-Path $PSScriptRoot 'local.ps1') -Action reload-app -NoBrowser
if ($LASTEXITCODE -ne 0) {throw 'Could not reload hotspot services.'}
& (Join-Path $PSScriptRoot 'hotspot-firewall.ps1') -Action status
if ($LASTEXITCODE -ne 0) {Write-Host 'Run setup-hotspot-firewall.cmd to configure Windows Firewall.'}
& $python scripts/check_hotspot.py
if ($LASTEXITCODE -ne 0) {throw 'Hotspot connection check failed.'}

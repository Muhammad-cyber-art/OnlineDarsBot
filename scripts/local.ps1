param(
    [ValidateSet('start', 'stop', 'teacher', 'student', 'tunnel', 'reload-backend', 'reload-app', 'reload-bot', 'media-teacher', 'media-student', 'stop-media', 'reload-livekit', 'upgrade-livekit', 'trim-preview', 'refresh-tunnel')]
    [string]$Action = 'start',
    [switch]$NoBrowser
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$stateRoot = Join-Path $projectRoot '.local'
$stateFile = Join-Path $stateRoot 'processes.json'
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
New-Item -ItemType Directory -Force -Path $stateRoot | Out-Null
Set-Location -LiteralPath $projectRoot

function Read-Services {
    if (Test-Path -LiteralPath $stateFile) {
        $records = Get-Content -Raw -LiteralPath $stateFile | ConvertFrom-Json
        foreach ($record in $records) {
            if ($null -ne $record -and $record.pid) { Write-Output $record }
        }
    }
}
function Is-OurProcess($service) {
    if ($null -eq $service -or $null -eq $service.pid) { return $false }
    $process = Get-Process -Id $service.pid -ErrorAction SilentlyContinue
    return ($null -ne $process -and $process.StartTime.ToUniversalTime().Ticks.ToString() -eq $service.started)
}
function Test-Port([int]$Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $task = $client.ConnectAsync('127.0.0.1', $Port)
        if (-not $task.Wait(500)) { return $false }
        return $client.Connected
    } catch { return $false } finally { $client.Dispose() }
}
function Save-Services {
    ConvertTo-Json -InputObject @($script:services) | Set-Content -Encoding UTF8 -LiteralPath $stateFile
}
function Stop-ServiceProcess([string]$Name) {
    foreach ($service in @($script:services | Where-Object { $_.name -eq $Name })) {
        if (Is-OurProcess $service) {
            $process = Get-Process -Id $service.pid
            Stop-Process -Id $service.pid
            if (-not $process.WaitForExit(10000)) { throw "$Name process did not exit" }
            # Windows venv launchers can exit shortly before their child releases its socket.
            $servicePorts=@{backend=8000;gateway=8090;bot=8080;frontend=5173;livekit=7880;cloudflared=49312;'media-backend'=8001;'media-frontend'=5174}
            $waitPort=$servicePorts[$Name]
            if ($waitPort) {
                for ($attempt=0; $attempt -lt 50 -and (Test-Port $waitPort); $attempt++) { Start-Sleep -Milliseconds 100 }
                if (Test-Port $waitPort) {throw "$Name stopped but port $waitPort is still occupied; no other process was killed."}
            }
        }
    }
    $script:services = @($script:services | Where-Object { $_.name -ne $Name })
    Save-Services
}
function Load-Environment {
    $configJson = & $python scripts/env_config.py export
    if ($LASTEXITCODE -ne 0) { throw 'Invalid .env configuration.' }
    $script:config = ($configJson -join "`n") | ConvertFrom-Json
    foreach ($property in $script:config.PSObject.Properties) {
        [Environment]::SetEnvironmentVariable($property.Name, [string]$property.Value, 'Process')
    }
}
function Start-ServiceProcess([string]$Name, [string]$Executable, [string]$Arguments, [string]$Directory, [int]$Port) {
    $known = $script:services | Where-Object { $_.name -eq $Name }
    if ($known -and (Is-OurProcess $known) -and (Test-Port $Port)) {
        Write-Host "$Name already running on $Port"
        return
    }
    if (Test-Port $Port) { throw "Port $Port is already used by another process. It has not been stopped." }
    $script:services = @($script:services | Where-Object { $_.name -ne $Name })
    $process = Start-Process -FilePath $Executable -ArgumentList $Arguments -WorkingDirectory $Directory -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $stateRoot "$Name.out.log") -RedirectStandardError (Join-Path $stateRoot "$Name.err.log")
    $script:services += [pscustomobject]@{ name=$Name; pid=$process.Id; started=$process.StartTime.ToUniversalTime().Ticks.ToString() }
    Save-Services
    for ($i=0; $i -lt 100; $i++) {
        if (Test-Port $Port) { Write-Host "$Name ready on $Port"; return }
        $process.Refresh()
        if ($process.HasExited) {
            if ($Name -ne "bot") { Get-Content (Join-Path $stateRoot "$Name.err.log") -Tail 15 }
            throw "$Name exited. See .local logs."
        }
        Start-Sleep -Milliseconds 200
    }
    throw "$Name did not become ready. See .local logs."
}
if ($Action -in @('media-teacher','media-student','stop-media')) {
    . (Join-Path $PSScriptRoot 'media_branch.ps1')
    exit $LASTEXITCODE
}
if ($Action -eq 'stop') {
    $owned = @(Read-Services)
    if (@($owned | Where-Object { $_.name -eq 'bot' -and (Is-OurProcess $_) }).Count -gt 0) {
        & $python scripts/env_config.py stop-webhook
    }
    [array]::Reverse($owned)
    foreach ($service in $owned) {
        if (Is-OurProcess $service) {
            Stop-Process -Id $service.pid
            Write-Host "Stopped $($service.name)"
        }
    }
    ConvertTo-Json -InputObject @() | Set-Content -Encoding UTF8 -LiteralPath $stateFile
    exit 0
}
if (-not (Test-Path -LiteralPath $python)) { throw 'Project .venv is missing. Install backend requirements first.' }
if ($Action -eq 'tunnel') {
    & $python scripts/env_config.py prepare-tunnel
    if ($LASTEXITCODE -ne 0) { throw 'Could not prepare public mode' }
    & $PSCommandPath -Action stop -NoBrowser
}
Load-Environment
if ($Action -eq 'refresh-tunnel') {
    if ($config.TUNNEL_ENABLED -ne '1' -or -not (Test-Port 7880) -or -not (Test-Port 8090)) {throw 'Start the local services before refreshing only the tunnel.'}
    $script:services = @(Read-Services | Where-Object { Is-OurProcess $_ })
    Stop-ServiceProcess 'cloudflared'
}
if ($Action -eq 'trim-preview') {
    if ($config.HOTSPOT_ENABLED -ne '1') {throw 'Trim is only for public hotspot mode.'}
    $script:services = @(Read-Services | Where-Object { Is-OurProcess $_ })
    Stop-ServiceProcess 'frontend'
    Stop-ServiceProcess 'media-frontend'
    Stop-ServiceProcess 'media-backend'
    Write-Host 'Unused preview services stopped; real lesson, bot, gateway and LiveKit preserved.'
    exit 0
}
if ($Action -eq 'upgrade-livekit') {
    $version='1.13.11'
    $tools=Join-Path $stateRoot 'tools'
    $staged=Join-Path $tools "livekit-server-$version.exe"
    $active=Join-Path $tools 'livekit-server.exe'
    $manifestPath=Join-Path $tools 'livekit-verified.json'
    if (-not (Test-Path -LiteralPath $staged) -or -not (Test-Path -LiteralPath $manifestPath)) {throw 'Run .venv/Scripts/python.exe scripts/install_livekit.py first.'}
    $verified=Get-Content -Raw -LiteralPath $manifestPath | ConvertFrom-Json
    $hash=(Get-FileHash -Algorithm SHA256 -LiteralPath $staged).Hash.ToLowerInvariant()
    if ($verified.version -ne $version -or $verified.exe_sha256 -ne $hash) {throw 'Staged LiveKit verification failed; running server was not changed.'}
    $script:services = @(Read-Services | Where-Object { Is-OurProcess $_ })
    Stop-ServiceProcess 'livekit'
    if (Test-Path -LiteralPath $active) {Copy-Item -LiteralPath $active -Destination (Join-Path $tools 'livekit-server.rollback.exe') -Force}
    Copy-Item -LiteralPath $staged -Destination $active -Force
    $Action='reload-livekit'
}
if ($Action -eq 'reload-livekit') {
    $script:services = @(Read-Services | Where-Object { Is-OurProcess $_ })
    Stop-ServiceProcess 'livekit'
}
if ($Action -eq 'reload-bot') {
    $script:services = @(Read-Services | Where-Object { Is-OurProcess $_ })
    Stop-ServiceProcess 'bot'
    Start-ServiceProcess 'bot' $python 'bot/main.py' $projectRoot 8080
    $ready = $false
    for ($i=0; $i -lt 60; $i++) {
        $log = Get-Content -Raw -LiteralPath (Join-Path $stateRoot 'bot.out.log') -ErrorAction SilentlyContinue
        if ($log -match 'Telegram webhook and Mini App menu ready') { $ready=$true; break }
        Start-Sleep -Milliseconds 500
    }
    if (-not $ready) { throw 'Bot startup is not confirmed. Check .local bot logs.' }
    & $python scripts/env_config.py webhook-status
    if ($LASTEXITCODE -ne 0) { throw 'Telegram configuration verification failed' }
    Write-Host 'Bot reloaded; current tunnel preserved.'
    exit 0
}
if ($Action -in @('reload-backend','reload-app')) {
    $script:services = @(Read-Services | Where-Object { Is-OurProcess $_ })
    Stop-ServiceProcess 'backend'
    & $python backend/manage.py migrate --noinput
    if ($LASTEXITCODE -ne 0) { throw 'Database migration failed' }
    Start-ServiceProcess 'backend' $python 'backend/manage.py runserver 127.0.0.1:8000 --noreload' $projectRoot 8000
    if ($Action -eq 'reload-app' -and $config.TUNNEL_ENABLED -eq '1') {
        $npm = (Get-Command npm.cmd).Source
        Push-Location (Join-Path $projectRoot 'frontend')
        try {
            & $npm run build
            if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed' }
        } finally { Pop-Location }
        Stop-ServiceProcess 'gateway'
        Start-ServiceProcess 'gateway' $python 'scripts/public_gateway.py' $projectRoot 8090
    }
    Write-Host 'Application reloaded; current tunnel and bot preserved.'
    exit 0
}
if ($Action -eq 'start' -and $config.TUNNEL_ENABLED -eq '1') {
    & $PSCommandPath -Action tunnel -NoBrowser:$NoBrowser
    exit $LASTEXITCODE
}
if ($Action -in @('start','tunnel','reload-livekit')) {
    $script:services = @(Read-Services | Where-Object { Is-OurProcess $_ })
    $livekit = Join-Path $stateRoot 'tools\livekit-server.exe'
    if (-not (Test-Path -LiteralPath $livekit)) { throw 'LiveKit is missing from .local/tools/livekit-server.exe' }
    $versionOutput=(& $livekit --version | Out-String)
    if ($LASTEXITCODE -ne 0 -or $versionOutput -notmatch '1\.13\.11(?:\s|$)') {throw 'LiveKit 1.13.11 is required by the pinned browser SDK. Run scripts/install_livekit.py, then local.ps1 -Action upgrade-livekit.'}
    $env:LIVEKIT_KEYS = "$($config.LIVEKIT_API_KEY): $($config.LIVEKIT_API_SECRET)"
    @"
port: 7880
rtc:
  tcp_port: 7881
  udp_port: 7882
  use_external_ip: false
  enable_loopback_candidate: true
webhook:
  api_key: $($config.LIVEKIT_API_KEY)
  urls:
    - http://127.0.0.1:8000/api/livekit/webhook
logging:
  level: warn
"@ | Set-Content -Encoding ASCII -LiteralPath (Join-Path $stateRoot 'livekit.yaml')
    if ($Action -ne 'reload-livekit') {
        & $python backend/manage.py migrate --noinput
        if ($LASTEXITCODE -ne 0) { throw 'Database migration failed' }
        Start-ServiceProcess 'backend' $python 'backend/manage.py runserver 127.0.0.1:8000 --noreload' $projectRoot 8000
    }
    Start-ServiceProcess 'livekit' $livekit '--dev --bind 127.0.0.1 --config .local/livekit.yaml' $projectRoot 7880
    if ($Action -eq 'reload-livekit') { Write-Host 'Local LiveKit reloaded; Telegram tunnel preserved.'; exit 0 }
    $node = (Get-Command node.exe).Source
    if ($Action -ne 'tunnel') {
    Start-ServiceProcess 'frontend' $node 'node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5173 --strictPort' (Join-Path $projectRoot 'frontend') 5173
    }
}
if ($Action -in @('tunnel','refresh-tunnel')) {
    if ($Action -eq 'tunnel') {
    $npm = (Get-Command npm.cmd).Source
    Push-Location (Join-Path $projectRoot 'frontend')
    try {
        & $npm run build
        if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed' }
    } finally { Pop-Location }
    }
    Start-ServiceProcess 'gateway' $python 'scripts/public_gateway.py' $projectRoot 8090
    $cloudflared = Join-Path $stateRoot 'tools\cloudflared.exe'
    if (-not (Test-Path -LiteralPath $cloudflared)) { throw 'cloudflared executable is missing from .local/tools' }
    Start-ServiceProcess 'cloudflared' $cloudflared 'tunnel --url http://127.0.0.1:8090 --protocol http2 --metrics 127.0.0.1:49312 --no-autoupdate' $projectRoot 49312
    $url = $null
    for ($i=0; $i -lt 180; $i++) {
        $log = Get-Content -Raw -LiteralPath (Join-Path $stateRoot 'cloudflared.err.log') -ErrorAction SilentlyContinue
        if ($log -match 'https://[a-z0-9-]+\.trycloudflare\.com') { $url=$Matches[0]; break }
        Start-Sleep -Milliseconds 250
    }
    if (-not $url) {
        Stop-ServiceProcess 'cloudflared'
        if ($Action -eq 'tunnel') {Stop-ServiceProcess 'gateway'}
        throw 'Cloudflare did not provide a URL. Check .local/cloudflared.err.log.'
    }
    & $python scripts/env_config.py tunnel-url $url
    if ($LASTEXITCODE -ne 0) { throw 'Could not save tunnel URL' }
    Load-Environment
    Stop-ServiceProcess 'backend'
    Start-ServiceProcess 'backend' $python 'backend/manage.py runserver 127.0.0.1:8000 --noreload' $projectRoot 8000
    Stop-ServiceProcess 'bot'
    Start-ServiceProcess 'bot' $python 'bot/main.py' $projectRoot 8080
    $ready = $false
    for ($i=0; $i -lt 60; $i++) {
        $log = Get-Content -Raw -LiteralPath (Join-Path $stateRoot 'bot.out.log') -ErrorAction SilentlyContinue
        if ($log -match 'Telegram webhook and Mini App menu ready') { $ready=$true; break }
        Start-Sleep -Milliseconds 500
    }
    if (-not $ready) { throw 'Bot listener started but Telegram setup is not confirmed. Check .local bot logs.' }
    & $python scripts/env_config.py webhook-status
    if ($LASTEXITCODE -ne 0) { throw 'Telegram webhook/menu verification failed' }
    Write-Host "Public Mini App: $url"
    Write-Host "Telegram bot: https://t.me/$($config.BOT_USERNAME)"
    if ($config.HOTSPOT_ENABLED -eq '1') { Write-Host 'Same-hotspot media enabled. Check hotspot firewall rules after changing networks.' } else { Write-Host 'Send /id and /start in the bot. LiveKit media is still local-only.' }
    exit 0
}
if ($config.LOCAL_DEMO_ENABLED -ne '1') {
    Write-Host 'Local demo login is disabled. Sign in through Telegram.'
    exit 0
}
$studentMode = $Action -eq 'student'
$identity = if ($studentMode) { @{ id=[long]$config.LOCAL_DEMO_STUDENT_ID; first_name='Local Student' } } else { @{ id=[long]$config.LOCAL_DEMO_TEACHER_ID; first_name='Local Teacher' } }
$login = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/internal/identity' -Headers @{'X-Bot-Secret'=$config.BOT_INTERNAL_SECRET} -ContentType 'application/json' -Body ($identity | ConvertTo-Json)
$url = "http://127.0.0.1:5173/?login=$($login.login_code)"
Write-Host ''
Write-Host "Local app: http://127.0.0.1:5173"
Write-Host "One-time login (90 seconds): $url"
if (-not $NoBrowser) { Start-Process $url }

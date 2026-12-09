# Sourced by local.ps1: demo sessions use a different backend and signing secret.
if ($Action -eq 'stop-media') {
    $script:services = @(Read-Services | Where-Object { Is-OurProcess $_ })
    Stop-ServiceProcess 'media-frontend'
    Stop-ServiceProcess 'media-backend'
    Write-Host 'Local media test stopped; Telegram services preserved.'
    exit 0
}
Load-Environment
if (-not (Test-Port 7880)) { throw 'Start the main local services first (start-tunnel.cmd). LiveKit must be ready on 7880.' }
$env:LOCAL_DEV='1'
$env:LOCAL_DEMO_ENABLED='1'
$env:TUNNEL_ENABLED='0'
$env:DEBUG='0'
$env:APP_URL='http://127.0.0.1:5174'
$env:ALLOWED_HOSTS='127.0.0.1,localhost'
$env:HOTSPOT_ENABLED='0'
$env:LIVEKIT_PUBLIC_URL='ws://127.0.0.1:7880'
$env:VITE_API_PROXY='http://127.0.0.1:8001'
# Random key remains local and is never used by the public backend.
$secretFile=Join-Path $stateRoot 'media-session.key'
if (-not (Test-Path -LiteralPath $secretFile)) {
    & $python -c "import secrets,pathlib; pathlib.Path('.local/media-session.key').write_text(secrets.token_urlsafe(48),encoding='ascii')"
    if ($LASTEXITCODE -ne 0) { throw 'Could not generate local media key' }
}
$env:DJANGO_SECRET_KEY=(Get-Content -Raw -LiteralPath $secretFile).Trim()
$script:services = @(Read-Services | Where-Object { Is-OurProcess $_ })
Start-ServiceProcess 'media-backend' $python 'backend/manage.py runserver 127.0.0.1:8001 --noreload' $projectRoot 8001
$node=(Get-Command node.exe).Source
Start-ServiceProcess 'media-frontend' $node 'node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5174 --strictPort' (Join-Path $projectRoot 'frontend') 5174
$studentMode=$Action -eq 'media-student'
$role=if ($studentMode) {'student'} else {'teacher'}
$sessionJson=& $python scripts/media_session.py $role
if ($LASTEXITCODE -ne 0) {throw 'Could not prepare the local media room.'}
$mediaSession=($sessionJson -join "`n")|ConvertFrom-Json
$url="http://127.0.0.1:5174/?login=$($mediaSession.login_code)&room=$($mediaSession.room_id)"
if ($NoBrowser) {
    # The one-time code is deliberately not printed to logs.
    Write-Host 'Local media ready on http://127.0.0.1:5174. Run a teacher/student launcher to open a fresh session.'
} else {
    $edge=Get-Command msedge.exe -ErrorAction SilentlyContinue
    $edgePath=if ($edge) {$edge.Source} else {Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe'}
    if (-not (Test-Path -LiteralPath $edgePath)) {throw 'Microsoft Edge not found. Install Edge or open the local session manually.'}
    $profile=Join-Path $stateRoot $(if ($studentMode) {'browser-student'} else {'browser-teacher'})
    # Separate profiles avoid sharing sessionStorage between teacher and student.
    $arguments='--user-data-dir="' + $profile + '" --new-window "' + $url + '"'
    Start-Process -FilePath $edgePath -ArgumentList $arguments -WindowStyle Hidden
    Write-Host 'Opened isolated local media session in Edge.'
}
exit 0

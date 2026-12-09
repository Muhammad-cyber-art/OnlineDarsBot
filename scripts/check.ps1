$ErrorActionPreference = 'Stop'
$env:DJANGO_SECRET_KEY = 'local-verification-key-only'
$env:SQLITE_TEST = '1'
Push-Location "$PSScriptRoot/../backend"
try {
    & ../.venv/Scripts/python.exe manage.py check
    if ($LASTEXITCODE -ne 0) { throw 'Django check failed' }
    & ../.venv/Scripts/python.exe manage.py test users classrooms
    if ($LASTEXITCODE -ne 0) { throw 'Backend tests failed' }
} finally { Pop-Location }
Push-Location "$PSScriptRoot/.."
try {
    $env:PYTHONPATH = 'bot;scripts'
    & .venv/Scripts/python.exe -m unittest discover -s scripts/tests -t scripts/tests
    if ($LASTEXITCODE -ne 0) { throw 'Script and bot tests failed' }
} finally {
    Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    Pop-Location
}
Push-Location "$PSScriptRoot/../frontend"
try {
    & npm.cmd test
    if ($LASTEXITCODE -ne 0) { throw 'Frontend unit tests failed' }
    & npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed' }
} finally { Pop-Location }

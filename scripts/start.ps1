# Windows PowerShell: start AXIOM (API + UI) on http://127.0.0.1:8000
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { $py = 'python' }
& $py scripts/start.py --open @args

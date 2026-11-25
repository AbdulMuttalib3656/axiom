# Windows PowerShell: create .venv and install dependencies, then print the start command.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
python scripts/setup.py @args

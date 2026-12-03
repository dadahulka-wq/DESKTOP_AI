$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
Write-Host "=== DESKTOP AI setup ===" -ForegroundColor Cyan
if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw "Není nalezen Python Launcher. Nainstaluj Python 3.11+ (64-bit)." }
if (-not (Test-Path ".venv")) { py -3 -m venv .venv }
$Python = Join-Path (Get-Location) ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "Nepodařilo se vytvořit virtuální prostředí." }
& $Python -m pip install --upgrade pip
& $Python -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "Instalace knihoven selhala." }
& $Python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Testy selhaly. Aplikace nebude spuštěna." }
& $Python -m desktop_ai

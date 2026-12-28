# Builds win-services-tui.py into a standalone single-file executable using PyInstaller.
# Usage:  powershell -ExecutionPolicy Bypass -File .\build.ps1 [-SkipInstall]
# Output: dist\win-services-tui.exe

param(
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

$Script = "win-services-tui.py"
$Name   = "win-services-tui"

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python was not found on PATH."
}

if (-not $SkipInstall) {
    Write-Host "Installing/upgrading build dependencies (pyinstaller, psutil)..."
    python -m pip install --upgrade pyinstaller psutil
    if ($LASTEXITCODE -ne 0) { throw "pip install failed." }
}

Write-Host "Cleaning previous build output..."
Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue

Write-Host "Compiling $Script ..."
# --onefile   : single standalone exe
# --console   : keep the console window (TUI)
# --uac-admin : embed manifest so Windows prompts for Administrator on launch
python -m PyInstaller `
    --onefile `
    --console `
    --uac-admin `
    --name $Name `
    --specpath build `
    --paths $PSScriptRoot `
    --hidden-import psutil `
    --hidden-import service_sorter `
    --hidden-import service_load `
    --hidden-import service_manager `
    $Script
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

$Exe = Join-Path $PSScriptRoot "dist\$Name.exe"
if (Test-Path $Exe) {
    Write-Host "Build succeeded: $Exe"
} else {
    throw "Build finished but $Exe was not found."
}

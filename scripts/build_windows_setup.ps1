# VisuoPy — Windows Setup (NSIS) Packaging Pipeline
# Requires: Python 3.11+ with pyinstaller, Node.js 20+, Rust + Cargo (MSVC toolchain)

param(
    [switch]$SidecarOnly
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "[1/4] Building Qt-free FastAPI sidecar (visuopy-api-sidecar.exe)..." -ForegroundColor Cyan
pyinstaller --noconfirm scripts/visuopy_api_sidecar.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller sidecar build failed." }

Write-Host "[2/4] Staging sidecar binary for Tauri bundle..." -ForegroundColor Cyan
$ResDir = Join-Path $Root "ui\src-tauri\resources"
New-Item -ItemType Directory -Force -Path $ResDir | Out-Null
Copy-Item -Force (Join-Path $Root "dist\visuopy-api-sidecar.exe") (Join-Path $ResDir "visuopy-api-sidecar.exe")

if ($SidecarOnly) {
    Write-Host "Sidecar build complete: ui\src-tauri\resources\visuopy-api-sidecar.exe" -ForegroundColor Green
    exit 0
}

Write-Host "[3/4] Type-checking and building React workbench..." -ForegroundColor Cyan
npm --prefix ui run typecheck
if ($LASTEXITCODE -ne 0) { throw "UI typecheck failed." }
npm --prefix ui run build
if ($LASTEXITCODE -ne 0) { throw "UI Vite build failed." }

Write-Host "[4/4] Building Tauri v2 Windows NSIS installer..." -ForegroundColor Cyan
npm --prefix ui run tauri build
if ($LASTEXITCODE -ne 0) { throw "Tauri build failed." }

Write-Host "Done! Installer output: ui\src-tauri\target\release\bundle\nsis\" -ForegroundColor Green

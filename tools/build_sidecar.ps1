# Build the Python relay sidecar for the desktop app.
# Output: dist-sidecar/relaycore/relaycore.exe (onedir).

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "Building relay sidecar..." -ForegroundColor Cyan
python -m PyInstaller --noconfirm --clean --distpath dist-sidecar --workpath build-sidecar relaycore.spec

$exe = Join-Path $root "dist-sidecar\relaycore\relaycore.exe"
if (-not (Test-Path $exe)) {
    throw "sidecar build failed: $exe was not produced"
}

$size = [math]::Round((Get-ChildItem (Split-Path $exe) -Recurse -File | Measure-Object Length -Sum).Sum / 1MB, 1)
Write-Host "Built $exe ($size MB)" -ForegroundColor Green

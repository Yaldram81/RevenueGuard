# Simple local-only deployment for RevenueGuard AI v3 (no Docker required).
# Copies immutable outputs/assurance.sqlite into writable runtime/ ONLY if absent,
# preserving case & proposal workflow state across restarts.
param(
    [string]$RuntimeDir = "runtime",
    [string]$HostAddr = "127.0.0.1",
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"

if ($HostAddr -ne "127.0.0.1" -and $HostAddr -ne "localhost") {
    throw "Refusing to bind local demo on non-loopback address '$HostAddr'."
}

New-Item -ItemType Directory -Force -Path $RuntimeDir | Out-Null
$seedDb = Join-Path "outputs" "assurance.sqlite"
$targetDb = Join-Path $RuntimeDir "assurance.sqlite"

if (-not (Test-Path $targetDb)) {
    if (-not (Test-Path $seedDb)) {
        throw "Seed database not found at $seedDb. Run run_pipeline.py first."
    }
    Write-Host "Initializing writable runtime database from immutable seed..."
    Copy-Item -Path $seedDb -Destination $targetDb
    foreach ($f in @("summary.json","control_summary.csv","control_exceptions.csv","daily_kpis.csv","transaction_cube.csv","exception_cube.csv","fraud_metrics.csv","control_verification.csv")) {
        $src = Join-Path "outputs" $f
        if (Test-Path $src) { Copy-Item -Path $src -Destination (Join-Path $RuntimeDir $f) }
    }
    if (Test-Path "outputs\model_lab") {
        Copy-Item -Recurse -Force "outputs\model_lab" (Join-Path $RuntimeDir "model_lab")
    }
} else {
    Write-Host "Preserving existing runtime database at $targetDb across restart."
}

$env:RG_OUTPUT = (Resolve-Path $RuntimeDir).Path
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"

Write-Host "Starting RevenueGuard AI v3 on http://${HostAddr}:${Port} (RG_OUTPUT=$($env:RG_OUTPUT))"
python -m uvicorn serve_v3:app --host $HostAddr --port $Port

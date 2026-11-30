param(
    [string]$BoardId = 'S3-B',
    [ValidateSet('cpu-batch','frame-repeat','frame-permute','frame-reinstall','frame-backlog2')]
    [string]$Mode = 'cpu-batch',
    [string]$IdentityMap = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json',
    [string]$BoardManifest = 'evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json',
    [string]$EvidenceRoot = '',
    [string]$PrivateLogRoot = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/psram-copybench-20261130',
    [string]$Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-0.7.0.bin',
    [string]$BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-0.7.0.json',
    [switch]$PlanOnly
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$python = 'C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe'
$manifestPath = Join-Path $repoRoot $BoardManifest
$EvidenceRoot = if ([string]::IsNullOrWhiteSpace($EvidenceRoot)) {
    "evidence/physical/auxiliary/s3-psram-copybench-20261130-$Mode-v0.7"
} else { $EvidenceRoot }
$imagePath = Join-Path $repoRoot $Image
$buildReceiptPath = Join-Path $repoRoot $BuildReceipt
$evidencePath = Join-Path $repoRoot $EvidenceRoot
$privatePath = Join-Path (Join-Path $PrivateLogRoot $BoardId) $Mode
$flashTool = Join-Path $repoRoot 'specimens/s3-spool/tools/flash_s3_app.py'
$benchTool = Join-Path $repoRoot 'specimens/s3-psram-probe/run_copy_benchmark.py'
$baseline = Join-Path $repoRoot 'specimens/s3-rabbit-hole/artifacts/esp-sdr-iqtel2-quad-psram-0.1.0.bin'
$baselineSha = 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA'
$receipt = Get-Content -Raw -LiteralPath $buildReceiptPath | ConvertFrom-Json
if ($BoardId -ne 'S3-B') { throw 'This bounded run is assigned to enrolled S3-B only' }
if (-not (Test-Path -LiteralPath $IdentityMap) -or -not (Test-Path -LiteralPath $manifestPath)) {
    throw 'Private enrolled identity map and sanitized board manifest are required'
}
if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $imagePath)) {
    throw 'Pinned Python or copy-benchmark image is missing'
}
if ($receipt.artifact -ne [IO.Path]::GetFileName($imagePath) -or $receipt.radio_initialization -ne 'absent' -or
    (Get-FileHash -Algorithm SHA256 -LiteralPath $imagePath).Hash -ne $receipt.sha256) {
    throw 'Copy-benchmark build receipt does not match the radio-disabled image'
}
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $baseline).Hash -ne $baselineSha) {
    throw 'Qualified baseline image hash does not match'
}
if (-not $PlanOnly -and (Test-Path -LiteralPath $evidencePath)) {
    throw "Refusing to overwrite existing evidence directory: $evidencePath"
}
if ($PlanOnly) {
    'Target: enrolled S3-B only; resolve USB serial identity before each app-only flash.'
    "Experiment: radio-off mode $Mode; enrolled S3-B only."
    if ($Mode -eq 'frame-repeat') { 'Two repeated per-frame AHB GDMA full-spool copies, with this handle installed alone.' }
    elseif ($Mode -eq 'frame-permute') { 'Two per-frame copies on one DMA handle; second spool maps source frame i to destination slot (7*i) mod 1098 and samples internal heap.' }
    elseif ($Mode -eq 'frame-reinstall') { 'Two sequential per-frame copies; uninstall and reinstall the no-burst DMA handle between spools.' }
    elseif ($Mode -eq 'frame-backlog2') { 'Four sequential per-frame spools on one no-burst handle with backlog=2; each completion is awaited before the next request.' }
    else { 'Twelve balanced CPU frame-copy versus eight-frame staged AHB GDMA comparisons.' }
    'Physical operations: app-only candidate install, USB-only benchmark, app-only IQTEL2 restore, radio-off verification.'
    'RF commands: none.'
    return
}
New-Item -ItemType Directory -Path $evidencePath | Out-Null
try {
    Copy-Item -LiteralPath $imagePath -Destination (Join-Path $evidencePath 'firmware.bin')
    Copy-Item -LiteralPath $buildReceiptPath -Destination (Join-Path $evidencePath 'build-receipt.json')
    & $python $flashTool --board-id $BoardId --board-manifest $manifestPath --identity-map $IdentityMap `
        --image $imagePath --sha256 $receipt.sha256 --capability-mode copybench `
        --output (Join-Path $evidencePath 'flash-copybench-S3-B.json') `
        --private-log-dir (Join-Path $privatePath 'flash-copybench') *> $null
    if ($LASTEXITCODE -ne 0) { throw 'S3-B copy-benchmark flash or radio-off identity verification failed' }
    & $python $benchTool --board-id $BoardId --identity-map $IdentityMap --image $imagePath `
        --build-receipt $buildReceiptPath --mode $Mode --output (Join-Path $evidencePath 'copy-benchmark.json')
    if ($LASTEXITCODE -ne 0) { throw 'Radio-disabled copy benchmark did not pass host integrity validation' }
} finally {
    $restoreReceipt = Join-Path $evidencePath 'restore-S3-B-baseline.json'
    & $python $flashTool --board-id S3-B --board-manifest $manifestPath --identity-map $IdentityMap `
        --image $baseline --sha256 $baselineSha --capability-mode baseline `
        --output $restoreReceipt --private-log-dir (Join-Path $privatePath 'restore-baseline') *> $null
    if ($LASTEXITCODE -ne 0) {
        throw 'Baseline restoration or radio-off verification failed; keep S3-B isolated for recovery'
    }
    $restored = Get-Content -Raw -LiteralPath $restoreReceipt | ConvertFrom-Json
    if ($restored.result -ne 'PASS' -or -not $restored.post_flash_status_verified) {
        throw 'Baseline restoration completed without positive radio-off verification'
    }
}
Write-Output 'Copy benchmark completed; S3-B restored app-only to the qualified IQTEL2 baseline and verified radio-off.'

param(
    [string]$IdentityMap = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json',
    [string]$BoardManifest = 'evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json',
    [string]$EvidenceRoot = 'evidence/physical/auxiliary/s3-txq-timing-r8-20261130',
    [string]$PrivateLogRoot = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/txq-timing-r8-20261130',
    [switch]$PlanOnly
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$python = 'C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe'
$flashTool = Join-Path $repoRoot 'specimens/s3-spool/tools/flash_s3_app.py'
$captureTool = Join-Path $repoRoot 'specimens/s3-rabbit-hole/tools/run_rx_experiment.py'
$baseline = @{
    label = 'baseline-iqtel2'
    image = 'specimens/s3-rabbit-hole/artifacts/esp-sdr-iqtel2-quad-psram-0.1.0.bin'
    sha = 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA'
}
$profiles = @{
    r6 = @{
        label = 'hybrid-r6-timing-off'
        image = 'specimens/s3-spool/artifacts/esp-sdr-iqs-spool-quad-psram-txq32768-hybrid-r6-0.1.0.bin'
        sha = '27022C8CC87A9B8F18462639F94762FE3B66001CA0EE7CD120D61CB16FBDF256'
        candidate = 'specimens/s3-spool/artifacts/psram-spool-build-receipt-txq32768-hybrid-r6.json'
        patch = 'specimens/s3-rabbit-hole/patches/safe-rx-quad-psram-spool-txq-hybrid-r6.patch'
    }
    r8 = @{
        label = 'hybrid-r8-timing-on'
        image = 'specimens/s3-spool/artifacts/esp-sdr-iqs-spool-quad-psram-txq32768-hybrid-r8-0.1.0.bin'
        sha = '2CDB4F93A133F8EB1922F704F8ADDE3957959526AB5DC3CAFDE19ADAEC1EED42'
        candidate = 'specimens/s3-spool/artifacts/psram-spool-build-receipt-txq32768-hybrid-r8.json'
        patch = 'specimens/s3-rabbit-hole/patches/safe-rx-quad-psram-spool-txq-timing-r8.patch'
    }
}
# Paired crossover ordering: four pairs, with each profile first twice.
$sequence = @('r6', 'r8', 'r8', 'r6', 'r6', 'r8', 'r8', 'r6')
$evidenceRootPath = Join-Path $repoRoot $EvidenceRoot
$manifestPath = Join-Path $repoRoot $BoardManifest
if (-not (Test-Path -LiteralPath $python)) { throw 'Pinned IDF Python is missing' }
if (-not (Test-Path -LiteralPath $manifestPath)) { throw 'S3 board manifest is missing' }
if (-not (Test-Path -LiteralPath $IdentityMap)) { throw 'Private enrolled identity map is missing' }
if ((Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $repoRoot $baseline.image)).Hash -ne $baseline.sha) {
    throw 'Pinned baseline firmware hash does not match'
}
foreach ($profile in $profiles.Values) {
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $repoRoot $profile.image)).Hash -ne $profile.sha) {
        throw "Pinned $($profile.label) firmware hash does not match"
    }
    foreach ($relative in @($profile.candidate, $profile.patch)) {
        if (-not (Test-Path -LiteralPath (Join-Path $repoRoot $relative))) { throw "Missing profile file: $relative" }
    }
}
if (-not $PlanOnly -and (Test-Path -LiteralPath $evidenceRootPath)) {
    throw "Refusing to reuse existing evidence directory: $evidenceRootPath"
}
if ($PlanOnly) {
    for ($i = 0; $i -lt $sequence.Count; $i++) { '{0:D2}: S3-B {1}' -f ($i + 1), $profiles[$sequence[$i]].label }
    'Final action: restore baseline-iqtel2 and verify radio-off status.'
    return
}
New-Item -ItemType Directory -Path $evidenceRootPath -Force | Out-Null
$allTrialsPassed = $false
try {
    for ($i = 0; $i -lt $sequence.Count; $i++) {
        $key = $sequence[$i]
        $profile = $profiles[$key]
        $ordinal = $i + 1
        $trialName = '{0:D2}-{1}' -f $ordinal, $profile.label
        $capturePath = Join-Path $evidenceRootPath $trialName
        $flashReceipt = Join-Path $evidenceRootPath ('flash-S3-B-{0:D2}-{1}.json' -f $ordinal, $key)
        $privateLog = Join-Path $PrivateLogRoot ('{0:D2}-{1}' -f $ordinal, $key)
        & $python $flashTool --board-id S3-B --board-manifest $manifestPath --identity-map $IdentityMap `
            --image (Join-Path $repoRoot $profile.image) --sha256 $profile.sha --capability-mode spool `
            --output $flashReceipt --private-log-dir $privateLog *> $null
        if ($LASTEXITCODE -ne 0) { throw "App-only flash or identity verification failed for $trialName" }
        $flash = Get-Content -Raw -LiteralPath $flashReceipt | ConvertFrom-Json
        if ($flash.result -ne 'PASS' -or -not $flash.post_flash_status_verified) {
            throw "Running firmware verification failed for $trialName"
        }
        & $python $captureTool --board-id S3-B --identity-map $IdentityMap --output-dir $capturePath `
            --iqs-telemetry --require-spool-profile --candidate-receipt (Join-Path $repoRoot $profile.candidate) `
            --firmware-sha256 $profile.sha --source-patch (Join-Path $repoRoot $profile.patch) *> $null
        if ($LASTEXITCODE -ne 0) { throw "Capture or radio-off verification failed for $trialName" }
        $receiptFiles = @(Get-ChildItem -LiteralPath $capturePath -Filter '*-iqs-telemetry-experiment.json' -File)
        if ($receiptFiles.Count -ne 1) { throw "Expected one capture receipt for $trialName, found $($receiptFiles.Count)" }
        $receiptPath = $receiptFiles[0].FullName
        $receipt = Get-Content -Raw -LiteralPath $receiptPath | ConvertFrom-Json
        $stream = $receipt.iqs_stream
        if ($receipt.idle_checks[-1].result -ne 'PASS' -or $stream.idle_verification.result -ne 'PASS') {
            throw "Final SAFEINFO verification failed for $trialName"
        }
        '{0}: {1}; frame drops={2}; queue={3}/{4}; goodput={5:N0} B/s' -f `
            $trialName, $stream.result, $stream.device_report.drops, $stream.transport_telemetry.queue_high_water_bytes, `
            $stream.txq_capacity_bytes, $stream.host_framed_goodput_bytes_per_second
    }
    $allTrialsPassed = $true
} finally {
    $restoreReceipt = Join-Path $evidenceRootPath 'restore-S3-B-baseline.json'
    $restoreLog = Join-Path $PrivateLogRoot 'restore-baseline'
    & $python $flashTool --board-id S3-B --board-manifest $manifestPath --identity-map $IdentityMap `
        --image (Join-Path $repoRoot $baseline.image) --sha256 $baseline.sha --capability-mode baseline `
        --output $restoreReceipt --private-log-dir $restoreLog *> $null
    if ($LASTEXITCODE -ne 0) { throw 'Baseline restore failed; S3-B needs recovery and radio-off verification' }
    $restored = Get-Content -Raw -LiteralPath $restoreReceipt | ConvertFrom-Json
    if ($restored.result -ne 'PASS' -or -not $restored.post_flash_status_verified) {
        throw 'Baseline restore completed without a verified radio-off application'
    }
}
if ($allTrialsPassed) { Write-Output 'Eight receive-only timing comparison captures completed; S3-B baseline restored and verified.' }

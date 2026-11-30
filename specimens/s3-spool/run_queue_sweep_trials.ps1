param(
    [string]$IdentityMap = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json',
    [string]$BoardManifest = 'evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json',
    [string]$EvidenceRoot = 'evidence/physical/auxiliary/s3-txq-sweep-20261130',
    [string]$PrivateLogRoot = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/spool-run-20261130',
    [switch]$PlanOnly
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$python = 'C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe'
$flashTool = Join-Path $repoRoot 'specimens/s3-spool/tools/flash_s3_app.py'
$captureTool = Join-Path $repoRoot 'specimens/s3-rabbit-hole/tools/run_rx_experiment.py'
$internal = @{
    label = 'txq16384-r5'
    image = 'specimens/s3-spool/artifacts/esp-sdr-iqs-spool-quad-psram-txq16384-r5-0.1.0.bin'
    sha = 'DB13D575B9EFCDFBF3C26731C5F5E77564C2D6198EECE43676200021014046BC'
    candidate = 'specimens/s3-spool/artifacts/psram-spool-build-receipt-txq16384-r5.json'
    patch = 'specimens/s3-rabbit-hole/patches/safe-rx-quad-psram-spool-txq-sweep.patch'
}
$hybrid = @{
    label = 'txq32768-hybrid-r6'
    image = 'specimens/s3-spool/artifacts/esp-sdr-iqs-spool-quad-psram-txq32768-hybrid-r6-0.1.0.bin'
    sha = '27022C8CC87A9B8F18462639F94762FE3B66001CA0EE7CD120D61CB16FBDF256'
    candidate = 'specimens/s3-spool/artifacts/psram-spool-build-receipt-txq32768-hybrid-r6.json'
    patch = 'specimens/s3-rabbit-hole/patches/safe-rx-quad-psram-spool-txq-hybrid-r6.patch'
}
$sequence = @(
    @{ profile = $internal; trial = 4 }, @{ profile = $hybrid; trial = 4 },
    @{ profile = $hybrid; trial = 5 }, @{ profile = $internal; trial = 5 },
    @{ profile = $internal; trial = 6 }, @{ profile = $hybrid; trial = 6 },
    @{ profile = $hybrid; trial = 7 }, @{ profile = $internal; trial = 7 },
    @{ profile = $internal; trial = 8 }, @{ profile = $hybrid; trial = 8 },
    @{ profile = $hybrid; trial = 9 }, @{ profile = $internal; trial = 9 },
    @{ profile = $internal; trial = 10 }, @{ profile = $hybrid; trial = 10 }
)
$evidenceRootPath = Join-Path $repoRoot $EvidenceRoot
$manifestPath = Join-Path $repoRoot $BoardManifest
if (-not (Test-Path -LiteralPath $python)) { throw 'Pinned IDF Python is missing' }
if (-not (Test-Path -LiteralPath $manifestPath)) { throw 'Board manifest is missing' }
if (-not (Test-Path -LiteralPath $IdentityMap)) { throw 'Private enrolled identity map is missing' }

foreach ($profile in @($internal, $hybrid)) {
    $imagePath = Join-Path $repoRoot $profile.image
    $candidatePath = Join-Path $repoRoot $profile.candidate
    $patchPath = Join-Path $repoRoot $profile.patch
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $imagePath).Hash -ne $profile.sha) {
        throw "Pinned $($profile.label) firmware hash does not match"
    }
    if (-not (Test-Path -LiteralPath $candidatePath) -or -not (Test-Path -LiteralPath $patchPath)) {
        throw "Pinned $($profile.label) receipt or source patch is missing"
    }
}
foreach ($entry in $sequence) {
    $trialName = 'trial-{0}-{1:D2}' -f $entry.profile.label, $entry.trial
    $capturePath = Join-Path $evidenceRootPath $trialName
    $flashReceipt = Join-Path $evidenceRootPath ('flash-S3-B-{0}-trial{1:D2}.json' -f $entry.profile.label, $entry.trial)
    if ((Test-Path -LiteralPath $capturePath) -or (Test-Path -LiteralPath $flashReceipt)) {
        throw "Refusing to overwrite trial evidence $trialName"
    }
}

if ($PlanOnly) {
    $sequence | ForEach-Object { '{0:D2}: {1} / trial {2:D2}' -f ($sequence.IndexOf($_) + 1), $_.profile.label, $_.trial }
    return
}
New-Item -ItemType Directory -Path $evidenceRootPath -Force | Out-Null
foreach ($entry in $sequence) {
    $profile = $entry.profile
    $trial = $entry.trial
    $trialName = 'trial-{0}-{1:D2}' -f $profile.label, $trial
    $capturePath = Join-Path $evidenceRootPath $trialName
    $flashReceipt = Join-Path $evidenceRootPath ('flash-S3-B-{0}-trial{1:D2}.json' -f $profile.label, $trial)
    $privateLog = Join-Path $PrivateLogRoot ('esptool-{0}-trial{1:D2}' -f $profile.label, $trial)

    & $python $flashTool --board-id S3-B --board-manifest $manifestPath --identity-map $IdentityMap `
        --image (Join-Path $repoRoot $profile.image) --sha256 $profile.sha --capability-mode spool `
        --output $flashReceipt --private-log-dir $privateLog *> $null
    if ($LASTEXITCODE -ne 0) { throw "App-only flash failed for $trialName; stop the sequence" }
    $flash = Get-Content -Raw -LiteralPath $flashReceipt | ConvertFrom-Json
    if ($flash.result -ne 'PASS' -or -not $flash.post_flash_status_verified) {
        throw "Running firmware verification failed for $trialName; stop the sequence"
    }

    & $python $captureTool --board-id S3-B --identity-map $IdentityMap --output-dir $capturePath `
        --iqs-telemetry --require-spool-profile --candidate-receipt (Join-Path $repoRoot $profile.candidate) `
        --firmware-sha256 $profile.sha --source-patch (Join-Path $repoRoot $profile.patch) *> $null
    if ($LASTEXITCODE -ne 0) { throw "Capture or safe-idle verification failed for $trialName; stop the sequence" }
    $receiptPath = Join-Path $capturePath 'com27-iqs-telemetry-experiment.json'
    $receipt = Get-Content -Raw -LiteralPath $receiptPath | ConvertFrom-Json
    $stream = $receipt.iqs_stream
    if ($receipt.idle_checks[-1].result -ne 'PASS' -or $stream.idle_verification.result -ne 'PASS') {
        throw "Final SAFEINFO verification failed for $trialName; stop the sequence"
    }
    '{0}: result={1}, dropped_frames={2}, queue_high_water={3}/{4}, framed_goodput={5:N0} B/s' -f `
        $trialName, $stream.result, $stream.device_report.drops, $stream.transport_telemetry.queue_high_water_bytes, `
        $stream.txq_capacity_bytes, $stream.host_framed_goodput_bytes_per_second
}
Write-Output 'All fourteen supplementary trials completed with final SAFEINFO checks passing.'

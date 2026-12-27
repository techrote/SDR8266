param(
    [ValidateSet('S3-A', 'S3-B')]
    [string]$BoardId = 'S3-B',
    [string]$AttemptName = 'physical-attempt01',
    [ValidateRange(1, 64)]
    [int]$ClockBracketsPerSide = 16,
    [string]$IdentityMap = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json',
    [switch]$ValidateOnly
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$python = 'C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe'
$flashTool = Join-Path $repoRoot 'specimens/s3-spool/tools/flash_s3_app.py'
$captureTool = Join-Path $PSScriptRoot 'tools/run_rx_experiment.py'
$candidate = Join-Path $repoRoot 'specimens/s3-spool/artifacts/esp-sdr-iqs-spool-quad-psram-txq32768-hybrid-r10-0.1.0.bin'
$candidateBuild = Join-Path $repoRoot 'specimens/s3-spool/artifacts/psram-spool-build-receipt-txq32768-hybrid-r10.json'
$sourcePatch = Join-Path $PSScriptRoot 'patches/safe-rx-quad-psram-spool-txq-timing-r10.patch'
$baseline = Join-Path $repoRoot 'specimens/s3-rabbit-hole/artifacts/esp-sdr-iqtel2-quad-psram-0.1.0.bin'
$baselineSha = 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA'
$baselineManifest = Join-Path $repoRoot 'evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json'
$attemptRoot = Join-Path $repoRoot "evidence/physical/auxiliary/s3-target-clock-brackets-20261205/$BoardId/$AttemptName"
$startedUtc = (Get-Date).ToUniversalTime().ToString('o')

foreach ($path in @($python, $flashTool, $captureTool, $candidate, $candidateBuild,
                    $sourcePatch, $baseline, $baselineManifest, $IdentityMap)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Required input is missing: $path" }
}
if ($AttemptName -notmatch '^physical-attempt[0-9]{2}$') { throw 'AttemptName must match physical-attemptNN' }
if (-not $ValidateOnly -and (Test-Path -LiteralPath $attemptRoot)) { throw "Refusing to overwrite attempt directory: $attemptRoot" }

$manifest = Get-Content -LiteralPath $baselineManifest -Raw | ConvertFrom-Json
$manifestBoards = @($manifest.boards | Where-Object { $_.board_id -eq $BoardId })
if ($manifestBoards.Count -ne 1) { throw "Board $BoardId is not uniquely present in the enrolled manifest" }
$expectedPort = [string]$manifestBoards[0].port
$build = Get-Content -LiteralPath $candidateBuild -Raw | ConvertFrom-Json
$candidateSha = (Get-FileHash -LiteralPath $candidate -Algorithm SHA256).Hash.ToUpperInvariant()
$candidateBuildSha = (Get-FileHash -LiteralPath $candidateBuild -Algorithm SHA256).Hash.ToUpperInvariant()
$utf8 = [System.Text.UTF8Encoding]::new($false)
$patchBytes = $utf8.GetBytes(([System.IO.File]::ReadAllText($sourcePatch)).Replace("`r`n", "`n"))
$sourcePatchSha = [Convert]::ToHexString([System.Security.Cryptography.SHA256]::HashData($patchBytes))
if ($build.schema -ne 's3-psram-spool-build/5' -or $build.target_clock_bracket -ne $true -or
    $build.iqs_epoch_telemetry -ne $true -or $build.upstream_commit -ne '3ab3b65bb62f2d9427ee33c2c3b627427e729294' -or
    $build.esp_dsp_commit -ne 'a53a0756833c045311ea1d79a2badf495cdfde4c' -or
    $build.idf_commit -ne 'b774170ff46c393eeb5e495ea37936038d3f4f4f' -or
    $build.txq_capacity_bytes -ne 32768 -or (($build.txq_segment_memory -join ',') -ne 'internal,psram') -or
    $build.source_patch_sha256_lf -ne $sourcePatchSha -or $build.psram_mode -ne 'quad' -or $build.psram_mhz -ne 40 -or
    $build.bytes -ne (Get-Item -LiteralPath $candidate).Length -or $build.sha256 -ne $candidateSha -or
    $build.physical_execution -ne 'NOT-RUN') {
    throw 'r10 image differs from its pinned, not-yet-run build receipt'
}
if ((Get-FileHash -LiteralPath $baseline -Algorithm SHA256).Hash.ToUpperInvariant() -ne $baselineSha) {
    throw 'Radio-off IQTEL2 restore image hash differs from the enrolled baseline'
}

if ($ValidateOnly) {
    [pscustomobject]@{
        result = 'VALIDATE_ONLY'
        board = $BoardId
        port = "$expectedPort (enrolled mapping checked at run time)"
        candidate_sha256 = $candidateSha
        candidate_bytes = (Get-Item -LiteralPath $candidate).Length
        candidate_build_receipt_sha256 = $candidateBuildSha
        source_patch = (Split-Path -Leaf $sourcePatch)
        baseline_sha256 = $baselineSha
        clock_brackets_per_side = $ClockBracketsPerSide
        target_attempt = $attemptRoot
        physical_transmission = 'NOT-RUN'
    } | ConvertTo-Json -Depth 4
    exit 0
}

New-Item -ItemType Directory -Path $attemptRoot | Out-Null
$preflightPath = Join-Path $attemptRoot "preflight-$BoardId.json"
$installPath = Join-Path $attemptRoot "candidate-install-$BoardId.json"
$restorePath = Join-Path $attemptRoot "restore-$BoardId.json"
$finalPath = Join-Path $attemptRoot "final-preflight-$BoardId.json"
$captureDir = Join-Path $attemptRoot 'capture'
$privateLogs = "C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/clock-brackets-$BoardId-$AttemptName"
$candidateAttempted = $false
$errorText = $null
$restoreError = $null
$preflightPass = $false
$installPass = $false
$capturePass = $false
$clockCorrelationPass = $false
$restorePass = $false
$finalPass = $false

function Invoke-FlashTool([string[]]$ToolArgs) {
    & $python $flashTool @ToolArgs
    if ($LASTEXITCODE -ne 0) { throw "S3 app-only flash helper failed with exit code $LASTEXITCODE" }
}

try {
    Invoke-FlashTool @('--board-id', $BoardId, '--board-manifest', $baselineManifest,
        '--identity-map', $IdentityMap, '--image', $baseline, '--sha256', $baselineSha,
        '--capability-mode', 'baseline', '--require-current-capability-mode', 'baseline',
        '--preflight-only', '--output', $preflightPath, '--private-log-dir', $privateLogs)
    $row = Get-Content -LiteralPath $preflightPath -Raw | ConvertFrom-Json
    if ($row.result -ne 'PASS_PREFLIGHT' -or $row.board_id -ne $BoardId -or
        $row.port -ne $expectedPort -or $row.pre_flash_status_verified -ne $true) {
        throw "$expectedPort failed its enrolled $BoardId radio-off baseline preflight; no candidate was written"
    }
    $preflightPass = $true

    $candidateAttempted = $true
    Invoke-FlashTool @('--board-id', $BoardId, '--board-manifest', $baselineManifest,
        '--identity-map', $IdentityMap, '--image', $candidate, '--sha256', $candidateSha,
        '--capability-mode', 'spool', '--require-current-capability-mode', 'baseline',
        '--output', $installPath, '--private-log-dir', $privateLogs)
    $row = Get-Content -LiteralPath $installPath -Raw | ConvertFrom-Json
    if ($row.result -ne 'PASS' -or $row.board_id -ne $BoardId -or $row.port -ne $expectedPort -or
        $row.image_sha256 -ne $candidateSha -or $row.app_offset -ne '0x10000' -or
        $row.app_write_verified -ne $true -or $row.post_flash_status_verified -ne $true -or
        $row.bootloader_partition_nvs_otp_writes -ne $false) {
        throw "Candidate app-only installation did not fully verify on $BoardId/$expectedPort"
    }
    $installPass = $true

    & $python $captureTool --board-id $BoardId --identity-map $IdentityMap `
        --output-dir $captureDir --iqs-telemetry --require-spool-profile `
        --candidate-receipt $candidateBuild --firmware-sha256 $candidateSha `
        --source-patch $sourcePatch --clock-brackets-per-side $ClockBracketsPerSide
    if ($LASTEXITCODE -ne 0) { throw "r10 source-off IQS capture runner failed with exit code $LASTEXITCODE" }
    $captureReceiptPath = Join-Path $captureDir "$($expectedPort.ToLower())-iqs-telemetry-experiment.json"
    $captureReceipt = Get-Content -LiteralPath $captureReceiptPath -Raw | ConvertFrom-Json
    if ($captureReceipt.iqs_stream.result -ne 'PASS') { throw 'IQS1 frame or IQTEL4 capture validation did not pass' }
    $clockResult = [string]$captureReceipt.iqs_stream.target_clock_correlation.result
    if ($clockResult -ne 'PASS') { throw "Target clock correlation disposition is $clockResult" }
    $capturePass = $true
    $clockCorrelationPass = $true
}
catch {
    $errorText = $_.Exception.Message
    Write-Warning "$BoardId target clock capture stopped: $errorText"
}
finally {
    if ($candidateAttempted) {
        try {
            Invoke-FlashTool @('--board-id', $BoardId, '--board-manifest', $baselineManifest,
                '--identity-map', $IdentityMap, '--image', $baseline, '--sha256', $baselineSha,
                '--capability-mode', 'baseline', '--output', $restorePath,
                '--private-log-dir', $privateLogs)
            $row = Get-Content -LiteralPath $restorePath -Raw | ConvertFrom-Json
            if ($row.result -ne 'PASS' -or $row.board_id -ne $BoardId -or $row.port -ne $expectedPort -or
                $row.image_sha256 -ne $baselineSha -or $row.app_offset -ne '0x10000' -or
                $row.app_write_verified -ne $true) { throw 'Baseline app-only restore did not verify' }
            $restorePass = $true

            Invoke-FlashTool @('--board-id', $BoardId, '--board-manifest', $baselineManifest,
                '--identity-map', $IdentityMap, '--image', $baseline, '--sha256', $baselineSha,
                '--capability-mode', 'baseline', '--require-current-capability-mode', 'baseline',
                '--preflight-only', '--output', $finalPath, '--private-log-dir', $privateLogs)
            $row = Get-Content -LiteralPath $finalPath -Raw | ConvertFrom-Json
            if ($row.result -ne 'PASS_PREFLIGHT' -or $row.board_id -ne $BoardId -or
                $row.port -ne $expectedPort -or $row.pre_flash_status_verified -ne $true) {
                throw "Final radio-off baseline preflight did not verify on $BoardId/$expectedPort"
            }
            $finalPass = $true
        }
        catch { $restoreError = $_.Exception.Message; Write-Warning "$BoardId baseline restore needs attention: $restoreError" }
    }
}

$result = if ($preflightPass -and $installPass -and $capturePass -and $clockCorrelationPass -and
    $restorePass -and $finalPass -and -not $errorText -and -not $restoreError) { 'PASS' } else { 'FAIL' }
$receipt = [ordered]@{
    schema = 's3-target-clock-bracket-physical-attempt/1'
    result = $result
    started_utc = $startedUtc
    finished_utc = (Get-Date).ToUniversalTime().ToString('o')
    board_id = $BoardId
    port = $expectedPort
    clock_brackets_per_side = $ClockBracketsPerSide
    candidate_image_sha256 = $candidateSha
    candidate_build_receipt_sha256 = $candidateBuildSha
    baseline_image_sha256 = $baselineSha
    source_transmitter = 'NOT-RUN'
    physical_transmission = 'NOT-RUN; bounded receiver-only source-off capture'
    preflight_pass = $preflightPass
    candidate_install_pass = $installPass
    capture_pass = $capturePass
    clock_correlation_pass = $clockCorrelationPass
    restore_pass = $restorePass
    final_preflight_pass = $finalPass
    failure = $errorText
    restore_failure = $restoreError
    evidence_files = [ordered]@{
        preflight = "preflight-$BoardId.json"
        candidate_install = "candidate-install-$BoardId.json"
        capture_directory = 'capture/'
        restore = "restore-$BoardId.json"
        final_preflight = "final-preflight-$BoardId.json"
    }
}
$receiptPath = Join-Path $attemptRoot 'physical-receipt.json'
$receipt | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $receiptPath -Encoding UTF8

if ($result -ne 'PASS') { throw "Physical target clock attempt did not fully pass. Receipts: $attemptRoot" }
Write-Host "PASS: bounded source-off receive and target/host clock brackets on $BoardId/$expectedPort; baseline restored. Evidence: $attemptRoot"

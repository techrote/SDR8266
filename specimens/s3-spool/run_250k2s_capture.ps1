param(
    [ValidateSet('S3-A', 'S3-B')]
    [string]$BoardId = 'S3-B',
    [string]$AttemptName = 'physical-attempt01',
    [string]$IdentityMap = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json',
    [switch]$ValidateOnly
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$python = 'C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe'
$flashTool = Join-Path $repoRoot 'specimens/s3-spool/tools/flash_s3_app.py'
$captureTool = Join-Path $repoRoot 'specimens/s3-spool/tools/run_s3_spool.py'
$analyzer = Join-Path $repoRoot 'specimens/s3-spool/analyze_finite_capture.py'
$candidate = Join-Path $repoRoot 'specimens/s3-spool/artifacts/esp-sdr-iqs-spool-quad-psram-250k2s-0.1.0.bin'
$candidateBuild = Join-Path $repoRoot 'specimens/s3-spool/artifacts/psram-spool-build-receipt-250k2s.json'
$baseline = Join-Path $repoRoot 'specimens/s3-rabbit-hole/artifacts/esp-sdr-iqtel2-quad-psram-0.1.0.bin'
$baselineSha = 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA'
$baselineManifest = Join-Path $repoRoot 'evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json'
$attemptRoot = Join-Path $repoRoot "evidence/physical/auxiliary/s3-spool-250k2s-20261205/$BoardId/$AttemptName"
$startedUtc = (Get-Date).ToUniversalTime().ToString('o')
$manifest = Get-Content -LiteralPath $baselineManifest -Raw | ConvertFrom-Json
$manifestBoards = @($manifest.boards | Where-Object { $_.board_id -eq $BoardId })
if ($manifestBoards.Count -ne 1) { throw "Board $BoardId is not uniquely present in the enrolled manifest" }
$expectedPort = [string]$manifestBoards[0].port

foreach ($path in @($python, $flashTool, $captureTool, $analyzer, $candidate, $candidateBuild,
                    $baseline, $baselineManifest, $IdentityMap)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Required input is missing: $path" }
}
if ($AttemptName -notmatch '^physical-attempt[0-9]{2}$') { throw 'AttemptName must match physical-attemptNN' }
if (Test-Path -LiteralPath $attemptRoot) { throw "Refusing to overwrite attempt directory: $attemptRoot" }

$build = Get-Content -LiteralPath $candidateBuild -Raw | ConvertFrom-Json
$candidateSha = (Get-FileHash -LiteralPath $candidate -Algorithm SHA256).Hash.ToUpperInvariant()
$candidateBuildSha = (Get-FileHash -LiteralPath $candidateBuild -Algorithm SHA256).Hash.ToUpperInvariant()
if ($build.schema -ne 's3-psram-spool-build/1' -or $build.capture_profile -ne '250k-2s' -or
    $build.upstream_commit -ne '3ab3b65bb62f2d9427ee33c2c3b627427e729294' -or
    $build.idf_commit -ne 'b774170ff46c393eeb5e495ea37936038d3f4f4f' -or
    $build.psram_mode -ne 'quad' -or $build.psram_mhz -ne 40 -or
    $build.bytes -ne (Get-Item -LiteralPath $candidate).Length -or $build.sha256 -ne $candidateSha -or
    $build.physical_execution -ne 'NOT-RUN') {
    throw '250k/2s image differs from its pinned, not-yet-run build receipt'
}
if ((Get-FileHash -LiteralPath $baseline -Algorithm SHA256).Hash.ToUpperInvariant() -ne $baselineSha) {
    throw 'Radio-off IQTEL2 restore image hash differs from the enrolled baseline'
}

if ($ValidateOnly) {
    [pscustomobject]@{
        result = 'VALIDATE_ONLY'
        board = $BoardId
        port = "$expectedPort (enrolled mapping checked at run time)"
        capture_profile = $build.capture_profile
        candidate_sha256 = $candidateSha
        candidate_bytes = (Get-Item -LiteralPath $candidate).Length
        candidate_build_receipt_sha256 = $candidateBuildSha
        baseline_sha256 = $baselineSha
        target_attempt = $attemptRoot
        physical_transmission = 'NOT-RUN'
    } | ConvertTo-Json -Depth 4
    exit 0
}

New-Item -ItemType Directory -Path $attemptRoot | Out-Null
$candidateBuildCopy = Join-Path $attemptRoot 'candidate-build-250k2s.json'
Copy-Item -LiteralPath $candidateBuild -Destination $candidateBuildCopy
$preflightPath = Join-Path $attemptRoot "preflight-$BoardId.json"
$installPath = Join-Path $attemptRoot "candidate-install-$BoardId.json"
$restorePath = Join-Path $attemptRoot "restore-$BoardId.json"
$finalPath = Join-Path $attemptRoot "final-preflight-$BoardId.json"
$captureDir = Join-Path $attemptRoot 'capture'
$privateLogs = "C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/s3-spool-250k2s-$BoardId-$AttemptName"
$candidateAttempted = $false
$errorText = $null
$restoreError = $null
$preflightPass = $false
$installPass = $false
$capturePass = $false
$restorePass = $false
$finalPass = $false

function Invoke-FlashTool([string[]]$ToolArgs) {
    & $python $flashTool @ToolArgs
    if ($LASTEXITCODE -ne 0) { throw "S3 app-only flash helper failed with exit code $LASTEXITCODE" }
}

try {
    # Verify the selected enrolled board is still on the known radio-off baseline.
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

    & $python $captureTool --board-id $BoardId --board-manifest $baselineManifest `
        --identity-map $IdentityMap --candidate-receipt $candidateBuild `
        --capture-profile 250k-2s --output-dir $captureDir
    if ($LASTEXITCODE -ne 0) { throw "250k/2s capture runner failed with exit code $LASTEXITCODE" }
    $captureRow = Get-Content -LiteralPath (Join-Path $captureDir 'receipt.json') -Raw | ConvertFrom-Json
    if ($captureRow.result -ne 'PASS' -or $captureRow.board_id -ne $BoardId -or
        $captureRow.capture_profile -ne '250k-2s') { throw '250k/2s capture did not pass its parser and radio-off checks' }
    $capturePass = $true
}
catch {
    $errorText = $_.Exception.Message
    Write-Warning "$BoardId physical attempt stopped: $errorText"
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

$result = if ($preflightPass -and $installPass -and $capturePass -and $restorePass -and $finalPass -and -not $errorText -and -not $restoreError) { 'PASS' } else { 'FAIL' }
$receipt = [ordered]@{
    schema = 's3-spool-finite-physical-attempt/1'
    result = $result
    started_utc = $startedUtc
    finished_utc = (Get-Date).ToUniversalTime().ToString('o')
    board_id = $BoardId
    port = $expectedPort
    capture_profile = '250k-2s'
    source_transmitter = 'NOT-RUN'
    radio_transmission = 'NOT-RUN; no TX commands issued'
    candidate_image_sha256 = $candidateSha
    candidate_build_receipt_sha256 = $candidateBuildSha
    baseline_image_sha256 = $baselineSha
    preflight_pass = $preflightPass
    candidate_install_pass = $installPass
    capture_pass = $capturePass
    restore_pass = $restorePass
    final_preflight_pass = $finalPass
    failure = $errorText
    restore_failure = $restoreError
    evidence_files = [ordered]@{
        candidate_build = 'candidate-build-250k2s.json'
        preflight = "preflight-$BoardId.json"
        candidate_install = "candidate-install-$BoardId.json"
        restore = "restore-$BoardId.json"
        final_preflight = "final-preflight-$BoardId.json"
    }
}
$receiptPath = Join-Path $attemptRoot 'physical-receipt.json'
$receipt | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $receiptPath -Encoding UTF8

if ($result -ne 'PASS') { throw "Physical attempt did not fully pass. Receipts: $attemptRoot" }
& $python $analyzer --attempt-dir $attemptRoot
if ($LASTEXITCODE -ne 0) { throw "Finite-capture analyzer failed with exit code $LASTEXITCODE" }
Write-Host "PASS: one finite source-off 250k/2s capture on $BoardId/$expectedPort; baseline restored. Evidence: $attemptRoot"

param(
    [string]$AttemptName = 'physical-attempt01',
    [string]$IdentityMap = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json',
    [switch]$ValidateOnly
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$python = 'C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe'
$flashTool = Join-Path $repoRoot 'specimens/s3-spool/tools/flash_s3_app.py'
$pairTool = Join-Path $repoRoot 'specimens/s3-spool/tools/run_s3_spool_pair.py'
$analyzer = Join-Path $repoRoot 'specimens/s3-spool/analyze_paired_replication.py'
$candidate = Join-Path $repoRoot 'specimens/s3-spool/artifacts/esp-sdr-iqs-spool-quad-psram-0.1.0.bin'
$candidateBuild = Join-Path $repoRoot 'specimens/s3-spool/artifacts/psram-spool-build-receipt-as-flashed-20261130.json'
$candidateReproduction = Join-Path $repoRoot 'specimens/s3-spool/artifacts/psram-spool-build-receipt.json'
$candidateSourcePatch = Join-Path $repoRoot 'specimens/s3-rabbit-hole/patches/safe-rx-quad-psram-spool-adaptation.patch'
$baseline = Join-Path $repoRoot 'specimens/s3-rabbit-hole/artifacts/esp-sdr-iqtel2-quad-psram-0.1.0.bin'
$baselineSha = 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA'
$baselineManifest = Join-Path $repoRoot 'evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json'
$campaignParent = Join-Path $repoRoot 'evidence/physical/auxiliary/s3-spool-simultaneous-baseline-20261205'
$campaignRoot = Join-Path $campaignParent $AttemptName
$stagingRoot = "$campaignRoot.control"
$boards = @('S3-A', 'S3-B')
$attempted = @{ 'S3-A' = $false; 'S3-B' = $false }
$restoreFailures = [System.Collections.Generic.List[string]]::new()
$campaignError = $null

foreach ($path in @($python, $flashTool, $pairTool, $analyzer, $candidate, $candidateBuild,
                    $candidateReproduction, $candidateSourcePatch, $baseline,
                    $baselineManifest, $IdentityMap)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Required input is missing: $path" }
}
if ($AttemptName -notmatch '^physical-attempt[0-9]{2}$') { throw 'AttemptName must match physical-attemptNN' }
$build = Get-Content -LiteralPath $candidateBuild -Raw | ConvertFrom-Json
$reproduction = Get-Content -LiteralPath $candidateReproduction -Raw | ConvertFrom-Json
$candidateSha = (Get-FileHash -LiteralPath $candidate -Algorithm SHA256).Hash.ToUpperInvariant()
$sourcePatchSha = (Get-FileHash -LiteralPath $candidateSourcePatch -Algorithm SHA256).Hash.ToUpperInvariant()
if ($build.schema -ne 's3-psram-spool-build/1' -or
    $build.upstream_commit -ne '3ab3b65bb62f2d9427ee33c2c3b627427e729294' -or
    $build.idf_commit -ne 'b774170ff46c393eeb5e495ea37936038d3f4f4f' -or
    $build.psram_mode -ne 'quad' -or $build.psram_mhz -ne 40 -or
    $build.bytes -ne (Get-Item -LiteralPath $candidate).Length -or
    $build.sha256 -ne $candidateSha) { throw 'Spool image differs from the pinned build receipt' }
if ($reproduction.schema -ne $build.schema -or $reproduction.upstream_commit -ne $build.upstream_commit -or
    $reproduction.idf_commit -ne $build.idf_commit -or $reproduction.psram_mode -ne $build.psram_mode -or
    $reproduction.psram_mhz -ne $build.psram_mhz -or $reproduction.bytes -ne $build.bytes -or
    $reproduction.sha256 -ne $candidateSha -or $reproduction.source_patch_sha256_lf -ne $sourcePatchSha) {
    throw 'Reproducible build receipt or source patch differs from the tested spool image'
}
if ((Get-FileHash -LiteralPath $baseline -Algorithm SHA256).Hash.ToUpperInvariant() -ne $baselineSha) {
    throw 'Radio-off IQTEL2 restore image hash differs from the enrolled baseline'
}
if ((Test-Path -LiteralPath $campaignRoot) -or (Test-Path -LiteralPath $stagingRoot)) {
    throw 'Refusing to overwrite an existing attempt directory'
}
if ($ValidateOnly) {
    [pscustomobject]@{
        result = 'VALIDATE_ONLY'
        boards = $boards
        source_transmitter = 'NOT-RUN'
        candidate_sha256 = $candidateSha
        candidate_bytes = (Get-Item -LiteralPath $candidate).Length
        restore_sha256 = $baselineSha
        target_campaign = $campaignRoot
    } | ConvertTo-Json -Depth 4
    exit 0
}

New-Item -ItemType Directory -Path $campaignParent -Force | Out-Null
New-Item -ItemType Directory -Path $stagingRoot | Out-Null
Copy-Item -LiteralPath $candidateBuild -Destination (Join-Path $stagingRoot 'candidate-build-as-flashed.json')
Copy-Item -LiteralPath $candidateReproduction -Destination (Join-Path $stagingRoot 'candidate-build-reproduction.json')

function Invoke-FlashTool([string[]]$ToolArgs) {
    & $python $flashTool @ToolArgs
    if ($LASTEXITCODE -ne 0) { throw "S3 app-only flash helper failed with exit code $LASTEXITCODE" }
}

try {
    # Both enrolled boards must be radio-off baseline apps before either write.
    foreach ($board in $boards) {
        $preflight = Join-Path $stagingRoot "preflight-$board.json"
        Invoke-FlashTool @('--board-id', $board, '--board-manifest', $baselineManifest,
            '--identity-map', $IdentityMap, '--image', $baseline, '--sha256', $baselineSha,
            '--capability-mode', 'baseline', '--require-current-capability-mode', 'baseline',
            '--preflight-only', '--output', $preflight)
        $row = Get-Content -LiteralPath $preflight -Raw | ConvertFrom-Json
        if ($row.result -ne 'PASS_PREFLIGHT' -or $row.board_id -ne $board -or
            $row.pre_flash_status_verified -ne $true) { throw "Radio-off baseline preflight failed for $board" }
    }

    # Install the candidate on both boards before releasing either capture.
    foreach ($board in $boards) {
        $boardDir = Join-Path $stagingRoot $board
        New-Item -ItemType Directory -Path $boardDir | Out-Null
        $privateLogs = "C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/s3-spool-simultaneous-$AttemptName-$board"
        $flashReceipt = Join-Path $boardDir "candidate-flash-$board.json"
        $attempted[$board] = $true
        Invoke-FlashTool @('--board-id', $board, '--board-manifest', $baselineManifest,
            '--identity-map', $IdentityMap, '--image', $candidate, '--sha256', $candidateSha,
            '--capability-mode', 'spool', '--require-current-capability-mode', 'baseline',
            '--output', $flashReceipt, '--private-log-dir', $privateLogs)
        $row = Get-Content -LiteralPath $flashReceipt -Raw | ConvertFrom-Json
        if ($row.result -ne 'PASS' -or $row.board_id -ne $board -or
            $row.app_write_verified -ne $true -or $row.post_flash_status_verified -ne $true) {
            throw "Spool image installation verification failed on $board"
        }
    }

    & $python $pairTool --board-manifest $baselineManifest --identity-map $IdentityMap `
        --candidate-receipt $candidateBuild --output-dir $campaignRoot
    if ($LASTEXITCODE -ne 0) { throw "Concurrent receive capture runner returned $LASTEXITCODE" }
}
catch {
    $campaignError = $_.Exception.Message
}
finally {
    foreach ($board in $boards) {
        if (-not $attempted[$board]) { continue }
        $boardDir = Join-Path $stagingRoot $board
        if (-not (Test-Path -LiteralPath $boardDir)) { New-Item -ItemType Directory -Path $boardDir | Out-Null }
        $privateLogs = "C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/s3-spool-simultaneous-$AttemptName-$board"
        try {
            $restore = Join-Path $boardDir "restore-$board.json"
            Invoke-FlashTool @('--board-id', $board, '--board-manifest', $baselineManifest,
                '--identity-map', $IdentityMap, '--image', $baseline, '--sha256', $baselineSha,
                '--capability-mode', 'baseline', '--output', $restore,
                '--private-log-dir', $privateLogs)
            $restoreRow = Get-Content -LiteralPath $restore -Raw | ConvertFrom-Json
            if ($restoreRow.result -ne 'PASS' -or $restoreRow.board_id -ne $board -or
                $restoreRow.app_write_verified -ne $true) { throw "Baseline app restore failed for $board" }

            $final = Join-Path $boardDir "final-preflight-$board.json"
            Invoke-FlashTool @('--board-id', $board, '--board-manifest', $baselineManifest,
                '--identity-map', $IdentityMap, '--image', $baseline, '--sha256', $baselineSha,
                '--capability-mode', 'baseline', '--require-current-capability-mode', 'baseline',
                '--preflight-only', '--output', $final, '--private-log-dir', $privateLogs)
            $finalRow = Get-Content -LiteralPath $final -Raw | ConvertFrom-Json
            if ($finalRow.result -ne 'PASS_PREFLIGHT' -or $finalRow.board_id -ne $board -or
                $finalRow.pre_flash_status_verified -ne $true) { throw "Final radio-off preflight failed for $board" }
        }
        catch { $restoreFailures.Add("${board}: $($_.Exception.Message)") }
    }

    if (-not (Test-Path -LiteralPath $campaignRoot)) { New-Item -ItemType Directory -Path $campaignRoot | Out-Null }
    foreach ($file in Get-ChildItem -LiteralPath $stagingRoot -File) {
        Copy-Item -LiteralPath $file.FullName -Destination (Join-Path $campaignRoot $file.Name)
    }
    foreach ($board in $boards) {
        $sourceDir = Join-Path $stagingRoot $board
        if (Test-Path -LiteralPath $sourceDir) {
            $targetDir = Join-Path $campaignRoot $board
            New-Item -ItemType Directory -Path $targetDir -Force | Out-Null
            Copy-Item -Path (Join-Path $sourceDir '*') -Destination $targetDir -Recurse -Force
        }
    }
    if ($campaignError) { Set-Content -LiteralPath (Join-Path $campaignRoot 'campaign-error.txt') -Value $campaignError -Encoding UTF8 }
    if ($restoreFailures.Count -gt 0) {
        Set-Content -LiteralPath (Join-Path $campaignRoot 'restore-errors.txt') -Value ($restoreFailures -join "`n") -Encoding UTF8
    }
}

if ($restoreFailures.Count -gt 0) { throw "Baseline restoration needs attention: $($restoreFailures -join '; ')" }
if ($campaignError) { throw "Campaign stopped after preserving receipts and restoring attempted boards: $campaignError" }

& $python $analyzer $campaignRoot
if ($LASTEXITCODE -ne 0) { throw "Concurrent spool capture analyzer returned $LASTEXITCODE" }
$pairReceipt = Get-Content -LiteralPath (Join-Path $campaignRoot 'pair-receipt.json') -Raw | ConvertFrom-Json
if ($pairReceipt.result -ne 'PASS') { throw "Capture pair did not meet the overlap requirement: $($pairReceipt.result)" }
Write-Host "PASS: simultaneous source-off spool capture; both boards restored radio-off. Evidence: $campaignRoot"

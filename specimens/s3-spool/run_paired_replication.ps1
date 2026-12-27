param(
    [string[]]$Boards = @('S3-A', 'S3-B'),
    [string]$AttemptName = 'physical-attempt01',
    [string]$IdentityMap = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json',
    [switch]$ValidateOnly
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$python = 'C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe'
$flashTool = Join-Path $repoRoot 'specimens/s3-spool/tools/flash_s3_app.py'
$captureTool = Join-Path $repoRoot 'specimens/s3-spool/tools/run_s3_spool.py'
$candidate = Join-Path $repoRoot 'specimens/s3-spool/artifacts/esp-sdr-iqs-spool-quad-psram-0.1.0.bin'
$candidateBuild = Join-Path $repoRoot 'specimens/s3-spool/artifacts/psram-spool-build-receipt-as-flashed-20261130.json'
$candidateReproduction = Join-Path $repoRoot 'specimens/s3-spool/artifacts/psram-spool-build-receipt.json'
$candidateSourcePatch = Join-Path $repoRoot 'specimens/s3-rabbit-hole/patches/safe-rx-quad-psram-spool-adaptation.patch'
$baseline = Join-Path $repoRoot 'specimens/s3-rabbit-hole/artifacts/esp-sdr-iqtel2-quad-psram-0.1.0.bin'
$baselineSha = 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA'
$baselineManifest = Join-Path $repoRoot 'evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json'
$campaignRoot = Join-Path $repoRoot "evidence/physical/auxiliary/s3-spool-paired-replication-20261205/$AttemptName"

foreach ($path in @($python, $flashTool, $captureTool, $candidate, $candidateBuild, $candidateReproduction, $candidateSourcePatch, $baseline, $baselineManifest, $IdentityMap)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Required replication input is missing: $path" }
}
if ($AttemptName -notmatch '^physical-attempt[0-9]{2}$') { throw 'AttemptName must match physical-attemptNN' }
if ($Boards.Count -eq 0 -or ($Boards | Where-Object { $_ -notin @('S3-A', 'S3-B') })) {
    throw 'Only enrolled S3-A/S3-B identities can be selected'
}
if (($Boards | Select-Object -Unique).Count -ne $Boards.Count) { throw 'Board IDs must be unique' }

$build = Get-Content -LiteralPath $candidateBuild -Raw | ConvertFrom-Json
$reproduction = Get-Content -LiteralPath $candidateReproduction -Raw | ConvertFrom-Json
$candidateSha = (Get-FileHash -LiteralPath $candidate -Algorithm SHA256).Hash.ToUpperInvariant()
$sourcePatchSha = (Get-FileHash -LiteralPath $candidateSourcePatch -Algorithm SHA256).Hash.ToUpperInvariant()
if ($build.schema -ne 's3-psram-spool-build/1' -or
    $build.upstream_commit -ne '3ab3b65bb62f2d9427ee33c2c3b627427e729294' -or
    $build.idf_commit -ne 'b774170ff46c393eeb5e495ea37936038d3f4f4f' -or
    $build.psram_mode -ne 'quad' -or $build.psram_mhz -ne 40 -or
    $build.bytes -ne (Get-Item -LiteralPath $candidate).Length -or
    $build.sha256 -ne $candidateSha) {
    throw 'Spool candidate differs from the pinned as-flashed build receipt'
}
if ($reproduction.schema -ne $build.schema -or
    $reproduction.upstream_commit -ne $build.upstream_commit -or
    $reproduction.idf_commit -ne $build.idf_commit -or
    $reproduction.psram_mode -ne $build.psram_mode -or
    $reproduction.psram_mhz -ne $build.psram_mhz -or
    $reproduction.bytes -ne $build.bytes -or $reproduction.sha256 -ne $candidateSha -or
    $reproduction.source_patch_sha256_lf -ne $sourcePatchSha) {
    throw 'Reproducible build receipt or source patch differs from the physically tested image'
}
if ((Get-FileHash -LiteralPath $baseline -Algorithm SHA256).Hash.ToUpperInvariant() -ne $baselineSha) {
    throw 'Qualified IQTEL2 radio-off restoration image identity does not match'
}

if ($ValidateOnly) {
    [pscustomobject]@{
        result = 'VALIDATE_ONLY'
        candidate_sha256 = $candidateSha
        candidate_bytes = (Get-Item -LiteralPath $candidate).Length
        reproduction_receipt_sha256 = (Get-FileHash -LiteralPath $candidateReproduction -Algorithm SHA256).Hash.ToUpperInvariant()
        source_patch_sha256 = $sourcePatchSha
        baseline_sha256 = $baselineSha
        boards = $Boards
        physical_campaign_directory = $campaignRoot
    } | ConvertTo-Json -Depth 4
    exit 0
}

if (Test-Path -LiteralPath $campaignRoot) { throw "Refusing to overwrite physical campaign directory: $campaignRoot" }
New-Item -ItemType Directory -Path $campaignRoot | Out-Null
Copy-Item -LiteralPath $candidateBuild -Destination (Join-Path $campaignRoot 'candidate-build-as-flashed.json')
Copy-Item -LiteralPath $candidateReproduction -Destination (Join-Path $campaignRoot 'candidate-build-reproduction.json')
$captureFailures = [System.Collections.Generic.List[string]]::new()

function Invoke-FlashTool([string[]]$ToolArgs) {
    & $python $flashTool @ToolArgs
    if ($LASTEXITCODE -ne 0) { throw 'App-only S3 flash helper failed' }
}

# Confirm every selected board is still the enrolled radio-off baseline before
# writing any candidate image to either one.
foreach ($board in $Boards) {
    $preflight = Join-Path $campaignRoot "preflight-$board.json"
    Invoke-FlashTool @(
        '--board-id', $board, '--board-manifest', $baselineManifest,
        '--identity-map', $IdentityMap, '--image', $baseline,
        '--sha256', $baselineSha, '--capability-mode', 'baseline',
        '--require-current-capability-mode', 'baseline', '--preflight-only',
        '--output', $preflight
    )
    $record = Get-Content -LiteralPath $preflight -Raw | ConvertFrom-Json
    if ($record.result -ne 'PASS_PREFLIGHT' -or $record.board_id -ne $board -or
        $record.pre_flash_status_verified -ne $true) {
        throw "Baseline preflight failed for $board; no candidate images were written"
    }
}

foreach ($board in $Boards) {
    $boardRoot = Join-Path $campaignRoot $board
    New-Item -ItemType Directory -Path $boardRoot | Out-Null
    $privateLogs = "C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/s3-spool-paired-replication-$AttemptName-$board"
    $candidateAttempted = $false
    try {
        $candidateFlash = Join-Path $boardRoot "candidate-flash-$board.json"
        $candidateAttempted = $true
        Invoke-FlashTool @(
            '--board-id', $board, '--board-manifest', $baselineManifest,
            '--identity-map', $IdentityMap, '--image', $candidate,
            '--sha256', $candidateSha, '--capability-mode', 'spool',
            '--require-current-capability-mode', 'baseline', '--output', $candidateFlash,
            '--private-log-dir', $privateLogs
        )
        $flashRecord = Get-Content -LiteralPath $candidateFlash -Raw | ConvertFrom-Json
        if ($flashRecord.result -ne 'PASS' -or $flashRecord.board_id -ne $board -or
            $flashRecord.app_write_verified -ne $true -or
            $flashRecord.post_flash_status_verified -ne $true) {
            throw "Spool candidate installation verification failed on $board"
        }

        $captureDirectory = Join-Path $boardRoot 'capture'
        & $python $captureTool @(
            '--board-id', $board, '--board-manifest', $baselineManifest,
            '--identity-map', $IdentityMap, '--candidate-receipt', $candidateBuild,
            '--output-dir', $captureDirectory
        )
        if ($LASTEXITCODE -ne 0) {
            $captureFailures.Add($board)
            Write-Warning "SPOOL capture failed on $board; retained receipts and restoration will still run."
        }
    }
    catch {
        $captureFailures.Add($board)
        Write-Warning "SPOOL trial failed on ${board}: $($_.Exception.Message)"
    }
    finally {
        if ($candidateAttempted) {
            $restoreReceipt = Join-Path $boardRoot "restore-$board.json"
            Invoke-FlashTool @(
                '--board-id', $board, '--board-manifest', $baselineManifest,
                '--identity-map', $IdentityMap, '--image', $baseline,
                '--sha256', $baselineSha, '--capability-mode', 'baseline',
                '--output', $restoreReceipt, '--private-log-dir', $privateLogs
            )
            $restore = Get-Content -LiteralPath $restoreReceipt -Raw | ConvertFrom-Json
            if ($restore.result -ne 'PASS' -or $restore.board_id -ne $board -or
                $restore.app_write_verified -ne $true) {
                throw "Baseline restoration did not verify on $board"
            }

            $finalPreflight = Join-Path $boardRoot "final-preflight-$board.json"
            Invoke-FlashTool @(
                '--board-id', $board, '--board-manifest', $baselineManifest,
                '--identity-map', $IdentityMap, '--image', $baseline,
                '--sha256', $baselineSha, '--capability-mode', 'baseline',
                '--require-current-capability-mode', 'baseline', '--preflight-only',
                '--output', $finalPreflight, '--private-log-dir', $privateLogs
            )
            $final = Get-Content -LiteralPath $finalPreflight -Raw | ConvertFrom-Json
            if ($final.result -ne 'PASS_PREFLIGHT' -or $final.board_id -ne $board -or
                $final.pre_flash_status_verified -ne $true) {
                throw "Final radio-off baseline preflight did not pass on $board"
            }
        }
    }
}

if ($captureFailures.Count -gt 0) {
    Write-Output "Baseline restoration passed for attempted boards; SPOOL capture failure list: $($captureFailures -join ', ')"
    Write-Output "Receipts: $campaignRoot"
    throw 'One or more physical spool capture attempts failed; inspect retained receipts.'
}

Write-Output "Paired finite S3 PSRAM spool replication completed. Candidate image SHA-256: $candidateSha"
Write-Output "Receipts: $campaignRoot"

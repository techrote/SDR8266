param(
    [string[]]$Boards = @('S3-A', 'S3-B'),
    [int]$Repetitions = 3,
    [string]$AttemptName = 'physical-attempt01',
    [string]$IdentityMap = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json'
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../../..')).Path
$python = 'C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe'
$flashTool = Join-Path $repoRoot 'specimens/s3-spool/tools/flash_s3_app.py'
$captureTool = Join-Path $PSScriptRoot 'capture_gdma_geometry_1052.py'
$candidate = Join-Path $repoRoot 'specimens/s3-psram-probe/artifacts/s3-gdma-eof-geometry-1052-shared-gap-control-0.1.4.bin'
$buildReceipt = Join-Path $repoRoot 'specimens/s3-psram-probe/artifacts/s3-gdma-eof-geometry-1052-shared-gap-control-0.1.4.build.json'
$baseline = Join-Path $repoRoot 'specimens/s3-rabbit-hole/artifacts/esp-sdr-iqtel2-quad-psram-0.1.0.bin'
$baselineSha = 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA'
$boardManifest = Join-Path $repoRoot 'evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json'
$campaignRoot = Join-Path $repoRoot "evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-shared-gap-control-20261204/$AttemptName"

foreach ($path in @($python, $flashTool, $captureTool, $candidate, $buildReceipt, $baseline, $boardManifest, $IdentityMap)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Required campaign input is missing: $path" }
}
$candidateSha = (Get-FileHash -LiteralPath $candidate -Algorithm SHA256).Hash.ToUpperInvariant()
$build = Get-Content -LiteralPath $buildReceipt -Raw | ConvertFrom-Json
if ($candidateSha -ne $build.image.sha256) { throw 'Candidate image does not match its build receipt' }
if ($build.profile -ne 's3-gdma-eof-geometry-1052-shared-gap-control-0.1.4' -or
    $build.experiment.condition_count_per_burst -ne 9 -or
    $build.build.radio_initialization_in_source -ne $false -or
    $build.build.rf_path_in_source -ne $false -or
    $build.build.psram_boot_initialization_enabled -ne $true -or
    $build.build.psram_allocations_in_source -ne $true -or
    $build.build.psram_mode -ne 'quad' -or $build.build.psram_clock_mhz -ne 40 -or
    $build.build.cpu_clock_mhz -ne 240 -or
    $build.experiment.transfer_bytes -ne 1052 -or
    (@($build.experiment.configured_burst_sizes) -join ',') -ne '16,32,64' -or
    $build.experiment.raw_descriptor_bytes_emitted_before_merge -ne $true -or
    $build.experiment.merged_logical_payload_emitted_after_idf_helper -ne $true -or
    $build.experiment.destination_phase_bytes -ne 0 -or
    $build.experiment.source_phase_bytes -ne 0) {
    throw 'Candidate build receipt does not match the pinned radio-off shared-gap profile'
}
$expectedPartitions = [ordered]@{
    'g1052' = @(1052)
    'g28-1024' = @(28, 1024)
    'g28-1024-shared-gap' = @(28, 1024)
    'g1024-28' = @(1024, 28)
    'idf-cache-split' = @(1024, 28)
    'raw-psram-1024-28' = @(1024, 28)
}
$observedPartitionProperties = $build.experiment.descriptor_partitions.PSObject.Properties
if (@($observedPartitionProperties).Count -ne $expectedPartitions.Count) {
    throw 'Candidate build receipt descriptor partition count does not match the preregistered matrix'
}
$conditionRows = @($build.experiment.condition_matrix)
if ($conditionRows.Count -ne 9 -or
    $conditionRows[0].geometry_id -ne 'idf-cache-split' -or
    $conditionRows[0].memory_domain -ne 'psram' -or
    (@($conditionRows[0].descriptor_lengths) -join ',') -ne '1024,28' -or
    $conditionRows[0].implementation -ne 'esp_dma_split_rx_buffer_to_cache_aligned' -or
    $conditionRows[1].geometry_id -ne 'raw-psram-1024-28' -or
    $conditionRows[1].memory_domain -ne 'psram' -or
    $conditionRows[1].implementation -ne 'raw_contiguous_psram_descriptors_shared_base' -or
    $conditionRows[2].geometry_id -ne 'g28-1024' -or
    $conditionRows[3].geometry_id -ne 'g28-1024-shared-gap' -or
    $conditionRows[3].implementation -ne 'shared_allocation_burst_aligned_gap' -or
    $conditionRows[4].geometry_id -ne 'g1052' -or
    $conditionRows[5].geometry_id -ne 'g1024-28' -or
    $conditionRows[6].geometry_id -ne 'g28-1024' -or
    $conditionRows[7].geometry_id -ne 'g28-1024-shared-gap' -or
    $conditionRows[7].implementation -ne 'shared_allocation_burst_aligned_gap' -or
    $conditionRows[8].geometry_id -ne 'g1052') {
    throw 'Candidate build receipt does not match the exact shared-gap/control matrix'
}
foreach ($name in $expectedPartitions.Keys) {
    $property = $observedPartitionProperties[$name]
    if ($null -eq $property -or (@($property.Value) -join ',') -ne (@($expectedPartitions[$name]) -join ',')) {
        throw "Candidate build receipt partition mismatch for $name"
    }
}
if ($build.image.bytes -le 0 -or $build.image.flash_offset -ne '0x10000' -or $build.image.application_only -ne $true) {
    throw 'Candidate build receipt has an unsupported app image layout'
}
if ((Get-FileHash -LiteralPath $baseline -Algorithm SHA256).Hash.ToUpperInvariant() -ne $baselineSha) {
    throw 'Qualified radio-off restoration image identity does not match'
}
if (-not (1 -le $Repetitions -and $Repetitions -le 10)) { throw 'Repetitions must be 1 through 10' }
if ($AttemptName -notmatch '^physical-attempt[0-9]{2}$') { throw 'AttemptName must match physical-attemptNN' }
if ($Boards.Count -eq 0 -or ($Boards | Where-Object { $_ -notin @('S3-A','S3-B') })) {
    throw 'Only enrolled S3-A/S3-B identities can be selected'
}
if (Test-Path -LiteralPath $campaignRoot) { throw "Refusing to overwrite physical campaign directory: $campaignRoot" }
New-Item -ItemType Directory -Path $campaignRoot | Out-Null
$captureFailures = [System.Collections.Generic.List[string]]::new()

function Invoke-FlashTool([string[]]$ToolArgs) {
    & $python $flashTool @ToolArgs
    if ($LASTEXITCODE -ne 0) { throw "App-only flash helper failed for $($ToolArgs[1])" }
}

# Read-only preflight all selected boards before the first candidate write.
foreach ($board in $Boards) {
    $preflight = Join-Path $campaignRoot "preflight-$board.json"
    $preflightArgs = @(
        '--board-id', $board,
        '--board-manifest', $boardManifest,
        '--identity-map', $IdentityMap,
        '--image', $baseline,
        '--sha256', $baselineSha,
        '--capability-mode', 'baseline',
        '--require-current-capability-mode', 'baseline',
        '--preflight-only',
        '--output', $preflight
    )
    Invoke-FlashTool $preflightArgs
}

foreach ($board in $Boards) {
    $boardRoot = Join-Path $campaignRoot $board
    New-Item -ItemType Directory -Path $boardRoot | Out-Null
        $privateLogs = "C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/s3-gdma-eof-geometry-1052-shared-gap-control-$AttemptName-$board"
    $candidateAttempted = $false
    try {
        $candidateReceipt = Join-Path $boardRoot "candidate-flash-$board.json"
        $candidateArgs = @(
            '--board-id', $board,
            '--board-manifest', $boardManifest,
            '--identity-map', $IdentityMap,
            '--image', $candidate,
            '--sha256', $candidateSha,
            '--capability-mode', 'gdma-eof-geometry-1052-shared-gap-control',
            '--require-current-capability-mode', 'baseline',
            '--output', $candidateReceipt,
            '--private-log-dir', $privateLogs
        )
        $candidateAttempted = $true
        Invoke-FlashTool $candidateArgs

        $captureReceipt = Join-Path $boardRoot "capture-$board.json"
        $captureArgs = @('--board-id', $board, '--identity-map', $IdentityMap,
                         '--output', $captureReceipt, '--repetitions', $Repetitions)
        & $python $captureTool @captureArgs
        if ($LASTEXITCODE -ne 0) {
            $captureFailures.Add($board)
            Write-Warning "Capture disposition on $board is retained in $captureReceipt; continuing after radio-off restoration."
        }
    }
    finally {
        if ($candidateAttempted) {
            $restoreReceipt = Join-Path $boardRoot "restore-$board.json"
            $restoreArgs = @(
                '--board-id', $board,
                '--board-manifest', $boardManifest,
                '--identity-map', $IdentityMap,
                '--image', $baseline,
                '--sha256', $baselineSha,
                '--capability-mode', 'baseline',
                '--output', $restoreReceipt,
                '--private-log-dir', $privateLogs
            )
            Invoke-FlashTool $restoreArgs

            $finalPreflight = Join-Path $boardRoot "final-preflight-$board.json"
            $finalArgs = @(
                '--board-id', $board,
                '--board-manifest', $boardManifest,
                '--identity-map', $IdentityMap,
                '--image', $baseline,
                '--sha256', $baselineSha,
                '--capability-mode', 'baseline',
                '--require-current-capability-mode', 'baseline',
                '--preflight-only',
                '--output', $finalPreflight,
                '--private-log-dir', $privateLogs
            )
            Invoke-FlashTool $finalArgs
        }
    }
}

if ($captureFailures.Count -gt 0) {
    Write-Output "Physical candidate trials and baseline restorations finished; capture matrix incomplete on: $($captureFailures -join ', ')."
    Write-Output "Candidate image SHA-256: $candidateSha"
    Write-Output "Receipts: $campaignRoot"
    throw 'One or more physical capture matrices are incomplete; inspect retained receipts before qualifying results.'
}
Write-Output "Physical shared-gap/control matrix complete on all selected boards. Candidate image SHA-256: $candidateSha"
Write-Output "Receipts: $campaignRoot"

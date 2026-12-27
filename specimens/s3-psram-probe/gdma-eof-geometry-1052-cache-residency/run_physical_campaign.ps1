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
$captureTool = Join-Path $PSScriptRoot 'capture_cache_residency.py'
$candidate = Join-Path $repoRoot 'specimens/s3-psram-probe/artifacts/s3-gdma-eof-geometry-1052-cache-residency-0.1.0.bin'
$buildReceipt = Join-Path $repoRoot 'specimens/s3-psram-probe/artifacts/s3-gdma-eof-geometry-1052-cache-residency-0.1.0.build.json'
$baseline = Join-Path $repoRoot 'specimens/s3-rabbit-hole/artifacts/esp-sdr-iqtel2-quad-psram-0.1.0.bin'
$baselineSha = 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA'
$boardManifest = Join-Path $repoRoot 'evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json'
$campaignRoot = Join-Path $repoRoot "evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-cache-residency-20261205/$AttemptName"

foreach ($path in @($python, $flashTool, $captureTool, $candidate, $buildReceipt, $baseline, $boardManifest, $IdentityMap)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Required campaign input is missing: $path" }
}
$candidateSha = (Get-FileHash -LiteralPath $candidate -Algorithm SHA256).Hash.ToUpperInvariant()
$build = Get-Content -LiteralPath $buildReceipt -Raw | ConvertFrom-Json
if ($candidateSha -ne $build.image.sha256) { throw 'Candidate image does not match its build receipt' }
if ($build.profile -ne 's3-gdma-eof-geometry-1052-cache-residency-0.1.0' -or
    $build.experiment.condition_count_total -ne 8 -or
    $build.build.radio_initialization_in_source -ne $false -or
    $build.build.rf_path_in_source -ne $false -or
    $build.build.psram_boot_initialization_enabled -ne $true -or
    $build.build.psram_allocations_in_source -ne $true -or
    $build.build.psram_mode -ne 'quad' -or $build.build.psram_clock_mhz -ne 40 -or
    $build.build.cpu_clock_mhz -ne 240 -or
    $build.experiment.transfer_bytes -ne 1052 -or
    (@($build.experiment.configured_burst_sizes) -join ',') -ne '32' -or
    $build.experiment.raw_descriptor_bytes_emitted_before_cleanup -ne $true -or
    $build.experiment.idf_cache_merge_helper_used -ne $false -or
    $build.experiment.destination_cache_residency.condition_count -ne 8 -or
    $build.experiment.destination_cache_residency.full_destination_allocation_captured -ne $true -or
    $build.experiment.destination_cache_residency.allocation_bytes -ne 1152 -or
    $build.experiment.destination_cache_residency.cpu_zero_write_offset_bytes -ne 1057 -or
    $build.experiment.destination_cache_residency.cpu_zero_write_bytes -ne 26 -or
    (@($build.experiment.destination_cache_residency.cache_treatments) -join ',') -ne 'cold_after_c2m_invalidate,warm_read_before_operation' -or
    $build.experiment.destination_cache_residency.cache_window_offset_bytes -ne 1052 -or
    $build.experiment.destination_cache_residency.cache_window_bytes -ne 31 -or
    (@($build.experiment.destination_cache_residency.pre_operation_sync_flags) -join ',') -ne 'ESP_CACHE_MSYNC_FLAG_DIR_C2M,ESP_CACHE_MSYNC_FLAG_INVALIDATE' -or
    (@($build.experiment.destination_cache_residency.post_operation_sync_flags) -join ',') -ne 'ESP_CACHE_MSYNC_FLAG_DIR_M2C' -or
    $build.experiment.destination_phase_bytes -ne 0 -or
    $build.experiment.source_phase_bytes -ne 0) {
    throw 'Candidate build receipt does not match the pinned radio-off controls profile'
}
$controls = $build.experiment.destination_cache_residency
if ((@($controls.operations) -join ',') -ne 'CPU_ZERO_WARM,DMA_COLD,DMA_WARM,NO_DMA_WARM' -or
    (@($controls.dma_extensions_bytes) -join ',') -ne '5' -or
    (@($controls.prefill_bytes) -join ',') -ne '165,90') {
    throw 'Build receipt does not encode the preregistered cache-residency conditions'
}
$fixedDestination = $build.experiment.fixed_destination_offset
if ($fixedDestination.second_segment_offset -ne 64 -or
    $fixedDestination.allocation_bytes -ne 1152 -or
    (@($fixedDestination.first_descriptor_cuts) -join ',') -ne '33') {
    throw 'Build receipt does not match the fixed cut-33 / destination-offset-64 geometry'
}
if ($build.image.bytes -le 0 -or $build.image.flash_offset -ne '0x10000' -or
    $build.image.application_only -ne $true) {
    throw 'Candidate build receipt has an unsupported app image layout'
}
$conditionRows = @($build.experiment.condition_matrix)
if ($conditionRows.Count -ne 8) { throw 'Expected eight DMA/control conditions' }
$expectedConditions = @(
    @{ operation='DMA_COLD'; extension=5; fill=165 }, @{ operation='DMA_COLD'; extension=5; fill=90 },
    @{ operation='DMA_WARM'; extension=5; fill=165 }, @{ operation='DMA_WARM'; extension=5; fill=90 },
    @{ operation='NO_DMA_WARM'; extension=5; fill=165 }, @{ operation='NO_DMA_WARM'; extension=5; fill=90 },
    @{ operation='CPU_ZERO_WARM'; extension=5; fill=165 }, @{ operation='CPU_ZERO_WARM'; extension=5; fill=90 }
)
for ($i = 0; $i -lt 8; $i++) {
    $row = $conditionRows[$i]
    $expected = $expectedConditions[$i]
    if ($row.operation -ne $expected.operation -or
        $row.geometry_id -ne 'g33-1019-gap64' -or $row.memory_domain -ne 'psram' -or
        $row.rx_transfer_bytes -ne 1052 -or
        (@($row.rx_descriptor_lengths) -join ',') -ne '33,1019' -or
        $row.tx_extension_bytes -ne $expected.extension -or
        $row.tx_descriptor_length_bytes -ne (1052 + $expected.extension) -or
        $row.destination_prefill_byte -ne $expected.fill -or
        $row.shared_destination_offset -ne 64 -or $row.configured_burst_bytes -ne 32) {
        throw "Build receipt matrix mismatch at condition $i"
    }
    $warmExpected = $expected.operation -ne 'DMA_COLD'
    if ($row.cache_window_offset_bytes -ne 1052 -or $row.cache_window_bytes -ne 31 -or
        $row.cache_treatment -ne $(if ($warmExpected) { 'warm_read_before_operation' } else { 'cold_after_c2m_invalidate' })) {
        throw "Build receipt cache-window treatment mismatch at condition $i"
    }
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
    if ($LASTEXITCODE -ne 0) { throw 'App-only S3 flash helper failed' }
}

foreach ($board in $Boards) {
    $preflight = Join-Path $campaignRoot "preflight-$board.json"
    Invoke-FlashTool @(
        '--board-id', $board, '--board-manifest', $boardManifest,
        '--identity-map', $IdentityMap, '--image', $baseline,
        '--sha256', $baselineSha, '--capability-mode', 'baseline',
        '--require-current-capability-mode', 'baseline', '--preflight-only',
        '--output', $preflight
    )
}

foreach ($board in $Boards) {
    $boardRoot = Join-Path $campaignRoot $board
    New-Item -ItemType Directory -Path $boardRoot | Out-Null
    $privateLogs = "C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/s3-gdma-eof-geometry-1052-cache-residency-$AttemptName-$board"
    $candidateAttempted = $false
    try {
        $candidateReceipt = Join-Path $boardRoot "candidate-flash-$board.json"
        $candidateAttempted = $true
        Invoke-FlashTool @(
            '--board-id', $board, '--board-manifest', $boardManifest,
            '--identity-map', $IdentityMap, '--image', $candidate,
            '--sha256', $candidateSha,
            '--capability-mode', 'gdma-eof-geometry-1052-cache-residency',
            '--require-current-capability-mode', 'baseline', '--output', $candidateReceipt,
            '--private-log-dir', $privateLogs
        )
        $captureReceipt = Join-Path $boardRoot "capture-$board.json"
        & $python $captureTool @(
            '--board-id', $board, '--identity-map', $IdentityMap,
            '--flash-receipt', $candidateReceipt, '--output', $captureReceipt,
            '--repetitions', $Repetitions
        )
        if ($LASTEXITCODE -ne 0) {
            $captureFailures.Add($board)
            Write-Warning "Capture result is retained at $captureReceipt; proceeding to baseline restoration."
        }
    }
    finally {
        if ($candidateAttempted) {
            $restoreReceipt = Join-Path $boardRoot "restore-$board.json"
            Invoke-FlashTool @(
                '--board-id', $board, '--board-manifest', $boardManifest,
                '--identity-map', $IdentityMap, '--image', $baseline,
                '--sha256', $baselineSha, '--capability-mode', 'baseline',
                '--output', $restoreReceipt, '--private-log-dir', $privateLogs
            )
            $finalPreflight = Join-Path $boardRoot "final-preflight-$board.json"
            Invoke-FlashTool @(
                '--board-id', $board, '--board-manifest', $boardManifest,
                '--identity-map', $IdentityMap, '--image', $baseline,
                '--sha256', $baselineSha, '--capability-mode', 'baseline',
                '--require-current-capability-mode', 'baseline', '--preflight-only',
                '--output', $finalPreflight, '--private-log-dir', $privateLogs
            )
        }
    }
}

if ($captureFailures.Count -gt 0) {
    Write-Output "Candidate trials and baseline restoration finished; incomplete matrices: $($captureFailures -join ', ')."
    Write-Output "Candidate image SHA-256: $candidateSha"
    Write-Output "Receipts: $campaignRoot"
    throw 'One or more capture matrices are incomplete; inspect retained receipts before qualifying results.'
}
Write-Output "Physical cache-residency campaign completed. Candidate image SHA-256: $candidateSha"
Write-Output "Receipts: $campaignRoot"

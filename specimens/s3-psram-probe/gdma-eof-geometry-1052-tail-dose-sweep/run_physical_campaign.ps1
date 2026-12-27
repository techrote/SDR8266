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
$candidate = Join-Path $repoRoot 'specimens/s3-psram-probe/artifacts/s3-gdma-eof-geometry-1052-tail-dose-sweep-0.1.0.bin'
$buildReceipt = Join-Path $repoRoot 'specimens/s3-psram-probe/artifacts/s3-gdma-eof-geometry-1052-tail-dose-sweep-0.1.0.build.json'
$baseline = Join-Path $repoRoot 'specimens/s3-rabbit-hole/artifacts/esp-sdr-iqtel2-quad-psram-0.1.0.bin'
$baselineSha = 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA'
$boardManifest = Join-Path $repoRoot 'evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json'
$campaignRoot = Join-Path $repoRoot "evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-tail-dose-sweep-20261205/$AttemptName"

foreach ($path in @($python, $flashTool, $captureTool, $candidate, $buildReceipt, $baseline, $boardManifest, $IdentityMap)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Required campaign input is missing: $path" }
}
$candidateSha = (Get-FileHash -LiteralPath $candidate -Algorithm SHA256).Hash.ToUpperInvariant()
$build = Get-Content -LiteralPath $buildReceipt -Raw | ConvertFrom-Json
if ($candidateSha -ne $build.image.sha256) { throw 'Candidate image does not match its build receipt' }
if ($build.profile -ne 's3-gdma-eof-geometry-1052-tail-dose-sweep-0.1.0' -or
    $build.experiment.condition_count_total -ne 36 -or
    $build.build.radio_initialization_in_source -ne $false -or
    $build.build.rf_path_in_source -ne $false -or
    $build.build.psram_boot_initialization_enabled -ne $true -or
    $build.build.psram_allocations_in_source -ne $true -or
    $build.build.psram_mode -ne 'quad' -or $build.build.psram_clock_mhz -ne 40 -or
    $build.build.cpu_clock_mhz -ne 240 -or
    $build.experiment.transfer_bytes -ne 1052 -or
    (@($build.experiment.configured_burst_sizes) -join ',') -ne '32' -or
    $build.experiment.raw_descriptor_bytes_emitted_before_merge -ne $true -or
    $build.experiment.merged_logical_payload_emitted_after_idf_helper -ne $false -or
    $build.experiment.destination_phase_bytes -ne 0 -or
    $build.experiment.source_phase_bytes -ne 0) {
    throw 'Candidate build receipt does not match the pinned radio-off tail-dose profile'
}
$txDose = $build.experiment.tx_extension_dose_sweep
if ($null -eq $txDose -or
    $txDose.rx_bytes_per_transfer -ne 1052 -or
    $txDose.base_tx_bytes -ne 1052 -or
    (@($txDose.extension_bytes_swept) -join ',') -ne ((0..31) -join ',') -or
    $txDose.applies_when -ne 'shared PSRAM destination, RX cut 33/1019, burst 32' -or
    $txDose.controls -ne 'SRAM, separate-PSRAM, and single-descriptor conditions keep TX at 1052 bytes') {
    throw 'Candidate build receipt does not encode the preregistered TX-extension dose sweep'
}
$fixedDestination = $build.experiment.fixed_destination_offset
if ($null -eq $fixedDestination -or
    $fixedDestination.allocation_bytes -ne 1152 -or
    $fixedDestination.second_segment_offset -ne 64 -or
    (@($fixedDestination.configured_burst_sizes) -join ',') -ne '32' -or
    (@($fixedDestination.first_descriptor_cuts) -join ',') -ne '33') {
    throw 'Candidate build receipt does not match the fixed burst, destination offset, and cut-33 geometry'
}
$tailDiscriminator = $build.experiment.source_tail_discriminator
if ($null -eq $tailDiscriminator -or
    $tailDiscriminator.offset_bytes -ne 1052 -or
    $tailDiscriminator.length_bytes -ne 64 -or
    $tailDiscriminator.pattern_base -ne 0xD0 -or
    $tailDiscriminator.pattern_period_bytes -ne 32) {
    throw 'Candidate build receipt does not match the source-tail discriminator pattern'
}
$expectedPartitions = [ordered]@{
    'g1052' = @(1052)
    'g33-1019' = @(33, 1019)
    'g33-1019-gap64' = @(33, 1019)
}
$observedPartitionProperties = $build.experiment.descriptor_partitions.PSObject.Properties
if (@($observedPartitionProperties).Count -ne $expectedPartitions.Count) {
    throw 'Candidate build receipt descriptor partition count does not match the preregistered matrix'
}
$conditionRows = @($build.experiment.condition_matrix)
$expectedConditionRows = [System.Collections.Generic.List[object]]::new()
foreach ($extension in 0..31) {
    $expectedConditionRows.Add([pscustomobject]@{
        memory_domain = 'psram'; burst_bytes = 32; geometry_id = 'g33-1019-gap64'
        descriptor_lengths = @(33, 1019); tx_extension_bytes = $extension
        tx_descriptor_length_bytes = 1052 + $extension
        implementation = 'shared_allocation_explicit_destination_offset'
    })
}
$expectedConditionRows.Add([pscustomobject]@{
    memory_domain = 'psram'; burst_bytes = 32; geometry_id = 'g1052'
    descriptor_lengths = @(1052); tx_extension_bytes = 0
    tx_descriptor_length_bytes = 1052; implementation = 'single_descriptor'
})
$expectedConditionRows.Add([pscustomobject]@{
    memory_domain = 'psram'; burst_bytes = 32; geometry_id = 'g33-1019'
    descriptor_lengths = @(33, 1019); tx_extension_bytes = 0
    tx_descriptor_length_bytes = 1052; implementation = 'separate_allocation_descriptor_chain'
})
$expectedConditionRows.Add([pscustomobject]@{
    memory_domain = 'internal_sram'; burst_bytes = 32; geometry_id = 'g33-1019'
    descriptor_lengths = @(33, 1019); tx_extension_bytes = 0
    tx_descriptor_length_bytes = 1052; implementation = 'separate_allocation_descriptor_chain'
})
$expectedConditionRows.Add([pscustomobject]@{
    memory_domain = 'internal_sram'; burst_bytes = 32; geometry_id = 'g33-1019-gap64'
    descriptor_lengths = @(33, 1019); tx_extension_bytes = 0
    tx_descriptor_length_bytes = 1052; implementation = 'shared_allocation_explicit_destination_offset'
})
if ($conditionRows.Count -ne 36) {
    throw 'Candidate build receipt condition count does not match the 36-row dose-sweep matrix'
}
for ($index = 0; $index -lt $expectedConditionRows.Count; $index++) {
    $row = $conditionRows[$index]
    $expected = $expectedConditionRows[$index]
    if ($row.memory_domain -ne $expected.memory_domain -or
        $row.burst_bytes -ne $expected.burst_bytes -or
        $row.geometry_id -ne $expected.geometry_id -or
        $row.tx_extension_bytes -ne $expected.tx_extension_bytes -or
        $row.tx_descriptor_length_bytes -ne $expected.tx_descriptor_length_bytes -or
        $row.implementation -ne $expected.implementation -or
        (@($row.descriptor_lengths) -join ',') -ne (@($expected.descriptor_lengths) -join ',')) {
        throw "Candidate build receipt TX-dose condition mismatch at row $index"
    }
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
        $privateLogs = "C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/s3-gdma-eof-geometry-1052-tail-dose-sweep-$AttemptName-$board"
    $candidateAttempted = $false
    try {
        $candidateReceipt = Join-Path $boardRoot "candidate-flash-$board.json"
        $candidateArgs = @(
            '--board-id', $board,
            '--board-manifest', $boardManifest,
            '--identity-map', $IdentityMap,
            '--image', $candidate,
            '--sha256', $candidateSha,
            '--capability-mode', 'gdma-eof-geometry-1052-tail-dose-sweep',
            '--require-current-capability-mode', 'baseline',
            '--output', $candidateReceipt,
            '--private-log-dir', $privateLogs
        )
        $candidateAttempted = $true
        Invoke-FlashTool $candidateArgs

        $captureReceipt = Join-Path $boardRoot "capture-$board.json"
        $captureArgs = @('--board-id', $board, '--identity-map', $IdentityMap,
                         '--flash-receipt', $candidateReceipt,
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
Write-Output "Physical TX-extension dose-sweep matrix complete on all selected boards. Candidate image SHA-256: $candidateSha"
Write-Output "Receipts: $campaignRoot"

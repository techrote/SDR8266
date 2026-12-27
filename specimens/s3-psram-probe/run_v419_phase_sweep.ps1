param(
    [ValidateSet('S3-A','S3-B')][string]$BoardId = 'S3-B',
    [ValidateSet('RX-TX','TX-RX')][string]$DualResetOrder = 'RX-TX',
    [int[]]$Shifts = (84..117),
    [string]$EvidenceRoot = ''
)

$ErrorActionPreference = 'Stop'
if ($Shifts.Count -eq 0 -or @($Shifts | Where-Object { $_ -lt 84 -or $_ -gt 117 }).Count -gt 0) {
    throw 'v4.19 destination shifts must be a non-empty subset of 84..117'
}
if (@($Shifts | Select-Object -Unique).Count -ne $Shifts.Count) {
    throw 'v4.19 destination shifts must not contain duplicates'
}

$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$wrapper = Join-Path $PSScriptRoot 'run_copy_benchmark.ps1'
$powerShell = (Get-Command pwsh.exe -ErrorAction Stop).Source
$imagePath = Join-Path $repoRoot 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.19.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control.bin'
if (-not (Test-Path -LiteralPath $imagePath -PathType Leaf)) { throw "v4.19 image is missing: $imagePath" }
$expectedImageHash = (Get-FileHash -LiteralPath $imagePath -Algorithm SHA256).Hash

if ([string]::IsNullOrWhiteSpace($EvidenceRoot)) {
    $dateTag = (Get-Date).ToUniversalTime().ToString('yyyyMMdd')
    $EvidenceRoot = "evidence/physical/auxiliary/s3-psram-copybench-$dateTag-v4.19-runtime-phase-sweep-$BoardId-$DualResetOrder"
}
$evidencePath = Join-Path $repoRoot $EvidenceRoot
if (Test-Path -LiteralPath $evidencePath) { throw "Evidence root already exists; choose a fresh path: $EvidenceRoot" }
$runnerLogPath = Join-Path $evidencePath 'runner-logs'
New-Item -ItemType Directory -Path $runnerLogPath -Force | Out-Null
$manifestPath = Join-Path $evidencePath 'phase-sweep-manifest.jsonl'

$completed = 0
foreach ($shift in $Shifts) {
    $label = 'shift-{0}-{1}' -f $shift, $DualResetOrder
    $armLog = Join-Path $runnerLogPath "$label.txt"
    $armEvidence = Join-Path $evidencePath "runtime-shift-$shift-$DualResetOrder"
    Write-Output "[$($completed + 1)/$($Shifts.Count)] Begin $label; resolving enrolled board identity before app-only flash."

    $childArgs = @(
        '-NoLogo', '-NoProfile', '-File', $wrapper,
        '-BoardId', $BoardId,
        '-Mode', 'phasecycle-gap32-source1-rotate8-1084',
        '-DualResetOrder', $DualResetOrder,
        '-RuntimeDestinationBaseShiftBytes', [string]$shift,
        '-FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimePhaseSweep84To117ControlInstrumentation',
        '-EvidenceRoot', $EvidenceRoot
    )
    $childOutput = & $powerShell @childArgs 2>&1
    $childExitCode = $LASTEXITCODE
    $childOutput | Set-Content -LiteralPath $armLog -Encoding utf8
    $childOutput | ForEach-Object { Write-Output $_ }

    $flashPath = Join-Path $armEvidence "flash-copybench-$BoardId.json"
    $benchmarkPath = Join-Path $armEvidence 'copy-benchmark.json'
    $restorePath = Join-Path $armEvidence "restore-$BoardId-baseline.json"
    $flash = if (Test-Path -LiteralPath $flashPath) { Get-Content -Raw -LiteralPath $flashPath | ConvertFrom-Json } else { $null }
    $benchmark = if (Test-Path -LiteralPath $benchmarkPath) { Get-Content -Raw -LiteralPath $benchmarkPath | ConvertFrom-Json } else { $null }
    $restore = if (Test-Path -LiteralPath $restorePath) { Get-Content -Raw -LiteralPath $restorePath | ConvertFrom-Json } else { $null }
    $timeout = if ($null -ne $benchmark -and $null -ne $benchmark.expected_boundary_timeout_record) {
        $benchmark.expected_boundary_timeout_record
    } elseif ($null -ne $benchmark) { $benchmark.unexpected_boundary_timeout_record } else { $null }

    $baseAddress = $null
    $basePhase = $null
    if ($null -ne $benchmark -and $null -ne $benchmark.setup) {
        $baseText = [string]$benchmark.setup.mapped_trial_1_destination_base_address
        if ($baseText -match '^0x[0-9a-fA-F]+$') {
            $baseAddress = [Convert]::ToUInt64($baseText.Substring(2), 16)
            $basePhase = [int]($baseAddress % 32)
            $baseAddress = '0x{0:x}' -f $baseAddress
        }
    }

    $armRecord = [ordered]@{
        schema = 'sdr8266.s3-v419-phase-sweep-arm.v1'
        board_id = $BoardId
        dual_reset_order = $DualResetOrder
        destination_base_shift_bytes = $shift
        expected_image_sha256 = $expectedImageHash
        child_exit_code = $childExitCode
        flash_result = if ($null -ne $flash) { $flash.result } else { $null }
        benchmark_result = if ($null -ne $benchmark) { $benchmark.result } else { $null }
        experiment_outcome = if ($null -ne $benchmark) { $benchmark.experiment_outcome } else { $null }
        effective_destination_base_address = $baseAddress
        effective_destination_base_phase_mod32 = $basePhase
        timeout_attempt = if ($null -ne $benchmark) { $benchmark.summary.timed_out_attempt } else { $null }
        timeout_destination_address = if ($null -ne $timeout) { $timeout.dst_address } else { $null }
        timeout_destination_phase_mod32 = if ($null -ne $timeout) { $timeout.dst_phase_mod32 } else { $null }
        timeout_signature_validated = if ($null -ne $benchmark) { $benchmark.summary.timeout_signature_validated } else { $null }
        timeout_validation_error = if ($null -ne $benchmark) { $benchmark.summary.timeout_validation_error } else { $null }
        copy_integrity_result = if ($null -ne $benchmark) { $benchmark.copy_integrity_result } else { $null }
        summary_reset_events = if ($null -ne $benchmark) { $benchmark.summary.reset_events } else { $null }
        summary_reset_api_calls = if ($null -ne $benchmark) { $benchmark.summary.reset_api_calls } else { $null }
        reset_record_count = if ($null -ne $benchmark) { @($benchmark.boundary_reset_records).Count } else { $null }
        boundary_snapshot_record_count = if ($null -ne $benchmark) { @($benchmark.boundary_snapshots).Count } else { $null }
        internal_canary_record_count = if ($null -ne $benchmark) { @($benchmark.boundary_internal_canaries).Count } else { $null }
        device_event_order = if ($null -ne $benchmark) { $benchmark.device_event_order } else { $null }
        restore_result = if ($null -ne $restore) { $restore.result } else { $null }
        restore_radio_off_verified = if ($null -ne $restore) { $restore.post_flash_status_verified } else { $null }
        evidence_directory = $armEvidence
        arm_log = $armLog
    }
    $armRecord | ConvertTo-Json -Compress | Add-Content -LiteralPath $manifestPath -Encoding utf8

    if ($childExitCode -ne 0) { throw "$label failed in the run wrapper (exit $childExitCode); inspect $armLog and retain the wrapper's restore receipt" }
    if ($null -eq $flash -or $flash.result -ne 'PASS') { throw "$label lacks a passing candidate-flash identity receipt" }
    if ($null -eq $benchmark -or $benchmark.board_id -ne $BoardId -or $benchmark.image_sha256 -ne $expectedImageHash) {
        throw "$label lacks a benchmark receipt matching the enrolled board and v4.19 image hash"
    }
    if ($null -eq $benchmark.setup -or [int]$benchmark.runtime_destination_base_shift_bytes -ne $shift -or
        [int]$benchmark.setup.destination_allocation_shift_slack_bytes -ne 117 -or
        $benchmark.setup.radio_initialized -ne $false -or
        $benchmark.safeinfo_before -notmatch 'radio=off' -or $benchmark.safeinfo_after -notmatch 'radio=off') {
        throw "$label setup receipt does not prove the selected offset, fixed +117 reserve, and radio-off state"
    }
    if ($null -eq $restore -or $restore.result -ne 'PASS' -or $restore.post_flash_status_verified -ne $true) {
        throw "$label did not verify app-only restoration to the radio-off baseline"
    }
    if ($benchmark.result -notin @('PASS','INCONCLUSIVE') -or
        ($benchmark.result -eq 'INCONCLUSIVE' -and $null -eq $timeout)) {
        throw "$label produced a failed or unexplained inconclusive benchmark receipt"
    }

    $completed++
    Write-Output "[$completed/$($Shifts.Count)] Recorded ${label}: result=$($benchmark.result), outcome=$($benchmark.experiment_outcome), restore=$($restore.result)."
}

Write-Output "Completed $completed v4.19 phase arms. Manifest: $manifestPath"

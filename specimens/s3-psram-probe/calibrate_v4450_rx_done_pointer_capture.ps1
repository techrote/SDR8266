param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('S3-A','S3-B')]
    [string]$BoardId,
    [string]$IdentityMap = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json',
    [string]$BoardManifest = 'evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json',
    [string]$EvidenceRoot = '',
    [string]$PrivateLogRoot = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/s3-v4450-rx-done-pointer-capture',
    [switch]$Capture,
    [string]$CellName = '',
    [ValidateSet('enabled','disabled')]
    [string]$PointerCaptureState = 'disabled'
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$python = 'C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe'
$flashTool = Join-Path $repoRoot 'specimens/s3-spool/tools/flash_s3_app.py'
$runner = Join-Path $PSScriptRoot 'run_op651_prefix_crossover.py'
$candidateImage = Join-Path $PSScriptRoot 'artifacts/s3-psram-spool-copybench-4.45.0-rx-done-pointer-capture-ab-1752-v3.20-control.bin'
$candidateReceipt = Join-Path $PSScriptRoot 'artifacts/copybench-build-receipt-4.45.0-rx-done-pointer-capture-ab-1752-v3.20-control.json'
$baselineImage = Join-Path $repoRoot 'specimens/s3-rabbit-hole/artifacts/esp-sdr-iqtel2-quad-psram-0.1.0.bin'
$baselineSha256 = 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA'
$candidateMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-pointer-capture-ab-1752-v3.20-control'
$profile = 's3-quad-psram-copybench-4.45.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-pointer-capture-ab-1752-v3.20-control'
$setupOnly = -not $Capture
if ($Capture -and $CellName -notmatch '^head-pointer-(enabled|disabled)-r[12]$') {
    throw 'Capture mode requires a preregistered head-pointer-enabled|disabled-r1|r2 CellName'
}
if ($setupOnly) { $cellName = 'head-pointer-disabled-r1'; $PointerCaptureState = 'disabled' }
else { $cellName = $CellName }
$cellParts = $cellName.Split('-')
$history = $cellParts[0]
$cellPointerCaptureState = if ($setupOnly) { 'disabled' } else { $cellParts[2] }
$repeatId = [int]$cellName.Substring($cellName.LastIndexOf('r') + 1)
if (-not $setupOnly -and $cellPointerCaptureState -ne $PointerCaptureState) { throw 'CellName pointer-capture state does not match PointerCaptureState' }
if (-not $EvidenceRoot) {
    if ($setupOnly) {
        $EvidenceRoot = "evidence/physical/auxiliary/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-setup-only-attempt02-$BoardId/$cellName"
    } else {
        $EvidenceRoot = "evidence/physical/auxiliary/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-attempt01-$BoardId/$cellName"
    }
}

foreach ($path in @($python, $flashTool, $runner, $candidateImage, $candidateReceipt,
                    $baselineImage, $IdentityMap, (Join-Path $repoRoot $BoardManifest))) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Required input is missing: $path" }
}
$candidateBuild = Get-Content -LiteralPath $candidateReceipt -Raw | ConvertFrom-Json
$candidateSha256 = (Get-FileHash -LiteralPath $candidateImage -Algorithm SHA256).Hash.ToUpperInvariant()
if ($candidateBuild.profile -ne $profile -or
    $candidateBuild.artifact -ne [IO.Path]::GetFileName($candidateImage) -or
    $candidateBuild.sha256.ToUpperInvariant() -ne $candidateSha256 -or
    $candidateBuild.radio_initialization -ne 'absent' -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_post_result_snapshots_control_instrumentation -ne $true -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_post_result_snapshots_compile_definition_verified -ne $true -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_post_result_ceil_delay_control_instrumentation -ne $true -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_post_result_ceil_delay_compile_definition_verified -ne $true -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_post_result_interrupt_status_control_instrumentation -ne $true -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_post_result_interrupt_status_compile_definition_verified -ne $true -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_post_result_rx_done_observer_ab_control_instrumentation -ne $true -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_post_result_rx_done_observer_ab_compile_definition_verified -ne $true -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_post_result_rx_done_pointer_capture_ab_control_instrumentation -ne $true -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_post_result_rx_done_pointer_capture_ab_compile_definition_verified -ne $true -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_post_result_strict_idle_rx_reset_control_instrumentation -ne $true -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_post_result_strict_idle_rx_reset_compile_definition_verified -ne $true -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_post_result_version_identity_corrected_control_instrumentation -ne $true -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_post_result_version_identity_corrected_compile_definition_verified -ne $true -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_compile_definition_verified -ne $true -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_compact_caps_control_instrumentation -ne $true -or
    $candidateBuild.op651_runtime_history_window_state_registers_1752_compact_caps_compile_definition_verified -ne $true -or
    $candidateBuild.op651_runtime_history_window_descriptor_ownership_1752_compile_definition_verified -ne $true -or
    $candidateBuild.op651_runtime_history_window_tx_pre_unlock_observer_ab_1752_compile_definition_verified -ne $true) {
    throw 'Candidate image and receipt do not match the exact radio-off v4.45.0 RX_DONE pointer-capture build'
}
if ((Get-FileHash -LiteralPath $baselineImage -Algorithm SHA256).Hash.ToUpperInvariant() -ne $baselineSha256) {
    throw 'The enrolled IQTEL2 restore image does not match its recorded baseline SHA-256'
}
if ([IO.Path]::IsPathRooted($EvidenceRoot)) { throw 'EvidenceRoot must be repository-relative' }
$evidencePath = [IO.Path]::GetFullPath((Join-Path $repoRoot $EvidenceRoot))
$repoPrefix = $repoRoot.TrimEnd('\','/') + [IO.Path]::DirectorySeparatorChar
if (-not $evidencePath.StartsWith($repoPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'EvidenceRoot must resolve inside this repository'
}
if (Test-Path -LiteralPath $evidencePath) { throw "Evidence path already exists; refusing overwrite: $EvidenceRoot" }

$started = (Get-Date).ToUniversalTime().ToString('o')
$privateRunRoot = Join-Path $PrivateLogRoot ((Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssfffZ'))
$privateBoardRoot = Join-Path $privateRunRoot $BoardId
New-Item -ItemType Directory -Path $evidencePath -Force | Out-Null
New-Item -ItemType Directory -Path $privateBoardRoot -Force | Out-Null

function Invoke-FlashStage {
    param(
        [string]$Image,
        [string]$ImageHash,
        [string]$Mode,
        [string]$Receipt,
        [string]$PrivateLogs,
        [string]$ConsoleLog,
        [string]$RequireCurrentMode = '',
        [switch]$PreflightOnly
    )
    $flashArgs = @(
        $flashTool, '--board-id', $BoardId,
        '--board-manifest', (Join-Path $repoRoot $BoardManifest),
        '--identity-map', $IdentityMap,
        '--image', $Image, '--sha256', $ImageHash,
        '--capability-mode', $Mode, '--output', $Receipt,
        '--private-log-dir', $PrivateLogs
    )
    if ($RequireCurrentMode) { $flashArgs += @('--require-current-capability-mode', $RequireCurrentMode) }
    if ($PreflightOnly) { $flashArgs += '--preflight-only' }
    $output = & $python @flashArgs 2>&1
    $exitCode = $LASTEXITCODE
    $output | Set-Content -LiteralPath $ConsoleLog -Encoding utf8
    return [pscustomobject]@{ ExitCode = $exitCode; Output = $output }
}

$preflightPath = Join-Path $evidencePath 'pre-flash-baseline-check.json'
$candidateFlashPath = Join-Path $evidencePath 'candidate-flash.json'
$runReceiptPath = Join-Path $evidencePath 'fixed-target-prefix-run.json'
$restorePath = Join-Path $evidencePath 'restore-baseline.json'
$preflightReceipt = $null
$candidateFlash = $null
$runReceipt = $null
$restoreFlash = $null
$candidateAttempted = $false
$cellError = $null
$restoreFailure = $null
$runnerExitCode = $null
$exitCode = 0

try {
    $preflight = Invoke-FlashStage -Image $candidateImage -ImageHash $candidateSha256 -Mode $candidateMode -Receipt $preflightPath -PrivateLogs (Join-Path $privateBoardRoot 'preflight-esptool') -ConsoleLog (Join-Path $evidencePath 'preflight-console.txt') -RequireCurrentMode 'baseline' -PreflightOnly
    if ($preflight.ExitCode -ne 0) { throw "Baseline preflight failed (exit $($preflight.ExitCode)); no write attempted" }
    $preflightReceipt = Get-Content -LiteralPath $preflightPath -Raw | ConvertFrom-Json
    if ($preflightReceipt.result -ne 'PASS_PREFLIGHT' -or
        $preflightReceipt.pre_flash_status_verified -ne $true -or
        $preflightReceipt.pre_flash_capability_mode -ne 'baseline') {
        throw 'Preflight did not verify the enrolled radio-off IQTEL2 baseline'
    }

    $candidateAttempted = $true
    $candidate = Invoke-FlashStage -Image $candidateImage -ImageHash $candidateSha256 -Mode $candidateMode -Receipt $candidateFlashPath -PrivateLogs (Join-Path $privateBoardRoot 'candidate-esptool') -ConsoleLog (Join-Path $evidencePath 'candidate-flash-console.txt') -RequireCurrentMode 'baseline'
    if ($candidate.ExitCode -ne 0) { throw "v4.45.0 app write or post-flash verification failed (exit $($candidate.ExitCode))" }
    $candidateFlash = Get-Content -LiteralPath $candidateFlashPath -Raw | ConvertFrom-Json
    if ($candidateFlash.result -ne 'PASS' -or
        $candidateFlash.image_sha256.ToUpperInvariant() -ne $candidateSha256 -or
        $candidateFlash.post_flash_status_verified -ne $true) {
        throw 'Candidate write did not produce a passing v4.45.0 identity and radio-off receipt'
    }

    $runArgs = @(
        $runner, '--board-id', $BoardId, '--identity-map', $IdentityMap,
        '--image', $candidateImage, '--build-receipt', $candidateReceipt,
        '--output', $runReceiptPath,
        '--shift', '5068', '--stride', '1084', '--pre-rotation', '0', '--bias-bytes', '0',
        '--fixed-target-address', '0x3c0ee4fc', '--history-window', $history,
        '--runtime-history-window-state-registers-1752-post-result-rx-done-pointer-capture-ab-crossover',
        '--rx-done-observer', 'enabled',
        '--rx-done-pointer-capture', $cellPointerCaptureState,
        '--tx-pre-unlock-observer', 'disabled'
    )
    if ($setupOnly) { $runArgs += '--setup-only' }
    $runnerOutput = & $python @runArgs 2>&1
    $runnerExitCode = $LASTEXITCODE
    $consoleName = if ($setupOnly) { 'setup-only-console.txt' } else { 'capture-console.txt' }
    $runnerOutput | Set-Content -LiteralPath (Join-Path $evidencePath $consoleName) -Encoding utf8
    if (Test-Path -LiteralPath $runReceiptPath -PathType Leaf) {
        $runReceipt = Get-Content -LiteralPath $runReceiptPath -Raw | ConvertFrom-Json
    }
    if ($setupOnly) {
        if ($null -eq $runReceipt -or $runReceipt.result -ne 'SETUP_ONLY_LAYOUT_VALIDATED' -or
            $runReceipt.setup_only_requested -ne $true -or $runReceipt.trials.Count -ne 0 -or
            $runReceipt.post_result_gdma_snapshots.Count -ne 4 -or
            $runReceipt.configuration.rx_done_observer -ne 'enabled' -or
            $runReceipt.configuration.rx_done_pointer_capture -ne 'disabled' -or
            $runReceipt.image_sha256.ToUpperInvariant() -ne $candidateSha256 -or
            -not $runReceipt.safeinfo_after.StartsWith('SAFEINFO radio=off')) {
            throw 'Setup-only runner did not validate the v4.45.0 target with RX_DONE observer enabled, pointer capture disabled, zero DMA operations and radio off'
        }
    } else {
        if ($null -eq $runReceipt -or $runReceipt.result -notin @('PASS_PREFIX','INCONCLUSIVE') -or
            $runReceipt.setup_only_requested -ne $false -or
            $runReceipt.image_sha256.ToUpperInvariant() -ne $candidateSha256 -or
            $null -eq $runReceipt.post_result_strict_idle_reset -or
            $runReceipt.post_result_strict_idle_reset.api_result -ne 259 -or
            $runReceipt.post_result_strict_idle_reset.reset_api_issued -ne $false -or
            $runReceipt.post_result_strict_idle_reset.radio_initialized -ne $false -or
            $null -eq $runReceipt.post_reset_gdma_snapshot) {
            throw 'Capture runner did not produce a bounded PASS_PREFIX or INCONCLUSIVE v4.45.0 receipt'
        }
        if ($runReceipt.configuration.rx_done_observer -ne 'enabled' -or
            $runReceipt.configuration.rx_done_pointer_capture -ne $cellPointerCaptureState -or
            $runReceipt.operation_651_rx_done_observer_ack -eq $null -or
            $runReceipt.operation_651_rx_done_pointer_capture_ack -eq $null) {
            throw 'Capture runner did not acknowledge the fixed RX_DONE observer and selected pointer-capture state'
        }
    }
}
catch {
    $cellError = $_.Exception.Message
    $exitCode = 1
}
finally {
    if (-not $candidateFlash -and (Test-Path -LiteralPath $candidateFlashPath -PathType Leaf)) {
        $candidateFlash = Get-Content -LiteralPath $candidateFlashPath -Raw | ConvertFrom-Json
    }
    if ($candidateAttempted) {
        try {
            $restore = Invoke-FlashStage -Image $baselineImage -ImageHash $baselineSha256 -Mode 'baseline' -Receipt $restorePath -PrivateLogs (Join-Path $privateBoardRoot 'restore-esptool') -ConsoleLog (Join-Path $evidencePath 'restore-console.txt')
            $restoreReceipt = if (Test-Path -LiteralPath $restorePath -PathType Leaf) {
                Get-Content -LiteralPath $restorePath -Raw | ConvertFrom-Json
            } else { $null }
            if ($restore.ExitCode -ne 0 -or $null -eq $restoreReceipt -or
                $restoreReceipt.result -ne 'PASS' -or $restoreReceipt.post_flash_status_verified -ne $true) {
                $exitCode = 2
                $restoreFailure = "Baseline restoration was not verified; inspect $restorePath and private restore logs."
            } else {
                $restoreFlash = $restoreReceipt
            }
        }
        catch {
            $exitCode = 2
            $restoreFailure = $_.Exception.Message
        }
    }

    $result = if ($exitCode -eq 2) { 'RESTORE_FAILED' } elseif (
        $preflightReceipt -and $candidateFlash -and $runReceipt -and
        $runReceipt.result -eq 'SETUP_ONLY_LAYOUT_VALIDATED' -and
        $restoreFlash -and $restoreFlash.result -eq 'PASS') {
        'SETUP_ONLY_RESTORED'
    } elseif ($Capture -and $preflightReceipt -and $candidateFlash -and $runReceipt -and
        $runReceipt.result -eq 'PASS_PREFIX' -and $restoreFlash -and $restoreFlash.result -eq 'PASS') {
        'PASS_PREFIX_RESTORED'
    } elseif ($Capture -and $preflightReceipt -and $candidateFlash -and $runReceipt -and
        $runReceipt.result -eq 'INCONCLUSIVE' -and $restoreFlash -and $restoreFlash.result -eq 'PASS') {
        'INCONCLUSIVE_RESTORED'
    } elseif ($candidateAttempted -and $restoreFlash -and $restoreFlash.result -eq 'PASS') {
        'FAIL_RESTORED'
    } elseif (-not $preflightReceipt) { 'PREFLIGHT_BLOCKED_NO_WRITE' } else { 'FAIL_RESTORED_OR_UNVERIFIED' }
    $summary = [ordered]@{
        schema = if ($setupOnly) { 'sdr8266.s3-v4450-rx-done-pointer-capture-setup-calibration.v1' } else { 'sdr8266.s3-v4450-rx-done-pointer-capture-cell.v1' }
        board_id = $BoardId
        cell = $cellName
        candidate_profile = $profile
        candidate_image_sha256 = $candidateSha256
        restore_image_sha256 = $baselineSha256
        preflight_result = if ($preflightReceipt) { $preflightReceipt.result } else { $null }
        preflight_receipt = $preflightPath
        candidate_flash_result = if ($candidateFlash) { $candidateFlash.result } else { $null }
        candidate_flash_receipt = $candidateFlashPath
        history_window = $history
        rx_done_observer_state = 'enabled'
        pointer_capture_state = $cellPointerCaptureState
        repeat = $repeatId
        setup_only_result = if ($runReceipt -and $setupOnly) { $runReceipt.result } else { $null }
        setup_only_requested = $setupOnly
        capture_result = if ($runReceipt -and -not $setupOnly) { $runReceipt.result } else { $null }
        descriptor_snapshots = if ($runReceipt) {
            $gdma = if ($runReceipt.device_error) { $runReceipt.device_error.gdma_snapshot } elseif ($runReceipt.trials.Count -gt 0) { $runReceipt.trials[-1].gdma_snapshot } else { $null }
            if ($gdma) { [ordered]@{ completed_op652 = $gdma.completed_op652_descriptor_snapshot; active = $gdma.active_descriptor_snapshot } } else { $null }
        } else { $null }
        prefix_receipt = $runReceiptPath
        post_result_gdma_snapshots = if ($runReceipt) { $runReceipt.post_result_gdma_snapshots } else { $null }
        rx_done_observer_ack = if ($runReceipt) { $runReceipt.operation_651_rx_done_observer_ack } else { $null }
        rx_done_pointer_capture_ack = if ($runReceipt) { $runReceipt.operation_651_rx_done_pointer_capture_ack } else { $null }
        rx_done_observer_samples = if ($runReceipt -and $runReceipt.post_result_gdma_snapshots.Count -gt 0) {
            @($runReceipt.post_result_gdma_snapshots | ForEach-Object {
                [ordered]@{
                    requested_elapsed_ms = $_.requested_elapsed_ms
                    actual_elapsed_us = $_.actual_elapsed_us
                    rx_done_observer = $_.gdma_snapshot.rx_done_observer
                    rx_done_pointer_capture = $_.gdma_snapshot.rx_done_pointer_capture
                    rx_eof_callbacks = $_.gdma_snapshot.rx_normal_eof_count
                    rx_start_attempts = $_.gdma_snapshot.rx_start_attempt_count
                }
            })
        } else { $null }
        post_result_strict_idle_reset = if ($runReceipt) { $runReceipt.post_result_strict_idle_reset } else { $null }
        post_reset_gdma_snapshot = if ($runReceipt) { $runReceipt.post_reset_gdma_snapshot } else { $null }
        restore_result = if ($restoreFlash) { $restoreFlash.result } else { $null }
        restore_radio_off_verified = if ($restoreFlash) { $restoreFlash.post_flash_status_verified } else { $false }
        restore_receipt = $restorePath
        candidate_flash_attempted = $candidateAttempted
        runner_exit_code = $runnerExitCode
        error = $cellError
        restore_error = $restoreFailure
        result = $result
        started_utc = $started
        finished_utc = (Get-Date).ToUniversalTime().ToString('o')
        radio_scope = if ($setupOnly) { 'radio disabled; setup-only target validation; zero DMA operations' } else { 'radio disabled; internal-memory-to-quad-PSRAM GDMA copy only; no RF receive or transmit' }
    }
    $summary | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $evidencePath 'session-summary.json') -Encoding utf8
}

Write-Output "$BoardId v4.45.0 RX_DONE pointer capture $cellPointerCaptureState $(if($setupOnly){'setup calibration'}else{'capture'}) cell $($cellName): $result; result=$exitCode; evidence=$evidencePath"
if ($exitCode -ne 0) { exit $exitCode }

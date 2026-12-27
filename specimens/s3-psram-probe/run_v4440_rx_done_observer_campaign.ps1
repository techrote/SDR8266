param(
    [string]$IdentityMap = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json',
    [string]$BoardManifest = 'evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json',
    [string]$PrivateLogRoot = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/s3-v4440-rx-done-observer'
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$python = 'C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe'
$planScript = Join-Path $PSScriptRoot 'plan_v4440_rx_done_observer.py'
$cellScript = Join-Path $PSScriptRoot 'calibrate_v4440_rx_done_observer.ps1'
$image = Join-Path $PSScriptRoot 'artifacts/s3-psram-spool-copybench-4.44.0-rx-done-observer-ab-1752-v3.19-control.bin'
$receipt = Join-Path $PSScriptRoot 'artifacts/copybench-build-receipt-4.44.0-rx-done-observer-ab-1752-v3.19-control.json'

foreach ($path in @($python, $planScript, $cellScript, $image, $receipt)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Required v4.44.0 input is missing: $path" }
}

function Update-Plan {
    $output = & $python $planScript 2>&1
    if ($LASTEXITCODE -ne 0) {
        $output | Select-Object -Last 20
        throw 'v4.44.0 plan refresh failed'
    }
    return Get-Content -LiteralPath (Join-Path $repoRoot 'evidence/offline/s3-psram-copybench-20261204-v4440-rx-done-observer-ab-plan.json') -Raw | ConvertFrom-Json
}

$plan = Update-Plan
if ($plan.physical_status -eq 'INVALID_BUILD_RECEIPT') { throw 'v4.44.0 candidate image and build receipt do not match' }

# Calibrate both enrolled boards on the exact image with the observer disabled.
# The calibrator sends setup-only rejection and admits zero DMA operations.
foreach ($board in @('S3-A','S3-B')) {
    $cellRoot = Join-Path $repoRoot "evidence/physical/auxiliary/s3-psram-copybench-20261204-v4440-rx-done-observer-setup-only-attempt01-$board/head-disabled-r1"
    $summaryPath = Join-Path $cellRoot 'session-summary.json'
    if (Test-Path -LiteralPath $cellRoot) {
        if (-not (Test-Path -LiteralPath $summaryPath -PathType Leaf)) { throw "Setup calibration exists without a final receipt: $cellRoot" }
        $summary = Get-Content -LiteralPath $summaryPath -Raw | ConvertFrom-Json
        if ($summary.result -ne 'SETUP_ONLY_RESTORED' -or
            $summary.candidate_image_sha256 -ne $plan.candidate_image_sha256 -or
            $summary.rx_done_observer_state -ne 'disabled' -or
            $summary.restore_radio_off_verified -ne $true) {
            throw "Existing setup calibration does not validate this exact v4.44.0 image: $cellRoot"
        }
        Write-Output "SETUP $board already validated and restored"
        continue
    }
    $output = & powershell -NoProfile -ExecutionPolicy Bypass -File $cellScript `
        -BoardId $board -IdentityMap $IdentityMap -BoardManifest $BoardManifest `
        -PrivateLogRoot $PrivateLogRoot 2>&1
    $exitCode = $LASTEXITCODE
    $output | ForEach-Object { Write-Output $_ }
    if ($exitCode -ne 0 -or -not (Test-Path -LiteralPath $summaryPath -PathType Leaf)) {
        throw "Exact-image setup-only calibration stopped for $board; inspect its receipt and restore state before resuming"
    }
    $summary = Get-Content -LiteralPath $summaryPath -Raw | ConvertFrom-Json
    if ($summary.result -ne 'SETUP_ONLY_RESTORED' -or
        $summary.candidate_image_sha256 -ne $plan.candidate_image_sha256 -or
        $summary.rx_done_observer_state -ne 'disabled' -or
        $summary.restore_radio_off_verified -ne $true) {
        throw "Setup calibration did not pass and restore on $board"
    }
}

$plan = Update-Plan
if ($plan.physical_status -notin @('READY_FOR_CAPTURE','CAPTURE_COMPLETE')) {
    throw "v4.44.0 capture is not admitted; plan status is $($plan.physical_status)"
}
if ($plan.physical_status -eq 'CAPTURE_COMPLETE') {
    Write-Output 'v4.44.0 capture comparison is already receipt-validated'
    exit 0
}

foreach ($item in $plan.factorial_design.schedule) {
    $board = [string]$item.board
    $cellName = [string]$item.cell
    $observerState = [string]$item.observer_state
    $cellRoot = Join-Path $repoRoot "evidence/physical/auxiliary/s3-psram-copybench-20261204-v4440-rx-done-observer-capture-attempt01-$board/$cellName"
    $summaryPath = Join-Path $cellRoot 'session-summary.json'
    if (Test-Path -LiteralPath $cellRoot) {
        if (-not (Test-Path -LiteralPath $summaryPath -PathType Leaf)) { throw "Capture path exists without a final receipt: $cellRoot" }
        $summary = Get-Content -LiteralPath $summaryPath -Raw | ConvertFrom-Json
        if ($summary.result -notin @('PASS_PREFIX_RESTORED','INCONCLUSIVE_RESTORED') -or
            $summary.candidate_image_sha256 -ne $plan.candidate_image_sha256 -or
            $summary.rx_done_observer_state -ne $observerState -or
            $summary.restore_image_sha256 -ne 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA' -or
            $summary.restore_radio_off_verified -ne $true) {
            throw "Existing capture cell is not an accepted restored result: $cellRoot"
        }
        Write-Output "SKIP $board/${cellName}: $($summary.result), restored"
        continue
    }
    $output = & powershell -NoProfile -ExecutionPolicy Bypass -File $cellScript `
        -BoardId $board -IdentityMap $IdentityMap -BoardManifest $BoardManifest `
        -PrivateLogRoot $PrivateLogRoot -Capture -CellName $cellName -ObserverState $observerState 2>&1
    $exitCode = $LASTEXITCODE
    $output | ForEach-Object { Write-Output $_ }
    if ($exitCode -ne 0 -or -not (Test-Path -LiteralPath $summaryPath -PathType Leaf)) {
        $null = Update-Plan
        throw "Capture cell $board/$cellName stopped; inspect its record and restoration before resuming"
    }
    $summary = Get-Content -LiteralPath $summaryPath -Raw | ConvertFrom-Json
    if ($summary.result -notin @('PASS_PREFIX_RESTORED','INCONCLUSIVE_RESTORED') -or
        $summary.candidate_image_sha256 -ne $plan.candidate_image_sha256 -or
        $summary.rx_done_observer_state -ne $observerState -or
        $summary.restore_image_sha256 -ne 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA' -or
        $summary.restore_radio_off_verified -ne $true) {
        throw "Capture cell $board/$cellName lacks the exact image or verified radio-off restoration"
    }
    Write-Output "DONE $board/$cellName ($observerState): $($summary.result), restored"
    $null = Update-Plan
}

$plan = Update-Plan
if ($plan.physical_status -ne 'CAPTURE_COMPLETE' -or
    $plan.physical_capture_comparison.result -ne 'RECEIPT_VALIDATED_CAPTURE_COMPARISON' -or
    $plan.physical_capture_comparison.capture_cells -ne 8) {
    throw "v4.44.0 comparison did not validate all eight restored cells; status=$($plan.physical_status)"
}
Write-Output "v4.44.0 observer A/B complete: $($plan.physical_capture_comparison.capture_cells) radio-off cells, both boards restored after each cell"

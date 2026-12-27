param(
    [ValidateSet('S3-B')][string]$BoardId = 'S3-B',
    [ValidateSet('all','1084-r0-b0','1084-r0-bm1','1085-r4-b0','1085-r4-bp1')]
    [string]$Cell = 'all',
    [string]$IdentityMap = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json',
    [string]$BoardManifest = 'evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json',
    [string]$EvidenceRoot = '',
    [string]$PrivateLogRoot = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/op651-prefix-crossover-20261203',
    [switch]$PlanOnly
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$python = 'C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe'
$flashTool = Join-Path $repoRoot 'specimens/s3-spool/tools/flash_s3_app.py'
$runner = Join-Path $PSScriptRoot 'run_op651_prefix_crossover.py'
$candidateImage = Join-Path $PSScriptRoot 'artifacts/s3-psram-spool-copybench-4.23.0-op651-prefix-crossover-ack-polling-v3.7-control.bin'
$candidateReceipt = Join-Path $PSScriptRoot 'artifacts/copybench-build-receipt-4.23.0-op651-prefix-crossover-ack-polling-v3.7-control.json'
$baselineImage = Join-Path $repoRoot 'specimens/s3-rabbit-hole/artifacts/esp-sdr-iqtel2-quad-psram-0.1.0.bin'
$baselineSha256 = 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA'
$candidateMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-op651-prefix-crossover-ack-polling-v3.7-control'

foreach ($path in @($python, $flashTool, $runner, $candidateImage, $candidateReceipt,
                    $baselineImage, $IdentityMap, (Join-Path $repoRoot $BoardManifest))) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Required input is missing: $path" }
}

$candidateBuild = Get-Content -LiteralPath $candidateReceipt -Raw | ConvertFrom-Json
$candidateSha256 = (Get-FileHash -LiteralPath $candidateImage -Algorithm SHA256).Hash.ToUpperInvariant()
if ($candidateBuild.profile -ne 's3-quad-psram-copybench-4.23.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-op651-prefix-crossover-ack-polling-v3.7-control' -or
    $candidateBuild.sha256.ToUpperInvariant() -ne $candidateSha256 -or
    $candidateBuild.radio_initialization -ne 'absent' -or
    $candidateBuild.op651_prefix_crossover_compile_definition_verified -ne $true -or
    $candidateBuild.op651_prefix_crossover_ack_polling_compile_definition_verified -ne $true) {
    throw 'Candidate image and build receipt do not match the exact radio-off v4.23 specimen'
}
if ((Get-FileHash -LiteralPath $baselineImage -Algorithm SHA256).Hash.ToUpperInvariant() -ne $baselineSha256) {
    throw 'The enrolled IQTEL2 restore image does not match its recorded baseline SHA-256'
}

$cells = @(
    [pscustomobject]@{ Name = '1084-r0-b0'; Shift = 84; Stride = 1084; Rotation = 0; Bias = 0 },
    [pscustomobject]@{ Name = '1084-r0-bm1'; Shift = 84; Stride = 1084; Rotation = 0; Bias = -1 },
    [pscustomobject]@{ Name = '1085-r4-b0'; Shift = 84; Stride = 1085; Rotation = 4; Bias = 0 },
    [pscustomobject]@{ Name = '1085-r4-bp1'; Shift = 84; Stride = 1085; Rotation = 4; Bias = 1 }
)
if ($Cell -ne 'all') { $cells = @($cells | Where-Object Name -eq $Cell) }

if ([string]::IsNullOrWhiteSpace($EvidenceRoot)) {
    $EvidenceRoot = 'evidence/physical/auxiliary/s3-psram-copybench-20261203-v423-op651-prefix-crossover-{0}' -f $BoardId
}
if ([IO.Path]::IsPathRooted($EvidenceRoot)) { throw 'EvidenceRoot must be repository-relative' }
$evidencePath = [IO.Path]::GetFullPath((Join-Path $repoRoot $EvidenceRoot))
$repoPrefix = $repoRoot.TrimEnd('\','/') + [IO.Path]::DirectorySeparatorChar
if (-not $evidencePath.StartsWith($repoPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'EvidenceRoot must resolve inside this repository'
}
if (Test-Path -LiteralPath $evidencePath) { throw "Evidence root already exists; choose a fresh path: $EvidenceRoot" }

$candidateHashLower = $candidateSha256.ToLowerInvariant()
if ($PlanOnly) {
    [ordered]@{
        schema = 'sdr8266.s3-v423-op651-prefix-plan.v1'
        board_id = $BoardId
        evidence_root = $evidencePath
        candidate_image_sha256 = $candidateSha256
        restore_image_sha256 = $baselineSha256
        candidate_capability_mode = $candidateMode
        radio_scope = 'radio disabled; PSRAM GDMA memory-copy test only'
        cells = @($cells | ForEach-Object { [ordered]@{
            name = $_.Name; shift = $_.Shift; stride = $_.Stride; pre_boundary_rotation = $_.Rotation; bias_bytes = $_.Bias
        } })
        plan_only = $true
    } | ConvertTo-Json -Depth 5
    exit 0
}

New-Item -ItemType Directory -Path $evidencePath -Force | Out-Null
$manifestPath = Join-Path $evidencePath 'session-manifest.jsonl'
$privateRunRoot = Join-Path $PrivateLogRoot ((Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssfffZ'))
New-Item -ItemType Directory -Path $privateRunRoot -Force | Out-Null

function Invoke-FlashStage {
    param(
        [string]$Stage,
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
        $flashTool,
        '--board-id', $BoardId,
        '--board-manifest', (Join-Path $repoRoot $BoardManifest),
        '--identity-map', $IdentityMap,
        '--image', $Image,
        '--sha256', $ImageHash,
        '--capability-mode', $Mode,
        '--output', $Receipt,
        '--private-log-dir', $PrivateLogs
    )
    if ($RequireCurrentMode) { $flashArgs += @('--require-current-capability-mode', $RequireCurrentMode) }
    if ($PreflightOnly) { $flashArgs += '--preflight-only' }
    $output = & $python @flashArgs 2>&1
    $exitCode = $LASTEXITCODE
    $output | Set-Content -LiteralPath $ConsoleLog -Encoding utf8
    return [pscustomobject]@{ Stage = $Stage; ExitCode = $exitCode; Output = $output }
}

$sessionExit = 0
foreach ($cellSpec in $cells) {
    $armPath = Join-Path $evidencePath $cellSpec.Name
    New-Item -ItemType Directory -Path $armPath -Force | Out-Null
    $privateArm = Join-Path $privateRunRoot $cellSpec.Name
    New-Item -ItemType Directory -Path $privateArm -Force | Out-Null
    $candidateFlashPath = Join-Path $armPath 'candidate-flash.json'
    $preflightPath = Join-Path $armPath 'pre-flash-baseline-check.json'
    $runReceiptPath = Join-Path $armPath 'prefix-run.json'
    $restoreFlashPath = Join-Path $armPath 'restore-baseline.json'
    $candidateFlash = $null
    $preflightReceipt = $null
    $runReceipt = $null
    $restoreFlash = $null
    $runnerExitCode = $null
    $candidateAttempted = $false
    $cellError = $null
    $restoreFailure = $null
    $cellStarted = (Get-Date).ToUniversalTime().ToString('o')

    try {
        $preflight = Invoke-FlashStage -Stage 'read-only-preflight' -Image $candidateImage `
            -ImageHash $candidateSha256 -Mode $candidateMode -Receipt $preflightPath `
            -PrivateLogs (Join-Path $privateArm 'preflight-esptool') `
            -ConsoleLog (Join-Path $armPath 'preflight-console.txt') `
            -RequireCurrentMode 'baseline' -PreflightOnly
        if ($preflight.ExitCode -ne 0) { throw "Radio-off baseline preflight failed (exit $($preflight.ExitCode)); no firmware write was attempted" }
        $preflightReceipt = Get-Content -LiteralPath $preflightPath -Raw | ConvertFrom-Json
        if ($preflightReceipt.result -ne 'PASS_PREFLIGHT' -or
            $preflightReceipt.pre_flash_status_verified -ne $true -or
            $preflightReceipt.pre_flash_capability_mode -ne 'baseline') {
            throw 'Read-only preflight did not verify the enrolled radio-off IQTEL2 baseline'
        }

        # From this point on the restore is mandatory, including partial/failed app writes.
        $candidateAttempted = $true
        $candidateFlash = Invoke-FlashStage -Stage 'candidate' -Image $candidateImage `
            -ImageHash $candidateSha256 -Mode $candidateMode -Receipt $candidateFlashPath `
            -PrivateLogs (Join-Path $privateArm 'candidate-esptool') `
            -ConsoleLog (Join-Path $armPath 'candidate-flash-console.txt') `
            -RequireCurrentMode 'baseline'
        if ($candidateFlash.ExitCode -ne 0) { throw "Candidate flash or identity verification failed (exit $($candidateFlash.ExitCode))" }
        if (-not (Test-Path -LiteralPath $candidateFlashPath -PathType Leaf) -or
            (Get-Content -LiteralPath $candidateFlashPath -Raw | ConvertFrom-Json).result -ne 'PASS') {
            throw 'Candidate flash did not produce a passing identity and radio-off verification receipt'
        }

        $runArgs = @(
            $runner,
            '--board-id', $BoardId,
            '--identity-map', $IdentityMap,
            '--image', $candidateImage,
            '--build-receipt', $candidateReceipt,
            '--output', $runReceiptPath,
            '--shift', [string]$cellSpec.Shift,
            '--stride', [string]$cellSpec.Stride,
            '--pre-rotation', [string]$cellSpec.Rotation,
            '--bias-bytes', [string]$cellSpec.Bias
        )
        $runnerOutput = & $python @runArgs 2>&1
        $runnerExitCode = $LASTEXITCODE
        $runnerOutput | Set-Content -LiteralPath (Join-Path $armPath 'prefix-run-console.txt') -Encoding utf8
        if (Test-Path -LiteralPath $runReceiptPath -PathType Leaf) {
            $runReceipt = Get-Content -LiteralPath $runReceiptPath -Raw | ConvertFrom-Json
        }
        if ($null -eq $runReceipt) { throw 'Prefix runner produced no machine-readable result' }
        if ($runReceipt.result -notin @('PASS_PREFIX','INCONCLUSIVE')) {
            throw "Prefix run returned $($runReceipt.result)"
        }
        if ($runReceipt.image_sha256 -ne $candidateSha256) {
            throw 'Prefix receipt image identity differs from the flashed candidate'
        }
    }
    catch {
        $cellError = $_.Exception.Message
        $sessionExit = 1
    }
    finally {
        if ($candidateAttempted) {
            try {
                $restoreFlash = Invoke-FlashStage -Stage 'restore' -Image $baselineImage `
                    -ImageHash $baselineSha256 -Mode 'baseline' -Receipt $restoreFlashPath `
                    -PrivateLogs (Join-Path $privateArm 'restore-esptool') `
                    -ConsoleLog (Join-Path $armPath 'restore-console.txt')
                if ($restoreFlash.ExitCode -ne 0) {
                    $sessionExit = 2
                    $restoreFailure = "Baseline restore failed (exit $($restoreFlash.ExitCode)); inspect $restoreFlashPath and private restore logs"
                } elseif (-not (Test-Path -LiteralPath $restoreFlashPath -PathType Leaf) -or
                    (Get-Content -LiteralPath $restoreFlashPath -Raw | ConvertFrom-Json).result -ne 'PASS') {
                    $sessionExit = 2
                    $restoreFailure = 'Baseline restore lacks a passing post-flash radio-off receipt'
                }
            }
            catch {
                $sessionExit = 2
                $restoreFailure = $_.Exception.Message
            }
        }

        if (Test-Path -LiteralPath $candidateFlashPath -PathType Leaf) {
            $candidateFlash = Get-Content -LiteralPath $candidateFlashPath -Raw | ConvertFrom-Json
        }
        if (Test-Path -LiteralPath $preflightPath -PathType Leaf) {
            $preflightReceipt = Get-Content -LiteralPath $preflightPath -Raw | ConvertFrom-Json
        }
        if (Test-Path -LiteralPath $runReceiptPath -PathType Leaf) {
            $runReceipt = Get-Content -LiteralPath $runReceiptPath -Raw | ConvertFrom-Json
        }
        if (Test-Path -LiteralPath $restoreFlashPath -PathType Leaf) {
            $restoreFlash = Get-Content -LiteralPath $restoreFlashPath -Raw | ConvertFrom-Json
        }
        $cellResult = if (-not $candidateAttempted -and $null -ne $cellError) { 'PREFLIGHT_BLOCKED_NO_WRITE' } elseif ($sessionExit -eq 2) { 'RESTORE_FAILED' } elseif ($null -ne $cellError) { 'FAIL_RESTORED_OR_UNVERIFIED' } elseif (
            $null -ne $candidateFlash -and $candidateFlash.result -eq 'PASS' -and
            $null -ne $runReceipt -and $runReceipt.result -eq 'PASS_PREFIX' -and
            $null -ne $restoreFlash -and $restoreFlash.result -eq 'PASS') { 'PASS_PREFIX_RESTORED' } elseif (
            $null -ne $candidateFlash -and $candidateFlash.result -eq 'PASS' -and
            $null -ne $runReceipt -and $runReceipt.result -eq 'INCONCLUSIVE' -and
            $null -ne $restoreFlash -and $restoreFlash.result -eq 'PASS') { 'INCONCLUSIVE_RESTORED' } else { 'FAIL_RESTORED_OR_UNVERIFIED' }
        $summary = [ordered]@{
            schema = 'sdr8266.s3-v423-op651-prefix-session-cell.v1'
            board_id = $BoardId
            cell = $cellSpec.Name
            configuration = [ordered]@{ shift = $cellSpec.Shift; stride = $cellSpec.Stride; pre_boundary_rotation = $cellSpec.Rotation; operation_651_bias_bytes = $cellSpec.Bias }
            candidate_image_sha256 = $candidateSha256
            restore_image_sha256 = $baselineSha256
            preflight_result = if ($null -ne $preflightReceipt) { $preflightReceipt.result } else { $null }
            preflight_receipt = $preflightPath
            candidate_flash_result = if ($null -ne $candidateFlash) { $candidateFlash.result } else { $null }
            candidate_flash_receipt = $candidateFlashPath
            prefix_result = if ($null -ne $runReceipt) { $runReceipt.result } else { $null }
            prefix_device_completion_result = if ($null -ne $runReceipt) { $runReceipt.device_completion_result } else { $null }
            prefix_copy_integrity_result = if ($null -ne $runReceipt) { $runReceipt.copy_integrity_result } else { $null }
            prefix_receipt = $runReceiptPath
            restore_result = if ($null -ne $restoreFlash) { $restoreFlash.result } else { $null }
            restore_radio_off_verified = if ($null -ne $restoreFlash) { $restoreFlash.post_flash_status_verified } else { $false }
            restore_receipt = $restoreFlashPath
            uart_transcript = if ($null -ne $runReceipt) { $runReceipt.uart_transcript } else { $null }
            candidate_flash_attempted = $candidateAttempted
            runner_exit_code = $runnerExitCode
            error = $cellError
            restore_error = if ($restoreFailure) { $restoreFailure } else { $null }
            result = $cellResult
            started_utc = $cellStarted
            finished_utc = (Get-Date).ToUniversalTime().ToString('o')
            radio_scope = 'radio disabled; PSRAM GDMA memory-copy test only'
        }
        $summaryPath = Join-Path $armPath 'session-summary.json'
        if (Test-Path -LiteralPath $summaryPath) { throw "Refusing to overwrite session summary $summaryPath" }
        $summary | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $summaryPath -Encoding utf8
        $summary | ConvertTo-Json -Compress -Depth 8 | Add-Content -LiteralPath $manifestPath -Encoding utf8
        Write-Output "Cell $($cellSpec.Name): $cellResult; candidate=$($summary.candidate_flash_result), run=$($summary.prefix_result), restore=$($summary.restore_result)."
        if ($sessionExit -eq 2) { throw $restoreFailure }
        if ($cellResult -eq 'FAIL_RESTORED_OR_UNVERIFIED') { $sessionExit = 1 }
    }

    if ($sessionExit -ne 0) { break }
}

if ($sessionExit -ne 0) { throw "Operation-651 crossover stopped with status $sessionExit; inspect $evidencePath" }
Write-Output "Completed $($cells.Count) operation-651 prefix crossover cell(s). Evidence: $evidencePath"

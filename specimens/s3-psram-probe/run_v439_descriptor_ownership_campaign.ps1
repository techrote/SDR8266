param(
    [string]$IdentityMap = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json',
    [string]$BoardManifest = 'evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json',
    [string]$PrivateLogRoot = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/s3-v439-descriptor-ownership-1752',
    [string[]]$Boards = @('S3-A','S3-B')
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$python = 'C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe'
$planScript = Join-Path $PSScriptRoot 'plan_v439_descriptor_ownership_1752.py'
$cellScript = Join-Path $PSScriptRoot 'calibrate_v439_descriptor_ownership.ps1'
$planPath = Join-Path $repoRoot 'evidence/offline/s3-psram-copybench-20261203-v439-descriptor-ownership-1752-plan.json'
$captureRootBase = Join-Path $repoRoot 'evidence/physical/auxiliary/s3-psram-copybench-20261203-v439-descriptor-ownership-1752-capture-attempt01'

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw "Pinned Python is missing: $python" }
if (-not (Test-Path -LiteralPath $planScript -PathType Leaf)) { throw "Plan generator is missing: $planScript" }
if (-not (Test-Path -LiteralPath $cellScript -PathType Leaf)) { throw "Cell runner is missing: $cellScript" }
if (-not (Test-Path -LiteralPath $planPath -PathType Leaf)) {
    $planOutput = & $python $planScript 2>&1
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $planPath -PathType Leaf)) {
        $planOutput | Select-Object -Last 12
        throw 'v4.39 plan generation failed'
    }
}
$plan = Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
if ($plan.physical_status -ne 'READY_FOR_CAPTURE' -or
    $plan.physical_target_calibration.result -ne 'PASS_BOTH_BOARD_SETUP_ONLY_CALIBRATION' -or
    $plan.candidate_image_sha256 -ne 'AFE712D6BC0B2A1AAAA01FD8F12307B0F8602D2438B73275EEF668DB726392D8') {
    throw 'Both exact-image setup-only calibrations and radio-off restoration are mandatory before DMA capture'
}
if ($Boards | Where-Object { $_ -notin @('S3-A','S3-B') }) { throw 'Boards must be selected from S3-A and S3-B' }
New-Item -ItemType Directory -Path (Split-Path -Parent $captureRootBase) -Force | Out-Null

$processed = 0
$skipped = 0
foreach ($board in $Boards) {
    $boardCells = $plan.factorial_design.schedule.PSObject.Properties[$board].Value
    foreach ($cellName in $boardCells) {
        $boardCaptureRoot = "$captureRootBase-$board"
        $cellRoot = Join-Path $boardCaptureRoot $cellName
        $summaryPath = Join-Path $cellRoot 'session-summary.json'
        if (Test-Path -LiteralPath $cellRoot) {
            if (-not (Test-Path -LiteralPath $summaryPath -PathType Leaf)) {
                throw "Cell path exists without a final receipt; refusing overwrite: $cellRoot"
            }
            $summary = Get-Content -LiteralPath $summaryPath -Raw | ConvertFrom-Json
            if ($summary.result -notin @('PASS_PREFIX_RESTORED','INCONCLUSIVE_RESTORED') -or
                $summary.candidate_image_sha256 -ne $plan.candidate_image_sha256 -or
                $summary.restore_image_sha256 -ne 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA' -or
                $summary.restore_radio_off_verified -ne $true) {
                throw "Existing cell receipt is not an accepted restored result: $cellRoot"
            }
            "SKIP $board/$cellName $($summary.result): verified image restore"
            $skipped++
            continue
        }
        $arguments = @(
            '-NoProfile','-ExecutionPolicy','Bypass','-File',$cellScript,
            '-BoardId',$board,'-IdentityMap',$IdentityMap,'-BoardManifest',$BoardManifest,
            '-PrivateLogRoot',$PrivateLogRoot,'-Capture','-CellName',$cellName
        )
        $cellOutput = & powershell @arguments 2>&1
        $cellExit = $LASTEXITCODE
        $cellOutput | ForEach-Object { Write-Output $_ }
        if ($cellExit -ne 0 -or -not (Test-Path -LiteralPath $summaryPath -PathType Leaf)) {
            throw "Cell $board/$cellName stopped with exit $cellExit; inspect its receipt and restore evidence before continuing"
        }
        $summary = Get-Content -LiteralPath $summaryPath -Raw | ConvertFrom-Json
        if ($summary.result -notin @('PASS_PREFIX_RESTORED','INCONCLUSIVE_RESTORED') -or
            $summary.candidate_image_sha256 -ne $plan.candidate_image_sha256 -or
            $summary.restore_image_sha256 -ne 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA' -or
            $summary.restore_radio_off_verified -ne $true) {
            throw "Cell $board/$cellName lacks the exact candidate or verified radio-off restore: $cellRoot"
        }
        "DONE $board/$cellName $($summary.result); restore=$($summary.restore_result)"
        $processed++
    }
}
Write-Output "v4.39 capture campaign complete or resumed; new=$processed, verified existing=$skipped, root=$captureRootBase-S3-A and -S3-B"

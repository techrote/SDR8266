param(
    [ValidateSet('S3-A','S3-B')][string]$BoardId = 'S3-B',
    [ValidateSet('all','1084-r0','1084-r4','1085-r0','1085-r4','grouped','alternating','early','late','head')]
    [string]$Cell = 'all',
    [string]$IdentityMap = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json',
    [string]$BoardManifest = 'evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json',
    [string]$EvidenceRoot = '',
    [string]$PrivateLogRoot = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/op651-prefix-crossover-20261203',
    [switch]$MatchedPredecessor,
    [switch]$LocalHistoryOrder,
    [switch]$HistoryWindowRelocation,
    [switch]$HeadPitchWindow,
    [switch]$RuntimeHistoryWindowCrossover,
    [switch]$RuntimeHistoryWindowPreStart1752Crossover,
    [switch]$RuntimeHistoryWindowPostStart1752Crossover,
    [switch]$RuntimeHistoryWindowPreTxRxFifo1752Crossover,
    [switch]$RuntimeHistoryWindowTxStartRxFifo1752Crossover,
    [switch]$RuntimeHistoryWindowTxUnlockRxFifo1752Crossover,
    [switch]$RuntimeHistoryWindowTxReturnRxFifo1752Crossover,
    [switch]$RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover,
    [switch]$RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover,
    [switch]$RuntimeHistoryWindowTxPreUnlockObserverAb1752Crossover,
    [ValidateSet('enabled','disabled')][string]$TxPreUnlockObserver = 'disabled',
    [switch]$SetupOnly,
    [switch]$PlanOnly
)

$ErrorActionPreference = 'Stop'
$ObserverAb1752 = [bool]$RuntimeHistoryWindowTxPreUnlockObserverAb1752Crossover
$RequestedV437 = [bool]$RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover
if ($ObserverAb1752 -and $RequestedV437) { throw 'Select either v4.37 or the v4.38 observer A/B profile, not both' }
if ($ObserverAb1752) { $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover = $true }
$RuntimeHistoryWindowMode = $RuntimeHistoryWindowCrossover -or $RuntimeHistoryWindowPreStart1752Crossover -or $RuntimeHistoryWindowPostStart1752Crossover -or $RuntimeHistoryWindowPreTxRxFifo1752Crossover -or $RuntimeHistoryWindowTxStartRxFifo1752Crossover -or $RuntimeHistoryWindowTxUnlockRxFifo1752Crossover -or $RuntimeHistoryWindowTxReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$python = 'C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe'
$flashTool = Join-Path $repoRoot 'specimens/s3-spool/tools/flash_s3_app.py'
$runner = Join-Path $PSScriptRoot 'run_op651_prefix_crossover.py'
$candidateProfile = if ($RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) {
    's3-quad-psram-copybench-4.37.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control'
} elseif ($RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover) {
    's3-quad-psram-copybench-4.36.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control'
} elseif ($RuntimeHistoryWindowTxReturnRxFifo1752Crossover) {
    's3-quad-psram-copybench-4.35.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control'
} elseif ($RuntimeHistoryWindowTxUnlockRxFifo1752Crossover) {
    's3-quad-psram-copybench-4.34.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control'
} elseif ($RuntimeHistoryWindowTxStartRxFifo1752Crossover) {
    's3-quad-psram-copybench-4.33.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control'
} elseif ($RuntimeHistoryWindowPreTxRxFifo1752Crossover) {
    's3-quad-psram-copybench-4.32.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control'
} elseif ($RuntimeHistoryWindowPostStart1752Crossover) {
    's3-quad-psram-copybench-4.31.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-poststart-1752-capture-v3.9-control'
} elseif ($RuntimeHistoryWindowPreStart1752Crossover) {
    's3-quad-psram-copybench-4.30.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-prestart-1752-capture-v3.8-control'
} elseif ($RuntimeHistoryWindowCrossover) {
    's3-quad-psram-copybench-4.29.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-crossover-v3.7-control'
} elseif ($HeadPitchWindow) {
    's3-quad-psram-copybench-4.28.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-head-pitch-window-v3.7-control'
} elseif ($HistoryWindowRelocation) {
    's3-quad-psram-copybench-4.27.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-history-window-relocation-v3.7-control'
} elseif ($LocalHistoryOrder) {
    's3-quad-psram-copybench-4.26.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-local-history-order-crossover-v3.7-control'
} elseif ($MatchedPredecessor) {
    's3-quad-psram-copybench-4.25.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op651-op652-matched-predecessor-crossover-v3.7-control'
} else {
    's3-quad-psram-copybench-4.24.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op652-target-op651-prefix-crossover-v3.7-control'
}
if ($ObserverAb1752) {
    $candidateProfile = 's3-quad-psram-copybench-4.38.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-observer-ab-1752-capture-v3.16-control'
}
$candidateImageName = if ($RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) {
    's3-psram-spool-copybench-4.37.0-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control.bin'
} elseif ($RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover) {
    's3-psram-spool-copybench-4.36.0-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control.bin'
} elseif ($RuntimeHistoryWindowTxReturnRxFifo1752Crossover) {
    's3-psram-spool-copybench-4.35.0-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control.bin'
} elseif ($RuntimeHistoryWindowTxUnlockRxFifo1752Crossover) {
    's3-psram-spool-copybench-4.34.0-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control.bin'
} elseif ($RuntimeHistoryWindowTxStartRxFifo1752Crossover) {
    's3-psram-spool-copybench-4.33.0-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control.bin'
} elseif ($RuntimeHistoryWindowPreTxRxFifo1752Crossover) {
    's3-psram-spool-copybench-4.32.0-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control.bin'
} elseif ($RuntimeHistoryWindowPostStart1752Crossover) {
    's3-psram-spool-copybench-4.31.0-op651-runtime-history-window-poststart-1752-capture-v3.9-control.bin'
} elseif ($RuntimeHistoryWindowPreStart1752Crossover) {
    's3-psram-spool-copybench-4.30.0-op651-runtime-history-window-prestart-1752-capture-v3.8-control.bin'
} elseif ($RuntimeHistoryWindowCrossover) {
    's3-psram-spool-copybench-4.29.0-op651-runtime-history-window-crossover-v3.7-control.bin'
} elseif ($HeadPitchWindow) {
    's3-psram-spool-copybench-4.28.0-op651-head-pitch-window-v3.7-control.bin'
} elseif ($HistoryWindowRelocation) {
    's3-psram-spool-copybench-4.27.0-op651-history-window-relocation-v3.7-control.bin'
} elseif ($LocalHistoryOrder) {
    's3-psram-spool-copybench-4.26.0-op651-local-history-order-crossover-v3.7-control.bin'
} elseif ($MatchedPredecessor) {
    's3-psram-spool-copybench-4.25.0-op651-matched-predecessor-crossover-v3.7-control.bin'
} else {
    's3-psram-spool-copybench-4.24.0-op651-fixed-target-crossover-v3.7-control.bin'
}
if ($ObserverAb1752) { $candidateImageName = 's3-psram-spool-copybench-4.38.0-op651-tx-pre-unlock-observer-ab-1752-v3.16-control.bin' }
$candidateReceiptName = if ($RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) {
    'copybench-build-receipt-4.37.0-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control.json'
} elseif ($RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover) {
    'copybench-build-receipt-4.36.0-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control.json'
} elseif ($RuntimeHistoryWindowTxReturnRxFifo1752Crossover) {
    'copybench-build-receipt-4.35.0-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control.json'
} elseif ($RuntimeHistoryWindowTxUnlockRxFifo1752Crossover) {
    'copybench-build-receipt-4.34.0-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control.json'
} elseif ($RuntimeHistoryWindowTxStartRxFifo1752Crossover) {
    'copybench-build-receipt-4.33.0-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control.json'
} elseif ($RuntimeHistoryWindowPreTxRxFifo1752Crossover) {
    'copybench-build-receipt-4.32.0-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control.json'
} elseif ($RuntimeHistoryWindowPostStart1752Crossover) {
    'copybench-build-receipt-4.31.0-op651-runtime-history-window-poststart-1752-capture-v3.9-control.json'
} elseif ($RuntimeHistoryWindowPreStart1752Crossover) {
    'copybench-build-receipt-4.30.0-op651-runtime-history-window-prestart-1752-capture-v3.8-control.json'
} elseif ($RuntimeHistoryWindowCrossover) {
    'copybench-build-receipt-4.29.0-op651-runtime-history-window-crossover-v3.7-control.json'
} elseif ($HeadPitchWindow) {
    'copybench-build-receipt-4.28.0-op651-head-pitch-window-v3.7-control.json'
} elseif ($HistoryWindowRelocation) {
    'copybench-build-receipt-4.27.0-op651-history-window-relocation-v3.7-control.json'
} elseif ($LocalHistoryOrder) {
    'copybench-build-receipt-4.26.0-op651-local-history-order-crossover-v3.7-control.json'
} elseif ($MatchedPredecessor) {
    'copybench-build-receipt-4.25.0-op651-matched-predecessor-crossover-v3.7-control.json'
} else {
    'copybench-build-receipt-4.24.0-op651-fixed-target-crossover-v3.7-control.json'
}
if ($ObserverAb1752) { $candidateReceiptName = 'copybench-build-receipt-4.38.0-op651-tx-pre-unlock-observer-ab-1752-v3.16-control.json' }
$candidateImage = Join-Path $PSScriptRoot "artifacts/$candidateImageName"
$candidateReceipt = Join-Path $PSScriptRoot "artifacts/$candidateReceiptName"
$baselineImage = Join-Path $repoRoot 'specimens/s3-rabbit-hole/artifacts/esp-sdr-iqtel2-quad-psram-0.1.0.bin'
$baselineSha256 = 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA'
$candidateMode = if ($RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) {
    'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control'
} elseif ($RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover) {
    'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control'
} elseif ($RuntimeHistoryWindowTxReturnRxFifo1752Crossover) {
    'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control'
} elseif ($RuntimeHistoryWindowTxUnlockRxFifo1752Crossover) {
    'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control'
} elseif ($RuntimeHistoryWindowTxStartRxFifo1752Crossover) {
    'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control'
} elseif ($RuntimeHistoryWindowPreTxRxFifo1752Crossover) {
    'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control'
} elseif ($RuntimeHistoryWindowPostStart1752Crossover) {
    'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-poststart-1752-capture-v3.9-control'
} elseif ($RuntimeHistoryWindowPreStart1752Crossover) {
    'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-prestart-1752-capture-v3.8-control'
} elseif ($RuntimeHistoryWindowCrossover) {
    'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-crossover-v3.7-control'
} elseif ($HeadPitchWindow) {
    'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-head-pitch-window-v3.7-control'
} elseif ($HistoryWindowRelocation) {
    'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-history-window-relocation-v3.7-control'
} elseif ($LocalHistoryOrder) {
    'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-local-history-order-crossover-v3.7-control'
} elseif ($MatchedPredecessor) {
    'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op651-op652-matched-predecessor-crossover-v3.7-control'
} else {
    'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op652-target-op651-prefix-crossover-v3.7-control'
}
if ($ObserverAb1752) {
    $candidateMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-observer-ab-1752-capture-v3.16-control'
}
$fixedTargetAddress = if ($RuntimeHistoryWindowTxUnlockRxFifo1752Crossover -or $RuntimeHistoryWindowTxReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) { '0x3c0ee4fc' } else { '0x3c0de4fc' }
$selectedFixedTargetProfiles = @()
if ($MatchedPredecessor) { $selectedFixedTargetProfiles += 'v4.25' }
if ($LocalHistoryOrder) { $selectedFixedTargetProfiles += 'v4.26' }
if ($HistoryWindowRelocation) { $selectedFixedTargetProfiles += 'v4.27' }
if ($HeadPitchWindow) { $selectedFixedTargetProfiles += 'v4.28' }
if ($RuntimeHistoryWindowCrossover) { $selectedFixedTargetProfiles += 'v4.29' }
if ($RuntimeHistoryWindowPreStart1752Crossover) { $selectedFixedTargetProfiles += 'v4.30' }
if ($RuntimeHistoryWindowPostStart1752Crossover) { $selectedFixedTargetProfiles += 'v4.31' }
if ($RuntimeHistoryWindowPreTxRxFifo1752Crossover) { $selectedFixedTargetProfiles += 'v4.32' }
if ($RuntimeHistoryWindowTxStartRxFifo1752Crossover) { $selectedFixedTargetProfiles += 'v4.33' }
if ($RuntimeHistoryWindowTxUnlockRxFifo1752Crossover) { $selectedFixedTargetProfiles += 'v4.34' }
if ($RuntimeHistoryWindowTxReturnRxFifo1752Crossover) { $selectedFixedTargetProfiles += 'v4.35' }
if ($RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover) { $selectedFixedTargetProfiles += 'v4.36' }
if ($ObserverAb1752) { $selectedFixedTargetProfiles += 'v4.38' }
elseif ($RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) { $selectedFixedTargetProfiles += 'v4.37' }
if ($selectedFixedTargetProfiles.Count -gt 1) {
    throw 'Select one fixed-target profile from v4.25 through v4.38'
}
if (-not $LocalHistoryOrder -and $Cell -in @('grouped','alternating')) {
    throw 'grouped/alternating cells require -LocalHistoryOrder'
}
if (-not $HistoryWindowRelocation -and -not $RuntimeHistoryWindowMode -and $Cell -in @('early','late')) {
    throw 'early/late cells require -HistoryWindowRelocation'
}
if ($HistoryWindowRelocation -and $Cell -in @('grouped','alternating')) {
    throw 'v4.27 history-window cells are early/late'
}
if (-not $HeadPitchWindow -and -not $RuntimeHistoryWindowMode -and $Cell -eq 'head') {
    throw 'the head cell requires -HeadPitchWindow'
}
if ($HeadPitchWindow -and $Cell -notin @('all','head')) {
    throw 'v4.28 contains only the head pitch-window cell'
}
if ($RuntimeHistoryWindowMode -and $Cell -notin @('all','head','early','late')) {
    throw 'v4.29-v4.38 runtime history-window cells are head, early, or late'
}
if ($SetupOnly -and -not ($RuntimeHistoryWindowTxReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover)) {
    throw '-SetupOnly is registered only for the v4.35-v4.38 TX-pre/unlock RX FIFO experiments'
}
if ($MatchedPredecessor -and
    $PrivateLogRoot -eq 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/op651-prefix-crossover-20261203') {
    $PrivateLogRoot = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/op651-matched-predecessor-{0}-20261203' -f $BoardId
}
if ($HistoryWindowRelocation -and
    $PrivateLogRoot -eq 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/op651-prefix-crossover-20261203') {
    $PrivateLogRoot = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/op651-history-window-relocation-{0}-20261203' -f $BoardId
}
if ($HeadPitchWindow -and
    $PrivateLogRoot -eq 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/op651-prefix-crossover-20261203') {
    $PrivateLogRoot = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/op651-head-pitch-window-{0}-20261203' -f $BoardId
}
if ($RuntimeHistoryWindowMode -and
    $PrivateLogRoot -eq 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/op651-prefix-crossover-20261203') {
    $versionRoot = if ($ObserverAb1752) { 'op651-runtime-history-tx-pre-unlock-observer-ab1752' } elseif ($RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) { 'op651-runtime-history-tx-pre-unlock-rx-fifo1752' } elseif ($RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover) { 'op651-runtime-history-tx-pre-return-rx-fifo1752' } elseif ($RuntimeHistoryWindowTxReturnRxFifo1752Crossover) { 'op651-runtime-history-tx-return-rx-fifo1752' } elseif ($RuntimeHistoryWindowTxUnlockRxFifo1752Crossover) { 'op651-runtime-history-tx-unlock-rx-fifo1752' } elseif ($RuntimeHistoryWindowTxStartRxFifo1752Crossover) { 'op651-runtime-history-tx-start-rx-fifo1752' } elseif ($RuntimeHistoryWindowPreTxRxFifo1752Crossover) { 'op651-runtime-history-pretx-rx-fifo1752' } elseif ($RuntimeHistoryWindowPostStart1752Crossover) { 'op651-runtime-history-poststart1752' } elseif ($RuntimeHistoryWindowPreStart1752Crossover) { 'op651-runtime-history-prestart1752' } else { 'op651-runtime-history-window' }
    $PrivateLogRoot = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/{0}-{1}-20261203' -f $versionRoot, $BoardId
}

foreach ($path in @($python, $flashTool, $runner, $candidateImage, $candidateReceipt,
                    $baselineImage, $IdentityMap, (Join-Path $repoRoot $BoardManifest))) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Required input is missing: $path" }
}

$candidateBuild = Get-Content -LiteralPath $candidateReceipt -Raw | ConvertFrom-Json
$candidateSha256 = (Get-FileHash -LiteralPath $candidateImage -Algorithm SHA256).Hash.ToUpperInvariant()
if ($candidateBuild.profile -ne $candidateProfile -or
    $candidateBuild.sha256.ToUpperInvariant() -ne $candidateSha256 -or
    $candidateBuild.radio_initialization -ne 'absent' -or
    $candidateBuild.op651_prefix_crossover_compile_definition_verified -ne $true -or
    $candidateBuild.op651_prefix_crossover_ack_polling_compile_definition_verified -ne $true -or
    $candidateBuild.op651_fixed_target_crossover_compile_definition_verified -ne $true -or
    ($MatchedPredecessor -and ($candidateBuild.op651_matched_predecessor_crossover_control_instrumentation -ne $true -or
     $candidateBuild.op651_matched_predecessor_crossover_compile_definition_verified -ne $true)) -or
    ($LocalHistoryOrder -and ($candidateBuild.op651_local_history_order_crossover_control_instrumentation -ne $true -or
     $candidateBuild.op651_local_history_order_crossover_compile_definition_verified -ne $true)) -or
    ($HistoryWindowRelocation -and ($candidateBuild.op651_history_window_relocation_control_instrumentation -ne $true -or
     $candidateBuild.op651_history_window_relocation_compile_definition_verified -ne $true)) -or
    ($HeadPitchWindow -and ($candidateBuild.op651_head_pitch_window_control_instrumentation -ne $true -or
     $candidateBuild.op651_head_pitch_window_compile_definition_verified -ne $true)) -or
    ($RuntimeHistoryWindowMode -and ($candidateBuild.op651_runtime_history_window_crossover_control_instrumentation -ne $true -or
     $candidateBuild.op651_runtime_history_window_crossover_compile_definition_verified -ne $true)) -or
    (($RuntimeHistoryWindowPreStart1752Crossover -or $RuntimeHistoryWindowPostStart1752Crossover -or $RuntimeHistoryWindowPreTxRxFifo1752Crossover -or $RuntimeHistoryWindowTxStartRxFifo1752Crossover -or $RuntimeHistoryWindowTxUnlockRxFifo1752Crossover -or $RuntimeHistoryWindowTxReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) -and ($candidateBuild.op651_runtime_history_window_prestart_1752_control_instrumentation -ne $true -or
     $candidateBuild.op651_runtime_history_window_prestart_1752_compile_definition_verified -ne $true)) -or
    (($RuntimeHistoryWindowPostStart1752Crossover -or $RuntimeHistoryWindowPreTxRxFifo1752Crossover -or $RuntimeHistoryWindowTxStartRxFifo1752Crossover -or $RuntimeHistoryWindowTxUnlockRxFifo1752Crossover -or $RuntimeHistoryWindowTxReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) -and ($candidateBuild.op651_runtime_history_window_poststart_1752_control_instrumentation -ne $true -or
     $candidateBuild.op651_runtime_history_window_poststart_1752_compile_definition_verified -ne $true))) {
    throw 'Candidate image and build receipt do not match the selected exact radio-off fixed-target specimen'
}
if (($RuntimeHistoryWindowPreTxRxFifo1752Crossover -or $RuntimeHistoryWindowTxStartRxFifo1752Crossover -or $RuntimeHistoryWindowTxUnlockRxFifo1752Crossover -or $RuntimeHistoryWindowTxReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) -and
    ($candidateBuild.op651_runtime_history_window_pre_tx_rx_fifo_1752_control_instrumentation -ne $true -or
     $candidateBuild.op651_runtime_history_window_pre_tx_rx_fifo_1752_compile_definition_verified -ne $true)) {
    throw 'Candidate image and build receipt do not expose the v4.32 pre-TX RX FIFO snapshot'
}
if (($RuntimeHistoryWindowTxStartRxFifo1752Crossover -or $RuntimeHistoryWindowTxUnlockRxFifo1752Crossover -or $RuntimeHistoryWindowTxReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) -and
    ($candidateBuild.op651_runtime_history_window_tx_start_rx_fifo_1752_control_instrumentation -ne $true -or
     $candidateBuild.op651_runtime_history_window_tx_start_rx_fifo_1752_compile_definition_verified -ne $true)) {
    throw 'Candidate image and build receipt do not expose the v4.33 TX-start RX FIFO sample'
}
if (($RuntimeHistoryWindowTxUnlockRxFifo1752Crossover -or $RuntimeHistoryWindowTxReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) -and
    ($candidateBuild.op651_runtime_history_window_tx_start_rx_fifo_1752_control_instrumentation -ne $true -or
     $candidateBuild.op651_runtime_history_window_tx_start_rx_fifo_1752_compile_definition_verified -ne $true)) {
    throw 'Candidate image and build receipt do not retain the v4.33 inside-TX-start RX FIFO sample'
}
if (($RuntimeHistoryWindowTxUnlockRxFifo1752Crossover -or $RuntimeHistoryWindowTxReturnRxFifo1752Crossover) -and
    ($candidateBuild.op651_runtime_history_window_tx_unlock_rx_fifo_1752_control_instrumentation -ne $true -or
     $candidateBuild.op651_runtime_history_window_tx_unlock_rx_fifo_1752_compile_definition_verified -ne $true)) {
    throw 'Candidate image and build receipt do not expose the v4.34 TX-unlock RX FIFO sample'
}
if (($RuntimeHistoryWindowTxReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) -and
    ($candidateBuild.op651_runtime_history_window_tx_return_rx_fifo_1752_control_instrumentation -ne $true -or
     $candidateBuild.op651_runtime_history_window_tx_return_rx_fifo_1752_compile_definition_verified -ne $true)) {
    throw 'Candidate image and build receipt do not expose the v4.35 TX-return RX FIFO sample'
}
if (($RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) -and
    ($candidateBuild.op651_runtime_history_window_tx_pre_return_rx_fifo_1752_control_instrumentation -ne $true -or
     $candidateBuild.op651_runtime_history_window_tx_pre_return_rx_fifo_1752_compile_definition_verified -ne $true)) {
    throw 'Candidate image and build receipt do not expose the v4.36 pre-return RX FIFO sample'
}
if ($RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover -and
    ($candidateBuild.op651_runtime_history_window_tx_pre_unlock_rx_fifo_1752_control_instrumentation -ne $true -or
     $candidateBuild.op651_runtime_history_window_tx_pre_unlock_rx_fifo_1752_compile_definition_verified -ne $true)) {
    throw 'Candidate image and build receipt do not expose the v4.37 pre-unlock RX FIFO sample'
}
if ($ObserverAb1752 -and
    ($candidateBuild.op651_runtime_history_window_tx_pre_unlock_observer_ab_1752_control_instrumentation -ne $true -or
     $candidateBuild.op651_runtime_history_window_tx_pre_unlock_observer_ab_1752_compile_definition_verified -ne $true)) {
    throw 'Candidate image and build receipt do not expose the v4.38 idle-selectable observer control'
}
if ((Get-FileHash -LiteralPath $baselineImage -Algorithm SHA256).Hash.ToUpperInvariant() -ne $baselineSha256) {
    throw 'The enrolled IQTEL2 restore image does not match its recorded baseline SHA-256'
}

$cells = if ($RuntimeHistoryWindowMode) {
$runtimeOrder = if ($ObserverAb1752) {
    if ($BoardId -eq 'S3-A') {
        @(
            [pscustomobject]@{ Name = 'head-r1-on'; HistoryOrder = 'head'; ObserverState = 'enabled' },
            [pscustomobject]@{ Name = 'head-r1-off'; HistoryOrder = 'head'; ObserverState = 'disabled' },
            [pscustomobject]@{ Name = 'early-r1-off'; HistoryOrder = 'early'; ObserverState = 'disabled' },
            [pscustomobject]@{ Name = 'early-r1-on'; HistoryOrder = 'early'; ObserverState = 'enabled' },
            [pscustomobject]@{ Name = 'late-r1-on'; HistoryOrder = 'late'; ObserverState = 'enabled' },
            [pscustomobject]@{ Name = 'late-r1-off'; HistoryOrder = 'late'; ObserverState = 'disabled' },
            [pscustomobject]@{ Name = 'head-r2-off'; HistoryOrder = 'head'; ObserverState = 'disabled' },
            [pscustomobject]@{ Name = 'head-r2-on'; HistoryOrder = 'head'; ObserverState = 'enabled' },
            [pscustomobject]@{ Name = 'early-r2-on'; HistoryOrder = 'early'; ObserverState = 'enabled' },
            [pscustomobject]@{ Name = 'early-r2-off'; HistoryOrder = 'early'; ObserverState = 'disabled' },
            [pscustomobject]@{ Name = 'late-r2-off'; HistoryOrder = 'late'; ObserverState = 'disabled' },
            [pscustomobject]@{ Name = 'late-r2-on'; HistoryOrder = 'late'; ObserverState = 'enabled' }
        )
    } else {
        @(
            [pscustomobject]@{ Name = 'head-r1-off'; HistoryOrder = 'head'; ObserverState = 'disabled' },
            [pscustomobject]@{ Name = 'head-r1-on'; HistoryOrder = 'head'; ObserverState = 'enabled' },
            [pscustomobject]@{ Name = 'early-r1-on'; HistoryOrder = 'early'; ObserverState = 'enabled' },
            [pscustomobject]@{ Name = 'early-r1-off'; HistoryOrder = 'early'; ObserverState = 'disabled' },
            [pscustomobject]@{ Name = 'late-r1-off'; HistoryOrder = 'late'; ObserverState = 'disabled' },
            [pscustomobject]@{ Name = 'late-r1-on'; HistoryOrder = 'late'; ObserverState = 'enabled' },
            [pscustomobject]@{ Name = 'head-r2-on'; HistoryOrder = 'head'; ObserverState = 'enabled' },
            [pscustomobject]@{ Name = 'head-r2-off'; HistoryOrder = 'head'; ObserverState = 'disabled' },
            [pscustomobject]@{ Name = 'early-r2-off'; HistoryOrder = 'early'; ObserverState = 'disabled' },
            [pscustomobject]@{ Name = 'early-r2-on'; HistoryOrder = 'early'; ObserverState = 'enabled' },
            [pscustomobject]@{ Name = 'late-r2-on'; HistoryOrder = 'late'; ObserverState = 'enabled' },
            [pscustomobject]@{ Name = 'late-r2-off'; HistoryOrder = 'late'; ObserverState = 'disabled' }
        )
    }
} elseif ($BoardId -eq 'S3-A') {
        @(
            [pscustomobject]@{ Name = 'head-r1'; HistoryOrder = 'head' },
            [pscustomobject]@{ Name = 'early-r1'; HistoryOrder = 'early' },
            [pscustomobject]@{ Name = 'late-r1'; HistoryOrder = 'late' },
            [pscustomobject]@{ Name = 'late-r2'; HistoryOrder = 'late' },
            [pscustomobject]@{ Name = 'early-r2'; HistoryOrder = 'early' },
            [pscustomobject]@{ Name = 'head-r2'; HistoryOrder = 'head' }
        )
    } else {
        @(
            [pscustomobject]@{ Name = 'late-r1'; HistoryOrder = 'late' },
            [pscustomobject]@{ Name = 'early-r1'; HistoryOrder = 'early' },
            [pscustomobject]@{ Name = 'head-r1'; HistoryOrder = 'head' },
            [pscustomobject]@{ Name = 'head-r2'; HistoryOrder = 'head' },
            [pscustomobject]@{ Name = 'early-r2'; HistoryOrder = 'early' },
            [pscustomobject]@{ Name = 'late-r2'; HistoryOrder = 'late' }
        )
    }
    @($runtimeOrder | ForEach-Object {
        [pscustomobject]@{
            Name = $_.Name; Shift = 5068; Stride = 1084; Rotation = 0; Bias = 0
            HistoryOrder = $_.HistoryOrder
            ObserverState = $_.ObserverState
        }
    })
} elseif ($HeadPitchWindow) {
    @(
        [pscustomobject]@{ Name = 'head'; Shift = 5068; Stride = 1084; Rotation = 0; Bias = 0; HistoryOrder = 'head' }
    )
} elseif ($HistoryWindowRelocation) {
    @(
        [pscustomobject]@{ Name = 'early'; Shift = 5068; Stride = 1084; Rotation = 0; Bias = 0; HistoryOrder = 'early' },
        [pscustomobject]@{ Name = 'late'; Shift = 5068; Stride = 1084; Rotation = 0; Bias = 0; HistoryOrder = 'late' }
    )
} elseif ($LocalHistoryOrder) {
    @(
        [pscustomobject]@{ Name = 'grouped'; Shift = 5068; Stride = 1084; Rotation = 0; Bias = 0; HistoryOrder = 'grouped' },
        [pscustomobject]@{ Name = 'alternating'; Shift = 5068; Stride = 1084; Rotation = 0; Bias = 0; HistoryOrder = 'alternating' }
    )
} else { @(
    [pscustomobject]@{ Name = '1084-r0'; Shift = 5076; Stride = 1084; Rotation = 0; Bias = 0 },
    [pscustomobject]@{ Name = '1084-r4'; Shift = 740; Stride = 1084; Rotation = 4; Bias = 0 },
    [pscustomobject]@{ Name = '1085-r0'; Shift = 4424; Stride = 1085; Rotation = 0; Bias = $(if ($MatchedPredecessor) { 1 } else { 0 }) },
    [pscustomobject]@{ Name = '1085-r4'; Shift = 84; Stride = 1085; Rotation = 4; Bias = $(if ($MatchedPredecessor) { 1 } else { 0 }) }
)}
if ($Cell -ne 'all') {
    $cells = if ($RuntimeHistoryWindowMode) {
        @($cells | Where-Object HistoryOrder -eq $Cell)
    } else {
        @($cells | Where-Object Name -eq $Cell)
    }
}
if ($SetupOnly) { $cells = @($cells | Select-Object -First 1) }

if ([string]::IsNullOrWhiteSpace($EvidenceRoot)) {
    $EvidenceRoot = if ($ObserverAb1752) {
        if ($SetupOnly) {
            'evidence/physical/auxiliary/s3-psram-copybench-20261203-v438-runtime-history-tx-pre-unlock-observer-ab-1752-{0}' -f $BoardId
        } else {
            'evidence/physical/auxiliary/s3-psram-copybench-20261203-v438-runtime-history-tx-pre-unlock-observer-ab-1752-capture-{0}' -f $BoardId
        }
    } elseif ($RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) {
        if ($SetupOnly) {
            'evidence/physical/auxiliary/s3-psram-copybench-20261203-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-{0}' -f $BoardId
        } else {
            'evidence/physical/auxiliary/s3-psram-copybench-20261203-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-capture-{0}' -f $BoardId
        }
    } elseif ($RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover) {
        'evidence/physical/auxiliary/s3-psram-copybench-20261203-v436-runtime-history-tx-pre-return-rx-fifo-1752-{0}' -f $BoardId
    } elseif ($RuntimeHistoryWindowTxReturnRxFifo1752Crossover) {
        'evidence/physical/auxiliary/s3-psram-copybench-20261203-v435-runtime-history-tx-return-rx-fifo-1752-{0}' -f $BoardId
    } elseif ($RuntimeHistoryWindowTxUnlockRxFifo1752Crossover) {
        'evidence/physical/auxiliary/s3-psram-copybench-20261203-v434-runtime-history-tx-unlock-rx-fifo-1752-{0}' -f $BoardId
    } elseif ($RuntimeHistoryWindowTxStartRxFifo1752Crossover) {
        'evidence/physical/auxiliary/s3-psram-copybench-20261203-v433-runtime-history-tx-start-rx-fifo-1752-{0}' -f $BoardId
    } elseif ($RuntimeHistoryWindowPreTxRxFifo1752Crossover) {
        'evidence/physical/auxiliary/s3-psram-copybench-20261203-v432-runtime-history-pretx-rx-fifo-1752-{0}' -f $BoardId
    } elseif ($RuntimeHistoryWindowPostStart1752Crossover) {
        'evidence/physical/auxiliary/s3-psram-copybench-20261203-v431-runtime-history-poststart-1752-{0}' -f $BoardId
    } elseif ($RuntimeHistoryWindowPreStart1752Crossover) {
        'evidence/physical/auxiliary/s3-psram-copybench-20261203-v430-runtime-history-prestart-1752-{0}' -f $BoardId
    } elseif ($RuntimeHistoryWindowCrossover) {
        'evidence/physical/auxiliary/s3-psram-copybench-20261203-v429-runtime-history-window-{0}' -f $BoardId
    } elseif ($HeadPitchWindow) {
        'evidence/physical/auxiliary/s3-psram-copybench-20261203-v428-head-pitch-window-{0}' -f $BoardId
    } elseif ($HistoryWindowRelocation) {
        'evidence/physical/auxiliary/s3-psram-copybench-20261203-v427-history-window-relocation-{0}' -f $BoardId
    } elseif ($LocalHistoryOrder) {
        'evidence/physical/auxiliary/s3-psram-copybench-20261203-v426-op651-local-history-order-{0}' -f $BoardId
    } elseif ($MatchedPredecessor) {
        'evidence/physical/auxiliary/s3-psram-copybench-20261203-v425-op651-matched-predecessor-{0}' -f $BoardId
    } else {
        'evidence/physical/auxiliary/s3-psram-copybench-20261203-v424-op652-fixed-target-{0}' -f $BoardId
    }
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
        schema = if ($ObserverAb1752) { 'sdr8266.s3-v438-runtime-history-tx-pre-unlock-observer-ab-1752-run-plan.v1' } elseif ($RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) { 'sdr8266.s3-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-run-plan.v1' } elseif ($RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover) { 'sdr8266.s3-v436-runtime-history-tx-pre-return-rx-fifo-1752-run-plan.v1' } elseif ($RuntimeHistoryWindowTxReturnRxFifo1752Crossover) { 'sdr8266.s3-v435-runtime-history-tx-return-rx-fifo-1752-run-plan.v1' } elseif ($RuntimeHistoryWindowTxUnlockRxFifo1752Crossover) { 'sdr8266.s3-v434-runtime-history-tx-unlock-rx-fifo-1752-run-plan.v2' } elseif ($RuntimeHistoryWindowTxStartRxFifo1752Crossover) { 'sdr8266.s3-v433-runtime-history-tx-start-rx-fifo-1752-run-plan.v1' } elseif ($RuntimeHistoryWindowPreTxRxFifo1752Crossover) { 'sdr8266.s3-v432-runtime-history-pretx-rx-fifo-1752-run-plan.v1' } elseif ($RuntimeHistoryWindowPostStart1752Crossover) { 'sdr8266.s3-v431-runtime-history-poststart-1752-run-plan.v1' } elseif ($RuntimeHistoryWindowPreStart1752Crossover) { 'sdr8266.s3-v430-runtime-history-prestart-1752-run-plan.v1' } elseif ($RuntimeHistoryWindowCrossover) { 'sdr8266.s3-v429-runtime-history-window-run-plan.v1' } elseif ($HeadPitchWindow) { 'sdr8266.s3-v428-op651-head-pitch-window-run-plan.v1' } elseif ($HistoryWindowRelocation) { 'sdr8266.s3-v427-op651-history-window-relocation-run-plan.v1' } elseif ($LocalHistoryOrder) { 'sdr8266.s3-v426-op651-local-history-order-run-plan.v1' } elseif ($MatchedPredecessor) { 'sdr8266.s3-v425-op651-matched-predecessor-run-plan.v1' } else { 'sdr8266.s3-v424-op652-fixed-target-plan.v1' }
        board_id = $BoardId
        evidence_root = $evidencePath
        candidate_image_sha256 = $candidateSha256
        restore_image_sha256 = $baselineSha256
        candidate_capability_mode = $candidateMode
        fixed_operation_652_address = $fixedTargetAddress
        fixed_operation_651_address = if ($RuntimeHistoryWindowTxUnlockRxFifo1752Crossover -or $RuntimeHistoryWindowTxReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) { '0x3c0ee0c0' } elseif ($MatchedPredecessor -or $LocalHistoryOrder -or $HistoryWindowRelocation -or $HeadPitchWindow -or $RuntimeHistoryWindowMode) { '0x3c0de0c0' } else { $null }
        matched_predecessor_control = [bool]$MatchedPredecessor
        local_history_order_control = [bool]$LocalHistoryOrder
        history_window_relocation_control = [bool]$HistoryWindowRelocation
        head_pitch_window_control = [bool]$HeadPitchWindow
        runtime_history_window_crossover_control = [bool]$RuntimeHistoryWindowMode
        runtime_history_window_prestart_1752_control = [bool]($RuntimeHistoryWindowPreStart1752Crossover -or $RuntimeHistoryWindowPostStart1752Crossover -or $RuntimeHistoryWindowPreTxRxFifo1752Crossover -or $RuntimeHistoryWindowTxStartRxFifo1752Crossover -or $RuntimeHistoryWindowTxUnlockRxFifo1752Crossover -or $RuntimeHistoryWindowTxReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover)
        runtime_history_window_poststart_1752_control = [bool]($RuntimeHistoryWindowPostStart1752Crossover -or $RuntimeHistoryWindowPreTxRxFifo1752Crossover -or $RuntimeHistoryWindowTxStartRxFifo1752Crossover -or $RuntimeHistoryWindowTxUnlockRxFifo1752Crossover -or $RuntimeHistoryWindowTxReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover)
        runtime_history_window_pre_tx_rx_fifo_1752_control = [bool]($RuntimeHistoryWindowPreTxRxFifo1752Crossover -or $RuntimeHistoryWindowTxStartRxFifo1752Crossover -or $RuntimeHistoryWindowTxUnlockRxFifo1752Crossover -or $RuntimeHistoryWindowTxReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover)
        runtime_history_window_tx_start_rx_fifo_1752_control = [bool]($RuntimeHistoryWindowTxStartRxFifo1752Crossover -or $RuntimeHistoryWindowTxUnlockRxFifo1752Crossover -or $RuntimeHistoryWindowTxReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover)
        runtime_history_window_tx_unlock_rx_fifo_1752_control = [bool]($RuntimeHistoryWindowTxUnlockRxFifo1752Crossover -or $RuntimeHistoryWindowTxReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover)
        runtime_history_window_tx_return_rx_fifo_1752_control = [bool]($RuntimeHistoryWindowTxReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover)
        runtime_history_window_tx_pre_return_rx_fifo_1752_control = [bool]($RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover -or $RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover)
        runtime_history_window_tx_pre_unlock_rx_fifo_1752_control = [bool]$RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover
        runtime_history_window_tx_pre_unlock_observer_ab_1752_control = $ObserverAb1752
        tx_pre_unlock_observer_default_state = if ($ObserverAb1752) { $TxPreUnlockObserver } else { $null }
        setup_only = [bool]$SetupOnly
        radio_scope = 'radio disabled; PSRAM GDMA memory-copy test only'
        cells = @($cells | ForEach-Object { [ordered]@{
            name = $_.Name; shift = $_.Shift; stride = $_.Stride; pre_boundary_rotation = $_.Rotation; bias_bytes = $_.Bias; history_order = $_.HistoryOrder; tx_pre_unlock_observer = $_.ObserverState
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
    $savedPreference = $ErrorActionPreference
    try {
        # Preserve native stderr and the exit code as evidence without allowing
        # PowerShell's native-command policy to skip receipt/log writing.
        $ErrorActionPreference = 'Continue'
        $output = & $python @flashArgs 2>&1
        $exitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $savedPreference
    }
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
        $runReceiptPath = Join-Path $armPath 'fixed-target-prefix-run.json'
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
            '--bias-bytes', [string]$cellSpec.Bias,
            '--fixed-target-address', $fixedTargetAddress
        )
        if ($MatchedPredecessor) { $runArgs += '--matched-predecessor' }
        if ($LocalHistoryOrder) { $runArgs += @('--local-history-order', $cellSpec.HistoryOrder) }
        if ($HistoryWindowRelocation) { $runArgs += @('--history-window', $cellSpec.HistoryOrder) }
        if ($HeadPitchWindow) { $runArgs += @('--history-window', $cellSpec.HistoryOrder) }
        if ($SetupOnly) { $runArgs += '--setup-only' }
        if ($ObserverAb1752) {
            $runArgs += '--runtime-history-window-tx-pre-unlock-observer-ab-1752-crossover'
            $runArgs += @('--history-window', $cellSpec.HistoryOrder,
                          '--tx-pre-unlock-observer', $cellSpec.ObserverState)
        } elseif ($RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) {
            $runArgs += '--runtime-history-window-tx-pre-unlock-rx-fifo-1752-crossover'
            $runArgs += @('--history-window', $cellSpec.HistoryOrder)
        } elseif ($RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover) {
            $runArgs += '--runtime-history-window-tx-pre-return-rx-fifo-1752-crossover'
            $runArgs += @('--history-window', $cellSpec.HistoryOrder)
        } elseif ($RuntimeHistoryWindowTxReturnRxFifo1752Crossover) {
            $runArgs += '--runtime-history-window-tx-return-rx-fifo-1752-crossover'
            $runArgs += @('--history-window', $cellSpec.HistoryOrder)
        } elseif ($RuntimeHistoryWindowTxUnlockRxFifo1752Crossover) {
            $runArgs += '--runtime-history-window-tx-unlock-rx-fifo-1752-crossover'
            $runArgs += @('--history-window', $cellSpec.HistoryOrder)
        } elseif ($RuntimeHistoryWindowTxStartRxFifo1752Crossover) {
            $runArgs += '--runtime-history-window-tx-start-rx-fifo-1752-crossover'
            $runArgs += @('--history-window', $cellSpec.HistoryOrder)
        } elseif ($RuntimeHistoryWindowPreTxRxFifo1752Crossover) {
            $runArgs += '--runtime-history-window-pretx-rx-fifo-1752-crossover'
            $runArgs += @('--history-window', $cellSpec.HistoryOrder)
        } elseif ($RuntimeHistoryWindowPostStart1752Crossover) {
            $runArgs += '--runtime-history-window-poststart-1752-crossover'
            $runArgs += @('--history-window', $cellSpec.HistoryOrder)
        } elseif ($RuntimeHistoryWindowPreStart1752Crossover) {
            $runArgs += '--runtime-history-window-prestart-1752-crossover'
            $runArgs += @('--history-window', $cellSpec.HistoryOrder)
        } elseif ($RuntimeHistoryWindowCrossover) {
            $runArgs += '--runtime-history-window-crossover'
            $runArgs += @('--history-window', $cellSpec.HistoryOrder)
        }
        $savedPreference = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            $runnerOutput = & $python @runArgs 2>&1
            $runnerExitCode = $LASTEXITCODE
        }
        finally {
            $ErrorActionPreference = $savedPreference
        }
        $runnerOutput | Set-Content -LiteralPath (Join-Path $armPath 'prefix-run-console.txt') -Encoding utf8
        if (Test-Path -LiteralPath $runReceiptPath -PathType Leaf) {
            $runReceipt = Get-Content -LiteralPath $runReceiptPath -Raw | ConvertFrom-Json
        }
        if ($null -eq $runReceipt) { throw 'Prefix runner produced no machine-readable result' }
        if ($runReceipt.result -notin @('PASS_PREFIX','INCONCLUSIVE','SETUP_ONLY_LAYOUT_VALIDATED')) {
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
            $SetupOnly -and $null -ne $candidateFlash -and $candidateFlash.result -eq 'PASS' -and
            $null -ne $runReceipt -and $runReceipt.result -eq 'SETUP_ONLY_LAYOUT_VALIDATED' -and
            $null -ne $restoreFlash -and $restoreFlash.result -eq 'PASS') { 'SETUP_ONLY_RESTORED' } elseif (
            $null -ne $candidateFlash -and $candidateFlash.result -eq 'PASS' -and
            $null -ne $runReceipt -and $runReceipt.result -eq 'PASS_PREFIX' -and
            $null -ne $restoreFlash -and $restoreFlash.result -eq 'PASS') { 'PASS_PREFIX_RESTORED' } elseif (
            $null -ne $candidateFlash -and $candidateFlash.result -eq 'PASS' -and
            $null -ne $runReceipt -and $runReceipt.result -eq 'INCONCLUSIVE' -and
            $null -ne $restoreFlash -and $restoreFlash.result -eq 'PASS') { 'INCONCLUSIVE_RESTORED' } else { 'FAIL_RESTORED_OR_UNVERIFIED' }
        $summary = [ordered]@{
        schema = if ($ObserverAb1752) { 'sdr8266.s3-v438-runtime-history-tx-pre-unlock-observer-ab-1752-session-cell.v1' } elseif ($RuntimeHistoryWindowTxPreUnlockRxFifo1752Crossover) { 'sdr8266.s3-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-session-cell.v1' } elseif ($RuntimeHistoryWindowTxPreReturnRxFifo1752Crossover) { 'sdr8266.s3-v436-runtime-history-tx-pre-return-rx-fifo-1752-session-cell.v1' } elseif ($RuntimeHistoryWindowTxReturnRxFifo1752Crossover) { 'sdr8266.s3-v435-runtime-history-tx-return-rx-fifo-1752-session-cell.v1' } elseif ($RuntimeHistoryWindowTxUnlockRxFifo1752Crossover) { 'sdr8266.s3-v434-runtime-history-tx-unlock-rx-fifo-1752-session-cell.v2' } elseif ($RuntimeHistoryWindowTxStartRxFifo1752Crossover) { 'sdr8266.s3-v433-runtime-history-tx-start-rx-fifo-1752-session-cell.v1' } elseif ($RuntimeHistoryWindowPreTxRxFifo1752Crossover) { 'sdr8266.s3-v432-runtime-history-pretx-rx-fifo-1752-session-cell.v1' } elseif ($RuntimeHistoryWindowPostStart1752Crossover) { 'sdr8266.s3-v431-runtime-history-poststart-1752-session-cell.v1' } elseif ($RuntimeHistoryWindowPreStart1752Crossover) { 'sdr8266.s3-v430-runtime-history-prestart-1752-session-cell.v1' } elseif ($RuntimeHistoryWindowCrossover) { 'sdr8266.s3-v429-runtime-history-window-session-cell.v1' } elseif ($HeadPitchWindow) { 'sdr8266.s3-v428-op651-head-pitch-window-session-cell.v1' } elseif ($HistoryWindowRelocation) { 'sdr8266.s3-v427-op651-history-window-relocation-session-cell.v1' } elseif ($LocalHistoryOrder) { 'sdr8266.s3-v426-op651-local-history-order-session-cell.v1' } elseif ($MatchedPredecessor) { 'sdr8266.s3-v425-op651-matched-predecessor-session-cell.v1' } else { 'sdr8266.s3-v424-op652-fixed-target-session-cell.v1' }
            board_id = $BoardId
            cell = $cellSpec.Name
            configuration = [ordered]@{ shift = $cellSpec.Shift; stride = $cellSpec.Stride; pre_boundary_rotation = $cellSpec.Rotation; operation_651_bias_bytes = $cellSpec.Bias; history_order = $cellSpec.HistoryOrder; tx_pre_unlock_observer = $cellSpec.ObserverState }
            candidate_image_sha256 = $candidateSha256
            restore_image_sha256 = $baselineSha256
            preflight_result = if ($null -ne $preflightReceipt) { $preflightReceipt.result } else { $null }
            preflight_receipt = $preflightPath
            candidate_flash_result = if ($null -ne $candidateFlash) { $candidateFlash.result } else { $null }
            candidate_flash_receipt = $candidateFlashPath
            prefix_result = if ($null -ne $runReceipt) { $runReceipt.result } else { $null }
            prefix_device_completion_result = if ($null -ne $runReceipt) { $runReceipt.device_completion_result } else { $null }
            prefix_copy_integrity_result = if ($null -ne $runReceipt) { $runReceipt.copy_integrity_result } else { $null }
            live_target_validation = if ($null -ne $runReceipt) { $runReceipt.live_target_validation } else { $null }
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
        Write-Output "Cell $($cellSpec.Name): $cellResult; candidate=$($summary.candidate_flash_result), runner=$($summary.prefix_result), restore=$($summary.restore_result)."
        if ($sessionExit -eq 2) { throw $restoreFailure }
        if ($cellResult -eq 'FAIL_RESTORED_OR_UNVERIFIED') { $sessionExit = 1 }
    }

    if ($sessionExit -ne 0) { break }
}

if ($sessionExit -ne 0) { throw "Fixed-target operation-651 crossover stopped with status $sessionExit; inspect $evidencePath" }
Write-Output "Completed $($cells.Count) operation-651 prefix crossover cell(s). Evidence: $evidencePath"

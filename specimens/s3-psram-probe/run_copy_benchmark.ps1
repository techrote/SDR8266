param(
    [ValidateSet('S3-A','S3-B')][string]$BoardId = 'S3-B',
    [ValidateSet('cpu-batch','frame-repeat','frame-permute','frame-reinstall','frame-backlog1','frame-backlog2','aligned-psram','aligned-destination-1052','phase28-destination-1052','phasecycle-gap32-1084','phasecycle-gap32-rotate1-1084','phasecycle-gap32-rotate8-1084','phasecycle-gap32-source1-rotate8-1084')]
    [string]$Mode = 'cpu-batch',
    [string]$IdentityMap = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json',
    [string]$BoardManifest = 'evidence/physical/auxiliary/s3-luna-ready-20261130/boards.json',
    [string]$EvidenceRoot = '',
    [string]$PrivateLogRoot = 'C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/psram-copybench-20261130',
    [string]$Image = '',
    [string]$BuildReceipt = '',
    [ValidateSet(1754,1755)][int]$ResetInterval = 1754,
    [ValidateSet('RX','TX','NONE')][string]$SelectiveResetChannel = 'RX',
    [ValidateSet('RX-TX','TX-RX')][string]$DualResetOrder = 'RX-TX',
    [int]$RuntimeDestinationBaseShiftBytes = -1,
    [int]$RuntimeDestinationStrideBytes = -1,
    [int]$RuntimePreBoundaryRotation = -1,
    [Alias('FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimeStrideRotation1084To1085ControlInstrumentation')]
    [switch]$RuntimeStrideRotation1084To1085ControlInstrumentation,
    [Alias('FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimePhasePreservingRotation1084ControlInstrumentation')]
    [switch]$RuntimePhasePreservingRotation1084ControlInstrumentation,
    [switch]$DriverInstrumentation,
    [switch]$RawStatusInstrumentation,
    [switch]$FreezeFrameInstrumentation,
    [switch]$FreezeFrameRxNullInstrumentation,
    [switch]$FreezeFrameRxNullLiveStatusInstrumentation,
    [switch]$FreezeFrameRxNullExtmemStatusInstrumentation,
    [switch]$FreezeFrameRxNullExtmemBacklogControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemAlignedDestinationControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhase28DestinationControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapRotate1ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapRotate8ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin4ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin8ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryStateSnapshotControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetOrderControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochDestinationRotate1ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimeBaseShift84To87ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimePhaseAddress84_85_116_117ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimePhaseSweep84To117ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimeStrideRotation1084To1085TransactionGeometryControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlInstrumentation,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlInstrumentation,
    [switch]$PlanOnly
)
$ErrorActionPreference = 'Stop'
$boundaryInternalCanaryNoResetControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControlInstrumentation
$boundaryInternalCanaryControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryControlInstrumentation
$boundaryDualResetExtendedEpochDestinationRotate1ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochDestinationRotate1ControlInstrumentation
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlInstrumentation
$boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlInstrumentation
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlInstrumentation
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlInstrumentation
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlInstrumentation
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlInstrumentation
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlInstrumentation
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlInstrumentation
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlInstrumentation
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlInstrumentation
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlInstrumentation
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlInstrumentation
$runtimeDestinationBaseShift84To87ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimeBaseShift84To87ControlInstrumentation
 $runtimePhaseAddress84116117ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimePhaseAddress84_85_116_117ControlInstrumentation
 $runtimePhaseSweep84117ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimePhaseSweep84To117ControlInstrumentation
$runtimeV420Base = [bool]$RuntimeStrideRotation1084To1085ControlInstrumentation
$runtimeV420Geometry = [bool]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimeStrideRotation1084To1085TransactionGeometryControlInstrumentation
$runtimeV420 = $runtimeV420Base -or $runtimeV420Geometry
$runtimeV421 = [bool]$RuntimePhasePreservingRotation1084ControlInstrumentation
$runtimeMap = $runtimeV420 -or $runtimeV421
if ($runtimeV420 -and $runtimeV421) { throw 'Select either v4.20 or v4.21, not both' }
if ($runtimeV420Base -and $runtimeV420Geometry) { throw 'Select either v4.20 baseline instrumentation or its transaction-geometry diagnostic variant, not both' }
$v420Slug = 'rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-control'
$v420GeometrySlug = $v420Slug -replace '-control$', ''
$v420Capability = "copybench-gdma-freeze-frame-$v420Slug"
$v420GeometryCapability = "copybench-gdma-freeze-frame-$v420GeometrySlug-transaction-geometry-v3.7-control"
$v421Slug = 'rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control'
$v421Capability = "copybench-gdma-freeze-frame-$v421Slug"
if ($runtimeMap) {
    $cell = "$RuntimeDestinationBaseShiftBytes/$RuntimeDestinationStrideBytes/$RuntimePreBoundaryRotation"
    $allowedCells = if ($runtimeV421) { @('84/1084/0','84/1084/8','87/1084/0','87/1084/8') } else { @('84/1084/0','87/1084/0','84/1085/4','87/1085/5','84/1085/3','87/1085/4') }
    $mapVersion = if ($runtimeV421) { 'v4.21' } else { 'v4.20' }
    if ($cell -notin $allowedCells -or
        $DualResetOrder -ne 'RX-TX' -or $Mode -ne 'phasecycle-gap32-source1-rotate8-1084') {
        throw "$mapVersion requires a preregistered shift/stride/pre-rotation tuple, RX-TX, and the extended-epoch workload"
    }
    if ($runtimeDestinationBaseShift84To87ControlBuild -or $runtimePhaseAddress84116117ControlBuild -or $runtimePhaseSweep84117ControlBuild) {
        throw "Select $mapVersion independently of older runtime mapping profiles"
    }
} elseif ($PSBoundParameters.ContainsKey('RuntimeDestinationStrideBytes') -or $PSBoundParameters.ContainsKey('RuntimePreBoundaryRotation')) {
    throw 'Runtime stride and pre-boundary rotation apply only to v4.20 or v4.21'
}
$runtimeShiftControlBuild = $runtimeMap -or $runtimeDestinationBaseShift84To87ControlBuild -or $runtimePhaseAddress84116117ControlBuild -or $runtimePhaseSweep84117ControlBuild
if (($runtimeDestinationBaseShift84To87ControlBuild -and $runtimePhaseAddress84116117ControlBuild) -or ($runtimeDestinationBaseShift84To87ControlBuild -and $runtimePhaseSweep84117ControlBuild) -or ($runtimePhaseAddress84116117ControlBuild -and $runtimePhaseSweep84117ControlBuild)) { throw 'Select only one runtime offset profile: v4.17, v4.18, or v4.19' }
if ($runtimePhaseSweep84117ControlBuild) {
    if ($RuntimeDestinationBaseShiftBytes -lt 84 -or $RuntimeDestinationBaseShiftBytes -gt 117) { throw 'v4.19 requires -RuntimeDestinationBaseShiftBytes from 84 through 117' }
} elseif ($runtimePhaseAddress84116117ControlBuild) {
    if ($RuntimeDestinationBaseShiftBytes -notin @(84,85,116,117)) { throw 'v4.18 requires -RuntimeDestinationBaseShiftBytes 84, 85, 116, or 117' }
} elseif ($runtimeDestinationBaseShift84To87ControlBuild) {
    if ($RuntimeDestinationBaseShiftBytes -notin @(84,85,86,87)) { throw 'v4.17 requires -RuntimeDestinationBaseShiftBytes 84, 85, 86, or 87' }
} elseif (-not $runtimeMap -and $RuntimeDestinationBaseShiftBytes -ne -1) {
    throw '-RuntimeDestinationBaseShiftBytes is valid only with the v4.17, v4.18, or v4.19 runtime-offset profile'
}
if ($runtimeShiftControlBuild -and $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlInstrumentation) { throw 'Select either static v4.16 or one runtime destination-offset profile' }
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlInstrumentation
$destinationMappingProfileCount = @(
    $boundaryDualResetExtendedEpochDestinationRotate1ControlBuild,
    $boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild,
    $boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild,
    $boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild,
    $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild,
    $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild,
    $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild,
    $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild,
    $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild,
    $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild,
    $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild,
    $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild,
    $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild,
    $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild
) | Where-Object { $_ } | Measure-Object | Select-Object -ExpandProperty Count
if ($destinationMappingProfileCount -gt 1) { throw 'Select only one v4.4-v4.16.0 destination mapping intervention' }
if ($runtimeShiftControlBuild -and $destinationMappingProfileCount -ne 0) { throw 'A runtime destination-offset profile cannot be combined with a static destination mapping profile' }
$boundaryDualResetExtendedEpochControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochControlInstrumentation -or $boundaryDualResetExtendedEpochDestinationRotate1ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild -or $runtimeShiftControlBuild
$boundaryDualResetOrderControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetOrderControlInstrumentation -or $boundaryDualResetExtendedEpochControlBuild
if ($boundaryDualResetOrderControlBuild) {
    if ($Mode -ne 'phasecycle-gap32-source1-rotate8-1084' -or
        $boundaryInternalCanaryControlBuild -or $boundaryInternalCanaryNoResetControlBuild -or
        $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControlInstrumentation -or
        $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryStateSnapshotControlInstrumentation) {
        throw 'The ordered dual-reset profile requires source-one rotate-eight mode and selects its own guarded reset/snapshot profile'
    }
    $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryStateSnapshotControlInstrumentation = $true
    $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControlInstrumentation = $true
    $SelectiveResetChannel = $DualResetOrder.Split('-')[0]
}
if ($boundaryInternalCanaryNoResetControlBuild) {
    if ($Mode -ne 'phasecycle-gap32-source1-rotate8-1084' -or
        $SelectiveResetChannel -ne 'NONE' -or
        -not $PSBoundParameters.ContainsKey('SelectiveResetChannel')) {
        throw 'The v4.1 no-reset-canary profile requires source-one rotate-eight mode and an explicit -SelectiveResetChannel NONE'
    }
    if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControlInstrumentation -or
        $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryStateSnapshotControlInstrumentation -or
        $boundaryInternalCanaryControlBuild) {
        throw 'The v4.1 no-reset-canary profile is a distinct profile and cannot be combined with reset interventions'
    }
}
if ($boundaryInternalCanaryControlBuild) {
    $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryStateSnapshotControlInstrumentation = $true
}
$boundaryStateSnapshotControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryStateSnapshotControlInstrumentation
if ($boundaryStateSnapshotControlBuild) {
    $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControlInstrumentation = $true
}
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$python = 'C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe'
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControlInstrumentation -and
    (-not $boundaryDualResetOrderControlBuild -and
     (-not $PSBoundParameters.ContainsKey('SelectiveResetChannel') -or $SelectiveResetChannel -notin @('RX','TX')))) {
    throw 'The v3.8 boundary intervention requires an explicit RX or TX arm'
}
if ($SelectiveResetChannel -eq 'NONE' -and -not $boundaryInternalCanaryNoResetControlBuild) {
    $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlInstrumentation = $true
}
$selectedInstrumentation = @()
if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control' }
if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control' }
if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control' }
if ($runtimeV421) { $selectedInstrumentation += "freeze-frame-$v421Slug" } elseif ($runtimeV420) { $selectedInstrumentation += "freeze-frame-$v420Slug" } elseif ($runtimePhaseSweep84117ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control' } elseif ($runtimePhaseAddress84116117ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control' } elseif ($runtimeDestinationBaseShift84To87ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control' }
if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control' }
if ($DriverInstrumentation) { $selectedInstrumentation += 'callbacks' }
if ($RawStatusInstrumentation) { $selectedInstrumentation += 'raw-status' }
if ($FreezeFrameInstrumentation) { $selectedInstrumentation += 'freeze-frame' }
if ($FreezeFrameRxNullInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null' }
if ($FreezeFrameRxNullLiveStatusInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-live-status' }
if ($FreezeFrameRxNullExtmemStatusInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-status' }
if ($FreezeFrameRxNullExtmemBacklogControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-backlog-control' }
if ($FreezeFrameRxNullExtmemAlignedDestinationControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-aligned-destination-control' }
if ($FreezeFrameRxNullExtmemPhase28DestinationControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phase28-destination-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapRotate1ControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-rotate1-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapRotate8ControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-rotate8-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8ControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin4ControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControlInstrumentation -and -not $boundaryStateSnapshotControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control' }
if ($boundaryStateSnapshotControlBuild -and -not $boundaryInternalCanaryControlBuild -and -not $boundaryDualResetOrderControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control' }
if ($boundaryInternalCanaryControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control' }
if ($boundaryInternalCanaryNoResetControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control' }
if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control' } elseif ($boundaryDualResetExtendedEpochDestinationRotate1ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control' } elseif ($boundaryDualResetExtendedEpochControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control' } elseif ($boundaryDualResetOrderControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-retained-linklists-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control' }
if ($runtimeShiftControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild) {
    $selectedInstrumentation = @($selectedInstrumentation | Where-Object { $_ -ne 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control' })
}
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin8ControlInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control' }
$instrumentedBuild = $selectedInstrumentation.Count -gt 0
$rxNullBuild = $FreezeFrameRxNullInstrumentation -or $FreezeFrameRxNullLiveStatusInstrumentation -or $FreezeFrameRxNullExtmemStatusInstrumentation -or $FreezeFrameRxNullExtmemBacklogControlInstrumentation -or $FreezeFrameRxNullExtmemAlignedDestinationControlInstrumentation -or $FreezeFrameRxNullExtmemPhase28DestinationControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapRotate1ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapRotate8ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin4ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin8ControlInstrumentation
$rxNullBuild = $rxNullBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlInstrumentation
$rxNullBuild = $rxNullBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlInstrumentation
$rxNullBuild = $rxNullBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlInstrumentation
$rxNullBuild = $rxNullBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlInstrumentation
$rxNullBuild = $rxNullBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControlInstrumentation
$rxNullBuild = $rxNullBuild -or $boundaryInternalCanaryNoResetControlBuild
$rxNullBuild = $rxNullBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlInstrumentation
$rxNullBuild = $rxNullBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlInstrumentation
$freezeFrameBuild = $FreezeFrameInstrumentation -or $rxNullBuild
$backlogControlBuild = $FreezeFrameRxNullExtmemBacklogControlInstrumentation
$liveStatusBuild = $FreezeFrameRxNullLiveStatusInstrumentation -or $FreezeFrameRxNullExtmemStatusInstrumentation -or $backlogControlBuild -or $FreezeFrameRxNullExtmemAlignedDestinationControlInstrumentation -or $FreezeFrameRxNullExtmemPhase28DestinationControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapRotate1ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapRotate8ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin4ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin8ControlInstrumentation
$liveStatusBuild = $liveStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlInstrumentation
$liveStatusBuild = $liveStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlInstrumentation
$liveStatusBuild = $liveStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlInstrumentation
$liveStatusBuild = $liveStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlInstrumentation
$liveStatusBuild = $liveStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControlInstrumentation
$liveStatusBuild = $liveStatusBuild -or $boundaryInternalCanaryNoResetControlBuild
$liveStatusBuild = $liveStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlInstrumentation
$liveStatusBuild = $liveStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlInstrumentation
$liveStatusBuild = $liveStatusBuild -or $boundaryDualResetOrderControlBuild
$extmemStatusBuild = $FreezeFrameRxNullExtmemStatusInstrumentation -or $backlogControlBuild -or $FreezeFrameRxNullExtmemAlignedDestinationControlInstrumentation -or $FreezeFrameRxNullExtmemPhase28DestinationControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapRotate1ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapRotate8ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin4ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin8ControlInstrumentation
$extmemStatusBuild = $extmemStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlInstrumentation
$extmemStatusBuild = $extmemStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlInstrumentation
$extmemStatusBuild = $extmemStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlInstrumentation
$extmemStatusBuild = $extmemStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlInstrumentation
$extmemStatusBuild = $extmemStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControlInstrumentation
$extmemStatusBuild = $extmemStatusBuild -or $boundaryInternalCanaryNoResetControlBuild
$extmemStatusBuild = $extmemStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlInstrumentation
$extmemStatusBuild = $extmemStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlInstrumentation
$extmemStatusBuild = $extmemStatusBuild -or $boundaryDualResetOrderControlBuild
$alignedDestinationControlBuild = $FreezeFrameRxNullExtmemAlignedDestinationControlInstrumentation
$phase28DestinationControlBuild = $FreezeFrameRxNullExtmemPhase28DestinationControlInstrumentation
$phasecycleGapControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapControlInstrumentation
$phasecycleGapRotate1ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapRotate1ControlInstrumentation
$phasecycleGapRotate8ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapRotate8ControlInstrumentation
$phasecycleGapSource1Rotate8ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8ControlInstrumentation
$phasecycleGapSource1Rotate8Origin4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin4ControlInstrumentation
$phasecycleGapSource1Rotate8Origin24ReinstallControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallControlInstrumentation
$phasecycleGapSource1Rotate8Origin24ReinstallEachControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachControlInstrumentation
$phasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlInstrumentation
$phasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlInstrumentation
$phasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlInstrumentation -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlInstrumentation
$phasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlInstrumentation
$phasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlInstrumentation
$phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlInstrumentation
$boundarySelectiveResetControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControlInstrumentation
$noResetControlBuild = $phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild -and $SelectiveResetChannel -eq 'NONE'
$phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlInstrumentation
$phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlInstrumentation
$phasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlInstrumentation
$phasecycleGapSource1Rotate8Origin24ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ControlInstrumentation
$phasecycleGapSource1Rotate8Origin8ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin8ControlInstrumentation
$rawStatusBuild = $RawStatusInstrumentation -or $freezeFrameBuild
if ($selectedInstrumentation.Count -gt 1) { throw 'Select one GDMA instrumentation version' }
if ($boundarySelectiveResetControlBuild -and $Mode -ne 'phasecycle-gap32-source1-rotate8-1084') {
    throw 'The v3.8 boundary intervention is defined only for phasecycle-gap32-source1-rotate8-1084'
}
$noResetControlBuild = $noResetControlBuild -and -not $boundarySelectiveResetControlBuild -and -not $boundaryInternalCanaryNoResetControlBuild
$Image = if (-not [string]::IsNullOrWhiteSpace($Image)) { $Image } elseif ($noResetControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control.bin'
} elseif ($phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control.bin'
} elseif ($phasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control.bin'
} elseif ($phasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control.bin'
} elseif ($phasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control.bin'
} elseif ($phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control.bin'
} elseif ($phasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control.bin'
} elseif ($phasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-2.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control.bin'
} elseif ($phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-retained-linklists-control.bin'
} elseif ($phasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-2.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control.bin'
} elseif ($phasecycleGapSource1Rotate8Origin24ReinstallEachControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-2.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control.bin'
} elseif ($phasecycleGapSource1Rotate8Origin24ReinstallControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-2.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control.bin'
} elseif ($phasecycleGapSource1Rotate8Origin24ControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-2.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control.bin'
} elseif ($phasecycleGapSource1Rotate8Origin8ControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-2.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control.bin'
} elseif ($phasecycleGapSource1Rotate8Origin4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-2.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control.bin'
} elseif ($phasecycleGapSource1Rotate8ControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-2.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-control.bin'
} elseif ($phasecycleGapRotate8ControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-2.1.0-rx-null-extmem-phasecycle-gap32-rotate8-control.bin'
} elseif ($phasecycleGapRotate1ControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-2.0.0-rx-null-extmem-phasecycle-gap32-rotate1-control.bin'
} elseif ($phasecycleGapControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-1.9.0-rx-null-extmem-phasecycle-gap32-control.bin'
} elseif ($phase28DestinationControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-1.8.0-rx-null-extmem-phase28-guard-control.bin'
} elseif ($alignedDestinationControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-1.6.0-rx-null-extmem-aligned-destination-control.bin'
} elseif ($backlogControlBuild) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-1.5.0-rx-null-extmem-backlog-control.bin'
} elseif ($FreezeFrameRxNullExtmemStatusInstrumentation) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-1.4.0-rx-null-extmem-status.bin'
} elseif ($FreezeFrameRxNullLiveStatusInstrumentation) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-1.3.0-rx-null-live-status.bin'
} elseif ($FreezeFrameRxNullInstrumentation) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-1.2.0-rx-null-termination.bin'
} elseif ($FreezeFrameInstrumentation) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-1.1.0-aligned-psram.bin'
} elseif ($RawStatusInstrumentation) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-0.9.0-gdma-raw-status.bin'
} elseif ($DriverInstrumentation) {
    'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-0.8.0-gdma-diag.bin'
} else { 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-0.7.0.bin' }
$BuildReceipt = if (-not [string]::IsNullOrWhiteSpace($BuildReceipt)) { $BuildReceipt } elseif ($noResetControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control.json'
} elseif ($phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control.json'
} elseif ($phasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control.json'
} elseif ($phasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control.json'
} elseif ($phasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control.json'
} elseif ($phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control.json'
} elseif ($phasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control.json'
} elseif ($phasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-2.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control.json'
} elseif ($phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-retained-linklists-control.json'
} elseif ($phasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-2.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control.json'
} elseif ($phasecycleGapSource1Rotate8Origin24ReinstallEachControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-2.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control.json'
} elseif ($phasecycleGapSource1Rotate8Origin24ReinstallControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-2.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control.json'
} elseif ($phasecycleGapSource1Rotate8Origin24ControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-2.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control.json'
} elseif ($phasecycleGapSource1Rotate8Origin8ControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-2.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control.json'
} elseif ($phasecycleGapSource1Rotate8Origin4ControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-2.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control.json'
} elseif ($phasecycleGapSource1Rotate8ControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-2.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-control.json'
} elseif ($phasecycleGapRotate8ControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-2.1.0-rx-null-extmem-phasecycle-gap32-rotate8-control.json'
} elseif ($phasecycleGapRotate1ControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-2.0.0-rx-null-extmem-phasecycle-gap32-rotate1-control.json'
} elseif ($phasecycleGapControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-1.9.0-rx-null-extmem-phasecycle-gap32-control.json'
} elseif ($phase28DestinationControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-1.8.0-rx-null-extmem-phase28-guard-control.json'
} elseif ($alignedDestinationControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-1.6.0-rx-null-extmem-aligned-destination-control.json'
} elseif ($backlogControlBuild) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-1.5.0-rx-null-extmem-backlog-control.json'
} elseif ($FreezeFrameRxNullExtmemStatusInstrumentation) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-1.4.0-rx-null-extmem-status.json'
} elseif ($FreezeFrameRxNullLiveStatusInstrumentation) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-1.3.0-rx-null-live-status.json'
} elseif ($FreezeFrameRxNullInstrumentation) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-1.2.0-rx-null-termination.json'
} elseif ($FreezeFrameInstrumentation) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-1.1.0-aligned-psram.json'
} elseif ($RawStatusInstrumentation) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-0.9.0-gdma-raw-status.json'
} elseif ($DriverInstrumentation) {
    'specimens/s3-psram-probe/artifacts/copybench-build-receipt-0.8.0-gdma-diag.json'
} else { 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-0.7.0.json' }
if ($boundarySelectiveResetControlBuild) {
    $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control.bin'
    $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control.json'
}
if ($boundaryStateSnapshotControlBuild) {
    $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-3.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control.bin'
    $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-3.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control.json'
}
if ($boundaryInternalCanaryControlBuild) {
    $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control.bin'
    $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control.json'
}
if ($boundaryInternalCanaryNoResetControlBuild) {
    $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control.bin'
    $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control.json'
}
if ($boundaryDualResetOrderControlBuild) {
    if ($boundaryDualResetExtendedEpochControlBuild) {
        if ($runtimeV421) {
            $Image = "specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.21.0-$v421Slug-transaction-geometry-v3.7-verified.bin"
            $BuildReceipt = "specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.21.0-$v421Slug-transaction-geometry-v3.7-verified.json"
        } elseif ($runtimeV420Geometry) {
            $Image = "specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.20.1-$v420GeometrySlug-transaction-geometry-v3.7-control.bin"
            $BuildReceipt = "specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.20.1-$v420GeometrySlug-transaction-geometry-v3.7-control.json"
        } elseif ($runtimeV420) {
            $Image = "specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.20.0-$v420Slug.bin"
            $BuildReceipt = "specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.20.0-$v420Slug.json"
        } elseif ($runtimePhaseSweep84117ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.19.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.19.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control.json'
        } elseif ($runtimePhaseAddress84116117ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.18.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.18.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control.json'
        } elseif ($runtimeDestinationBaseShift84To87ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.17.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.17.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.16.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.16.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.15.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.15.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.14.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.14.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.13.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.13.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.12.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.12.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.11.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.11.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.10.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.10.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.4.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.4.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control.json'
        } elseif ($boundaryDualResetExtendedEpochDestinationRotate1ControlBuild) {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control.json'
        } else {
            $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.3.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control.bin'
            $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.3.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control.json'
        }
    } else {
        $Image = 'specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control.bin'
        $BuildReceipt = 'specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control.json'
    }
}
if ($instrumentedBuild -and $Mode -notin @('frame-backlog1','frame-backlog2','aligned-psram','aligned-destination-1052','phase28-destination-1052','phasecycle-gap32-1084','phasecycle-gap32-rotate1-1084','phasecycle-gap32-rotate8-1084','phasecycle-gap32-source1-rotate8-1084')) {
    throw 'Instrumented driver diagnostics are limited to backlog and aligned-PSRAM profiles'
}
$manifestPath = Join-Path $repoRoot $BoardManifest
$diagnosticSuffix = if ($phasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlBuild) { 'v3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control' } elseif ($phasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlBuild) { 'v3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control' } elseif ($phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild) { 'v3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control' } elseif ($phasecycleGapSource1Rotate8Origin24ReinstallEachControlBuild) { 'v2.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control' } elseif ($phasecycleGapSource1Rotate8Origin24ReinstallControlBuild) { 'v2.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control' } elseif ($phasecycleGapSource1Rotate8Origin24ControlBuild) { 'v2.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control' } elseif ($phasecycleGapSource1Rotate8Origin8ControlBuild) { 'v2.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control' } elseif ($phasecycleGapSource1Rotate8Origin4ControlBuild) { 'v2.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control' } elseif ($phasecycleGapSource1Rotate8ControlBuild) { 'v2.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-control' } elseif ($phasecycleGapRotate8ControlBuild) { 'v2.1.0-rx-null-extmem-phasecycle-gap32-rotate8-control' } elseif ($phasecycleGapRotate1ControlBuild) { 'v2.0.0-rx-null-extmem-phasecycle-gap32-rotate1-control' } elseif ($phasecycleGapControlBuild) { 'v1.9.0-rx-null-extmem-phasecycle-gap32-control' } elseif ($phase28DestinationControlBuild) { 'v1.8.0-rx-null-extmem-phase28-guard-control' } elseif ($alignedDestinationControlBuild) { 'v1.6.0-rx-null-extmem-aligned-destination-control' } elseif ($backlogControlBuild) { 'v1.5.0-rx-null-extmem-backlog-control' } elseif ($FreezeFrameRxNullExtmemStatusInstrumentation) { 'v1.4.0-rx-null-extmem-status' } elseif ($FreezeFrameRxNullLiveStatusInstrumentation) { 'v1.3.0-rx-null-live-status' } elseif ($FreezeFrameRxNullInstrumentation) { 'v1.2.0-rx-null-termination' } elseif ($FreezeFrameInstrumentation) { 'v1.1.0-aligned-psram' } elseif ($RawStatusInstrumentation) {
    'v0.9-gdma-raw-status'
} elseif ($DriverInstrumentation) { 'v0.8-gdma-diag' } else { 'v0.7' }
if ($phasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlBuild) { $diagnosticSuffix = 'v2.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control' }
if ($phasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlBuild -and -not $phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild) { $diagnosticSuffix = 'v2.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control' }
if ($phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild) { $diagnosticSuffix = 'v3.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-retained-linklists-control' }
if ($phasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlBuild) { $diagnosticSuffix = 'v3.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control' }
if ($phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild) { $diagnosticSuffix = 'v3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control' }
if ($phasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlBuild) { $diagnosticSuffix = 'v3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control' }
if ($phasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlBuild) { $diagnosticSuffix = 'v3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-{0}-backlog4-control' -f $ResetInterval }
if ($runtimeV421) { $diagnosticSuffix = "v4.21.0-$BoardId-shift$RuntimeDestinationBaseShiftBytes-stride$RuntimeDestinationStrideBytes-pre$RuntimePreBoundaryRotation-$DualResetOrder" } elseif ($runtimeV420Geometry) { $diagnosticSuffix = "v4.20.1-$BoardId-shift$RuntimeDestinationBaseShiftBytes-stride$RuntimeDestinationStrideBytes-pre$RuntimePreBoundaryRotation-$DualResetOrder" } elseif ($runtimeV420) { $diagnosticSuffix = "v4.20.0-$BoardId-shift$RuntimeDestinationBaseShiftBytes-stride$RuntimeDestinationStrideBytes-pre$RuntimePreBoundaryRotation-$DualResetOrder" } elseif ($runtimePhaseSweep84117ControlBuild) { $diagnosticSuffix = "v4.19.0-runtime-phase-sweep-shift$RuntimeDestinationBaseShiftBytes-$DualResetOrder" } elseif ($runtimePhaseAddress84116117ControlBuild) { $diagnosticSuffix = "v4.18.0-runtime-phase-address-shift$RuntimeDestinationBaseShiftBytes-$DualResetOrder" } elseif ($runtimeDestinationBaseShift84To87ControlBuild) { $diagnosticSuffix = "v4.17.0-runtime-base-shift$RuntimeDestinationBaseShiftBytes-$DualResetOrder" } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild) { $diagnosticSuffix = "v4.16.0-post-canary-rotate3-base-shift87-$DualResetOrder" } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild) { $diagnosticSuffix = "v4.15.0-post-canary-rotate3-base-shift86-$DualResetOrder" } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild) { $diagnosticSuffix = "v4.14.0-post-canary-rotate3-base-shift85-$DualResetOrder" } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild) { $diagnosticSuffix = "v4.13.1-post-canary-rotate3-base-shift84-$DualResetOrder" } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild) { $diagnosticSuffix = "v4.12.0-post-canary-rotate3-base-shift52-$DualResetOrder" } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild) { $diagnosticSuffix = "v4.11.0-post-canary-rotate3-base-shift48-$DualResetOrder" } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild) { $diagnosticSuffix = "v4.10.0-post-canary-rotate3-base-shift44-$DualResetOrder" } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild) { $diagnosticSuffix = "v4.9.0-post-canary-rotate3-base-shift40-$DualResetOrder" }
elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild) { $diagnosticSuffix = "v4.8.0-post-canary-rotate3-base-shift36-$DualResetOrder" }
elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild) { $diagnosticSuffix = "v4.7.0-post-canary-rotate3-base-shift32-$DualResetOrder" }
elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild) { $diagnosticSuffix = "v4.6.0-post-canary-rotate2-base-shift32-$DualResetOrder" }
elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild) { $diagnosticSuffix = "v4.5.0-post-canary-base-shift32-$DualResetOrder" }
elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild) { $diagnosticSuffix = "v4.4.1-post-canary-destination-rotate1-$DualResetOrder" }
elseif ($boundaryDualResetExtendedEpochDestinationRotate1ControlBuild) { $diagnosticSuffix = "v4.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-$DualResetOrder" }
elseif ($boundaryDualResetExtendedEpochControlBuild) { $diagnosticSuffix = "v4.3.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-$DualResetOrder" }
elseif ($boundaryDualResetOrderControlBuild) { $diagnosticSuffix = "v4.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-$DualResetOrder-control" }
elseif ($boundaryInternalCanaryControlBuild) { $diagnosticSuffix = "v4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-$SelectiveResetChannel-control" }
elseif ($boundaryInternalCanaryNoResetControlBuild) { $diagnosticSuffix = 'v4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control' }
elseif ($boundaryStateSnapshotControlBuild) { $diagnosticSuffix = "v3.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-$SelectiveResetChannel-control" }
elseif ($boundarySelectiveResetControlBuild) { $diagnosticSuffix = "v3.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-$SelectiveResetChannel-control" }
elseif ($noResetControlBuild) { $diagnosticSuffix = 'v3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control' }
elseif ($phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild) { $diagnosticSuffix = "v3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-$SelectiveResetChannel-backlog4-control" }
$diagnosticSnapshotStart = if ($boundarySelectiveResetControlBuild -or $boundaryInternalCanaryNoResetControlBuild -or $boundaryDualResetOrderControlBuild) { '1,755 and 2,854' } elseif ($phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild) { '1,755 and 2,854' } elseif ($backlogControlBuild) { '879' } else { '1,757' }
$EvidenceRoot = if ($runtimeMap) {
    $matrixRoot = if ([string]::IsNullOrWhiteSpace($EvidenceRoot)) {
        if ($runtimeV421) { 'evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation' }
        else { 'evidence/physical/auxiliary/s3-psram-copybench-v420-stride-rotation' }
    } else { $EvidenceRoot }
    Join-Path $matrixRoot $diagnosticSuffix
} elseif ([string]::IsNullOrWhiteSpace($EvidenceRoot)) {
    if ($boundaryDualResetOrderControlBuild) {
        "evidence/physical/auxiliary/s3-psram-copybench-20261202-$Mode-$diagnosticSuffix"
    } elseif ($boundaryInternalCanaryNoResetControlBuild) {
        "evidence/physical/auxiliary/s3-psram-copybench-20261202-$Mode-$diagnosticSuffix"
    } elseif ($boundarySelectiveResetControlBuild) {
        "evidence/physical/auxiliary/s3-psram-copybench-20261202-$Mode-$diagnosticSuffix"
    } elseif ($phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild) {
        "evidence/physical/auxiliary/s3-psram-copybench-20261202-$Mode-$diagnosticSuffix"
    } else { "evidence/physical/auxiliary/s3-psram-copybench-20261130-$Mode-$diagnosticSuffix" }
} elseif ($phasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlBuild) {
    Join-Path $EvidenceRoot "reset-interval-$ResetInterval"
} elseif ($noResetControlBuild) {
    Join-Path $EvidenceRoot 'no-reset-control'
} elseif ($runtimeShiftControlBuild) {
    Join-Path $EvidenceRoot "runtime-shift-$RuntimeDestinationBaseShiftBytes-$DualResetOrder"
} elseif ($boundaryDualResetOrderControlBuild) {
    Join-Path $EvidenceRoot "dual-reset-order-$DualResetOrder"
} elseif ($boundarySelectiveResetControlBuild) {
    Join-Path $EvidenceRoot "boundary-selective-reset-$SelectiveResetChannel"
} elseif ($phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild) {
    Join-Path $EvidenceRoot "selective-reset-$SelectiveResetChannel"
} else { $EvidenceRoot }
$imagePath = Join-Path $repoRoot $Image
$buildReceiptPath = Join-Path $repoRoot $BuildReceipt
$evidencePath = Join-Path $repoRoot $EvidenceRoot
$privateMode = if ($instrumentedBuild) { "$Mode-$diagnosticSuffix" } else { $Mode }
$privatePath = Join-Path (Join-Path $PrivateLogRoot $BoardId) $privateMode
$flashTool = Join-Path $repoRoot 'specimens/s3-spool/tools/flash_s3_app.py'
$benchTool = Join-Path $repoRoot 'specimens/s3-psram-probe/run_copy_benchmark.py'
$baseline = Join-Path $repoRoot 'specimens/s3-rabbit-hole/artifacts/esp-sdr-iqtel2-quad-psram-0.1.0.bin'
$baselineSha = 'E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA'
$receipt = Get-Content -Raw -LiteralPath $buildReceiptPath | ConvertFrom-Json
$expectedDualResetProfile = if ($runtimeV421) { "s3-quad-psram-copybench-4.21.0-$v421Slug" } elseif ($runtimeV420Geometry) { "s3-quad-psram-copybench-4.20.1-$v420GeometrySlug-transaction-geometry-v3.7-control" } elseif ($runtimeV420) { "s3-quad-psram-copybench-4.20.0-$v420Slug" } elseif ($runtimePhaseSweep84117ControlBuild) {
    's3-quad-psram-copybench-4.19.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control'
} elseif ($runtimePhaseAddress84116117ControlBuild) {
    's3-quad-psram-copybench-4.18.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control'
} elseif ($runtimeDestinationBaseShift84To87ControlBuild) {
    's3-quad-psram-copybench-4.17.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control'
} elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild) {
    's3-quad-psram-copybench-4.16.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control'
} elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild) {
    's3-quad-psram-copybench-4.15.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control'
} elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild) {
    's3-quad-psram-copybench-4.14.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control'
} elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild) {
    's3-quad-psram-copybench-4.13.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control'
} elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild) {
    's3-quad-psram-copybench-4.12.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control'
} elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild) {
    's3-quad-psram-copybench-4.11.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control'
} elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild) {
    's3-quad-psram-copybench-4.10.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control'
} elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild) {
    's3-quad-psram-copybench-4.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control'
} elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild) {
    's3-quad-psram-copybench-4.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control'
} elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild) {
    's3-quad-psram-copybench-4.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control'
} elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild) {
    's3-quad-psram-copybench-4.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control'
} elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild) {
    's3-quad-psram-copybench-4.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control'
} elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild) {
    's3-quad-psram-copybench-4.4.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control'
} elseif ($boundaryDualResetExtendedEpochDestinationRotate1ControlBuild) {
    's3-quad-psram-copybench-4.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control'
} elseif ($boundaryDualResetExtendedEpochControlBuild) {
    's3-quad-psram-copybench-4.3.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control'
} else {
    's3-quad-psram-copybench-4.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control'
}
if ($BoardId -notin @('S3-A','S3-B')) { throw 'This bounded run requires an explicitly enrolled S3-A or S3-B' }
if (-not (Test-Path -LiteralPath $IdentityMap) -or -not (Test-Path -LiteralPath $manifestPath)) {
    throw 'Private enrolled identity map and sanitized board manifest are required'
}
if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $imagePath)) {
    throw 'Pinned Python or copy-benchmark image is missing'
}
if ($receipt.artifact -ne [IO.Path]::GetFileName($imagePath) -or $receipt.radio_initialization -ne 'absent' -or
    ($boundaryInternalCanaryNoResetControlBuild -and $receipt.profile -ne 's3-quad-psram-copybench-4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control') -or
    ($boundaryDualResetOrderControlBuild -and $receipt.profile -ne $expectedDualResetProfile) -or
    ($boundaryInternalCanaryControlBuild -and $receipt.profile -ne 's3-quad-psram-copybench-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control') -or
    ($boundaryStateSnapshotControlBuild -and -not $boundaryInternalCanaryControlBuild -and -not $boundaryDualResetOrderControlBuild -and $receipt.profile -ne 's3-quad-psram-copybench-3.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control') -or
    ($boundarySelectiveResetControlBuild -and -not $boundaryStateSnapshotControlBuild -and $receipt.profile -ne 's3-quad-psram-copybench-3.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control') -or
    (Get-FileHash -Algorithm SHA256 -LiteralPath $imagePath).Hash -ne $receipt.sha256 -or
    [bool]$receipt.driver_instrumentation -ne [bool]$instrumentedBuild -or
    [bool]$receipt.raw_status_instrumentation -ne [bool]$rawStatusBuild -or
    [bool]$receipt.freeze_frame_instrumentation -ne [bool]$freezeFrameBuild -or
    [bool]$receipt.rx_null_termination_instrumentation -ne [bool]$rxNullBuild -or
    [bool]$receipt.rx_null_live_status_instrumentation -ne [bool]$liveStatusBuild -or
    [bool]$receipt.rx_null_extmem_status_instrumentation -ne [bool]$extmemStatusBuild -or
    [bool]$receipt.rx_null_extmem_backlog_control_instrumentation -ne [bool]$backlogControlBuild -or
    [bool]$receipt.rx_null_extmem_aligned_destination_control_instrumentation -ne [bool]$alignedDestinationControlBuild -or
    [bool]$receipt.rx_null_extmem_phase28_destination_control_instrumentation -ne [bool]$phase28DestinationControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_control_instrumentation -ne [bool]$phasecycleGapControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation -ne [bool]$phasecycleGapRotate1ControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation -ne [bool]$phasecycleGapRotate8ControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation -ne [bool]$phasecycleGapSource1Rotate8ControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation -ne [bool]$phasecycleGapSource1Rotate8Origin4ControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation -ne [bool]$phasecycleGapSource1Rotate8Origin24ReinstallEachControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation -ne [bool]$phasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation -ne [bool]$phasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation -ne [bool]$phasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation -ne [bool]$phasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation -ne [bool]$phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild -or
    [bool]$receipt.boundary_selective_reset_control_instrumentation -ne [bool]$boundarySelectiveResetControlBuild -or
    [bool]$receipt.boundary_state_snapshot_control_instrumentation -ne [bool]$boundaryStateSnapshotControlBuild -or
    [bool]$receipt.post_reset_internal_canary_control_instrumentation -ne [bool]$boundaryInternalCanaryControlBuild -or
    [bool]$receipt.boundary_internal_canary_no_reset_control_instrumentation -ne [bool]$boundaryInternalCanaryNoResetControlBuild -or
    [bool]$receipt.boundary_dual_reset_order_control_instrumentation -ne [bool]$boundaryDualResetOrderControlBuild -or
    [bool]$receipt.boundary_dual_reset_extended_epoch_control_instrumentation -ne [bool]$boundaryDualResetExtendedEpochControlBuild -or
    [bool]$receipt.boundary_dual_reset_extended_epoch_destination_rotate1_control_instrumentation -ne [bool]$boundaryDualResetExtendedEpochDestinationRotate1ControlBuild -or
    [bool]$receipt.boundary_dual_reset_extended_epoch_post_canary_destination_rotate1_control_instrumentation -ne [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild -or
    [bool]$receipt.boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation -ne [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild -or
    [bool]$receipt.boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation -ne [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild -or
    [bool]$receipt.boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation -ne [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild -or
    [bool]$receipt.boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation -ne [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild -or
    [bool]$receipt.boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation -ne [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild -or
    [bool]$receipt.boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation -ne [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild -or
    [bool]$receipt.boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation -ne [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild -or
    [bool]$receipt.boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation -ne [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild -or
    [bool]$receipt.boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation -ne [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild -or
    [bool]$receipt.boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation -ne [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild -or
    [bool]$receipt.boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation -ne [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild -or
    [bool]$receipt.boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation -ne [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild -or
    [bool]$receipt.runtime_destination_base_shift_84_87_control_instrumentation -ne [bool]$runtimeDestinationBaseShift84To87ControlBuild -or
    [bool]$receipt.runtime_phase_address_discriminator_84_85_116_117_control_instrumentation -ne [bool]$runtimePhaseAddress84116117ControlBuild -or
    [bool]$receipt.runtime_stride_rotation_1084_1085_control_instrumentation -ne $runtimeV420 -or
    [bool]$receipt.runtime_phase_preserving_rotation_1084_control_instrumentation -ne $runtimeV421 -or
    [bool]$receipt.runtime_stride_rotation_1084_1085_transaction_geometry_control_instrumentation -ne $runtimeV420Geometry -or
    [bool]$receipt.transaction_geometry_instrumentation -ne ($runtimeV420Geometry -or $runtimeV421) -or
    [bool]$receipt.transaction_geometry_compile_definition_verified -ne ($runtimeV420Geometry -or $runtimeV421) -or
    [bool]$receipt.runtime_phase_sweep_84_117_control_instrumentation -ne [bool]$runtimePhaseSweep84117ControlBuild -or
    [bool]$receipt.no_reset_control_instrumentation -ne [bool]$noResetControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation -ne [bool]$phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation -ne [bool]$phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation -ne [bool]$phasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation -ne [bool]$phasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation -ne [bool]$phasecycleGapSource1Rotate8Origin24ReinstallControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation -ne [bool]$phasecycleGapSource1Rotate8Origin24ControlBuild -or
    [bool]$receipt.rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation -ne [bool]$phasecycleGapSource1Rotate8Origin8ControlBuild) {
    throw 'Copy-benchmark build receipt does not match the radio-disabled image'
}
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $baseline).Hash -ne $baselineSha) {
    throw 'Qualified baseline image hash does not match'
}
if (-not $PlanOnly -and (Test-Path -LiteralPath $evidencePath)) {
    throw "Refusing to overwrite existing evidence directory: $evidencePath"
}
if ($PlanOnly) {
    "Target: enrolled $BoardId only; resolve USB serial identity before each app-only flash."
    "Experiment: radio-off mode $Mode; enrolled $BoardId only; instrumented driver diagnostics: $([bool]$instrumentedBuild); raw-status extension: $([bool]$rawStatusBuild); passive transaction geometry: $([bool]($runtimeV420Geometry -or $runtimeV421))."
    if ($runtimeMap) {
        $mapCapability = if ($runtimeV421) { $v421Capability } elseif ($runtimeV420Geometry) { $v420GeometryCapability } else { $v420Capability }
        $mapTuple = "DSTMAP $RuntimeDestinationBaseShiftBytes $RuntimeDestinationStrideBytes $RuntimePreBoundaryRotation"
        "Flash capability: $mapCapability. Runtime selector: $mapTuple."
    } elseif ($runtimePhaseSweep84117ControlBuild) {
        "Flash admission capability: copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control; expected firmware profile: $expectedDualResetProfile; runtime destination offset: +$RuntimeDestinationBaseShiftBytes bytes; fixed allocation slack: +117 bytes."
    } elseif ($runtimePhaseAddress84116117ControlBuild) {
        "Flash admission capability: copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control; expected firmware profile: $expectedDualResetProfile; runtime destination offset: +$RuntimeDestinationBaseShiftBytes bytes; fixed allocation slack: +117 bytes."
    } elseif ($runtimeDestinationBaseShift84To87ControlBuild) {
        "Flash admission capability: copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control; expected firmware profile: $expectedDualResetProfile; runtime destination offset: +$RuntimeDestinationBaseShiftBytes bytes; fixed allocation slack: +87 bytes."
    } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild) {
        "Flash admission capability: copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control; expected firmware profile: $expectedDualResetProfile."
    }
    if ($Mode -eq 'phasecycle-gap32-source1-rotate8-1084' -and ($boundarySelectiveResetControlBuild -or $boundaryInternalCanaryNoResetControlBuild)) {
        if ($boundaryDualResetOrderControlBuild) {
            if ($boundaryDualResetExtendedEpochControlBuild) {
                if ($runtimeMap) {
                    if ($runtimeV420Geometry) {
                        "v4.20.1 geometry image using $mapVersion mapping, $DualResetOrder. Trial 0 uses stride 1084. Trial 1 uses the selected mapping with post-boundary rotation 3. Passive v3.7 transaction geometry is recorded; capacity is 1192443 bytes. Timeout leaves copy integrity INCONCLUSIVE."
                    } else {
                        "$($mapVersion).0 $DualResetOrder. Trial 0 uses stride 1084. Trial 1 uses the selected mapping with post-boundary rotation 3. Capacity is 1192443 bytes. Timeout leaves copy integrity INCONCLUSIVE."
                    }
                } elseif ($runtimePhaseSweep84117ControlBuild) {
                    "v4.19.0 $DualResetOrder phase sweep: keep the +117-byte reserve fixed and test every destination offset +84..+117, covering all 32 phases and equal-phase controls. Timeout receipts must match the setup-derived address and GDMA signature; outcomes by phase are compared without causal attribution. Radio stays uninitialized and the wrapper restores the radio-off baseline."
                } elseif ($runtimePhaseAddress84116117ControlBuild) {
                    "v4.18.0 $DualResetOrder equal-phase address discriminator: use one firmware image and a fixed +117-byte destination reserve. Offsets +84/+116 and +85/+117 hold phase constant while moving the absolute address by 32 bytes; setup reports the effective address and any attempt-1,753 timeout is checked against it. Radio stays uninitialized and the wrapper restores the radio-off baseline."
                } elseif ($runtimeDestinationBaseShift84To87ControlBuild) {
                    "v4.17.0 $DualResetOrder runtime-offset discriminator: use one firmware image and one fixed +87-byte destination reserve while selecting only the mapped-trial-1 base offset (+$RuntimeDestinationBaseShiftBytes bytes) before the run. A matching attempt-1,753 stall must match the preregistered phase/address for that selected offset; other stalls remain INCONCLUSIVE. Radio stays uninitialized and the wrapper restores the radio-off baseline."
                } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild) {
                    "v4.16.0 $DualResetOrder discriminator: preserve v4.15.0's operation 652 mapping and advance the destination base by exactly one byte, from +86 to +87, changing phase 30 to 31. A matching stall is registered at 0x3C0DD17F; other stalls remain INCONCLUSIVE. Radio stays uninitialized and the wrapper restores the radio-off baseline."
                } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild) {
                    "v4.15.0 $DualResetOrder discriminator: preserve v4.14.0's operation 652 mapping and advance the destination base by exactly one byte, from +85 to +86, changing phase 29 to 30. A matching stall is registered at 0x3C0DD17E; other stalls remain INCONCLUSIVE. Radio stays uninitialized and the wrapper restores the radio-off baseline."
                } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild) {
                    "v4.14.0 $DualResetOrder discriminator: preserve operation 652 and move only the mapped destination base from +84 to +85, changing phase 28 to 29. If it stalls, expect address 0x3C0DD17D; other outcomes remain INCONCLUSIVE. Radio stays uninitialized and the wrapper restores the radio-off baseline."
                } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild) {
                    "v4.13.1 $DualResetOrder discriminator: preserve v4.12's mapped operation/phase and shift only the destination base by +32 bytes (+52 to +84). If operation 652 stalls again, expect address 0x3C0DD17C at phase 28. Other outcomes remain INCONCLUSIVE; radio stays uninitialized and the wrapper restores the radio-off baseline."
                } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild) {
                    "v4.12.0 $DualResetOrder discriminator: preserve the v4.11 three-slot rotation and change only the mapped-trial-1 destination base shift from +48 to +52 bytes. Register the observed phase-28 continuation at attempt 1,753 / operation 652 / slot 652 / source 12,624 / destination 706,768 / address 0x3C0DD15C. Other outcomes remain INCONCLUSIVE. Radio remains uninitialized and the wrapper restores the qualified radio-off baseline."
                } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild) {
                    "v4.11.0 $DualResetOrder discriminator: preserve v4.10's three-slot rotation and change only the mapped-trial-1 destination base shift from +44 to +48 bytes. Preregister the early attempt 1,751 signature (operation 650, slot 650, phase 0) and the later fixed-age/next-phase signatures at attempts 3,496 and 3,498. All other outcomes remain INCONCLUSIVE. Radio remains uninitialized and the wrapper restores the qualified radio-off baseline."
                } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild) {
                    "v4.10.0 $DualResetOrder discriminator: preserve the v4.9 three-slot rotation and change only the mapped-trial-1 destination base shift from +40 to +44 bytes. Preregister the fixed-age attempt 3,496 signature (operation 2,395, slot 200, phase 4) and first following phase-28 attempt 3,498 (operation 2,397, slot 202). All other outcomes remain INCONCLUSIVE. Radio remains uninitialized and the wrapper restores the qualified radio-off baseline."
                } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild) {
                    "v4.9.0 $DualResetOrder discriminator: preserve v4.8's post-canary rotation=3 and +36-byte destination base, advancing only the mapped-trial-1 destination base by a further four bytes to +40. This keeps the operation/source/logical-slot mapping fixed while testing whether the phase-0 timeout follows fixed operation age or the next phase-28 destination. Only the two preregistered timeout signatures are admitted as expected INCONCLUSIVE outcomes; any other timeout remains INCONCLUSIVE and unexpected. Radio remains uninitialized and the wrapper restores the qualified radio-off baseline."
                } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild) {
                    "v4.8.0 $DualResetOrder discriminator: preserve v4.7's post-canary rotation=3 and +32-byte destination base, advancing only the mapped-trial-1 destination base by a further four bytes to +36. This keeps the operation/source/logical-slot mapping fixed while changing destination phase from 28 to 0. Only the two preregistered timeout signatures are admitted as expected INCONCLUSIVE outcomes; any other timeout remains INCONCLUSIVE and unexpected. Radio remains uninitialized and the wrapper restores the qualified radio-off baseline."
                } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild) {
                    "v4.7.0 $DualResetOrder discriminator: preserve v4.6's 32-byte mapped-trial-1 destination base shift and change only post-canary destination rotation to three slots beginning at mapped operation 655. Baseline, reset/canary sequence, source mapping, stride, and the 5,920-operation interval remain fixed. Only the two preregistered timeout signatures are admitted as expected INCONCLUSIVE outcomes; any other timeout remains INCONCLUSIVE and unexpected. Radio remains uninitialized and the wrapper restores the qualified radio-off baseline."
                } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild) {
                    "v4.6.0 $DualResetOrder discriminator: preserve v4.5's 32-byte mapped-trial-1 destination base shift and change only post-canary destination rotation to two slots beginning at mapped operation 655. Baseline, reset/canary sequence, source mapping, stride, and the 5,920-operation interval remain fixed. Only the two preregistered timeout signatures are admitted as expected INCONCLUSIVE outcomes; any other timeout remains INCONCLUSIVE and unexpected. Radio remains uninitialized and the wrapper restores the qualified radio-off baseline."
                } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild) {
                    "v4.5.0 $DualResetOrder discriminator: retain v4.4.1's post-canary slot rotation, and shift the mapped-trial-1 destination base by exactly 32 bytes after the guarded reset and passing canary. This preserves destination phase modulo 32 and leaves trial 0, source sequence, stride, reset/canary sequence, and 5,920-operation epoch fixed. A timeout stops without another reset and remains INCONCLUSIVE; radio stays uninitialized and the wrapper restores the qualified radio-off baseline."
                } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild) {
                    "v4.4.1 $DualResetOrder discriminator: preserve the v4.3.1 mapping through the guarded reset and passing canary at the first boundary, then rotate the destination slot by one beginning at mapped operation 655. Source sequence, stride, baseline, reset sequence, canary, and 5,920-operation epoch remain fixed; a timeout stops without another reset and is INCONCLUSIVE. Radio stays uninitialized and the wrapper restores the qualified radio-off baseline."
                } elseif ($boundaryDualResetExtendedEpochDestinationRotate1ControlBuild) {
                    "v4.4.0 $DualResetOrder discriminator: preserve the 1,099-copy baseline, both guarded resets, internal-SRAM canary, source sequence, stride and 5,920-operation mapped epoch; change only post-canary destination slot mapping from rotation 0 to rotation 1. A timeout stops without another reset and remains INCONCLUSIVE. Radio stays uninitialized and the wrapper restores the qualified radio-off baseline."
                } else {
                    "v4.3 $DualResetOrder arm: run the 1,099-copy baseline; at global attempt 1,755 take four strict snapshots around the two separately guarded RX/TX resets in the requested order; pass the internal-SRAM GDMA canary; then execute 5,265 mapped copies after the canary (5,920 operations in trial 1 total). Any mapped timeout stops without another reset and is INCONCLUSIVE. Radio remains uninitialized and the wrapper restores the qualified radio-off baseline."
                }
            } else {
                "v4.2 $DualResetOrder arm: run the 1,099-copy baseline; at global attempt 1,755 take four strict snapshots around the two separately guarded RX/TX resets in the requested order; then run one internal-SRAM GDMA canary before resuming mapped work. A guard or canary failure stops safely; mapped timeout is INCONCLUSIVE. Radio initialization is absent, no RF command is issued, and the wrapper restores the qualified radio-off baseline."
            }
        } elseif ($boundaryInternalCanaryNoResetControlBuild) {
            'v4.1 no-reset control: require an explicit NONE selector and zero reset API calls; after the verified baseline, record the pre-canary idle snapshot, run one 1,052-byte internal-SRAM GDMA canary, verify the post-canary idle counters, then resume the mapped workload. Capture boundaries at global attempts 1,755 and 2,854. Any canary failure stops before mapped work; an expected mapped timeout remains INCONCLUSIVE. The wrapper restores the radio-off baseline.'
        } elseif ($boundaryInternalCanaryControlBuild) {
            "v4.0 $SelectiveResetChannel arm: after the guarded reset and both parked-link snapshots at attempt 1,755, run one 1,052-byte internal-SRAM GDMA source-to-stage canary before mapped copies resume. Continue only after exact byte/CRC/callback checks pass. If it does not pass, stop mapped work and preserve INCONCLUSIVE; restore the qualified radio-off baseline."
        } elseif ($boundaryStateSnapshotControlBuild) {
            "v3.9 $SelectiveResetChannel arm: run the 1,099-copy baseline, then capture read-only GDMA state immediately before and after the guarded reset at global attempt 1,755. Reset only if software state is idle, counters agree, errors and masked pending status are clear, and both RX/TX descriptor engines report parked. Submit operation 655 only after the post-reset state is still safe; timeouts never trigger another reset. Radio initialization is absent; no RF command is issued."
        } else {
        "v3.8 $SelectiveResetChannel arm: run the 1,099-copy baseline and then 655 mapped copies. At global attempt 1,755, take a fresh GDMA snapshot; only if the idle FSM, equal callback/start/EOF counters, dma_may_be_active=false, and zero error counters all pass, reset only $SelectiveResetChannel, verify the same strict post-reset conditions, and submit operation 655. No channel reset follows a timeout. Radio initialization is absent; no RF command is issued."
        }
    } elseif ($Mode -eq 'phasecycle-gap32-source1-rotate8-1084' -and $noResetControlBuild) {
        'Matched v3.7 no-reset control: no channel reset is issued; run the same mapped workload and capture snapshots at global attempts 1,755 and 2,854. No radio or RF command is issued.'
    } elseif ($Mode -eq 'phasecycle-gap32-source1-rotate8-1084' -and $phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild) {
        "Two trials: a 1,099-copy control, one $SelectiveResetChannel-only GDMA reset at a strict idle barrier, then one 1,755-operation mapped epoch. Record pre-start snapshots at global attempts 1,755 and 2,854; no radio or RF command is issued."
    } elseif ($Mode -eq 'phasecycle-gap32-source1-rotate8-1084' -and $phasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlBuild) {
        $resetIntervalComparison = if ($ResetInterval -eq 1754) { 'matches the previously observed 1,754-operation completion boundary' } else { 'is one operation beyond the previously observed 1,754-operation completion boundary' }
        "Four trials: a 1,099-copy control followed by three $ResetInterval-operation mapped epochs with backlog 4. Reset the same RX/TX channel pair after each mapped epoch; record pending IRQ state around each reset. The selected interval $resetIntervalComparison. No radio or RF command is issued."
    }
    elseif ($Mode -eq 'phasecycle-gap32-source1-rotate8-1084' -and $phasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlBuild) { 'Four matched 1,099-copy trials with the v3.3 origin-24/source-one/rotate-eight workload, backlog 4 and the same channel pair; reset both existing GDMA channel FSMs after trials 0, 1, and 2 without deleting or reinstalling channels. Read and record pending RX/TX IRQ state around each reset; no radio or RF command is issued.' }
    elseif ($Mode -eq 'phasecycle-gap32-source1-rotate8-1084' -and $phasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlBuild) { 'Four 1,099-copy trials with the v2.5 origin24 source/destination mapping and backlog 4; reinstall the handle after trials 0, 1, and 2. This holds the failing workload and backlog fixed while limiting each handle to 1,099 copies.' }
    elseif ($Mode -eq 'phasecycle-gap32-source1-rotate8-1084' -and $phasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlBuild) { 'Five 1,099-copy trials with the v2.5 origin24 source/destination mapping; backlog 4 on the sequential trial, one GDMA reinstall, then four mapped source-one/rotate-eight trials on the same post-reinstall handle. This raises post-reset per-object reuse above the v2.6 failure estimate while holding mapping and destination origin fixed.' }
    elseif ($Mode -eq 'phasecycle-gap32-source1-rotate8-1084' -and $phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild) { 'Five 1,099-copy trials with the v2.5 origin24 mapping and backlog 4. Retain each transaction TX/RX link-list storage, require CPU ownership on every remount, and refuse to start if either mount fails; reset only the channels after trial 0 while preserving the handle and pool.' }
    elseif ($Mode -eq 'phasecycle-gap32-source1-rotate8-1084' -and $phasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlBuild) { 'Five 1,099-copy trials with the v2.5 origin24 mapping and backlog 4. After trial 0, reset only the connected RX/TX GDMA channels at a verified idle barrier; keep the same async memcpy handle, transaction pool, counters and descriptor allocator for all mapped trials.' }
    elseif ($Mode -eq 'frame-repeat') { 'Two repeated per-frame AHB GDMA full-spool copies, with this handle installed alone.' }
    elseif ($Mode -eq 'frame-permute') { 'Two per-frame copies on one DMA handle; second spool maps source frame i to destination slot (7*i) mod 1098 and samples internal heap.' }
    elseif ($Mode -eq 'frame-reinstall') { 'Two sequential per-frame copies; uninstall and reinstall the no-burst DMA handle between spools.' }
    elseif ($Mode -eq 'frame-backlog1') { 'Four sequential per-frame spools on one no-burst handle with backlog=1; each completion is awaited before the next request.' }
    elseif ($Mode -eq 'frame-backlog2') { 'Four sequential per-frame spools on one no-burst handle with backlog=2; each completion is awaited before the next request.' }
    elseif ($Mode -eq 'aligned-psram') { 'One 2,048-operation run of 1,024-byte aligned copies into a bounded 32 KiB PSRAM ring, using one backlog-2 no-burst handle.' }
    elseif ($Mode -eq 'aligned-destination-1052') { 'Four sequential 1,099-copy spool trials preserving the 1,052/908-byte lengths and source offsets while placing destinations at a 1,056-byte stride (32-byte aligned), with the backlog-2 handle.' }
    elseif ($Mode -eq 'phase28-destination-1052') { 'Four sequential 1,099-copy spool trials at a fixed destination phase of 28 mod 32 and a 1,056-byte stride, reproducing the failing 4+1,024+24-byte RX split while preserving payload sequence and backlog=2.' }
    elseif ($Mode -eq 'phasecycle-gap32-1084') { 'Four sequential 1,099-copy trials with original source offsets, transfer lengths and destination phase sequence, but a 1,084-byte destination stride that leaves a 32-byte zero gap after each full frame; backlog=2.' }
    elseif ($Mode -eq 'phasecycle-gap32-rotate1-1084') { 'Four sequential 1,099-copy trials; trial 0 is the sequential 1,084-byte-stride control, then trials 1-3 map source frame i to destination slot i+1 mod 1098, preserving the address set while rotating destination order and phase.' }
    elseif ($Mode -eq 'phasecycle-gap32-rotate8-1084') { 'Four sequential 1,099-copy trials; trial 0 is sequential, then trials 1-3 map source frame i to destination slot (i+8) mod 1098. Source order is retained and operations 0-1089 preserve destination phase while changing destination order; the final eight wrapped slots are phase+8 mod32. The former slot 657 occurs at operation 649.' }
    elseif ($Mode -eq 'phasecycle-gap32-source1-rotate8-1084' -and $phasecycleGapSource1Rotate8Origin24ReinstallEachControlBuild) { 'Four 1,099-copy trials with the v2.5 origin24 mapping; reinstall the same backlog=2 frame handle after trials 0, 1, and 2. Every mapped trial begins with fresh per-handle counters while source1/destination-rotate8 order, destination origin and phase are preserved.' }
    elseif ($Mode -eq 'phasecycle-gap32-source1-rotate8-1084' -and $phasecycleGapSource1Rotate8Origin24ReinstallControlBuild) { 'Four 1,099-copy trials with the v2.5 origin24 mapping and the same backlog=2 handle reinstalled after passing trial 0; trials 1-3 retain source1/destination-rotate8 order. Compare the fresh-handle trial 1 with v2.5 while preserving destination origin and phase.' }
    elseif ($Mode -eq 'phasecycle-gap32-source1-rotate8-1084' -and $phasecycleGapSource1Rotate8Origin24ControlBuild) { 'Four 1,099-copy trials with v2.2 source/destination mapping and a destination origin shifted +24 bytes. Operation 643 is phase 12; the next phase-28 event is operation 647. This changes origin only while source order, destination order, stride, lengths and backlog stay fixed.' }
    elseif ($Mode -eq 'phasecycle-gap32-source1-rotate8-1084' -and $phasecycleGapSource1Rotate8Origin8ControlBuild) { 'Four 1,099-copy trials with v2.2 source/destination mapping and a destination origin shifted +8 bytes. This changes operation 657 from phase 28 to phase 4 while holding source order, destination order, stride, lengths and backlog fixed; phase-28 events now occur at indexes i congruent to 3 mod 8.' }
    elseif ($Mode -eq 'phasecycle-gap32-source1-rotate8-1084' -and $phasecycleGapSource1Rotate8Origin4ControlBuild) { 'Four 1,099-copy trials with v2.2 source/destination mapping and a destination origin shifted +4 bytes. This changes operation 657 from phase 28 to phase 0 while holding source offset 18,936, destination slot 665, stride, lengths, order and backlog fixed; the phase-cycle still traverses all eight destination phases.' }
    elseif ($Mode -eq 'phasecycle-gap32-source1-rotate8-1084') { 'Four 1,099-copy trials. Trial 0 is sequential; trials 1-3 map source frame (i+1) mod1098 to destination slot (i+8) mod1098. At operation 657 this holds destination slot 665, phase 28 and address fixed while changing source offset 17,884->18,936; source offset 17,884 moves to operation 656.' }
    else { 'Twelve balanced CPU frame-copy versus eight-frame staged AHB GDMA comparisons.' }
    if ($instrumentedBuild) { 'The candidate enables GDMA event counters and extra EOF/error callbacks; timing may be perturbed.' }
    if ($RawStatusInstrumentation) { 'Captures per-IRQ raw/masked status, EOF/error co-occurrence, and non-destructive pending status at task-time snapshots.' }
    if ($freezeFrameBuild) { 'Adds read-only RX/TX descriptor cursors, parked-state bits, current link heads, and buffer-mount return codes.' }
    if ($liveStatusBuild) {
        "Additionally captures read-only live EOF, interrupt-enable, and FIFO status registers at timeout; records EOF latches immediately before start $diagnosticSnapshotStart."
        'The RX-null driver variant is enabled; there are no descriptor-memory reads, FIFO pops, status clears, or DMA stops.'
    } elseif ($FreezeFrameRxNullInstrumentation) { 'Additionally null-terminates only the final nonempty RX descriptor; TX links and EOF/owner settings are unchanged.' }
    if ($extmemStatusBuild) { "Also captures read-only S3 group EXTMEM_REJECT raw/status/address before start $diagnosticSnapshotStart and at timeout; no interrupt or permission settings are changed." }
    'Physical operations: app-only candidate install, USB-only benchmark, app-only IQTEL2 restore, radio-off verification.'
    'RF commands: none.'
    "Evidence output: $evidencePath"
    return
}
New-Item -ItemType Directory -Path $evidencePath | Out-Null
try {
    Copy-Item -LiteralPath $imagePath -Destination (Join-Path $evidencePath 'firmware.bin')
    Copy-Item -LiteralPath $buildReceiptPath -Destination (Join-Path $evidencePath 'build-receipt.json')
$capabilityMode = if ($noResetControlBuild) { 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control' } elseif ($phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild) { 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control' } elseif ($phasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlBuild) { 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control' } elseif ($phasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlBuild) { 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control' } elseif ($phasecycleGapSource1Rotate8Origin24ReinstallEachControlBuild) { 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control' } elseif ($phasecycleGapSource1Rotate8Origin24ReinstallControlBuild) { 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control' } elseif ($phasecycleGapSource1Rotate8Origin24ControlBuild) { 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control' } elseif ($phasecycleGapSource1Rotate8Origin8ControlBuild) { 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control' } elseif ($phasecycleGapSource1Rotate8Origin4ControlBuild) { 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control' } elseif ($phasecycleGapSource1Rotate8ControlBuild) { 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-control' } elseif ($phasecycleGapRotate8ControlBuild) { 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-rotate8-control' } elseif ($phasecycleGapRotate1ControlBuild) { 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-rotate1-control' } elseif ($phasecycleGapControlBuild) { 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-control' } elseif ($phase28DestinationControlBuild) { 'copybench-gdma-freeze-frame-rx-null-extmem-phase28-guard-control' } elseif ($alignedDestinationControlBuild) { 'copybench-gdma-freeze-frame-rx-null-extmem-aligned-destination-control' } elseif ($backlogControlBuild) { 'copybench-gdma-freeze-frame-rx-null-extmem-backlog-control' } elseif ($FreezeFrameRxNullExtmemStatusInstrumentation) { 'copybench-gdma-freeze-frame-rx-null-extmem-status' } elseif ($FreezeFrameRxNullLiveStatusInstrumentation) { 'copybench-gdma-freeze-frame-rx-null-live-status' } elseif ($FreezeFrameRxNullInstrumentation) { 'copybench-gdma-freeze-frame-rx-null' } elseif ($FreezeFrameInstrumentation -and $receipt.profile -eq 's3-quad-psram-copybench-1.1.0-aligned-psram') { 'copybench-gdma-aligned-psram' } elseif ($FreezeFrameInstrumentation) { 'copybench-gdma-freeze-frame' } elseif ($RawStatusInstrumentation) {
        'copybench-gdma-raw-status'
    } elseif ($DriverInstrumentation) { 'copybench-gdma-diag' } else { 'copybench' }
    if ($boundaryStateSnapshotControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control' }
    elseif ($boundarySelectiveResetControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control' }
    if ($phasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control' }
    if ($phasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control' }
    if ($phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-retained-linklists-channelreset-backlog4-control' }
    if ($phasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control' }
    if ($phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control' }
    if ($phasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control' }
    if ($phasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control' }
    if ($phasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control' }
    if ($phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild -and -not $noResetControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control' }
    if ($boundaryInternalCanaryNoResetControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control' }
    if ($boundaryInternalCanaryControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control' }
    if ($boundaryDualResetExtendedEpochControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control' }
    if ($boundaryDualResetExtendedEpochDestinationRotate1ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control' }
    if ($runtimeV421) { $capabilityMode = $v421Capability }
    elseif ($runtimeV420Geometry) { $capabilityMode = $v420GeometryCapability }
    elseif ($runtimeV420Base) { $capabilityMode = $v420Capability }
    elseif ($runtimePhaseSweep84117ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control' }
    elseif ($runtimePhaseAddress84116117ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control' }
    elseif ($runtimeDestinationBaseShift84To87ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control' }
    elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control' }
    elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control' }
    elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control' }
    elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control' }
    elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control' }
    elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control' }
    elseif ($boundaryDualResetExtendedEpochDestinationRotate1ControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control' }
    elseif ($boundaryDualResetExtendedEpochControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control' }
    elseif ($boundaryDualResetOrderControlBuild) { $capabilityMode = 'copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control' }
    New-Item -ItemType Directory -Path $privatePath -Force | Out-Null
    $flashCliLog = Join-Path $privatePath 'flash-copybench-cli.log'
    & $python $flashTool --board-id $BoardId --board-manifest $manifestPath --identity-map $IdentityMap `
        --image $imagePath --sha256 $receipt.sha256 --capability-mode $capabilityMode `
        --output (Join-Path $evidencePath "flash-copybench-$BoardId.json") `
        --private-log-dir (Join-Path $privatePath 'flash-copybench') 2>&1 |
        ForEach-Object { $_.ToString() } | Set-Content -LiteralPath $flashCliLog -Encoding utf8
    $flashExitCode = $LASTEXITCODE
    if ($flashExitCode -ne 0) { throw "$BoardId copy-benchmark flash or radio-off identity verification failed; inspect the private CLI log" }
    $benchArgs = @($benchTool, '--board-id', $BoardId, '--identity-map', $IdentityMap, '--image', $imagePath,
        '--build-receipt', $buildReceiptPath, '--mode', $Mode, '--output', (Join-Path $evidencePath 'copy-benchmark.json'))
    if ($phasecycleGapSource1Rotate8Origin4ControlBuild) {
        $benchArgs += '--rx-null-extmem-phasecycle-gap-source1-rotate8-origin4-control-instrumentation'
    }
    if ($phasecycleGapSource1Rotate8Origin24ReinstallControlBuild) {
        $benchArgs += '--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-reinstall-control-instrumentation'
    }
    if ($phasecycleGapSource1Rotate8Origin24ReinstallEachControlBuild) {
        $benchArgs += '--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-reinstall-each-control-instrumentation'
    }
    if ($phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild) {
        $benchArgs += '--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-channelrecreate-backlog4-control-instrumentation'
    }
    if ($phasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlBuild) {
        $benchArgs += '--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control-instrumentation'
    }
    if ($phasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlBuild) {
        $benchArgs += '--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-reinstall-each-backlog4-control-instrumentation'
    }
    if ($phasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlBuild) {
        $benchArgs += '--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-reinstall-backlog4-control-instrumentation'
    }
    if ($phasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlBuild) {
        $benchArgs += '--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-channelreset-backlog4-control-instrumentation'
    }
    if ($phasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlBuild) {
        $benchArgs += '--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-channelreset-each-backlog4-control-instrumentation'
    }
    if ($phasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlBuild) {
        $benchArgs += '--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-channelreset-interval-backlog4-control-instrumentation'
        $benchArgs += @('--reset-interval', [string]$ResetInterval)
    }
    if ($boundarySelectiveResetControlBuild) {
        $benchArgs += '--boundary-selective-reset-control-instrumentation'
        $benchArgs += @('--selective-reset-channel', $SelectiveResetChannel)
    }
    if ($boundaryStateSnapshotControlBuild) {
        $benchArgs += '--boundary-state-snapshot-control-instrumentation'
    }
    if ($boundaryInternalCanaryControlBuild) {
        $benchArgs += '--boundary-internal-canary-control-instrumentation'
    }
    if ($boundaryInternalCanaryNoResetControlBuild) {
        $benchArgs += '--boundary-internal-canary-no-reset-control-instrumentation'
        $benchArgs += @('--selective-reset-channel', 'NONE')
    }
    if ($boundaryDualResetOrderControlBuild) {
        $benchArgs += '--boundary-dual-reset-order-control-instrumentation'
        $benchArgs += @('--dual-reset-order', $DualResetOrder)
    }
    if ($boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild) {
        $benchArgs += '--boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control-instrumentation'
    }
    if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild) {
        $benchArgs += '--boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control-instrumentation'
    }
    if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild) {
        $benchArgs += '--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control-instrumentation'
    }
    if ($runtimeMap) {
        $mapFlag = if ($runtimeV421) { '--runtime-phase-preserving-rotation-1084-control-instrumentation' }
                   else { '--runtime-stride-rotation-1084-1085-control-instrumentation' }
        $benchArgs += @($mapFlag,
            '--runtime-destination-base-shift-bytes', [string]$RuntimeDestinationBaseShiftBytes,
            '--runtime-destination-stride-bytes', [string]$RuntimeDestinationStrideBytes,
            '--runtime-pre-boundary-rotation', [string]$RuntimePreBoundaryRotation)
    } elseif ($runtimePhaseSweep84117ControlBuild) {
        $benchArgs += '--runtime-phase-sweep-84-117-control-instrumentation'
        $benchArgs += @('--runtime-destination-base-shift-bytes', [string]$RuntimeDestinationBaseShiftBytes)
    } elseif ($runtimePhaseAddress84116117ControlBuild) {
        $benchArgs += '--runtime-phase-address-discriminator-84-85-116-117-control-instrumentation'
        $benchArgs += @('--runtime-destination-base-shift-bytes', [string]$RuntimeDestinationBaseShiftBytes)
    } elseif ($runtimeDestinationBaseShift84To87ControlBuild) {
        $benchArgs += '--runtime-destination-base-shift-84-87-control-instrumentation'
        $benchArgs += @('--runtime-destination-base-shift-bytes', [string]$RuntimeDestinationBaseShiftBytes)
    } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild) {
        $benchArgs += '--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control-instrumentation'
    } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild) {
        $benchArgs += '--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control-instrumentation'
    } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild) {
        $benchArgs += '--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control-instrumentation'
    } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild) {
        $benchArgs += '--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control-instrumentation'
    } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild) {
        $benchArgs += '--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control-instrumentation'
    } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild) {
        $benchArgs += '--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control-instrumentation'
    } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild) {
        $benchArgs += '--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control-instrumentation'
    }
    if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild) {
        $benchArgs += '--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control-instrumentation'
    }
    if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild) {
        $benchArgs += '--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control-instrumentation'
    }
    if ($phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild) {
        $benchArgs += '--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-selective-channelreset-backlog4-control-instrumentation'
        $benchArgs += @('--selective-reset-channel', $SelectiveResetChannel)
    }
    if ($phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild) {
        $benchArgs += '--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-retained-linklists-channelreset-backlog4-control-instrumentation'
    }
    if ($phasecycleGapSource1Rotate8Origin24ControlBuild) {
        $benchArgs += '--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-control-instrumentation'
    }
    if ($phasecycleGapSource1Rotate8Origin8ControlBuild) {
        $benchArgs += '--rx-null-extmem-phasecycle-gap-source1-rotate8-origin8-control-instrumentation'
    }
    & $python @benchArgs
    $benchmarkExitCode = $LASTEXITCODE
    $benchmarkReceiptPath = Join-Path $evidencePath 'copy-benchmark.json'
    if (-not (Test-Path -LiteralPath $benchmarkReceiptPath)) {
        throw "Host benchmark exited $benchmarkExitCode without producing a receipt; inspect the runner output. The qualified baseline will be restored."
    }
    $benchmarkReceipt = Get-Content -Raw -LiteralPath $benchmarkReceiptPath | ConvertFrom-Json
    $benchmarkDisposition = [string]$benchmarkReceipt.result
    if ($runtimeMap) {
        $expectedAck = "DSTMAP OK shift=$RuntimeDestinationBaseShiftBytes stride=$RuntimeDestinationStrideBytes pre_rotation=$RuntimePreBoundaryRotation"
        if ($benchmarkExitCode -ne 0 -or @($benchmarkReceipt.errors).Count -ne 0 -or
            $benchmarkReceipt.runtime_destination_map_ack -cne $expectedAck -or
            $benchmarkReceipt.board_id -cne $BoardId -or $benchmarkReceipt.image_sha256 -ne $receipt.sha256 -or
            $benchmarkReceipt.safeinfo_before -notmatch 'radio=off' -or $benchmarkReceipt.safeinfo_after -notmatch 'radio=off') {
            throw "$mapVersion host receipt did not verify the selected cell, image, and radio-off status"
        }
        $expectedMapTimeout = if ($runtimeV421) { 'V421_DMA_COMPLETION_TIMEOUT' } else { 'V420_DMA_COMPLETION_TIMEOUT' }
        if ($benchmarkReceipt.experiment_outcome -eq $expectedMapTimeout) {
            if ($benchmarkDisposition -ne 'INCONCLUSIVE' -or $benchmarkReceipt.copy_integrity_result -ne 'INCONCLUSIVE' -or
                $null -eq $benchmarkReceipt.dma_timeout_record) { throw "$mapVersion timeout lacks its incomplete-integrity receipt" }
        } elseif ($benchmarkReceipt.experiment_outcome -ne 'BOUNDARY_DUAL_RESET_EPOCH_COMPLETED' -or
                  $benchmarkReceipt.copy_integrity_result -ne 'PASS' -or @($benchmarkReceipt.trials).Count -ne 2 -or
                  @($benchmarkReceipt.boundary_internal_canaries).Count -ne 1) {
            throw "$mapVersion mapped trial lacks its verified completion, both trials, and internal canary"
        }
    } elseif ($boundaryDualResetOrderControlBuild) {
        $outcome = [string]$benchmarkReceipt.experiment_outcome
        $channels = @($DualResetOrder.Split('-'))
        $resets = @($benchmarkReceipt.boundary_reset_records)
        $hardwareSnapshots = @($benchmarkReceipt.boundary_reset_hw_snapshots)
        $boundarySnapshots = @($benchmarkReceipt.boundary_snapshots)
        $events = @($benchmarkReceipt.device_event_order)
        $canaries = @($benchmarkReceipt.boundary_internal_canaries)
        $preBoundaryUnexpectedTimeout = $false
        $preBoundaryExpectedV411Timeout = $false
        $runtimePhaseSweepBoundaryTelemetryDivergence = $false
        if (($runtimeShiftControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild) -and
            $outcome -match '^BOUNDARY_DUAL_RESET_(TIMEOUT|UNEXPECTED_TIMEOUT)_AT_(\d+)$' -and
            ([int]$Matches[2] -lt 1755 -or ($runtimePhaseSweep84117ControlBuild -and [int]$Matches[2] -eq 1755))) {
            $preBoundaryAttempt = [int]$Matches[2]
            $preBoundaryExpectedV411Timeout = $outcome -eq "BOUNDARY_DUAL_RESET_TIMEOUT_AT_$preBoundaryAttempt"
            $preBoundaryTimeout = if ($preBoundaryExpectedV411Timeout) { $benchmarkReceipt.expected_boundary_timeout_record } else { $benchmarkReceipt.unexpected_boundary_timeout_record }
            $firstTrial = @($benchmarkReceipt.trials | Where-Object { [int]$_.trial -eq 0 })
            $preBoundaryEvents = @('trial:0', "boundary_dual_reset_timeout:$preBoundaryAttempt")
            $runtimePhaseSweepBoundaryTelemetryDivergence = (
                $runtimePhaseSweep84117ControlBuild -and $preBoundaryAttempt -eq 1755 -and
                $benchmarkDisposition -eq 'INCONCLUSIVE' -and
                $benchmarkReceipt.expected_boundary_timeout -eq $false -and
                $benchmarkReceipt.summary.timeout_signature_validated -eq $false -and
                [int]$benchmarkReceipt.summary.reset_events -eq 2 -and
                [int]$benchmarkReceipt.summary.reset_api_calls -eq 2 -and
                @($benchmarkReceipt.summary.global_boundary_attempts_observed).Count -eq 1 -and
                [int]$benchmarkReceipt.summary.global_boundary_attempts_observed[0] -eq 1755 -and
                $benchmarkReceipt.summary.post_reset_internal_canary -eq 'PASS' -and
                $resets.Count -eq 0 -and $hardwareSnapshots.Count -eq 0 -and
                $boundarySnapshots.Count -eq 0 -and $canaries.Count -eq 0 -and
                ($events -join '|') -eq ($preBoundaryEvents -join '|')
            )
            $registeredV411Signature = if ($runtimePhaseAddress84116117ControlBuild -or $runtimePhaseSweep84117ControlBuild) {
                $baseText = [string]$benchmarkReceipt.setup.mapped_trial_1_destination_base_address
                $baseValue = if ($baseText -match '^0x[0-9a-fA-F]+$') { [Convert]::ToUInt64($baseText.Substring(2), 16) } else { [uint64]0 }
                $expectedV418AddressValue = $baseValue + [uint64]706768
                $expectedV418Address = '0x{0:x}' -f $expectedV418AddressValue
                $preBoundaryAttempt -eq 1753 -and
                [int]$benchmarkReceipt.setup.destination_allocation_shift_slack_bytes -eq 117 -and
                [int]$preBoundaryTimeout.operation_index -eq 652 -and
                [int]$preBoundaryTimeout.destination_slot -eq 652 -and
                [int]$preBoundaryTimeout.src_offset -eq 12624 -and
                [int]$preBoundaryTimeout.dst_offset -eq 706768 -and
                [string]$preBoundaryTimeout.dst_address -ieq $expectedV418Address -and
                [int]$preBoundaryTimeout.dst_phase_mod32 -eq ($expectedV418AddressValue % 32) -and
                [int]$preBoundaryTimeout.application_callbacks -eq 1751
            } elseif ($runtimeDestinationBaseShift84To87ControlBuild) {
                $expectedRuntimeAddress = switch ($RuntimeDestinationBaseShiftBytes) { 84 { '0x3C0DD17C' } 85 { '0x3C0DD17D' } 86 { '0x3C0DD17E' } 87 { '0x3C0DD17F' } }
                $expectedRuntimePhase = $RuntimeDestinationBaseShiftBytes - 56
                $preBoundaryAttempt -eq 1753 -and
                [int]$preBoundaryTimeout.operation_index -eq 652 -and
                [int]$preBoundaryTimeout.destination_slot -eq 652 -and
                [int]$preBoundaryTimeout.src_offset -eq 12624 -and
                [int]$preBoundaryTimeout.dst_offset -eq 706768 -and
                [string]$preBoundaryTimeout.dst_address -ieq $expectedRuntimeAddress -and
                [int]$preBoundaryTimeout.dst_phase_mod32 -eq $expectedRuntimePhase -and
                [int]$preBoundaryTimeout.application_callbacks -eq 1751
            } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild) {
                $preBoundaryAttempt -eq 1753 -and
                [int]$preBoundaryTimeout.operation_index -eq 652 -and
                [int]$preBoundaryTimeout.destination_slot -eq 652 -and
                [int]$preBoundaryTimeout.src_offset -eq 12624 -and
                [int]$preBoundaryTimeout.dst_offset -eq 706768 -and
                [string]$preBoundaryTimeout.dst_address -ieq '0x3C0DD17F' -and
                [int]$preBoundaryTimeout.dst_phase_mod32 -eq 31 -and
                [int]$preBoundaryTimeout.application_callbacks -eq 1751
            } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild) {
                $preBoundaryAttempt -eq 1753 -and
                [int]$preBoundaryTimeout.operation_index -eq 652 -and
                [int]$preBoundaryTimeout.destination_slot -eq 652 -and
                [int]$preBoundaryTimeout.src_offset -eq 12624 -and
                [int]$preBoundaryTimeout.dst_offset -eq 706768 -and
                [string]$preBoundaryTimeout.dst_address -ieq '0x3C0DD17E' -and
                [int]$preBoundaryTimeout.dst_phase_mod32 -eq 30 -and
                [int]$preBoundaryTimeout.application_callbacks -eq 1751
            } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild) {
                $preBoundaryAttempt -eq 1753 -and
                [int]$preBoundaryTimeout.operation_index -eq 652 -and
                [int]$preBoundaryTimeout.destination_slot -eq 652 -and
                [int]$preBoundaryTimeout.src_offset -eq 12624 -and
                [int]$preBoundaryTimeout.dst_offset -eq 706768 -and
                [string]$preBoundaryTimeout.dst_address -ieq '0x3C0DD17D' -and
                [int]$preBoundaryTimeout.dst_phase_mod32 -eq 29 -and
                [int]$preBoundaryTimeout.application_callbacks -eq 1751
            } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild) {
                $preBoundaryAttempt -eq 1753 -and
                [int]$preBoundaryTimeout.operation_index -eq 652 -and
                [int]$preBoundaryTimeout.destination_slot -eq 652 -and
                [int]$preBoundaryTimeout.src_offset -eq 12624 -and
                [int]$preBoundaryTimeout.dst_offset -eq 706768 -and
                [string]$preBoundaryTimeout.dst_address -ieq '0x3C0DD17C' -and
                [int]$preBoundaryTimeout.dst_phase_mod32 -eq 28 -and
                [int]$preBoundaryTimeout.application_callbacks -eq 1751
            } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild) {
                $preBoundaryAttempt -eq 1753 -and
                [int]$preBoundaryTimeout.operation_index -eq 652 -and
                [int]$preBoundaryTimeout.destination_slot -eq 652 -and
                [int]$preBoundaryTimeout.src_offset -eq 12624 -and
                [int]$preBoundaryTimeout.dst_offset -eq 706768 -and
                [string]$preBoundaryTimeout.dst_address -ieq '0x3C0DD15C' -and
                [int]$preBoundaryTimeout.dst_phase_mod32 -eq 28 -and
                [int]$preBoundaryTimeout.application_callbacks -eq 1751
            } else {
                (
                $preBoundaryAttempt -eq 1751 -and
                [int]$preBoundaryTimeout.operation_index -eq 650 -and
                [int]$preBoundaryTimeout.destination_slot -eq 650 -and
                [int]$preBoundaryTimeout.src_offset -eq 10520 -and
                [int]$preBoundaryTimeout.dst_offset -eq 704600 -and
                [string]$preBoundaryTimeout.dst_address -ieq '0x3C0DC8E0' -and
                [int]$preBoundaryTimeout.dst_phase_mod32 -eq 0 -and
                [int]$preBoundaryTimeout.application_callbacks -eq 1749)
            }
            $expectedTimeoutFlag = [bool]$preBoundaryExpectedV411Timeout
            $preBoundaryUnexpectedTimeout = (
                $benchmarkDisposition -eq 'INCONCLUSIVE' -and
                [bool]$benchmarkReceipt.expected_boundary_timeout -eq $expectedTimeoutFlag -and
                [bool]$benchmarkReceipt.summary.timeout_signature_validated -eq $expectedTimeoutFlag -and
                $benchmarkReceipt.summary.copy_integrity -eq 'INCONCLUSIVE' -and
                (([int]$benchmarkReceipt.summary.reset_events -eq 0 -and
                  [int]$benchmarkReceipt.summary.reset_api_calls -eq 0 -and
                  @($benchmarkReceipt.summary.global_boundary_attempts_observed).Count -eq 0 -and
                  $benchmarkReceipt.summary.post_reset_internal_canary -eq 'NOT-RUN') -or
                 $runtimePhaseSweepBoundaryTelemetryDivergence) -and
                $benchmarkReceipt.dual_reset_order -eq $DualResetOrder -and
                $benchmarkReceipt.reset_mode -eq 'BOUNDARY_DUAL_ORDER' -and
                $benchmarkReceipt.setup.radio_initialized -eq $false -and
                $benchmarkReceipt.safeinfo_before -match 'radio=off' -and
                $benchmarkReceipt.safeinfo_after -match 'radio=off' -and
                $preBoundaryTimeout.type -eq 'error' -and
                $preBoundaryTimeout.stage -eq 'dma_completion_timeout' -and
                [int]$preBoundaryTimeout.trial -eq 1 -and
                $preBoundaryTimeout.radio_initialized -eq $false -and
                [int]$benchmarkReceipt.boundary_reset_timeout_attempt -eq $preBoundaryAttempt -and
                $firstTrial.Count -eq 1 -and
                $firstTrial[0].result -eq 'PASS' -and
                [int]$firstTrial[0].operations -eq 1099 -and
                $resets.Count -eq 0 -and
                $hardwareSnapshots.Count -eq 0 -and
                $boundarySnapshots.Count -eq 0 -and
                $canaries.Count -eq 0 -and
                @($benchmarkReceipt.dma_channel_resets).Count -eq 0 -and
                ($events -join '|') -eq ($preBoundaryEvents -join '|') -and
                (($preBoundaryExpectedV411Timeout -and $registeredV411Signature) -or
                 (-not $preBoundaryExpectedV411Timeout -and -not $registeredV411Signature))
            )
        }
        if (-not $preBoundaryUnexpectedTimeout -and
            $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild -and
            $outcome -match '^BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_(\d+)$') {
            $preBoundaryAttempt = [int]$Matches[1]
            $preBoundaryTimeout = $benchmarkReceipt.unexpected_boundary_timeout_record
            $firstTrial = @($benchmarkReceipt.trials | Where-Object { [int]$_.trial -eq 0 })
            $preBoundaryEvents = @('trial:0', "boundary_dual_reset_timeout:$preBoundaryAttempt")
            $preBoundaryUnexpectedTimeout = (
                $preBoundaryAttempt -lt 1755 -and
                $benchmarkDisposition -eq 'INCONCLUSIVE' -and
                $benchmarkReceipt.expected_boundary_timeout -eq $false -and
                $benchmarkReceipt.summary.timeout_signature_validated -eq $false -and
                $benchmarkReceipt.copy_integrity_result -eq 'INCONCLUSIVE' -and
                $benchmarkReceipt.dual_reset_order -eq $DualResetOrder -and
                $benchmarkReceipt.reset_mode -eq 'BOUNDARY_DUAL_ORDER' -and
                $benchmarkReceipt.setup.radio_initialized -eq $false -and
                $benchmarkReceipt.safeinfo_before -match 'radio=off' -and
                $benchmarkReceipt.safeinfo_after -match 'radio=off' -and
                $preBoundaryTimeout.type -eq 'error' -and
                $preBoundaryTimeout.stage -eq 'dma_completion_timeout' -and
                [int]$preBoundaryTimeout.trial -eq 1 -and
                [int]$benchmarkReceipt.boundary_reset_timeout_attempt -eq $preBoundaryAttempt -and
                $preBoundaryTimeout.radio_initialized -eq $false -and
                $firstTrial.Count -eq 1 -and
                $firstTrial[0].result -eq 'PASS' -and
                [int]$firstTrial[0].operations -eq 1099 -and
                $resets.Count -eq 0 -and
                $hardwareSnapshots.Count -eq 0 -and
                $boundarySnapshots.Count -eq 0 -and
                $canaries.Count -eq 0 -and
                @($benchmarkReceipt.dma_channel_resets).Count -eq 0 -and
                ($events -join '|') -eq ($preBoundaryEvents -join '|')
            )
        }
        if ($benchmarkDisposition -eq 'FAIL' -and
            $null -ne $benchmarkReceipt.setup -and
            @($benchmarkReceipt.trials).Count -eq 0 -and
            $events.Count -eq 0 -and
            $resets.Count -eq 0 -and
            $hardwareSnapshots.Count -eq 0 -and
            $boundarySnapshots.Count -eq 0) {
            $failureDetail = @($benchmarkReceipt.errors) -join '; '
            throw "dual-reset run failed before recording a trial or reset; inspect the setup and UART receipt: $failureDetail"
        }
        if (-not $preBoundaryUnexpectedTimeout -and (
            $benchmarkReceipt.dual_reset_order -ne $DualResetOrder -or
            $benchmarkReceipt.reset_mode -ne 'BOUNDARY_DUAL_ORDER' -or
            [int]$benchmarkReceipt.summary.reset_api_calls -ne 2 -or
            $resets.Count -ne 2 -or $hardwareSnapshots.Count -ne 4 -or
            @($benchmarkReceipt.dma_channel_resets).Count -ne 0 -or
            @($benchmarkReceipt.no_reset_checkpoints).Count -ne 0)) {
            throw 'v4.2 receipt does not prove the requested two-reset order with four guarded snapshots and no unrelated resets'
        }
        for ($step = 1; -not $preBoundaryUnexpectedTimeout -and $step -le 2; $step++) {
            $reset = $resets[$step - 1]
            $channel = $channels[$step - 1]
            $mask = if ($channel -eq 'RX') { 1 } else { 2 }
            if ($reset.type -ne 'boundary_reset' -or $reset.result -ne 'PASS' -or
                [int]$reset.current_start_attempt -ne 1755 -or
                [int]$reset.operation_index -ne 655 -or
                $reset.reset_sequence_order -ne $DualResetOrder -or
                [int]$reset.reset_sequence_step -ne $step -or
                $reset.selected_reset_channel -ne $channel -or
                [int]$reset.selected_mask -ne $mask -or
                [int]$reset.reset_selected_mask -ne $mask -or
                $reset.reset_api_attempted -ne $true -or [int]$reset.reset_api_calls -ne 1 -or
                [int]$reset.reset_error -ne 0 -or $reset.radio_initialized -ne $false) {
                throw "v4.2 reset step $step does not match its registered $channel arm"
            }
        }
        $expectedHardwareStages = @('before_step1','after_step1','before_step2','after_step2')
        for ($index = 0; -not $preBoundaryUnexpectedTimeout -and $index -lt 4; $index++) {
            $snapshot = $hardwareSnapshots[$index]
            if ($snapshot.type -ne 'boundary_reset_hw_snapshot' -or
                $snapshot.stage -ne $expectedHardwareStages[$index] -or
                $snapshot.valid -ne $true -or [int]$snapshot.snapshot_error -ne 0 -or
                [int]$snapshot.rx_link_parked -ne 1 -or
                [int]$snapshot.tx_link_parked -ne 1 -or
                $snapshot.radio_initialized -ne $false) {
                throw 'v4.2 four-step hardware snapshot sequence is invalid or does not prove parked radio-off state'
            }
        }
        $canaryFailed = $outcome -in @(
            'BOUNDARY_DUAL_RESET_INTERNAL_CANARY_NOT_RUN',
            'BOUNDARY_DUAL_RESET_INTERNAL_CANARY_SUBMIT_ERROR',
            'BOUNDARY_DUAL_RESET_INTERNAL_CANARY_TIMEOUT',
            'BOUNDARY_DUAL_RESET_INTERNAL_CANARY_FAIL')
        $registeredTimeoutMatch = [regex]::Match($outcome, '^BOUNDARY_DUAL_RESET_TIMEOUT_AT_(\d+)$')
        $unexpectedV460Match = if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild) {
            [regex]::Match($outcome, '^BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_(\d+|UNKNOWN)$')
        } else { [regex]::Match('', 'a^') }
        $unexpectedV470Match = if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild) {
            [regex]::Match($outcome, '^BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_(\d+|UNKNOWN)$')
        } else { [regex]::Match('', 'a^') }
        $unexpectedV480Match = if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild) {
            [regex]::Match($outcome, '^BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_(\d+|UNKNOWN)$')
        } else { [regex]::Match('', 'a^') }
        $unexpectedV490Match = if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild) {
            [regex]::Match($outcome, '^BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_(\d+|UNKNOWN)$')
        } else { [regex]::Match('', 'a^') }
        $unexpectedV410Match = if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild) {
            [regex]::Match($outcome, '^BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_(\d+|UNKNOWN)$')
        } else { [regex]::Match('', 'a^') }
        $unexpectedV411Match = if ($runtimeShiftControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild) {
            [regex]::Match($outcome, '^BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_(\d+|UNKNOWN)$')
        } else { [regex]::Match('', 'a^') }
        if ($boundaryDualResetExtendedEpochControlBuild -and ($registeredTimeoutMatch.Success -or $unexpectedV460Match.Success -or $unexpectedV470Match.Success -or $unexpectedV480Match.Success -or $unexpectedV490Match.Success -or $unexpectedV410Match.Success -or $unexpectedV411Match.Success)) {
            $timeoutAttemptText = if ($registeredTimeoutMatch.Success) { $registeredTimeoutMatch.Groups[1].Value } elseif ($unexpectedV460Match.Success) { $unexpectedV460Match.Groups[1].Value } elseif ($unexpectedV470Match.Success) { $unexpectedV470Match.Groups[1].Value } elseif ($unexpectedV480Match.Success) { $unexpectedV480Match.Groups[1].Value } elseif ($unexpectedV490Match.Success) { $unexpectedV490Match.Groups[1].Value } elseif ($unexpectedV410Match.Success) { $unexpectedV410Match.Groups[1].Value } else { $unexpectedV411Match.Groups[1].Value }
            $timeoutAttempt = if ($timeoutAttemptText -match '^\d+$') { [int]$timeoutAttemptText } else { $null }
            if ($registeredTimeoutMatch.Success -and $null -ne $timeoutAttempt -and
                (($timeoutAttempt -lt 1756 -and -not (($runtimeShiftControlBuild -and $timeoutAttempt -eq 1753) -or ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild -and $timeoutAttempt -eq 1753) -or ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild -and $timeoutAttempt -eq 1753) -or ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild -and $timeoutAttempt -eq 1753) -or ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild -and $timeoutAttempt -eq 1753) -or ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild -and $timeoutAttempt -eq 1753) -or ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild -and $timeoutAttempt -eq 1751))) -or $timeoutAttempt -gt 7020)) {
                throw 'Dual-reset timeout is outside the 5,920-operation second trial'
            }
            $eventAttemptText = if ($null -eq $timeoutAttempt) { 'unknown' } else { [string]$timeoutAttempt }
            $expectedEvents = if ($preBoundaryUnexpectedTimeout) {
                @('trial:0', "boundary_dual_reset_timeout:$eventAttemptText")
            } else {
                @('trial:0','boundary_snapshot:1755','boundary_reset:1','boundary_reset:2','boundary_internal_canary')
            }
            $hasSecondSnapshot = $events -contains 'boundary_snapshot:2854'
            if ($hasSecondSnapshot) { $expectedEvents += 'boundary_snapshot:2854' }
            if (-not $preBoundaryUnexpectedTimeout) { $expectedEvents += "boundary_dual_reset_timeout:$eventAttemptText" }
            $expectedAttempts = if ($preBoundaryUnexpectedTimeout) { @() } elseif ($hasSecondSnapshot) { @(1755,2854) } else { @(1755) }
            if ($runtimePhaseAddress84116117ControlBuild -or $runtimePhaseSweep84117ControlBuild) {
                if ($registeredTimeoutMatch.Success) {
                    if ($timeoutAttempt -ne 1753 -or
                        $benchmarkReceipt.expected_boundary_timeout -ne $true -or
                        $benchmarkReceipt.experiment_outcome -ne 'BOUNDARY_DUAL_RESET_TIMEOUT_AT_1753') {
                        throw 'runtime phase profile expected timeout must match the setup-address-derived attempt-1,753 signature'
                    }
                    $baseText = [string]$benchmarkReceipt.setup.mapped_trial_1_destination_base_address
                    if ($baseText -notmatch '^0x[0-9a-fA-F]+$') { throw 'runtime phase profile setup has no valid effective destination base address' }
                    $expectedV418AddressValue = [Convert]::ToUInt64($baseText.Substring(2), 16) + [uint64]706768
                    $expectedV418Address = '0x{0:x}' -f $expectedV418AddressValue
                    $expectedSignature = @{
                        operation_index = 652; destination_slot = 652; src_offset = 12624; dst_offset = 706768
                        dst_address = $expectedV418Address; dst_phase_mod32 = ($expectedV418AddressValue % 32)
                        application_callbacks = 1751
                    }
                    $timeoutRecord = $benchmarkReceipt.expected_boundary_timeout_record
                    if ($timeoutRecord.type -ne 'error' -or $timeoutRecord.stage -ne 'dma_completion_timeout' -or
                        [int]$timeoutRecord.trial -ne 1 -or $timeoutRecord.radio_initialized -ne $false) {
                        throw 'runtime phase profile expected timeout record has an invalid type, stage, trial, or radio state'
                    }
                    foreach ($key in $expectedSignature.Keys) {
                        $actual = $timeoutRecord.$key
                        $expected = $expectedSignature[$key]
                        if ($key -eq 'dst_address') {
                            if ([string]$actual -ine [string]$expected) { throw "runtime phase timeout signature does not match $key" }
                        } elseif ([int]$actual -ne [int]$expected) { throw "runtime phase timeout signature does not match $key" }
                    }
                    if ([int]$benchmarkReceipt.boundary_reset_timeout_attempt -ne 1753 -or
                        [int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                        $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                        [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne $RuntimeDestinationBaseShiftBytes -or
                        (($runtimePhaseAddress84116117ControlBuild -and $RuntimeDestinationBaseShiftBytes -notin @(84,85,116,117)) -or
                         ($runtimePhaseSweep84117ControlBuild -and ($RuntimeDestinationBaseShiftBytes -lt 84 -or $RuntimeDestinationBaseShiftBytes -gt 117))) -or
                        $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only' -or
                        [int]$benchmarkReceipt.setup.destination_allocation_shift_slack_bytes -ne 117 -or
                        $benchmarkReceipt.setup.destination_base_shift_selection -ne 'runtime_operator_command') {
                        throw 'runtime phase timeout receipt lost the runtime offset, +117-byte reserve, effective address, or mapped-trial scope'
                    }
                } elseif ($benchmarkReceipt.expected_boundary_timeout -ne $false -or
                          $benchmarkDisposition -ne 'INCONCLUSIVE' -or
                          $benchmarkReceipt.summary.timeout_signature_validated -ne $false) {
                    throw 'runtime phase unexpected timeout must remain explicitly INCONCLUSIVE and unadmitted'
                }
            } elseif ($runtimeDestinationBaseShift84To87ControlBuild) {
                if ($registeredTimeoutMatch.Success) {
                    if ($timeoutAttempt -ne 1753 -or
                        $benchmarkReceipt.expected_boundary_timeout -ne $true -or
                        $benchmarkReceipt.experiment_outcome -ne 'BOUNDARY_DUAL_RESET_TIMEOUT_AT_1753') {
                        throw 'v4.17 expected timeout must match the preregistered signature selected by DSTSHIFT'
                    }
                    $expectedRuntimeAddress = switch ($RuntimeDestinationBaseShiftBytes) { 84 { '0x3C0DD17C' } 85 { '0x3C0DD17D' } 86 { '0x3C0DD17E' } 87 { '0x3C0DD17F' } }
                    $expectedRuntimePhase = $RuntimeDestinationBaseShiftBytes - 56
                    $expectedSignature = @{ operation_index = 652; destination_slot = 652; src_offset = 12624; dst_offset = 706768; dst_address = $expectedRuntimeAddress; dst_phase_mod32 = $expectedRuntimePhase; application_callbacks = 1751 }
                    $timeoutRecord = $benchmarkReceipt.expected_boundary_timeout_record
                    if ($timeoutRecord.type -ne 'error' -or $timeoutRecord.stage -ne 'dma_completion_timeout' -or
                        [int]$timeoutRecord.trial -ne 1 -or $timeoutRecord.radio_initialized -ne $false) {
                        throw 'v4.17 expected timeout record has an invalid type, stage, trial, or radio state'
                    }
                    foreach ($key in $expectedSignature.Keys) {
                        $actual = $timeoutRecord.$key
                        $expected = $expectedSignature[$key]
                        if ($key -eq 'dst_address') {
                            if ([string]$actual -ine [string]$expected) { throw "v4.17 timeout signature does not match $key" }
                        } elseif ([int]$actual -ne [int]$expected) { throw "v4.17 timeout signature does not match $key" }
                    }
                    if ([int]$benchmarkReceipt.boundary_reset_timeout_attempt -ne 1753 -or
                        [int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                        $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                        [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne $RuntimeDestinationBaseShiftBytes -or
                        $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only' -or
                        [int]$benchmarkReceipt.setup.destination_allocation_shift_slack_bytes -ne 87 -or
                        $benchmarkReceipt.setup.destination_base_shift_selection -ne 'runtime_operator_command') {
                        throw 'v4.17 timeout receipt lost the runtime offset, +87-byte reserve, or post-canary mapped-trial scope'
                    }
                } elseif ($benchmarkReceipt.expected_boundary_timeout -ne $false -or
                          $benchmarkDisposition -ne 'INCONCLUSIVE' -or
                          $benchmarkReceipt.summary.timeout_signature_validated -ne $false) {
                    throw 'v4.17 unexpected timeout must remain explicitly INCONCLUSIVE and unadmitted'
                }
            } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild) {
                if ($registeredTimeoutMatch.Success -and
                    ($timeoutAttempt -ne 1753 -or
                     $benchmarkReceipt.expected_boundary_timeout -ne $true -or
                     $benchmarkReceipt.experiment_outcome -ne 'BOUNDARY_DUAL_RESET_TIMEOUT_AT_1753')) {
                    throw 'v4.16.0 expected timeout must match the registered +87-byte phase-31 signature'
                }
                if ($registeredTimeoutMatch.Success) {
                    $expectedSignature = @{ operation_index = 652; destination_slot = 652; src_offset = 12624; dst_offset = 706768; dst_address = '0x3C0DD17F'; dst_phase_mod32 = 31; application_callbacks = 1751 }
                    $timeoutRecord = $benchmarkReceipt.expected_boundary_timeout_record
                    foreach ($key in $expectedSignature.Keys) {
                        if ($timeoutRecord.$key -is [string]) {
                            if ([string]$timeoutRecord.$key -ine [string]$expectedSignature[$key]) { throw "v4.16.0 timeout field $key differs from the preregistered phase signature" }
                        } elseif ([int]$timeoutRecord.$key -ne [int]$expectedSignature[$key]) { throw "v4.16.0 timeout field $key differs from the preregistered phase signature" }
                    }
                }
            } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild) {
                if ($registeredTimeoutMatch.Success -and
                    ($timeoutAttempt -ne 1753 -or
                     $benchmarkReceipt.expected_boundary_timeout -ne $true -or
                     $benchmarkReceipt.experiment_outcome -ne 'BOUNDARY_DUAL_RESET_TIMEOUT_AT_1753')) {
                    throw 'v4.15.0 expected timeout must match the registered +86-byte phase-30 signature'
                }
                if ($registeredTimeoutMatch.Success) {
                    $expectedSignature = @{ operation_index = 652; destination_slot = 652; src_offset = 12624; dst_offset = 706768; dst_address = '0x3C0DD17E'; dst_phase_mod32 = 30; application_callbacks = 1751 }
                    $timeoutRecord = $benchmarkReceipt.expected_boundary_timeout_record
                    foreach ($key in $expectedSignature.Keys) {
                        if ($timeoutRecord.$key -is [string]) {
                            if ([string]$timeoutRecord.$key -ine [string]$expectedSignature[$key]) { throw "v4.15.0 timeout field $key differs from the preregistered phase signature" }
                        } elseif ([int]$timeoutRecord.$key -ne [int]$expectedSignature[$key]) { throw "v4.15.0 timeout field $key differs from the preregistered phase signature" }
                    }
                }
            } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild) {
                if ($registeredTimeoutMatch.Success -and
                    ($timeoutAttempt -ne 1753 -or
                     $benchmarkReceipt.expected_boundary_timeout -ne $true -or
                     $benchmarkReceipt.experiment_outcome -ne 'BOUNDARY_DUAL_RESET_TIMEOUT_AT_1753')) {
                    throw 'v4.14.0 expected timeout must match the registered +1-byte phase-change signature'
                }
                if ($registeredTimeoutMatch.Success) {
                    $expectedSignature = @{ operation_index = 652; destination_slot = 652; src_offset = 12624; dst_offset = 706768; dst_address = '0x3C0DD17D'; dst_phase_mod32 = 29; application_callbacks = 1751 }
                    $timeoutRecord = $benchmarkReceipt.expected_boundary_timeout_record
                    foreach ($key in $expectedSignature.Keys) {
                        if ($timeoutRecord.$key -is [string]) {
                            if ([string]$timeoutRecord.$key -ine [string]$expectedSignature[$key]) { throw "v4.14.0 timeout field $key differs from the preregistered phase-change signature" }
                        } elseif ([int]$timeoutRecord.$key -ne [int]$expectedSignature[$key]) { throw "v4.14.0 timeout field $key differs from the preregistered phase-change signature" }
                    }
                }
            } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild) {
                if ($registeredTimeoutMatch.Success -and
                    ($timeoutAttempt -ne 1753 -or
                     $benchmarkReceipt.expected_boundary_timeout -ne $true -or
                     $benchmarkReceipt.experiment_outcome -ne 'BOUNDARY_DUAL_RESET_TIMEOUT_AT_1753')) {
                    throw 'v4.13.1 expected timeout must match the registered fixed-position +32-byte address-shift signature'
                }
                if ($registeredTimeoutMatch.Success) {
                    $expectedSignature = @{ operation_index = 652; destination_slot = 652; src_offset = 12624; dst_offset = 706768; dst_address = '0x3C0DD17C'; dst_phase_mod32 = 28; application_callbacks = 1751 }
                    $timeoutRecord = $benchmarkReceipt.expected_boundary_timeout_record
                    foreach ($key in $expectedSignature.Keys) {
                        if ($timeoutRecord.$key -is [string]) {
                            if ([string]$timeoutRecord.$key -ine [string]$expectedSignature[$key]) { throw "v4.13.1 timeout field $key differs from the preregistered address contrast" }
                        } elseif ([int]$timeoutRecord.$key -ne [int]$expectedSignature[$key]) { throw "v4.13.1 timeout field $key differs from the preregistered address contrast" }
                    }
                }
            } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild) {
                if ($registeredTimeoutMatch.Success) {
                    if ($timeoutAttempt -notin @(1753,3496,3498) -or
                        $benchmarkReceipt.expected_boundary_timeout -ne $true -or
                        $benchmarkReceipt.experiment_outcome -ne "BOUNDARY_DUAL_RESET_TIMEOUT_AT_$timeoutAttempt") {
                        throw 'v4.12 expected timeout must match a preregistered signature'
                    }
                    $expectedSignature = if ($timeoutAttempt -eq 1753) {
                        @{ operation_index = 652; destination_slot = 652; src_offset = 12624; dst_offset = 706768; dst_address = '0x3C0DD15C'; dst_phase_mod32 = 28; application_callbacks = 1751 }
                    } elseif ($timeoutAttempt -eq 3496) {
                        @{ operation_index = 2395; destination_slot = 200; src_offset = 5260; dst_offset = 216800; dst_address = '0x3C06576C'; dst_phase_mod32 = 12; application_callbacks = 3495 }
                    } else {
                        @{ operation_index = 2397; destination_slot = 202; src_offset = 7364; dst_offset = 218968; dst_address = '0x3C065FE4'; dst_phase_mod32 = 4; application_callbacks = 3497 }
                    }
                    $timeoutRecord = $benchmarkReceipt.expected_boundary_timeout_record
                    if ($timeoutRecord.type -ne 'error' -or $timeoutRecord.stage -ne 'dma_completion_timeout' -or
                        [int]$timeoutRecord.trial -ne 1 -or $timeoutRecord.radio_initialized -ne $false) {
                        throw 'v4.12 expected timeout record has an invalid type, stage, trial, or radio state'
                    }
                    foreach ($key in $expectedSignature.Keys) {
                        $actual = $timeoutRecord.$key
                        $expected = $expectedSignature[$key]
                        if ($key -eq 'dst_address') {
                            if ([string]$actual -ine [string]$expected) { throw "v4.12 timeout signature does not match $key" }
                        } elseif ([int]$actual -ne [int]$expected) { throw "v4.12 timeout signature does not match $key" }
                    }
                    if ([int]$benchmarkReceipt.boundary_reset_timeout_attempt -ne $timeoutAttempt -or
                        [int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                        $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                        [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 52 -or
                        $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only') {
                        throw 'v4.12 timeout receipt does not preserve its rotation=3 and +52-byte metadata'
                    }
                } elseif ($benchmarkReceipt.expected_boundary_timeout -ne $false -or
                          $benchmarkDisposition -ne 'INCONCLUSIVE' -or
                          -not $benchmarkReceipt.experiment_outcome.StartsWith('BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_')) {
                    throw 'v4.12 unexpected timeout must remain explicitly INCONCLUSIVE and unadmitted'
                }
            } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild) {
                if ($registeredTimeoutMatch.Success) {
                    if ($timeoutAttempt -notin @(1751,3496,3498) -or
                        $benchmarkReceipt.expected_boundary_timeout -ne $true -or
                        $benchmarkReceipt.experiment_outcome -ne "BOUNDARY_DUAL_RESET_TIMEOUT_AT_$timeoutAttempt") {
                        throw 'v4.11 expected timeout must match a preregistered signature'
                    }
                    $expectedSignature = if ($timeoutAttempt -eq 1751) {
                        @{ operation_index = 650; destination_slot = 650; src_offset = 10520; dst_offset = 704600; dst_address = '0x3C0DC8E0'; dst_phase_mod32 = 0; application_callbacks = 1749 }
                    } elseif ($timeoutAttempt -eq 3496) {
                        @{ operation_index = 2395; destination_slot = 200; src_offset = 5260; dst_offset = 216800; dst_address = '0x3C065768'; dst_phase_mod32 = 8; application_callbacks = 3495 }
                    } else {
                        @{ operation_index = 2397; destination_slot = 202; src_offset = 7364; dst_offset = 218968; dst_address = '0x3C065FE0'; dst_phase_mod32 = 0; application_callbacks = 3497 }
                    }
                    $timeoutRecord = $benchmarkReceipt.expected_boundary_timeout_record
                    if ($timeoutRecord.type -ne 'error' -or $timeoutRecord.stage -ne 'dma_completion_timeout' -or
                        [int]$timeoutRecord.trial -ne 1 -or $timeoutRecord.radio_initialized -ne $false) {
                        throw 'v4.11 expected timeout record has an invalid type, stage, trial, or radio state'
                    }
                    foreach ($key in $expectedSignature.Keys) {
                        $actual = $timeoutRecord.$key
                        $expected = $expectedSignature[$key]
                        if ($key -eq 'dst_address') {
                            if ([string]$actual -ine [string]$expected) { throw "v4.11 timeout signature does not match $key" }
                        } elseif ([int]$actual -ne [int]$expected) { throw "v4.11 timeout signature does not match $key" }
                    }
                    if ([int]$benchmarkReceipt.boundary_reset_timeout_attempt -ne $timeoutAttempt -or
                        [int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                        $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                        [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 48 -or
                        $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only') {
                        throw 'v4.11 timeout receipt does not preserve its rotation=3 and +48-byte metadata'
                    }
                    if ($timeoutAttempt -eq 1751 -and -not $preBoundaryExpectedV411Timeout) {
                        throw 'v4.11 early registered timeout lacks its exact pre-reset qualification'
                    }
                } elseif ($benchmarkReceipt.expected_boundary_timeout -ne $false -or
                          $benchmarkDisposition -ne 'INCONCLUSIVE' -or
                          $benchmarkReceipt.summary.timeout_signature_validated -ne $false) {
                    throw 'v4.11 unexpected timeout must remain explicitly INCONCLUSIVE and unadmitted'
                }
            } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild) {
                if ($registeredTimeoutMatch.Success) {
                    if ($timeoutAttempt -notin @(3496,3498) -or
                        $benchmarkReceipt.expected_boundary_timeout -ne $true -or
                        $benchmarkReceipt.experiment_outcome -ne "BOUNDARY_DUAL_RESET_TIMEOUT_AT_$timeoutAttempt") {
                        throw 'v4.10 expected timeout must be one of its two preregistered signatures'
                    }
                    $expectedSignature = if ($timeoutAttempt -eq 3496) {
                        @{ operation_index = 2395; destination_slot = 200; src_offset = 5260; dst_offset = 216800; dst_address = '0x3C065764'; dst_phase_mod32 = 4; application_callbacks = 3495 }
                    } else {
                        @{ operation_index = 2397; destination_slot = 202; src_offset = 7364; dst_offset = 218968; dst_address = '0x3C065FDC'; dst_phase_mod32 = 28; application_callbacks = 3497 }
                    }
                    $timeoutRecord = $benchmarkReceipt.expected_boundary_timeout_record
                    if ($timeoutRecord.type -ne 'error' -or
                        $timeoutRecord.stage -ne 'dma_completion_timeout' -or
                        [int]$timeoutRecord.trial -ne 1 -or
                        $timeoutRecord.radio_initialized -ne $false) {
                        throw 'v4.10 expected timeout record has an invalid type, stage, trial, or radio state'
                    }
                    foreach ($key in $expectedSignature.Keys) {
                        $actual = $timeoutRecord.$key
                        $expected = $expectedSignature[$key]
                        if ($key -eq 'dst_address') {
                            if ([string]$actual -ine [string]$expected) { throw "v4.10 timeout signature does not match $key" }
                        } elseif ([int]$actual -ne [int]$expected) { throw "v4.10 timeout signature does not match $key" }
                    }
                    if ([int]$benchmarkReceipt.boundary_reset_timeout_attempt -ne $timeoutAttempt -or
                        [int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                        $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                        [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 44 -or
                        $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only') {
                        throw 'v4.10 timeout receipt does not preserve its rotation=3 and +44-byte metadata'
                    }
                } elseif ($benchmarkReceipt.expected_boundary_timeout -ne $false -or
                          $benchmarkDisposition -ne 'INCONCLUSIVE' -or
                          $benchmarkReceipt.summary.timeout_signature_validated -ne $false) {
                    throw 'v4.10 unexpected timeout must remain explicitly INCONCLUSIVE and unadmitted'
                }
            } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild) {
                if ($registeredTimeoutMatch.Success) {
                    if ($timeoutAttempt -notin @(3496,3497) -or
                        $benchmarkReceipt.expected_boundary_timeout -ne $true -or
                        $benchmarkReceipt.experiment_outcome -ne "BOUNDARY_DUAL_RESET_TIMEOUT_AT_$timeoutAttempt") {
                        throw 'v4.9 expected timeout must be one of its two preregistered signatures'
                    }
                    $expectedSignature = if ($timeoutAttempt -eq 3496) {
                        @{ operation_index = 2395; destination_slot = 200; src_offset = 5260; dst_offset = 216800; dst_address = '0x3C065760'; dst_phase_mod32 = 0; application_callbacks = 3495 }
                    } else {
                        @{ operation_index = 2396; destination_slot = 201; src_offset = 6312; dst_offset = 217884; dst_address = '0x3C065B9C'; dst_phase_mod32 = 28; application_callbacks = 3496 }
                    }
                    $timeoutRecord = $benchmarkReceipt.expected_boundary_timeout_record
                    if ($timeoutRecord.type -ne 'error' -or
                        $timeoutRecord.stage -ne 'dma_completion_timeout' -or
                        [int]$timeoutRecord.trial -ne 1 -or
                        $timeoutRecord.radio_initialized -ne $false) {
                        throw 'v4.9 expected timeout record has an invalid type, stage, trial, or radio state'
                    }
                    foreach ($key in $expectedSignature.Keys) {
                        $actual = $timeoutRecord.$key
                        $expected = $expectedSignature[$key]
                        if ($key -eq 'dst_address') {
                            if ([string]$actual -ine [string]$expected) { throw "v4.9 timeout signature does not match $key" }
                        } elseif ([int]$actual -ne [int]$expected) { throw "v4.9 timeout signature does not match $key" }
                    }
                    if ([int]$benchmarkReceipt.boundary_reset_timeout_attempt -ne $timeoutAttempt -or
                        [int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                        $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                        [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 40 -or
                        $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only') {
                        throw 'v4.9 timeout receipt does not preserve its rotation=3 and +40-byte metadata'
                    }
                } elseif ($benchmarkReceipt.expected_boundary_timeout -ne $false -or
                          $benchmarkDisposition -ne 'INCONCLUSIVE' -or
                          $benchmarkReceipt.summary.timeout_signature_validated -ne $false) {
                    throw 'v4.9 unexpected timeout must remain explicitly INCONCLUSIVE and unadmitted'
                }
            } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild) {
                if ($registeredTimeoutMatch.Success) {
                    if ($timeoutAttempt -notin @(3511,3512) -or
                        $benchmarkReceipt.expected_boundary_timeout -ne $true -or
                        $benchmarkReceipt.experiment_outcome -ne "BOUNDARY_DUAL_RESET_TIMEOUT_AT_$timeoutAttempt") {
                        throw 'v4.8 expected timeout must be one of its two preregistered signatures'
                    }
                    $expectedSignature = if ($timeoutAttempt -eq 3511) {
                        @{ operation_index = 2410; destination_slot = 215; src_offset = 21040; dst_offset = 233060; dst_address = '0x3C0696E0'; dst_phase_mod32 = 0; application_callbacks = 3510 }
                    } else {
                        @{ operation_index = 2411; destination_slot = 216; src_offset = 22092; dst_offset = 234144; dst_address = '0x3C069B1C'; dst_phase_mod32 = 28; application_callbacks = 3511 }
                    }
                    $timeoutRecord = $benchmarkReceipt.expected_boundary_timeout_record
                    if ($timeoutRecord.type -ne 'error' -or
                        $timeoutRecord.stage -ne 'dma_completion_timeout' -or
                        [int]$timeoutRecord.trial -ne 1 -or
                        $timeoutRecord.radio_initialized -ne $false) {
                        throw 'v4.8 expected timeout record has an invalid type, stage, trial, or radio state'
                    }
                    foreach ($key in $expectedSignature.Keys) {
                        $actual = $timeoutRecord.$key
                        $expected = $expectedSignature[$key]
                        if ($key -eq 'dst_address') {
                            if ([string]$actual -ine [string]$expected) { throw "v4.8 timeout signature does not match $key" }
                        } elseif ([int]$actual -ne [int]$expected) { throw "v4.8 timeout signature does not match $key" }
                    }
                    if ([int]$benchmarkReceipt.boundary_reset_timeout_attempt -ne $timeoutAttempt -or
                        [int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                        $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                        [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 36 -or
                        $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only') {
                        throw 'v4.8 timeout receipt does not preserve its rotation=3 and +36-byte metadata'
                    }
                } elseif ($benchmarkReceipt.expected_boundary_timeout -ne $false -or
                          $benchmarkDisposition -ne 'INCONCLUSIVE' -or
                          $benchmarkReceipt.summary.timeout_signature_validated -ne $false) {
                    throw 'v4.8 unexpected timeout must remain explicitly INCONCLUSIVE and unadmitted'
                }
            } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild) {
                if ($registeredTimeoutMatch.Success) {
                    if ($timeoutAttempt -notin @(3511,3512) -or
                        $benchmarkReceipt.expected_boundary_timeout -ne $true -or
                        $benchmarkReceipt.experiment_outcome -ne "BOUNDARY_DUAL_RESET_TIMEOUT_AT_$timeoutAttempt") {
                        throw 'v4.7 expected timeout must be one of its two preregistered signatures'
                    }
                    $expectedSignature = if ($timeoutAttempt -eq 3511) {
                        @{ operation_index = 2410; destination_slot = 215; src_offset = 21040; dst_offset = 233060; dst_address = '0x3C0696DC'; dst_phase_mod32 = 28; application_callbacks = 3510 }
                    } else {
                        @{ operation_index = 2411; destination_slot = 216; src_offset = 22092; dst_offset = 234144; dst_address = '0x3C069B18'; dst_phase_mod32 = 24; application_callbacks = 3511 }
                    }
                    $timeoutRecord = $benchmarkReceipt.expected_boundary_timeout_record
                    if ($timeoutRecord.type -ne 'error' -or
                        $timeoutRecord.stage -ne 'dma_completion_timeout' -or
                        [int]$timeoutRecord.trial -ne 1 -or
                        $timeoutRecord.radio_initialized -ne $false) {
                        throw 'v4.7 expected timeout record has an invalid type, stage, trial, or radio state'
                    }
                    foreach ($key in $expectedSignature.Keys) {
                        $actual = $timeoutRecord.$key
                        $expected = $expectedSignature[$key]
                        if ($key -eq 'dst_address') {
                            if ([string]$actual -ine [string]$expected) { throw "v4.7 timeout signature does not match $key" }
                        } elseif ([int]$actual -ne [int]$expected) { throw "v4.7 timeout signature does not match $key" }
                    }
                    if ([int]$benchmarkReceipt.boundary_reset_timeout_attempt -ne $timeoutAttempt -or
                        [int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                        $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                        [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 32 -or
                        $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only') {
                        throw 'v4.7 timeout receipt does not preserve its rotation=3 and +32-byte metadata'
                    }
                } elseif ($benchmarkReceipt.expected_boundary_timeout -ne $false -or
                          $benchmarkDisposition -ne 'INCONCLUSIVE' -or
                          $benchmarkReceipt.summary.timeout_signature_validated -ne $false) {
                    throw 'v4.7 unexpected timeout must remain explicitly INCONCLUSIVE and unadmitted'
                }
            } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild) {
                if ($registeredTimeoutMatch.Success) {
                    if ($timeoutAttempt -notin @(3512,3513) -or
                        $benchmarkReceipt.expected_boundary_timeout -ne $true -or
                        $benchmarkReceipt.experiment_outcome -ne "BOUNDARY_DUAL_RESET_TIMEOUT_AT_$timeoutAttempt") {
                        throw 'v4.6 expected timeout must be one of its two preregistered signatures'
                    }
                    $expectedSignature = if ($timeoutAttempt -eq 3512) {
                        @{ operation_index = 2411; destination_slot = 215; src_offset = 22092; dst_offset = 233060; dst_address = '0x3C0696DC'; dst_phase_mod32 = 28; application_callbacks = 3511 }
                    } else {
                        @{ operation_index = 2412; destination_slot = 216; src_offset = 23144; dst_offset = 234144; dst_address = '0x3C069B18'; dst_phase_mod32 = 24; application_callbacks = 3512 }
                    }
                    $timeoutRecord = $benchmarkReceipt.expected_boundary_timeout_record
                    if ($timeoutRecord.type -ne 'error' -or
                        $timeoutRecord.stage -ne 'dma_completion_timeout' -or
                        [int]$timeoutRecord.trial -ne 1 -or
                        $timeoutRecord.radio_initialized -ne $false) {
                        throw 'v4.6 expected timeout record has an invalid type, stage, trial, or radio state'
                    }
                    foreach ($key in $expectedSignature.Keys) {
                        $actual = $timeoutRecord.$key
                        $expected = $expectedSignature[$key]
                        if ($key -eq 'dst_address') {
                            if ([string]$actual -ine [string]$expected) { throw "v4.6 timeout signature does not match $key" }
                        } elseif ([int]$actual -ne [int]$expected) { throw "v4.6 timeout signature does not match $key" }
                    }
                    if ([int]$benchmarkReceipt.boundary_reset_timeout_attempt -ne $timeoutAttempt -or
                        [int]$benchmarkReceipt.post_reset_destination_rotation -ne 2 -or
                        $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                        [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 32 -or
                        $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only') {
                        throw 'v4.6 timeout receipt does not preserve its rotation=2 and +32-byte metadata'
                    }
                } elseif ($benchmarkReceipt.expected_boundary_timeout -ne $false -or
                          $benchmarkDisposition -ne 'INCONCLUSIVE' -or
                          $benchmarkReceipt.summary.timeout_signature_validated -ne $false) {
                    throw 'v4.6 unexpected timeout must remain explicitly INCONCLUSIVE and unadmitted'
                }
            }
        } else {
            $expectedEvents = switch ($outcome) {
                'BOUNDARY_DUAL_RESET_TIMEOUT_AT_1756' { @('trial:0','boundary_snapshot:1755','boundary_reset:1','boundary_reset:2','boundary_internal_canary','boundary_dual_reset_timeout:1756') }
                'BOUNDARY_DUAL_RESET_TIMEOUT_AT_2854' { @('trial:0','boundary_snapshot:1755','boundary_reset:1','boundary_reset:2','boundary_internal_canary','boundary_snapshot:2854','boundary_dual_reset_timeout:2854') }
                'BOUNDARY_DUAL_RESET_EPOCH_COMPLETED' { @('trial:0','boundary_snapshot:1755','boundary_reset:1','boundary_reset:2','boundary_internal_canary','boundary_snapshot:2854','trial:1') }
                { $_ -in @('BOUNDARY_DUAL_RESET_INTERNAL_CANARY_NOT_RUN','BOUNDARY_DUAL_RESET_INTERNAL_CANARY_SUBMIT_ERROR','BOUNDARY_DUAL_RESET_INTERNAL_CANARY_TIMEOUT','BOUNDARY_DUAL_RESET_INTERNAL_CANARY_FAIL') } { @('trial:0','boundary_snapshot:1755','boundary_reset:1','boundary_reset:2','boundary_internal_canary') }
                default { throw "dual-reset runner returned an unadmitted experiment outcome: $outcome" }
            }
            $expectedAttempts = if ($outcome -in @('BOUNDARY_DUAL_RESET_TIMEOUT_AT_1756') -or $canaryFailed) { @(1755) } else { @(1755,2854) }
        }
        if (($events -join "`n") -ne ($expectedEvents -join "`n") -or
            (@($boundarySnapshots | ForEach-Object { [int]$_.current_start_attempt }) -join ',') -ne ($expectedAttempts -join ',')) {
            throw 'v4.2 boundary attempt or event order differs from its pre-registered sequence'
        }
        if ($preBoundaryUnexpectedTimeout) {
            if ($canaries.Count -ne 0 -or $benchmarkReceipt.copy_integrity_result -ne 'INCONCLUSIVE') {
                throw 'pre-reset v4.10-v4.12 timeout must not claim a canary or copy-integrity result'
            }
        } elseif ($canaries.Count -ne 1 -or
            $canaries[0].selected_reset_channel -ne $channels[1] -or
            $canaries[0].radio_initialized -ne $false -or
            $benchmarkReceipt.summary.mapped_workload_resumed -eq $true) {
            throw 'v4.2 receipt lacks its second-channel internal-memory canary or resumed after a failed canary'
        }
        if ($canaryFailed) {
            $expectedCanary = $outcome -replace '^BOUNDARY_DUAL_RESET_INTERNAL_CANARY_',''
            if ($canaries[0].result -ne $expectedCanary -or $benchmarkDisposition -ne 'INCONCLUSIVE' -or
                $benchmarkReceipt.copy_integrity_result -ne 'INCONCLUSIVE') {
                throw 'v4.2 failed-canary outcome must remain inconclusive and match the physical canary record'
            }
        } elseif (-not $preBoundaryUnexpectedTimeout -and $canaries[0].result -ne 'PASS') {
            throw 'v4.2 mapped epoch advanced without a passing internal-memory canary'
        }
        if ($outcome -eq 'BOUNDARY_DUAL_RESET_EPOCH_COMPLETED') {
            if ($benchmarkDisposition -ne 'PASS' -or $benchmarkReceipt.copy_integrity_result -ne 'PASS') {
                throw 'completed v4.2 epoch lacks a passing copy-integrity disposition'
            }
            if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild -and
                ([int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                 $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                 [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 36 -or
                 $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only')) {
                throw 'completed v4.8 epoch does not preserve its rotation=3 and +36-byte configuration metadata'
            }
            if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild -and
                ([int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                 $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                 [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 40 -or
                 $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only')) {
                throw 'completed v4.9 epoch does not preserve its rotation=3 and +40-byte configuration metadata'
            }
            if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild -and
                ([int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                 $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                 [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 85 -or
                 $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only')) {
                throw 'completed v4.14.0 epoch does not preserve rotation=3 and its +85-byte mapped-trial-1 base shift'
            }
            if ($runtimeDestinationBaseShift84To87ControlBuild -and
                ([int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                 $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                 [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne $RuntimeDestinationBaseShiftBytes -or
                 $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only' -or
                 [int]$benchmarkReceipt.setup.destination_allocation_shift_slack_bytes -ne 87 -or
                 $benchmarkReceipt.setup.destination_base_shift_selection -ne 'runtime_operator_command')) {
                throw 'completed v4.17 epoch lost the selected runtime shift, fixed +87-byte reserve, or mapped-trial scope'
            }
            if (($runtimePhaseAddress84116117ControlBuild -or $runtimePhaseSweep84117ControlBuild) -and
                ([int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                 $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                 [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne $RuntimeDestinationBaseShiftBytes -or
                 $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only' -or
                 [int]$benchmarkReceipt.setup.destination_allocation_shift_slack_bytes -ne 117 -or
                 $benchmarkReceipt.setup.destination_base_shift_selection -ne 'runtime_operator_command' -or
                 [int]$benchmarkReceipt.runtime_destination_base_shift_bytes -ne $RuntimeDestinationBaseShiftBytes)) {
                throw 'completed runtime phase epoch lost the selected offset, fixed +117-byte reserve, or mapped-trial scope'
            }
            if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild -and
                ([int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                 $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                 [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 87 -or
                 $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only')) {
                throw 'completed v4.16.0 epoch does not preserve rotation=3 and its +87-byte mapped-trial-1 base shift'
            }
            if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild -and
                ([int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                 $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                 [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 86 -or
                 $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only')) {
                throw 'completed v4.15.0 epoch does not preserve rotation=3 and its +86-byte mapped-trial-1 base shift'
            }
            if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild -and
                ([int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                 $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                 [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 84 -or
                 $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only')) {
                throw 'completed v4.13.1 epoch does not preserve rotation=3 and its +84-byte mapped-trial-1 base shift'
            }
            if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild -and
                ([int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                 $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                 [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 52 -or
                 $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only')) {
                throw 'completed v4.12 epoch does not preserve its rotation=3 and +52-byte configuration metadata'
            }
            if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild -and
                ([int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                 $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                 [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 48 -or
                 $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only')) {
                throw 'completed v4.11 epoch does not preserve its rotation=3 and +48-byte configuration metadata'
            }
            if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild -and
                ([int]$benchmarkReceipt.post_reset_destination_rotation -ne 3 -or
                 $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                 [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 44 -or
                 $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only')) {
                throw 'completed v4.10 epoch does not preserve its rotation=3 and +44-byte configuration metadata'
            }
            if (($boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild -or
                 $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild) -and
                ([int]$benchmarkReceipt.post_reset_destination_rotation -ne $(if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild) { 3 } else { 2 }) -or
                 $benchmarkReceipt.destination_rotation_scope -ne 'post_canary_only' -or
                 [int]$benchmarkReceipt.post_canary_destination_base_shift_bytes -ne 32 -or
                 $benchmarkReceipt.destination_base_shift_scope -ne 'mapped_trial_1_only')) {
                throw 'completed v4.6/v4.7 epoch does not preserve its selected rotation and +32-byte configuration metadata'
            }
            $expectedSecondTrialOperations = if ($boundaryDualResetExtendedEpochControlBuild) { 5920 } else { 1755 }
            $secondTrial = @($benchmarkReceipt.trials | Where-Object { [int]$_.trial -eq 1 })
            if ($secondTrial.Count -ne 1 -or [int]$secondTrial[0].operations -ne $expectedSecondTrialOperations) {
                throw 'completed dual-reset epoch has an unexpected second-trial operation count'
            }
        } elseif ($benchmarkDisposition -ne 'INCONCLUSIVE' -or
                  $benchmarkReceipt.copy_integrity_result -ne 'INCONCLUSIVE') {
            throw 'v4.2 timeout or failed-canary outcome must remain INCONCLUSIVE'
        }
    }

    if ($boundarySelectiveResetControlBuild -and -not $boundaryDualResetOrderControlBuild) {
        $boundaryResetRecords = @($benchmarkReceipt.boundary_reset_records)
        $boundarySnapshots = @($benchmarkReceipt.boundary_snapshots)
        $boundaryAttempts = @($boundarySnapshots | ForEach-Object { [int]$_.current_start_attempt })
        $boundaryEvents = @($benchmarkReceipt.device_event_order)
        $boundaryReset = if ($boundaryResetRecords.Count -eq 1) { $boundaryResetRecords[0] } else { $null }
        $expectedBoundaryMask = if ($SelectiveResetChannel -eq 'RX') { 1 } else { 2 }
        $expectedRxDisposition = if ($SelectiveResetChannel -eq 'RX') { 'ATTEMPTED' } else { 'NOT_ATTEMPTED' }
        $expectedTxDisposition = if ($SelectiveResetChannel -eq 'TX') { 'ATTEMPTED' } else { 'NOT_ATTEMPTED' }
        $expectedRxResult = if ($SelectiveResetChannel -eq 'RX') { 0 } else { -2147483648 }
        $expectedTxResult = if ($SelectiveResetChannel -eq 'TX') { 0 } else { -2147483648 }
        if ($benchmarkReceipt.selected_reset_channel -ne $SelectiveResetChannel -or
            $boundaryResetRecords.Count -ne 1 -or
            $boundaryReset.type -ne 'boundary_reset' -or $boundaryReset.result -ne 'PASS' -or
            [int]$boundaryReset.trial -ne 1 -or
            [int]$boundaryReset.current_start_attempt -ne 1755 -or
            [int]$boundaryReset.operation_index -ne 655 -or
            $boundaryReset.selected_reset_channel -ne $SelectiveResetChannel -or
            [int]$boundaryReset.selected_mask -ne $expectedBoundaryMask -or
            [int]$boundaryReset.reset_selected_mask -ne $expectedBoundaryMask -or
            $boundaryReset.reset_api_attempted -ne $true -or [int]$boundaryReset.reset_api_calls -ne 1 -or
            [int]$boundaryReset.reset_error -ne 0 -or
            $boundaryReset.rx_reset_disposition -ne $expectedRxDisposition -or
            $boundaryReset.tx_reset_disposition -ne $expectedTxDisposition -or
            [long]$boundaryReset.rx_reset_result -ne $expectedRxResult -or
            [long]$boundaryReset.tx_reset_result -ne $expectedTxResult -or
            $boundaryReset.radio_initialized -ne $false -or
            @($benchmarkReceipt.dma_channel_resets).Count -ne 0 -or
            @($benchmarkReceipt.no_reset_checkpoints).Count -ne 0) {
            throw 'v3.8 boundary-reset receipt is missing the single admitted reset record or violates its arm scope'
        }
        if ($boundaryStateSnapshotControlBuild) {
            $resetHardwareSnapshots = @($benchmarkReceipt.boundary_reset_hw_snapshots)
            if ($resetHardwareSnapshots.Count -ne 2 -or
                $resetHardwareSnapshots[0].stage -ne 'before' -or
                $resetHardwareSnapshots[1].stage -ne 'after') {
                throw 'v3.9 receipt must contain ordered pre-reset and post-reset hardware snapshots'
            }
            foreach ($hardwareSnapshot in $resetHardwareSnapshots) {
                if ($hardwareSnapshot.valid -ne $true -or
                    [int]$hardwareSnapshot.snapshot_error -ne 0 -or
                    [int]$hardwareSnapshot.rx_link_parked -ne 1 -or
                    [int]$hardwareSnapshot.tx_link_parked -ne 1 -or
                    $hardwareSnapshot.radio_initialized -ne $false) {
                    throw 'v3.9 reset hardware snapshot did not establish valid read-only state with both links parked'
                }
            }
        } elseif (@($benchmarkReceipt.boundary_reset_hw_snapshots).Count -ne 0) {
            throw 'v3.8 receipt unexpectedly contains v3.9 hardware snapshots'
        }
        foreach ($field in @('application_callbacks_before','application_callbacks_after',
                             'rx_start_attempts_before','rx_start_attempts_after',
                             'tx_start_attempts_before','tx_start_attempts_after',
                             'rx_normal_eof_before','rx_normal_eof_after',
                             'tx_eof_before','tx_eof_after')) {
            if ([long]$boundaryReset.$field -ne 1754) {
                throw "v3.8 boundary-reset strict counter check failed: $field"
            }
        }
        foreach ($field in @('snapshot_error_before','snapshot_error_after',
                             'semaphore_give_failures_before','semaphore_give_failures_after',
                             'rx_abnormal_eof_before','rx_abnormal_eof_after',
                             'rx_descriptor_errors_before','rx_descriptor_errors_after',
                             'tx_descriptor_errors_before','tx_descriptor_errors_after',
                             'rx_start_failures_before','rx_start_failures_after',
                             'tx_start_failures_before','tx_start_failures_after',
                             'rx_pending_masked_before','rx_pending_masked_after',
                             'tx_pending_masked_before','tx_pending_masked_after')) {
            if ([long]$boundaryReset.$field -ne 0) {
                throw "v3.8 boundary-reset strict zero check failed: $field"
            }
        }
        if ($boundaryReset.fsm_state_before -ne 1 -or $boundaryReset.fsm_state_after -ne 1 -or
            $boundaryReset.dma_may_be_active_before -ne $false -or
            $boundaryReset.dma_may_be_active_after -ne $false) {
            throw 'v3.8 boundary-reset strict idle/active-state guard failed'
        }
        foreach ($field in @('rx_pending_raw_before','rx_pending_raw_after',
                             'tx_pending_raw_before','tx_pending_raw_after')) {
            $rawStatus = $boundaryReset.$field
            if ($null -eq $rawStatus -or $rawStatus -is [bool] -or
                [long]$rawStatus -lt 0 -or [long]$rawStatus -gt 4294967295) {
                throw "v3.8 boundary-reset raw pending status is missing or out of range: $field"
            }
        }
        $expectedBoundaryEvents = switch ([string]$benchmarkReceipt.experiment_outcome) {
            'BOUNDARY_SELECTIVE_RESET_TIMEOUT_AT_1755' {
                if ($boundaryInternalCanaryControlBuild) { throw 'v4.0 timeout at attempt 1,755 precedes its required internal canary' }
                @('trial:0','boundary_snapshot:1755','boundary_reset','boundary_reset_timeout:1755')
            }
            'BOUNDARY_SELECTIVE_RESET_TIMEOUT_AT_1756' {
                if (-not $boundaryInternalCanaryControlBuild) { throw 'v3.8/v3.9 runner returned a v4.0 timeout outcome' }
                @('trial:0','boundary_snapshot:1755','boundary_reset','boundary_internal_canary','boundary_reset_timeout:1756')
            }
            'BOUNDARY_SELECTIVE_RESET_TIMEOUT_AT_2854' {
                if ($boundaryInternalCanaryControlBuild) { @('trial:0','boundary_snapshot:1755','boundary_reset','boundary_internal_canary','boundary_snapshot:2854','boundary_reset_timeout:2854') }
                else { @('trial:0','boundary_snapshot:1755','boundary_reset','boundary_snapshot:2854','boundary_reset_timeout:2854') }
            }
            'BOUNDARY_SELECTIVE_RESET_EPOCH_COMPLETED' {
                if ($boundaryInternalCanaryControlBuild) { @('trial:0','boundary_snapshot:1755','boundary_reset','boundary_internal_canary','boundary_snapshot:2854','trial:1') }
                else { @('trial:0','boundary_snapshot:1755','boundary_reset','boundary_snapshot:2854','trial:1') }
            }
            { $_ -in @('BOUNDARY_INTERNAL_CANARY_NOT_RUN','BOUNDARY_INTERNAL_CANARY_SUBMIT_ERROR','BOUNDARY_INTERNAL_CANARY_TIMEOUT','BOUNDARY_INTERNAL_CANARY_FAIL') } {
                if (-not $boundaryInternalCanaryControlBuild) { throw 'v3.8/v3.9 runner returned a v4.0 canary outcome' }
                @('trial:0','boundary_snapshot:1755','boundary_reset','boundary_internal_canary')
            }
            default { throw 'boundary reset runner returned an unadmitted experiment outcome' }
        }
        $canaryFailedOutcome = [string]$benchmarkReceipt.experiment_outcome -in @(
            'BOUNDARY_INTERNAL_CANARY_NOT_RUN','BOUNDARY_INTERNAL_CANARY_SUBMIT_ERROR',
            'BOUNDARY_INTERNAL_CANARY_TIMEOUT','BOUNDARY_INTERNAL_CANARY_FAIL')
        $expectedBoundaryAttempts = if ($benchmarkReceipt.experiment_outcome -in @(
            'BOUNDARY_SELECTIVE_RESET_TIMEOUT_AT_1755','BOUNDARY_SELECTIVE_RESET_TIMEOUT_AT_1756') -or $canaryFailedOutcome) { @(1755) } else { @(1755,2854) }
        if (($boundaryAttempts -join ',') -ne ($expectedBoundaryAttempts -join ',') -or
            ($boundaryEvents -join "`n") -ne ($expectedBoundaryEvents -join "`n")) {
            throw 'v3.8 boundary-reset snapshot or event order differs from the preregistered sequence'
        }
        if ($boundaryInternalCanaryControlBuild) {
            $canaryRecords = @($benchmarkReceipt.boundary_internal_canaries)
            if ($canaryRecords.Count -ne 1 -or
                $canaryRecords[0].selected_reset_channel -ne $SelectiveResetChannel -or
                $benchmarkReceipt.summary.mapped_workload_resumed -eq $true) {
                throw 'v4.0 receipt is missing its single selected-arm internal canary or resumed mapped work after a failed canary'
            }
            if ($canaryFailedOutcome) {
                if ($canaryRecords[0].result -ne ([string]$benchmarkReceipt.experiment_outcome -replace '^BOUNDARY_INTERNAL_CANARY_','') -or
                    $benchmarkDisposition -ne 'INCONCLUSIVE' -or
                    $benchmarkReceipt.copy_integrity_result -ne 'INCONCLUSIVE') {
                    throw 'v4.0 failed-canary outcome does not remain INCONCLUSIVE or match its canary record'
                }
            } elseif ($canaryRecords[0].result -ne 'PASS') {
                throw 'v4.0 mapped epoch advanced without a passing internal canary'
            }
        }
        if ($benchmarkReceipt.experiment_outcome -eq 'BOUNDARY_SELECTIVE_RESET_EPOCH_COMPLETED') {
            if ($benchmarkDisposition -ne 'PASS' -or $benchmarkReceipt.copy_integrity_result -ne 'PASS') {
                throw 'completed boundary-reset epoch does not have passing copy-integrity disposition'
            }
        } elseif ($benchmarkDisposition -ne 'INCONCLUSIVE' -or
                  $benchmarkReceipt.copy_integrity_result -ne 'INCONCLUSIVE') {
            throw 'boundary intervention timeout or failed canary must remain INCONCLUSIVE'
        }
    }
    if ($boundaryInternalCanaryNoResetControlBuild) {
        $outcome = [string]$benchmarkReceipt.experiment_outcome
        $boundarySnapshots = @($benchmarkReceipt.boundary_snapshots)
        $checkpoints = @($benchmarkReceipt.boundary_no_reset_checkpoints)
        $canaries = @($benchmarkReceipt.boundary_internal_canaries)
        $events = @($benchmarkReceipt.device_event_order)
        $canaryFailure = $outcome -in @(
            'NO_RESET_INTERNAL_CANARY_NOT_RUN','NO_RESET_INTERNAL_CANARY_SUBMIT_ERROR',
            'NO_RESET_INTERNAL_CANARY_TIMEOUT','NO_RESET_INTERNAL_CANARY_FAIL')
        $timeout1756 = $outcome -eq 'NO_RESET_INTERNAL_CANARY_TIMEOUT_AT_1756'
        $timeout2854 = $outcome -eq 'NO_RESET_INTERNAL_CANARY_TIMEOUT_AT_2854'
        $completed = $outcome -eq 'NO_RESET_INTERNAL_CANARY_EPOCH_COMPLETED'
        if (-not ($canaryFailure -or $timeout1756 -or $timeout2854 -or $completed)) {
            throw "v4.1 runner returned an unadmitted no-reset-canary outcome: $outcome"
        }
        if ($benchmarkReceipt.selected_reset_channel -ne 'NONE' -or
            $benchmarkReceipt.reset_mode -ne 'NONE' -or
            @($benchmarkReceipt.dma_channel_resets).Count -ne 0 -or
            @($benchmarkReceipt.boundary_reset_records).Count -ne 0 -or
            @($benchmarkReceipt.no_reset_checkpoints).Count -ne 0 -or
            $benchmarkReceipt.summary.reset_api_calls -ne 0 -or
            $canaries.Count -ne 1 -or
            $canaries[0].selected_reset_channel -ne 'NONE' -or
            $canaries[0].radio_initialized -ne $false) {
            throw 'v4.1 receipt does not prove an isolated NONE arm with zero resets and one radio-off canary'
        }
        if ($canaryFailure) {
            $expectedAttempts = @(1755)
            $expectedStages = @('before')
            $expectedEvents = @('trial:0','boundary_snapshot:1755',
                                'boundary_no_reset_checkpoint:before','boundary_internal_canary')
            $canaryResult = $outcome -replace '^NO_RESET_INTERNAL_CANARY_',''
            if ($canaries[0].result -ne $canaryResult -or
                $benchmarkDisposition -ne 'INCONCLUSIVE' -or
                $benchmarkReceipt.copy_integrity_result -ne 'INCONCLUSIVE' -or
                $benchmarkReceipt.summary.mapped_workload_resumed -ne $false -or
                @($benchmarkReceipt.trials).Count -ne 1) {
                throw 'v4.1 canary failure did not stop before mapped work and preserve INCONCLUSIVE'
            }
            $expectedCanaryDisposition = "CANARY_$canaryResult"
        } else {
            $expectedAttempts = if ($timeout1756) { @(1755) } else { @(1755,2854) }
            $expectedStages = @('before','after_canary')
            $expectedEvents = @('trial:0','boundary_snapshot:1755',
                                'boundary_no_reset_checkpoint:before','boundary_internal_canary',
                                'boundary_no_reset_checkpoint:after_canary')
            if ($expectedAttempts.Count -eq 2) { $expectedEvents += 'boundary_snapshot:2854' }
            if ($completed) {
                $expectedEvents += 'trial:1'
                if ($benchmarkDisposition -ne 'PASS' -or
                    $benchmarkReceipt.copy_integrity_result -ne 'PASS' -or
                    $canaries[0].result -ne 'PASS' -or
                    @($benchmarkReceipt.trials).Count -ne 2) {
                    throw 'completed v4.1 no-reset-canary epoch lacks passing copy-integrity and canary results'
                }
                $expectedCanaryDisposition = 'SURVIVED_BOTH_BOUNDARIES'
            } else {
                $timeoutAttempt = if ($timeout1756) { 1756 } else { 2854 }
                $expectedEvents += "no_reset_internal_canary_timeout:$timeoutAttempt"
                if ($benchmarkDisposition -ne 'INCONCLUSIVE' -or
                    $benchmarkReceipt.copy_integrity_result -ne 'INCONCLUSIVE' -or
                    $benchmarkReceipt.expected_boundary_timeout -ne $true -or
                    $benchmarkReceipt.no_reset_internal_canary_disposition -ne "STALLED_AT_ATTEMPT_$timeoutAttempt" -or
                    $canaries[0].result -ne 'PASS' -or
                    @($benchmarkReceipt.trials).Count -ne 1) {
                    throw 'v4.1 mapped timeout does not match its registered no-reset boundary and inconclusive disposition'
                }
                $expectedCanaryDisposition = "STALLED_AT_ATTEMPT_$timeoutAttempt"
            }
        }
        $observedAttempts = @($boundarySnapshots | ForEach-Object { [int]$_.current_start_attempt })
        $observedStages = @($checkpoints | ForEach-Object { [string]$_.stage })
        if (($observedAttempts -join ',') -ne ($expectedAttempts -join ',') -or
            ($events -join "`n") -ne ($expectedEvents -join "`n") -or
            ($observedStages -join ',') -ne ($expectedStages -join ',')) {
            throw 'v4.1 snapshots, checkpoints, or event order differ from the registered no-reset-canary sequence'
        }
        foreach ($checkpoint in $checkpoints) {
            if ($checkpoint.result -ne 'PASS' -or
                $checkpoint.reset_mode -ne 'NONE' -or
                $checkpoint.selected_reset_channel -ne 'NONE' -or
                [int]$checkpoint.selected_mask -ne 0 -or
                $checkpoint.reset_api_attempted -ne $false -or
                [int]$checkpoint.reset_api_calls -ne 0 -or
                $checkpoint.radio_initialized -ne $false) {
                throw 'v4.1 checkpoint does not prove idle radio-off state with no reset API call'
            }
        }
        foreach ($snapshot in $boundarySnapshots) {
            if ($snapshot.reset_mode -ne 'NONE' -or
                $snapshot.radio_initialized -ne $false -or
                $snapshot.PSObject.Properties.Name -contains 'selected_reset_channel') {
                throw 'v4.1 boundary snapshot selects a channel or has ambiguous radio state'
            }
        }
        if ($benchmarkReceipt.no_reset_internal_canary_disposition -ne $expectedCanaryDisposition) {
            throw 'v4.1 no-reset-canary disposition does not match its admitted outcome'
        }
    }
    if ($runtimeMap -and $benchmarkReceipt.experiment_outcome -in @('V420_DMA_COMPLETION_TIMEOUT','V421_DMA_COMPLETION_TIMEOUT')) {
        Write-Warning "$mapVersion $cell DMA completion timed out. Copy integrity is INCONCLUSIVE."
    } elseif ($benchmarkDisposition -eq 'PASS' -and $phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild -and -not $noResetControlBuild -and
        $benchmarkReceipt.selective_reset_disposition -eq 'SURVIVED_BOTH_BOUNDARIES') {
        Write-Warning "$SelectiveResetChannel-only reset arm survived both preregistered attempts; this does not establish the stall's cause."
    } elseif ($benchmarkDisposition -eq 'INCONCLUSIVE' -and
        $benchmarkReceipt.experiment_outcome -eq 'SELECTIVE_CHANNEL_AGE_BOUNDARY_TIMEOUT' -and
        $benchmarkReceipt.selective_reset_disposition -in @('STALLED_AT_ATTEMPT_1755','STALLED_AT_ATTEMPT_2854') -and
        $benchmarkReceipt.selected_reset_channel -eq $SelectiveResetChannel -and
        $benchmarkReceipt.copy_integrity_result -eq 'INCONCLUSIVE' -and
        $phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild -and -not $noResetControlBuild -and
        $Mode -eq 'phasecycle-gap32-source1-rotate8-1084') {
        Write-Warning "The $SelectiveResetChannel-only reset arm stalled at a preregistered boundary; preserving INCONCLUSIVE and restoring the qualified baseline."
    } elseif ($benchmarkDisposition -eq 'INCONCLUSIVE' -and
        $benchmarkReceipt.experiment_outcome -eq 'NO_RESET_BOUNDARY_TIMEOUT' -and
        $benchmarkReceipt.expected_boundary_timeout -eq $true -and
        $benchmarkReceipt.no_reset_disposition -in @('STALLED_AT_ATTEMPT_1755','STALLED_AT_ATTEMPT_2854') -and
        $benchmarkReceipt.no_reset_boundary_timeout_attempt -in @(1755,2854) -and
        $benchmarkReceipt.selected_reset_channel -eq 'NONE' -and
        $benchmarkReceipt.reset_mode -eq 'NONE' -and
        $benchmarkReceipt.copy_integrity_result -eq 'INCONCLUSIVE' -and
        @($benchmarkReceipt.dma_channel_resets).Count -eq 0 -and
        @($benchmarkReceipt.no_reset_checkpoints).Count -eq 1 -and
        $benchmarkReceipt.no_reset_checkpoints[0].result -eq 'PASS' -and
        $phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild -and
        $noResetControlBuild -and $Mode -eq 'phasecycle-gap32-source1-rotate8-1084') {
        Write-Warning "The matched no-reset control stalled at global attempt $($benchmarkReceipt.no_reset_boundary_timeout_attempt); preserving INCONCLUSIVE and restoring the qualified baseline."
    } elseif ($boundaryDualResetOrderControlBuild -and
        $benchmarkDisposition -eq 'INCONCLUSIVE' -and
        (($benchmarkReceipt.experiment_outcome -in @('BOUNDARY_DUAL_RESET_TIMEOUT_AT_1756','BOUNDARY_DUAL_RESET_TIMEOUT_AT_2854')) -or
         ($boundaryDualResetExtendedEpochControlBuild -and $benchmarkReceipt.experiment_outcome -match '^BOUNDARY_DUAL_RESET_TIMEOUT_AT_\d+$')) -and
        $benchmarkReceipt.expected_boundary_timeout -eq $true) {
        $dualResetVersion = if ($runtimePhaseSweep84117ControlBuild) { 'v4.19.0' } elseif ($runtimePhaseAddress84116117ControlBuild) { 'v4.18.0' } elseif ($runtimeDestinationBaseShift84To87ControlBuild) { 'v4.17.0' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild) { 'v4.16.0' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild) { 'v4.15.0' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild) { 'v4.14.0' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild) { 'v4.13.1' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild) { 'v4.12.0' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild) { 'v4.11.0' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild) { 'v4.10.0' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild) { 'v4.9.0' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild) { 'v4.8.0' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild) { 'v4.7.0' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild) { 'v4.6.0' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild) { 'v4.5.0' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild) { 'v4.4.1' } elseif ($boundaryDualResetExtendedEpochDestinationRotate1ControlBuild) { 'v4.4.0' } elseif ($boundaryDualResetExtendedEpochControlBuild) { 'v4.3.1' } else { 'v4.2' }
        Write-Warning "The $dualResetVersion $DualResetOrder dual-reset arm timed out during mapped work; preserving INCONCLUSIVE and restoring the qualified baseline."
    } elseif (($runtimeShiftControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild) -and
        $benchmarkDisposition -eq 'INCONCLUSIVE' -and
        $benchmarkReceipt.experiment_outcome -match '^BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_(\d+|UNKNOWN)$' -and
        $benchmarkReceipt.expected_boundary_timeout -eq $false -and
        $benchmarkExitCode -eq 0) {
        $unexpectedTimeoutProfile = if ($runtimePhaseSweep84117ControlBuild) { 'v4.19.0' } elseif ($runtimePhaseAddress84116117ControlBuild) { 'v4.18.0' } elseif ($runtimeDestinationBaseShift84To87ControlBuild) { 'v4.17.0' } else { 'v4.6-v4.16.0' }
        Write-Warning "The selected $unexpectedTimeoutProfile $DualResetOrder destination/reset timeout did not match its preregistered signature; preserving it as unexpected INCONCLUSIVE and restoring the qualified baseline."
    } elseif ($boundaryDualResetOrderControlBuild -and
        $benchmarkDisposition -eq 'INCONCLUSIVE' -and
        $benchmarkReceipt.experiment_outcome -in @('BOUNDARY_DUAL_RESET_INTERNAL_CANARY_NOT_RUN','BOUNDARY_DUAL_RESET_INTERNAL_CANARY_SUBMIT_ERROR','BOUNDARY_DUAL_RESET_INTERNAL_CANARY_TIMEOUT','BOUNDARY_DUAL_RESET_INTERNAL_CANARY_FAIL') -and
        $benchmarkReceipt.summary.mapped_workload_resumed -eq $false) {
        Write-Warning "The v4.2 $DualResetOrder internal-memory canary did not pass; mapped work stopped and the qualified baseline will be restored."
    } elseif ($boundarySelectiveResetControlBuild -and
        $benchmarkDisposition -eq 'INCONCLUSIVE' -and
        $benchmarkReceipt.experiment_outcome -in @('BOUNDARY_SELECTIVE_RESET_TIMEOUT_AT_1755','BOUNDARY_SELECTIVE_RESET_TIMEOUT_AT_1756','BOUNDARY_SELECTIVE_RESET_TIMEOUT_AT_2854') -and
        $benchmarkReceipt.selected_reset_channel -eq $SelectiveResetChannel) {
        $boundaryResetVersionLabel = if ($boundaryInternalCanaryControlBuild) { 'v4.0' } elseif ($boundaryStateSnapshotControlBuild) { 'v3.9' } else { 'v3.8' }
        Write-Warning "The guarded $SelectiveResetChannel $boundaryResetVersionLabel boundary-reset arm timed out at a preregistered boundary; preserving INCONCLUSIVE and restoring the qualified baseline."
    } elseif ($benchmarkDisposition -eq 'INCONCLUSIVE' -and
        $boundaryInternalCanaryControlBuild -and
        $benchmarkReceipt.experiment_outcome -in @('BOUNDARY_INTERNAL_CANARY_NOT_RUN','BOUNDARY_INTERNAL_CANARY_SUBMIT_ERROR','BOUNDARY_INTERNAL_CANARY_TIMEOUT','BOUNDARY_INTERNAL_CANARY_FAIL') -and
        $benchmarkReceipt.summary.mapped_workload_resumed -eq $false) {
        Write-Warning "The guarded $SelectiveResetChannel v4.0 internal-memory canary did not pass; mapped work stopped and the qualified baseline will be restored."
    } elseif ($benchmarkDisposition -eq 'INCONCLUSIVE' -and
        $boundaryInternalCanaryNoResetControlBuild -and
        $benchmarkReceipt.experiment_outcome -in @('NO_RESET_INTERNAL_CANARY_TIMEOUT_AT_1756','NO_RESET_INTERNAL_CANARY_TIMEOUT_AT_2854') -and
        $benchmarkReceipt.expected_boundary_timeout -eq $true) {
        Write-Warning "The v4.1 no-reset internal-canary control stalled at its registered mapped boundary; preserving INCONCLUSIVE and restoring the qualified baseline."
    } elseif ($benchmarkDisposition -eq 'INCONCLUSIVE' -and
        $boundaryInternalCanaryNoResetControlBuild -and
        $benchmarkReceipt.experiment_outcome -in @('NO_RESET_INTERNAL_CANARY_NOT_RUN','NO_RESET_INTERNAL_CANARY_SUBMIT_ERROR','NO_RESET_INTERNAL_CANARY_TIMEOUT','NO_RESET_INTERNAL_CANARY_FAIL') -and
        $benchmarkReceipt.summary.mapped_workload_resumed -eq $false) {
        Write-Warning 'The v4.1 no-reset internal-memory canary did not pass; mapped work stopped and the qualified baseline will be restored.'
    } elseif ($benchmarkDisposition -eq 'INCONCLUSIVE' -and $benchmarkReceipt.copy_integrity_result -eq 'PASS') {
        Write-Warning 'Copy integrity passed; GDMA diagnostics are anomalous or incomplete. Preserving the INCONCLUSIVE disposition.'
    } elseif ($benchmarkDisposition -eq 'INCONCLUSIVE' -and
        $benchmarkReceipt.experiment_outcome -eq 'expected_boundary_timeout' -and
        $benchmarkReceipt.expected_boundary_timeout -eq $true -and
        $benchmarkReceipt.reset_interval_disposition -eq 'STALLED_AT_EXPECTED_BOUNDARY' -and
        $benchmarkReceipt.copy_integrity_result -eq 'INCONCLUSIVE' -and
        $phasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlBuild -and
        $Mode -eq 'phasecycle-gap32-source1-rotate8-1084' -and $ResetInterval -eq 1755) {
        Write-Warning 'The 1,755-operation arm reproduced the validated final-submission timeout; preserving INCONCLUSIVE and restoring the qualified baseline.'
    } elseif ($benchmarkDisposition -ne 'PASS' -or $benchmarkExitCode -ne 0) {
        throw "Radio-disabled copy benchmark did not pass (result=$benchmarkDisposition, exit=$benchmarkExitCode); inspect the evidence receipt."
    }
} finally {
    $restoreReceipt = Join-Path $evidencePath "restore-$BoardId-baseline.json"
    & $python $flashTool --board-id $BoardId --board-manifest $manifestPath --identity-map $IdentityMap `
        --image $baseline --sha256 $baselineSha --capability-mode baseline `
        --output $restoreReceipt --private-log-dir (Join-Path $privatePath 'restore-baseline') *> $null
    if ($LASTEXITCODE -ne 0) {
        throw "Baseline restoration or radio-off verification failed; keep $BoardId isolated for recovery"
    }
    $restored = Get-Content -Raw -LiteralPath $restoreReceipt | ConvertFrom-Json
    if ($restored.result -ne 'PASS' -or -not $restored.post_flash_status_verified) {
        throw 'Baseline restoration completed without positive radio-off verification'
    }
}
Write-Output "Copy benchmark disposition: $benchmarkDisposition; $BoardId restored app-only to the qualified IQTEL2 baseline and verified radio-off."

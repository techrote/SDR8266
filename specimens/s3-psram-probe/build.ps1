param(
    [string]$IdfRoot = 'C:/Users/_/.codex/esp-idf-v5.5.5',
    [string]$IdfToolsRoot = 'C:/Users/_/.codex/idf-tools-v5.5.5',
    [string]$BuildDirectory = 'C:/cyd-diviner/s3-psram-quad-probe-build',
    [switch]$Performance,
    [switch]$CopyBenchmark,
    [switch]$DriverInstrumentation,
    [switch]$RawStatusInstrumentation,
    [switch]$FreezeFrameInstrumentation,
    [switch]$FreezeFrameRxNullInstrumentation,
    [switch]$FreezeFrameRxNullLiveStatusInstrumentation,
    [switch]$FreezeFrameRxNullExtmemStatusInstrumentation,
    [switch]$FreezeFrameRxNullExtmemBacklogControl,
    [switch]$FreezeFrameRxNullExtmemAlignedDestinationControl,
    [switch]$FreezeFrameRxNullExtmemPhase28DestinationControl,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapControl,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapRotate1Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapRotate8Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin4Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin8Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallControl,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachControl,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallBacklog4Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetBacklog4Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24NoResetControl,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControl,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryStateSnapshotControl,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryControl,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControl,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetOrderControl,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochControl,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochDestinationRotate1Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate1Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimeBaseShift84To87Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimePhaseAddress84_85_116_117Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimePhaseSweep84To117Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimeStrideRotation1084To1085Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimeStrideRotation1084To1085TransactionGeometryControl,
    [switch]$Op651PrefixCrossoverControl,
    [switch]$Op651PrefixCrossoverAckPollingControl,
    [switch]$Op651FixedTargetCrossoverControl,
    [switch]$Op651MatchedPredecessorCrossoverControl,
    [switch]$Op651LocalHistoryOrderCrossoverControl,
    [switch]$Op651HistoryWindowRelocationControl,
    [switch]$Op651HeadPitchWindowControl,
    [switch]$Op651RuntimeHistoryWindowCrossoverControl,
    [switch]$Op651RuntimeHistoryWindowPreStart1752Control,
    [switch]$Op651RuntimeHistoryWindowPostStart1752Control,
    [switch]$Op651RuntimeHistoryWindowPreTxRxFifo1752Control,
    [switch]$Op651RuntimeHistoryWindowTxStartRxFifo1752Control,
    [switch]$Op651RuntimeHistoryWindowTxUnlockRxFifo1752Control,
    [switch]$Op651RuntimeHistoryWindowTxReturnRxFifo1752Control,
    [switch]$Op651RuntimeHistoryWindowTxPreReturnRxFifo1752Control,
    [switch]$Op651RuntimeHistoryWindowTxPreUnlockRxFifo1752Control,
    [switch]$Op651RuntimeHistoryWindowTxPreUnlockObserverAb1752Control,
    [switch]$Op651RuntimeHistoryWindowDescriptorOwnership1752Control,
    [switch]$Op651RuntimeHistoryWindowStateRegisters1752Control,
    [switch]$Op651RuntimeHistoryWindowStateRegisters1752CompactCapsControl,
    [switch]$Op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsControl,
    [switch]$Op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayControl,
    [switch]$Op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedControl,
    [switch]$Op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyControl,
    [switch]$Op651RuntimeHistoryWindowStateRegisters1752PostResultDescriptorsControl,
    [switch]$Op651RuntimeHistoryWindowStateRegisters1752PostResultStrictIdleRxResetControl,
    [switch]$Op651RuntimeHistoryWindowStateRegisters1752PostResultInterruptStatusControl,
    [switch]$Op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbControl,
    [switch]$Op651RuntimeHistoryWindowStateRegisters1752PostResultRxDonePointerCaptureAbControl,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimePhasePreservingRotation1084Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4Control,
    [switch]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4Control
)
$ErrorActionPreference = 'Stop'
$boundaryDualResetExtendedEpochDestinationRotate1ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochDestinationRotate1Control
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate1Control
$boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32Control
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32Control
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32Control
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36Control
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40Control
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44Control
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48Control -and -not $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52Control
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52Control
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84Control
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85Control
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86Control
$runtimePhaseAddress84116117ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimePhaseAddress84_85_116_117Control
$runtimePhaseSweep84117ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimePhaseSweep84To117Control
$op651HistoryWindowRelocationBuild = $Op651HistoryWindowRelocationControl
$op651HeadPitchWindowBuild = $Op651HeadPitchWindowControl
if ($Op651RuntimeHistoryWindowTxReturnRxFifo1752Control -and
    ($Op651RuntimeHistoryWindowCrossoverControl -or $Op651RuntimeHistoryWindowPreStart1752Control -or
     $Op651RuntimeHistoryWindowPostStart1752Control -or $Op651RuntimeHistoryWindowPreTxRxFifo1752Control -or
     $Op651RuntimeHistoryWindowTxStartRxFifo1752Control -or $Op651RuntimeHistoryWindowTxUnlockRxFifo1752Control)) {
    throw 'Select only the v4.35 TX-return RX FIFO sample control'
}
if ($Op651RuntimeHistoryWindowTxPreReturnRxFifo1752Control -and
    ($Op651RuntimeHistoryWindowCrossoverControl -or $Op651RuntimeHistoryWindowPreStart1752Control -or
     $Op651RuntimeHistoryWindowPostStart1752Control -or $Op651RuntimeHistoryWindowPreTxRxFifo1752Control -or
     $Op651RuntimeHistoryWindowTxStartRxFifo1752Control -or $Op651RuntimeHistoryWindowTxUnlockRxFifo1752Control -or
     $Op651RuntimeHistoryWindowTxReturnRxFifo1752Control)) {
    throw 'Select only the v4.36 pre-return RX FIFO sample control'
}
if ($Op651RuntimeHistoryWindowTxPreUnlockRxFifo1752Control -and
    ($Op651RuntimeHistoryWindowCrossoverControl -or $Op651RuntimeHistoryWindowPreStart1752Control -or
     $Op651RuntimeHistoryWindowPostStart1752Control -or $Op651RuntimeHistoryWindowPreTxRxFifo1752Control -or
     $Op651RuntimeHistoryWindowTxStartRxFifo1752Control -or $Op651RuntimeHistoryWindowTxUnlockRxFifo1752Control -or
     $Op651RuntimeHistoryWindowTxReturnRxFifo1752Control -or $Op651RuntimeHistoryWindowTxPreReturnRxFifo1752Control -or
     $Op651LocalHistoryOrderCrossoverControl -or $Op651HistoryWindowRelocationControl -or
     $Op651HeadPitchWindowControl -or $Op651MatchedPredecessorCrossoverControl -or
     $Op651FixedTargetCrossoverControl -or $Op651PrefixCrossoverControl)) {
    throw 'Select only the v4.37 pre-unlock RX FIFO sample control'
}
if ($Op651RuntimeHistoryWindowTxPreUnlockObserverAb1752Control -and
    ($Op651RuntimeHistoryWindowTxPreUnlockRxFifo1752Control -or
     $Op651RuntimeHistoryWindowTxPreReturnRxFifo1752Control -or
     $Op651RuntimeHistoryWindowTxReturnRxFifo1752Control -or
     $Op651RuntimeHistoryWindowTxUnlockRxFifo1752Control -or
     $Op651RuntimeHistoryWindowTxStartRxFifo1752Control -or
     $Op651RuntimeHistoryWindowPreTxRxFifo1752Control -or
     $Op651RuntimeHistoryWindowPostStart1752Control -or
     $Op651RuntimeHistoryWindowPreStart1752Control -or
     $Op651RuntimeHistoryWindowCrossoverControl -or
     $Op651LocalHistoryOrderCrossoverControl -or $Op651HistoryWindowRelocationControl -or
     $Op651HeadPitchWindowControl -or $Op651MatchedPredecessorCrossoverControl -or
     $Op651FixedTargetCrossoverControl -or $Op651PrefixCrossoverControl)) {
    throw 'Select only the v4.38 TX-pre-unlock observer A/B profile'
}
if ($Op651RuntimeHistoryWindowTxStartRxFifo1752Control -and
    ($Op651RuntimeHistoryWindowCrossoverControl -or $Op651RuntimeHistoryWindowPreStart1752Control -or
     $Op651RuntimeHistoryWindowPostStart1752Control -or $Op651RuntimeHistoryWindowPreTxRxFifo1752Control)) {
    throw 'Select only the v4.33 TX-start RX FIFO sample control'
}
if ($Op651RuntimeHistoryWindowTxUnlockRxFifo1752Control -and
    ($Op651RuntimeHistoryWindowCrossoverControl -or $Op651RuntimeHistoryWindowPreStart1752Control -or
     $Op651RuntimeHistoryWindowPostStart1752Control -or $Op651RuntimeHistoryWindowPreTxRxFifo1752Control -or
     $Op651RuntimeHistoryWindowTxStartRxFifo1752Control)) {
    throw 'Select only the v4.34 TX-unlock RX FIFO sample control'
}
if ($Op651RuntimeHistoryWindowPreTxRxFifo1752Control -and
    ($Op651RuntimeHistoryWindowCrossoverControl -or $Op651RuntimeHistoryWindowPreStart1752Control -or $Op651RuntimeHistoryWindowPostStart1752Control)) {
    throw 'Select only the v4.32 pre-TX RX FIFO sample control'
}
if ($Op651RuntimeHistoryWindowPostStart1752Control -and
    ($Op651RuntimeHistoryWindowCrossoverControl -or $Op651RuntimeHistoryWindowPreStart1752Control)) {
    throw 'Select only the v4.31 post-start snapshot control'
}
if ($Op651RuntimeHistoryWindowCrossoverControl -and $Op651RuntimeHistoryWindowPreStart1752Control) {
    throw 'Select either v4.29 runtime history crossover or v4.30 pre-start snapshot control'
}
if (($Op651LocalHistoryOrderCrossoverControl -and ($op651HistoryWindowRelocationBuild -or $op651HeadPitchWindowBuild -or $Op651RuntimeHistoryWindowCrossoverControl -or $Op651RuntimeHistoryWindowPreStart1752Control)) -or
    ($op651HistoryWindowRelocationBuild -and $op651HeadPitchWindowBuild) -or
    (($Op651RuntimeHistoryWindowCrossoverControl -or $Op651RuntimeHistoryWindowPreStart1752Control) -and ($op651HistoryWindowRelocationBuild -or $op651HeadPitchWindowBuild))) {
    throw 'Select one operation-651 history profile; v4.29/v4.30 runtime crossover is standalone'
}
$op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyBuild = $Op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyControl
$op651RuntimeHistoryWindowStateRegisters1752PostResultRxDonePointerCaptureAbBuild =
    $Op651RuntimeHistoryWindowStateRegisters1752PostResultRxDonePointerCaptureAbControl
$op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbBuild =
    $Op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbControl -or
    $op651RuntimeHistoryWindowStateRegisters1752PostResultRxDonePointerCaptureAbBuild
$op651RuntimeHistoryWindowStateRegisters1752PostResultInterruptStatusBuild =
    $Op651RuntimeHistoryWindowStateRegisters1752PostResultInterruptStatusControl -or
    $op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbBuild
$op651RuntimeHistoryWindowStateRegisters1752PostResultStrictIdleRxResetBuild =
    $Op651RuntimeHistoryWindowStateRegisters1752PostResultStrictIdleRxResetControl -or
    $op651RuntimeHistoryWindowStateRegisters1752PostResultInterruptStatusBuild
$op651RuntimeHistoryWindowStateRegisters1752PostResultDescriptorsBuild =
    $Op651RuntimeHistoryWindowStateRegisters1752PostResultDescriptorsControl -or
    $op651RuntimeHistoryWindowStateRegisters1752PostResultStrictIdleRxResetBuild
$op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedBuild =
    $Op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedControl -or
    $op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyBuild -or
    $op651RuntimeHistoryWindowStateRegisters1752PostResultDescriptorsBuild
$op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayBuild =
    $Op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayControl -or
    $op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedBuild
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultRxDonePointerCaptureAbBuild -and
    $Op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbControl) {
    throw 'Select either the v4.44 RX_DONE observer-only profile or the v4.45 RX_DONE pointer-capture profile'
}
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbBuild -and
    ($Op651RuntimeHistoryWindowStateRegisters1752PostResultInterruptStatusControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultStrictIdleRxResetControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultDescriptorsControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedControl)) {
    throw 'Select the v4.44 RX_DONE observer A/B profile by itself'
}
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyBuild -and
    ($Op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsControl)) {
    throw 'Select v4.40.4 state-only post-result mode by itself; it includes ceil-delay and version-identity corrections'
}
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultDescriptorsBuild -and
    ($op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyBuild -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedControl)) {
    throw 'Select v4.41.0 delayed descriptor mode by itself; it includes post-result capture and ceil-delay behavior'
}
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultStrictIdleRxResetBuild -and
    ($Op651RuntimeHistoryWindowStateRegisters1752PostResultDescriptorsControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedControl)) {
    throw 'Select the v4.42.0 strict-idle RX-reset profile by itself'
}
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultInterruptStatusBuild -and
    ($Op651RuntimeHistoryWindowStateRegisters1752PostResultStrictIdleRxResetControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultDescriptorsControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayControl -or
     $Op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedControl)) {
    throw 'Select the v4.43.0 post-result interrupt-status profile by itself'
}
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayBuild -and
    $Op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsControl) {
    throw 'Select v4.40.3 deadline-safe post-result mode without the older v4.40.2 snapshot switch'
}
$op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsBuild =
    $Op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsControl -or
    $op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayBuild
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsBuild -and
    ($Op651RuntimeHistoryWindowStateRegisters1752Control -or $Op651RuntimeHistoryWindowStateRegisters1752CompactCapsControl)) {
    throw 'Select only one post-result snapshot profile; it carries its own compact CAPS identity'
}
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsBuild -and
    ($Op651RuntimeHistoryWindowPreStart1752Control -or $Op651RuntimeHistoryWindowPostStart1752Control -or
     $Op651RuntimeHistoryWindowPreTxRxFifo1752Control -or $Op651RuntimeHistoryWindowTxStartRxFifo1752Control -or
     $Op651RuntimeHistoryWindowTxUnlockRxFifo1752Control -or $Op651RuntimeHistoryWindowTxReturnRxFifo1752Control -or
     $Op651RuntimeHistoryWindowTxPreReturnRxFifo1752Control -or $Op651RuntimeHistoryWindowTxPreUnlockRxFifo1752Control -or
     $Op651RuntimeHistoryWindowTxPreUnlockObserverAb1752Control -or
     $Op651RuntimeHistoryWindowDescriptorOwnership1752Control)) {
    throw 'The post-result snapshot profile is exclusive; do not combine earlier snapshot profiles'
}
$op651RuntimeHistoryWindowStateRegisters1752CompactCapsBuild =
    $Op651RuntimeHistoryWindowStateRegisters1752CompactCapsControl -or
    $op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsBuild
if ($Op651RuntimeHistoryWindowStateRegisters1752Control -and $op651RuntimeHistoryWindowStateRegisters1752CompactCapsBuild) {
    throw 'Select either the v4.40 long CAPS state-register profile or its compact-CAPS follow-up'
}
$op651RuntimeHistoryWindowStateRegisters1752Build = $Op651RuntimeHistoryWindowStateRegisters1752Control -or $op651RuntimeHistoryWindowStateRegisters1752CompactCapsBuild
$op651RuntimeHistoryWindowDescriptorOwnership1752Build = $Op651RuntimeHistoryWindowDescriptorOwnership1752Control -or $op651RuntimeHistoryWindowStateRegisters1752Build
$op651RuntimeHistoryWindowTxPreUnlockObserverAb1752Build = $Op651RuntimeHistoryWindowTxPreUnlockObserverAb1752Control -or $op651RuntimeHistoryWindowDescriptorOwnership1752Build
$op651RuntimeHistoryWindowTxPreUnlockRxFifo1752Build = $Op651RuntimeHistoryWindowTxPreUnlockRxFifo1752Control -or $op651RuntimeHistoryWindowTxPreUnlockObserverAb1752Build
$op651RuntimeHistoryWindowTxPreReturnRxFifo1752Build = $Op651RuntimeHistoryWindowTxPreReturnRxFifo1752Control -or $op651RuntimeHistoryWindowTxPreUnlockRxFifo1752Build
$op651RuntimeHistoryWindowTxReturnRxFifo1752Build = $Op651RuntimeHistoryWindowTxReturnRxFifo1752Control -or $op651RuntimeHistoryWindowTxPreReturnRxFifo1752Build
$op651RuntimeHistoryWindowTxUnlockRxFifo1752Build = $Op651RuntimeHistoryWindowTxUnlockRxFifo1752Control -or $op651RuntimeHistoryWindowTxReturnRxFifo1752Build
$op651RuntimeHistoryWindowTxStartRxFifo1752Build = $Op651RuntimeHistoryWindowTxStartRxFifo1752Control -or $op651RuntimeHistoryWindowTxUnlockRxFifo1752Build
$op651RuntimeHistoryWindowPreTxRxFifo1752Build = $Op651RuntimeHistoryWindowPreTxRxFifo1752Control -or $op651RuntimeHistoryWindowTxStartRxFifo1752Build
$op651RuntimeHistoryWindowPostStart1752Build =
    $Op651RuntimeHistoryWindowPostStart1752Control -or $op651RuntimeHistoryWindowPreTxRxFifo1752Build
$op651RuntimeHistoryWindowPreStart1752Build =
    $Op651RuntimeHistoryWindowPreStart1752Control -or $op651RuntimeHistoryWindowPostStart1752Build
$op651RuntimeHistoryWindowCrossoverBuild = $Op651RuntimeHistoryWindowCrossoverControl -or
    $op651RuntimeHistoryWindowPreStart1752Build -or
    $op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsBuild
$op651HistoryWindowRelocationSupportBuild = $op651HistoryWindowRelocationBuild -or $op651RuntimeHistoryWindowCrossoverBuild
$op651LocalHistoryOrderCrossoverBuild = $Op651LocalHistoryOrderCrossoverControl -or $op651HistoryWindowRelocationSupportBuild -or $op651HeadPitchWindowBuild
$op651MatchedPredecessorCrossoverBuild = $Op651MatchedPredecessorCrossoverControl -or $op651LocalHistoryOrderCrossoverBuild
$op651FixedTargetCrossoverBuild = $Op651FixedTargetCrossoverControl -or $op651MatchedPredecessorCrossoverBuild
$op651PrefixAckPollingBuild = $Op651PrefixCrossoverAckPollingControl -or $op651FixedTargetCrossoverBuild
$op651PrefixCrossoverBuild = $Op651PrefixCrossoverControl -or $op651PrefixAckPollingBuild
$runtimeStrideRotation420BaseControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimeStrideRotation1084To1085Control
$runtimeStrideRotation420GeometryControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimeStrideRotation1084To1085TransactionGeometryControl -or $op651PrefixCrossoverBuild
$runtimeStrideRotation420ControlBuild = $runtimeStrideRotation420BaseControlBuild -or $runtimeStrideRotation420GeometryControlBuild
$runtimePhasePreservingRotation421ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimePhasePreservingRotation1084Control
$transactionGeometryBuild = $runtimeStrideRotation420GeometryControlBuild -or $runtimePhasePreservingRotation421ControlBuild
$runtimeStrideRotationProfileBuild = $runtimeStrideRotation420ControlBuild -or $runtimePhasePreservingRotation421ControlBuild
$runtimeDestinationBaseShift84To87ProfileBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimeBaseShift84To87Control
$runtimeDestinationBaseShift84To87ControlBuild = $runtimeDestinationBaseShift84To87ProfileBuild -or $runtimePhaseAddress84116117ControlBuild -or $runtimePhaseSweep84117ControlBuild
if ($runtimeStrideRotation420ControlBuild -and $runtimePhasePreservingRotation421ControlBuild) { throw 'Select either v4.20 or v4.21, not both' }
if ($runtimeStrideRotation420BaseControlBuild -and $runtimeStrideRotation420GeometryControlBuild) { throw 'Select either v4.20 baseline instrumentation or its transaction-geometry diagnostic variant, not both' }
if ((@($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimeBaseShift84To87Control, $runtimePhaseAddress84116117ControlBuild, $runtimePhaseSweep84117ControlBuild, $runtimeStrideRotationProfileBuild) | Where-Object { $_ }).Count -gt 1) { throw 'Select only one runtime destination mapping profile: v4.17 through v4.21' }
$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87Control
if (($runtimeDestinationBaseShift84To87ControlBuild -or $runtimeStrideRotationProfileBuild) -and $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87Control) { throw 'Select either the static v4.16 +87 profile or one runtime-selected profile' }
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
if (($runtimeDestinationBaseShift84To87ControlBuild -or $runtimeStrideRotationProfileBuild) -and $destinationMappingProfileCount -ne 0) { throw 'Runtime destination mapping profiles cannot be combined with a static destination mapping profile' }
$boundaryDualResetExtendedEpochControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochControl -or $boundaryDualResetExtendedEpochDestinationRotate1ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild -or $runtimeDestinationBaseShift84To87ControlBuild -or $runtimeStrideRotationProfileBuild
$boundaryDualResetOrderControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetOrderControl -or $boundaryDualResetExtendedEpochControlBuild
if ($boundaryDualResetOrderControlBuild -and
    ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryControl -or
     $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControl)) {
    throw 'The v4.2 dual-reset-order profile is distinct from the v4.0 and v4.1 canary profiles'
}
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryControl) {
    $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryStateSnapshotControl = $true
    $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControl = $true
}
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControl) {
    if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryControl -or
        $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControl -or
        $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryStateSnapshotControl -or
        $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24NoResetControl) {
        throw 'v4.1 no-reset internal-canary profile cannot be combined with reset-control profiles'
    }
}
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryControl) {
    $profile = 's3-quad-psram-copybench-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control'
    $artifactName = 's3-psram-spool-copybench-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control.bin'
    $receiptName = 'copybench-build-receipt-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control.json'
} elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryStateSnapshotControl) {
    $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControl = $true
}
function Get-LfNormalizedSha256([string]$Path) {
    $source = [IO.File]::ReadAllText($Path).Replace("`r`n", "`n")
    $bytes = [Text.Encoding]::UTF8.GetBytes($source)
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash($bytes))).Replace('-', '') }
    finally { $sha.Dispose() }
}
$selectedInstrumentation = @()
if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control' }
if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control' }
if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control' }
if ($runtimePhasePreservingRotation421ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control' } elseif ($runtimeStrideRotation420ControlBuild -and -not $op651PrefixCrossoverBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-control' } elseif ($runtimePhaseSweep84117ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control' } elseif ($runtimePhaseAddress84116117ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control' } elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryDualResetExtendedEpochPostCanaryDestinationRotate3RuntimeBaseShift84To87Control) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control' }
if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control' }
if ($DriverInstrumentation) { $selectedInstrumentation += 'callbacks' }
if ($RawStatusInstrumentation) { $selectedInstrumentation += 'raw-status' }
if ($FreezeFrameInstrumentation) { $selectedInstrumentation += 'freeze-frame' }
if ($FreezeFrameRxNullInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null' }
if ($FreezeFrameRxNullLiveStatusInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-live-status' }
if ($FreezeFrameRxNullExtmemStatusInstrumentation) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-status' }
if ($FreezeFrameRxNullExtmemBacklogControl) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-backlog-control' }
if ($FreezeFrameRxNullExtmemAlignedDestinationControl) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-aligned-destination-control' }
if ($FreezeFrameRxNullExtmemPhase28DestinationControl) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phase28-destination-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapControl) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapRotate1Control) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-rotate1-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapRotate8Control) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-rotate8-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Control) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin4Control) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallControl) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachControl) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4Control) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallBacklog4Control) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetBacklog4Control) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4Control) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4Control) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4Control) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24NoResetControl) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControl -and -not $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryStateSnapshotControl -and -not $boundaryDualResetOrderControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryStateSnapshotControl -and -not $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryControl -and -not $boundaryDualResetOrderControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryControl) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControl) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control' }
if (-not ($runtimeDestinationBaseShift84To87ControlBuild -or $runtimeStrideRotationProfileBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild -or $boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild)) {
if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control' } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control' } elseif ($boundaryDualResetExtendedEpochDestinationRotate1ControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control' } elseif ($boundaryDualResetExtendedEpochControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control' } elseif ($boundaryDualResetOrderControlBuild) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control' }
}
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4Control) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-retained-linklists-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4Control) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4Control) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24Control) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin8Control) { $selectedInstrumentation += 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control' }
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultRxDonePointerCaptureAbBuild) { $selectedInstrumentation += 'op651-v445-rx-done-pointer-capture-ab-1752' }
elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbBuild) { $selectedInstrumentation += 'op651-v444-rx-done-observer-ab-1752' }
elseif ($op651RuntimeHistoryWindowStateRegisters1752Build) { $selectedInstrumentation += 'op651-v440-gdma-state-registers-1752' }
elseif ($op651RuntimeHistoryWindowDescriptorOwnership1752Build) { $selectedInstrumentation += 'op651-v439-descriptor-ownership-1752' }
elseif ($Op651RuntimeHistoryWindowTxPreUnlockObserverAb1752Control) { $selectedInstrumentation += 'op651-v438-tx-pre-unlock-observer-ab-1752' }
elseif ($op651RuntimeHistoryWindowTxPreUnlockRxFifo1752Build) { $selectedInstrumentation += 'op651-v437-tx-pre-unlock-rx-fifo-1752' }
if ($op651RuntimeHistoryWindowTxPreReturnRxFifo1752Build -and -not $op651RuntimeHistoryWindowTxPreUnlockRxFifo1752Build) { $selectedInstrumentation += 'op651-v436-tx-pre-return-rx-fifo-1752' }
$instrumentedBuild = $selectedInstrumentation.Count -gt 0
$rxNullBuild = $FreezeFrameRxNullInstrumentation -or $FreezeFrameRxNullLiveStatusInstrumentation -or $FreezeFrameRxNullExtmemStatusInstrumentation -or $FreezeFrameRxNullExtmemBacklogControl -or $FreezeFrameRxNullExtmemAlignedDestinationControl -or $FreezeFrameRxNullExtmemPhase28DestinationControl -or $FreezeFrameRxNullExtmemPhasecycleGapControl -or $FreezeFrameRxNullExtmemPhasecycleGapRotate1Control -or $FreezeFrameRxNullExtmemPhasecycleGapRotate8Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin4Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachControl -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallControl -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin8Control
$rxNullBuild = $rxNullBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallBacklog4Control
$rxNullBuild = $rxNullBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4Control
$rxNullBuild = $rxNullBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetBacklog4Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4Control
$rxNullBuild = $rxNullBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4Control
$rxNullBuild = $rxNullBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24NoResetControl
$rxNullBuild = $rxNullBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControl
$rxNullBuild = $rxNullBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControl
$rxNullBuild = $rxNullBuild -or $boundaryDualResetOrderControlBuild
$rxNullBuild = $rxNullBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4Control
$rxNullBuild = $rxNullBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4Control
$freezeFrameBuild = $FreezeFrameInstrumentation -or $rxNullBuild
$liveStatusBuild = $FreezeFrameRxNullLiveStatusInstrumentation -or $FreezeFrameRxNullExtmemStatusInstrumentation -or $FreezeFrameRxNullExtmemBacklogControl -or $FreezeFrameRxNullExtmemAlignedDestinationControl -or $FreezeFrameRxNullExtmemPhase28DestinationControl -or $FreezeFrameRxNullExtmemPhasecycleGapControl -or $FreezeFrameRxNullExtmemPhasecycleGapRotate1Control -or $FreezeFrameRxNullExtmemPhasecycleGapRotate8Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin4Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachControl -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallControl -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin8Control
$liveStatusBuild = $liveStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallBacklog4Control
$liveStatusBuild = $liveStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4Control
$liveStatusBuild = $liveStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetBacklog4Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4Control
$liveStatusBuild = $liveStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4Control
$liveStatusBuild = $liveStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24NoResetControl
$liveStatusBuild = $liveStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControl
$liveStatusBuild = $liveStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControl
$liveStatusBuild = $liveStatusBuild -or $boundaryDualResetOrderControlBuild
$liveStatusBuild = $liveStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4Control
$liveStatusBuild = $liveStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4Control
$backlogControlBuild = $FreezeFrameRxNullExtmemBacklogControl
$extmemStatusBuild = $FreezeFrameRxNullExtmemStatusInstrumentation -or $backlogControlBuild -or $FreezeFrameRxNullExtmemAlignedDestinationControl -or $FreezeFrameRxNullExtmemPhase28DestinationControl -or $FreezeFrameRxNullExtmemPhasecycleGapControl -or $FreezeFrameRxNullExtmemPhasecycleGapRotate1Control -or $FreezeFrameRxNullExtmemPhasecycleGapRotate8Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin4Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachControl -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallControl -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin8Control
$extmemStatusBuild = $extmemStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallBacklog4Control
$extmemStatusBuild = $extmemStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4Control
$extmemStatusBuild = $extmemStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetBacklog4Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4Control
$extmemStatusBuild = $extmemStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4Control
$extmemStatusBuild = $extmemStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24NoResetControl
$extmemStatusBuild = $extmemStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControl
$extmemStatusBuild = $extmemStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControl
$extmemStatusBuild = $extmemStatusBuild -or $boundaryDualResetOrderControlBuild
$extmemStatusBuild = $extmemStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4Control
$extmemStatusBuild = $extmemStatusBuild -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4Control
$alignedDestinationControlBuild = $FreezeFrameRxNullExtmemAlignedDestinationControl
$phase28DestinationControlBuild = $FreezeFrameRxNullExtmemPhase28DestinationControl
$phasecycleGapControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapControl
$phasecycleGapRotate1ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapRotate1Control
$phasecycleGapRotate8ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapRotate8Control
$phasecycleGapSource1Rotate8ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Control
$phasecycleGapSource1Rotate8Origin4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin4Control
$phasecycleGapSource1Rotate8Origin24ReinstallControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallControl
$phasecycleGapSource1Rotate8Origin24ReinstallEachControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachControl
$phasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4Control
$phasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ReinstallBacklog4Control
$phasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4Control
$phasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4Control
$noResetControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24NoResetControl
$boundarySelectiveResetControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundarySelectiveResetControl -or $boundaryDualResetOrderControlBuild
$phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4Control -or $noResetControlBuild
$phasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetBacklog4Control -or $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4Control
$phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4Control
$phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4Control
$phasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4Control
$phasecycleGapSource1Rotate8Origin24ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24Control
$phasecycleGapSource1Rotate8Origin8ControlBuild = $FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin8Control
$rawStatusBuild = $RawStatusInstrumentation -or $freezeFrameBuild
if (($Performance -and $CopyBenchmark) -or
    ($instrumentedBuild -and (-not $CopyBenchmark -or $Performance)) -or
    ($selectedInstrumentation.Count -gt 1)) {
    throw 'GDMA instrumentation requires the copy-benchmark profile; select only one diagnostic profile'
}
$diagnosticVariant = if ($phasecycleGapSource1Rotate8Origin24ReinstallEachControlBuild) { 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control' } elseif ($phasecycleGapSource1Rotate8Origin24ReinstallControlBuild) { 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control' } elseif ($phasecycleGapSource1Rotate8Origin24ControlBuild) { 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control' } elseif ($phasecycleGapSource1Rotate8Origin8ControlBuild) { 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control' } elseif ($phasecycleGapSource1Rotate8Origin4ControlBuild) { 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control' } elseif ($phasecycleGapSource1Rotate8ControlBuild) { 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-control' } elseif ($phasecycleGapRotate8ControlBuild) { 'freeze-frame-rx-null-extmem-phasecycle-gap32-rotate8-control' } elseif ($phasecycleGapRotate1ControlBuild) { 'freeze-frame-rx-null-extmem-phasecycle-gap32-rotate1-control' } elseif ($phasecycleGapControlBuild) { 'freeze-frame-rx-null-extmem-phasecycle-gap32-control' } elseif ($phase28DestinationControlBuild) { 'freeze-frame-rx-null-extmem-phase28-guard-control' } elseif ($alignedDestinationControlBuild) { 'freeze-frame-rx-null-extmem-aligned-destination-control' } elseif ($backlogControlBuild) { 'freeze-frame-rx-null-extmem-backlog-control' } elseif ($FreezeFrameRxNullExtmemStatusInstrumentation) { 'freeze-frame-rx-null-extmem-status' } elseif ($liveStatusBuild) { 'freeze-frame-rx-null-live-status' } elseif ($FreezeFrameRxNullInstrumentation) { 'freeze-frame-rx-null' } elseif ($FreezeFrameInstrumentation) { 'freeze-frame' } elseif ($RawStatusInstrumentation) { 'raw-status' } else { 'callbacks' }
if ($phasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlBuild) { $diagnosticVariant = 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control' }
if ($phasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlBuild) { $diagnosticVariant = 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control' }
if ($phasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlBuild) { $diagnosticVariant = 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control' }
if ($phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild) { $diagnosticVariant = 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control' }
if ($boundarySelectiveResetControlBuild) { $diagnosticVariant = 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control' }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControl) { $diagnosticVariant = 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control' }
if ($phasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlBuild -and -not $phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild) { $diagnosticVariant = 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control' }
if ($phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild) { $diagnosticVariant = 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-retained-linklists-control' }
if ($phasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlBuild) { $diagnosticVariant = 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control' }
if ($phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild) { $diagnosticVariant = 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control' }
if ($phasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlBuild) { $diagnosticVariant = 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control' }
if ($boundaryDualResetOrderControlBuild) { $diagnosticVariant = 'freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control' }
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultRxDonePointerCaptureAbBuild) { $diagnosticVariant = 'transaction-geometry-v3.20-rx-done-pointer-capture-1752' }
elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbBuild) { $diagnosticVariant = 'transaction-geometry-v3.19-rx-done-observer-1752' }
elseif ($op651RuntimeHistoryWindowStateRegisters1752Build) { $diagnosticVariant = 'transaction-geometry-v3.18-state-registers-1752' }
elseif ($op651RuntimeHistoryWindowDescriptorOwnership1752Build) { $diagnosticVariant = 'transaction-geometry-v3.17-descriptor-ownership-1752' }
$revision = (& git -C $IdfRoot rev-parse HEAD).Trim()
if ($revision -ne 'b774170ff46c393eeb5e495ea37936038d3f4f4f') { throw "Unexpected IDF revision $revision" }
$diagManifest = $null
if ($instrumentedBuild) {
    $canonicalIdfRoot = [IO.Path]::GetFullPath('C:/Users/_/.codex/esp-idf-v5.5.5').TrimEnd('\','/')
    $selectedIdfRoot = [IO.Path]::GetFullPath($IdfRoot).TrimEnd('\','/')
    if ($selectedIdfRoot -eq $canonicalIdfRoot) {
        throw 'Refusing to build instrumented diagnostics from the canonical IDF tree; use the separately patched worktree'
    }
    $manifestName = if ($phasecycleGapSource1Rotate8Origin24ReinstallEachControlBuild) { 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control-manifest.json' } elseif ($phasecycleGapSource1Rotate8Origin24ReinstallControlBuild) { 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control-manifest.json' } elseif ($phasecycleGapSource1Rotate8Origin24ControlBuild) { 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control-manifest.json' } elseif ($phasecycleGapSource1Rotate8Origin8ControlBuild) { 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control-manifest.json' } elseif ($phasecycleGapSource1Rotate8Origin4ControlBuild) { 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control-manifest.json' } elseif ($phasecycleGapSource1Rotate8ControlBuild) { 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-control-manifest.json' } elseif ($phasecycleGapRotate8ControlBuild) { 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-rotate8-control-manifest.json' } elseif ($phasecycleGapRotate1ControlBuild) { 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-rotate1-control-manifest.json' } elseif ($phasecycleGapControlBuild) { 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-control-manifest.json' } elseif ($phase28DestinationControlBuild) { 'gdma-freeze-frame-rx-null-extmem-phase28-guard-control-manifest.json' } elseif ($alignedDestinationControlBuild) { 'gdma-freeze-frame-rx-null-extmem-aligned-destination-control-manifest.json' } elseif ($backlogControlBuild) { 'gdma-freeze-frame-rx-null-extmem-backlog-control-manifest.json' } elseif ($FreezeFrameRxNullExtmemStatusInstrumentation) { 'gdma-freeze-frame-rx-null-extmem-status-manifest.json' } elseif ($liveStatusBuild) { 'gdma-freeze-frame-rx-null-live-status-manifest.json' } elseif ($FreezeFrameRxNullInstrumentation) { 'gdma-freeze-frame-rx-null-manifest.json' } elseif ($FreezeFrameInstrumentation) {
        'gdma-freeze-frame-manifest.json'
    } elseif ($RawStatusInstrumentation) {
        'gdma-raw-status-manifest.json'
    } else { 'gdma-instrumentation-manifest.json' }
    if ($phasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlBuild) { $manifestName = 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control-manifest.json' }
    if ($phasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4ControlBuild) { $manifestName = 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control-manifest.json' }
    if ($phasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4ControlBuild) { $manifestName = 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control-manifest.json' }
    if ($phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild) { $manifestName = 'gdma-selective-channel-reset-v3.6-manifest.json' }
    if ($boundarySelectiveResetControlBuild) { $manifestName = 'gdma-selective-channel-reset-v3.6-manifest.json' }
    if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControl) { $manifestName = 'gdma-selective-channel-reset-v3.6-manifest.json' }
    if ($phasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlBuild -and -not $phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild) { $manifestName = 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control-manifest.json' }
    if ($phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild) { $manifestName = 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-retained-linklists-control-manifest.json' }
    if ($phasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlBuild) { $manifestName = 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control-manifest.json' }
    if ($phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild) { $manifestName = 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control-manifest.json' }
    if ($phasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlBuild) { $manifestName = 'gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control-manifest.json' }
    if ($transactionGeometryBuild) { $manifestName = 'gdma-transaction-geometry-v3.7-manifest.json' }
    if ($op651RuntimeHistoryWindowStateRegisters1752PostResultRxDonePointerCaptureAbBuild) { $manifestName = 'gdma-transaction-geometry-v3.20-rx-done-pointer-capture-1752-manifest.json' }
    elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbBuild) { $manifestName = 'gdma-transaction-geometry-v3.19-rx-done-observer-1752-manifest.json' }
    elseif ($op651RuntimeHistoryWindowStateRegisters1752Build) { $manifestName = 'gdma-transaction-geometry-v3.18-state-registers-1752-manifest.json' }
    elseif ($op651RuntimeHistoryWindowDescriptorOwnership1752Build) { $manifestName = 'gdma-transaction-geometry-v3.17-descriptor-ownership-1752-manifest.json' }
    elseif ($op651RuntimeHistoryWindowTxPreUnlockObserverAb1752Build) { $manifestName = 'gdma-transaction-geometry-v3.16-tx-pre-unlock-observer-ab-1752-manifest.json' }
    elseif ($op651RuntimeHistoryWindowTxPreUnlockRxFifo1752Build) { $manifestName = 'gdma-transaction-geometry-v3.15-tx-pre-unlock-rx-fifo-1752-manifest.json' }
    elseif ($op651RuntimeHistoryWindowTxPreReturnRxFifo1752Build) { $manifestName = 'gdma-transaction-geometry-v3.14-tx-pre-return-rx-fifo-1752-manifest.json' }
    elseif ($op651RuntimeHistoryWindowTxReturnRxFifo1752Build) { $manifestName = 'gdma-transaction-geometry-v3.13-tx-return-rx-fifo-1752-manifest.json' }
    elseif ($op651RuntimeHistoryWindowTxUnlockRxFifo1752Build) { $manifestName = 'gdma-transaction-geometry-v3.12-tx-unlock-rx-fifo-1752-manifest.json' }
    elseif ($op651RuntimeHistoryWindowTxStartRxFifo1752Build) { $manifestName = 'gdma-transaction-geometry-v3.11-tx-start-rx-fifo-1752-manifest.json' }
    elseif ($op651RuntimeHistoryWindowPreTxRxFifo1752Build) { $manifestName = 'gdma-transaction-geometry-v3.10-pretx-rx-fifo-1752-manifest.json' }
    elseif ($op651RuntimeHistoryWindowPostStart1752Build) { $manifestName = 'gdma-transaction-geometry-v3.9-poststart-1752-manifest.json' }
    elseif ($op651RuntimeHistoryWindowPreStart1752Build) { $manifestName = 'gdma-transaction-geometry-v3.8-prestart-1752-manifest.json' }
    $diagManifestPath = Join-Path $PSScriptRoot (Join-Path 'patches' $manifestName)
    if (-not (Test-Path -LiteralPath $diagManifestPath)) { throw 'Pinned GDMA instrumentation manifest is missing' }
    $diagManifest = Get-Content -Raw -LiteralPath $diagManifestPath | ConvertFrom-Json
    if ($diagManifest.base_commit -ne $revision) { throw 'GDMA diagnostic worktree base commit does not match the pinned IDF revision' }
    $patchPath = Join-Path (Join-Path $PSScriptRoot 'patches') $diagManifest.patch_file
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $patchPath).Hash -ne $diagManifest.patch_sha256) {
        throw 'GDMA instrumentation patch hash does not match its manifest'
    }
    foreach ($entry in $diagManifest.patched_files_sha256_lf_normalized.PSObject.Properties) {
        $sourcePath = Join-Path $selectedIdfRoot $entry.Name
        if (-not (Test-Path -LiteralPath $sourcePath) -or
            (Get-LfNormalizedSha256 -Path $sourcePath) -ne $entry.Value) {
            throw "Instrumented IDF source differs from manifest: $($entry.Name)"
        }
    }
    # This isolated IDF worktree may have locally initialized submodules whose
    # nested checkouts are intentionally incomplete. Validate the exact
    # instrumented source files by manifest hash above, while comparing only
    # the top-level worktree changes declared by this diagnostic specimen.
    $actualIdfStatus = @(& git -C $selectedIdfRoot status --short --ignore-submodules=all)
    $expectedIdfStatus = @($diagManifest.git_status)
    if ($LASTEXITCODE -ne 0 -or
        (@($actualIdfStatus | Sort-Object) -join "`n") -ne (@($expectedIdfStatus | Sort-Object) -join "`n")) {
        throw 'Instrumented IDF top-level worktree contains changes outside the pinned GDMA patch'
    }
    & git -C $selectedIdfRoot diff --cached --quiet
    if ($LASTEXITCODE -ne 0) { throw 'Instrumented IDF worktree has staged content' }
    if ($BuildDirectory -eq 'C:/cyd-diviner/s3-psram-quad-probe-build') {
        $BuildDirectory = if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4Control) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control-3.4.0-build'
        } elseif ($op651HeadPitchWindowBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.28-op651-head-pitch-window-build'
        } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultRxDonePointerCaptureAbBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.45-rx-done-pointer-capture-ab-build'
        } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.44-rx-done-observer-ab-build'
        } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultInterruptStatusBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.43-post-result-interrupt-status-build'
        } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultStrictIdleRxResetBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.42-post-result-strict-idle-rx-reset-build'
        } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultDescriptorsBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.41-post-result-descriptors-build'
        } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.40.4-state-only-post-result-build'
        } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.40.3-state-registers-post-result-identity-corrected-build'
        } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.40.3-state-registers-post-result-ceil-delay-build'
        } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.40.2-state-registers-post-result-build'
        } elseif ($op651RuntimeHistoryWindowStateRegisters1752CompactCapsBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.40.1-state-registers-1752-compact-caps-build'
        } elseif ($op651RuntimeHistoryWindowStateRegisters1752Build) {
            'C:/cyd-diviner/s3-psram-copybench-v4.40-state-registers-1752-build'
        } elseif ($op651RuntimeHistoryWindowDescriptorOwnership1752Build) {
            'C:/cyd-diviner/s3-psram-copybench-v4.39-descriptor-ownership-1752-build'
        } elseif ($op651RuntimeHistoryWindowTxPreUnlockObserverAb1752Build) {
            'C:/cyd-diviner/s3-psram-copybench-v4.38-tx-pre-unlock-observer-ab-1752-build'
        } elseif ($op651RuntimeHistoryWindowTxPreUnlockRxFifo1752Build) {
            'C:/cyd-diviner/s3-psram-copybench-v4.37-tx-pre-unlock-rx-fifo-1752-build'
        } elseif ($op651RuntimeHistoryWindowTxPreReturnRxFifo1752Build) {
            'C:/cyd-diviner/s3-psram-copybench-v4.36-tx-pre-return-rx-fifo-1752-build'
        } elseif ($op651RuntimeHistoryWindowTxReturnRxFifo1752Build) {
            'C:/cyd-diviner/s3-psram-copybench-v4.35-tx-return-rx-fifo-1752-build'
        } elseif ($op651RuntimeHistoryWindowTxUnlockRxFifo1752Build) {
            'C:/cyd-diviner/s3-psram-copybench-v4.34-tx-unlock-rx-fifo-1752-build'
        } elseif ($op651RuntimeHistoryWindowTxStartRxFifo1752Build) {
            'C:/cyd-diviner/s3-psram-copybench-v4.33-tx-start-rx-fifo-1752-build'
        } elseif ($op651RuntimeHistoryWindowPreTxRxFifo1752Build) {
            'C:/cyd-diviner/s3-psram-copybench-v4.32-runtime-history-pretx-rx-fifo-1752-build'
        } elseif ($op651RuntimeHistoryWindowPostStart1752Build) {
            'C:/cyd-diviner/s3-psram-copybench-v4.31-runtime-history-poststart-1752-build'
        } elseif ($op651RuntimeHistoryWindowPreStart1752Build) {
            'C:/cyd-diviner/s3-psram-copybench-v4.30-runtime-history-prestart-1752-build'
        } elseif ($op651RuntimeHistoryWindowCrossoverBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.29-runtime-history-window-build'
        } elseif ($op651HistoryWindowRelocationBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.27-history-window-relocation-build'
        } elseif ($op651LocalHistoryOrderCrossoverBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.26-op651-local-history-order-build'
        } elseif ($op651MatchedPredecessorCrossoverBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.25-op651-matched-predecessor-build'
        } elseif ($op651FixedTargetCrossoverBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.24-op651-fixed-target-crossover-build'
        } elseif ($op651PrefixAckPollingBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.23-op651-prefix-ack-polling-build'
        } elseif ($op651PrefixCrossoverBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.22-op651-prefix-crossover-build'
        } elseif ($runtimePhasePreservingRotation421ControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.22-transaction-geometry-v3.7-build'
        } elseif ($runtimeStrideRotation420GeometryControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.20.1-transaction-geometry-v3.7-build'
        } elseif ($runtimeStrideRotation420ControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.20-runtime-stride-rotation-build'
        } elseif ($runtimePhaseSweep84117ControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.19-runtime-phase-sweep-build'
        } elseif ($runtimePhaseAddress84116117ControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.18-runtime-phase-address-build'
        } elseif ($runtimeDestinationBaseShift84To87ProfileBuild) {
            'C:/cyd-diviner/s3-psram-copybench-v4.17-runtime-base-shift-build'
        } elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4Control) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control-3.5.0-build'
        } elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControl) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control-4.1.0-build'
        } elseif ($noResetControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control-3.7.0-build'
        } elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryControl) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control-4.0.0-build'
        } elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryStateSnapshotControl) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control-3.9.0-build'
        } elseif ($boundarySelectiveResetControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control-3.8.0-build'
        } elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4Control) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control-3.6.0-build'
        } elseif ($phasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control-2.8.0-build'
        } elseif ($phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-retained-linklists-control-3.0.0-build'
        } elseif ($phasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control-3.3.0-build'
        } elseif ($phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control-3.2.0-build'
        } elseif ($phasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control-3.1.0-build'
        } elseif ($phasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control-2.9.0-build'
        } elseif ($phasecycleGapSource1Rotate8Origin24ReinstallEachControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control-2.7.0-build'
        } elseif ($phasecycleGapSource1Rotate8Origin24ReinstallControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control-2.6.0-build'
        } elseif ($phasecycleGapSource1Rotate8Origin24ControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control-2.5.0-build'
        } elseif ($phasecycleGapSource1Rotate8Origin8ControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control-2.4.0-build'
        } elseif ($phasecycleGapSource1Rotate8Origin4ControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control-2.3.0-build'
        } elseif ($phasecycleGapSource1Rotate8ControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-source1-rotate8-control-2.2.0-build'
        } elseif ($phasecycleGapRotate8ControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-rotate8-control-2.1.0-build'
        } elseif ($phasecycleGapRotate1ControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-rotate1-control-2.0.0-build'
        } elseif ($phasecycleGapControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phasecycle-gap32-control-1.9.0-build'
        } elseif ($alignedDestinationControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-aligned-destination-control-1.6.0-build'
        } elseif ($phase28DestinationControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-phase28-guard-control-1.8.0-build'
        } elseif ($backlogControlBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-backlog-control-1.5.0-build'
        } elseif ($FreezeFrameRxNullExtmemStatusInstrumentation) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-extmem-status-1.4.0-build'
        } elseif ($liveStatusBuild) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-live-status-1.3.0-build'
        } elseif ($FreezeFrameRxNullInstrumentation) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-rx-null-termination-1.2.0-build'
        } elseif ($FreezeFrameInstrumentation) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-aligned-psram-1.1.0-build'
        } elseif ($RawStatusInstrumentation) {
            'C:/cyd-diviner/s3-psram-copybench-gdma-raw-status-build'
        } else {
            'C:/cyd-diviner/s3-psram-copybench-gdma-diag-build'
        }
    }
}
$env:IDF_TOOLS_PATH = $IdfToolsRoot
$env:IDF_COMPONENT_MANAGER = '0'
$generatedSdkconfig = Join-Path $BuildDirectory 'sdkconfig'
if (Test-Path -LiteralPath $generatedSdkconfig) {
    $sdkconfigLines = [System.Collections.Generic.List[string]]::new()
    foreach ($line in [IO.File]::ReadAllLines($generatedSdkconfig)) {
        if ($line -notmatch '^CONFIG_ESP_MAIN_TASK_STACK_SIZE=' -and
            $line -ne '# CONFIG_ESP_MAIN_TASK_STACK_SIZE is not set') {
            $sdkconfigLines.Add($line)
        }
    }
    $sdkconfigLines.Add('CONFIG_ESP_MAIN_TASK_STACK_SIZE=8192')
    [IO.File]::WriteAllLines($generatedSdkconfig, $sdkconfigLines,
                             [Text.UTF8Encoding]::new($false))
}
# The ESP32-S3 target uses Xtensa tools; an uninstalled optional RISC-V debugger
# should not block export of the already installed build toolchain.
$env:IDF_SKIP_TOOLS_CHECK = '1'
$python = Join-Path $IdfToolsRoot 'python_env/idf5.5_py3.12_env/Scripts/python.exe'
$env:Path = (Split-Path -Parent $python) + ';' + $env:Path
. (Join-Path $IdfRoot 'export.ps1')
& $python (Join-Path $IdfRoot 'tools/idf.py') -C $PSScriptRoot -B $BuildDirectory `
    -D IDF_TARGET=esp32s3 -D "SDKCONFIG=$BuildDirectory/sdkconfig" `
    -D "PSRAM_PERF=$(if ($Performance) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH=$(if ($CopyBenchmark) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_DIAG=$(if ($instrumentedBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RAW_STATUS=$(if ($rawStatusBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_FREEZE_FRAME=$(if ($freezeFrameBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_TRANSACTION_GEOMETRY=$(if ($transactionGeometryBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL=$(if ($op651PrefixCrossoverBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_ACK_POLLING_CONTROL=$(if ($op651PrefixAckPollingBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_FIXED_TARGET_CROSSOVER_CONTROL=$(if ($op651FixedTargetCrossoverBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_MATCHED_PREDECESSOR_CROSSOVER_CONTROL=$(if ($op651MatchedPredecessorCrossoverBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL=$(if ($op651LocalHistoryOrderCrossoverBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_HISTORY_WINDOW_RELOCATION_CONTROL=$(if ($op651HistoryWindowRelocationBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL=$(if ($op651HeadPitchWindowBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL=$(if ($Op651RuntimeHistoryWindowCrossoverControl) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_CONTROL=$(if ($op651RuntimeHistoryWindowPreStart1752Build) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_CONTROL=$(if ($op651RuntimeHistoryWindowPostStart1752Build) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_CONTROL=$(if ($op651RuntimeHistoryWindowPreTxRxFifo1752Build) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_CONTROL=$(if ($op651RuntimeHistoryWindowTxStartRxFifo1752Build) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_CONTROL=$(if ($op651RuntimeHistoryWindowTxUnlockRxFifo1752Build) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_CONTROL=$(if ($op651RuntimeHistoryWindowTxReturnRxFifo1752Build) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_CONTROL=$(if ($op651RuntimeHistoryWindowTxPreReturnRxFifo1752Build) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_CONTROL=$(if ($op651RuntimeHistoryWindowTxPreUnlockRxFifo1752Build) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_CONTROL=$(if ($op651RuntimeHistoryWindowTxPreUnlockObserverAb1752Build) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_DESCRIPTOR_OWNERSHIP_1752_CONTROL=$(if ($op651RuntimeHistoryWindowDescriptorOwnership1752Build) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_CONTROL=$(if ($op651RuntimeHistoryWindowStateRegisters1752Build) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_COMPACT_CAPS=$(if ($op651RuntimeHistoryWindowStateRegisters1752CompactCapsBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_SNAPSHOTS=$(if ($op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY=$(if ($op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_VERSION_IDENTITY_CORRECTED=$(if ($op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY=$(if ($op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS=$(if ($op651RuntimeHistoryWindowStateRegisters1752PostResultDescriptorsBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET=$(if ($op651RuntimeHistoryWindowStateRegisters1752PostResultStrictIdleRxResetBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS=$(if ($op651RuntimeHistoryWindowStateRegisters1752PostResultInterruptStatusBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_OBSERVER_AB_1752_CONTROL=$(if ($op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_POINTER_CAPTURE_AB_1752_CONTROL=$(if ($op651RuntimeHistoryWindowStateRegisters1752PostResultRxDonePointerCaptureAbBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_TERMINATION=$(if ($rxNullBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_LIVE_STATUS=$(if ($liveStatusBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_STATUS=$(if ($extmemStatusBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_BACKLOG_CONTROL=$(if ($backlogControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_ALIGNED_DESTINATION_CONTROL=$(if ($alignedDestinationControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASE28_DESTINATION_CONTROL=$(if ($phase28DestinationControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_CONTROL=$(if ($phasecycleGapControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE1_CONTROL=$(if ($phasecycleGapRotate1ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE8_CONTROL=$(if ($phasecycleGapRotate8ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_CONTROL=$(if ($phasecycleGapSource1Rotate8ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN4_CONTROL=$(if ($phasecycleGapSource1Rotate8Origin4ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CONTROL=$(if ($phasecycleGapSource1Rotate8Origin24ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_CONTROL=$(if ($phasecycleGapSource1Rotate8Origin24ReinstallControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_CONTROL=$(if ($phasecycleGapSource1Rotate8Origin24ReinstallEachControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_BACKLOG4_CONTROL=$(if ($phasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_BACKLOG4_CONTROL=$(if ($phasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_BACKLOG4_CONTROL=$(if ($phasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_EACH_BACKLOG4_CONTROL=$(if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4Control) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL=$(if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4Control) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL=$(if ($phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL=$(if ($noResetControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL=$(if ($boundarySelectiveResetControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL=$(if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryStateSnapshotControl -or $boundaryDualResetOrderControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL=$(if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryControl) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL=$(if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControl) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL=$(if ($boundaryDualResetOrderControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL=$(if ($boundaryDualResetExtendedEpochControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_DESTINATION_ROTATE1_CONTROL=$(if ($boundaryDualResetExtendedEpochDestinationRotate1ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE1_CONTROL=$(if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL=$(if ($boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL=$(if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL=$(if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL=$(if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL=$(if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL=$(if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL=$(if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL=$(if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL=$(if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL=$(if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL=$(if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL=$(if ($runtimeDestinationBaseShift84To87ProfileBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL=$(if ($runtimePhaseAddress84116117ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL=$(if ($runtimePhaseSweep84117ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_STRIDE_ROTATION_1084_1085_CONTROL=$(if ($runtimeStrideRotation420ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_PRESERVING_ROTATION_1084_CONTROL=$(if ($runtimePhasePreservingRotation421ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL=$(if ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_RETAIN_LINKLISTS_CHANNELRESET_BACKLOG4_CONTROL=$(if ($phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_BACKLOG4_CONTROL=$(if ($phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL=$(if ($phasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlBuild) { 'ON' } else { 'OFF' })" `
    -D "PSRAM_COPY_BENCH_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN8_CONTROL=$(if ($phasecycleGapSource1Rotate8Origin8ControlBuild) { 'ON' } else { 'OFF' })" build
if ($LASTEXITCODE -ne 0) { throw 'PSRAM probe build failed' }
$config = Get-Content -LiteralPath (Join-Path $BuildDirectory 'sdkconfig')
foreach ($line in @('CONFIG_SPIRAM_MODE_QUAD=y','CONFIG_SPIRAM_SPEED_40M=y',
    'CONFIG_SPIRAM_USE_CAPS_ALLOC=y','CONFIG_ESPTOOLPY_FLASHSIZE_4MB=y',
    'CONFIG_ESP_MAIN_TASK_STACK_SIZE=8192',
    '# CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY is not set')) {
    if ($config -notcontains $line) { throw "Missing required config $line" }
}
$transactionGeometryCompileDefinitionVerified = $false
if ($transactionGeometryBuild) {
    $compileCommandsPath = Join-Path $BuildDirectory 'compile_commands.json'
    if (-not (Test-Path -LiteralPath $compileCommandsPath)) {
        throw 'Transaction-geometry build lacks compile_commands.json'
    }
    $copyBenchmarkSource = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'main/copy_benchmark.c'))
    $compileCommands = Get-Content -Raw -LiteralPath $compileCommandsPath | ConvertFrom-Json
    $copyBenchmarkCompile = @($compileCommands | Where-Object {
        ([string]$_.file) -ieq $copyBenchmarkSource
    } | Select-Object -First 1)
    if ($copyBenchmarkCompile.Count -ne 1 -or
        -not ([string]$copyBenchmarkCompile[0].command).Contains('PSRAM_COPY_BENCH_GDMA_TRANSACTION_GEOMETRY=1')) {
        throw 'Transaction-geometry profile did not compile copy_benchmark.c with its required definition'
    }
    $transactionGeometryCompileDefinitionVerified = $true
}
$op651PrefixCompileDefinitionVerified = $false
if ($op651PrefixCrossoverBuild) {
    $compileCommandsPath = Join-Path $BuildDirectory 'compile_commands.json'
    if (-not (Test-Path -LiteralPath $compileCommandsPath)) {
        throw 'Operation-651 prefix build lacks compile_commands.json'
    }
    $copyBenchmarkSource = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'main/copy_benchmark.c'))
    $compileCommands = Get-Content -Raw -LiteralPath $compileCommandsPath | ConvertFrom-Json
    $copyBenchmarkCompile = @($compileCommands | Where-Object {
        ([string]$_.file) -ieq $copyBenchmarkSource
    } | Select-Object -First 1)
    if ($copyBenchmarkCompile.Count -ne 1 -or
        -not ([string]$copyBenchmarkCompile[0].command).Contains('PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_CONTROL=1')) {
        throw 'Operation-651 prefix profile did not compile copy_benchmark.c with its required definition'
    }
    $op651PrefixCompileDefinitionVerified = $true
}
$op651PrefixAckPollingCompileDefinitionVerified = $false
if ($op651FixedTargetCrossoverBuild) {
    $profile = 's3-quad-psram-copybench-4.24.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op652-target-op651-prefix-crossover-v3.7-control'
    $artifactName = 's3-psram-spool-copybench-4.24.0-op651-fixed-target-crossover-v3.7-control.bin'
    $receiptName = 'copybench-build-receipt-4.24.0-op651-fixed-target-crossover-v3.7-control.json'
}
if ($op651PrefixAckPollingBuild) {
    $compileCommandsPath = Join-Path $BuildDirectory 'compile_commands.json'
    $copyBenchmarkSource = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'main/copy_benchmark.c'))
    $compileCommands = Get-Content -Raw -LiteralPath $compileCommandsPath | ConvertFrom-Json
    $copyBenchmarkCompile = @($compileCommands | Where-Object {
        ([string]$_.file) -ieq $copyBenchmarkSource
    } | Select-Object -First 1)
    if ($copyBenchmarkCompile.Count -ne 1 -or
        -not ([string]$copyBenchmarkCompile[0].command).Contains('PSRAM_COPY_BENCH_GDMA_OP651_PREFIX_CROSSOVER_ACK_POLLING_CONTROL=1')) {
        throw 'Operation-651 acknowledgment-polling profile did not compile copy_benchmark.c with its required definition'
    }
    $op651PrefixAckPollingCompileDefinitionVerified = $true
}
$op651FixedTargetCompileDefinitionVerified = $false
if ($op651FixedTargetCrossoverBuild) {
    $compileCommandsPath = Join-Path $BuildDirectory 'compile_commands.json'
    $copyBenchmarkSource = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'main/copy_benchmark.c'))
    $compileCommands = Get-Content -Raw -LiteralPath $compileCommandsPath | ConvertFrom-Json
    $copyBenchmarkCompile = @($compileCommands | Where-Object {
        ([string]$_.file) -ieq $copyBenchmarkSource
    } | Select-Object -First 1)
    if ($copyBenchmarkCompile.Count -ne 1 -or
        -not ([string]$copyBenchmarkCompile[0].command).Contains('PSRAM_COPY_BENCH_GDMA_OP651_FIXED_TARGET_CROSSOVER_CONTROL=1')) {
        throw 'Operation-651 fixed-target profile did not compile copy_benchmark.c with its required definition'
    }
    $op651FixedTargetCompileDefinitionVerified = $true
}
$op651MatchedPredecessorCompileDefinitionVerified = $false
if ($op651MatchedPredecessorCrossoverBuild) {
    $compileCommandsPath = Join-Path $BuildDirectory 'compile_commands.json'
    $copyBenchmarkSource = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'main/copy_benchmark.c'))
    $compileCommands = Get-Content -Raw -LiteralPath $compileCommandsPath | ConvertFrom-Json
    $copyBenchmarkCompile = @($compileCommands | Where-Object {
        ([string]$_.file) -ieq $copyBenchmarkSource
    } | Select-Object -First 1)
    if ($copyBenchmarkCompile.Count -ne 1 -or
        -not ([string]$copyBenchmarkCompile[0].command).Contains('PSRAM_COPY_BENCH_GDMA_OP651_MATCHED_PREDECESSOR_CROSSOVER_CONTROL=1')) {
        throw 'Operation-651 matched-predecessor profile did not compile copy_benchmark.c with its required definition'
    }
    $op651MatchedPredecessorCompileDefinitionVerified = $true
}
$op651LocalHistoryOrderCompileDefinitionVerified = $false
if ($op651LocalHistoryOrderCrossoverBuild) {
    $compileCommandsPath = Join-Path $BuildDirectory 'compile_commands.json'
    $copyBenchmarkSource = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'main/copy_benchmark.c'))
    $compileCommands = Get-Content -Raw -LiteralPath $compileCommandsPath | ConvertFrom-Json
    $copyBenchmarkCompile = @($compileCommands | Where-Object {
        ([string]$_.file) -ieq $copyBenchmarkSource
    } | Select-Object -First 1)
    if ($copyBenchmarkCompile.Count -ne 1 -or
        -not ([string]$copyBenchmarkCompile[0].command).Contains('PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL=1')) {
        throw 'Operation-651 local-history-order profile did not compile copy_benchmark.c with its required definition'
    }
    $op651LocalHistoryOrderCompileDefinitionVerified = $true
}
$op651HistoryWindowRelocationCompileDefinitionVerified = $false
if ($op651HistoryWindowRelocationSupportBuild) {
    $compileCommandsPath = Join-Path $BuildDirectory 'compile_commands.json'
    $copyBenchmarkSource = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'main/copy_benchmark.c'))
    $compileCommands = Get-Content -Raw -LiteralPath $compileCommandsPath | ConvertFrom-Json
    $copyBenchmarkCompile = @($compileCommands | Where-Object {
        ([string]$_.file) -ieq $copyBenchmarkSource
    } | Select-Object -First 1)
    if ($copyBenchmarkCompile.Count -ne 1 -or
        -not ([string]$copyBenchmarkCompile[0].command).Contains('PSRAM_COPY_BENCH_GDMA_OP651_HISTORY_WINDOW_RELOCATION_CONTROL=1')) {
        throw 'Operation-651 history-window profile did not compile copy_benchmark.c with its required definition'
    }
    $op651HistoryWindowRelocationCompileDefinitionVerified = $true
}
$op651HeadPitchWindowCompileDefinitionVerified = $false
if ($op651HeadPitchWindowBuild) {
    $compileCommandsPath = Join-Path $BuildDirectory 'compile_commands.json'
    $copyBenchmarkSource = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'main/copy_benchmark.c'))
    $compileCommands = Get-Content -Raw -LiteralPath $compileCommandsPath | ConvertFrom-Json
    $copyBenchmarkCompile = @($compileCommands | Where-Object {
        ([string]$_.file) -ieq $copyBenchmarkSource
    } | Select-Object -First 1)
    $compileLine = if ($copyBenchmarkCompile.Count -eq 1) { [string]$copyBenchmarkCompile[0].command } else { '' }
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL=1') -or
        -not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_HISTORY_WINDOW_RELOCATION_CONTROL=1') -or
        -not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL=1')) {
        throw 'Operation-651 v4.28 head pitch-window profile lacks one of its explicit compile definitions'
    }
    $op651HeadPitchWindowCompileDefinitionVerified = $true
}
$op651RuntimeHistoryWindowCrossoverCompileDefinitionVerified = $false
$op651RuntimeHistoryWindowPreStart1752CompileDefinitionVerified = $false
$op651RuntimeHistoryWindowPostStart1752CompileDefinitionVerified = $false
$op651RuntimeHistoryWindowPreTxRxFifo1752CompileDefinitionVerified = $false
$op651RuntimeHistoryWindowTxStartRxFifo1752CompileDefinitionVerified = $false
$op651RuntimeHistoryWindowTxUnlockRxFifo1752CompileDefinitionVerified = $false
$op651RuntimeHistoryWindowTxReturnRxFifo1752CompileDefinitionVerified = $false
$op651RuntimeHistoryWindowTxPreReturnRxFifo1752CompileDefinitionVerified = $false
$op651RuntimeHistoryWindowTxPreUnlockRxFifo1752CompileDefinitionVerified = $false
$op651RuntimeHistoryWindowTxPreUnlockObserverAb1752CompileDefinitionVerified = $false
$op651RuntimeHistoryWindowDescriptorOwnership1752CompileDefinitionVerified = $false
$op651RuntimeHistoryWindowStateRegisters1752CompileDefinitionVerified = $false
if ($op651RuntimeHistoryWindowCrossoverBuild) {
    $compileCommandsPath = Join-Path $BuildDirectory 'compile_commands.json'
    $copyBenchmarkSource = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'main/copy_benchmark.c'))
    $copyBenchmarkCompile = @(Get-Content -LiteralPath $compileCommandsPath -Raw | ConvertFrom-Json |
        Where-Object {
            $_.file -like '*\specimens\s3-psram-probe\main\copy_benchmark.c' -or
            $_.file -like '*/specimens/s3-psram-probe/main/copy_benchmark.c'
        } | Select-Object -First 1)
    $compileLine = if ($copyBenchmarkCompile.Count -eq 1) { [string]$copyBenchmarkCompile[0].command } else { '' }
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_CONTROL=1') -or
        -not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_HISTORY_WINDOW_RELOCATION_CONTROL=1') -or
        -not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_CONTROL=1') -or
        $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_HEAD_PITCH_WINDOW_CONTROL=1')) {
        throw 'Operation-651 v4.29/v4.30 build lacks its runtime-history definition or includes a single-window definition'
    }
    $op651RuntimeHistoryWindowCrossoverCompileDefinitionVerified = $true
}
if ($op651RuntimeHistoryWindowPreStart1752Build) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_CONTROL=1')) {
        throw 'Operation-651 v4.30 build lacks its pre-start-attempt-1752 compile definition'
    }
    $op651RuntimeHistoryWindowPreStart1752CompileDefinitionVerified = $true
}
if ($op651RuntimeHistoryWindowPostStart1752Build) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_CONTROL=1')) {
        throw 'Operation-651 v4.31 build lacks its post-start-attempt-1752 compile definition'
    }
    $op651RuntimeHistoryWindowPostStart1752CompileDefinitionVerified = $true
}
if ($op651RuntimeHistoryWindowPreTxRxFifo1752Build) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_CONTROL=1')) {
        throw 'Operation-651 v4.32 build lacks its pre-TX RX FIFO attempt-1752 compile definition'
    }
    $op651RuntimeHistoryWindowPreTxRxFifo1752CompileDefinitionVerified = $true
}
if ($op651RuntimeHistoryWindowTxStartRxFifo1752Build) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_CONTROL=1')) {
        throw 'Operation-651 v4.33 build lacks its inside-TX-start RX FIFO attempt-1752 compile definition'
    }
    $op651RuntimeHistoryWindowTxStartRxFifo1752CompileDefinitionVerified = $true
}
if ($op651RuntimeHistoryWindowTxUnlockRxFifo1752Build) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_CONTROL=1')) {
        throw 'Operation-651 v4.34 build lacks its post-unlock RX FIFO attempt-1752 compile definition'
    }
    $op651RuntimeHistoryWindowTxUnlockRxFifo1752CompileDefinitionVerified = $true
}
if ($op651RuntimeHistoryWindowTxReturnRxFifo1752Build) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_CONTROL=1')) {
        throw 'Operation-651 v4.35 build lacks its post-return RX FIFO attempt-1752 compile definition'
    }
    $op651RuntimeHistoryWindowTxReturnRxFifo1752CompileDefinitionVerified = $true
}
if ($op651RuntimeHistoryWindowTxPreReturnRxFifo1752Build) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_CONTROL=1')) {
        throw 'Operation-651 v4.36 build lacks its pre-return RX FIFO attempt-1752 compile definition'
    }
    $op651RuntimeHistoryWindowTxPreReturnRxFifo1752CompileDefinitionVerified = $true
}
if ($op651RuntimeHistoryWindowTxPreUnlockRxFifo1752Build) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_CONTROL=1')) {
        throw 'Operation-651 v4.37 build lacks its pre-unlock RX FIFO attempt-1752 compile definition'
    }
    $op651RuntimeHistoryWindowTxPreUnlockRxFifo1752CompileDefinitionVerified = $true
}
if ($op651RuntimeHistoryWindowStateRegisters1752Build) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_CONTROL=1')) {
        throw 'Operation-651 v4.40 build lacks its read-only GDMA state-register compile definition'
    }
    $op651RuntimeHistoryWindowStateRegisters1752CompileDefinitionVerified = $true
}
$op651RuntimeHistoryWindowStateRegisters1752CompactCapsCompileDefinitionVerified = $false
if ($op651RuntimeHistoryWindowStateRegisters1752CompactCapsBuild) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_COMPACT_CAPS=1')) {
        throw 'Operation-651 v4.40.1 build lacks its compact state-register CAPS compile definition'
    }
    $op651RuntimeHistoryWindowStateRegisters1752CompactCapsCompileDefinitionVerified = $true
}
$op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsCompileDefinitionVerified = $false
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsBuild) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_SNAPSHOTS=1')) {
        throw 'Operation-651 v4.40.2 build lacks its post-result GDMA snapshot compile definition'
    }
    $op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsCompileDefinitionVerified = $true
}
$op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayCompileDefinitionVerified = $false
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayBuild) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY=1')) {
        throw 'Operation-651 v4.40.3 build lacks its deadline-safe RTOS tick delay compile definition'
    }
    $op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayCompileDefinitionVerified = $true
}
$op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedCompileDefinitionVerified = $false
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedBuild) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_VERSION_IDENTITY_CORRECTED=1')) {
        throw 'Operation-651 v4.40.3 identity-corrected build lacks its version identity compile definition'
    }
    $op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedCompileDefinitionVerified = $true
}
$op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyCompileDefinitionVerified = $false
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyBuild) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY=1')) {
        throw 'Operation-651 v4.40.4 build lacks its state-only post-result UART compile definition'
    }
    $op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyCompileDefinitionVerified = $true
}
$op651RuntimeHistoryWindowStateRegisters1752PostResultDescriptorsCompileDefinitionVerified = $false
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultDescriptorsBuild) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS=1')) {
        throw 'Operation-651 v4.41.0 build lacks its delayed descriptor-snapshot compile definition'
    }
    $op651RuntimeHistoryWindowStateRegisters1752PostResultDescriptorsCompileDefinitionVerified = $true
}
$op651RuntimeHistoryWindowStateRegisters1752PostResultStrictIdleRxResetCompileDefinitionVerified = $false
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultStrictIdleRxResetBuild) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET=1')) {
        throw 'Operation-651 v4.42.0 build lacks its strict-idle RX-reset compile definition'
    }
    $op651RuntimeHistoryWindowStateRegisters1752PostResultStrictIdleRxResetCompileDefinitionVerified = $true
}
$op651RuntimeHistoryWindowStateRegisters1752PostResultInterruptStatusCompileDefinitionVerified = $false
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultInterruptStatusBuild) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS=1')) {
        throw 'Operation-651 v4.43.0 build lacks its post-result interrupt-status compile definition'
    }
    $op651RuntimeHistoryWindowStateRegisters1752PostResultInterruptStatusCompileDefinitionVerified = $true
}
$op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbCompileDefinitionVerified = $false
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbBuild) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_OBSERVER_AB_1752_CONTROL=1')) {
        throw 'Operation-651 v4.44 build lacks its RX_DONE observer A/B compile definition'
    }
    $op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbCompileDefinitionVerified = $true
}
$op651RuntimeHistoryWindowStateRegisters1752PostResultRxDonePointerCaptureAbCompileDefinitionVerified = $false
if ($op651RuntimeHistoryWindowStateRegisters1752PostResultRxDonePointerCaptureAbBuild) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_RX_DONE_POINTER_CAPTURE_AB_1752_CONTROL=1')) {
        throw 'Operation-651 v4.45 build lacks its RX_DONE pointer-capture A/B compile definition'
    }
    $op651RuntimeHistoryWindowStateRegisters1752PostResultRxDonePointerCaptureAbCompileDefinitionVerified = $true
}
if ($op651RuntimeHistoryWindowDescriptorOwnership1752Build) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_DESCRIPTOR_OWNERSHIP_1752_CONTROL=1')) {
        throw 'Operation-651 v4.39 build lacks its descriptor ownership snapshot compile definition'
    }
    $op651RuntimeHistoryWindowDescriptorOwnership1752CompileDefinitionVerified = $true
}
if ($op651RuntimeHistoryWindowTxPreUnlockObserverAb1752Build) {
    if (-not $compileLine.Contains('PSRAM_COPY_BENCH_GDMA_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_CONTROL=1')) {
        throw 'Operation-651 v4.38 build lacks its idle-selectable observer A/B compile definition'
    }
    $op651RuntimeHistoryWindowTxPreUnlockObserverAb1752CompileDefinitionVerified = $true
}
$artifactDir = Join-Path $PSScriptRoot 'artifacts'
New-Item -ItemType Directory -Force -Path $artifactDir | Out-Null
$app = Join-Path $BuildDirectory 's3_psram_probe.bin'
$probeSource = if ($CopyBenchmark) { 'copy_benchmark.c' } elseif ($Performance) { 'performance.c' } else { 'probe.c' }
$profile = if ($noResetControlBuild) { 's3-quad-psram-copybench-3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control' } elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4Control) { 's3-quad-psram-copybench-3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control' } elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4Control) { 's3-quad-psram-copybench-3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control' } elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4Control) { 's3-quad-psram-copybench-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control' } elseif ($phasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlBuild) { 's3-quad-psram-copybench-3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control' } elseif ($phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild) { 's3-quad-psram-copybench-3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control' } elseif ($instrumentedBuild) { $diagManifest.profile } elseif ($CopyBenchmark) { 's3-quad-psram-copybench-0.7.0' } elseif ($Performance) { 's3-quad-psram-perf-0.1.0' } else { 's3-quad-psram-probe-0.1.0' }
$profile = if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryControl) { 's3-quad-psram-copybench-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control' } else { $profile }
$profile = if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControl) { 's3-quad-psram-copybench-4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control' } else { $profile }
$artifactName = if ($noResetControlBuild) { 's3-psram-spool-copybench-3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control.bin' } elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4Control) { 's3-psram-spool-copybench-3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control.bin' } elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4Control) { 's3-psram-spool-copybench-3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control.bin' } elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4Control) { 's3-psram-spool-copybench-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control.bin' } elseif ($phasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlBuild) { 's3-psram-spool-copybench-3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control.bin' } elseif ($phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild) { 's3-psram-spool-copybench-3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control.bin' } elseif ($instrumentedBuild) { $diagManifest.artifact } elseif ($CopyBenchmark) { 's3-psram-spool-copybench-0.7.0.bin' } elseif ($Performance) { 's3-psram-quad-perf-0.1.0.bin' } else { 's3-psram-quad-probe-0.1.0.bin' }
$artifactName = if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryControl) { 's3-psram-spool-copybench-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control.bin' } else { $artifactName }
$artifactName = if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControl) { 's3-psram-spool-copybench-4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control.bin' } else { $artifactName }
$receiptName = if ($noResetControlBuild) { 'copybench-build-receipt-3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control.json' } elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4Control) { 'copybench-build-receipt-3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control.json' } elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4Control) { 'copybench-build-receipt-3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control.json' } elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4Control) { 'copybench-build-receipt-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control.json' } elseif ($phasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlBuild) { 'copybench-build-receipt-3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control.json' } elseif ($phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild) { 'copybench-build-receipt-3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control.json' } elseif ($instrumentedBuild) { $diagManifest.receipt } elseif ($CopyBenchmark) { 'copybench-build-receipt-0.7.0.json' } elseif ($Performance) { 'performance-build-receipt.json' } else { 'build-receipt.json' }
$receiptName = if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryControl) { 'copybench-build-receipt-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control.json' } else { $receiptName }
$receiptName = if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControl) { 'copybench-build-receipt-4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control.json' } else { $receiptName }
if ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControl) {
    $profile = 's3-quad-psram-copybench-4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control'
    $artifactName = 's3-psram-spool-copybench-4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control.bin'
    $receiptName = 'copybench-build-receipt-4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control.json'
} elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryControl) {
    $profile = 's3-quad-psram-copybench-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control'
    $artifactName = 's3-psram-spool-copybench-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control.bin'
    $receiptName = 'copybench-build-receipt-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control.json'
} elseif ($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryStateSnapshotControl) {
    $profile = 's3-quad-psram-copybench-3.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control'
    $artifactName = 's3-psram-spool-copybench-3.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control.bin'
    $receiptName = 'copybench-build-receipt-3.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control.json'
} elseif ($boundarySelectiveResetControlBuild) {
    $profile = 's3-quad-psram-copybench-3.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control'
    $artifactName = 's3-psram-spool-copybench-3.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control.bin'
    $receiptName = 'copybench-build-receipt-3.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control.json'
}
if ($boundaryDualResetOrderControlBuild) {
    if ($boundaryDualResetExtendedEpochControlBuild) {
        if ($runtimePhaseSweep84117ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.19.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control'
            $artifactName = 's3-psram-spool-copybench-4.19.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control.bin'
            $receiptName = 'copybench-build-receipt-4.19.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control.json'
        } elseif ($runtimePhaseAddress84116117ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.18.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control'
            $artifactName = 's3-psram-spool-copybench-4.18.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control.bin'
            $receiptName = 'copybench-build-receipt-4.18.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control.json'
        } elseif ($runtimeDestinationBaseShift84To87ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.17.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control'
            $artifactName = 's3-psram-spool-copybench-4.17.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control.bin'
            $receiptName = 'copybench-build-receipt-4.17.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.16.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control'
            $artifactName = 's3-psram-spool-copybench-4.16.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control.bin'
            $receiptName = 'copybench-build-receipt-4.16.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.15.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control'
            $artifactName = 's3-psram-spool-copybench-4.15.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control.bin'
            $receiptName = 'copybench-build-receipt-4.15.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.14.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control'
            $artifactName = 's3-psram-spool-copybench-4.14.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control.bin'
            $receiptName = 'copybench-build-receipt-4.14.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.13.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control'
            $artifactName = 's3-psram-spool-copybench-4.13.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control.bin'
            $receiptName = 'copybench-build-receipt-4.13.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.12.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control'
            $artifactName = 's3-psram-spool-copybench-4.12.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control.bin'
            $receiptName = 'copybench-build-receipt-4.12.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.11.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control'
            $artifactName = 's3-psram-spool-copybench-4.11.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control.bin'
            $receiptName = 'copybench-build-receipt-4.11.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.10.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control'
            $artifactName = 's3-psram-spool-copybench-4.10.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control.bin'
            $receiptName = 'copybench-build-receipt-4.10.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control'
            $artifactName = 's3-psram-spool-copybench-4.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control.bin'
            $receiptName = 'copybench-build-receipt-4.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control'
            $artifactName = 's3-psram-spool-copybench-4.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control.bin'
            $receiptName = 'copybench-build-receipt-4.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control'
            $artifactName = 's3-psram-spool-copybench-4.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control.bin'
            $receiptName = 'copybench-build-receipt-4.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control'
            $artifactName = 's3-psram-spool-copybench-4.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control.bin'
            $receiptName = 'copybench-build-receipt-4.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control'
            $artifactName = 's3-psram-spool-copybench-4.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control.bin'
            $receiptName = 'copybench-build-receipt-4.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control.json'
        } elseif ($boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.4.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control'
            $artifactName = 's3-psram-spool-copybench-4.4.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control.bin'
            $receiptName = 'copybench-build-receipt-4.4.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control.json'
        } elseif ($boundaryDualResetExtendedEpochDestinationRotate1ControlBuild) {
            $profile = 's3-quad-psram-copybench-4.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control'
            $artifactName = 's3-psram-spool-copybench-4.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control.bin'
            $receiptName = 'copybench-build-receipt-4.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control.json'
        } else {
            $profile = 's3-quad-psram-copybench-4.3.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control'
            $artifactName = 's3-psram-spool-copybench-4.3.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control.bin'
            $receiptName = 'copybench-build-receipt-4.3.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control.json'
        }
    } else {
        $profile = 's3-quad-psram-copybench-4.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control'
        $artifactName = 's3-psram-spool-copybench-4.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control.bin'
        $receiptName = 'copybench-build-receipt-4.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control.json'
    }
}
if ($runtimePhasePreservingRotation421ControlBuild) {
    $profile = 's3-quad-psram-copybench-4.21.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control'
    $artifactName = 's3-psram-spool-copybench-4.21.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control-transaction-geometry-v3.7-verified.bin'
    $receiptName = 'copybench-build-receipt-4.21.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control-transaction-geometry-v3.7-verified.json'
} elseif ($runtimeStrideRotation420GeometryControlBuild) {
    $profile = 's3-quad-psram-copybench-4.20.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-transaction-geometry-v3.7-control'
    $artifactName = 's3-psram-spool-copybench-4.20.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-transaction-geometry-v3.7-control.bin'
    $receiptName = 'copybench-build-receipt-4.20.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-transaction-geometry-v3.7-control.json'
} elseif ($runtimeStrideRotation420ControlBuild) {
    $profile = 's3-quad-psram-copybench-4.20.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-control'
    $artifactName = 's3-psram-spool-copybench-4.20.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-control.bin'
    $receiptName = 'copybench-build-receipt-4.20.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-control.json'
}
if ($op651FixedTargetCrossoverBuild) {
    $profile = 's3-quad-psram-copybench-4.24.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op652-target-op651-prefix-crossover-v3.7-control'
    $artifactName = 's3-psram-spool-copybench-4.24.0-op651-fixed-target-crossover-v3.7-control.bin'
    $receiptName = 'copybench-build-receipt-4.24.0-op651-fixed-target-crossover-v3.7-control.json'
} elseif ($op651PrefixAckPollingBuild) {
    $profile = 's3-quad-psram-copybench-4.23.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-op651-prefix-crossover-ack-polling-v3.7-control'
    $artifactName = 's3-psram-spool-copybench-4.23.0-op651-prefix-crossover-ack-polling-v3.7-control.bin'
    $receiptName = 'copybench-build-receipt-4.23.0-op651-prefix-crossover-ack-polling-v3.7-control.json'
} elseif ($op651PrefixCrossoverBuild) {
    $profile = 's3-quad-psram-copybench-4.22.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-op651-prefix-crossover-transaction-geometry-v3.7-control'
    $artifactName = 's3-psram-spool-copybench-4.22.0-op651-prefix-crossover-transaction-geometry-v3.7-control.bin'
    $receiptName = 'copybench-build-receipt-4.22.0-op651-prefix-crossover-transaction-geometry-v3.7-control.json'
}
if ($op651MatchedPredecessorCrossoverBuild) {
    $profile = 's3-quad-psram-copybench-4.25.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op651-op652-matched-predecessor-crossover-v3.7-control'
    $artifactName = 's3-psram-spool-copybench-4.25.0-op651-matched-predecessor-crossover-v3.7-control.bin'
    $receiptName = 'copybench-build-receipt-4.25.0-op651-matched-predecessor-crossover-v3.7-control.json'
}
if ($op651LocalHistoryOrderCrossoverBuild) {
    $profile = 's3-quad-psram-copybench-4.26.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-local-history-order-crossover-v3.7-control'
    $artifactName = 's3-psram-spool-copybench-4.26.0-op651-local-history-order-crossover-v3.7-control.bin'
    $receiptName = 'copybench-build-receipt-4.26.0-op651-local-history-order-crossover-v3.7-control.json'
}
if ($op651HistoryWindowRelocationBuild) {
    $profile = 's3-quad-psram-copybench-4.27.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-history-window-relocation-v3.7-control'
    $artifactName = 's3-psram-spool-copybench-4.27.0-op651-history-window-relocation-v3.7-control.bin'
    $receiptName = 'copybench-build-receipt-4.27.0-op651-history-window-relocation-v3.7-control.json'
}
if ($op651HeadPitchWindowBuild) {
    $profile = 's3-quad-psram-copybench-4.28.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-head-pitch-window-v3.7-control'
    $artifactName = 's3-psram-spool-copybench-4.28.0-op651-head-pitch-window-v3.7-control.bin'
    $receiptName = 'copybench-build-receipt-4.28.0-op651-head-pitch-window-v3.7-control.json'
}
if ($op651RuntimeHistoryWindowCrossoverBuild) {
    if ($op651RuntimeHistoryWindowStateRegisters1752PostResultRxDonePointerCaptureAbBuild) {
        $profile = 's3-quad-psram-copybench-4.45.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-pointer-capture-ab-1752-v3.20-control'
        $artifactName = 's3-psram-spool-copybench-4.45.0-rx-done-pointer-capture-ab-1752-v3.20-control.bin'
        $receiptName = 'copybench-build-receipt-4.45.0-rx-done-pointer-capture-ab-1752-v3.20-control.json'
    } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbBuild) {
        $profile = 's3-quad-psram-copybench-4.44.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-observer-ab-1752-v3.19-control'
        $artifactName = 's3-psram-spool-copybench-4.44.0-rx-done-observer-ab-1752-v3.19-control.bin'
        $receiptName = 'copybench-build-receipt-4.44.0-rx-done-observer-ab-1752-v3.19-control.json'
    } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultInterruptStatusBuild) {
        $profile = 's3-quad-psram-copybench-4.43.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control'
        $artifactName = 's3-psram-spool-copybench-4.43.0-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control.bin'
        $receiptName = 'copybench-build-receipt-4.43.0-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control.json'
    } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultStrictIdleRxResetBuild) {
        $profile = 's3-quad-psram-copybench-4.42.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-strict-idle-rx-reset-descriptors-v3.18-control'
        $artifactName = 's3-psram-spool-copybench-4.42.0-state-registers-1752-post-result-strict-idle-rx-reset-descriptors-v3.18-control.bin'
        $receiptName = 'copybench-build-receipt-4.42.0-state-registers-1752-post-result-strict-idle-rx-reset-descriptors-v3.18-control.json'
    } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultDescriptorsBuild) {
        $profile = 's3-quad-psram-copybench-4.41.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control'
        $artifactName = 's3-psram-spool-copybench-4.41.0-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control.bin'
        $receiptName = 'copybench-build-receipt-4.41.0-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control.json'
    } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyBuild) {
        $profile = 's3-quad-psram-copybench-4.40.4-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control'
        $artifactName = 's3-psram-spool-copybench-4.40.4-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control.bin'
        $receiptName = 'copybench-build-receipt-4.40.4-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control.json'
    } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedBuild) {
        $profile = 's3-quad-psram-copybench-4.40.3-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-v3.18-control'
        $artifactName = 's3-psram-spool-copybench-4.40.3-state-registers-1752-post-result-ceil-delay-identity-corrected-v3.18-control.bin'
        $receiptName = 'copybench-build-receipt-4.40.3-state-registers-1752-post-result-ceil-delay-identity-corrected-v3.18-control.json'
    } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayBuild) {
        $profile = 's3-quad-psram-copybench-4.40.3-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-v3.18-control'
        $artifactName = 's3-psram-spool-copybench-4.40.3-state-registers-1752-post-result-ceil-delay-v3.18-control.bin'
        $receiptName = 'copybench-build-receipt-4.40.3-state-registers-1752-post-result-ceil-delay-v3.18-control.json'
    } elseif ($op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsBuild) {
        $profile = 's3-quad-psram-copybench-4.40.2-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-v3.18-control'
        $artifactName = 's3-psram-spool-copybench-4.40.2-state-registers-1752-post-result-v3.18-control.bin'
        $receiptName = 'copybench-build-receipt-4.40.2-state-registers-1752-post-result-v3.18-control.json'
    } elseif ($op651RuntimeHistoryWindowStateRegisters1752CompactCapsBuild) {
        $profile = 's3-quad-psram-copybench-4.40.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-compact-caps-v3.18-control'
        $artifactName = 's3-psram-spool-copybench-4.40.1-state-registers-1752-compact-caps-v3.18-control.bin'
        $receiptName = 'copybench-build-receipt-4.40.1-state-registers-1752-compact-caps-v3.18-control.json'
    } elseif ($op651RuntimeHistoryWindowStateRegisters1752Build) {
        $profile = 's3-quad-psram-copybench-4.40.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-capture-v3.18-control'
        $artifactName = 's3-psram-spool-copybench-4.40.0-state-registers-1752-v3.18-control.bin'
        $receiptName = 'copybench-build-receipt-4.40.0-state-registers-1752-v3.18-control.json'
    } elseif ($op651RuntimeHistoryWindowDescriptorOwnership1752Build) {
        $profile = 's3-quad-psram-copybench-4.39.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-descriptor-ownership-1752-capture-v3.17-control'
        $artifactName = 's3-psram-spool-copybench-4.39.0-descriptor-ownership-1752-v3.17-control.bin'
        $receiptName = 'copybench-build-receipt-4.39.0-descriptor-ownership-1752-v3.17-control.json'
    } elseif ($op651RuntimeHistoryWindowTxPreUnlockObserverAb1752Build) {
        $profile = 's3-quad-psram-copybench-4.38.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-observer-ab-1752-capture-v3.16-control'
        $artifactName = 's3-psram-spool-copybench-4.38.0-op651-tx-pre-unlock-observer-ab-1752-v3.16-control.bin'
        $receiptName = 'copybench-build-receipt-4.38.0-op651-tx-pre-unlock-observer-ab-1752-v3.16-control.json'
    } elseif ($op651RuntimeHistoryWindowTxPreUnlockRxFifo1752Build) {
        $profile = 's3-quad-psram-copybench-4.37.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control'
        $artifactName = 's3-psram-spool-copybench-4.37.0-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control.bin'
        $receiptName = 'copybench-build-receipt-4.37.0-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control.json'
    } elseif ($op651RuntimeHistoryWindowTxPreReturnRxFifo1752Build) {
        $profile = 's3-quad-psram-copybench-4.36.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control'
        $artifactName = 's3-psram-spool-copybench-4.36.0-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control.bin'
        $receiptName = 'copybench-build-receipt-4.36.0-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control.json'
    } elseif ($op651RuntimeHistoryWindowTxReturnRxFifo1752Build) {
        $profile = 's3-quad-psram-copybench-4.35.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control'
        $artifactName = 's3-psram-spool-copybench-4.35.0-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control.bin'
        $receiptName = 'copybench-build-receipt-4.35.0-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control.json'
    } elseif ($op651RuntimeHistoryWindowTxUnlockRxFifo1752Build) {
        $profile = 's3-quad-psram-copybench-4.34.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control'
        $artifactName = 's3-psram-spool-copybench-4.34.0-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control.bin'
        $receiptName = 'copybench-build-receipt-4.34.0-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control.json'
    } elseif ($op651RuntimeHistoryWindowTxStartRxFifo1752Build) {
        $profile = 's3-quad-psram-copybench-4.33.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control'
        $artifactName = 's3-psram-spool-copybench-4.33.0-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control.bin'
        $receiptName = 'copybench-build-receipt-4.33.0-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control.json'
    } elseif ($op651RuntimeHistoryWindowPreTxRxFifo1752Build) {
        $profile = 's3-quad-psram-copybench-4.32.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control'
        $artifactName = 's3-psram-spool-copybench-4.32.0-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control.bin'
        $receiptName = 'copybench-build-receipt-4.32.0-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control.json'
    } elseif ($op651RuntimeHistoryWindowPostStart1752Build) {
        $profile = 's3-quad-psram-copybench-4.31.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-poststart-1752-capture-v3.9-control'
        $artifactName = 's3-psram-spool-copybench-4.31.0-op651-runtime-history-window-poststart-1752-capture-v3.9-control.bin'
        $receiptName = 'copybench-build-receipt-4.31.0-op651-runtime-history-window-poststart-1752-capture-v3.9-control.json'
    } elseif ($op651RuntimeHistoryWindowPreStart1752Build) {
        $profile = 's3-quad-psram-copybench-4.30.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-prestart-1752-capture-v3.8-control'
        $artifactName = 's3-psram-spool-copybench-4.30.0-op651-runtime-history-window-prestart-1752-capture-v3.8-control.bin'
        $receiptName = 'copybench-build-receipt-4.30.0-op651-runtime-history-window-prestart-1752-capture-v3.8-control.json'
    } else {
        $profile = 's3-quad-psram-copybench-4.29.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-crossover-v3.7-control'
        $artifactName = 's3-psram-spool-copybench-4.29.0-op651-runtime-history-window-crossover-v3.7-control.bin'
        $receiptName = 'copybench-build-receipt-4.29.0-op651-runtime-history-window-crossover-v3.7-control.json'
    }
}
$sourceHashes = [ordered]@{
    'CMakeLists.txt' = (Get-FileHash -Algorithm SHA256 (Join-Path $PSScriptRoot 'CMakeLists.txt')).Hash
    'main/CMakeLists.txt' = (Get-FileHash -Algorithm SHA256 (Join-Path $PSScriptRoot 'main/CMakeLists.txt')).Hash
    'sdkconfig.defaults' = (Get-FileHash -Algorithm SHA256 (Join-Path $PSScriptRoot 'sdkconfig.defaults')).Hash
}
$sourceHashes["main/$probeSource"] = (Get-FileHash -Algorithm SHA256 (Join-Path $PSScriptRoot "main/$probeSource")).Hash
Copy-Item -LiteralPath $app -Destination (Join-Path $artifactDir $artifactName) -Force
$record = [ordered]@{
    schema = 's3-psram-probe-build/1'; idf_commit = $revision
    artifact = $artifactName; bytes = (Get-Item $app).Length
    sha256 = (Get-FileHash -Algorithm SHA256 $app).Hash
    sdkconfig_sha256 = (Get-FileHash -Algorithm SHA256 (Join-Path $BuildDirectory 'sdkconfig')).Hash
    target = 'esp32s3'; flash_size = '4MB'; app_offset = '0x10000'
    psram_mode = 'quad'; psram_clock_mhz = 40; radio_initialization = 'absent'
    idf_submodule_check_skipped = ($env:IDF_SKIP_CHECK_SUBMODULES -eq '1')
    profile = $profile; driver_instrumentation = [bool]$instrumentedBuild
    raw_status_instrumentation = [bool]$rawStatusBuild
    freeze_frame_instrumentation = [bool]$freezeFrameBuild
    rx_null_termination_instrumentation = [bool]$rxNullBuild
    rx_null_live_status_instrumentation = [bool]$liveStatusBuild
    rx_null_extmem_status_instrumentation = [bool]$extmemStatusBuild
    rx_null_extmem_backlog_control_instrumentation = [bool]$backlogControlBuild
    rx_null_extmem_aligned_destination_control_instrumentation = [bool]$alignedDestinationControlBuild
    rx_null_extmem_phase28_destination_control_instrumentation = [bool]$phase28DestinationControlBuild
    rx_null_extmem_phasecycle_gap_control_instrumentation = [bool]$phasecycleGapControlBuild
    rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation = [bool]$phasecycleGapRotate1ControlBuild
    rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation = [bool]$phasecycleGapRotate8ControlBuild
    rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation = [bool]$phasecycleGapSource1Rotate8ControlBuild
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation = [bool]$phasecycleGapSource1Rotate8Origin4ControlBuild
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation = [bool]$phasecycleGapSource1Rotate8Origin24ReinstallControlBuild
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation = [bool]$phasecycleGapSource1Rotate8Origin24ReinstallEachControlBuild
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation = [bool]$phasecycleGapSource1Rotate8Origin24ReinstallBacklog4ControlBuild
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation = [bool]$phasecycleGapSource1Rotate8Origin24ChannelResetBacklog4ControlBuild
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation = [bool]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetEachBacklog4Control
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation = [bool]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24ChannelResetIntervalBacklog4Control
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation = [bool]$phasecycleGapSource1Rotate8Origin24SelectiveChannelResetBacklog4ControlBuild
    boundary_selective_reset_control_instrumentation = [bool]$boundarySelectiveResetControlBuild
    boundary_state_snapshot_control_instrumentation = [bool]($FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryStateSnapshotControl -or $boundaryDualResetOrderControlBuild)
    post_reset_internal_canary_control_instrumentation = [bool]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryControl
    boundary_internal_canary_no_reset_control_instrumentation = [bool]$FreezeFrameRxNullExtmemPhasecycleGapSource1Rotate8Origin24BoundaryInternalCanaryNoResetControl
    boundary_dual_reset_order_control_instrumentation = [bool]$boundaryDualResetOrderControlBuild
    boundary_dual_reset_extended_epoch_control_instrumentation = [bool]$boundaryDualResetExtendedEpochControlBuild
    boundary_dual_reset_extended_epoch_destination_rotate1_control_instrumentation = [bool]$boundaryDualResetExtendedEpochDestinationRotate1ControlBuild
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate1_control_instrumentation = [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate1ControlBuild
    boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation = [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationBaseShift32ControlBuild
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation = [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate2BaseShift32ControlBuild
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation = [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift32ControlBuild
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation = [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift36ControlBuild
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation = [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift40ControlBuild
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation = [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift44ControlBuild
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation = [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift48ControlBuild
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation = [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift52ControlBuild
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation = [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift84ControlBuild
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation = [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift85ControlBuild
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation = [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift86ControlBuild
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation = [bool]$boundaryDualResetExtendedEpochPostCanaryDestinationRotate3BaseShift87ControlBuild
    runtime_destination_base_shift_84_87_control_instrumentation = [bool]$runtimeDestinationBaseShift84To87ProfileBuild
    runtime_phase_address_discriminator_84_85_116_117_control_instrumentation = [bool]$runtimePhaseAddress84116117ControlBuild
    runtime_phase_sweep_84_117_control_instrumentation = [bool]$runtimePhaseSweep84117ControlBuild
    runtime_stride_rotation_1084_1085_control_instrumentation = [bool]$runtimeStrideRotation420ControlBuild
    runtime_phase_preserving_rotation_1084_control_instrumentation = [bool]$runtimePhasePreservingRotation421ControlBuild
    runtime_stride_rotation_1084_1085_transaction_geometry_control_instrumentation = [bool]$runtimeStrideRotation420GeometryControlBuild
    transaction_geometry_instrumentation = [bool]$transactionGeometryBuild
    transaction_geometry_compile_definition_verified = [bool]$transactionGeometryCompileDefinitionVerified
    op651_prefix_crossover_control_instrumentation = [bool]$op651PrefixCrossoverBuild
    op651_prefix_crossover_compile_definition_verified = [bool]$op651PrefixCompileDefinitionVerified
    op651_prefix_crossover_ack_polling_control_instrumentation = [bool]$op651PrefixAckPollingBuild
    op651_prefix_crossover_ack_polling_compile_definition_verified = [bool]$op651PrefixAckPollingCompileDefinitionVerified
    op651_fixed_target_crossover_control_instrumentation = [bool]$op651FixedTargetCrossoverBuild
    op651_fixed_target_crossover_compile_definition_verified = [bool]$op651FixedTargetCompileDefinitionVerified
    op651_matched_predecessor_crossover_control_instrumentation = [bool]$op651MatchedPredecessorCrossoverBuild
    op651_matched_predecessor_crossover_compile_definition_verified = [bool]$op651MatchedPredecessorCompileDefinitionVerified
    op651_local_history_order_crossover_control_instrumentation = [bool]$op651LocalHistoryOrderCrossoverBuild
    op651_local_history_order_crossover_compile_definition_verified = [bool]$op651LocalHistoryOrderCompileDefinitionVerified
    op651_history_window_relocation_control_instrumentation = [bool]$op651HistoryWindowRelocationSupportBuild
    op651_history_window_relocation_compile_definition_verified = [bool]$op651HistoryWindowRelocationCompileDefinitionVerified
    op651_head_pitch_window_control_instrumentation = [bool]$op651HeadPitchWindowBuild
    op651_head_pitch_window_compile_definition_verified = [bool]$op651HeadPitchWindowCompileDefinitionVerified
    op651_runtime_history_window_crossover_control_instrumentation = [bool]$op651RuntimeHistoryWindowCrossoverBuild
    op651_runtime_history_window_crossover_compile_definition_verified = [bool]$op651RuntimeHistoryWindowCrossoverCompileDefinitionVerified
    op651_runtime_history_window_prestart_1752_control_instrumentation = [bool]$op651RuntimeHistoryWindowPreStart1752Build
    op651_runtime_history_window_prestart_1752_compile_definition_verified = [bool]$op651RuntimeHistoryWindowPreStart1752CompileDefinitionVerified
    op651_runtime_history_window_poststart_1752_control_instrumentation = [bool]$op651RuntimeHistoryWindowPostStart1752Build
    op651_runtime_history_window_poststart_1752_compile_definition_verified = [bool]$op651RuntimeHistoryWindowPostStart1752CompileDefinitionVerified
    op651_runtime_history_window_pre_tx_rx_fifo_1752_control_instrumentation = [bool]$op651RuntimeHistoryWindowPreTxRxFifo1752Build
    op651_runtime_history_window_pre_tx_rx_fifo_1752_compile_definition_verified = [bool]$op651RuntimeHistoryWindowPreTxRxFifo1752CompileDefinitionVerified
    op651_runtime_history_window_tx_start_rx_fifo_1752_control_instrumentation = [bool]$op651RuntimeHistoryWindowTxStartRxFifo1752Build
    op651_runtime_history_window_tx_start_rx_fifo_1752_compile_definition_verified = [bool]$op651RuntimeHistoryWindowTxStartRxFifo1752CompileDefinitionVerified
    op651_runtime_history_window_tx_unlock_rx_fifo_1752_control_instrumentation = [bool]$op651RuntimeHistoryWindowTxUnlockRxFifo1752Build
    op651_runtime_history_window_tx_unlock_rx_fifo_1752_compile_definition_verified = [bool]$op651RuntimeHistoryWindowTxUnlockRxFifo1752CompileDefinitionVerified
    op651_runtime_history_window_tx_return_rx_fifo_1752_control_instrumentation = [bool]$op651RuntimeHistoryWindowTxReturnRxFifo1752Build
    op651_runtime_history_window_tx_return_rx_fifo_1752_compile_definition_verified = [bool]$op651RuntimeHistoryWindowTxReturnRxFifo1752CompileDefinitionVerified
    op651_runtime_history_window_tx_pre_return_rx_fifo_1752_control_instrumentation = [bool]$op651RuntimeHistoryWindowTxPreReturnRxFifo1752Build
    op651_runtime_history_window_tx_pre_return_rx_fifo_1752_compile_definition_verified = [bool]$op651RuntimeHistoryWindowTxPreReturnRxFifo1752CompileDefinitionVerified
    op651_runtime_history_window_tx_pre_unlock_rx_fifo_1752_control_instrumentation = [bool]$op651RuntimeHistoryWindowTxPreUnlockRxFifo1752Build
    op651_runtime_history_window_tx_pre_unlock_rx_fifo_1752_compile_definition_verified = [bool]$op651RuntimeHistoryWindowTxPreUnlockRxFifo1752CompileDefinitionVerified
    op651_runtime_history_window_tx_pre_unlock_observer_ab_1752_control_instrumentation = [bool]$op651RuntimeHistoryWindowTxPreUnlockObserverAb1752Build
    op651_runtime_history_window_tx_pre_unlock_observer_ab_1752_compile_definition_verified = [bool]$op651RuntimeHistoryWindowTxPreUnlockObserverAb1752CompileDefinitionVerified
    op651_runtime_history_window_descriptor_ownership_1752_control_instrumentation = [bool]$op651RuntimeHistoryWindowDescriptorOwnership1752Build
    op651_runtime_history_window_descriptor_ownership_1752_compile_definition_verified = [bool]$op651RuntimeHistoryWindowDescriptorOwnership1752CompileDefinitionVerified
    op651_runtime_history_window_state_registers_1752_control_instrumentation = [bool]$op651RuntimeHistoryWindowStateRegisters1752Build
    op651_runtime_history_window_state_registers_1752_compile_definition_verified = [bool]$op651RuntimeHistoryWindowStateRegisters1752CompileDefinitionVerified
    op651_runtime_history_window_state_registers_1752_compact_caps_control_instrumentation = [bool]$op651RuntimeHistoryWindowStateRegisters1752CompactCapsBuild
    op651_runtime_history_window_state_registers_1752_compact_caps_compile_definition_verified = [bool]$op651RuntimeHistoryWindowStateRegisters1752CompactCapsCompileDefinitionVerified
    op651_runtime_history_window_state_registers_1752_post_result_snapshots_control_instrumentation = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsBuild
    op651_runtime_history_window_state_registers_1752_post_result_snapshots_compile_definition_verified = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultSnapshotsCompileDefinitionVerified
    op651_runtime_history_window_state_registers_1752_post_result_ceil_delay_control_instrumentation = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayBuild
    op651_runtime_history_window_state_registers_1752_post_result_ceil_delay_compile_definition_verified = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultCeilDelayCompileDefinitionVerified
    op651_runtime_history_window_state_registers_1752_post_result_version_identity_corrected_control_instrumentation = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedBuild
    op651_runtime_history_window_state_registers_1752_post_result_version_identity_corrected_compile_definition_verified = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultVersionIdentityCorrectedCompileDefinitionVerified
    op651_runtime_history_window_state_registers_1752_post_result_state_only_control_instrumentation = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyBuild
    op651_runtime_history_window_state_registers_1752_post_result_state_only_compile_definition_verified = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultStateOnlyCompileDefinitionVerified
    op651_runtime_history_window_state_registers_1752_post_result_descriptors_control_instrumentation = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultDescriptorsBuild
    op651_runtime_history_window_state_registers_1752_post_result_descriptors_compile_definition_verified = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultDescriptorsCompileDefinitionVerified
    op651_runtime_history_window_state_registers_1752_post_result_strict_idle_rx_reset_control_instrumentation = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultStrictIdleRxResetBuild
    op651_runtime_history_window_state_registers_1752_post_result_strict_idle_rx_reset_compile_definition_verified = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultStrictIdleRxResetCompileDefinitionVerified
    op651_runtime_history_window_state_registers_1752_post_result_interrupt_status_control_instrumentation = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultInterruptStatusBuild
    op651_runtime_history_window_state_registers_1752_post_result_interrupt_status_compile_definition_verified = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultInterruptStatusCompileDefinitionVerified
    op651_runtime_history_window_state_registers_1752_post_result_rx_done_observer_ab_control_instrumentation = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbBuild
    op651_runtime_history_window_state_registers_1752_post_result_rx_done_observer_ab_compile_definition_verified = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultRxDoneObserverAbCompileDefinitionVerified
    op651_runtime_history_window_state_registers_1752_post_result_rx_done_pointer_capture_ab_control_instrumentation = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultRxDonePointerCaptureAbBuild
    op651_runtime_history_window_state_registers_1752_post_result_rx_done_pointer_capture_ab_compile_definition_verified = [bool]$op651RuntimeHistoryWindowStateRegisters1752PostResultRxDonePointerCaptureAbCompileDefinitionVerified
    no_reset_control_instrumentation = [bool]$noResetControlBuild
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation = [bool]$phasecycleGapSource1Rotate8Origin24RetainLinkListsChannelResetBacklog4ControlBuild
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation = [bool]$phasecycleGapSource1Rotate8Origin24ChannelRecreateBacklog4ControlBuild
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation = [bool]$phasecycleGapSource1Rotate8Origin24ChannelRecreateGroupkeeperBacklog4ControlBuild
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation = [bool]$phasecycleGapSource1Rotate8Origin24ReinstallEachBacklog4ControlBuild
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation = [bool]$phasecycleGapSource1Rotate8Origin24ControlBuild
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation = [bool]$phasecycleGapSource1Rotate8Origin8ControlBuild
    source_files_sha256 = $sourceHashes
}
if ($instrumentedBuild) {
    $record.gdma_instrumentation_variant = $diagnosticVariant
    $record.gdma_instrumentation_base_commit = $diagManifest.base_commit
    $record.gdma_instrumentation_patch_sha256 = $diagManifest.patch_sha256
    $record.gdma_instrumentation_patch_file = $diagManifest.patch_file
    $record.gdma_instrumentation_source_sha256 = $diagManifest.patched_files_sha256_lf_normalized
}
$record | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $artifactDir $receiptName) -Encoding utf8
Write-Output ($record | ConvertTo-Json -Compress)

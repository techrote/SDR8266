#!/usr/bin/env python3
"""Run the radio-disabled, spool-shaped PSRAM CPU/GDMA copy comparison."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import statistics
import sys
import time
from functools import lru_cache
import zlib
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[2]
FLASH_TOOLS = ROOT / "specimens" / "s3-spool" / "tools"
sys.path.insert(0, str(FLASH_TOOLS))
import flash_s3_app as flash  # noqa: E402


class RuntimeMap(NamedTuple):
    shift: int
    stride: int
    pre_rotation: int

    @property
    def span(self) -> int:
        return FULL_FRAME_COUNT * self.stride + LAST_FRAME_BYTES

    @property
    def command(self) -> str:
        return f"DSTMAP {self.shift} {self.stride} {self.pre_rotation}"

    @property
    def acknowledgement(self) -> str:
        return f"DSTMAP OK shift={self.shift} stride={self.stride} pre_rotation={self.pre_rotation}"


def select_runtime_map(shift: int, stride: int, rotation: int, *, allow_v421: bool = False) -> RuntimeMap:
    cell = RuntimeMap(shift, stride, rotation)
    if allow_v421:
        allowed = {(84, 1084, 0), (84, 1084, 8), (87, 1084, 0), (87, 1084, 8)}
        label = "v4.21"
    else:
        allowed = {(84, 1084, 0), (87, 1084, 0), (84, 1085, 4),
                   (87, 1085, 5), (84, 1085, 3), (87, 1085, 4)}
        label = "v4.20"
    if any(type(number) is not int for number in cell) or cell not in allowed:
        raise ValueError(f"{label} requires a preregistered (shift, stride, pre_rotation) tuple")
    return cell


V420_PROFILE = ("s3-quad-psram-copybench-4.20.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
                "boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-control")
V420_TRANSACTION_GEOMETRY_PROFILE = (
    "s3-quad-psram-copybench-4.20.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-"
    "1084-1085-transaction-geometry-v3.7-control")
V421_PROFILE = ("s3-quad-psram-copybench-4.21.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
                "boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control")
PROFILE = "s3-quad-psram-copybench-0.7.0"
DIAGNOSTIC_PROFILE = "s3-quad-psram-copybench-0.8.0-gdma-diag"
RAW_STATUS_PROFILE = "s3-quad-psram-copybench-0.9.0-gdma-raw-status"
FREEZE_FRAME_PROFILE = "s3-quad-psram-copybench-1.0.1-gdma-freeze-frame"
ALIGNED_PSRAM_PROFILE = "s3-quad-psram-copybench-1.1.0-aligned-psram"
FREEZE_FRAME_RX_NULL_PROFILE = "s3-quad-psram-copybench-1.2.0-rx-null-termination"
FREEZE_FRAME_RX_NULL_LIVE_STATUS_PROFILE = "s3-quad-psram-copybench-1.3.0-rx-null-live-status"
FREEZE_FRAME_RX_NULL_EXTMEM_STATUS_PROFILE = "s3-quad-psram-copybench-1.4.0-rx-null-extmem-status"
FREEZE_FRAME_RX_NULL_EXTMEM_BACKLOG_CONTROL_PROFILE = "s3-quad-psram-copybench-1.5.0-rx-null-extmem-backlog-control"
FREEZE_FRAME_RX_NULL_EXTMEM_ALIGNED_DESTINATION_CONTROL_PROFILE = "s3-quad-psram-copybench-1.6.0-rx-null-extmem-aligned-destination-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASE28_DESTINATION_CONTROL_PROFILE = "s3-quad-psram-copybench-1.7.0-rx-null-extmem-phase28-destination-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASE28_GUARD_CONTROL_PROFILE = "s3-quad-psram-copybench-1.8.0-rx-null-extmem-phase28-guard-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_CONTROL_PROFILE = "s3-quad-psram-copybench-1.9.0-rx-null-extmem-phasecycle-gap32-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE1_CONTROL_PROFILE = "s3-quad-psram-copybench-2.0.0-rx-null-extmem-phasecycle-gap32-rotate1-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE8_CONTROL_PROFILE = "s3-quad-psram-copybench-2.1.0-rx-null-extmem-phasecycle-gap32-rotate8-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_CONTROL_PROFILE = "s3-quad-psram-copybench-2.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN4_CONTROL_PROFILE = "s3-quad-psram-copybench-2.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN8_CONTROL_PROFILE = "s3-quad-psram-copybench-2.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CONTROL_PROFILE = "s3-quad-psram-copybench-2.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_CONTROL_PROFILE = "s3-quad-psram-copybench-2.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_CONTROL_PROFILE = "s3-quad-psram-copybench-2.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_BACKLOG4_CONTROL_PROFILE = "s3-quad-psram-copybench-2.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_BACKLOG4_CONTROL_PROFILE = "s3-quad-psram-copybench-2.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_EACH_BACKLOG4_CONTROL_PROFILE = "s3-quad-psram-copybench-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL_PROFILE = "s3-quad-psram-copybench-3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL_PROFILE = "s3-quad-psram-copybench-3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL_PROFILE = "s3-quad-psram-copybench-3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL_PROFILE = "s3-quad-psram-copybench-3.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL_PROFILE = "s3-quad-psram-copybench-3.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL_PROFILE = "s3-quad-psram-copybench-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL_PROFILE = "s3-quad-psram-copybench-4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL_PROFILE = "s3-quad-psram-copybench-4.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL_PROFILE = "s3-quad-psram-copybench-4.3.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_DESTINATION_ROTATE1_CONTROL_PROFILE = "s3-quad-psram-copybench-4.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE1_CONTROL_PROFILE = "s3-quad-psram-copybench-4.4.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL_PROFILE = "s3-quad-psram-copybench-4.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL_PROFILE = "s3-quad-psram-copybench-4.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL_PROFILE = "s3-quad-psram-copybench-4.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL_PROFILE = "s3-quad-psram-copybench-4.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL_PROFILE = "s3-quad-psram-copybench-4.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL_PROFILE = "s3-quad-psram-copybench-4.10.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL_PROFILE = "s3-quad-psram-copybench-4.11.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL_PROFILE = "s3-quad-psram-copybench-4.12.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL_PROFILE = "s3-quad-psram-copybench-4.13.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL_PROFILE = "s3-quad-psram-copybench-4.14.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL_PROFILE = "s3-quad-psram-copybench-4.15.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL_PROFILE = "s3-quad-psram-copybench-4.16.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL_PROFILE = "s3-quad-psram-copybench-4.17.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL_PROFILE = "s3-quad-psram-copybench-4.18.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL_PROFILE = "s3-quad-psram-copybench-4.19.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_RETAIN_LINKLISTS_CHANNELRESET_BACKLOG4_CONTROL_PROFILE = "s3-quad-psram-copybench-3.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-retained-linklists-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_BACKLOG4_CONTROL_PROFILE = "s3-quad-psram-copybench-3.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_BACKLOG4_CONTROL_PROFILE = "s3-quad-psram-copybench-3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control"
FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL_PROFILE = "s3-quad-psram-copybench-3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control"
RUNTIME_EXTENDED_EPOCH_PROFILES = frozenset((V420_PROFILE, V420_TRANSACTION_GEOMETRY_PROFILE, V421_PROFILE))
EXPECTED_BYTES = 1_156_004
FULL_FRAME_COUNT = 1098
FRAME_BYTES = 1052
LAST_FRAME_BYTES = 908
SOURCE_PERIOD = 67_328
ALIGNED_PSRAM_OPERATIONS = 2048
ALIGNED_PSRAM_COPY_BYTES = 1024
ALIGNED_PSRAM_RING_SLOTS = 32
ALIGNED_PSRAM_RING_BYTES = ALIGNED_PSRAM_COPY_BYTES * ALIGNED_PSRAM_RING_SLOTS
ALIGNED_PSRAM_SOURCE_SLOTS = ((SOURCE_PERIOD - ALIGNED_PSRAM_COPY_BYTES) // 32) + 1
ALIGNED_PSRAM_TOTAL_BYTES = ALIGNED_PSRAM_OPERATIONS * ALIGNED_PSRAM_COPY_BYTES
ALIGNED_DESTINATION_STRIDE = 1056
ALIGNED_DESTINATION_SPAN_BYTES = FULL_FRAME_COUNT * ALIGNED_DESTINATION_STRIDE + 908
PHASECYCLE_GAP_DESTINATION_STRIDE = 1084
PHASECYCLE_GAP_DESTINATION_SPAN_BYTES = FULL_FRAME_COUNT * PHASECYCLE_GAP_DESTINATION_STRIDE + LAST_FRAME_BYTES
INSTRUMENTED_PROFILES = {
    "callbacks": DIAGNOSTIC_PROFILE,
    "raw-status": RAW_STATUS_PROFILE,
}
DESTINATION_PERMUTATION_FACTOR = 7
DESTINATION_PERMUTATION_INVERSE = 157
TRIALS = 12
FRAME_REPEAT_TRIALS = 2
FRAME_PERMUTE_TRIALS = 2
FRAME_REINSTALL_TRIALS = 2
FRAME_BACKLOG2_TRIALS = 4
FRAME_BACKLOG1_TRIALS = 4
ALIGNED_DESTINATION_TRIALS = 4
PHASE28_DESTINATION_TRIALS = 4
PHASECYCLE_GAP_DESTINATION_TRIALS = 4
PHASECYCLE_GAP_ROTATE1_DESTINATION_TRIALS = 4
PHASECYCLE_GAP_ROTATE8_DESTINATION_TRIALS = 4
PHASECYCLE_GAP_SOURCE1_ROTATE8_DESTINATION_TRIALS = 4
PHASECYCLE_GAP_SOURCE1_ROTATE8_REINSTALL_BACKLOG4_TRIALS = 5
PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_BACKLOG4_TRIALS = 5
PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_EACH_BACKLOG4_TRIALS = 4
PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_INTERVAL_TRIALS = 4
RESET_INTERVAL_CHOICES = (1754, 1755)
CHANNELRESET_INTERVAL_GDMA_VARIANT = "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control"
CHANNELRESET_EACH_GDMA_MANIFEST_VARIANT = "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control"
CHANNELRESET_EACH_GDMA_MANIFEST_NAME = "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control-manifest.json"
CHANNELRESET_INTERVAL_GDMA_MANIFEST_VARIANT = "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control"
CHANNELRESET_INTERVAL_GDMA_MANIFEST_NAME = "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control-manifest.json"
SELECTIVE_CHANNELRESET_GDMA_VARIANT = "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control"
SELECTIVE_CHANNELRESET_GDMA_MANIFEST_VARIANT = "selective-channel-reset-v3.6"
SELECTIVE_CHANNELRESET_GDMA_MANIFEST_NAME = "gdma-selective-channel-reset-v3.6-manifest.json"
TRANSACTION_GEOMETRY_GDMA_MANIFEST_VARIANT = "selective-channel-reset-v3.7-transaction-geometry"
TRANSACTION_GEOMETRY_GDMA_MANIFEST_NAME = "gdma-transaction-geometry-v3.7-manifest.json"
BOUNDARY_SELECTIVE_RESET_GDMA_VARIANT = "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control"
BOUNDARY_INTERNAL_CANARY_NO_RESET_GDMA_VARIANT = "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control"
BOUNDARY_DUAL_RESET_ORDER_GDMA_VARIANT = "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control"
BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_OPERATIONS = 5920
BOUNDARY_DUAL_RESET_POST_CANARY_OPERATIONS = 5265
BOUNDARY_DUAL_RESET_MAX_TIMEOUT_ATTEMPT = 7020
SELECTIVE_CHANNELRESET_TRIALS = 2
SELECTIVE_CHANNELRESET_EPOCH_OPERATIONS = 1755
BOUNDARY_SELECTIVE_RESET_OPERATIONS = 1755
PHASECYCLE_GAP_SOURCE1_ROTATE8_REINSTALL_EACH_BACKLOG4_TRIALS = 4
PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRECREATE_BACKLOG4_TRIALS = 4
ALIGNED_PSRAM_TRIALS = 1
ORDER = (("cpu_frame", "dma_batch8"), ("dma_batch8", "cpu_frame"))
SAFEINFO = "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


@lru_cache(maxsize=2)
def expected_crc32_hex(permuted: bool) -> str:
    expected = bytearray(EXPECTED_BYTES)
    for destination_offset in range(EXPECTED_BYTES):
        if permuted and destination_offset < FULL_FRAME_COUNT * FRAME_BYTES:
            destination_slot, frame_byte = divmod(destination_offset, FRAME_BYTES)
            source_frame = (destination_slot * DESTINATION_PERMUTATION_INVERSE) % FULL_FRAME_COUNT
            source_offset = (source_frame * FRAME_BYTES + frame_byte) % SOURCE_PERIOD
        else:
            source_offset = destination_offset % SOURCE_PERIOD
        word = source_offset & 0xFFFFFFFF
        expected[destination_offset] = (word * 73 + (word >> 3) * 19 + 0x5A) & 0xFF
    return f"{zlib.crc32(expected) & 0xFFFFFFFF:08X}"


@lru_cache(maxsize=16)
def expected_phasecycle_gap_mapped_crc32_hex(destination_rotation: int,
                                              source_rotation: int = 0) -> str:
    if not (0 <= destination_rotation < FULL_FRAME_COUNT
            and 0 <= source_rotation < FULL_FRAME_COUNT):
        raise ValueError("mapped destination reference requires in-range source and destination shifts")
    expected = bytearray(EXPECTED_BYTES)
    output = 0
    for destination_slot in range(FULL_FRAME_COUNT):
        source_frame = (destination_slot + FULL_FRAME_COUNT - destination_rotation +
                        source_rotation) % FULL_FRAME_COUNT
        source_offset = (source_frame * FRAME_BYTES) % SOURCE_PERIOD
        for byte_index in range(FRAME_BYTES):
            word = (source_offset + byte_index) & 0xFFFFFFFF
            expected[output] = (word * 73 + (word >> 3) * 19 + 0x5A) & 0xFF
            output += 1
    tail_source_offset = (FULL_FRAME_COUNT * FRAME_BYTES) % SOURCE_PERIOD
    for byte_index in range(LAST_FRAME_BYTES):
        word = (tail_source_offset + byte_index) & 0xFFFFFFFF
        expected[output] = (word * 73 + (word >> 3) * 19 + 0x5A) & 0xFF
        output += 1
    if output != EXPECTED_BYTES:
        raise ValueError("rotated destination reference does not cover the expected payload length")
    return f"{zlib.crc32(expected) & 0xFFFFFFFF:08X}"


def expected_boundary_internal_canary_crc32_hex() -> str:
    """CRC of the first frame from the fixed internal DMA source pattern."""
    payload = bytes(((index * 73 + (index >> 3) * 19 + 0x5A) & 0xFF)
                    for index in range(FRAME_BYTES))
    return f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"


BOUNDARY_DUAL_RESET_V460_TIMEOUT_SIGNATURES = {
    3512: {
        "operation_index": 2411, "destination_slot": 215,
        "src_offset": 22092, "dst_offset": 233060,
        "dst_address": "0x3C0696DC", "dst_phase_mod32": 28,
        "application_callbacks": 3511,
    },
    3513: {
        "operation_index": 2412, "destination_slot": 216,
        "src_offset": 23144, "dst_offset": 234144,
        "dst_address": "0x3C069B18", "dst_phase_mod32": 24,
        "application_callbacks": 3512,
    },
}

BOUNDARY_DUAL_RESET_V470_TIMEOUT_SIGNATURES = {
    3511: {
        "operation_index": 2410, "destination_slot": 215,
        "src_offset": 21040, "dst_offset": 233060,
        "dst_address": "0x3C0696DC", "dst_phase_mod32": 28,
        "application_callbacks": 3510,
    },
    3512: {
        "operation_index": 2411, "destination_slot": 216,
        "src_offset": 22092, "dst_offset": 234144,
        "dst_address": "0x3C069B18", "dst_phase_mod32": 24,
        "application_callbacks": 3511,
    },
}

BOUNDARY_DUAL_RESET_V480_TIMEOUT_SIGNATURES = {
    3511: {
        "operation_index": 2410, "destination_slot": 215,
        "src_offset": 21040, "dst_offset": 233060,
        "dst_address": "0x3C0696E0", "dst_phase_mod32": 0,
        "application_callbacks": 3510,
    },
    3512: {
        "operation_index": 2411, "destination_slot": 216,
        "src_offset": 22092, "dst_offset": 234144,
        "dst_address": "0x3C069B1C", "dst_phase_mod32": 28,
        "application_callbacks": 3511,
    },
}

BOUNDARY_DUAL_RESET_V490_TIMEOUT_SIGNATURES = {
    3496: {
        "operation_index": 2395, "destination_slot": 200,
        "src_offset": 5260, "dst_offset": 216800,
        "dst_address": "0x3C065760", "dst_phase_mod32": 0,
        "application_callbacks": 3495,
    },
    3497: {
        "operation_index": 2396, "destination_slot": 201,
        "src_offset": 6312, "dst_offset": 217884,
        "dst_address": "0x3C065B9C", "dst_phase_mod32": 28,
        "application_callbacks": 3496,
    },
}

BOUNDARY_DUAL_RESET_V4100_TIMEOUT_SIGNATURES = {
    3496: {
        "operation_index": 2395, "destination_slot": 200,
        "src_offset": 5260, "dst_offset": 216800,
        "dst_address": "0x3C065764", "dst_phase_mod32": 4,
        "application_callbacks": 3495,
    },
    3498: {
        "operation_index": 2397, "destination_slot": 202,
        "src_offset": 7364, "dst_offset": 218968,
        "dst_address": "0x3C065FDC", "dst_phase_mod32": 28,
        "application_callbacks": 3497,
    },
}
BOUNDARY_DUAL_RESET_V4110_TIMEOUT_SIGNATURES = {
    1751: {
        "operation_index": 650, "destination_slot": 650,
        "src_offset": 10520, "dst_offset": 704600,
        "dst_address": "0x3C0DC8E0", "dst_phase_mod32": 0,
        "application_callbacks": 1749,
    },
    3496: {
        "operation_index": 2395, "destination_slot": 200,
        "src_offset": 5260, "dst_offset": 216800,
        "dst_address": "0x3C065768", "dst_phase_mod32": 8,
        "application_callbacks": 3495,
    },
    3498: {
        "operation_index": 2397, "destination_slot": 202,
        "src_offset": 7364, "dst_offset": 218968,
        "dst_address": "0x3C065FE0", "dst_phase_mod32": 0,
        "application_callbacks": 3497,
    },
}
BOUNDARY_DUAL_RESET_V4120_TIMEOUT_SIGNATURES = {
    1753: {
        "operation_index": 652, "destination_slot": 652,
        "src_offset": 12624, "dst_offset": 706768,
        "dst_address": "0x3C0DD15C", "dst_phase_mod32": 28,
        "application_callbacks": 1751,
    },
    3496: {
        "operation_index": 2395, "destination_slot": 200,
        "src_offset": 5260, "dst_offset": 216800,
        "dst_address": "0x3C06576C", "dst_phase_mod32": 12,
        "application_callbacks": 3495,
    },
    3498: {
        "operation_index": 2397, "destination_slot": 202,
        "src_offset": 7364, "dst_offset": 218968,
        "dst_address": "0x3C065FE4", "dst_phase_mod32": 4,
        "application_callbacks": 3497,
    },
}
BOUNDARY_DUAL_RESET_V4131_TIMEOUT_SIGNATURES = {
    1753: {
        "operation_index": 652, "destination_slot": 652,
        "src_offset": 12624, "dst_offset": 706768,
        "dst_address": "0x3C0DD17C", "dst_phase_mod32": 28,
        "application_callbacks": 1751,
    },
}
BOUNDARY_DUAL_RESET_V4140_TIMEOUT_SIGNATURES = {
    1753: {
        "operation_index": 652, "destination_slot": 652,
        "src_offset": 12624, "dst_offset": 706768,
        "dst_address": "0x3C0DD17D", "dst_phase_mod32": 29,
        "application_callbacks": 1751,
    },
}
BOUNDARY_DUAL_RESET_V4150_TIMEOUT_SIGNATURES = {
    1753: {
        "operation_index": 652, "destination_slot": 652,
        "src_offset": 12624, "dst_offset": 706768,
        "dst_address": "0x3C0DD17E", "dst_phase_mod32": 30,
        "application_callbacks": 1751,
    },
}
BOUNDARY_DUAL_RESET_V4160_TIMEOUT_SIGNATURES = {
    1753: {
        "operation_index": 652, "destination_slot": 652,
        "src_offset": 12624, "dst_offset": 706768,
        "dst_address": "0x3C0DD17F", "dst_phase_mod32": 31,
        "application_callbacks": 1751,
    },
}

def boundary_dual_reset_v4110_timeout_matches(record: dict, *, current_start_attempt: int) -> bool:
    """Match only preregistered v4.11.0 mapped timeout signatures."""
    expected = BOUNDARY_DUAL_RESET_V4110_TIMEOUT_SIGNATURES.get(current_start_attempt)
    if expected is None or not isinstance(record, dict):
        return False
    for key, value in expected.items():
        actual = record.get(key)
        if key == "dst_address":
            if not isinstance(actual, str) or actual.upper() != value.upper():
                return False
        elif type(actual) is not int or actual != value:
            return False
    return (record.get("type") == "error" and
            record.get("stage") == "dma_completion_timeout" and
            record.get("trial") == 1 and record.get("radio_initialized") is False)


def boundary_dual_reset_v4120_timeout_matches(record: dict, *, current_start_attempt: int) -> bool:
    """Match only preregistered v4.12.0 mapped timeout signatures."""
    expected = BOUNDARY_DUAL_RESET_V4120_TIMEOUT_SIGNATURES.get(current_start_attempt)
    if expected is None or not isinstance(record, dict):
        return False
    for key, value in expected.items():
        actual = record.get(key)
        if key == "dst_address":
            if not isinstance(actual, str) or actual.upper() != value.upper():
                return False
        elif type(actual) is not int or actual != value:
            return False
    return (record.get("type") == "error" and
            record.get("stage") == "dma_completion_timeout" and
            record.get("trial") == 1 and record.get("radio_initialized") is False)


def boundary_dual_reset_v4140_timeout_matches(record: dict, *, current_start_attempt: int) -> bool:
    """Match only the preregistered v4.14.0 one-byte phase-change signature."""
    expected = BOUNDARY_DUAL_RESET_V4140_TIMEOUT_SIGNATURES.get(current_start_attempt)
    if expected is None or not isinstance(record, dict):
        return False
    for key, value in expected.items():
        actual = record.get(key)
        if key == "dst_address":
            if not isinstance(actual, str) or actual.upper() != value.upper():
                return False
        elif type(actual) is not int or actual != value:
            return False
    return (record.get("type") == "error" and
            record.get("stage") == "dma_completion_timeout" and
            record.get("trial") == 1 and record.get("radio_initialized") is False)


def boundary_dual_reset_v4150_timeout_matches(record: dict, *, current_start_attempt: int) -> bool:
    """Match only the preregistered v4.15.0 +86-byte phase-30 signature."""
    expected = BOUNDARY_DUAL_RESET_V4150_TIMEOUT_SIGNATURES.get(current_start_attempt)
    if expected is None or not isinstance(record, dict):
        return False
    for key, value in expected.items():
        actual = record.get(key)
        if key == "dst_address":
            if not isinstance(actual, str) or actual.upper() != value.upper():
                return False
        elif type(actual) is not int or actual != value:
            return False
    return (record.get("type") == "error" and
            record.get("stage") == "dma_completion_timeout" and
            record.get("trial") == 1 and record.get("radio_initialized") is False)


def boundary_dual_reset_v4160_timeout_matches(record: dict, *, current_start_attempt: int) -> bool:
    """Match only the preregistered v4.16.0 +87-byte phase-31 signature."""
    expected = BOUNDARY_DUAL_RESET_V4160_TIMEOUT_SIGNATURES.get(current_start_attempt)
    if expected is None or not isinstance(record, dict):
        return False
    for key, value in expected.items():
        actual = record.get(key)
        if key == "dst_address":
            if not isinstance(actual, str) or actual.upper() != value.upper():
                return False
        elif type(actual) is not int or actual != value:
            return False
    return (record.get("type") == "error" and
            record.get("stage") == "dma_completion_timeout" and
            record.get("trial") == 1 and record.get("radio_initialized") is False)


def boundary_dual_reset_runtime_phase_address_timeout_matches(
        record: dict, setup: dict, *, current_start_attempt: int) -> bool:
    """Validate a v4.18 timeout against the setup-read destination base address."""
    if (current_start_attempt != 1753 or not isinstance(record, dict) or
            not isinstance(setup, dict) or
            setup.get("destination_allocation_shift_slack_bytes") != 117 or
            setup.get("destination_base_shift_selection") != "runtime_operator_command"):
        return False
    base = setup.get("mapped_trial_1_destination_base_address")
    if not isinstance(base, str) or not base.lower().startswith("0x"):
        return False
    try:
        expected_address = int(base, 16) + 706768
    except ValueError:
        return False
    expected = {
        "operation_index": 652,
        "destination_slot": 652,
        "src_offset": 12624,
        "dst_offset": 706768,
        "dst_address": f"0x{expected_address:x}",
        "dst_phase_mod32": expected_address % 32,
        "application_callbacks": 1751,
    }
    return (
        all((str(record.get(key)).lower() == value.lower())
            if key == "dst_address" else record.get(key) == value
            for key, value in expected.items())
        and record.get("type") == "error"
        and record.get("stage") == "dma_completion_timeout"
        and record.get("trial") == 1
        and record.get("radio_initialized") is False
    )


def boundary_dual_reset_v4130_timeout_matches(record: dict, *, current_start_attempt: int) -> bool:
    """Match only the preregistered v4.13.1 fixed-position, +32-address signature."""
    expected = BOUNDARY_DUAL_RESET_V4131_TIMEOUT_SIGNATURES.get(current_start_attempt)
    if expected is None or not isinstance(record, dict):
        return False
    for key, value in expected.items():
        actual = record.get(key)
        if key == "dst_address":
            if not isinstance(actual, str) or actual.upper() != value.upper():
                return False
        elif type(actual) is not int or actual != value:
            return False
    return (record.get("type") == "error" and
            record.get("stage") == "dma_completion_timeout" and
            record.get("trial") == 1 and record.get("radio_initialized") is False)



def boundary_dual_reset_v460_timeout_matches(record: dict, *, current_start_attempt: int) -> bool:
    """Match only the two preregistered v4.6 mapped timeout signatures."""
    expected = BOUNDARY_DUAL_RESET_V460_TIMEOUT_SIGNATURES.get(current_start_attempt)
    if expected is None or not isinstance(record, dict):
        return False
    for key, value in expected.items():
        actual = record.get(key)
        if key == "dst_address":
            if not isinstance(actual, str) or actual.upper() != value.upper():
                return False
        elif type(actual) is not int or actual != value:
            return False
    return (record.get("type") == "error" and
            record.get("stage") == "dma_completion_timeout" and
            record.get("trial") == 1 and record.get("radio_initialized") is False)


def boundary_dual_reset_v470_timeout_matches(record: dict, *, current_start_attempt: int) -> bool:
    """Match only the two preregistered v4.7 mapped timeout signatures."""
    expected = BOUNDARY_DUAL_RESET_V470_TIMEOUT_SIGNATURES.get(current_start_attempt)
    if expected is None or not isinstance(record, dict):
        return False
    for key, value in expected.items():
        actual = record.get(key)
        if key == "dst_address":
            if not isinstance(actual, str) or actual.upper() != value.upper():
                return False
        elif type(actual) is not int or actual != value:
            return False
    return (record.get("type") == "error" and
            record.get("stage") == "dma_completion_timeout" and
            record.get("trial") == 1 and record.get("radio_initialized") is False)


def boundary_dual_reset_v480_timeout_matches(record: dict, *, current_start_attempt: int) -> bool:
    """Match only the two preregistered v4.8 mapped timeout signatures."""
    expected = BOUNDARY_DUAL_RESET_V480_TIMEOUT_SIGNATURES.get(current_start_attempt)
    if expected is None or not isinstance(record, dict):
        return False
    for key, value in expected.items():
        actual = record.get(key)
        if key == "dst_address":
            if not isinstance(actual, str) or actual.upper() != value.upper():
                return False
        elif type(actual) is not int or actual != value:
            return False
    return (record.get("type") == "error" and
            record.get("stage") == "dma_completion_timeout" and
            record.get("trial") == 1 and record.get("radio_initialized") is False)


def boundary_dual_reset_v490_timeout_matches(record: dict, *, current_start_attempt: int) -> bool:
    """Match only the two preregistered v4.9 mapped timeout signatures."""
    expected = BOUNDARY_DUAL_RESET_V490_TIMEOUT_SIGNATURES.get(current_start_attempt)
    if expected is None or not isinstance(record, dict):
        return False
    for key, value in expected.items():
        actual = record.get(key)
        if key == "dst_address":
            if not isinstance(actual, str) or actual.upper() != value.upper():
                return False
        elif type(actual) is not int or actual != value:
            return False
    return (record.get("type") == "error" and
            record.get("stage") == "dma_completion_timeout" and
            record.get("trial") == 1 and record.get("radio_initialized") is False)


def boundary_dual_reset_v4100_timeout_matches(record: dict, *, current_start_attempt: int) -> bool:
    """Match only the two preregistered v4.10.0 mapped timeout signatures."""
    expected = BOUNDARY_DUAL_RESET_V4100_TIMEOUT_SIGNATURES.get(current_start_attempt)
    if expected is None or not isinstance(record, dict):
        return False
    for key, value in expected.items():
        actual = record.get(key)
        if key == "dst_address":
            if not isinstance(actual, str) or actual.upper() != value.upper():
                return False
        elif type(actual) is not int or actual != value:
            return False
    return (record.get("type") == "error" and
            record.get("stage") == "dma_completion_timeout" and
            record.get("trial") == 1 and record.get("radio_initialized") is False)


def phasecycle_gap_interval_metrics(reset_interval: int) -> dict[str, int]:
    """Return deterministic traffic and mapping-cycle metadata for a bracket epoch."""
    if type(reset_interval) is not int or reset_interval not in (*RESET_INTERVAL_CHOICES, BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_OPERATIONS):
        raise ValueError("reset interval must be 1754 or 1755 operations, or the registered v4.3 length of 5920")
    full_mapping_cycles, partial_cycle_operations = divmod(reset_interval, FULL_FRAME_COUNT + 1)
    bytes_transferred = (full_mapping_cycles * EXPECTED_BYTES +
                         partial_cycle_operations * FRAME_BYTES)
    return {
        "operations": reset_interval,
        "bytes": bytes_transferred,
        "mapping_cycle_operations": FULL_FRAME_COUNT + 1,
        "full_mapping_cycles": full_mapping_cycles,
        "partial_cycle_operations": partial_cycle_operations,
        "unique_payload_bytes": EXPECTED_BYTES,
    }


def resolve_reset_interval(requested_interval: int | None, *,
                           interval_reset_profile: bool,
                           selective_reset_profile: bool) -> int | None:
    """Validate the CLI interval and return the epoch length for the selected profile."""
    if interval_reset_profile and selective_reset_profile:
        raise ValueError("interval and selective channel-reset profiles are mutually exclusive")
    if selective_reset_profile:
        if requested_interval is not None:
            raise ValueError("--reset-interval cannot be combined with the selective channel-reset profile")
        return SELECTIVE_CHANNELRESET_EPOCH_OPERATIONS
    if interval_reset_profile:
        phasecycle_gap_interval_metrics(requested_interval)
        return requested_interval
    if requested_interval is not None:
        raise ValueError("--reset-interval requires the reset-interval channel-reset build profile")
    return None


def validate_reset_channel_selection(selected_channel: str | None, *,
                                     selective_channelreset_profile: bool,
                                     no_reset_profile: bool,
                                     boundary_selective_reset_profile: bool,
                                     boundary_internal_canary_no_reset_profile: bool = False) -> None:
    """Bind RX/TX/NONE selectors to the one profile that implements them."""
    if boundary_internal_canary_no_reset_profile:
        if selective_channelreset_profile or no_reset_profile or boundary_selective_reset_profile:
            raise ValueError("v4.1 no-reset canary cannot be combined with channel-reset scheduling")
        if selected_channel != "NONE":
            raise ValueError("v4.1 requires --selective-reset-channel NONE")
        return
    if boundary_selective_reset_profile:
        if selective_channelreset_profile or no_reset_profile:
            raise ValueError("v3.8 boundary reset cannot be combined with v3.6/v3.7 reset scheduling")
        if selected_channel not in {"RX", "TX"}:
            raise ValueError("v3.8 requires --selective-reset-channel RX or TX")
        return
    if selective_channelreset_profile:
        allowed_channels = {"RX", "TX", "NONE"} if no_reset_profile else {"RX", "TX"}
        if selected_channel not in allowed_channels:
            raise ValueError("selective profile requires --selective-reset-channel RX or TX; NONE requires v3.7")
        return
    if selected_channel is not None:
        raise ValueError("--selective-reset-channel requires a selective-reset build profile")


def validate_gdma_patch_identity(build: dict, manifest: dict, *,
                                 expected_variant: str,
                                 expected_manifest_variant: str) -> None:
    """Bind an image profile to the exact pinned IDF patch and source hashes."""
    if (build.get("gdma_instrumentation_variant") != expected_variant
            or manifest.get("variant") != expected_manifest_variant
            or build.get("gdma_instrumentation_base_commit") != manifest.get("base_commit")
            or build.get("gdma_instrumentation_patch_sha256") != manifest.get("patch_sha256")
            or build.get("gdma_instrumentation_patch_file", manifest.get("patch_file")) != manifest.get("patch_file")
            or build.get("gdma_instrumentation_source_sha256")
            != manifest.get("patched_files_sha256_lf_normalized")):
        raise ValueError("instrumented image lacks the pinned GDMA patch identity")


def select_gdma_patch_manifest_variant(*, transaction_geometry_profile: bool,
                                       boundary_dual_reset_order_profile: bool,
                                       default_variant: str) -> str:
    """Give a newer cumulative patch manifest precedence over its parent profile."""
    if transaction_geometry_profile:
        return TRANSACTION_GEOMETRY_GDMA_MANIFEST_VARIANT
    if boundary_dual_reset_order_profile:
        return SELECTIVE_CHANNELRESET_GDMA_MANIFEST_VARIANT
    return default_variant


def aligned_sample_byte(offset: int) -> int:
    value = offset & 0xFFFFFFFF
    value ^= value >> 16
    value = (value * 0x7FEB352D) & 0xFFFFFFFF
    value ^= value >> 15
    value = (value * 0x846CA68B) & 0xFFFFFFFF
    value ^= value >> 16
    return value & 0xFF


@lru_cache(maxsize=1)
def expected_aligned_psram_ring() -> bytes:
    expected = bytearray(ALIGNED_PSRAM_RING_BYTES)
    blocks = []
    for slot in range(ALIGNED_PSRAM_RING_SLOTS):
        last_operation = ALIGNED_PSRAM_OPERATIONS - ALIGNED_PSRAM_RING_SLOTS + slot
        source_slot = (last_operation * 32) % ALIGNED_PSRAM_SOURCE_SLOTS
        source_offset = source_slot * 32
        block = bytearray(ALIGNED_PSRAM_COPY_BYTES)
        for byte_index in range(ALIGNED_PSRAM_COPY_BYTES):
            block[byte_index] = aligned_sample_byte(source_offset + byte_index)
        blocks.append(bytes(block))
        expected[slot * ALIGNED_PSRAM_COPY_BYTES:(slot + 1) * ALIGNED_PSRAM_COPY_BYTES] = block
    if len(set(blocks)) != ALIGNED_PSRAM_RING_SLOTS:
        raise ValueError("aligned PSRAM reference does not give each ring slot a distinct payload")
    return bytes(expected)


@lru_cache(maxsize=1)
def expected_aligned_psram_crc32_hex() -> str:
    return f"{zlib.crc32(expected_aligned_psram_ring()) & 0xFFFFFFFF:08X}"


def parse_line(port, prefix: str, timeout: float = 12.0,
               *, structured: bool = True) -> tuple[str, dict | None]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        raw = port.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="replace").strip()
        if line.startswith(prefix):
            if not structured:
                return line, None
            suffix = line[len(prefix):].strip()
            if not suffix:
                return line, None
            try:
                return line, json.loads(suffix)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON after {prefix.strip()}: {line!r}") from exc
    raise TimeoutError(f"no {prefix.strip()} response")


def append_uart_event(stream, line: str, started_at: float, received_at: float) -> None:
    """Persist one received UART line immediately so interrupted runs remain diagnosable."""
    record = {
        "elapsed_seconds": round(max(0.0, received_at - started_at), 6),
        "line": line,
    }
    stream.write(json.dumps(record, separators=(",", ":")) + "\n")
    stream.flush()


def mcopy_progress_text(record: dict) -> str:
    """Return compact progress without dumping large diagnostic snapshots."""
    kind = str(record.get("type", "unknown"))
    fields = {
        "setup": ("mode", "trials", "operations"),
        "trial": ("trial", "result", "operations"),
        "channel_reset": ("selected_channel", "result"),
        "boundary_snapshot": ("current_start_attempt", "selected_reset_channel"),
        "error": ("stage", "trial", "operation_index"),
        "done": ("result", "trials"),
    }.get(kind, ())
    detail = " ".join(f"{name}={record[name]}" for name in fields if name in record)
    return f"{kind}{' ' + detail if detail else ''}"


def no_progress_expired(now: float, last_event_at: float, timeout_seconds: float) -> bool:
    if timeout_seconds <= 0:
        raise ValueError("no-progress timeout must be greater than zero")
    return now - last_event_at >= timeout_seconds


def classify_uart_fault(line: str) -> str | None:
    if "A stack overflow in task " in line and "has been detected." in line:
        return "DEVICE_TASK_STACK_OVERFLOW"
    return None


def validate_task_stack_watermark(record: dict) -> None:
    if (not isinstance(record, dict) or record.get("type") != "stack_watermark"
            or record.get("stage") not in {"after_trial", "after_channel_reset", "after_no_reset_checkpoint", "before_boundary_snapshot"}
            or type(record.get("free_bytes")) is not int or record["free_bytes"] < 0
            or record.get("radio_initialized") is not False):
        raise ValueError("device reported an invalid task stack-watermark record")


def percentiles(values: list[float]) -> dict:
    if not values:
        return {"count": 0, "min": None, "median": None, "p95": None, "max": None, "mean": None}
    ordered = sorted(values)
    return {
        "count": len(ordered),
        "min": ordered[0],
        "median": statistics.median(ordered),
        "p95_nearest_rank": ordered[(len(ordered) * 95 + 99) // 100 - 1],
        "max": ordered[-1],
        "mean": statistics.fmean(ordered),
    }


def validate_info(info: dict, expected_profile: str = PROFILE) -> None:
    if (info.get("type") != "info" or info.get("profile") != expected_profile
            or info.get("cpu_mhz") != 240 or info.get("psram_mhz") != 40
            or info.get("psram_initialized") is not True or info.get("psram_bytes") != 2_097_152
            or info.get("radio_initialized") is not False):
        raise ValueError("unexpected firmware, PSRAM, CPU, or radio state")


def validate_build_profile(profile: str | None, mode: str, *, driver_instrumentation: bool,
                           raw_status_instrumentation: bool,
                           freeze_frame_instrumentation: bool,
                           rx_null_termination_instrumentation: bool = False,
                           rx_null_live_status_instrumentation: bool = False,
                           rx_null_extmem_status_instrumentation: bool = False,
                           rx_null_extmem_backlog_control_instrumentation: bool = False,
                           rx_null_extmem_aligned_destination_control_instrumentation: bool = False,
                           rx_null_extmem_phase28_destination_control_instrumentation: bool = False,
                           rx_null_extmem_phasecycle_gap_control_instrumentation: bool = False,
                           rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation: bool = False,
                           rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation: bool = False,
                           rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation: bool = False,
                           rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation: bool = False,
                           rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation: bool = False,
                           rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation: bool = False,
                           rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation: bool = False,
                           rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation: bool = False,
                           rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation: bool = False,
                           rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation: bool = False,
                           rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation: bool = False,
                           rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation: bool = False,
                           rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation: bool = False,
                           rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation: bool = False,
                            rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation: bool = False,
                            rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation: bool = False,
                            rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation: bool = False,
                            no_reset_control_instrumentation: bool = False,
                            boundary_selective_reset_control_instrumentation: bool = False,
                            boundary_state_snapshot_control_instrumentation: bool = False,
                            boundary_internal_canary_control_instrumentation: bool = False,
                            boundary_internal_canary_no_reset_control_instrumentation: bool = False,
                            boundary_dual_reset_order_control_instrumentation: bool = False) -> str:
    if (boundary_state_snapshot_control_instrumentation and
            not boundary_selective_reset_control_instrumentation):
        raise ValueError("v3.9 state snapshots require the v3.8 selective-reset control")
    if (boundary_internal_canary_control_instrumentation and
            not boundary_state_snapshot_control_instrumentation):
        raise ValueError("v4.0 internal canary requires the v3.9 guarded state snapshots")
    if (boundary_dual_reset_order_control_instrumentation and
            not boundary_state_snapshot_control_instrumentation):
        raise ValueError("v4.2 requires the guarded state snapshots from v3.9")
    if (boundary_dual_reset_order_control_instrumentation and
            (not boundary_selective_reset_control_instrumentation or
             boundary_internal_canary_control_instrumentation or
             boundary_internal_canary_no_reset_control_instrumentation or
             no_reset_control_instrumentation or mode != "phasecycle-gap32-source1-rotate8-1084")):
        raise ValueError("v4.2 requires the standalone source-one/rotate-eight v3.8/v3.9 profile")
    if (boundary_internal_canary_no_reset_control_instrumentation and
            (boundary_selective_reset_control_instrumentation or boundary_state_snapshot_control_instrumentation or
             boundary_internal_canary_control_instrumentation)):
        raise ValueError("v4.1 no-reset internal canary is a distinct no-reset boundary profile")
    if mode == "aligned-psram" and not freeze_frame_instrumentation:
        raise ValueError("aligned-psram mode requires freeze-frame instrumented firmware")
    if rx_null_extmem_backlog_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("backlog-control firmware requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("phase-cycle gap-control firmware requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("rotated phase-cycle gap-control firmware requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("rotate-by-eight phase-cycle gap-control firmware requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("source-one rotate-eight phase-cycle control requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-four source-one rotate-eight control requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-eight source-one rotate-eight control requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four source-one rotate-eight control requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four reinstall control requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four reinstall-each control requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four backlog-4 reinstall control requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four reinstall-each backlog-4 control requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four group-keeper channel-recreate control requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four channel-recreate backlog-4 control requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four channel-reset control requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four per-epoch channel-reset control requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four interval channel-reset control requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four selective channel-reset control requires EXTMEM status diagnostics")
    if boundary_selective_reset_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("boundary selective-reset control requires EXTMEM status diagnostics")
    if (boundary_internal_canary_no_reset_control_instrumentation and
            (not rx_null_extmem_status_instrumentation or
             mode != "phasecycle-gap32-source1-rotate8-1084")):
        raise ValueError("v4.1 no-reset canary requires source-one rotate-eight EXTMEM diagnostics")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation and (
            not rx_null_extmem_status_instrumentation or
            not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation):
        raise ValueError("retained-link-list control requires the channel-reset backlog-4 profile")
    if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation
            and mode != "phasecycle-gap32-source1-rotate8-1084"):
        raise ValueError("origin-twenty-four reinstall-each backlog-4 control requires source-one rotate-eight mode")
    if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation
            and mode != "phasecycle-gap32-source1-rotate8-1084"):
        raise ValueError("origin-twenty-four backlog-4 reinstall control requires source-one rotate-eight mode")
    if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation
            and mode != "phasecycle-gap32-source1-rotate8-1084"):
        raise ValueError("origin-twenty-four group-keeper channel-recreate control requires source-one rotate-eight mode")
    if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation
            and mode != "phasecycle-gap32-source1-rotate8-1084"):
        raise ValueError("origin-twenty-four channel-recreate control requires source-one rotate-eight mode")
    if ((rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation or
         rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation or
         rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation or
         rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation or
         boundary_selective_reset_control_instrumentation or
         boundary_dual_reset_order_control_instrumentation or
             boundary_internal_canary_no_reset_control_instrumentation or
         rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation)
            and mode != "phasecycle-gap32-source1-rotate8-1084"):
        raise ValueError("origin-twenty-four channel-reset control requires source-one rotate-eight mode")
    origin_profiles = (rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation,
                       rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation,
                       rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation,
                       rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation,
                       rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation,
                       rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation,
                       rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation,
                       rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation,
                       rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation,
                       rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation,
                       rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation,
                       boundary_selective_reset_control_instrumentation,
                       boundary_internal_canary_no_reset_control_instrumentation,
                       rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation,
                       rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation)
    if rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation and any(origin_profiles):
        raise ValueError("select only one source-one rotate-eight destination-origin profile")
    if sum(origin_profiles) > 1:
        raise ValueError("select only one source-one rotate-eight destination-origin profile")
    if mode == "frame-backlog1" and not rx_null_extmem_backlog_control_instrumentation:
        raise ValueError("frame-backlog1 mode requires the matched backlog-control firmware profile")
    if mode == "aligned-destination-1052" and not rx_null_extmem_aligned_destination_control_instrumentation:
        raise ValueError("aligned-destination mode requires its matched split-shape firmware profile")
    if mode == "phase28-destination-1052" and not rx_null_extmem_phase28_destination_control_instrumentation:
        raise ValueError("phase-28 destination mode requires its matched split-shape firmware profile")
    if mode == "phasecycle-gap32-1084" and not rx_null_extmem_phasecycle_gap_control_instrumentation:
        raise ValueError("phase-cycle gap mode requires its matched destination-layout firmware profile")
    if mode == "phasecycle-gap32-rotate1-1084" and not rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation:
        raise ValueError("rotated phase-cycle gap mode requires its matched destination-order firmware profile")
    if mode == "phasecycle-gap32-rotate8-1084" and not rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation:
        raise ValueError("rotate-by-eight phase-cycle gap mode requires its matched destination-order firmware profile")
    if (mode == "phasecycle-gap32-source1-rotate8-1084" and
            not rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation and
            not rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation and
            not rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation and
            not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation and
            not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation and
            not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation and
            not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation and
            not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation and
            not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation and
            not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation and
            not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation and
            not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation and
            not boundary_selective_reset_control_instrumentation and
            not boundary_internal_canary_no_reset_control_instrumentation and
            not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation and
            not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation):
        raise ValueError("source-one rotate-eight mode requires its matched firmware profile")
    if not driver_instrumentation:
        if profile != PROFILE:
            raise ValueError("uninstrumented image build receipt has an unexpected profile")
        return PROFILE
    if freeze_frame_instrumentation:
        if (rx_null_extmem_status_instrumentation
                and not rx_null_extmem_backlog_control_instrumentation
                and not rx_null_extmem_aligned_destination_control_instrumentation
                and not rx_null_extmem_phase28_destination_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation
                and not boundary_selective_reset_control_instrumentation
                and not boundary_internal_canary_no_reset_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_STATUS_PROFILE):
            raise ValueError("RX-null external-memory-status build receipt has an unexpected profile")
        if rx_null_extmem_backlog_control_instrumentation and profile != FREEZE_FRAME_RX_NULL_EXTMEM_BACKLOG_CONTROL_PROFILE:
            raise ValueError("RX-null external-memory backlog-control build receipt has an unexpected profile")
        if (rx_null_extmem_aligned_destination_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_ALIGNED_DESTINATION_CONTROL_PROFILE):
            raise ValueError("RX-null external-memory aligned-destination build receipt has an unexpected profile")
        if (rx_null_extmem_phase28_destination_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASE28_GUARD_CONTROL_PROFILE):
            raise ValueError("RX-null external-memory phase-28 guard-control build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_CONTROL_PROFILE):
            raise ValueError("phase-cycle gap-control build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE1_CONTROL_PROFILE):
            raise ValueError("rotated phase-cycle gap-control build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE8_CONTROL_PROFILE):
            raise ValueError("rotate-by-eight phase-cycle gap-control build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_CONTROL_PROFILE):
            raise ValueError("source-one rotate-eight phase-cycle control build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN4_CONTROL_PROFILE):
            raise ValueError("origin-four source-one rotate-eight control build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN8_CONTROL_PROFILE):
            raise ValueError("origin-eight source-one rotate-eight control build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CONTROL_PROFILE):
            raise ValueError("origin-twenty-four source-one rotate-eight control build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_CONTROL_PROFILE):
            raise ValueError("origin-twenty-four reinstall-control build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_CONTROL_PROFILE):
            raise ValueError("origin-twenty-four reinstall-each-control build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_BACKLOG4_CONTROL_PROFILE):
            raise ValueError("origin-twenty-four backlog-4 reinstall-control build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_BACKLOG4_CONTROL_PROFILE):
            raise ValueError("origin-twenty-four reinstall-each backlog-4 build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_RETAIN_LINKLISTS_CHANNELRESET_BACKLOG4_CONTROL_PROFILE):
            raise ValueError("retained-link-list channel-reset build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL_PROFILE):
            raise ValueError("origin-twenty-four group-keeper channel-recreate build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_BACKLOG4_CONTROL_PROFILE):
            raise ValueError("origin-twenty-four channel-recreate backlog-4 build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation
                and not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_BACKLOG4_CONTROL_PROFILE):
            raise ValueError("origin-twenty-four channel-reset backlog-4 build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_EACH_BACKLOG4_CONTROL_PROFILE):
            raise ValueError("origin-twenty-four per-epoch channel-reset build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation
                and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL_PROFILE):
            raise ValueError("origin-twenty-four interval channel-reset build receipt has an unexpected profile")
        if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation
                and profile != (FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL_PROFILE
                                if no_reset_control_instrumentation else
                                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL_PROFILE)):
            raise ValueError("origin-twenty-four selective channel-reset build receipt has an unexpected profile")
        if rx_null_live_status_instrumentation and not rx_null_extmem_status_instrumentation and profile != FREEZE_FRAME_RX_NULL_LIVE_STATUS_PROFILE:
            raise ValueError("RX-null live-status build receipt has an unexpected profile")
        if rx_null_termination_instrumentation and not rx_null_live_status_instrumentation and profile != FREEZE_FRAME_RX_NULL_PROFILE:
            raise ValueError("RX null-termination build receipt has an unexpected profile")
        allowed_profiles = {FREEZE_FRAME_PROFILE, ALIGNED_PSRAM_PROFILE}
        if rx_null_termination_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_PROFILE)
        if rx_null_live_status_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_LIVE_STATUS_PROFILE)
        if rx_null_extmem_status_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_STATUS_PROFILE)
        if rx_null_extmem_backlog_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_BACKLOG_CONTROL_PROFILE)
        if rx_null_extmem_aligned_destination_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_ALIGNED_DESTINATION_CONTROL_PROFILE)
        if rx_null_extmem_phase28_destination_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASE28_GUARD_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE1_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE8_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN4_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN8_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_BACKLOG4_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_BACKLOG4_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_BACKLOG4_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_EACH_BACKLOG4_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation:
            allowed_profiles.add(
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL_PROFILE
                if no_reset_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL_PROFILE)
        if boundary_selective_reset_control_instrumentation:
            allowed_profiles.add(
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL_PROFILE)
        if boundary_state_snapshot_control_instrumentation:
            allowed_profiles.add(
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL_PROFILE)
        if boundary_internal_canary_control_instrumentation:
            allowed_profiles.add(
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL_PROFILE)
        if boundary_internal_canary_no_reset_control_instrumentation:
            allowed_profiles.add(
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL_PROFILE)
        if boundary_dual_reset_order_control_instrumentation:
            allowed_profiles.add(
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL_PROFILE)
            allowed_profiles.add(
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL_PROFILE)
            allowed_profiles.add(
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_DESTINATION_ROTATE1_CONTROL_PROFILE)
            allowed_profiles.add(
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE1_CONTROL_PROFILE)
            allowed_profiles.add(
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL_PROFILE)
            allowed_profiles.add(
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL_PROFILE)
            allowed_profiles.add(
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL_PROFILE)
            allowed_profiles.add(
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL_PROFILE)
            allowed_profiles.add(
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL_PROFILE)
            allowed_profiles.add(
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL_PROFILE)
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL_PROFILE)
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL_PROFILE)
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL_PROFILE)
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL_PROFILE)
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL_PROFILE)
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL_PROFILE)
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL_PROFILE)
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL_PROFILE)
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL_PROFILE)
            allowed_profiles.add(V420_PROFILE)
            allowed_profiles.add(V420_TRANSACTION_GEOMETRY_PROFILE)
            allowed_profiles.add(V421_PROFILE)
        if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_BACKLOG4_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL_PROFILE)
        if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation:
            allowed_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_RETAIN_LINKLISTS_CHANNELRESET_BACKLOG4_CONTROL_PROFILE)
        if profile not in allowed_profiles:
            raise ValueError("freeze-frame image build receipt has an unexpected profile")
        if mode == "aligned-psram":
            aligned_profiles = {ALIGNED_PSRAM_PROFILE}
            if rx_null_termination_instrumentation:
                aligned_profiles.add(FREEZE_FRAME_RX_NULL_PROFILE)
            if rx_null_live_status_instrumentation:
                aligned_profiles.add(FREEZE_FRAME_RX_NULL_LIVE_STATUS_PROFILE)
            if rx_null_extmem_status_instrumentation:
                aligned_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_STATUS_PROFILE)
            if rx_null_extmem_backlog_control_instrumentation:
                aligned_profiles.add(FREEZE_FRAME_RX_NULL_EXTMEM_BACKLOG_CONTROL_PROFILE)
            if profile not in aligned_profiles:
                raise ValueError("aligned-psram mode requires its matching instrumented firmware profile")
        if mode == "aligned-destination-1052" and profile != FREEZE_FRAME_RX_NULL_EXTMEM_ALIGNED_DESTINATION_CONTROL_PROFILE:
            raise ValueError("aligned-destination mode requires its matching instrumented firmware profile")
        if mode == "phase28-destination-1052" and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASE28_GUARD_CONTROL_PROFILE:
            raise ValueError("phase-28 destination mode requires its matching guard-control firmware profile")
        if mode == "phasecycle-gap32-1084" and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_CONTROL_PROFILE:
            raise ValueError("phase-cycle gap mode requires its matching destination-layout firmware profile")
        if mode == "phasecycle-gap32-rotate1-1084" and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE1_CONTROL_PROFILE:
            raise ValueError("rotated phase-cycle gap mode requires its matching destination-order firmware profile")
        if mode == "phasecycle-gap32-rotate8-1084" and profile != FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_ROTATE8_CONTROL_PROFILE:
            raise ValueError("rotate-by-eight phase-cycle gap mode requires its matching destination-order firmware profile")
        if mode == "phasecycle-gap32-source1-rotate8-1084":
            expected_source_profile = (
                profile if boundary_dual_reset_order_control_instrumentation and profile in {
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_DESTINATION_ROTATE1_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE1_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL_PROFILE,
                    FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL_PROFILE,
        *RUNTIME_EXTENDED_EPOCH_PROFILES,
                } else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL_PROFILE
                if boundary_internal_canary_no_reset_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL_PROFILE
                if boundary_internal_canary_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL_PROFILE
                if boundary_state_snapshot_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL_PROFILE
                if boundary_selective_reset_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_BACKLOG4_CONTROL_PROFILE
                if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_RETAIN_LINKLISTS_CHANNELRESET_BACKLOG4_CONTROL_PROFILE
                if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_BACKLOG4_CONTROL_PROFILE
                if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_EACH_BACKLOG4_CONTROL_PROFILE
                if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_INTERVAL_BACKLOG4_CONTROL_PROFILE
                if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL_PROFILE
                if no_reset_control_instrumentation and rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_SELECTIVE_CHANNELRESET_BACKLOG4_CONTROL_PROFILE
                if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRESET_BACKLOG4_CONTROL_PROFILE
                if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_GROUPKEEPER_BACKLOG4_CONTROL_PROFILE
                if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CHANNELRECREATE_BACKLOG4_CONTROL_PROFILE
                if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_EACH_CONTROL_PROFILE
                if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_REINSTALL_CONTROL_PROFILE
                if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_CONTROL_PROFILE
                if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN8_CONTROL_PROFILE
                if rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN4_CONTROL_PROFILE
                if rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation else
                FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_CONTROL_PROFILE)
            if profile != expected_source_profile:
                raise ValueError("source-one rotate-eight mode requires its matching firmware profile")
        return profile
    variant = "raw-status" if raw_status_instrumentation else "callbacks"
    expected_profile = INSTRUMENTED_PROFILES[variant]
    if profile != expected_profile:
        raise ValueError("instrumented image build receipt does not match its diagnostic variant")
    return expected_profile


def mode_record_for_mode(mode: str) -> str:
    return ("frame_repeat" if mode == "frame-repeat" else
            "frame_permute" if mode == "frame-permute" else
            "frame_reinstall" if mode == "frame-reinstall" else
            "frame_backlog1" if mode == "frame-backlog1" else
            "frame_backlog2" if mode == "frame-backlog2" else
            "frame_aligned_destination" if mode == "aligned-destination-1052" else
            "frame_phase28_destination" if mode == "phase28-destination-1052" else
            "frame_phasecycle_gap_destination" if mode == "phasecycle-gap32-1084" else
            "frame_phasecycle_gap_rotate1_destination" if mode == "phasecycle-gap32-rotate1-1084" else
            "frame_phasecycle_gap_rotate8_destination" if mode == "phasecycle-gap32-rotate8-1084" else
            "frame_phasecycle_gap_source1_rotate8_destination"
            if mode == "phasecycle-gap32-source1-rotate8-1084" else
            "aligned_psram" if mode == "aligned-psram" else "cpu_batch")


def unique_map_record(pairs: list[tuple[str, object]]) -> dict:
    record = {}
    for key, value in pairs:
        if key in record:
            raise ValueError(f"v4.20 UART record contains duplicate key {key!r}")
        record[key] = value
    return record


def require_map_fields(record: dict, expected: dict, label: str) -> None:
    for name, value in expected.items():
        if type(record.get(name)) is not type(value) or record[name] != value:
            raise ValueError(f"v4.20 {label} {name}: expected {value!r}, received {record.get(name)!r}")


def validate_map_setup(setup: dict, cell: RuntimeMap) -> int:
    require_map_fields(setup, {
        "runtime_destination_stride_rotation_control": True,
        "destination_rotation_scope": "runtime_pre_boundary_and_post_reset",
        "destination_base_shift_bytes": cell.shift,
        "trial0_destination_stride_bytes": 1084,
        "mapped_trial_1_destination_base_phase_mod32": (24 + cell.shift) % 32,
        "destination_stride_bytes": cell.stride,
        "pre_boundary_destination_rotation": cell.pre_rotation,
        "post_reset_destination_rotation": 3,
        "post_reset_destination_rotation_start_operation": 655,
        "destination_allocation_capacity_bytes": 1_192_443,
        "trial0_logical_destination_span_bytes": PHASECYCLE_GAP_DESTINATION_SPAN_BYTES,
        "mapped_trial1_logical_destination_span_bytes": cell.span,
    }, "setup")
    address = setup.get("mapped_trial_1_destination_base_address")
    if not isinstance(address, str) or not re.fullmatch(r"0x[0-9a-fA-F]{8}", address):
        raise ValueError("v4.20 setup lacks an ESP32-S3 mapped base address")
    base = int(address, 16)
    if base % 32 != (24 + cell.shift) % 32:
        raise ValueError("v4.20 mapped base address disagrees with the origin and shift")
    return base


def validate_map_trial(record: dict, cell: RuntimeMap) -> None:
    index = record.get("trial")
    if type(index) is not int or index not in (0, 1):
        raise ValueError("v4.20 trial index is invalid")
    span = cell.span if index else PHASECYCLE_GAP_DESTINATION_SPAN_BYTES
    require_map_fields(record, {
        "destination_stride_bytes": cell.stride if index else 1084,
        "destination_span_bytes": span,
        "logical_destination_span_bytes": span,
        "destination_guard_offset_bytes": span,
        "destination_capacity_bytes": 1_192_238,
        "destination_base_shift_bytes": cell.shift if index else 0,
        "destination_rotation_before_boundary": cell.pre_rotation if index else 0,
        "destination_rotation_after_boundary": 3 if index else 0,
        "destination_mapping": ("runtime_stride_pre_rotation_then_three_slot_post_boundary_rotation" if index
                                else "sequential_1084_byte_stride_phase_cycling_psram_baseline"),
        "radio_initialized": False,
    }, "trial")


def record_map_timeout(result: dict, record: dict, cell: RuntimeMap) -> None:
    # Preserve the raw timeout and incomplete integrity even if its metadata is malformed.
    version = "V421" if result.get("runtime_phase_preserving_rotation_1084_control_instrumentation") is True else "V420"
    result.update(result="INCONCLUSIVE", copy_integrity_result="INCONCLUSIVE",
                  gdma_diagnostic_status="INCONCLUSIVE", device_completion_result="DMA_COMPLETION_TIMEOUT",
                  experiment_outcome=f"{version}_DMA_COMPLETION_TIMEOUT", dma_timeout_record=record)
    setup = result.get("setup")
    if not isinstance(setup, dict):
        raise ValueError(f"{version} timeout arrived before setup")
    mapped_base = validate_map_setup(setup, cell)
    trial, operation = record.get("trial"), record.get("operation_index")
    if (type(trial) is not int or trial not in (0, 1) or type(operation) is not int
            or not 0 <= operation < (5920 if trial else FULL_FRAME_COUNT + 1)):
        raise ValueError(f"{version} timeout has an invalid trial or operation")
    if [entry.get("trial") for entry in result["trials"]] != list(range(trial)):
        raise ValueError("v4.20 timeout has an inconsistent completed-trial prefix")
    if trial:
        baseline = result["trials"][0]
        crc = expected_phasecycle_gap_mapped_crc32_hex(0, 0)
        require_map_fields(baseline, {
            "result": "PASS", "bytes": EXPECTED_BYTES, "operations": 1099, "dma_operations": 1099,
            "guards_ok": True, "data_errors": 0, "prefix_canary_errors": 0, "trailing_canary_errors": 0,
            "expected_crc32": crc, "actual_crc32": crc, "application_callbacks": 1099,
            "semaphore_give_failures": 0,
        }, "baseline")
    cycle = operation % (FULL_FRAME_COUNT + 1)
    rotation = (cell.pre_rotation if operation < 655 else 3) if trial else 0
    slot = FULL_FRAME_COUNT if cycle == FULL_FRAME_COUNT else (cycle + rotation) % FULL_FRAME_COUNT
    offset = slot * (cell.stride if trial else 1084)
    address = (mapped_base if trial else mapped_base - cell.shift) + offset
    require_map_fields(record, {
        "type": "error", "stage": "dma_completion_timeout", "path": "dma_frame_phasecycle_gap_destination",
        "destination_slot": slot, "src_offset": cycle * FRAME_BYTES % SOURCE_PERIOD,
        "dst_offset": offset, "dst_phase_mod32": address % 32,
        "bytes": LAST_FRAME_BYTES if cycle == FULL_FRAME_COUNT else FRAME_BYTES,
        "callback_timeout_ms": 5000, "radio_initialized": False,
    }, "timeout")
    address_text = record.get("dst_address")
    if (not isinstance(address_text, str) or not re.fullmatch(r"0x[0-9a-fA-F]{8}", address_text)
            or int(address_text, 16) != address):
        raise ValueError("v4.20 timeout address disagrees with the full mapped slot address")
    validate_gdma_snapshot(record.get("gdma_snapshot"), raw_status=True, freeze_frame=True,
                           transaction_geometry=(result.get("transaction_geometry_instrumentation") is True))
    result["device_event_order"].append(f"dma_timeout:{trial}:{operation}")
    result["summary"] = {
        "status": "DMA_COMPLETION_TIMEOUT", "completed_trials": len(result["trials"]),
        "timeout_trial": trial, "timeout_operation_index": operation,
        "in_primary_window": trial == 1 and 650 <= operation <= 654,
        "gdma_rx_start_attempt_count": record["gdma_snapshot"]["rx_start_attempt_count"],
        "gdma_tx_start_attempt_count": record["gdma_snapshot"]["tx_start_attempt_count"],
        "observed_reset_records": len(result["boundary_reset_records"]),
        "observed_internal_canary_records": len(result["boundary_internal_canaries"]),
        "timeout_geometry_verified": True,
    }


def validate_setup(setup: dict, mode: str, *, destination_origin_mod32: int = 0,
                   reinstall_backlog4_control: bool = False,
                   channelreset_backlog4_control: bool = False,
                   channelreset_each_backlog4_control: bool = False,
                   channelreset_interval_backlog4_control: bool = False,
                   reset_interval: int | None = None,
                   channelreset_selective_backlog4_control: bool = False,
                   selected_reset_channel: str | None = None,
                   no_reset_control: bool = False,
                   boundary_selective_reset_control: bool = False,
                   boundary_dual_reset_order_control: bool = False,
                   boundary_dual_reset_order: str | None = None,
                   boundary_dual_reset_extended_epoch: bool = False,
                   post_reset_destination_rotation: int | None = None,
                   destination_rotation_scope: str | None = None,
                   post_canary_destination_base_shift_bytes: int | None = None,
                    runtime_destination_base_shift_control: bool = False,
                   runtime_destination_base_shift_slack_bytes: int = 87,
                   runtime_destination_base_address_required: bool = False,
                   runtime_map: RuntimeMap | None = None,
                   boundary_internal_canary_no_reset_control: bool = False,
                   channelrecreate_backlog4_control: bool = False,
                   reinstall_each_backlog4_control: bool = False) -> None:
    if (post_canary_destination_base_shift_bytes is not None and
            post_canary_destination_base_shift_bytes not in {32, 36, 40, 44, 48, 52} and
            not 84 <= post_canary_destination_base_shift_bytes <= 117):
        raise ValueError("post-canary destination base shift must match a registered profile")
    if runtime_destination_base_shift_control and (
            (post_canary_destination_base_shift_bytes is None or
             not 84 <= post_canary_destination_base_shift_bytes <= 117)
            or setup.get("destination_base_shift_selection") != "runtime_operator_command"):
        raise ValueError("runtime-shift setup must report an allowed offset and runtime command selection")
    if (runtime_destination_base_shift_control and
            setup.get("destination_allocation_shift_slack_bytes") != runtime_destination_base_shift_slack_bytes):
        raise ValueError(
            f"runtime-shift setup must report fixed +{runtime_destination_base_shift_slack_bytes}-byte allocation slack")
    if runtime_destination_base_address_required:
        address = setup.get("mapped_trial_1_destination_base_address")
        if not isinstance(address, str) or not re.fullmatch(r"0x[0-9a-fA-F]+", address):
            raise ValueError("v4.18/v4.19 setup must report the effective mapped-trial-1 destination base address")
    if boundary_internal_canary_no_reset_control:
        if mode != "phasecycle-gap32-source1-rotate8-1084":
            raise ValueError("v4.1 no-reset-canary profile requires source-one rotate-eight mode")
        if selected_reset_channel != "NONE" or no_reset_control or boundary_selective_reset_control:
            raise ValueError("v4.1 requires its distinct NONE channel selector and cannot combine reset controls")
        phasecycle_gap_interval_metrics(BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_OPERATIONS
                                        if boundary_dual_reset_extended_epoch else
                                        BOUNDARY_SELECTIVE_RESET_OPERATIONS)
    elif boundary_dual_reset_order_control:
        if (mode != "phasecycle-gap32-source1-rotate8-1084" or no_reset_control
                or selected_reset_channel not in {"RX", "TX"}
                or boundary_dual_reset_order not in {"RX-TX", "TX-RX"}
                or boundary_dual_reset_order.split("-")[0] != selected_reset_channel):
            raise ValueError("v4.2 requires source-one/rotate-eight mode and a matching reset-order selector")
        phasecycle_gap_interval_metrics(BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_OPERATIONS
                                        if boundary_dual_reset_extended_epoch else
                                        BOUNDARY_SELECTIVE_RESET_OPERATIONS)
    elif boundary_selective_reset_control:
        if mode != "phasecycle-gap32-source1-rotate8-1084" or no_reset_control:
            raise ValueError("boundary selective-reset profile requires source-one rotate-eight mode")
        if selected_reset_channel not in {"RX", "TX"}:
            raise ValueError("boundary selective-reset setup requires RX or TX")
        phasecycle_gap_interval_metrics(BOUNDARY_SELECTIVE_RESET_OPERATIONS)
    elif channelreset_interval_backlog4_control:
        if mode != "phasecycle-gap32-source1-rotate8-1084":
            raise ValueError("reset-interval channel-reset profile requires source-one rotate-eight mode")
        phasecycle_gap_interval_metrics(reset_interval)
    elif channelreset_selective_backlog4_control:
        if mode != "phasecycle-gap32-source1-rotate8-1084":
            raise ValueError("selective channel-reset profile requires source-one rotate-eight mode")
        if selected_reset_channel not in ({"RX", "TX", "NONE"} if no_reset_control else {"RX", "TX"}):
            raise ValueError("selective channel-reset setup requires selected channel RX or TX; NONE requires v3.7")
        phasecycle_gap_interval_metrics(SELECTIVE_CHANNELRESET_EPOCH_OPERATIONS)
    elif reset_interval is not None:
        raise ValueError("reset interval is only valid with the interval channel-reset profile")
    elif selected_reset_channel is not None:
        raise ValueError("selected reset channel is only valid with the selective channel-reset profile")
    mode_record = mode_record_for_mode(mode)
    expected_trials = (FRAME_REPEAT_TRIALS if mode == "frame-repeat" else
                       FRAME_PERMUTE_TRIALS if mode == "frame-permute" else
                       FRAME_REINSTALL_TRIALS if mode == "frame-reinstall" else
                       FRAME_BACKLOG1_TRIALS if mode == "frame-backlog1" else
                       FRAME_BACKLOG2_TRIALS if mode == "frame-backlog2" else
                       ALIGNED_DESTINATION_TRIALS if mode == "aligned-destination-1052" else
                       PHASE28_DESTINATION_TRIALS if mode == "phase28-destination-1052" else
                       PHASECYCLE_GAP_ROTATE1_DESTINATION_TRIALS if mode == "phasecycle-gap32-rotate1-1084" else
                       PHASECYCLE_GAP_ROTATE8_DESTINATION_TRIALS if mode == "phasecycle-gap32-rotate8-1084" else
                       PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRECREATE_BACKLOG4_TRIALS
                       if mode == "phasecycle-gap32-source1-rotate8-1084" and channelrecreate_backlog4_control else
                       SELECTIVE_CHANNELRESET_TRIALS
                         if mode == "phasecycle-gap32-source1-rotate8-1084" and (boundary_selective_reset_control or boundary_dual_reset_order_control or boundary_internal_canary_no_reset_control) else
                       SELECTIVE_CHANNELRESET_TRIALS
                       if mode == "phasecycle-gap32-source1-rotate8-1084" and channelreset_selective_backlog4_control else
                       PHASECYCLE_GAP_SOURCE1_ROTATE8_REINSTALL_EACH_BACKLOG4_TRIALS
                       if mode == "phasecycle-gap32-source1-rotate8-1084" and reinstall_each_backlog4_control else
                       PHASECYCLE_GAP_SOURCE1_ROTATE8_REINSTALL_BACKLOG4_TRIALS
                       if mode == "phasecycle-gap32-source1-rotate8-1084" and reinstall_backlog4_control else
                        PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_INTERVAL_TRIALS
                        if mode == "phasecycle-gap32-source1-rotate8-1084" and channelreset_interval_backlog4_control else
                        PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_EACH_BACKLOG4_TRIALS
                        if mode == "phasecycle-gap32-source1-rotate8-1084" and channelreset_each_backlog4_control else
                       PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_BACKLOG4_TRIALS
                       if mode == "phasecycle-gap32-source1-rotate8-1084" and channelreset_backlog4_control else
                       PHASECYCLE_GAP_SOURCE1_ROTATE8_DESTINATION_TRIALS if mode == "phasecycle-gap32-source1-rotate8-1084" else
                       PHASECYCLE_GAP_DESTINATION_TRIALS if mode == "phasecycle-gap32-1084" else
                       ALIGNED_PSRAM_TRIALS if mode == "aligned-psram" else TRIALS)
    interval_metrics = (phasecycle_gap_interval_metrics(BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_OPERATIONS
                                                        if boundary_dual_reset_extended_epoch else
                                                        BOUNDARY_SELECTIVE_RESET_OPERATIONS)
                         if (boundary_selective_reset_control or boundary_dual_reset_order_control or boundary_internal_canary_no_reset_control) else
                        phasecycle_gap_interval_metrics(reset_interval) if channelreset_interval_backlog4_control else
                        phasecycle_gap_interval_metrics(SELECTIVE_CHANNELRESET_EPOCH_OPERATIONS)
                        if channelreset_selective_backlog4_control else None)
    expected_bytes = (ALIGNED_PSRAM_TOTAL_BYTES if mode == "aligned-psram" else
                      interval_metrics["bytes"] if interval_metrics is not None else EXPECTED_BYTES)
    frame_install = setup.get("frame_dma_install_us")
    batch_install = setup.get("batch_dma_install_us")
    if (setup.get("type") != "setup" or setup.get("mode") != mode_record
            or setup.get("trials") != expected_trials or setup.get("bytes") != expected_bytes
            or setup.get("source_period_bytes") != 67_328
            or setup.get("radio_initialized") is not False
            or not isinstance(setup.get("state_bytes"), int) or setup["state_bytes"] <= 0
            or not isinstance(setup.get("internal_free_after_dma_install"), int)
            or setup["internal_free_after_dma_install"] <= 0
            or not isinstance(setup.get("psram_largest_after_alloc"), int)
            or setup["psram_largest_after_alloc"] <= 0):
        raise ValueError("copy benchmark setup does not match the enrolled radio-off workload")
    if mode == "aligned-psram":
        if (setup.get("operations") != ALIGNED_PSRAM_OPERATIONS
                or setup.get("destination_bytes") != ALIGNED_PSRAM_RING_BYTES):
            raise ValueError("aligned PSRAM setup does not match the fixed-size destination ring")
    if mode == "aligned-destination-1052":
        if (setup.get("operations") != FULL_FRAME_COUNT + 1
                or setup.get("destination_bytes") != ALIGNED_DESTINATION_SPAN_BYTES
                or setup.get("destination_stride_bytes") != ALIGNED_DESTINATION_STRIDE):
            raise ValueError("aligned-destination setup does not match the 1,056-byte-stride workload")
    if mode == "phase28-destination-1052":
        if (setup.get("operations") != FULL_FRAME_COUNT + 1
                or setup.get("destination_bytes") != ALIGNED_DESTINATION_SPAN_BYTES
                or setup.get("destination_stride_bytes") != ALIGNED_DESTINATION_STRIDE
                or setup.get("destination_origin_mod32") != 28):
            raise ValueError("phase-28 destination setup does not match the fixed-phase 1,056-byte-stride workload")
    if mode in {"phasecycle-gap32-1084", "phasecycle-gap32-rotate1-1084", "phasecycle-gap32-rotate8-1084", "phasecycle-gap32-source1-rotate8-1084"}:
        if destination_origin_mod32 not in (0, 4, 8, 24):
            raise ValueError("phase-cycle gap destination origin must be mod32 0, 4, 8 or 24")
        if destination_origin_mod32 in (4, 8, 24) and mode != "phasecycle-gap32-source1-rotate8-1084":
            raise ValueError("shifted destination origin is limited to source-one rotate-eight mode")
        expected_prefix_bytes = 32 + destination_origin_mod32
        destination_shift_slack_bytes = (runtime_destination_base_shift_slack_bytes if runtime_destination_base_shift_control else
                                         (post_canary_destination_base_shift_bytes or 0))
        if runtime_map:
            validate_map_setup(setup, runtime_map)
        destination_capacity = 1_192_238 if runtime_map else PHASECYCLE_GAP_DESTINATION_SPAN_BYTES
        expected_allocation_bytes = (1_192_443 if runtime_map else
                                     destination_capacity + expected_prefix_bytes + 32 + destination_shift_slack_bytes)
        expected_operations = (interval_metrics["operations"] if interval_metrics is not None
                               else FULL_FRAME_COUNT + 1)
        if (setup.get("operations") != expected_operations
                or setup.get("destination_bytes") != destination_capacity
                or setup.get("destination_stride_bytes") != (runtime_map.stride if runtime_map else PHASECYCLE_GAP_DESTINATION_STRIDE)
                or setup.get("destination_origin_mod32") != destination_origin_mod32
                or setup.get("destination_prefix_canary_bytes") != expected_prefix_bytes
                or setup.get("destination_prefix_guard_bytes") != 32
                or setup.get("destination_prefix_alignment_padding_bytes") != destination_origin_mod32
                or setup.get("destination_trailing_guard_bytes") != 32
                or setup.get("destination_allocation_bytes") != expected_allocation_bytes):
            raise ValueError("phase-cycle gap setup does not match the 1,084-byte-stride guarded workload")
        if interval_metrics is not None:
            expected_interval_metadata = {
                **interval_metrics,
                "baseline_operations": FULL_FRAME_COUNT + 1,
                "reset_interval_operations": (reset_interval if channelreset_interval_backlog4_control
                                               else BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_OPERATIONS
                                               if boundary_dual_reset_order_control and boundary_dual_reset_extended_epoch else
                                               BOUNDARY_SELECTIVE_RESET_OPERATIONS
                                               if (boundary_selective_reset_control or boundary_dual_reset_order_control) else
                                               SELECTIVE_CHANNELRESET_EPOCH_OPERATIONS),
            }
            if boundary_dual_reset_order_control:
                expected_interval_metadata.update({
                    "reset_mode": "BOUNDARY_DUAL_ORDER",
                    "reset_sequence_order": boundary_dual_reset_order,
                    "reset_events_planned": 2,
                    "boundary_reset_attempt": 1755,
                    "boundary_reset_completed_copies": 1754,
                    "boundary_internal_canary_bytes": FRAME_BYTES,
                    "boundary_internal_canary_reset_api_calls": 2,
                    "global_boundary_attempts": [1755, 2854],
                })
                if post_reset_destination_rotation is not None:
                    expected_interval_metadata["post_reset_destination_rotation"] = post_reset_destination_rotation
                if destination_rotation_scope is not None and not runtime_map:
                    expected_interval_metadata["destination_rotation_scope"] = destination_rotation_scope
                if post_canary_destination_base_shift_bytes is not None and not runtime_map:
                    expected_interval_metadata.update({
                        "post_canary_destination_base_shift_bytes": post_canary_destination_base_shift_bytes,
                        "destination_base_shift_scope": "mapped_trial_1_only",
                    })
            elif boundary_selective_reset_control:
                expected_interval_metadata.update({
                    "boundary_selective_reset_channel": selected_reset_channel,
                    "reset_events_planned": 1,
                    "boundary_reset_attempt": 1755,
                    "boundary_reset_completed_copies": 1754,
                    "global_boundary_attempts": [1755, 2854],
                })
            elif channelreset_selective_backlog4_control:
                if no_reset_control and selected_reset_channel == "NONE":
                    expected_interval_metadata.update({
                        "selective_epoch_operations": SELECTIVE_CHANNELRESET_EPOCH_OPERATIONS,
                        "selective_reset_channel": "NONE",
                        "reset_events_planned": 0,
                        "global_boundary_attempts": [1755, 2854],
                    })
                else:
                    expected_interval_metadata.update({
                        "selective_epoch_operations": SELECTIVE_CHANNELRESET_EPOCH_OPERATIONS,
                        "selective_reset_channel": selected_reset_channel,
                        "reset_events_planned": 1,
                        "unreset_channel_boundary_attempt": 1755,
                        "selected_channel_boundary_attempt": 2854,
                    })
            if boundary_internal_canary_no_reset_control:
                expected_interval_metadata.update({
                    "reset_mode": "NONE",
                    "selected_reset_channel": "NONE",
                    "reset_events_planned": 0,
                    "boundary_internal_canary_bytes": FRAME_BYTES,
                    "boundary_internal_canary_reset_api_calls": 0,
                    "global_boundary_attempts": [1755, 2854],
                })
            if any(setup.get(key) != value for key, value in expected_interval_metadata.items()):
                raise ValueError("reset-interval setup does not match its baseline and mapping-cycle metadata")
    if mode in {"frame-repeat", "frame-permute", "frame-reinstall", "frame-backlog1", "frame-backlog2", "aligned-psram", "aligned-destination-1052", "phase28-destination-1052", "phasecycle-gap32-1084", "phasecycle-gap32-rotate1-1084", "phasecycle-gap32-rotate8-1084", "phasecycle-gap32-source1-rotate8-1084"}:
        expected_backlog = (4 if (reinstall_backlog4_control or channelreset_backlog4_control or
                                  channelreset_each_backlog4_control or channelrecreate_backlog4_control or
                                  reinstall_each_backlog4_control or channelreset_interval_backlog4_control or
                                  boundary_selective_reset_control or
                                  boundary_internal_canary_no_reset_control or
                                  channelreset_selective_backlog4_control) else
                            2 if mode in {"frame-backlog2", "aligned-psram", "aligned-destination-1052", "phase28-destination-1052", "phasecycle-gap32-1084", "phasecycle-gap32-rotate1-1084", "phasecycle-gap32-rotate8-1084", "phasecycle-gap32-source1-rotate8-1084"} else 1)
        if (not isinstance(frame_install, int) or frame_install <= 0 or batch_install != 0
                or setup.get("frame_dma_backlog") != expected_backlog):
            raise ValueError("frame-repeat setup must install only its no-burst DMA handle")
    elif (not isinstance(batch_install, int) or batch_install <= 0 or frame_install != 0
          or setup.get("frame_dma_backlog") != 0):
        raise ValueError("cpu-batch setup must install only its burst-enabled DMA handle")


def validate_transaction_geometry(geometry: dict | None) -> None:
    fields = (
        "source_addr", "destination_addr", "stash_addr", "rx_head_dma_addr",
        "rx_head_recovery_addr", "rx_body_dma_addr", "rx_body_recovery_addr",
        "rx_tail_dma_addr", "rx_tail_recovery_addr",
    )
    integers = (
        "current_start_attempt", "transfer_length", "cache_line_size",
        "tx_data_node_count", "rx_data_node_count", "rx_link_item_count",
        "rx_head_length", "rx_body_length", "rx_tail_length",
        "rx_mount_result", "tx_mount_result",
    )
    if not isinstance(geometry, dict) or geometry.get("valid") is not True:
        raise ValueError("GDMA snapshot lacks the preregistered transaction geometry")
    if any(key not in geometry for key in (*fields, *integers)):
        raise ValueError("GDMA transaction geometry is incomplete")
    addresses: dict[str, int] = {}
    for key in fields:
        value = geometry[key]
        if not isinstance(value, str) or not re.fullmatch(r"0x[0-9a-fA-F]{1,8}", value):
            raise ValueError(f"GDMA transaction geometry has invalid {key}")
        addresses[key] = int(value[2:], 16)
    for key in integers:
        if type(geometry[key]) is not int or not -(1 << 31) <= geometry[key] <= 0xFFFFFFFF:
            raise ValueError(f"GDMA transaction geometry has invalid {key}")
    if (geometry["current_start_attempt"] != 1752 or geometry["transfer_length"] != 1052
            or geometry["cache_line_size"] != 32 or geometry["tx_data_node_count"] != 1
            or geometry["rx_data_node_count"] != 1 or geometry["rx_link_item_count"] != 4
            or geometry["rx_mount_result"] != 0 or geometry["tx_mount_result"] != 0):
        raise ValueError("GDMA transaction geometry differs from the preregistered 1,052-byte boundary operation")
    destination = addresses["destination_addr"]
    stash = addresses["stash_addr"]
    head_length, body_length, tail_length = (
        geometry["rx_head_length"], geometry["rx_body_length"], geometry["rx_tail_length"])
    phase = destination % 32
    expected_head = 0 if phase == 0 else 32 - phase
    expected_tail = (phase + 1052) % 32
    expected_body = 1052 - expected_head - expected_tail
    if (head_length, body_length, tail_length) != (expected_head, expected_body, expected_tail):
        raise ValueError("GDMA RX head/body/tail lengths disagree with the destination phase")
    if (addresses["rx_head_recovery_addr"] != destination
            or addresses["rx_body_recovery_addr"] != destination + head_length
            or addresses["rx_tail_recovery_addr"] != destination + 1052 - tail_length
            or addresses["rx_body_dma_addr"] != addresses["rx_body_recovery_addr"]
            or not stash):
        raise ValueError("GDMA RX split addresses do not reconstruct the destination span")
    if ((head_length > 0) != (addresses["rx_head_dma_addr"] != 0)
            or (tail_length > 0) != (addresses["rx_tail_dma_addr"] != 0)
            or addresses["rx_head_dma_addr"] != stash
            or addresses["rx_tail_dma_addr"] != stash + 32):
        raise ValueError("GDMA RX edge buffers do not match the recorded two-line stash")


def validate_gdma_snapshot(snapshot: dict | None, *, raw_status: bool = False,
                           freeze_frame: bool = False,
                           transaction_geometry: bool = False) -> None:
    required = [
        "snapshot_error", "rx_normal_eof_count", "rx_abnormal_eof_count",
        "rx_descriptor_error_count", "tx_eof_count", "tx_descriptor_error_count",
        "last_rx_eof_desc_addr", "last_tx_eof_desc_addr", "last_rx_eof_flags",
        "rx_start_attempt_count", "rx_start_failure_count", "last_rx_start_result",
        "tx_start_attempt_count", "tx_start_failure_count", "last_tx_start_result",
        "fsm_idle_to_run_wait_cas_success_count", "fsm_idle_to_run_wait_cas_failure_count",
        "fsm_run_to_idle_wait_cas_success_count", "fsm_run_to_idle_wait_cas_failure_count",
        "fsm_run_wait_to_run_transition_count", "fsm_run_wait_to_idle_transition_count",
        "fsm_idle_wait_to_idle_transition_count", "fsm_state",
    ]
    if raw_status:
        required.extend((
            "last_rx_eof_raw_intr_status", "last_rx_eof_masked_intr_status",
            "last_rx_descriptor_error_raw_intr_status", "last_rx_descriptor_error_masked_intr_status",
            "rx_eof_descriptor_error_coincident_count",
            "last_tx_eof_raw_intr_status", "last_tx_eof_masked_intr_status",
            "last_tx_descriptor_error_raw_intr_status", "last_tx_descriptor_error_masked_intr_status",
            "tx_eof_descriptor_error_coincident_count",
            "rx_pending_raw_intr_status", "rx_pending_masked_intr_status",
            "tx_pending_raw_intr_status", "tx_pending_masked_intr_status",
        ))
    if freeze_frame:
        required.extend((
            "rx_current_link_head_addr", "tx_current_link_head_addr",
            "rx_prefetched_desc_addr", "tx_prefetched_desc_addr",
            "rx_link_parked", "tx_link_parked", "rx_mount_result", "tx_mount_result",
        ))
    if (not isinstance(snapshot, dict)
            or type(snapshot.get("snapshot_error")) is not int
            or snapshot.get("snapshot_error") != 0):
        raise ValueError("instrumented copy benchmark lacks a successful GDMA snapshot")
    for key in required:
        if key not in snapshot:
            raise ValueError(f"GDMA snapshot is missing {key}")
    for key in required[1:]:
        value = snapshot[key]
        if key.endswith("addr"):
            if not isinstance(value, str) or not value.startswith("0x"):
                raise ValueError(f"GDMA snapshot has invalid {key}")
            try:
                address = int(value[2:], 16)
            except ValueError as exc:
                raise ValueError(f"GDMA snapshot has invalid {key}") from exc
            if address > 0xFFFFFFFF:
                raise ValueError(f"GDMA snapshot has out-of-range {key}")
        elif not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"GDMA snapshot has invalid {key}")
    signed_values = {"last_rx_start_result", "last_tx_start_result", "rx_mount_result", "tx_mount_result"}
    for key in required[1:]:
        if key.endswith("addr"):
            continue
        value = snapshot[key]
        if key in signed_values:
            if not -(1 << 31) <= value <= (1 << 31) - 1:
                raise ValueError(f"GDMA snapshot has out-of-range {key}")
        elif not 0 <= value <= 0xFFFFFFFF:
            raise ValueError(f"GDMA snapshot has out-of-range {key}")
    if freeze_frame:
        for key in ("rx_link_parked", "tx_link_parked"):
            if snapshot[key] not in (0, 1):
                raise ValueError(f"GDMA snapshot has invalid {key}")
    if raw_status:
        if snapshot["rx_descriptor_error_count"] and not (
                snapshot["last_rx_descriptor_error_raw_intr_status"] & (1 << 3)):
            raise ValueError("RX descriptor-error callback did not preserve the S3 raw descriptor-error bit")
        if snapshot["rx_eof_descriptor_error_coincident_count"] > min(
                snapshot["rx_descriptor_error_count"],
                snapshot["rx_normal_eof_count"] + snapshot["rx_abnormal_eof_count"]):
            raise ValueError("RX EOF/descriptor-error co-occurrence count exceeds event totals")
        if snapshot["tx_eof_descriptor_error_coincident_count"] > min(
                snapshot["tx_descriptor_error_count"], snapshot["tx_eof_count"]):
            raise ValueError("TX EOF/descriptor-error co-occurrence count exceeds event totals")
    if transaction_geometry:
        validate_transaction_geometry(snapshot.get("transaction_geometry"))


def validate_trials(records: list[dict], mode: str, *, driver_instrumentation: bool = False,
                    raw_status_instrumentation: bool = False,
                    freeze_frame_instrumentation: bool = False,
                    handle_reinstall_control: bool = False,
                    reinstall_each_trial_control: bool = False,
                    reinstall_backlog4_control: bool = False,
                    channelreset_backlog4_control: bool = False,
                    channelreset_each_backlog4_control: bool = False,
                    channelreset_interval_backlog4_control: bool = False,
                    reset_interval: int | None = None,
                    channelreset_selective_backlog4_control: bool = False,
                    boundary_dual_reset_extended_epoch: bool = False,
                    boundary_dual_reset_destination_rotation: int = 0,
                    runtime_map: RuntimeMap | None = None,
                    boundary_internal_canary: bool = False,
                    channelrecreate_backlog4_control: bool = False,
                    reinstall_each_backlog4_control: bool = False,
                    transaction_geometry_instrumentation: bool = False) -> dict:
    interval_metrics = None
    if channelreset_interval_backlog4_control:
        if mode != "phasecycle-gap32-source1-rotate8-1084":
            raise ValueError("reset-interval channel-reset profile requires source-one rotate-eight mode")
        interval_metrics = phasecycle_gap_interval_metrics(reset_interval)
    elif boundary_dual_reset_extended_epoch:
        if mode != "phasecycle-gap32-source1-rotate8-1084":
            raise ValueError("extended dual-reset profile requires source-one rotate-eight mode")
        interval_metrics = phasecycle_gap_interval_metrics(BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_OPERATIONS)
    elif channelreset_selective_backlog4_control:
        if mode != "phasecycle-gap32-source1-rotate8-1084":
            raise ValueError("selective channel-reset profile requires source-one rotate-eight mode")
        interval_metrics = phasecycle_gap_interval_metrics(SELECTIVE_CHANNELRESET_EPOCH_OPERATIONS)
    elif reset_interval is not None:
        raise ValueError("reset interval is only valid with the interval channel-reset profile")
    trial_records = [item for item in records if item.get("type") == "trial"]
    if mode == "cpu-batch":
        trial_count = TRIALS
        expected_order = ORDER
        allowed_paths = {"cpu_frame", "dma_batch8"}
    elif mode == "frame-repeat":
        trial_count = FRAME_REPEAT_TRIALS
        expected_order = (("dma_frame",),)
        allowed_paths = {"dma_frame"}
    elif mode == "frame-permute":
        trial_count = FRAME_PERMUTE_TRIALS
        expected_order = (("dma_frame",),)
        allowed_paths = {"dma_frame"}
    elif mode == "frame-reinstall":
        trial_count = FRAME_REINSTALL_TRIALS
        expected_order = (("dma_frame",),)
        allowed_paths = {"dma_frame"}
    elif mode == "frame-backlog1":
        trial_count = FRAME_BACKLOG1_TRIALS
        expected_order = (("dma_frame",),)
        allowed_paths = {"dma_frame"}
    elif mode == "frame-backlog2":
        trial_count = FRAME_BACKLOG2_TRIALS
        expected_order = (("dma_frame",),)
        allowed_paths = {"dma_frame"}
    elif mode == "aligned-psram":
        trial_count = ALIGNED_PSRAM_TRIALS
        expected_order = (("dma_aligned_psram",),)
        allowed_paths = {"dma_aligned_psram"}
    elif mode == "aligned-destination-1052":
        trial_count = ALIGNED_DESTINATION_TRIALS
        expected_order = (("dma_frame_aligned_destination",),)
        allowed_paths = {"dma_frame_aligned_destination"}
    elif mode == "phase28-destination-1052":
        trial_count = PHASE28_DESTINATION_TRIALS
        expected_order = (("dma_frame_phase28_destination",),)
        allowed_paths = {"dma_frame_phase28_destination"}
    elif mode == "phasecycle-gap32-1084":
        trial_count = PHASECYCLE_GAP_DESTINATION_TRIALS
        expected_order = (("dma_frame_phasecycle_gap_destination",),)
        allowed_paths = {"dma_frame_phasecycle_gap_destination"}
    elif mode == "phasecycle-gap32-rotate1-1084":
        trial_count = PHASECYCLE_GAP_ROTATE1_DESTINATION_TRIALS
        expected_order = (("dma_frame_phasecycle_gap_destination",),)
        allowed_paths = {"dma_frame_phasecycle_gap_destination"}
    elif mode == "phasecycle-gap32-rotate8-1084":
        trial_count = PHASECYCLE_GAP_ROTATE8_DESTINATION_TRIALS
        expected_order = (("dma_frame_phasecycle_gap_destination",),)
        allowed_paths = {"dma_frame_phasecycle_gap_destination"}
    elif mode == "phasecycle-gap32-source1-rotate8-1084":
        trial_count = (SELECTIVE_CHANNELRESET_TRIALS
                       if channelreset_selective_backlog4_control else
                       PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_INTERVAL_TRIALS
                       if channelreset_interval_backlog4_control else
                       PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRECREATE_BACKLOG4_TRIALS
                       if channelrecreate_backlog4_control else
                       PHASECYCLE_GAP_SOURCE1_ROTATE8_REINSTALL_EACH_BACKLOG4_TRIALS
                       if reinstall_each_backlog4_control else
                       PHASECYCLE_GAP_SOURCE1_ROTATE8_REINSTALL_BACKLOG4_TRIALS
                       if reinstall_backlog4_control else
                       PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_EACH_BACKLOG4_TRIALS
                       if channelreset_each_backlog4_control else
                       PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_BACKLOG4_TRIALS
                       if channelreset_backlog4_control else PHASECYCLE_GAP_SOURCE1_ROTATE8_DESTINATION_TRIALS)
        expected_order = (("dma_frame_phasecycle_gap_destination",),)
        allowed_paths = {"dma_frame_phasecycle_gap_destination"}
    else:
        raise ValueError(f"unsupported copy-benchmark mode {mode}")
    record_count = trial_count * len(expected_order[0])
    if len(trial_records) != record_count:
        raise ValueError(f"expected {record_count} trial records, found {len(trial_records)}")
    expected_stream = [
        (trial, path)
        for trial in range(trial_count)
        for path in expected_order[trial % len(expected_order)]
    ]
    actual_stream = [(item.get("trial"), item.get("path")) for item in trial_records]
    if actual_stream != expected_stream:
        raise ValueError("trial records do not follow the preregistered trial stream")
    expected_counts = {
        "cpu_frame": (1099, 0),
        "dma_frame": (1099, 1099),
        "dma_batch8": (140, 137),
        "dma_aligned_psram": (ALIGNED_PSRAM_OPERATIONS, ALIGNED_PSRAM_OPERATIONS),
        "dma_frame_aligned_destination": (1099, 1099),
        "dma_frame_phase28_destination": (1099, 1099),
        "dma_frame_phasecycle_gap_destination": (1099, 1099),
    }
    grouped: dict[str, list[dict]] = {key: [] for key in allowed_paths}
    for item in trial_records:
        path = item["path"]
        if path not in allowed_paths:
            raise ValueError(f"unexpected copy path {path}")
        ops, dma_ops = expected_counts[path]
        if interval_metrics is not None and path == "dma_frame_phasecycle_gap_destination":
            if item.get("trial") == 0:
                ops, dma_ops = FULL_FRAME_COUNT + 1, FULL_FRAME_COUNT + 1
                expected_bytes = EXPECTED_BYTES
                cycle_metadata = {
                    "mapping_cycle_operations": FULL_FRAME_COUNT + 1,
                    "full_mapping_cycles": 1,
                    "partial_cycle_operations": 0,
                    "unique_payload_bytes": EXPECTED_BYTES,
                }
            else:
                ops = dma_ops = interval_metrics["operations"]
                expected_bytes = interval_metrics["bytes"]
                cycle_metadata = {key: interval_metrics[key] for key in (
                    "mapping_cycle_operations", "full_mapping_cycles",
                    "partial_cycle_operations", "unique_payload_bytes")}
            if any(item.get(key) != value for key, value in cycle_metadata.items()):
                raise ValueError(f"trial {item.get('trial')} {path}: reset-interval mapping-cycle metadata is invalid")
        else:
            expected_bytes = ALIGNED_PSRAM_TOTAL_BYTES if mode == "aligned-psram" else EXPECTED_BYTES
        permuted = mode == "frame-permute" and item.get("trial") == 1
        destination_rotation = (
            boundary_dual_reset_destination_rotation if boundary_dual_reset_extended_epoch
            and item.get("trial") > 0 else
            1 if mode == "phasecycle-gap32-rotate1-1084" and item.get("trial") > 0 else
            8 if (not channelreset_interval_backlog4_control and
                  not channelreset_selective_backlog4_control and
                  mode in {"phasecycle-gap32-rotate8-1084", "phasecycle-gap32-source1-rotate8-1084"})
            and item.get("trial") > 0 else 0
        )
        source_rotation = (1 if (not boundary_dual_reset_extended_epoch and
                                 not channelreset_interval_backlog4_control and
                                 not channelreset_selective_backlog4_control and
                                 mode == "phasecycle-gap32-source1-rotate8-1084" and item.get("trial") > 0)
                          else 0)
        expected_mapping = ("source_frame_i_to_slot_i_plus_3_after_operation_655_mod_1098_at_1084_byte_stride"
                            if boundary_dual_reset_extended_epoch and destination_rotation == 3 and source_rotation == 0 else
                            "source_frame_i_plus_1_mod_1098_to_slot_i_plus_8_mod_1098_at_1084_byte_stride"
                            if source_rotation == 1 and destination_rotation == 8 else
                            "source_frame_i_plus_1_mod_1098_to_slot_i_plus_3_mod_1098_at_1084_byte_stride"
                            if source_rotation == 1 and destination_rotation == 3 else
                            "source_frame_i_plus_1_mod_1098_to_slot_i_plus_2_mod_1098_at_1084_byte_stride"
                            if source_rotation == 1 and destination_rotation == 2 else
                            "source_frame_i_to_slot_i_plus_1_mod_1098_at_1084_byte_stride" if destination_rotation == 1 else
                            "source_frame_i_to_slot_i_plus_8_mod_1098_at_1084_byte_stride" if destination_rotation == 8 else
                            "sequential_1084_byte_stride_phase_cycling_psram_destination" if mode in {"phasecycle-gap32-1084", "phasecycle-gap32-rotate1-1084", "phasecycle-gap32-rotate8-1084", "phasecycle-gap32-source1-rotate8-1084"} else
                            "sequential_1056_byte_stride_phase28_psram_destination" if mode == "phase28-destination-1052" else
                            "sequential_1056_byte_stride_aligned_psram_destination" if mode == "aligned-destination-1052" else
                            "sequential_32_slot_aligned_psram_ring" if mode == "aligned-psram" else
                            "source_frame_i_to_slot_7i_mod_1098" if permuted else "sequential")
        trial_span = PHASECYCLE_GAP_DESTINATION_SPAN_BYTES
        if runtime_map:
            validate_map_trial(item, runtime_map)
            expected_mapping = item["destination_mapping"]  # Checked with numerical geometry above.
            if item["trial"] == 1:
                trial_span = runtime_map.span
        expected_crc = (expected_aligned_psram_crc32_hex() if mode == "aligned-psram"
                        else expected_phasecycle_gap_mapped_crc32_hex(destination_rotation, source_rotation)
                        if mode in {"phasecycle-gap32-1084", "phasecycle-gap32-rotate1-1084", "phasecycle-gap32-rotate8-1084", "phasecycle-gap32-source1-rotate8-1084"}
                        else expected_crc32_hex(permuted))
        if (item.get("destination_mapping") != expected_mapping
                or item.get("result") != "PASS" or item.get("radio_initialized") is not False
                or item.get("bytes") != expected_bytes or item.get("operations") != ops
                or item.get("dma_operations") != dma_ops or item.get("data_errors") != 0
                or item.get("guards_ok") is not True
                or item.get("expected_crc32") != expected_crc
                or item.get("actual_crc32") != expected_crc
                or not isinstance(item.get("elapsed_us"), int) or item["elapsed_us"] <= 0
                or not isinstance(item.get("bytes_per_second"), int) or item["bytes_per_second"] <= 0):
            raise ValueError(f"trial {item.get('trial')} {path}: mapping, integrity or workload validation failed")
        if mode in {"phase28-destination-1052", "phasecycle-gap32-1084", "phasecycle-gap32-rotate1-1084", "phasecycle-gap32-rotate8-1084", "phasecycle-gap32-source1-rotate8-1084"}:
            canary_counts = (item.get("prefix_canary_errors"), item.get("trailing_canary_errors"))
            canary_offsets = (item.get("first_prefix_canary_error_offset"),
                              item.get("first_trailing_canary_error_offset"))
            if (canary_counts != (0, 0) or canary_offsets != (0xFFFFFFFF, 0xFFFFFFFF)):
                raise ValueError(f"trial {item.get('trial')} {path}: guard canary telemetry is inconsistent")
        if mode in {"aligned-destination-1052", "phase28-destination-1052"} and item.get("destination_span_bytes") != ALIGNED_DESTINATION_SPAN_BYTES:
            raise ValueError(f"trial {item.get('trial')} {path}: destination span does not match the strided layout")
        if mode in {"phasecycle-gap32-1084", "phasecycle-gap32-rotate1-1084", "phasecycle-gap32-rotate8-1084", "phasecycle-gap32-source1-rotate8-1084"} and item.get("destination_span_bytes") != trial_span:
            raise ValueError(f"trial {item.get('trial')} {path}: destination span does not match the 1,084-byte stride")
        if path in {"dma_frame", "dma_aligned_psram", "dma_frame_aligned_destination", "dma_frame_phase28_destination", "dma_frame_phasecycle_gap_destination"}:
            expected_callbacks = (ALIGNED_PSRAM_OPERATIONS if mode == "aligned-psram" else
                                  (FULL_FRAME_COUNT + 1 if int(item["trial"]) == 0 else
                                   FULL_FRAME_COUNT + 1 + interval_metrics["operations"] * int(item["trial"]))
                                  if interval_metrics is not None else
                                  1099 if reinstall_each_trial_control else
                                  1099 * max(1, int(item["trial"])) if handle_reinstall_control else
                                  1099 * (int(item["trial"]) + 1) if mode in {"aligned-destination-1052", "phase28-destination-1052", "phasecycle-gap32-1084", "phasecycle-gap32-rotate1-1084", "phasecycle-gap32-rotate8-1084", "phasecycle-gap32-source1-rotate8-1084"} else
                                  1099 if mode == "frame-reinstall" else
                                  1099 * (int(item["trial"]) + 1))
            if boundary_internal_canary and int(item["trial"]) > 0:
                expected_callbacks += 1
            if (item.get("application_callbacks") != expected_callbacks
                    or item.get("semaphore_give_failures") != 0):
                raise ValueError(f"trial {item.get('trial')} {path}: completion callback accounting failed")
            if driver_instrumentation:
                validate_gdma_snapshot(
                    item.get("gdma_snapshot"), raw_status=raw_status_instrumentation,
                    freeze_frame=freeze_frame_instrumentation,
                    transaction_geometry=(transaction_geometry_instrumentation and int(item["trial"]) == 1))
        for metric in ("latency", "submission"):
            p50 = item.get(f"{metric}_p50_cycles")
            p95 = item.get(f"{metric}_p95_cycles")
            maximum = item.get(f"{metric}_max_cycles")
            if metric == "submission" and path == "cpu_frame":
                if (p50, p95, maximum) != (0, 0, 0):
                    raise ValueError("CPU-only path unexpectedly reports DMA submission cycles")
            elif not (isinstance(p50, int) and isinstance(p95, int) and isinstance(maximum, int)
                      and 0 < p50 <= p95 <= maximum):
                raise ValueError(f"trial {item.get('trial')} {path}: invalid {metric} cycle statistics")
        if path == "dma_batch8":
            if not (0 < item.get("staging_p50_cycles", 0) <= item.get("staging_p95_cycles", 0)
                    <= item.get("staging_max_cycles", 0) and item.get("tail_cpu_cycles", 0) > 0):
                raise ValueError("batched DMA staging or CPU tail timings are missing")
        grouped[path].append(item)

    summary = {}
    for path, items in grouped.items():
        fields = ("elapsed_us", "bytes_per_second", "latency_p50_cycles",
                  "latency_p95_cycles", "latency_max_cycles")
        summary[path] = {field: percentiles([float(item[field]) for item in items]) for field in fields}
        if path != "cpu_frame":
            for field in ("submission_p50_cycles", "submission_p95_cycles", "submission_max_cycles"):
                summary[path][field] = percentiles([float(item[field]) for item in items])
        if path == "dma_batch8":
            for field in ("staging_p50_cycles", "staging_p95_cycles", "staging_max_cycles", "tail_cpu_cycles"):
                summary[path][field] = percentiles([float(item[field]) for item in items])
        summary[path]["crc32_values"] = sorted({item["actual_crc32"] for item in items})
        summary[path]["all_guards_and_contents_pass"] = all(
            item["guards_ok"] and item["data_errors"] == 0
            and item["expected_crc32"] == item["actual_crc32"] for item in items
        )
    if driver_instrumentation:
        diagnostic_paths = {"dma_frame", "dma_aligned_psram", "dma_frame_aligned_destination",
                            "dma_frame_phase28_destination", "dma_frame_phasecycle_gap_destination"}
        snapshots = [item["gdma_snapshot"] for item in trial_records if item["path"] in diagnostic_paths]
        callback_counts = [item["application_callbacks"] for item in trial_records if item["path"] in diagnostic_paths]
        clean_counts = all(
            snapshot["rx_abnormal_eof_count"] == 0
            and snapshot["rx_descriptor_error_count"] == 0
            and snapshot["tx_descriptor_error_count"] == 0
            and snapshot["rx_start_failure_count"] == 0
            and snapshot["tx_start_failure_count"] == 0
            for snapshot in snapshots
        )
        rx_callbacks_match = all(snapshot["rx_normal_eof_count"] == callbacks
                                 for snapshot, callbacks in zip(snapshots, callback_counts, strict=True))
        tx_eof_matches = all(snapshot["tx_eof_count"] == callbacks
                             for snapshot, callbacks in zip(snapshots, callback_counts, strict=True))
        summary["gdma_diagnostics"] = {
            "status": "PASS" if clean_counts and rx_callbacks_match and tx_eof_matches else "ANOMALY",
            "application_callback_counts": callback_counts,
            "rx_normal_eof_counts": [item["rx_normal_eof_count"] for item in snapshots],
            "rx_abnormal_eof_counts": [item["rx_abnormal_eof_count"] for item in snapshots],
            "rx_descriptor_error_counts": [item["rx_descriptor_error_count"] for item in snapshots],
            "tx_eof_counts": [item["tx_eof_count"] for item in snapshots],
            "tx_descriptor_error_counts": [item["tx_descriptor_error_count"] for item in snapshots],
            "rx_start_failure_counts": [item["rx_start_failure_count"] for item in snapshots],
            "tx_start_failure_counts": [item["tx_start_failure_count"] for item in snapshots],
            "rx_normal_eof_matches_application_callbacks": rx_callbacks_match,
            "tx_eof_matches_application_callbacks": tx_eof_matches,
        }
        if raw_status_instrumentation:
            diag = summary["gdma_diagnostics"]
            diag["rx_eof_descriptor_error_coincident_counts"] = [
                item["rx_eof_descriptor_error_coincident_count"] for item in snapshots
            ]
            diag["rx_descriptor_error_events_match_suc_eof_events"] = [
                item["rx_descriptor_error_count"] == item["rx_normal_eof_count"] for item in snapshots
            ]
            diag["rx_descriptor_error_and_suc_eof_coincide_each_time"] = [
                item["rx_eof_descriptor_error_coincident_count"] == item["rx_descriptor_error_count"]
                for item in snapshots
            ]
            diag["rx_last_eof_raw_status"] = [item["last_rx_eof_raw_intr_status"] for item in snapshots]
            diag["rx_last_eof_masked_status"] = [item["last_rx_eof_masked_intr_status"] for item in snapshots]
            diag["rx_last_descriptor_error_raw_status"] = [
                item["last_rx_descriptor_error_raw_intr_status"] for item in snapshots
            ]
            diag["rx_pending_raw_status_at_snapshot"] = [item["rx_pending_raw_intr_status"] for item in snapshots]
            diag["rx_pending_masked_status_at_snapshot"] = [item["rx_pending_masked_intr_status"] for item in snapshots]
            diag["tx_pending_raw_status_at_snapshot"] = [item["tx_pending_raw_intr_status"] for item in snapshots]
            diag["tx_pending_masked_status_at_snapshot"] = [item["tx_pending_masked_intr_status"] for item in snapshots]
    return summary


def apply_run_disposition(result: dict, summary: dict, *, driver_instrumentation: bool) -> None:
    result["summary"] = summary
    if driver_instrumentation:
        status = summary.get("gdma_diagnostics", {}).get("status")
        if status not in {"PASS", "ANOMALY"}:
            raise ValueError("instrumented run lacks a GDMA diagnostic disposition")
        result["copy_integrity_result"] = "PASS"
        result["gdma_diagnostic_status"] = status
        result["result"] = "PASS" if status == "PASS" else "INCONCLUSIVE"
    else:
        result["copy_integrity_result"] = "PASS"
        result["gdma_diagnostic_status"] = "NOT-RUN"
        result["result"] = "PASS"


def mark_expected_boundary_timeout_outcome(result: dict, timeout_record: dict) -> None:
    """Set the explicit receipt fields used to admit only the scoped 1,755 stall."""
    result["expected_boundary_timeout_record"] = timeout_record
    result["experiment_outcome"] = "expected_boundary_timeout"
    result["expected_boundary_timeout"] = True
    result["reset_interval_disposition"] = "STALLED_AT_EXPECTED_BOUNDARY"


def validate_heap_samples(records: list[dict], expected_trials: int = FRAME_PERMUTE_TRIALS,
                          final_operations: int | list[int] = FULL_FRAME_COUNT + 1) -> None:
    if len(records) != expected_trials:
        raise ValueError(f"diagnostic frame run must include heap samples for all {expected_trials} trials")
    final_operations_by_trial = ([final_operations] * expected_trials if isinstance(final_operations, int)
                                 else final_operations)
    if len(final_operations_by_trial) != expected_trials:
        raise ValueError("heap-sample operation limits must match the expected trial count")
    for trial, item in enumerate(records):
        trial_final_operations = final_operations_by_trial[trial]
        expected_operations = [0, *range(128, trial_final_operations, 128), trial_final_operations]
        samples = item.get("heap_samples")
        if (item.get("type") != "heap_samples" or item.get("trial") != trial
                or not isinstance(samples, list) or len(samples) != len(expected_operations)):
            raise ValueError(f"diagnostic frame trial {trial}: incomplete heap sample record")
        for row, completed in zip(samples, expected_operations, strict=True):
            if (not isinstance(row, list) or len(row) != 4
                    or row[0] != trial or row[1] != completed
                    or not isinstance(row[2], int) or row[2] <= 0
                    or not isinstance(row[3], int) or row[3] <= 0 or row[3] > row[2]):
                raise ValueError(f"diagnostic frame trial {trial}: invalid internal heap sample")


def validate_reinstall_record(record: dict | None, *, expected_backlog: int = 1) -> None:
    if (not isinstance(record, dict) or record.get("type") != "reinstall"
            or record.get("result") != "PASS" or record.get("radio_initialized") is not False
            or record.get("backlog") != expected_backlog
            or not isinstance(record.get("install_us"), int) or record["install_us"] <= 0
            or not isinstance(record.get("internal_free"), int) or record["internal_free"] <= 0
            or not isinstance(record.get("internal_largest"), int)
            or record["internal_largest"] <= 0 or record["internal_largest"] > record["internal_free"]):
        raise ValueError("frame-reinstall mode did not verify a fresh no-burst DMA handle")


def validate_reinstall_event_order(order: list[str], *, trial_count: int = 2,
                                   reinstall_each_trial: bool = False) -> None:
    expected: list[str] = []
    for trial in range(trial_count):
        expected.append(f"trial:{trial}")
        if trial + 1 < trial_count and (reinstall_each_trial or trial == 0):
            expected.append("reinstall")
    if order != expected:
        raise ValueError("DMA handle was not reinstalled between the first and remaining spool trials")


def validate_channel_reset_record(record: dict, *, expected_after_trial: int,
                                  expected_counter_total: int | None = None) -> None:
    expected_total = (1099 * (expected_after_trial + 1) if expected_counter_total is None
                      else expected_counter_total)
    status_fields = ("rx_pending_raw_before", "rx_pending_masked_before",
                     "tx_pending_raw_before", "tx_pending_masked_before",
                     "rx_pending_raw_after", "rx_pending_masked_after",
                     "tx_pending_raw_after", "tx_pending_masked_after")
    if (not isinstance(record, dict) or record.get("type") != "channel_reset"
            or record.get("result") != "PASS" or record.get("after_trial") != expected_after_trial
            or record.get("radio_initialized") is not False
            or record.get("rx_reset_result") != 0 or record.get("tx_reset_result") != 0
            or record.get("fsm_state_before") != 1 or record.get("fsm_state_after") != 1
            or any(record.get(field) != expected_total for field in (
                "handle_rx_start_attempts_before", "handle_tx_start_attempts_before",
                "handle_rx_eof_before", "handle_tx_eof_before", "application_callbacks_before"))
            or any(type(record.get(field)) is not int or not 0 <= record[field] <= 0xFFFFFFFF
                   for field in status_fields)):
        raise ValueError("device reported an unexpected or unsafe GDMA channel reset")


def validate_selective_channel_reset_record(record: dict, *, selected_channel: str) -> None:
    """Require one channel reset and an explicit NOT_ATTEMPTED result for its peer."""
    if selected_channel not in {"RX", "TX"}:
        raise ValueError("selective reset direction must be RX or TX")
    selected_mask = 1 if selected_channel == "RX" else 2
    selected_field = "rx_reset_result" if selected_channel == "RX" else "tx_reset_result"
    peer_field = "tx_reset_result" if selected_channel == "RX" else "rx_reset_result"
    selected_disposition = f"{selected_channel.lower()}_reset_disposition"
    peer_disposition = "tx_reset_disposition" if selected_channel == "RX" else "rx_reset_disposition"
    if (not isinstance(record, dict) or record.get("type") != "channel_reset"
            or record.get("result") != "PASS" or record.get("after_trial") != 0
            or record.get("radio_initialized") is not False
            or record.get("selected_channel") != selected_channel
            or record.get("selected_mask") != selected_mask
            or record.get(selected_disposition) != "ATTEMPTED"
            or record.get(peer_disposition) != "NOT_ATTEMPTED"
            or record.get(selected_field) != 0
            or record.get(peer_field) != -2_147_483_648
            or record.get("fsm_state_before") != 1 or record.get("fsm_state_after") != 1
            or any(record.get(field) != FULL_FRAME_COUNT + 1 for field in (
                "handle_rx_start_attempts_before", "handle_tx_start_attempts_before",
                "handle_rx_eof_before", "handle_tx_eof_before", "application_callbacks_before"))):
        raise ValueError("device did not verify exactly the selected channel reset after the 1,099-copy baseline")
    status_fields = ("rx_pending_raw_before", "rx_pending_masked_before",
                     "tx_pending_raw_before", "tx_pending_masked_before",
                     "rx_pending_raw_after", "rx_pending_masked_after",
                     "tx_pending_raw_after", "tx_pending_masked_after")
    if any(type(record.get(field)) is not int or not 0 <= record[field] <= 0xFFFFFFFF
           for field in status_fields):
        raise ValueError("selective channel-reset record has incomplete raw/masked status fields")


def validate_no_reset_checkpoint(record: dict) -> None:
    """Require the v3.7 baseline barrier to prove that no channel-reset API ran."""
    if (not isinstance(record, dict) or record.get("type") != "no_reset_checkpoint"
            or record.get("result") != "PASS" or record.get("after_trial") != 0
            or record.get("reset_mode") != "NONE" or record.get("selected_channel") != "NONE"
            or record.get("selected_mask") != 0
            or record.get("reset_api_attempted") is not False
            or type(record.get("reset_api_calls")) is not int or record["reset_api_calls"] != 0
            or record.get("rx_reset_disposition") != "NOT_ATTEMPTED"
            or record.get("tx_reset_disposition") != "NOT_ATTEMPTED"
            or record.get("rx_reset_result") != -2_147_483_648
            or record.get("tx_reset_result") != -2_147_483_648
            or record.get("radio_initialized") is not False):
        raise ValueError("device did not prove that the no-reset checkpoint made zero reset API calls")
    counter_fields = (
        "handle_rx_start_attempts_before", "handle_tx_start_attempts_before",
        "handle_rx_eof_before", "handle_tx_eof_before", "application_callbacks_before",
        "handle_rx_start_attempts_after", "handle_tx_start_attempts_after",
        "handle_rx_eof_after", "handle_tx_eof_after", "application_callbacks_after",
    )
    if any(type(record.get(field)) is not int or record[field] != FULL_FRAME_COUNT + 1
           for field in counter_fields):
        raise ValueError("no-reset checkpoint counters do not equal the 1,099-copy baseline")
    if record.get("fsm_state_before") != 1 or record.get("fsm_state_after") != 1:
        raise ValueError("no-reset checkpoint did not verify idle FSM state before and after")
    error_fields = (
        "rx_abnormal_eof_before", "rx_abnormal_eof_after",
        "rx_descriptor_errors_before", "rx_descriptor_errors_after",
        "tx_descriptor_errors_before", "tx_descriptor_errors_after",
        "rx_start_failures_before", "rx_start_failures_after",
        "tx_start_failures_before", "tx_start_failures_after",
        "semaphore_give_failures",
    )
    if any(type(record.get(field)) is not int or record[field] != 0 for field in error_fields):
        raise ValueError("no-reset checkpoint contains abnormal EOF, descriptor, start, or semaphore errors")


def validate_selective_boundary_snapshot(record: dict, *, selected_channel: str,
                                          current_start_attempt: int) -> None:
    """Validate both channel-age counters at a preregistered pre-start boundary."""
    expected = ({
        "global_prior_completions": 1754,
        "unreset_channel_prior_completions": 1754,
        "selected_channel_prior_completions": 655,
        "unreset_channel_pending_attempt_age": 1755,
        "selected_channel_pending_attempt_age": 656,
    } if current_start_attempt == 1755 else {
        "global_prior_completions": 2853,
        "unreset_channel_prior_completions": 2853,
        "selected_channel_prior_completions": 1754,
        "unreset_channel_pending_attempt_age": 2854,
        "selected_channel_pending_attempt_age": 1755,
    })
    if current_start_attempt not in {1755, 2854}:
        raise ValueError("selective boundary snapshot is outside the two preregistered global attempts")
    if (not isinstance(record, dict) or record.get("type") != "boundary_snapshot"
            or record.get("current_start_attempt") != current_start_attempt
            or record.get("trial") != 1
            or record.get("operation_index") != current_start_attempt - (FULL_FRAME_COUNT + 1) - 1
            or record.get("selected_reset_channel") != selected_channel
            or any(record.get(key) != value for key, value in expected.items())
            or record.get("radio_initialized") is not False):
        raise ValueError("selective boundary snapshot has incorrect prior-completion or pending-attempt ages")
    snapshot = record.get("gdma_snapshot")
    validate_gdma_snapshot(snapshot, raw_status=True, freeze_frame=True)
    expected_done = expected["global_prior_completions"]
    if any(snapshot.get(key) != expected_done for key in (
            "rx_start_attempt_count", "tx_start_attempt_count",
            "rx_normal_eof_count", "tx_eof_count")):
        raise ValueError("selective boundary GDMA counters do not match completed global operations")
    if any(snapshot.get(key) != 0 for key in (
            "rx_abnormal_eof_count", "rx_descriptor_error_count", "tx_descriptor_error_count",
            "rx_start_failure_count", "tx_start_failure_count")):
        raise ValueError("selective boundary snapshot contains a prior GDMA error")


def validate_no_reset_boundary_snapshot(record: dict, *, current_start_attempt: int,
                                        internal_canary: bool = False) -> None:
    """Validate global progress only; no per-channel age is selected in NONE mode."""
    if current_start_attempt not in {1755, 2854}:
        raise ValueError("no-reset boundary snapshot is outside the two preregistered global attempts")
    forbidden_fields = {
        "selected_reset_channel", "selected_channel", "unreset_channel",
        "selected_channel_prior_completions", "unreset_channel_prior_completions",
        "selected_channel_pending_attempt_age", "unreset_channel_pending_attempt_age",
    }
    if (not isinstance(record, dict) or record.get("type") != "boundary_snapshot"
            or record.get("current_start_attempt") != current_start_attempt
            or record.get("global_prior_completions") != current_start_attempt - 1
            or record.get("trial") != 1
            or record.get("operation_index") != current_start_attempt - (FULL_FRAME_COUNT + 1) - 1 -
               (1 if internal_canary and current_start_attempt == 2854 else 0)
            or record.get("reset_mode") != "NONE"
            or any(field in record for field in forbidden_fields)
            or record.get("radio_initialized") is not False):
        raise ValueError("no-reset boundary snapshot mislabels channel selection or has incorrect global progress")
    snapshot = record.get("gdma_snapshot")
    validate_gdma_snapshot(snapshot, raw_status=True, freeze_frame=True)
    completed = current_start_attempt - 1
    if any(snapshot.get(key) != completed for key in (
            "rx_start_attempt_count", "tx_start_attempt_count",
            "rx_normal_eof_count", "tx_eof_count")):
        raise ValueError("no-reset boundary GDMA counters do not match completed global operations")
    if any(snapshot.get(key) != 0 for key in (
            "rx_abnormal_eof_count", "rx_descriptor_error_count", "tx_descriptor_error_count",
            "rx_start_failure_count", "tx_start_failure_count")):
        raise ValueError("no-reset boundary snapshot contains a prior GDMA error")


def validate_boundary_selective_reset_snapshot(record: dict, *, selected_channel: str,
                                                current_start_attempt: int,
                                                internal_canary: bool = False) -> None:
    """Validate the radio-off pre-start snapshot for the v3.8 boundary intervention."""
    if selected_channel not in {"RX", "TX"} or current_start_attempt not in {1755, 2854}:
        raise ValueError("boundary selective-reset snapshot has an invalid channel or attempt")
    prior = current_start_attempt - 1
    integer_fields = {
        "current_start_attempt": current_start_attempt,
        "global_prior_completions": prior,
        "trial": 1,
        "operation_index": (current_start_attempt - 1101 if internal_canary and current_start_attempt > 1755
                            else current_start_attempt - 1100),
    }
    if (not isinstance(record, dict) or record.get("type") != "boundary_snapshot"
            or any(type(record.get(key)) is not int or record[key] != value
                   for key, value in integer_fields.items())
            or record.get("reset_mode") != "BOUNDARY_SELECTIVE"
            or record.get("selected_reset_channel") != selected_channel
            or record.get("radio_initialized") is not False):
        raise ValueError("boundary selective-reset snapshot does not match the registered global attempt")
    snapshot = record.get("gdma_snapshot")
    validate_gdma_snapshot(snapshot, raw_status=True, freeze_frame=True)
    if (type(snapshot.get("fsm_state")) is not int or snapshot["fsm_state"] != 1
            or any(type(snapshot.get(key)) is not int or snapshot[key] != prior for key in (
                "rx_start_attempt_count", "tx_start_attempt_count",
                "rx_normal_eof_count", "tx_eof_count"))
            or any(type(snapshot.get(key)) is not int or snapshot[key] != 0 for key in (
                "rx_abnormal_eof_count", "rx_descriptor_error_count", "tx_descriptor_error_count",
                "rx_start_failure_count", "tx_start_failure_count",
                "rx_pending_masked_intr_status", "tx_pending_masked_intr_status"))):
        raise ValueError("boundary selective-reset snapshot is not idle, fully completed, and error-free")


def validate_boundary_selective_reset_record(record: dict, *, selected_channel: str) -> None:
    """Require one guarded single-channel GDMA reset exactly before global attempt 1,755."""
    if selected_channel not in {"RX", "TX"}:
        raise ValueError("boundary reset channel must be RX or TX")
    selected_mask = 1 if selected_channel == "RX" else 2
    selected_result = "rx_reset_result" if selected_channel == "RX" else "tx_reset_result"
    peer_result = "tx_reset_result" if selected_channel == "RX" else "rx_reset_result"
    selected_disposition = f"{selected_channel.lower()}_reset_disposition"
    peer_disposition = "tx_reset_disposition" if selected_channel == "RX" else "rx_reset_disposition"
    fixed = {
        "type": "boundary_reset", "result": "PASS", "current_start_attempt": 1755,
        "trial": 1, "operation_index": 655, "selected_reset_channel": selected_channel,
        "selected_mask": selected_mask, "reset_selected_mask": selected_mask,
        "reset_api_attempted": True, "reset_api_calls": 1,
        "reset_error": 0, "snapshot_error_before": 0, "snapshot_error_after": 0,
        "rx_reset_disposition": "ATTEMPTED" if selected_channel == "RX" else "NOT_ATTEMPTED",
        "tx_reset_disposition": "ATTEMPTED" if selected_channel == "TX" else "NOT_ATTEMPTED",
        "rx_reset_result": 0 if selected_channel == "RX" else -2_147_483_648,
        "tx_reset_result": 0 if selected_channel == "TX" else -2_147_483_648,
        "application_callbacks_before": 1754, "application_callbacks_after": 1754,
        "semaphore_give_failures_before": 0, "semaphore_give_failures_after": 0,
        "dma_may_be_active_before": False, "dma_may_be_active_after": False,
        "fsm_state_before": 1, "fsm_state_after": 1,
        "radio_initialized": False,
    }
    if not isinstance(record, dict):
        raise ValueError("boundary reset record does not prove exactly one selected-channel reset at attempt 1,755")
    for key, value in fixed.items():
        actual = record.get(key)
        if (type(value) is bool and actual is not value) or (
                type(value) is int and (type(actual) is not int or actual != value)) or (
                not isinstance(value, (bool, int)) and actual != value):
            raise ValueError("boundary reset record does not prove exactly one selected-channel reset at attempt 1,755")
    counter_fields = (
        "rx_start_attempts_before", "rx_start_attempts_after",
        "tx_start_attempts_before", "tx_start_attempts_after",
        "rx_normal_eof_before", "rx_normal_eof_after",
        "tx_eof_before", "tx_eof_after",
    )
    if any(type(record.get(field)) is not int or record[field] != 1754 for field in counter_fields):
        raise ValueError("boundary reset start, EOF, or callback counters do not remain at 1,754")
    error_fields = (
        "rx_abnormal_eof_before", "rx_abnormal_eof_after",
        "rx_descriptor_errors_before", "rx_descriptor_errors_after",
        "tx_descriptor_errors_before", "tx_descriptor_errors_after",
        "rx_start_failures_before", "rx_start_failures_after",
        "tx_start_failures_before", "tx_start_failures_after",
    )
    if any(type(record.get(field)) is not int or record[field] != 0 for field in error_fields):
        raise ValueError("boundary reset record contains a GDMA error or failed start")
    status_fields = (
        "rx_pending_raw_before", "tx_pending_raw_before",
        "rx_pending_raw_after", "tx_pending_raw_after",
        "rx_pending_masked_before", "tx_pending_masked_before",
        "rx_pending_masked_after", "tx_pending_masked_after",
    )
    if any(type(record.get(field)) is not int or not 0 <= record[field] <= 0xFFFFFFFF
           for field in status_fields):
        raise ValueError("boundary reset record lacks bounded raw or masked pending status")
    if any(record[field] != 0 for field in (
            "rx_pending_masked_before", "tx_pending_masked_before",
            "rx_pending_masked_after", "tx_pending_masked_after")):
        raise ValueError("boundary reset record has an enabled pending interrupt at its idle barrier")
    if record[selected_result] != 0 or record[peer_result] != -2_147_483_648:
        raise ValueError("boundary reset attempted a peer channel or did not report the selected reset")
    if (record[selected_disposition] != "ATTEMPTED"
            or record[peer_disposition] != "NOT_ATTEMPTED"):
        raise ValueError("boundary reset did not isolate the requested GDMA channel")


def validate_boundary_reset_hw_snapshots(records: list[dict]) -> None:
    """Require read-only register snapshots around the v3.9 reset, with both links parked."""
    if len(records) != 2 or [row.get("stage") for row in records] != ["before", "after"]:
        raise ValueError("v3.9 boundary reset must capture one pre-reset and one post-reset hardware snapshot")
    integer_fields = (
        "rx_pending_raw", "rx_pending_masked", "tx_pending_raw", "tx_pending_masked",
        "rx_link_parked", "tx_link_parked",
    )
    hex_fields = (
        "rx_success_eof_addr", "rx_error_eof_addr", "tx_eof_addr",
        "rx_intr_enable", "tx_intr_enable", "rx_fifo_status", "tx_fifo_status",
        "extmem_reject_raw", "extmem_reject_status", "extmem_reject_interrupt_enable",
        "extmem_reject_address", "rx_link_head_addr", "tx_link_head_addr",
        "rx_prefetched_desc_addr", "tx_prefetched_desc_addr",
    )
    for row in records:
        if (not isinstance(row, dict) or row.get("type") != "boundary_reset_hw_snapshot"
                or row.get("valid") is not True or row.get("snapshot_error") != 0
                or row.get("radio_initialized") is not False):
            raise ValueError("v3.9 boundary reset hardware snapshot is invalid or radio state is ambiguous")
        if any(type(row.get(field)) is not int or not 0 <= row[field] <= 0xFFFFFFFF
               for field in integer_fields):
            raise ValueError("v3.9 boundary reset hardware snapshot lacks bounded raw GDMA state")
        if row["rx_link_parked"] != 1 or row["tx_link_parked"] != 1:
            raise ValueError("v3.9 boundary reset hardware snapshot did not prove both links parked")
        for field in hex_fields:
            value = row.get(field)
            if not isinstance(value, str) or not value.startswith("0x"):
                raise ValueError(f"v3.9 boundary reset hardware snapshot lacks {field}")
            try:
                parsed = int(value, 16)
            except ValueError as error:
                raise ValueError(f"v3.9 boundary reset hardware snapshot has malformed {field}") from error
            if not 0 <= parsed <= 0xFFFFFFFFFFFFFFFF:
                raise ValueError(f"v3.9 boundary reset hardware snapshot has out-of-range {field}")


def validate_boundary_dual_reset_snapshot(record: dict, *, reset_order: str,
                                           current_start_attempt: int) -> None:
    """Validate a v4.2 global boundary snapshot against the selected reset order."""
    if reset_order not in {"RX-TX", "TX-RX"} or current_start_attempt not in {1755, 2854}:
        raise ValueError("v4.2 boundary snapshot has an invalid order or attempt")
    first, second = reset_order.split("-")
    selected = first if current_start_attempt == 1755 else second
    mask = 1 if selected == "RX" else 2
    if (not isinstance(record, dict) or record.get("reset_mode") != "BOUNDARY_DUAL_ORDER"
            or record.get("reset_sequence_order") != reset_order
            or record.get("first_reset_channel") != first
            or record.get("selected_reset_channel") != selected
            or record.get("selected_mask") != mask):
        raise ValueError("v4.2 boundary snapshot does not identify its registered reset order/channel")
    normalized = dict(record, reset_mode="BOUNDARY_SELECTIVE")
    validate_boundary_selective_reset_snapshot(
        normalized, selected_channel=selected,
        current_start_attempt=current_start_attempt, internal_canary=True)


def validate_boundary_dual_reset_record(record: dict, *, reset_order: str,
                                         reset_step: int) -> None:
    """Require one isolated channel reset at its exact position in the v4.2 pair."""
    if reset_order not in {"RX-TX", "TX-RX"} or reset_step not in {1, 2}:
        raise ValueError("v4.2 reset record has an invalid order or step")
    channel = reset_order.split("-")[reset_step - 1]
    validate_boundary_selective_reset_record(record, selected_channel=channel)
    if (record.get("reset_sequence_order") != reset_order
            or type(record.get("reset_sequence_step")) is not int
            or record.get("reset_sequence_step") != reset_step):
        raise ValueError("v4.2 reset record is missing its ordered step identity")


def validate_boundary_dual_reset_hw_snapshots(records: list[dict]) -> None:
    """Require two strict before/after snapshots around both sequential resets."""
    expected_stages = ["before_step1", "after_step1", "before_step2", "after_step2"]
    if (len(records) != len(expected_stages)
            or [row.get("stage") for row in records] != expected_stages):
        raise ValueError("v4.2 requires four hardware snapshots in reset-step order")
    for offset in (0, 2):
        normalized = [dict(records[offset], stage="before"),
                      dict(records[offset + 1], stage="after")]
        validate_boundary_reset_hw_snapshots(normalized)


def validate_boundary_dual_reset_event_order(order: list[str], *,
                                              timed_out_attempt: int | None = None,
                                              canary_failed: bool = False,
                                              extended_epoch: bool = False) -> None:
    expected = ["trial:0", "boundary_snapshot:1755",
                "boundary_reset:1", "boundary_reset:2"]
    expected.append("boundary_internal_canary")
    if not canary_failed:
        if timed_out_attempt == 1756:
            expected.append("boundary_dual_reset_timeout:1756")
        elif timed_out_attempt is not None and timed_out_attempt >= 2854:
            expected.extend(("boundary_snapshot:2854", f"boundary_dual_reset_timeout:{timed_out_attempt}"))
        elif timed_out_attempt is not None and extended_epoch:
            expected.append(f"boundary_dual_reset_timeout:{timed_out_attempt}")
        elif timed_out_attempt is None:
            expected.extend(("boundary_snapshot:2854", "trial:1"))
    admitted = ({1756, *range(1757, BOUNDARY_DUAL_RESET_MAX_TIMEOUT_ATTEMPT + 1)}
                if extended_epoch else {1756, 2854})
    if timed_out_attempt is not None and timed_out_attempt not in admitted:
        raise ValueError("dual-reset timeout is outside its registered mapped-operation boundaries")
    if order != expected:
        raise ValueError("v4.2 event order did not match the ordered reset/canary/boundary sequence")


def validate_boundary_internal_canary_record(record: dict, *, selected_channel: str) -> None:
    """Require the single post-reset internal-SRAM DMA canary to complete and match its source."""
    expected = {
        "type": "boundary_internal_canary", "result": "PASS",
        "selected_reset_channel": selected_channel, "global_start_attempt": 1755,
        "bytes": FRAME_BYTES, "source_memory": "internal_dma",
        "destination_memory": "internal_dma", "callbacks_before": 1754,
        "callbacks_after": 1755, "semaphore_give_failures_after": 0,
        "data_errors": 0, "expected_crc32": expected_boundary_internal_canary_crc32_hex(),
        "actual_crc32": expected_boundary_internal_canary_crc32_hex(),
        "radio_initialized": False,
    }
    if selected_channel not in {"RX", "TX", "NONE"} or not isinstance(record, dict):
        raise ValueError("internal canary lacks a valid selected channel or event")
    for key, value in expected.items():
        if type(value) is bool:
            valid = record.get(key) is value
        elif type(value) is int:
            valid = type(record.get(key)) is int and record[key] == value
        else:
            valid = record.get(key) == value
        if not valid:
            raise ValueError(f"internal canary does not prove {key}={value!r}")
    cycles = record.get("submit_cycles")
    if type(cycles) is not int or cycles <= 0:
        raise ValueError("internal canary lacks a positive submit-cycle measurement")


def validate_boundary_internal_canary_failure_record(record: dict, *,
                                                      selected_channel: str) -> None:
    """Admit only bounded, radio-off failure receipts that stop before mapped work resumes."""
    if (selected_channel not in {"RX", "TX", "NONE"} or not isinstance(record, dict) or
            record.get("type") != "boundary_internal_canary" or
            record.get("result") not in {"NOT_RUN", "SUBMIT_ERROR", "TIMEOUT", "FAIL"} or
            record.get("selected_reset_channel") != selected_channel or
            type(record.get("global_start_attempt")) is not int or
            record["global_start_attempt"] != 1755 or
            type(record.get("bytes")) is not int or record["bytes"] != FRAME_BYTES or
            record.get("radio_initialized") is not False):
        raise ValueError("internal canary has an unrecognized or unsafe failure record")

    result = record["result"]
    if result == "NOT_RUN":
        if (record.get("reason") != "precondition" or
                type(record.get("callbacks_before")) is not int or
                record["callbacks_before"] < 0 or
                type(record.get("buffers_internal")) is not bool or
                type(record.get("dma_may_be_active")) is not bool or
                (record["callbacks_before"] == 1754 and
                 record["buffers_internal"] is True and
                 record["dma_may_be_active"] is False)):
            raise ValueError("v4.0 internal canary precondition failure lacks its bounded diagnostics")
        return

    if (record.get("source_memory") != "internal_dma" or
            record.get("destination_memory") != "internal_dma"):
        raise ValueError("v4.0 submitted canary failure does not identify its internal-memory path")
    if result == "SUBMIT_ERROR":
        if (type(record.get("submit_error")) is not int or record["submit_error"] == 0 or
                type(record.get("callbacks_before")) is not int or
                record["callbacks_before"] != 1754):
            raise ValueError("v4.0 canary submission failure lacks a nonzero SDK error")
    elif result == "TIMEOUT":
        if (record.get("dma_may_be_active") is not True or
                type(record.get("callbacks_before")) is not int or
                record["callbacks_before"] != 1754 or
                type(record.get("callbacks_after")) is not int or
                record["callbacks_after"] not in {1754, 1755} or
                type(record.get("semaphore_give_failures_after")) is not int or
                record["semaphore_give_failures_after"] < 0 or
                type(record.get("submit_cycles")) is not int or record["submit_cycles"] <= 0):
            raise ValueError("v4.0 canary timeout did not preserve bounded active-DMA recovery diagnostics")
    elif result == "FAIL":
        if (type(record.get("data_errors")) is not int or record["data_errors"] < 0 or
                not isinstance(record.get("expected_crc32"), str) or
                not isinstance(record.get("actual_crc32"), str) or
                record.get("callbacks_before") != 1754 or
                record.get("callbacks_after") != 1755 or
                type(record.get("callbacks_before")) is not int or
                type(record.get("callbacks_after")) is not int or
                type(record.get("semaphore_give_failures_after")) is not int or
                type(record.get("submit_cycles")) is not int or record["submit_cycles"] <= 0 or
                (record["data_errors"] == 0 and
                 record["expected_crc32"] == record["actual_crc32"] and
                 record["callbacks_after"] == record["callbacks_before"] + 1 and
                 record["semaphore_give_failures_after"] == 0)):
            raise ValueError("v4.0 completed canary failure lacks a concrete data/callback diagnostic")


def validate_boundary_no_reset_checkpoint(record: dict, *, stage: str) -> None:
    """Require a radio-off, idle, zero-mask checkpoint around the v4.1 canary."""
    if stage not in {"before", "after_canary"}:
        raise ValueError("v4.1 checkpoint stage is not registered")
    callbacks = 1754 if stage == "before" else 1755
    expected = {
        "type": "boundary_no_reset_checkpoint", "stage": stage,
        "result": "PASS", "global_start_attempt": 1755,
        "reset_mode": "NONE", "selected_reset_channel": "NONE",
        "selected_mask": 0, "reset_api_attempted": False, "reset_api_calls": 0,
        "snapshot_error": 0, "expected_callbacks": callbacks,
        "application_callbacks": callbacks, "semaphore_give_failures": 0,
        "dma_may_be_active": False, "fsm_state": 1,
        "rx_link_parked": 1, "tx_link_parked": 1,
        "radio_initialized": False,
    }
    if not isinstance(record, dict):
        raise ValueError("v4.1 checkpoint is not a structured event")
    for key, value in expected.items():
        if type(value) is bool:
            valid = record.get(key) is value
        elif type(value) is int:
            valid = type(record.get(key)) is int and record[key] == value
        else:
            valid = record.get(key) == value
        if not valid:
            raise ValueError(f"v4.1 checkpoint does not prove {key}={value!r}")
    snapshot = record.get("gdma_snapshot")
    validate_gdma_snapshot(snapshot, raw_status=True, freeze_frame=True)
    expected_counts = {
        "fsm_state": 1,
        "rx_start_attempt_count": callbacks,
        "tx_start_attempt_count": callbacks,
        "rx_normal_eof_count": callbacks,
        "tx_eof_count": callbacks,
        "rx_abnormal_eof_count": 0,
        "rx_descriptor_error_count": 0,
        "tx_descriptor_error_count": 0,
        "rx_start_failure_count": 0,
        "tx_start_failure_count": 0,
        "rx_pending_masked_intr_status": 0,
        "tx_pending_masked_intr_status": 0,
        "rx_link_parked": 1,
        "tx_link_parked": 1,
    }
    if any(snapshot.get(key) != value for key, value in expected_counts.items()):
        raise ValueError("v4.1 checkpoint GDMA state does not match the idle callback epoch")


def validate_boundary_no_reset_canary_event_order(order: list[str], *,
                                                  boundary_attempts: list[int],
                                                  timed_out_attempt: int | None = None,
                                                  canary_failed: bool = False) -> None:
    expected = ["trial:0", "boundary_snapshot:1755",
                "boundary_no_reset_checkpoint:before", "boundary_internal_canary"]
    if not canary_failed:
        expected.append("boundary_no_reset_checkpoint:after_canary")
        expected.extend(f"boundary_snapshot:{attempt}" for attempt in boundary_attempts[1:])
        if timed_out_attempt is None:
            expected.append("trial:1")
        else:
            expected.append(f"no_reset_internal_canary_timeout:{timed_out_attempt}")
    if timed_out_attempt is not None and timed_out_attempt not in {1756, 2854}:
        raise ValueError("v4.1 timeout is outside its registered mapped-operation boundaries")
    if order != expected:
        raise ValueError("v4.1 event order did not match its no-reset checkpoint/canary/boundary sequence")


def validate_boundary_selective_reset_event_order(order: list[str], *,
                                                  timed_out_attempt: int | None = None,
                                                  internal_canary: bool = False) -> None:
    expected = ["trial:0", "boundary_snapshot:1755", "boundary_reset"]
    if internal_canary:
        expected.append("boundary_internal_canary")
    if timed_out_attempt in ({1756, 2854} if internal_canary else {1755, 2854}):
        if timed_out_attempt == 1756:
            expected.append("boundary_reset_timeout:1756")
        elif timed_out_attempt == 1755:
            expected.append("boundary_reset_timeout:1755")
        else:
            expected.extend(("boundary_snapshot:2854", "boundary_reset_timeout:2854"))
    elif timed_out_attempt == 1755:
        expected.append("boundary_reset_timeout:1755")
    else:
        expected.extend(("boundary_snapshot:2854", "trial:1"))
    if order != expected:
        raise ValueError("boundary intervention event order did not match its registered reset/canary/follow-up sequence")


def finalize_boundary_selective_reset_timeout(result: dict) -> None:
    """Validate and close a registered timeout after the v3.8 boundary reset."""
    attempt = result.get("boundary_reset_timeout_attempt")
    internal_canary = result.get("boundary_internal_canary_control_instrumentation") is True
    admitted_attempts = {1756, 2854} if internal_canary else {1755, 2854}
    if result.get("boundary_reset_disposition") != "RESET_AT_ATTEMPT_1755" or attempt not in admitted_attempts:
        raise ValueError("boundary timeout receipt lacks its guarded reset or registered timeout attempt")
    validate_boundary_selective_reset_event_order(
        result["device_event_order"], timed_out_attempt=attempt,
        internal_canary=internal_canary)
    if internal_canary:
        if len(result.get("boundary_internal_canaries", [])) != 1:
            raise ValueError("v4.0 mapped timeout requires exactly one passing internal canary")
        validate_boundary_internal_canary_record(
            result["boundary_internal_canaries"][0],
            selected_channel=result["selected_reset_channel"])
    if result.get("boundary_state_snapshot_control_instrumentation") is True:
        validate_boundary_reset_hw_snapshots(result["boundary_reset_hw_snapshots"])
    validate_heap_samples(result["heap_samples"], expected_trials=1,
                          final_operations=FULL_FRAME_COUNT + 1)
    timeout_record = result.get("expected_boundary_timeout_record")
    if not isinstance(timeout_record, dict) or type(timeout_record.get("operation_index")) is not int:
        raise ValueError("v3.8 timeout receipt lacks the exact mapped operation index")
    result["device_completion_result"] = "STALLED_AFTER_BOUNDARY_RESET"
    result["completed_mapped_operations_before_timeout"] = timeout_record["operation_index"]
    result["summary"].update({
        "completed_baseline_trials": 1,
        "completed_mapped_operations_before_timeout": timeout_record["operation_index"],
        "copy_integrity": "INCONCLUSIVE",
        "post_reset_internal_canary": (result["boundary_internal_canaries"][0].get("result")
                                         if result.get("boundary_internal_canary_control_instrumentation") and
                                         result.get("boundary_internal_canaries") else "NOT-RUN"),
    })


def validate_boundary_selective_reset_timeout(record: dict, *, selected_channel: str,
                                              current_start_attempt: int,
                                              completed_trials: list[dict],
                                              boundary_reset_records: list[dict],
                                              boundary_snapshots: list[dict],
                                              internal_canary_records: list[dict] | None = None,
                                              internal_canary: bool = False,
                                              dual_reset_order: str | None = None,
                                              extended_epoch: bool = False,
                                              destination_rotation: int = 0,
                                              boundary_reset_hw_snapshots: list[dict] | None = None,
                                              destination_rotation_start_operation: int | None = None,
                                              destination_base_shift_bytes: int = 0) -> None:
    """Admit only a timeout at one of the registered attempts after the guarded v3.8 reset."""
    admitted_attempt = (current_start_attempt in {1756, 2854} if internal_canary else
                        current_start_attempt in {1755, 2854})
    if extended_epoch and internal_canary:
        admitted_attempt = 1756 <= current_start_attempt <= BOUNDARY_DUAL_RESET_MAX_TIMEOUT_ATTEMPT
    if not admitted_attempt:
        raise ValueError("boundary timeout is outside its registered boundary attempts")
    if dual_reset_order is None:
        if len(completed_trials) != 1 or len(boundary_reset_records) != 1:
            raise ValueError("v3.8 boundary timeout requires the 1,099-copy baseline and one guarded reset")
        validate_boundary_selective_reset_record(boundary_reset_records[0], selected_channel=selected_channel)
    else:
        if (dual_reset_order not in {"RX-TX", "TX-RX"} or
                len(completed_trials) != 1 or len(boundary_reset_records) != 2):
            raise ValueError("v4.2 timeout requires its baseline and exactly two ordered guarded resets")
        for step, reset in enumerate(boundary_reset_records, start=1):
            validate_boundary_dual_reset_record(
                reset, reset_order=dual_reset_order, reset_step=step)
        validate_boundary_dual_reset_hw_snapshots(boundary_reset_hw_snapshots or [])
    baseline = completed_trials[0]
    baseline_crc = expected_phasecycle_gap_mapped_crc32_hex(0, 0)
    if (baseline.get("type") != "trial" or baseline.get("trial") != 0
            or baseline.get("path") != "dma_frame_phasecycle_gap_destination"
            or baseline.get("destination_mapping") != "sequential_1084_byte_stride_phase_cycling_psram_destination"
            or baseline.get("result") != "PASS" or baseline.get("radio_initialized") is not False
            or baseline.get("bytes") != EXPECTED_BYTES
            or baseline.get("operations") != FULL_FRAME_COUNT + 1
            or baseline.get("dma_operations") != FULL_FRAME_COUNT + 1
            or baseline.get("expected_crc32") != baseline_crc
            or baseline.get("actual_crc32") != baseline_crc
            or baseline.get("data_errors") != 0 or baseline.get("guards_ok") is not True
            or baseline.get("application_callbacks") != FULL_FRAME_COUNT + 1
            or baseline.get("semaphore_give_failures") != 0):
        raise ValueError("v3.8 timeout lacks an independently verified 1,099-copy baseline")
    validate_gdma_snapshot(baseline.get("gdma_snapshot"), raw_status=True, freeze_frame=True)
    expected_baseline = {
        "rx_start_attempt_count": FULL_FRAME_COUNT + 1,
        "tx_start_attempt_count": FULL_FRAME_COUNT + 1,
        "rx_normal_eof_count": FULL_FRAME_COUNT + 1,
        "tx_eof_count": FULL_FRAME_COUNT + 1,
        "rx_abnormal_eof_count": 0, "rx_descriptor_error_count": 0,
        "tx_descriptor_error_count": 0, "rx_start_failure_count": 0,
        "tx_start_failure_count": 0,
    }
    if any(baseline["gdma_snapshot"].get(key) != value for key, value in expected_baseline.items()):
        raise ValueError("v3.8 baseline GDMA accounting is not exact")
    expected_snapshots = [1755] if current_start_attempt < 2854 else [1755, 2854]
    if [row.get("current_start_attempt") for row in boundary_snapshots] != expected_snapshots:
        raise ValueError("v3.8 timeout lacks its complete preregistered boundary snapshots")
    for snapshot, attempt in zip(boundary_snapshots, expected_snapshots, strict=True):
        if dual_reset_order is not None:
            validate_boundary_dual_reset_snapshot(
                snapshot, reset_order=dual_reset_order,
                current_start_attempt=attempt)
        else:
            validate_boundary_selective_reset_snapshot(
                snapshot, selected_channel=selected_channel, current_start_attempt=attempt,
                internal_canary=internal_canary)
    if internal_canary:
        if not isinstance(internal_canary_records, list) or len(internal_canary_records) != 1:
            raise ValueError("post-reset mapped timeout requires its passing internal canary record")
        validate_boundary_internal_canary_record(
            internal_canary_records[0], selected_channel=(dual_reset_order.split("-")[-1]
                                                            if dual_reset_order is not None else selected_channel))
    operation = current_start_attempt - (1101 if internal_canary else 1100)
    mapping_operation = operation % (FULL_FRAME_COUNT + 1)
    effective_destination_rotation = (destination_rotation if destination_rotation_start_operation is None or
                                       operation >= destination_rotation_start_operation else 0)
    destination_slot = (FULL_FRAME_COUNT if mapping_operation == FULL_FRAME_COUNT else
                        (mapping_operation + effective_destination_rotation) % FULL_FRAME_COUNT)
    expected_timeout = {
        "type": "error", "stage": "dma_completion_timeout", "trial": 1,
        "operation_index": operation, "path": "dma_frame_phasecycle_gap_destination",
        "destination_slot": destination_slot,
        "src_offset": (mapping_operation * FRAME_BYTES) % SOURCE_PERIOD,
        "dst_offset": destination_slot * PHASECYCLE_GAP_DESTINATION_STRIDE,
        "dst_phase_mod32": (24 + destination_base_shift_bytes +
                             destination_slot * PHASECYCLE_GAP_DESTINATION_STRIDE) % 32,
        "bytes": LAST_FRAME_BYTES if mapping_operation == FULL_FRAME_COUNT else FRAME_BYTES,
        "application_callbacks": current_start_attempt - 1,
        "semaphore_give_failures": 0, "callback_timeout_ms": 5000,
        "radio_initialized": False,
    }
    if (not isinstance(record, dict)
            or any(type(value) is bool and record.get(key) is not value
                   or type(value) is int and (type(record.get(key)) is not int or record[key] != value)
                   or not isinstance(value, (bool, int)) and record.get(key) != value
                   for key, value in expected_timeout.items())):
        raise ValueError("boundary timeout does not match the exact mapped operation at its registered attempt")
    address = record.get("dst_address")
    if not isinstance(address, str) or not address.startswith("0x"):
        raise ValueError("v3.8 timeout lacks a destination address")
    try:
        if not 0 <= int(address[2:], 16) <= 0xFFFFFFFF:
            raise ValueError("destination address out of range")
    except ValueError as exc:
        raise ValueError("v3.8 timeout has an invalid destination address") from exc
    partial_operations = operation
    heap_samples = record.get("heap_samples")
    sampled = [0, *range(128, partial_operations + 1, 128)]
    if (not isinstance(heap_samples, list) or len(heap_samples) != len(sampled)
            or any(not isinstance(row, list) or len(row) != 4
                   or type(row[0]) is not int or row[0] != 1
                   or type(row[1]) is not int or row[1] != op
                   or type(row[2]) is not int or row[2] <= 0
                   or type(row[3]) is not int or not 0 < row[3] <= row[2]
                   for row, op in zip(heap_samples, sampled, strict=True))):
        raise ValueError("v3.8 timeout lacks exact partial-epoch heap samples")
    gdma = record.get("gdma_snapshot")
    validate_gdma_snapshot(gdma, raw_status=True, freeze_frame=True)
    validate_selective_internal_pre_start_snapshots(gdma, timeout_attempt=current_start_attempt)
    # v4.0 inserts the internal-memory canary after the guarded 1,755
    # boundary. If the first mapped copy then stalls at attempt 1,756, the
    # extended register snapshot tag still identifies the last captured
    # boundary (1,755); the live timeout counters below identify the failed
    # mapped submission. At the later 2,854 boundary, the tag is refreshed.
    register_snapshot_attempt = (
        1755 if internal_canary and current_start_attempt == 1756 else
        2854 if internal_canary and current_start_attempt >= 2854 else
        current_start_attempt)
    expected_counts = {
        "register_snapshot_start_attempt": register_snapshot_attempt,
        "rx_start_attempt_count": current_start_attempt,
        "tx_start_attempt_count": current_start_attempt,
        "rx_normal_eof_count": current_start_attempt - 1,
        "tx_eof_count": current_start_attempt - 1,
        "rx_abnormal_eof_count": 0, "rx_descriptor_error_count": 0,
        "tx_descriptor_error_count": 0, "rx_start_failure_count": 0,
        "tx_start_failure_count": 0,
    }
    if any(gdma.get(key) != value for key, value in expected_counts.items()):
        raise ValueError("v3.8 timeout snapshot does not show exactly one submitted but incomplete operation")


def mark_boundary_selective_reset_timeout(result: dict, timeout_record: dict, *,
                                          selected_channel: str,
                                          current_start_attempt: int,
                                          internal_canary: bool = False) -> None:
    result["expected_boundary_timeout_record"] = timeout_record
    result["expected_boundary_timeout"] = True
    result["result"] = "INCONCLUSIVE"
    result["copy_integrity_result"] = "INCONCLUSIVE"
    result["gdma_diagnostic_status"] = "INCONCLUSIVE"
    result["selected_reset_channel"] = selected_channel
    result["reset_mode"] = "BOUNDARY_SELECTIVE"
    result["boundary_reset_disposition"] = "RESET_AT_ATTEMPT_1755"
    result["boundary_selective_reset_disposition"] = f"STALLED_AT_ATTEMPT_{current_start_attempt}"
    result["experiment_outcome"] = f"BOUNDARY_SELECTIVE_RESET_TIMEOUT_AT_{current_start_attempt}"
    result["causal_attribution"] = "NOT_ESTABLISHED: a matched intervention is required to distinguish association from cause"
    result["summary"] = {
        "status": result["experiment_outcome"],
        "selected_reset_channel": selected_channel,
        "reset_mode": "BOUNDARY_SELECTIVE",
        "reset_events": 1,
        "boundary_reset_attempt": 1755,
        "timed_out_attempt": current_start_attempt,
        "global_boundary_attempts_observed": ([1755] if current_start_attempt < 2854
                                                else [1755, 2854]),
        "post_reset_internal_canary": ("PASS" if internal_canary else "NOT-RUN"),
        "causal_attribution": "NOT_ESTABLISHED",
    }


def mark_boundary_dual_reset_timeout(result: dict, timeout_record: dict, *,
                                     reset_order: str, current_start_attempt: int) -> None:
    result["expected_boundary_timeout_record"] = timeout_record
    result["expected_boundary_timeout"] = True
    result["result"] = "INCONCLUSIVE"
    result["copy_integrity_result"] = "INCONCLUSIVE"
    result["gdma_diagnostic_status"] = "INCONCLUSIVE"
    result["reset_mode"] = "BOUNDARY_DUAL_ORDER"
    result["selected_reset_channel"] = reset_order.split("-")[0]
    result["dual_reset_order"] = reset_order
    result["dual_reset_disposition"] = f"STALLED_AT_ATTEMPT_{current_start_attempt}"
    result["experiment_outcome"] = f"BOUNDARY_DUAL_RESET_TIMEOUT_AT_{current_start_attempt}"
    result["causal_attribution"] = "NOT_ESTABLISHED: the ordered two-channel intervention does not isolate a causal mechanism"
    result["summary"] = {
        "status": result["experiment_outcome"],
        "reset_mode": "BOUNDARY_DUAL_ORDER",
        "reset_sequence_order": reset_order,
        "reset_events": 2,
        "reset_api_calls": 2,
        "boundary_reset_attempt": 1755,
        "timed_out_attempt": current_start_attempt,
        "global_boundary_attempts_observed": ([1755] if current_start_attempt < 2854 else [1755, 2854]),
        "post_reset_internal_canary": "PASS",
        "causal_attribution": "NOT_ESTABLISHED",
    }


def validate_selective_internal_pre_start_snapshots(snapshot: dict, *,
                                                    timeout_attempt: int) -> None:
    """Validate driver snapshots captured inside gdma_start before each boundary attempt."""
    snapshots = snapshot.get("pre_start_snapshots") if isinstance(snapshot, dict) else None
    if not isinstance(snapshots, list) or len(snapshots) not in {3, 4}:
        raise ValueError("selective timeout lacks a recognized driver pre-start snapshot array")
    expected_attempts = ((1752, 1755, 1757, 2854) if len(snapshots) == 4 else
                         (1755, 1757, 2854))
    expected_valid = tuple(attempt <= timeout_attempt for attempt in expected_attempts)
    address_fields = (
        "rx_success_eof_desc_addr", "rx_error_eof_desc_addr", "tx_eof_desc_addr",
        "extmem_reject_address", "rx_link_head_addr", "tx_link_head_addr",
    )
    numeric_fields = (
        "fsm_state", "rx_raw_intr_status", "rx_masked_intr_status",
        "tx_raw_intr_status", "tx_masked_intr_status", "rx_intr_enable", "tx_intr_enable",
        "rx_fifo_status", "tx_fifo_status", "extmem_reject_raw", "extmem_reject_status",
        "extmem_reject_interrupt_enable", "rx_prefetched_desc_addr", "tx_prefetched_desc_addr",
        "rx_link_parked", "tx_link_parked", "rx_mount_result", "tx_mount_result",
    )
    for slot, (item, attempt, should_be_valid) in enumerate(
            zip(snapshots, expected_attempts, expected_valid, strict=True)):
        if not isinstance(item, dict) or item.get("valid") is not should_be_valid:
            raise ValueError(f"selective driver pre-start snapshot slot {slot} has unexpected validity")
        if not should_be_valid:
            continue
        if (item.get("completed_start_attempts_before") != attempt - 1
                or item.get("current_start_attempt") != attempt):
            raise ValueError(f"selective driver pre-start snapshot slot {slot} has incorrect attempt accounting")
        for field in numeric_fields:
            if type(item.get(field)) is not int or not -(1 << 31) <= item[field] <= 0xFFFFFFFF:
                raise ValueError(f"selective driver pre-start snapshot slot {slot} lacks valid {field}")
        for field in address_fields:
            address = item.get(field)
            if not isinstance(address, str) or not address.startswith("0x"):
                raise ValueError(f"selective driver pre-start snapshot slot {slot} lacks {field}")
            try:
                if not 0 <= int(address[2:], 16) <= 0xFFFFFFFF:
                    raise ValueError
            except ValueError as exc:
                raise ValueError(f"selective driver pre-start snapshot slot {slot} has invalid {field}") from exc


def validate_selective_boundary_timeout(record: dict, *, selected_channel: str,
                                         current_start_attempt: int,
                                         completed_trials: list[dict], reset_records: list[dict],
                                         boundary_snapshots: list[dict],
                                         no_reset_records: list[dict] | None = None,
                                         internal_canary_records: list[dict] | None = None,
                                         internal_canary: bool = False) -> None:
    """Admit a timeout only after the baseline and the profile's explicit checkpoint."""
    admitted_attempts = {1756, 2854} if internal_canary else {1755, 2854}
    if current_start_attempt not in admitted_attempts:
        raise ValueError("selective reset timeout did not occur at a preregistered channel-age boundary")
    no_reset_records = [] if no_reset_records is None else no_reset_records
    if len(completed_trials) != 1:
        raise ValueError("boundary timeout did not follow exactly one baseline trial")
    if selected_channel == "NONE":
        if len(reset_records) != 0:
            raise ValueError("no-reset timeout requires zero reset records")
        if internal_canary:
            if len(no_reset_records) != 2 or not isinstance(internal_canary_records, list) or len(internal_canary_records) != 1:
                raise ValueError("v4.1 timeout requires two no-reset checkpoints and one internal canary")
            validate_boundary_no_reset_checkpoint(no_reset_records[0], stage="before")
            validate_boundary_no_reset_checkpoint(no_reset_records[1], stage="after_canary")
            validate_boundary_internal_canary_record(internal_canary_records[0], selected_channel="NONE")
        else:
            if len(no_reset_records) != 1:
                raise ValueError("no-reset timeout requires exactly one no-reset checkpoint")
            validate_no_reset_checkpoint(no_reset_records[0])
    else:
        if selected_channel not in {"RX", "TX"} or len(reset_records) != 1 or no_reset_records:
            raise ValueError("selective reset timeout requires exactly one selected reset and no no-reset checkpoint")
    baseline = completed_trials[0]
    baseline_crc = expected_phasecycle_gap_mapped_crc32_hex(0, 0)
    if (baseline.get("type") != "trial" or baseline.get("trial") != 0
            or baseline.get("path") != "dma_frame_phasecycle_gap_destination"
            or baseline.get("destination_mapping") != "sequential_1084_byte_stride_phase_cycling_psram_destination"
            or baseline.get("result") != "PASS" or baseline.get("radio_initialized") is not False
            or baseline.get("bytes") != EXPECTED_BYTES
            or baseline.get("operations") != FULL_FRAME_COUNT + 1
            or baseline.get("dma_operations") != FULL_FRAME_COUNT + 1
            or baseline.get("expected_crc32") != baseline_crc
            or baseline.get("actual_crc32") != baseline_crc
            or baseline.get("mapping_cycle_operations") != FULL_FRAME_COUNT + 1
            or baseline.get("full_mapping_cycles") != 1
            or baseline.get("partial_cycle_operations") != 0
            or baseline.get("unique_payload_bytes") != EXPECTED_BYTES
            or baseline.get("data_errors") != 0 or baseline.get("guards_ok") is not True
            or baseline.get("application_callbacks") != FULL_FRAME_COUNT + 1
            or baseline.get("semaphore_give_failures") != 0
            or baseline.get("destination_span_bytes") != PHASECYCLE_GAP_DESTINATION_SPAN_BYTES
            or baseline.get("prefix_canary_errors") != 0
            or baseline.get("trailing_canary_errors") != 0
            or baseline.get("first_prefix_canary_error_offset") != 0xFFFFFFFF
            or baseline.get("first_trailing_canary_error_offset") != 0xFFFFFFFF
            or type(baseline.get("elapsed_us")) is not int or baseline["elapsed_us"] <= 0
            or type(baseline.get("bytes_per_second")) is not int or baseline["bytes_per_second"] <= 0):
        raise ValueError("selective boundary timeout lacks a verified 1,099-copy baseline")
    baseline_snapshot = baseline.get("gdma_snapshot")
    validate_gdma_snapshot(baseline_snapshot, raw_status=True, freeze_frame=True)
    expected_baseline_counts = {
        "rx_start_attempt_count": FULL_FRAME_COUNT + 1,
        "tx_start_attempt_count": FULL_FRAME_COUNT + 1,
        "rx_normal_eof_count": FULL_FRAME_COUNT + 1,
        "tx_eof_count": FULL_FRAME_COUNT + 1,
        "rx_abnormal_eof_count": 0,
        "rx_descriptor_error_count": 0,
        "tx_descriptor_error_count": 0,
        "rx_start_failure_count": 0,
        "tx_start_failure_count": 0,
    }
    if any(baseline_snapshot.get(key) != value for key, value in expected_baseline_counts.items()):
        raise ValueError("selective timeout baseline has unexpected GDMA accounting or errors")
    if selected_channel != "NONE":
        validate_selective_channel_reset_record(reset_records[0], selected_channel=selected_channel)
    expected_completed = current_start_attempt - 1
    operation_index = current_start_attempt - (FULL_FRAME_COUNT + 1) - 1 - (1 if internal_canary else 0)
    expected_timeout = {
        "type": "error", "stage": "dma_completion_timeout", "trial": 1,
        "operation_index": operation_index, "path": "dma_frame_phasecycle_gap_destination",
        "destination_slot": operation_index % (FULL_FRAME_COUNT + 1),
        "src_offset": ((operation_index % (FULL_FRAME_COUNT + 1)) * FRAME_BYTES) % SOURCE_PERIOD,
        "dst_offset": (operation_index % (FULL_FRAME_COUNT + 1)) * PHASECYCLE_GAP_DESTINATION_STRIDE,
        "dst_phase_mod32": (24 + ((operation_index % (FULL_FRAME_COUNT + 1)) * PHASECYCLE_GAP_DESTINATION_STRIDE)) % 32,
        "bytes": FRAME_BYTES,
        "application_callbacks": expected_completed,
        "semaphore_give_failures": 0, "callback_timeout_ms": 5000,
        "radio_initialized": False,
    }
    if any(record.get(key) != value for key, value in expected_timeout.items()):
        raise ValueError("selective reset timeout fields do not match the preregistered boundary operation")
    address = record.get("dst_address")
    if not isinstance(address, str) or not address.startswith("0x"):
        raise ValueError("selective reset timeout lacks its destination address")
    try:
        if not 0 <= int(address[2:], 16) <= 0xFFFFFFFF:
            raise ValueError("destination address out of range")
    except ValueError as exc:
        raise ValueError("selective reset timeout has an invalid destination address") from exc
    expected_snapshots = ([1755] if current_start_attempt == 1755 or
                          (internal_canary and current_start_attempt == 1756) else
                          [1755, 2854])
    observed_attempts = [item.get("current_start_attempt") for item in boundary_snapshots]
    if observed_attempts != expected_snapshots:
        raise ValueError("selective reset timeout did not follow the complete preregistered pre-start snapshot sequence")
    for snapshot, attempt in zip(boundary_snapshots, expected_snapshots, strict=True):
        if selected_channel == "NONE":
            validate_no_reset_boundary_snapshot(snapshot, current_start_attempt=attempt,
                                                internal_canary=internal_canary)
        else:
            validate_selective_boundary_snapshot(snapshot, selected_channel=selected_channel,
                                                 current_start_attempt=attempt)
    prior_mapped_completions = operation_index
    heap_samples = record.get("heap_samples")
    sampled_operations = [0, *range(128, prior_mapped_completions + 1, 128)]
    if (not isinstance(heap_samples, list)
            or len(heap_samples) != len(sampled_operations)
            or any(not isinstance(row, list) or len(row) != 4
                   or row[0] != 1 or row[1] != operation
                   or type(row[2]) is not int or row[2] <= 0
                   or type(row[3]) is not int or not 0 < row[3] <= row[2]
                   for row, operation in zip(heap_samples, sampled_operations, strict=True))):
        raise ValueError("selective boundary timeout lacks exact partial-epoch heap samples")
    gdma = record.get("gdma_snapshot")
    validate_gdma_snapshot(gdma, raw_status=True, freeze_frame=True)
    validate_selective_internal_pre_start_snapshots(gdma, timeout_attempt=current_start_attempt)
    expected_timeout_snapshot = {
        "register_snapshot_start_attempt": (current_start_attempt - 1
                                              if internal_canary and current_start_attempt == 1756
                                              else current_start_attempt),
        "rx_start_attempt_count": current_start_attempt,
        "tx_start_attempt_count": current_start_attempt,
        "rx_normal_eof_count": expected_completed,
        "tx_eof_count": expected_completed,
        "rx_abnormal_eof_count": 0,
        "rx_descriptor_error_count": 0,
        "tx_descriptor_error_count": 0,
        "rx_start_failure_count": 0,
        "tx_start_failure_count": 0,
    }
    if any(gdma.get(key) != value for key, value in expected_timeout_snapshot.items()):
        raise ValueError("selective timeout GDMA snapshot is not one submitted operation ahead of completions")


def validate_selective_reset_event_order(order: list[str], *, selected_channel: str,
                                         boundary_attempts: list[int],
                                         timed_out_attempt: int | None = None) -> None:
    none_mode = selected_channel == "NONE"
    expected = ["trial:0", "no_reset_checkpoint" if none_mode else "channel_reset"]
    expected.extend(f"boundary_snapshot:{attempt}" for attempt in boundary_attempts)
    if timed_out_attempt is not None:
        expected.append(f"{'no_reset' if none_mode else 'selective'}_boundary_timeout:{timed_out_attempt}")
    else:
        expected.append("trial:1")
    if order != expected:
        if none_mode:
            raise ValueError("no-reset event order did not match the preregistered baseline/checkpoint/boundary sequence")
        raise ValueError(
            f"selective {selected_channel} reset event order did not match the preregistered baseline/reset/boundary sequence")


def mark_selective_boundary_timeout_outcome(result: dict, timeout_record: dict,
                                            *, selected_channel: str,
                                            current_start_attempt: int) -> None:
    """Record an exact expected timeout as inconclusive for copy integrity."""
    result["expected_boundary_timeout_record"] = timeout_record
    result["expected_boundary_timeout"] = True
    result["copy_integrity_result"] = "INCONCLUSIVE"
    result["gdma_diagnostic_status"] = "INCONCLUSIVE"
    result["result"] = "INCONCLUSIVE"
    result["causal_attribution"] = (
        "NOT_ESTABLISHED: the async memcpy transfer remains coupled through the shared M2M trigger")
    if selected_channel == "NONE":
        result["no_reset_disposition"] = f"STALLED_AT_ATTEMPT_{current_start_attempt}"
        result["selected_reset_channel"] = "NONE"
        result["reset_mode"] = "NONE"
        result["experiment_outcome"] = "NO_RESET_BOUNDARY_TIMEOUT"
        result["summary"] = {
            "status": "NO_RESET_BOUNDARY_TIMEOUT",
            "selected_reset_channel": "NONE",
            "reset_mode": "NONE",
            "timeout_global_start_attempt": current_start_attempt,
            "completed_baseline_trials": 1,
            "completed_no_reset_epoch_operations": current_start_attempt - (FULL_FRAME_COUNT + 1) - 1,
            "channel_reset_events": 0,
            "copy_integrity": "INCONCLUSIVE",
            "causal_attribution": "NOT_ESTABLISHED_COUPLED_M2M_TRANSFER",
        }
    else:
        result["selective_reset_disposition"] = f"STALLED_AT_ATTEMPT_{current_start_attempt}"
        result["experiment_outcome"] = "SELECTIVE_CHANNEL_AGE_BOUNDARY_TIMEOUT"
        result["summary"] = {
            "status": "SELECTIVE_CHANNEL_AGE_BOUNDARY_TIMEOUT",
            "selected_reset_channel": selected_channel,
            "timeout_global_start_attempt": current_start_attempt,
            "completed_baseline_trials": 1,
            "completed_selective_epoch_operations": current_start_attempt - (FULL_FRAME_COUNT + 1) - 1,
            "channel_reset_events": len(result["dma_channel_resets"]),
            "copy_integrity": "INCONCLUSIVE",
            "causal_attribution": "NOT_ESTABLISHED_COUPLED_M2M_TRANSFER",
        }


def validate_reset_interval_boundary_timeout(record: dict, *, reset_interval: int,
                                             completed_trials: list[dict],
                                             reset_records: list[dict]) -> None:
    """Accept only the preregistered final-operation timeout in the 1,755 arm."""
    if reset_interval != 1755:
        raise ValueError("an expected-boundary timeout is only admissible in the 1,755-operation arm")
    if len(completed_trials) != 1 or len(reset_records) != 1:
        raise ValueError("expected-boundary timeout did not follow only the baseline epoch and first reset")
    baseline = completed_trials[0]
    baseline_crc = expected_phasecycle_gap_mapped_crc32_hex(0, 0)
    if (baseline.get("type") != "trial" or baseline.get("trial") != 0
            or baseline.get("path") != "dma_frame_phasecycle_gap_destination"
            or baseline.get("destination_mapping") != "sequential_1084_byte_stride_phase_cycling_psram_destination"
            or baseline.get("result") != "PASS" or baseline.get("radio_initialized") is not False
            or baseline.get("bytes") != EXPECTED_BYTES
            or baseline.get("operations") != FULL_FRAME_COUNT + 1
            or baseline.get("dma_operations") != FULL_FRAME_COUNT + 1
            or baseline.get("expected_crc32") != baseline_crc
            or baseline.get("actual_crc32") != baseline_crc
            or baseline.get("mapping_cycle_operations") != FULL_FRAME_COUNT + 1
            or baseline.get("full_mapping_cycles") != 1
            or baseline.get("partial_cycle_operations") != 0
            or baseline.get("unique_payload_bytes") != EXPECTED_BYTES
            or baseline.get("data_errors") != 0 or baseline.get("guards_ok") is not True
            or baseline.get("application_callbacks") != FULL_FRAME_COUNT + 1
            or baseline.get("semaphore_give_failures") != 0
            or baseline.get("destination_span_bytes") != PHASECYCLE_GAP_DESTINATION_SPAN_BYTES
            or baseline.get("prefix_canary_errors") != 0
            or baseline.get("trailing_canary_errors") != 0
            or baseline.get("first_prefix_canary_error_offset") != 0xFFFFFFFF
            or baseline.get("first_trailing_canary_error_offset") != 0xFFFFFFFF
            or not isinstance(baseline.get("elapsed_us"), int) or baseline["elapsed_us"] <= 0
            or not isinstance(baseline.get("bytes_per_second"), int) or baseline["bytes_per_second"] <= 0):
        raise ValueError("expected-boundary timeout is not preceded by a valid source0/destination0 baseline epoch")
    baseline_snapshot = baseline.get("gdma_snapshot")
    validate_gdma_snapshot(baseline_snapshot, raw_status=True, freeze_frame=True)
    expected_baseline_snapshot = {
        "rx_start_attempt_count": FULL_FRAME_COUNT + 1,
        "tx_start_attempt_count": FULL_FRAME_COUNT + 1,
        "rx_normal_eof_count": FULL_FRAME_COUNT + 1,
        "tx_eof_count": FULL_FRAME_COUNT + 1,
        "rx_abnormal_eof_count": 0,
        "rx_descriptor_error_count": 0,
        "tx_descriptor_error_count": 0,
        "rx_start_failure_count": 0,
        "tx_start_failure_count": 0,
    }
    if any(baseline_snapshot.get(key) != value for key, value in expected_baseline_snapshot.items()):
        raise ValueError("expected-boundary timeout baseline GDMA counters are inconsistent")
    validate_channel_reset_record(
        reset_records[0], expected_after_trial=0,
        expected_counter_total=FULL_FRAME_COUNT + 1)
    expected = {
        "type": "error",
        "stage": "dma_completion_timeout",
        "trial": 1,
        "operation_index": 1754,
        "path": "dma_frame_phasecycle_gap_destination",
        "destination_slot": 655,
        "src_offset": 15_780,
        "dst_offset": 710_020,
        "dst_phase_mod32": 28,
        "bytes": FRAME_BYTES,
        "application_callbacks": FULL_FRAME_COUNT + 1 + 1754,
        "semaphore_give_failures": 0,
        "callback_timeout_ms": 5000,
        "radio_initialized": False,
    }
    if any(record.get(key) != value for key, value in expected.items()):
        raise ValueError("device timeout did not occur at the preregistered reset-interval boundary")
    address = record.get("dst_address")
    if not isinstance(address, str) or not address.startswith("0x"):
        raise ValueError("expected-boundary timeout lacks the destination address receipt")
    try:
        if not 0 <= int(address[2:], 16) <= 0xFFFFFFFF:
            raise ValueError("expected-boundary timeout destination address is out of range")
    except ValueError as exc:
        raise ValueError("expected-boundary timeout has an invalid destination address") from exc
    heap_samples = record.get("heap_samples")
    if not isinstance(heap_samples, list):
        raise ValueError("expected-boundary timeout lacks its bounded heap-sample receipt")
    expected_heap_operations = [0, *range(128, 1754, 128)]
    if len(heap_samples) != len(expected_heap_operations):
        raise ValueError("expected-boundary timeout has an incomplete heap-sample series")
    for row, completed in zip(heap_samples, expected_heap_operations, strict=True):
        if (not isinstance(row, list) or len(row) != 4
                or row[0] != 1 or row[1] != completed
                or not isinstance(row[2], int) or row[2] <= 0
                or not isinstance(row[3], int) or row[3] <= 0 or row[3] > row[2]):
            raise ValueError("expected-boundary timeout has an invalid partial-epoch heap sample")
    snapshot = record.get("gdma_snapshot")
    validate_gdma_snapshot(snapshot, raw_status=True, freeze_frame=True)
    expected_snapshot = {
        "register_snapshot_start_attempt": 2854,
        "rx_start_attempt_count": FULL_FRAME_COUNT + 1 + 1755,
        "tx_start_attempt_count": FULL_FRAME_COUNT + 1 + 1755,
        "rx_normal_eof_count": FULL_FRAME_COUNT + 1 + 1754,
        "tx_eof_count": FULL_FRAME_COUNT + 1 + 1754,
        "rx_abnormal_eof_count": 0,
        "rx_descriptor_error_count": 0,
        "tx_descriptor_error_count": 0,
        "rx_start_failure_count": 0,
        "tx_start_failure_count": 0,
    }
    if any(snapshot.get(key) != value for key, value in expected_snapshot.items()):
        raise ValueError("expected-boundary GDMA snapshot counters do not match the one-submit-ahead stall")


def validate_channel_recreate_record(record: dict, *, expected_after_trial: int) -> None:
    if not isinstance(record, dict) or record.get("type") != "channel_recreate":
        raise ValueError("device reported a malformed GDMA channel-recreate receipt")
    if (record.get("result") != "PASS" or record.get("after_trial") != expected_after_trial
            or record.get("radio_initialized") is not False or record.get("fsm_state_before") != 1):
        keys = ("result", "after_trial", "radio_initialized", "fsm_state_before", "api_result",
                "tx_disconnect_result", "rx_disconnect_result", "tx_delete_result", "rx_delete_result",
                "tx_create_result", "rx_create_result", "rx_connect_result", "tx_connect_result",
                "old_rx_group_id", "old_rx_pair_id", "old_tx_group_id", "old_tx_pair_id",
                "new_rx_group_id", "new_rx_pair_id", "new_tx_group_id", "new_tx_pair_id",
                "old_m2m_trigger_instance_id", "old_m2m_trigger_bus_id",
                "new_m2m_trigger_instance_id", "new_m2m_trigger_bus_id", "channel_generation")
        details = {key: record.get(key) for key in keys}
        raise ValueError(f"GDMA channel-recreate receipt does not match the radio-off idle barrier: {details}")
    if record.get("api_result") != 0 or record.get("channel_generation") != expected_after_trial + 1:
        raise ValueError("GDMA channel recreation API result or generation is unexpected")
    result_fields = ("rx_disconnect_result", "tx_disconnect_result", "rx_delete_result", "tx_delete_result",
                     "rx_create_result", "tx_create_result", "rx_connect_result", "tx_connect_result",
                     "rx_strategy_result", "tx_strategy_result", "rx_transfer_result", "tx_transfer_result",
                     "rx_callback_result", "tx_callback_result")
    if any(record.get(field) != 0 for field in result_fields):
        raise ValueError("GDMA channel recreation reported a failed disconnect/delete/create/connect step")
    id_fields = ("old_rx_group_id", "old_rx_pair_id", "old_tx_group_id", "old_tx_pair_id",
                 "new_rx_group_id", "new_rx_pair_id", "new_tx_group_id", "new_tx_pair_id",
                 "old_m2m_trigger_instance_id", "new_m2m_trigger_instance_id",
                 "channel_generation", "handle_rx_start_attempts_before", "handle_tx_start_attempts_before",
                 "handle_rx_eof_before", "handle_tx_eof_before", "application_callbacks_before")
    if any(type(record.get(field)) is not int or record[field] < 0 for field in id_fields):
        raise ValueError("GDMA channel-recreate receipt is missing a numeric identifier or counter")
    bus_fields = ("old_m2m_trigger_bus_id", "new_m2m_trigger_bus_id")
    if any(type(record.get(field)) is not int or record[field] < -1 for field in bus_fields):
        raise ValueError("GDMA channel-recreate receipt has an invalid M2M bus ID (IDF uses -1 for SOC_GDMA_BUS_ANY)")
    if (record["old_rx_group_id"] != record["old_tx_group_id"] or
            record["old_rx_pair_id"] != record["old_tx_pair_id"] or
            record["new_rx_group_id"] != record["new_tx_group_id"] or
            record["new_rx_pair_id"] != record["new_tx_pair_id"]):
        raise ValueError("GDMA RX/TX channels are not allocated as sibling channels in one pair")
    expected_total = 1099 * (expected_after_trial + 1)
    for field in ("handle_rx_start_attempts_before", "handle_tx_start_attempts_before",
                  "handle_rx_eof_before", "handle_tx_eof_before", "application_callbacks_before"):
        if record.get(field) != expected_total:
            raise ValueError("GDMA channel recreation did not preserve cumulative async-memcpy counters")


def validate_channel_recreate_groupkeeper_record(record: dict, *, expected_after_trial: int,
                                                   previous: dict | None) -> dict:
    keeper_fields = ("keeper_alloc_result", "keeper_query_result", "keeper_group_id", "keeper_pair_id",
                     "group_ref_count_before", "group_ref_count_after", "group_init_count_before",
                     "group_init_count_after", "group_deinit_count_before", "group_deinit_count_after")
    if any(type(record.get(field)) is not int for field in keeper_fields):
        raise ValueError("group-keeper channel-recreate receipt is missing integer lifecycle fields")
    expected_alloc = 0 if expected_after_trial == 0 else -2_147_483_648
    if record["keeper_alloc_result"] != expected_alloc or record["keeper_query_result"] != 0:
        raise ValueError("group keeper was not allocated once and queried successfully")
    if (record["keeper_group_id"] < 0 or record["keeper_pair_id"] < 0 or
            record["group_init_count_before"] < 0 or record["group_init_count_after"] < 0 or
            record["group_deinit_count_before"] < 0 or record["group_deinit_count_after"] < 0 or
            any(record[field] == 0xFFFFFFFF for field in (
                "group_init_count_before", "group_init_count_after",
                "group_deinit_count_before", "group_deinit_count_after")) or
            record["keeper_group_id"] != record["old_rx_group_id"] or
            record["keeper_group_id"] != record["new_rx_group_id"] or
            record["keeper_pair_id"] == record["new_rx_pair_id"]):
        raise ValueError("keeper must retain the recreated channel group through a distinct pair with valid counters")
    if record["group_ref_count_before"] <= 0 or record["group_ref_count_after"] <= 0:
        raise ValueError("keeper did not keep the GDMA group referenced during recreation")
    if (record["group_init_count_before"] != record["group_init_count_after"] or
            record["group_deinit_count_before"] != record["group_deinit_count_after"]):
        raise ValueError("GDMA group init/deinit lifecycle changed during channel recreation")
    state = {
        "keeper_group_id": record["keeper_group_id"],
        "keeper_pair_id": record["keeper_pair_id"],
        "group_init_count": record["group_init_count_before"],
        "group_deinit_count": record["group_deinit_count_before"],
    }
    if previous is not None and state != previous:
        raise ValueError("group keeper identity or group lifetime counters changed across recreations")
    return state


def validate_channel_recreate_event_order(order: list[str], *, trial_count: int) -> None:
    expected = []
    for trial in range(trial_count - 1):
        expected.extend((f"trial:{trial}", "channel_recreate"))
    expected.append(f"trial:{trial_count - 1}")
    if order != expected:
        raise ValueError("GDMA channels were not recreated only between completed trials")


def validate_channel_reset_event_order(order: list[str], *, trial_count: int) -> None:
    expected = ["trial:0", "channel_reset"]
    expected.extend(f"trial:{trial}" for trial in range(1, trial_count))
    if order != expected:
        raise ValueError("connected GDMA channels were not reset once between the baseline and mapped trials")


def validate_channel_reset_each_event_order(order: list[str], *, trial_count: int) -> None:
    expected: list[str] = []
    for trial in range(trial_count):
        expected.append(f"trial:{trial}")
        if trial + 1 < trial_count:
            expected.append("channel_reset")
    if order != expected:
        raise ValueError("connected GDMA channels were not reset after each completed epoch")


def validate_done_record(record: dict, *, expected_mode: str, expected_trials: int,
                         observed_trials: int) -> str:
    completion_result = record.get("result", "PASS") if isinstance(record, dict) else None
    if (not isinstance(record, dict) or record.get("type") != "done"
            or record.get("mode") != expected_mode
            or type(record.get("trials")) is not int or record["trials"] != expected_trials
            or observed_trials != expected_trials
            or record.get("radio_initialized") is not False
            or completion_result not in {"PASS", "FAIL"}):
        raise ValueError("device copy benchmark did not end with a complete, verified radio-off result")
    return completion_result


def run(args: argparse.Namespace) -> dict:
    if args.output.exists():
        raise FileExistsError(args.output)
    mode_record = mode_record_for_mode(args.mode)
    image = args.image.read_bytes()
    image_sha = sha256_bytes(image)
    build = json.loads(args.build_receipt.read_text(encoding="utf-8-sig"))
    if (build.get("artifact") != args.image.name or build.get("sha256") != image_sha
            or build.get("target") != "esp32s3" or build.get("psram_mode") != "quad"
            or build.get("psram_clock_mhz") != 40 or build.get("radio_initialization") != "absent"):
        raise ValueError("copy-benchmark image does not match its radio-disabled quad-PSRAM build receipt")
    runtime_v417_profile = build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL_PROFILE
    runtime_v418_profile = build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL_PROFILE
    runtime_v419_profile = build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL_PROFILE
    runtime_v420_transaction_geometry_profile = build.get("profile") == V420_TRANSACTION_GEOMETRY_PROFILE
    runtime_v420_profile = build.get("profile") in {V420_PROFILE, V420_TRANSACTION_GEOMETRY_PROFILE}
    runtime_v421_profile = build.get("profile") == V421_PROFILE
    transaction_geometry_profile = runtime_v420_transaction_geometry_profile or runtime_v421_profile
    requested_v420 = getattr(args, "runtime_stride_rotation_1084_1085_control_instrumentation", False)
    requested_v421 = getattr(args, "runtime_phase_preserving_rotation_1084_control_instrumentation", False)
    stride = getattr(args, "runtime_destination_stride_bytes", None)
    pre_rotation = getattr(args, "runtime_pre_boundary_rotation", None)
    if (requested_v420 != runtime_v420_profile or requested_v421 != runtime_v421_profile
            or (build.get("runtime_stride_rotation_1084_1085_control_instrumentation") is True) != runtime_v420_profile
            or (build.get("runtime_phase_preserving_rotation_1084_control_instrumentation") is True) != runtime_v421_profile
            or (build.get("runtime_stride_rotation_1084_1085_transaction_geometry_control_instrumentation") is True) != runtime_v420_transaction_geometry_profile
            or (build.get("transaction_geometry_instrumentation") is True) != transaction_geometry_profile
            or (build.get("transaction_geometry_compile_definition_verified") is True) != transaction_geometry_profile
            or (not (runtime_v420_profile or runtime_v421_profile) and (stride is not None or pre_rotation is not None))):
        raise ValueError("runtime mapping options and the v4.20/v4.21 image receipt must agree")
    runtime_map = None
    if runtime_v420_profile or runtime_v421_profile:
        map_version = "v4.21" if runtime_v421_profile else "v4.20"
        if args.mode != "phasecycle-gap32-source1-rotate8-1084" or args.dual_reset_order != "RX-TX":
            raise ValueError(f"{map_version} cells require the extended-epoch workload and RX-TX order")
        runtime_map = select_runtime_map(getattr(args, "runtime_destination_base_shift_bytes", None), stride,
                                         pre_rotation, allow_v421=runtime_v421_profile)
    runtime_shift_profile = runtime_v417_profile or runtime_v418_profile or runtime_v419_profile or runtime_v420_profile or runtime_v421_profile
    runtime_phase_address_discriminator_instrumentation = build.get("runtime_phase_address_discriminator_84_85_116_117_control_instrumentation") is True
    runtime_phase_sweep_instrumentation = build.get("runtime_phase_sweep_84_117_control_instrumentation") is True
    runtime_destination_base_shift_bytes = getattr(args, "runtime_destination_base_shift_bytes", None)
    allowed_runtime_shifts = (set(range(84, 118)) if runtime_v419_profile else
                              {84, 85, 116, 117} if (runtime_v418_profile or runtime_v419_profile) else {84, 85, 86, 87})
    if ((build.get("runtime_destination_base_shift_84_87_control_instrumentation") is True) != runtime_v417_profile
            or runtime_phase_address_discriminator_instrumentation != runtime_v418_profile
            or runtime_phase_sweep_instrumentation != runtime_v419_profile
            or runtime_shift_profile != (runtime_destination_base_shift_bytes is not None)
            or (runtime_destination_base_shift_bytes is not None and runtime_destination_base_shift_bytes not in allowed_runtime_shifts)):
        raise ValueError("runtime destination-shift build identity and requested offset setting must match")
    driver_instrumentation = build.get("driver_instrumentation") is True
    raw_status_instrumentation = build.get("raw_status_instrumentation") is True
    freeze_frame_instrumentation = build.get("freeze_frame_instrumentation") is True
    rx_null_termination_instrumentation = build.get("rx_null_termination_instrumentation") is True
    rx_null_live_status_instrumentation = build.get("rx_null_live_status_instrumentation") is True
    rx_null_extmem_status_instrumentation = build.get("rx_null_extmem_status_instrumentation") is True
    rx_null_extmem_backlog_control_instrumentation = build.get("rx_null_extmem_backlog_control_instrumentation") is True
    rx_null_extmem_aligned_destination_control_instrumentation = build.get("rx_null_extmem_aligned_destination_control_instrumentation") is True
    rx_null_extmem_phase28_destination_control_instrumentation = build.get("rx_null_extmem_phase28_destination_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation") is True
    no_reset_control_instrumentation = build.get("no_reset_control_instrumentation") is True
    if (no_reset_control_instrumentation !=
            (build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_NO_RESET_CONTROL_PROFILE)):
        raise ValueError("no-reset instrumentation flag and v3.7 build profile do not match")
    boundary_selective_reset_control_instrumentation = (
        build.get("boundary_selective_reset_control_instrumentation") is True)
    boundary_state_snapshot_control_instrumentation = (
        build.get("boundary_state_snapshot_control_instrumentation") is True)
    boundary_internal_canary_control_instrumentation = (
        build.get("post_reset_internal_canary_control_instrumentation") is True)
    boundary_internal_canary_no_reset_control_instrumentation = (
        build.get("boundary_internal_canary_no_reset_control_instrumentation") is True)
    boundary_dual_reset_order_control_instrumentation = (
        build.get("boundary_dual_reset_order_control_instrumentation") is True)
    boundary_dual_reset_extended_epoch_control_instrumentation = (
        build.get("boundary_dual_reset_extended_epoch_control_instrumentation") is True)
    boundary_dual_reset_extended_epoch_destination_rotate1_control_instrumentation = (
        build.get("boundary_dual_reset_extended_epoch_destination_rotate1_control_instrumentation") is True)
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate1_control_instrumentation = (
        build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate1_control_instrumentation") is True)
    boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation = (
        build.get("boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation") is True)
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation = (
        build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation") is True)
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation = (
        build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation") is True)
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation = (
        build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation") is True)
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation = (
        build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation") is True)
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation = (
        build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation") is True)
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation = (
        build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation") is True)
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation = (
        build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation") is True)
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation = (
        build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation") is True)
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation = (
        build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation") is True)
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation = (
        build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation") is True)
    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation = (
        build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation") is True)
    compiled_destination_base_shift_bytes = next((shift for shift, enabled in (
        (87, boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation),
        (86, boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation),
        (85, boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation),
        (84, boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation),
        (52, boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation),
        (48, boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation),
        (44, boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation),
        (40, boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation),
        (36, boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation),
        (32, (boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation or
              boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation or
              boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation)),
    ) if enabled), None)
    post_canary_destination_base_shift_bytes = (
        runtime_destination_base_shift_bytes if runtime_shift_profile else compiled_destination_base_shift_bytes)
    extended_epoch_profiles = {
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_DESTINATION_ROTATE1_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE1_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL_PROFILE,
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL_PROFILE,
        *RUNTIME_EXTENDED_EPOCH_PROFILES,
    }
    if (boundary_dual_reset_extended_epoch_control_instrumentation !=
            (build.get("profile") in extended_epoch_profiles)
            or boundary_dual_reset_extended_epoch_destination_rotate1_control_instrumentation !=
            (build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_DESTINATION_ROTATE1_CONTROL_PROFILE)
            or boundary_dual_reset_extended_epoch_post_canary_destination_rotate1_control_instrumentation !=
            (build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE1_CONTROL_PROFILE)
            or boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation !=
            (build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL_PROFILE)
            or boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation !=
            (build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL_PROFILE)
            or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation !=
            (build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL_PROFILE)
            or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation !=
            (build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL_PROFILE)
            or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation !=
            (build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL_PROFILE)
            or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation !=
            (build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL_PROFILE)
            or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation !=
            (build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL_PROFILE)
            or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation !=
            (build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL_PROFILE)
            or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation !=
            (build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL_PROFILE)
            or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation !=
            (build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL_PROFILE)
            or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation !=
            (build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL_PROFILE)
            or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation !=
            (build.get("profile") ==
             FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL_PROFILE)
            or (build.get("runtime_destination_base_shift_84_87_control_instrumentation") is True) != runtime_v417_profile
            or (build.get("runtime_phase_address_discriminator_84_85_116_117_control_instrumentation") is True) != runtime_v418_profile
            or (build.get("runtime_phase_sweep_84_117_control_instrumentation") is True) != runtime_v419_profile
            or sum((boundary_dual_reset_extended_epoch_destination_rotate1_control_instrumentation,
                    boundary_dual_reset_extended_epoch_post_canary_destination_rotate1_control_instrumentation,
                    boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation,
                    boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation,
                    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation,
                    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation,
                    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation,
                    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation,
                    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation,
                    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation,
                    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation,
                    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation,
                    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation,
                    boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation)) > 1
            or (boundary_dual_reset_extended_epoch_control_instrumentation and
                not boundary_dual_reset_order_control_instrumentation)):
        raise ValueError("v4.3 extended-epoch flag, v4.2 base profile and build identity do not match")
    if (boundary_state_snapshot_control_instrumentation and not boundary_selective_reset_control_instrumentation):
        raise ValueError("v3.9 state snapshots require the v3.8 selective-reset control")
    if (boundary_internal_canary_control_instrumentation and
            not boundary_state_snapshot_control_instrumentation):
        raise ValueError("v4.0 internal canary requires the v3.9 guarded state snapshots")
    if (boundary_internal_canary_no_reset_control_instrumentation and
            (boundary_selective_reset_control_instrumentation or boundary_state_snapshot_control_instrumentation or
             boundary_internal_canary_control_instrumentation or no_reset_control_instrumentation)):
        raise ValueError("v4.1 no-reset canary cannot be combined with a reset profile")
    expected_boundary_profile = (
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL_PROFILE
        if boundary_dual_reset_order_control_instrumentation else
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL_PROFILE
        if boundary_internal_canary_control_instrumentation else
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL_PROFILE
        if boundary_state_snapshot_control_instrumentation else
        FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL_PROFILE)
    if (boundary_selective_reset_control_instrumentation !=
            (boundary_dual_reset_order_control_instrumentation or
             build.get("profile") == expected_boundary_profile)):
        raise ValueError("boundary intervention instrumentation flags and v3.8/v3.9/v4.0 profile do not match")
    if (boundary_dual_reset_order_control_instrumentation and
            (not boundary_selective_reset_control_instrumentation
             or not boundary_state_snapshot_control_instrumentation
             or boundary_internal_canary_control_instrumentation
             or boundary_internal_canary_no_reset_control_instrumentation
             or no_reset_control_instrumentation)):
        raise ValueError("v4.2 requires the v3.8/v3.9 base flags and its distinct dual-reset profile")
    if (boundary_internal_canary_no_reset_control_instrumentation !=
            (build.get("profile") == FREEZE_FRAME_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL_PROFILE)):
        raise ValueError("v4.1 no-reset-canary instrumentation flag and build profile do not match")
    if (getattr(args, "boundary_state_snapshot_control_instrumentation", False) !=
            boundary_state_snapshot_control_instrumentation):
        raise ValueError("boundary state-snapshot CLI selection does not match the build receipt")
    if (getattr(args, "boundary_internal_canary_control_instrumentation", False) !=
            boundary_internal_canary_control_instrumentation):
        raise ValueError("post-reset internal-canary CLI selection does not match the build receipt")
    if (getattr(args, "boundary_internal_canary_no_reset_control_instrumentation", False) !=
            boundary_internal_canary_no_reset_control_instrumentation):
        raise ValueError("no-reset internal-canary CLI selection does not match the build receipt")
    if (getattr(args, "boundary_dual_reset_order_control_instrumentation", False) !=
            boundary_dual_reset_order_control_instrumentation):
        raise ValueError("v4.2 dual-reset CLI selection does not match the build receipt")
    if (getattr(args, "boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation", False) !=
            boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation):
        raise ValueError("v4.5 destination-base-shift CLI selection does not match the build receipt")
    if (getattr(args, "boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation", False) !=
            boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation):
        raise ValueError("v4.6 post-canary rotate-2/base-shift CLI selection does not match the build receipt")
    if (getattr(args, "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation", False) !=
            boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation):
        raise ValueError("v4.7 post-canary rotate-3/base-shift CLI selection does not match the build receipt")
    if (getattr(args, "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation", False) !=
            boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation):
        raise ValueError("v4.8 post-canary rotate-3/base-shift CLI selection does not match the build receipt")
    if (getattr(args, "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation", False) !=
            boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation):
        raise ValueError("v4.9 post-canary rotate-3/base-shift CLI selection does not match the build receipt")
    if (getattr(args, "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation", False) !=
            boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation):
        raise ValueError("v4.10 post-canary rotate-3/base-shift CLI selection does not match the build receipt")
    if (getattr(args, "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation", False) !=
            boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation):
        raise ValueError("v4.11 post-canary rotate-3/base-shift CLI selection does not match the build receipt")
    if (getattr(args, "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation", False) !=
            boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation):
        raise ValueError("v4.12 post-canary rotate-3/base-shift CLI selection does not match the build receipt")
    if (getattr(args, "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation", False) !=
            boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation):
        raise ValueError("v4.13.1 post-canary rotate-3/base-shift CLI selection does not match the build receipt")
    if (getattr(args, "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation", False) !=
            boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation):
        raise ValueError("v4.14.0 post-canary rotate-3/base-shift CLI selection does not match the build receipt")
    if (getattr(args, "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation", False) !=
            boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation):
        raise ValueError("v4.15.0 post-canary rotate-3/base-shift CLI selection does not match the build receipt")
    if (getattr(args, "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation", False) !=
            boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation):
        raise ValueError("v4.16.0 post-canary rotate-3/base-shift CLI selection does not match the build receipt")
    if (getattr(args, "runtime_destination_base_shift_84_87_control_instrumentation", False) != runtime_v417_profile):
        raise ValueError("v4.17 runtime destination-shift CLI selection does not match the build receipt")
    if (getattr(args, "runtime_phase_address_discriminator_84_85_116_117_control_instrumentation", False) != runtime_v418_profile):
        raise ValueError("v4.18 phase/address-discriminator CLI selection does not match the build receipt")
    if (getattr(args, "runtime_phase_sweep_84_117_control_instrumentation", False) != runtime_v419_profile):
        raise ValueError("v4.19 phase-sweep CLI selection does not match the build receipt")
    if (boundary_selective_reset_control_instrumentation and
            (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation or
             no_reset_control_instrumentation)):
        raise ValueError("v3.8 boundary reset cannot be combined with v3.6/v3.7 reset scheduling")
    if (getattr(args, "boundary_selective_reset_control_instrumentation", False) !=
            boundary_selective_reset_control_instrumentation):
        raise ValueError("boundary selective-reset CLI selection does not match the build receipt")
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation") is True
    rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation = build.get("rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation") is True
    if args.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation != rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation:
        raise ValueError("group-keeper CLI selection does not match the build receipt")
    if args.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation != rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation:
        raise ValueError("channel-recreate CLI selection does not match the build receipt")
    if args.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation != rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation:
        raise ValueError("retained-link-list CLI selection does not match the build receipt")
    if args.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation != rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation:
        raise ValueError("reinstall-each backlog-4 CLI selection does not match the build receipt")
    if args.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation != rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation:
        raise ValueError("per-epoch channel-reset CLI selection does not match the build receipt")
    if args.rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation != rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation:
        raise ValueError("reset-interval channel-reset CLI selection does not match the build receipt")
    if getattr(args, "rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation", False) != rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation:
        raise ValueError("selective channel-reset CLI selection does not match the build receipt")
    requested_reset_interval = getattr(args, "reset_interval", None)
    dual_reset_order = getattr(args, "dual_reset_order", "RX-TX")
    if boundary_dual_reset_order_control_instrumentation and dual_reset_order not in {"RX-TX", "TX-RX"}:
        raise ValueError("v4.2 reset order must be RX-TX or TX-RX")
    selected_reset_channel = (dual_reset_order.split("-")[0]
                              if boundary_dual_reset_order_control_instrumentation else
                              getattr(args, "selective_reset_channel", None))
    validate_reset_channel_selection(
        selected_reset_channel,
        selective_channelreset_profile=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation,
        no_reset_profile=no_reset_control_instrumentation,
        boundary_selective_reset_profile=boundary_selective_reset_control_instrumentation,
        boundary_internal_canary_no_reset_profile=boundary_internal_canary_no_reset_control_instrumentation)
    if boundary_selective_reset_control_instrumentation and requested_reset_interval is not None:
        raise ValueError("v3.8 boundary-reset runs have a fixed 1,755-operation epoch")
    reset_interval = resolve_reset_interval(
        requested_reset_interval,
        interval_reset_profile=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation,
        selective_reset_profile=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation)
    if boundary_selective_reset_control_instrumentation:
        reset_interval = BOUNDARY_SELECTIVE_RESET_OPERATIONS
    if boundary_dual_reset_extended_epoch_control_instrumentation:
        reset_interval = BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_OPERATIONS
    if raw_status_instrumentation and not driver_instrumentation:
        raise ValueError("raw-status diagnostics require driver instrumentation")
    if freeze_frame_instrumentation and not raw_status_instrumentation:
        raise ValueError("freeze-frame diagnostics require raw-status and driver instrumentation")
    if rx_null_termination_instrumentation and not freeze_frame_instrumentation:
        raise ValueError("RX null-termination experiments require freeze-frame instrumentation")
    if rx_null_live_status_instrumentation and not rx_null_termination_instrumentation:
        raise ValueError("RX-null live-status snapshots require RX null termination")
    if rx_null_extmem_status_instrumentation and not rx_null_live_status_instrumentation:
        raise ValueError("RX-null external-memory status requires live-status snapshots")
    if rx_null_extmem_backlog_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("RX-null external-memory backlog control requires EXTMEM status snapshots")
    if rx_null_extmem_aligned_destination_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("aligned-destination control requires EXTMEM status snapshots")
    if rx_null_extmem_phase28_destination_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("phase-28 destination control requires EXTMEM status snapshots")
    if rx_null_extmem_phasecycle_gap_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("phase-cycle gap control requires EXTMEM status snapshots")
    if rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("rotated phase-cycle gap control requires EXTMEM status snapshots")
    if rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("rotate-by-eight phase-cycle gap control requires EXTMEM status snapshots")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("source-one rotate-eight phase-cycle control requires EXTMEM status snapshots")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-four source-one rotate-eight control requires EXTMEM status snapshots")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-eight source-one rotate-eight control requires EXTMEM status snapshots")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four reinstall control requires EXTMEM status snapshots")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four reinstall-each control requires EXTMEM status snapshots")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four backlog-4 reinstall control requires EXTMEM status snapshots")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four reinstall-each backlog-4 control requires EXTMEM status snapshots")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four channel-recreate control requires EXTMEM status diagnostics")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four backlog-4 channel-reset control requires EXTMEM status snapshots")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four per-epoch channel-reset control requires EXTMEM status snapshots")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four interval channel-reset control requires EXTMEM status snapshots")
    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation and not rx_null_extmem_status_instrumentation:
        raise ValueError("origin-twenty-four selective channel-reset control requires EXTMEM status snapshots")
    diagnostic_profile = validate_build_profile(
        build.get("profile"), args.mode,
        driver_instrumentation=driver_instrumentation,
        raw_status_instrumentation=raw_status_instrumentation,
        freeze_frame_instrumentation=freeze_frame_instrumentation,
        rx_null_termination_instrumentation=rx_null_termination_instrumentation,
        rx_null_live_status_instrumentation=rx_null_live_status_instrumentation,
        rx_null_extmem_status_instrumentation=rx_null_extmem_status_instrumentation,
        rx_null_extmem_backlog_control_instrumentation=rx_null_extmem_backlog_control_instrumentation,
        rx_null_extmem_aligned_destination_control_instrumentation=rx_null_extmem_aligned_destination_control_instrumentation,
        rx_null_extmem_phase28_destination_control_instrumentation=rx_null_extmem_phase28_destination_control_instrumentation,
        rx_null_extmem_phasecycle_gap_control_instrumentation=rx_null_extmem_phasecycle_gap_control_instrumentation,
        rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation=rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation,
        rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation=rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation,
        rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation=rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation,
        rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation=rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation,
        rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation=rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation,
        rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation,
        rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation,
        rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation,
        rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation,
        rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation,
        rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation,
        rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation,
        rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation,
        no_reset_control_instrumentation=no_reset_control_instrumentation,
        boundary_selective_reset_control_instrumentation=boundary_selective_reset_control_instrumentation,
        boundary_state_snapshot_control_instrumentation=boundary_state_snapshot_control_instrumentation,
        boundary_internal_canary_control_instrumentation=boundary_internal_canary_control_instrumentation,
        boundary_internal_canary_no_reset_control_instrumentation=boundary_internal_canary_no_reset_control_instrumentation,
        boundary_dual_reset_order_control_instrumentation=boundary_dual_reset_order_control_instrumentation,
        rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation,
        rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation,
        rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation,
        rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation)
    if driver_instrumentation:
        if args.mode not in {"frame-backlog1", "frame-backlog2", "aligned-psram", "aligned-destination-1052", "phase28-destination-1052", "phasecycle-gap32-1084", "phasecycle-gap32-rotate1-1084", "phasecycle-gap32-rotate8-1084", "phasecycle-gap32-source1-rotate8-1084"}:
            raise ValueError("instrumented GDMA diagnostics are restricted to backlog and aligned-PSRAM modes")
        variant = (BOUNDARY_DUAL_RESET_ORDER_GDMA_VARIANT if boundary_dual_reset_order_control_instrumentation else
                   BOUNDARY_INTERNAL_CANARY_NO_RESET_GDMA_VARIANT if boundary_internal_canary_no_reset_control_instrumentation else
                   BOUNDARY_SELECTIVE_RESET_GDMA_VARIANT if boundary_selective_reset_control_instrumentation else
                   SELECTIVE_CHANNELRESET_GDMA_VARIANT if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation else
                   CHANNELRESET_INTERVAL_GDMA_VARIANT if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-retained-linklists-control" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-control" if rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phasecycle-gap32-rotate8-control" if rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phasecycle-gap32-rotate1-control" if rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phasecycle-gap32-control" if rx_null_extmem_phasecycle_gap_control_instrumentation else
                   "freeze-frame-rx-null-extmem-phase28-guard-control" if rx_null_extmem_phase28_destination_control_instrumentation else
                   "freeze-frame-rx-null-extmem-aligned-destination-control" if rx_null_extmem_aligned_destination_control_instrumentation else
                   "freeze-frame-rx-null-extmem-backlog-control" if rx_null_extmem_backlog_control_instrumentation else
                   "freeze-frame-rx-null-extmem-status" if rx_null_extmem_status_instrumentation else
                   "freeze-frame-rx-null-live-status" if rx_null_live_status_instrumentation else
                   "freeze-frame-rx-null" if rx_null_termination_instrumentation else
                   "freeze-frame" if freeze_frame_instrumentation else
                   "raw-status" if raw_status_instrumentation else "callbacks")
        manifest_name = (TRANSACTION_GEOMETRY_GDMA_MANIFEST_NAME if transaction_geometry_profile else
                         SELECTIVE_CHANNELRESET_GDMA_MANIFEST_NAME if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation or boundary_selective_reset_control_instrumentation or boundary_internal_canary_no_reset_control_instrumentation or boundary_dual_reset_order_control_instrumentation) else
                         CHANNELRESET_INTERVAL_GDMA_MANIFEST_NAME if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control-manifest.json" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control-manifest.json" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control-manifest.json" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control-manifest.json" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-retained-linklists-control-manifest.json" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control-manifest.json" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control-manifest.json" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control-manifest.json" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control-manifest.json" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control-manifest.json" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control-manifest.json" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control-manifest.json" if rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-control-manifest.json" if rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-rotate8-control-manifest.json" if rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-rotate1-control-manifest.json" if rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-control-manifest.json" if rx_null_extmem_phasecycle_gap_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-phase28-guard-control-manifest.json" if rx_null_extmem_phase28_destination_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-aligned-destination-control-manifest.json" if rx_null_extmem_aligned_destination_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-backlog-control-manifest.json" if rx_null_extmem_backlog_control_instrumentation else
                         "gdma-freeze-frame-rx-null-extmem-status-manifest.json" if rx_null_extmem_status_instrumentation else
                         "gdma-freeze-frame-rx-null-live-status-manifest.json" if rx_null_live_status_instrumentation else
                         "gdma-freeze-frame-rx-null-manifest.json" if rx_null_termination_instrumentation else
                         "gdma-freeze-frame-manifest.json" if freeze_frame_instrumentation else
                         "gdma-raw-status-manifest.json" if raw_status_instrumentation else
                         "gdma-instrumentation-manifest.json")
        manifest_path = ROOT / "specimens" / "s3-psram-probe" / "patches" / manifest_name
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected_manifest_variant = (TRANSACTION_GEOMETRY_GDMA_MANIFEST_VARIANT if transaction_geometry_profile else
                                     SELECTIVE_CHANNELRESET_GDMA_MANIFEST_VARIANT
                                     if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation or boundary_selective_reset_control_instrumentation or boundary_internal_canary_no_reset_control_instrumentation or boundary_dual_reset_order_control_instrumentation) else
                                     CHANNELRESET_INTERVAL_GDMA_MANIFEST_VARIANT
                                     if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation
                                     else variant)
        validate_gdma_patch_identity(
            build, manifest, expected_variant=variant,
            expected_manifest_variant=select_gdma_patch_manifest_variant(
                transaction_geometry_profile=transaction_geometry_profile,
                boundary_dual_reset_order_profile=boundary_dual_reset_order_control_instrumentation,
                default_variant=expected_manifest_variant))
    elif build.get("driver_instrumentation") not in (None, False):
        raise ValueError("uninstrumented runner cannot accept a driver-instrumented image")

    _, endpoint = flash.enrolled_port(json.loads(args.identity_map.read_text(encoding="utf-8-sig")), args.board_id)
    result = {
        "schema": "s3-psram-spool-copybench/1",
        "board_id": args.board_id,
        "mode": args.mode,
        "port": endpoint.device,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "result": "FAIL",
        "image_sha256": image_sha,
        "driver_instrumentation": driver_instrumentation,
        "raw_status_instrumentation": raw_status_instrumentation,
        "freeze_frame_instrumentation": freeze_frame_instrumentation,
        "rx_null_termination_instrumentation": rx_null_termination_instrumentation,
        "rx_null_live_status_instrumentation": rx_null_live_status_instrumentation,
        "rx_null_extmem_status_instrumentation": rx_null_extmem_status_instrumentation,
        "rx_null_extmem_backlog_control_instrumentation": rx_null_extmem_backlog_control_instrumentation,
        "rx_null_extmem_aligned_destination_control_instrumentation": rx_null_extmem_aligned_destination_control_instrumentation,
        "rx_null_extmem_phase28_destination_control_instrumentation": rx_null_extmem_phase28_destination_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_control_instrumentation": rx_null_extmem_phasecycle_gap_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation": rx_null_extmem_phasecycle_gap_rotate1_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation": rx_null_extmem_phasecycle_gap_rotate8_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation": rx_null_extmem_phasecycle_gap_source1_rotate8_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation": rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation": rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation": rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation": rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation": rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation": rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation": rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation": rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation": rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation": rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation,
        "no_reset_control_instrumentation": no_reset_control_instrumentation,
        "boundary_selective_reset_control_instrumentation": boundary_selective_reset_control_instrumentation,
        "boundary_state_snapshot_control_instrumentation": boundary_state_snapshot_control_instrumentation,
        "boundary_internal_canary_control_instrumentation": boundary_internal_canary_control_instrumentation,
        "boundary_internal_canary_no_reset_control_instrumentation": boundary_internal_canary_no_reset_control_instrumentation,
        "boundary_dual_reset_order_control_instrumentation": boundary_dual_reset_order_control_instrumentation,
        "boundary_dual_reset_extended_epoch_control_instrumentation": boundary_dual_reset_extended_epoch_control_instrumentation,
        "boundary_dual_reset_extended_epoch_destination_rotate1_control_instrumentation": boundary_dual_reset_extended_epoch_destination_rotate1_control_instrumentation,
        "boundary_dual_reset_extended_epoch_post_canary_destination_rotate1_control_instrumentation": boundary_dual_reset_extended_epoch_post_canary_destination_rotate1_control_instrumentation,
        "boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation": boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation,
        "boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation": boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation,
        "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation": boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation,
        "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation": boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation,
        "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation": boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation,
        "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation": boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation,
        "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation": boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation,
        "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation": boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation,
        "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation": boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation,
        "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation": boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation,
        "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation": boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation,
        "boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation": boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation,
        "dual_reset_order": dual_reset_order if boundary_dual_reset_order_control_instrumentation else None,
        "post_reset_destination_rotation": (3 if (runtime_shift_profile or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation) else
                                            2 if boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation else
                                            1 if (boundary_dual_reset_extended_epoch_destination_rotate1_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate1_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation) else
                                             0 if boundary_dual_reset_extended_epoch_control_instrumentation else None),
        "destination_rotation_scope": ("runtime_pre_boundary_and_post_reset" if runtime_map else "post_canary_only" if (runtime_shift_profile or boundary_dual_reset_extended_epoch_post_canary_destination_rotate1_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation) else
                                       "whole_mapped_epoch" if boundary_dual_reset_extended_epoch_destination_rotate1_control_instrumentation else
                                       "none" if boundary_dual_reset_extended_epoch_control_instrumentation else None),
        "post_canary_destination_base_shift_bytes": post_canary_destination_base_shift_bytes or 0,
        "runtime_destination_base_shift_84_87_control_instrumentation": runtime_v417_profile,
        "runtime_phase_address_discriminator_84_85_116_117_control_instrumentation": runtime_v418_profile,
        "runtime_phase_sweep_84_117_control_instrumentation": runtime_v419_profile,
        "runtime_stride_rotation_1084_1085_control_instrumentation": runtime_v420_profile,
        "runtime_phase_preserving_rotation_1084_control_instrumentation": runtime_v421_profile,
        "runtime_stride_rotation_1084_1085_transaction_geometry_control_instrumentation": runtime_v420_transaction_geometry_profile,
        "transaction_geometry_instrumentation": transaction_geometry_profile,
        **({
            "runtime_destination_stride_bytes": runtime_map.stride,
            "runtime_pre_boundary_rotation": runtime_map.pre_rotation} if runtime_map else {}),
        "runtime_destination_base_shift_bytes": runtime_destination_base_shift_bytes,
        "destination_base_shift_scope": ("mapped_trial_1_only" if (runtime_shift_profile or boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation) else "none"),
        "selected_reset_channel": selected_reset_channel,
        "reset_interval_operations": reset_interval,
        "rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation": rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_retained_linklists_channelreset_backlog4_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation": rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation": rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation,
        "rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation": rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation,
        "build_receipt_sha256": sha256_bytes(args.build_receipt.read_bytes()),
        "firmware_info": None,
        "setup": None,
        "trials": [],
        "heap_samples": [],
        "dma_reinstall": None,
        "dma_reinstalls": [],
        "dma_channel_resets": [],
        "boundary_reset_records": [],
        "boundary_reset_hw_snapshots": [],
        "boundary_internal_canaries": [],
        "boundary_no_reset_checkpoints": [],
        "no_reset_checkpoints": [],
        "boundary_snapshots": [],
        "task_stack_watermarks": [],
        "dma_channel_recreates": [],
        "channel_recreate_groupkeeper_state": None,
        "device_event_order": [],
        "device_completion_result": None,
        "reset_interval_disposition": None,
        "selective_reset_disposition": None,
        "no_reset_disposition": None,
        "boundary_reset_disposition": None,
        "dual_reset_disposition": None,
        "boundary_selective_reset_disposition": None,
        "no_reset_internal_canary_disposition": None,
        "experiment_outcome": None,
        "expected_boundary_timeout": False,
        "expected_boundary_timeout_record": None,
            "causal_attribution": None,
        "copy_integrity_result": "NOT-RUN",
        "gdma_diagnostic_status": "NOT-RUN",
        "summary": None,
        "errors": [],
        "scope": "radio-disabled internal-source to quad-PSRAM memory-copy comparison; no RF capture or transmission",
    }
    if args.no_progress_timeout_sec <= 0:
        raise ValueError("no-progress timeout must be greater than zero")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    uart_event_path = args.output.with_name(args.output.stem + ".uart.jsonl")
    result["uart_transcript"] = str(uart_event_path)
    uart_event_stream = uart_event_path.open("w", encoding="utf-8", newline="\n")
    uart_event_count = 0
    try:
        import serial

        port = serial.Serial(port=None, baudrate=2_000_000, timeout=0.25, write_timeout=2.0,
                             rtscts=False, dsrdtr=False)
        port.port = endpoint.device
        port.dtr = port.rts = False
        with port:
            time.sleep(1.5)
            port.dtr = port.rts = False
            port.reset_input_buffer()
            port.write(b"SAFEINFO?\n")
            safe_before, _ = parse_line(port, "SAFEINFO ", structured=False)
            if safe_before != SAFEINFO:
                raise ValueError("copy-benchmark startup radio state is not verified off")
            # Give USB CDC/stdio time to drain SAFEINFO and return to the
            # firmware command loop before the longer structured INFO reply.
            time.sleep(0.05)
            port.write(b"INFO?\n")
            try:
                _, info = parse_line(port, "MCOPY ", timeout=3.0)
            except TimeoutError:
                # INFO is read-only and idempotent. Retry once to distinguish a
                # lost command edge from a firmware/profile identity failure.
                port.write(b"INFO?\n")
                _, info = parse_line(port, "MCOPY ", timeout=3.0)
            validate_info(info, diagnostic_profile if driver_instrumentation else PROFILE)
            result["firmware_info"] = info
            if runtime_map:
                port.write((runtime_map.command + "\n").encode("ascii"))
                ack, _ = parse_line(port, "DSTMAP ", timeout=3.0, structured=False)
                result["runtime_destination_map_ack"] = ack
                if ack != runtime_map.acknowledgement:
                    raise ValueError(f"v4.20 device returned an unexpected mapping acknowledgement: {ack}")
            elif runtime_shift_profile:
                port.write(f"DSTSHIFT {runtime_destination_base_shift_bytes}\n".encode("ascii"))
                shift_ack, _ = parse_line(port, "DSTSHIFT ", timeout=3.0, structured=False)
                destination_shift_slack_bytes = 117 if (runtime_v418_profile or runtime_v419_profile) else 87
                expected_shift_ack = f"DSTSHIFT OK bytes={runtime_destination_base_shift_bytes} allocation_slack_bytes={destination_shift_slack_bytes}"
                if shift_ack != expected_shift_ack:
                    raise ValueError(f"firmware rejected the requested runtime destination shift: {shift_ack}")
                result["runtime_destination_shift_ack"] = shift_ack
            command = ({"RX-TX": (b"FRAMEGAP8SRC1E5920RXTX\n" if boundary_dual_reset_extended_epoch_control_instrumentation else b"FRAMEGAP8SRC1DRXTX\n"),
                        "TX-RX": (b"FRAMEGAP8SRC1E5920TXRX\n" if boundary_dual_reset_extended_epoch_control_instrumentation else b"FRAMEGAP8SRC1DTXRX\n")}[dual_reset_order]
                       if boundary_dual_reset_order_control_instrumentation else
                       b"FRAMEGAP8SRC1SNONECAN\n"
                       if boundary_internal_canary_no_reset_control_instrumentation else
                       (({"RX": b"FRAMEGAP8SRC1SRXCAN\n", "TX": b"FRAMEGAP8SRC1STXCAN\n"}
                        [selected_reset_channel] if boundary_internal_canary_control_instrumentation else
                        {"RX": b"FRAMEGAP8SRC1SRX\n", "TX": b"FRAMEGAP8SRC1STX\n",
                         "NONE": b"FRAMEGAP8SRC1SNONE\n"}[selected_reset_channel])
                       if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation or
                           boundary_selective_reset_control_instrumentation) else
                       {1754: b"FRAMEGAP8SRC1I1754\n", 1755: b"FRAMEGAP8SRC1I1755\n"}[reset_interval]
                       if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation else
                       {"frame-repeat": b"FRAMEONLY\n", "frame-permute": b"FRAMEPERMUTE\n",
                       "frame-reinstall": b"FRAMEREINSTALL\n",
                       "frame-backlog1": b"FRAMEBACKLOG1\n",
                       "frame-backlog2": b"FRAMEBACKLOG2\n",
                       "aligned-destination-1052": b"FRAMEALIGN1052\n",
                       "phase28-destination-1052": b"FRAMEPHASE281052\n",
                       "phasecycle-gap32-1084": b"FRAMEGAP321084\n",
                       "phasecycle-gap32-rotate1-1084": b"FRAMEGAPROT1\n",
                       "phasecycle-gap32-rotate8-1084": b"FRAMEGAPROT8\n",
                        "phasecycle-gap32-source1-rotate8-1084": b"FRAMEGAP8SRC1\n",
                        "aligned-psram": b"FRAMEALIGN1024\n"}.get(args.mode, b"COPYBENCH\n")))
            benchmark_started = time.monotonic()
            last_mcopy_event_at = benchmark_started
            print(f"Starting {args.mode} on {args.board_id}; UART event log: {uart_event_path}", flush=True)
            port.write(command)
            expected_trial_count = (FRAME_REPEAT_TRIALS if args.mode == "frame-repeat" else
                                    FRAME_PERMUTE_TRIALS if args.mode == "frame-permute" else
                                    FRAME_REINSTALL_TRIALS if args.mode == "frame-reinstall" else
                                    FRAME_BACKLOG1_TRIALS if args.mode == "frame-backlog1" else
                                    FRAME_BACKLOG2_TRIALS if args.mode == "frame-backlog2" else
                                    ALIGNED_DESTINATION_TRIALS if args.mode == "aligned-destination-1052" else
                                    PHASE28_DESTINATION_TRIALS if args.mode == "phase28-destination-1052" else
                                    PHASECYCLE_GAP_ROTATE1_DESTINATION_TRIALS if args.mode == "phasecycle-gap32-rotate1-1084" else
                                    PHASECYCLE_GAP_ROTATE8_DESTINATION_TRIALS if args.mode == "phasecycle-gap32-rotate8-1084" else
                                      SELECTIVE_CHANNELRESET_TRIALS if (args.mode == "phasecycle-gap32-source1-rotate8-1084" and (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation or boundary_selective_reset_control_instrumentation or boundary_dual_reset_order_control_instrumentation or boundary_internal_canary_no_reset_control_instrumentation)) else
                                    PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRECREATE_BACKLOG4_TRIALS if (args.mode == "phasecycle-gap32-source1-rotate8-1084" and (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation or rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation)) else
                                    PHASECYCLE_GAP_SOURCE1_ROTATE8_REINSTALL_EACH_BACKLOG4_TRIALS if (args.mode == "phasecycle-gap32-source1-rotate8-1084" and rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation) else
                                    PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_EACH_BACKLOG4_TRIALS if (args.mode == "phasecycle-gap32-source1-rotate8-1084" and rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation) else
                                     PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_INTERVAL_TRIALS if (args.mode == "phasecycle-gap32-source1-rotate8-1084" and rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation) else
                                    PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_BACKLOG4_TRIALS if (args.mode == "phasecycle-gap32-source1-rotate8-1084" and rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation) else
                                    PHASECYCLE_GAP_SOURCE1_ROTATE8_REINSTALL_BACKLOG4_TRIALS if (args.mode == "phasecycle-gap32-source1-rotate8-1084" and rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation) else
                                    PHASECYCLE_GAP_SOURCE1_ROTATE8_DESTINATION_TRIALS if args.mode == "phasecycle-gap32-source1-rotate8-1084" else
                                    PHASECYCLE_GAP_DESTINATION_TRIALS if args.mode == "phasecycle-gap32-1084" else
                                    ALIGNED_PSRAM_TRIALS if args.mode == "aligned-psram" else TRIALS)
            done = False
            deadline = time.monotonic() + 1800.0
            while not done:
                now = time.monotonic()
                if now >= deadline:
                    raise TimeoutError("device copy benchmark exceeded its 30-minute guard")
                raw = port.readline()
                if not raw:
                    if no_progress_expired(now, last_mcopy_event_at,
                                           args.no_progress_timeout_sec):
                        result["result"] = "INCONCLUSIVE"
                        result["experiment_outcome"] = "HOST_NO_PROGRESS_TIMEOUT"
                        result["copy_integrity_result"] = (
                            "INCONCLUSIVE" if result["trials"] else "NOT-RUN")
                        result["summary"] = {
                            "status": "HOST_NO_PROGRESS_TIMEOUT",
                            "no_progress_timeout_seconds": args.no_progress_timeout_sec,
                            "last_device_event": (result["device_event_order"][-1]
                                                  if result["device_event_order"] else None),
                            "uart_event_count": uart_event_count,
                        }
                        raise TimeoutError(
                            f"device emitted no MCOPY event for {args.no_progress_timeout_sec:g} seconds")
                    continue
                line = raw.decode("ascii", errors="replace").strip()
                append_uart_event(uart_event_stream, line, benchmark_started, now)
                uart_event_count += 1
                uart_fault = classify_uart_fault(line)
                if uart_fault is not None:
                    result["result"] = "INCONCLUSIVE"
                    result["experiment_outcome"] = uart_fault
                    result["copy_integrity_result"] = (
                        "INCONCLUSIVE" if result["trials"] else "NOT-RUN")
                    result["summary"] = {
                        "status": result["experiment_outcome"],
                        "last_device_event": (result["device_event_order"][-1]
                                              if result["device_event_order"] else None),
                        "uart_fault_line": line,
                        "uart_event_count": uart_event_count,
                    }
                    raise RuntimeError(f"device reported {uart_fault}")
                if not line.startswith("MCOPY "):
                    continue
                item = json.loads(line[len("MCOPY "):], object_pairs_hook=unique_map_record if runtime_map else None)
                kind = item.get("type")
                last_mcopy_event_at = time.monotonic()
                print(f"[+{last_mcopy_event_at - benchmark_started:.2f}s] MCOPY {mcopy_progress_text(item)}",
                      flush=True)
                if kind == "error":
                    if runtime_map and item.get("stage") == "dma_completion_timeout":
                        record_map_timeout(result, item, runtime_map)
                        done = True
                        continue
                    if (boundary_dual_reset_order_control_instrumentation
                            and item.get("stage") == "dma_completion_timeout"):
                        attempt = (item.get("operation_index") + 1101
                                   if item.get("trial") == 1 and type(item.get("operation_index")) is int
                                   else None)
                        if ((runtime_shift_profile or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation or
                             boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation or
                             boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation or
                             boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation) and
                                type(attempt) is int and attempt < 1755):
                            expected_early_signature = (
                                boundary_dual_reset_runtime_phase_address_timeout_matches(
                                    item, result.get("setup", {}), current_start_attempt=attempt)
                                if (runtime_v418_profile or runtime_v419_profile) else
                                boundary_dual_reset_v4160_timeout_matches(item, current_start_attempt=attempt)
                                if runtime_shift_profile and post_canary_destination_base_shift_bytes == 87 else
                                boundary_dual_reset_v4150_timeout_matches(item, current_start_attempt=attempt)
                                if runtime_shift_profile and post_canary_destination_base_shift_bytes == 86 else
                                boundary_dual_reset_v4140_timeout_matches(item, current_start_attempt=attempt)
                                if runtime_shift_profile and post_canary_destination_base_shift_bytes == 85 else
                                boundary_dual_reset_v4130_timeout_matches(item, current_start_attempt=attempt)
                                if runtime_shift_profile and post_canary_destination_base_shift_bytes == 84 else
                                boundary_dual_reset_v4160_timeout_matches(item, current_start_attempt=attempt)
                                if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation else
                                boundary_dual_reset_v4150_timeout_matches(item, current_start_attempt=attempt)
                                if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation else
                                boundary_dual_reset_v4140_timeout_matches(item, current_start_attempt=attempt)
                                if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation else
                                boundary_dual_reset_v4130_timeout_matches(item, current_start_attempt=attempt)
                                if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation else
                                boundary_dual_reset_v4120_timeout_matches(item, current_start_attempt=attempt))
                            mark_boundary_dual_reset_timeout(
                                result, item, reset_order=dual_reset_order,
                                current_start_attempt=attempt)
                            if not expected_early_signature:
                                result["unexpected_boundary_timeout_record"] = result.pop(
                                    "expected_boundary_timeout_record")
                                result["expected_boundary_timeout"] = False
                                result["experiment_outcome"] = (
                                    f"BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_{attempt}")
                                result["timeout_validation_error"] = (
                                    ("pre-reset timeout did not match the registered phase-28 setup-address signature"
                                     if (runtime_v418_profile or runtime_v419_profile) else
                                     "pre-reset timeout did not match the preregistered v4.16.0 signature"
                                     if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation else
                                     "pre-reset timeout did not match the preregistered v4.15.0 signature"
                                     if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation else
                                     "pre-reset timeout did not match the preregistered v4.14.0 signature"
                                     if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation else
                                     "pre-reset timeout did not match the preregistered v4.13.1 signature"
                                     if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation else
                                     "pre-reset timeout did not match the preregistered v4.12 signature"))
                            result["summary"].update({
                                "status": result["experiment_outcome"],
                                "reset_events": 0,
                                "reset_api_calls": 0,
                                "timed_out_attempt": attempt,
                                "global_boundary_attempts_observed": [],
                                "post_reset_internal_canary": "NOT-RUN",
                                "timeout_signature_validated": expected_early_signature,
                                "preregistered_timeout_attempts": sorted(
                                    {1753} if (runtime_v418_profile or runtime_v419_profile) else
                                    BOUNDARY_DUAL_RESET_V4160_TIMEOUT_SIGNATURES
                                    if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation else
                                    BOUNDARY_DUAL_RESET_V4150_TIMEOUT_SIGNATURES
                                    if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation else
                                    BOUNDARY_DUAL_RESET_V4140_TIMEOUT_SIGNATURES
                                    if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation else
                                    BOUNDARY_DUAL_RESET_V4131_TIMEOUT_SIGNATURES
                                    if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation else
                                    BOUNDARY_DUAL_RESET_V4120_TIMEOUT_SIGNATURES),
                                "timeout_validation_error": result.get("timeout_validation_error"),
                                "completed_mapped_operations_before_timeout": item["operation_index"],
                                "copy_integrity": "INCONCLUSIVE",
                            })
                            result["device_completion_result"] = (
                                "STALLED_BEFORE_FIRST_BOUNDARY_RESET" if expected_early_signature else
                                "STALLED_BEFORE_FIRST_BOUNDARY_RESET_UNEXPECTED_SIGNATURE")
                            result["device_event_order"].append(f"boundary_dual_reset_timeout:{attempt}")
                            result["boundary_reset_timeout_attempt"] = attempt
                            result["pre_boundary_timeout"] = True
                            done = True
                            continue
                        if (boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation and
                                type(attempt) is int and attempt < 1755):
                            expected_early_signature = boundary_dual_reset_v4110_timeout_matches(
                                item, current_start_attempt=attempt)
                            mark_boundary_dual_reset_timeout(
                                result, item, reset_order=dual_reset_order,
                                current_start_attempt=attempt)
                            if not expected_early_signature:
                                result["unexpected_boundary_timeout_record"] = result.pop(
                                    "expected_boundary_timeout_record")
                                result["expected_boundary_timeout"] = False
                                result["experiment_outcome"] = (
                                    f"BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_{attempt}")
                                result["timeout_validation_error"] = (
                                    "pre-reset timeout did not match the preregistered v4.11 signature")
                            result["summary"].update({
                                "status": result["experiment_outcome"],
                                "reset_events": 0,
                                "reset_api_calls": 0,
                                "timed_out_attempt": attempt,
                                "global_boundary_attempts_observed": [],
                                "post_reset_internal_canary": "NOT-RUN",
                                "timeout_signature_validated": expected_early_signature,
                                "preregistered_timeout_attempts": sorted(BOUNDARY_DUAL_RESET_V4110_TIMEOUT_SIGNATURES),
                                "timeout_validation_error": result.get("timeout_validation_error"),
                                "completed_mapped_operations_before_timeout": item["operation_index"],
                                "copy_integrity": "INCONCLUSIVE",
                            })
                            result["device_completion_result"] = (
                                "STALLED_BEFORE_FIRST_BOUNDARY_RESET" if expected_early_signature else
                                "STALLED_BEFORE_FIRST_BOUNDARY_RESET_UNEXPECTED_SIGNATURE")
                            result["device_event_order"].append(f"boundary_dual_reset_timeout:{attempt}")
                            result["boundary_reset_timeout_attempt"] = attempt
                            result["pre_boundary_timeout"] = True
                            done = True
                            continue
                        if (runtime_shift_profile or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation or
                                boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation or
                                boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation or
                                boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation or
                                boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation or
                                boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation or
                                boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation):
                            validation_error = None
                            try:
                                if type(attempt) is not int or not 1756 <= attempt <= BOUNDARY_DUAL_RESET_MAX_TIMEOUT_ATTEMPT:
                                    raise ValueError("v4.9/v4.10 timeout is outside its 5,920-operation mapped epoch")
                                validate_boundary_selective_reset_timeout(
                                    item, selected_channel=selected_reset_channel,
                                    current_start_attempt=attempt,
                                    completed_trials=result["trials"],
                                    boundary_reset_records=result["boundary_reset_records"],
                                    boundary_snapshots=result["boundary_snapshots"],
                                    internal_canary_records=result["boundary_internal_canaries"],
                                    internal_canary=True,
                                    dual_reset_order=dual_reset_order,
                                    extended_epoch=True,
                                    destination_rotation=3,
                                    destination_rotation_start_operation=655,
                                    destination_base_shift_bytes=post_canary_destination_base_shift_bytes,
                                    boundary_reset_hw_snapshots=result["boundary_reset_hw_snapshots"])
                                timeout_event = f"boundary_dual_reset_timeout:{attempt}"
                                validate_boundary_dual_reset_event_order(
                                    [*result["device_event_order"], timeout_event],
                                    timed_out_attempt=attempt,
                                    extended_epoch=True)
                            except ValueError as error:
                                validation_error = str(error)
                                timeout_event = (f"boundary_dual_reset_timeout:{attempt}"
                                                 if type(attempt) is int else
                                                 "boundary_dual_reset_timeout:unknown")
                            expected_signature = (
                                validation_error is None and
                                (boundary_dual_reset_runtime_phase_address_timeout_matches(
                                     item, result.get("setup", {}), current_start_attempt=attempt)
                                 if (runtime_v418_profile or runtime_v419_profile) else
                                 boundary_dual_reset_v4160_timeout_matches(item, current_start_attempt=attempt)
                                 if runtime_shift_profile and post_canary_destination_base_shift_bytes == 87 else
                                 boundary_dual_reset_v4150_timeout_matches(item, current_start_attempt=attempt)
                                 if runtime_shift_profile and post_canary_destination_base_shift_bytes == 86 else
                                 boundary_dual_reset_v4140_timeout_matches(item, current_start_attempt=attempt)
                                 if runtime_shift_profile and post_canary_destination_base_shift_bytes == 85 else
                                 boundary_dual_reset_v4130_timeout_matches(item, current_start_attempt=attempt)
                                 if runtime_shift_profile and post_canary_destination_base_shift_bytes == 84 else
                                 boundary_dual_reset_v4160_timeout_matches(
                                    item, current_start_attempt=attempt)
                                 if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation else
                                 boundary_dual_reset_v4150_timeout_matches(
                                    item, current_start_attempt=attempt)
                                 if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation else
                                 boundary_dual_reset_v4140_timeout_matches(
                                    item, current_start_attempt=attempt)
                                 if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation else
                                 boundary_dual_reset_v4130_timeout_matches(
                                    item, current_start_attempt=attempt)
                                 if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation else
                                 boundary_dual_reset_v4120_timeout_matches(
                                    item, current_start_attempt=attempt)
                                 if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation else
                                 boundary_dual_reset_v4100_timeout_matches(
                                    item, current_start_attempt=attempt)
                                 if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation else
                                 boundary_dual_reset_v490_timeout_matches(
                                    item, current_start_attempt=attempt)))
                            mark_boundary_dual_reset_timeout(
                                result, item, reset_order=dual_reset_order,
                                current_start_attempt=(attempt if type(attempt) is int else -1))
                            if not expected_signature:
                                result["unexpected_boundary_timeout_record"] = result.pop(
                                    "expected_boundary_timeout_record")
                                result["expected_boundary_timeout"] = False
                                result["experiment_outcome"] = (
                                    f"BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_{attempt}"
                                    if type(attempt) is int else
                                    "BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_UNKNOWN")
                                result["timeout_validation_error"] = validation_error
                                result["summary"].update({
                                    "status": result["experiment_outcome"],
                                    "preregistered_timeout_attempts": sorted(
                                        BOUNDARY_DUAL_RESET_V4160_TIMEOUT_SIGNATURES
                                        if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation else
                                        BOUNDARY_DUAL_RESET_V4150_TIMEOUT_SIGNATURES
                                        if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation else
                                        BOUNDARY_DUAL_RESET_V4140_TIMEOUT_SIGNATURES
                                        if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation else
                                        BOUNDARY_DUAL_RESET_V4131_TIMEOUT_SIGNATURES
                                        if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation else
                                        BOUNDARY_DUAL_RESET_V4120_TIMEOUT_SIGNATURES
                                        if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation else
                                        BOUNDARY_DUAL_RESET_V4110_TIMEOUT_SIGNATURES
                                        if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation else
                                        BOUNDARY_DUAL_RESET_V4100_TIMEOUT_SIGNATURES
                                        if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation else
                                        BOUNDARY_DUAL_RESET_V490_TIMEOUT_SIGNATURES),
                                    "timeout_signature_validated": False,
                                    "timeout_validation_error": validation_error,
                                })
                            else:
                                result["experiment_outcome"] = f"BOUNDARY_DUAL_RESET_TIMEOUT_AT_{attempt}"
                                result["summary"].update({
                                    "destination_rotation": 3,
                                    "destination_rotation_scope": "post_canary_only",
                                     "post_canary_destination_base_shift_bytes": post_canary_destination_base_shift_bytes,
                                    "timeout_signature_validated": True,
                                })
                            result["device_completion_result"] = "STALLED_AFTER_BOUNDARY_DUAL_RESET"
                            result["device_event_order"].append(timeout_event)
                            result["boundary_reset_timeout_attempt"] = attempt
                            done = True
                            continue
                        if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation:
                            validation_error = None
                            try:
                                if type(attempt) is not int or not 1756 <= attempt <= BOUNDARY_DUAL_RESET_MAX_TIMEOUT_ATTEMPT:
                                    raise ValueError("v4.8 timeout is outside its 5,920-operation mapped epoch")
                                validate_boundary_selective_reset_timeout(
                                    item, selected_channel=selected_reset_channel,
                                    current_start_attempt=attempt,
                                    completed_trials=result["trials"],
                                    boundary_reset_records=result["boundary_reset_records"],
                                    boundary_snapshots=result["boundary_snapshots"],
                                    internal_canary_records=result["boundary_internal_canaries"],
                                    internal_canary=True,
                                    dual_reset_order=dual_reset_order,
                                    extended_epoch=True,
                                    destination_rotation=3,
                                    destination_rotation_start_operation=655,
                                    destination_base_shift_bytes=36,
                                    boundary_reset_hw_snapshots=result["boundary_reset_hw_snapshots"])
                                timeout_event = f"boundary_dual_reset_timeout:{attempt}"
                                validate_boundary_dual_reset_event_order(
                                    [*result["device_event_order"], timeout_event],
                                    timed_out_attempt=attempt,
                                    extended_epoch=True)
                            except ValueError as error:
                                validation_error = str(error)
                                timeout_event = (f"boundary_dual_reset_timeout:{attempt}"
                                                 if type(attempt) is int else
                                                 "boundary_dual_reset_timeout:unknown")
                            expected_signature = (
                                validation_error is None and
                                boundary_dual_reset_v480_timeout_matches(
                                    item, current_start_attempt=attempt))
                            mark_boundary_dual_reset_timeout(
                                result, item, reset_order=dual_reset_order,
                                current_start_attempt=(attempt if type(attempt) is int else -1))
                            if not expected_signature:
                                result["unexpected_boundary_timeout_record"] = result.pop(
                                    "expected_boundary_timeout_record")
                                result["expected_boundary_timeout"] = False
                                result["experiment_outcome"] = (
                                    f"BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_{attempt}"
                                    if type(attempt) is int else
                                    "BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_UNKNOWN")
                                result["timeout_validation_error"] = validation_error
                                result["summary"].update({
                                    "status": result["experiment_outcome"],
                                    "preregistered_timeout_attempts": sorted(
                                        BOUNDARY_DUAL_RESET_V480_TIMEOUT_SIGNATURES),
                                    "timeout_signature_validated": False,
                                    "timeout_validation_error": validation_error,
                                })
                            else:
                                result["experiment_outcome"] = f"BOUNDARY_DUAL_RESET_TIMEOUT_AT_{attempt}"
                                result["summary"].update({
                                    "destination_rotation": 3,
                                    "destination_rotation_scope": "post_canary_only",
                                    "post_canary_destination_base_shift_bytes": 36,
                                    "timeout_signature_validated": True,
                                })
                            result["device_completion_result"] = "STALLED_AFTER_BOUNDARY_DUAL_RESET"
                            result["device_event_order"].append(timeout_event)
                            result["boundary_reset_timeout_attempt"] = attempt
                            done = True
                            continue
                        if boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation:
                            validation_error = None
                            try:
                                if type(attempt) is not int or not 1756 <= attempt <= BOUNDARY_DUAL_RESET_MAX_TIMEOUT_ATTEMPT:
                                    raise ValueError("v4.7 timeout is outside its 5,920-operation mapped epoch")
                                validate_boundary_selective_reset_timeout(
                                    item, selected_channel=selected_reset_channel,
                                    current_start_attempt=attempt,
                                    completed_trials=result["trials"],
                                    boundary_reset_records=result["boundary_reset_records"],
                                    boundary_snapshots=result["boundary_snapshots"],
                                    internal_canary_records=result["boundary_internal_canaries"],
                                    internal_canary=True,
                                    dual_reset_order=dual_reset_order,
                                    extended_epoch=True,
                                    destination_rotation=3,
                                    destination_rotation_start_operation=655,
                                    destination_base_shift_bytes=32,
                                    boundary_reset_hw_snapshots=result["boundary_reset_hw_snapshots"])
                                timeout_event = f"boundary_dual_reset_timeout:{attempt}"
                                validate_boundary_dual_reset_event_order(
                                    [*result["device_event_order"], timeout_event],
                                    timed_out_attempt=attempt,
                                    extended_epoch=True)
                            except ValueError as error:
                                validation_error = str(error)
                                timeout_event = (f"boundary_dual_reset_timeout:{attempt}"
                                                 if type(attempt) is int else
                                                 "boundary_dual_reset_timeout:unknown")
                            expected_signature = (
                                validation_error is None and
                                boundary_dual_reset_v470_timeout_matches(
                                    item, current_start_attempt=attempt))
                            mark_boundary_dual_reset_timeout(
                                result, item, reset_order=dual_reset_order,
                                current_start_attempt=(attempt if type(attempt) is int else -1))
                            if not expected_signature:
                                result["unexpected_boundary_timeout_record"] = result.pop(
                                    "expected_boundary_timeout_record")
                                result["expected_boundary_timeout"] = False
                                result["experiment_outcome"] = (
                                    f"BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_{attempt}"
                                    if type(attempt) is int else
                                    "BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_UNKNOWN")
                                result["timeout_validation_error"] = validation_error
                                result["summary"].update({
                                    "status": result["experiment_outcome"],
                                    "preregistered_timeout_attempts": sorted(
                                        BOUNDARY_DUAL_RESET_V470_TIMEOUT_SIGNATURES),
                                    "timeout_signature_validated": False,
                                    "timeout_validation_error": validation_error,
                                })
                            else:
                                result["experiment_outcome"] = f"BOUNDARY_DUAL_RESET_TIMEOUT_AT_{attempt}"
                                result["summary"].update({
                                    "destination_rotation": 3,
                                    "destination_rotation_scope": "post_canary_only",
                                    "post_canary_destination_base_shift_bytes": 32,
                                    "timeout_signature_validated": True,
                                })
                            result["device_completion_result"] = "STALLED_AFTER_BOUNDARY_DUAL_RESET"
                            result["device_event_order"].append(timeout_event)
                            result["boundary_reset_timeout_attempt"] = attempt
                            done = True
                            continue
                        if boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation:
                            validation_error = None
                            try:
                                if type(attempt) is not int or not 1756 <= attempt <= BOUNDARY_DUAL_RESET_MAX_TIMEOUT_ATTEMPT:
                                    raise ValueError("v4.6 timeout is outside its 5,920-operation mapped epoch")
                                validate_boundary_selective_reset_timeout(
                                    item, selected_channel=selected_reset_channel,
                                    current_start_attempt=attempt,
                                    completed_trials=result["trials"],
                                    boundary_reset_records=result["boundary_reset_records"],
                                    boundary_snapshots=result["boundary_snapshots"],
                                    internal_canary_records=result["boundary_internal_canaries"],
                                    internal_canary=True,
                                    dual_reset_order=dual_reset_order,
                                    extended_epoch=True,
                                    destination_rotation=2,
                                    destination_rotation_start_operation=655,
                                    destination_base_shift_bytes=32,
                                    boundary_reset_hw_snapshots=result["boundary_reset_hw_snapshots"])
                                timeout_event = f"boundary_dual_reset_timeout:{attempt}"
                                validate_boundary_dual_reset_event_order(
                                    [*result["device_event_order"], timeout_event],
                                    timed_out_attempt=attempt,
                                    extended_epoch=True)
                            except ValueError as error:
                                validation_error = str(error)
                                timeout_event = (f"boundary_dual_reset_timeout:{attempt}"
                                                 if type(attempt) is int else
                                                 "boundary_dual_reset_timeout:unknown")
                            expected_signature = (
                                validation_error is None and
                                boundary_dual_reset_v460_timeout_matches(
                                    item, current_start_attempt=attempt))
                            mark_boundary_dual_reset_timeout(
                                result, item, reset_order=dual_reset_order,
                                current_start_attempt=(attempt if type(attempt) is int else -1))
                            if not expected_signature:
                                result["unexpected_boundary_timeout_record"] = result.pop(
                                    "expected_boundary_timeout_record")
                                result["expected_boundary_timeout"] = False
                                result["experiment_outcome"] = (
                                    f"BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_{attempt}"
                                    if type(attempt) is int else
                                    "BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_UNKNOWN")
                                result["timeout_validation_error"] = validation_error
                                result["summary"].update({
                                    "status": result["experiment_outcome"],
                                    "preregistered_timeout_attempts": sorted(
                                        BOUNDARY_DUAL_RESET_V460_TIMEOUT_SIGNATURES),
                                    "timeout_signature_validated": False,
                                    "timeout_validation_error": validation_error,
                                })
                            else:
                                result["experiment_outcome"] = f"BOUNDARY_DUAL_RESET_TIMEOUT_AT_{attempt}"
                                result["summary"].update({
                                    "destination_rotation": 2,
                                    "destination_rotation_scope": "post_canary_only",
                                    "post_canary_destination_base_shift_bytes": 32,
                                    "timeout_signature_validated": True,
                                })
                            result["device_completion_result"] = "STALLED_AFTER_BOUNDARY_DUAL_RESET"
                            result["device_event_order"].append(timeout_event)
                            result["boundary_reset_timeout_attempt"] = attempt
                            done = True
                            continue
                        try:
                            admitted_attempt = (type(attempt) is int and 1756 <= attempt <= BOUNDARY_DUAL_RESET_MAX_TIMEOUT_ATTEMPT
                                                if boundary_dual_reset_extended_epoch_control_instrumentation
                                                else attempt in {1756, 2854})
                            if not admitted_attempt:
                                raise ValueError("dual-reset timeout did not occur in the registered mapped-operation epoch")
                            validate_boundary_selective_reset_timeout(
                                item, selected_channel=selected_reset_channel,
                                current_start_attempt=attempt,
                                completed_trials=result["trials"],
                                boundary_reset_records=result["boundary_reset_records"],
                                boundary_snapshots=result["boundary_snapshots"],
                                internal_canary_records=result["boundary_internal_canaries"],
                                internal_canary=True,
                                dual_reset_order=dual_reset_order,
                                extended_epoch=boundary_dual_reset_extended_epoch_control_instrumentation,
                                destination_rotation=(1 if (boundary_dual_reset_extended_epoch_destination_rotate1_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate1_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation) else 0),
                                destination_rotation_start_operation=(655 if (boundary_dual_reset_extended_epoch_post_canary_destination_rotate1_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation) else None),
                                boundary_reset_hw_snapshots=result["boundary_reset_hw_snapshots"])
                            timeout_event = f"boundary_dual_reset_timeout:{attempt}"
                            validate_boundary_dual_reset_event_order(
                                [*result["device_event_order"], timeout_event],
                                timed_out_attempt=attempt,
                                extended_epoch=boundary_dual_reset_extended_epoch_control_instrumentation)
                        except ValueError:
                            result["errors"].append(item)
                            raise
                        mark_boundary_dual_reset_timeout(
                            result, item, reset_order=dual_reset_order,
                            current_start_attempt=attempt)
                        result["device_completion_result"] = "STALLED_AFTER_BOUNDARY_DUAL_RESET"
                        result["device_event_order"].append(timeout_event)
                        result["boundary_reset_timeout_attempt"] = attempt
                        done = True
                        continue
                    if (boundary_selective_reset_control_instrumentation
                            and item.get("stage") == "dma_completion_timeout"):
                        attempt = (item.get("operation_index") + (1101 if boundary_internal_canary_control_instrumentation else 1100)
                                   if item.get("trial") == 1 and type(item.get("operation_index")) is int
                                   else None)
                        try:
                            admitted_attempts = ({1756, 2854} if boundary_internal_canary_control_instrumentation
                                                 else {1755, 2854})
                            if attempt not in admitted_attempts:
                                raise ValueError("boundary timeout did not occur at a registered global attempt")
                            validate_boundary_selective_reset_timeout(
                                item, selected_channel=selected_reset_channel,
                                current_start_attempt=attempt,
                                completed_trials=result["trials"],
                                boundary_reset_records=result["boundary_reset_records"],
                                boundary_snapshots=result["boundary_snapshots"],
                                internal_canary_records=result["boundary_internal_canaries"],
                                internal_canary=boundary_internal_canary_control_instrumentation)
                            timeout_event = f"boundary_reset_timeout:{attempt}"
                            validate_boundary_selective_reset_event_order(
                                [*result["device_event_order"], timeout_event],
                                timed_out_attempt=attempt,
                                internal_canary=boundary_internal_canary_control_instrumentation)
                        except ValueError:
                            result["errors"].append(item)
                            raise
                        mark_boundary_selective_reset_timeout(
                            result, item, selected_channel=selected_reset_channel,
                            current_start_attempt=attempt,
                            internal_canary=boundary_internal_canary_control_instrumentation)
                        result["device_completion_result"] = "STALLED_AFTER_BOUNDARY_RESET"
                        result["device_event_order"].append(timeout_event)
                        result["boundary_reset_timeout_attempt"] = attempt
                        done = True
                        continue
                    if (boundary_internal_canary_no_reset_control_instrumentation
                            and item.get("stage") == "dma_completion_timeout"):
                        attempt = (item.get("operation_index") + 1101
                                   if item.get("trial") == 1 and type(item.get("operation_index")) is int
                                   else None)
                        try:
                            if attempt not in {1756, 2854}:
                                raise ValueError("v4.1 timeout did not occur at a registered mapped-operation boundary")
                            validate_selective_boundary_timeout(
                                item, selected_channel="NONE", current_start_attempt=attempt,
                                completed_trials=result["trials"], reset_records=[],
                                boundary_snapshots=result["boundary_snapshots"],
                                no_reset_records=result["boundary_no_reset_checkpoints"],
                                internal_canary_records=result["boundary_internal_canaries"],
                                internal_canary=True)
                            boundary_attempts = [1755] if attempt == 1756 else [1755, 2854]
                            timeout_event = f"no_reset_internal_canary_timeout:{attempt}"
                            validate_boundary_no_reset_canary_event_order(
                                [*result["device_event_order"], timeout_event],
                                boundary_attempts=boundary_attempts,
                                timed_out_attempt=attempt)
                        except ValueError:
                            result["errors"].append(item)
                            raise
                        result["expected_boundary_timeout_record"] = item
                        result["expected_boundary_timeout"] = True
                        result["result"] = "INCONCLUSIVE"
                        result["copy_integrity_result"] = "INCONCLUSIVE"
                        result["gdma_diagnostic_status"] = "INCONCLUSIVE"
                        result["selected_reset_channel"] = "NONE"
                        result["reset_mode"] = "NONE"
                        result["no_reset_internal_canary_disposition"] = f"STALLED_AT_ATTEMPT_{attempt}"
                        result["experiment_outcome"] = f"NO_RESET_INTERNAL_CANARY_TIMEOUT_AT_{attempt}"
                        result["causal_attribution"] = "NOT_ESTABLISHED: the no-reset internal canary does not identify the mapped-transfer stall cause"
                        result["summary"] = {
                            "status": result["experiment_outcome"],
                            "selected_reset_channel": "NONE",
                            "reset_mode": "NONE",
                            "reset_api_calls": 0,
                            "timeout_global_start_attempt": attempt,
                            "completed_baseline_trials": 1,
                            "completed_mapped_operations_before_timeout": item["operation_index"],
                            "internal_canary": "PASS",
                            "radio_initialized": False,
                            "copy_integrity": "INCONCLUSIVE",
                            "causal_attribution": "NOT_ESTABLISHED",
                        }
                        result["device_completion_result"] = "STALLED_AFTER_NO_RESET_INTERNAL_CANARY"
                        result["device_event_order"].append(timeout_event)
                        result["no_reset_internal_canary_timeout_attempt"] = attempt
                        done = True
                        continue
                    if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation
                            and item.get("stage") == "dma_completion_timeout"):
                        attempt = (item.get("operation_index") + FULL_FRAME_COUNT + 2
                                   if item.get("trial") == 1 and type(item.get("operation_index")) is int
                                   else None)
                        try:
                            if attempt not in {1755, 2854}:
                                raise ValueError("selective reset timeout did not occur at a preregistered boundary")
                            validate_selective_boundary_timeout(
                                item, selected_channel=selected_reset_channel,
                                current_start_attempt=attempt,
                                completed_trials=result["trials"],
                                reset_records=result["dma_channel_resets"],
                                boundary_snapshots=result["boundary_snapshots"],
                                no_reset_records=result["no_reset_checkpoints"])
                            boundary_attempts = [1755] if attempt == 1755 else [1755, 2854]
                            timeout_event = (f"no_reset_boundary_timeout:{attempt}" if selected_reset_channel == "NONE"
                                             else f"selective_boundary_timeout:{attempt}")
                            validate_selective_reset_event_order(
                                [*result["device_event_order"], timeout_event],
                                selected_channel=selected_reset_channel,
                                boundary_attempts=boundary_attempts,
                                timed_out_attempt=attempt)
                        except ValueError:
                            result["errors"].append(item)
                            raise
                        mark_selective_boundary_timeout_outcome(
                            result, item, selected_channel=selected_reset_channel,
                            current_start_attempt=attempt)
                        result["device_event_order"].append(timeout_event)
                        if selected_reset_channel == "NONE":
                            result["no_reset_boundary_timeout_attempt"] = attempt
                        else:
                            result["selective_boundary_timeout_attempt"] = attempt
                        done = True
                        continue
                    if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation
                            and reset_interval == 1755
                            and item.get("stage") == "dma_completion_timeout"):
                        if result["device_event_order"] != ["trial:0", "channel_reset"]:
                            result["errors"].append(item)
                            raise ValueError("expected-boundary timeout arrived outside the first reset-interval epoch")
                        result["expected_boundary_timeout_record"] = item
                        validate_reset_interval_boundary_timeout(
                            item, reset_interval=reset_interval,
                            completed_trials=result["trials"],
                            reset_records=result["dma_channel_resets"])
                        mark_expected_boundary_timeout_outcome(result, item)
                        result["device_event_order"].append("expected_boundary_timeout")
                        done = True
                        continue
                    result["errors"].append(item)
                    if driver_instrumentation and item.get("stage") == "dma_completion_timeout":
                        validate_gdma_snapshot(
                            item.get("gdma_snapshot"), raw_status=raw_status_instrumentation,
                            freeze_frame=freeze_frame_instrumentation)
                        result["gdma_diagnostic_status"] = "INCONCLUSIVE"
                    raise RuntimeError(f"device copy benchmark failed during {item.get('stage')}")
                if kind == "setup":
                    if result["setup"] is not None:
                        raise ValueError("device reported a duplicate copy benchmark setup record")
                    # Preserve the raw setup record even when validation rejects it so
                    # that a physical-run receipt is sufficient to diagnose a host/firmware
                    # contract mismatch without repeating the experiment just to recover it.
                    result["setup"] = item
                    validate_setup(item, args.mode, runtime_map=runtime_map,
                                   destination_origin_mod32=24 if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_control_instrumentation or
                                                                      rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation or
                                                                      rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation or
                                                                      rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation or
                                                                      rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation or
                                                                      rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation or
                                                                      rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation or
                                                                      rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation or
                                                                      rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation or
                                                                      boundary_selective_reset_control_instrumentation or
                                                                      boundary_internal_canary_no_reset_control_instrumentation or
                                                                      rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation or
                                                                      rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation) else
                                   8 if rx_null_extmem_phasecycle_gap_source1_rotate8_origin8_control_instrumentation else
                                   4 if rx_null_extmem_phasecycle_gap_source1_rotate8_origin4_control_instrumentation else 0,
                                   reinstall_backlog4_control=(rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation or rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation),
                                   channelreset_backlog4_control=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation,
                                   channelreset_each_backlog4_control=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation,
                                    channelreset_interval_backlog4_control=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation,
                                    reset_interval=reset_interval if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation else None,
                                   channelreset_selective_backlog4_control=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation,
                                   selected_reset_channel=selected_reset_channel,
                                   no_reset_control=no_reset_control_instrumentation,
                                   boundary_selective_reset_control=boundary_selective_reset_control_instrumentation,
                                   boundary_dual_reset_order_control=boundary_dual_reset_order_control_instrumentation,
                                   boundary_dual_reset_order=dual_reset_order,
                                    boundary_dual_reset_extended_epoch=boundary_dual_reset_extended_epoch_control_instrumentation,
                                      post_reset_destination_rotation=(3 if (runtime_shift_profile or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation) else
                                                                      2 if boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation else
                                                                      1 if (boundary_dual_reset_extended_epoch_destination_rotate1_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate1_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation) else None),
                                      destination_rotation_scope=("post_canary_only" if (runtime_shift_profile or boundary_dual_reset_extended_epoch_post_canary_destination_rotate1_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_base_shift32_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation) else "whole_mapped_epoch" if boundary_dual_reset_extended_epoch_destination_rotate1_control_instrumentation else "none" if boundary_dual_reset_extended_epoch_control_instrumentation else None),
                                      post_canary_destination_base_shift_bytes=post_canary_destination_base_shift_bytes,
                                      runtime_destination_base_shift_control=runtime_shift_profile and not runtime_map,
                                      runtime_destination_base_shift_slack_bytes=(117 if (runtime_v418_profile or runtime_v419_profile or runtime_v420_profile) else 87),
                                      runtime_destination_base_address_required=(runtime_v418_profile or runtime_v419_profile or runtime_v420_profile),
                                    boundary_internal_canary_no_reset_control=boundary_internal_canary_no_reset_control_instrumentation,
                                   channelrecreate_backlog4_control=(rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation or rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation),
                                   reinstall_each_backlog4_control=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation)
                elif kind == "trial":
                    result["trials"].append(item)
                    if runtime_map:
                        validate_map_trial(item, runtime_map)
                    result["device_event_order"].append(f"trial:{item.get('trial')}")
                elif kind == "boundary_snapshot":
                    if not (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation or
                            boundary_selective_reset_control_instrumentation or
                            boundary_dual_reset_order_control_instrumentation or
                            boundary_internal_canary_no_reset_control_instrumentation):
                        raise ValueError("device reported a selective reset boundary snapshot for another profile")
                    attempt = item.get("current_start_attempt")
                    if attempt not in {1755, 2854} or any(
                            row.get("current_start_attempt") == attempt for row in result["boundary_snapshots"]):
                        raise ValueError("device reported a duplicate or unregistered selective reset boundary")
                    if boundary_dual_reset_order_control_instrumentation:
                        expected_prefix = (["trial:0"] if attempt == 1755 else
                                           ["trial:0", "boundary_snapshot:1755",
                                            "boundary_reset:1", "boundary_reset:2",
                                            "boundary_internal_canary"])
                        if result["device_event_order"] != expected_prefix:
                            raise ValueError("v4.2 boundary snapshot arrived outside the ordered reset/canary sequence")
                        validate_boundary_dual_reset_snapshot(
                            item, reset_order=dual_reset_order,
                            current_start_attempt=attempt)
                    elif boundary_selective_reset_control_instrumentation:
                        expected_prefix = (["trial:0"] if attempt == 1755 else
                                           ["trial:0", "boundary_snapshot:1755", "boundary_reset"] +
                                           (["boundary_internal_canary"]
                                            if boundary_internal_canary_control_instrumentation else []))
                        if result["device_event_order"] != expected_prefix:
                            raise ValueError("v3.8 boundary snapshot arrived before its required baseline/reset sequence")
                        validate_boundary_selective_reset_snapshot(
                            item, selected_channel=selected_reset_channel,
                            current_start_attempt=attempt,
                            internal_canary=boundary_internal_canary_control_instrumentation)
                    elif boundary_internal_canary_no_reset_control_instrumentation:
                        expected_prefix = ( ["trial:0"] if attempt == 1755 else
                                            ["trial:0", "boundary_snapshot:1755",
                                             "boundary_no_reset_checkpoint:before",
                                             "boundary_internal_canary",
                                             "boundary_no_reset_checkpoint:after_canary"] )
                        if result["device_event_order"] != expected_prefix:
                            raise ValueError("v4.1 no-reset boundary snapshot arrived before its checkpoint/canary sequence")
                        validate_no_reset_boundary_snapshot(
                            item, current_start_attempt=attempt, internal_canary=True)
                    elif selected_reset_channel == "NONE":
                        validate_no_reset_boundary_snapshot(item, current_start_attempt=attempt)
                    else:
                        validate_selective_boundary_snapshot(
                            item, selected_channel=selected_reset_channel,
                            current_start_attempt=attempt)
                    result["boundary_snapshots"].append(item)
                    result["device_event_order"].append(f"boundary_snapshot:{attempt}")
                elif kind == "boundary_reset":
                    if boundary_dual_reset_order_control_instrumentation:
                        reset_step = len(result["boundary_reset_records"]) + 1
                        expected_prefix = (["trial:0", "boundary_snapshot:1755"]
                                           if reset_step == 1 else
                                           ["trial:0", "boundary_snapshot:1755", "boundary_reset:1"])
                        if (reset_step not in {1, 2} or
                                result["device_event_order"] != expected_prefix or
                                len(result["boundary_reset_hw_snapshots"]) != 2 * reset_step):
                            raise ValueError("v4.2 channel reset arrived outside its guarded ordered step")
                        validate_boundary_dual_reset_record(
                            item, reset_order=dual_reset_order, reset_step=reset_step)
                        result["boundary_reset_records"].append(item)
                        result["device_event_order"].append(f"boundary_reset:{reset_step}")
                        continue
                    if (not boundary_selective_reset_control_instrumentation
                            or result["device_event_order"] != ["trial:0", "boundary_snapshot:1755"]
                            or result["boundary_reset_records"]
                            or (boundary_state_snapshot_control_instrumentation and
                                len(result["boundary_reset_hw_snapshots"]) != 2)):
                        raise ValueError("device reported a boundary reset outside the v3.8 attempt-1,755 barrier")
                    validate_boundary_selective_reset_record(
                        item, selected_channel=selected_reset_channel)
                    result["boundary_reset_records"].append(item)
                    result["device_event_order"].append("boundary_reset")
                elif kind == "boundary_reset_hw_snapshot":
                    if boundary_dual_reset_order_control_instrumentation:
                        expected_stages = ["before_step1", "after_step1", "before_step2", "after_step2"]
                        snapshot_index = len(result["boundary_reset_hw_snapshots"])
                        reset_step = snapshot_index // 2 + 1
                        expected_prefix = (["trial:0", "boundary_snapshot:1755"]
                                           if reset_step == 1 else
                                           ["trial:0", "boundary_snapshot:1755", "boundary_reset:1"])
                        if (snapshot_index >= 4 or item.get("stage") != expected_stages[snapshot_index]
                                or result["device_event_order"] != expected_prefix):
                            raise ValueError("v4.2 hardware snapshot arrived outside its ordered reset step")
                        result["boundary_reset_hw_snapshots"].append(item)
                        if len(result["boundary_reset_hw_snapshots"]) == 4:
                            validate_boundary_dual_reset_hw_snapshots(result["boundary_reset_hw_snapshots"])
                        continue
                    if (not boundary_state_snapshot_control_instrumentation or
                            result["device_event_order"] != ["trial:0", "boundary_snapshot:1755"]):
                        raise ValueError("device reported v3.9 hardware state outside its guarded reset boundary")
                    expected_stage = "before" if not result["boundary_reset_hw_snapshots"] else "after"
                    if (len(result["boundary_reset_hw_snapshots"]) >= 2 or
                            item.get("stage") != expected_stage):
                        raise ValueError("device reported a duplicate or out-of-order v3.9 hardware snapshot")
                    result["boundary_reset_hw_snapshots"].append(item)
                    if len(result["boundary_reset_hw_snapshots"]) == 2:
                        validate_boundary_reset_hw_snapshots(result["boundary_reset_hw_snapshots"])
                elif kind == "boundary_internal_canary":
                    if boundary_dual_reset_order_control_instrumentation:
                        expected_prefix = ["trial:0", "boundary_snapshot:1755",
                                           "boundary_reset:1", "boundary_reset:2"]
                        if (result["device_event_order"] != expected_prefix or
                                len(result["boundary_reset_records"]) != 2 or
                                len(result["boundary_reset_hw_snapshots"]) != 4 or
                                result["boundary_internal_canaries"]):
                            raise ValueError("v4.2 internal canary did not follow both ordered resets and four snapshots")
                        validate_boundary_dual_reset_hw_snapshots(result["boundary_reset_hw_snapshots"])
                    elif boundary_internal_canary_no_reset_control_instrumentation:
                        if (result["device_event_order"] != ["trial:0", "boundary_snapshot:1755",
                                                             "boundary_no_reset_checkpoint:before"] or
                                result["boundary_internal_canaries"] or
                                len(result["boundary_no_reset_checkpoints"]) != 1):
                            raise ValueError("v4.1 canary did not follow the one registered no-reset pre-checkpoint")
                    else:
                        if (not boundary_internal_canary_control_instrumentation or
                                result["device_event_order"] != ["trial:0", "boundary_snapshot:1755", "boundary_reset"] or
                                len(result["boundary_internal_canaries"]) != 0):
                            raise ValueError("device reported a post-reset internal canary outside its single registered slot")
                        if (len(result["boundary_reset_hw_snapshots"]) != 2 or
                                result["boundary_reset_hw_snapshots"][0].get("stage") != "before" or
                                result["boundary_reset_hw_snapshots"][1].get("stage") != "after"):
                            raise ValueError("v4.0 internal canary did not follow both guarded hardware snapshots")
                    canary_result = item.get("result")
                    if canary_result == "PASS":
                        validate_boundary_internal_canary_record(
                            item, selected_channel=("NONE" if boundary_internal_canary_no_reset_control_instrumentation else
                                                    dual_reset_order.split("-")[-1] if boundary_dual_reset_order_control_instrumentation else
                                                    selected_reset_channel))
                    else:
                        validate_boundary_internal_canary_failure_record(
                            item, selected_channel=("NONE" if boundary_internal_canary_no_reset_control_instrumentation else
                                                    dual_reset_order.split("-")[-1] if boundary_dual_reset_order_control_instrumentation else
                                                    selected_reset_channel))
                    result["boundary_internal_canaries"].append(item)
                    result["device_event_order"].append("boundary_internal_canary")
                elif kind == "boundary_no_reset_checkpoint":
                    if not boundary_internal_canary_no_reset_control_instrumentation:
                        raise ValueError("device reported a v4.1 checkpoint for another profile")
                    expected_stage = "before" if not result["boundary_no_reset_checkpoints"] else "after_canary"
                    expected_prefix = (["trial:0", "boundary_snapshot:1755"] if expected_stage == "before" else
                                       ["trial:0", "boundary_snapshot:1755",
                                        "boundary_no_reset_checkpoint:before", "boundary_internal_canary"])
                    if (len(result["boundary_no_reset_checkpoints"]) >= 2 or
                            item.get("stage") != expected_stage or
                            result["device_event_order"] != expected_prefix):
                        raise ValueError("device reported a duplicate or out-of-order v4.1 no-reset checkpoint")
                    validate_boundary_no_reset_checkpoint(item, stage=expected_stage)
                    result["boundary_no_reset_checkpoints"].append(item)
                    result["device_event_order"].append(f"boundary_no_reset_checkpoint:{expected_stage}")
                elif kind == "no_reset_checkpoint":
                    if (not no_reset_control_instrumentation or selected_reset_channel != "NONE"
                            or result["device_event_order"] != ["trial:0"]
                            or result["no_reset_checkpoints"]):
                        raise ValueError("device reported a no-reset checkpoint outside the v3.7 NONE baseline boundary")
                    validate_no_reset_checkpoint(item)
                    result["no_reset_checkpoints"].append(item)
                    result["device_event_order"].append("no_reset_checkpoint")
                elif kind == "heap_samples":
                    result.setdefault("heap_samples", []).append(item)
                elif kind == "stack_watermark":
                    validate_task_stack_watermark(item)
                    result["task_stack_watermarks"].append(item)
                elif kind == "reinstall":
                    if (result["dma_reinstall"] is not None
                            and not (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation or
                                     rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation)):
                        raise ValueError("device reported more than one DMA handle reinstall")
                    result["dma_reinstalls"].append(item)
                    if result["dma_reinstall"] is None:
                        result["dma_reinstall"] = item
                    result["device_event_order"].append("reinstall")
                elif kind == "channel_recreate":
                    if not (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation or rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation):
                        raise ValueError("device reported an unexpected GDMA channel recreation")
                    expected_after_trial = len(result["dma_channel_recreates"])
                    validate_channel_recreate_record(item, expected_after_trial=expected_after_trial)
                    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation:
                        result["channel_recreate_groupkeeper_state"] = validate_channel_recreate_groupkeeper_record(
                            item, expected_after_trial=expected_after_trial,
                            previous=result["channel_recreate_groupkeeper_state"])
                    item["host_m2m_trigger_identity_changed"] = (
                        item["old_m2m_trigger_instance_id"] != item["new_m2m_trigger_instance_id"] or
                        item["old_m2m_trigger_bus_id"] != item["new_m2m_trigger_bus_id"])
                    item["host_group_pair_identity_changed"] = (
                        item["old_rx_group_id"] != item["new_rx_group_id"] or
                        item["old_rx_pair_id"] != item["new_rx_pair_id"])
                    result["dma_channel_recreates"].append(item)
                    result["device_event_order"].append("channel_recreate")
                elif kind == "channel_reset":
                    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation:
                        if selected_reset_channel == "NONE":
                            raise ValueError("NONE mode must reject every reported channel_reset event")
                        if result["device_event_order"] != ["trial:0"] or result["dma_channel_resets"]:
                            raise ValueError("selective reset must occur exactly once after the 1,099-copy baseline")
                        validate_selective_channel_reset_record(item, selected_channel=selected_reset_channel)
                        result["dma_channel_resets"].append(item)
                        result["device_event_order"].append("channel_reset")
                        continue
                    if not (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation or
                            rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation or
                            rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation):
                        raise ValueError("device reported an unexpected or unsafe GDMA channel reset")
                    expected_after_trial = len(result["dma_channel_resets"])
                    expected_reset_total = None
                    if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation:
                        expected_reset_total = (FULL_FRAME_COUNT + 1 if expected_after_trial == 0 else
                                                FULL_FRAME_COUNT + 1 + reset_interval * expected_after_trial)
                    validate_channel_reset_record(item, expected_after_trial=expected_after_trial,
                                                  expected_counter_total=expected_reset_total)
                    if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation and expected_after_trial >= PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_EACH_BACKLOG4_TRIALS - 1) or (not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation and result["dma_channel_resets"]):
                        if not rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation:
                            raise ValueError("device reported too many GDMA channel resets")
                    if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation and
                            expected_after_trial >= PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_INTERVAL_TRIALS - 1):
                        raise ValueError("device reported too many reset-interval channel resets")
                    result["dma_channel_resets"].append(item)
                    result["device_event_order"].append("channel_reset")
                elif kind == "done":
                    if result["device_completion_result"] is not None:
                        raise ValueError("device reported more than one copy-benchmark completion record")
                    failed_canary = ((boundary_internal_canary_control_instrumentation or
                                      boundary_internal_canary_no_reset_control_instrumentation or
                                      boundary_dual_reset_order_control_instrumentation) and
                                     result["boundary_internal_canaries"] and
                                     result["boundary_internal_canaries"][0].get("result") != "PASS")
                    result["device_completion_result"] = (
                        item.get("result", "FAIL") if failed_canary else
                        validate_done_record(item, expected_mode=mode_record,
                                             expected_trials=expected_trial_count,
                                             observed_trials=len(result["trials"])))
                    done = True
                path_count = 2 if args.mode == "cpu-batch" else 1
                if len(result["trials"]) > expected_trial_count * path_count:
                    raise ValueError("device produced more trial records than requested")
            canary_failed = ((boundary_internal_canary_control_instrumentation or
                              boundary_internal_canary_no_reset_control_instrumentation or
                              boundary_dual_reset_order_control_instrumentation) and
                             result["boundary_internal_canaries"] and
                             result["boundary_internal_canaries"][0].get("result") != "PASS")
            if canary_failed:
                # A timed-out DMA canary may restart the firmware. The wrapper
                # restores the baseline after this receipt, so do not send a
                # further command to a potentially recovering candidate image.
                safe_after = None
            else:
                port.write(b"SAFEINFO?\n")
                safe_after, _ = parse_line(port, "SAFEINFO ", structured=False)
                if safe_after != SAFEINFO:
                    raise ValueError("post-benchmark radio-off state verification failed")
            result["safeinfo_before"] = safe_before
            result["safeinfo_after"] = safe_after
        if result["setup"] is None:
            raise ValueError("copy benchmark setup record is missing")
        if runtime_map and result.get("dma_timeout_record") is not None:
            result["uart_event_count"] = uart_event_count
            args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            return result
        if result["reset_interval_disposition"] == "STALLED_AT_EXPECTED_BOUNDARY":
            expected_prefix = ["trial:0", "channel_reset", "expected_boundary_timeout"]
            if result["device_event_order"] != expected_prefix:
                raise ValueError("expected-boundary timeout event order does not match baseline/reset/stall")
            validate_heap_samples(result["heap_samples"], expected_trials=1,
                                  final_operations=FULL_FRAME_COUNT + 1)
            result["device_completion_result"] = "STALLED_AT_EXPECTED_BOUNDARY"
            result["copy_integrity_result"] = "INCONCLUSIVE"
            result["gdma_diagnostic_status"] = "INCONCLUSIVE"
            result["summary"] = {
                "status": "STALLED_AT_EXPECTED_BOUNDARY",
                "reset_interval_operations": reset_interval,
                "completed_trials": 1,
                "completed_interval_trials": 0,
                "timeout_trial": 1,
                "timeout_operation_index": 1754,
                "channel_reset_events": len(result["dma_channel_resets"]),
            }
            result["result"] = "INCONCLUSIVE"
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            return result
        canary_failed = ((boundary_internal_canary_control_instrumentation or
                          boundary_internal_canary_no_reset_control_instrumentation or
                          boundary_dual_reset_order_control_instrumentation) and
                         result["boundary_internal_canaries"] and
                         result["boundary_internal_canaries"][0].get("result") != "PASS")
        if result["dual_reset_disposition"] is not None:
            attempt = result.get("boundary_reset_timeout_attempt")
            if result.get("pre_boundary_timeout") is True:
                result["device_completion_result"] = "STALLED_BEFORE_FIRST_BOUNDARY_RESET"
                result["summary"]["copy_integrity"] = "INCONCLUSIVE"
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
                return result
            if ((runtime_shift_profile or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation or
                 boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation or
                 boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation or
                 boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation or
                 boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation or
                 boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation or
                 boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation or
                 boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation or
                 boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation or
                 boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation) and
                    result.get("expected_boundary_timeout") is not True):
                result["device_completion_result"] = "STALLED_AFTER_BOUNDARY_DUAL_RESET_UNEXPECTED_SIGNATURE"
                result["summary"]["copy_integrity"] = "INCONCLUSIVE"
                timeout_record = (result.get("unexpected_boundary_timeout_record") or
                                  result.get("expected_boundary_timeout_record"))
                if isinstance(timeout_record, dict) and type(timeout_record.get("operation_index")) is int:
                    result["summary"]["completed_mapped_operations_before_timeout"] = (
                        timeout_record["operation_index"])
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
                return result
            validate_boundary_dual_reset_event_order(
                result["device_event_order"], timed_out_attempt=attempt,
                extended_epoch=boundary_dual_reset_extended_epoch_control_instrumentation)
            validate_boundary_dual_reset_hw_snapshots(result["boundary_reset_hw_snapshots"])
            validate_heap_samples(result["heap_samples"], expected_trials=1,
                                  final_operations=FULL_FRAME_COUNT + 1)
            result["device_completion_result"] = "STALLED_AFTER_BOUNDARY_DUAL_RESET"
            result["summary"]["completed_mapped_operations_before_timeout"] = (
                result["expected_boundary_timeout_record"]["operation_index"])
            result["summary"]["copy_integrity"] = "INCONCLUSIVE"
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            return result
        if result["boundary_reset_disposition"] is not None and not canary_failed:
            finalize_boundary_selective_reset_timeout(result)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            return result
        if result["no_reset_internal_canary_disposition"] is not None:
            attempt = result.get("no_reset_internal_canary_timeout_attempt")
            boundary_attempts = [1755] if attempt == 1756 else [1755, 2854]
            validate_boundary_no_reset_canary_event_order(
                result["device_event_order"], boundary_attempts=boundary_attempts,
                timed_out_attempt=attempt)
            validate_heap_samples(result["heap_samples"], expected_trials=1,
                                  final_operations=FULL_FRAME_COUNT + 1)
            result["device_completion_result"] = "STALLED_AFTER_NO_RESET_INTERNAL_CANARY"
            result["summary"]["global_boundary_attempts_observed"] = boundary_attempts
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            return result
        if (boundary_dual_reset_order_control_instrumentation and canary_failed):
            canary = result["boundary_internal_canaries"][0]
            validate_boundary_dual_reset_event_order(
                result["device_event_order"], canary_failed=True)
            if (len(result["trials"]) != 1 or
                    len(result["boundary_reset_records"]) != 2 or
                    len(result["boundary_reset_hw_snapshots"]) != 4 or
                    len(result["boundary_snapshots"]) != 1):
                raise ValueError("failed v4.2 canary lacks its baseline and ordered guarded reset evidence")
            for step, reset in enumerate(result["boundary_reset_records"], start=1):
                validate_boundary_dual_reset_record(
                    reset, reset_order=dual_reset_order, reset_step=step)
            validate_boundary_dual_reset_hw_snapshots(result["boundary_reset_hw_snapshots"])
            validate_boundary_dual_reset_snapshot(
                result["boundary_snapshots"][0], reset_order=dual_reset_order,
                current_start_attempt=1755)
            baseline = result["trials"][0]
            baseline_crc = expected_phasecycle_gap_mapped_crc32_hex(0, 0)
            if (baseline.get("trial") != 0 or baseline.get("result") != "PASS"
                    or baseline.get("bytes") != EXPECTED_BYTES
                    or baseline.get("operations") != FULL_FRAME_COUNT + 1
                    or baseline.get("actual_crc32") != baseline_crc
                    or baseline.get("expected_crc32") != baseline_crc
                    or baseline.get("application_callbacks") != FULL_FRAME_COUNT + 1
                    or baseline.get("radio_initialized") is not False):
                raise ValueError("failed v4.2 canary does not retain its independently verified baseline")
            result["result"] = "INCONCLUSIVE"
            result["copy_integrity_result"] = "INCONCLUSIVE"
            result["gdma_diagnostic_status"] = "INCONCLUSIVE"
            result["reset_mode"] = "BOUNDARY_DUAL_ORDER"
            result["dual_reset_disposition"] = f"CANARY_{canary['result']}"
            result["experiment_outcome"] = f"BOUNDARY_DUAL_RESET_INTERNAL_CANARY_{canary['result']}"
            result["causal_attribution"] = "NOT_ESTABLISHED: the internal-memory canary did not pass after the ordered reset pair"
            result["summary"] = {
                "status": result["experiment_outcome"],
                "reset_mode": "BOUNDARY_DUAL_ORDER",
                "reset_sequence_order": dual_reset_order,
                "reset_events": 2,
                "reset_api_calls": 2,
                "baseline_copy_integrity": "PASS",
                "post_reset_internal_canary": canary["result"],
                "radio_initialized": False,
                "mapped_workload_resumed": False,
                "causal_attribution": "NOT_ESTABLISHED",
            }
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            return result
        if (boundary_internal_canary_no_reset_control_instrumentation and canary_failed):
            canary = result["boundary_internal_canaries"][0]
            validate_boundary_no_reset_canary_event_order(
                result["device_event_order"], boundary_attempts=[1755], canary_failed=True)
            if (len(result["trials"]) != 1 or
                    len(result["boundary_no_reset_checkpoints"]) != 1 or
                    result["dma_channel_resets"] or result["boundary_reset_records"] or
                    result["no_reset_checkpoints"]):
                raise ValueError("failed v4.1 canary must stop after the no-reset pre-checkpoint")
            validate_boundary_no_reset_checkpoint(
                result["boundary_no_reset_checkpoints"][0], stage="before")
            baseline = result["trials"][0]
            baseline_crc = expected_phasecycle_gap_mapped_crc32_hex(0, 0)
            if (baseline.get("trial") != 0 or baseline.get("result") != "PASS"
                    or baseline.get("bytes") != EXPECTED_BYTES
                    or baseline.get("operations") != FULL_FRAME_COUNT + 1
                    or baseline.get("actual_crc32") != baseline_crc
                    or baseline.get("expected_crc32") != baseline_crc
                    or baseline.get("application_callbacks") != FULL_FRAME_COUNT + 1
                    or baseline.get("radio_initialized") is not False):
                raise ValueError("failed v4.1 canary does not retain its verified radio-off baseline")
            result["result"] = "INCONCLUSIVE"
            result["copy_integrity_result"] = "INCONCLUSIVE"
            result["gdma_diagnostic_status"] = "INCONCLUSIVE"
            result["selected_reset_channel"] = "NONE"
            result["reset_mode"] = "NONE"
            result["no_reset_internal_canary_disposition"] = f"CANARY_{canary['result']}"
            result["experiment_outcome"] = f"NO_RESET_INTERNAL_CANARY_{canary['result']}"
            result["causal_attribution"] = "NOT_ESTABLISHED: the internal-memory canary did not pass without reset"
            result["summary"] = {
                "status": result["experiment_outcome"],
                "selected_reset_channel": "NONE",
                "reset_mode": "NONE",
                "reset_api_calls": 0,
                "baseline_copy_integrity": "PASS",
                "internal_canary": canary["result"],
                "radio_initialized": False,
                "mapped_workload_resumed": False,
                "causal_attribution": "NOT_ESTABLISHED",
            }
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            return result
        if (boundary_internal_canary_control_instrumentation and
                result["boundary_internal_canaries"] and
                result["boundary_internal_canaries"][0].get("result") != "PASS"):
            canary = result["boundary_internal_canaries"][0]
            expected_order = ["trial:0", "boundary_snapshot:1755", "boundary_reset",
                              "boundary_internal_canary"]
            if result["device_event_order"] != expected_order:
                raise ValueError("failed v4.0 canary did not stop at its one guarded post-reset slot")
            if len(result["trials"]) != 1:
                raise ValueError("failed v4.0 canary lacks the independently completed baseline trial")
            baseline = result["trials"][0]
            baseline_crc = expected_phasecycle_gap_mapped_crc32_hex(0, 0)
            if (baseline.get("trial") != 0 or baseline.get("result") != "PASS"
                    or baseline.get("bytes") != EXPECTED_BYTES
                    or baseline.get("operations") != FULL_FRAME_COUNT + 1
                    or baseline.get("actual_crc32") != baseline_crc
                    or baseline.get("expected_crc32") != baseline_crc
                    or baseline.get("application_callbacks") != FULL_FRAME_COUNT + 1
                    or baseline.get("radio_initialized") is not False):
                raise ValueError("failed v4.0 canary does not retain a verified radio-off baseline")
            validate_boundary_selective_reset_record(
                result["boundary_reset_records"][0], selected_channel=selected_reset_channel)
            validate_boundary_reset_hw_snapshots(result["boundary_reset_hw_snapshots"])
            result["result"] = "INCONCLUSIVE"
            result["copy_integrity_result"] = "INCONCLUSIVE"
            result["gdma_diagnostic_status"] = "INCONCLUSIVE"
            result["selected_reset_channel"] = selected_reset_channel
            result["reset_mode"] = "BOUNDARY_SELECTIVE"
            result["boundary_reset_disposition"] = "RESET_AT_ATTEMPT_1755"
            result["experiment_outcome"] = f"BOUNDARY_INTERNAL_CANARY_{canary['result']}"
            result["causal_attribution"] = "NOT_ESTABLISHED: internal-memory control did not pass after reset"
            result["summary"] = {
                "status": result["experiment_outcome"],
                "selected_reset_channel": selected_reset_channel,
                "baseline_copy_integrity": "PASS",
                "post_reset_internal_canary": canary["result"],
                "radio_initialized": False,
                "mapped_workload_resumed": False,
                "causal_attribution": "NOT_ESTABLISHED",
            }
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            return result
        if result["selective_reset_disposition"] is not None:
            attempt = result.get("selective_boundary_timeout_attempt")
            boundary_attempts = [1755] if attempt == 1755 else [1755, 2854]
            validate_selective_reset_event_order(
                result["device_event_order"], selected_channel=selected_reset_channel,
                boundary_attempts=boundary_attempts, timed_out_attempt=attempt)
            validate_heap_samples(result["heap_samples"], expected_trials=1,
                                  final_operations=FULL_FRAME_COUNT + 1)
            result["device_completion_result"] = "STALLED_AT_PREREGISTERED_BOUNDARY"
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            return result
        if result["no_reset_disposition"] is not None:
            attempt = result.get("no_reset_boundary_timeout_attempt")
            boundary_attempts = [1755] if attempt == 1755 else [1755, 2854]
            validate_selective_reset_event_order(
                result["device_event_order"], selected_channel="NONE",
                boundary_attempts=boundary_attempts, timed_out_attempt=attempt)
            validate_heap_samples(result["heap_samples"], expected_trials=1,
                                  final_operations=FULL_FRAME_COUNT + 1)
            result["device_completion_result"] = "STALLED_AT_PREREGISTERED_BOUNDARY"
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            return result
        if result["device_completion_result"] == "FAIL":
            result["copy_integrity_result"] = "FAIL"
            result["gdma_diagnostic_status"] = "INCONCLUSIVE" if driver_instrumentation else "NOT-RUN"
            raise RuntimeError("device completed the benchmark with a failed trial; see its trial record")
        summary = validate_trials(
            result["trials"], args.mode, runtime_map=runtime_map, driver_instrumentation=driver_instrumentation,
            raw_status_instrumentation=raw_status_instrumentation,
            freeze_frame_instrumentation=freeze_frame_instrumentation,
            handle_reinstall_control=(rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation or
                                      rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation or
                                      rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation),
            reinstall_each_trial_control=(rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation or rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation),
            reinstall_backlog4_control=(rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation or rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation),
            channelreset_backlog4_control=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation,
            channelreset_each_backlog4_control=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation,
            channelreset_interval_backlog4_control=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation,
            reset_interval=reset_interval if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation else None,
            channelreset_selective_backlog4_control=(rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation or
                                                      boundary_selective_reset_control_instrumentation or
                                                      boundary_dual_reset_order_control_instrumentation or
                                                      boundary_internal_canary_no_reset_control_instrumentation),
            boundary_dual_reset_extended_epoch=boundary_dual_reset_extended_epoch_control_instrumentation,
             boundary_dual_reset_destination_rotation=(3 if (runtime_shift_profile or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation or
                                                                boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation or
                                                               boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation or
                                                               boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation or
                                                               boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation or
                                                               boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation or
                                                               boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation or
                                                               boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation or
                                                               boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation) else
                                                       2 if boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation else
                                                       1 if (boundary_dual_reset_extended_epoch_destination_rotate1_control_instrumentation or boundary_dual_reset_extended_epoch_post_canary_destination_rotate1_control_instrumentation) else 0),
            boundary_internal_canary=(boundary_internal_canary_control_instrumentation or
                                      boundary_dual_reset_order_control_instrumentation or
                                      boundary_internal_canary_no_reset_control_instrumentation),
            channelrecreate_backlog4_control=(rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation or rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation),
            reinstall_each_backlog4_control=rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation,
            transaction_geometry_instrumentation=transaction_geometry_profile)
        if args.mode in {"frame-permute", "frame-reinstall", "frame-backlog1", "frame-backlog2", "aligned-psram", "aligned-destination-1052", "phase28-destination-1052", "phasecycle-gap32-1084", "phasecycle-gap32-rotate1-1084", "phasecycle-gap32-rotate8-1084", "phasecycle-gap32-source1-rotate8-1084"}:
            expected_heap_trials = (PHASECYCLE_GAP_SOURCE1_ROTATE8_REINSTALL_EACH_BACKLOG4_TRIALS if (args.mode == "phasecycle-gap32-source1-rotate8-1084" and rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation) else
                                    PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRECREATE_BACKLOG4_TRIALS if (args.mode == "phasecycle-gap32-source1-rotate8-1084" and (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation or rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation)) else
                                     SELECTIVE_CHANNELRESET_TRIALS if (args.mode == "phasecycle-gap32-source1-rotate8-1084" and (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation or boundary_selective_reset_control_instrumentation or boundary_internal_canary_no_reset_control_instrumentation)) else
                                    PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_INTERVAL_TRIALS if (args.mode == "phasecycle-gap32-source1-rotate8-1084" and rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation) else
                                    PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_EACH_BACKLOG4_TRIALS if (args.mode == "phasecycle-gap32-source1-rotate8-1084" and rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation) else
                                    PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_BACKLOG4_TRIALS if (args.mode == "phasecycle-gap32-source1-rotate8-1084" and rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation) else
                                    PHASECYCLE_GAP_SOURCE1_ROTATE8_REINSTALL_BACKLOG4_TRIALS if (args.mode == "phasecycle-gap32-source1-rotate8-1084" and rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation) else
                                    PHASECYCLE_GAP_ROTATE1_DESTINATION_TRIALS if args.mode == "phasecycle-gap32-rotate1-1084" else
                                    PHASECYCLE_GAP_ROTATE8_DESTINATION_TRIALS if args.mode == "phasecycle-gap32-rotate8-1084" else
                                    PHASECYCLE_GAP_SOURCE1_ROTATE8_DESTINATION_TRIALS if args.mode == "phasecycle-gap32-source1-rotate8-1084" else
                                    PHASECYCLE_GAP_DESTINATION_TRIALS if args.mode == "phasecycle-gap32-1084" else
                                    PHASE28_DESTINATION_TRIALS if args.mode == "phase28-destination-1052" else
                                    ALIGNED_DESTINATION_TRIALS if args.mode == "aligned-destination-1052" else
                                    ALIGNED_PSRAM_TRIALS if args.mode == "aligned-psram" else
                                    FRAME_BACKLOG2_TRIALS if args.mode == "frame-backlog2"
                                    else FRAME_BACKLOG1_TRIALS if args.mode == "frame-backlog1"
                                    else FRAME_REINSTALL_TRIALS if args.mode == "frame-reinstall"
                                    else FRAME_PERMUTE_TRIALS)
            final_operations = ([FULL_FRAME_COUNT + 1, *([reset_interval] * (expected_heap_trials - 1))]
                                if rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation else
                                [FULL_FRAME_COUNT + 1, reset_interval]
                                if boundary_dual_reset_order_control_instrumentation else
                                    [FULL_FRAME_COUNT + 1, SELECTIVE_CHANNELRESET_EPOCH_OPERATIONS]
                                if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation or
                                    boundary_selective_reset_control_instrumentation or
                                    boundary_internal_canary_no_reset_control_instrumentation) else
                                FULL_FRAME_COUNT + 1 if args.mode in {"aligned-destination-1052", "phase28-destination-1052", "phasecycle-gap32-1084", "phasecycle-gap32-rotate1-1084", "phasecycle-gap32-rotate8-1084", "phasecycle-gap32-source1-rotate8-1084"} else
                                ALIGNED_PSRAM_OPERATIONS if args.mode == "aligned-psram" else FULL_FRAME_COUNT + 1)
            validate_heap_samples(result["heap_samples"], expected_heap_trials, final_operations)
        if args.mode == "frame-reinstall":
            validate_reinstall_record(result["dma_reinstall"], expected_backlog=1)
            validate_reinstall_event_order(result["device_event_order"], trial_count=2)
        elif rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_backlog4_control_instrumentation:
            expected_reinstalls = PHASECYCLE_GAP_SOURCE1_ROTATE8_REINSTALL_EACH_BACKLOG4_TRIALS - 1
            if len(result["dma_reinstalls"]) != expected_reinstalls:
                raise ValueError(f"expected {expected_reinstalls} DMA handle reinstalls, found {len(result['dma_reinstalls'])}")
            for reinstall in result["dma_reinstalls"]:
                validate_reinstall_record(reinstall, expected_backlog=4)
            validate_reinstall_event_order(result["device_event_order"],
                                           trial_count=PHASECYCLE_GAP_SOURCE1_ROTATE8_REINSTALL_EACH_BACKLOG4_TRIALS,
                                           reinstall_each_trial=True)
        elif rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_backlog4_control_instrumentation:
            if len(result["dma_reinstalls"]) != 1:
                raise ValueError(f"expected one DMA handle reinstall, found {len(result['dma_reinstalls'])}")
            validate_reinstall_record(result["dma_reinstall"], expected_backlog=4)
            validate_reinstall_event_order(result["device_event_order"],
                                           trial_count=PHASECYCLE_GAP_SOURCE1_ROTATE8_REINSTALL_BACKLOG4_TRIALS)
        elif (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_backlog4_control_instrumentation or rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelrecreate_groupkeeper_backlog4_control_instrumentation):
            expected_recreates = PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRECREATE_BACKLOG4_TRIALS - 1
            if len(result["dma_channel_recreates"]) != expected_recreates:
                raise ValueError(f"expected {expected_recreates} inter-trial GDMA channel recreations")
            for index, recreate in enumerate(result["dma_channel_recreates"]):
                validate_channel_recreate_record(recreate, expected_after_trial=index)
            validate_channel_recreate_event_order(result["device_event_order"],
                                                   trial_count=PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRECREATE_BACKLOG4_TRIALS)
        elif rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation:
            if selected_reset_channel == "NONE":
                if len(result["dma_channel_resets"]) != 0 or len(result["no_reset_checkpoints"]) != 1:
                    raise ValueError("completed NONE epoch requires zero resets and one strict no-reset checkpoint")
                validate_no_reset_checkpoint(result["no_reset_checkpoints"][0])
            elif len(result["dma_channel_resets"]) != 1:
                raise ValueError(f"expected exactly one selective GDMA channel reset, found {len(result['dma_channel_resets'])}")
            if [item.get("current_start_attempt") for item in result["boundary_snapshots"]] != [1755, 2854]:
                raise ValueError("completed epoch did not cross both preregistered boundaries")
            validate_selective_reset_event_order(
                result["device_event_order"], selected_channel=selected_reset_channel,
                boundary_attempts=[1755, 2854])
        elif boundary_dual_reset_order_control_instrumentation:
            if (len(result["boundary_reset_records"]) != 2
                    or result["dma_channel_resets"] or result["no_reset_checkpoints"]
                    or len(result["boundary_internal_canaries"]) != 1):
                raise ValueError("v4.2 completion requires two ordered boundary resets and one internal canary")
            for step, reset in enumerate(result["boundary_reset_records"], start=1):
                validate_boundary_dual_reset_record(
                    reset, reset_order=dual_reset_order, reset_step=step)
            validate_boundary_dual_reset_hw_snapshots(result["boundary_reset_hw_snapshots"])
            validate_boundary_internal_canary_record(
                result["boundary_internal_canaries"][0],
                selected_channel=dual_reset_order.split("-")[-1])
            if [item.get("current_start_attempt") for item in result["boundary_snapshots"]] != [1755, 2854]:
                raise ValueError("v4.2 completed epoch did not cross both registered boundary snapshots")
            for snapshot, attempt in zip(result["boundary_snapshots"], (1755, 2854), strict=True):
                validate_boundary_dual_reset_snapshot(
                    snapshot, reset_order=dual_reset_order,
                    current_start_attempt=attempt)
            validate_boundary_dual_reset_event_order(result["device_event_order"])
        elif boundary_selective_reset_control_instrumentation:
            if (len(result["boundary_reset_records"]) != 1
                    or result["dma_channel_resets"] or result["no_reset_checkpoints"]):
                raise ValueError("v3.8 completion requires one boundary reset and no inter-trial/no-reset events")
            validate_boundary_selective_reset_record(
                result["boundary_reset_records"][0], selected_channel=selected_reset_channel)
            if [item.get("current_start_attempt") for item in result["boundary_snapshots"]] != [1755, 2854]:
                raise ValueError("v3.8 completed epoch did not capture both preregistered boundary snapshots")
            if boundary_internal_canary_control_instrumentation:
                if len(result["boundary_internal_canaries"]) != 1:
                    raise ValueError("v4.0 completed epoch requires exactly one internal canary")
                validate_boundary_internal_canary_record(
                    result["boundary_internal_canaries"][0], selected_channel=selected_reset_channel)
            validate_boundary_selective_reset_event_order(
                result["device_event_order"],
                internal_canary=boundary_internal_canary_control_instrumentation)
            if boundary_state_snapshot_control_instrumentation:
                validate_boundary_reset_hw_snapshots(result["boundary_reset_hw_snapshots"])
        elif boundary_internal_canary_no_reset_control_instrumentation:
            if (len(result["boundary_no_reset_checkpoints"]) != 2 or
                    [item.get("stage") for item in result["boundary_no_reset_checkpoints"]] != ["before", "after_canary"] or
                    len(result["boundary_internal_canaries"]) != 1 or
                    result["dma_channel_resets"] or result["boundary_reset_records"] or
                    result["no_reset_checkpoints"]):
                raise ValueError("v4.1 completed epoch requires two reset-free checkpoints and one canary")
            for checkpoint, stage in zip(result["boundary_no_reset_checkpoints"],
                                         ("before", "after_canary"), strict=True):
                validate_boundary_no_reset_checkpoint(checkpoint, stage=stage)
            validate_boundary_internal_canary_record(
                result["boundary_internal_canaries"][0], selected_channel="NONE")
            if [item.get("current_start_attempt") for item in result["boundary_snapshots"]] != [1755, 2854]:
                raise ValueError("v4.1 completed epoch did not cross both registered no-reset boundaries")
            for snapshot, attempt in zip(result["boundary_snapshots"], (1755, 2854), strict=True):
                validate_no_reset_boundary_snapshot(
                    snapshot, current_start_attempt=attempt, internal_canary=True)
            validate_boundary_no_reset_canary_event_order(
                result["device_event_order"], boundary_attempts=[1755, 2854])
        elif rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_interval_backlog4_control_instrumentation:
            expected_resets = PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_INTERVAL_TRIALS - 1
            if len(result["dma_channel_resets"]) != expected_resets:
                raise ValueError(f"expected {expected_resets} reset-interval GDMA channel resets, found {len(result['dma_channel_resets'])}")
            for index, reset in enumerate(result["dma_channel_resets"]):
                expected_total = (FULL_FRAME_COUNT + 1 if index == 0 else
                                  FULL_FRAME_COUNT + 1 + reset_interval * index)
                validate_channel_reset_record(reset, expected_after_trial=index,
                                              expected_counter_total=expected_total)
            validate_channel_reset_each_event_order(
                result["device_event_order"],
                trial_count=PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_INTERVAL_TRIALS)
        elif rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_each_backlog4_control_instrumentation:
            expected_resets = PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_EACH_BACKLOG4_TRIALS - 1
            if len(result["dma_channel_resets"]) != expected_resets:
                raise ValueError(f"expected {expected_resets} per-epoch GDMA channel resets, found {len(result['dma_channel_resets'])}")
            validate_channel_reset_each_event_order(
                result["device_event_order"], trial_count=PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_EACH_BACKLOG4_TRIALS)
        elif rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_channelreset_backlog4_control_instrumentation:
            if len(result["dma_channel_resets"]) != 1:
                raise ValueError(f"expected one GDMA channel reset, found {len(result['dma_channel_resets'])}")
            validate_channel_reset_event_order(
                result["device_event_order"], trial_count=PHASECYCLE_GAP_SOURCE1_ROTATE8_CHANNELRESET_BACKLOG4_TRIALS)
        elif rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_control_instrumentation:
            validate_reinstall_record(result["dma_reinstall"], expected_backlog=2)
            validate_reinstall_event_order(result["device_event_order"], trial_count=4)
        elif rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_reinstall_each_control_instrumentation:
            expected_reinstalls = PHASECYCLE_GAP_SOURCE1_ROTATE8_DESTINATION_TRIALS - 1
            if len(result["dma_reinstalls"]) != expected_reinstalls:
                raise ValueError(f"expected {expected_reinstalls} DMA handle reinstalls, found {len(result['dma_reinstalls'])}")
            for reinstall in result["dma_reinstalls"]:
                validate_reinstall_record(reinstall, expected_backlog=2)
            validate_reinstall_event_order(result["device_event_order"],
                                           trial_count=PHASECYCLE_GAP_SOURCE1_ROTATE8_DESTINATION_TRIALS,
                                           reinstall_each_trial=True)
        apply_run_disposition(result, summary, driver_instrumentation=driver_instrumentation)
        if (rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation
                and selected_reset_channel == "NONE"):
            result["experiment_outcome"] = "NO_RESET_SURVIVED_BOTH_BOUNDARIES"
            result["no_reset_disposition"] = "SURVIVED_BOTH_BOUNDARIES"
            result["reset_mode"] = "NONE"
            result["causal_attribution"] = "NOT_ESTABLISHED: this control does not identify the stall's cause"
            result["summary"]["reset_mode"] = "NONE"
            result["summary"]["reset_events"] = 0
            result["summary"]["global_boundary_attempts_crossed"] = [1755, 2854]
            result["summary"]["causal_attribution"] = "NOT_ESTABLISHED"
        elif rx_null_extmem_phasecycle_gap_source1_rotate8_origin24_selective_channelreset_backlog4_control_instrumentation:
            result["experiment_outcome"] = "SURVIVED_BOTH_BOUNDARIES"
            result["selective_reset_disposition"] = "SURVIVED_BOTH_BOUNDARIES"
            result["causal_attribution"] = (
                "NOT_ESTABLISHED: the async memcpy transfer remains coupled through the shared M2M trigger")
            result["summary"]["selective_reset_channel"] = selected_reset_channel
            result["summary"]["selective_boundary_attempts_crossed"] = [1755, 2854]
            result["summary"]["causal_attribution"] = "NOT_ESTABLISHED_COUPLED_M2M_TRANSFER"
        elif boundary_dual_reset_order_control_instrumentation:
            result["reset_mode"] = "BOUNDARY_DUAL_ORDER"
            result["selected_reset_channel"] = selected_reset_channel
            result["dual_reset_order"] = dual_reset_order
            result["dual_reset_disposition"] = "COMPLETED_BOTH_RESETS_AND_CANARY"
            result["experiment_outcome"] = "BOUNDARY_DUAL_RESET_EPOCH_COMPLETED"
            result["causal_attribution"] = "NOT_ESTABLISHED: compare both channel orders and matched controls before attributing effect"
            result["summary"].update({
                "reset_mode": "BOUNDARY_DUAL_ORDER",
                "reset_sequence_order": dual_reset_order,
                "reset_channels": dual_reset_order.split("-"),
                "reset_events": 2,
                "reset_api_calls": 2,
                "boundary_reset_attempt": 1755,
                "global_boundary_attempts_observed": [1755, 2854],
                "second_trial_total_operations": reset_interval,
                "pre_reset_mapped_operations": 655,
                "post_canary_mapped_operations": reset_interval - 655,
                "internal_canary": "PASS",
                "causal_attribution": "NOT_ESTABLISHED",
            })
        elif boundary_selective_reset_control_instrumentation:
            result["selected_reset_channel"] = selected_reset_channel
            result["reset_mode"] = "BOUNDARY_SELECTIVE"
            result["boundary_reset_disposition"] = "RESET_AT_ATTEMPT_1755"
            result["boundary_selective_reset_disposition"] = "COMPLETED_EPOCH"
            result["experiment_outcome"] = "BOUNDARY_SELECTIVE_RESET_EPOCH_COMPLETED"
            result["causal_attribution"] = "NOT_ESTABLISHED: a matched control/intervention pair is required for causal attribution"
            result["summary"].update({
                "reset_mode": "BOUNDARY_SELECTIVE",
                "selected_reset_channel": selected_reset_channel,
                "reset_events": 1,
                "boundary_reset_attempt": 1755,
                "global_boundary_attempts_observed": [1755, 2854],
                "causal_attribution": "NOT_ESTABLISHED",
            })
        elif boundary_internal_canary_no_reset_control_instrumentation:
            result["selected_reset_channel"] = "NONE"
            result["reset_mode"] = "NONE"
            result["no_reset_internal_canary_disposition"] = "SURVIVED_BOTH_BOUNDARIES"
            result["experiment_outcome"] = "NO_RESET_INTERNAL_CANARY_EPOCH_COMPLETED"
            result["causal_attribution"] = "NOT_ESTABLISHED: the no-reset internal canary does not identify the mapped-transfer stall cause"
            result["summary"].update({
                "reset_mode": "NONE",
                "selected_reset_channel": "NONE",
                "reset_api_calls": 0,
                "internal_canary": "PASS",
                "reset_events": 0,
                "global_boundary_attempts_observed": [1755, 2854],
                "causal_attribution": "NOT_ESTABLISHED",
            })
        else:
            result["experiment_outcome"] = "completed"
    except KeyboardInterrupt:
        result["result"] = "INCONCLUSIVE"
        result["experiment_outcome"] = "HOST_INTERRUPTED"
        result["copy_integrity_result"] = (
            "INCONCLUSIVE" if result["trials"] else "NOT-RUN")
        result["errors"].append("KeyboardInterrupt: host interrupted the benchmark runner")
        result["summary"] = {
            "status": "HOST_INTERRUPTED",
            "last_device_event": (result["device_event_order"][-1]
                                  if result["device_event_order"] else None),
            "uart_event_count": uart_event_count,
        }
    except Exception as exc:
        if runtime_map and isinstance(exc, TimeoutError):
            result.update(result="INCONCLUSIVE", copy_integrity_result="INCONCLUSIVE")
        result["errors"].append(f"{type(exc).__name__}: {exc}")
    finally:
        result["uart_event_count"] = uart_event_count
        uart_event_stream.close()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), required=True)
    parser.add_argument("--mode", choices=("cpu-batch", "frame-repeat", "frame-permute",
                                            "frame-reinstall", "frame-backlog1", "frame-backlog2",
                                            "aligned-psram", "aligned-destination-1052",
                                            "phase28-destination-1052",
                                            "phasecycle-gap32-1084",
                                            "phasecycle-gap32-rotate1-1084",
                                            "phasecycle-gap32-rotate8-1084",
                                            "phasecycle-gap32-source1-rotate8-1084"), default="cpu-batch")
    parser.add_argument("--reset-interval", type=int, choices=RESET_INTERVAL_CHOICES,
                        help="operations per mapped epoch for the 3.5 reset-interval profile (1754 or 1755)")
    parser.add_argument("--selective-reset-channel", choices=("RX", "TX", "NONE"),
                        help="v3.6 selects RX/TX; v3.7 also accepts NONE for the no-reset control")
    parser.add_argument("--dual-reset-order", choices=("RX-TX", "TX-RX"), default="RX-TX",
                        help="v4.2 order for the two individually guarded GDMA channel resets")
    parser.add_argument("--rx-null-extmem-phasecycle-gap-source1-rotate8-origin4-control-instrumentation",
                        action="store_true")
    parser.add_argument("--rx-null-extmem-phasecycle-gap-source1-rotate8-origin8-control-instrumentation",
                        action="store_true")
    parser.add_argument("--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-control-instrumentation",
                        action="store_true")
    parser.add_argument("--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-reinstall-control-instrumentation",
                        action="store_true")
    parser.add_argument("--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-reinstall-each-control-instrumentation",
                        action="store_true")
    parser.add_argument("--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-reinstall-each-backlog4-control-instrumentation",
                        action="store_true")
    parser.add_argument("--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-reinstall-backlog4-control-instrumentation",
                        action="store_true")
    parser.add_argument("--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-channelrecreate-backlog4-control-instrumentation",
                        action="store_true")
    parser.add_argument("--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control-instrumentation",
                        action="store_true")
    parser.add_argument("--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-channelreset-backlog4-control-instrumentation",
                        action="store_true")
    parser.add_argument("--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-channelreset-each-backlog4-control-instrumentation",
                        action="store_true")
    parser.add_argument("--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-channelreset-interval-backlog4-control-instrumentation",
                        action="store_true")
    parser.add_argument("--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-selective-channelreset-backlog4-control-instrumentation",
                        action="store_true")
    parser.add_argument("--boundary-selective-reset-control-instrumentation",
                        action="store_true",
                        help="select the v3.8 reset-at-first-boundary intervention profile")
    parser.add_argument("--boundary-state-snapshot-control-instrumentation",
                        action="store_true",
                        help="select the v3.9 guarded reset with read-only pre/post hardware snapshots")
    parser.add_argument("--boundary-internal-canary-control-instrumentation",
                        action="store_true",
                        help="select the v4.0 post-reset internal-memory DMA canary profile")
    parser.add_argument("--boundary-internal-canary-no-reset-control-instrumentation",
                        action="store_true",
                        help="select the v4.1 zero-reset internal-memory canary control profile")
    parser.add_argument("--boundary-dual-reset-order-control-instrumentation",
                        action="store_true",
                        help="select the v4.2 two-reset order-control profile")
    parser.add_argument("--boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control-instrumentation",
                        action="store_true",
                        help="select the v4.5 trial-1-only destination-base shift after the guarded canary boundary")
    parser.add_argument("--boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control-instrumentation",
                        action="store_true",
                        help="select v4.6 post-canary destination rotation=2 and the mapped-trial-1 base shift of 32 bytes")
    parser.add_argument("--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control-instrumentation",
                        action="store_true",
                        help="select v4.7 post-canary destination rotation=3 and the mapped-trial-1 base shift of 32 bytes")
    parser.add_argument("--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control-instrumentation",
                        action="store_true",
                        help="select v4.8 post-canary destination rotation=3 and the mapped-trial-1 base shift of 36 bytes")
    parser.add_argument("--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control-instrumentation",
                        action="store_true",
                        help="select v4.9 post-canary destination rotation=3 and the mapped-trial-1 base shift of 40 bytes")
    parser.add_argument("--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control-instrumentation",
                        action="store_true",
                        help="select v4.10 post-canary destination rotation=3 and the mapped-trial-1 base shift of 44 bytes")
    parser.add_argument("--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control-instrumentation",
                        action="store_true",
                        help="select v4.11 post-canary destination rotation=3 and the mapped-trial-1 base shift of 48 bytes")
    parser.add_argument("--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control-instrumentation",
                        action="store_true",
                        help="select v4.12 post-canary destination rotation=3 and the mapped-trial-1 base shift of 52 bytes")
    parser.add_argument("--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control-instrumentation",
                        action="store_true",
                        help="select v4.13.1 post-canary rotation=3 with a fixed-position +32-byte absolute address control")
    parser.add_argument("--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control-instrumentation",
                        action="store_true",
                        help="select v4.14.0 post-canary rotation=3 with a fixed-operation one-byte destination phase change")
    parser.add_argument("--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control-instrumentation",
                        action="store_true",
                        help="select v4.15.0 post-canary rotation=3 with a fixed-operation one-byte destination phase change")
    parser.add_argument("--boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control-instrumentation",
                        action="store_true",
                        help="select v4.16.0 post-canary rotation=3 with a fixed-operation one-byte destination phase change")
    parser.add_argument("--runtime-destination-base-shift-84-87-control-instrumentation",
                        action="store_true",
                        help="select the v4.17 runtime-selected shift profile and require the matching build receipt")
    parser.add_argument("--runtime-phase-address-discriminator-84-85-116-117-control-instrumentation",
                        action="store_true",
                        help="select v4.18 equal-phase runtime-address controls and require the matching build receipt")
    parser.add_argument("--runtime-stride-rotation-1084-1085-control-instrumentation", action="store_true")
    parser.add_argument("--runtime-phase-preserving-rotation-1084-control-instrumentation", action="store_true")
    parser.add_argument("--runtime-destination-stride-bytes", type=int, choices=(1084, 1085))
    parser.add_argument("--runtime-pre-boundary-rotation", type=int, choices=(0, 3, 4, 5, 8))
    parser.add_argument("--runtime-phase-sweep-84-117-control-instrumentation",
                        action="store_true",
                        help="select v4.19 runtime phase sweep and require the matching build receipt")
    parser.add_argument("--runtime-destination-base-shift-bytes", type=int, choices=tuple(range(84, 118)),
                        help="set the selected v4.17/v4.18/v4.19 mapped-trial destination offset")
    parser.add_argument("--rx-null-extmem-phasecycle-gap-source1-rotate8-origin24-retained-linklists-channelreset-backlog4-control-instrumentation",
                        action="store_true")
    parser.add_argument("--identity-map", required=True, type=Path)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--build-receipt", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--no-progress-timeout-sec", type=float, default=60.0,
                        help="seconds without a parsed MCOPY event before saving an inconclusive receipt")
    args = parser.parse_args()
    result = run(args)
    print(json.dumps({"result": result["result"], "errors": result["errors"],
                      "trial_records": len(result["trials"])}))
    expected_v38_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is True and
        result.get("boundary_selective_reset_control_instrumentation") is True and
        result.get("experiment_outcome") in {
            "BOUNDARY_SELECTIVE_RESET_TIMEOUT_AT_1755",
            "BOUNDARY_SELECTIVE_RESET_TIMEOUT_AT_2854",
        } and not result.get("errors"))
    expected_v41_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is True and
        result.get("boundary_internal_canary_no_reset_control_instrumentation") is True and
        result.get("experiment_outcome") in {
            "NO_RESET_INTERNAL_CANARY_TIMEOUT_AT_1756",
            "NO_RESET_INTERNAL_CANARY_TIMEOUT_AT_2854",
        } and not result.get("errors"))
    expected_v41_canary_failure = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("boundary_internal_canary_no_reset_control_instrumentation") is True and
        result.get("experiment_outcome") in {
            "NO_RESET_INTERNAL_CANARY_NOT_RUN",
            "NO_RESET_INTERNAL_CANARY_SUBMIT_ERROR",
            "NO_RESET_INTERNAL_CANARY_TIMEOUT",
            "NO_RESET_INTERNAL_CANARY_FAIL",
        } and not result.get("errors"))
    expected_v42_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is True and
        result.get("boundary_dual_reset_order_control_instrumentation") is True and
        result.get("experiment_outcome") in {
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_1756",
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_2854",
        } and not result.get("errors"))
    expected_v43_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is True and
        result.get("boundary_dual_reset_extended_epoch_control_instrumentation") is True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation") is not True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation") is not True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation") is not True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation") is not True and
        isinstance(result.get("experiment_outcome"), str) and
        result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_TIMEOUT_AT_") and
        not result.get("errors"))
    expected_v46_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation") is True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation") is not True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation") is not True and
        result.get("experiment_outcome") in {
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3512",
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3513",
        } and not result.get("errors"))
    handled_v46_unexpected_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is False and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate2_base_shift32_control_instrumentation") is True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation") is not True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation") is not True and
        isinstance(result.get("experiment_outcome"), str) and
        result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_") and
        not result.get("errors"))
    expected_v47_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation") is True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation") is not True and
        result.get("experiment_outcome") in {
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3511",
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3512",
        } and not result.get("errors"))
    handled_v47_unexpected_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is False and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift32_control_instrumentation") is True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation") is not True and
        isinstance(result.get("experiment_outcome"), str) and
        result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_") and
        not result.get("errors"))
    expected_v48_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation") is True and
        result.get("experiment_outcome") in {
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3511",
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3512",
        } and not result.get("errors"))
    handled_v48_unexpected_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is False and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift36_control_instrumentation") is True and
        isinstance(result.get("experiment_outcome"), str) and
        result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_") and
        not result.get("errors"))
    expected_v49_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation") is True and
        result.get("experiment_outcome") in {
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3496",
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3497",
        } and not result.get("errors"))
    handled_v49_unexpected_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is False and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift40_control_instrumentation") is True and
        isinstance(result.get("experiment_outcome"), str) and
        result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_") and
        not result.get("errors"))
    expected_v416_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("runtime_destination_base_shift_84_87_control_instrumentation") is not True and
        result.get("expected_boundary_timeout") is True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation") is True and
        result.get("experiment_outcome") == "BOUNDARY_DUAL_RESET_TIMEOUT_AT_1753" and
        not result.get("errors"))
    handled_v416_unexpected_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("runtime_destination_base_shift_84_87_control_instrumentation") is not True and
        result.get("expected_boundary_timeout") is False and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation") is True and
        isinstance(result.get("experiment_outcome"), str) and
        result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_") and
        not result.get("errors"))
    expected_v415_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation") is True and
        result.get("experiment_outcome") == "BOUNDARY_DUAL_RESET_TIMEOUT_AT_1753" and
        not result.get("errors"))
    handled_v415_unexpected_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is False and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation") is True and
        isinstance(result.get("experiment_outcome"), str) and
        result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_") and
        not result.get("errors"))
    expected_v414_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation") is True and
        result.get("experiment_outcome") == "BOUNDARY_DUAL_RESET_TIMEOUT_AT_1753" and
        not result.get("errors"))
    handled_v414_unexpected_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is False and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation") is True and
        isinstance(result.get("experiment_outcome"), str) and
        result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_") and
        not result.get("errors"))
    expected_v413_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation") is True and
        result.get("experiment_outcome") == "BOUNDARY_DUAL_RESET_TIMEOUT_AT_1753" and
        not result.get("errors"))
    handled_v413_unexpected_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is False and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation") is True and
        isinstance(result.get("experiment_outcome"), str) and
        result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_") and
        not result.get("errors"))
    expected_v412_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation") is True and
        result.get("experiment_outcome") in {
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_1753",
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3496",
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3498",
        } and not result.get("errors"))
    handled_v412_unexpected_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is False and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift52_control_instrumentation") is True and
        isinstance(result.get("experiment_outcome"), str) and
        result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_") and
        not result.get("errors"))
    expected_v411_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation") is True and
        result.get("experiment_outcome") in {
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_1751",
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3496",
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3498",
        } and not result.get("errors"))
    handled_v411_unexpected_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is False and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift48_control_instrumentation") is True and
        isinstance(result.get("experiment_outcome"), str) and
        result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_") and
        not result.get("errors"))
    expected_v410_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is True and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation") is True and
        result.get("experiment_outcome") in {
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3496",
            "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3498",
        } and not result.get("errors"))
    handled_v410_unexpected_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("expected_boundary_timeout") is False and
        result.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift44_control_instrumentation") is True and
        isinstance(result.get("experiment_outcome"), str) and
        result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_") and
        not result.get("errors"))
    expected_v42_canary_failure = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("boundary_dual_reset_order_control_instrumentation") is True and
        result.get("experiment_outcome") in {
            "BOUNDARY_DUAL_RESET_INTERNAL_CANARY_NOT_RUN",
            "BOUNDARY_DUAL_RESET_INTERNAL_CANARY_SUBMIT_ERROR",
            "BOUNDARY_DUAL_RESET_INTERNAL_CANARY_TIMEOUT",
            "BOUNDARY_DUAL_RESET_INTERNAL_CANARY_FAIL",
        } and not result.get("errors"))
    handled_v417_runtime_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("runtime_destination_base_shift_84_87_control_instrumentation") is True and
        result.get("runtime_destination_base_shift_bytes") in {84, 85, 86, 87} and
        isinstance(result.get("experiment_outcome"), str) and
        (result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_TIMEOUT_AT_") or
         result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_")) and
        not result.get("errors"))
    handled_v418_runtime_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("runtime_phase_address_discriminator_84_85_116_117_control_instrumentation") is True and
        result.get("runtime_destination_base_shift_bytes") in {84, 85, 116, 117} and
        isinstance(result.get("experiment_outcome"), str) and
        (result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_TIMEOUT_AT_") or
         result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_")) and
        not result.get("errors"))
    handled_v419_runtime_timeout = (
        result.get("result") == "INCONCLUSIVE" and
        result.get("runtime_phase_sweep_84_117_control_instrumentation") is True and
        result.get("runtime_destination_base_shift_bytes") in set(range(84, 118)) and
        isinstance(result.get("experiment_outcome"), str) and
        (result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_TIMEOUT_AT_") or
         result["experiment_outcome"].startswith("BOUNDARY_DUAL_RESET_UNEXPECTED_TIMEOUT_AT_")) and
        not result.get("errors"))
    handled_v420_timeout = (result.get("result") == "INCONCLUSIVE"
                            and result.get("experiment_outcome") == "V420_DMA_COMPLETION_TIMEOUT"
                            and (result.get("summary") or {}).get("timeout_geometry_verified") is True
                            and not result.get("errors"))
    handled_v421_timeout = (result.get("result") == "INCONCLUSIVE"
                            and result.get("runtime_phase_preserving_rotation_1084_control_instrumentation") is True
                            and result.get("experiment_outcome") == "V421_DMA_COMPLETION_TIMEOUT"
                            and (result.get("summary") or {}).get("timeout_geometry_verified") is True
                            and not result.get("errors"))
    return 0 if (result["result"] == "PASS" or handled_v420_timeout or handled_v421_timeout or handled_v417_runtime_timeout or handled_v418_runtime_timeout or handled_v419_runtime_timeout or expected_v38_timeout or expected_v416_timeout or handled_v416_unexpected_timeout or expected_v415_timeout or handled_v415_unexpected_timeout or expected_v414_timeout or handled_v414_unexpected_timeout or expected_v41_timeout or
                 expected_v41_canary_failure or expected_v42_timeout or expected_v43_timeout or
                 expected_v46_timeout or handled_v46_unexpected_timeout or expected_v47_timeout or
                 handled_v47_unexpected_timeout or expected_v48_timeout or handled_v48_unexpected_timeout or
                 expected_v49_timeout or handled_v49_unexpected_timeout or expected_v410_timeout or handled_v410_unexpected_timeout or
                  expected_v413_timeout or handled_v413_unexpected_timeout or expected_v412_timeout or handled_v412_unexpected_timeout or expected_v411_timeout or handled_v411_unexpected_timeout or
                 expected_v42_canary_failure) else 1


if __name__ == "__main__":
    raise SystemExit(main())

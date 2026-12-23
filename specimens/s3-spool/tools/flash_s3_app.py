#!/usr/bin/env python3
"""Install one app image at 0x10000 on a positively enrolled ESP32-S3 board."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
SPOOL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SPOOL_ROOT))
import prepare as PREP  # noqa: E402


IDF_PYTHON = Path("C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe")
EXPECTED_IDF_ESPTOOL = "4.12.0"
EXPECTED_UPSTREAM = "3ab3b65bb62f2d9427ee33c2c3b627427e729294"
EXPECTED_PROFILE = "esp32s3"
GDMA_EOF_PROBE_MODE = "gdma-eof-probe"
GDMA_EOF_PROBE_PROFILE = "s3-gdma-eof-probe-0.1.1"
GDMA_LONG_CHAIN_MODE = "gdma-eof-long-chain"
GDMA_LONG_CHAIN_PROFILE = "s3-gdma-eof-long-chain-0.1.0"
GDMA_EOF_PROGRESS_MODE = "gdma-eof-progress"
GDMA_EOF_PROGRESS_PROFILE = "s3-gdma-eof-progress-0.1.0"
GDMA_EOF_CYCLE_COST_MODE = "gdma-eof-cycle-cost"
GDMA_EOF_CYCLE_COST_PROFILE = "s3-gdma-eof-cycle-cost-0.1.0"
GDMA_EOF_MEMORY_DOMAIN_MODE = "gdma-eof-memory-domain"
GDMA_EOF_MEMORY_DOMAIN_PROFILE = "s3-gdma-eof-memory-domain-0.1.5"
GDMA_EOF_GEOMETRY_1052_MODE = "gdma-eof-geometry-1052"
GDMA_EOF_GEOMETRY_1052_PROFILE = "s3-gdma-eof-geometry-1052-0.1.0"
GDMA_EOF_GEOMETRY_1052_RAW_MODE = "gdma-eof-geometry-1052-raw"
GDMA_EOF_GEOMETRY_1052_RAW_PROFILE = "s3-gdma-eof-geometry-1052-raw-0.1.1"
GDMA_EOF_GEOMETRY_1052_CUT32_MODE = "gdma-eof-geometry-1052-cut32"
GDMA_EOF_GEOMETRY_1052_CUT32_PROFILE = "s3-gdma-eof-geometry-1052-cut32-0.2.0"
GDMA_EOF_GEOMETRY_1052_CUTSWEEP_MODE = "gdma-eof-geometry-1052-cutsweep"
GDMA_EOF_GEOMETRY_1052_CUTSWEEP_PROFILE = "s3-gdma-eof-geometry-1052-cutsweep-0.3.0"
GDMA_EOF_GEOMETRY_1052_BURST_SWEEP_MODE = "gdma-eof-geometry-1052-burst-sweep"
GDMA_EOF_GEOMETRY_1052_BURST_SWEEP_PROFILE = "s3-gdma-eof-geometry-1052-burst-sweep-0.4.0"
GDMA_EOF_GEOMETRY_1052_PHASE_SWEEP_MODE = "gdma-eof-geometry-1052-phase-sweep"
GDMA_EOF_GEOMETRY_1052_PHASE_SWEEP_PROFILE = "s3-gdma-eof-geometry-1052-phase-sweep-0.5.0"
GDMA_EOF_GEOMETRY_1052_SOURCE_PHASE_SWEEP_MODE = "gdma-eof-geometry-1052-source-phase-sweep"
GDMA_EOF_GEOMETRY_1052_SOURCE_PHASE_SWEEP_PROFILE = "s3-gdma-eof-geometry-1052-source-phase-sweep-0.6.0"
GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_MODE = "gdma-eof-geometry-1052-idf-cache-split"
GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_PROFILE = "s3-gdma-eof-geometry-1052-idf-cache-split-0.1.2"
GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_TAIL_CONTROL_MODE = "gdma-eof-geometry-1052-idf-cache-split-tail-control"
GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_TAIL_CONTROL_PROFILE = "s3-gdma-eof-geometry-1052-idf-cache-split-tail-control-0.1.3"
GDMA_EOF_GEOMETRY_1052_SHARED_GAP_CONTROL_MODE = "gdma-eof-geometry-1052-shared-gap-control"
GDMA_EOF_GEOMETRY_1052_SHARED_GAP_CONTROL_PROFILE = "s3-gdma-eof-geometry-1052-shared-gap-control-0.1.4"
GDMA_EOF_GEOMETRY_1052_DESTINATION_OFFSET_SWEEP_MODE = "gdma-eof-geometry-1052-destination-offset-sweep"
GDMA_EOF_GEOMETRY_1052_DESTINATION_OFFSET_SWEEP_PROFILE = "s3-gdma-eof-geometry-1052-destination-offset-sweep-0.2.1"
GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_BURST_SWEEP_MODE = "gdma-eof-geometry-1052-fixed-offset-burst-sweep"
GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_BURST_SWEEP_PROFILE = "s3-gdma-eof-geometry-1052-fixed-offset-burst-sweep-0.1.0"
GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_CUT_SWEEP_MODE = "gdma-eof-geometry-1052-fixed-offset-cut-sweep"
GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_CUT_SWEEP_PROFILE = "s3-gdma-eof-geometry-1052-fixed-offset-cut-sweep-0.1.0"
GDMA_EOF_GEOMETRY_1052_BOUNDARY_MICROCUT_SWEEP_MODE = "gdma-eof-geometry-1052-boundary-microcut-sweep"
GDMA_EOF_GEOMETRY_1052_BOUNDARY_MICROCUT_SWEEP_PROFILE = "s3-gdma-eof-geometry-1052-boundary-microcut-sweep-0.1.0"
GDMA_EOF_GEOMETRY_1052_SOURCE_TAIL_DISCRIMINATOR_MODE = "gdma-eof-geometry-1052-source-tail-discriminator"
GDMA_EOF_GEOMETRY_1052_SOURCE_TAIL_DISCRIMINATOR_PROFILE = "s3-gdma-eof-geometry-1052-source-tail-discriminator-0.1.0"
GDMA_EOF_GEOMETRY_1052_TAIL_CONTINUATION_MODE = "gdma-eof-geometry-1052-tail-continuation"
GDMA_EOF_GEOMETRY_1052_TAIL_CONTINUATION_PROFILE = "s3-gdma-eof-geometry-1052-tail-continuation-0.1.0"
GDMA_EOF_GEOMETRY_1052_TAIL_DOSE_SWEEP_MODE = "gdma-eof-geometry-1052-tail-dose-sweep"
GDMA_EOF_GEOMETRY_1052_TAIL_DOSE_SWEEP_PROFILE = "s3-gdma-eof-geometry-1052-tail-dose-sweep-0.1.0"
GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CROSSOVER_MODE = "gdma-eof-geometry-1052-tail-prefill-crossover"
GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CROSSOVER_PROFILE = "s3-gdma-eof-geometry-1052-tail-prefill-crossover-0.1.0"
GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CONTROLS_MODE = "gdma-eof-geometry-1052-tail-prefill-controls"
GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CONTROLS_PROFILE = "s3-gdma-eof-geometry-1052-tail-prefill-controls-0.1.0"
GDMA_EOF_GEOMETRY_1052_CACHE_RESIDENCY_MODE = "gdma-eof-geometry-1052-cache-residency"
GDMA_EOF_GEOMETRY_1052_CACHE_RESIDENCY_PROFILE = "s3-gdma-eof-geometry-1052-cache-residency-0.1.0"
GDMA_PROBE_PROFILES = {
    GDMA_EOF_PROBE_MODE: (GDMA_EOF_PROBE_PROFILE, "GDMA_EOF_PROBE_V1"),
    GDMA_LONG_CHAIN_MODE: (GDMA_LONG_CHAIN_PROFILE, "GDMA_EOF_LONG_CHAIN_V1"),
    GDMA_EOF_PROGRESS_MODE: (GDMA_EOF_PROGRESS_PROFILE, "GDMA_EOF_PROGRESS_V1"),
    GDMA_EOF_CYCLE_COST_MODE: (GDMA_EOF_CYCLE_COST_PROFILE, "GDMA_EOF_CYCLE_COST_V1"),
    GDMA_EOF_MEMORY_DOMAIN_MODE: (GDMA_EOF_MEMORY_DOMAIN_PROFILE, "GDMA_EOF_MEMORY_DOMAIN_V1"),
    GDMA_EOF_GEOMETRY_1052_MODE: (GDMA_EOF_GEOMETRY_1052_PROFILE, "GDMA_EOF_GEOMETRY_1052_V1"),
    GDMA_EOF_GEOMETRY_1052_RAW_MODE: (GDMA_EOF_GEOMETRY_1052_RAW_PROFILE, "GDMA_EOF_GEOMETRY_1052_RAW_V1"),
    GDMA_EOF_GEOMETRY_1052_CUT32_MODE: (GDMA_EOF_GEOMETRY_1052_CUT32_PROFILE, "GDMA_EOF_GEOMETRY_1052_CUT32_V1"),
    GDMA_EOF_GEOMETRY_1052_CUTSWEEP_MODE: (GDMA_EOF_GEOMETRY_1052_CUTSWEEP_PROFILE, "GDMA_EOF_GEOMETRY_1052_CUTSWEEP_V1"),
    GDMA_EOF_GEOMETRY_1052_BURST_SWEEP_MODE: (GDMA_EOF_GEOMETRY_1052_BURST_SWEEP_PROFILE, "GDMA_EOF_GEOMETRY_1052_BURST_SWEEP_V1"),
    GDMA_EOF_GEOMETRY_1052_PHASE_SWEEP_MODE: (GDMA_EOF_GEOMETRY_1052_PHASE_SWEEP_PROFILE, "GDMA_EOF_GEOMETRY_1052_PHASE_SWEEP_V1"),
    GDMA_EOF_GEOMETRY_1052_SOURCE_PHASE_SWEEP_MODE: (GDMA_EOF_GEOMETRY_1052_SOURCE_PHASE_SWEEP_PROFILE, "GDMA_EOF_GEOMETRY_1052_SOURCE_PHASE_SWEEP_V1"),
    GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_MODE: (GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_PROFILE, "GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_V1"),
    GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_TAIL_CONTROL_MODE: (
        GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_TAIL_CONTROL_PROFILE,
        "GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_TAIL_CONTROL_V1",
    ),
    GDMA_EOF_GEOMETRY_1052_SHARED_GAP_CONTROL_MODE: (
        GDMA_EOF_GEOMETRY_1052_SHARED_GAP_CONTROL_PROFILE,
        "GDMA_EOF_GEOMETRY_1052_SHARED_GAP_CONTROL_V1",
    ),
    GDMA_EOF_GEOMETRY_1052_DESTINATION_OFFSET_SWEEP_MODE: (
        GDMA_EOF_GEOMETRY_1052_DESTINATION_OFFSET_SWEEP_PROFILE,
        "GDMA_EOF_GEOMETRY_1052_DESTINATION_OFFSET_SWEEP_V1",
    ),
    GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_BURST_SWEEP_MODE: (
        GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_BURST_SWEEP_PROFILE,
        "GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_BURST_SWEEP_V1",
    ),
    GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_CUT_SWEEP_MODE: (
        GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_CUT_SWEEP_PROFILE,
        "GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_CUT_SWEEP_V1",
    ),
    GDMA_EOF_GEOMETRY_1052_BOUNDARY_MICROCUT_SWEEP_MODE: (
        GDMA_EOF_GEOMETRY_1052_BOUNDARY_MICROCUT_SWEEP_PROFILE,
        "GDMA_EOF_GEOMETRY_1052_BOUNDARY_MICROCUT_SWEEP_V1",
    ),
    GDMA_EOF_GEOMETRY_1052_SOURCE_TAIL_DISCRIMINATOR_MODE: (
        GDMA_EOF_GEOMETRY_1052_SOURCE_TAIL_DISCRIMINATOR_PROFILE,
        "GDMA_EOF_GEOMETRY_1052_SOURCE_TAIL_DISCRIMINATOR_V1",
    ),
    GDMA_EOF_GEOMETRY_1052_TAIL_CONTINUATION_MODE: (
        GDMA_EOF_GEOMETRY_1052_TAIL_CONTINUATION_PROFILE,
        "GDMA_EOF_GEOMETRY_1052_TAIL_CONTINUATION_V1",
    ),
    GDMA_EOF_GEOMETRY_1052_TAIL_DOSE_SWEEP_MODE: (
        GDMA_EOF_GEOMETRY_1052_TAIL_DOSE_SWEEP_PROFILE,
        "GDMA_EOF_GEOMETRY_1052_TAIL_DOSE_SWEEP_V1",
    ),
    GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CROSSOVER_MODE: (
        GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CROSSOVER_PROFILE,
        "GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CROSSOVER_V1",
    ),
    GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CONTROLS_MODE: (
        GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CONTROLS_PROFILE,
        "GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CONTROLS_V1",
    ),
    GDMA_EOF_GEOMETRY_1052_CACHE_RESIDENCY_MODE: (
        GDMA_EOF_GEOMETRY_1052_CACHE_RESIDENCY_PROFILE,
        "GDMA_EOF_GEOMETRY_1052_CACHE_RESIDENCY_V1",
    ),
}
GDMA_PROBE_MEMORY_DOMAINS = {
    GDMA_EOF_MEMORY_DOMAIN_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_RAW_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_CUT32_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_CUTSWEEP_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_BURST_SWEEP_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_PHASE_SWEEP_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_SOURCE_PHASE_SWEEP_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_TAIL_CONTROL_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_SHARED_GAP_CONTROL_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_DESTINATION_OFFSET_SWEEP_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_BURST_SWEEP_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_CUT_SWEEP_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_BOUNDARY_MICROCUT_SWEEP_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_SOURCE_TAIL_DISCRIMINATOR_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_TAIL_CONTINUATION_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_TAIL_DOSE_SWEEP_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CROSSOVER_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CONTROLS_MODE: "internal_sram_and_psram_destination",
    GDMA_EOF_GEOMETRY_1052_CACHE_RESIDENCY_MODE: "internal_sram_and_psram_destination",
}


def verification_commands(expected_caps_mode: str) -> tuple[tuple[str, str], ...]:
    """Choose non-destructive identity queries for the active firmware profile."""
    if expected_caps_mode in COPYBENCH_INFO_PROFILES:
        return (("SAFEINFO?", "SAFEINFO "), ("VERSION?", "VERSION "),
                ("CAPS", "CAPS "), ("INFO?", "MCOPY "))
    if expected_caps_mode in GDMA_PROBE_PROFILES:
        commands = [("SAFEINFO?", "SAFEINFO "), ("VERSION?", "VERSION ")]
        if expected_caps_mode not in {GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_CUT_SWEEP_MODE,
                                      GDMA_EOF_GEOMETRY_1052_BOUNDARY_MICROCUT_SWEEP_MODE,
                                      GDMA_EOF_GEOMETRY_1052_SOURCE_TAIL_DISCRIMINATOR_MODE,
                                      GDMA_EOF_GEOMETRY_1052_TAIL_CONTINUATION_MODE,
                                      GDMA_EOF_GEOMETRY_1052_TAIL_DOSE_SWEEP_MODE,
                                      GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CROSSOVER_MODE,
                                      GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CONTROLS_MODE,
                                      GDMA_EOF_GEOMETRY_1052_CACHE_RESIDENCY_MODE}:
            commands.append(("CAPS", "CAPS "))
        commands.append(("PROBE?", "PROBE "))
        return tuple(commands)
    return (("SAFEINFO?", "SAFEINFO "), ("VERSION?", "VERSION "), ("CAPS", "CAPS "))


COPYBENCH_INFO_PROFILES = {
    "copybench": "s3-quad-psram-copybench-0.7.0",
    "copybench-gdma-diag": "s3-quad-psram-copybench-0.8.0-gdma-diag",
    "copybench-gdma-raw-status": "s3-quad-psram-copybench-0.9.0-gdma-raw-status",
    "copybench-gdma-freeze-frame": "s3-quad-psram-copybench-1.0.1-gdma-freeze-frame",
    "copybench-gdma-aligned-psram": "s3-quad-psram-copybench-1.1.0-aligned-psram",
    "copybench-gdma-freeze-frame-rx-null": "s3-quad-psram-copybench-1.2.0-rx-null-termination",
    "copybench-gdma-freeze-frame-rx-null-live-status": "s3-quad-psram-copybench-1.3.0-rx-null-live-status",
    "copybench-gdma-freeze-frame-rx-null-extmem-status": "s3-quad-psram-copybench-1.4.0-rx-null-extmem-status",
    "copybench-gdma-freeze-frame-rx-null-extmem-backlog-control": "s3-quad-psram-copybench-1.5.0-rx-null-extmem-backlog-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-aligned-destination-control": "s3-quad-psram-copybench-1.6.0-rx-null-extmem-aligned-destination-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phase28-destination-control": "s3-quad-psram-copybench-1.7.0-rx-null-extmem-phase28-destination-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phase28-guard-control": "s3-quad-psram-copybench-1.8.0-rx-null-extmem-phase28-guard-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-control": "s3-quad-psram-copybench-1.9.0-rx-null-extmem-phasecycle-gap32-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-rotate1-control": "s3-quad-psram-copybench-2.0.0-rx-null-extmem-phasecycle-gap32-rotate1-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-rotate8-control": "s3-quad-psram-copybench-2.1.0-rx-null-extmem-phasecycle-gap32-rotate8-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-control": "s3-quad-psram-copybench-2.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control": "s3-quad-psram-copybench-2.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control": "s3-quad-psram-copybench-2.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control": "s3-quad-psram-copybench-2.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control": "s3-quad-psram-copybench-2.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control": "s3-quad-psram-copybench-2.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control": "s3-quad-psram-copybench-2.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control": "s3-quad-psram-copybench-2.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-retained-linklists-channelreset-backlog4-control": "s3-quad-psram-copybench-3.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-retained-linklists-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control": "s3-quad-psram-copybench-3.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control": "s3-quad-psram-copybench-3.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control": "s3-quad-psram-copybench-3.3.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control": "s3-quad-psram-copybench-3.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control": "s3-quad-psram-copybench-3.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control": "s3-quad-psram-copybench-3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control": "s3-quad-psram-copybench-3.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control": "s3-quad-psram-copybench-3.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control": "s3-quad-psram-copybench-3.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control": "s3-quad-psram-copybench-4.0.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control": "s3-quad-psram-copybench-4.1.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control": "s3-quad-psram-copybench-4.2.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control": "s3-quad-psram-copybench-4.3.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control": "s3-quad-psram-copybench-4.4.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control": "s3-quad-psram-copybench-4.4.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control": "s3-quad-psram-copybench-4.5.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control": "s3-quad-psram-copybench-4.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control": "s3-quad-psram-copybench-4.7.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control": "s3-quad-psram-copybench-4.8.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control": "s3-quad-psram-copybench-4.9.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control": "s3-quad-psram-copybench-4.10.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control": "s3-quad-psram-copybench-4.11.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control": "s3-quad-psram-copybench-4.12.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control": "s3-quad-psram-copybench-4.14.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control": "s3-quad-psram-copybench-4.15.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control": "s3-quad-psram-copybench-4.16.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control": "s3-quad-psram-copybench-4.17.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control": "s3-quad-psram-copybench-4.18.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control": "s3-quad-psram-copybench-4.19.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-control": "s3-quad-psram-copybench-4.20.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-transaction-geometry-v3.7-control": "s3-quad-psram-copybench-4.20.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-transaction-geometry-v3.7-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-op651-prefix-crossover-transaction-geometry-v3.7-control": "s3-quad-psram-copybench-4.22.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-op651-prefix-crossover-transaction-geometry-v3.7-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-op651-prefix-crossover-ack-polling-v3.7-control": "s3-quad-psram-copybench-4.23.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-op651-prefix-crossover-ack-polling-v3.7-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op652-target-op651-prefix-crossover-v3.7-control": "s3-quad-psram-copybench-4.24.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op652-target-op651-prefix-crossover-v3.7-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op651-op652-matched-predecessor-crossover-v3.7-control": "s3-quad-psram-copybench-4.25.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op651-op652-matched-predecessor-crossover-v3.7-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-local-history-order-crossover-v3.7-control": "s3-quad-psram-copybench-4.26.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-local-history-order-crossover-v3.7-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-history-window-relocation-v3.7-control": "s3-quad-psram-copybench-4.27.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-history-window-relocation-v3.7-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-head-pitch-window-v3.7-control": "s3-quad-psram-copybench-4.28.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-head-pitch-window-v3.7-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-crossover-v3.7-control": "s3-quad-psram-copybench-4.29.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-crossover-v3.7-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-prestart-1752-capture-v3.8-control": "s3-quad-psram-copybench-4.30.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-prestart-1752-capture-v3.8-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-poststart-1752-capture-v3.9-control": "s3-quad-psram-copybench-4.31.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-poststart-1752-capture-v3.9-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control": "s3-quad-psram-copybench-4.32.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control": "s3-quad-psram-copybench-4.33.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control": "s3-quad-psram-copybench-4.34.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control": "s3-quad-psram-copybench-4.35.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control": "s3-quad-psram-copybench-4.36.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control": "s3-quad-psram-copybench-4.37.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-observer-ab-1752-capture-v3.16-control": "s3-quad-psram-copybench-4.38.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-observer-ab-1752-capture-v3.16-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-descriptor-ownership-1752-capture-v3.17-control": "s3-quad-psram-copybench-4.39.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-descriptor-ownership-1752-capture-v3.17-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-capture-v3.18-control": "s3-quad-psram-copybench-4.40.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-capture-v3.18-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-compact-caps-v3.18-control": "s3-quad-psram-copybench-4.40.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-compact-caps-v3.18-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-v3.18-control": "s3-quad-psram-copybench-4.40.2-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-v3.18-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-v3.18-control": "s3-quad-psram-copybench-4.40.3-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-v3.18-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control": "s3-quad-psram-copybench-4.40.4-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control": "s3-quad-psram-copybench-4.41.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-strict-idle-rx-reset-descriptors-v3.18-control": "s3-quad-psram-copybench-4.42.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-strict-idle-rx-reset-descriptors-v3.18-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control": "s3-quad-psram-copybench-4.43.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-observer-ab-1752-v3.19-control": "s3-quad-psram-copybench-4.44.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-observer-ab-1752-v3.19-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-pointer-capture-ab-1752-v3.20-control": "s3-quad-psram-copybench-4.45.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-pointer-capture-ab-1752-v3.20-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control": "s3-quad-psram-copybench-4.21.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control",
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control": "s3-quad-psram-copybench-4.13.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control",
}
APP_OFFSET = "0x10000"
VID = 0x303A
PID = 0x1001


class FlashError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def normalize_mac(value: str) -> str:
    return re.sub(r"[^0-9a-f]", "", value.casefold())


def enrolled_port(identity_map: dict[str, Any], board_id: str):
    try:
        from serial.tools import list_ports
    except ImportError as exc:
        raise FlashError("pyserial is required for enrolled device discovery") from exc
    board = next((item for item in identity_map.get("boards", []) if item.get("board_id") == board_id), None)
    if identity_map.get("schema") != "s3-private-board-identities/1" or not board:
        raise FlashError("private identity map does not enroll the selected S3 board")
    enrolled_usb = board.get("usb_serial_number", "").strip().casefold()
    if not enrolled_usb:
        raise FlashError("selected S3 has no enrolled USB serial")
    matches = [item for item in list_ports.comports()
               if isinstance(item.serial_number, str) and item.serial_number.strip().casefold() == enrolled_usb]
    if len(matches) != 1:
        raise FlashError(f"enrolled {board_id} USB identity has {len(matches)} current port matches")
    port = matches[0]
    if (port.vid, port.pid) != (VID, PID):
        raise FlashError("enrolled USB endpoint does not report the expected ESP32-S3 USB identity")
    return board, port


def run_esptool(port: str, args: list[str], log_path: Path, *, accept_disconnect: bool = False):
    command = [str(IDF_PYTHON), "-m", "esptool", "--chip", "esp32s3", "--port", port, *args]
    completed = subprocess.run(command, text=True, capture_output=True, check=False, timeout=180)
    log_path.write_text(completed.stdout + completed.stderr, encoding="utf-8", errors="replace")
    if completed.returncode and not accept_disconnect:
        raise FlashError(f"esptool {args[-1]} failed (exit {completed.returncode}); see private log")
    return completed


def verify_application(board_id: str, identity_map: dict[str, Any], expected_caps_mode: str,
                       private_dir: Path, timeout_s: float = 12.0) -> tuple[str, str | None, str | None, str | None]:
    try:
        import serial
    except ImportError as exc:
        raise FlashError("pyserial is required for post-flash verification") from exc
    deadline = time.monotonic() + timeout_s
    last_error = "no matching native USB endpoint"
    while time.monotonic() < deadline:
        port = None
        try:
            _, found = enrolled_port(identity_map, board_id)
            port = serial.Serial(port=None, baudrate=2_000_000, timeout=0.2, write_timeout=2.0,
                                 rtscts=False, dsrdtr=False)
            port.port = found.device
            port.dtr = False
            port.rts = False
            port.open()
            port.dtr = False
            port.rts = False
            port.reset_input_buffer()
            replies: dict[str, str] = {}
            observed_control_prefixes = []
            observed_lines: list[str] = []
            is_copybench = expected_caps_mode in COPYBENCH_INFO_PROFILES
            is_gdma_eof_probe = expected_caps_mode in GDMA_PROBE_PROFILES
            commands = verification_commands(expected_caps_mode)
            for command, prefix in commands:
                answer = None
                # Let the device finish the prior response and return to its
                # command reader before issuing the next USB CDC request.
                time.sleep(0.05)
                for attempt in range(2 if command == "INFO?" else 1):
                    port.write(command.encode("ascii") + b"\n")
                    port.flush()
                    until = time.monotonic() + 3.0
                    while time.monotonic() < until:
                        raw = port.readline()
                        if raw:
                            line = raw.decode("ascii", errors="replace").rstrip("\r\n")
                            observed_lines.append(f"{command}: {line[:512]}")
                            control_prefix = line.partition(" ")[0]
                            if control_prefix in {"SAFEINFO", "VERSION", "CAPS", "ERR", "MCOPY", "PROBE"}:
                                observed_control_prefixes.append(control_prefix)
                            if line.startswith(prefix):
                                answer = line
                                break
                            if line.startswith("ERR "):
                                raise FlashError(f"application rejected {command}")
                    if answer is not None:
                        break
                if answer is None:
                    observed = ",".join(observed_control_prefixes) or "none"
                    lines = json.dumps(observed_lines[-12:], ensure_ascii=True)
                    raise FlashError(f"no {prefix.strip()} response (control prefixes seen: {observed}; "
                                     f"recent lines: {lines})")
                replies[prefix.strip()] = answer
            port.close()
            safe = replies["SAFEINFO"]
            if safe != PREP.SAFEINFO:
                raise FlashError("application is not in verified radio-off startup state")
            if is_gdma_eof_probe:
                version_line = replies["VERSION"]
                probe_line = replies["PROBE"]
                expected_probe_profile, expected_probe_capability = GDMA_PROBE_PROFILES[expected_caps_mode]
                version = json.loads(version_line[len("VERSION "):])
                if (version.get("revision") != expected_probe_profile or
                        version.get("profile") != EXPECTED_PROFILE):
                    raise FlashError("running GDMA probe VERSION identity does not match the image")
                probe = json.loads(probe_line[len("PROBE "):])
                if expected_caps_mode in {GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_CUT_SWEEP_MODE,
                                          GDMA_EOF_GEOMETRY_1052_BOUNDARY_MICROCUT_SWEEP_MODE,
                                          GDMA_EOF_GEOMETRY_1052_SOURCE_TAIL_DISCRIMINATOR_MODE,
                                          GDMA_EOF_GEOMETRY_1052_TAIL_CONTINUATION_MODE,
                                          GDMA_EOF_GEOMETRY_1052_TAIL_DOSE_SWEEP_MODE,
                                          GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CROSSOVER_MODE,
                                          GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CONTROLS_MODE,
                                          GDMA_EOF_GEOMETRY_1052_CACHE_RESIDENCY_MODE}:
                    if probe.get("capability") != expected_probe_capability:
                        raise FlashError("running GDMA probe capability field does not match the image")
                    caps_line = None
                else:
                    caps_line = replies["CAPS"]
                    if set(caps_line.split()) != {"CAPS", "SAFEINFO", expected_probe_capability}:
                        raise FlashError("running GDMA probe CAPS response does not match the image")
                expected_memory_domain = GDMA_PROBE_MEMORY_DOMAINS.get(
                    expected_caps_mode, "internal_sram")
                if (probe.get("profile") != expected_probe_profile or
                        probe.get("radio_initialized") is not False or
                        probe.get("test_ready") is not True or
                        probe.get("memory_domain") != expected_memory_domain or
                        probe.get("transport") != "usb_serial_jtag"):
                    raise FlashError("running GDMA probe readiness or radio state does not match the image")
                if expected_caps_mode in {GDMA_EOF_MEMORY_DOMAIN_MODE, GDMA_EOF_GEOMETRY_1052_MODE,
                                          GDMA_EOF_GEOMETRY_1052_RAW_MODE,
                                          GDMA_EOF_GEOMETRY_1052_CUT32_MODE,
                                          GDMA_EOF_GEOMETRY_1052_CUTSWEEP_MODE,
                                          GDMA_EOF_GEOMETRY_1052_BURST_SWEEP_MODE,
                                          GDMA_EOF_GEOMETRY_1052_PHASE_SWEEP_MODE,
                                          GDMA_EOF_GEOMETRY_1052_SOURCE_PHASE_SWEEP_MODE,
                                          GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_MODE,
                                          GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_TAIL_CONTROL_MODE,
                                          GDMA_EOF_GEOMETRY_1052_SHARED_GAP_CONTROL_MODE,
                                          GDMA_EOF_GEOMETRY_1052_DESTINATION_OFFSET_SWEEP_MODE,
                                          GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_BURST_SWEEP_MODE,
                                          GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_CUT_SWEEP_MODE,
                                          GDMA_EOF_GEOMETRY_1052_BOUNDARY_MICROCUT_SWEEP_MODE,
                                          GDMA_EOF_GEOMETRY_1052_SOURCE_TAIL_DISCRIMINATOR_MODE,
                                          GDMA_EOF_GEOMETRY_1052_TAIL_CONTINUATION_MODE,
                                          GDMA_EOF_GEOMETRY_1052_TAIL_DOSE_SWEEP_MODE,
                                          GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CROSSOVER_MODE,
                                          GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CONTROLS_MODE,
                                          GDMA_EOF_GEOMETRY_1052_CACHE_RESIDENCY_MODE} and (
                        probe.get("psram_initialized") is not True or
                        type(probe.get("psram_bytes")) is not int or
                        probe.get("psram_bytes", 0) <= 0):
                    raise FlashError("running GDMA memory-domain probe has no initialized PSRAM")
                return found.device, version_line, caps_line, probe_line
            if is_copybench:
                version_line = replies["VERSION"]
                caps_line = replies["CAPS"]
                version = json.loads(version_line[len("VERSION "):])
                if (version.get("revision") != COPYBENCH_INFO_PROFILES[expected_caps_mode] or
                        version.get("profile") != EXPECTED_PROFILE):
                    raise FlashError(
                        "running copy-benchmark VERSION profile does not match the image: "
                        f"expected revision={COPYBENCH_INFO_PROFILES[expected_caps_mode]!r} "
                        f"profile={EXPECTED_PROFILE!r}; "
                        f"observed revision={version.get('revision')!r} "
                        f"profile={version.get('profile')!r}")
                if "COPYBENCH_" not in caps_line:
                    raise FlashError("running copy-benchmark CAPS response is missing its profile capability")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control" and
                        "COPYBENCH_V38_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_SELECTIVE_RESET_CONTROL" not in caps_line.split()):
                    raise FlashError("running CAPS response is missing the v3.8 boundary-selective-reset capability")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control" and
                        "COPYBENCH_V39_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_STATE_SNAPSHOT_CONTROL" not in caps_line.split()):
                    raise FlashError("running CAPS response is missing the v3.9 boundary-state-snapshot capability")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control" and
                        "COPYBENCH_V40_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_CONTROL" not in caps_line.split()):
                    raise FlashError("running CAPS response is missing the v4.0 internal-canary capability")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control" and
                        "COPYBENCH_V41_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_INTERNAL_CANARY_NO_RESET_CONTROL" not in caps_line.split()):
                    raise FlashError("running CAPS response is missing the v4.1 no-reset internal-canary capability")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control" and
                        "FRAMEGAP8SRC1SNONECAN" not in caps_line.split()):
                    raise FlashError("running CAPS response is missing the v4.1 no-reset canary command")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control"):
                    required_caps = {
                        "COPYBENCH_V42_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_ORDER_CONTROL",
                        "FRAMEGAP8SRC1DRXTX", "FRAMEGAP8SRC1DTXRX",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.2 ordered dual-reset capability or commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control"):
                    required_caps = {
                        "COPYBENCH_V490_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT40_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.9 post-canary rotate-3/base-shift-40 capability or commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control"):
                    required_caps = (
                        "COPYBENCH_V4170_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_BASE_SHIFT84_87_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX", "DSTSHIFT_84_87")
                elif (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control"):
                    required_caps = {
                        "COPYBENCH_V4190_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_SWEEP_84_117_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX", "DSTSHIFT_84_117",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.19 runtime phase-sweep controls or reset commands")
                elif (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control"):
                    required_caps = {
                        "COPYBENCH_V4180_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_ADDRESS_84_85_116_117_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX", "DSTSHIFT_84_85_116_117",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.18 runtime phase/address controls or reset commands")
                elif (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control"):
                    required_caps = {
                        "COPYBENCH_V4160_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT87_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.16.0 +87-byte destination phase capability or commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control"):
                    required_caps = {
                        "COPYBENCH_V4150_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT86_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.15.0 +86-byte destination phase capability or commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control"):
                    required_caps = {
                        "COPYBENCH_V4140_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT85_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.14.0 one-byte phase-shift capability or commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control"):
                    required_caps = {
                        "COPYBENCH_V4131_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT84_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.13.1 fixed-position +32-byte address-shift capability or commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control"):
                    required_caps = {
                        "COPYBENCH_V4120_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT52_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.12 post-canary rotate-3/base-shift-52 capability or commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control"):
                    required_caps = {
                        "COPYBENCH_V4110_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT48_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.11 post-canary rotate-3/base-shift-48 capability or commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control"):
                    required_caps = {
                        "COPYBENCH_V4100_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT44_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.10 post-canary rotate-3/base-shift-44 capability or commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control"):
                    required_caps = {
                        "COPYBENCH_V480_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT36_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.8 post-canary rotate-3/base-shift-36 capability or commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control"):
                    required_caps = {
                        "COPYBENCH_V470_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_BASE_SHIFT32_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.7 post-canary rotate-3/base-shift capability or commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control"):
                    required_caps = {
                        "COPYBENCH_V460_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE2_BASE_SHIFT32_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.6 post-canary rotate-2/base-shift capability or commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control"):
                    required_caps = {
                        "COPYBENCH_V450_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_BASE_SHIFT32_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.5 destination-base-shift capability or commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control"):
                    required_caps = {
                        "COPYBENCH_V441_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE1_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.4.1 post-canary rotation capability or commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control"):
                    required_caps = {
                        "COPYBENCH_V44_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_DESTINATION_ROTATE1_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.4 destination-rotation capability or commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control"):
                    required_caps = {
                        "COPYBENCH_V43_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.3 extended-epoch capability or commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-control"):
                    required_caps = {
                        "COPYBENCH_V4200_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_STRIDE_ROTATION_1084_1085_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX", "DSTMAP_V420",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.20 stride/rotation controls or reset commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-transaction-geometry-v3.7-control"):
                    required_caps = {
                        "COPYBENCH_V4201_GDMA_TRANSACTION_GEOMETRY_V37_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX", "DSTMAP_V420",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.20.1 transaction-geometry controls or reset commands")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-op651-prefix-crossover-transaction-geometry-v3.7-control"):
                    required_caps = {
                        "COPYBENCH_V4220_OP651_PREFIX_CROSSOVER_V37_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "FRAMEGAP8SRC1P653",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the bounded v4.22 op651 prefix control")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-op651-prefix-crossover-ack-polling-v3.7-control"):
                    required_caps = {
                        "COPYBENCH_V4230_OP651_PREFIX_CROSSOVER_ACK_POLLING_V37_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the bounded v4.23 op651 acknowledgment control")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op652-target-op651-prefix-crossover-v3.7-control"):
                    required_caps = {
                        "COPYBENCH_V4240_OP651_FIXED_TARGET_CROSSOVER_V37_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "FRAMEGAP8SRC1P653",
                        "OP651ACKPOLL5S", "OP651TARGET652",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the bounded v4.24 fixed-target prefix control")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op651-op652-matched-predecessor-crossover-v3.7-control"):
                    required_caps = {
                        "COPYBENCH_V4250_OP651_MATCHED_PREDECESSOR_CROSSOVER_V37_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "FRAMEGAP8SRC1P653",
                        "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the bounded v4.25 matched-predecessor prefix control")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-history-window-relocation-v3.7-control"):
                    required_caps = {
                        "COPYBENCH_V4270_OP651_HISTORY_WINDOW_RELOCATION_V37_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S",
                        "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the bounded v4.27 history-window prefix control")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-head-pitch-window-v3.7-control"):
                    required_caps = {
                        "COPYBENCH_V4280_OP651_HEAD_PITCH_WINDOW_V37_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S",
                        "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the bounded v4.28 head-pitch prefix control")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-crossover-v3.7-control"):
                    required_caps = {
                        "COPYBENCH_V4290_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_V37_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S",
                        "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.29 same-image history-window crossover")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-capture-v3.18-control"):
                    required_caps = {
                        "COPYBENCH_V4400_GDMA_STATE_REGISTERS_1752_V318_CONTROL",
                        "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL",
                        "COPYBENCH_V4380_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_V316_CONTROL",
                        "COPYBENCH_V4370_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_V315_CONTROL",
                        "COPYBENCH_V4360_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_V314_CONTROL",
                        "COPYBENCH_V4350_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_V313_CONTROL",
                        "COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL",
                        "COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL",
                        "COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL",
                        "COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL",
                        "COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "OP651TXPREUNLOCK",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.40 state-register capture")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-compact-caps-v3.18-control"):
                    required_caps = {
                        "COPYBENCH_V4401_GDMA_STATE_REGISTERS_1752_V318_COMPACT_CAPS",
                        "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "OP651TXPREUNLOCK",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.40.1 compact-CAPS state-register capture")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-v3.18-control"):
                    required_caps = {
                        "COPYBENCH_V4403_GDMA_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_V318_CONTROL",
                        "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "OP651TXPREUNLOCK",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if observed_caps != required_caps | {"CAPS", "SAFEINFO"} or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.40.3 deadline-safe snapshot profile")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-pointer-capture-ab-1752-v3.20-control"):
                    required_caps = {
                        "COPYBENCH_V4450_RX_DONE_POINTER_CAPTURE_AB_1752_V320_CONTROL",
                        "RXDONEOBS", "RXDONEPTR",
                        "COPYBENCH_V4440_RX_DONE_OBSERVER_AB_1752_V319_CONTROL",
                        "COPYBENCH_V4430_GDMA_INTERRUPT_STATUS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_DESCRIPTORS_V318_CONTROL",
                        "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "OP651TXPREUNLOCK",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if observed_caps != required_caps | {"CAPS", "SAFEINFO"} or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.45.0 RX_DONE pointer-capture profile")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-observer-ab-1752-v3.19-control"):
                    required_caps = {
                        "COPYBENCH_V4440_RX_DONE_OBSERVER_AB_1752_V319_CONTROL",
                        "COPYBENCH_V4430_GDMA_INTERRUPT_STATUS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_DESCRIPTORS_V318_CONTROL",
                        "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "OP651TXPREUNLOCK",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
                        "RXDONEOBS",
                    }
                    observed_caps = set(caps_line.split())
                    if observed_caps != required_caps | {"CAPS", "SAFEINFO"} or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.44.0 RX_DONE observer profile")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control"):
                    required_caps = {
                        "COPYBENCH_V4430_GDMA_INTERRUPT_STATUS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_DESCRIPTORS_V318_CONTROL",
                        "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "OP651TXPREUNLOCK",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if observed_caps != required_caps | {"CAPS", "SAFEINFO"} or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.43.0 post-result interrupt-status profile")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-strict-idle-rx-reset-descriptors-v3.18-control"):
                    required_caps = {
                        "COPYBENCH_V4420_GDMA_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_DESCRIPTORS_V318_CONTROL",
                        "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "OP651TXPREUNLOCK",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if observed_caps != required_caps | {"CAPS", "SAFEINFO"} or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.42.0 strict-idle RX-reset profile")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control"):
                    required_caps = {
                        "COPYBENCH_V4410_GDMA_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS_V318_CONTROL",
                        "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "OP651TXPREUNLOCK",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if observed_caps != required_caps | {"CAPS", "SAFEINFO"} or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.41.0 post-result descriptor profile")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control"):
                    required_caps = {
                        "COPYBENCH_V4404_GDMA_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_V318_CONTROL",
                        "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "OP651TXPREUNLOCK",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if observed_caps != required_caps | {"CAPS", "SAFEINFO"} or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.40.4 state-only post-result profile")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-v3.18-control"):
                    required_caps = {
                        "COPYBENCH_V4402_GDMA_STATE_REGISTERS_1752_POST_RESULT_V318_CONTROL",
                        "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "OP651TXPREUNLOCK",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if observed_caps != required_caps | {"CAPS", "SAFEINFO"} or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.40.2 bounded post-result snapshot profile")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-descriptor-ownership-1752-capture-v3.17-control"):
                    required_caps = {
                        "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL",
                        "COPYBENCH_V4380_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_V316_CONTROL",
                        "COPYBENCH_V4370_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_V315_CONTROL",
                        "COPYBENCH_V4360_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_V314_CONTROL",
                        "COPYBENCH_V4350_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_V313_CONTROL",
                        "COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL",
                        "COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL",
                        "COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL",
                        "COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL",
                        "COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "OP651TXPREUNLOCK",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.39 descriptor-ownership capture")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-observer-ab-1752-capture-v3.16-control"):
                    required_caps = {
                        "COPYBENCH_V4380_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_V316_CONTROL",
                        "COPYBENCH_V4370_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_V315_CONTROL",
                        "COPYBENCH_V4360_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_V314_CONTROL",
                        "COPYBENCH_V4350_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_V313_CONTROL",
                        "COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL",
                        "COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL",
                        "COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL",
                        "COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL",
                        "COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "OP651TXPREUNLOCK",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.38 observer A/B history-window crossover")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control"):
                    required_caps = {
                        "COPYBENCH_V4370_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_V315_CONTROL",
                        "COPYBENCH_V4360_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_V314_CONTROL",
                        "COPYBENCH_V4350_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_V313_CONTROL",
                        "COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL",
                        "COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL",
                        "COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL",
                        "COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL",
                        "COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S",
                        "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.37 pre-unlock RX FIFO history-window crossover")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control"):
                    required_caps = {
                        "COPYBENCH_V4360_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_V314_CONTROL",
                        "COPYBENCH_V4350_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_V313_CONTROL",
                        "COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL",
                        "COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL",
                        "COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL",
                        "COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL",
                        "COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S",
                        "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.36 pre-return RX FIFO history-window crossover")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control"):
                    required_caps = {
                        "COPYBENCH_V4350_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_V313_CONTROL",
                        "COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL",
                        "COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL",
                        "COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL",
                        "COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL",
                        "COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S",
                        "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.35 same-image TX-return history-window crossover")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control"):
                    required_caps = {
                        "COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL",
                        "COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL",
                        "COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL",
                        "COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL",
                        "COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S",
                        "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.34 TX-unlock RX FIFO sample control")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control"):
                    required_caps = {
                        "COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL",
                        "COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL",
                        "COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL",
                        "COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S",
                        "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.33 TX-start RX FIFO sample control")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control"):
                    required_caps = {
                        "COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL",
                        "COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL",
                        "COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S",
                        "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.32 pre-TX RX FIFO sample control")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-poststart-1752-capture-v3.9-control"):
                    required_caps = {
                        "COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL",
                        "COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S",
                        "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.31 attempt-1752 post-start snapshot control")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-prestart-1752-capture-v3.8-control"):
                    required_caps = {
                        "COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY",
                        "FRAMEGAP8SRC1P653", "OP651ACKPOLL5S",
                        "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the v4.30 attempt-1752 snapshot control")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-local-history-order-crossover-v3.7-control"):
                    required_caps = {
                        "COPYBENCH_V4260_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_V37_CONTROL",
                        "DSTMAP_OP651", "OP651BIAS", "OP651HISTORY", "FRAMEGAP8SRC1P653",
                        "OP651ACKPOLL5S", "OP651TARGET652", "OP651MATCHED",
                    }
                    observed_caps = set(caps_line.split())
                    if not required_caps.issubset(observed_caps) or "E5920" in caps_line:
                        raise FlashError("running CAPS response does not match the bounded v4.26 local-history-order prefix control")
                if (expected_caps_mode ==
                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control"):
                    required_caps = {
                        "COPYBENCH_V4210_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_DESTINATION_ROTATE3_RUNTIME_PHASE_PRESERVING_ROTATION_1084_CONTROL",
                        "FRAMEGAP8SRC1E5920RXTX", "FRAMEGAP8SRC1E5920TXRX", "DSTMAP_V421",
                    }
                    if not required_caps.issubset(set(caps_line.split())):
                        raise FlashError("running CAPS response is missing the v4.21 phase-preserving rotation controls or reset commands")
                info_line = replies["MCOPY"]
                info = json.loads(info_line[len("MCOPY "):])
                if (info.get("profile") != COPYBENCH_INFO_PROFILES[expected_caps_mode] or
                        info.get("radio_initialized") is not False):
                    raise FlashError("running copy-benchmark INFO profile or radio state does not match the image")
                if info.get("psram_initialized") is not True or info.get("psram_bytes") != 2_097_152:
                    raise FlashError("running copy-benchmark PSRAM configuration does not match the enrolled board")
                return found.device, version_line, caps_line, info_line
            version_line = replies["VERSION"]
            caps_line = replies["CAPS"]
            version = json.loads(version_line[len("VERSION "):])
            expected_revision = ("s3-quad-psram-copybench-0.7.0"
                                 if expected_caps_mode == "copybench" else
                                 "s3-quad-psram-copybench-0.8.0-gdma-diag"
                                 if expected_caps_mode == "copybench-gdma-diag" else
                                 "s3-quad-psram-copybench-1.0.1-gdma-freeze-frame"
                                 if expected_caps_mode == "copybench-gdma-freeze-frame" else
                                 "s3-quad-psram-copybench-0.9.0-gdma-raw-status"
                                 if expected_caps_mode == "copybench-gdma-raw-status"
                                 else EXPECTED_UPSTREAM + "-dirty")
            if version.get("revision") != expected_revision or version.get("profile") != EXPECTED_PROFILE:
                raise FlashError("running firmware identity does not match the pinned receive image")
            caps = set(caps_line.split()[1:])
            if expected_caps_mode == "spool":
                if not {"RX_IQS_SPOOL_V1", "SPOOL_EXPORT_V1"}.issubset(caps):
                    raise FlashError("spool candidate capabilities did not become active")
            elif expected_caps_mode == "baseline":
                if "RX_IQS_TEL" not in caps or "RX_IQS_SPOOL_V1" in caps:
                    raise FlashError("qualified baseline capabilities did not become active")
            elif expected_caps_mode == "copybench":
                if caps != {"SAFEINFO", "COPYBENCH_V7", "FRAMEONLY_V1", "FRAMEPERMUTE_V2",
                            "FRAMEREINSTALL_V1", "FRAMEBACKLOG2_V1"}:
                    raise FlashError("radio-disabled PSRAM copy benchmark capabilities did not become active")
            elif expected_caps_mode == "copybench-gdma-diag":
                if caps != {"SAFEINFO", "COPYBENCH_V8_GDMA_DIAG", "FRAMEBACKLOG2_V1"}:
                    raise FlashError("instrumented radio-disabled PSRAM benchmark capabilities did not become active")
            elif expected_caps_mode == "copybench-gdma-raw-status":
                if caps != {"SAFEINFO", "COPYBENCH_V9_GDMA_RAW_STATUS", "FRAMEBACKLOG2_V1"}:
                    raise FlashError("raw-status radio-disabled PSRAM benchmark capabilities did not become active")
            elif expected_caps_mode == "copybench-gdma-freeze-frame":
                if caps != {"SAFEINFO", "COPYBENCH_V10_GDMA_FREEZE_FRAME", "FRAMEBACKLOG2_V1"}:
                    raise FlashError("freeze-frame radio-disabled PSRAM benchmark capabilities did not become active")
            else:
                raise FlashError("unknown capability verification mode")
            return found.device, version_line, caps_line, None
        except Exception as exc:
            if port is not None:
                try:
                    port.close()
                except Exception:
                    pass
            last_error = f"{type(exc).__name__}: {exc}"
            time.sleep(0.25)
    raise FlashError(f"post-flash application did not verify: {last_error}")


def run(args: argparse.Namespace) -> dict[str, Any]:
    output = Path(args.output).resolve()
    if output.exists():
        raise FlashError(f"refusing to overwrite deployment receipt: {output}")
    if args.preflight_only and not args.require_current_capability_mode:
        raise FlashError("--preflight-only requires --require-current-capability-mode")

    identity_map = read_json(Path(args.identity_map))
    manifest = read_json(Path(args.board_manifest))
    PREP.selected_board(manifest, args.board_id)
    private_board, port = enrolled_port(identity_map, args.board_id)
    expected_rom = normalize_mac(private_board.get("rom_mac", ""))
    if len(expected_rom) != 12:
        raise FlashError("private ROM identity is missing or malformed")

    image = Path(args.image).resolve()
    expected_sha = args.sha256.upper()
    actual_sha = sha256(image)
    if expected_sha != actual_sha:
        raise FlashError("application image does not match the supplied SHA-256")
    if image.stat().st_size == 0 or image.stat().st_size > 0xF0000:
        raise FlashError("application image does not fit the recorded 1 MiB factory partition")
    if not IDF_PYTHON.is_file():
        raise FlashError("pinned ESP-IDF Python is missing")

    private_dir = Path(args.private_log_dir).resolve()
    private_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "schema": "s3-app-only-flash/1",
        "started_utc": utc_now(),
        "board_id": args.board_id,
        "port": port.device,
        "chip": "ESP32-S3",
        "flash_bytes": 4_194_304,
        "psram_bytes_reported": 2_097_152,
        "image": image.name,
        "image_bytes": image.stat().st_size,
        "image_sha256": actual_sha,
        "app_offset": APP_OFFSET,
        "bootloader_partition_nvs_otp_writes": False,
        "backup_performed": False,
        "rom_identity_verified": False,
        "app_write_verified": False,
        "post_flash_status_verified": False,
        "pre_flash_status_verified": False,
        "result": "FAIL",
    }

    if args.require_current_capability_mode:
        current_port, current_version, current_caps, current_info = verify_application(
            args.board_id, identity_map, args.require_current_capability_mode, private_dir)
        if current_port != port.device:
            raise FlashError("pre-flash application endpoint differs from the enrolled USB identity")
        record["pre_flash_status_verified"] = True
        record["pre_flash_capability_mode"] = args.require_current_capability_mode
        record["pre_flash_version_reply"] = current_version
        record["pre_flash_caps_reply"] = current_caps
        if current_info is not None:
            record["pre_flash_info_reply"] = current_info
        if args.preflight_only:
            record["result"] = "PASS_PREFLIGHT"
            record["finished_utc"] = utc_now()
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            return record

    if args.preflight_only:
        raise FlashError("--preflight-only requires a passing current-profile verification")

    chip_log = private_dir / f"{args.board_id}-chip-id.log"
    chip = run_esptool(port.device, ["--before", "default_reset", "--after", "no_reset", "chip_id"], chip_log)
    chip_text = chip.stdout + chip.stderr
    mac_match = re.search(r"\bMAC:\s*([0-9a-fA-F:.-]{12,17})", chip_text)
    if not mac_match or normalize_mac(mac_match.group(1)) != expected_rom:
        record["port"] = port.device
        raise FlashError("ROM chip identity does not match the enrolled S3 board; app write refused")
    if "ESP32-S3" not in chip_text:
        raise FlashError("ROM did not identify ESP32-S3; app write refused")
    record["rom_identity_verified"] = True

    flash_id_log = private_dir / f"{args.board_id}-flash-id.log"
    flash_id = run_esptool(port.device, ["--before", "no_reset", "--after", "no_reset", "flash_id"], flash_id_log)
    if not re.search(r"Detected flash size:\s*4MB\b", flash_id.stdout + flash_id.stderr):
        raise FlashError("ROM did not report the authorized 4 MiB flash layout; app write refused")

    write_log = private_dir / f"{args.board_id}-write-flash.log"
    write = run_esptool(port.device,
                        ["--baud", "921600", "--before", "no_reset", "--after", "no_reset",
                         "write_flash", "--flash_mode", "dio", "--flash_size", "4MB", "--flash_freq", "80m",
                         "--verify", APP_OFFSET, str(image)],
                        write_log)
    if "Hash of data verified" not in write.stdout + write.stderr:
        raise FlashError("esptool did not report full application image verification")
    record["app_write_verified"] = True

    reset_log = private_dir / f"{args.board_id}-watchdog-reset.log"
    run_esptool(port.device,
                ["--before", "no_reset", "--after", "watchdog_reset", "chip_id"],
                reset_log, accept_disconnect=True)
    try:
        app_port, version_line, caps_line, info_line = verify_application(args.board_id, identity_map,
                                                                           args.capability_mode, private_dir)
    except Exception as error:
        record["post_flash_error"] = f"{type(error).__name__}: {error}"
        record["finished_utc"] = utc_now()
        output.parent.mkdir(parents=True, exist_ok=True)
        if not output.exists():
            output.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        raise
    record["port"] = app_port
    if version_line is not None:
        record["version_reply"] = version_line
    if caps_line is not None:
        record["caps_reply"] = caps_line
    if info_line is not None:
        if args.capability_mode in GDMA_PROBE_PROFILES:
            record["probe_reply"] = info_line
            if args.capability_mode in {GDMA_EOF_GEOMETRY_1052_FIXED_OFFSET_CUT_SWEEP_MODE,
                                        GDMA_EOF_GEOMETRY_1052_BOUNDARY_MICROCUT_SWEEP_MODE,
                                        GDMA_EOF_GEOMETRY_1052_SOURCE_TAIL_DISCRIMINATOR_MODE,
                                        GDMA_EOF_GEOMETRY_1052_TAIL_CONTINUATION_MODE,
                                        GDMA_EOF_GEOMETRY_1052_TAIL_DOSE_SWEEP_MODE,
                                        GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CROSSOVER_MODE,
                                        GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CONTROLS_MODE,
                                        GDMA_EOF_GEOMETRY_1052_CACHE_RESIDENCY_MODE}:
                record["capability_evidence_source"] = "PROBE.capability"
        else:
            record["info_reply"] = info_line
    record["safeinfo_reply"] = PREP.SAFEINFO
    record["post_flash_status_verified"] = True
    record["result"] = "PASS"
    record["finished_utc"] = utc_now()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), required=True)
    parser.add_argument("--board-manifest", required=True)
    parser.add_argument("--identity-map", required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--capability-mode", choices=("spool", "baseline", "gdma-eof-probe", "gdma-eof-long-chain", "gdma-eof-progress", "gdma-eof-cycle-cost", "gdma-eof-memory-domain", "gdma-eof-geometry-1052", "gdma-eof-geometry-1052-raw", "gdma-eof-geometry-1052-cut32", "gdma-eof-geometry-1052-cutsweep", "gdma-eof-geometry-1052-burst-sweep", "gdma-eof-geometry-1052-phase-sweep", "gdma-eof-geometry-1052-source-phase-sweep", "gdma-eof-geometry-1052-idf-cache-split", "gdma-eof-geometry-1052-idf-cache-split-tail-control", "gdma-eof-geometry-1052-shared-gap-control", "gdma-eof-geometry-1052-destination-offset-sweep", "gdma-eof-geometry-1052-fixed-offset-burst-sweep", "gdma-eof-geometry-1052-fixed-offset-cut-sweep", "gdma-eof-geometry-1052-boundary-microcut-sweep", "gdma-eof-geometry-1052-source-tail-discriminator", "gdma-eof-geometry-1052-tail-continuation", "gdma-eof-geometry-1052-tail-dose-sweep", "gdma-eof-geometry-1052-tail-prefill-crossover", "gdma-eof-geometry-1052-tail-prefill-controls", "gdma-eof-geometry-1052-cache-residency", "copybench", "copybench-gdma-diag",
                                                       "copybench-gdma-raw-status", "copybench-gdma-freeze-frame",
                                                       "copybench-gdma-aligned-psram", "copybench-gdma-freeze-frame-rx-null",
                                                       "copybench-gdma-freeze-frame-rx-null-live-status",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-status",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-backlog-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-aligned-destination-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phase28-destination-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phase28-guard-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-rotate1-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-rotate8-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin4-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin8-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-backlog4-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-backlog4-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-retained-linklists-channelreset-backlog4-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-reinstall-each-backlog4-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-backlog4-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelrecreate-groupkeeper-backlog4-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-each-backlog4-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-channelreset-interval-backlog4-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-selective-channelreset-backlog4-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-no-reset-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-selective-reset-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-state-snapshot-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-internal-canary-no-reset-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-order-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-destination-rotate1-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate2-base-shift32-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift32-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift36-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift40-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift44-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift48-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift52-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift84-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift85-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift86-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-base-shift87-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-base-shift84-87-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-sweep-84-117-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-transaction-geometry-v3.7-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-op651-prefix-crossover-transaction-geometry-v3.7-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-op651-prefix-crossover-ack-polling-v3.7-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op652-target-op651-prefix-crossover-v3.7-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op651-op652-matched-predecessor-crossover-v3.7-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-local-history-order-crossover-v3.7-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-history-window-relocation-v3.7-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-head-pitch-window-v3.7-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-crossover-v3.7-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-prestart-1752-capture-v3.8-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-poststart-1752-capture-v3.9-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-observer-ab-1752-capture-v3.16-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-descriptor-ownership-1752-capture-v3.17-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-capture-v3.18-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-compact-caps-v3.18-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-v3.18-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-v3.18-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control",
                                                         "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-descriptors-v3.18-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-strict-idle-rx-reset-descriptors-v3.18-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-observer-ab-1752-v3.19-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-pointer-capture-ab-1752-v3.20-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control",
                                                        "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-base-shift32-control",
                                                       "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control"),
                        required=True)
    parser.add_argument("--require-current-capability-mode",
                        choices=("spool", "baseline", "gdma-eof-probe", "gdma-eof-long-chain", "gdma-eof-progress", "gdma-eof-cycle-cost", "gdma-eof-memory-domain", "gdma-eof-geometry-1052", "gdma-eof-geometry-1052-raw", "gdma-eof-geometry-1052-cut32", "gdma-eof-geometry-1052-cutsweep", "gdma-eof-geometry-1052-burst-sweep", "gdma-eof-geometry-1052-phase-sweep", "gdma-eof-geometry-1052-source-phase-sweep", "gdma-eof-geometry-1052-fixed-offset-cut-sweep", "gdma-eof-geometry-1052-boundary-microcut-sweep", "gdma-eof-geometry-1052-source-tail-discriminator", "gdma-eof-geometry-1052-tail-continuation", "gdma-eof-geometry-1052-tail-dose-sweep", "gdma-eof-geometry-1052-tail-prefill-crossover", "gdma-eof-geometry-1052-tail-prefill-controls", "gdma-eof-geometry-1052-cache-residency", "gdma-eof-geometry-1052-idf-cache-split", "gdma-eof-geometry-1052-idf-cache-split-tail-control", "gdma-eof-geometry-1052-shared-gap-control", "copybench", "copybench-gdma-diag",
                                 "copybench-gdma-raw-status", "copybench-gdma-freeze-frame",
                                 "copybench-gdma-aligned-psram", "copybench-gdma-freeze-frame-rx-null",
                                 *COPYBENCH_INFO_PROFILES.keys()),
                        help="read-only verify this firmware profile and radio-off state before app-only write")
    parser.add_argument("--preflight-only", action="store_true",
                        help="verify the current radio-off app without resetting, flashing, or sending RF commands")
    parser.add_argument("--output", required=True)
    parser.add_argument("--private-log-dir", default="C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/spool-run-20261130/esptool")
    return parser.parse_args()


if __name__ == "__main__":
    try:
        result = run(parse_args())
        print(json.dumps(result, indent=2))
    except Exception as error:
        print(f"FAIL: {error}", file=sys.stderr)
        raise SystemExit(1)

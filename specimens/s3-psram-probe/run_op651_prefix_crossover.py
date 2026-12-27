#!/usr/bin/env python3
"""Run one radio-off operation-651 prefix crossover cell on an enrolled S3."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
FLASH_TOOLS = ROOT / "specimens" / "s3-spool" / "tools"
sys.path.insert(0, str(FLASH_TOOLS))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import flash_s3_app as flash  # noqa: E402

import run_copy_benchmark as copybench  # noqa: E402
from op651_prefix_crossover import (  # noqa: E402
    BASELINE_OPERATION_COUNT,
    FIXED_TARGET_ADDRESS,
    PREFIX_OPERATION_COUNT,
    expected_host_go_command,
    layout_for_base,
    validate_cell,
    validate_host_ack_event,
    validate_layout_event,
    validate_prefix_baseline_trial,
    validate_prefix_setup,
    verify_prefix_trial,
)


PROFILE = (
    "s3-quad-psram-copybench-4.23.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-stride-rotation-"
    "op651-prefix-crossover-ack-polling-v3.7-control"
)
CAPS_TOKEN = "COPYBENCH_V4230_OP651_PREFIX_CROSSOVER_ACK_POLLING_V37_CONTROL"
FIXED_TARGET_PROFILE = (
    "s3-quad-psram-copybench-4.24.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op652-"
    "target-op651-prefix-crossover-v3.7-control"
)
FIXED_TARGET_CAPS_TOKEN = "COPYBENCH_V4240_OP651_FIXED_TARGET_CROSSOVER_V37_CONTROL"
MATCHED_PREDECESSOR_PROFILE = (
    "s3-quad-psram-copybench-4.25.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-post-canary-destination-rotate3-runtime-fixed-op651-op652-"
    "matched-predecessor-crossover-v3.7-control"
)
MATCHED_PREDECESSOR_CAPS_TOKEN = "COPYBENCH_V4250_OP651_MATCHED_PREDECESSOR_CROSSOVER_V37_CONTROL"
LOCAL_HISTORY_ORDER_PROFILE = (
    "s3-quad-psram-copybench-4.26.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-local-history-order-crossover-v3.7-control"
)
LOCAL_HISTORY_ORDER_CAPS_TOKEN = "COPYBENCH_V4260_OP651_LOCAL_HISTORY_ORDER_CROSSOVER_V37_CONTROL"
HISTORY_WINDOW_RELOCATION_PROFILE = (
    "s3-quad-psram-copybench-4.27.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-history-window-relocation-v3.7-control"
)
HISTORY_WINDOW_RELOCATION_CAPS_TOKEN = "COPYBENCH_V4270_OP651_HISTORY_WINDOW_RELOCATION_V37_CONTROL"
HEAD_PITCH_WINDOW_PROFILE = (
    "s3-quad-psram-copybench-4.28.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-head-pitch-window-v3.7-control"
)
HEAD_PITCH_WINDOW_CAPS_TOKEN = "COPYBENCH_V4280_OP651_HEAD_PITCH_WINDOW_V37_CONTROL"
RUNTIME_HISTORY_WINDOW_CROSSOVER_PROFILE = (
    "s3-quad-psram-copybench-4.29.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-crossover-v3.7-control"
)
RUNTIME_HISTORY_WINDOW_CROSSOVER_CAPS_TOKEN = (
    "COPYBENCH_V4290_OP651_RUNTIME_HISTORY_WINDOW_CROSSOVER_V37_CONTROL"
)
RUNTIME_HISTORY_WINDOW_PRESTART_1752_PROFILE = (
    "s3-quad-psram-copybench-4.30.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-prestart-1752-capture-v3.8-control"
)
RUNTIME_HISTORY_WINDOW_PRESTART_1752_CAPS_TOKEN = (
    "COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL"
)
RUNTIME_HISTORY_WINDOW_POSTSTART_1752_PROFILE = (
    "s3-quad-psram-copybench-4.31.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-poststart-1752-capture-v3.9-control"
)
RUNTIME_HISTORY_WINDOW_POSTSTART_1752_CAPS_TOKEN = (
    "COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL"
)
RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_PROFILE = (
    "s3-quad-psram-copybench-4.32.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control"
)
RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_CAPS_TOKEN = (
    "COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL"
)
RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_PROFILE = (
    "s3-quad-psram-copybench-4.33.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control"
)
RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_CAPS_TOKEN = (
    "COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL"
)
RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_PROFILE = (
    "s3-quad-psram-copybench-4.34.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control"
)
RUNTIME_HISTORY_WINDOW_TX_UNLOCK_FIXED_TARGET_ADDRESS = 0x3C0EE4FC
RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_CAPS_TOKEN = (
    "COPYBENCH_V4340_OP651_RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_V312_CONTROL"
)
RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_PROFILE = (
    "s3-quad-psram-copybench-4.35.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control"
)
RUNTIME_HISTORY_WINDOW_TX_RETURN_FIXED_TARGET_ADDRESS = 0x3C0EE4FC
RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_CAPS_TOKEN = (
    "COPYBENCH_V4350_OP651_RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_V313_CONTROL"
)
RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_PROFILE = (
    "s3-quad-psram-copybench-4.36.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-return-rx-fifo-1752-capture-v3.14-control"
)
RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_FIXED_TARGET_ADDRESS = 0x3C0EE4FC
RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_CAPS_TOKEN = (
    "COPYBENCH_V4360_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_V314_CONTROL"
)
RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_PROFILE = (
    "s3-quad-psram-copybench-4.37.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control"
)
RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS = 0x3C0EE4FC
RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_CAPS_TOKEN = (
    "COPYBENCH_V4370_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_V315_CONTROL"
)
RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_PROFILE = (
    "s3-quad-psram-copybench-4.38.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-observer-ab-1752-capture-v3.16-control"
)
RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_CAPS_TOKEN = (
    "COPYBENCH_V4380_OP651_RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_V316_CONTROL"
)
RUNTIME_HISTORY_WINDOW_DESCRIPTOR_OWNERSHIP_1752_PROFILE = (
    "s3-quad-psram-copybench-4.39.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-descriptor-ownership-1752-capture-v3.17-control"
)
RUNTIME_HISTORY_WINDOW_DESCRIPTOR_OWNERSHIP_1752_CAPS_TOKEN = (
    "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_PROFILE = (
    "s3-quad-psram-copybench-4.40.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-capture-v3.18-control"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_CAPS_TOKEN = (
    "COPYBENCH_V4400_GDMA_STATE_REGISTERS_1752_V318_CONTROL"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_PROFILE = (
    "s3-quad-psram-copybench-4.40.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-compact-caps-v3.18-control"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_TOKEN = (
    "COPYBENCH_V4401_GDMA_STATE_REGISTERS_1752_V318_COMPACT_CAPS"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_PROFILE = (
    "s3-quad-psram-copybench-4.40.2-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-v3.18-control"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CAPS_TOKEN = (
    "COPYBENCH_V4402_GDMA_STATE_REGISTERS_1752_POST_RESULT_V318_CONTROL"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_PROFILE = (
    "s3-quad-psram-copybench-4.40.3-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-"
    "post-result-ceil-delay-v3.18-control"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_CAPS_TOKEN = (
    "COPYBENCH_V4403_GDMA_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_V318_CONTROL"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_PROFILE = (
    "s3-quad-psram-copybench-4.40.4-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-"
    "post-result-ceil-delay-state-only-v3.18-control"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_CAPS_TOKEN = (
    "COPYBENCH_V4404_GDMA_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_V318_CONTROL"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS_PROFILE = (
    "s3-quad-psram-copybench-4.41.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-"
    "post-result-ceil-delay-descriptors-v3.18-control"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS_CAPS_TOKEN = (
    "COPYBENCH_V4410_GDMA_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS_V318_CONTROL"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_PROFILE = (
    "s3-quad-psram-copybench-4.42.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-"
    "post-result-strict-idle-rx-reset-descriptors-v3.18-control"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_CAPS_TOKEN = (
    "COPYBENCH_V4420_GDMA_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_DESCRIPTORS_V318_CONTROL"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS_PROFILE = (
    "s3-quad-psram-copybench-4.43.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-"
    "post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS_CAPS_TOKEN = (
    "COPYBENCH_V4430_GDMA_INTERRUPT_STATUS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_DESCRIPTORS_V318_CONTROL"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_OBSERVER_AB_PROFILE = (
    "s3-quad-psram-copybench-4.44.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-observer-ab-1752-v3.19-control"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_OBSERVER_AB_CAPS_TOKEN = (
    "COPYBENCH_V4440_RX_DONE_OBSERVER_AB_1752_V319_CONTROL"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_POINTER_CAPTURE_AB_PROFILE = (
    "s3-quad-psram-copybench-4.45.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-rx-done-pointer-capture-ab-1752-v3.20-control"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_POINTER_CAPTURE_AB_CAPS_TOKEN = (
    "COPYBENCH_V4450_RX_DONE_POINTER_CAPTURE_AB_1752_V320_CONTROL"
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_WORDS = frozenset({
    "CAPS",
    "SAFEINFO",
    RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_TOKEN,
    RUNTIME_HISTORY_WINDOW_DESCRIPTOR_OWNERSHIP_1752_CAPS_TOKEN,
    "DSTMAP_OP651",
    "OP651BIAS",
    "OP651HISTORY",
    "OP651TXPREUNLOCK",
    "FRAMEGAP8SRC1P653",
    "OP651ACKPOLL5S",
    "OP651TARGET652",
    "OP651MATCHED",
})
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CAPS_WORDS = (
    RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_WORDS
    - {RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_TOKEN}
    | {RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CAPS_TOKEN}
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_CAPS_WORDS = (
    RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_WORDS
    - {RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_TOKEN}
    | {RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_CAPS_TOKEN}
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_CAPS_WORDS = (
    RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_WORDS
    - {RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_TOKEN}
    | {RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_CAPS_TOKEN}
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS_CAPS_WORDS = (
    RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_WORDS
    - {RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_TOKEN}
    | {RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS_CAPS_TOKEN}
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_CAPS_WORDS = (
    RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS_CAPS_WORDS
    - {RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS_CAPS_TOKEN}
    | {RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_CAPS_TOKEN}
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS_CAPS_WORDS = (
    RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_CAPS_WORDS
    - {RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_CAPS_TOKEN}
    | {RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS_CAPS_TOKEN}
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_OBSERVER_AB_CAPS_WORDS = (
    RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS_CAPS_WORDS
    | {RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_OBSERVER_AB_CAPS_TOKEN, "RXDONEOBS"}
)
RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_POINTER_CAPTURE_AB_CAPS_WORDS = (
    RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_OBSERVER_AB_CAPS_WORDS
    | {RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_POINTER_CAPTURE_AB_CAPS_TOKEN, "RXDONEPTR"}
)
POST_RESULT_GDMA_SNAPSHOT_REQUESTS_MS = (0, 10, 100, 1000)


def runtime_history_tx_pre_unlock_enabled(args: argparse.Namespace) -> bool:
    return bool(
        getattr(args, "runtime_history_window_tx_pre_unlock_rx_fifo_1752_crossover", False) or
        getattr(args, "runtime_history_window_tx_pre_unlock_observer_ab_1752_crossover", False) or
        getattr(args, "runtime_history_window_descriptor_ownership_1752_crossover", False) or
        getattr(args, "runtime_history_window_state_registers_1752_crossover", False) or
        getattr(args, "runtime_history_window_state_registers_1752_compact_caps_crossover", False) or
        getattr(args, "runtime_history_window_state_registers_1752_post_result_crossover", False)
        or getattr(args, "runtime_history_window_state_registers_1752_post_result_ceil_delay_crossover", False)
        or getattr(args, "runtime_history_window_state_registers_1752_post_result_state_only_crossover", False)
        or getattr(args, "runtime_history_window_state_registers_1752_post_result_descriptors_crossover", False)
        or getattr(args, "runtime_history_window_state_registers_1752_post_result_strict_idle_rx_reset_crossover", False)
        or getattr(args, "runtime_history_window_state_registers_1752_post_result_interrupt_status_crossover", False)
        or runtime_history_state_registers_post_result_rx_done_observer_ab(args)
    )


def validate_compact_v4401_capabilities(caps: str, caps_token: str) -> None:
    """Validate the deliberately abbreviated v4.40.1 radio-off CAPS contract."""
    words = frozenset(caps.split())
    if caps_token != RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_TOKEN:
        raise ValueError("v4.40.1 compact CAPS token does not match the selected firmware profile")
    if words != RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_WORDS:
        missing = sorted(RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_WORDS - words)
        unexpected = sorted(words - RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_WORDS)
        raise ValueError(
            "v4.40.1 compact CAPS words differ from the registered radio-off workload "
            f"(missing={missing}, unexpected={unexpected})"
        )


def validate_v4402_post_result_capabilities(caps: str, caps_token: str) -> None:
    """Require the exact compact v4.40.2 post-result snapshot CAPS contract."""
    words = frozenset(caps.split())
    if caps_token != RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CAPS_TOKEN:
        raise ValueError("v4.40.2 post-result CAPS token does not match the selected firmware profile")
    if words != RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CAPS_WORDS:
        missing = sorted(RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CAPS_WORDS - words)
        unexpected = sorted(words - RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CAPS_WORDS)
        raise ValueError(
            "v4.40.2 post-result CAPS words differ from the registered radio-off workload "
            f"(missing={missing}, unexpected={unexpected})"
        )


def validate_v4403_post_result_capabilities(caps: str, caps_token: str) -> None:
    """Require exact v4.40.3 compact CAPS identity for deadline-safe samples."""
    words = frozenset(caps.split())
    if caps_token != RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_CAPS_TOKEN:
        raise ValueError("v4.40.3 post-result CAPS token does not match the selected firmware profile")
    if words != RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_CAPS_WORDS:
        missing = sorted(RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_CAPS_WORDS - words)
        unexpected = sorted(words - RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_CAPS_WORDS)
        raise ValueError(
            "v4.40.3 post-result CAPS words differ from the registered radio-off workload "
            f"(missing={missing}, unexpected={unexpected})"
        )


def validate_v4404_post_result_state_only_capabilities(caps: str, caps_token: str) -> None:
    """Require the exact v4.40.4 compact state-only post-result CAPS contract."""
    words = frozenset(caps.split())
    if caps_token != RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_CAPS_TOKEN:
        raise ValueError("v4.40.4 state-only CAPS token does not match the selected firmware profile")
    if words != RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_CAPS_WORDS:
        missing = sorted(RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_CAPS_WORDS - words)
        unexpected = sorted(words - RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_CAPS_WORDS)
        raise ValueError(
            "v4.40.4 state-only CAPS words differ from the registered radio-off workload "
            f"(missing={missing}, unexpected={unexpected})"
        )


def validate_v4410_post_result_descriptor_capabilities(caps: str, caps_token: str) -> None:
    """Require the exact v4.41.0 delayed-descriptor CAPS contract."""
    words = frozenset(caps.split())
    expected_token = RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS_CAPS_TOKEN
    expected_words = RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS_CAPS_WORDS
    if caps_token != expected_token:
        raise ValueError("v4.41.0 delayed-descriptor CAPS token does not match the selected firmware profile")
    if words != expected_words:
        missing = sorted(expected_words - words)
        unexpected = sorted(words - expected_words)
        raise ValueError(
            "v4.41.0 delayed-descriptor CAPS words differ from the registered radio-off workload "
            f"(missing={missing}, unexpected={unexpected})"
        )


def validate_v4420_post_result_strict_idle_reset_capabilities(caps: str, caps_token: str) -> None:
    """Require the exact v4.42.0 strict-idle RX-reset CAPS contract."""
    words = frozenset(caps.split())
    expected_token = RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_CAPS_TOKEN
    expected_words = RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_CAPS_WORDS
    if caps_token != expected_token:
        raise ValueError("v4.42.0 strict-idle-reset CAPS token does not match the selected firmware profile")
    if words != expected_words:
        missing = sorted(expected_words - words)
        unexpected = sorted(words - expected_words)
        raise ValueError(
            "v4.42.0 strict-idle-reset CAPS words differ from the registered radio-off workload "
            f"(missing={missing}, unexpected={unexpected})"
        )


def validate_v4430_post_result_interrupt_status_capabilities(caps: str, caps_token: str) -> None:
    """Require the exact v4.43.0 post-result interrupt-status CAPS contract."""
    words = frozenset(caps.split())
    expected_token = RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS_CAPS_TOKEN
    expected_words = RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS_CAPS_WORDS
    if caps_token != expected_token:
        raise ValueError("v4.43.0 interrupt-status CAPS token does not match the selected firmware profile")
    if words != expected_words:
        missing = sorted(expected_words - words)
        unexpected = sorted(words - expected_words)
        raise ValueError(
            "v4.43.0 interrupt-status CAPS words differ from the registered radio-off workload "
            f"(missing={missing}, unexpected={unexpected})"
        )


def validate_v4440_rx_done_observer_capabilities(caps: str, caps_token: str) -> None:
    """Require the exact v4.44 RX_DONE observer CAPS contract."""
    words = frozenset(caps.split())
    expected_token = RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_OBSERVER_AB_CAPS_TOKEN
    expected_words = RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_OBSERVER_AB_CAPS_WORDS
    if caps_token != expected_token:
        raise ValueError("v4.44.0 RX_DONE observer CAPS token does not match the selected firmware profile")
    if words != expected_words:
        missing = sorted(expected_words - words)
        unexpected = sorted(words - expected_words)
        raise ValueError(
            "v4.44.0 RX_DONE observer CAPS words differ from the registered radio-off workload "
            f"(missing={missing}, unexpected={unexpected})"
        )


def validate_v4450_rx_done_pointer_capture_capabilities(caps: str, caps_token: str) -> None:
    """Require the exact v4.45 RX_DONE pointer-capture CAPS contract."""
    words = frozenset(caps.split())
    expected_token = RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_POINTER_CAPTURE_AB_CAPS_TOKEN
    expected_words = RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_POINTER_CAPTURE_AB_CAPS_WORDS
    if caps_token != expected_token:
        raise ValueError("v4.45.0 RX_DONE pointer-capture CAPS token does not match the selected firmware profile")
    if words != expected_words:
        missing = sorted(expected_words - words)
        unexpected = sorted(words - expected_words)
        raise ValueError(
            "v4.45.0 RX_DONE pointer-capture CAPS words differ from the registered radio-off workload "
            f"(missing={missing}, unexpected={unexpected})"
        )


def runtime_history_state_registers_post_result(args: argparse.Namespace) -> bool:
    return bool(
        getattr(args, "runtime_history_window_state_registers_1752_post_result_crossover", False)
        or getattr(args, "runtime_history_window_state_registers_1752_post_result_ceil_delay_crossover", False)
        or getattr(args, "runtime_history_window_state_registers_1752_post_result_state_only_crossover", False)
        or getattr(args, "runtime_history_window_state_registers_1752_post_result_descriptors_crossover", False)
        or getattr(args, "runtime_history_window_state_registers_1752_post_result_strict_idle_rx_reset_crossover", False)
        or getattr(args, "runtime_history_window_state_registers_1752_post_result_interrupt_status_crossover", False)
        or runtime_history_state_registers_post_result_rx_done_observer_ab(args)
    )


def runtime_history_state_registers_post_result_ceil_delay(args: argparse.Namespace) -> bool:
    return bool(
        getattr(args, "runtime_history_window_state_registers_1752_post_result_ceil_delay_crossover", False)
        or getattr(args, "runtime_history_window_state_registers_1752_post_result_state_only_crossover", False)
        or getattr(args, "runtime_history_window_state_registers_1752_post_result_descriptors_crossover", False)
        or getattr(args, "runtime_history_window_state_registers_1752_post_result_strict_idle_rx_reset_crossover", False)
        or getattr(args, "runtime_history_window_state_registers_1752_post_result_interrupt_status_crossover", False)
        or runtime_history_state_registers_post_result_rx_done_observer_ab(args)
    )


def runtime_history_state_registers_post_result_state_only(args: argparse.Namespace) -> bool:
    return bool(getattr(args, "runtime_history_window_state_registers_1752_post_result_state_only_crossover", False))


def runtime_history_state_registers_post_result_descriptors(args: argparse.Namespace) -> bool:
    return bool(
        getattr(args, "runtime_history_window_state_registers_1752_post_result_descriptors_crossover", False)
        or getattr(args, "runtime_history_window_state_registers_1752_post_result_strict_idle_rx_reset_crossover", False)
        or getattr(args, "runtime_history_window_state_registers_1752_post_result_interrupt_status_crossover", False)
    )


def runtime_history_state_registers_post_result_strict_idle_rx_reset(args: argparse.Namespace) -> bool:
    return bool(getattr(
        args, "runtime_history_window_state_registers_1752_post_result_strict_idle_rx_reset_crossover", False
    ) or runtime_history_state_registers_post_result_interrupt_status(args))


def runtime_history_state_registers_post_result_interrupt_status(args: argparse.Namespace) -> bool:
    return bool(getattr(
        args, "runtime_history_window_state_registers_1752_post_result_interrupt_status_crossover", False
    ) or runtime_history_state_registers_post_result_rx_done_observer_ab(args))


def runtime_history_state_registers_post_result_rx_done_observer_ab(args: argparse.Namespace) -> bool:
    return bool(getattr(
        args, "runtime_history_window_state_registers_1752_post_result_rx_done_observer_ab_crossover", False
    ) or runtime_history_state_registers_post_result_rx_done_pointer_capture_ab(args))


def runtime_history_state_registers_post_result_rx_done_pointer_capture_ab(args: argparse.Namespace) -> bool:
    return bool(getattr(
        args, "runtime_history_window_state_registers_1752_post_result_rx_done_pointer_capture_ab_crossover", False
    ))


def runtime_history_state_registers_configured(args: argparse.Namespace) -> bool:
    return bool(
        getattr(args, "runtime_history_window_state_registers_1752_crossover", False) or
        getattr(args, "runtime_history_window_state_registers_1752_compact_caps_crossover", False) or
        runtime_history_state_registers_post_result(args)
    )


def tx_pre_unlock_observer_configured(args: argparse.Namespace) -> bool:
    return bool(
        getattr(args, "runtime_history_window_tx_pre_unlock_observer_ab_1752_crossover", False) or
        getattr(args, "runtime_history_window_descriptor_ownership_1752_crossover", False) or
        runtime_history_state_registers_configured(args)
    )


def selected_profile(args: argparse.Namespace) -> tuple[str, str, bool]:
    address = getattr(args, "fixed_target_address", None)
    fixed_target = address is not None
    matched_predecessor = getattr(args, "matched_predecessor", False)
    history_order = getattr(args, "local_history_order", None)
    history_window = getattr(args, "history_window", None)
    runtime_history_window = getattr(args, "runtime_history_window_crossover", False)
    runtime_history_prestart_1752 = getattr(args, "runtime_history_window_prestart_1752_crossover", False)
    runtime_history_pretx_rx_fifo_1752 = getattr(args, "runtime_history_window_pretx_rx_fifo_1752_crossover", False)
    runtime_history_tx_start_rx_fifo_1752 = getattr(
        args, "runtime_history_window_tx_start_rx_fifo_1752_crossover", False
    )
    runtime_history_tx_unlock_rx_fifo_1752 = getattr(
        args, "runtime_history_window_tx_unlock_rx_fifo_1752_crossover", False
    )
    runtime_history_tx_return_rx_fifo_1752 = getattr(
        args, "runtime_history_window_tx_return_rx_fifo_1752_crossover", False
    )
    runtime_history_tx_pre_return_rx_fifo_1752 = getattr(
        args, "runtime_history_window_tx_pre_return_rx_fifo_1752_crossover", False
    )
    runtime_history_tx_pre_unlock_observer_ab_1752 = getattr(
        args, "runtime_history_window_tx_pre_unlock_observer_ab_1752_crossover", False
    )
    runtime_history_state_registers_post_result_1752 = runtime_history_state_registers_post_result(args)
    runtime_history_state_registers_post_result_ceil_delay_1752 = runtime_history_state_registers_post_result_ceil_delay(args)
    runtime_history_state_registers_post_result_state_only_1752 = runtime_history_state_registers_post_result_state_only(args)
    runtime_history_state_registers_post_result_descriptors_1752 = runtime_history_state_registers_post_result_descriptors(args)
    runtime_history_state_registers_post_result_strict_idle_rx_reset_1752 = (
        runtime_history_state_registers_post_result_strict_idle_rx_reset(args)
    )
    runtime_history_state_registers_post_result_interrupt_status_1752 = (
        runtime_history_state_registers_post_result_interrupt_status(args)
    )
    runtime_history_state_registers_post_result_rx_done_observer_ab_1752 = (
        runtime_history_state_registers_post_result_rx_done_observer_ab(args)
    )
    runtime_history_state_registers_post_result_rx_done_pointer_capture_ab_1752 = (
        runtime_history_state_registers_post_result_rx_done_pointer_capture_ab(args)
    )
    if (runtime_history_state_registers_post_result_rx_done_pointer_capture_ab_1752 and
            getattr(args, "runtime_history_window_state_registers_1752_post_result_rx_done_observer_ab_crossover", False)):
        raise ValueError("select only the v4.45 pointer-capture profile; it already includes the v4.44 observer")
    if (getattr(args, "rx_done_pointer_capture", None) is not None and
            not runtime_history_state_registers_post_result_rx_done_pointer_capture_ab_1752):
        raise ValueError("--rx-done-pointer-capture requires the v4.45 pointer-capture profile")
    if (runtime_history_state_registers_post_result_rx_done_pointer_capture_ab_1752 and
            getattr(args, "rx_done_pointer_capture", None) not in {"enabled", "disabled"}):
        raise ValueError("v4.45 pointer-capture A/B requires --rx-done-pointer-capture enabled|disabled")
    runtime_history_state_registers_1752 = runtime_history_state_registers_configured(args)
    runtime_history_state_registers_compact_caps_1752 = getattr(
        args, "runtime_history_window_state_registers_1752_compact_caps_crossover", False
    )
    if (getattr(args, "runtime_history_window_state_registers_1752_crossover", False)
            and runtime_history_state_registers_compact_caps_1752):
        raise ValueError("select only one v4.40 state-register CAPS profile")
    if (runtime_history_state_registers_post_result_1752 and
            (getattr(args, "runtime_history_window_state_registers_1752_crossover", False) or
             runtime_history_state_registers_compact_caps_1752)):
        raise ValueError("select only one v4.40 state-register CAPS profile")
    if (getattr(args, "runtime_history_window_state_registers_1752_post_result_crossover", False)
            and runtime_history_state_registers_post_result_ceil_delay_1752):
        raise ValueError("select either the v4.40.2 or v4.40.3 post-result profile")
    if (runtime_history_state_registers_post_result_state_only_1752 and
            getattr(args, "runtime_history_window_state_registers_1752_post_result_ceil_delay_crossover", False)):
        raise ValueError("select either the v4.40.3 full-snapshot or v4.40.4 state-only profile")
    if runtime_history_state_registers_post_result_descriptors_1752 and (
            runtime_history_state_registers_post_result_state_only_1752 or
            getattr(args, "runtime_history_window_state_registers_1752_post_result_crossover", False) or
            getattr(args, "runtime_history_window_state_registers_1752_post_result_ceil_delay_crossover", False)):
        raise ValueError("select only the v4.41.0 delayed-descriptor post-result profile")
    if runtime_history_state_registers_post_result_interrupt_status_1752 and (
            getattr(args, "runtime_history_window_state_registers_1752_post_result_strict_idle_rx_reset_crossover", False) or
            getattr(args, "runtime_history_window_state_registers_1752_post_result_descriptors_crossover", False) or
            runtime_history_state_registers_post_result_state_only_1752 or
            getattr(args, "runtime_history_window_state_registers_1752_post_result_crossover", False) or
            getattr(args, "runtime_history_window_state_registers_1752_post_result_ceil_delay_crossover", False)):
        raise ValueError("select only the v4.43.0 interrupt-status post-result profile")
    if (runtime_history_state_registers_post_result_rx_done_observer_ab_1752 and
            (getattr(args, "runtime_history_window_state_registers_1752_post_result_interrupt_status_crossover", False) or
             getattr(args, "runtime_history_window_state_registers_1752_post_result_strict_idle_rx_reset_crossover", False) or
             getattr(args, "runtime_history_window_state_registers_1752_post_result_descriptors_crossover", False) or
             runtime_history_state_registers_post_result_state_only_1752 or
             getattr(args, "runtime_history_window_state_registers_1752_post_result_crossover", False) or
             getattr(args, "runtime_history_window_state_registers_1752_post_result_ceil_delay_crossover", False))):
        raise ValueError("select only the v4.44.0 RX_DONE observer A/B post-result profile")
    if runtime_history_state_registers_post_result_strict_idle_rx_reset_1752 and (
            getattr(args, "runtime_history_window_state_registers_1752_post_result_crossover", False) or
            getattr(args, "runtime_history_window_state_registers_1752_post_result_ceil_delay_crossover", False) or
            getattr(args, "runtime_history_window_state_registers_1752_post_result_state_only_crossover", False) or
            getattr(args, "runtime_history_window_state_registers_1752_post_result_descriptors_crossover", False)):
        raise ValueError("select only the v4.42.0 strict-idle RX-reset post-result profile")
    runtime_history_descriptor_ownership_1752 = getattr(
        args, "runtime_history_window_descriptor_ownership_1752_crossover", False
    ) or runtime_history_state_registers_1752
    runtime_history_tx_pre_unlock_rx_fifo_1752 = runtime_history_tx_pre_unlock_enabled(args)
    runtime_history_tx_pre_return_rx_fifo_1752 = (
        runtime_history_tx_pre_return_rx_fifo_1752 or runtime_history_tx_pre_unlock_rx_fifo_1752
    )
    # Selection is mutually exclusive: v4.32's inherited v4.31 instrumentation
    # is represented in receipts, but must not make the v4.31 profile look selected.
    runtime_history_poststart_1752 = getattr(args, "runtime_history_window_poststart_1752_crossover", False)
    if history_order is not None and history_window is not None:
        raise ValueError("select either a v4.26 order or a v4.27 history window")
    if runtime_history_state_registers_1752:
        if getattr(args, "tx_pre_unlock_observer", None) != "disabled":
            raise ValueError("v4.40 state-register capture requires --tx-pre-unlock-observer disabled")
        if (runtime_history_tx_pre_unlock_observer_ab_1752 or
                getattr(args, "runtime_history_window_tx_pre_unlock_rx_fifo_1752_crossover", False) or
                runtime_history_window or runtime_history_prestart_1752 or runtime_history_poststart_1752 or
                runtime_history_pretx_rx_fifo_1752 or runtime_history_tx_start_rx_fifo_1752 or
                runtime_history_tx_unlock_rx_fifo_1752 or runtime_history_tx_return_rx_fifo_1752 or
                getattr(args, "runtime_history_window_tx_pre_return_rx_fifo_1752_crossover", False) or
                matched_predecessor or history_order is not None):
            raise ValueError("v4.40 state-register capture is distinct from prior crossover modes")
        if history_window not in {"head", "early", "late"}:
            raise ValueError("v4.40 state-register capture requires head, early, or late selection")
        if address != RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS:
            raise ValueError(
                "v4.40 state-register capture requires its registered operation-652 target "
                f"0x{RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS:08x}"
            )
        if runtime_history_state_registers_post_result_rx_done_pointer_capture_ab_1752 and getattr(
                args, "rx_done_observer", None) != "enabled":
            raise ValueError("v4.45 RX_DONE pointer capture requires --rx-done-observer enabled")
        if (runtime_history_state_registers_post_result_rx_done_observer_ab_1752 and
                not runtime_history_state_registers_post_result_rx_done_pointer_capture_ab_1752 and
                getattr(args, "rx_done_observer", None) not in {"enabled", "disabled"}):
            raise ValueError("v4.44 RX_DONE observer A/B requires --rx-done-observer enabled|disabled")
        return (
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_POINTER_CAPTURE_AB_PROFILE
            if runtime_history_state_registers_post_result_rx_done_pointer_capture_ab_1752 else
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_OBSERVER_AB_PROFILE
            if runtime_history_state_registers_post_result_rx_done_observer_ab_1752 else
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS_PROFILE
            if runtime_history_state_registers_post_result_interrupt_status_1752 else
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_PROFILE
            if runtime_history_state_registers_post_result_strict_idle_rx_reset_1752 else
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS_PROFILE
            if runtime_history_state_registers_post_result_descriptors_1752 else
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_PROFILE
            if runtime_history_state_registers_post_result_state_only_1752 else
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_PROFILE
            if runtime_history_state_registers_post_result_ceil_delay_1752 else
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_PROFILE
            if runtime_history_state_registers_post_result_1752 else
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_PROFILE
            if runtime_history_state_registers_compact_caps_1752
            else RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_PROFILE,
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_POINTER_CAPTURE_AB_CAPS_TOKEN
            if runtime_history_state_registers_post_result_rx_done_pointer_capture_ab_1752 else
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_OBSERVER_AB_CAPS_TOKEN
            if runtime_history_state_registers_post_result_rx_done_observer_ab_1752 else
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_INTERRUPT_STATUS_CAPS_TOKEN
            if runtime_history_state_registers_post_result_interrupt_status_1752 else
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STRICT_IDLE_RX_RESET_CAPS_TOKEN
            if runtime_history_state_registers_post_result_strict_idle_rx_reset_1752 else
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_DESCRIPTORS_CAPS_TOKEN
            if runtime_history_state_registers_post_result_descriptors_1752 else
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_STATE_ONLY_CAPS_TOKEN
            if runtime_history_state_registers_post_result_state_only_1752 else
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CEIL_DELAY_CAPS_TOKEN
            if runtime_history_state_registers_post_result_ceil_delay_1752 else
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_CAPS_TOKEN
            if runtime_history_state_registers_post_result_1752 else
            RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_COMPACT_CAPS_TOKEN
            if runtime_history_state_registers_compact_caps_1752
            else RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_CAPS_TOKEN,
            True,
        )
    if runtime_history_descriptor_ownership_1752:
        if getattr(args, "tx_pre_unlock_observer", None) != "disabled":
            raise ValueError("v4.39 descriptor capture requires --tx-pre-unlock-observer disabled")
        if (runtime_history_tx_pre_unlock_observer_ab_1752 or
                getattr(args, "runtime_history_window_tx_pre_unlock_rx_fifo_1752_crossover", False) or
                runtime_history_window or runtime_history_prestart_1752 or runtime_history_poststart_1752 or
                runtime_history_pretx_rx_fifo_1752 or runtime_history_tx_start_rx_fifo_1752 or
                runtime_history_tx_unlock_rx_fifo_1752 or runtime_history_tx_return_rx_fifo_1752 or
                getattr(args, "runtime_history_window_tx_pre_return_rx_fifo_1752_crossover", False) or
                matched_predecessor or history_order is not None):
            raise ValueError("v4.39 descriptor ownership is distinct from prior crossover modes")
        if history_window not in {"head", "early", "late"}:
            raise ValueError("v4.39 descriptor ownership requires head, early, or late selection")
        if address != RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS:
            raise ValueError(
                "v4.39 descriptor ownership requires its registered operation-652 target "
                f"0x{RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS:08x}"
            )
        return (
            RUNTIME_HISTORY_WINDOW_DESCRIPTOR_OWNERSHIP_1752_PROFILE,
            RUNTIME_HISTORY_WINDOW_DESCRIPTOR_OWNERSHIP_1752_CAPS_TOKEN,
            True,
        )
    if runtime_history_tx_pre_unlock_observer_ab_1752:
        observer_state = getattr(args, "tx_pre_unlock_observer", None)
        if observer_state not in {"enabled", "disabled"}:
            raise ValueError("v4.38 observer A/B requires --tx-pre-unlock-observer enabled|disabled")
        if (getattr(args, "runtime_history_window_tx_pre_unlock_rx_fifo_1752_crossover", False) or
                runtime_history_window or runtime_history_prestart_1752 or runtime_history_poststart_1752 or
                runtime_history_pretx_rx_fifo_1752 or runtime_history_tx_start_rx_fifo_1752 or
                runtime_history_tx_unlock_rx_fifo_1752 or runtime_history_tx_return_rx_fifo_1752 or
                getattr(args, "runtime_history_window_tx_pre_return_rx_fifo_1752_crossover", False) or
                matched_predecessor or history_order is not None):
            raise ValueError("v4.38 observer A/B is distinct from prior crossover modes")
        if history_window not in {"head", "early", "late"}:
            raise ValueError("v4.38 observer A/B requires head, early, or late selection")
        if address != RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS:
            raise ValueError(
                "v4.38 observer A/B requires its registered operation-652 target "
                f"0x{RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS:08x}"
            )
        return (
            RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_PROFILE,
            RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_OBSERVER_AB_1752_CAPS_TOKEN,
            True,
        )
    if runtime_history_tx_pre_unlock_rx_fifo_1752:
        if (runtime_history_window or runtime_history_prestart_1752 or runtime_history_poststart_1752 or
                runtime_history_pretx_rx_fifo_1752 or runtime_history_tx_start_rx_fifo_1752 or
                runtime_history_tx_unlock_rx_fifo_1752 or runtime_history_tx_return_rx_fifo_1752 or
                getattr(args, "runtime_history_window_tx_pre_return_rx_fifo_1752_crossover", False) or
                matched_predecessor or history_order is not None):
            raise ValueError("v4.37 TX-pre-unlock RX FIFO control is distinct from prior crossover modes")
        if history_window not in {"head", "early", "late"}:
            raise ValueError("v4.37 TX-pre-unlock RX FIFO control requires head, early, or late selection")
        if address != RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS:
            raise ValueError(
                "v4.37 TX-pre-unlock RX FIFO control requires its registered operation-652 target "
                f"0x{RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS:08x}"
            )
        return RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_PROFILE, RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_RX_FIFO_1752_CAPS_TOKEN, True
    if runtime_history_tx_pre_return_rx_fifo_1752:
        if (runtime_history_window or runtime_history_prestart_1752 or runtime_history_poststart_1752 or
                runtime_history_pretx_rx_fifo_1752 or runtime_history_tx_start_rx_fifo_1752 or
                runtime_history_tx_unlock_rx_fifo_1752 or runtime_history_tx_return_rx_fifo_1752 or
                matched_predecessor or history_order is not None):
            raise ValueError("v4.36 TX-pre-return RX FIFO control is distinct from prior crossover modes")
        if history_window not in {"head", "early", "late"}:
            raise ValueError("v4.36 TX-pre-return RX FIFO control requires head, early, or late selection")
        if address != RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_FIXED_TARGET_ADDRESS:
            raise ValueError(
                "v4.36 TX-pre-return RX FIFO control requires its registered operation-652 target "
                f"0x{RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_FIXED_TARGET_ADDRESS:08x}"
            )
        return RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_PROFILE, RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_CAPS_TOKEN, True
    if runtime_history_tx_return_rx_fifo_1752:
        if (runtime_history_window or runtime_history_prestart_1752 or runtime_history_poststart_1752 or
                runtime_history_pretx_rx_fifo_1752 or runtime_history_tx_start_rx_fifo_1752 or
                runtime_history_tx_unlock_rx_fifo_1752 or matched_predecessor or history_order is not None):
            raise ValueError("v4.35 TX-return RX FIFO control is distinct from prior crossover modes")
        if history_window not in {"head", "early", "late"}:
            raise ValueError("v4.35 TX-return RX FIFO control requires head, early, or late selection")
        if address != RUNTIME_HISTORY_WINDOW_TX_RETURN_FIXED_TARGET_ADDRESS:
            raise ValueError(
                "v4.35 TX-return RX FIFO control requires its registered operation-652 target "
                f"0x{RUNTIME_HISTORY_WINDOW_TX_RETURN_FIXED_TARGET_ADDRESS:08x}"
            )
        return RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_PROFILE, RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_CAPS_TOKEN, True
    if runtime_history_tx_unlock_rx_fifo_1752:
        if (runtime_history_window or runtime_history_prestart_1752 or runtime_history_poststart_1752 or
                runtime_history_pretx_rx_fifo_1752 or runtime_history_tx_start_rx_fifo_1752 or
                matched_predecessor or history_order is not None):
            raise ValueError("v4.34 TX-unlock RX FIFO control is distinct from prior crossover modes")
        if history_window not in {"head", "early", "late"}:
            raise ValueError("v4.34 TX-unlock RX FIFO control requires head, early, or late selection")
        if address != RUNTIME_HISTORY_WINDOW_TX_UNLOCK_FIXED_TARGET_ADDRESS:
            raise ValueError(
                "v4.34 TX-unlock RX FIFO control requires its recalibrated operation-652 target "
                f"0x{RUNTIME_HISTORY_WINDOW_TX_UNLOCK_FIXED_TARGET_ADDRESS:08x}"
            )
        return RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_PROFILE, RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_CAPS_TOKEN, True
    if runtime_history_tx_start_rx_fifo_1752:
        if (runtime_history_window or runtime_history_prestart_1752 or runtime_history_poststart_1752 or
                runtime_history_pretx_rx_fifo_1752 or matched_predecessor or history_order is not None):
            raise ValueError("v4.33 TX-start RX FIFO control is distinct from prior crossover modes")
        if history_window not in {"head", "early", "late"}:
            raise ValueError("v4.33 TX-start RX FIFO control requires head, early, or late selection")
        if address != FIXED_TARGET_ADDRESS:
            raise ValueError("v4.33 TX-start RX FIFO control requires the fixed operation-652 target")
        return RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_PROFILE, RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_CAPS_TOKEN, True
    if runtime_history_pretx_rx_fifo_1752:
        if (runtime_history_window or runtime_history_prestart_1752 or runtime_history_poststart_1752 or
                matched_predecessor or history_order is not None):
            raise ValueError("v4.32 pre-TX RX FIFO sample control is distinct from prior crossover modes")
        if history_window not in {"head", "early", "late"}:
            raise ValueError("v4.32 pre-TX RX FIFO sample control requires head, early, or late selection")
        if address != FIXED_TARGET_ADDRESS:
            raise ValueError("v4.32 pre-TX RX FIFO sample control requires the fixed operation-652 target")
        return RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_PROFILE, RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_CAPS_TOKEN, True
    if runtime_history_poststart_1752:
        if runtime_history_window or runtime_history_prestart_1752 or matched_predecessor or history_order is not None:
            raise ValueError("v4.31 post-start snapshot control is distinct from prior crossover modes")
        if history_window not in {"head", "early", "late"}:
            raise ValueError("v4.31 post-start snapshot control requires head, early, or late selection")
        if address != FIXED_TARGET_ADDRESS:
            raise ValueError("v4.31 post-start snapshot control requires the fixed operation-652 target")
        return RUNTIME_HISTORY_WINDOW_POSTSTART_1752_PROFILE, RUNTIME_HISTORY_WINDOW_POSTSTART_1752_CAPS_TOKEN, True
    if runtime_history_prestart_1752:
        if runtime_history_window or matched_predecessor or history_order is not None:
            raise ValueError("v4.30 pre-start snapshot control is distinct from prior crossover modes")
        if history_window not in {"head", "early", "late"}:
            raise ValueError("v4.30 pre-start snapshot control requires head, early, or late selection")
        if address != FIXED_TARGET_ADDRESS:
            raise ValueError("v4.30 pre-start snapshot control requires the fixed operation-652 target")
        return RUNTIME_HISTORY_WINDOW_PRESTART_1752_PROFILE, RUNTIME_HISTORY_WINDOW_PRESTART_1752_CAPS_TOKEN, True
    if runtime_history_window:
        if matched_predecessor or history_order is not None:
            raise ValueError("v4.29 runtime history selection is distinct from prior crossover modes")
        if history_window not in {"head", "early", "late"}:
            raise ValueError("v4.29 runtime history control requires head, early, or late selection")
        if address != FIXED_TARGET_ADDRESS:
            raise ValueError("v4.29 runtime history control requires the fixed operation-652 target")
        return RUNTIME_HISTORY_WINDOW_CROSSOVER_PROFILE, RUNTIME_HISTORY_WINDOW_CROSSOVER_CAPS_TOKEN, True
    if history_window is not None:
        if matched_predecessor:
            raise ValueError("v4.27 history-window mode is distinct from matched-predecessor mode")
        if address != FIXED_TARGET_ADDRESS:
            raise ValueError("history-window mode requires the fixed operation-652 target")
        if history_window == "head":
            return HEAD_PITCH_WINDOW_PROFILE, HEAD_PITCH_WINDOW_CAPS_TOKEN, True
        return HISTORY_WINDOW_RELOCATION_PROFILE, HISTORY_WINDOW_RELOCATION_CAPS_TOKEN, True
    if history_order is not None:
        if matched_predecessor:
            raise ValueError("local history-order mode is distinct from matched-predecessor mode")
        if address != FIXED_TARGET_ADDRESS:
            raise ValueError("local history-order mode requires the fixed operation-652 target")
        return LOCAL_HISTORY_ORDER_PROFILE, LOCAL_HISTORY_ORDER_CAPS_TOKEN, True
    if matched_predecessor and not fixed_target:
        raise ValueError("matched-predecessor mode requires an explicit fixed operation-652 address")
    if fixed_target and address != FIXED_TARGET_ADDRESS:
        raise ValueError(
            f"only fixed operation-652 target 0x{FIXED_TARGET_ADDRESS:08x} is registered"
        )
    if matched_predecessor:
        return MATCHED_PREDECESSOR_PROFILE, MATCHED_PREDECESSOR_CAPS_TOKEN, True
    return (FIXED_TARGET_PROFILE, FIXED_TARGET_CAPS_TOKEN, True) if fixed_target else (
        PROFILE, CAPS_TOKEN, False
    )


def history_control_flags(args: argparse.Namespace) -> dict[str, bool]:
    """Keep the v4.27 relocation and v4.28 head controls distinct in receipts."""
    history_window = getattr(args, "history_window", None)
    runtime_history_pretx_rx_fifo_1752 = getattr(args, "runtime_history_window_pretx_rx_fifo_1752_crossover", False)
    runtime_history_tx_start_rx_fifo_1752 = getattr(
        args, "runtime_history_window_tx_start_rx_fifo_1752_crossover", False
    )
    runtime_history_tx_unlock_rx_fifo_1752 = getattr(
        args, "runtime_history_window_tx_unlock_rx_fifo_1752_crossover", False
    )
    runtime_history_tx_return_rx_fifo_1752 = getattr(
        args, "runtime_history_window_tx_return_rx_fifo_1752_crossover", False
    )
    runtime_history_tx_pre_return_rx_fifo_1752 = getattr(
        args, "runtime_history_window_tx_pre_return_rx_fifo_1752_crossover", False
    )
    runtime_history_tx_pre_unlock_observer_ab_1752 = getattr(
        args, "runtime_history_window_tx_pre_unlock_observer_ab_1752_crossover", False
    )
    runtime_history_descriptor_ownership_1752 = getattr(
        args, "runtime_history_window_descriptor_ownership_1752_crossover", False
    ) or runtime_history_state_registers_configured(args)
    runtime_history_tx_pre_unlock_rx_fifo_1752 = runtime_history_tx_pre_unlock_enabled(args)
    runtime_history_tx_pre_return_rx_fifo_1752 = (
        runtime_history_tx_pre_return_rx_fifo_1752 or runtime_history_tx_pre_unlock_rx_fifo_1752
    )
    runtime_history_tx_return_rx_fifo_1752 = (
        runtime_history_tx_return_rx_fifo_1752 or runtime_history_tx_pre_return_rx_fifo_1752
    )
    runtime_history_tx_unlock_rx_fifo_1752 = (
        runtime_history_tx_unlock_rx_fifo_1752 or runtime_history_tx_return_rx_fifo_1752
    )
    runtime_history_tx_start_rx_fifo_1752 = (
        runtime_history_tx_start_rx_fifo_1752 or runtime_history_tx_unlock_rx_fifo_1752
    )
    runtime_history_pretx_rx_fifo_1752 = (
        runtime_history_pretx_rx_fifo_1752 or runtime_history_tx_start_rx_fifo_1752
    )
    runtime_history_poststart_1752 = (
        getattr(args, "runtime_history_window_poststart_1752_crossover", False) or
        runtime_history_pretx_rx_fifo_1752
    )
    # v4.31 retains the pre-start snapshot and adds the post-start sample.
    runtime_history_prestart_1752 = (
        getattr(args, "runtime_history_window_prestart_1752_crossover", False) or
        runtime_history_poststart_1752 or runtime_history_pretx_rx_fifo_1752
    )
    runtime_history_window = (getattr(args, "runtime_history_window_crossover", False) or
                              runtime_history_prestart_1752 or runtime_history_poststart_1752 or
                              runtime_history_pretx_rx_fifo_1752)
    return {
        "history_window_relocation_control": not runtime_history_window and history_window in {"early", "late"},
        "head_pitch_window_control": not runtime_history_window and history_window == "head",
        "runtime_history_window_crossover_control": runtime_history_window,
        "runtime_history_window_prestart_1752_control": runtime_history_prestart_1752,
        "runtime_history_window_poststart_1752_control": runtime_history_poststart_1752,
        "runtime_history_window_pre_tx_rx_fifo_1752_control": runtime_history_pretx_rx_fifo_1752,
        "runtime_history_window_tx_start_rx_fifo_1752_control": runtime_history_tx_start_rx_fifo_1752,
        "runtime_history_window_tx_unlock_rx_fifo_1752_control": runtime_history_tx_unlock_rx_fifo_1752,
        "runtime_history_window_tx_return_rx_fifo_1752_control": runtime_history_tx_return_rx_fifo_1752,
        "runtime_history_window_tx_pre_return_rx_fifo_1752_control": runtime_history_tx_pre_return_rx_fifo_1752,
        "runtime_history_window_tx_pre_unlock_rx_fifo_1752_control": runtime_history_tx_pre_unlock_rx_fifo_1752,
        "runtime_history_window_tx_pre_unlock_observer_ab_1752_control": runtime_history_tx_pre_unlock_observer_ab_1752,
        "runtime_history_window_descriptor_ownership_1752_control": runtime_history_descriptor_ownership_1752,
        "runtime_history_window_state_registers_1752_control": runtime_history_state_registers_configured(args),
        "runtime_history_window_state_registers_1752_compact_caps_control": getattr(
            args, "runtime_history_window_state_registers_1752_compact_caps_crossover", False
        ),
        "runtime_history_window_state_registers_1752_post_result_snapshots_control":
            runtime_history_state_registers_post_result(args),
        "runtime_history_window_state_registers_1752_post_result_ceil_delay_control":
            runtime_history_state_registers_post_result_ceil_delay(args),
        "runtime_history_window_state_registers_1752_post_result_state_only_control":
            runtime_history_state_registers_post_result_state_only(args),
        "runtime_history_window_state_registers_1752_post_result_descriptors_control":
            runtime_history_state_registers_post_result_descriptors(args),
    }


def write_all(port, payload: bytes) -> None:
    view = memoryview(payload)
    while view:
        written = port.write(view)
        if type(written) is not int or written <= 0:
            raise TimeoutError("serial command write made no progress")
        view = view[written:]


def receive_line(port, uart_log, started_at: float, timeout: float) -> str:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        raw = port.readline()
        if raw:
            line = raw.decode("ascii", errors="replace").strip()
            copybench.append_uart_event(uart_log, line, started_at, time.monotonic())
            return line
    raise TimeoutError("serial receive timed out")


def receive_prefix(port, uart_log, started_at: float, prefix: str,
                   timeout: float = 5.0) -> tuple[str, dict | None]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        line = receive_line(port, uart_log, started_at, max(0.05, deadline - time.monotonic()))
        if line.startswith(prefix):
            suffix = line[len(prefix):].strip()
            if not suffix or prefix in {"SAFEINFO ", "CAPS "}:
                return line, None
            return line, json.loads(suffix, object_pairs_hook=copybench.unique_map_record)
    raise TimeoutError(f"no {prefix.strip()} response")


def receive_command_ack(port, uart_log, started_at: float, command: str,
                        expected_ack: str, timeout: float = 5.0) -> str:
    """Accept the exact command trace, if present, followed by the exact ACK."""
    trace = f"TRACE command={command}"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        line = receive_line(port, uart_log, started_at, max(0.05, deadline - time.monotonic()))
        if line == expected_ack:
            return line
        if line == trace:
            continue
        raise ValueError(f"expected command trace/ack for {command!r}, received {line!r}")
    raise TimeoutError(f"no acknowledgment for {command!r}")


def successful_prefix_completion(done: dict, validated_trial_count: int,
                                host_ack_received: bool) -> bool:
    """Recognize the firmware's success record after both trials were strictly validated."""
    return (
        done.get("mode") == "frame_phasecycle_gap_source1_rotate8_destination"
        and type(done.get("trials")) is int
        and done["trials"] == 2
        and validated_trial_count == 2
        and host_ack_received
        and done.get("radio_initialized") is False
        and ("result" not in done or done["result"] == "PASS")
    )


def validate_state_register_snapshot(snapshot: dict) -> None:
    """Require both raw channel-state words and verify only their documented low18 addresses."""
    if not isinstance(snapshot, dict) or snapshot.get("snapshot_error") != 0:
        raise ValueError("v4.40 trial lacks a successful task-context GDMA snapshot")
    for direction in ("rx", "tx"):
        raw_text = snapshot.get(f"{direction}_state_register_raw")
        address_text = snapshot.get(f"{direction}_state_desc_addr_low18")
        if (not isinstance(raw_text, str) or not raw_text.startswith("0x") or
                not isinstance(address_text, str) or not address_text.startswith("0x")):
            raise ValueError(f"v4.40 {direction.upper()} raw state word or low18 field is missing")
        try:
            raw_value = int(raw_text[2:], 16)
            address_value = int(address_text[2:], 16)
        except ValueError as exc:
            raise ValueError(f"v4.40 {direction.upper()} state fields are not hexadecimal") from exc
        if raw_value > 0xFFFFFFFF or address_value != (raw_value & 0x3FFFF):
            raise ValueError(f"v4.40 {direction.upper()} low18 address disagrees with the raw state word")


def validate_compact_descriptor_list_snapshot(snapshot: dict, label: str) -> None:
    if not isinstance(snapshot, dict):
        raise ValueError(f"{label} descriptor list is missing")
    if type(snapshot.get("valid")) is not bool or type(snapshot.get("truncated")) is not bool or type(snapshot.get("repeated_read_equal")) is not bool:
        raise ValueError(f"{label} descriptor-list flags are malformed")
    item_count = snapshot.get("item_count")
    stored_count = snapshot.get("stored_item_count")
    if (type(item_count) is not int or type(stored_count) is not int or
            item_count < stored_count or stored_count < 0):
        raise ValueError(f"{label} descriptor-list counts are invalid")
    if type(snapshot.get("capture_error")) is not int:
        raise ValueError(f"{label} descriptor-list capture error is invalid")
    read_pass = snapshot.get("read_pass")
    if not isinstance(read_pass, list) or len(read_pass) != 2 or any(
            not isinstance(records, list) or len(records) != stored_count for records in read_pass):
        raise ValueError(f"{label} descriptor list requires two bounded read passes")
    for pass_index, records in enumerate(read_pass):
        for item_index, entry in enumerate(records):
            if not isinstance(entry, dict):
                raise ValueError(f"{label} pass {pass_index} item {item_index} is malformed")
            for key, maximum in (("descriptor_address", 0xFFFFFFFF), ("control_word", 0xFFFFFFFF)):
                value_text = entry.get(key)
                if not isinstance(value_text, str) or not value_text.startswith("0x"):
                    raise ValueError(f"{label} pass {pass_index} item {item_index} lacks {key}")
                try:
                    value = int(value_text[2:], 16)
                except ValueError as exc:
                    raise ValueError(f"{label} pass {pass_index} item {item_index} has invalid {key}") from exc
                if not 0 <= value <= maximum:
                    raise ValueError(f"{label} pass {pass_index} item {item_index} has out-of-range {key}")
    if snapshot["repeated_read_equal"] and read_pass[0] != read_pass[1]:
        raise ValueError(f"{label} repeated-read equality flag contradicts the retained address/control words")


def validate_compact_descriptor_snapshot(snapshot: dict, label: str) -> None:
    if not isinstance(snapshot, dict) or type(snapshot.get("valid")) is not bool or type(snapshot.get("active_transaction")) is not bool:
        raise ValueError(f"{label} descriptor snapshot metadata is malformed")
    if type(snapshot.get("current_start_attempt")) is not int:
        raise ValueError(f"{label} current start attempt is invalid")
    validate_compact_descriptor_list_snapshot(snapshot.get("rx"), f"{label} RX")
    validate_compact_descriptor_list_snapshot(snapshot.get("tx"), f"{label} TX")


_POST_RESULT_INTERRUPT_STATUS_FIELDS = (
    "rx_start_attempt_count",
    "rx_normal_eof_count",
    "rx_abnormal_eof_count",
    "rx_pending_raw_intr_status",
    "rx_pending_masked_intr_status",
    "rx_live_intr_enable",
    "last_rx_eof_raw_intr_status",
    "last_rx_eof_masked_intr_status",
    "tx_start_attempt_count",
    "tx_eof_count",
    "tx_pending_raw_intr_status",
    "tx_pending_masked_intr_status",
    "tx_live_intr_enable",
    "last_tx_eof_raw_intr_status",
    "last_tx_eof_masked_intr_status",
)


def validate_post_result_interrupt_status(snapshot: dict) -> None:
    """Validate v4.43.0 callback counters and the raw/masked interrupt pairs."""
    if not isinstance(snapshot, dict):
        raise ValueError("v4.43.0 GDMA snapshot is not an object")
    values = {}
    for field in _POST_RESULT_INTERRUPT_STATUS_FIELDS:
        value = snapshot.get(field)
        if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
            raise ValueError(f"v4.43.0 GDMA interrupt-status field {field} is not a uint32")
        values[field] = value
    if values["rx_normal_eof_count"] + values["rx_abnormal_eof_count"] > values["rx_start_attempt_count"]:
        raise ValueError("v4.43.0 RX EOF callback counts exceed RX start attempts")
    if values["tx_eof_count"] > values["tx_start_attempt_count"]:
        raise ValueError("v4.43.0 TX EOF callback count exceeds TX start attempts")
    for direction in ("rx", "tx"):
        raw = values[f"{direction}_pending_raw_intr_status"]
        masked = values[f"{direction}_pending_masked_intr_status"]
        enable = values[f"{direction}_live_intr_enable"]
        if masked != (raw & enable):
            raise ValueError(f"v4.43.0 {direction.upper()} pending masked status differs from raw & enable")
        last_raw = values[f"last_{direction}_eof_raw_intr_status"]
        last_masked = values[f"last_{direction}_eof_masked_intr_status"]
        if last_masked & ~last_raw:
            raise ValueError(f"v4.43.0 {direction.upper()} last-EOF masked status is not a subset of raw")


def validate_rx_done_observer(snapshot: dict, *, enabled: bool) -> None:
    """Validate bounded RX_DONE callback counters without assuming they prove completion.

    IDF's on_recv_done callback is per completed RX descriptor. One async
    memcpy start can therefore produce multiple callback events when its RX
    link list contains multiple descriptors.
    """
    observer = snapshot.get("rx_done_observer") if isinstance(snapshot, dict) else None
    if not isinstance(observer, dict):
        raise ValueError("v4.44.0 GDMA snapshot lacks the RX_DONE observer object")
    if observer.get("count_unit") != "rx_descriptor_done_callback":
        raise ValueError("v4.44.0 RX_DONE observer count unit is not RX descriptor callback invocations")
    values = {}
    fields = (
        "enabled", "event_count", "last_start_attempt", "last_raw_intr_status",
        "last_masked_intr_status", "attempt_1752_event_count",
        "attempt_1752_first_raw_intr_status", "attempt_1752_first_masked_intr_status",
        "attempt_1752_last_raw_intr_status", "attempt_1752_last_masked_intr_status",
    )
    for field in fields:
        value = observer.get(field)
        if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
            raise ValueError(f"v4.44.0 RX_DONE observer field {field} is not a uint32")
        values[field] = value
    if values["enabled"] != int(enabled):
        raise ValueError("v4.44.0 RX_DONE observer enabled state differs from the requested A/B cell")
    attempts = snapshot.get("rx_start_attempt_count")
    if type(attempts) is not int or not 0 <= attempts <= 0xFFFFFFFF:
        raise ValueError("v4.44.0 snapshot lacks a valid RX start-attempt count")
    if values["last_start_attempt"] > attempts:
        raise ValueError("v4.44.0 RX_DONE callback start-attempt tag exceeds RX start attempts")
    if values["event_count"] > 3 * attempts:
        raise ValueError("v4.44.0 RX_DONE descriptor callback count exceeds three per start attempt")
    if values["attempt_1752_event_count"] > values["event_count"]:
        raise ValueError("v4.44.0 attempt-1752 RX_DONE count exceeds the total observer count")
    if values["attempt_1752_event_count"] > 3:
        raise ValueError("v4.44.0 attempt-1752 RX_DONE count exceeds its three linked RX descriptors")
    if not enabled and any(values[field] for field in fields[1:]):
        raise ValueError("v4.44.0 disabled observer recorded a callback")
    if values["event_count"]:
        if not (values["last_raw_intr_status"] & 1 and values["last_masked_intr_status"] & 1):
            raise ValueError("v4.44.0 last RX_DONE callback did not carry enabled IN_DONE status bit 0")
    if values["attempt_1752_event_count"]:
        if attempts < 1752:
            raise ValueError("v4.44.0 attempt-1752 observer fired before RX start attempt 1752")
        if not all((
            values["attempt_1752_first_raw_intr_status"] & 1,
            values["attempt_1752_first_masked_intr_status"] & 1,
            values["attempt_1752_last_raw_intr_status"] & 1,
            values["attempt_1752_last_masked_intr_status"] & 1,
        )):
            raise ValueError("v4.44.0 attempt-1752 RX_DONE status lacks enabled IN_DONE bit 0")


def validate_rx_done_pointer_capture(snapshot: dict, *, enabled: bool) -> None:
    """Validate the bounded raw pointer-register samples without assigning ownership meaning."""
    capture = snapshot.get("rx_done_pointer_capture") if isinstance(snapshot, dict) else None
    if not isinstance(capture, dict):
        raise ValueError("v4.45.0 GDMA snapshot lacks the RX_DONE pointer-capture object")
    if capture.get("enabled") != int(enabled):
        raise ValueError("v4.45.0 pointer-capture enabled state differs from the requested A/B cell")
    if capture.get("record_limit_per_attempt") != 3:
        raise ValueError("v4.45.0 pointer-capture record limit differs from the three-descriptor bound")
    fields = (
        "group_id", "pair_id", "raw_intr_status", "masked_intr_status",
        "event_rx_eof_desc_addr", "in_state_raw", "in_suc_eof_desc_addr_raw",
        "in_dscr_raw", "in_dscr_bf0_raw", "in_dscr_bf1_raw",
    )

    def raw_hex(value: object, field: str) -> int:
        if not isinstance(value, str) or not value.startswith("0x"):
            raise ValueError(f"v4.45.0 pointer record {field} is not a hexadecimal string")
        try:
            parsed = int(value[2:], 16)
        except ValueError as error:
            raise ValueError(f"v4.45.0 pointer record {field} is malformed") from error
        if not 0 <= parsed <= 0xFFFFFFFF:
            raise ValueError(f"v4.45.0 pointer record {field} exceeds the ESP32-S3 register/address width")
        return parsed

    for attempt_name in ("attempt1", "attempt1752"):
        attempt = capture.get(attempt_name)
        if not isinstance(attempt, dict):
            raise ValueError(f"v4.45.0 pointer capture lacks {attempt_name}")
        callback_count = attempt.get("callback_count")
        record_count = attempt.get("record_count")
        records = attempt.get("records")
        if type(callback_count) is not int or not 0 <= callback_count <= 3:
            raise ValueError(f"v4.45.0 {attempt_name} callback count exceeds its three RX descriptors")
        if type(record_count) is not int or not 0 <= record_count <= 3:
            raise ValueError(f"v4.45.0 {attempt_name} record count exceeds its three-record bound")
        if not isinstance(records, list) or len(records) != record_count:
            raise ValueError(f"v4.45.0 {attempt_name} record array length differs from record_count")
        expected_records = callback_count if enabled else 0
        if record_count != expected_records:
            raise ValueError(f"v4.45.0 {attempt_name} captured-record count differs from the requested A/B state")
        for index, record in enumerate(records):
            if not isinstance(record, dict):
                raise ValueError(f"v4.45.0 {attempt_name} record {index} is not an object")
            for field in ("group_id", "pair_id"):
                value = record.get(field)
                if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
                    raise ValueError(f"v4.45.0 {attempt_name} record {index} {field} is not uint32")
            for field in fields[2:]:
                raw_hex(record.get(field), field)
            raw_status = raw_hex(record["raw_intr_status"], "raw_intr_status")
            masked_status = raw_hex(record["masked_intr_status"], "masked_intr_status")
            if masked_status & ~raw_status:
                raise ValueError(f"v4.45.0 {attempt_name} record {index} masked status is not a subset of raw")
            if not (raw_status & 1 and masked_status & 1):
                raise ValueError(f"v4.45.0 {attempt_name} record {index} lacks enabled RX_DONE status bit 0")
    observer = snapshot.get("rx_done_observer")
    if not isinstance(observer, dict) or observer.get("enabled") != 1:
        raise ValueError("v4.45.0 pointer capture requires the RX_DONE observer enabled in both A/B arms")
    if capture["attempt1"]["callback_count"] > observer.get("event_count", -1):
        raise ValueError("v4.45.0 attempt-1 callback count exceeds the observer's total callback count")
    if capture["attempt1752"]["callback_count"] != observer.get("attempt_1752_event_count"):
        raise ValueError("v4.45.0 attempt-1752 callback count differs from the observer ledger")


def validate_post_result_gdma_snapshot(
    item: dict, expected_index: int, *, require_descriptors: bool = False,
    require_interrupt_status: bool = False, require_rx_done_observer: bool = False,
    rx_done_observer_enabled: bool = False, require_rx_done_pointer_capture: bool = False,
    rx_done_pointer_capture_enabled: bool = False,
) -> None:
    if item.get("type") != "post_result_gdma_snapshot":
        raise ValueError("expected a v4.40.2 post-result GDMA snapshot event")
    if type(expected_index) is not int or not 0 <= expected_index < len(POST_RESULT_GDMA_SNAPSHOT_REQUESTS_MS):
        raise ValueError("v4.40.2 post-result snapshot index is outside the registered schedule")
    if item.get("sample_index") != expected_index:
        raise ValueError("v4.40.2 post-result snapshots are missing, duplicated, or out of order")
    requested_ms = item.get("requested_elapsed_ms")
    if (type(requested_ms) is not int or
            requested_ms != POST_RESULT_GDMA_SNAPSHOT_REQUESTS_MS[expected_index]):
        raise ValueError("v4.40.2 post-result snapshot requested time does not match its index")
    actual_us = item.get("actual_elapsed_us")
    if type(actual_us) is not int or actual_us < requested_ms * 1000:
        raise ValueError("v4.40.2 post-result snapshot actual time is invalid or early")
    if item.get("radio_initialized") is not False or item.get("capture_result") != "OK":
        raise ValueError("v4.40.2 post-result GDMA snapshot did not complete radio-off")
    snapshot = item.get("gdma_snapshot")
    validate_state_register_snapshot(snapshot)
    if require_interrupt_status:
        validate_post_result_interrupt_status(snapshot)
    if require_rx_done_observer:
        validate_rx_done_observer(snapshot, enabled=rx_done_observer_enabled)
    if require_rx_done_pointer_capture:
        validate_rx_done_pointer_capture(snapshot, enabled=rx_done_pointer_capture_enabled)
    if require_descriptors:
        validate_compact_descriptor_snapshot(
            snapshot.get("completed_op652_descriptor_snapshot"), "completed operation-652"
        )
        validate_compact_descriptor_snapshot(snapshot.get("active_descriptor_snapshot"), "active")


def validate_post_result_strict_idle_reset(item: dict) -> None:
    if (item.get("type") != "post_result_strict_idle_reset" or
            item.get("channel") != "RX" or item.get("selected_mask") != 1 or
            item.get("pre_reset_sample_index") != 3 or item.get("radio_initialized") is not False):
        raise ValueError("v4.42.0 strict-idle RX-reset event metadata is invalid")
    api_result = item.get("api_result")
    rx_result = item.get("rx_result")
    tx_result = item.get("tx_result")
    if any(type(value) is not int for value in (api_result, rx_result, tx_result)):
        raise ValueError("v4.42.0 strict-idle RX-reset result fields must be integers")
    reset_issued = api_result == 0
    if item.get("reset_api_issued") is not reset_issued:
        raise ValueError("v4.42.0 reset-issued flag contradicts the driver API result")
    not_attempted = -2147483648
    if reset_issued:
        if rx_result == not_attempted or tx_result != not_attempted:
            raise ValueError("v4.42.0 issued RX reset has invalid selected/unselected results")
    elif rx_result != not_attempted or tx_result != not_attempted:
        raise ValueError("v4.42.0 rejected strict-idle reset must report both directions untouched")


def validate_post_reset_gdma_snapshot(
    item: dict, *, require_interrupt_status: bool = False,
    require_rx_done_observer: bool = False, rx_done_observer_enabled: bool = False,
    require_rx_done_pointer_capture: bool = False, rx_done_pointer_capture_enabled: bool = False,
) -> None:
    if (item.get("type") != "post_reset_gdma_snapshot" or item.get("channel") != "RX" or
            item.get("radio_initialized") is not False or item.get("capture_result") != "OK"):
        raise ValueError("v4.42.0 post-reset GDMA snapshot metadata is invalid")
    elapsed_us = item.get("elapsed_since_reset_call_us")
    if type(elapsed_us) is not int or elapsed_us < 0:
        raise ValueError("v4.42.0 post-reset sample timing is invalid")
    snapshot = item.get("gdma_snapshot")
    validate_state_register_snapshot(snapshot)
    if require_interrupt_status:
        validate_post_result_interrupt_status(snapshot)
    if require_rx_done_observer:
        validate_rx_done_observer(snapshot, enabled=rx_done_observer_enabled)
    if require_rx_done_pointer_capture:
        validate_rx_done_pointer_capture(snapshot, enabled=rx_done_pointer_capture_enabled)
    validate_compact_descriptor_snapshot(
        snapshot.get("completed_op652_descriptor_snapshot"), "post-reset completed operation-652"
    )
    validate_compact_descriptor_snapshot(
        snapshot.get("active_descriptor_snapshot"), "post-reset active"
    )


def validate_build(args: argparse.Namespace) -> tuple[dict, str]:
    image = args.image.read_bytes()
    image_sha256 = hashlib.sha256(image).hexdigest().upper()
    build = json.loads(args.build_receipt.read_text(encoding="utf-8-sig"))
    profile, _, fixed_target = selected_profile(args)
    matched_predecessor = getattr(args, "matched_predecessor", False)
    history_order = getattr(args, "local_history_order", None)
    history_window = getattr(args, "history_window", None)
    runtime_history_pretx_rx_fifo_1752 = getattr(args, "runtime_history_window_pretx_rx_fifo_1752_crossover", False)
    runtime_history_tx_start_rx_fifo_1752 = getattr(
        args, "runtime_history_window_tx_start_rx_fifo_1752_crossover", False
    )
    runtime_history_tx_unlock_rx_fifo_1752 = getattr(
        args, "runtime_history_window_tx_unlock_rx_fifo_1752_crossover", False
    )
    runtime_history_tx_return_rx_fifo_1752 = getattr(
        args, "runtime_history_window_tx_return_rx_fifo_1752_crossover", False
    )
    runtime_history_tx_pre_return_rx_fifo_1752 = getattr(
        args, "runtime_history_window_tx_pre_return_rx_fifo_1752_crossover", False
    )
    runtime_history_tx_pre_unlock_observer_ab_1752 = getattr(
        args, "runtime_history_window_tx_pre_unlock_observer_ab_1752_crossover", False
    )
    runtime_history_state_registers_post_result_1752 = runtime_history_state_registers_post_result(args)
    runtime_history_state_registers_post_result_ceil_delay_1752 = runtime_history_state_registers_post_result_ceil_delay(args)
    runtime_history_state_registers_1752 = runtime_history_state_registers_configured(args)
    runtime_history_state_registers_compact_caps_1752 = getattr(
        args, "runtime_history_window_state_registers_1752_compact_caps_crossover", False
    )
    runtime_history_descriptor_ownership_1752 = getattr(
        args, "runtime_history_window_descriptor_ownership_1752_crossover", False
    ) or runtime_history_state_registers_1752
    runtime_history_tx_pre_unlock_observer_configured = tx_pre_unlock_observer_configured(args)
    runtime_history_tx_pre_unlock_rx_fifo_1752 = runtime_history_tx_pre_unlock_enabled(args)
    runtime_history_tx_pre_return_rx_fifo_1752 = (
        runtime_history_tx_pre_return_rx_fifo_1752 or runtime_history_tx_pre_unlock_rx_fifo_1752
    )
    runtime_history_tx_return_rx_fifo_1752 = (
        runtime_history_tx_return_rx_fifo_1752 or runtime_history_tx_pre_return_rx_fifo_1752
    )
    runtime_history_tx_unlock_rx_fifo_1752 = (
        runtime_history_tx_unlock_rx_fifo_1752 or runtime_history_tx_return_rx_fifo_1752
    )
    runtime_history_tx_start_rx_fifo_1752 = (
        runtime_history_tx_start_rx_fifo_1752 or runtime_history_tx_unlock_rx_fifo_1752
    )
    runtime_history_pretx_rx_fifo_1752 = (
        runtime_history_pretx_rx_fifo_1752 or runtime_history_tx_start_rx_fifo_1752
    )
    runtime_history_poststart_1752 = (
        getattr(args, "runtime_history_window_poststart_1752_crossover", False) or
        runtime_history_pretx_rx_fifo_1752
    )
    # v4.31 retains the pre-start snapshot and adds the post-start sample.
    runtime_history_prestart_1752 = (
        getattr(args, "runtime_history_window_prestart_1752_crossover", False) or
        runtime_history_poststart_1752 or runtime_history_pretx_rx_fifo_1752
    )
    runtime_history_window = (getattr(args, "runtime_history_window_crossover", False) or
                              runtime_history_prestart_1752 or runtime_history_poststart_1752 or
                              runtime_history_pretx_rx_fifo_1752)
    fixed_build_fields_ok = (
        build.get("op651_fixed_target_crossover_control_instrumentation") is True and
        build.get("op651_fixed_target_crossover_compile_definition_verified") is True
    ) if fixed_target else True
    matched_build_fields_ok = (
        build.get("op651_matched_predecessor_crossover_control_instrumentation") is True and
        build.get("op651_matched_predecessor_crossover_compile_definition_verified") is True
    ) if matched_predecessor else True
    history_build_fields_ok = (
        build.get("op651_local_history_order_crossover_control_instrumentation") is True and
        build.get("op651_local_history_order_crossover_compile_definition_verified") is True
    ) if history_order is not None else True
    history_window_build_fields_ok = (
        build.get("op651_history_window_relocation_control_instrumentation") is True and
        build.get("op651_history_window_relocation_compile_definition_verified") is True
    ) if history_window in {"early", "late"} else True
    head_pitch_window_build_fields_ok = (
        build.get("op651_head_pitch_window_control_instrumentation") is True and
        build.get("op651_head_pitch_window_compile_definition_verified") is True
    ) if history_window == "head" and not runtime_history_window else True
    runtime_history_window_build_fields_ok = (
        build.get("op651_runtime_history_window_crossover_control_instrumentation") is True and
        build.get("op651_runtime_history_window_crossover_compile_definition_verified") is True
    ) if runtime_history_window else True
    runtime_history_prestart_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_prestart_1752_control_instrumentation") is True and
        build.get("op651_runtime_history_window_prestart_1752_compile_definition_verified") is True
    ) if runtime_history_prestart_1752 else True
    runtime_history_poststart_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_poststart_1752_control_instrumentation") is True and
        build.get("op651_runtime_history_window_poststart_1752_compile_definition_verified") is True
    ) if runtime_history_poststart_1752 else True
    runtime_history_pretx_rx_fifo_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_pre_tx_rx_fifo_1752_control_instrumentation") is True and
        build.get("op651_runtime_history_window_pre_tx_rx_fifo_1752_compile_definition_verified") is True
    ) if runtime_history_pretx_rx_fifo_1752 else True
    runtime_history_tx_start_rx_fifo_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_tx_start_rx_fifo_1752_control_instrumentation") is True and
        build.get("op651_runtime_history_window_tx_start_rx_fifo_1752_compile_definition_verified") is True
    ) if runtime_history_tx_start_rx_fifo_1752 else True
    runtime_history_tx_unlock_rx_fifo_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_tx_unlock_rx_fifo_1752_control_instrumentation") is True and
        build.get("op651_runtime_history_window_tx_unlock_rx_fifo_1752_compile_definition_verified") is True
    ) if runtime_history_tx_unlock_rx_fifo_1752 else True
    runtime_history_tx_return_rx_fifo_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_tx_return_rx_fifo_1752_control_instrumentation") is True and
        build.get("op651_runtime_history_window_tx_return_rx_fifo_1752_compile_definition_verified") is True
    ) if runtime_history_tx_return_rx_fifo_1752 else True
    runtime_history_tx_pre_return_rx_fifo_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_tx_pre_return_rx_fifo_1752_control_instrumentation") is True and
        build.get("op651_runtime_history_window_tx_pre_return_rx_fifo_1752_compile_definition_verified") is True
    ) if runtime_history_tx_pre_return_rx_fifo_1752 else True
    runtime_history_tx_pre_unlock_rx_fifo_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_tx_pre_unlock_rx_fifo_1752_control_instrumentation") is True and
        build.get("op651_runtime_history_window_tx_pre_unlock_rx_fifo_1752_compile_definition_verified") is True
    ) if runtime_history_tx_pre_unlock_rx_fifo_1752 else True
    runtime_history_tx_pre_unlock_observer_ab_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_tx_pre_unlock_observer_ab_1752_control_instrumentation") is True and
        build.get("op651_runtime_history_window_tx_pre_unlock_observer_ab_1752_compile_definition_verified") is True
    ) if runtime_history_tx_pre_unlock_observer_configured else True
    runtime_history_descriptor_ownership_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_descriptor_ownership_1752_control_instrumentation") is True and
        build.get("op651_runtime_history_window_descriptor_ownership_1752_compile_definition_verified") is True
    ) if runtime_history_descriptor_ownership_1752 else True
    runtime_history_state_registers_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_state_registers_1752_control_instrumentation") is True and
        build.get("op651_runtime_history_window_state_registers_1752_compile_definition_verified") is True
    ) if runtime_history_state_registers_1752 else True
    runtime_history_state_registers_compact_caps_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_state_registers_1752_compact_caps_control_instrumentation") is True and
        build.get("op651_runtime_history_window_state_registers_1752_compact_caps_compile_definition_verified") is True
    ) if runtime_history_state_registers_compact_caps_1752 else True
    runtime_history_state_registers_post_result_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_state_registers_1752_post_result_snapshots_control_instrumentation") is True and
        build.get("op651_runtime_history_window_state_registers_1752_post_result_snapshots_compile_definition_verified") is True
    ) if runtime_history_state_registers_post_result_1752 else True
    runtime_history_state_registers_post_result_ceil_delay_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_state_registers_1752_post_result_ceil_delay_control_instrumentation") is True and
        build.get("op651_runtime_history_window_state_registers_1752_post_result_ceil_delay_compile_definition_verified") is True and
        build.get("op651_runtime_history_window_state_registers_1752_post_result_version_identity_corrected_control_instrumentation") is True and
        build.get("op651_runtime_history_window_state_registers_1752_post_result_version_identity_corrected_compile_definition_verified") is True
    ) if runtime_history_state_registers_post_result_ceil_delay_1752 else True
    runtime_history_state_registers_post_result_state_only_1752 = runtime_history_state_registers_post_result_state_only(args)
    runtime_history_state_registers_post_result_state_only_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_state_registers_1752_post_result_state_only_control_instrumentation") is True and
        build.get("op651_runtime_history_window_state_registers_1752_post_result_state_only_compile_definition_verified") is True and
        runtime_history_state_registers_post_result_ceil_delay_1752_build_fields_ok and
        runtime_history_state_registers_post_result_1752_build_fields_ok
    ) if runtime_history_state_registers_post_result_state_only_1752 else True
    runtime_history_state_registers_post_result_descriptors_1752 = runtime_history_state_registers_post_result_descriptors(args)
    runtime_history_state_registers_post_result_strict_idle_rx_reset_1752 = (
        runtime_history_state_registers_post_result_strict_idle_rx_reset(args)
    )
    runtime_history_state_registers_post_result_interrupt_status_1752 = (
        runtime_history_state_registers_post_result_interrupt_status(args)
    )
    runtime_history_state_registers_post_result_descriptors_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_state_registers_1752_post_result_descriptors_control_instrumentation") is True and
        build.get("op651_runtime_history_window_state_registers_1752_post_result_descriptors_compile_definition_verified") is True and
        runtime_history_state_registers_post_result_ceil_delay_1752_build_fields_ok and
        runtime_history_state_registers_post_result_1752_build_fields_ok and
        build.get("op651_runtime_history_window_descriptor_ownership_1752_compile_definition_verified") is True and
        (not runtime_history_state_registers_post_result_strict_idle_rx_reset_1752 or (
            build.get("op651_runtime_history_window_state_registers_1752_post_result_strict_idle_rx_reset_control_instrumentation") is True and
            build.get("op651_runtime_history_window_state_registers_1752_post_result_strict_idle_rx_reset_compile_definition_verified") is True
        ))
    ) if runtime_history_state_registers_post_result_descriptors_1752 else True
    runtime_history_state_registers_post_result_interrupt_status_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_state_registers_1752_post_result_interrupt_status_control_instrumentation") is True and
        build.get("op651_runtime_history_window_state_registers_1752_post_result_interrupt_status_compile_definition_verified") is True and
        runtime_history_state_registers_post_result_descriptors_1752_build_fields_ok
    ) if runtime_history_state_registers_post_result_interrupt_status_1752 else True
    runtime_history_state_registers_post_result_rx_done_observer_ab_1752 = (
        runtime_history_state_registers_post_result_rx_done_observer_ab(args)
    )
    runtime_history_state_registers_post_result_rx_done_observer_ab_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_state_registers_1752_post_result_rx_done_observer_ab_control_instrumentation") is True and
        build.get("op651_runtime_history_window_state_registers_1752_post_result_rx_done_observer_ab_compile_definition_verified") is True and
        runtime_history_state_registers_post_result_interrupt_status_1752_build_fields_ok
    ) if runtime_history_state_registers_post_result_rx_done_observer_ab_1752 else True
    runtime_history_state_registers_post_result_rx_done_pointer_capture_ab_1752 = (
        runtime_history_state_registers_post_result_rx_done_pointer_capture_ab(args)
    )
    runtime_history_state_registers_post_result_rx_done_pointer_capture_ab_1752_build_fields_ok = (
        build.get("op651_runtime_history_window_state_registers_1752_post_result_rx_done_pointer_capture_ab_control_instrumentation") is True and
        build.get("op651_runtime_history_window_state_registers_1752_post_result_rx_done_pointer_capture_ab_compile_definition_verified") is True and
        runtime_history_state_registers_post_result_rx_done_observer_ab_1752_build_fields_ok
    ) if runtime_history_state_registers_post_result_rx_done_pointer_capture_ab_1752 else True
    if (build.get("profile") != profile or build.get("artifact") != args.image.name or
            build.get("sha256", "").upper() != image_sha256 or build.get("target") != "esp32s3" or
            build.get("radio_initialization") != "absent" or build.get("psram_mode") != "quad" or
            build.get("psram_clock_mhz") != 40 or
            build.get("op651_prefix_crossover_control_instrumentation") is not True or
            build.get("op651_prefix_crossover_compile_definition_verified") is not True or
            build.get("op651_prefix_crossover_ack_polling_control_instrumentation") is not True or
            build.get("op651_prefix_crossover_ack_polling_compile_definition_verified") is not True or
            build.get("runtime_stride_rotation_1084_1085_control_instrumentation") is not True or
            build.get("transaction_geometry_instrumentation") is not True or
            build.get("transaction_geometry_compile_definition_verified") is not True or
            not fixed_build_fields_ok or not matched_build_fields_ok or not history_build_fields_ok or
            not history_window_build_fields_ok or not head_pitch_window_build_fields_ok or
            not runtime_history_window_build_fields_ok or not runtime_history_prestart_1752_build_fields_ok or
            not runtime_history_poststart_1752_build_fields_ok or
            not runtime_history_pretx_rx_fifo_1752_build_fields_ok or
            not runtime_history_tx_start_rx_fifo_1752_build_fields_ok or
            not runtime_history_tx_unlock_rx_fifo_1752_build_fields_ok or
            not runtime_history_tx_return_rx_fifo_1752_build_fields_ok or
            not runtime_history_tx_pre_return_rx_fifo_1752_build_fields_ok or
            not runtime_history_tx_pre_unlock_rx_fifo_1752_build_fields_ok or
            not runtime_history_tx_pre_unlock_observer_ab_1752_build_fields_ok or
            not runtime_history_state_registers_post_result_interrupt_status_1752_build_fields_ok or
            not runtime_history_state_registers_post_result_rx_done_observer_ab_1752_build_fields_ok or
            not runtime_history_state_registers_post_result_rx_done_pointer_capture_ab_1752_build_fields_ok):
        raise ValueError("image is not the exact verified radio-off op-651 prefix build selected by this run")
    if not runtime_history_state_registers_1752_build_fields_ok:
        raise ValueError("image is not the exact verified radio-off v4.40 GDMA state-register build selected by this run")
    if not runtime_history_state_registers_compact_caps_1752_build_fields_ok:
        raise ValueError("image is not the exact verified radio-off v4.40.1 compact-CAPS state-register build selected by this run")
    if not runtime_history_state_registers_post_result_1752_build_fields_ok:
        raise ValueError("image is not the exact verified radio-off v4.40.2 post-result snapshot build selected by this run")
    if not runtime_history_state_registers_post_result_ceil_delay_1752_build_fields_ok:
        raise ValueError("image is not the exact verified radio-off v4.40.3 deadline-safe post-result build selected by this run")
    if not runtime_history_state_registers_post_result_state_only_1752_build_fields_ok:
        raise ValueError("image is not the exact verified radio-off v4.40.4 state-only post-result build selected by this run")
    if not runtime_history_state_registers_post_result_descriptors_1752_build_fields_ok:
        raise ValueError(
            "image is not the exact verified radio-off v4.42.0 strict-idle RX-reset build selected by this run"
            if runtime_history_state_registers_post_result_strict_idle_rx_reset_1752 else
            "image is not the exact verified radio-off v4.41.0 delayed-descriptor post-result build selected by this run"
        )
    if not runtime_history_state_registers_post_result_interrupt_status_1752_build_fields_ok:
        raise ValueError("image is not the exact verified radio-off v4.43.0 post-result interrupt-status build selected by this run")
    if not runtime_history_state_registers_post_result_rx_done_observer_ab_1752_build_fields_ok:
        raise ValueError("image is not the exact verified radio-off v4.44.0 RX_DONE observer build selected by this run")
    if not runtime_history_state_registers_post_result_rx_done_pointer_capture_ab_1752_build_fields_ok:
        raise ValueError("image is not the exact verified radio-off v4.45.0 RX_DONE pointer-capture build selected by this run")
    if not runtime_history_descriptor_ownership_1752_build_fields_ok:
        raise ValueError("image is not the exact verified radio-off v4.39 descriptor-ownership build selected by this run")
    return build, image_sha256


def validate_setup_event(record: dict, *, shift: int, stride: int,
                         pre_rotation: int, bias: int,
                         fixed_target: bool = False,
                         matched_predecessor: bool = False,
                         history_order: str | None = None) -> int:
    return validate_prefix_setup(record, shift=shift, stride=stride,
                                 pre_rotation=pre_rotation, bias=bias,
                                 fixed_target=fixed_target,
                                 matched_predecessor=matched_predecessor,
                                 history_order=history_order)


def predicted_host_go_from_setup(mapped_base: int, *, shift: int, stride: int,
                                 pre_rotation: int, bias: int,
                                 fixed_target: bool = False,
                                 matched_predecessor: bool = False,
                                 history_order: str | None = None,
                                 fixed_target_address: int = FIXED_TARGET_ADDRESS):
    """Predict the exact device-checked layout command from validated setup state."""
    layout = layout_for_base(mapped_base, shift, stride, pre_rotation, bias,
                             fixed_target=fixed_target,
                             matched_predecessor=matched_predecessor,
                             history_order=history_order,
                             fixed_target_address=fixed_target_address)
    return layout, expected_host_go_command(layout)


def run(args: argparse.Namespace) -> dict:
    if args.output.exists():
        raise FileExistsError(args.output)
    setup_only = bool(getattr(args, "setup_only", False))
    profile, caps_token, fixed_target = selected_profile(args)
    matched_predecessor = getattr(args, "matched_predecessor", False)
    history_order = getattr(args, "local_history_order", None)
    history_window = getattr(args, "history_window", None)
    runtime_history_prestart_1752 = getattr(args, "runtime_history_window_prestart_1752_crossover", False)
    runtime_history_tx_unlock_rx_fifo_1752 = getattr(
        args, "runtime_history_window_tx_unlock_rx_fifo_1752_crossover", False
    )
    runtime_history_tx_return_rx_fifo_1752 = getattr(
        args, "runtime_history_window_tx_return_rx_fifo_1752_crossover", False
    )
    runtime_history_tx_pre_return_rx_fifo_1752 = getattr(
        args, "runtime_history_window_tx_pre_return_rx_fifo_1752_crossover", False
    )
    runtime_history_tx_pre_unlock_observer_ab_1752 = tx_pre_unlock_observer_configured(args)
    runtime_history_state_registers_post_result_1752 = runtime_history_state_registers_post_result(args)
    runtime_history_state_registers_post_result_ceil_delay_1752 = runtime_history_state_registers_post_result_ceil_delay(args)
    runtime_history_descriptor_ownership_1752 = getattr(
        args, "runtime_history_window_descriptor_ownership_1752_crossover", False
    ) or runtime_history_state_registers_configured(args)
    runtime_history_tx_pre_unlock_rx_fifo_1752 = runtime_history_tx_pre_unlock_enabled(args)
    runtime_history_tx_pre_return_rx_fifo_1752 = (
        runtime_history_tx_pre_return_rx_fifo_1752 or runtime_history_tx_pre_unlock_rx_fifo_1752
    )
    runtime_history_tx_return_rx_fifo_1752 = (
        runtime_history_tx_return_rx_fifo_1752 or runtime_history_tx_pre_return_rx_fifo_1752
    )
    runtime_history_tx_unlock_rx_fifo_1752 = (
        runtime_history_tx_unlock_rx_fifo_1752 or runtime_history_tx_return_rx_fifo_1752
    )
    runtime_history_tx_start_rx_fifo_1752 = getattr(
        args, "runtime_history_window_tx_start_rx_fifo_1752_crossover", False
    )
    runtime_history_tx_start_rx_fifo_1752 = (
        runtime_history_tx_start_rx_fifo_1752 or runtime_history_tx_unlock_rx_fifo_1752
    )
    runtime_history_pretx_rx_fifo_1752 = (
        getattr(args, "runtime_history_window_pretx_rx_fifo_1752_crossover", False) or
        runtime_history_tx_start_rx_fifo_1752
    )
    runtime_history_poststart_1752 = (
        getattr(args, "runtime_history_window_poststart_1752_crossover", False) or
        runtime_history_pretx_rx_fifo_1752
    )
    runtime_history_prestart_1752 = runtime_history_prestart_1752 or runtime_history_poststart_1752
    runtime_history_window = (getattr(args, "runtime_history_window_crossover", False) or
                              runtime_history_prestart_1752 or runtime_history_poststart_1752 or
                              runtime_history_pretx_rx_fifo_1752)
    if history_window is not None:
        history_order = history_window
    validate_cell(args.shift, args.stride, args.pre_rotation, args.bias_bytes,
                  fixed_target=fixed_target,
                  matched_predecessor=matched_predecessor,
                  history_order=history_order)
    build, image_sha256 = validate_build(args)
    identity_map = json.loads(args.identity_map.read_text(encoding="utf-8-sig"))
    _, endpoint = flash.enrolled_port(identity_map, args.board_id)
    uart_path = args.output.with_name(args.output.stem + ".uart.jsonl")
    if uart_path.exists():
        raise FileExistsError(uart_path)
    receipt_schema = (
        "s3-psram-op651-runtime-history-state-registers-1752-post-result-rx-done-pointer-capture-ab/1" if
        runtime_history_state_registers_post_result_rx_done_pointer_capture_ab(args) else
        "s3-psram-op651-runtime-history-state-registers-1752-post-result-rx-done-observer-ab/1" if
        runtime_history_state_registers_post_result_rx_done_observer_ab(args) else
        "s3-psram-op651-runtime-history-state-registers-1752-post-result-interrupt-status/1" if
        runtime_history_state_registers_post_result_interrupt_status(args) else
        "s3-psram-op651-runtime-history-state-registers-1752-post-result-strict-idle-rx-reset/1" if
        runtime_history_state_registers_post_result_strict_idle_rx_reset(args) else
        "s3-psram-op651-runtime-history-state-registers-1752-post-result-descriptors/1" if
        runtime_history_state_registers_post_result_descriptors(args) else
        "s3-psram-op651-runtime-history-state-registers-1752-post-result/1" if
        runtime_history_state_registers_post_result_1752 else
        "s3-psram-op651-runtime-history-state-registers-1752/1" if
        runtime_history_state_registers_configured(args) else
        "s3-psram-op651-runtime-history-descriptor-ownership-1752/1" if runtime_history_descriptor_ownership_1752 else
        "s3-psram-op651-runtime-history-tx-pre-unlock-observer-ab-1752/1" if runtime_history_tx_pre_unlock_observer_ab_1752 else
        "s3-psram-op651-runtime-history-tx-pre-unlock-rx-fifo-1752/1" if runtime_history_tx_pre_unlock_rx_fifo_1752 else
        "s3-psram-op651-runtime-history-tx-pre-return-rx-fifo-1752/1" if runtime_history_tx_pre_return_rx_fifo_1752 else
        "s3-psram-op651-runtime-history-tx-return-rx-fifo-1752/1" if runtime_history_tx_return_rx_fifo_1752 else
        "s3-psram-op651-runtime-history-tx-unlock-rx-fifo-1752/2" if runtime_history_tx_unlock_rx_fifo_1752 else
        "s3-psram-op651-runtime-history-tx-start-rx-fifo-1752/1" if runtime_history_tx_start_rx_fifo_1752 else
        "s3-psram-op651-runtime-history-pretx-rx-fifo-1752/1" if runtime_history_pretx_rx_fifo_1752 else
        "s3-psram-op651-runtime-history-poststart-1752/1" if runtime_history_poststart_1752 else
        "s3-psram-op651-runtime-history-prestart-1752/1" if runtime_history_prestart_1752 else
        "s3-psram-op651-runtime-history-window-crossover/1" if runtime_history_window else
        "s3-psram-op651-head-pitch-window/1" if history_window == "head" else
        "s3-psram-op651-history-window-relocation/1" if history_window else
        "s3-psram-op651-local-history-order-crossover/1" if history_order else
        "s3-psram-op651-fixed-target-prefix-crossover/1" if fixed_target else
        "s3-psram-op651-prefix-crossover/1"
    )
    result = {
        "schema": receipt_schema,
        "board_id": args.board_id,
        "port": endpoint.device,
        "profile": profile,
        "matched_predecessor_control": matched_predecessor,
        **history_control_flags(args),
        "image_sha256": image_sha256,
        "build_receipt_sha256": hashlib.sha256(args.build_receipt.read_bytes()).hexdigest().upper(),
        "configuration": {
            "shift": args.shift,
            "stride": args.stride,
            "pre_boundary_rotation": args.pre_rotation,
            "operation_651_bias_bytes": args.bias_bytes,
            "mapped_operation_count": PREFIX_OPERATION_COUNT,
            "fixed_operation_652_address": (f"0x{args.fixed_target_address:08x}"
                                              if fixed_target else None),
            "tx_pre_unlock_observer": getattr(args, "tx_pre_unlock_observer", None),
            "rx_done_observer": getattr(args, "rx_done_observer", None),
            "rx_done_pointer_capture": getattr(args, "rx_done_pointer_capture", None),
            "post_result_gdma_snapshot_requested_ms": (
                list(POST_RESULT_GDMA_SNAPSHOT_REQUESTS_MS)
                if runtime_history_state_registers_post_result_1752 else None
            ),
            "post_result_gdma_snapshot_timestamp": (
                "device monotonic elapsed time sampled immediately before each task-context GDMA stats read"
                if runtime_history_state_registers_post_result_1752 else None
            ),
        },
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "radio_scope": "radio disabled; no RF receive or transmit; PSRAM GDMA memory copy only",
        "uart_transcript": str(uart_path),
        "firmware_info": None,
        "capabilities": None,
        "runtime_map_ack": None,
        "operation_651_bias_ack": None,
        "operation_651_history_ack": None,
        "operation_651_tx_pre_unlock_observer_ack": None,
        "operation_651_rx_done_observer_ack": None,
        "operation_651_rx_done_pointer_capture_ack": None,
        "setup": None,
        "operation_651_layout": None,
        "setup_only_requested": setup_only,
        "live_target_validation": None,
        "host_go_command": None,
        "host_go_authorization_stage": None,
        "host_ack": None,
        "trials": [],
        "post_result_gdma_snapshots": [],
        "post_result_strict_idle_reset": None,
        "post_reset_gdma_snapshot": None,
        "device_events": [],
        "device_completion_result": "NOT-RUN",
        "copy_integrity_result": "NOT-RUN",
        "safeinfo_before": None,
        "safeinfo_after": None,
        "result": "INCONCLUSIVE",
        "errors": [],
    }
    if runtime_history_tx_unlock_rx_fifo_1752:
        result["configuration"]["target_recalibration"] = {
            "previous_v433_operation_652_address": "0x3c0de4fc",
            "v434_operation_652_address": "0x3c0ee4fc",
            "mapped_base_delta_bytes": 65536,
            "cross_board_setup_match": True,
            "geometry_preserved": {
                "operation_651_rx_split": [0, 1024, 28],
                "operation_652_rx_split": [4, 1024, 24],
                "gap_before_operation_652_bytes": 32,
            },
        }
    if runtime_history_tx_pre_unlock_rx_fifo_1752:
        result["configuration"]["target_recalibration"] = {
            "previous_v436_operation_652_address": "0x3c0ee4fc",
            "v437_initial_operation_652_address": f"0x{RUNTIME_HISTORY_WINDOW_TX_PRE_UNLOCK_FIXED_TARGET_ADDRESS:08x}",
            "pre_dma_layout_guard_required": True,
            "status": "initial registered target; setup-only calibration must match before DMA",
            "geometry_required": {
                "operation_651_rx_split": [0, 1024, 28],
                "operation_652_rx_split": [4, 1024, 24],
                "gap_before_operation_652_bytes": 32,
            },
        }
    elif runtime_history_tx_pre_return_rx_fifo_1752:
        result["configuration"]["target_recalibration"] = {
            "previous_v435_operation_652_address": "0x3c0ee4fc",
            "v436_initial_operation_652_address": f"0x{RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_FIXED_TARGET_ADDRESS:08x}",
            "pre_dma_layout_guard_required": True,
            "status": "initial registered target; setup-only calibration must match before DMA",
            "geometry_required": {
                "operation_651_rx_split": [0, 1024, 28],
                "operation_652_rx_split": [4, 1024, 24],
                "gap_before_operation_652_bytes": 32,
            },
        }
    elif runtime_history_tx_return_rx_fifo_1752:
        result["configuration"]["target_recalibration"] = {
            "previous_v434_operation_652_address": "0x3c0ee4fc",
            "v435_initial_operation_652_address": f"0x{RUNTIME_HISTORY_WINDOW_TX_RETURN_FIXED_TARGET_ADDRESS:08x}",
            "pre_dma_layout_guard_required": True,
            "status": "initial registered target; physical setup must confirm before DMA",
            "geometry_required": {
                "operation_651_rx_split": [0, 1024, 28],
                "operation_652_rx_split": [4, 1024, 24],
                "gap_before_operation_652_bytes": 32,
            },
        }
    if history_order is not None:
        result["configuration"]["history_order"] = history_order
    args.output.parent.mkdir(parents=True, exist_ok=True)
    started_at = time.monotonic()
    last_progress = started_at
    uart_log = uart_path.open("w", encoding="utf-8", newline="\n")
    try:
        import serial

        port = serial.Serial(port=None, baudrate=2_000_000, timeout=0.25,
                             write_timeout=2.0, rtscts=False, dsrdtr=False)
        port.port = endpoint.device
        port.dtr = port.rts = False
        with port:
            time.sleep(1.5)
            port.dtr = port.rts = False
            port.reset_input_buffer()
            write_all(port, b"SAFEINFO?\n")
            safe_before, _ = receive_prefix(port, uart_log, started_at, "SAFEINFO ")
            if safe_before != copybench.SAFEINFO:
                raise ValueError("op-651 prefix firmware is not verified radio-off")
            result["safeinfo_before"] = safe_before

            write_all(port, b"VERSION?\n")
            version_line, _ = receive_prefix(port, uart_log, started_at, "VERSION ")
            result["version"] = version_line
            if profile not in version_line:
                raise ValueError("installed firmware VERSION does not match the enrolled op-651 profile")

            write_all(port, b"INFO?\n")
            _, info = receive_prefix(port, uart_log, started_at, "MCOPY ")
            if not isinstance(info, dict):
                raise ValueError("firmware INFO response is not structured")
            copybench.validate_info(info, profile)
            result["firmware_info"] = info

            write_all(port, b"CAPS?\n")
            caps, _ = receive_prefix(port, uart_log, started_at, "CAPS ")
            result["capabilities"] = caps
            runtime_history_poststart_1752 = getattr(
                args, "runtime_history_window_poststart_1752_crossover", False
            )
            runtime_history_tx_start_rx_fifo_1752 = getattr(
                args, "runtime_history_window_tx_start_rx_fifo_1752_crossover", False
            )
            runtime_history_tx_unlock_rx_fifo_1752 = getattr(
                args, "runtime_history_window_tx_unlock_rx_fifo_1752_crossover", False
            )
            runtime_history_tx_return_rx_fifo_1752 = getattr(
                args, "runtime_history_window_tx_return_rx_fifo_1752_crossover", False
            )
            runtime_history_tx_pre_return_rx_fifo_1752 = getattr(
                args, "runtime_history_window_tx_pre_return_rx_fifo_1752_crossover", False
            )
            runtime_history_tx_pre_unlock_rx_fifo_1752 = runtime_history_tx_pre_unlock_enabled(args)
            runtime_history_tx_pre_return_rx_fifo_1752 = (
                runtime_history_tx_pre_return_rx_fifo_1752 or runtime_history_tx_pre_unlock_rx_fifo_1752
            )
            runtime_history_tx_return_rx_fifo_1752 = (
                runtime_history_tx_return_rx_fifo_1752 or runtime_history_tx_pre_return_rx_fifo_1752
            )
            runtime_history_tx_unlock_rx_fifo_1752 = (
                runtime_history_tx_unlock_rx_fifo_1752 or runtime_history_tx_return_rx_fifo_1752
            )
            runtime_history_tx_start_rx_fifo_1752 = (
                runtime_history_tx_start_rx_fifo_1752 or runtime_history_tx_unlock_rx_fifo_1752
            )
            runtime_history_pretx_rx_fifo_1752 = (
                getattr(args, "runtime_history_window_pretx_rx_fifo_1752_crossover", False) or
                runtime_history_tx_start_rx_fifo_1752
            )
            runtime_history_poststart_1752 = (
                runtime_history_poststart_1752 or runtime_history_pretx_rx_fifo_1752
            )
            runtime_history_prestart_1752 = (
                getattr(args, "runtime_history_window_prestart_1752_crossover", False) or
                runtime_history_poststart_1752
            )
            compact_v4401_caps = getattr(
                args, "runtime_history_window_state_registers_1752_compact_caps_crossover", False
            )
            if runtime_history_state_registers_post_result_rx_done_pointer_capture_ab(args):
                validate_v4450_rx_done_pointer_capture_capabilities(caps, caps_token)
            elif runtime_history_state_registers_post_result_rx_done_observer_ab(args):
                validate_v4440_rx_done_observer_capabilities(caps, caps_token)
            elif runtime_history_state_registers_post_result_interrupt_status(args):
                validate_v4430_post_result_interrupt_status_capabilities(caps, caps_token)
            elif runtime_history_state_registers_post_result_strict_idle_rx_reset(args):
                validate_v4420_post_result_strict_idle_reset_capabilities(caps, caps_token)
            elif runtime_history_state_registers_post_result_descriptors(args):
                validate_v4410_post_result_descriptor_capabilities(caps, caps_token)
            elif runtime_history_state_registers_post_result_state_only(args):
                validate_v4404_post_result_state_only_capabilities(caps, caps_token)
            elif runtime_history_state_registers_post_result_ceil_delay_1752:
                validate_v4403_post_result_capabilities(caps, caps_token)
            elif runtime_history_state_registers_post_result_1752:
                validate_v4402_post_result_capabilities(caps, caps_token)
            elif compact_v4401_caps:
                validate_compact_v4401_capabilities(caps, caps_token)
            elif (caps_token not in caps or "DSTMAP_OP651" not in caps or
                    "OP651BIAS" not in caps or "FRAMEGAP8SRC1P653" not in caps or
                    "OP651ACKPOLL5S" not in caps or
                    (fixed_target and "OP651TARGET652" not in caps) or
                    (history_order is not None and "OP651HISTORY" not in caps) or
                    (runtime_history_poststart_1752 and
                     RUNTIME_HISTORY_WINDOW_PRESTART_1752_CAPS_TOKEN not in caps) or
                    (runtime_history_pretx_rx_fifo_1752 and (
                        RUNTIME_HISTORY_WINDOW_POSTSTART_1752_CAPS_TOKEN not in caps or
                        RUNTIME_HISTORY_WINDOW_PRESTART_1752_CAPS_TOKEN not in caps
                    )) or
                    (runtime_history_tx_start_rx_fifo_1752 and
                     RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_CAPS_TOKEN not in caps) or
                    (runtime_history_tx_unlock_rx_fifo_1752 and
                     RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_CAPS_TOKEN not in caps) or
                    (runtime_history_tx_return_rx_fifo_1752 and
                     RUNTIME_HISTORY_WINDOW_TX_UNLOCK_RX_FIFO_1752_CAPS_TOKEN not in caps) or
                    (runtime_history_tx_pre_return_rx_fifo_1752 and
                     RUNTIME_HISTORY_WINDOW_TX_RETURN_RX_FIFO_1752_CAPS_TOKEN not in caps) or
                    (runtime_history_tx_pre_unlock_rx_fifo_1752 and
                     RUNTIME_HISTORY_WINDOW_TX_PRE_RETURN_RX_FIFO_1752_CAPS_TOKEN not in caps) or
                    (runtime_history_tx_pre_unlock_observer_ab_1752 and "OP651TXPREUNLOCK" not in caps) or
                    "E5920" in caps):
                raise ValueError("firmware capabilities do not expose only the registered acknowledgment-polling prefix workload")

            map_command = f"DSTMAP {args.shift} {args.stride} {args.pre_rotation}"
            write_all(port, (map_command + "\n").encode("ascii"))
            # Keep the textual command/ack exact so accidental profile drift fails closed.
            expected_map_ack = f"DSTMAP OK shift={args.shift} stride={args.stride} pre_rotation={args.pre_rotation}"
            map_ack = receive_command_ack(port, uart_log, started_at, map_command, expected_map_ack)
            result["runtime_map_ack"] = map_ack

            bias_command = f"OP651BIAS {args.bias_bytes}"
            write_all(port, (bias_command + "\n").encode("ascii"))
            expected_bias_ack = f"OP651BIAS OK bytes={args.bias_bytes}"
            bias_ack = receive_command_ack(port, uart_log, started_at, bias_command, expected_bias_ack)
            result["operation_651_bias_ack"] = bias_ack

            if history_order is not None:
                history_command = f"OP651HISTORY {history_order.upper()}"
                write_all(port, (history_command + "\n").encode("ascii"))
                history_ack = receive_command_ack(
                    port, uart_log, started_at, history_command,
                    f"OP651HISTORY OK mode={history_order}")
                result["operation_651_history_ack"] = history_ack

            if runtime_history_tx_pre_unlock_observer_ab_1752:
                observer_state = args.tx_pre_unlock_observer
                observer_enabled = int(observer_state == "enabled")
                observer_command = f"OP651TXPREUNLOCK {observer_enabled}"
                write_all(port, (observer_command + "\n").encode("ascii"))
                observer_ack = receive_command_ack(
                    port, uart_log, started_at, observer_command,
                    f"OP651TXPREUNLOCK OK enabled={observer_enabled} applied_at_idle_install=1 radio_initialized=false",
                )
                result["operation_651_tx_pre_unlock_observer_ack"] = observer_ack

            if runtime_history_state_registers_post_result_rx_done_observer_ab(args):
                observer_enabled = int(args.rx_done_observer == "enabled")
                observer_command = f"OP651RXDONEOBS {observer_enabled}"
                write_all(port, (observer_command + "\n").encode("ascii"))
                observer_ack = receive_command_ack(
                    port, uart_log, started_at, observer_command,
                    f"OP651RXDONEOBS OK enabled={observer_enabled} applied_at_idle_install=1 radio_initialized=false",
                )
                result["operation_651_rx_done_observer_ack"] = observer_ack

            if runtime_history_state_registers_post_result_rx_done_pointer_capture_ab(args):
                pointer_capture_enabled = int(args.rx_done_pointer_capture == "enabled")
                pointer_capture_command = f"OP651RXDONEPTR {pointer_capture_enabled}"
                write_all(port, (pointer_capture_command + "\n").encode("ascii"))
                pointer_capture_ack = receive_command_ack(
                    port, uart_log, started_at, pointer_capture_command,
                    f"OP651RXDONEPTR OK enabled={pointer_capture_enabled} applied_at_idle_install=1 radio_initialized=false",
                )
                result["operation_651_rx_done_pointer_capture_ack"] = pointer_capture_ack

            write_all(port, b"FRAMEGAP8SRC1P653\n")
            benchmark_started = time.monotonic()
            host_go_sent = False
            host_ack_received = False
            setup_base = None
            layout = None
            setup_only_layout_validated = False
            completion_error = None
            done = None
            while done is None:
                if time.monotonic() - last_progress > args.no_progress_timeout_sec:
                    raise TimeoutError("no device progress before the prefix-run deadline")
                try:
                    line = receive_line(port, uart_log, started_at,
                                        min(2.0, args.no_progress_timeout_sec - (time.monotonic() - last_progress)))
                except TimeoutError:
                    continue
                if not line.startswith("MCOPY "):
                    continue
                item = json.loads(line[len("MCOPY "):], object_pairs_hook=copybench.unique_map_record)
                kind = item.get("type")
                last_progress = time.monotonic()
                result["device_events"].append(item)

                if kind == "setup":
                    if result["setup"] is not None:
                        raise ValueError("duplicate op-651 setup event")
                    try:
                        setup_base = validate_setup_event(item, shift=args.shift, stride=args.stride,
                                                          pre_rotation=args.pre_rotation, bias=args.bias_bytes,
                                                          fixed_target=fixed_target,
                                                          matched_predecessor=matched_predecessor,
                                                          history_order=history_order)
                    except ValueError:
                        # The firmware is waiting for this line before any DMA. A wrong
                        # line releases it into its explicit mismatch/error path.
                        write_all(port, b"OP651GO REJECT\n")
                        raise
                    result["setup"] = item
                    if history_window is not None and not setup_only:
                        _predicted_layout, go_command = predicted_host_go_from_setup(
                            setup_base, shift=args.shift, stride=args.stride,
                            pre_rotation=args.pre_rotation, bias=args.bias_bytes,
                            fixed_target=fixed_target,
                            matched_predecessor=matched_predecessor,
                            history_order=history_order,
                            fixed_target_address=(args.fixed_target_address
                                                  if args.fixed_target_address is not None
                                                  else FIXED_TARGET_ADDRESS),
                        )
                        result["host_go_command"] = go_command
                        result["host_go_authorization_stage"] = "validated-setup-prediction"
                        # The device independently compares the complete command against
                        # its live layout before DMA. Send from the already validated
                        # setup address so slow CDC delivery of the layout record cannot
                        # consume the device's five-second acknowledgment window.
                        write_all(port, (go_command + "\n").encode("ascii"))
                        host_go_sent = True

                elif kind == "op651_layout":
                    if result["setup"] is None or result["operation_651_layout"] is not None or result["trials"]:
                        raise ValueError("operation-651 layout arrived outside the pre-DMA gate")
                    try:
                        layout = validate_layout_event(item, shift=args.shift, stride=args.stride,
                                                       pre_rotation=args.pre_rotation, bias=args.bias_bytes,
                                                       fixed_target=(fixed_target and not setup_only),
                                                       matched_predecessor=matched_predecessor,
                                                       history_order=history_order,
                                                       fixed_target_address=(args.fixed_target_address
                                                                             if args.fixed_target_address is not None
                                                                             else FIXED_TARGET_ADDRESS))
                        if layout.mapped_base != setup_base:
                            raise ValueError("setup and layout disagree on the live mapped base address")
                        if fixed_target and not setup_only and layout.op652_address != args.fixed_target_address:
                            raise ValueError("live operation-652 destination differs from the fixed target")
                    except ValueError:
                        # Release the device-side gate only for the post-layout
                        # protocol. v4.27 may already have sent a setup-derived
                        # command; firmware still checks that full command against
                        # its own live layout before any DMA starts.
                        if not host_go_sent:
                            write_all(port, b"OP651GO REJECT\n")
                        raise
                    go_command = expected_host_go_command(layout)
                    if setup_only:
                        result["operation_651_layout"] = item
                        result["host_go_command"] = go_command
                        result["host_go_authorization_stage"] = "withheld-setup-only"
                        result["live_target_validation"] = {
                            "registered_operation_651_address": f"0x{args.fixed_target_address - 1084:08x}",
                            "registered_operation_652_address": f"0x{args.fixed_target_address:08x}",
                            "observed_operation_651_address": f"0x{layout.op651_address:08x}",
                            "observed_operation_652_address": f"0x{layout.op652_address:08x}",
                            "operation_652_matches_registered_target": layout.op652_address == args.fixed_target_address,
                            "operation_651_rx_split": layout.op651_split.as_list(),
                            "operation_652_rx_split": layout.op652_split.as_list(),
                            "gap_before_operation_652_bytes": layout.gap_before_op652,
                            "mapped_base_address": f"0x{layout.mapped_base:08x}",
                        }
                        write_all(port, b"OP651GO REJECT\n")
                        setup_only_layout_validated = True
                    elif history_window is not None:
                        if not host_go_sent or go_command != result["host_go_command"]:
                            raise ValueError("live layout differs from the validated setup-derived host acknowledgment")
                    else:
                        result["host_go_command"] = go_command
                        result["host_go_authorization_stage"] = "validated-live-layout"
                        write_all(port, (go_command + "\n").encode("ascii"))
                        host_go_sent = True
                    result["operation_651_layout"] = item

                elif kind == "op651_ack":
                    if not host_go_sent or host_ack_received:
                        raise ValueError("unsolicited or duplicate operation-651 host acknowledgment")
                    validate_host_ack_event(item, result["host_go_command"])
                    result["host_ack"] = item
                    host_ack_received = True

                elif kind == "trial":
                    if not host_ack_received:
                        raise ValueError("DMA trial began before the exact host layout acknowledgment")
                    if item.get("trial") == 0:
                        if result["trials"]:
                            raise ValueError("duplicate operation-651 baseline trial")
                        validate_prefix_baseline_trial(item)
                        copybench.validate_map_trial(item, copybench.RuntimeMap(
                            args.shift, args.stride, args.pre_rotation))
                    elif item.get("trial") == 1:
                        if len(result["trials"]) != 1:
                            raise ValueError("mapped prefix arrived before a verified baseline")
                        verify_prefix_trial(item, shift=args.shift, stride=args.stride,
                                            pre_rotation=args.pre_rotation, bias=args.bias_bytes,
                                            fixed_target=fixed_target,
                                            matched_predecessor=matched_predecessor,
                                            history_order=history_order,
                                            runtime_history_window_crossover=runtime_history_window)
                    else:
                        raise ValueError("unexpected trial index in the operation-651 specimen")
                    if runtime_history_state_registers_configured(args):
                        validate_state_register_snapshot(item.get("gdma_snapshot"))
                    if runtime_history_state_registers_post_result_rx_done_pointer_capture_ab(args):
                        validate_rx_done_pointer_capture(
                            item.get("gdma_snapshot"),
                            enabled=(getattr(args, "rx_done_pointer_capture", None) == "enabled"),
                        )
                    result["trials"].append(item)

                elif kind == "error":
                    completion_error = item
                    result["device_error"] = item
                    if item.get("stage") == "dma_completion_timeout" and item.get("trial") == 1:
                        if runtime_history_state_registers_configured(args):
                            validate_state_register_snapshot(item.get("gdma_snapshot"))
                        if runtime_history_state_registers_post_result_rx_done_pointer_capture_ab(args):
                            validate_rx_done_pointer_capture(
                                item.get("gdma_snapshot"),
                                enabled=(getattr(args, "rx_done_pointer_capture", None) == "enabled"),
                            )
                        op_index = item.get("operation_index")
                        if type(op_index) is int and 0 <= op_index <= 652:
                            item["global_start_attempt_derived"] = BASELINE_OPERATION_COUNT + op_index + 1
                            result["device_completion_result"] = "DMA_COMPLETION_TIMEOUT_IN_PREFIX"
                            result["copy_integrity_result"] = "INCONCLUSIVE"
                    elif item.get("stage", "").startswith("op651_host_ack"):
                        result["device_completion_result"] = (
                            "PRE_DMA_SETUP_ONLY_REJECTED" if setup_only and setup_only_layout_validated else
                            "DMA_NOT_STARTED_HOST_ACK_REJECTED"
                        )

                elif kind == "done":
                    done = item

                elif kind == "post_result_gdma_snapshot":
                    if not runtime_history_state_registers_post_result_1752:
                        raise ValueError("unexpected post-result GDMA snapshot from a different firmware profile")
                    validate_post_result_gdma_snapshot(
                        item, len(result["post_result_gdma_snapshots"]),
                        require_descriptors=runtime_history_state_registers_post_result_descriptors(args),
                        require_interrupt_status=runtime_history_state_registers_post_result_interrupt_status(args),
                        require_rx_done_observer=runtime_history_state_registers_post_result_rx_done_observer_ab(args),
                        rx_done_observer_enabled=(getattr(args, "rx_done_observer", None) == "enabled"),
                        require_rx_done_pointer_capture=runtime_history_state_registers_post_result_rx_done_pointer_capture_ab(args),
                        rx_done_pointer_capture_enabled=(getattr(args, "rx_done_pointer_capture", None) == "enabled"),
                    )
                    if result["post_result_gdma_snapshots"]:
                        previous_elapsed = result["post_result_gdma_snapshots"][-1]["actual_elapsed_us"]
                        if item["actual_elapsed_us"] < previous_elapsed:
                            raise ValueError("v4.40.2 post-result snapshot times moved backwards")
                    result["post_result_gdma_snapshots"].append(item)

                elif kind == "post_result_strict_idle_reset":
                    if not runtime_history_state_registers_post_result_strict_idle_rx_reset(args):
                        raise ValueError("unexpected strict-idle RX reset from a different firmware profile")
                    if result["post_result_strict_idle_reset"] is not None:
                        raise ValueError("duplicate v4.42.0 strict-idle RX-reset event")
                    validate_post_result_strict_idle_reset(item)
                    result["post_result_strict_idle_reset"] = item

                elif kind == "post_reset_gdma_snapshot":
                    if not runtime_history_state_registers_post_result_strict_idle_rx_reset(args):
                        raise ValueError("unexpected post-reset GDMA snapshot from a different firmware profile")
                    if result["post_reset_gdma_snapshot"] is not None:
                        raise ValueError("duplicate v4.42.0 post-reset GDMA snapshot")
                    validate_post_reset_gdma_snapshot(
                        item,
                        require_interrupt_status=runtime_history_state_registers_post_result_interrupt_status(args),
                        require_rx_done_observer=runtime_history_state_registers_post_result_rx_done_observer_ab(args),
                        rx_done_observer_enabled=(getattr(args, "rx_done_observer", None) == "enabled"),
                        require_rx_done_pointer_capture=runtime_history_state_registers_post_result_rx_done_pointer_capture_ab(args),
                        rx_done_pointer_capture_enabled=(getattr(args, "rx_done_pointer_capture", None) == "enabled"),
                    )
                    result["post_reset_gdma_snapshot"] = item

                else:
                    # Preserve progress, stack, and diagnostic event records verbatim.
                    continue

            result["done"] = done
            if done.get("radio_initialized") is not False:
                raise ValueError("completion record does not preserve the radio-off state")
            if (runtime_history_state_registers_post_result_1752 and
                    len(result["post_result_gdma_snapshots"]) != len(POST_RESULT_GDMA_SNAPSHOT_REQUESTS_MS)):
                raise ValueError("v4.40.2 run did not produce all four ordered post-result GDMA snapshots")
            if (runtime_history_state_registers_post_result_strict_idle_rx_reset(args) and not setup_only and
                    (result["post_result_strict_idle_reset"] is None or
                     result["post_reset_gdma_snapshot"] is None)):
                raise ValueError("v4.42.0 capture did not retain exactly one strict-idle reset and one post-reset sample")
            if completion_error is not None:
                if (setup_only and setup_only_layout_validated and not result["trials"] and
                        completion_error.get("stage") == "op651_host_ack_mismatch"):
                    result["result"] = "SETUP_ONLY_LAYOUT_VALIDATED"
                    result["device_completion_result"] = "PRE_DMA_SETUP_ONLY_REJECTED"
                    result["copy_integrity_result"] = "NOT-APPLICABLE"
                elif completion_error.get("stage") == "dma_completion_timeout" and result["trials"]:
                    result["result"] = "INCONCLUSIVE"
                    result["device_completion_result"] = "DMA_COMPLETION_TIMEOUT_IN_PREFIX"
                    result["copy_integrity_result"] = "INCONCLUSIVE"
                else:
                    result["result"] = "FAIL"
                    if result["device_completion_result"] == "NOT-RUN":
                        result["device_completion_result"] = "DEVICE_ERROR"
                    result["copy_integrity_result"] = "INCONCLUSIVE" if not result["trials"] else "FAIL"
            elif successful_prefix_completion(
                    done, len(result["trials"]), host_ack_received):
                result["result"] = "PASS_PREFIX"
                result["device_completion_result"] = "VERIFIED_PREFIX_THROUGH_OPERATION_652"
                result["copy_integrity_result"] = "PASS_PREFIX"
            else:
                result["result"] = "FAIL"
                result["device_completion_result"] = "INCOMPLETE_OR_FAILED_PREFIX"
                result["copy_integrity_result"] = "FAIL"

            write_all(port, b"SAFEINFO?\n")
            safe_after, _ = receive_prefix(port, uart_log, started_at, "SAFEINFO ", timeout=3.0)
            result["safeinfo_after"] = safe_after
            if safe_after != copybench.SAFEINFO:
                result["result"] = "FAIL"
                result["copy_integrity_result"] = "INCONCLUSIVE"
                result["errors"].append("radio-off SAFEINFO did not verify after the run")

    except Exception as error:
        result["result"] = "FAIL" if not isinstance(error, TimeoutError) else "INCONCLUSIVE"
        result["errors"].append(f"{type(error).__name__}: {error}")
        if result["device_completion_result"] == "NOT-RUN":
            result["device_completion_result"] = "HOST_ERROR_OR_TIMEOUT"
    finally:
        uart_log.close()
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), required=True)
    parser.add_argument("--identity-map", required=True, type=Path)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--build-receipt", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--shift", type=int, choices=(84, 740, 4424, 5068, 5076), default=84)
    parser.add_argument("--stride", type=int, choices=(1084, 1085), required=True)
    parser.add_argument("--pre-rotation", type=int, choices=(0, 4), required=True)
    parser.add_argument("--bias-bytes", type=int, choices=(-1, 0, 1), required=True)
    parser.add_argument("--fixed-target-address", type=lambda value: int(value, 0), default=None,
                        help="require this absolute operation-652 address before DMA; enables v4.24 profile")
    parser.add_argument("--matched-predecessor", action="store_true",
                        help="require the v4.25 matched operation-651 address/split/gap variant")
    parser.add_argument("--local-history-order", choices=("grouped", "alternating"),
                        help="require the v4.26 paired local destination-history schedule")
    parser.add_argument("--history-window", choices=("early", "late", "head"),
                        help="select the grouped pitch block placement")
    parser.add_argument("--runtime-history-window-crossover", action="store_true",
                        help="require the v4.29 same-image runtime head/early/late history control")
    parser.add_argument("--runtime-history-window-prestart-1752-crossover", action="store_true",
                        help="require the v4.30 same-image selector with pre-start GDMA snapshot at attempt 1752")
    parser.add_argument("--runtime-history-window-poststart-1752-crossover", action="store_true",
                        help="require the v4.31 same-image selector with post-start GDMA snapshot at attempt 1752")
    parser.add_argument("--runtime-history-window-pretx-rx-fifo-1752-crossover", action="store_true",
                        help="require the v4.32 same-image selector with one RX FIFO read between the attempt-1752 RX/TX starts")
    parser.add_argument("--runtime-history-window-tx-start-rx-fifo-1752-crossover", action="store_true",
                        help="require the v4.33 same-image selector with RX FIFO status sampled inside TX gdma_start after its hardware start request")
    parser.add_argument("--runtime-history-window-tx-unlock-rx-fifo-1752-crossover", action="store_true",
                        help="require the v4.34 same-image selector with RX FIFO status sampled immediately after the TX channel lock exits")
    parser.add_argument("--runtime-history-window-tx-return-rx-fifo-1752-crossover", action="store_true",
                        help="require the v4.35 same-image selector with RX FIFO status sampled immediately after the staged TX gdma_start() helper returns")
    parser.add_argument("--runtime-history-window-tx-pre-return-rx-fifo-1752-crossover", action="store_true",
                        help="require the v4.36 same-image selector with RX FIFO status sampled immediately before the staged TX gdma_start() helper returns")
    parser.add_argument("--runtime-history-window-tx-pre-unlock-rx-fifo-1752-crossover", action="store_true",
                        help="require the v4.37 same-image selector with an additional RX FIFO sample immediately before TX channel unlock")
    parser.add_argument("--runtime-history-window-tx-pre-unlock-observer-ab-1752-crossover", action="store_true",
                        help="require the v4.38 same-image profile with an idle-only observer enable/disable control")
    parser.add_argument("--runtime-history-window-descriptor-ownership-1752-crossover", action="store_true",
                        help="require the v4.39 same-image profile capturing RX/TX GDMA descriptor lists at attempt 1752")
    parser.add_argument("--runtime-history-window-state-registers-1752-crossover", action="store_true",
                        help="require the v4.40 same-image profile capturing raw RX/TX GDMA state registers in the task snapshot")
    parser.add_argument("--runtime-history-window-state-registers-1752-compact-caps-crossover", action="store_true",
                        help="require the v4.40.1 compact-CAPS variant of the radio-off RX/TX GDMA state-register profile")
    parser.add_argument("--runtime-history-window-state-registers-1752-post-result-crossover", action="store_true",
                        help="require the v4.40.2 compact-CAPS profile with task-context snapshots at 0/10/100/1000 ms after each result")
    parser.add_argument("--runtime-history-window-state-registers-1752-post-result-ceil-delay-crossover", action="store_true",
                        help="require the v4.40.3 compact-CAPS profile with deadline-safe RTOS-tick waits for 0/10/100/1000 ms post-result samples")
    parser.add_argument("--runtime-history-window-state-registers-1752-post-result-state-only-crossover", action="store_true",
                        help="require the v4.40.4 deadline-safe profile with bounded raw/low18 RX/TX post-result state words")
    parser.add_argument("--runtime-history-window-state-registers-1752-post-result-descriptors-crossover", action="store_true",
                        help="require the v4.41.0 deadline-safe profile with compact completed/active RX/TX descriptor snapshots at each post-result delay")
    parser.add_argument("--runtime-history-window-state-registers-1752-post-result-strict-idle-rx-reset-crossover", action="store_true",
                        help="require v4.42.0 delayed descriptor capture and one selected RX reset through the documented strict-idle API")
    parser.add_argument("--runtime-history-window-state-registers-1752-post-result-interrupt-status-crossover", action="store_true",
                        help="require v4.43.0 interrupt enable/pending masks and RX/TX EOF callback counters in the delayed snapshots; radio remains disabled")
    parser.add_argument("--runtime-history-window-state-registers-1752-post-result-rx-done-observer-ab-crossover", action="store_true",
                        help="require v4.44.0's bounded, idle-configured RX_DONE callback observer layered on the v4.43.0 radio-off post-result profile")
    parser.add_argument("--runtime-history-window-state-registers-1752-post-result-rx-done-pointer-capture-ab-crossover", action="store_true",
                        help="require v4.45.0's bounded attempt-1/1752 raw RX descriptor-pointer capture layered on the radio-off RX_DONE observer")
    parser.add_argument("--rx-done-observer", choices=("enabled", "disabled"),
                        help="v4.44.0 RX_DONE observer A/B state; disabled is the matched same-image control")
    parser.add_argument("--rx-done-pointer-capture", choices=("enabled", "disabled"),
                        help="v4.45.0 pointer-register capture A/B; keep --rx-done-observer enabled in both arms")
    parser.add_argument("--tx-pre-unlock-observer", choices=("enabled", "disabled"),
                        help="v4.38/v4.39 pre-unlock FIFO observer state; v4.39 requires disabled")
    parser.add_argument("--setup-only", action="store_true",
                        help="validate the live pre-DMA setup/layout, send a deliberate reject, and record addresses without authorizing DMA")
    parser.add_argument("--no-progress-timeout-sec", type=float, default=60.0)
    args = parser.parse_args()
    receipt = run(args)
    print(json.dumps({"result": receipt["result"],
                      "device_completion_result": receipt["device_completion_result"],
                      "trials": len(receipt["trials"]),
                      "errors": receipt["errors"]}, separators=(",", ":")))
    return 0 if receipt["result"] in {"PASS_PREFIX", "SETUP_ONLY_LAYOUT_VALIDATED"} else 1


if __name__ == "__main__":
    raise SystemExit(main())

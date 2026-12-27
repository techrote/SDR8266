#!/usr/bin/env python3
"""Preregister the v4.33 RX FIFO read inside TX gdma_start at attempt 1752."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v432_pretx_rx_fifo_1752 as v432  # noqa: E402


PROFILE = (
    "s3-quad-psram-copybench-4.33.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control"
)


def build_plan() -> dict:
    result = v432.build_plan()
    result["schema"] = "sdr8266.s3-v433-runtime-history-tx-start-rx-fifo-1752-plan.v1"
    result["candidate_profile"] = PROFILE
    result["tx_start_rx_fifo_snapshot_contract"] = {
        "capture_point": (
            "inside TX gdma_start(), immediately after gdma_hal_start_with_desc() writes the TX start "
            "state and before the TX channel critical section exits"
        ),
        "current_start_attempt": 1752,
        "completed_start_attempts_before": 1751,
        "sample_stage": 2,
        "sample_stage_name": "after_tx_hardware_start_before_channel_unlock",
        "fields": ["rx_fifo_status", "rx_start_result", "tx_start_result"],
        "register_access": "one read of RX INFIFO_STATUS on the paired RX channel; no status clear or descriptor-memory access",
        "timing_limit": (
            "not atomic at the hardware start edge; the FIFO may advance between the TX start write and CPU read"
        ),
        "storage": "raw value captured inside gdma_start and serialized after the call returns",
        "scope": "ESP32-S3-only debug API used only on attempt 1752 in the radio-off memory-copy experiment",
    }
    result["post_start_snapshot_contract"] = {
        **result["post_start_snapshot_contract"],
        "sample_stage": 3,
        "sample_stage_name": "after_both_start_calls_return",
        "preceding_sample": "the RX FIFO read inside TX gdma_start at stage 2",
    }
    result["primary_outcomes"] = [
        "PASS_PREFIX with deterministic mapped CRC and intact prefix/trailing canaries",
        "INCONCLUSIVE on the bounded op-652 timeout, with pre-start, pre-TX, inside-TX-start, and after-both states retained",
    ]
    result["execution_controls"] = [
        "Use the exact same v4.33 image SHA-256 in all twelve cells; only OP651HISTORY mode changes.",
        "Verify radio-off IQTEL2 preflight before each app-only candidate flash.",
        "Validate the live setup, mapped base, fixed targets, RX splits, 32-byte gap, and exact GO acknowledgment before mapped DMA.",
        "Retain v4.30 pre-start, v4.32 pre-TX, v4.33 inside-TX-start, and after-both samples at attempt 1752.",
        "The inside-TX read is enabled only for attempt 1752 and only in the registered ESP32-S3 diagnostic profile.",
        "Restore the enrolled radio-off IQTEL2 application after every cell and verify SAFEINFO radio=off.",
        "Run both six-cell palindromic schedules in the preregistered order; do not reorder based on interim results.",
        "Treat each added register read as instrumentation that may perturb asynchronous timing.",
        "Do not claim full-epoch completion or infer causality from sampled register state.",
    ]
    result["next_discriminator"] = (
        "Compare the same RX FIFO register immediately before TX start, just after the TX hardware start write "
        "inside gdma_start, and after both calls return. If the history split is already visible inside gdma_start, "
        "it is present by the hardware start write; if it appears only after return, investigate the unlock/return "
        "and asynchronous interval. Neither outcome alone identifies cause."
    )
    return result


def render_markdown(plan: dict) -> str:
    inside = plan["tx_start_rx_fifo_snapshot_contract"]
    post = plan["post_start_snapshot_contract"]
    return f"""# v4.33 attempt-1752 TX-start RX FIFO plan

Candidate profile: `{PROFILE}`.

The radio-off image retains the v4.30 pre-start snapshot, the v4.32 one-read
sample after RX start and before TX start, and the after-both register set. It
adds one read of RX `INFIFO_STATUS` {inside['capture_point']}. This stage
{inside['sample_stage']} sample records the RX FIFO state together with the RX
and TX start results after the call returns. The after-both snapshot is stage
{post['sample_stage']}.

The v4.32 comparison found identical empty RX FIFO state immediately before
TX start, followed by a history-linked difference after both start calls. The
extra inside-call sample tests when that state becomes visible. It does not
prove that a state transition caused the separate head-history timeout, and
the added MMIO read may perturb the sequence.

Timing limit: {inside['timing_limit']}.

The two boards retain the same six-cell palindromic schedules, fixed mapped
targets, independent layout oracle, radio-off preflight, and per-cell IQTEL2
restore. The experiment remains a synthetic memory-to-quad-PSRAM copy test;
radio initialization and RF operation are absent.

Next discriminator: {plan['next_discriminator']}
"""


def main() -> int:
    plan = build_plan()
    output = ROOT / "evidence" / "offline" / "s3-psram-copybench-20261203-v433-tx-start-rx-fifo-1752-plan"
    output.with_suffix(".json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(plan), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

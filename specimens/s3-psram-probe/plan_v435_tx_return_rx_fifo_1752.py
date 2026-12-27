#!/usr/bin/env python3
"""Preregister the v4.35 RX FIFO read immediately after the staged TX start helper returns."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v434_tx_unlock_rx_fifo_1752 as v434  # noqa: E402


PROFILE = (
    "s3-quad-psram-copybench-4.35.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-return-rx-fifo-1752-capture-v3.13-control"
)
EXPECTED_OPERATION_651 = "0x3c0ee0c0"
EXPECTED_OPERATION_652 = "0x3c0ee4fc"


def build_plan() -> dict:
    result = v434.build_plan()
    result["schema"] = "sdr8266.s3-v435-runtime-history-tx-return-rx-fifo-1752-plan.v1"
    result["candidate_profile"] = PROFILE
    result["fixed_operation_651_address"] = EXPECTED_OPERATION_651
    result["fixed_operation_652_address"] = EXPECTED_OPERATION_652
    result["target_recalibration"] = {
        "reason": (
            "v4.35 initially inherits the v4.34 fixed target. Its mapped allocation base must be observed "
            "on both boards and matched to the complete registered RX split/gap geometry before any DMA."
        ),
        "v434_operation_651": "0x3c0ee0c0",
        "v434_operation_652": "0x3c0ee4fc",
        "v435_initial_operation_651": EXPECTED_OPERATION_651,
        "v435_initial_operation_652": EXPECTED_OPERATION_652,
        "pre_dma_guard_required": True,
        "preserved_geometry": {
            "operation_651_rx_split": [0, 1024, 28],
            "operation_652_rx_split": [4, 1024, 24],
            "gap_before_operation_652_bytes": 32,
            "destination_allocation_bytes": 1197432,
            "psram_free_after_alloc_bytes": 897680,
        },
        "calibration_scope": (
            "No v4.35 physical setup has been run yet. The registered target is provisional until a setup-only "
            "pre-DMA check confirms matching mapping on S3-A and S3-B."
        ),
        "interpretation": (
            "If the v4.35 base moves, retain the guarded rejection and register a new same-image target only "
            "after both boards reproduce the full layout. Do not infer cross-version absolute-address equivalence."
        ),
    }
    result["tx_return_rx_fifo_snapshot_contract"] = {
        "capture_point": (
            "immediately after gdma_start_with_rx_fifo_status_staged() returns successfully to its caller, "
            "before caller-side snapshot construction and debug-lock bookkeeping"
        ),
        "current_start_attempt": 1752,
        "completed_start_attempts_before": 1751,
        "sample_stage": 4,
        "sample_stage_name": "after_staged_tx_start_helper_returns",
        "fields": ["rx_fifo_status", "rx_start_result", "tx_start_result"],
        "register_access": (
            "one read of paired RX INFIFO_STATUS in the first caller-side successful TX-start block; "
            "no status clear or descriptor-memory access"
        ),
        "timing_limit": (
            "the sample is after the TX channel lock exit and function return; hardware can advance before the read"
        ),
        "storage": "capture the raw FIFO value before snapshot construction; serialize through attempt-1752 debug stats",
        "scope": "ESP32-S3-only debug API used only on attempt 1752 in the radio-off memory-copy experiment",
    }
    result["post_start_snapshot_contract"] = {
        **result["post_start_snapshot_contract"],
        "sample_stage": 5,
        "sample_stage_name": "after_both_start_calls_return",
        "preceding_sample": "caller-return RX FIFO read at stage 4",
    }
    result["primary_outcomes"] = [
        "PASS_PREFIX with deterministic mapped CRC and intact prefix/trailing canaries",
        "INCONCLUSIVE on bounded op-652 timeout, retaining pre-start through after-both snapshots",
        "PREFLIGHT_BLOCKED_NO_WRITE if enrolled radio-off identity or recovery checks fail",
    ]
    result["execution_controls"] = [
        "Use one exact v4.35 image SHA-256 across all cells; change only OP651HISTORY mode.",
        "Verify enrolled radio-off IQTEL2 state before each app-only candidate flash.",
        "Run a setup-only calibration on each board first; require exact mapped target, splits, gap, and allocation before DMA authorization.",
        "Validate the exact GO acknowledgment and live layout before each mapped DMA prefix.",
        "Retain v4.30 pre-start, v4.32 pre-TX, v4.33 inside-TX-start, v4.34 post-unlock, v4.35 caller-return, and after-both samples at attempt 1752.",
        "Keep the new RX FIFO read opt-in and disabled in ordinary firmware profiles.",
        "Restore the enrolled radio-off IQTEL2 application after every cell and verify SAFEINFO radio=off.",
        "Use both registered six-cell palindromic schedules without reordering interim results.",
        "Treat every added register read as a timing perturbation and do not infer causality from sampled state.",
    ]
    result["next_discriminator"] = (
        "Compare stage 2 inside TX start, stage 3 after unlock, stage 4 after the helper returns, and stage 5 after both "
        "start calls plus the caller bookkeeping. If the head-history split first appears at stage 4, it is visible "
        "after helper return and before later snapshot reads; if it first appears at stage 5, it develops later in the "
        "callback sequence. FIFO progress and observer MMIO can perturb timing, so neither outcome proves cause."
    )
    return result


def render_markdown(plan: dict) -> str:
    returned = plan["tx_return_rx_fifo_snapshot_contract"]
    post = plan["post_start_snapshot_contract"]
    target = plan["target_recalibration"]
    return f"""# v4.35 attempt-1752 caller-return RX FIFO plan

Candidate profile: `{PROFILE}`.

## Target gate

The initial v4.35 target inherits v4.34 operation 651 `{target['v434_operation_651']}` and operation 652
`{target['v434_operation_652']}`. The v4.35 image has not yet been setup-calibrated on either board. Confirm
the mapped base and full split/gap geometry on S3-A and S3-B before any mapped DMA. A mismatch must stop at
the host pre-DMA guard, be retained, and be followed by an explicitly registered rebase.

## New sample

The radio-off image retains the pre-start, pre-TX, inside-TX-start, post-unlock and after-both reads. It adds
one read `{returned['capture_point']}`. This is stage {returned['sample_stage']}; the existing after-both
snapshot is stage {post['sample_stage']}.

The additional sample distinguishes whether head-history state has changed by the time the staged TX start
helper returns, or only during later caller bookkeeping and snapshot collection. It is temporal localization
only: FIFO progress between reads and MMIO observer effects prevent causal attribution.

All cells remain radio-off internal-memory-to-quad-PSRAM GDMA copies. The paired board schedules, exact
firmware identity, preflight, target guard, per-cell baseline restoration and bounded prefix remain in force.

Next discriminator: {plan['next_discriminator']}
"""


def main() -> int:
    plan = build_plan()
    output = ROOT / "evidence" / "offline" / "s3-psram-copybench-20261203-v435-tx-return-rx-fifo-1752-plan"
    output.with_suffix(".json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(plan), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

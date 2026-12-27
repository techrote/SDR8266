#!/usr/bin/env python3
"""Preregister the v4.34 RX FIFO read immediately after TX-channel unlock."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v433_tx_start_fifo_1752 as v433  # noqa: E402


PROFILE = (
    "s3-quad-psram-copybench-4.34.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-unlock-rx-fifo-1752-capture-v3.12-control"
)


def build_plan() -> dict:
    result = v433.build_plan()
    result["schema"] = "sdr8266.s3-v434-runtime-history-tx-unlock-rx-fifo-1752-plan.v2"
    result["candidate_profile"] = PROFILE
    result["fixed_operation_651_address"] = "0x3c0ee0c0"
    result["fixed_operation_652_address"] = "0x3c0ee4fc"
    result["target_recalibration"] = {
        "reason": "The v4.34 capture state moved the live mapped destination base by one 64 KiB page on both enrolled boards.",
        "v433_mapped_base": "0x3c031c24",
        "v434_mapped_base_on_s3_a_and_s3_b": "0x3c041c24",
        "delta_bytes": 65536,
        "v433_registered_operation_651": "0x3c0de0c0",
        "v433_registered_operation_652": "0x3c0de4fc",
        "v434_rebased_operation_651": "0x3c0ee0c0",
        "v434_rebased_operation_652": "0x3c0ee4fc",
        "preserved_geometry": {
            "operation_651_rx_split": [0, 1024, 28],
            "operation_652_rx_split": [4, 1024, 24],
            "gap_before_operation_652_bytes": 32,
            "destination_allocation_bytes": 1197432,
            "psram_free_after_alloc_bytes": 897680,
        },
        "calibration_scope": "Two v4.34 setup-only attempts stopped at the host pre-DMA fixed-target guard; both candidate restores passed. No GDMA copy ran.",
        "interpretation": "The absolute target is rebased for v4.34 while cache phase, transaction split, gap, buffer size, and mapped layout remain matched across boards. Cross-version absolute-address equivalence is not claimed.",
    }
    result["tx_unlock_rx_fifo_snapshot_contract"] = {
        "capture_point": (
            "immediately after the TX channel critical section exits in "
            "gdma_start_with_rx_fifo_status_staged(), before that function returns"
        ),
        "current_start_attempt": 1752,
        "completed_start_attempts_before": 1751,
        "sample_stage": 3,
        "sample_stage_name": "after_tx_channel_unlock_before_start_function_return",
        "fields": ["rx_fifo_status", "rx_start_result", "tx_start_result"],
        "register_access": "one read of paired RX INFIFO_STATUS after portEXIT_CRITICAL_SAFE; no status clear or descriptor-memory access",
        "timing_limit": (
            "the sample follows the inside-lock read and precedes function return; hardware can advance between reads"
        ),
        "storage": "raw value captured after the TX lock exits and serialized after the callback returns",
        "scope": "ESP32-S3-only debug API used only on attempt 1752 in the radio-off memory-copy experiment",
    }
    result["post_start_snapshot_contract"] = {
        **result["post_start_snapshot_contract"],
        "sample_stage": 4,
        "sample_stage_name": "after_both_start_calls_return",
        "preceding_sample": "the RX FIFO read after TX channel unlock at stage 3",
    }
    result["primary_outcomes"] = [
        "PASS_PREFIX with deterministic mapped CRC and intact prefix/trailing canaries",
        "INCONCLUSIVE on the bounded op-652 timeout, with pre-start, pre-TX, inside-TX-start, post-unlock, and after-both states retained",
    ]
    result["execution_controls"] = [
        "Use the exact same v4.34 image SHA-256 in all twelve cells; only OP651HISTORY mode changes.",
        "Verify radio-off IQTEL2 preflight before each app-only candidate flash.",
        "Validate the live setup, mapped base, fixed targets, RX splits, 32-byte gap, and exact GO acknowledgment before mapped DMA.",
        "Retain v4.30 pre-start, v4.32 pre-TX, v4.33 inside-TX-start, v4.34 post-unlock, and after-both samples at attempt 1752.",
        "The attempt-1752 post-unlock read is opt-in and disabled by default outside this registered ESP32-S3 diagnostic profile.",
        "Restore the enrolled radio-off IQTEL2 application after every cell and verify SAFEINFO radio=off.",
        "Run both six-cell palindromic schedules in the preregistered order; do not reorder based on interim results.",
        "Treat each added register read as instrumentation that may perturb asynchronous timing.",
        "Do not claim full-epoch completion or infer causality from sampled register state.",
    ]
    result["next_discriminator"] = (
        "Compare the inside-lock stage 2 value, post-unlock stage 3 value, and after-both stage 4 value. "
        "If the head-history split is visible at stage 3, the split develops between the two reads across TX lock exit; "
        "if it remains uniform at stage 3 and separates at stage 4, it develops later before the callback snapshot. "
        "Neither outcome alone identifies cause."
    )
    return result


def render_markdown(plan: dict) -> str:
    inside = plan["tx_start_rx_fifo_snapshot_contract"]
    unlock = plan["tx_unlock_rx_fifo_snapshot_contract"]
    post = plan["post_start_snapshot_contract"]
    rebase = plan["target_recalibration"]
    return f"""# v4.34 attempt-1752 post-unlock RX FIFO plan

Candidate profile: `{PROFILE}`.

## Fixed-target recalibration

The first v4.34 setup-only attempts on S3-A and S3-B reported mapped base
`{rebase['v434_mapped_base_on_s3_a_and_s3_b']}`, one 64 KiB page above the v4.33
base `{rebase['v433_mapped_base']}`. Both stopped at the host pre-DMA guard
because the inherited operation-652 target was stale. Candidate restore passed
on each board; no GDMA copy ran. The revised v4.34 target is
`{rebase['v434_rebased_operation_652']}` (operation 651:
`{rebase['v434_rebased_operation_651']}`). RX split, gap, buffer allocation,
and reported free PSRAM are unchanged. This keeps the v4.34 board comparison
matched; it does not claim the absolute address matches v4.33.

The radio-off image retains the v4.30 pre-start, v4.32 pre-TX, v4.33 inside-
TX-start, and after-both samples. It adds one RX `INFIFO_STATUS` read
{unlock['capture_point']}. That stage {unlock['sample_stage']} read follows
the v4.33 stage {inside['sample_stage']} inside-lock read; the existing
after-both snapshot becomes stage {post['sample_stage']}.

This is a narrow temporal discriminator. The v4.33 stage-2 read was uniformly
24 bytes/full, while the later after-both read was head 20 bytes/not-full and
early/late 24 bytes/full. The new read tests whether the state split is already
visible at TX unlock. FIFO progress can occur between reads, and the additional
MMIO access can perturb the operation; this cannot prove causality.

The paired boards retain the same six-cell palindromic schedules, fixed mapped
targets, independent layout oracle, radio-off preflight, and per-cell IQTEL2
restore. The experiment remains a synthetic memory-to-quad-PSRAM copy test;
radio initialization and RF operation are absent.

Next discriminator: {plan['next_discriminator']}
"""


def main() -> int:
    plan = build_plan()
    output = ROOT / "evidence" / "offline" / "s3-psram-copybench-20261203-v434-tx-unlock-rx-fifo-1752-rebased-target-plan"
    output.with_suffix(".json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(plan), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

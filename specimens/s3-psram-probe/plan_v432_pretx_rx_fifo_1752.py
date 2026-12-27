#!/usr/bin/env python3
"""Preregister the v4.32 attempt-1752 RX FIFO sample between RX and TX start."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v431_runtime_history_poststart_1752 as v431  # noqa: E402


PROFILE = (
    "s3-quad-psram-copybench-4.32.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control"
)


def build_plan() -> dict:
    plan = v431.build_plan()
    plan["schema"] = "sdr8266.s3-v432-runtime-history-pretx-rx-fifo-1752-plan.v1"
    plan["candidate_profile"] = PROFILE
    plan["pre_tx_rx_fifo_snapshot_contract"] = {
        "capture_point": (
            "immediately after the RX gdma_start() call returns for attempt 1752 and before "
            "the TX gdma_start() call"
        ),
        "current_start_attempt": 1752,
        "completed_start_attempts_before": 1751,
        "sample_stage": 1,
        "sample_stage_name": "after_rx_start_before_tx_start",
        "fields": ["rx_start_result", "rx_fifo_status"],
        "register_access": "one read of RX INFIFO_STATUS; no status clear or descriptor-memory access",
        "storage": "sample locally before TX start; serialize after both starts return",
    }
    plan["post_start_snapshot_contract"] = {
        **v431.build_plan()["post_start_snapshot_contract"],
        "sample_stage": 2,
        "sample_stage_name": "after_both_start_calls_return",
        "preceding_sample": "the one-read RX INFIFO_STATUS sample at stage 1",
    }
    plan["primary_outcomes"] = [
        "PASS_PREFIX with deterministic mapped CRC and intact prefix/trailing canaries",
        "INCONCLUSIVE on the bounded op-652 timeout, with pre-start, pre-TX, and after-both states retained",
    ]
    plan["execution_controls"] = [
        "Use the exact same v4.32 image SHA-256 in all twelve cells; only OP651HISTORY mode changes.",
        "Verify radio-off IQTEL2 preflight before each app-only candidate flash.",
        "Validate the live setup, mapped base, fixed targets, RX splits, 32-byte gap, and exact GO acknowledgment before mapped DMA.",
        "Retain the v4.30 pre-start sample, v4.32 one-read pre-TX sample, and v4.32 after-both snapshot at attempt 1752.",
        "Restore the enrolled radio-off IQTEL2 application after every cell and verify SAFEINFO radio=off.",
        "Run both six-cell palindromic schedules in the preregistered order; do not reorder based on interim results.",
        "Treat the extra pre-TX register read as instrumentation that may perturb asynchronous timing.",
        "Do not claim full-epoch completion or infer causality from sampled register state.",
    ]
    plan["next_discriminator"] = (
        "If the RX L1 FIFO state already separates head from early/late after RX start and before TX start, "
        "the history association is present before TX submission returns. If it separates only in the after-both "
        "snapshot, investigate the TX-start interval or the asynchronous sampling delay. Neither result establishes cause."
    )
    return plan


def render_markdown(plan: dict) -> str:
    base = v431.render_markdown(plan).replace(
        "# v4.31 same-image runtime history and attempt-1752 post-start snapshot plan",
        "# v4.32 same-image runtime history and attempt-1752 pre-TX RX FIFO plan",
    )
    pre_tx = plan["pre_tx_rx_fifo_snapshot_contract"]
    post = plan["post_start_snapshot_contract"]
    return base + f"""

## Single-register sample between channel starts

The candidate retains the v4.30 pre-start record and the v4.31 after-both
register set. It adds one read of RX INFIFO_STATUS immediately after RX
gdma_start() returns and before TX gdma_start() is called. This pre-TX record
uses stage {pre_tx['sample_stage']} ({pre_tx['sample_stage_name']}) and stores
the RX start result with the raw register value. The existing full snapshot
uses stage {post['sample_stage']} ({post['sample_stage_name']}). The one-read
sample is kept locally until after TX start so only one register read is added
between start calls.

The observed v4.31 history association motivates this localization test. It
does not predict that the added read will leave the later timeout unchanged;
the full counterbalanced physical schedule will measure that.
"""


def main() -> int:
    plan = build_plan()
    output = ROOT / "evidence" / "offline" / "s3-psram-copybench-20261203-v432-pretx-rx-fifo-1752-plan"
    output.with_suffix(".json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(plan), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

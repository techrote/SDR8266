#!/usr/bin/env python3
"""Preregister the v4.31 same-image attempt-1752 post-start snapshot crossover."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import plan_v430_runtime_history_prestart_1752 as v430  # noqa: E402


PROFILE = (
    "s3-quad-psram-copybench-4.31.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-poststart-1752-capture-v3.9-control"
)


def build_plan() -> dict:
    plan = v430.build_plan()
    plan["schema"] = "sdr8266.s3-v431-runtime-history-poststart-1752-plan.v1"
    plan["candidate_profile"] = PROFILE
    plan["post_start_snapshot_contract"] = {
        "capture_point": (
            "after both gdma_start() calls return for global start attempt 1752, "
            "before RX/TX start-result counters are committed"
        ),
        "current_start_attempt": 1752,
        "completed_start_attempts_before": 1751,
        "sample_stage": 1,
        "sample_stage_name": "after_both_start_calls_return",
        "start_results": ["rx_start_result", "tx_start_result"],
        "retained_pre_start_record": "attempt 1752; same fields sampled immediately before RX/TX start",
        "retained_existing_slots": [1755, 1757, 2854],
        "fields": v430.build_plan()["pre_start_snapshot_contract"]["fields"],
        "expected_state_values": "measure; preregistration predicts no cause or register value",
    }
    plan["primary_outcomes"] = [
        "PASS_PREFIX with deterministic mapped CRC and intact prefix/trailing canaries",
        "INCONCLUSIVE on the bounded op-652 timeout, with both pre-start and post-start GDMA states retained",
    ]
    plan["execution_controls"] = [
        "Use the exact same v4.31 image SHA-256 in all twelve cells; only OP651HISTORY mode changes.",
        "Verify radio-off IQTEL2 preflight before each app-only candidate flash.",
        "Validate the live setup, mapped base, fixed targets, RX splits, 32-byte gap, and exact GO acknowledgment before mapped DMA.",
        "Retain both the v4.30 pre-start snapshot and v4.31 post-start snapshot for attempt 1752.",
        "Restore the enrolled radio-off IQTEL2 application after every cell and verify SAFEINFO radio=off.",
        "Run both six-cell palindromic schedules in the preregistered order; do not reorder based on interim results.",
        "Do not claim full-epoch completion or infer causality from sampled register state.",
    ]
    plan["next_discriminator"] = (
        "If pre-start values remain identical but post-start values differ by history, "
        "design one narrower follow-up around the differing field and the RX/TX start ordering. "
        "If they remain identical, move the observation to the earliest asynchronous completion/ISR transition."
    )
    return plan


def render_markdown(plan: dict) -> str:
    base = v430.render_markdown(plan).replace(
        "# v4.30 same-image runtime history and attempt-1752 snapshot plan",
        "# v4.31 same-image runtime history and attempt-1752 post-start snapshot plan",
    )
    contract = plan["post_start_snapshot_contract"]
    fields = "\n".join(f"- {field}" for field in contract["fields"])
    return base + f"""

## Immediate post-start capture

The v4.31 image retains the attempt-1752 pre-start snapshot and adds one
read-only register capture after both RX and TX gdma_start() calls return,
before the start-result counters are committed. The sample reports both start
return codes and uses stage {contract['sample_stage']}
({contract['sample_stage_name']}). It adds no register clears and does not
inspect descriptor memory.

Captured state:

{fields}

The comparison is a localization measurement. Any mode-linked difference is
an association and does not establish that the differing field caused the
timeout.
"""


def main() -> int:
    plan = build_plan()
    output = ROOT / "evidence" / "offline" / "s3-psram-copybench-20261203-v431-runtime-history-poststart-1752-plan"
    output.with_suffix(".json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(plan), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

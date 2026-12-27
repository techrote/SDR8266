#!/usr/bin/env python3
"""Preregister the v4.30 same-image runtime-history snapshot discriminator."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import plan_v429_runtime_history_window as v429  # noqa: E402


PROFILE = (
    "s3-quad-psram-copybench-4.30.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-prestart-1752-capture-v3.8-control"
)


def build_plan() -> dict:
    plan = v429.build_plan()
    plan["schema"] = "sdr8266.s3-v430-runtime-history-prestart-1752-plan.v1"
    plan["candidate_profile"] = PROFILE
    plan["pre_start_snapshot_contract"] = {
        "capture_point": "inside gdma_start immediately before submitting the RX and TX operation-652 links",
        "current_start_attempt": 1752,
        "completed_start_attempts_before": 1751,
        "array_order": [1752, 1755, 1757, 2854],
        "retained_existing_slots": [1755, 1757, 2854],
        "fields": [
            "RX/TX raw and masked interrupt status",
            "RX/TX success/error EOF descriptor addresses",
            "RX/TX interrupt enables and FIFO status",
            "external-memory reject status and address",
            "RX/TX link heads and prefetched descriptors",
            "RX/TX descriptor FSM parked state",
            "RX/TX transaction mount result",
            "driver FSM state",
        ],
        "expected_state_values": "measure; preregistration does not predict a cause or register value",
    }
    plan["primary_outcomes"] = [
        "PASS_PREFIX with deterministic mapped CRC and intact prefix/trailing canaries",
        "INCONCLUSIVE on the bounded op-652 timeout, with the attempt-1752 pre-start snapshot and terminal GDMA state retained",
    ]
    plan["execution_controls"] = [
        "Use the exact same v4.30 image SHA-256 in all twelve cells; only OP651HISTORY mode changes.",
        "Verify radio-off IQTEL2 preflight before each app-only candidate flash.",
        "Validate the live setup, mapped base, fixed targets, RX splits, 32-byte gap, and exact GO acknowledgment before mapped DMA.",
        "Restore the enrolled radio-off IQTEL2 application after every cell and verify SAFEINFO radio=off.",
        "Run both six-cell palindromic schedules in the preregistered order; do not reorder based on interim results.",
        "Require the pre-start array to contain a valid attempt-1752 record followed by the three retained slots.",
        "Do not claim full-epoch completion or infer a hardware mechanism from this bounded-prefix comparison.",
    ]
    plan["next_discriminator"] = (
        "Compare the immediately-before-start register state at attempt 1752 across the repeated head, early, and late histories. "
        "This may distinguish an already-visible register divergence from a change that appears only during the attempt; "
        "it cannot prove causality from one snapshot."
    )
    return plan


def render_markdown(plan: dict) -> str:
    base = v429.render_markdown(plan)
    base = base.replace("# v4.29 same-image runtime history-window plan",
                        "# v4.30 same-image runtime history and attempt-1752 snapshot plan")
    base = base.replace("plan_v429_runtime_history_window.py",
                        "plan_v430_runtime_history_prestart_1752.py")
    contract = plan["pre_start_snapshot_contract"]
    fields = "\n".join(f"- {field}" for field in contract["fields"])
    return base + f"""

## Immediate pre-start capture

The v4.30 image adds a read-only GDMA register snapshot inside `gdma_start`, immediately before global start attempt **1752**, while retaining the existing slots for attempts 1755, 1757, and 2854. The expected array order is `{contract['array_order']}`; the attempt-1752 record must report 1,751 prior start calls.

Captured fields:

{fields}

Register values are measured outcomes. The plan predicts neither a particular state nor a hardware cause. A single snapshot can locate when a divergence is visible; it cannot establish causality.
"""


def main() -> int:
    plan = build_plan()
    output = ROOT / "evidence" / "offline" / "s3-psram-copybench-20261203-v430-runtime-history-prestart-1752-plan"
    output.with_suffix(".json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(plan), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

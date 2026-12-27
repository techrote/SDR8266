#!/usr/bin/env python3
"""Preregister a same-image, counterbalanced three-history prefix comparison."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import plan_v428_head_pitch_window as v428  # noqa: E402


ORDERS = {
    "S3-A": ["head", "early", "late", "late", "early", "head"],
    "S3-B": ["late", "early", "head", "head", "early", "late"],
}
SCHEDULE_FIRST_STEP = {"head": 0, "early": 100, "late": 620}


def build_plan() -> dict:
    schedules = {
        mode: v428.addresses(first_step)
        for mode, first_step in SCHEDULE_FIRST_STEP.items()
    }
    head_plan = v428.build_plan()
    endpoints = {
        mode: {
            "mapped_base_address": f"0x{addresses[0]:08x}",
            "operation_651_address": f"0x{addresses[651]:08x}",
            "operation_652_address": f"0x{addresses[652]:08x}",
            "operation_651_rx_split": v428.split(addresses[651]),
            "operation_652_rx_split": v428.split(addresses[652]),
            "gap_before_operation_652_bytes": addresses[652] - addresses[651] - v428.FRAME_BYTES,
        }
        for mode, addresses in schedules.items()
    }
    if len({(item["mapped_base_address"], item["operation_651_address"],
             item["operation_652_address"], tuple(item["operation_651_rx_split"]),
             tuple(item["operation_652_rx_split"]), item["gap_before_operation_652_bytes"])
            for item in endpoints.values()}) != 1:
        raise ValueError("runtime history schedules must share the fixed map and endpoint geometry")

    changed = {
        f"{left}_vs_{right}": v428.differing_operations(schedules[left], schedules[right])
        for left, right in (("head", "early"), ("head", "late"), ("early", "late"))
    }
    expected_changed = {
        "head_vs_early": list(range(9, 116)),
        "head_vs_late": list(range(9, 636)),
        "early_vs_late": list(range(109, 636)),
    }
    if changed != expected_changed:
        raise ValueError("runtime history address comparisons differ from the independent oracle")

    rows = []
    for board, order in ORDERS.items():
        if len(order) != 6 or any(order.count(mode) != 2 for mode in SCHEDULE_FIRST_STEP):
            raise ValueError(f"{board}: each history must occur exactly twice")
        for repetition, mode in enumerate(order, start=1):
            rows.append({
                "board_id": board,
                "repeat": repetition,
                "history_order": mode,
                "first_pitch_step": SCHEDULE_FIRST_STEP[mode],
                "firmware_image_shared_across_all_cells": True,
                "candidate_flash_and_radio_off_restore_per_cell": True,
            })

    allocation = head_plan["allocation"]
    return {
        "schema": "sdr8266.s3-v429-runtime-history-window-plan.v1",
        "result": "PASS_OFFLINE_RUNTIME_HISTORY_ORACLE",
        "radio_scope": "radio initialization absent; PSRAM GDMA memory-copy prefix only",
        "source_epoch": "bounded operations 0 through 652; no full-epoch claim",
        "candidate_profile": (
            "s3-quad-psram-copybench-4.29.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
            "boundary-dual-reset-extended-epoch-op651-runtime-history-window-crossover-v3.7-control"
        ),
        "history_modes": {
            mode: {
                "first_pitch_step": first,
                "pitch_step_count": 16,
                "pitch_steps": v428.pitches(first)[first:first + 16],
                "widened_1085_count": 8,
                "endpoints": endpoints[mode],
            }
            for mode, first in SCHEDULE_FIRST_STEP.items()
        },
        "common_mapping": {
            "base_shift_bytes": 5068,
            "stride_bytes": 1084,
            "pre_boundary_rotation": 0,
            "operation_651_bias_bytes": 0,
            "mapped_operation_count": 653,
            "destination_allocation_bytes": allocation["capacity_bytes"],
            "destination_allocation_required_bytes": allocation["required_allocation_bytes"],
            "destination_capacity_margin_bytes": allocation["capacity_margin_bytes"],
            "operation_651_address": "0x3c0de0c0",
            "operation_651_rx_split": [0, 1024, 28],
            "operation_652_address": "0x3c0de4fc",
            "operation_652_rx_split": [4, 1024, 24],
            "gap_before_operation_652_bytes": 32,
        },
        "address_history_differences": changed,
        "counterbalanced_execution_order": ORDERS,
        "cells": rows,
        "primary_outcomes": [
            "PASS_PREFIX with deterministic mapped CRC and intact prefix/trailing canaries",
            "INCONCLUSIVE on bounded DMA completion timeout, with exact operation, address, phase, callback, and GDMA snapshot retained",
        ],
        "execution_controls": [
            "Use the exact same candidate image SHA-256 in all twelve cells; only OP651HISTORY mode changes.",
            "Verify radio-off IQTEL2 preflight before each app-only candidate flash.",
            "Validate the live setup, mapped base, both fixed targets, both RX splits, 32-byte gap, and exact GO acknowledgment before mapped DMA.",
            "Restore the enrolled radio-off IQTEL2 application after every cell and verify SAFEINFO radio=off.",
            "Run the six cells on each board in the preregistered palindromic order; do not reorder based on intermediate disposition.",
            "Do not claim full-epoch completion or infer a hardware mechanism from the bounded-prefix outcomes.",
        ],
        "interpretation_scope": (
            "A same-image repeated contrast can test association with these three operation-address histories. "
            "It cannot by itself identify a cache, descriptor, GDMA, PSRAM, or silicon mechanism."
        ),
    }


def render_markdown(plan: dict) -> str:
    rows = "\n".join(
        f"| {cell['board_id']} | {cell['repeat']} | {cell['history_order']} | "
        f"{cell['first_pitch_step']}–{cell['first_pitch_step'] + 15} | same image |"
        for cell in plan["cells"]
    )
    windows = "\n".join(
        f"| {mode} | {data['first_pitch_step']}–{data['first_pitch_step'] + 15} | "
        f"`{data['endpoints']['operation_651_address']}` / "
        f"{'/'.join(map(str, data['endpoints']['operation_651_rx_split']))} | "
        f"`{data['endpoints']['operation_652_address']}` / "
        f"{'/'.join(map(str, data['endpoints']['operation_652_rx_split']))} |"
        for mode, data in plan["history_modes"].items()
    )
    controls = "\n".join(f"- {item}" for item in plan["execution_controls"])
    return f"""# v4.29 same-image runtime history-window plan

**Disposition:** `{plan['result']}`. This is an offline preregistration; no physical result is implied.

The candidate is one radio-off image with runtime-selectable `head`, `early`, and `late` histories. All three retain the same +5,068-byte mapped-base shift, 1,084-byte stride, zero pre-rotation/bias, allocation, operation-651/652 targets, RX splits, and 32-byte gap.

| History | Pitch window | Operation 651 / split | Operation 652 / split |
|---|---:|---|---|
{windows}

Changed address indices are head vs early 9–115, head vs late 9–635, and early vs late 109–635. Endpoints and allocation stay fixed.

## Counterbalanced order

| Board | Repeat | History | Pitch window | Firmware |
|---|---:|---|---:|---|
{rows}

Each board sees every mode twice in a palindromic order, with S3-B using the reverse schedule. Candidate app flash and radio-off baseline restore occur for each cell. All cells must use one identical firmware SHA-256.

{controls}

An identical-image result would strengthen the schedule association relative to the v4.27/v4.28 comparison. It still cannot identify the GDMA, PSRAM, cache, or silicon mechanism, and the run remains a bounded prefix through operation 652.

Regenerate the independent oracle and plan with:

    py specimens/s3-psram-probe/plan_v429_runtime_history_window.py
"""


def main() -> int:
    plan = build_plan()
    output = ROOT / "evidence" / "offline" / "s3-psram-copybench-20261203-v429-runtime-history-window-plan"
    output.with_suffix(".json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(plan), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

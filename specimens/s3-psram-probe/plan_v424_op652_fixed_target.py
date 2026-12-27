#!/usr/bin/env python3
"""Plan a radio-off stride/rotation crossover at one fixed operation-652 address."""

from __future__ import annotations

import json
from pathlib import Path


RAW_ALLOCATION_BASE = 0x3C030858
FIXED_OPERATION_652_ADDRESS = 0x3C0DE4FC
FRAME_BYTES = 1052
FULL_FRAME_COUNT = 1098
LAST_FRAME_BYTES = 908
CURRENT_CAPACITY_BYTES = 1_192_443
CURRENT_PASS_SHIFT = 84
CURRENT_PASS_STRIDE = 1085
CURRENT_PASS_ROTATION = 4
CURRENT_MAX_SHIFT = 87
DESTINATION_PREFIX_BYTES = 56
TRAILING_GUARD_BYTES = 32


def split(address: int) -> list[int]:
    phase = address % 32
    head = 0 if phase == 0 else min(32 - phase, FRAME_BYTES)
    body = ((FRAME_BYTES - head) // 32) * 32
    return [head, body, FRAME_BYTES - head - body]


def build_plan() -> dict:
    anchor_span = FULL_FRAME_COUNT * CURRENT_PASS_STRIDE + LAST_FRAME_BYTES
    current_post_canary_slack = (
        CURRENT_CAPACITY_BYTES - anchor_span - DESTINATION_PREFIX_BYTES -
        TRAILING_GUARD_BYTES
    )
    max_shift_guard_margin = current_post_canary_slack - CURRENT_MAX_SHIFT
    if max_shift_guard_margin < 0:
        raise ValueError("the measured build has no reserve beyond its maximum mapped-base shift")

    cells = []
    for stride, rotation in ((1084, 0), (1084, 4), (1085, 0), (1085, 4)):
        slot652 = 652 + rotation
        shift = FIXED_OPERATION_652_ADDRESS - RAW_ALLOCATION_BASE - slot652 * stride
        slot651 = slot652 - 1
        operation_651 = RAW_ALLOCATION_BASE + shift + slot651 * stride
        operation_652 = RAW_ALLOCATION_BASE + shift + slot652 * stride
        span = FULL_FRAME_COUNT * stride + LAST_FRAME_BYTES
        cells.append({
            "shift": shift,
            "stride": stride,
            "pre_boundary_rotation": rotation,
            "operation_651_bias_bytes": 0,
            "operation_651_address": f"0x{operation_651:08X}",
            "operation_651_phase_mod32": operation_651 % 32,
            "operation_651_rx_split": split(operation_651),
            "gap_before_operation_652_bytes": stride - FRAME_BYTES,
            "operation_652_address": f"0x{operation_652:08X}",
            "operation_652_phase_mod32": operation_652 % 32,
            "operation_652_rx_split": split(operation_652),
            "logical_destination_span_bytes": span,
            "allocation_end_offset_bytes": shift + span,
        })

    if any(cell["shift"] < 0 for cell in cells):
        raise ValueError("fixed-target solution requires a negative allocation offset")
    if any(cell["operation_652_address"] != f"0x{FIXED_OPERATION_652_ADDRESS:08X}"
           for cell in cells):
        raise ValueError("a tuple failed to hold the absolute operation-652 target fixed")
    if any(cell["operation_652_phase_mod32"] != 28 or
           cell["operation_652_rx_split"] != [4, 1024, 24] for cell in cells):
        raise ValueError("fixed target did not preserve the measured phase-28 transaction")

    maximum_shift = max(cell["shift"] for cell in cells)
    maximum_span = max(cell["logical_destination_span_bytes"] for cell in cells)
    new_post_canary_slack = maximum_shift + max_shift_guard_margin
    new_capacity = (maximum_span + DESTINATION_PREFIX_BYTES +
                    new_post_canary_slack + TRAILING_GUARD_BYTES)
    return {
        "schema": "sdr8266.s3-v424-op652-fixed-target-plan.v1",
        "evidence_scope": "offline address/allocation calculation only; no firmware or physical run",
        "board_for_proposed_run": "S3-B / COM27",
        "radio_scope": "radio disabled; PSRAM GDMA memory-copy test only",
        "destination_buffer_base_reference": f"0x{RAW_ALLOCATION_BASE:08X}",
        "destination_buffer_base_source": "v4.23 measured mapped base 0x3C0308AC minus shift 84",
        "fixed_operation_652_address": f"0x{FIXED_OPERATION_652_ADDRESS:08X}",
        "fixed_operation_652_phase_mod32": FIXED_OPERATION_652_ADDRESS % 32,
        "fixed_operation_652_rx_split": split(FIXED_OPERATION_652_ADDRESS),
        "bias": 0,
        "cells": cells,
        "memory": {
            "current_capacity_bytes": CURRENT_CAPACITY_BYTES,
            "current_pass_logical_span_bytes": anchor_span,
            "destination_prefix_bytes": DESTINATION_PREFIX_BYTES,
            "trailing_guard_bytes": TRAILING_GUARD_BYTES,
            "current_post_canary_slack_bytes": current_post_canary_slack,
            "maximum_shift_guard_margin_bytes": max_shift_guard_margin,
            "required_post_canary_slack_bytes": new_post_canary_slack,
            "required_capacity_bytes": new_capacity,
            "capacity_increase_bytes": new_capacity - CURRENT_CAPACITY_BYTES,
            "maximum_mapped_base_shift_bytes": maximum_shift,
        },
        "pre_dma_requirement": (
            "Host must compare the observed OP651 layout and transaction projection "
            "against the fixed absolute operation-652 target. A mismatch is rejected "
            "before DMA and triggers app-only IQTEL2 restoration."
        ),
        "limits": [
            "The four target addresses are calculated from the v4.23 allocation base; the enlarged allocation may move that base.",
            "The physical runner must fail closed if the actual operation-652 address differs from the fixed target.",
            "Only a 653-operation mapped prefix is planned; it cannot establish full-epoch behavior.",
            "Changing stride and pre-boundary rotation changes preceding write history even though operation 652 address and phase are fixed.",
        ],
    }


def render_markdown(plan: dict) -> str:
    rows = []
    for cell in plan["cells"]:
        rows.append(
            f"| {cell['stride']} / {cell['pre_boundary_rotation']} | {cell['shift']} | "
            f"{cell['operation_651_address']} / {cell['operation_651_rx_split']} / "
            f"{cell['gap_before_operation_652_bytes']} | {cell['operation_652_address']} / "
            f"{cell['operation_652_phase_mod32']} / {cell['operation_652_rx_split']} | "
            f"{cell['allocation_end_offset_bytes']} |"
        )
    limits = "\n".join(f"- {item}" for item in plan["limits"])
    return f"""# v4.24 fixed operation-652 target plan

This is an offline layout calculation for the next radio-off S3-B / COM27 prefix crossover. No firmware has been built or run. It holds the operation-652 destination at {plan['fixed_operation_652_address']} (phase 28, RX split 4/1024/24) while crossing stride 1084/1085 with pre-boundary rotation 0/4. Operation-651 bias is fixed at zero.

| Stride / rotation | Base shift | Operation 651 address / split / gap | Fixed operation 652 address / phase / split | Logical allocation end |
|---|---:|---|---|---:|
{chr(10).join(rows)}

The address math uses the destination-buffer base {plan['destination_buffer_base_reference']}, inferred from the measured v4.23 mapped base 0x3C0308AC minus shift 84. This base is a planning reference, not guaranteed for the enlarged allocation. The host must verify the exact operation-652 address before granting the pre-DMA acknowledgment; any mismatch must reject the run.

The allocation formula retains the 56-byte prefix, 32-byte trailing guard, and 30 bytes of extra space beyond the maximum mapped-base shift used by the existing build. The four tuples require a 5076-byte maximum shift, so the post-canary slack becomes {plan['memory']['required_post_canary_slack_bytes']} bytes and total allocation becomes {plan['memory']['required_capacity_bytes']} bytes, an increase of {plan['memory']['capacity_increase_bytes']} bytes. The previous run reported 902668 bytes PSRAM free after setup, so the arithmetic increase is small relative to measured free memory. The physical setup and heap must still be checked before DMA.

{limits}
"""


def main() -> int:
    plan = build_plan()
    root = Path(__file__).resolve().parents[2]
    stem = root / "evidence" / "offline" / "s3-psram-copybench-20261203-v424-op652-fixed-target-plan"
    stem.with_suffix(".json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    stem.with_suffix(".md").write_text(render_markdown(plan), encoding="utf-8")
    print(stem.with_suffix(".md"))
    print(stem.with_suffix(".json"))
    print(json.dumps({
        "fixed_target": plan["fixed_operation_652_address"],
        "shifts": [cell["shift"] for cell in plan["cells"]],
        "operation_652_phases": [cell["operation_652_phase_mod32"] for cell in plan["cells"]],
        "required_capacity_bytes": plan["memory"]["required_capacity_bytes"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Plan v4.25: match operation 651 geometry at v4.24's fixed operation-652 target."""

from __future__ import annotations

import json
from pathlib import Path


RAW_ALLOCATION_BASE = 0x3C030858
FIXED_OPERATION_652_ADDRESS = 0x3C0DE4FC
MATCHED_OPERATION_651_ADDRESS = 0x3C0DE0C0
FRAME_BYTES = 1052
FULL_FRAME_COUNT = 1098
LAST_FRAME_BYTES = 908
ALLOCATION_CAPACITY_BYTES = 1_197_432
DESTINATION_PREFIX_BYTES = 56
TRAILING_GUARD_BYTES = 32


def split(address: int) -> list[int]:
    phase = address % 32
    head = 0 if phase == 0 else min(32 - phase, FRAME_BYTES)
    body = ((FRAME_BYTES - head) // 32) * 32
    return [head, body, FRAME_BYTES - head - body]


def build_plan() -> dict:
    cells = []
    for stride, rotation in ((1084, 0), (1084, 4), (1085, 0), (1085, 4)):
        slot651 = (651 + rotation) % FULL_FRAME_COUNT
        slot652 = (652 + rotation) % FULL_FRAME_COUNT
        shift = FIXED_OPERATION_652_ADDRESS - RAW_ALLOCATION_BASE - slot652 * stride
        bias = 0 if stride == 1084 else 1
        raw651 = RAW_ALLOCATION_BASE + shift + slot651 * stride
        operation651 = raw651 + bias
        operation652 = RAW_ALLOCATION_BASE + shift + slot652 * stride
        gap = operation652 - (operation651 + FRAME_BYTES)
        span = FULL_FRAME_COUNT * stride + LAST_FRAME_BYTES
        cells.append({
            "shift": shift,
            "stride": stride,
            "pre_boundary_rotation": rotation,
            "operation_651_bias_bytes": bias,
            "raw_operation_651_address": f"0x{raw651:08X}",
            "operation_651_address": f"0x{operation651:08X}",
            "operation_651_phase_mod32": operation651 % 32,
            "operation_651_rx_split": split(operation651),
            "gap_before_operation_652_bytes": gap,
            "operation_652_address": f"0x{operation652:08X}",
            "operation_652_phase_mod32": operation652 % 32,
            "operation_652_rx_split": split(operation652),
            "logical_destination_span_bytes": span,
            "allocation_end_offset_bytes": shift + span,
        })

    if any(cell["shift"] < 0 for cell in cells):
        raise ValueError("fixed-target solution requires a negative destination offset")
    if {cell["operation_651_address"] for cell in cells} != {
        f"0x{MATCHED_OPERATION_651_ADDRESS:08X}"
    }:
        raise ValueError("operation 651 did not converge on the registered destination")
    if any(cell["operation_651_rx_split"] != [0, 1024, 28] or
           cell["gap_before_operation_652_bytes"] != 32 for cell in cells):
        raise ValueError("operation-651 RX split or gap is not matched")
    if {cell["operation_652_address"] for cell in cells} != {
        f"0x{FIXED_OPERATION_652_ADDRESS:08X}"
    }:
        raise ValueError("operation 652 did not retain the v4.24 fixed target")
    if any(cell["operation_652_phase_mod32"] != 28 or
           cell["operation_652_rx_split"] != [4, 1024, 24] for cell in cells):
        raise ValueError("operation 652 phase or RX split changed")

    maximum_shift = max(cell["shift"] for cell in cells)
    maximum_span = max(cell["logical_destination_span_bytes"] for cell in cells)
    required_capacity = maximum_shift + DESTINATION_PREFIX_BYTES + maximum_span + TRAILING_GUARD_BYTES
    if required_capacity > ALLOCATION_CAPACITY_BYTES:
        raise ValueError("the v4.24 allocation capacity does not cover the matched-predecessor plan")
    return {
        "schema": "sdr8266.s3-v425-op651-matched-predecessor-plan.v1",
        "evidence_scope": "offline address/allocation calculation only; no firmware or physical run",
        "board_for_proposed_run": "S3-B / COM27; consider S3-A only as a later independent replication",
        "radio_scope": "radio disabled; PSRAM GDMA memory-copy test only",
        "destination_buffer_base_reference": f"0x{RAW_ALLOCATION_BASE:08X}",
        "destination_buffer_base_source": "v4.23 measured mapped base 0x3C0308AC minus shift 84",
        "fixed_operation_651_address": f"0x{MATCHED_OPERATION_651_ADDRESS:08X}",
        "fixed_operation_651_phase_mod32": MATCHED_OPERATION_651_ADDRESS % 32,
        "fixed_operation_651_rx_split": split(MATCHED_OPERATION_651_ADDRESS),
        "fixed_operation_652_address": f"0x{FIXED_OPERATION_652_ADDRESS:08X}",
        "fixed_operation_652_phase_mod32": FIXED_OPERATION_652_ADDRESS % 32,
        "fixed_operation_652_rx_split": split(FIXED_OPERATION_652_ADDRESS),
        "cells": cells,
        "memory": {
            "allocation_capacity_bytes": ALLOCATION_CAPACITY_BYTES,
            "maximum_shift_bytes": maximum_shift,
            "maximum_logical_span_bytes": maximum_span,
            "prefix_canary_bytes": DESTINATION_PREFIX_BYTES,
            "trailing_guard_bytes": TRAILING_GUARD_BYTES,
            "required_capacity_bytes": required_capacity,
            "capacity_slack_bytes": ALLOCATION_CAPACITY_BYTES - required_capacity,
        },
        "pre_dma_requirement": (
            "Before host GO, validate the live allocation, exact operation-651 effective address and split, "
            "32-byte gap, and fixed operation-652 address and split. Reject any mismatch before mapped DMA."
        ),
        "limits": [
            "Bias is zero for stride 1084 and +1 for stride 1085, matching operation 651's effective address while leaving operation 652 unshifted.",
            "Only a 653-operation mapped prefix is planned; it cannot establish full-epoch behavior.",
            "The operation-651 and operation-652 destination geometry is matched, but earlier destination writes still differ by stride and rotation.",
            "The live mapped base may change with the firmware build; the host must validate the absolute targets before DMA.",
            "This is a PSRAM memory-copy experiment with radio initialization absent, not an RF receiver or transmitter test.",
        ],
    }


def render_markdown(plan: dict) -> str:
    rows = []
    for cell in plan["cells"]:
        rows.append(
            f"| {cell['stride']} / {cell['pre_boundary_rotation']} | {cell['shift']} | "
            f"{cell['operation_651_bias_bytes']:+d} | {cell['operation_651_address']} / "
            f"{cell['operation_651_rx_split']} / {cell['gap_before_operation_652_bytes']} | "
            f"{cell['operation_652_address']} / {cell['operation_652_phase_mod32']} / "
            f"{cell['operation_652_rx_split']} | {cell['allocation_end_offset_bytes']} |"
        )
    limits = "\n".join(f"- {item}" for item in plan["limits"])
    return f"""# v4.25 matched operation-651 predecessor plan

This offline plan follows the v4.24 fixed-target crossover. It keeps operation 652 at `{plan['fixed_operation_652_address']}` (phase 28, RX split 4/1024/24) and applies a one-byte operation-651 bias to the 1085-stride cells so operation 651 also lands at `{plan['fixed_operation_651_address']}` (phase 0, RX split 0/1024/28), with a 32-byte gap in every arm. No firmware has been built or run for v4.25.

| Stride / rotation | Base shift | Op651 bias | Operation 651 effective address / split / gap | Fixed operation 652 address / phase / split | Logical allocation end |
|---|---:|---:|---|---|---:|
{chr(10).join(rows)}

The address math uses allocation-base reference `{plan['destination_buffer_base_reference']}`, derived from the v4.23 measured mapped base. The enlarged v4.24 allocation is 1,197,432 bytes; the largest planned shift is {plan['memory']['maximum_shift_bytes']} bytes and the calculated maximum logical allocation end plus prefix and trailing guard is {plan['memory']['required_capacity_bytes']} bytes. The physical setup must report capacity and the live mapped base, after which the host validates both target addresses and geometries before granting the DMA acknowledgment.

If the earlier v4.24 stride-associated outcome repeats after the immediate operation-651 destination, RX split, gap, and operation-652 transaction are matched, it would narrow the remaining explanation to earlier write history or stride-dependent internal behavior; it would not identify a mechanism.

{limits}
"""


def main() -> int:
    plan = build_plan()
    root = Path(__file__).resolve().parents[2]
    stem = root / "evidence" / "offline" / "s3-psram-copybench-20261203-v425-op651-matched-predecessor-plan"
    stem.with_suffix(".json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    stem.with_suffix(".md").write_text(render_markdown(plan), encoding="utf-8")
    print(stem.with_suffix(".md"))
    print(stem.with_suffix(".json"))
    print(json.dumps({
        "operation_651_addresses": [cell["operation_651_address"] for cell in plan["cells"]],
        "operation_651_biases": [cell["operation_651_bias_bytes"] for cell in plan["cells"]],
        "operation_652_addresses": [cell["operation_652_address"] for cell in plan["cells"]],
        "required_capacity_bytes": plan["memory"]["required_capacity_bytes"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

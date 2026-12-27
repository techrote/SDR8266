#!/usr/bin/env python3
"""Build an independent address oracle for the v4.26 local history-order test."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RAW_BASE = 0x3C030858
BASE_STRIDE = 1084
FRAME_BYTES = 1052
FULL_FRAME_COUNT = 1098
PREFIX_LAST_OPERATION = 652
WINDOW_FIRST_STEP = 620
WINDOW_STEP_COUNT = 16
WINDOW_LAST_STEP = WINDOW_FIRST_STEP + WINDOW_STEP_COUNT - 1
OP651_TARGET = 0x3C0DE0C0
OP652_TARGET = 0x3C0DE4FC
ALLOCATED_SPAN_BYTES = FULL_FRAME_COUNT * 1085 + 908
ALLOCATION_CAPACITY_BYTES = 1_197_432
FIXED_ALLOCATION_OVERHEAD_BYTES = 88


def split(address: int) -> list[int]:
    phase = address % 32
    head = 0 if phase == 0 else 32 - phase
    body = ((FRAME_BYTES - head) // 32) * 32
    return [head, body, FRAME_BYTES - head - body]


def pitch_sequence(pattern: str) -> list[int]:
    if pattern == "grouped":
        window = [1084] * 8 + [1085] * 8
    elif pattern == "alternating":
        window = [1084, 1085] * 8
    else:
        raise ValueError(f"unknown history order {pattern!r}")
    pitches = [BASE_STRIDE] * (PREFIX_LAST_OPERATION)
    pitches[WINDOW_FIRST_STEP:WINDOW_FIRST_STEP + WINDOW_STEP_COUNT] = window
    return pitches


def addresses(pattern: str) -> list[int]:
    pitches = pitch_sequence(pattern)
    offsets = [0]
    for pitch in pitches:
        offsets.append(offsets[-1] + pitch)
    require(len(offsets) == PREFIX_LAST_OPERATION + 1,
            "address oracle must cover operations 0 through 652")
    op651_base = OP651_TARGET - offsets[651]
    mapped_base = RAW_BASE + (op651_base - RAW_BASE)
    result = [mapped_base + offset for offset in offsets]
    return result


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def build_plan() -> dict:
    grouped_pitches = pitch_sequence("grouped")
    alternating_pitches = pitch_sequence("alternating")
    grouped = addresses("grouped")
    alternating = addresses("alternating")
    require(grouped_pitches.count(1084) == alternating_pitches.count(1084) and
            grouped_pitches.count(1085) == alternating_pitches.count(1085),
            "patterns must contain equal counts of both pitches")
    require(grouped[651] == alternating[651] == OP651_TARGET and
            grouped[652] == alternating[652] == OP652_TARGET,
            "matched operation-651/652 destinations differ")
    require(grouped[620] == alternating[620] and grouped[636] == alternating[636],
            "equal-sum pattern block must rejoin at its endpoints")
    differing_operations = [index for index, (left, right) in enumerate(zip(grouped, alternating))
                            if left != right]
    require(differing_operations == list(range(622, 635)),
            "the address order must differ only within the preregistered interior of the window")
    for pattern, sequence in (("grouped", grouped), ("alternating", alternating)):
        pitches = pitch_sequence(pattern)
        require(all(pitch - FRAME_BYTES in (32, 33) for pitch in pitches),
                f"{pattern}: at least one frame separation is outside 32/33 bytes")
        require(all(sequence[index] + FRAME_BYTES <= sequence[index + 1]
                    for index in range(len(sequence) - 1)),
                f"{pattern}: mapped frames overlap")
        require(max(sequence) + FRAME_BYTES <= min(sequence) + ALLOCATED_SPAN_BYTES,
                f"{pattern}: prefix exceeds the admitted logical destination span")

    grouped_shift = grouped[0] - RAW_BASE
    require(grouped_shift == 5068,
            f"v4.26 allocation shift differs from the preregistered live base: {grouped_shift}")
    allocation_required = ALLOCATED_SPAN_BYTES + grouped_shift + FIXED_ALLOCATION_OVERHEAD_BYTES
    require(allocation_required <= ALLOCATION_CAPACITY_BYTES,
            "the fixed allocation does not contain the shifted destination span and guards")
    cells = []
    for pattern, pitch_list, sequence in (
            ("grouped", grouped_pitches, grouped),
            ("alternating", alternating_pitches, alternating)):
        cells.append({
            "pattern": pattern,
            "window_step_first_operation": WINDOW_FIRST_STEP,
            "window_step_last_operation": WINDOW_LAST_STEP,
            "window_steps": pitch_list[WINDOW_FIRST_STEP:WINDOW_FIRST_STEP + WINDOW_STEP_COUNT],
            "window_1084_count": 8,
            "window_1085_count": 8,
            "base_stride_bytes": BASE_STRIDE,
            "allocation_base_address": f"0x{RAW_BASE:08x}",
            "destination_base_shift_bytes": grouped_shift,
            "mapped_base_address": f"0x{RAW_BASE + grouped_shift:08x}",
            "operation_620_address": f"0x{sequence[620]:08x}",
            "operation_636_address": f"0x{sequence[636]:08x}",
            "operation_651_address": f"0x{sequence[651]:08x}",
            "operation_651_rx_split": split(sequence[651]),
            "operation_652_address": f"0x{sequence[652]:08x}",
            "operation_652_rx_split": split(sequence[652]),
            "gap_before_operation_652_bytes": sequence[652] - sequence[651] - FRAME_BYTES,
            "altered_destination_operation_indices": differing_operations,
            "address_phases_window_operations_620_636": [address % 32 for address in sequence[620:637]],
            "minimum_inter_frame_gap_bytes": min(pitch_list) - FRAME_BYTES,
            "maximum_inter_frame_gap_bytes": max(pitch_list) - FRAME_BYTES,
            "maximum_prefix_end_offset_bytes": max(sequence[:653]) - (RAW_BASE + grouped_shift) + FRAME_BYTES,
            "allocation_span_bytes": ALLOCATED_SPAN_BYTES,
            "allocation_capacity_bytes": ALLOCATION_CAPACITY_BYTES,
        })
    return {
        "schema": "sdr8266.s3-v426-local-history-order-plan.v1",
        "result": "PASS_OFFLINE_ADDRESS_ORACLE",
        "radio_scope": "offline address-planning only; future physical test remains radio-uninitialized PSRAM GDMA memory copy",
        "source_epoch": "bounded operation-651 prefix, operations 0 through 652",
        "control": "all destination increments 1084 bytes",
        "intervention": {
            "window_steps": WINDOW_STEP_COUNT,
            "step_range": [WINDOW_FIRST_STEP, WINDOW_LAST_STEP],
            "grouped_order": "8 x 1084 bytes followed by 8 x 1085 bytes",
            "alternating_order": "(1084, 1085) repeated 8 times",
            "same_pitch_counts": {"1084": 8, "1085": 8},
            "addresses_outside_operations_622_through_634_identical": True,
            "identical_window_endpoints": [620, 636],
            "operation_651_address": f"0x{OP651_TARGET:08x}",
            "operation_652_address": f"0x{OP652_TARGET:08x}",
            "operation_651_rx_split": split(OP651_TARGET),
            "operation_652_rx_split": split(OP652_TARGET),
            "gap_before_operation_652_bytes": OP652_TARGET - OP651_TARGET - FRAME_BYTES,
        },
        "cells": cells,
        "allocation": {
            "measured_canonical_mapped_base": f"0x{RAW_BASE:08x}",
            "required_shift_bytes": grouped_shift,
            "shift_within_v425_maximum": grouped_shift <= 5076,
            "destination_logical_span_bytes": ALLOCATED_SPAN_BYTES,
            "capacity_bytes": ALLOCATION_CAPACITY_BYTES,
            "fixed_guard_and_alignment_overhead_bytes": FIXED_ALLOCATION_OVERHEAD_BYTES,
            "required_allocation_bytes": allocation_required,
            "capacity_margin_bytes": ALLOCATION_CAPACITY_BYTES - allocation_required,
        },
        "interpretation": (
            "The two patterns have equal total span and the same eight 1084-byte and eight 1085-byte "
            "increments in the selected window. Anchoring op651 makes all destination addresses "
            "outside operation indices 622-634 identical, including both window endpoints, "
            "operations 621 and 635, and the matched op651/op652 pair. Any difference between the two outcomes would therefore be "
            "associated with the local order of intermediate destination phases in this window, "
            "subject to the full firmware and address checks."
        ),
        "limits": [
            "This plan assumes the measured canonical allocation base 0x3C030858; every physical run must verify the live base, selected +5068-byte shift, and exact op651/op652 addresses before host GO.",
            "The schedule changes only the destination addresses for operations 622-634; operations 621 and 635 also coincide, as do all addresses outside the window; source payloads and operation count remain unchanged.",
            "A prefix pass remains limited to operations 0-652 and is not a complete 5,920-operation epoch.",
            "This design discriminates local address-order sensitivity only; it cannot identify a GDMA, cache, PSRAM, address-decoder, or silicon mechanism by itself.",
        ],
    }


def render_markdown(plan: dict) -> str:
    rows = "\n".join(
        f"| {cell['pattern']} | `{cell['operation_620_address']}` | `{cell['operation_636_address']}` | "
        f"`{cell['operation_651_address']}` / {'/'.join(map(str, cell['operation_651_rx_split']))} | "
        f"`{cell['operation_652_address']}` / {'/'.join(map(str, cell['operation_652_rx_split']))} | "
        f"{cell['gap_before_operation_652_bytes']} | {','.join(str(v) for v in cell['window_steps'])} |"
        for cell in plan["cells"]
    )
    limits = "\n".join(f"- {item}" for item in plan["limits"])
    return f"""# v4.26 localized destination-history order plan

**Disposition:** `{plan['result']}`. This is an offline address oracle, not a physical result. Any firmware built from it must keep the radio uninitialized.

The two 16-step schedules cover the increments from destination operation 620 through operation 636. Each contains eight 1,084-byte and eight 1,085-byte increments (32- and 33-byte gaps after the 1,052-byte payload):

| Pattern | Op620 address | Op636 address | Op651 target / RX split | Op652 target / RX split | Op652 gap | 16 increments |
|---|---|---|---|---|---:|---|
{rows}

Anchoring operation 651 at `0x{OP651_TARGET:08x}` gives both schedules the same 1,197,394-byte allocation requirement with a measured-base shift of +5068 bytes, within the existing 1,197,432-byte capacity by 38 bytes. Both preserve operation 652 at `0x{OP652_TARGET:08x}` and the 32-byte inter-frame gap. Equal pitch totals make operation addresses identical outside operations 622–634; operations 620 and 636 are identical endpoints, and operations 621 and 635 also coincide. The varying interior shifts are at most eight bytes.

The plan can test whether the order of local destination phases inside this window correlates with the op652 outcome. It cannot name a lower-level mechanism.

{limits}

Regenerate this oracle with:

    py specimens/s3-psram-probe/plan_v426_local_history_order.py
"""


def main() -> int:
    plan = build_plan()
    output = ROOT / "evidence" / "offline" / "s3-psram-copybench-20261203-v426-local-history-order-plan"
    output.with_suffix(".json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(plan), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

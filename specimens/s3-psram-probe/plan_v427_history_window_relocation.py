#!/usr/bin/env python3
"""Plan a radio-off crossover that moves the same pitch block earlier."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_BASE = 0x3C030858
BASE_STRIDE = 1084
FRAME_BYTES = 1052
PREFIX_LAST_OPERATION = 652
BLOCK_STEPS = 16
EARLY_FIRST_STEP = 100
LATE_FIRST_STEP = 620
OP651_TARGET = 0x3C0DE0C0
OP652_TARGET = 0x3C0DE4FC
ALLOCATION_SPAN_BYTES = 1_192_238  # existing 1,098-frame logical destination span.
ALLOCATION_CAPACITY_BYTES = 1_197_432
FIXED_ALLOCATION_OVERHEAD_BYTES = 88


def split(address: int) -> list[int]:
    phase = address % 32
    head = 0 if phase == 0 else 32 - phase
    body = ((FRAME_BYTES - head) // 32) * 32
    return [head, body, FRAME_BYTES - head - body]


def pitches(window_first: int) -> list[int]:
    result = [BASE_STRIDE] * PREFIX_LAST_OPERATION
    result[window_first:window_first + BLOCK_STEPS] = [1084] * 8 + [1085] * 8
    return result


def addresses(window_first: int) -> list[int]:
    increments = pitches(window_first)
    offsets = [0]
    for increment in increments:
        offsets.append(offsets[-1] + increment)
    require(len(offsets) == PREFIX_LAST_OPERATION + 1,
            "v4.27 oracle must cover operations 0 through 652")
    mapped_base = OP651_TARGET - offsets[651]
    require(mapped_base - RAW_BASE == 5068,
            "relocated pitch block changed the preregistered +5068-byte base shift")
    return [mapped_base + offset for offset in offsets]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def build_plan() -> dict:
    early_pitches, late_pitches = pitches(EARLY_FIRST_STEP), pitches(LATE_FIRST_STEP)
    early, late = addresses(EARLY_FIRST_STEP), addresses(LATE_FIRST_STEP)
    require(early_pitches.count(1084) == late_pitches.count(1084) and
            early_pitches.count(1085) == late_pitches.count(1085),
            "early and late schedules must contain the same pitch mixture")
    require(early[0] == late[0] and early[651] == late[651] == OP651_TARGET and
            early[652] == late[652] == OP652_TARGET,
            "mapped base or fixed endpoint addresses differ")
    require(early[EARLY_FIRST_STEP] == late[EARLY_FIRST_STEP] and
            early[EARLY_FIRST_STEP + BLOCK_STEPS] - late[EARLY_FIRST_STEP + BLOCK_STEPS] == 8,
            "early schedule does not inject the preregistered +8-byte offset")
    require(early[LATE_FIRST_STEP] - late[LATE_FIRST_STEP] == 8 and
            early[LATE_FIRST_STEP + BLOCK_STEPS] == late[LATE_FIRST_STEP + BLOCK_STEPS],
            "late schedule does not rejoin the early schedule at its end")
    differing = [i for i, (left, right) in enumerate(zip(early, late)) if left != right]
    require(differing == list(range(EARLY_FIRST_STEP + 9, LATE_FIRST_STEP + BLOCK_STEPS)),
            f"unexpected address divergence range: {differing[:2]}..{differing[-2:]}")

    shift = early[0] - RAW_BASE
    required = ALLOCATION_SPAN_BYTES + shift + FIXED_ALLOCATION_OVERHEAD_BYTES
    require(required <= ALLOCATION_CAPACITY_BYTES,
            "v4.27 destination allocation does not fit the fixed capacity")
    cells = []
    for label, window_first, sequence, step_pitches in (
            ("early", EARLY_FIRST_STEP, early, early_pitches),
            ("late", LATE_FIRST_STEP, late, late_pitches)):
        require(all(step - FRAME_BYTES in (32, 33) for step in step_pitches),
                f"{label}: payload gap left the 32/33-byte admitted range")
        require(all(sequence[i] + FRAME_BYTES <= sequence[i + 1]
                    for i in range(len(sequence) - 1)),
                f"{label}: mapped frames overlap")
        require(max(sequence) + FRAME_BYTES <= min(sequence) + ALLOCATION_SPAN_BYTES,
                f"{label}: mapped prefix exceeds its logical destination span")
        cells.append({
            "label": label,
            "window_step_range": [window_first, window_first + BLOCK_STEPS - 1],
            "window_steps": step_pitches[window_first:window_first + BLOCK_STEPS],
            "window_1084_count": 8,
            "window_1085_count": 8,
            "mapped_base_address": f"0x{sequence[0]:08x}",
            "destination_base_shift_bytes": shift,
            "operation_100_address": f"0x{sequence[100]:08x}",
            "operation_116_address": f"0x{sequence[116]:08x}",
            "operation_620_address": f"0x{sequence[620]:08x}",
            "operation_636_address": f"0x{sequence[636]:08x}",
            "operation_651_address": f"0x{sequence[651]:08x}",
            "operation_651_rx_split": split(sequence[651]),
            "operation_652_address": f"0x{sequence[652]:08x}",
            "operation_652_rx_split": split(sequence[652]),
            "gap_before_operation_652_bytes": sequence[652] - sequence[651] - FRAME_BYTES,
            "changed_addresses_vs_other_cell": differing,
            "minimum_inter_frame_gap_bytes": min(step_pitches) - FRAME_BYTES,
            "maximum_inter_frame_gap_bytes": max(step_pitches) - FRAME_BYTES,
            "maximum_prefix_end_offset_bytes": max(sequence) - sequence[0] + FRAME_BYTES,
        })

    return {
        "schema": "sdr8266.s3-v427-history-window-relocation-plan.v1",
        "result": "PASS_OFFLINE_ADDRESS_ORACLE",
        "radio_scope": "offline address planning; future physical specimen must remain radio-uninitialized PSRAM GDMA memory copy",
        "source_epoch": "bounded operations 0 through 652; no full-epoch claim",
        "control": "late grouped window from the v4.26 schedule",
        "intervention": {
            "moved_increment_block": "8 x 1084 bytes followed by 8 x 1085 bytes",
            "early_window_step_range": [EARLY_FIRST_STEP, EARLY_FIRST_STEP + BLOCK_STEPS - 1],
            "late_window_step_range": [LATE_FIRST_STEP, LATE_FIRST_STEP + BLOCK_STEPS - 1],
            "changed_destination_operation_indices": differing,
            "unchanged_operation_651_target": f"0x{OP651_TARGET:08x}",
            "unchanged_operation_652_target": f"0x{OP652_TARGET:08x}",
            "same_mapped_base_and_increment_total": True,
        },
        "cells": cells,
        "allocation": {
            "canonical_allocation_base": f"0x{RAW_BASE:08x}",
            "required_base_shift_bytes": shift,
            "logical_destination_span_bytes": ALLOCATION_SPAN_BYTES,
            "capacity_bytes": ALLOCATION_CAPACITY_BYTES,
            "fixed_guard_and_alignment_overhead_bytes": FIXED_ALLOCATION_OVERHEAD_BYTES,
            "required_allocation_bytes": required,
            "capacity_margin_bytes": ALLOCATION_CAPACITY_BYTES - required,
        },
        "interpretation": (
            "The early and late windows use the same eight 1084-byte and eight 1085-byte increments, "
            "the same mapped base, allocation, payload count, and fixed operation-651/652 geometry. "
            "Moving the +8-byte cumulative offset earlier changes addresses 109-635; this is a temporal "
            "placement contrast, not a one-address or one-transaction isolation."
        ),
        "limits": [
            "Every physical run must verify the live allocation base, +5068-byte shift, both fixed targets, and exact RX splits before host GO.",
            "The comparison changes destination addresses throughout operation indices 109-635; any disposition difference is associated with schedule placement but does not identify a hardware mechanism.",
            "A passing mapped prefix covers operations 0-652 only; it does not complete the 5,920-operation epoch or reach the next reset boundary.",
            "Radio initialization, RF reception, and RF transmission remain absent from this experiment.",
        ],
    }


def render_markdown(plan: dict) -> str:
    rows = "\n".join(
        f"| {cell['label']} | {cell['window_step_range'][0]}–{cell['window_step_range'][1]} | "
        f"`{cell['operation_100_address']}` | `{cell['operation_116_address']}` | "
        f"`{cell['operation_620_address']}` | `{cell['operation_636_address']}` | "
        f"`{cell['operation_651_address']}` / {'/'.join(map(str, cell['operation_651_rx_split']))} | "
        f"`{cell['operation_652_address']}` / {'/'.join(map(str, cell['operation_652_rx_split']))} |"
        for cell in plan["cells"]
    )
    limits = "\n".join(f"- {item}" for item in plan["limits"])
    return f"""# v4.27 history-window relocation plan

**Disposition:** `{plan['result']}`. Offline address planning only; no new physical result is claimed.

The control uses the v4.26 late grouped block at step indices 620–635. The intervention moves the same eight 1,084-byte and eight 1,085-byte increments to step indices 100–115. Both schedules keep the same +5,068-byte mapped base shift and the same fixed operation-651/652 targets.

| Cell | Increment window | Operation 100 | Operation 116 | Operation 620 | Operation 636 | Operation 651 target / split | Operation 652 target / split |
|---|---:|---|---|---|---|---|---|
{rows}

The same total increment keeps the mapped base, operation 651 at `0x{OP651_TARGET:08x}`, operation 652 at `0x{OP652_TARGET:08x}`, and 32-byte endpoint gap constant. Moving the increment block changes destination addresses at operations 109–635. This tests when the cumulative eight-byte phase offset is present in the stream; it does not isolate one transaction.

The fixed 1,197,432-byte destination allocation has a calculated requirement of {plan['allocation']['required_allocation_bytes']:,} bytes and a {plan['allocation']['capacity_margin_bytes']}-byte margin.

{limits}

Regenerate with:

    py specimens/s3-psram-probe/plan_v427_history_window_relocation.py
"""


def main() -> int:
    plan = build_plan()
    output = ROOT / "evidence" / "offline" / "s3-psram-copybench-20261203-v427-history-window-relocation-plan"
    output.with_suffix(".json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(plan), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

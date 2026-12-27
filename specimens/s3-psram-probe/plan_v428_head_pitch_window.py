#!/usr/bin/env python3
"""Plan the v4.28 radio-off head-window operation-651 prefix cell."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_BASE = 0x3C030858
BASE_STRIDE = 1084
FRAME_BYTES = 1052
PREFIX_LAST_OPERATION = 652
BLOCK_STEPS = 16
HEAD_FIRST_STEP = 0
V427_EARLY_FIRST_STEP = 100
V427_LATE_FIRST_STEP = 620
OP651_TARGET = 0x3C0DE0C0
OP652_TARGET = 0x3C0DE4FC
ALLOCATION_SPAN_BYTES = 1_192_238
ALLOCATION_CAPACITY_BYTES = 1_197_432
FIXED_ALLOCATION_OVERHEAD_BYTES = 88


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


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
    step_pitches = pitches(window_first)
    offsets = [0]
    for increment in step_pitches:
        offsets.append(offsets[-1] + increment)
    require(len(offsets) == PREFIX_LAST_OPERATION + 1,
            "v4.28 oracle must cover operations 0 through 652")
    mapped_base = OP651_TARGET - offsets[651]
    require(mapped_base - RAW_BASE == 5068,
            "head pitch window changed the preregistered +5068-byte map shift")
    return [mapped_base + offset for offset in offsets]


def differing_operations(left: list[int], right: list[int]) -> list[int]:
    return [index for index, (left_address, right_address)
            in enumerate(zip(left, right)) if left_address != right_address]


def build_plan() -> dict:
    head_pitches = pitches(HEAD_FIRST_STEP)
    head = addresses(HEAD_FIRST_STEP)
    early = addresses(V427_EARLY_FIRST_STEP)
    late = addresses(V427_LATE_FIRST_STEP)
    head_vs_early = differing_operations(head, early)
    head_vs_late = differing_operations(head, late)

    selected_pitches = head_pitches[:BLOCK_STEPS]
    require(selected_pitches.count(1084) == 8 and selected_pitches.count(1085) == 8,
            "head window must contain eight increments of each pitch")
    require(head[0] == early[0] == late[0] and
            head[651] == early[651] == late[651] == OP651_TARGET and
            head[652] == early[652] == late[652] == OP652_TARGET,
            "head and historical schedules must share mapped base and fixed targets")
    require(head_vs_early == list(range(9, 116)),
            "head-vs-v4.27 early divergence must be operation indices 9-115")
    require(head_vs_late == list(range(9, 636)),
            "head-vs-v4.27 late divergence must be operation indices 9-635")
    require(max(head) + FRAME_BYTES <= min(head) + ALLOCATION_SPAN_BYTES,
            "head-mapped prefix exceeds the admitted logical destination span")
    require(all(head[i] + FRAME_BYTES <= head[i + 1]
                for i in range(len(head) - 1)),
            "head-mapped frames overlap")
    require(all(step - FRAME_BYTES in (32, 33) for step in head_pitches),
            "head-window payload gap falls outside the admitted 32/33-byte range")

    shift = head[0] - RAW_BASE
    required = ALLOCATION_SPAN_BYTES + shift + FIXED_ALLOCATION_OVERHEAD_BYTES
    require(required <= ALLOCATION_CAPACITY_BYTES,
            "v4.28 destination allocation exceeds fixed capacity")

    selected = [0, 8, 9, 16, 100, 108, 109, 115, 116, 620, 635, 636, 651, 652]
    return {
        "schema": "sdr8266.s3-v428-head-pitch-window-plan.v1",
        "result": "PASS_OFFLINE_ADDRESS_ORACLE",
        "radio_scope": "offline address planning; physical specimen must remain radio-uninitialized PSRAM GDMA memory copy",
        "source_epoch": "bounded operations 0 through 652; no full-epoch claim",
        "intervention": {
            "selected_window_step_range": [HEAD_FIRST_STEP, HEAD_FIRST_STEP + BLOCK_STEPS - 1],
            "selected_window_steps": selected_pitches,
            "window_1084_count": 8,
            "window_1085_count": 8,
            "same_total_pitch_increment_as_v4_27": True,
            "same_mapped_base_and_allocation_as_v4_27": True,
            "same_fixed_operation_651_target": f"0x{OP651_TARGET:08x}",
            "same_fixed_operation_652_target": f"0x{OP652_TARGET:08x}",
        },
        "cell": {
            "label": "head",
            "mapped_base_address": f"0x{head[0]:08x}",
            "destination_base_shift_bytes": shift,
            "selected_operation_addresses": {
                str(index): f"0x{head[index]:08x}" for index in selected
            },
            "operation_651_rx_split": split(head[651]),
            "operation_652_rx_split": split(head[652]),
            "gap_before_operation_652_bytes": head[652] - head[651] - FRAME_BYTES,
            "minimum_inter_frame_gap_bytes": min(head_pitches) - FRAME_BYTES,
            "maximum_inter_frame_gap_bytes": max(head_pitches) - FRAME_BYTES,
            "maximum_prefix_end_offset_bytes": max(head) - min(head) + FRAME_BYTES,
        },
        "historical_address_comparisons": {
            "v4.27_early_window_steps": [V427_EARLY_FIRST_STEP, V427_EARLY_FIRST_STEP + BLOCK_STEPS - 1],
            "v4.27_late_window_steps": [V427_LATE_FIRST_STEP, V427_LATE_FIRST_STEP + BLOCK_STEPS - 1],
            "head_vs_v4_27_early_changed_operations": head_vs_early,
            "head_vs_v4_27_late_changed_operations": head_vs_late,
        },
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
            "The head cell moves the same sixteen 1084/1085-byte pitches to steps 0-15. "
            "Against the v4.27 early schedule, changed addresses are confined to operations 9-115; "
            "against the late schedule they are operations 9-635. Any physical disposition is "
            "a bounded-prefix observation and does not identify an internal GDMA mechanism."
        ),
        "limits": [
            "Before DMA, require the live +5068-byte mapped base, fixed operation-651/652 addresses, exact RX splits, and independent host GO validation.",
            "This maps operations 0-652 only; it does not complete the 5,920-operation epoch or reach its next reset boundary.",
            "No RF receiver or transmitter is initialized; physical execution is a PSRAM GDMA memory-copy test.",
            "Compare disposition to v4.27 physical cells cautiously: v4.27 was one fixed early-then-late sequence per board, while this is a new schedule cell.",
        ],
    }


def render_markdown(plan: dict) -> str:
    cell = plan["cell"]
    selected = cell["selected_operation_addresses"]
    offsets = plan["historical_address_comparisons"]
    return f"""# v4.28 head pitch-window plan

**Disposition:** `{plan['result']}`. Offline address planning only; no physical result is claimed.

The intervention places the same eight 1,084-byte and eight 1,085-byte increments at steps 0–15. It retains the v4.27 +5,068-byte mapped-base shift, destination allocation, and fixed operation-651/652 endpoints.

| Quantity | Planned value |
|---|---:|
| Pitch window | 0–15 |
| Pitch sequence | {', '.join(map(str, plan['intervention']['selected_window_steps']))} |
| Mapped base | `{cell['mapped_base_address']}` |
| Operation 8 / 9 | `{selected['8']}` / `{selected['9']}` |
| Operation 16 | `{selected['16']}` |
| Operation 100 / 108 / 109 / 115 / 116 | {' / '.join(f"`{selected[str(i)]}`" for i in (100, 108, 109, 115, 116))} |
| Operation 620 / 635 / 636 | {' / '.join(f"`{selected[str(i)]}`" for i in (620, 635, 636))} |
| Operation 651 target / RX split | `{selected['651']}` / {'/'.join(map(str, cell['operation_651_rx_split']))} |
| Operation 652 target / RX split | `{selected['652']}` / {'/'.join(map(str, cell['operation_652_rx_split']))} |
| Logical destination capacity margin | {plan['allocation']['capacity_margin_bytes']} bytes |

Against the v4.27 100–115 window, the head schedule changes addresses at operations {offsets['head_vs_v4_27_early_changed_operations'][0]}–{offsets['head_vs_v4_27_early_changed_operations'][-1]}. Against the 620–635 window, it changes operations {offsets['head_vs_v4_27_late_changed_operations'][0]}–{offsets['head_vs_v4_27_late_changed_operations'][-1]}. Both comparisons preserve the same total pitch increment and fixed endpoints; they do not isolate one transaction.

{chr(10).join(f"- {item}" for item in plan['limits'])}

Regenerate with:

    py specimens/s3-psram-probe/plan_v428_head_pitch_window.py
"""


def main() -> int:
    plan = build_plan()
    output = ROOT / "evidence" / "offline" / "s3-psram-copybench-20261203-v428-head-pitch-window-plan"
    output.with_suffix(".json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(plan), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

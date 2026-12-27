#!/usr/bin/env python3
"""Derive and validate the proposed v4.20 stride/rotation discriminator."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
ORIGIN_MOD32 = 24
FRAME_BYTES = 1052
SOURCE_PERIOD = 67328
FULL_FRAME_COUNT = 1098
TAIL_BYTES = 908
CYCLE_OPERATIONS = FULL_FRAME_COUNT + 1
MAPPED_OPERATIONS = 5920
BOUNDARY_OPERATION = 655
POST_BOUNDARY_ROTATION = 3
MAX_SHIFT = 117
MAX_STRIDE = 1085
PREFIX_CANARY_BYTES = 56
TRAILING_GUARD_BYTES = 32
PRIMARY_WINDOW = range(650, 655)
MATRIX = (
    {"cell": "anchor-1084-shift84", "stride": 1084, "shift": 84, "pre_rotation": 0, "role": "v419-equivalent phase-28 anchor"},
    {"cell": "anchor-1084-shift87", "stride": 1084, "shift": 87, "pre_rotation": 0, "role": "v419-equivalent phase-31 anchor"},
    {"cell": "phase28-align0", "stride": 1085, "shift": 84, "pre_rotation": 4, "role": "phase 28 at operation 652, base mod 4 = 0"},
    {"cell": "phase28-align3", "stride": 1085, "shift": 87, "pre_rotation": 5, "role": "phase 28 at operation 652, base mod 4 = 3"},
    {"cell": "phase31-align0", "stride": 1085, "shift": 84, "pre_rotation": 3, "role": "phase 31 at operation 652; phase 28 at 653"},
    {"cell": "phase31-align3", "stride": 1085, "shift": 87, "pre_rotation": 4, "role": "phase 31 at operation 652; phase 28 at 653"},
)


def destination_slot(operation: int, pre_rotation: int) -> int:
    cycle_operation = operation % CYCLE_OPERATIONS
    if cycle_operation == FULL_FRAME_COUNT:
        return FULL_FRAME_COUNT
    rotation = POST_BOUNDARY_ROTATION if operation >= BOUNDARY_OPERATION else pre_rotation
    return (cycle_operation + rotation) % FULL_FRAME_COUNT


def source_offset(operation: int) -> int:
    cycle_operation = operation % CYCLE_OPERATIONS
    return (cycle_operation * FRAME_BYTES) % SOURCE_PERIOD


def transfer_bytes(operation: int) -> int:
    return TAIL_BYTES if operation % CYCLE_OPERATIONS == FULL_FRAME_COUNT else FRAME_BYTES


def destination_phase(cell: dict[str, Any], operation: int) -> int:
    base_phase = (ORIGIN_MOD32 + cell["shift"]) % 32
    return (base_phase + destination_slot(operation, cell["pre_rotation"]) * cell["stride"]) % 32


def phase_history(cell: dict[str, Any], stop: int) -> bytes:
    return bytes(destination_phase(cell, operation) for operation in range(stop))


def derive_cell(cell: dict[str, Any]) -> dict[str, Any]:
    stride = cell["stride"]
    shift = cell["shift"]
    rotation = cell["pre_rotation"]
    base_phase = (ORIGIN_MOD32 + shift) % 32
    window = []
    for operation in PRIMARY_WINDOW:
        slot = destination_slot(operation, rotation)
        window.append(
            {
                "operation": operation,
                "slot": slot,
                "source_offset": source_offset(operation),
                "destination_offset_from_mapped_base": slot * stride,
                "transfer_bytes": transfer_bytes(operation),
                "destination_phase_mod32": destination_phase(cell, operation),
            }
        )

    history = phase_history(cell, BOUNDARY_OPERATION)
    span_bytes = FULL_FRAME_COUNT * stride + TAIL_BYTES
    maximum_span_bytes = FULL_FRAME_COUNT * MAX_STRIDE + TAIL_BYTES
    return {
        **cell,
        "base_phase_mod32": base_phase,
        "base_phase_mod4": base_phase % 4,
        "destination_stride_mod32": stride % 32,
        "destination_stride_mod4": stride % 4,
        "logical_destination_span_bytes": span_bytes,
        "fixed_allocation_bytes_required": maximum_span_bytes + MAX_SHIFT + PREFIX_CANARY_BYTES + TRAILING_GUARD_BYTES,
        "phase28_starts_before_operation_652": sum(destination_phase(cell, i) == 28 for i in range(652)),
        "phase28_starts_in_full_mapped_epoch": sum(destination_phase(cell, i) == 28 for i in range(MAPPED_OPERATIONS)),
        "pre_boundary_phase_history_sha256": hashlib.sha256(history).hexdigest(),
        "primary_window": window,
        "base_address": None,
        "note": "Base phase and logical destination offsets are preregistered; the full physical address comes from each arm's UART setup receipt.",
    }


def derive() -> dict[str, Any]:
    cells = [derive_cell(cell) for cell in MATRIX]
    by_name = {cell["cell"]: cell for cell in cells}
    errors: list[str] = []

    if len({cell["fixed_allocation_bytes_required"] for cell in cells}) != 1:
        errors.append("matrix cells do not share a fixed allocation size")
    expected_allocation = 1085 * FULL_FRAME_COUNT + TAIL_BYTES + MAX_SHIFT + PREFIX_CANARY_BYTES + TRAILING_GUARD_BYTES
    if expected_allocation != 1_192_443:
        errors.append("the shared maximum-stride allocation arithmetic changed unexpectedly")
    if 1085 - 1084 != 1 or FULL_FRAME_COUNT * (1085 - 1084) != 1098:
        errors.append("stride span increase is not 1,098 bytes")

    expected_phases = {
        "anchor-1084-shift84": (28, 24),
        "anchor-1084-shift87": (31, 27),
        "phase28-align0": (28, 25),
        "phase28-align3": (28, 25),
        "phase31-align0": (31, 28),
        "phase31-align3": (31, 28),
    }
    for name, (phase_652, phase_653) in expected_phases.items():
        cell = by_name[name]
        observed = (destination_phase(cell, 652), destination_phase(cell, 653))
        if observed != (phase_652, phase_653):
            errors.append(f"{name}: expected phases {(phase_652, phase_653)}, derived {observed}")

    for name in ("phase28-align0", "phase28-align3", "phase31-align0", "phase31-align3"):
        if by_name[name]["phase28_starts_before_operation_652"] != 20:
            errors.append(f"{name}: expected 20 earlier phase-28 starts before operation 652")

    for left, right in (("phase28-align0", "phase28-align3"), ("phase31-align0", "phase31-align3")):
        if by_name[left]["pre_boundary_phase_history_sha256"] != by_name[right]["pre_boundary_phase_history_sha256"]:
            errors.append(f"{left}/{right}: matched base-class arms do not share pre-boundary phase history")

    if by_name["phase28-align0"]["base_phase_mod4"] == by_name["phase28-align3"]["base_phase_mod4"]:
        errors.append("matched phase-28 targets do not cross base modulo-4 classes")
    if by_name["phase31-align0"]["base_phase_mod4"] == by_name["phase31-align3"]["base_phase_mod4"]:
        errors.append("matched phase-31 controls do not cross base modulo-4 classes")

    return {
        "schema": "sdr8266.s3-v420-stride-rotation-plan.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "radio_initialization": "absent",
        "trial0_stride_bytes": 1084,
        "mapped_trial0_shift_bytes": 0,
        "mapped_post_boundary_rotation": POST_BOUNDARY_ROTATION,
        "mapped_post_boundary_rotation_starts_at_operation": BOUNDARY_OPERATION,
        "primary_window_operations": list(PRIMARY_WINDOW),
        "secondary_mapped_epoch_operations": MAPPED_OPERATIONS,
        "origin_mod32": ORIGIN_MOD32,
        "maximum_destination_shift_bytes": MAX_SHIFT,
        "logical_span_1084_bytes": FULL_FRAME_COUNT * 1084 + TAIL_BYTES,
        "logical_span_1085_bytes": FULL_FRAME_COUNT * 1085 + TAIL_BYTES,
        "logical_span_increase_bytes": 1098,
        "fixed_allocation_bytes_required": expected_allocation,
        "prefix_canary_bytes": PREFIX_CANARY_BYTES,
        "trailing_guard_bytes": TRAILING_GUARD_BYTES,
        "cells": cells,
        "interpretation_limits": [
            "The design varies the logical address sequence and stride together; a result cannot by itself identify GDMA, PSRAM, cache, or allocator root cause.",
            "The absolute base address is board/run-specific and must be recorded from the physical UART setup receipt.",
            "Mapped-copy timeout remains INCONCLUSIVE unless the complete mapped epoch passes content and guard verification.",
        ],
        "errors": errors,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# v4.20 stride and rotation discriminator plan",
        "",
        "This is an offline-derived, preregistered schedule. It is not physical evidence and contains no absolute destination addresses.",
        "",
        f"- Fixed destination allocation: **{report['fixed_allocation_bytes_required']:,} bytes** for every cell.",
        f"- Logical span change at stride 1,085: **+{report['logical_span_increase_bytes']:,} bytes**.",
        f"- Trial 0: stride {report['trial0_stride_bytes']}, origin phase {report['origin_mod32']}, no runtime shift.",
        f"- Mapped trial: {report['secondary_mapped_epoch_operations']:,} operations; rotation 3 begins at operation {report['mapped_post_boundary_rotation_starts_at_operation']}.",
        f"- Primary operation window: {', '.join(map(str, report['primary_window_operations']))}.",
        "",
        "| Cell | Stride | Shift | Base phase / mod 4 | Pre rotation | Phase 652 → 653 | Earlier phase-28 starts | Op 652 slot / destination offset |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for cell in report["cells"]:
        phases = [row["destination_phase_mod32"] for row in cell["primary_window"] if row["operation"] in (652, 653)]
        op652 = next(row for row in cell["primary_window"] if row["operation"] == 652)
        lines.append(
            f"| {cell['cell']} | {cell['stride']} | +{cell['shift']} | {cell['base_phase_mod32']} / {cell['base_phase_mod4']} | {cell['pre_rotation']} | {phases[0]} → {phases[1]} | {cell['phase28_starts_before_operation_652']} | {op652['slot']} / {op652['destination_offset_from_mapped_base']:,} B |"
        )
    lines.extend(
        [
            "",
            "The two phase-28 cells use base phases 12 and 15 (modulo-four classes 0 and 3) and have identical phase histories before operation 655. Their absolute target addresses differ by 1,088 bytes. The phase-31 controls also share a matched pre-boundary history across base classes; phase 28 first appears at operation 653.",
            "",
            "The +84/+87 stride-1,084 anchors retain pre-boundary rotation zero and reproduce the v4.19 phase-28 / phase-31 target pattern at operation 652. Physical execution must record each full base and destination address, preserve the fixed allocation across all cells, and check guards at the selected logical endpoint.",
            "",
            "All mapped trial operation windows and signatures are in the JSON receipt. A timeout is INCONCLUSIVE unless full integrity verification completes.",
            "",
        ]
    )
    if report["errors"]:
        lines.extend(["## Plan validation errors", "", *[f"- {error}" for error in report["errors"]], ""])
    return "\n".join(lines)


def main() -> int:
    report = derive()
    out_dir = ROOT / "evidence/offline"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "s3-psram-copybench-20261203-v420-stride-rotation-plan.json"
    markdown_path = out_dir / "s3-psram-copybench-20261203-v420-stride-rotation-plan.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({"json": str(json_path), "markdown": str(markdown_path), "errors": report["errors"]}, indent=2))
    return 0 if not report["errors"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

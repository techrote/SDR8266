#!/usr/bin/env python3
"""Derive a one-factor, phase-preserving pre-boundary slot-rotation plan."""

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
STRIDE_BYTES = 1084
SHIFTS = {"phase28": 84, "phase31": 87}
PRE_ROTATIONS = (0, 8)
MAX_SHIFT = 117
MAX_STRIDE = 1085
PREFIX_CANARY_BYTES = 56
TRAILING_GUARD_BYTES = 32
PRIMARY_WINDOW = range(650, 655)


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


def phase(shift: int, operation: int, pre_rotation: int) -> int:
    base_phase = (ORIGIN_MOD32 + shift) % 32
    slot = destination_slot(operation, pre_rotation)
    return (base_phase + slot * STRIDE_BYTES) % 32


def derive_cell(cell: dict[str, Any]) -> dict[str, Any]:
    shift = cell["shift"]
    rotation = cell["pre_rotation"]
    window = []
    for operation in PRIMARY_WINDOW:
        slot = destination_slot(operation, rotation)
        window.append({
            "operation": operation,
            "slot": slot,
            "source_offset": source_offset(operation),
            "destination_offset_from_mapped_base": slot * STRIDE_BYTES,
            "transfer_bytes": transfer_bytes(operation),
            "destination_phase_mod32": phase(shift, operation, rotation),
        })
    history = bytes(phase(shift, operation, rotation) for operation in range(BOUNDARY_OPERATION))
    return {
        **cell,
        "base_phase_mod32": (ORIGIN_MOD32 + shift) % 32,
        "base_phase_mod4": (ORIGIN_MOD32 + shift) % 4,
        "destination_stride_bytes": STRIDE_BYTES,
        "destination_stride_mod32": STRIDE_BYTES % 32,
        "pre_boundary_phase_history_sha256": hashlib.sha256(history).hexdigest(),
        "phase28_starts_before_boundary": sum(
            phase(shift, operation, rotation) == 28 for operation in range(BOUNDARY_OPERATION)
        ),
        "primary_window": window,
        "mapped_destination_base_address": None,
    }


CELLS = tuple(
    {
        "cell": f"{phase_name}-pre-rotation-{rotation}",
        "phase_class": phase_name,
        "shift": shift,
        "pre_rotation": rotation,
    }
    for phase_name, shift in SHIFTS.items()
    for rotation in PRE_ROTATIONS
)


def derive() -> dict[str, Any]:
    cells = [derive_cell(cell) for cell in CELLS]
    by_key = {(cell["phase_class"], cell["pre_rotation"]): cell for cell in cells}
    errors: list[str] = []
    rotation_address_delta = PRE_ROTATIONS[1] * STRIDE_BYTES
    if rotation_address_delta != 8672 or rotation_address_delta % 32:
        errors.append("eight-slot offset must equal 8,672 bytes and preserve modulo-32 phase")
    for phase_class, expected_phase in (("phase28", 28), ("phase31", 31)):
        low = by_key[(phase_class, 0)]
        high = by_key[(phase_class, 8)]
        if low["shift"] != high["shift"] or low["destination_stride_bytes"] != high["destination_stride_bytes"]:
            errors.append(f"{phase_class}: rotation pair changed shift or stride")
        if low["pre_boundary_phase_history_sha256"] != high["pre_boundary_phase_history_sha256"]:
            errors.append(f"{phase_class}: rotation pair phase histories differ")
        if [r["destination_phase_mod32"] for r in low["primary_window"]] != [
            r["destination_phase_mod32"] for r in high["primary_window"]
        ]:
            errors.append(f"{phase_class}: operation-window phases differ")
        if low["primary_window"][2]["destination_phase_mod32"] != expected_phase:
            errors.append(f"{phase_class}: operation 652 phase is not {expected_phase}")
        low_offset = low["primary_window"][2]["destination_offset_from_mapped_base"]
        high_offset = high["primary_window"][2]["destination_offset_from_mapped_base"]
        if high_offset - low_offset != rotation_address_delta:
            errors.append(f"{phase_class}: operation-652 destination offset did not move by 8,672 bytes")
    expected_allocation = FULL_FRAME_COUNT * MAX_STRIDE + TAIL_BYTES + MAX_SHIFT + PREFIX_CANARY_BYTES + TRAILING_GUARD_BYTES
    if expected_allocation != 1_192_443:
        errors.append("fixed allocation no longer matches the qualified v4.20 buffer geometry")
    return {
        "schema": "sdr8266.s3-v421-phase-preserving-rotation-plan.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "radio_initialization": "absent",
        "trial0_stride_bytes": STRIDE_BYTES,
        "mapped_trial_stride_bytes": STRIDE_BYTES,
        "mapped_trial_shift_bytes": [SHIFTS["phase28"], SHIFTS["phase31"]],
        "pre_boundary_rotations": list(PRE_ROTATIONS),
        "post_boundary_rotation": POST_BOUNDARY_ROTATION,
        "post_boundary_rotation_starts_at_operation": BOUNDARY_OPERATION,
        "pre_boundary_history_operations": BOUNDARY_OPERATION,
        "primary_window_operations": list(PRIMARY_WINDOW),
        "mapped_epoch_operations": MAPPED_OPERATIONS,
        "origin_mod32": ORIGIN_MOD32,
        "rotation_address_delta_bytes": rotation_address_delta,
        "rotation_address_delta_mod32": rotation_address_delta % 32,
        "fixed_allocation_bytes": expected_allocation,
        "cells": cells,
        "interpretation_limits": [
            "The only configured factor is pre-boundary slot rotation; it changes the destination address sequence while preserving all modulo-32 phases.",
            "A physical timeout remains INCONCLUSIVE for mapped-copy integrity unless the complete epoch and guards are verified.",
            "The profile remains instrumented and results are scoped to the tested S3 board and schedule.",
        ],
        "errors": errors,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# v4.21 phase-preserving slot-rotation plan",
        "",
        "This offline schedule changes only pre-boundary destination slot rotation. It is not physical evidence.",
        "",
        f"- Fixed allocation: **{report['fixed_allocation_bytes']:,} bytes**.",
        f"- Mapped stride: **{report['mapped_trial_stride_bytes']} bytes**; base shifts: **+84 and +87**.",
        f"- Compare pre-boundary rotation **0 vs 8**; post-boundary rotation remains 3 from operation 655.",
        f"- Eight-slot address delta: **{report['rotation_address_delta_bytes']:,} bytes**, modulo 32 = {report['rotation_address_delta_mod32']}.",
        f"- Primary window: operations {', '.join(map(str, report['primary_window_operations']))}; secondary outcome: all {report['mapped_epoch_operations']:,} mapped operations.",
        "",
        "| Cell | Shift | Base phase / mod 4 | Pre-rotation | Op 652 phase | Op 652 slot | Op 652 destination offset | Earlier phase-28 starts |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for cell in report["cells"]:
        op652 = next(row for row in cell["primary_window"] if row["operation"] == 652)
        lines.append(
            f"| {cell['cell']} | +{cell['shift']} | {cell['base_phase_mod32']} / {cell['base_phase_mod4']} | "
            f"{cell['pre_rotation']} | {op652['destination_phase_mod32']} | {op652['slot']} | "
            f"{op652['destination_offset_from_mapped_base']:,} B | {cell['phase28_starts_before_boundary']} |"
        )
    lines.extend([
        "",
        "Within each shift pair, the two tuples have identical phase histories through operation 654, equal operation-window phases, and equal base/stride. The pre-boundary destination slots and absolute addresses shift by 8 slots / 8,672 bytes. At operation 655, both return to the same post-boundary rotation-3 schedule.",
        "",
        "Previously, v4.20 repeated +84/1084/0 as two operation-652 phase-28 timeouts and +87/1084/0 as two full-epoch passes on S3-B. The v4.21 comparison tests whether moving the pre-boundary slot/address sequence while preserving phase history changes either outcome. This remains an association experiment, not a controller/PSRAM root-cause proof.",
        "",
    ])
    if report["errors"]:
        lines.extend(["## Plan validation errors", "", *[f"- {error}" for error in report["errors"]], ""])
    return "\n".join(lines)


def main() -> int:
    report = derive()
    out_dir = ROOT / "evidence/offline"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "s3-psram-copybench-20261203-v421-phase-preserving-rotation-plan.json"
    markdown_path = out_dir / "s3-psram-copybench-20261203-v421-phase-preserving-rotation-plan.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({
        "json": json_path.relative_to(ROOT).as_posix(),
        "markdown": markdown_path.relative_to(ROOT).as_posix(),
        "errors": report["errors"],
    }, indent=2))
    return 0 if not report["errors"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

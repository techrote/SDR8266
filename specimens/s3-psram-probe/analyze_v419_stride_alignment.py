#!/usr/bin/env python3
"""Check v4.19 mapped-address phases against the executed stride/slot schedule."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


EXPECTED_IMAGE = "28B6AD6EE11F918EAD1D0D80D4403CD8F4D3826FD26997D7C7F3920D76F9D787"
REPO_ROOT = Path(__file__).resolve().parents[2]
TRIAL0_OPERATIONS = 1099
MAPPED_TRIAL_OPERATIONS = 5920
CYCLE_OPERATIONS = 1099
DESTINATION_SLOTS = 1098
FRAME_BYTES = 1052
SOURCE_PERIOD = 67328
TAIL_BYTES = 908
POST_BOUNDARY_ROTATION = 3
ROTATION_START_OPERATION = 655


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def mapped_slot(operation: int) -> int:
    cycle_operation = operation % CYCLE_OPERATIONS
    if cycle_operation == DESTINATION_SLOTS:
        return DESTINATION_SLOTS
    rotation = POST_BOUNDARY_ROTATION if operation >= ROTATION_START_OPERATION else 0
    return (cycle_operation + rotation) % DESTINATION_SLOTS


def phase28_count(base_phase: int, stride: int, operations: int) -> int:
    return sum((base_phase + mapped_slot(operation) * stride) % 32 == 28 for operation in range(operations))


def parse_address(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value, 16) if isinstance(value, str) and value.lower().startswith("0x") else int(value)
    except (TypeError, ValueError):
        return None


def display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(resolved)


def validate_board(path: Path, board_id: str) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
    report = read_json(path)
    errors: list[str] = []
    arm_rows = report.get("arms", [])
    if report.get("schema") != "sdr8266.s3-v419-phase-sweep-comparison.v1":
        errors.append(f"{board_id}: wrong comparison receipt schema")
    if report.get("board_id") != board_id or report.get("dual_reset_order") != "RX-TX":
        errors.append(f"{board_id}: board/reset-order identity mismatch")
    if report.get("candidate_image_sha256", "").upper() != EXPECTED_IMAGE:
        errors.append(f"{board_id}: image hash mismatch")
    expected_shifts = list(range(84, 118))
    observed_shifts = [int(arm["destination_shift_bytes"]) for arm in arm_rows]
    if report.get("errors") or report.get("arm_count") != 34 or report.get("restored_radio_off_count") != 34:
        errors.append(f"{board_id}: full sweep validation/restoration gate failed")
    if len(arm_rows) != 34 or sorted(observed_shifts) != expected_shifts:
        errors.append(f"{board_id}: comparison receipt does not contain exactly offsets +84 through +117")
    return report, arm_rows, errors


def analyze(paths: dict[str, Path]) -> dict[str, Any]:
    errors: list[str] = []
    reports: dict[str, dict[str, Any]] = {}
    arms_by_board: dict[str, dict[int, dict[str, Any]]] = {}
    for board_id, path in paths.items():
        report, arm_rows, board_errors = validate_board(path, board_id)
        reports[board_id] = report
        errors.extend(board_errors)
        arms_by_board[board_id] = {int(arm["destination_shift_bytes"]): arm for arm in arm_rows}

    if reports.get("S3-A", {}).get("candidate_image_sha256") != reports.get("S3-B", {}).get("candidate_image_sha256"):
        errors.append("the board summaries do not use the same image")

    board_analysis: dict[str, Any] = {}
    all_rows: dict[str, list[dict[str, Any]]] = {}
    for board_id, arms in arms_by_board.items():
        rows: list[dict[str, Any]] = []
        for shift in sorted(arms):
            arm = arms[shift]
            base_phase = int(arm["destination_base_phase_mod32"])
            base_mod4 = int(arm.get("destination_base_phase_mod4", base_phase % 4))
            origin = int(arm.get("destination_origin_mod32", -1))
            stride = int(arm.get("destination_stride_bytes", -1))
            evidence_directory = Path(arm["evidence_directory"])
            benchmark = read_json(evidence_directory / "copy-benchmark.json")
            setup = benchmark.get("setup") or {}
            baseline_trials = [trial for trial in benchmark.get("trials", []) if trial.get("trial") == 0]
            mapped_trials = [trial for trial in benchmark.get("trials", []) if trial.get("trial") == 1]
            if len(baseline_trials) != 1 or baseline_trials[0].get("operations") != TRIAL0_OPERATIONS or baseline_trials[0].get("result") != "PASS":
                errors.append(f"{board_id} +{shift}: raw unshifted trial-0 baseline did not pass exactly 1,099 operations")
            if arm.get("result") == "PASS" and (
                len(mapped_trials) != 1 or mapped_trials[0].get("operations") != MAPPED_TRIAL_OPERATIONS or mapped_trials[0].get("result") != "PASS"
            ):
                errors.append(f"{board_id} +{shift}: raw mapped trial-1 receipt does not show a complete passing 5,920-operation epoch")
            raw_base_address = setup.get("mapped_trial_1_destination_base_address")
            derived_base_phase = (origin + shift) % 32
            if origin != 24 or stride != 1084:
                errors.append(f"{board_id} +{shift}: unexpected origin or stride in comparison receipt")
            if base_phase != derived_base_phase:
                errors.append(f"{board_id} +{shift}: receipt base phase does not equal (origin + shift) mod 32")
            if setup.get("destination_stride_bytes") != stride or setup.get("destination_origin_mod32") != origin:
                errors.append(f"{board_id} +{shift}: raw setup stride/origin disagrees with comparison receipt")
            if setup.get("post_canary_destination_base_shift_bytes") != shift:
                errors.append(f"{board_id} +{shift}: raw setup shift disagrees with comparison receipt")
            if raw_base_address is None:
                errors.append(f"{board_id} +{shift}: raw setup lacks mapped-trial destination base address")
                base_address = None
            else:
                base_address = parse_address(raw_base_address)
                if base_address is None:
                    errors.append(f"{board_id} +{shift}: raw setup destination base address is invalid")
                elif base_address % 32 != derived_base_phase:
                    errors.append(f"{board_id} +{shift}: full setup base address fails the derived phase check")
                if base_address is not None and base_address % 4 != base_mod4:
                    errors.append(f"{board_id} +{shift}: full setup base address disagrees with modulo-4 receipt")

            trial0_hits = sum((origin + operation * stride) % 32 == 28 for operation in range(TRIAL0_OPERATIONS))
            timeout_op = arm.get("timeout_operation_index")
            raw_tuple_validated: bool | None = None
            raw_destination_slot = None
            raw_source_offset = None
            raw_destination_offset = None
            raw_destination_address = None
            raw_transfer_bytes = None
            if timeout_op is None:
                mapped_operations = MAPPED_TRIAL_OPERATIONS
                mapped_prior_phase28_hits = None
                mapped_phase28_hits = phase28_count(base_phase, stride, mapped_operations)
                target_phase = None
                target_slot = None
                outcome = arm.get("result")
            else:
                timeout_op = int(timeout_op)
                mapped_operations = timeout_op
                mapped_prior_phase28_hits = phase28_count(base_phase, stride, timeout_op)
                mapped_phase28_hits = None
                target_slot = mapped_slot(timeout_op)
                target_phase = (base_phase + target_slot * stride) % 32
                outcome = arm.get("result")
                cycle_operation = timeout_op % CYCLE_OPERATIONS
                expected_source_offset = (cycle_operation * FRAME_BYTES) % SOURCE_PERIOD
                expected_destination_offset = target_slot * stride
                expected_transfer_bytes = TAIL_BYTES if cycle_operation == DESTINATION_SLOTS else FRAME_BYTES
                raw = benchmark.get("expected_boundary_timeout_record") or benchmark.get("unexpected_boundary_timeout_record")
                if raw is None or base_address is None:
                    errors.append(f"{board_id} +{shift}: timeout lacks raw record or full mapped base address")
                    raw_tuple_validated = False
                else:
                    raw_destination_slot = raw.get("destination_slot")
                    raw_source_offset = raw.get("src_offset")
                    raw_destination_offset = raw.get("dst_offset")
                    raw_destination_address = raw.get("dst_address")
                    raw_transfer_bytes = raw.get("bytes")
                    expected_destination_address = base_address + expected_destination_offset
                    parsed_destination_address = parse_address(raw_destination_address)
                    raw_tuple_validated = (
                        raw.get("trial") == 1
                        and raw.get("operation_index") == timeout_op
                        and raw_destination_slot == target_slot
                        and raw_source_offset == expected_source_offset
                        and raw_destination_offset == expected_destination_offset
                        and parsed_destination_address == expected_destination_address
                        and raw.get("dst_phase_mod32") == expected_destination_address % 32
                        and raw_transfer_bytes == expected_transfer_bytes
                    )
                    if not raw_tuple_validated:
                        errors.append(f"{board_id} +{shift}: raw timeout tuple disagrees with the full firmware-derived schedule")
                if target_phase != arm.get("timeout_destination_phase_mod32"):
                    errors.append(f"{board_id} +{shift}: mapped slot arithmetic disagrees with timeout receipt")
                if target_phase != 28:
                    errors.append(f"{board_id} +{shift}: recorded timeout is not at derived phase 28")

            if trial0_hits != 137:
                errors.append(f"{board_id} +{shift}: unshifted trial-0 phase-28 visitation count changed")
            if outcome == "PASS" and mapped_phase28_hits != 0:
                errors.append(f"{board_id} +{shift}: passing mapped epoch unexpectedly visits phase 28")
            if outcome == "INCONCLUSIVE" and (timeout_op is None or base_mod4 != 0):
                errors.append(f"{board_id} +{shift}: timeout base phase is not four-byte aligned")
            if outcome == "PASS" and (timeout_op is not None or base_mod4 == 0):
                errors.append(f"{board_id} +{shift}: passing mapped epoch has four-byte-aligned base phase")

            rows.append(
                {
                    "board_id": board_id,
                    "shift": shift,
                    "result": outcome,
                    "base_phase_mod32": base_phase,
                    "base_phase_mod4": base_mod4,
                    "base_address": f"0x{base_address:x}" if base_address is not None else None,
                    "origin_mod32": origin,
                    "stride_bytes": stride,
                    "trial0_phase28_destination_count": trial0_hits,
                    "mapped_trial1_operations_completed_before_timeout": mapped_operations,
                    "mapped_trial1_phase28_hits_before_timeout": mapped_prior_phase28_hits,
                    "mapped_trial1_phase28_hits_if_complete": mapped_phase28_hits,
                    "timeout_operation_index": timeout_op,
                    "timeout_destination_slot": target_slot,
                    "timeout_destination_phase_mod32": target_phase,
                    "raw_timeout_destination_slot": raw_destination_slot,
                    "raw_timeout_source_offset": raw_source_offset,
                    "raw_timeout_destination_offset": raw_destination_offset,
                    "raw_timeout_destination_address": raw_destination_address,
                    "raw_timeout_transfer_bytes": raw_transfer_bytes,
                    "raw_timeout_tuple_validated": raw_tuple_validated,
                    "timeout_signature_validated": arm.get("timeout_signature_validated"),
                    "timeout_window": arm.get("timeout_window"),
                }
            )
        all_rows[board_id] = rows
        timeout_rows = [row for row in rows if row["timeout_operation_index"] is not None]
        pass_rows = [row for row in rows if row["result"] == "PASS"]
        raw_timeout_valid_count = sum(row["raw_timeout_tuple_validated"] is True for row in timeout_rows)
        if raw_timeout_valid_count != len(timeout_rows):
            errors.append(f"{board_id}: not every raw timeout tuple validated")
        board_analysis[board_id] = {
            "arm_count": len(rows),
            "timeout_count": len(timeout_rows),
            "raw_timeout_tuple_validated_count": raw_timeout_valid_count,
            "raw_timeout_tuple_count": len(timeout_rows),
            "setup_base_phase_checks_passed": sum(row["base_address"] is not None for row in rows),
            "pass_count": len(pass_rows),
            "timeout_base_phase_mod4_counts": dict(sorted(Counter(row["base_phase_mod4"] for row in timeout_rows).items())),
            "pass_base_phase_mod4_counts": dict(sorted(Counter(row["base_phase_mod4"] for row in pass_rows).items())),
            "baseline_trial0_phase28_destination_hits_per_arm": sorted({row["trial0_phase28_destination_count"] for row in rows}),
            "completed_mapped_pass_phase28_hits": sorted({row["mapped_trial1_phase28_hits_if_complete"] for row in pass_rows}),
            "phase28_hits_before_timeout_min": min(row["mapped_trial1_phase28_hits_before_timeout"] for row in timeout_rows),
            "phase28_hits_before_timeout_max": max(row["mapped_trial1_phase28_hits_before_timeout"] for row in timeout_rows),
        }

    exact_board_match = len(all_rows.get("S3-A", [])) == len(all_rows.get("S3-B", [])) == 34
    for a, b in zip(all_rows.get("S3-A", []), all_rows.get("S3-B", [])):
        if any(a[key] != b[key] for key in (
            "shift", "result", "base_phase_mod32", "timeout_operation_index",
            "timeout_destination_slot", "timeout_destination_phase_mod32",
            "timeout_signature_validated", "trial0_phase28_destination_count",
            "mapped_trial1_phase28_hits_before_timeout", "mapped_trial1_phase28_hits_if_complete",
        )):
            exact_board_match = False
            errors.append(f"+{a['shift']}: derived phase/alignment schedule differs across boards")

    return {
        "schema": "sdr8266.s3-v419-stride-alignment-analysis.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "image_sha256": EXPECTED_IMAGE,
        "board_summaries": {key: display_path(value) for key, value in paths.items()},
        "schedule_constants": {
            "destination_origin_mod32": 24,
            "destination_stride_bytes": 1084,
            "destination_stride_mod32": 28,
            "destination_stride_mod4": 0,
            "first_trial_operations": TRIAL0_OPERATIONS,
            "mapped_trial_operations": MAPPED_TRIAL_OPERATIONS,
            "cycle_operations": CYCLE_OPERATIONS,
            "destination_slots": DESTINATION_SLOTS,
            "post_boundary_rotation": POST_BOUNDARY_ROTATION,
            "rotation_start_operation": ROTATION_START_OPERATION,
            "slot_rule": "slot=cycle_operation for the tail; otherwise (cycle_operation + 3) modulo 1098 only when global mapped-trial operation >= 655",
            "trial0_rule": "unshifted sequential destination starts; slot equals operation index, with the final short tail in slot 1098",
            "raw_timeout_validation": "trial, operation, destination slot, source offset, destination offset, full destination address, phase, and transfer length are checked against each per-arm copy-benchmark.json receipt",
        },
        "board_analysis": board_analysis,
        "derived_schedules_match_across_boards": exact_board_match,
        "interpretation": (
            "All mapped-trial timeout arms start at a base phase divisible by four; every mapped-trial PASS arm starts "
            "at a base phase congruent to 1, 2, or 3 modulo four. Since the 1,084-byte stride is divisible by four, "
            "mapped destination-address phases retain the base's modulo-four class: the passing mapped epochs never "
            "visit phase 28, while the timed-out mapped epochs do. This means the v4.19 full sweep does not isolate "
            "phase-28 visitation from base alignment. It does show phase 28 is not sufficient: the common unshifted "
            "1,099-operation baseline visits phase 28 137 times and passes, and the timed-out mapped epochs complete "
            "many earlier phase-28 operations before their timeout. The remaining question is an interaction between "
            "mapped address/alignment and operation/reset position, not a standalone modulo-32 rule."
        ),
        "errors": errors,
        "arms": all_rows,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# ESP32-S3 v4.19 stride/alignment audit",
        "",
        f"- **Image:** `{report['image_sha256']}`",
        "- **Boards:** S3-A and S3-B, each full RX→TX 34-offset sweep",
        "- **Derived schedules match across boards:** " + ("yes" if report["derived_schedules_match_across_boards"] else "no"),
        "- **Destination stride:** 1,084 bytes (`mod 32 = 28`, `mod 4 = 0`)",
        "",
        report["interpretation"],
        "",
        "| Shift | Base phase | Base mod 4 | Outcome | Mapped trial-1 phase-28 hits before timeout / full-run count | Timeout operation / slot |",
        "|---:|---:|---:|---|---:|---|",
    ]
    for board_id in ("S3-A", "S3-B"):
        lines.extend(["", f"## {board_id}", ""])
        for row in report["arms"][board_id]:
            hits = row["mapped_trial1_phase28_hits_before_timeout"]
            if hits is None:
                hits = row["mapped_trial1_phase28_hits_if_complete"]
            timeout = "—" if row["timeout_operation_index"] is None else f"{row['timeout_operation_index']} / {row['timeout_destination_slot']}"
            lines.append(
                f"| +{row['shift']} | {row['base_phase_mod32']} | {row['base_phase_mod4']} | {row['result']} | {hits} | {timeout} |"
            )
    lines.extend(
        [
            "",
            "The unshifted first trial uses origin phase 24 and the same 1,084-byte stride. Its sequential 1,099 destination starts visit phase 28 exactly 137 times; that baseline passes on every arm. In the mapped trial, each timeout occurs after 81–302 earlier phase-28 destination starts also completed. A single phase-28 access is therefore not sufficient to cause the observed timeout, but the sweep confounds mapped phase-28 visitation with a four-byte-aligned base: the passing mapped trials never visit phase 28.",
            "",
            "Next discriminator: use one radio-off image with runtime mapped stride, base shift, and pre-boundary slot rotation. The 1,085-byte cells target phase 28 at operation 652 across base phases 12 and 15, then use phase-31 cells to place phase 28 at operation 653. The same-image +84/+87 stride-1,084 anchors preserve the v4.19 schedule. See the [generated v4.20 schedule plan](../../offline/s3-psram-copybench-20261203-v420-stride-rotation-plan.md) for the exact six-cell matrix, operation windows, and allocation sizing. A timeout remains INCONCLUSIVE unless integrity completes.",
            "",
        ]
    )
    if report["errors"]:
        lines.extend(["## Validation errors", ""])
        lines.extend(f"- {error}" for error in report["errors"])
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    base = root / "evidence/physical/auxiliary"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--s3-a", type=Path, default=base / "s3-psram-copybench-20261202-v419-S3-A-RX-TX-summary.json")
    parser.add_argument("--s3-b", type=Path, default=base / "s3-psram-copybench-20261202-v419-runtime-phase-sweep-summary.json")
    parser.add_argument("--json-out", type=Path, default=base / "s3-psram-copybench-20261202-v419-stride-alignment-analysis.json")
    parser.add_argument("--markdown-out", type=Path, default=base / "s3-psram-copybench-20261202-v419-stride-alignment-analysis.md")
    args = parser.parse_args()
    report = analyze({"S3-A": args.s3_a, "S3-B": args.s3_b})
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    args.markdown_out.write_text(render_markdown(report), encoding="utf-8")
    print(
        json.dumps(
            {
                "derived_schedules_match_across_boards": report["derived_schedules_match_across_boards"],
                "board_analysis": report["board_analysis"],
                "errors": report["errors"],
                "json_out": str(args.json_out),
                "markdown_out": str(args.markdown_out),
            },
            indent=2,
        )
    )
    return 0 if not report["errors"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

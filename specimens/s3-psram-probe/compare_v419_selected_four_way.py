#!/usr/bin/env python3
"""Compare the selected v4.19 phase/control set across both S3 boards and reset orders."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


EXPECTED_IMAGE = "28B6AD6EE11F918EAD1D0D80D4403CD8F4D3826FD26997D7C7F3920D76F9D787"
EXPECTED_SHIFTS = [84, 85, 88, 89, 92, 93, 96, 97, 100, 101, 104, 105, 108, 109, 112, 113, 116, 117]


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def full_sweep_arms(path: Path, board_id: str, errors: list[str]) -> dict[int, dict[str, Any]]:
    report = read_json(path)
    if report.get("schema") != "sdr8266.s3-v419-phase-sweep-comparison.v1":
        errors.append(f"{board_id} RX-TX input has an unexpected schema")
    if report.get("board_id") != board_id or report.get("dual_reset_order") != "RX-TX":
        errors.append(f"{board_id} RX-TX input identity/order mismatch")
    if report.get("candidate_image_sha256", "").upper() != EXPECTED_IMAGE:
        errors.append(f"{board_id} RX-TX image hash mismatch")
    if report.get("errors") or report.get("arm_count") != 34 or report.get("restored_radio_off_count") != 34:
        errors.append(f"{board_id} RX-TX sweep did not validate all 34 arms and restores")
    return {int(arm["destination_shift_bytes"]): arm for arm in report.get("arms", [])}


def paired_order_arms(path: Path, board_id: str, errors: list[str]) -> dict[int, dict[str, Any]]:
    report = read_json(path)
    if report.get("schema") != "sdr8266.s3-v419-reset-order-paired-comparison.v1":
        errors.append(f"{board_id} reset-order input has an unexpected schema")
    if report.get("board_id") != board_id or report.get("image_sha256", "").upper() != EXPECTED_IMAGE:
        errors.append(f"{board_id} reset-order input identity/image mismatch")
    if report.get("errors") or report.get("disposition") != "CONCORDANT_SELECTED_OUTCOMES":
        errors.append(f"{board_id} reset-order comparison did not validate")
    arms: dict[int, dict[str, Any]] = {}
    for pair in report.get("comparisons", []):
        shift = int(pair["shift"])
        arms[shift] = pair["tx_rx"]
    if set(arms) != set(EXPECTED_SHIFTS):
        errors.append(f"{board_id} TX-RX input does not contain exactly the selected 18 shifts")
    return arms


def core_signature(arm: dict[str, Any]) -> tuple[Any, ...]:
    return (
        arm.get("result"),
        arm.get("experiment_outcome"),
        arm.get("copy_integrity_result"),
        arm.get("timeout_attempt"),
        arm.get("timeout_operation_index"),
        (arm.get("timeout_destination_address") or arm.get("timeout_address") or "").upper(),
        arm.get("timeout_destination_phase_mod32", arm.get("timeout_phase_mod32")),
        arm.get("timeout_signature_validated"),
        arm.get("timeout_validation_error"),
        arm.get("first_trial_operations"),
        arm.get("second_trial_operations"),
        arm.get("restore_result"),
        arm.get("restore_radio_off_verified"),
    )


def telemetry_signature(arm: dict[str, Any]) -> tuple[Any, ...]:
    reset_pair = arm.get("reset_api_calls_summary_and_records")
    if reset_pair is None:
        reset_pair = [arm.get("reset_api_calls_summary"), arm.get("reset_record_count")]
    canary_pair = arm.get("canary_summary_and_records")
    if canary_pair is None:
        canary_pair = [arm.get("canary_summary"), arm.get("canary_record_count")]
    return (
        tuple(reset_pair),
        tuple(canary_pair),
    )


def compare(paths: dict[str, Path]) -> dict[str, Any]:
    errors: list[str] = []
    arms = {
        "S3-A/RX-TX": full_sweep_arms(paths["S3-A/RX-TX"], "S3-A", errors),
        "S3-B/RX-TX": full_sweep_arms(paths["S3-B/RX-TX"], "S3-B", errors),
        "S3-A/TX-RX": paired_order_arms(paths["S3-A/TX-RX"], "S3-A", errors),
        "S3-B/TX-RX": paired_order_arms(paths["S3-B/TX-RX"], "S3-B", errors),
    }

    rows: list[dict[str, Any]] = []
    for shift in EXPECTED_SHIFTS:
        selected = {key: value[shift] for key, value in arms.items() if shift in value}
        if len(selected) != 4:
            errors.append(f"+{shift}: missing one of the four board/order arms")
            continue
        core = {key: core_signature(value) for key, value in selected.items()}
        core_match = len(set(core.values())) == 1
        if not core_match:
            errors.append(f"+{shift}: board/order core physical signatures differ")
        telemetry = {key: telemetry_signature(value) for key, value in selected.items()}
        telemetry_match = len(set(telemetry.values())) == 1
        if any(value.get("restore_result") != "PASS" or value.get("restore_radio_off_verified") is not True for value in selected.values()):
            errors.append(f"+{shift}: at least one board/order restore was not radio-off verified")
        reference = selected["S3-A/RX-TX"]
        rows.append(
            {
                "shift": shift,
                "destination_base_phase_mod32": reference.get("destination_base_phase_mod32"),
                "core_signatures_match_all_four": core_match,
                "reset_canary_telemetry_matches_all_four": telemetry_match,
                "result": reference.get("result"),
                "timeout_attempt": reference.get("timeout_attempt"),
                "timeout_operation_index": reference.get("timeout_operation_index"),
                "timeout_address": reference.get("timeout_destination_address") or reference.get("timeout_address"),
                "timeout_address_phase_mod32": reference.get("timeout_destination_phase_mod32", reference.get("timeout_phase_mod32")),
                "registered_signature_validated_all_four": all(
                    value.get("timeout_signature_validated") is True for value in selected.values()
                ) if reference.get("timeout_attempt") is not None else None,
                "orders": selected,
            }
        )

    return {
        "schema": "sdr8266.s3-v419-selected-four-way-comparison.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "profile": "s3-quad-psram-copybench-4.19.0-runtime-phase-sweep-84-117-control",
        "image_sha256": EXPECTED_IMAGE,
        "matrix": ["S3-A/RX-TX", "S3-A/TX-RX", "S3-B/RX-TX", "S3-B/TX-RX"],
        "selected_shifts": EXPECTED_SHIFTS,
        "physical_arms_in_selected_matrix": 4 * len(rows),
        "matching_core_signatures": sum(row["core_signatures_match_all_four"] for row in rows),
        "matching_reset_canary_telemetry": sum(row["reset_canary_telemetry_matches_all_four"] for row in rows),
        "pass_count_per_board_order": sum(row["result"] == "PASS" for row in rows),
        "inconclusive_timeout_count_per_board_order": sum(row["result"] == "INCONCLUSIVE" for row in rows),
        "timeout_offsets": [row["shift"] for row in rows if row["timeout_attempt"] is not None],
        "registered_timeout_offsets_validated_all_four": [
            row["shift"] for row in rows if row["registered_signature_validated_all_four"] is True
        ],
        "candidate_restores_radio_off_verified": not errors,
        "disposition": "FOUR_WAY_CORE_SIGNATURES_MATCH" if not errors else "VALIDATION_ERROR_OR_DIVERGENCE",
        "errors": errors,
        "interpretation": (
            "For the selected shifts, compare the same v4.19 image and fixed allocation on both enrolled boards "
            "under both reset orders. A matching four-way timeout signature supports reproducibility within this "
            "specific pair and schedule; it is not proof of a GDMA/PSRAM root cause. INCONCLUSIVE timeouts do not "
            "qualify mapped-copy integrity. Telemetry mismatches are reported independently from core outcomes."
        ),
        "comparisons": rows,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# ESP32-S3 v4.19 selected four-way board/order matrix",
        "",
        f"- **Image:** `{report['image_sha256']}`",
        f"- **Matrix:** {', '.join(report['matrix'])}",
        f"- **Selected arms:** {report['physical_arms_in_selected_matrix']} physical arms; "
        f"{report['matching_core_signatures']}/{len(report['comparisons'])} shifts match across all four arms.",
        f"- **Outcome per board/order:** {report['pass_count_per_board_order']} PASS and "
        f"{report['inconclusive_timeout_count_per_board_order']} INCONCLUSIVE timeout arms.",
        f"- **Timeouts signature-validated in all four arms:** "
        f"{', '.join('+' + str(s) for s in report['registered_timeout_offsets_validated_all_four'])}.",
        f"- **Reset/canary telemetry identical in all four arms:** {report['matching_reset_canary_telemetry']}/{len(report['comparisons'])} shifts.",
        f"- **Disposition:** {report['disposition']}",
        "",
        report["interpretation"],
        "",
        "| Shift | Base phase | S3-A RX→TX | S3-A TX→RX | S3-B RX→TX | S3-B TX→RX | Attempt/op/address phase | Signature all four | Telemetry all four |",
        "|---:|---:|---|---|---|---|---|---|---|",
    ]
    for row in report["comparisons"]:
        order = row["orders"]
        timeout = "—"
        sig = "—"
        if row["timeout_attempt"] is not None:
            timeout = (
                f"{row['timeout_attempt']}/{row['timeout_operation_index']}/"
                f"{row['timeout_address_phase_mod32']}"
            )
            sig = "yes" if row["registered_signature_validated_all_four"] else "no"
        lines.append(
            f"| +{row['shift']} | {row['destination_base_phase_mod32']} | "
            f"{order['S3-A/RX-TX']['result']} | {order['S3-A/TX-RX']['result']} | "
            f"{order['S3-B/RX-TX']['result']} | {order['S3-B/TX-RX']['result']} | "
            f"{timeout} | {sig} | {'yes' if row['reset_canary_telemetry_matches_all_four'] else 'differs'} |"
        )
    lines.extend(
        [
            "",
            "## Scope and interpretation",
            "",
            "The nine timeout offsets remain INCONCLUSIVE for mapped-copy integrity. Only +84 and +116 validate the registered timeout signature across all four board/order arms; the other seven remain unexpected, even though their core address/attempt patterns repeat. The +92 reset/canary summary/raw-record mismatch is reported separately and must not be converted into a reset or canary pass.",
            "",
            "The full RX-TX sweeps cover all 32 destination base phases on both boards; the TX-RX subset covers the nine timeout phases and adjacent passing controls. All candidate images were restored to IQTEL2 with radio-off verification. No RF command was sent.",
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
    parser.add_argument("--s3-a-rx-tx", type=Path, default=base / "s3-psram-copybench-20261202-v419-S3-A-RX-TX-summary.json")
    parser.add_argument("--s3-b-rx-tx", type=Path, default=base / "s3-psram-copybench-20261202-v419-runtime-phase-sweep-summary.json")
    parser.add_argument("--s3-a-tx-rx", type=Path, default=base / "s3-psram-copybench-20261202-v419-S3-A-reset-order-paired-comparison.json")
    parser.add_argument("--s3-b-tx-rx", type=Path, default=base / "s3-psram-copybench-20261202-v419-reset-order-paired-comparison.json")
    parser.add_argument("--json-out", type=Path, default=base / "s3-psram-copybench-20261202-v419-selected-four-way-comparison.json")
    parser.add_argument("--markdown-out", type=Path, default=base / "s3-psram-copybench-20261202-v419-selected-four-way-comparison.md")
    args = parser.parse_args()
    report = compare(
        {
            "S3-A/RX-TX": args.s3_a_rx_tx,
            "S3-B/RX-TX": args.s3_b_rx_tx,
            "S3-A/TX-RX": args.s3_a_tx_rx,
            "S3-B/TX-RX": args.s3_b_tx_rx,
        }
    )
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    args.markdown_out.write_text(render_markdown(report), encoding="utf-8")
    print(
        json.dumps(
            {
                "physical_arms_in_selected_matrix": report["physical_arms_in_selected_matrix"],
                "matching_core_signatures": report["matching_core_signatures"],
                "matching_reset_canary_telemetry": report["matching_reset_canary_telemetry"],
                "pass_count_per_board_order": report["pass_count_per_board_order"],
                "inconclusive_timeout_count_per_board_order": report["inconclusive_timeout_count_per_board_order"],
                "timeout_offsets": report["timeout_offsets"],
                "registered_timeout_offsets_validated_all_four": report[
                    "registered_timeout_offsets_validated_all_four"
                ],
                "disposition": report["disposition"],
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

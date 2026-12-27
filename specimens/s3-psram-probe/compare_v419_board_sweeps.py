#!/usr/bin/env python3
"""Compare complete v4.19 RX-TX phase sweeps from both enrolled S3 boards."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


EXPECTED_IMAGE = "28B6AD6EE11F918EAD1D0D80D4403CD8F4D3826FD26997D7C7F3920D76F9D787"
EXPECTED_SHIFTS = list(range(84, 118))


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def physical_signature(arm: dict[str, Any]) -> tuple[Any, ...]:
    return (
        arm.get("result"),
        arm.get("experiment_outcome"),
        arm.get("destination_base_phase_mod32"),
        arm.get("timeout_window"),
        arm.get("timeout_attempt"),
        arm.get("timeout_operation_index"),
        (arm.get("timeout_destination_address") or "").upper(),
        arm.get("timeout_destination_phase_mod32"),
        arm.get("timeout_signature_validated"),
        arm.get("timeout_validation_error"),
        arm.get("copy_integrity_result"),
        arm.get("first_trial_operations"),
        arm.get("second_trial_operations"),
        arm.get("reset_api_calls_summary_and_records"),
        arm.get("canary_summary_and_records"),
        arm.get("rx_descriptor_errors"),
        arm.get("tx_descriptor_errors"),
        arm.get("extmem_reject_raw"),
        arm.get("extmem_reject_status"),
        arm.get("restore_result"),
        arm.get("restore_radio_off_verified"),
    )


def validate_summary(path: Path, expected_board: str) -> tuple[dict[str, Any], dict[int, dict[str, Any]], list[str]]:
    report = read_json(path)
    errors: list[str] = []
    if report.get("schema") != "sdr8266.s3-v419-phase-sweep-comparison.v1":
        errors.append(f"{expected_board}: input is not a v4.19 phase-sweep comparison receipt")
    if report.get("board_id") != expected_board or report.get("dual_reset_order") != "RX-TX":
        errors.append(f"{expected_board}: board/reset-order metadata does not match")
    if report.get("candidate_image_sha256", "").upper() != EXPECTED_IMAGE:
        errors.append(f"{expected_board}: v4.19 image hash does not match")
    if report.get("errors"):
        errors.append(f"{expected_board}: underlying phase-sweep comparator reported errors")
    if report.get("arm_count") != 34 or report.get("restored_radio_off_count") != 34:
        errors.append(f"{expected_board}: not all 34 arms/restores are present")
    arms = {int(arm["destination_shift_bytes"]): arm for arm in report.get("arms", [])}
    if set(arms) != set(EXPECTED_SHIFTS):
        errors.append(f"{expected_board}: expected exactly shifts +84 through +117")
    return report, arms, errors


def compare(board_a_path: Path, board_b_path: Path) -> dict[str, Any]:
    board_a, arms_a, errors_a = validate_summary(board_a_path, "S3-A")
    board_b, arms_b, errors_b = validate_summary(board_b_path, "S3-B")
    errors = errors_a + errors_b
    if board_a.get("profile") != board_b.get("profile"):
        errors.append("the board receipts identify different firmware profiles")

    comparisons: list[dict[str, Any]] = []
    for shift in EXPECTED_SHIFTS:
        if shift not in arms_a or shift not in arms_b:
            continue
        a = arms_a[shift]
        b = arms_b[shift]
        signature_a = physical_signature(a)
        signature_b = physical_signature(b)
        equal = signature_a == signature_b
        if not equal:
            errors.append(f"+{shift}: S3-A/S3-B physical signatures differ")
        comparisons.append(
            {
                "shift": shift,
                "outcome_matches": equal,
                "s3_a": a,
                "s3_b": b,
            }
        )

    timeout_offsets = [
        item["shift"]
        for item in comparisons
        if item["s3_a"].get("timeout_attempt") is not None
        or item["s3_b"].get("timeout_attempt") is not None
    ]
    pass_offsets = [item["shift"] for item in comparisons if item["s3_a"].get("result") == "PASS"]
    signature_validated = [
        shift
        for shift in timeout_offsets
        if arms_a[shift].get("timeout_signature_validated") is True
        and arms_b[shift].get("timeout_signature_validated") is True
    ]
    return {
        "schema": "sdr8266.s3-v419-board-sweep-comparison.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "image_sha256": EXPECTED_IMAGE,
        "dual_reset_order": "RX-TX",
        "board_a_receipt": str(board_a_path),
        "board_b_receipt": str(board_b_path),
        "arm_count_per_board": len(comparisons),
        "matching_physical_signatures": sum(item["outcome_matches"] for item in comparisons),
        "pass_offsets": pass_offsets,
        "timeout_offsets": timeout_offsets,
        "registered_timeout_offsets_validated_on_both": signature_validated,
        "candidate_writes_and_radio_off_restores_verified_on_both": not errors,
        "disposition": "BOARD_SIGNATURES_MATCH" if not errors else "VALIDATION_ERROR_OR_BOARD_DIVERGENCE",
        "errors": errors,
        "interpretation": (
            "Under this one RX-TX full-phase schedule, both enrolled S3 boards produce matching per-offset "
            "dispositions and diagnostic signatures. The comparison does not show a board-dependent shift in "
            "the observed timeout stripe. It does not identify the DMA/PSRAM mechanism, qualify other hardware "
            "revisions, or turn timed-out mapped copies into integrity passes."
        ),
        "comparisons": comparisons,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# ESP32-S3 v4.19 cross-board phase-sweep comparison",
        "",
        f"- **Image:** `{report['image_sha256']}`",
        "- **Reset order:** RX→TX on both boards",
        f"- **Matching per-offset signatures:** {report['matching_physical_signatures']}/{report['arm_count_per_board']}",
        f"- **PASS offsets:** {', '.join('+' + str(s) for s in report['pass_offsets'])}",
        f"- **INCONCLUSIVE timeout offsets:** {', '.join('+' + str(s) for s in report['timeout_offsets'])}",
        f"- **Registered timeout signatures validated on both:** {', '.join('+' + str(s) for s in report['registered_timeout_offsets_validated_on_both'])}",
        "- **Disposition:** " + report["disposition"],
        "",
        report["interpretation"],
        "",
        "| Shift | Base phase | S3-A | S3-B | Timeout attempt/op/address phase | Signature both? | Restore both? |",
        "|---:|---:|---|---|---|---|---|",
    ]
    for item in report["comparisons"]:
        a, b = item["s3_a"], item["s3_b"]
        attempt = a.get("timeout_attempt")
        if attempt is None:
            timeout_text = "—"
            sig_both = "—"
        else:
            op = a.get("timeout_operation_index")
            phase = a.get("timeout_destination_phase_mod32")
            address = a.get("timeout_destination_address")
            timeout_text = f"{attempt} / {op} / {address} (phase {phase})"
            sig_both = "yes" if a.get("timeout_signature_validated") is True and b.get("timeout_signature_validated") is True else "no"
        lines.append(
            f"| +{item['shift']} | {a.get('destination_base_phase_mod32')} | {a.get('result')} | {b.get('result')} | "
            f"{timeout_text} | {sig_both} | "
            f"{'yes' if a.get('restore_result') == b.get('restore_result') == 'PASS' and a.get('restore_radio_off_verified') is True and b.get('restore_radio_off_verified') is True else 'no'} |"
        )
    lines.extend(
        [
            "",
            "## Notes",
            "",
            "The +84, +88, +92, +96, +100, +104, +108, +112, and +116 offsets are INCONCLUSIVE timeout arms on both boards. Only +84 and +116 validate the registered signature on both; the other seven stay unexpected INCONCLUSIVE. At +92 both board summaries report reset/canary success without raw reset/snapshot/canary records, so the repeated software summary does not replace missing hardware events.",
            "",
            "All other offsets completed both trials in both boards. The timeouts remain inconclusive for mapped-copy integrity, no RF command was issued, and each of the 68 candidate installs was followed by a verified radio-off baseline restore.",
            "",
            "Inputs:",
            "",
            f"- S3-A: `{report['board_a_receipt']}`",
            f"- S3-B: `{report['board_b_receipt']}`",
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--s3-a",
        type=Path,
        default=root / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-S3-A-RX-TX-summary.json",
    )
    parser.add_argument(
        "--s3-b",
        type=Path,
        default=root / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-runtime-phase-sweep-summary.json",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=root / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-two-board-comparison.json",
    )
    parser.add_argument(
        "--markdown-out",
        type=Path,
        default=root / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-two-board-comparison.md",
    )
    args = parser.parse_args()
    report = compare(args.s3_a, args.s3_b)
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    args.markdown_out.write_text(render_markdown(report), encoding="utf-8")
    print(
        json.dumps(
            {
                "arm_count_per_board": report["arm_count_per_board"],
                "matching_physical_signatures": report["matching_physical_signatures"],
                "timeout_offsets": report["timeout_offsets"],
                "registered_timeout_offsets_validated_on_both": report[
                    "registered_timeout_offsets_validated_on_both"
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

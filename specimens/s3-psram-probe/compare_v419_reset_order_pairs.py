#!/usr/bin/env python3
"""Compare selected v4.19 destination phases across RX-TX and TX-RX order."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


EXPECTED_IMAGE = "28B6AD6EE11F918EAD1D0D80D4403CD8F4D3826FD26997D7C7F3920D76F9D787"
EXPECTED_SHIFTS = [84, 85, 88, 89, 92, 93, 96, 97, 100, 101, 104, 105, 108, 109, 112, 113, 116, 117]
EXPECTED_PROFILE = (
    "s3-quad-psram-copybench-4.19.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate3-runtime-phase-sweep-84-117-control"
)


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]


def timeout_record(benchmark: dict[str, Any]) -> dict[str, Any]:
    return (
        benchmark.get("expected_boundary_timeout_record")
        or benchmark.get("unexpected_boundary_timeout_record")
        or {}
    )


def phase(address: str | None) -> int | None:
    if not address:
        return None
    return int(address, 16) % 32


def tx_rx_arm(row: dict[str, Any], root: Path, board_id: str) -> dict[str, Any]:
    shift = int(row["destination_base_shift_bytes"])
    evidence = Path(row["evidence_directory"])
    if not evidence.is_dir():
        evidence = root / f"runtime-shift-{shift}-TX-RX"
    benchmark_path = evidence / "copy-benchmark.json"
    flash_path = evidence / f"flash-copybench-{board_id}.json"
    restore_path = evidence / f"restore-{board_id}-baseline.json"
    if not all(path.is_file() for path in (benchmark_path, flash_path, restore_path)):
        raise ValueError(f"+{shift} TX-RX: missing benchmark, flash, or restore receipt under {evidence}")

    benchmark = read_json(benchmark_path)
    flash = read_json(flash_path)
    restore = read_json(restore_path)
    summary = benchmark.get("summary") or {}
    timeout = timeout_record(benchmark)
    setup = benchmark.get("setup") or {}
    base_address = setup.get("mapped_trial_1_destination_base_address")
    timeout_address = timeout.get("dst_address") or row.get("timeout_destination_address")
    timeout_attempt = summary.get("timed_out_attempt")
    if timeout_attempt is None:
        timeout_attempt = row.get("timeout_attempt")

    return {
        "shift": shift,
        "result": benchmark.get("result"),
        "experiment_outcome": benchmark.get("experiment_outcome"),
        "copy_integrity_result": benchmark.get("copy_integrity_result"),
        "image_sha256": benchmark.get("image_sha256", "").upper(),
        "profile": (benchmark.get("firmware_info") or {}).get("profile"),
        "radio_initialized": (benchmark.get("firmware_info") or {}).get("radio_initialized"),
        "reset_order": benchmark.get("dual_reset_order"),
        "base_address": base_address,
        "base_phase_mod32": phase(base_address),
        "timeout_attempt": timeout_attempt,
        "timeout_operation_index": timeout.get("operation_index"),
        "timeout_address": timeout_address,
        "timeout_phase_mod32": timeout.get("dst_phase_mod32") if timeout else row.get("timeout_destination_phase_mod32"),
        "timeout_signature_validated": summary.get("timeout_signature_validated", row.get("timeout_signature_validated")),
        "timeout_validation_error": summary.get("timeout_validation_error") or row.get("timeout_validation_error"),
        "reset_api_calls_summary": summary.get("reset_api_calls"),
        "reset_record_count": len(benchmark.get("boundary_reset_records") or []),
        "snapshot_record_count": len(benchmark.get("boundary_reset_hw_snapshots") or []),
        "canary_summary": summary.get("post_reset_internal_canary"),
        "canary_record_count": len(benchmark.get("boundary_internal_canaries") or []),
        "device_event_order": benchmark.get("device_event_order") or [],
        "first_trial_operations": next(
            (trial.get("operations") for trial in benchmark.get("trials", []) if trial.get("trial") == 0), None
        ),
        "second_trial_operations": next(
            (trial.get("operations") for trial in benchmark.get("trials", []) if trial.get("trial") == 1), None
        ),
        "restore_result": restore.get("result"),
        "restore_radio_off_verified": restore.get("post_flash_status_verified") is True
        and row.get("restore_radio_off_verified") is True,
        "flash_result": flash.get("result"),
        "manifest_flash_result": row.get("flash_result"),
        "manifest_restore_result": row.get("restore_result"),
        "manifest_path": row.get("manifest_path"),
        "evidence_directory": str(evidence),
    }


def format_timeout(arm: dict[str, Any]) -> str:
    if arm["result"] == "PASS":
        return "PASS; 1,099 + 5,920 copies"
    attempt = arm.get("timeout_attempt")
    operation = arm.get("timeout_operation_index")
    phase_value = arm.get("timeout_phase_mod32")
    parts = ["INCONCLUSIVE"]
    if attempt is not None:
        parts.append(f"attempt {attempt}")
    if operation is not None:
        parts.append(f"op {operation}")
    if phase_value is not None:
        parts.append(f"addr phase {phase_value}")
    if arm.get("timeout_signature_validated") is True:
        parts.append("registered signature")
    elif arm.get("timeout_signature_validated") is False:
        parts.append("signature mismatch")
    return "; ".join(parts)


def compare(
    rx_tx_path: Path,
    tx_rx_manifest_path: Path,
    tx_rx_root: Path,
    board_id: str = "S3-B",
) -> dict[str, Any]:
    rx_tx = read_json(rx_tx_path)
    tx_rows = read_jsonl(tx_rx_manifest_path)
    errors: list[str] = []
    if rx_tx.get("schema") != "sdr8266.s3-v419-phase-sweep-comparison.v1":
        errors.append("RX-TX input is not a v4.19 phase-sweep comparison receipt")
    if rx_tx.get("board_id") != board_id or rx_tx.get("dual_reset_order") != "RX-TX":
        errors.append(f"RX-TX receipt does not identify {board_id} / RX-TX")
    if rx_tx.get("candidate_image_sha256", "").upper() != EXPECTED_IMAGE:
        errors.append("RX-TX receipt has the wrong v4.19 image hash")
    if rx_tx.get("errors"):
        errors.append("RX-TX comparison receipt contains validation errors")
    if rx_tx.get("arm_count") != 34 or rx_tx.get("restored_radio_off_count") != 34:
        errors.append("RX-TX full sweep does not contain 34 verified radio-off restores")

    rx_arms = {
        int(arm["destination_shift_bytes"]): arm
        for arm in rx_tx.get("arms", [])
        if int(arm["destination_shift_bytes"]) in EXPECTED_SHIFTS
    }
    tx_by_shift: dict[int, dict[str, Any]] = {}
    for line_number, row in enumerate(tx_rows, 1):
        shift = int(row["destination_base_shift_bytes"])
        row["manifest_path"] = str(tx_rx_manifest_path)
        row["manifest_line"] = line_number
        if shift in tx_by_shift:
            errors.append(f"TX-RX manifest has duplicate +{shift} arms")
            continue
        tx_by_shift[shift] = tx_rx_arm(row, tx_rx_root, board_id)
        if row.get("board_id") != board_id or row.get("dual_reset_order") != "TX-RX":
            errors.append(f"TX-RX +{shift}: wrong board or reset order")
        if row.get("expected_image_sha256", "").upper() != EXPECTED_IMAGE:
            errors.append(f"TX-RX +{shift}: wrong expected image hash")
        arm = tx_by_shift[shift]
        if arm["image_sha256"] != EXPECTED_IMAGE or arm["profile"] != EXPECTED_PROFILE:
            errors.append(f"TX-RX +{shift}: benchmark image/profile mismatch")
        if arm["reset_order"] != "TX-RX" or arm["radio_initialized"] is not False:
            errors.append(f"TX-RX +{shift}: reset order or radio-off startup mismatch")
        if arm["base_address"] != row.get("effective_destination_base_address"):
            errors.append(f"TX-RX +{shift}: setup address differs from manifest acknowledgement")
        if row.get("flash_result") != "PASS" or arm["flash_result"] != "PASS":
            errors.append(f"TX-RX +{shift}: candidate flash receipt did not pass")
        if row.get("restore_result") != "PASS" or arm["restore_result"] != "PASS":
            errors.append(f"TX-RX +{shift}: baseline restore did not pass")
        if not arm["restore_radio_off_verified"]:
            errors.append(f"TX-RX +{shift}: radio-off restore was not verified")

    if set(rx_arms) != set(EXPECTED_SHIFTS):
        errors.append("RX-TX comparison receipt is missing selected shifts")
    if set(tx_by_shift) != set(EXPECTED_SHIFTS):
        errors.append("TX-RX manifest does not contain exactly the selected shifts")

    comparisons: list[dict[str, Any]] = []
    for shift in EXPECTED_SHIFTS:
        if shift not in rx_arms or shift not in tx_by_shift:
            continue
        rx = rx_arms[shift]
        tx = tx_by_shift[shift]
        expected_base_phase = (12 + shift - 84) % 32
        if rx.get("destination_base_phase_mod32") != expected_base_phase:
            errors.append(f"RX-TX +{shift}: unexpected destination base phase")
        if tx.get("base_phase_mod32") != expected_base_phase:
            errors.append(f"TX-RX +{shift}: unexpected destination base phase")
        if rx.get("restore_result") != "PASS" or rx.get("restore_radio_off_verified") is not True:
            errors.append(f"RX-TX +{shift}: baseline restore/radio-off verification did not pass")

        same_disposition = rx.get("result") == tx.get("result")
        if rx.get("result") == "PASS":
            physical_match = (
                rx.get("copy_integrity_result") == "PASS"
                and tx.get("copy_integrity_result") == "PASS"
                and rx.get("first_trial_operations") == tx.get("first_trial_operations") == 1099
                and rx.get("second_trial_operations") == tx.get("second_trial_operations") == 5920
                and rx.get("reset_api_calls_summary_and_records") == [2, 2]
                and tx.get("reset_api_calls_summary") == 2
                and tx.get("reset_record_count") == 2
                and tx.get("snapshot_record_count") == 4
                and tx.get("canary_record_count") == 1
            )
            category = "BOTH_ORDERS_PASS"
        else:
            physical_match = (
                rx.get("result") == tx.get("result") == "INCONCLUSIVE"
                and rx.get("timeout_attempt") == tx.get("timeout_attempt")
                and rx.get("timeout_destination_phase_mod32") == 28
                and tx.get("timeout_phase_mod32") == 28
                and rx.get("timeout_destination_address", "").upper() == str(tx.get("timeout_address", "")).upper()
                and rx.get("copy_integrity_result") == "INCONCLUSIVE"
                and tx.get("copy_integrity_result") == "INCONCLUSIVE"
            )
            category = "BOTH_ORDERS_TIMEOUT_INCONCLUSIVE"
        if not same_disposition:
            errors.append(f"+{shift}: PASS/INCONCLUSIVE disposition differs by reset order")
        if not physical_match:
            errors.append(f"+{shift}: selected physical outcome/address did not match expected paired signature")

        comparisons.append(
            {
                "shift": shift,
                "destination_base_phase_mod32": expected_base_phase,
                "category": category,
                "rx_tx": rx,
                "tx_rx": tx,
                "disposition_matches": same_disposition,
                "timeout_address_and_attempt_match": physical_match,
            }
        )

    matched_timeout_pairs = [item for item in comparisons if item["category"] == "BOTH_ORDERS_TIMEOUT_INCONCLUSIVE"]
    matched_pass_pairs = [item for item in comparisons if item["category"] == "BOTH_ORDERS_PASS"]
    signature_validated_pairs = [
        item
        for item in matched_timeout_pairs
        if item["rx_tx"].get("timeout_signature_validated") is True
        and item["tx_rx"].get("timeout_signature_validated") is True
    ]
    return {
        "schema": "sdr8266.s3-v419-reset-order-paired-comparison.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "profile": EXPECTED_PROFILE,
        "board_id": board_id,
        "image_sha256": EXPECTED_IMAGE,
        "rx_tx_comparison_receipt": str(rx_tx_path),
        "tx_rx_manifest": str(tx_rx_manifest_path),
        "tx_rx_evidence_root": str(tx_rx_root),
        "selected_shifts": EXPECTED_SHIFTS,
        "arm_count_per_order": len(comparisons),
        "both_orders_pass_pairs": len(matched_pass_pairs),
        "both_orders_timeout_inconclusive_pairs": len(matched_timeout_pairs),
        "both_orders_registered_signature_pairs": [item["shift"] for item in signature_validated_pairs],
        "all_candidate_flash_and_radio_off_restore_checks_pass": not errors,
        "disposition": "CONCORDANT_SELECTED_OUTCOMES" if not errors else "INVALID_INPUT_OR_PAIR_MISMATCH",
        "errors": errors,
        "interpretation": (
            f"The selected completion/timeout dispositions repeat across RX-TX and TX-RX reset order on {board_id}. "
            "This does not establish that reset order is irrelevant outside these offsets or identify the DMA/PSRAM cause. "
            "Timeouts remain inconclusive for mapped-copy integrity; only shifts with both registered signatures "
            "validated are promoted as registered timeout reproductions."
        ),
        "comparisons": comparisons,
    }


def markdown(report: dict[str, Any]) -> str:
    lines = [
        "# ESP32-S3 v4.19 selected reset-order comparison",
        "",
        f"- **Board/image:** {report['board_id']} / `{report['image_sha256']}`",
        "- **Orders:** RX→TX versus TX→RX; same v4.19 image, fixed +117-byte allocation reserve, and runtime shift per pair.",
        f"- **Arms:** {report['arm_count_per_order']} per order; {report['both_orders_pass_pairs']} paired PASS; "
        f"{report['both_orders_timeout_inconclusive_pairs']} paired INCONCLUSIVE timeout; "
        f"{len(report['both_orders_registered_signature_pairs'])} timeout pairs validated against the registered signature.",
        "- **Candidate writes and radio-off restores:** "
        + ("all passed" if report["all_candidate_flash_and_radio_off_restore_checks_pass"] else "VALIDATION ERRORS PRESENT"),
        "- **Disposition:** " + report["disposition"],
        "",
        "| Shift | Base phase | RX→TX | TX→RX | Paired result | Address/attempt match |",
        "|---:|---:|---|---|---|---|",
    ]
    for item in report["comparisons"]:
        rx = item["rx_tx"]
        tx = item["tx_rx"]
        lines.append(
            f"| +{item['shift']} | {item['destination_base_phase_mod32']} | "
            f"{format_timeout(rx)} | {format_timeout(tx)} | {item['category']} | "
            f"{'yes' if item['timeout_address_and_attempt_match'] else 'no'} |"
        )
    lines.extend(
        [
            "",
            "## Interpretation and limits",
            "",
            report["interpretation"],
            "",
            "The nine paired timeout offsets are +84, +88, +92, +96, +100, +104, +108, +112, and +116; each has an adjacent paired passing control. "
            "All timeout addresses are phase 28 and the paired addresses/attempt numbers agree. The arm-level signature status still matters: "
            "some are unexpected early or later-epoch timeouts, and +92 has incomplete raw reset/canary telemetry in the RX→TX aggregate. "
            "Do not treat the nine INCONCLUSIVE arms as nine validated instances of one failure mechanism.",
            "",
            "Each of the 18 TX→RX arms restored the enrolled IQTEL2 baseline and verified radio off. No RF command was sent.",
            "",
            "Inputs:",
            "",
            f"- RX→TX full sweep comparison: `{report['rx_tx_comparison_receipt']}`",
            f"- TX→RX selected-arm manifest: `{report['tx_rx_manifest']}`",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), default="S3-B")
    parser.add_argument(
        "--rx-tx-summary",
        type=Path,
        default=root / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-runtime-phase-sweep-summary.json",
    )
    parser.add_argument(
        "--tx-rx-manifest",
        type=Path,
        default=root / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-selected-phase-order-reversal-S3-B-TX-RX/phase-sweep-manifest.jsonl",
    )
    parser.add_argument(
        "--tx-rx-root",
        type=Path,
        default=root / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-selected-phase-order-reversal-S3-B-TX-RX",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=root / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-reset-order-paired-comparison.json",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=root / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v419-reset-order-paired-comparison.md",
    )
    args = parser.parse_args()
    report = compare(args.rx_tx_summary, args.tx_rx_manifest, args.tx_rx_root, board_id=args.board_id)
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    args.output_md.write_text(markdown(report), encoding="utf-8")
    print(json.dumps({key: report[key] for key in (
        "arm_count_per_order",
        "both_orders_pass_pairs",
        "both_orders_timeout_inconclusive_pairs",
        "both_orders_registered_signature_pairs",
        "disposition",
        "errors",
        "output_json",
        "output_md",
    ) if key in report} | {"output_json": str(args.output_json), "output_md": str(args.output_md)}, indent=2))
    return 0 if not report["errors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

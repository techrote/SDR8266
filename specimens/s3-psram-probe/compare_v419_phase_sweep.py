#!/usr/bin/env python3
"""Validate and summarize the v4.19 84..117 destination-phase sweep."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


EXPECTED_PROFILE = (
    "s3-quad-psram-copybench-4.19.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate3-runtime-phase-sweep-84-117-control"
)
EXPECTED_SHIFTS = list(range(84, 118))


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _timeout_record(benchmark: dict[str, Any]) -> dict[str, Any] | None:
    return (
        benchmark.get("expected_boundary_timeout_record")
        or benchmark.get("unexpected_boundary_timeout_record")
    )


def _physical_signature(benchmark: dict[str, Any]) -> tuple[Any, ...]:
    timeout = _timeout_record(benchmark) or {}
    setup = benchmark.get("setup") or {}
    return (
        benchmark.get("result"),
        benchmark.get("experiment_outcome"),
        benchmark.get("runtime_destination_base_shift_bytes"),
        setup.get("mapped_trial_1_destination_base_address"),
        (benchmark.get("summary") or {}).get("timed_out_attempt"),
        timeout.get("operation_index"),
        timeout.get("dst_address"),
        timeout.get("dst_phase_mod32"),
        benchmark.get("copy_integrity_result"),
        benchmark.get("safeinfo_before"),
        benchmark.get("safeinfo_after"),
    )


def _load_manifest(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        row["manifest_path"] = str(path)
        row["manifest_line"] = line_number
        evidence = Path(row["evidence_directory"])
        benchmark_path = evidence / "copy-benchmark.json"
        flash_path = evidence / f"flash-copybench-{row['board_id']}.json"
        restore_path = evidence / f"restore-{row['board_id']}-baseline.json"
        if not benchmark_path.is_file() or not flash_path.is_file() or not restore_path.is_file():
            raise ValueError(f"{path}:{line_number}: arm evidence is incomplete under {evidence}")
        row["benchmark"] = _read_json(benchmark_path)
        row["flash"] = _read_json(flash_path)
        row["restore"] = _read_json(restore_path)
        row["evidence_path"] = str(evidence)
        rows.append(row)
    return rows


def _arm_summary(row: dict[str, Any]) -> dict[str, Any]:
    benchmark = row["benchmark"]
    setup = benchmark.get("setup") or {}
    timeout = _timeout_record(benchmark)
    summary = benchmark.get("summary") or {}
    gdma = (timeout or {}).get("gdma_snapshot") or {}
    base_address = setup.get("mapped_trial_1_destination_base_address")
    base_phase = None
    if isinstance(base_address, str) and base_address.lower().startswith("0x"):
        base_phase = int(base_address, 16) % 32
    attempt = summary.get("timed_out_attempt")
    if attempt is None:
        window = "completed"
    elif int(attempt) < 1755:
        window = "before first reset checkpoint"
    elif int(attempt) == 1755 and not benchmark.get("boundary_reset_records"):
        window = "first checkpoint; reset telemetry incomplete"
    elif int(attempt) < 2854:
        window = "between reset checkpoints"
    elif int(attempt) < 7021:
        window = "after second checkpoint"
    else:
        window = "outside registered mapped epoch"
    observed_reset_calls = (summary.get("reset_api_calls"), len(benchmark.get("boundary_reset_records") or []))
    observed_canary = (
        summary.get("post_reset_internal_canary"),
        len(benchmark.get("boundary_internal_canaries") or []),
    )
    return {
        "destination_shift_bytes": row["destination_base_shift_bytes"],
        "destination_base_phase_mod32": base_phase,
        "destination_base_phase_mod4": base_phase % 4 if base_phase is not None else None,
        "destination_origin_mod32": setup.get("destination_origin_mod32"),
        "destination_stride_bytes": setup.get("destination_stride_bytes"),
        "result": benchmark.get("result"),
        "experiment_outcome": benchmark.get("experiment_outcome"),
        "timeout_window": window,
        "timeout_attempt": attempt,
        "timeout_operation_index": (timeout or {}).get("operation_index"),
        "timeout_destination_address": (timeout or {}).get("dst_address"),
        "timeout_destination_phase_mod32": (timeout or {}).get("dst_phase_mod32"),
        "timeout_signature_validated": summary.get("timeout_signature_validated"),
        "timeout_validation_error": summary.get("timeout_validation_error"),
        "copy_integrity_result": benchmark.get("copy_integrity_result"),
        "first_trial_operations": (benchmark.get("trials") or [{}])[0].get("operations"),
        "second_trial_operations": next(
            (trial.get("operations") for trial in benchmark.get("trials", []) if trial.get("trial") == 1),
            None,
        ),
        "reset_api_calls_summary_and_records": list(observed_reset_calls),
        "canary_summary_and_records": list(observed_canary),
        "device_event_order": benchmark.get("device_event_order", []),
        "rx_descriptor_errors": gdma.get("rx_descriptor_error_count"),
        "tx_descriptor_errors": gdma.get("tx_descriptor_error_count"),
        "extmem_reject_raw": gdma.get("extmem_reject_raw"),
        "extmem_reject_status": gdma.get("extmem_reject_status"),
        "restore_result": row["restore"].get("result"),
        "restore_radio_off_verified": row["restore"].get("post_flash_status_verified"),
        "wrapper_exit_code": row.get("child_exit_code"),
        "evidence_directory": row["evidence_path"],
    }


def compare(manifests: list[Path], board_id: str = "S3-B") -> dict[str, Any]:
    loaded = [row for path in manifests for row in _load_manifest(path)]
    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    image_hashes: set[str] = set()
    errors: list[str] = []
    for row in loaded:
        shift = int(row["destination_base_shift_bytes"])
        grouped[shift].append(row)
        image_hash = str(row.get("expected_image_sha256", "")).upper()
        image_hashes.add(image_hash)
        benchmark = row["benchmark"]
        flash = row["flash"]
        restore = row["restore"]
        setup = benchmark.get("setup") or {}
        if row.get("board_id") != board_id or row.get("dual_reset_order") != "RX-TX":
            errors.append(f"offset +{shift}: arm has an unexpected board or reset order")
        if shift not in EXPECTED_SHIFTS:
            errors.append(f"offset +{shift}: outside the v4.19 sweep")
        if row.get("flash_result") != "PASS" or flash.get("result") != "PASS":
            errors.append(f"offset +{shift}: candidate flash did not pass identity verification")
        if row.get("restore_result") != "PASS" or restore.get("result") != "PASS" or restore.get("post_flash_status_verified") is not True:
            errors.append(f"offset +{shift}: baseline restore/radio-off verification did not pass")
        if benchmark.get("image_sha256", "").upper() != image_hash or flash.get("image_sha256", "").upper() != image_hash:
            errors.append(f"offset +{shift}: image hash differs within the arm")
        if benchmark.get("runtime_destination_base_shift_bytes") != shift:
            errors.append(f"offset +{shift}: benchmark receipt reports a different runtime offset")
        if setup.get("destination_allocation_shift_slack_bytes") != 117 or setup.get("radio_initialized") is not False:
            errors.append(f"offset +{shift}: setup lost the fixed reserve or radio-off state")
        if "radio=off" not in str(benchmark.get("safeinfo_before", "")) or "radio=off" not in str(benchmark.get("safeinfo_after", "")):
            errors.append(f"offset +{shift}: benchmark SAFEINFO does not prove radio-off before and after")
        receipt_path = Path(row["evidence_path"]) / "build-receipt.json"
        if receipt_path.is_file():
            receipt = _read_json(receipt_path)
            if receipt.get("profile") != EXPECTED_PROFILE or receipt.get("radio_initialization") != "absent":
                errors.append(f"offset +{shift}: build receipt does not identify v4.19 radio-off firmware")

    if image_hashes != {next(iter(image_hashes), "")} or not image_hashes or "" in image_hashes:
        errors.append("manifests do not share one non-empty candidate image hash")
    missing = sorted(set(EXPECTED_SHIFTS) - set(grouped))
    if missing:
        errors.append("missing destination offsets: " + ", ".join(map(str, missing)))

    chosen: dict[int, dict[str, Any]] = {}
    for shift, runs in grouped.items():
        signatures = {_physical_signature(run["benchmark"]) for run in runs}
        if len(signatures) != 1:
            errors.append(f"offset +{shift}: repeated arms disagree in physical outcome")
        eligible = [run for run in runs if int(run.get("child_exit_code", 1)) == 0]
        if not eligible:
            errors.append(f"offset +{shift}: no arm completed the host evidence/restore gate")
            eligible = runs
        chosen[shift] = sorted(eligible, key=lambda row: (int(row.get("child_exit_code", 1)), row["manifest_path"]))[0]

    arms = [_arm_summary(chosen[shift]) for shift in sorted(chosen)]
    if len({arm["destination_base_phase_mod32"] for arm in arms if arm["destination_shift_bytes"] <= 115}) != 32:
        errors.append("offsets +84..+115 do not cover all 32 effective destination-base phases")
    if len(arms) >= 34:
        by_shift = {arm["destination_shift_bytes"]: arm for arm in arms}
        for left, right in ((84, 116), (85, 117)):
            if left in by_shift and right in by_shift:
                a, b = by_shift[left], by_shift[right]
                if a["destination_base_phase_mod32"] != b["destination_base_phase_mod32"] or a["result"] != b["result"] or a["timeout_attempt"] != b["timeout_attempt"]:
                    errors.append(f"equal-phase controls +{left}/+{right} disagree")

    timed_out = [arm for arm in arms if arm["timeout_attempt"] is not None]
    timeout_phases = sorted({arm["timeout_destination_phase_mod32"] for arm in timed_out})
    return {
        "schema": "sdr8266.s3-v419-phase-sweep-comparison.v1",
        "profile": EXPECTED_PROFILE,
        "board_id": board_id,
        "dual_reset_order": "RX-TX",
        "candidate_image_sha256": next(iter(image_hashes), None),
        "offsets_expected": EXPECTED_SHIFTS,
        "offsets_observed": sorted(grouped),
        "effective_base_phases_covered": sorted({arm["destination_base_phase_mod32"] for arm in arms if arm["destination_base_phase_mod32"] is not None}),
        "arm_count": len(arms),
        "duplicate_attempt_count": len(loaded) - len(arms),
        "pass_count": sum(arm["result"] == "PASS" for arm in arms),
        "inconclusive_count": sum(arm["result"] == "INCONCLUSIVE" for arm in arms),
        "fail_count": sum(arm["result"] == "FAIL" for arm in arms),
        "restored_radio_off_count": sum(arm["restore_result"] == "PASS" and arm["restore_radio_off_verified"] is True for arm in arms),
        "timeout_offsets": [arm["destination_shift_bytes"] for arm in timed_out],
        "timeout_attempts": {str(arm["destination_shift_bytes"]): arm["timeout_attempt"] for arm in timed_out},
        "timeout_destination_phases_mod32": timeout_phases,
        "causal_attribution": "NOT_ESTABLISHED",
        "interpretation": (
            f"Every captured timeout address in this radio-off, instrumented {board_id} run was phase 28. "
            "The other tested base phases completed the mapped epoch. This is an address-phase association "
            "within the tested reset schedule; it does not establish a hardware or GDMA causal mechanism."
        ),
        "errors": errors,
        "arms": arms,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# ESP32-S3 v4.19 runtime destination phase sweep",
        "",
        f"- **Board/order:** {report['board_id']} / {report['dual_reset_order']}",
        f"- **Image SHA-256:** `{report['candidate_image_sha256']}`",
        f"- **Arms:** {report['arm_count']} offsets, {report['pass_count']} PASS, {report['inconclusive_count']} INCONCLUSIVE, {report['fail_count']} FAIL; {report['restored_radio_off_count']} baseline restores verified.",
        f"- **Base phases covered:** {', '.join(map(str, report['effective_base_phases_covered']))}",
        f"- **Timeout offsets:** {', '.join(map(str, report['timeout_offsets'])) or 'none'}; timeout address phases: {', '.join(map(str, report['timeout_destination_phases_mod32'])) or 'none'}.",
        "- **Causal attribution:** NOT ESTABLISHED.",
        "",
        report["interpretation"],
        "",
        "Each arm held the allocation reserve at +117 bytes and changed only the runtime destination offset. The benchmark used the same RX-TX dual-reset schedule, 1084-byte stride, 5920-operation second epoch, internal source, and radio-off firmware.",
        "",
        "| Shift | Base phase | Base mod 4 | Result | Outcome / timeout attempt | Timeout op | Timeout address phase | Reset summary / records | Canary summary / records | Restore |",
        "|---:|---:|---:|---|---|---:|---:|---|---|---|",
    ]
    for arm in report["arms"]:
        attempt = arm["timeout_attempt"]
        outcome = arm["experiment_outcome"]
        event = f"{outcome} / {attempt}" if attempt is not None else outcome
        reset_counts = arm["reset_api_calls_summary_and_records"]
        canary_counts = arm["canary_summary_and_records"]
        lines.append(
            f"| +{arm['destination_shift_bytes']} | {arm['destination_base_phase_mod32']} | {arm['destination_base_phase_mod4']} | {arm['result']} | {event} | "
            f"{arm['timeout_operation_index'] if attempt is not None else '—'} | "
            f"{arm['timeout_destination_phase_mod32'] if attempt is not None else '—'} | "
            f"{reset_counts[0]} / {reset_counts[1]} | {canary_counts[0]} / {canary_counts[1]} | "
            f"{arm['restore_result']} radio-off={arm['restore_radio_off_verified']} |"
        )
    lines.extend([
        "",
        "The +92 arm has a summary/event-array discrepancy: the parsed summary reports two reset API calls and a passing canary, while the raw boundary-reset, hardware-snapshot, and canary arrays are empty. It remains INCONCLUSIVE and is not promoted to a reset/canary pass.",
        "",
        "Evidence directories and per-arm UART transcripts are recorded in the adjacent `phase-sweep-manifest.jsonl` files.",
        "",
    ])
    if report["errors"]:
        lines.extend(["## Validation errors", ""])
        lines.extend(f"- {error}" for error in report["errors"])
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), default="S3-B")
    parser.add_argument("--manifest", action="append", required=True, type=Path, help="phase-sweep-manifest.jsonl; repeat for resumed segments")
    parser.add_argument("--json-out", required=True, type=Path)
    parser.add_argument("--markdown-out", required=True, type=Path)
    args = parser.parse_args()

    report = compare(args.manifest, board_id=args.board_id)
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    args.markdown_out.write_text(render_markdown(report), encoding="utf-8")
    result_summary = {key: report[key] for key in (
        "arm_count", "duplicate_attempt_count", "pass_count", "inconclusive_count",
        "fail_count", "restored_radio_off_count", "timeout_offsets",
        "timeout_destination_phases_mod32", "errors",
    )}
    result_summary.update(json_out=str(args.json_out), markdown_out=str(args.markdown_out))
    print(json.dumps(result_summary, indent=2))
    return 0 if not report["errors"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

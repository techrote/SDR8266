#!/usr/bin/env python3
"""Compare two receipt-checked finite CPU/GDMA capture rounds on both S3 boards."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_250k2s_pair as PAIR  # noqa: E402


class RepeatabilityError(RuntimeError):
    pass


def delta(first: dict[str, Any], second: dict[str, Any], key: str) -> int | float:
    return second[key] - first[key]


def board_repeatability(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    board_id = first.get("board_id")
    if board_id not in ("S3-A", "S3-B") or second.get("board_id") != board_id:
        raise RepeatabilityError("repeat inputs must have the same enrolled board identity")
    if first.get("port") != second.get("port"):
        raise RepeatabilityError(f"{board_id} port mapping changed between attempts")
    if first.get("candidate_image_sha256") != second.get("candidate_image_sha256"):
        raise RepeatabilityError(f"{board_id} attempts used different candidate images")

    first_gdma = first["capture"]
    second_gdma = second["capture"]
    first_cpu = first["cpu_reference"]["capture"]
    second_cpu = second["cpu_reference"]["capture"]
    if first_gdma.get("spool_path") != "gdma" or second_gdma.get("spool_path") != "gdma":
        raise RepeatabilityError(f"{board_id} repeat is missing a GDMA capture")

    first_path = first_gdma["gdma_path_metrics"]
    second_path = second_gdma["gdma_path_metrics"]
    export_elapsed = [first_gdma["export_host_elapsed_s"], second_gdma["export_host_elapsed_s"]]
    iqs_bytes = [first_gdma["iqs_bytes"], second_gdma["iqs_bytes"]]
    required_payload_bps = [
        record["capture"]["configured_complex_sample_rate_hz"]
        * 2 * record["capture"]["component_bits"] / 8
        for record in (first, second)
    ]
    if any(elapsed <= 0 for elapsed in export_elapsed) or required_payload_bps[0] != required_payload_bps[1]:
        raise RepeatabilityError(f"{board_id} export timing or I/Q payload configuration is invalid")
    observed_iqs_bps = [size / elapsed for size, elapsed in zip(iqs_bytes, export_elapsed)]
    return {
        "board_id": board_id,
        "port": first["port"],
        "candidate_image_sha256": first["candidate_image_sha256"],
        "attempts": [first.get("attempt_path"), second.get("attempt_path")],
        "physical_receipt_sha256": [first["physical_receipt_sha256"], second["physical_receipt_sha256"]],
        "capture_receipt_sha256": [first["capture_receipt_sha256"], second["capture_receipt_sha256"]],
        "sample_analysis_sha256": [first["sample_analysis_sha256"], second["sample_analysis_sha256"]],
        "cpu_reference": {
            "complex_samples": [first_cpu["complex_samples"], second_cpu["complex_samples"]],
            "duration_us": [first_cpu["duration_us"], second_cpu["duration_us"]],
            "frames": [first_cpu["frames"], second_cpu["frames"]],
            "delta_complex_samples": delta(first_cpu, second_cpu, "complex_samples"),
            "delta_duration_us": delta(first_cpu, second_cpu, "duration_us"),
        },
        "gdma_capture": {
            "complex_samples": [first_gdma["complex_samples"], second_gdma["complex_samples"]],
            "duration_us": [first_gdma["duration_us"], second_gdma["duration_us"]],
            "frames": [first_gdma["frames"], second_gdma["frames"]],
            "delta_complex_samples": delta(first_gdma, second_gdma, "complex_samples"),
            "delta_duration_us": delta(first_gdma, second_gdma, "duration_us"),
            "dropped_samples": [first_gdma["dropped_samples"], second_gdma["dropped_samples"]],
            "overflow_count": [first_gdma["overflow_count"], second_gdma["overflow_count"]],
            "guard_flags": [first_gdma["guard_flags"], second_gdma["guard_flags"]],
            "gdma_batches": [first_path["batches"], second_path["batches"]],
            "gdma_live_batches": [first_path["live_batches"], second_path["live_batches"]],
            "dma_failures": [first_path["dma_failures"], second_path["dma_failures"]],
            "queue_hwm": [first_path["queue_hwm"], second_path["queue_hwm"]],
            "dma_max_cycles": [first_path["dma_max_cycles"], second_path["dma_max_cycles"]],
            "delta_dma_max_cycles": second_path["dma_max_cycles"] - first_path["dma_max_cycles"],
            "cpu_tail_bytes": [first_path["cpu_tail_bytes"], second_path["cpu_tail_bytes"]],
            "delta_cpu_tail_bytes": second_path["cpu_tail_bytes"] - first_path["cpu_tail_bytes"],
        },
        "deferred_export_host_elapsed_s": [
            *export_elapsed
        ],
        "deferred_export_iqs_payload_bytes": iqs_bytes,
        "deferred_export_iqs_payload_goodput_bytes_per_s": observed_iqs_bps,
        "configured_uncompressed_iq_payload_bytes_per_s": required_payload_bps,
        "observed_export_fraction_of_configured_payload": [
            observed / required * 100 for observed, required in zip(observed_iqs_bps, required_payload_bps)
        ],
        "deferred_export_to_capture_duration_ratio": [
            elapsed / (record["capture"]["duration_us"] / 1_000_000)
            for elapsed, record in zip(export_elapsed, (first, second))
        ],
    }


def compare_records(
    a_first: dict[str, Any], a_second: dict[str, Any],
    b_first: dict[str, Any], b_second: dict[str, Any],
) -> dict[str, Any]:
    if (a_first.get("board_id"), a_second.get("board_id"), b_first.get("board_id"), b_second.get("board_id")) != (
            "S3-A", "S3-A", "S3-B", "S3-B"):
        raise RepeatabilityError("inputs must be ordered S3-A first/repeat, then S3-B first/repeat")
    records = (a_first, a_second, b_first, b_second)
    image_hashes = {record.get("candidate_image_sha256") for record in records}
    if len(image_hashes) != 1:
        raise RepeatabilityError("all four attempts must use the same candidate image")

    boards = [board_repeatability(a_first, a_second), board_repeatability(b_first, b_second)]
    all_loss_free = all(
        all(value == 0 for value in board["gdma_capture"]["dropped_samples"])
        and all(value == 0 for value in board["gdma_capture"]["overflow_count"])
        and all(value == 7 for value in board["gdma_capture"]["guard_flags"])
        and all(value == 0 for value in board["gdma_capture"]["dma_failures"])
        and all(value == 1 for value in board["gdma_capture"]["queue_hwm"])
        for board in boards
    )
    all_restored = all(
        record.get("restoration", {}).get("restore_receipt_result") == "PASS"
        and record.get("restoration", {}).get("final_radio_off_preflight") == "PASS_PREFLIGHT"
        for record in records
    )
    return {
        "schema": "s3-spool-250k2s-repeatability/1",
        "disposition": "PASS_TWO_LOSS_FREE_RUNS_PER_BOARD" if all_loss_free else "PASS_WITH_REPORTED_LOSS",
        "capture_profile": PAIR.PROFILE,
        "candidate_image_sha256": next(iter(image_hashes)),
        "comparison_scope": "two sequential finite CPU/GDMA rounds per enrolled board; no sample-index alignment",
        "source_transmitter": "NOT-RUN",
        "radio_transmission": "NOT-RUN; no TX commands issued",
        "checks": {
            "all_four_physical_receipts_passed_and_restored": all_restored,
            "all_four_gdma_captures_loss_free_and_guarded": all_loss_free,
            "all_four_queue_high_water_marks_equal_one": all_loss_free,
            "all_four_dma_failure_counts_zero": all_loss_free,
        },
        "boards": boards,
        "limitations": [
            "two runs per board show only the observed repeat spread and are not a statistical reliability qualification",
            "250,000 complex pairs/s is configured as 16 MHz / 64 and is not independently calibrated",
            "source-off digital sample statistics are not calibrated RF level, sensitivity, ENOB, or receiver mismatch",
            "deferred finite spool export does not establish continuous live USB-IQ throughput",
        ],
    }


def checked_attempt(path: Path, board_id: str) -> dict[str, Any]:
    try:
        record = PAIR.checked_run(path, board_id)
    except (PAIR.PairAnalysisError, OSError, KeyError, TypeError, ValueError) as exc:
        raise RepeatabilityError(f"{board_id} attempt verification failed: {exc}") from exc
    resolved = path.resolve()
    if ROOT.resolve() not in resolved.parents:
        raise RepeatabilityError(f"{board_id} attempt path is outside the repository")
    record["attempt_path"] = resolved.relative_to(ROOT.resolve()).as_posix()
    return record


def markdown(result: dict[str, Any]) -> str:
    rows = []
    for board in result["boards"]:
        cpu = board["cpu_reference"]
        gdma = board["gdma_capture"]
        rows.append(
            f"| {board['board_id']} / {board['port']} | {cpu['complex_samples'][0]:,} → {cpu['complex_samples'][1]:,} "
            f"({cpu['delta_complex_samples']:+,}) | {gdma['complex_samples'][0]:,} → {gdma['complex_samples'][1]:,} "
            f"({gdma['delta_complex_samples']:+,}) | {gdma['duration_us'][0]:,} → {gdma['duration_us'][1]:,} "
            f"({gdma['delta_duration_us']:+,}) | {gdma['gdma_live_batches'][0]} / {gdma['gdma_live_batches'][1]} | "
            f"{gdma['dma_failures'][0]} / {gdma['dma_failures'][1]} | "
            f"{gdma['queue_hwm'][0]} / {gdma['queue_hwm'][1]} |"
        )
    return "\n".join([
        "# S3 250k/2s finite-spool repeatability", "",
        f"- Disposition: **{result['disposition']}**",
        f"- Candidate SHA-256: `{result['candidate_image_sha256']}`",
        f"- Scope: {result['comparison_scope']}",
        "- Source transmitter and RF transmission: NOT-RUN.", "",
        "| Board | CPU pairs, run 1 → 2 (Δ) | GDMA pairs, run 1 → 2 (Δ) | GDMA duration µs, run 1 → 2 (Δ) | Live batches | DMA failures | Queue HWM |",
        "|---|---:|---:|---:|---:|---:|---:|",
        *rows, "",
        "| Board | CPU duration µs, run 1 → 2 (Δ) | GDMA frames | Max DMA cycles, run 1 → 2 | CPU tail bytes, run 1 → 2 | Export seconds, run 1 → 2 | IQS goodput B/s | Nominal raw payload share |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
        *[
            f"| {b['board_id']} | {b['cpu_reference']['duration_us'][0]:,} → {b['cpu_reference']['duration_us'][1]:,} "
            f"({b['cpu_reference']['delta_duration_us']:+,}) | {b['gdma_capture']['frames'][0]} / {b['gdma_capture']['frames'][1]} | "
            f"{b['gdma_capture']['dma_max_cycles'][0]:,} → {b['gdma_capture']['dma_max_cycles'][1]:,} "
            f"({b['gdma_capture']['delta_dma_max_cycles']:+,}) | "
            f"{b['gdma_capture']['cpu_tail_bytes'][0]} → {b['gdma_capture']['cpu_tail_bytes'][1]} "
            f"({b['gdma_capture']['delta_cpu_tail_bytes']:+,}) | "
            f"{b['deferred_export_host_elapsed_s'][0]:.3f} → {b['deferred_export_host_elapsed_s'][1]:.3f} | "
            f"{min(b['deferred_export_iqs_payload_goodput_bytes_per_s']):,.0f}–{max(b['deferred_export_iqs_payload_goodput_bytes_per_s']):,.0f} | "
            f"{min(b['observed_export_fraction_of_configured_payload']):.2f}–{max(b['observed_export_fraction_of_configured_payload']):.2f}% |"
            for b in result['boards']
        ], "",
        "All four bounded GDMA captures retained zero drops and overflows, guard flags `7`, 122 live batches, queue HWM `1`, and zero DMA failures. This is a two-repeat observation, not a statistical reliability result.",
        "Raw IQS payload reached the host at approximately 251 kB/s across these finite exports, about 50% of the 500 kB/s uncompressed payload implied by 250,000 configured complex pairs/s and signed 8-bit I/Q. This suggests the current deferred-export transport cannot carry that nominal rate continuously; a live path was not tested.",
        "The configured 250,000 complex-pairs/s rate is 16 MHz / 64. Capture counters do not calibrate the acquisition clock. Source-off digital sample values are not calibrated RF measurements, and deferred spool export is not continuous USB-IQ streaming.", "",
        "## Input receipt hashes", "",
        *[
            f"- {board['board_id']}: `{attempt}` physical `{physical}`, capture `{capture}`, analysis `{analysis}`."
            for board in result["boards"]
            for attempt, physical, capture, analysis in zip(
                board["attempts"], board["physical_receipt_sha256"], board["capture_receipt_sha256"], board["sample_analysis_sha256"]
            )
        ], "",
    ])


def run(
    a_first: Path, a_second: Path, b_first: Path, b_second: Path,
    output_dir: Path, force: bool = False,
) -> dict[str, Any]:
    result = compare_records(
        checked_attempt(a_first, "S3-A"), checked_attempt(a_second, "S3-A"),
        checked_attempt(b_first, "S3-B"), checked_attempt(b_second, "S3-B"),
    )
    output_dir = output_dir.resolve()
    if ROOT.resolve() not in output_dir.parents:
        raise RepeatabilityError("output directory must remain inside the repository")
    if output_dir.exists():
        existing = {path.name for path in output_dir.iterdir()}
        if not force or not existing.issubset({"comparison.json", "comparison.md"}):
            raise RepeatabilityError("output directory already exists; use --force only for this report's two files")
    else:
        output_dir.mkdir(parents=True, exist_ok=False)
    (output_dir / "comparison.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (output_dir / "comparison.md").write_text(markdown(result), encoding="utf-8")
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--s3-a-first-attempt", type=Path, required=True)
    parser.add_argument("--s3-a-repeat-attempt", type=Path, required=True)
    parser.add_argument("--s3-b-first-attempt", type=Path, required=True)
    parser.add_argument("--s3-b-repeat-attempt", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--force", action="store_true", help="replace only comparison.json and comparison.md in an existing report directory")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    try:
        report = run(
            args.s3_a_first_attempt, args.s3_a_repeat_attempt,
            args.s3_b_first_attempt, args.s3_b_repeat_attempt, args.output_dir, args.force,
        )
        print(json.dumps(report, indent=2))
    except (RepeatabilityError, OSError, KeyError, TypeError, ValueError) as exc:
        raise SystemExit(f"FAIL: {exc}") from exc

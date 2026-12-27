#!/usr/bin/env python3
"""Receipt-check paired captures from the fixed-offset descriptor-cut sweep."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
PROJECT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(ROOT / "specimens" / "s3-spool" / "tools"))
import capture_gdma_geometry_1052 as CAPTURE  # noqa: E402

PROFILE = CAPTURE.PROFILE
IMAGE = ROOT / "specimens/s3-psram-probe/artifacts" / f"{PROFILE}.bin"
BUILD = IMAGE.with_suffix(".build.json")
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
BOARDS = {"S3-A": "COM16", "S3-B": "COM27"}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes())


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def run_key(run: dict[str, Any]) -> tuple[Any, ...]:
    return (run.get("geometry_id"), run.get("memory_domain"), run.get("burst_bytes"),
            run.get("source_phase_bytes"), run.get("repeat"))


def compare_raw_segment_hashes(left: list[str], right: list[str]) -> dict[str, bool]:
    """Compare only byte-bearing pairs; matching empty lists are not hash evidence."""
    left_present = bool(left)
    right_present = bool(right)
    return {
        "raw_data_available": left_present and right_present,
        "raw_data_presence_equal": left_present == right_present,
        "raw_hashes_equal": left_present and right_present and left == right,
    }


def raw_pair_metrics(pairs: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "pair_count": len(pairs),
        "raw_data_pair_count": sum(item["raw_data_available"] for item in pairs),
        "no_raw_data_pair_count": sum(
            item["raw_data_presence_equal"] and not item["raw_data_available"] for item in pairs
        ),
        "raw_data_presence_mismatch_count": sum(
            not item["raw_data_presence_equal"] for item in pairs
        ),
        "raw_hash_match_count": sum(item["raw_hashes_equal"] for item in pairs),
    }


def pattern_for(geometry_id: str, domain: str, burst: int,
                records: list[dict[str, Any]]) -> dict[str, Any] | None:
    gap = next((row for row in records if row.get("type") == "gap"), None)
    second = next((row for row in records
                   if row.get("type") == "data" and row.get("segment_index") == 1), None)
    if not isinstance(gap, dict) or not isinstance(second, dict):
        return None
    try:
        gap_bytes = bytes.fromhex(gap["data_hex"])
        second_bytes = bytes.fromhex(second["data_hex"])
    except (KeyError, TypeError, ValueError):
        return None

    cut, second_length = CAPTURE.GEOMETRIES[geometry_id]
    boundary = ((cut + burst - 1) // burst) * burst
    payload = CAPTURE.source_payload()
    expected_gap_prefix = payload[cut:boundary] if domain == "psram" else b""
    expected_segment_offset = cut if domain == "sram" else boundary
    expected_segment = payload[expected_segment_offset:expected_segment_offset + second_length]
    expected_segment += bytes(second_length - len(expected_segment))
    observed_offset, observed_match, observed_probe = CAPTURE.best_prefix_candidate(
        second_bytes, payload + bytes(64)
    )
    gap_length = CAPTURE.FIXED_DESTINATION_OFFSET - cut
    return {
        "first_descriptor_cut": cut,
        "burst_bytes": burst,
        "fixed_destination_offset": CAPTURE.FIXED_DESTINATION_OFFSET,
        "predicted_psram_source_boundary": boundary,
        "expected_gap_bytes": gap_length,
        "gap_bytes": len(gap_bytes),
        "gap_length_matches_cut": len(gap_bytes) == gap_length,
        "gap_prefix_matches_predicted_payload": gap_bytes[:len(expected_gap_prefix)] == expected_gap_prefix,
        "gap_remainder_canary_intact": (
            None if len(gap_bytes) == len(expected_gap_prefix) else
            all(value == CAPTURE.SENTINEL_BYTE for value in gap_bytes[len(expected_gap_prefix):])
        ),
        "whole_gap_canary_intact": all(value == CAPTURE.SENTINEL_BYTE for value in gap_bytes),
        "segment2_expected_source_offset": expected_segment_offset,
        "segment2_observed_source_offset_candidate": observed_offset,
        "segment2_observed_candidate_matched_bytes": observed_match,
        "segment2_observed_candidate_prefix_bytes": observed_probe,
        "segment2_matches_predicted_pattern": second_bytes == expected_segment,
    }


def validate_board(attempt: Path, board: str, image_sha: str,
                   repetitions: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    root = attempt / board
    paths = {
        "capture": root / f"capture-{board}.json",
        "candidate": root / f"candidate-flash-{board}.json",
        "restore": root / f"restore-{board}.json",
        "final": root / f"final-preflight-{board}.json",
        "preflight": attempt / f"preflight-{board}.json",
    }
    for path in paths.values():
        require(path.is_file(), f"missing physical receipt: {path}")
    capture = read_json(paths["capture"])
    candidate = read_json(paths["candidate"])
    restore = read_json(paths["restore"])
    final = read_json(paths["final"])
    preflight = read_json(paths["preflight"])
    expected_conditions = [
        {"geometry_id": geometry, "descriptor_lengths": list(CAPTURE.GEOMETRIES[geometry]),
         "memory_domain": domain, "burst_bytes": burst, "destination_phase_bytes": 0,
         "source_phase_bytes": phase}
        for geometry, domain, burst, phase in CAPTURE.CONDITIONS
    ]
    require(capture.get("schema") == "s3-gdma-eof-geometry-1052-boundary-microcut-sweep-capture/1",
            f"{board} capture schema mismatch")
    require(capture.get("board_id") == board and capture.get("port") == BOARDS[board],
            f"{board} identity or port mismatch")
    require(capture.get("firmware_image_sha256") == image_sha,
            f"{board} capture candidate image hash mismatch")
    require(capture.get("build_receipt_sha256") == file_sha256(BUILD),
            f"{board} capture build receipt hash mismatch")
    require(capture.get("radio_initialized") is False,
            f"{board} capture did not establish radio-off state")
    require(capture.get("firmware_capability_evidence") == CAPTURE.CAPABILITY
            and capture.get("firmware_capability_evidence_source") == "candidate_flash_post_write_probe",
            f"{board} firmware capability evidence is missing or has the wrong source")
    require(capture.get("conditions") == expected_conditions,
            f"{board} capture conditions differ from the preregistered matrix")
    require(capture.get("result") == "COMPLETE_ANALYZED_MATRIX",
            f"{board} capture did not complete the matrix")
    require(capture.get("repetitions_per_condition") == repetitions,
            f"{board} repetition count mismatch")
    require(candidate.get("result") == "PASS" and candidate.get("board_id") == board
            and candidate.get("image_sha256") == image_sha,
            f"{board} candidate flash failed")
    candidate_probe_line = candidate.get("probe_reply", "")
    try:
        candidate_probe = json.loads(candidate_probe_line[len("PROBE "):])
    except (TypeError, json.JSONDecodeError):
        candidate_probe = {}
    require(candidate.get("capability_evidence_source") == "PROBE.capability"
            and candidate_probe.get("profile") == PROFILE
            and candidate_probe.get("capability") == CAPTURE.CAPABILITY
            and candidate_probe.get("radio_initialized") is False
            and candidate_probe.get("psram_initialized") is True
            and candidate.get("safeinfo_reply") == "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000",
            f"{board} candidate flash did not prove profile capability and radio-off state")
    require(restore.get("result") == "PASS" and restore.get("board_id") == board
            and restore.get("image_sha256") == BASELINE_SHA256,
            f"{board} baseline restore failed")
    require(final.get("result") == "PASS_PREFLIGHT" and final.get("board_id") == board
            and final.get("image_sha256") == BASELINE_SHA256,
            f"{board} final preflight failed")
    require(preflight.get("result") == "PASS_PREFLIGHT" and preflight.get("board_id") == board
            and preflight.get("image_sha256") == BASELINE_SHA256,
            f"{board} initial preflight failed")

    expected = {
        (geometry, domain, burst, phase, repeat)
        for geometry, domain, burst, phase in CAPTURE.CONDITIONS
        for repeat in range(1, repetitions + 1)
    }
    runs = capture.get("runs")
    require(isinstance(runs, list) and len(runs) == len(expected),
            f"{board} capture has wrong run count")
    require(len({run_key(run) for run in runs}) == len(runs)
            and {run_key(run) for run in runs} == expected,
            f"{board} capture has missing or duplicate runs")

    rows = []
    for run in runs:
        records = run.get("raw_probe_records")
        require(isinstance(records, list), f"{board} trial lacks raw UART records")
        analysis = CAPTURE.analyze_case(
            run["memory_domain"], run["geometry_id"], run["burst_bytes"],
            run["source_phase_bytes"], run.get("command_id"), records,
        )
        require(analysis.get("target_result") == run.get("target_result"),
                f"{board} target outcome differs from raw-record reanalysis")
        hashes = [item.get("sha256") for item in analysis.get("raw_data_segments", [])]
        stored_hashes = [item.get("sha256") for item in run.get("raw_data_segments", [])]
        require(stored_hashes == hashes, f"{board} segment hashes differ on raw reanalysis")
        shared = run["geometry_id"] in CAPTURE.SHARED_GAP_GEOMETRIES
        rows.append({
            "board_id": board,
            "condition": {"geometry_id": run["geometry_id"], "memory_domain": run["memory_domain"],
                          "burst_bytes": run["burst_bytes"], "source_phase_bytes": run["source_phase_bytes"],
                          "repeat": run["repeat"]},
            "result": analysis.get("result"),
            "target_result": analysis.get("target_result"),
            "raw_segment_hashes": hashes,
            "gap_canary_intact": analysis.get("shared_gap", {}).get("canary_intact"),
            "pattern": pattern_for(run["geometry_id"], run["memory_domain"],
                                   run["burst_bytes"], records) if shared else None,
        })
    require(all(row["result"] in {"PASS", "FAIL"} for row in rows),
            f"{board} reanalysis contains an inconclusive trial")
    return rows, {
        "port": BOARDS[board],
        "capture_receipt_sha256": file_sha256(paths["capture"]),
        "capture_host_analyzer_version": capture.get("host_analyzer_version"),
        "candidate_result": candidate.get("result"),
        "restore_result": restore.get("result"),
        "restore_image_sha256": restore.get("image_sha256"),
        "final_preflight_result": final.get("result"),
        "radio_initialized": capture.get("radio_initialized"),
    }


def summarize(attempt: Path, output_dir: Path) -> dict[str, Any]:
    image_sha = file_sha256(IMAGE)
    build = read_json(BUILD)
    require(build.get("profile") == PROFILE and build.get("image", {}).get("sha256") == image_sha,
            "candidate image/build receipt mismatch")
    require(build.get("build", {}).get("radio_initialization_in_source") is False
            and build.get("build", {}).get("rf_path_in_source") is False,
            "candidate is not proven radio-off/no-RF")
    experiment = build.get("experiment", {})
    fixed = experiment.get("fixed_destination_offset", {})
    require(experiment.get("configured_burst_sizes") == [32]
            and experiment.get("condition_count_total") == 26
            and fixed.get("second_segment_offset") == CAPTURE.FIXED_DESTINATION_OFFSET
            and fixed.get("allocation_bytes") == CAPTURE.SHARED_GAP_BACKING_BYTES
            and fixed.get("configured_burst_sizes") == [32]
            and fixed.get("first_descriptor_cuts") == list(CAPTURE.FIRST_SEGMENT_CUTS),
            "build receipt does not match the fixed-offset descriptor-cut matrix")
    require(experiment.get("descriptor_partitions") == {
        geometry: list(lengths) for geometry, lengths in CAPTURE.GEOMETRIES.items()
    }, "build receipt descriptor geometry differs from capture analyzer")

    rows: list[dict[str, Any]] = []
    boards = {}
    for board in BOARDS:
        selected, receipt = validate_board(attempt, board, image_sha, 3)
        rows.extend(selected)
        boards[board] = receipt
    dispositions = Counter(row["result"] for row in rows)
    paired: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for row in rows:
        paired.setdefault(run_key(row["condition"]), []).append(row)
    cross_board = []
    for key, pair in sorted(paired.items()):
        require(len(pair) == 2, f"cross-board pair is incomplete: {key}")
        a = next(item for item in pair if item["board_id"] == "S3-A")
        b = next(item for item in pair if item["board_id"] == "S3-B")
        cross_board.append({"condition": list(key),
                            **compare_raw_segment_hashes(
                                a["raw_segment_hashes"], b["raw_segment_hashes"]
                            ),
                            "result_equal": a["result"] == b["result"]})
    require(all(item["raw_data_presence_equal"] for item in cross_board),
            "cross-board pair has asymmetric raw segment data availability")

    cut_results = []
    shared_rows = [row for row in rows
                   if row["condition"]["geometry_id"] in CAPTURE.SHARED_GAP_GEOMETRIES]
    for domain in ("psram", "sram"):
        for cut in CAPTURE.FIRST_SEGMENT_CUTS:
            geometry = f"g{cut}-{CAPTURE.TRANSFER_BYTES - cut}-gap64"
            cell = [row for row in shared_rows
                    if row["condition"]["memory_domain"] == domain
                    and row["condition"]["geometry_id"] == geometry]
            patterns = [row["pattern"] for row in cell]
            observed_offsets = Counter(
                pattern["segment2_observed_source_offset_candidate"] for pattern in patterns
                if pattern is not None and pattern["segment2_observed_candidate_matched_bytes"] >= 64
            )
            cut_results.append({
                "memory_domain": domain,
                "first_descriptor_cut": cut,
                "second_descriptor_bytes": CAPTURE.TRANSFER_BYTES - cut,
                "burst_bytes": CAPTURE.BURST_BYTES,
                "destination_offset": CAPTURE.FIXED_DESTINATION_OFFSET,
                "gap_bytes": CAPTURE.FIXED_DESTINATION_OFFSET - cut,
                "predicted_psram_source_boundary": ((cut + CAPTURE.BURST_BYTES - 1)
                                                     // CAPTURE.BURST_BYTES * CAPTURE.BURST_BYTES),
                "trials": len(cell),
                "pass_count": sum(row["result"] == "PASS" for row in cell),
                "fail_count": sum(row["result"] == "FAIL" for row in cell),
                "whole_gap_canary_intact_count": sum(row["gap_canary_intact"] is True for row in cell),
                "predicted_pattern_count": sum(
                    pattern is not None and pattern["gap_length_matches_cut"]
                    and pattern["segment2_matches_predicted_pattern"]
                    and pattern["gap_prefix_matches_predicted_payload"] for pattern in patterns
                ),
                "observed_segment2_source_offset_counts": dict(sorted(observed_offsets.items())),
            })

    separate_shared = []
    by_key = {(row["board_id"], *run_key(row["condition"])): row for row in rows}
    for board in BOARDS:
        for domain in ("psram", "sram"):
            for cut in CAPTURE.FIRST_SEGMENT_CUTS:
                separate_geometry = f"g{cut}-{CAPTURE.TRANSFER_BYTES - cut}"
                shared_geometry = f"{separate_geometry}-gap64"
                for repeat in range(1, 4):
                    separate = by_key[(board, separate_geometry, domain, CAPTURE.BURST_BYTES, 0, repeat)]
                    shared = by_key[(board, shared_geometry, domain, CAPTURE.BURST_BYTES, 0, repeat)]
                    separate_shared.append({
                        "board_id": board, "memory_domain": domain,
                        "first_descriptor_cut": cut, "burst_bytes": CAPTURE.BURST_BYTES,
                        "repeat": repeat, "separate_result": separate["result"],
                        "shared_result": shared["result"],
                        "result_equal": separate["result"] == shared["result"],
                        **compare_raw_segment_hashes(
                            separate["raw_segment_hashes"], shared["raw_segment_hashes"]
                        ),
                    })
    require(all(item["raw_data_presence_equal"] for item in separate_shared),
            "separate/shared pair has asymmetric raw segment data availability")

    cross_board_raw = raw_pair_metrics(cross_board)
    separate_shared_raw = raw_pair_metrics(separate_shared)

    comparison = {
        "schema": "s3-gdma-eof-geometry-1052-boundary-microcut-sweep-comparison/2",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "status": "RECEIPTS_AND_RAW_DATA_VALIDATED",
        "scope": ("Finite radio-off ESP32-S3 AHB-GDMA copies from an internal-SRAM source at configured burst 32. "
                  "The first descriptor cut is swept across 29, 30, 31, 32, 33, and 34 bytes in PSRAM and SRAM. "
                  "Shared allocations hold segment 2 at offset 64 in a fixed 1,152-byte backing allocation; "
                  "separate-allocation chains and single-descriptor controls are included."),
        "candidate": {"profile": PROFILE, "image_sha256": image_sha,
                      "build_receipt_sha256": file_sha256(BUILD),
                      "condition_matrix": CAPTURE.CONDITION_MATRIX},
        "boards": boards,
        "condition_count": len(CAPTURE.CONDITIONS),
        "repetitions_per_condition": 3,
        "run_count": len(rows),
        "trial_dispositions": dict(sorted(dispositions.items())),
        "cross_board_pair_count": len(cross_board),
        "cross_board_raw_data_pair_count": cross_board_raw["raw_data_pair_count"],
        "cross_board_no_raw_data_pair_count": cross_board_raw["no_raw_data_pair_count"],
        "cross_board_raw_data_presence_mismatch_count": cross_board_raw["raw_data_presence_mismatch_count"],
        "cross_board_raw_hash_match_count": cross_board_raw["raw_hash_match_count"],
        "cross_board_result_match_count": sum(item["result_equal"] for item in cross_board),
        "cross_board_pairs": cross_board,
        "fixed_burst_cut_results": cut_results,
        "separate_vs_shared_pair_count": len(separate_shared),
        "separate_vs_shared_result_match_count": sum(item["result_equal"] for item in separate_shared),
        "separate_vs_shared_raw_data_pair_count": separate_shared_raw["raw_data_pair_count"],
        "separate_vs_shared_no_raw_data_pair_count": separate_shared_raw["no_raw_data_pair_count"],
        "separate_vs_shared_raw_data_presence_mismatch_count": separate_shared_raw[
            "raw_data_presence_mismatch_count"
        ],
        "separate_vs_shared_raw_hash_match_count": separate_shared_raw["raw_hash_match_count"],
        "separate_vs_shared_pairs": separate_shared,
        "capture_analyzer_version": CAPTURE.ANALYZER_VERSION,
        "capture_analyzer_sha256": file_sha256(Path(CAPTURE.__file__)),
        "summarizer_sha256": file_sha256(Path(__file__)),
        "limitations": [
            "One deterministic source payload, one configured burst, and one shared destination offset were tested.",
            "A best-prefix byte match associates captured bytes with the test payload; it does not identify a hardware mechanism.",
            "Finite memory-to-memory copies do not qualify RF acquisition, streaming, or arbitrary PSRAM DMA behavior.",
        ],
    }
    output_dir.mkdir(parents=True, exist_ok=False)
    md_path = output_dir / "derived-comparison.md"
    json_path = output_dir / "derived-comparison.json"
    lines = [
        "# Paired GDMA fixed-offset descriptor-cut sweep", "",
        f"Evidence disposition: **{comparison['status']}**. Target FAIL rows remain failures.", "",
        f"Candidate `{PROFILE}` SHA-256 `{image_sha}`; build receipt SHA-256 `{comparison['candidate']['build_receipt_sha256']}`.", "",
        f"The matrix has {len(CAPTURE.CONDITIONS)} conditions, three repeats per condition on two boards, and {len(rows)} trials. "
        + ", ".join(f"{key} {value}" for key, value in sorted(dispositions.items())) + ".", "",
        "Burst size is 32 bytes throughout. Shared segment 2 remains at destination offset 64 in a 1,152-byte allocation.", "",
        "| Domain | First cut | Predicted source boundary | Shared trials PASS/FAIL | Gap fully canary intact | Predicted cut-pattern matches | Observed segment-2 source offset candidates |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for row in cut_results:
        offsets = ", ".join(f"{key} B: {value}" for key, value in row["observed_segment2_source_offset_counts"].items()) or "none"
        lines.append(
            f"| {row['memory_domain']} | {row['first_descriptor_cut']} | {row['predicted_psram_source_boundary']} | "
            f"{row['pass_count']}/{row['fail_count']} | {row['whole_gap_canary_intact_count']}/{row['trials']} | "
            f"{row['predicted_pattern_count']}/{row['trials']} | {offsets} |"
        )
    lines += [
        "", f"All {len(cross_board)} cross-board condition/repeat pairs have matching dispositions in "
        f"{comparison['cross_board_result_match_count']} cases.",
        f"Byte-bearing cross-board pairs have matching raw segment hashes in "
        f"{comparison['cross_board_raw_hash_match_count']}/{comparison['cross_board_raw_data_pair_count']} cases; "
        f"{comparison['cross_board_no_raw_data_pair_count']} matching target-timeout pairs have no segment bytes.",
        f"Separate/shared results match for {comparison['separate_vs_shared_result_match_count']}/"
        f"{len(separate_shared)} pairs. Byte-bearing separate/shared pairs have matching hashes in "
        f"{comparison['separate_vs_shared_raw_hash_match_count']}/"
        f"{comparison['separate_vs_shared_raw_data_pair_count']} cases; "
        f"{comparison['separate_vs_shared_no_raw_data_pair_count']} matching target-timeout pairs have no segment bytes.", "",
        "The preregistered PSRAM pattern predicts the second descriptor's source association rounds up to the next "
        "32-byte burst boundary while the destination address stays fixed. SRAM descriptors provide a control. "
        "The measured pattern, if present, remains an association and does not establish where the transition occurs.", "",
        "Both boards were restored app-only to the IQTEL2 radio-off baseline and passed final preflight. "
        "No Wi-Fi/PHY, RF receive, transmission, or streaming path ran.", "",
    ]
    md_path.write_text("\n".join(lines), encoding="utf-8")
    comparison["markdown_sha256"] = file_sha256(md_path)
    json_path.write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")
    return comparison


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    output_dir = args.output_dir or args.attempt / "derived-comparison"
    result = summarize(args.attempt.resolve(), output_dir.resolve())
    print(json.dumps({"status": result["status"], "runs": result["run_count"],
                      "dispositions": result["trial_dispositions"],
                      "markdown_sha256": result["markdown_sha256"],
                      "output_dir": str(output_dir)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

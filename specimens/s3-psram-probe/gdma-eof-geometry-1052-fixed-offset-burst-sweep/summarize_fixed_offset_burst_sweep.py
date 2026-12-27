#!/usr/bin/env python3
"""Receipt-check the paired fixed-destination-offset burst sweep."""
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
SHARED_GEOMETRY = "g28-1024-gap64"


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


def pattern_for(domain: str, burst: int, records: list[dict[str, Any]]) -> dict[str, Any] | None:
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
    payload = CAPTURE.source_payload()
    source_boundary = ((28 + burst - 1) // burst) * burst
    expected_gap_prefix = payload[28:source_boundary] if domain == "psram" else b""
    expected_second = payload[28:] if domain == "sram" else payload[source_boundary:]
    expected_second += bytes(len(second_bytes) - len(expected_second))
    return {
        "burst_bytes": burst,
        "fixed_destination_offset": 64,
        "predicted_psram_source_boundary": source_boundary,
        "gap_bytes": len(gap_bytes),
        "gap_prefix_matches_boundary_payload": (
            gap_bytes[:len(expected_gap_prefix)] == expected_gap_prefix
        ),
        "gap_remainder_canary_intact": (
            None if len(gap_bytes) == len(expected_gap_prefix) else
            all(value == CAPTURE.SENTINEL_BYTE for value in gap_bytes[len(expected_gap_prefix):])
        ),
        "whole_gap_canary_intact": all(value == CAPTURE.SENTINEL_BYTE for value in gap_bytes),
        "segment2_expected_source_offset": 28 if domain == "sram" else source_boundary,
        "segment2_payload_bytes": min(len(second_bytes), len(expected_second)),
        "segment2_matches_expected_burst_boundary_pattern": second_bytes == expected_second,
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
    require(capture.get("schema") == "s3-gdma-eof-geometry-1052-fixed-offset-burst-sweep-capture/1",
            f"{board} capture schema mismatch")
    require(capture.get("board_id") == board and capture.get("port") == BOARDS[board],
            f"{board} identity or port mismatch")
    require(capture.get("firmware_image_sha256") == image_sha,
            f"{board} capture candidate image hash mismatch")
    require(capture.get("build_receipt_sha256") == file_sha256(BUILD),
            f"{board} capture build receipt hash mismatch")
    require(capture.get("radio_initialized") is False,
            f"{board} capture did not establish radio-off state")
    require(capture.get("firmware_caps_reply") == f"CAPS SAFEINFO {CAPTURE.CAPABILITY}",
            f"{board} firmware capability identity mismatch")
    require(capture.get("conditions") == expected_conditions,
            f"{board} capture conditions differ from the preregistered matrix")
    require(capture.get("result") == "COMPLETE_ANALYZED_MATRIX",
            f"{board} capture did not complete the matrix")
    require(capture.get("repetitions_per_condition") == repetitions,
            f"{board} repetition count mismatch")
    require(candidate.get("result") == "PASS" and candidate.get("board_id") == board
            and candidate.get("image_sha256") == image_sha,
            f"{board} candidate flash failed")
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
        rows.append({
            "board_id": board,
            "condition": {"geometry_id": run["geometry_id"], "memory_domain": run["memory_domain"],
                          "burst_bytes": run["burst_bytes"], "source_phase_bytes": run["source_phase_bytes"],
                          "repeat": run["repeat"]},
            "result": analysis.get("result"),
            "target_result": analysis.get("target_result"),
            "raw_segment_hashes": hashes,
            "gap_canary_intact": analysis.get("shared_gap", {}).get("canary_intact"),
            "pattern": pattern_for(run["memory_domain"], run["burst_bytes"], records)
                       if run["geometry_id"] == SHARED_GEOMETRY else None,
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
    fixed_destination = build.get("experiment", {}).get("fixed_destination_offset", {})
    require(
        fixed_destination.get("second_segment_offset") == 64
        and fixed_destination.get("gap_bytes") == 36
        and fixed_destination.get("allocation_bytes") == CAPTURE.SHARED_GAP_BACKING_BYTES
        and fixed_destination.get("configured_burst_sizes") == list(CAPTURE.BURST_SIZES),
        "build receipt does not keep the destination offset and allocation fixed across configured bursts",
    )

    rows = []
    boards = {}
    for board in BOARDS:
        selected, receipt = validate_board(attempt, board, image_sha, 3)
        rows.extend(selected)
        boards[board] = receipt
    dispositions = Counter(row["result"] for row in rows)
    paired = {}
    for row in rows:
        paired.setdefault(run_key(row["condition"]), []).append(row)
    cross_board = []
    for key, pair in sorted(paired.items()):
        if len(pair) != 2:
            continue
        a = next(item for item in pair if item["board_id"] == "S3-A")
        b = next(item for item in pair if item["board_id"] == "S3-B")
        cross_board.append({"condition": list(key),
                            "raw_hashes_equal": a["raw_segment_hashes"] == b["raw_segment_hashes"],
                            "result_equal": a["result"] == b["result"]})

    burst_results = []
    shared_rows = [row for row in rows if row["condition"]["geometry_id"] == SHARED_GEOMETRY]
    for domain in ("psram", "sram"):
        for burst in CAPTURE.BURST_SIZES:
            cell = [row for row in shared_rows if row["condition"]["memory_domain"] == domain
                    and row["condition"]["burst_bytes"] == burst]
            patterns = [row["pattern"] for row in cell]
            candidate_offsets = Counter(
                pattern["segment2_expected_source_offset"] for pattern in patterns
                if pattern is not None and pattern["segment2_matches_expected_burst_boundary_pattern"]
            )
            burst_results.append({
                "memory_domain": domain,
                "burst_bytes": burst,
                "destination_offset": 64,
                "gap_bytes": 36,
                "trials": len(cell),
                "pass_count": sum(row["result"] == "PASS" for row in cell),
                "fail_count": sum(row["result"] == "FAIL" for row in cell),
                "whole_gap_canary_intact_count": sum(row["gap_canary_intact"] is True for row in cell),
                "boundary_pattern_count": sum(
                    pattern is not None and pattern["segment2_matches_expected_burst_boundary_pattern"]
                    and pattern["gap_prefix_matches_boundary_payload"] for pattern in patterns
                ),
                "observed_source_boundary_counts": dict(sorted(candidate_offsets.items())),
            })

    separate_shared = []
    by_key = {(row["board_id"], *run_key(row["condition"])): row for row in rows}
    for board in BOARDS:
        for domain in ("psram", "sram"):
            for burst in CAPTURE.BURST_SIZES:
                for repeat in range(1, 4):
                    separate = by_key[(board, "g28-1024", domain, burst, 0, repeat)]
                    shared = by_key[(board, SHARED_GEOMETRY, domain, burst, 0, repeat)]
                    separate_shared.append({
                        "board_id": board, "memory_domain": domain, "burst_bytes": burst,
                        "repeat": repeat, "separate_result": separate["result"],
                        "shared_result": shared["result"],
                        "result_equal": separate["result"] == shared["result"],
                        "raw_hashes_equal": separate["raw_segment_hashes"] == shared["raw_segment_hashes"],
                    })

    comparison = {
        "schema": "s3-gdma-eof-geometry-1052-fixed-offset-burst-sweep-comparison/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "status": "RECEIPTS_AND_RAW_DATA_VALIDATED",
        "scope": "Finite radio-off ESP32-S3 AHB-GDMA copies from an internal-SRAM source at configured bursts 16/32/64. Shared [28,1024] destination offset is held at 64 in one fixed 1,152-byte allocation, with separate-allocation and single-descriptor controls in PSRAM and SRAM.",
        "candidate": {"profile": PROFILE, "image_sha256": image_sha,
                      "build_receipt_sha256": file_sha256(BUILD),
                      "condition_matrix": CAPTURE.CONDITION_MATRIX},
        "boards": boards,
        "condition_count": len(CAPTURE.CONDITIONS),
        "repetitions_per_condition": 3,
        "run_count": len(rows),
        "trial_dispositions": dict(sorted(dispositions.items())),
        "cross_board_pair_count": len(cross_board),
        "cross_board_raw_hash_match_count": sum(item["raw_hashes_equal"] for item in cross_board),
        "cross_board_result_match_count": sum(item["result_equal"] for item in cross_board),
        "cross_board_pairs": cross_board,
        "shared_burst_results": burst_results,
        "separate_vs_shared_pair_count": len(separate_shared),
        "separate_vs_shared_result_match_count": sum(item["result_equal"] for item in separate_shared),
        "separate_vs_shared_raw_hash_match_count": sum(item["raw_hashes_equal"] for item in separate_shared),
        "separate_vs_shared_pairs": separate_shared,
        "capture_analyzer_version": CAPTURE.ANALYZER_VERSION,
        "capture_analyzer_sha256": file_sha256(Path(CAPTURE.__file__)),
        "summarizer_sha256": file_sha256(Path(__file__)),
        "limitations": [
            "One payload and one fixed shared destination offset were tested; the source and descriptor lengths are fixed.",
            "The predicted source boundary uses the next configured burst boundary after byte 28; the measured byte association does not identify where it is imposed.",
            "Finite memory-to-memory copies do not qualify RF acquisition, streaming, or arbitrary PSRAM DMA behavior.",
        ],
    }
    output_dir.mkdir(parents=True, exist_ok=False)
    md_path = output_dir / "derived-comparison.md"
    json_path = output_dir / "derived-comparison.json"
    lines = [
        "# Paired GDMA fixed-destination-offset burst sweep", "",
        f"Evidence disposition: **{comparison['status']}**. Target FAIL rows remain failures.", "",
        f"Candidate `{PROFILE}` SHA-256 `{image_sha}`; build receipt SHA-256 `{comparison['candidate']['build_receipt_sha256']}`.", "",
        f"The matrix has {len(CAPTURE.CONDITIONS)} conditions, three repeats, and {len(rows)} trials. Dispositions: "
        + ", ".join(f"{key} {value}" for key, value in sorted(dispositions.items())) + ".", "",
        "The shared destination remains at offset 64 for every burst.", "",
        "| Domain | Burst | Shared trials PASS/FAIL | Whole gap canary intact | Expected burst-boundary byte pattern | Segment 2 source offset |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in burst_results:
        offset_counts = row["observed_source_boundary_counts"]
        observed = ", ".join(f"{key}B: {value}" for key, value in offset_counts.items()) or "none"
        lines.append(
            f"| {row['memory_domain']} | {row['burst_bytes']} | {row['pass_count']}/{row['fail_count']} | "
            f"{row['whole_gap_canary_intact_count']}/{row['trials']} | "
            f"{row['boundary_pattern_count']}/{row['trials']} | {observed} |"
        )
    lines += [
        "", f"All {len(cross_board)} cross-board condition/repeat pairs matched raw hashes in "
        f"{comparison['cross_board_raw_hash_match_count']} cases and dispositions in "
        f"{comparison['cross_board_result_match_count']} cases.",
        f"Separate/shared pairs matched in result for {comparison['separate_vs_shared_result_match_count']}/"
        f"{len(separate_shared)} and in raw hashes for {comparison['separate_vs_shared_raw_hash_match_count']}/"
        f"{len(separate_shared)} pairs.", "",
        "For PSRAM, a burst-dependent source boundary matching 32 bytes at burst 16/32 and 64 bytes at burst 64, "
        "while the second destination stays at offset 64, would support a configured-burst association rather than "
        "a destination-offset association. Matching SRAM controls test whether the signature is PSRAM-specific. "
        "These observations still do not identify the address-advance mechanism.", "",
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

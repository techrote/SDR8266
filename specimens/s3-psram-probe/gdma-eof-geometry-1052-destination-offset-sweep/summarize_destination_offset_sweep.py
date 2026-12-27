#!/usr/bin/env python3
"""Receipt-check the paired shared-destination-offset sweep."""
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


def alignment_pattern(geometry_id: str, records: list[dict[str, Any]]) -> dict[str, Any] | None:
    offset = CAPTURE.shared_gap_offset_for(geometry_id, 32)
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
    source32_bytes = min(len(second_bytes), max(0, len(payload) - 32))
    return {
        "second_segment_offset": offset,
        "gap_bytes": len(gap_bytes),
        "gap_prefix_equals_payload_28_to_32": gap_bytes[:4] == payload[28:32],
        "gap_remainder_is_canary": (
            None if len(gap_bytes) <= 4 else all(
                value == CAPTURE.SENTINEL_BYTE for value in gap_bytes[4:]
            )
        ),
        "second_segment_bytes": len(second_bytes),
        "logical_expected_source_offset": 28,
        "logical_expected_source_match_bytes": sum(
            actual == expected for actual, expected in zip(second_bytes, payload[28:])
        ),
        "source_offset_32_match_bytes": sum(
            actual == expected for actual, expected in zip(second_bytes, payload[32:])
        ),
        "source_offset_32_payload_bytes": source32_bytes,
        "zero_padding_after_source_offset_32_bytes": len(second_bytes) - source32_bytes,
        "second_equals_payload_from_source_offset_32_then_zero_padding": (
            second_bytes == payload[32:32 + source32_bytes]
            + bytes(len(second_bytes) - source32_bytes)
        ),
        "canary_intact": all(value == CAPTURE.SENTINEL_BYTE for value in gap_bytes),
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
         "memory_domain": domain, "burst_bytes": burst,
         "destination_phase_bytes": 0, "source_phase_bytes": phase}
        for geometry, domain, burst, phase in CAPTURE.CONDITIONS
    ]
    require(capture.get("schema") == "s3-gdma-eof-geometry-1052-destination-offset-sweep-capture/2",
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
            f"{board} capture condition list differs from the preregistered matrix")
    require(capture.get("result") == "COMPLETE_ANALYZED_MATRIX",
            f"{board} capture did not finish the complete matrix")
    require(capture.get("repetitions_per_condition") == repetitions,
            f"{board} repeat count mismatch")
    require(candidate.get("result") == "PASS" and candidate.get("board_id") == board
            and candidate.get("image_sha256") == image_sha,
            f"{board} app-only candidate flash failed")
    require(restore.get("result") == "PASS" and restore.get("board_id") == board
            and restore.get("image_sha256") == BASELINE_SHA256,
            f"{board} baseline app-only restore failed")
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
            f"{board} capture has missing or duplicate matrix rows")

    rows: list[dict[str, Any]] = []
    for run in runs:
        records = run.get("raw_probe_records")
        require(isinstance(records, list), f"{board} trial lacks raw UART records")
        reanalyzed = CAPTURE.analyze_case(
            run["memory_domain"], run["geometry_id"], run["burst_bytes"],
            run["source_phase_bytes"], run.get("command_id"), records,
        )
        require(reanalyzed.get("target_result") == run.get("target_result"),
                f"{board} target disposition differs from raw UART reanalysis")
        hashes = [item.get("sha256") for item in reanalyzed.get("raw_data_segments", [])]
        stored_hashes = [item.get("sha256") for item in run.get("raw_data_segments", [])]
        if stored_hashes:
            require(stored_hashes == hashes,
                    f"{board} stored segment hashes differ from raw UART reanalysis")
        geometry = run["geometry_id"]
        pattern = alignment_pattern(geometry, records) if geometry in CAPTURE.OFFSET_GEOMETRIES else None
        rows.append({
            "board_id": board,
            "condition": {"geometry_id": geometry, "memory_domain": run["memory_domain"],
                          "burst_bytes": run["burst_bytes"],
                          "source_phase_bytes": run["source_phase_bytes"], "repeat": run["repeat"]},
            "stored_result": run.get("result"),
            "result": reanalyzed.get("result"),
            "target_result": reanalyzed.get("target_result"),
            "raw_segment_hashes": hashes,
            "raw_segment_matches": [item.get("matched_expected_bytes")
                                    for item in reanalyzed.get("raw_data_segments", [])],
            "gap_canary_intact": reanalyzed.get("shared_gap", {}).get("canary_intact"),
            "alignment_pattern": pattern,
            "validation_issues": reanalyzed.get("validation_issues"),
        })
    require(all(row["result"] in {"PASS", "FAIL"} for row in rows),
            f"{board} reanalysis includes a trial without a PASS/FAIL disposition")
    return rows, {
        "port": BOARDS[board],
        "capture_receipt_sha256": file_sha256(paths["capture"]),
        "candidate_result": candidate.get("result"),
        "restore_result": restore.get("result"),
        "restore_image_sha256": restore.get("image_sha256"),
        "final_preflight_result": final.get("result"),
        "radio_initialized": capture.get("radio_initialized"),
        "capture_host_analyzer_version": capture.get("host_analyzer_version"),
        "capture_host_analyzer_sha256": capture.get("host_analyzer_sha256"),
    }


def summarize(attempt: Path, output_dir: Path) -> dict[str, Any]:
    image_sha = file_sha256(IMAGE)
    build = read_json(BUILD)
    require(build.get("profile") == PROFILE
            and build.get("image", {}).get("sha256") == image_sha,
            "candidate image/build receipt identity mismatch")
    require(build.get("build", {}).get("radio_initialization_in_source") is False
            and build.get("build", {}).get("rf_path_in_source") is False,
            "build receipt does not establish a radio-off/no-RF specimen")
    offset_sweep = build.get("experiment", {}).get("shared_gap_offset_sweep", [])
    require(len(offset_sweep) == 3 and all(
        row.get("allocation_bytes") == CAPTURE.SHARED_GAP_BACKING_BYTES
        for row in offset_sweep
    ), "build receipt does not hold the shared backing extent fixed")

    rows: list[dict[str, Any]] = []
    board_summary: dict[str, Any] = {}
    for board in BOARDS:
        board_rows, board_record = validate_board(attempt, board, image_sha, 3)
        rows.extend(board_rows)
        board_summary[board] = board_record

    dispositions = Counter(row["result"] for row in rows)
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(run_key(row["condition"]), []).append(row)
    cross_board_pairs = []
    for key, pair in sorted(grouped.items()):
        if len(pair) != 2:
            continue
        a = next(row for row in pair if row["board_id"] == "S3-A")
        b = next(row for row in pair if row["board_id"] == "S3-B")
        cross_board_pairs.append({
            "condition": list(key),
            "raw_segment_hashes_equal": a["raw_segment_hashes"] == b["raw_segment_hashes"],
            "result_equal": a["result"] == b["result"],
        })

    offset_rows = []
    for domain in ("psram", "sram"):
        for geometry, offset in CAPTURE.OFFSET_GEOMETRIES.items():
            matching = [row for row in rows
                        if row["condition"]["memory_domain"] == domain
                        and row["condition"]["geometry_id"] == geometry]
            source32_signature_count = sum(
                (row["alignment_pattern"] or {}).get(
                    "second_equals_payload_from_source_offset_32_then_zero_padding"
                ) is True for row in matching
            )
            gap_prefix_count = sum(
                (row["alignment_pattern"] or {}).get("gap_prefix_equals_payload_28_to_32") is True
                for row in matching
            )
            gap_remainder_trials = sum(
                (row["alignment_pattern"] or {}).get("gap_remainder_is_canary") is not None
                for row in matching
            )
            gap_remainder_count = sum(
                (row["alignment_pattern"] or {}).get("gap_remainder_is_canary") is True
                for row in matching
            )
            canary_intact = sum(row["gap_canary_intact"] is True for row in matching)
            offset_rows.append({
                "memory_domain": domain,
                "geometry_id": geometry,
                "second_segment_offset": offset,
                "gap_bytes": offset - 28,
                "trials": len(matching),
                "pass_count": sum(row["result"] == "PASS" for row in matching),
                "fail_count": sum(row["result"] == "FAIL" for row in matching),
                "gap_canary_intact_count": canary_intact,
                "gap_prefix_source_28_to_32_count": gap_prefix_count,
                "gap_remainder_observed_trials": gap_remainder_trials,
                "gap_remainder_canary_intact_count": gap_remainder_count,
                "source_offset_32_signature_count": source32_signature_count,
            })

    separate_shared_pairs = []
    by_key = {(row["board_id"], *run_key(row["condition"])): row for row in rows}
    for board in BOARDS:
        for domain in ("psram", "sram"):
            for geometry in CAPTURE.OFFSET_GEOMETRIES:
                for repeat in range(1, 4):
                    separate = by_key[(board, "g28-1024", domain, 32, 0, repeat)]
                    shared = by_key[(board, geometry, domain, 32, 0, repeat)]
                    require(separate["board_id"] == shared["board_id"] == board,
                            "separate/shared pair board association mismatch")
                    separate_shared_pairs.append({
                        "board_id": board,
                        "memory_domain": domain,
                        "geometry_id": geometry,
                        "second_segment_offset": CAPTURE.OFFSET_GEOMETRIES[geometry],
                        "repeat": repeat,
                        "separate_result": separate["result"],
                        "shared_result": shared["result"],
                        "result_equal": separate["result"] == shared["result"],
                        "raw_segment_hashes_equal": separate["raw_segment_hashes"] == shared["raw_segment_hashes"],
                    })

    comparison = {
        "schema": "s3-gdma-eof-geometry-1052-destination-offset-sweep-comparison/2",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "status": "RECEIPTS_AND_RAW_DATA_VALIDATED",
        "scope": "Radio-off finite ESP32-S3 AHB-GDMA memory-to-memory copies at configured burst 32. The first RX segment is 28 bytes; the second PSRAM/SRAM destination pointer varies among 32/64/96-byte offsets in one shared allocation. Separate-allocation [28,1024] and single-descriptor controls are included. No RF, Wi-Fi/PHY, or streaming path.",
        "candidate": {"profile": PROFILE, "image_sha256": image_sha,
                      "build_receipt_sha256": file_sha256(BUILD),
                      "condition_matrix": CAPTURE.CONDITION_MATRIX},
        "boards": board_summary,
        "condition_count": len(CAPTURE.CONDITIONS),
        "repetitions_per_condition": 3,
        "run_count": len(rows),
        "trial_dispositions": dict(sorted(dispositions.items())),
        "cross_board_pair_count": len(cross_board_pairs),
        "cross_board_raw_hash_match_count": sum(item["raw_segment_hashes_equal"] for item in cross_board_pairs),
        "cross_board_result_match_count": sum(item["result_equal"] for item in cross_board_pairs),
        "cross_board_pairs": cross_board_pairs,
        "offset_results": offset_rows,
        "separate_vs_shared_pair_count": len(separate_shared_pairs),
        "separate_vs_shared_result_match_count": sum(item["result_equal"] for item in separate_shared_pairs),
        "separate_vs_shared_raw_hash_match_count": sum(item["raw_segment_hashes_equal"] for item in separate_shared_pairs),
        "separate_vs_shared_pairs": separate_shared_pairs,
        "offline_reanalysis_analyzer": {
            "version": CAPTURE.ANALYZER_VERSION,
            "sha256": file_sha256(Path(CAPTURE.__file__)),
        },
        "summarizer_sha256": file_sha256(Path(__file__)),
        "limitations": [
            "The matrix tests only one configured burst size, one 1,052-byte payload, and offsets 32/64/96.",
            "A byte association with a destination region does not establish the GDMA, cache, PSRAM, or silicon mechanism.",
            "Finite memory-to-memory copies do not establish RF reception, continuous streaming, or general PSRAM DMA behavior.",
        ],
    }

    output_dir.mkdir(parents=True, exist_ok=False)
    md_path = output_dir / "derived-comparison.md"
    json_path = output_dir / "derived-comparison.json"
    lines = [
        "# Paired GDMA shared-destination-offset sweep",
        "",
        f"Evidence disposition: **{comparison['status']}**. This validates receipts and raw captures; it does not turn target FAIL rows into PASS.",
        "",
        f"Candidate `{PROFILE}` SHA-256 `{image_sha}`; build receipt SHA-256 `{comparison['candidate']['build_receipt_sha256']}`.",
        "",
        f"The matrix has {len(CAPTURE.CONDITIONS)} conditions, three repeats, and {len(rows)} trials. Dispositions: "
        + ", ".join(f"{key} {value}" for key, value in sorted(dispositions.items())) + ".",
        "",
        "## Offset results",
        "",
        "| Destination | Segment 2 offset | Gap bytes | Trials PASS/FAIL | Whole gap canary intact | Gap starts with payload[28:32] | Gap remainder canary intact | Segment 2 equals payload[32:] + zero tail |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in offset_rows:
        lines.append(
            f"| {row['memory_domain']} | {row['second_segment_offset']} | {row['gap_bytes']} | "
            f"{row['pass_count']}/{row['fail_count']} | {row['gap_canary_intact_count']}/{row['trials']} | "
            f"{row['gap_prefix_source_28_to_32_count']}/{row['trials']} | "
            + (f"{row['gap_remainder_canary_intact_count']}/{row['gap_remainder_observed_trials']} | "
               if row['gap_remainder_observed_trials'] else "N/A | ")
            + f"{row['source_offset_32_signature_count']}/{row['trials']} |"
        )
    lines += [
        "",
        f"All {len(cross_board_pairs)} cross-board condition/repeat rows matched raw segment hashes in "
        f"{comparison['cross_board_raw_hash_match_count']} cases and dispositions in "
        f"{comparison['cross_board_result_match_count']} cases.",
        f"For {len(separate_shared_pairs)} within-board/domain/repeat comparisons, separate and shared "
        f"allocations matched outcomes in {comparison['separate_vs_shared_result_match_count']} and raw "
        f"segment hashes in {comparison['separate_vs_shared_raw_hash_match_count']}.",
        "",
        "Every PSRAM shared-offset condition shows the same raw signature: the first four bytes of the gap "
        "equal `payload[28:32]`, while segment 2 equals `payload[32:1052]` followed by four zero bytes. "
        "The shared SRAM controls instead pass with sequential payload placement and an intact gap. The "
        "signature is consistent across destination offsets 32/64/96 and both boards. It is an empirical "
        "byte association; it does not establish where the four-byte advance is imposed or identify the "
        "underlying GDMA/cache mechanism. The stored capture receipts used analyzer 0.2.1; this comparison "
        "re-analyzed their retained UART records with the corrected offline analyzer recorded in the JSON.",
        "",
        "Both boards were restored app-only to the enrolled IQTEL2 radio-off baseline and passed final preflight. "
        "No Wi-Fi/PHY, RF receive, transmission, or streaming path ran.",
        "",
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

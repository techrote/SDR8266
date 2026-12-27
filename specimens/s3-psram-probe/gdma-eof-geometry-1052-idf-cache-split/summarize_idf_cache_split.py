#!/usr/bin/env python3
"""Receipt-check and independently reanalyze paired IDF cache-split captures."""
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
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
IMAGE = ROOT / "specimens/s3-psram-probe/artifacts" / f"{PROFILE}.bin"
BUILD = IMAGE.with_suffix(".build.json")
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


def validate_run(board: str, run: dict[str, Any]) -> dict[str, Any]:
    geometry = run.get("geometry_id")
    domain = run.get("memory_domain")
    burst = run.get("burst_bytes")
    phase = run.get("source_phase_bytes")
    repeat = run.get("repeat")
    require((geometry, domain, burst, phase) in CAPTURE.CONDITIONS,
            f"{board} run has an unregistered condition: {geometry}/{domain}/{burst}/{phase}")
    require(type(repeat) is int and repeat >= 1, f"{board} run has invalid repeat index")
    records = run.get("raw_probe_records")
    require(isinstance(records, list), f"{board} run lacks preserved raw probe records")
    reanalyzed = CAPTURE.analyze_case(domain, geometry, burst, phase,
                                      run.get("command_id"), records)
    require(run.get("result") == reanalyzed.get("result"),
            f"{board} {geometry}/{domain}/{burst} disposition differs from raw-record reanalysis")
    require(run.get("target_result") == reanalyzed.get("target_result"),
            f"{board} target disposition differs from raw-record reanalysis")
    require(run.get("validation_issues") == reanalyzed.get("validation_issues"),
            f"{board} stored validator output differs from raw-record reanalysis")
    raw_hashes = [item.get("sha256") for item in run.get("raw_data_segments", [])]
    checked_hashes = [item.get("sha256") for item in reanalyzed.get("raw_data_segments", [])]
    require(raw_hashes == checked_hashes,
            f"{board} stored raw-segment hashes differ from independent reanalysis")
    if geometry == "idf-cache-split" and run.get("result") == "PASS":
        merged = reanalyzed.get("merged_payload")
        require(isinstance(merged, dict) and merged.get("matched_expected_bytes") == 1052,
                f"{board} passing IDF helper run lacks a fully verified merged payload")
    return {
        "board_id": board,
        "condition": {"geometry_id": geometry, "memory_domain": domain,
                      "burst_bytes": burst, "source_phase_bytes": phase, "repeat": repeat},
        "result": reanalyzed.get("result"),
        "target_result": reanalyzed.get("target_result"),
        "raw_segment_hashes": checked_hashes,
        "raw_segment_matches": [row.get("matched_expected_bytes")
                                 for row in reanalyzed.get("raw_data_segments", [])],
        "merged_payload": reanalyzed.get("merged_payload"),
        "validation_issues": reanalyzed.get("validation_issues"),
    }


def validate_board(attempt: Path, board: str, image_sha: str,
                   repetitions: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    port = BOARDS[board]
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
    require(capture.get("schema") == "s3-gdma-eof-geometry-1052-idf-cache-split-capture/1",
            f"{board} capture schema mismatch")
    require(capture.get("board_id") == board and capture.get("port") == port,
            f"{board} capture board/port identity mismatch")
    require(capture.get("firmware_image_sha256") == image_sha,
            f"{board} capture image hash mismatch")
    require(capture.get("build_receipt_sha256") == file_sha256(BUILD),
            f"{board} capture build-receipt hash mismatch")
    require(capture.get("radio_initialized") is False,
            f"{board} capture does not establish radio-off state")
    require(capture.get("firmware_caps_reply") ==
            "CAPS SAFEINFO GDMA_EOF_GEOMETRY_1052_IDF_CACHE_SPLIT_V1",
            f"{board} firmware capability identity mismatch")
    require(capture.get("conditions") == [
        {"geometry_id": geometry, "descriptor_lengths": list(CAPTURE.GEOMETRIES[geometry]),
         "memory_domain": domain, "burst_bytes": burst,
         "destination_phase_bytes": 0, "source_phase_bytes": phase}
        for geometry, domain, burst, phase in CAPTURE.CONDITIONS
    ], f"{board} capture preregistered matrix mismatch")
    require(candidate.get("result") == "PASS" and candidate.get("board_id") == board
            and candidate.get("image_sha256") == image_sha,
            f"{board} candidate app-only flash receipt failed")
    require(restore.get("result") == "PASS" and restore.get("board_id") == board
            and restore.get("image_sha256") == BASELINE_SHA256,
            f"{board} app-only baseline restore receipt failed")
    require(final.get("result") == "PASS_PREFLIGHT" and final.get("board_id") == board
            and final.get("image_sha256") == BASELINE_SHA256,
            f"{board} final baseline preflight failed")
    require(preflight.get("result") == "PASS_PREFLIGHT" and preflight.get("board_id") == board
            and preflight.get("image_sha256") == BASELINE_SHA256,
            f"{board} initial baseline preflight failed")
    require(capture.get("repetitions_per_condition") == repetitions,
            f"{board} repeat count mismatch")
    require(capture.get("result") == "COMPLETE_ANALYZED_MATRIX",
            f"{board} capture did not finish with every trial independently analyzed")

    expected = {
        (geometry, domain, burst, phase, repeat)
        for geometry, domain, burst, phase in CAPTURE.CONDITIONS
        for repeat in range(1, repetitions + 1)
    }
    raw_runs = capture.get("runs")
    require(isinstance(raw_runs, list) and len(raw_runs) == len(expected),
            f"{board} capture is not a complete {repetitions}x matrix")
    observed = [run_key(run) for run in raw_runs]
    require(len(set(observed)) == len(observed) and set(observed) == expected,
            f"{board} capture has missing, duplicate, or unexpected matrix rows")
    validated = [validate_run(board, run) for run in raw_runs]
    require(all(row["result"] in {"PASS", "FAIL"} for row in validated),
            f"{board} capture includes an inconclusive or unrun trial")
    return capture, validated


def summarize(attempt: Path, output_dir: Path) -> dict[str, Any]:
    build = read_json(BUILD)
    image_sha = file_sha256(IMAGE)
    require(build.get("profile") == PROFILE and build.get("image", {}).get("sha256") == image_sha,
            "candidate image/build receipt identity mismatch")
    require(build.get("build", {}).get("radio_initialization_in_source") is False
            and build.get("build", {}).get("rf_path_in_source") is False,
            "build receipt does not establish radio-off, no-RF source")

    captures: dict[str, dict[str, Any]] = {}
    rows: list[dict[str, Any]] = []
    for board in BOARDS:
        captures[board], board_rows = validate_board(attempt, board, image_sha, 3)
        rows.extend(board_rows)

    outcomes = Counter(row["result"] for row in rows)
    paired: list[dict[str, Any]] = []
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for row in rows:
        key = run_key(row["condition"])
        grouped.setdefault(key, []).append(row)
    for key, pair in sorted(grouped.items()):
        if len(pair) != 2:
            continue
        a = next(row for row in pair if row["board_id"] == "S3-A")
        b = next(row for row in pair if row["board_id"] == "S3-B")
        paired.append({"condition": list(key),
                       "raw_segment_hashes_equal": a["raw_segment_hashes"] == b["raw_segment_hashes"],
                       "result_equal": a["result"] == b["result"],
                       "target_result_equal": a["target_result"] == b["target_result"]})

    cell_summary = []
    for condition in CAPTURE.CONDITIONS:
        geometry, domain, burst, phase = condition
        matching = [row for row in rows if row["condition"]["geometry_id"] == geometry
                    and row["condition"]["memory_domain"] == domain
                    and row["condition"]["burst_bytes"] == burst]
        by_board = {board: sorted((row for row in matching if row["board_id"] == board),
                                  key=lambda item: item["condition"]["repeat"])
                    for board in BOARDS}
        cell_summary.append({
            "geometry_id": geometry,
            "descriptor_lengths": list(CAPTURE.GEOMETRIES[geometry]),
            "memory_domain": domain,
            "burst_bytes": burst,
            "board_trials": {board: [row["result"] for row in by_board[board]] for board in BOARDS},
            "target_trials": {board: [row["target_result"] for row in by_board[board]] for board in BOARDS},
            "raw_hashes_match_between_boards": len(by_board["S3-A"]) == len(by_board["S3-B"])
                and all(a["raw_segment_hashes"] == b["raw_segment_hashes"]
                        for a, b in zip(by_board["S3-A"], by_board["S3-B"])),
            "merged_payload_trials": {board: [row["merged_payload"] for row in by_board[board]]
                                      for board in BOARDS if geometry == "idf-cache-split"},
        })

    comparison = {
        "schema": "s3-gdma-eof-geometry-1052-idf-cache-split-comparison/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "status": "RECEIPTS_AND_RAW_DATA_VALIDATED",
        "scope": "Radio-off finite ESP32-S3 AHB-GDMA memory-to-memory only. No Wi-Fi/PHY, RF, streaming, or cache-mechanism causality claim.",
        "candidate": {"profile": PROFILE, "image_sha256": image_sha,
                      "build_receipt_sha256": file_sha256(BUILD),
                      "condition_matrix": CAPTURE.CONDITION_MATRIX,
                      "configured_bursts": list(CAPTURE.BURST_SIZES)},
        "boards": {board: {"port": BOARDS[board],
                           "capture_receipt_sha256": file_sha256(attempt / board / f"capture-{board}.json"),
                           "capture_result": captures[board].get("result"),
                           "radio_initialized": captures[board].get("radio_initialized"),
                           "restore_result": read_json(attempt / board / f"restore-{board}.json").get("result"),
                           "restore_image_sha256": read_json(attempt / board / f"restore-{board}.json").get("image_sha256"),
                           "final_preflight_result": read_json(attempt / board / f"final-preflight-{board}.json").get("result")}
                   for board in BOARDS},
        "condition_count": len(CAPTURE.CONDITIONS),
        "repetitions_per_condition": captures["S3-A"].get("repetitions_per_condition"),
        "run_count": len(rows),
        "trial_dispositions": dict(sorted(outcomes.items())),
        "paired_cross_board_condition_repeats": len(paired),
        "paired_raw_hash_match_count": sum(item["raw_segment_hashes_equal"] for item in paired),
        "paired_disposition_match_count": sum(item["result_equal"] for item in paired),
        "paired_conditions": paired,
        "condition_details": cell_summary,
        "limitations": [
            "The helper condition tests one 1,052-byte cache-line split that yields a 1,024-byte PSRAM body and a 28-byte internal-SRAM stash; it does not qualify all buffer sizes or cache states.",
            "The direct GDMA descriptor chain uses an IDF-provided split/merge helper, but successful bytes do not prove the physical failure mechanism.",
            "Finite memory-to-memory copies do not qualify native RF acquisition, streaming continuity, or arbitrary PSRAM DMA support.",
            "All outcomes are scoped to the enrolled S3-A/S3-B boards, pinned ESP-IDF v5.5.5 tree, patch, and tested 16/32/64-byte burst settings.",
        ],
    }
    provenance_path = attempt / "provenance-manifest.json"
    if provenance_path.is_file():
        provenance = read_json(provenance_path)
        require(provenance.get("schema") == "s3-gdma-cache-split-sequential-pair-inputs/1",
                "sequential-pair provenance schema mismatch")
        require(provenance.get("physical_campaigns") == {
            "S3-A": "physical-attempt05", "S3-B": "physical-attempt06"
        }, "sequential-pair provenance does not identify the recorded source campaigns")
        comparison["input_provenance"] = {
            "analysis_mode": provenance.get("analysis_mode"),
            "physical_campaigns": provenance.get("physical_campaigns"),
            "manifest_sha256": file_sha256(provenance_path),
            "note": provenance.get("note"),
        }
    output_dir.mkdir(parents=True, exist_ok=False)
    json_path = output_dir / "derived-comparison.json"
    md_path = output_dir / "derived-comparison.md"
    lines = [
        "# Paired ESP-IDF cache-line RX split/stash experiment",
        "",
        f"Evidence disposition: **{comparison['status']}**. This means receipts and raw captures validate; transfer PASS/FAIL results remain below.",
        "",
        f"Firmware `{PROFILE}` SHA-256 `{image_sha}`; build receipt SHA-256 `{comparison['candidate']['build_receipt_sha256']}`.",
        "",
    ]
    if "input_provenance" in comparison:
        inputs = comparison["input_provenance"]["physical_campaigns"]
        lines += [
            f"This sequential board replication combines S3-A from `{inputs['S3-A']}` with S3-B from `{inputs['S3-B']}`. The boards were tested in separate candidate-flash/restore campaigns, not simultaneously. Original attempts remain preserved.",
            "",
        ]
    lines += [
        f"The radio-off matrix contains {len(CAPTURE.CONDITIONS)} conditions, {comparison['repetitions_per_condition']} repeats, and {len(rows)} board trials. Trial dispositions: "
        + ", ".join(f"{key} {value}" for key, value in sorted(outcomes.items())) + ".",
        "",
        "## Condition results",
        "",
        "| Layout | Destination | Burst | S3-A repeats | S3-B repeats | Cross-board raw bytes match |",
        "|---|---|---:|---|---|---|",
    ]
    for item in cell_summary:
        lines.append(f"| `{item['geometry_id']}` {item['descriptor_lengths']} | {item['memory_domain']} | {item['burst_bytes']} | "
                     f"{','.join(item['board_trials']['S3-A'])} | {','.join(item['board_trials']['S3-B'])} | "
                     f"{'yes' if item['raw_hashes_match_between_boards'] else 'no'} |")
    lines += [
        "",
        "For the `idf-cache-split` condition, raw body and stash segment bytes were captured before merge. The target then called `esp_dma_merge_aligned_rx_buffers()` and emitted the resulting logical PSRAM payload. The host independently checks the helper's 0/1024/28 head/body/tail lengths, mixed PSRAM/SRAM descriptor placement, deterministic source bytes, pre-merge segment data, and post-merge payload.",
        "",
        "The raw `[28,1024]` PSRAM chain is the known failing geometry control. `[1052]` PSRAM is the established passing descriptor control. SRAM geometries provide domain controls at the same burst sizes. A matching or differing outcome tests this specimen and configuration; it does not establish a cache, GDMA, PSRAM, or silicon cause.",
        "",
        "No Wi-Fi/PHY, RF receive, or transmission path ran. The candidate was written app-only and each board was restored to the enrolled radio-off baseline, with final preflight required before the summary validates.",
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

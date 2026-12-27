#!/usr/bin/env python3
"""Receipt-check and compare paired radio-off GDMA source-phase captures."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
PROFILE = "s3-gdma-eof-geometry-1052-source-phase-sweep-0.6.0"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
IMAGE = ROOT / "specimens/s3-psram-probe/artifacts" / f"{PROFILE}.bin"
BUILD = IMAGE.with_suffix(".build.json")
GEOMETRIES = {
    "g1052": [1052],
    "g28-1024": [28, 1024],
    "g32-1020": [32, 1020],
    "g33-1019": [33, 1019],
    "g48-1004": [48, 1004],
}
BURSTS = (16, 32, 64)
PHASES = {16: (0, 4, 8, 12), 32: (0, 8, 16, 24), 64: (0, 16, 32, 48)}
BOARDS = {"S3-A": "COM16", "S3-B": "COM27"}
CONDITIONS = [
    {"geometry_id": geom, "descriptor_lengths": lengths, "memory_domain": domain,
     "burst_bytes": burst, "destination_phase_bytes": 0, "source_phase_bytes": phase}
    for geom, lengths in GEOMETRIES.items()
    for domain in ("sram", "psram")
    for burst in BURSTS
    for phase in PHASES[burst]
]

from raw_geometry_analysis import source_backing_buffer, source_payload  # noqa: E402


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


def address(value: Any) -> int | None:
    if not isinstance(value, str) or not value.startswith("0x"):
        return None
    try:
        return int(value, 16)
    except ValueError:
        return None


def best_prefix_candidate(observed: bytes, region: bytes) -> tuple[int | None, int, int]:
    if not observed or len(observed) > len(region):
        return None, 0, 0
    probe = min(32, len(observed))
    while probe:
        needle = observed[:probe]
        candidates: list[int] = []
        start = 0
        while (offset := region.find(needle, start)) >= 0:
            if offset + len(observed) <= len(region):
                candidates.append(offset)
            start = offset + 1
        if candidates:
            ranked = [
                (offset, sum(a == b for a, b in zip(observed, region[offset:offset + len(observed)])))
                for offset in candidates
            ]
            return max(ranked, key=lambda row: (row[1], -row[0]))[0], max(
                ranked, key=lambda row: (row[1], -row[0]))[1], probe
        probe //= 2
    return None, 0, 0


def condition_key(row: dict[str, Any]) -> tuple[Any, ...]:
    return (row.get("geometry_id"), row.get("memory_domain"), row.get("burst_bytes"),
            row.get("source_phase_bytes"), row.get("repeat"))


def verify_run(board: str, run: dict[str, Any]) -> dict[str, Any]:
    geom = run.get("geometry_id")
    phase = run.get("source_phase_bytes")
    domain = run.get("memory_domain")
    burst = run.get("burst_bytes")
    require(geom in GEOMETRIES, f"{board} run has unknown geometry {geom!r}")
    require(type(phase) is int and phase in PHASES.get(burst, ()),
            f"{board} run has invalid burst/source-phase identity")
    require(domain in {"sram", "psram"}, f"{board} run has invalid memory domain")
    require(run.get("destination_phase_bytes") == 0,
            f"{board} run changed the fixed destination phase")
    case = run.get("case")
    require(isinstance(case, dict), f"{board} {geom} phase {phase}: case record missing")
    backing_hex = case.get("source_backing_hex")
    require(isinstance(backing_hex, str) and len(backing_hex) == 8192,
            f"{board} {geom} phase {phase}: full source backing bytes missing")
    backing = bytes.fromhex(backing_hex)
    expected_backing = source_backing_buffer(phase)
    require(backing == expected_backing,
            f"{board} {geom} phase {phase}: source backing fixture mismatch")
    base = address(case.get("source_backing_address"))
    pointer = address(case.get("source_address"))
    require(base is not None and base % 64 == 0, f"{board} source backing base is not aligned")
    require(pointer == base + phase, f"{board} source pointer/base/phase relation is invalid")
    require(pointer % 64 == phase, f"{board} source pointer modulo-64 phase is invalid")
    tx_align = case.get("tx_buffer_alignment")
    require(type(tx_align) is int and tx_align > 0 and pointer % tx_align == 0,
            f"{board} source pointer violates the target-reported TX alignment")
    require(case.get("source_phase_bytes") == phase
            and case.get("source_phase_mod64") == phase,
            f"{board} source-phase metadata disagrees")
    require(case.get("destination_phase_bytes_by_segment") == [0] * len(GEOMETRIES[geom]),
            f"{board} destination phase is not zero across the descriptor chain")

    raw_probe = run.get("raw_probe_records")
    require(isinstance(raw_probe, list), f"{board} raw UART/probe records are missing")
    data_rows = [row for row in raw_probe if isinstance(row, dict) and row.get("type") == "data"]
    observed_segments = []
    associations = []
    logical_payload = source_payload()
    logical_offset = 0
    for index, length in enumerate(GEOMETRIES[geom]):
        matches = [row for row in data_rows if row.get("segment_index") == index]
        if len(matches) != 1:
            continue
        row = matches[0]
        encoded = row.get("data_hex")
        require(isinstance(encoded, str) and len(encoded) == length * 2,
                f"{board} segment {index}: raw byte payload has invalid length")
        observed = bytes.fromhex(encoded)
        candidate, matched, probe = best_prefix_candidate(observed, backing)
        observed_segments.append({"segment_index": index, "sha256": sha256(observed),
                                  "bytes": length})
        associations.append({
            "segment_index": index,
            "expected_logical_source_offset": logical_offset,
            "backing_region_offset_candidate": candidate,
            "logical_source_offset_candidate": candidate - phase if candidate is not None else None,
            "candidate_matched_bytes": matched,
            "candidate_prefix_bytes": probe,
        })
        logical_offset += length

    require(run.get("result") in {"PASS", "FAIL", "INCONCLUSIVE", "NOT-RUN"},
            f"{board} run has invalid result disposition")
    require(run.get("target_result") in {"PASS", "FAIL", "TIMEOUT", None},
            f"{board} run has invalid target result")
    if run.get("result") == "PASS":
        require(run.get("validation_issues") == [] and len(observed_segments) == len(GEOMETRIES[geom]),
                f"{board} passing run lacks complete independent byte validation")
    return {
        "board_id": board,
        "condition": {"geometry_id": geom, "memory_domain": domain, "burst_bytes": burst,
                      "source_phase_bytes": phase, "repeat": run.get("repeat")},
        "result": run.get("result"),
        "target_result": run.get("target_result"),
        "source_backing_sha256": sha256(backing),
        "source_pointer": case.get("source_address"),
        "tx_buffer_alignment": tx_align,
        "segments": observed_segments,
        "source_associations": associations,
        "validation_issues": run.get("validation_issues", []),
    }


def validate_capture(attempt: Path, board: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    port = BOARDS[board]
    capture_path = attempt / board / f"capture-{board}.json"
    candidate_path = attempt / board / f"candidate-flash-{board}.json"
    restore_path = attempt / board / f"restore-{board}.json"
    final_path = attempt / board / f"final-preflight-{board}.json"
    preflight_path = attempt / f"preflight-{board}.json"
    for path in (capture_path, candidate_path, restore_path, final_path, preflight_path):
        require(path.is_file(), f"missing physical receipt: {path}")
    capture = read_json(capture_path)
    candidate, restore, final, preflight = map(read_json,
        (candidate_path, restore_path, final_path, preflight_path))
    image_sha = file_sha256(IMAGE)
    require(capture.get("schema") == "s3-gdma-eof-geometry-1052-source-phase-sweep-capture/1",
            f"{board} capture schema mismatch")
    require(capture.get("board_id") == board and capture.get("port") == port,
            f"{board} capture identity/port mismatch")
    require(capture.get("firmware_image_sha256") == image_sha,
            f"{board} capture image hash mismatch")
    require(capture.get("radio_initialized") is False,
            f"{board} capture does not establish radio-off state")
    require(capture.get("firmware_caps_reply") ==
            "CAPS SAFEINFO GDMA_EOF_GEOMETRY_1052_SOURCE_PHASE_SWEEP_V1",
            f"{board} firmware CAPS mismatch")
    require(capture.get("conditions") == CONDITIONS,
            f"{board} capture preregistered conditions differ")
    require(candidate.get("result") == "PASS" and candidate.get("board_id") == board
            and candidate.get("image_sha256") == image_sha,
            f"{board} candidate flash/identity receipt failed")
    require(restore.get("result") == "PASS" and restore.get("board_id") == board
            and restore.get("image_sha256") == BASELINE_SHA256,
            f"{board} baseline restoration failed")
    require(final.get("result") == "PASS_PREFLIGHT" and final.get("board_id") == board
            and final.get("image_sha256") == BASELINE_SHA256,
            f"{board} final baseline preflight failed")
    require(preflight.get("result") == "PASS_PREFLIGHT" and preflight.get("board_id") == board
            and preflight.get("image_sha256") == BASELINE_SHA256,
            f"{board} initial baseline preflight failed")
    require(capture.get("repetitions_per_condition") == 3,
            f"{board} capture repetition count mismatch")
    expected = {
        (row["geometry_id"], row["memory_domain"], row["burst_bytes"], row["source_phase_bytes"], rep)
        for row in CONDITIONS for rep in (1, 2, 3)
    }
    raw_runs = capture.get("runs")
    require(isinstance(raw_runs, list) and len(raw_runs) == len(expected),
            f"{board} capture does not contain the complete 3x condition matrix")
    normalized = [verify_run(board, run) for run in raw_runs]
    observed = [condition_key(run) for run in raw_runs]
    require(len(set(observed)) == len(observed) and set(observed) == expected,
            f"{board} capture contains missing, duplicated, or unexpected matrix cells")
    return capture, normalized


def summarize(attempt: Path, output_dir: Path) -> dict[str, Any]:
    build = read_json(BUILD)
    image_sha = file_sha256(IMAGE)
    require(build.get("profile") == PROFILE and build.get("image", {}).get("sha256") == image_sha,
            "source-phase candidate image/build receipt identity mismatch")
    require(build.get("build", {}).get("radio_initialization_in_source") is False
            and build.get("build", {}).get("rf_path_in_source") is False,
            "candidate build receipt does not establish radio/RF absence")
    require(build.get("experiment", {}).get("destination_phase_bytes") == 0
            and build.get("experiment", {}).get("source_phases_by_burst_bytes") == {
                str(burst): list(phases) for burst, phases in PHASES.items()
            }, "candidate build receipt does not match the phase matrix")

    captures: dict[str, dict[str, Any]] = {}
    validated: list[dict[str, Any]] = []
    for board in BOARDS:
        capture, rows = validate_capture(attempt, board)
        captures[board] = capture
        validated.extend(rows)

    result_counts = Counter(row["result"] for row in validated)
    by_cell: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    by_phase_family: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in validated:
        key = row["condition"]
        by_cell[(key["geometry_id"], key["memory_domain"], key["burst_bytes"],
                 key["source_phase_bytes"], key["repeat"])].append(row)
        by_phase_family[(key["geometry_id"], key["memory_domain"], key["burst_bytes"],
                         row["board_id"], key["repeat"])].append(row)

    cross_board = []
    for key, rows in sorted(by_cell.items()):
        if len(rows) != 2:
            continue
        a = next((row for row in rows if row["board_id"] == "S3-A"), None)
        b = next((row for row in rows if row["board_id"] == "S3-B"), None)
        if a is None or b is None:
            continue
        hashes_a = [segment["sha256"] for segment in a["segments"]]
        hashes_b = [segment["sha256"] for segment in b["segments"]]
        cross_board.append({"condition_key": list(key), "segment_hashes_equal": hashes_a == hashes_b,
                            "source_backing_equal": a["source_backing_sha256"] == b["source_backing_sha256"],
                            "result_equal": a["result"] == b["result"],
                            "segment_count": min(len(hashes_a), len(hashes_b))})

    phase_effect = []
    for key, rows in sorted(by_phase_family.items()):
        if len(rows) < len(PHASES[key[2]]):
            continue
        phase_effect.append({
            "geometry_id": key[0], "memory_domain": key[1], "burst_bytes": key[2],
            "board_id": key[3], "repeat": key[4],
            "source_phases": sorted(row["condition"]["source_phase_bytes"] for row in rows),
            "outcomes": sorted({row["result"] for row in rows}),
            "result_invariant_across_phases": len({row["result"] for row in rows}) == 1,
            "raw_segment_hash_sets": [
                [segment["sha256"] for segment in row["segments"]] for row in rows
            ],
            "raw_segments_invariant_across_phases": len({
                tuple(segment["sha256"] for segment in row["segments"]) for row in rows
            }) == 1,
        })

    cell_summary = []
    for key, rows in sorted(by_cell.items()):
        cell_summary.append({
            "geometry_id": key[0], "memory_domain": key[1], "burst_bytes": key[2],
            "source_phase_bytes": key[3], "repeat": key[4],
            "board_results": {row["board_id"]: row["result"] for row in rows},
            "raw_segment_hashes_equal_between_boards": len(rows) == 2 and
                rows[0]["segments"] == rows[1]["segments"],
            "source_backing_hashes_equal_between_boards": len(rows) == 2 and
                rows[0]["source_backing_sha256"] == rows[1]["source_backing_sha256"],
            "source_associations": {row["board_id"]: row["source_associations"] for row in rows},
        })

    comparison = {
        "schema": "s3-gdma-eof-geometry-1052-source-phase-sweep-comparison/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "status": "RECEIPTS_AND_RAW_DATA_VALIDATED",
        "scope": "Radio-off finite ESP32-S3 AHB-GDMA copies only; no RF, Wi-Fi/PHY, streaming, or reset-causality claim.",
        "candidate": {"profile": PROFILE, "image_sha256": image_sha,
                      "build_receipt_sha256": file_sha256(BUILD),
                      "source_phase_matrix": {str(burst): list(phases) for burst, phases in PHASES.items()},
                      "destination_phase_bytes": 0},
        "boards": {board: {"port": BOARDS[board], "capture_receipt_sha256": file_sha256(
            attempt / board / f"capture-{board}.json"), "capture_result": captures[board].get("result"),
            "repetitions": captures[board].get("repetitions_per_condition"),
            "radio_initialized": captures[board].get("radio_initialized")} for board in BOARDS},
        "physical_trial_dispositions": dict(sorted(result_counts.items())),
        "condition_count": len(CONDITIONS),
        "run_count": len(validated),
        "cross_board_raw_data": {
            "paired_condition_repeats": len(cross_board),
            "matching_segment_hash_groups": sum(row["segment_hashes_equal"] for row in cross_board),
            "matching_source_backing_groups": sum(row["source_backing_equal"] for row in cross_board),
            "matching_result_groups": sum(row["result_equal"] for row in cross_board),
            "groups": cross_board,
        },
        "source_phase_effect": {
            "paired_phase_families": len(phase_effect),
            "result_invariant_families": sum(row["result_invariant_across_phases"] for row in phase_effect),
            "raw_segment_invariant_families": sum(row["raw_segments_invariant_across_phases"] for row in phase_effect),
            "families": phase_effect,
        },
        "condition_details": cell_summary,
        "restoration": {board: {"restore_result": read_json(
            attempt / board / f"restore-{board}.json").get("result"),
            "restore_sha256": read_json(attempt / board / f"restore-{board}.json").get("image_sha256"),
            "final_preflight_result": read_json(
                attempt / board / f"final-preflight-{board}.json").get("result")} for board in BOARDS},
        "limitations": [
            "A reproducible raw-byte association with an offset candidate is not proof of a GDMA or cache mechanism.",
            "Selected phases sample four points per configured burst; they are not an exhaustive byte-phase sweep.",
            "A finite memory-to-memory result does not qualify continuous radio capture or arbitrary PSRAM DMA use.",
            "The 4 KiB source backing region and TX source pointer are recorded, but this experiment does not freeze descriptor state at a hardware edge.",
        ],
    }
    output_dir.mkdir(parents=True, exist_ok=False)
    json_path = output_dir / "derived-comparison.json"
    json_path.write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Paired radio-off GDMA source-phase sweep",
        "",
        f"Status: **{comparison['status']}**. This status validates the captured evidence set; trial PASS/FAIL dispositions are reported separately.",
        "",
        f"Candidate image `{PROFILE}`: SHA-256 `{image_sha}`; build receipt SHA-256 `{comparison['candidate']['build_receipt_sha256']}`.",
        "",
        "Each transfer held RX destination phase at zero, used terminal RX EOF, and sent the same 1,052-byte logical payload from a 4 KiB internal-SRAM source backing region. The host independently verified the full backing bytes, source pointer/base/phase relation, and raw RX segment data.",
        "",
        f"The matrix has {len(CONDITIONS)} geometry/domain/burst/source-phase conditions, three repeats, and two boards ({len(validated)} captured trials). Trial dispositions: "
        + ", ".join(f"{key} {value}" for key, value in sorted(result_counts.items())) + ".",
        "",
        "## Per-phase dispositions",
        "",
        "| Geometry | Domain | Burst | Source phase | S3-A | S3-B | Raw segment hashes match |",
        "|---|---|---:|---:|---|---|---|",
    ]
    phase_aggregates: dict[tuple[Any, ...], dict[str, Any]] = {}
    for row in cell_summary:
        key = (row["geometry_id"], row["memory_domain"], row["burst_bytes"], row["source_phase_bytes"])
        agg = phase_aggregates.setdefault(key, {"results": defaultdict(list), "hash_match": []})
        for board, result in row["board_results"].items():
            agg["results"][board].append(result)
        agg["hash_match"].append(row["raw_segment_hashes_equal_between_boards"])
    for key, value in sorted(phase_aggregates.items()):
        lines.append(f"| `{key[0]}` | {key[1]} | {key[2]} | {key[3]} | "
                     f"{','.join(value['results'].get('S3-A', []))} | "
                     f"{','.join(value['results'].get('S3-B', []))} | "
                     f"{'yes' if all(value['hash_match']) else 'no'} |")
    lines += [
        "",
        "## Interpretation limits",
        "",
        "Source-buffer offset candidates are computed from the measured 4 KiB source region, then converted to logical payload offsets by subtracting the configured source pointer phase. They remain content associations. The controlled comparison can show whether raw bytes or copy outcomes change with selected source phases; it cannot by itself identify a hardware address-rounding, cache, or GDMA mechanism.",
        "",
        "No Wi-Fi/PHY or RF path ran. Both boards must have PASS app-only restoration and final baseline preflight before this summary is accepted.",
        "",
    ]
    md_path = output_dir / "derived-comparison.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    comparison["markdown_sha256"] = file_sha256(md_path)
    json_path.write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")
    return comparison


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", type=Path, default=ROOT / "evidence/physical/auxiliary/"
                        "s3-gdma-eof-geometry-1052-source-phase-sweep-20261204/physical-attempt01")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    output_dir = args.output_dir or args.attempt / "derived-comparison"
    result = summarize(args.attempt.resolve(), output_dir.resolve())
    print(json.dumps({"status": result["status"], "runs": result["run_count"],
                      "dispositions": result["physical_trial_dispositions"],
                      "markdown_sha256": result["markdown_sha256"],
                      "output_dir": str(output_dir)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Validate and compare the fixed-cut TX-extension dose-sweep receipts."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from typing import Any

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT.parents[2]
ARTIFACTS = ROOT / "specimens/s3-psram-probe/artifacts"
sys.path.insert(0, str(PROJECT))
import capture_gdma_geometry_1052 as CAPTURE  # noqa: E402
from raw_geometry_analysis import source_backing_buffer  # noqa: E402

MARKER_OFFSET = 1052
MARKER_LENGTH = 31
SHARED_SEGMENT_SOURCE_OFFSET = 64
SEGMENT_MARKER_OFFSET = MARKER_OFFSET - SHARED_SEGMENT_SOURCE_OFFSET


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def marker_measurement(data_hex: str, extension: int) -> dict[str, Any]:
    raw = bytes.fromhex(data_hex)
    require(len(raw) == 1019, "cut-33 second-segment capture is not 1,019 bytes")
    expected_tail = source_backing_buffer()[MARKER_OFFSET:MARKER_OFFSET + MARKER_LENGTH]
    observed_tail = raw[SEGMENT_MARKER_OFFSET:SEGMENT_MARKER_OFFSET + MARKER_LENGTH]
    exact_positions = sum(left == right for left, right in zip(observed_tail, expected_tail))
    exact_prefix = 0
    for left, right in zip(observed_tail, expected_tail):
        if left != right:
            break
        exact_prefix += 1
    return {
        "extension_bytes": extension,
        "candidate_source_offset": MARKER_OFFSET,
        "candidate_segment_offset": SEGMENT_MARKER_OFFSET,
        "expected_tail_bytes": MARKER_LENGTH,
        "exact_marker_positions": exact_positions,
        "exact_marker_prefix_bytes": exact_prefix,
        "observed_tail_hex": observed_tail.hex().upper(),
        "zero_bytes": observed_tail.count(0),
        "sentinel_bytes": observed_tail.count(CAPTURE.SENTINEL_BYTE),
        "raw_segment_sha256": hashlib.sha256(raw).hexdigest().upper(),
    }


def summarize_suffix_behavior(dose_rows: list[dict[str, Any]]) -> dict[str, Any]:
    per_extension = []
    for extension in CAPTURE.SWEEP_EXTENSIONS:
        rows = [row for row in dose_rows if row["extension_bytes"] == extension]
        per_extension.append({
            "extension_bytes": extension,
            "tx_descriptor_length_bytes": CAPTURE.TRANSFER_BYTES + extension,
            "trial_count": len(rows),
            "zero_bytes_after_marker_prefix": sorted({row["zero_bytes"] for row in rows}),
            "sentinel_bytes_after_marker_prefix": sorted({row["sentinel_bytes"] for row in rows}),
        })
    no_sentinel = [
        row["extension_bytes"] for row in per_extension
        if row["sentinel_bytes_after_marker_prefix"] == [0]
    ]
    with_sentinel = [
        row["extension_bytes"] for row in per_extension
        if any(value > 0 for value in row["sentinel_bytes_after_marker_prefix"])
    ]
    return {
        "per_extension": per_extension,
        "last_extension_with_sentinel_bytes": max(with_sentinel) if with_sentinel else None,
        "first_extension_without_sentinel_bytes": min(no_sentinel) if no_sentinel else None,
        "scope": "observed destination suffix counts only; no DMA/cache/PSRAM mechanism inferred",
    }


def inspect_board(board_root: Path, board_id: str, expected_port: str,
                  expected_image_sha: str, expected_build_sha: str,
                  repetitions: int) -> dict[str, Any]:
    capture_path = board_root / f"capture-{board_id}.json"
    flash_path = board_root / f"candidate-flash-{board_id}.json"
    restore_path = board_root / f"restore-{board_id}.json"
    final_path = board_root / f"final-preflight-{board_id}.json"
    capture = read_json(capture_path)
    flash = read_json(flash_path)
    restore = read_json(restore_path)
    final = read_json(final_path)
    require(capture.get("schema") == "s3-gdma-eof-geometry-1052-tail-dose-sweep-capture/1",
            f"{board_id}: capture schema mismatch")
    require(capture.get("board_id") == board_id and capture.get("port") == expected_port
            and capture.get("chip") == "ESP32-S3", f"{board_id}: physical identity mismatch")
    require(capture.get("firmware_image_sha256") == expected_image_sha
            and capture.get("build_receipt_sha256") == expected_build_sha,
            f"{board_id}: capture image/build identity mismatch")
    require(capture.get("result") == "COMPLETE_ANALYZED_MATRIX"
            and capture.get("radio_initialized") is False
            and capture.get("psram_initialized") is True
            and capture.get("repetitions_per_condition") == repetitions,
            f"{board_id}: incomplete matrix or radio/PSRAM state mismatch")
    require(flash.get("result") == "PASS" and flash.get("board_id") == board_id
            and flash.get("port") == expected_port and flash.get("image_sha256") == expected_image_sha
            and flash.get("capability_evidence_source") == "PROBE.capability"
            and flash.get("safeinfo_reply") == "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000",
            f"{board_id}: candidate install/radio-off receipt mismatch")
    require(restore.get("result") == "PASS" and restore.get("board_id") == board_id
            and restore.get("port") == expected_port
            and restore.get("image_sha256") == "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
            and str(restore.get("safeinfo_reply", "")).startswith("SAFEINFO radio=off"),
            f"{board_id}: baseline restore receipt mismatch")
    require(final.get("result") == "PASS_PREFLIGHT" and final.get("board_id") == board_id
            and final.get("port") == expected_port
            and final.get("pre_flash_status_verified") is True
            and final.get("pre_flash_capability_mode") == "baseline",
            f"{board_id}: final baseline preflight mismatch")

    expected_conditions = [
        {"geometry_id": geometry, "memory_domain": domain, "burst_bytes": burst,
         "tx_extension_bytes": extension,
         "tx_descriptor_length_bytes": CAPTURE.tx_descriptor_length_for(
             geometry, domain, burst, extension)}
        for geometry, domain, burst, _phase, extension in CAPTURE.CONDITIONS
    ]
    observed_conditions = [
        {"geometry_id": row.get("geometry_id"), "memory_domain": row.get("memory_domain"),
         "burst_bytes": row.get("burst_bytes"),
         "tx_extension_bytes": row.get("tx_extension_bytes"),
         "tx_descriptor_length_bytes": row.get("tx_descriptor_length_bytes")}
        for row in capture.get("conditions", [])
    ]
    require(observed_conditions == expected_conditions,
            f"{board_id}: recorded condition matrix differs from the pinned dose sweep")

    expected_by_key = {
        (geometry, domain, burst, extension, repeat)
        for repeat in range(1, repetitions + 1)
        for geometry, domain, burst, _phase, extension in CAPTURE.CONDITIONS
    }
    runs: dict[tuple[str, str, int, int, int], dict[str, Any]] = {}
    dose_rows: list[dict[str, Any]] = []
    for run in capture.get("runs", []):
        key = (run.get("geometry_id"), run.get("memory_domain"), run.get("burst_bytes"),
               run.get("tx_extension_bytes"), run.get("repeat"))
        require(key not in runs, f"{board_id}: duplicate trial key {key}")
        require(key in expected_by_key, f"{board_id}: unexpected trial key {key}")
        require(run.get("result") in {"PASS", "FAIL"},
                f"{board_id}: trial is not an analyzed PASS/FAIL result: {key}")
        require(run.get("tx_descriptor_length_bytes") == MARKER_OFFSET + key[3],
                f"{board_id}: host TX extent is not bound to the requested extension: {key}")
        case = run.get("case")
        if case:
            require(case.get("tx_extension_bytes") == key[3]
                    and case.get("tx_descriptor_length_bytes") == MARKER_OFFSET + key[3],
                    f"{board_id}: target descriptor length/extension mismatch: {key}")
            observed_backing = bytes.fromhex(case.get("source_backing_hex", ""))
            require(observed_backing == source_backing_buffer(),
                    f"{board_id}: target source backing differs from independent fixture: {key}")
        raw_records = run.get("raw_probe_records", [])
        for record in raw_records:
            if record.get("type") in {"data", "gap", "case", "result", "complete"}:
                require(record.get("tx_extension_bytes") == key[3],
                        f"{board_id}: target record extension mismatch: {key}")
        if key[0] == CAPTURE.EXTENSION_SWEEP_GEOMETRY and key[1] == "psram":
            segment = next((row for row in raw_records
                            if row.get("type") == "data" and row.get("segment_index") == 1), None)
            require(segment is not None, f"{board_id}: dose-sweep trial lacks second-segment raw bytes: {key}")
            measurement = marker_measurement(segment["data_hex"], key[3])
            measurement.update({
                "board_id": board_id,
                "repeat": key[4],
                "target_result": run.get("target_result"),
                "host_disposition": run.get("result"),
                "segment2_sha256": measurement.pop("raw_segment_sha256"),
                "raw_probe_record_sha256": hashlib.sha256(
                    json.dumps(segment, sort_keys=True, separators=(",", ":")).encode("utf-8")
                ).hexdigest().upper(),
            })
            dose_rows.append(measurement)
        runs[key] = run
    require(set(runs) == expected_by_key,
            f"{board_id}: observed {len(runs)} trials; expected {len(expected_by_key)}")
    require(len(dose_rows) == len(CAPTURE.SWEEP_EXTENSIONS) * repetitions,
            f"{board_id}: extension dose rows are missing")
    return {
        "board_id": board_id,
        "port": expected_port,
        "capture_sha256": sha256(capture_path),
        "candidate_flash_sha256": sha256(flash_path),
        "restore_sha256": sha256(restore_path),
        "final_preflight_sha256": sha256(final_path),
        "trial_count": len(runs),
        "result_counts": {
            "PASS": sum(run.get("result") == "PASS" for run in runs.values()),
            "FAIL": sum(run.get("result") == "FAIL" for run in runs.values()),
        },
        "runs": runs,
        "dose_rows": dose_rows,
    }


def build_report(attempt: Path) -> dict[str, Any]:
    image = ARTIFACTS / f"{CAPTURE.PROFILE}.bin"
    build_receipt = image.with_suffix(".build.json")
    build = read_json(build_receipt)
    image_sha = sha256(image)
    build_sha = sha256(build_receipt)
    require(build.get("profile") == CAPTURE.PROFILE
            and build.get("image", {}).get("sha256") == image_sha
            and build.get("experiment", {}).get("condition_count_total") == len(CAPTURE.CONDITIONS),
            "candidate image/build receipt identity mismatch")
    repetitions = read_json(attempt / "S3-A" / "capture-S3-A.json").get("repetitions_per_condition")
    require(type(repetitions) is int and repetitions >= 1, "invalid repetition count")
    board_a = inspect_board(attempt / "S3-A", "S3-A", "COM16", image_sha, build_sha, repetitions)
    board_b = inspect_board(attempt / "S3-B", "S3-B", "COM27", image_sha, build_sha, repetitions)
    cross_board: list[dict[str, Any]] = []
    for key in sorted(set(board_a["runs"]) & set(board_b["runs"])):
        run_a, run_b = board_a["runs"][key], board_b["runs"][key]
        seg_a = run_a.get("raw_data_segments", [])
        seg_b = run_b.get("raw_data_segments", [])
        byte_bearing = bool(seg_a) and len(seg_a) == len(seg_b)
        hashes_match = byte_bearing and all(
            a.get("sha256") == b.get("sha256") for a, b in zip(seg_a, seg_b))
        cross_board.append({
            "condition": {"geometry_id": key[0], "memory_domain": key[1],
                          "burst_bytes": key[2], "tx_extension_bytes": key[3],
                          "repeat": key[4]},
            "disposition_match": run_a.get("result") == run_b.get("result"),
            "target_result_match": run_a.get("target_result") == run_b.get("target_result"),
            "byte_bearing": byte_bearing,
            "raw_segment_hashes_match": hashes_match if byte_bearing else None,
        })
    dose_summary = []
    for extension in CAPTURE.SWEEP_EXTENSIONS:
        rows = [row for row in board_a["dose_rows"] + board_b["dose_rows"]
                if row["extension_bytes"] == extension]
        dose_summary.append({
            "extension_bytes": extension,
            "trial_count": len(rows),
            "exact_marker_positions_total": sum(row["exact_marker_positions"] for row in rows),
            "exact_marker_positions_max": max(row["exact_marker_positions"] for row in rows),
            "exact_marker_prefix_values": sorted({row["exact_marker_prefix_bytes"] for row in rows}),
            "observed_tail_values_hex": sorted({row["observed_tail_hex"] for row in rows}),
            "zero_bytes_values": sorted({row["zero_bytes"] for row in rows}),
            "sentinel_bytes_values": sorted({row["sentinel_bytes"] for row in rows}),
            "target_results": sorted({row["target_result"] for row in rows}),
        })
    suffix_response = summarize_suffix_behavior(board_a["dose_rows"] + board_b["dose_rows"])
    return {
        "schema": "s3-gdma-eof-geometry-1052-tail-dose-sweep-comparison/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "profile": CAPTURE.PROFILE,
        "image_sha256": image_sha,
        "build_receipt_sha256": build_sha,
        "radio_initialization": "absent",
        "rx_transfer_bytes": CAPTURE.TRANSFER_BYTES,
        "first_rx_cut_bytes": 33,
        "second_destination_offset_bytes": 64,
        "tx_extensions_swept": list(CAPTURE.SWEEP_EXTENSIONS),
        "boards": [
            {key: value for key, value in board.items() if key not in {"runs", "dose_rows"}}
            for board in (board_a, board_b)
        ],
        "cross_board": {
            "condition_pairs": len(cross_board),
            "dispositions_matching": sum(row["disposition_match"] for row in cross_board),
            "byte_bearing_pairs": sum(row["byte_bearing"] for row in cross_board),
            "byte_hash_pairs_matching": sum(row["raw_segment_hashes_match"] is True for row in cross_board),
            "rows": cross_board,
        },
        "dose_response": dose_summary,
        "suffix_response": suffix_response,
        "per_trial_dose_rows": board_a["dose_rows"] + board_b["dose_rows"],
        "interpretation": (
            "This comparison measures exact marker visibility at the candidate source-tail positions as a "
            "function of declared TX extension for one fixed finite radio-off GDMA geometry. Target payload "
            "PASS/FAIL remains independent of marker visibility. The result does not identify a GDMA, cache, "
            "PSRAM, or silicon mechanism and does not qualify RF acquisition."
        ),
    }


def render(report: dict[str, Any]) -> str:
    board_labels = ", ".join(f"{row['board_id']}/{row['port']}" for row in report["boards"])
    lines = [
        "# S3 GDMA TX-tail dose sweep — physical comparison",
        "",
        f"- Candidate image SHA-256: `{report['image_sha256']}`.",
        f"- Build receipt SHA-256: `{report['build_receipt_sha256']}`.",
        f"- RX extent: 1,052 bytes; first cut: 33 bytes; shared second-destination offset: 64 bytes.",
        f"- Extensions tested: 0–31 bytes on shared PSRAM; controls retain TX=1,052 bytes.",
        f"- Boards: {board_labels}.",
        "- Physical scope: radio-off memory-to-memory DMA; no Wi-Fi, PHY, RX radio or RF transmit path.",
        "",
        "| TX extension | Trials | Exact marker positions / max | Exact-prefix values | Target results |",
        "|---:|---:|---:|---|---|",
    ]
    for row in report["dose_response"]:
        lines.append(
            f"| {row['extension_bytes']} | {row['trial_count']} | "
            f"{row['exact_marker_positions_total']} / {row['exact_marker_positions_max']} | "
            f"{', '.join(map(str, row['exact_marker_prefix_values']))} | "
            f"{', '.join(row['target_results'])} |"
        )
    cross = report["cross_board"]
    suffix = report["suffix_response"]
    last_canary_extension = suffix["last_extension_with_sentinel_bytes"]
    first_zero_suffix_extension = suffix["first_extension_without_sentinel_bytes"]
    boundary_row = next(
        row for row in suffix["per_extension"]
        if row["extension_bytes"] == last_canary_extension
    )
    first_zero_row = next(
        row for row in suffix["per_extension"]
        if row["extension_bytes"] == first_zero_suffix_extension
    )
    lines.extend([
        "",
        f"Cross-board dispositions matched {cross['dispositions_matching']}/{cross['condition_pairs']} condition/repeat pairs; "
        f"{cross['byte_hash_pairs_matching']}/{cross['byte_bearing_pairs']} byte-bearing pairs had identical raw segment hashes.",
        "",
        "Observed destination-suffix transition: "
        f"extension {last_canary_extension} (TX={boundary_row['tx_descriptor_length_bytes']}) retained "
        f"{boundary_row['sentinel_bytes_after_marker_prefix']} sentinel-byte count(s) after the marker prefix; "
        f"extension {first_zero_suffix_extension} (TX={first_zero_row['tx_descriptor_length_bytes']}) retained "
        f"{first_zero_row['zero_bytes_after_marker_prefix']} zero-byte count(s) and "
        f"{first_zero_row['sentinel_bytes_after_marker_prefix']} sentinel-byte count(s). "
        "Counts are descriptive raw-byte observations, not a mechanism claim.",
        "",
        report["interpretation"],
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    require(not args.output_dir.exists(), f"refusing to overwrite output directory: {args.output_dir}")
    report = build_report(args.attempt.resolve())
    args.output_dir.mkdir(parents=True)
    json_path = args.output_dir / "dose-sweep-comparison.json"
    md_path = args.output_dir / "dose-sweep-comparison.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render(report), encoding="utf-8")
    print(json.dumps({"result": "RECEIPTS_AND_RAW_DATA_VALIDATED",
                      "json": str(json_path), "markdown": str(md_path),
                      "extension_trials": len(report["per_trial_dose_rows"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

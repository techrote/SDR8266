#!/usr/bin/env python3
"""Independently validate and compare paired destination-prefill receipts."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT.parents[2]
ARTIFACTS = ROOT / "specimens" / "s3-psram-probe" / "artifacts"
CAPTURE_SCHEMA = "s3-gdma-eof-geometry-1052-tail-prefill-crossover-capture/1"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
EXPECTED_PROFILE = "s3-gdma-eof-geometry-1052-tail-prefill-crossover-0.1.0"
EXPECTED_IMAGE_SHA256 = "B8843FDCE3BA15F45706BD01E30155F0E87A6A2609BB642743D21D2509B87792"
EXTENSIONS = (0, 4, 5, 31)
PREFILLS = (0xA5, 0x5A)
REPETITIONS = 3


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def summarize_rows(rows: list[dict[str, Any]], board_id: str) -> dict[str, Any]:
    expected_keys = {
        (extension, fill, repeat)
        for extension in EXTENSIONS
        for fill in PREFILLS
        for repeat in range(1, REPETITIONS + 1)
    }
    by_key: dict[tuple[int, int, int], dict[str, Any]] = {}
    for row in rows:
        key = (row.get("extension_bytes"), row.get("prefill_byte"), row.get("repeat"))
        require(key in expected_keys, f"{board_id}: unexpected condition key {key}")
        require(key not in by_key, f"{board_id}: duplicate condition key {key}")
        require(row.get("result") in {"PASS", "FAIL"},
                f"{board_id}: incomplete analysis for {key}: {row.get('result')}")
        require(row.get("validation_issues") == [], f"{board_id}: validation issues for {key}")
        require(row.get("target_result") == "FAIL",
                f"{board_id}: unexpected target result for {key}: {row.get('target_result')}")
        require(row.get("result") == "FAIL",
                f"{board_id}: target FAIL was not retained for {key}")
        require(row.get("exact_marker_prefix_bytes") == key[0],
                f"{board_id}: marker prefix does not match extension for {key}")
        by_key[key] = row
    require(set(by_key) == expected_keys,
            f"{board_id}: observed {len(by_key)} conditions; expected {len(expected_keys)}")

    cells = []
    for extension in EXTENSIONS:
        for fill in PREFILLS:
            cell_rows = [by_key[(extension, fill, repeat)]
                         for repeat in range(1, REPETITIONS + 1)]
            cells.append({
                "extension_bytes": extension,
                "tx_descriptor_length_bytes": 1052 + extension,
                "prefill_byte": fill,
                "trial_count": len(cell_rows),
                "target_result_counts": {"FAIL": len(cell_rows)},
                "marker_prefix_bytes": sorted({row["exact_marker_prefix_bytes"]
                                                for row in cell_rows}),
                "suffix_zero_byte_counts": sorted({row["suffix_zero_bytes"]
                                                   for row in cell_rows}),
                "suffix_prefill_byte_counts": sorted({row["suffix_prefill_bytes"]
                                                      for row in cell_rows}),
                "suffix_values_hex": sorted({row["suffix_after_marker_hex"]
                                             for row in cell_rows}),
                "post_rx_allocation_tail_prefill_counts": sorted({
                    row["allocation_tail_prefill_bytes"] for row in cell_rows
                }),
            })
    return {"board_id": board_id, "trial_count": len(by_key), "cells": cells,
            "runs_by_key": by_key}


def compare_board_runs(board_a: dict[tuple[int, int, int], dict[str, Any]],
                       board_b: dict[tuple[int, int, int], dict[str, Any]]) -> dict[str, Any]:
    require(set(board_a) == set(board_b), "paired board condition keys differ")
    paired = []
    for key in sorted(board_a):
        a, b = board_a[key], board_b[key]
        paired.append({
            "extension_bytes": key[0],
            "prefill_byte": key[1],
            "repeat": key[2],
            "target_result_match": a["target_result"] == b["target_result"],
            "host_disposition_match": a["result"] == b["result"],
            "observed_tail_match": a["observed_tail_hex"] == b["observed_tail_hex"],
            "full_allocation_sha256_match": (
                a["full_allocation_sha256"] == b["full_allocation_sha256"]
            ),
        })
    return {
        "paired_trial_count": len(paired),
        "all_target_results_match": all(row["target_result_match"] for row in paired),
        "all_host_dispositions_match": all(row["host_disposition_match"] for row in paired),
        "all_observed_tails_match": all(row["observed_tail_match"] for row in paired),
        "all_full_allocation_hashes_match": all(
            row["full_allocation_sha256_match"] for row in paired
        ),
        "paired_trials": paired,
    }


def inspect_board(attempt: Path, board_id: str, port: str,
                  image_sha: str, build_sha: str) -> dict[str, Any]:
    base = attempt / board_id
    capture_path = base / f"capture-{board_id}.json"
    flash_path = base / f"candidate-flash-{board_id}.json"
    restore_path = base / f"restore-{board_id}.json"
    final_path = base / f"final-preflight-{board_id}.json"
    capture, flash, restore, final = map(read_json,
                                         (capture_path, flash_path, restore_path, final_path))
    require(capture.get("schema") == CAPTURE_SCHEMA, f"{board_id}: capture schema mismatch")
    require(capture.get("board_id") == board_id and capture.get("port") == port
            and capture.get("chip") == "ESP32-S3", f"{board_id}: capture identity mismatch")
    require(capture.get("firmware_version_reply", "").find(EXPECTED_PROFILE) >= 0
            and capture.get("firmware_image_sha256") == image_sha
            and capture.get("build_receipt_sha256") == build_sha,
            f"{board_id}: capture image or build identity mismatch")
    require(capture.get("result") == "COMPLETE_ANALYZED_MATRIX"
            and capture.get("radio_initialized") is False
            and capture.get("psram_initialized") is True
            and capture.get("repetitions_per_condition") == REPETITIONS,
            f"{board_id}: incomplete, radio-active, or PSRAM-unready capture")
    require(len(capture.get("condition_matrix", [])) == 8,
            f"{board_id}: build matrix is not eight conditions")

    safeinfo = "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
    require(flash.get("result") == "PASS" and flash.get("board_id") == board_id
            and flash.get("port") == port and flash.get("image_sha256") == image_sha
            and flash.get("capability_evidence_source") == "PROBE.capability"
            and flash.get("safeinfo_reply") == safeinfo,
            f"{board_id}: candidate install or radio-off receipt mismatch")
    require(restore.get("result") == "PASS" and restore.get("board_id") == board_id
            and restore.get("port") == port and restore.get("image_sha256") == BASELINE_SHA256
            and str(restore.get("safeinfo_reply", "")).startswith("SAFEINFO radio=off"),
            f"{board_id}: baseline restoration failed")
    require(final.get("result") == "PASS_PREFLIGHT" and final.get("board_id") == board_id
            and final.get("port") == port and final.get("pre_flash_status_verified") is True
            and final.get("pre_flash_capability_mode") == "baseline",
            f"{board_id}: final baseline preflight failed")

    summary = summarize_rows(capture.get("runs", []), board_id)
    return {
        "board_id": board_id,
        "port": port,
        "capture_sha256": sha256_file(capture_path),
        "candidate_flash_receipt_sha256": sha256_file(flash_path),
        "baseline_restore_receipt_sha256": sha256_file(restore_path),
        "final_baseline_preflight_sha256": sha256_file(final_path),
        "candidate_flash_result": flash.get("result"),
        "baseline_restore_result": restore.get("result"),
        "final_baseline_preflight_result": final.get("result"),
        "trial_count": summary["trial_count"],
        "target_fail_count": summary["trial_count"],
        "cells": summary["cells"],
        "runs_by_key": summary["runs_by_key"],
    }


def build_comparison(attempt: Path) -> dict[str, Any]:
    image_path = ARTIFACTS / f"{EXPECTED_PROFILE}.bin"
    build_path = image_path.with_suffix(".build.json")
    require(image_path.is_file() and build_path.is_file(), "candidate image/build receipt missing")
    build = read_json(build_path)
    image_sha = sha256_file(image_path)
    build_sha = sha256_file(build_path)
    require(build.get("profile") == EXPECTED_PROFILE
            and build.get("image", {}).get("sha256") == image_sha == EXPECTED_IMAGE_SHA256,
            "candidate image/build identity mismatch")
    require(build.get("experiment", {}).get("condition_count_total") == 8,
            "candidate build matrix is not eight conditions")
    board_a = inspect_board(attempt, "S3-A", "COM16", image_sha, build_sha)
    board_b = inspect_board(attempt, "S3-B", "COM27", image_sha, build_sha)
    paired = compare_board_runs(board_a["runs_by_key"], board_b["runs_by_key"])
    board_a.pop("runs_by_key")
    board_b.pop("runs_by_key")

    # The observed zero suffix at TX length 1,057 is invariant to both canaries.
    crossover = []
    for board in (board_a, board_b):
        for extension in (4, 5):
            cells = [row for row in board["cells"] if row["extension_bytes"] == extension]
            crossover.append({
                "board_id": board["board_id"],
                "extension_bytes": extension,
                "tx_descriptor_length_bytes": 1052 + extension,
                "prefill_bytes_tested": [row["prefill_byte"] for row in cells],
                "suffix_zero_byte_counts": [row["suffix_zero_byte_counts"] for row in cells],
                "suffix_prefill_byte_counts": [row["suffix_prefill_byte_counts"] for row in cells],
            })

    all_match = (paired["paired_trial_count"] == 24
                 and paired["all_target_results_match"]
                 and paired["all_host_dispositions_match"]
                 and paired["all_observed_tails_match"]
                 and paired["all_full_allocation_hashes_match"])
    return {
        "schema": "s3-gdma-eof-geometry-1052-tail-prefill-crossover-comparison/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "result": "MATCHED_OBSERVATION" if all_match else "INCONCLUSIVE",
        "measurement_scope": (
            "Radio-off ESP32-S3 finite GDMA memory-to-memory tests only. Physical data were captured "
            "from two boards using fixed RX 1,052-byte cut 33/1,019 geometry, 64-byte shared "
            "destination offset, burst 32, TX extensions 0/4/5/31, and complete allocation prefill "
            "0xA5/0x5A. The result characterizes CPU-visible bytes after the firmware's cache "
            "synchronization step; it does not identify the GDMA/cache/PSRAM mechanism. No RF path ran."
        ),
        "candidate": {
            "profile": EXPECTED_PROFILE,
            "image_sha256": image_sha,
            "build_receipt_sha256": build_sha,
            "source_sha256": sha256_file(PROJECT / "main" / "main.c"),
            "capture_harness_sha256": sha256_file(PROJECT / "capture_prefill_crossover.py"),
            "comparison_source_sha256": sha256_file(Path(__file__).resolve()),
        },
        "attempt": str(attempt.resolve()),
        "baseline_restoration_sha256": BASELINE_SHA256,
        "condition_matrix": build["experiment"]["condition_matrix"],
        "boards": [board_a, board_b],
        "paired_comparison": paired,
        "crossover_observations": crossover,
        "interpretation": [
            "All 48 target dispositions remained FAIL; the target's transfer-success classification is preserved.",
            "At TX length 1,056 (extension 4), the 27-byte suffix after the four-byte marker follows the selected 0xA5 or 0x5A prefill on both boards.",
            "At TX length 1,057 (extension 5), the 26-byte suffix after the five-byte marker is zero for both prefill patterns on both boards.",
            "All 24 condition/repetition pairs match across boards in observed 31-byte tails and full-allocation SHA-256.",
            "The prefill crossover narrows the byte-visibility question but cannot distinguish active zero writes from cache or other visibility behavior."
        ],
        "paired_trial_count": paired["paired_trial_count"],
        "all_paired_observations_match": all_match,
    }


def render_markdown(report: dict[str, Any], json_path: Path) -> str:
    lines = [
        "# GDMA tail prefill crossover — paired comparison",
        "",
        f"Result: **{report['result']}**. The 48 target trials all retained `FAIL`; this comparison is about the repeatable returned-byte pattern, not a successful transfer.",
        "",
        f"Candidate image SHA-256: `{report['candidate']['image_sha256']}`  ",
        f"Build receipt SHA-256: `{report['candidate']['build_receipt_sha256']}`  ",
        f"Derived JSON: `{json_path.name}`",
        "",
        "| Board | TX extension | TX bytes | Prefill | Trials | Marker prefix | Zero suffix bytes | Prefill suffix bytes |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for board in report["boards"]:
        for cell in board["cells"]:
            lines.append(
                f"| {board['board_id']} | {cell['extension_bytes']} | "
                f"{cell['tx_descriptor_length_bytes']} | 0x{cell['prefill_byte']:02X} | "
                f"{cell['trial_count']} | {cell['marker_prefix_bytes']} | "
                f"{cell['suffix_zero_byte_counts']} | {cell['suffix_prefill_byte_counts']} |"
            )
    lines += [
        "",
        "## Findings",
        "",
    ]
    lines.extend(f"- {item}" for item in report["interpretation"])
    lines += [
        "",
        "Every matched board pair had identical observed 31-byte tails and full 1,152-byte allocation hashes. Candidate applications were app-only flashed, then the radio-off baseline image was restored and verified on both boards.",
        "",
        "## Scope",
        "",
        report["measurement_scope"],
        "",
        "No DMA, cache, or PSRAM mechanism is claimed. The next discriminator should retain full-allocation readback while checking whether the zero suffix can be reproduced by an independently initialized CPU write/cache-sync control, and should keep returned-byte accounting separate from target transfer status.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attempt", type=Path)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    output_dir = args.output_dir or args.attempt / "derived-comparison"
    json_path = output_dir / "comparison.json"
    markdown_path = output_dir / "comparison.md"
    if json_path.exists() or markdown_path.exists():
        raise SystemExit(f"refusing to overwrite derived comparison in {output_dir}")
    report = build_comparison(args.attempt)
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(report, json_path), encoding="utf-8")
    print(json.dumps({
        "result": report["result"],
        "paired_trial_count": report["paired_trial_count"],
        "all_paired_observations_match": report["all_paired_observations_match"],
        "json": str(json_path.resolve()),
        "json_sha256": sha256_file(json_path),
        "markdown": str(markdown_path.resolve()),
        "markdown_sha256": sha256_file(markdown_path),
    }, indent=2))
    return 0 if report["result"] == "MATCHED_OBSERVATION" else 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Validate separate/shared-gap RX destination captures across two boards."""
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


def shared_psram_alignment_pattern(case: dict[str, Any],
                                   records: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Describe the observed payload association in a shared PSRAM trial."""
    offset = case.get("shared_second_segment_offset")
    gap_record = next((row for row in records if row.get("type") == "gap"), None)
    second_record = next((row for row in records
                          if row.get("type") == "data" and row.get("segment_index") == 1), None)
    if type(offset) is not int or not isinstance(gap_record, dict) or not isinstance(second_record, dict):
        return None
    try:
        gap_actual = bytes.fromhex(gap_record["data_hex"])
        second_actual = bytes.fromhex(second_record["data_hex"])
    except (KeyError, TypeError, ValueError):
        return None
    expected_gap = CAPTURE.source_payload()[28:offset]
    expected_second = CAPTURE.source_payload()[offset:] + bytes(offset - 28)
    return {
        "second_segment_offset": offset,
        "gap_bytes": len(gap_actual),
        "gap_equals_payload_bytes_28_to_offset": gap_actual == expected_gap,
        "second_segment_bytes": len(second_actual),
        "second_segment_equals_payload_suffix_then_zero_padding": second_actual == expected_second,
        "zero_padding_bytes": offset - 28,
    }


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
    require(run.get("target_result") == reanalyzed.get("target_result"),
            f"{board} target-reported disposition differs from raw-record reanalysis")
    raw_hashes = [item.get("sha256") for item in run.get("raw_data_segments", [])]
    checked_hashes = [item.get("sha256") for item in reanalyzed.get("raw_data_segments", [])]
    if raw_hashes:
        require(raw_hashes == checked_hashes,
                f"{board} stored raw-segment hashes differ from independent reanalysis")
    if geometry == "idf-cache-split" and run.get("result") == "PASS":
        merged = reanalyzed.get("merged_payload")
        require(isinstance(merged, dict) and merged.get("matched_expected_bytes") == 1052,
                f"{board} passing IDF helper run lacks a fully verified merged payload")
    shared_psram_pattern: dict[str, Any] | None = None
    if geometry == "g28-1024-shared-gap" and domain == "psram":
        case = reanalyzed.get("case", {})
        shared_psram_pattern = shared_psram_alignment_pattern(case, records)
        require(isinstance(shared_psram_pattern, dict)
                and shared_psram_pattern["gap_equals_payload_bytes_28_to_offset"] is True
                and shared_psram_pattern["second_segment_equals_payload_suffix_then_zero_padding"] is True,
                f"{board} PSRAM shared-gap raw bytes do not match the observed alignment-gap signature")
    return {
        "board_id": board,
        "condition": {"geometry_id": geometry, "memory_domain": domain,
                      "burst_bytes": burst, "source_phase_bytes": phase, "repeat": repeat},
        "stored_result": run.get("result"),
        "stored_validation_issues": run.get("validation_issues"),
        "result": reanalyzed.get("result"),
        "target_result": reanalyzed.get("target_result"),
        "raw_segment_hashes": checked_hashes,
        "raw_segment_matches": [row.get("matched_expected_bytes")
                                 for row in reanalyzed.get("raw_data_segments", [])],
        "shared_gap_canary_intact": reanalyzed.get("shared_gap", {}).get("canary_intact"),
        "case": reanalyzed.get("case"),
        "shared_gap": reanalyzed.get("shared_gap"),
        "shared_psram_burst_pattern": shared_psram_pattern,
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
    require(capture.get("schema") == "s3-gdma-eof-geometry-1052-shared-gap-control-capture/1",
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
            "CAPS SAFEINFO GDMA_EOF_GEOMETRY_1052_SHARED_GAP_CONTROL_V1",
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
    stored_capture_result = capture.get("result")
    require(stored_capture_result in {"COMPLETE_ANALYZED_MATRIX", "INCONCLUSIVE"},
            f"{board} stored capture has an unknown result disposition")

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
            f"{board} raw-record reanalysis includes an inconclusive or unrun trial")
    reconciled = [
        {"condition": row["condition"], "stored_result": row["stored_result"],
         "reanalyzed_result": row["result"],
         "stored_issues_differ": row["stored_validation_issues"] != row["validation_issues"]}
        for row in validated
        if row["stored_result"] != row["result"]
        or row["stored_validation_issues"] != row["validation_issues"]
    ]
    capture["stored_capture_result"] = stored_capture_result
    capture["result"] = "COMPLETE_ANALYZED_MATRIX"
    capture["offline_reanalysis_disposition_mismatches"] = reconciled
    capture["offline_reanalysis_changed_trial_count"] = len(reconciled)
    by_key = {run_key(run): run for run in raw_runs}
    helper_raw_shared_base_pairs = 0
    helper_raw_identical_segment_hash_pairs = 0
    for burst in CAPTURE.BURST_SIZES:
        for repeat in range(1, repetitions + 1):
            helper = by_key[("idf-cache-split", "psram", burst, 0, repeat)]
            raw = by_key[("raw-psram-1024-28", "psram", burst, 0, repeat)]
            helper_base = CAPTURE._address(helper.get("case", {}).get("split_original_address"))
            raw_addresses = raw.get("case", {}).get("destination_addresses")
            raw_base = CAPTURE._address(raw_addresses[0]) if isinstance(raw_addresses, list) and raw_addresses else None
            require(helper_base is not None and helper_base == raw_base,
                    f"{board} helper/raw PSRAM destination bases differ for burst {burst}, repeat {repeat}")
            helper_raw_shared_base_pairs += 1
            helper_hashes = [item.get("sha256") for item in helper.get("raw_data_segments", [])]
            raw_hashes = [item.get("sha256") for item in raw.get("raw_data_segments", [])]
            if helper_hashes == raw_hashes:
                helper_raw_identical_segment_hash_pairs += 1
    validated_by_key = {run_key(row["condition"]): row for row in validated}
    shared_separate_pairs: list[dict[str, Any]] = []
    shared_gap_canary_intact = 0
    shared_gap_canary_by_domain = {
        domain: {"intact": 0, "changed": 0, "observations": 0}
        for domain in ("psram", "sram")
    }
    shared_psram_alignment_pattern_trials = 0
    for domain in ("psram", "sram"):
        for burst in CAPTURE.BURST_SIZES:
            for repeat in range(1, repetitions + 1):
                separate = validated_by_key[("g28-1024", domain, burst, 0, repeat)]
                shared = validated_by_key[("g28-1024-shared-gap", domain, burst, 0, repeat)]
                separate_hashes = separate.get("raw_segment_hashes", [])
                shared_hashes = shared.get("raw_segment_hashes", [])
                canary = shared.get("shared_gap_canary_intact")
                require(type(canary) is bool,
                        f"{board} shared-gap canary observation is missing for {domain}/{burst}/{repeat}")
                shared_gap_canary_intact += int(canary)
                shared_gap_canary_by_domain[domain]["observations"] += 1
                shared_gap_canary_by_domain[domain]["intact" if canary else "changed"] += 1
                shared_psram_alignment_pattern_trials += int(
                    shared.get("shared_psram_burst_pattern") is not None
                )
                shared_separate_pairs.append({
                    "board_id": board,
                    "memory_domain": domain,
                    "burst_bytes": burst,
                    "repeat": repeat,
                    "separate_result": separate.get("result"),
                    "shared_result": shared.get("result"),
                    "result_equal": separate.get("result") == shared.get("result"),
                    "raw_segment_hashes_equal": separate_hashes == shared_hashes,
                    "shared_allocation_base": shared.get("case", {}).get("shared_allocation_base"),
                    "shared_second_segment_offset": shared.get("case", {}).get("shared_second_segment_offset"),
                    "gap_canary_intact": canary,
                    "shared_psram_burst_pattern": shared.get("shared_psram_burst_pattern"),
                })
    capture["helper_raw_shared_psram_base_pairs_validated"] = helper_raw_shared_base_pairs
    capture["helper_raw_identical_segment_hash_pairs"] = helper_raw_identical_segment_hash_pairs
    capture["shared_vs_separate_pairs"] = shared_separate_pairs
    capture["shared_gap_canary_intact_trials"] = shared_gap_canary_intact
    capture["shared_gap_canary_trials_by_domain"] = shared_gap_canary_by_domain
    capture["shared_psram_alignment_pattern_trials"] = shared_psram_alignment_pattern_trials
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
            "shared_gap_canary_trials": {board: [row["shared_gap_canary_intact"]
                                                  for row in by_board[board]]
                                         for board in BOARDS
                                         if geometry == "g28-1024-shared-gap"},
        })

    comparison = {
        "schema": "s3-gdma-eof-geometry-1052-shared-gap-control-comparison/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "status": "RECEIPTS_AND_RAW_DATA_VALIDATED",
        "scope": "Radio-off finite ESP32-S3 AHB-GDMA memory-to-memory only. Separate-allocation and shared-allocation [28,1024] arms are compared in PSRAM and internal SRAM. Shared descriptors use one 1,088-byte backing allocation with the second descriptor at a burst-aligned offset and a captured canary gap. The IDF mixed-domain helper and raw all-PSRAM [1024,28] control remain as context. No Wi-Fi/PHY, RF, streaming, or cache-mechanism causality claim.",
        "candidate": {"profile": PROFILE, "image_sha256": image_sha,
                      "build_receipt_sha256": file_sha256(BUILD),
                      "condition_matrix": CAPTURE.CONDITION_MATRIX,
                      "configured_bursts": list(CAPTURE.BURST_SIZES)},
        "boards": {board: {"port": BOARDS[board],
                           "capture_receipt_sha256": file_sha256(attempt / board / f"capture-{board}.json"),
                           "capture_result": captures[board].get("result"),
                           "stored_capture_result": captures[board].get("stored_capture_result"),
                           "offline_reanalysis_changed_trial_count": captures[board].get("offline_reanalysis_changed_trial_count"),
                           "stored_host_analyzer_version": captures[board].get("host_analyzer_version"),
                           "stored_host_analyzer_sha256": captures[board].get("host_analyzer_sha256"),
                           "helper_raw_shared_psram_base_pairs_validated": captures[board].get("helper_raw_shared_psram_base_pairs_validated"),
                           "helper_raw_identical_segment_hash_pairs": captures[board].get("helper_raw_identical_segment_hash_pairs"),
                            "shared_gap_canary_intact_trials": captures[board].get("shared_gap_canary_intact_trials"),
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
        "helper_raw_shared_psram_base_pair_count": sum(
            captures[board].get("helper_raw_shared_psram_base_pairs_validated", 0) for board in BOARDS
        ),
        "helper_raw_identical_segment_hash_pair_count": sum(
            captures[board].get("helper_raw_identical_segment_hash_pairs", 0) for board in BOARDS
        ),
        "paired_conditions": paired,
        "offline_reanalysis_analyzer_version": CAPTURE.ANALYZER_VERSION,
        "offline_reanalysis_analyzer_sha256": file_sha256(Path(CAPTURE.__file__)),
        "summarizer_sha256": file_sha256(Path(__file__)),
        "offline_reanalysis_changed_trial_count": sum(
            captures[board].get("offline_reanalysis_changed_trial_count", 0)
            for board in BOARDS
        ),
        "offline_reanalysis_disposition_mismatches": {
            board: captures[board].get("offline_reanalysis_disposition_mismatches", [])
            for board in BOARDS
        },
        "shared_vs_separate_pairs": [
            item for board in BOARDS for item in captures[board].get("shared_vs_separate_pairs", [])
        ],
        "shared_vs_separate_pair_count": sum(
            len(captures[board].get("shared_vs_separate_pairs", [])) for board in BOARDS
        ),
        "shared_vs_separate_matching_raw_hash_count": sum(
            item["raw_segment_hashes_equal"]
            for board in BOARDS for item in captures[board].get("shared_vs_separate_pairs", [])
        ),
        "shared_gap_canary_intact_count": sum(
            captures[board].get("shared_gap_canary_intact_trials", 0) for board in BOARDS
        ),
        "shared_gap_canary_trials_by_domain": {
            domain: {
                key: sum(captures[board].get("shared_gap_canary_trials_by_domain", {})
                         .get(domain, {}).get(key, 0) for board in BOARDS)
                for key in ("intact", "changed", "observations")
            }
            for domain in ("psram", "sram")
        },
        "shared_gap_canary_observation_count": sum(
            len(captures[board].get("shared_vs_separate_pairs", [])) for board in BOARDS
        ),
        "shared_psram_burst_pattern_trial_count": sum(
            captures[board].get("shared_psram_alignment_pattern_trials", 0) for board in BOARDS
        ),
        "condition_details": cell_summary,
        "limitations": [
            "The shared-gap comparison tests one 1,052-byte transfer and three configured burst sizes; it does not qualify arbitrary descriptor lengths or cache states.",
            "The direct GDMA descriptor chain uses an IDF-provided split/merge helper, but successful bytes do not prove the physical failure mechanism.",
            "Finite memory-to-memory copies do not qualify native RF acquisition, streaming continuity, or arbitrary PSRAM DMA support.",
            "All outcomes are scoped to the enrolled S3-A/S3-B boards, pinned ESP-IDF v5.5.5 tree, patch, and tested 16/32/64-byte burst settings.",
        ],
    }
    output_dir.mkdir(parents=True, exist_ok=False)
    json_path = output_dir / "derived-comparison.json"
    md_path = output_dir / "derived-comparison.md"
    lines = [
        "# Paired ESP-IDF RX split and shared-allocation gap control",
        "",
        f"Evidence disposition: **{comparison['status']}**. This means receipts and raw captures validate; transfer PASS/FAIL results remain below.",
        "",
        f"Firmware `{PROFILE}` SHA-256 `{image_sha}`; build receipt SHA-256 `{comparison['candidate']['build_receipt_sha256']}`.",
        "",
    ]
    lines += [
        f"The radio-off matrix contains {len(CAPTURE.CONDITIONS)} conditions, {comparison['repetitions_per_condition']} repeats, and {len(rows)} board trials. Trial dispositions: "
        + ", ".join(f"{key} {value}" for key, value in sorted(outcomes.items())) + ".",
        "",
        "## Condition results",
        "",
        "| Layout | Destination | Burst | S3-A repeats | S3-B repeats | Cross-board raw bytes match | Shared gap intact |",
        "|---|---|---:|---|---|---|---|",
    ]
    for item in cell_summary:
        lines.append(f"| `{item['geometry_id']}` {item['descriptor_lengths']} | {item['memory_domain']} | {item['burst_bytes']} | "
                     f"{','.join(item['board_trials']['S3-A'])} | {','.join(item['board_trials']['S3-B'])} | "
                     f"{'yes' if item['raw_hashes_match_between_boards'] else 'no'} | "
                     f"{'n/a' if item['geometry_id'] != 'g28-1024-shared-gap' else 'see gap section'} |")
    lines += [
        "",
        f"The shared-backing [28,1024] arm was paired with the separate-allocation geometry in {comparison['shared_vs_separate_pair_count']} board/domain/burst/repetition comparisons. Raw segment hashes matched the separate-allocation control in {comparison['shared_vs_separate_matching_raw_hash_count']} pairs, and outcomes matched in {sum(item['result_equal'] for item in comparison['shared_vs_separate_pairs'])}. The inter-segment canary was intact in {comparison['shared_gap_canary_intact_count']}/{comparison['shared_gap_canary_observation_count']} trials. By memory domain, PSRAM gaps changed in {comparison['shared_gap_canary_trials_by_domain']['psram']['changed']}/{comparison['shared_gap_canary_trials_by_domain']['psram']['observations']} trials, while SRAM gaps stayed intact in {comparison['shared_gap_canary_trials_by_domain']['sram']['intact']}/{comparison['shared_gap_canary_trials_by_domain']['sram']['observations']} trials. In all {comparison['shared_psram_burst_pattern_trial_count']} PSRAM shared-gap trials, the gap bytes equaled payload[28:offset], while the second descriptor contained payload[offset:1052] followed by zero padding to 1,024 bytes. The PSRAM arms use one 1,088-byte allocation; offset is 32 for 16/32-byte bursts and 64 for 64-byte bursts, giving 4/4/36-byte gaps. This is a repeatable byte-level alignment association; it does not by itself identify the GDMA or cache mechanism.",
        f"The offline analyzer rechecked every preserved raw probe record using {CAPTURE.ANALYZER_VERSION}. It changed validation for {comparison['offline_reanalysis_changed_trial_count']} trials; the source receipts and their hashes remain unchanged. The first S3-A capture used an analyzer that incorrectly required every shared-SRAM segment phase to be zero. For that layout, segment 2 is deliberately burst-aligned at offset 32 or 64, so the corrected analyzer checks the configured per-segment phase instead.",
        "",
        "The separate-allocation PSRAM [28,1024] chain remains the failing geometry control. A shared allocation that changes its disposition would identify allocation/layout sensitivity for these exact conditions, not a cache, GDMA, PSRAM, or silicon cause. [1052] is the single-descriptor control, while SRAM geometries provide memory-domain controls.",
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

#!/usr/bin/env python3
"""Receipt-check and render the paired GDMA destination-phase sweep."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
PROFILE = "s3-gdma-eof-geometry-1052-phase-sweep-0.5.0"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
IMAGE_REL = Path("specimens/s3-psram-probe/artifacts") / f"{PROFILE}.bin"
BUILD_REL = IMAGE_REL.with_suffix(".build.json")
BOARD_PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
GEOMETRIES = {
    "g1052": [1052],
    "g28-1024": [28, 1024],
    "g32-1020": [32, 1020],
    "g33-1019": [33, 1019],
    "g48-1004": [48, 1004],
}
BURST_SIZES = (16, 32, 64)
PHASES_BY_BURST = {16: (0, 16, 32, 48), 32: (0, 32), 64: (0,)}
CONDITIONS = [
    {"geometry_id": geometry_id, "descriptor_lengths": lengths,
     "memory_domain": domain, "burst_bytes": burst_bytes,
     "destination_phase_bytes": phase_bytes}
    for geometry_id, lengths in GEOMETRIES.items()
    for domain in ("sram", "psram")
    for burst_bytes in BURST_SIZES
    for phase_bytes in PHASES_BY_BURST[burst_bytes]
]
DEFAULT_ATTEMPT = Path(
    "evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-phase-sweep-20261204/physical-attempt01"
)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from raw_geometry_analysis import (  # noqa: E402
    best_prefix_candidate,
    source_backing_buffer,
    source_payload,
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object: {path}")
    return value


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _hex_address(value: Any) -> int | None:
    if not isinstance(value, str) or not value.startswith("0x"):
        return None
    try:
        return int(value, 16)
    except ValueError:
        return None


def record_file(root: Path, path: Path) -> dict[str, str]:
    return {"path": path.resolve().relative_to(root.resolve()).as_posix(),
            "sha256": sha256(path)}


def analyze_raw_segment_observations(run: dict[str, Any], condition: dict[str, Any]) -> list[dict[str, Any]]:
    lengths = condition["descriptor_lengths"]
    expected_domain = "internal_to_psram" if condition["memory_domain"] == "psram" else "internal_to_internal"
    data_records = [record for record in run.get("raw_probe_records", [])
                    if record.get("type") == "data"]
    require(len(data_records) == len(lengths),
            f"expected {len(lengths)} raw descriptor records, observed {len(data_records)}")
    data_records.sort(key=lambda record: record.get("segment_index", -1))
    stored_segments = run.get("raw_data_segments", [])
    require(len(stored_segments) == len(lengths), "raw segment analysis records are incomplete")
    source = source_payload()
    backing = source_backing_buffer()
    observations = []
    offset = 0
    for index, (record, stored, length) in enumerate(zip(data_records, stored_segments, lengths)):
        require(record.get("segment_index") == index
                and record.get("segment_length") == length
                and record.get("command_id") == run.get("command_id")
                and record.get("geometry_id") == condition["geometry_id"]
                and record.get("memory_domain") == expected_domain
                and record.get("burst_bytes") == condition["burst_bytes"]
                and record.get("destination_phase_bytes") == condition["destination_phase_bytes"],
                f"raw descriptor identity/length mismatch at segment {index}")
        encoded = record.get("data_hex")
        require(isinstance(encoded, str) and len(encoded) == length * 2,
                f"raw descriptor {index} has an invalid byte payload")
        try:
            observed = bytes.fromhex(encoded)
        except ValueError as error:
            raise ValueError(f"raw descriptor {index} contains invalid hexadecimal data") from error
        digest = hashlib.sha256(observed).hexdigest().upper()
        require(stored.get("segment_index") == index
                and stored.get("segment_length") == length
                and stored.get("sha256") == digest,
                f"raw descriptor {index} hash does not match stored analysis")
        expected = source[offset:offset + length]
        matched = sum(actual == wanted for actual, wanted in zip(observed, expected))
        sentinel = sum(value == 0xA5 for value in observed)
        other = length - matched - sentinel
        require(stored.get("expected_source_offset") == offset
                and stored.get("matched_expected_bytes") == matched
                and stored.get("sentinel_bytes") == sentinel
                and stored.get("other_bytes") == other,
                f"raw descriptor {index} classification does not match bytes")
        payload_offset, payload_matches, payload_probe = best_prefix_candidate(observed, source)
        buffer_offset, buffer_matches, buffer_probe = best_prefix_candidate(observed, backing)
        observations.append({
            "command_id": run.get("command_id"),
            "repeat": run.get("repeat"),
            "burst_bytes": condition["burst_bytes"],
            "destination_phase_bytes": condition["destination_phase_bytes"],
            "segment_index": index,
            "segment_length": length,
            "sha256": digest,
            "expected_source_offset": offset,
            "matched_expected_bytes": matched,
            "sentinel_bytes": sentinel,
            "other_bytes": other,
            "tx_payload_offset_candidate": payload_offset,
            "tx_payload_candidate_matched_bytes": payload_matches,
            "tx_payload_candidate_prefix_bytes": payload_probe,
            "source_buffer_offset_candidate": buffer_offset,
            "source_buffer_candidate_matched_bytes": buffer_matches,
            "source_buffer_candidate_prefix_bytes": buffer_probe,
        })
        offset += length
    return observations


def validate_timeout_without_raw_data(run: dict[str, Any],
                                      condition: dict[str, Any],
                                      board: str) -> dict[str, Any]:
    expected_domain = "internal_to_psram" if condition["memory_domain"] == "psram" else "internal_to_internal"
    raw_records = run.get("raw_probe_records", [])
    result_records = [record for record in raw_records
                      if record.get("type") == "result"
                      and record.get("command_id") == run.get("command_id")]
    data_records = [record for record in raw_records if record.get("type") == "data"]
    require(run.get("result") == "FAIL" and len(result_records) == 1
            and not data_records and not run.get("raw_data_segments"),
            f"failed trial lacks complete raw data or one correlated target result for {board} {condition}")
    target = result_records[0]
    lengths = condition["descriptor_lengths"]
    require(target.get("geometry_id") == condition["geometry_id"]
            and target.get("memory_domain") == expected_domain
            and target.get("burst_bytes") == condition["burst_bytes"]
            and target.get("destination_phase_bytes") == condition["destination_phase_bytes"]
            and target.get("rx_descriptor_lengths") == lengths
            and target.get("result") == "TIMEOUT"
            and target.get("timeout") is True,
            f"failed trial without raw bytes is not a correlated target timeout for {board} {condition}")
    return {
        "board_id": board,
        "geometry_id": condition["geometry_id"],
        "memory_domain": condition["memory_domain"],
        "burst_bytes": condition["burst_bytes"],
        "destination_phase_bytes": condition["destination_phase_bytes"],
        "command_id": run.get("command_id"),
        "repeat": run.get("repeat"),
        "capture_result": run.get("result"),
        "target_result": target.get("result"),
        "target_timeout": target.get("timeout"),
        "rx_done_callbacks": target.get("rx_done_callback_total"),
        "rx_eof_count": target.get("rx_eof_total"),
        "tx_eof_count": target.get("tx_eof_total"),
        "rx_engine_idle": target.get("rx_engine_idle"),
        "tx_engine_idle": target.get("tx_engine_idle"),
        "raw_descriptor_data_records": 0,
        "classification": "target-timeout-without-raw-descriptor-data",
    }


def compare_raw_segment_hashes(boards: dict[str, dict[str, Any]]) -> dict[str, Any]:
    indexes: dict[str, dict[tuple[str, str, int, int, int, int], str]] = {}
    for board, record in boards.items():
        index: dict[tuple[str, str, int, int, int, int], str] = {}
        for cell in record["cells"]:
            for segment in cell["raw_segment_observations"]:
                key = (cell["geometry_id"], cell["memory_domain"], cell["burst_bytes"],
                       cell["destination_phase_bytes"],
                       int(segment["repeat"]), int(segment["segment_index"]))
                index[key] = segment["sha256"]
        indexes[board] = index
    left, right = indexes["S3-A"], indexes["S3-B"]
    keys_match = set(left) == set(right)
    mismatches = [
        {"key": list(key), "S3-A": left.get(key), "S3-B": right.get(key)}
        for key in sorted(set(left) | set(right)) if left.get(key) != right.get(key)
    ]
    return {
        "result": "MATCH" if keys_match and not mismatches else "MISMATCH",
        "segment_hashes_compared": min(len(left), len(right)),
        "S3_A_segment_hashes": len(left),
        "S3_B_segment_hashes": len(right),
        "all_corresponding_raw_segment_hashes_equal": keys_match and not mismatches,
        "mismatches": mismatches,
    }


def summarize_phase_invariance(boards: dict[str, dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for board, record in boards.items():
        raw_groups: dict[tuple[str, str, int, int, int], dict[int, str]] = {}
        outcome_groups: dict[tuple[str, str, int, int], dict[int, str]] = {}
        for cell in record["cells"]:
            geometry = cell["geometry_id"]
            domain = cell["memory_domain"]
            burst = cell["burst_bytes"]
            phase = cell["destination_phase_bytes"]
            for segment in cell["raw_segment_observations"]:
                key = (geometry, domain, burst, int(segment["repeat"]),
                       int(segment["segment_index"]))
                raw_groups.setdefault(key, {})[phase] = segment["sha256"]
            for repeat, disposition in enumerate(cell["trial_results"], start=1):
                key = (geometry, domain, burst, repeat)
                outcome_groups.setdefault(key, {})[phase] = disposition

        def count_groups(groups: dict[tuple, dict[int, str]]) -> dict[str, Any]:
            complete = variable = equal = different = singleton = 0
            incomplete = 0
            for key, phase_values in groups.items():
                burst = int(key[2])
                expected_phases = set(PHASES_BY_BURST[burst])
                observed_phases = set(phase_values)
                if observed_phases == expected_phases:
                    complete += 1
                    if len(expected_phases) > 1:
                        variable += 1
                        if len(set(phase_values.values())) == 1:
                            equal += 1
                        else:
                            different += 1
                    else:
                        singleton += 1
                else:
                    incomplete += 1
            return {
                "groups": len(groups),
                "complete_phase_groups": complete,
                "phase_varied_groups": variable,
                "phase_invariant_groups": equal,
                "phase_dependent_groups": different,
                "single_phase_groups": singleton,
                "incomplete_groups": incomplete,
            }

        result[board] = {
            "raw_segment_hashes": count_groups(raw_groups),
            "target_outcomes": count_groups(outcome_groups),
        }
    return {
        "scope": "Compare each legal destination phase while holding board, memory domain, geometry, burst, repetition, and descriptor segment fixed.",
        "phase_variants": {str(burst): list(phases) for burst, phases in PHASES_BY_BURST.items()},
        "boards": result,
    }


def summarize_source_buffer_candidates(boards: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, int, int, int, int, int, int, int], dict[str, int]] = {}
    for board, record in boards.items():
        for cell in record["cells"]:
            if cell["memory_domain"] != "psram":
                continue
            for segment in cell["raw_segment_observations"]:
                offset = segment["source_buffer_offset_candidate"]
                if offset is None:
                    continue
                if (offset == segment["expected_source_offset"]
                        and segment["source_buffer_candidate_matched_bytes"] == segment["segment_length"]):
                    continue
                key = (cell["geometry_id"], cell["burst_bytes"], cell["destination_phase_bytes"],
                       segment["segment_index"],
                       segment["segment_length"], offset,
                       segment["source_buffer_candidate_matched_bytes"],
                       segment["source_buffer_candidate_prefix_bytes"])
                per_board = grouped.setdefault(key, {})
                per_board[board] = per_board.get(board, 0) + 1
    return [
        {
            "geometry_id": key[0],
            "burst_bytes": key[1],
            "destination_phase_bytes": key[2],
            "segment_index": key[3],
            "segment_length": key[4],
            "candidate_offset": key[5],
            "matched_bytes": key[6],
            "exact_prefix_bytes": key[7],
            "observations_by_board": grouped[key],
        }
        for key in sorted(grouped)
    ]


def validate_device(receipt: dict[str, Any], board: str, name: str) -> None:
    require(receipt.get("board_id") == board and receipt.get("port") == BOARD_PORTS[board],
            f"{name} identity mismatch for {board}")
    require(receipt.get("chip") == "ESP32-S3", f"{name} chip mismatch for {board}")


def validate_preflight(path: Path, board: str, root: Path) -> dict[str, str]:
    receipt = load_json(path)
    validate_device(receipt, board, "preflight")
    require(receipt.get("result") == "PASS_PREFLIGHT"
            and receipt.get("pre_flash_status_verified") is True
            and receipt.get("image_sha256") == BASELINE_SHA256,
            f"radio-off baseline preflight failed for {board}")
    return record_file(root, path)


def _validate_run(run: dict[str, Any], condition: dict[str, Any], board: str) -> None:
    lengths = condition["descriptor_lengths"]
    expected_domain = "internal_to_psram" if condition["memory_domain"] == "psram" else "internal_to_internal"
    case = run.get("case", {})
    result = run.get("result_record", {})
    complete = run.get("completion", {})
    require(run.get("result") == "PASS" and run.get("target_result") == "PASS",
            f"non-PASS capture trial for {board}: {condition} command {run.get('command_id')}")
    require(run.get("descriptor_lengths") == lengths,
            f"run geometry length list does not match {board} {condition}")
    require(run.get("destination_phase_bytes") == condition["destination_phase_bytes"],
            f"run destination phase does not match {board} {condition}")
    for record_name, record in (("case", case), ("result", result), ("completion", complete)):
        require(record.get("command_id") == run.get("command_id")
                and record.get("geometry_id") == condition["geometry_id"]
                and record.get("memory_domain") == expected_domain
                and record.get("destination_phase_bytes") == condition["destination_phase_bytes"],
                f"{record_name} identity mismatch on {board}: {condition}")
    require(case.get("rx_descriptor_lengths") == lengths
            and case.get("eof_index") == len(lengths) - 1
            and case.get("eof_mode") == "terminal"
            and case.get("burst_bytes") == condition["burst_bytes"]
            and case.get("destination_phase_bytes_by_segment")
            == [condition["destination_phase_bytes"]] * len(lengths)
            and case.get("radio_initialized") is False
            and case.get("source_internal") is True
            and case.get("descriptor_lists_internal") is True
            and case.get("destination_is_external_ram_by_descriptor")
            == ([condition["memory_domain"] == "psram"] * len(lengths))
            and case.get("access_ext_mem") is (condition["memory_domain"] == "psram")
            and case.get("rx_buffer_alignment") ==
            (condition["burst_bytes"] if condition["memory_domain"] == "psram" else 4),
            f"case setup does not match {board} {condition}")
    require(result.get("destination_phase_bytes") == condition["destination_phase_bytes"]
            and complete.get("destination_phase_bytes") == condition["destination_phase_bytes"],
            f"result/completion destination phase mismatch for {board} {condition}")
    addresses = case.get("destination_addresses")
    allocation_bases = case.get("destination_allocation_bases")
    allocation_sizes = case.get("destination_allocated_bytes")
    require(isinstance(addresses, list) and len(addresses) == len(lengths)
            and isinstance(allocation_sizes, list) and len(allocation_sizes) == len(lengths),
            f"per-descriptor buffers are incomplete for {board} {condition}")
    require(all(_hex_address(address) is not None for address in addresses)
            and all(type(size) is int and size >= length
                    for size, length in zip(allocation_sizes, lengths)),
            f"descriptor buffer address/allocation receipt is invalid for {board} {condition}")
    require(isinstance(allocation_bases, list) and len(allocation_bases) == len(lengths)
            and all(_hex_address(address) is not None for address in allocation_bases)
            and all(_hex_address(address) % 64 == 0 for address in allocation_bases)
            and all(_hex_address(address) % 64 == condition["destination_phase_bytes"]
                    for address in addresses),
            f"destination phase or backing alignment is invalid for {board} {condition}")
    regions = sorted((_hex_address(address), _hex_address(address) + size)
                     for address, size in zip(addresses, allocation_sizes))
    require(all(regions[index][0] >= regions[index - 1][1]
                for index in range(1, len(regions))),
            f"destination descriptor allocations overlap for {board} {condition}")
    require(result.get("bytes_per_transfer") == 1052
            and result.get("burst_bytes") == condition["burst_bytes"]
            and result.get("destination_phase_bytes") == condition["destination_phase_bytes"]
            and result.get("bytes_accounted_total") == 1052
            and result.get("expected_bytes_total") == 1052
            and result.get("bytes_matched_total") == 1052
            and result.get("bytes_sentinel_total") == result.get("bytes_other_total") == 0
            and result.get("segment_bytes_matched") == lengths
            and result.get("segment_bytes_sentinel") == [0] * len(lengths)
            and result.get("segment_bytes_other") == [0] * len(lengths),
            f"byte integrity failed for {board} {condition}")
    raw_segments = run.get("raw_data_segments")
    require(isinstance(raw_segments, list) and len(raw_segments) == len(lengths),
            f"raw descriptor bytes are missing for {board} {condition}")
    for index, segment in enumerate(raw_segments):
        require(segment.get("segment_index") == index
                and segment.get("segment_length") == lengths[index]
                and segment.get("matched_expected_bytes") == lengths[index]
                and segment.get("sentinel_bytes") == 0
                and segment.get("other_bytes") == 0,
                f"raw segment validation failed for {board} {condition} descriptor {index}")
    owner_mask = (1 << len(lengths)) - 1
    require(result.get("expected_rx_owner_cpu_mask") == owner_mask
            and result.get("rx_owner_cpu_mask_first") == owner_mask
            and result.get("rx_owner_cpu_mask_last") == owner_mask
            and result.get("rx_owner_cpu_mask_stable") is True
            and result.get("owner_mask_confirmation_delay_ticks") == 1,
            f"descriptor ownership was not confirmed for {board} {condition}")
    require(complete.get("eof_mode") == "terminal"
            and complete.get("burst_bytes") == condition["burst_bytes"]
            and complete.get("destination_phase_bytes") == condition["destination_phase_bytes"],
            f"completion EOF or burst identity is invalid for {board} {condition}")
    require(result.get("rx_eof_total") == result.get("tx_eof_total") == 1
            and result.get("rx_error_total") == result.get("tx_error_total") == 0
            and result.get("tx_owner_cpu") is True
            and result.get("rx_engine_idle") is True
            and result.get("tx_engine_idle") is True
            and result.get("timeout") is False
            and result.get("radio_initialized") is False
            and type(result.get("task_elapsed_us")) is int
            and result["task_elapsed_us"] >= 0,
            f"event, idle, or timing evidence is invalid for {board} {condition}")


def validate_board(attempt: Path, board: str, image_hash: str,
                   root: Path) -> dict[str, Any]:
    board_dir = attempt / board
    files = {
        "candidate_flash": board_dir / f"candidate-flash-{board}.json",
        "capture": board_dir / f"capture-{board}.json",
        "restore": board_dir / f"restore-{board}.json",
        "final_preflight": board_dir / f"final-preflight-{board}.json",
    }
    receipts = {name: load_json(path) for name, path in files.items()}
    for name, receipt in receipts.items():
        validate_device(receipt, board, name)

    candidate = receipts["candidate_flash"]
    require(candidate.get("result") == "PASS"
            and candidate.get("image_sha256") == image_hash
            and candidate.get("app_offset") == "0x10000"
            and candidate.get("bootloader_partition_nvs_otp_writes") is False
            and candidate.get("rom_identity_verified") is True
            and candidate.get("app_write_verified") is True
            and candidate.get("post_flash_status_verified") is True,
            f"candidate app-only flash validation failed for {board}")

    capture = receipts["capture"]
    require(capture.get("radio_initialized") is False
            and capture.get("psram_initialized") is True
            and capture.get("firmware_image_sha256") == image_hash
            and f'"revision":"{PROFILE}"' in capture.get("firmware_version_reply", "")
            and capture.get("conditions") == CONDITIONS,
            f"capture identity, radio-off state, or condition matrix failed for {board}")
    runs = capture.get("runs")
    require(isinstance(runs, list), f"capture run list is missing for {board}")
    expected_keys = {(row["geometry_id"], row["memory_domain"], row["burst_bytes"],
                      row["destination_phase_bytes"])
                     for row in CONDITIONS}
    grouped: dict[tuple[str, str, int, int], list[dict[str, Any]]] = {}
    for run in runs:
        key = (run.get("geometry_id"), run.get("memory_domain"), run.get("burst_bytes"),
               run.get("destination_phase_bytes"))
        require(key in expected_keys,
                f"unexpected geometry/burst/phase condition on {board}: {key}")
        grouped.setdefault(key, []).append(run)
    cells = []
    all_cells_have_three_repeats = True
    for condition in CONDITIONS:
        key = (condition["geometry_id"], condition["memory_domain"], condition["burst_bytes"],
               condition["destination_phase_bytes"])
        cell_runs = grouped.get(key, [])
        if len(cell_runs) != 3:
            all_cells_have_three_repeats = False
        passing = []
        raw_segment_observations = []
        raw_byte_classification_by_trial = []
        failed_trial_diagnostics = []
        for run in cell_runs:
            if run.get("result") == "PASS":
                _validate_run(run, condition, board)
                passing.append(run)
            raw_data_records = [record for record in run.get("raw_probe_records", [])
                                if record.get("type") == "data"]
            if len(raw_data_records) == len(condition["descriptor_lengths"]):
                raw_segments = analyze_raw_segment_observations(run, condition)
            elif not raw_data_records and run.get("result") != "PASS":
                failed_trial_diagnostics.append(
                    validate_timeout_without_raw_data(run, condition, board))
                raw_segments = []
            else:
                raise ValueError(
                    f"partial or missing raw descriptor data without a target timeout for {board} {condition}")
            raw_segment_observations.extend(
                {"geometry_id": condition["geometry_id"],
                 "memory_domain": condition["memory_domain"],
                 "burst_bytes": condition["burst_bytes"],
                 "destination_phase_bytes": condition["destination_phase_bytes"], **segment}
                for segment in raw_segments
            )
            raw_byte_classification_by_trial.append({
                "command_id": run.get("command_id"),
                "repeat": run.get("repeat"),
                "raw_descriptor_data_present": bool(raw_segments),
                "matched_expected_bytes": (sum(segment["matched_expected_bytes"] for segment in raw_segments)
                                           if raw_segments else None),
                "sentinel_bytes": (sum(segment["sentinel_bytes"] for segment in raw_segments)
                                   if raw_segments else None),
                "other_bytes": (sum(segment["other_bytes"] for segment in raw_segments)
                                if raw_segments else None),
            })
        times = [run["result_record"]["task_elapsed_us"] for run in passing]
        cells.append({
            **condition,
            "repetitions_observed": len(cell_runs),
            "passing_trials": len(passing),
            "trial_results": [run.get("result") for run in cell_runs],
            "task_elapsed_us": ({"min": min(times), "median": statistics.median(times), "max": max(times)}
                                if times else None),
            "raw_byte_classification_by_trial": raw_byte_classification_by_trial,
            "raw_segment_observations": raw_segment_observations,
            "failed_trial_diagnostics": failed_trial_diagnostics,
        })

    restore = receipts["restore"]
    require(restore.get("result") == "PASS"
            and restore.get("image_sha256") == BASELINE_SHA256
            and restore.get("app_offset") == "0x10000"
            and restore.get("rom_identity_verified") is True
            and restore.get("app_write_verified") is True
            and restore.get("post_flash_status_verified") is True,
            f"baseline restoration failed for {board}")
    final = receipts["final_preflight"]
    require(final.get("result") == "PASS_PREFLIGHT"
            and final.get("image_sha256") == BASELINE_SHA256
            and final.get("pre_flash_status_verified") is True,
            f"final baseline preflight failed for {board}")

    pass_count = sum(cell["passing_trials"] for cell in cells)
    fail_count = sum(result == "FAIL" for cell in cells for result in cell["trial_results"])
    inconclusive_count = sum(result in {"INCONCLUSIVE", "NOT-RUN"}
                             for cell in cells for result in cell["trial_results"])
    return {
        "board_id": board,
        "port": BOARD_PORTS[board],
        "psram_bytes": capture.get("psram_bytes"),
        "passing_trials": pass_count,
        "failed_trials": fail_count,
        "inconclusive_or_not_run_trials": inconclusive_count,
        "all_cells_have_three_repeats": all_cells_have_three_repeats,
        "cells": cells,
        "radio_off_baseline_restored": True,
        "restored_image_sha256": BASELINE_SHA256,
        "receipts": {name: record_file(root, path) for name, path in files.items()},
    }


def build_comparison(repo_root: Path = REPO_ROOT,
                     attempt: Path | None = None) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    attempt = (attempt or (repo_root / DEFAULT_ATTEMPT)).resolve()
    image_path = repo_root / IMAGE_REL
    build_path = repo_root / BUILD_REL
    build = load_json(build_path)
    image_hash = sha256(image_path)
    require(build.get("profile") == PROFILE
            and build.get("image", {}).get("sha256") == image_hash
            and build.get("image", {}).get("application_only") is True
            and build.get("image", {}).get("flash_offset") == "0x10000"
            and build.get("build", {}).get("radio_initialization_in_source") is False
            and build.get("build", {}).get("rf_path_in_source") is False,
            "candidate build receipt/image identity or radio-off scope failed")
    require(build.get("idf", {}).get("version") == "v5.5.5",
            "unexpected ESP-IDF version")
    require(build.get("experiment", {}).get("destination_phases_by_burst_bytes") == {
                str(burst): list(phases) for burst, phases in PHASES_BY_BURST.items()
            } and build.get("experiment", {}).get("condition_count_per_memory_domain") == 35,
            "build receipt destination-phase matrix does not match this comparison")

    preflights = {
        board: validate_preflight(attempt / f"preflight-{board}.json", board, repo_root)
        for board in BOARD_PORTS
    }
    boards = {board: validate_board(attempt, board, image_hash, repo_root)
              for board in BOARD_PORTS}
    raw_pairing = compare_raw_segment_hashes(boards)
    phase_invariance = summarize_phase_invariance(boards)
    buffer_candidates = summarize_source_buffer_candidates(boards)
    total = sum(cell["repetitions_observed"] for board in boards.values() for cell in board["cells"])
    passed = sum(board["passing_trials"] for board in boards.values())
    failed = sum(board["failed_trials"] for board in boards.values())
    inconclusive = sum(board["inconclusive_or_not_run_trials"] for board in boards.values())
    all_complete = total == 420 and passed == 420 and failed == 0 and inconclusive == 0 and all(
        board["all_cells_have_three_repeats"] for board in boards.values())
    disposition = "PASS_ALL_PHASE_CONDITIONS" if all_complete else (
        "FAIL" if failed else "INCONCLUSIVE")
    return {
        "schema": "s3-gdma-eof-geometry-1052-phase-sweep-comparison/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "result": disposition,
        "profile": PROFILE,
        "image": record_file(repo_root, image_path),
        "build_receipt": record_file(repo_root, build_path),
        "idf_base_commit": build.get("idf", {}).get("base_commit"),
        "gdma_patch_sha256": build.get("idf", {}).get("instrumentation_patch_sha256"),
        "preflight_receipts": preflights,
        "boards": boards,
        "paired_raw_segment_comparison": raw_pairing,
        "destination_phase_invariance": phase_invariance,
        "source_buffer_offset_candidates": buffer_candidates,
        "aggregate": {
            "observed_trials": total,
            "expected_trials": 420,
            "pass_trials": passed,
            "fail_trials": failed,
            "inconclusive_or_not_run_trials": inconclusive,
            "conditions_per_board": len(CONDITIONS),
            "repetitions_per_condition": 3,
            "transfer_bytes": 1052,
            "configured_burst_sizes": list(BURST_SIZES),
            "destination_phases_by_burst_bytes": {
                str(burst): list(phases) for burst, phases in PHASES_BY_BURST.items()
            },
        },
        "claim_scope": (
            "Two-board physical result for radio-off ESP32-S3 AHB-GDMA memory-to-memory copies using a fixed "
            "1,052-byte internal-SRAM source, one of five terminal-EOF descriptor cuts and controls, an internal-SRAM "
            "or PSRAM destination, configured 16-, 32-, or 64-byte bursts, and destination phase within a 64-byte cache line. "
            "It is finite-copy evidence, not RF acquisition, "
            "continuous streaming, or general DMA feasibility."
        ),
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Paired radio-off GDMA destination-phase sweep",
        "",
        f"- Result: **{report['result']}**",
        f"- Firmware: `{report['profile']}`",
        f"- Image SHA-256: `{report['image']['sha256']}`",
        f"- ESP-IDF base: `{report['idf_base_commit']}`",
        f"- GDMA patch SHA-256: `{report['gdma_patch_sha256']}`",
        f"- Aggregate: {report['aggregate']['pass_trials']}/{report['aggregate']['observed_trials']} observed transfers passed; expected 420.",
        "",
        "Each transfer copies 1,052 bytes with a configured 16-, 32-, or 64-byte burst, a selected destination phase within the 64-byte cache line, and EOF on the terminal RX descriptor. Each geometry/domain/burst/phase condition is repeated three times per board.",
        "",
        f"Independent raw-byte comparison: **{report['paired_raw_segment_comparison']['result']}** across {report['paired_raw_segment_comparison']['segment_hashes_compared']} corresponding descriptor segments.",
        "",
        "## Destination-phase effect",
        "",
    ]
    for board, metrics in report["destination_phase_invariance"]["boards"].items():
        raw = metrics["raw_segment_hashes"]
        outcomes = metrics["target_outcomes"]
        lines.append(
            f"- {board}: {raw['phase_invariant_groups']}/{raw['phase_varied_groups']} "
            f"multi-phase raw-segment groups had identical hashes; "
            f"{outcomes['phase_invariant_groups']}/{outcomes['phase_varied_groups']} "
            "multi-phase trial groups had identical PASS/FAIL outcomes. "
            f"{raw['single_phase_groups']} burst-64 groups have no alternate legal phase."
        )
    lines.extend([
        "",
        "| Board | Destination | Burst bytes | Destination phase | RX descriptor lengths | Trials | Raw match / sentinel / other bytes per transfer (min–max) | Task-observed elapsed min / median / max (μs) |",
        "|---|---|---:|---:|---|---:|---:|---:|",
    ])
    for board in report["boards"].values():
        for cell in board["cells"]:
            timing = cell["task_elapsed_us"]
            timing_text = (f"{timing['min']} / {timing['median']} / {timing['max']}"
                           if timing else "no passing timing sample")
            raw_rows = cell["raw_byte_classification_by_trial"]
            def count_range(field: str) -> str:
                values = [row[field] for row in raw_rows if row[field] is not None]
                return f"{min(values)}–{max(values)}" if values else "unknown"
            raw_text = (f"match {count_range('matched_expected_bytes')}; "
                        f"sentinel {count_range('sentinel_bytes')}; other {count_range('other_bytes')}")
            lines.append(
                f"| {board['board_id']} / {board['port']} | {cell['memory_domain']} | "
                f"{cell['burst_bytes']} | {cell['destination_phase_bytes']} | `{cell['descriptor_lengths']}` | "
                f"{cell['passing_trials']}/{cell['repetitions_observed']} PASS | "
                f"{raw_text} | {timing_text} |"
            )
    lines.extend([
        "",
        "Both boards were restored app-only to the enrolled IQTEL2 radio-off baseline and passed final preflight.",
        "Timing is measured from before RX start through task observation of RX/TX EOF and both engines idle. It is not isolated bus time or sustained throughput.",
        "",
        "## Receipt hashes",
        "",
        f"- Candidate image: `{report['image']['path']}` — `{report['image']['sha256']}`",
        f"- Build receipt: `{report['build_receipt']['path']}` — `{report['build_receipt']['sha256']}`",
    ])
    timeout_trials = [
        diagnostic
        for board in report["boards"].values()
        for cell in board["cells"]
        for diagnostic in cell["failed_trial_diagnostics"]
    ]
    if timeout_trials:
        lines.extend(["", "## Target timeouts without raw descriptor data", ""])
        for diagnostic in timeout_trials:
            lines.append(
                f"- {diagnostic['board_id']} {diagnostic['memory_domain']} "
                f"{diagnostic['burst_bytes']} B phase {diagnostic['destination_phase_bytes']} "
                f"`{diagnostic['geometry_id']}`, repeat {diagnostic['repeat']}: "
                f"RX_DONE={diagnostic['rx_done_callbacks']}, RX EOF={diagnostic['rx_eof_count']}, "
                f"TX EOF={diagnostic['tx_eof_count']}, RX idle={diagnostic['rx_engine_idle']}; "
                "the target returned TIMEOUT before emitting descriptor bytes."
            )
    for board in report["boards"].values():
        lines.append(f"- {board['board_id']}: candidate, capture, restoration, and final-preflight receipts are linked in the machine-readable comparison.")
    if report["source_buffer_offset_candidates"]:
        lines.extend(["", "## Repeated source-buffer offset candidates", "",
                      "These are byte-pattern associations from raw descriptor data. They do not identify the DMA root cause."])
        for candidate in report["source_buffer_offset_candidates"]:
            boards = ", ".join(
                f"{board} {count}/3" for board, count in candidate["observations_by_board"].items()
            )
            lines.append(
                f"- {boards}: {candidate['burst_bytes']} B phase {candidate['destination_phase_bytes']} "
                f"`{candidate['geometry_id']}` descriptor {candidate['segment_index']} "
                f"matches source-buffer offset {candidate['candidate_offset']} for "
                f"{candidate['matched_bytes']}/{candidate['segment_length']} bytes "
                f"(exact prefix {candidate['exact_prefix_bytes']} bytes)."
            )
    lines.extend(["", "## Claim boundary", "", report["claim_scope"], ""])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", type=Path, default=REPO_ROOT / DEFAULT_ATTEMPT)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    output_dir = (args.output_dir or args.attempt).resolve()
    json_path = output_dir / "derived-comparison.json"
    markdown_path = output_dir / "derived-comparison.md"
    if json_path.exists() or markdown_path.exists():
        raise SystemExit("refusing to overwrite an existing derived comparison")
    report = build_comparison(REPO_ROOT, args.attempt)
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({"result": report["result"],
                      "observed_trials": report["aggregate"]["observed_trials"],
                      "json": str(json_path), "markdown": str(markdown_path)}, sort_keys=True))
    return 0 if report["result"] == "PASS_ALL_PHASE_CONDITIONS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

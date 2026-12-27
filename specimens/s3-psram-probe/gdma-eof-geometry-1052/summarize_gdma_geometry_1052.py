#!/usr/bin/env python3
"""Receipt-check and render the paired 1,052-byte descriptor-geometry campaign."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
PROFILE = "s3-gdma-eof-geometry-1052-0.1.0"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
IMAGE_REL = Path("specimens/s3-psram-probe/artifacts") / f"{PROFILE}.bin"
BUILD_REL = IMAGE_REL.with_suffix(".build.json")
BOARD_PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
GEOMETRIES = {
    "g1052": [1052],
    "g4-1048": [4, 1048],
    "g1028-24": [1028, 24],
    "g4-1024-24": [4, 1024, 24],
}
CONDITIONS = [
    {"geometry_id": geometry_id, "descriptor_lengths": lengths,
     "memory_domain": domain, "burst_bytes": 32}
    for geometry_id, lengths in GEOMETRIES.items()
    for domain in ("sram", "psram")
]
DEFAULT_ATTEMPT = Path(
    "evidence/physical/auxiliary/s3-gdma-eof-geometry-1052-20261204/physical-attempt01"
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
    for record_name, record in (("case", case), ("result", result), ("completion", complete)):
        require(record.get("command_id") == run.get("command_id")
                and record.get("geometry_id") == condition["geometry_id"]
                and record.get("memory_domain") == expected_domain,
                f"{record_name} identity mismatch on {board}: {condition}")
    require(case.get("rx_descriptor_lengths") == lengths
            and case.get("eof_index") == len(lengths) - 1
            and case.get("eof_mode") == "terminal"
            and case.get("burst_bytes") == 32
            and case.get("radio_initialized") is False
            and case.get("source_internal") is True
            and case.get("descriptor_lists_internal") is True
            and case.get("destination_is_external_ram_by_descriptor")
            == ([condition["memory_domain"] == "psram"] * len(lengths))
            and case.get("access_ext_mem") is (condition["memory_domain"] == "psram"),
            f"case setup does not match {board} {condition}")
    addresses = case.get("destination_addresses")
    allocation_sizes = case.get("destination_allocated_bytes")
    require(isinstance(addresses, list) and len(addresses) == len(lengths)
            and isinstance(allocation_sizes, list) and len(allocation_sizes) == len(lengths),
            f"per-descriptor buffers are incomplete for {board} {condition}")
    require(all(_hex_address(address) is not None for address in addresses)
            and all(type(size) is int and size >= length
                    for size, length in zip(allocation_sizes, lengths)),
            f"descriptor buffer address/allocation receipt is invalid for {board} {condition}")
    regions = sorted((_hex_address(address), _hex_address(address) + size)
                     for address, size in zip(addresses, allocation_sizes))
    require(all(regions[index][0] >= regions[index - 1][1]
                for index in range(1, len(regions))),
            f"destination descriptor allocations overlap for {board} {condition}")
    require(result.get("bytes_per_transfer") == 1052
            and result.get("burst_bytes") == 32
            and result.get("bytes_accounted_total") == 1052
            and result.get("expected_bytes_total") == 1052
            and result.get("bytes_matched_total") == 1052
            and result.get("bytes_sentinel_total") == result.get("bytes_other_total") == 0
            and result.get("segment_bytes_matched") == lengths
            and result.get("segment_bytes_sentinel") == [0] * len(lengths)
            and result.get("segment_bytes_other") == [0] * len(lengths),
            f"byte integrity failed for {board} {condition}")
    owner_mask = (1 << len(lengths)) - 1
    require(result.get("expected_rx_owner_cpu_mask") == owner_mask
            and result.get("rx_owner_cpu_mask_first") == owner_mask
            and result.get("rx_owner_cpu_mask_last") == owner_mask
            and result.get("rx_owner_cpu_mask_stable") is True
            and result.get("owner_mask_confirmation_delay_ticks") == 1,
            f"descriptor ownership was not confirmed for {board} {condition}")
    require(complete.get("eof_mode") == "terminal" and complete.get("burst_bytes") == 32,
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
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for run in runs:
        key = (run.get("geometry_id"), run.get("memory_domain"))
        require(key in {(row["geometry_id"], row["memory_domain"]) for row in CONDITIONS},
                f"unexpected geometry condition on {board}: {key}")
        grouped.setdefault(key, []).append(run)
    cells = []
    all_cells_have_three_repeats = True
    for condition in CONDITIONS:
        key = (condition["geometry_id"], condition["memory_domain"])
        cell_runs = grouped.get(key, [])
        if len(cell_runs) != 3:
            all_cells_have_three_repeats = False
        passing = []
        for run in cell_runs:
            if run.get("result") == "PASS":
                _validate_run(run, condition, board)
                passing.append(run)
        times = [run["result_record"]["task_elapsed_us"] for run in passing]
        cells.append({
            **condition,
            "repetitions_observed": len(cell_runs),
            "passing_trials": len(passing),
            "trial_results": [run.get("result") for run in cell_runs],
            "task_elapsed_us": ({"min": min(times), "median": statistics.median(times), "max": max(times)}
                                if times else None),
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

    preflights = {
        board: validate_preflight(attempt / f"preflight-{board}.json", board, repo_root)
        for board in BOARD_PORTS
    }
    boards = {board: validate_board(attempt, board, image_hash, repo_root)
              for board in BOARD_PORTS}
    total = sum(cell["repetitions_observed"] for board in boards.values() for cell in board["cells"])
    passed = sum(board["passing_trials"] for board in boards.values())
    failed = sum(board["failed_trials"] for board in boards.values())
    inconclusive = sum(board["inconclusive_or_not_run_trials"] for board in boards.values())
    all_complete = total == 48 and passed == 48 and failed == 0 and inconclusive == 0 and all(
        board["all_cells_have_three_repeats"] for board in boards.values())
    disposition = "PASS_ALL_DESCRIPTOR_GEOMETRIES" if all_complete else (
        "FAIL" if failed else "INCONCLUSIVE")
    return {
        "schema": "s3-gdma-eof-geometry-1052-comparison/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "result": disposition,
        "profile": PROFILE,
        "image": record_file(repo_root, image_path),
        "build_receipt": record_file(repo_root, build_path),
        "idf_base_commit": build.get("idf", {}).get("base_commit"),
        "gdma_patch_sha256": build.get("idf", {}).get("instrumentation_patch_sha256"),
        "preflight_receipts": preflights,
        "boards": boards,
        "aggregate": {
            "observed_trials": total,
            "expected_trials": 48,
            "pass_trials": passed,
            "fail_trials": failed,
            "inconclusive_or_not_run_trials": inconclusive,
            "conditions_per_board": len(CONDITIONS),
            "repetitions_per_condition": 3,
            "transfer_bytes": 1052,
            "fixed_burst_bytes": 32,
        },
        "claim_scope": (
            "Two-board physical result for radio-off ESP32-S3 AHB-GDMA memory-to-memory copies using a fixed "
            "1,052-byte internal-SRAM source, one of four terminal-EOF RX descriptor partitions, an internal-SRAM "
            "or PSRAM destination, and configured 32-byte burst. It is finite-copy evidence, not RF acquisition, "
            "continuous streaming, or general DMA feasibility."
        ),
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Paired radio-off GDMA 1,052-byte descriptor-geometry comparison",
        "",
        f"- Result: **{report['result']}**",
        f"- Firmware: `{report['profile']}`",
        f"- Image SHA-256: `{report['image']['sha256']}`",
        f"- ESP-IDF base: `{report['idf_base_commit']}`",
        f"- GDMA patch SHA-256: `{report['gdma_patch_sha256']}`",
        f"- Aggregate: {report['aggregate']['pass_trials']}/{report['aggregate']['observed_trials']} observed transfers passed; expected 48.",
        "",
        "Each transfer copies 1,052 bytes at a configured 32-byte burst with EOF on the terminal RX descriptor. Each condition is repeated three times per board.",
        "",
        "| Board | Destination | RX descriptor lengths | Trials | Matched bytes | Task-observed elapsed min / median / max (μs) |",
        "|---|---|---|---:|---:|---:|",
    ]
    for board in report["boards"].values():
        for cell in board["cells"]:
            timing = cell["task_elapsed_us"]
            timing_text = (f"{timing['min']} / {timing['median']} / {timing['max']}"
                           if timing else "no passing timing sample")
            lines.append(
                f"| {board['board_id']} / {board['port']} | {cell['memory_domain']} | "
                f"`{cell['descriptor_lengths']}` | {cell['passing_trials']}/{cell['repetitions_observed']} PASS | "
                f"1,052 per passing trial | {timing_text} |"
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
    for board in report["boards"].values():
        lines.append(f"- {board['board_id']}: candidate, capture, restoration, and final-preflight receipts are linked in the machine-readable comparison.")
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
    return 0 if report["result"] == "PASS_ALL_DESCRIPTOR_GEOMETRIES" else 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Validate and summarize the paired radio-off single-descriptor campaign."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
PROFILE = "s3-gdma-eof-memory-domain-0.1.5"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
IMAGE_REL = Path("specimens/s3-psram-probe/artifacts") / f"{PROFILE}.bin"
BUILD_REL = IMAGE_REL.with_suffix(".build.json")
BOARD_PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
EXPECTED_CONDITIONS = [(domain, burst) for burst in (16, 32, 64)
                       for domain in ("sram", "psram")]
DEFAULT_ATTEMPT = Path(
    "evidence/physical/auxiliary/s3-gdma-eof-memory-domain-20261204/physical-attempt07"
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


def record_file(root: Path, path: Path) -> dict[str, str]:
    return {"path": path.resolve().relative_to(root.resolve()).as_posix(),
            "sha256": sha256(path)}


def validate_preflight(path: Path, board: str) -> dict[str, str]:
    receipt = load_json(path)
    require(receipt.get("board_id") == board and receipt.get("port") == BOARD_PORTS[board],
            f"wrong device identity in {path}")
    require(receipt.get("chip") == "ESP32-S3", f"wrong chip in {path}")
    require(receipt.get("result") == "PASS_PREFLIGHT"
            and receipt.get("pre_flash_status_verified") is True,
            f"baseline preflight failed: {path}")
    require(receipt.get("image_sha256") == BASELINE_SHA256,
            f"unexpected preflight image: {path}")
    return record_file(REPO_ROOT, path)


def validate_board(attempt: Path, board: str, image_sha256: str) -> dict[str, Any]:
    board_dir = attempt / board
    files = {
        "candidate_flash": board_dir / f"candidate-flash-{board}.json",
        "capture": board_dir / f"capture-{board}.json",
        "restore": board_dir / f"restore-{board}.json",
        "final_preflight": board_dir / f"final-preflight-{board}.json",
    }
    receipts = {name: load_json(path) for name, path in files.items()}
    for name, receipt in receipts.items():
        require(receipt.get("board_id") == board
                and receipt.get("port") == BOARD_PORTS[board]
                and receipt.get("chip") == "ESP32-S3",
                f"{name} identity mismatch for {board}")

    candidate = receipts["candidate_flash"]
    require(candidate.get("result") == "PASS"
            and candidate.get("image_sha256") == image_sha256
            and candidate.get("app_offset") == "0x10000"
            and candidate.get("bootloader_partition_nvs_otp_writes") is False
            and candidate.get("rom_identity_verified") is True
            and candidate.get("app_write_verified") is True
            and candidate.get("post_flash_status_verified") is True,
            f"candidate app-only flash validation failed for {board}")

    capture = receipts["capture"]
    require(capture.get("result") == "PASS"
            and capture.get("radio_initialized") is False
            and capture.get("psram_initialized") is True
            and capture.get("firmware_image_sha256") == image_sha256
            and f'"revision":"{PROFILE}"' in capture.get("firmware_version_reply", ""),
            f"capture identity or radio-off validation failed for {board}")
    require(capture.get("conditions") == [
        {"memory_domain": domain, "burst_bytes": burst}
        for domain, burst in EXPECTED_CONDITIONS
    ], f"capture condition matrix changed for {board}")
    runs = capture.get("runs")
    require(isinstance(runs, list) and len(runs) == 18,
            f"expected 18 single-transfer runs on {board}")

    grouped: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for run in runs:
        condition = (run.get("memory_domain"), run.get("burst_bytes"))
        require(condition in EXPECTED_CONDITIONS, f"unexpected run condition on {board}: {condition}")
        grouped.setdefault(condition, []).append(run)
        require(run.get("result") == "PASS" and run.get("target_result") == "PASS",
                f"non-PASS trial on {board}: {condition} repeat {run.get('repeat')}")
        case = run.get("case", {})
        result = run.get("result_record", {})
        expected_domain = "internal_to_psram" if condition[0] == "psram" else "internal_to_internal"
        require(case.get("memory_domain") == expected_domain
                and case.get("burst_bytes") == condition[1]
                and case.get("radio_initialized") is False
                and case.get("rx_descriptor_lengths") == [1024]
                and case.get("eof_index") == 0,
                f"case geometry or radio-off evidence failed on {board}: {condition}")
        require(result.get("bytes_per_transfer") == 1024
                and result.get("bytes_accounted_total") == 1024
                and result.get("bytes_matched_total") == 1024
                and result.get("bytes_sentinel_total") == 0
                and result.get("bytes_other_total") == 0
                and result.get("rx_owner_cpu_mask_first") == 1
                and result.get("rx_owner_cpu_mask_last") == 1
                and result.get("rx_owner_cpu_mask_stable") is True
                and result.get("rx_eof_total") == result.get("tx_eof_total") == 1
                and result.get("rx_error_total") == result.get("tx_error_total") == 0
                and result.get("rx_engine_idle") is True
                and result.get("tx_engine_idle") is True
                and result.get("radio_initialized") is False,
                f"transfer integrity/ownership validation failed on {board}: {condition}")
        timing = result.get("task_elapsed_us_per_transfer", {})
        require(timing.get("count") == 1
                and all(type(timing.get(field)) is int and timing[field] >= 0
                        for field in ("min", "median_lower", "p95_nearest_rank", "max"))
                and timing["min"] == timing["median_lower"]
                == timing["p95_nearest_rank"] == timing["max"],
                f"task timing record invalid on {board}: {condition}")

    cells = []
    for domain, burst in EXPECTED_CONDITIONS:
        cell_runs = grouped.get((domain, burst), [])
        require(len(cell_runs) == 3, f"expected three repeats for {board} {domain}/{burst}")
        values = [run["result_record"]["task_elapsed_us_per_transfer"]["min"]
                  for run in cell_runs]
        cells.append({"memory_domain": domain, "burst_bytes": burst,
                      "repetitions": len(cell_runs), "passing_trials": 3,
                      "bytes_matched_each_trial": 1024,
                      "task_elapsed_us": {"min": min(values),
                                           "median": statistics.median(values),
                                           "max": max(values)}})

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
            f"final radio-off baseline preflight failed for {board}")

    return {
        "board_id": board,
        "port": BOARD_PORTS[board],
        "psram_bytes": capture.get("psram_bytes"),
        "passing_trials": len(runs),
        "cells": cells,
        "radio_off_baseline_restored": True,
        "restored_image_sha256": BASELINE_SHA256,
        "receipts": {name: record_file(REPO_ROOT, path) for name, path in files.items()},
    }


def build_comparison(repo_root: Path = REPO_ROOT,
                     attempt: Path | None = None) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    attempt = attempt or (repo_root / DEFAULT_ATTEMPT)
    attempt = attempt.resolve()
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
        board: validate_preflight(attempt / f"preflight-{board}.json", board)
        for board in BOARD_PORTS
    }
    boards = {board: validate_board(attempt, board, image_hash) for board in BOARD_PORTS}
    return {
        "schema": "s3-gdma-psram-single-descriptor-comparison/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "result": "PASS_SINGLE_DESCRIPTOR_SRAM_AND_PSRAM",
        "profile": PROFILE,
        "image": record_file(repo_root, image_path),
        "build_receipt": record_file(repo_root, build_path),
        "idf_base_commit": build.get("idf", {}).get("base_commit"),
        "gdma_patch_sha256": build.get("idf", {}).get("instrumentation_patch_sha256"),
        "preflight_receipts": preflights,
        "boards": boards,
        "aggregate": {
            "physical_trials": sum(board["passing_trials"] for board in boards.values()),
            "pass_trials": sum(board["passing_trials"] for board in boards.values()),
            "sram_pass_trials": sum(cell["passing_trials"] for board in boards.values()
                                     for cell in board["cells"] if cell["memory_domain"] == "sram"),
            "psram_pass_trials": sum(cell["passing_trials"] for board in boards.values()
                                      for cell in board["cells"] if cell["memory_domain"] == "psram"),
            "bytes_matched_per_trial": 1024,
            "conditions_per_board": len(EXPECTED_CONDITIONS),
            "repetitions_per_condition": 3,
        },
        "claim_scope": (
            "Two-board physical result for radio-off ESP32-S3 AHB-GDMA memory-to-memory copies "
            "using one 1,024-byte RX descriptor, terminal EOF, internal-SRAM TX source, SRAM or "
            "PSRAM RX destination, and configured 16/32/64-byte burst sizes. This is not RF "
            "acquisition, Wi-Fi/PHY operation, continuous streaming, or general DMA feasibility."
        ),
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Paired radio-off GDMA single-descriptor comparison",
        "",
        f"- Result: **{report['result']}**",
        f"- Firmware: `{report['profile']}`",
        f"- Image SHA-256: `{report['image']['sha256']}`",
        f"- ESP-IDF base: `{report['idf_base_commit']}`",
        f"- GDMA patch SHA-256: `{report['gdma_patch_sha256']}`",
        f"- Aggregate: {report['aggregate']['pass_trials']}/{report['aggregate']['physical_trials']} physical cells passed "
        f"({report['aggregate']['sram_pass_trials']} SRAM, {report['aggregate']['psram_pass_trials']} PSRAM).",
        "",
        "Each cell is one 1,024-byte memory-to-memory transfer per command; each condition was repeated three times per board.",
        "",
        "| Board | Destination | Burst | Trials | Matched | Task-observed elapsed (min / median / max μs) |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for board in report["boards"].values():
        for cell in board["cells"]:
            timing = cell["task_elapsed_us"]
            lines.append(
                f"| {board['board_id']} / {board['port']} | {cell['memory_domain']} | "
                f"{cell['burst_bytes']} | {cell['passing_trials']}/{cell['repetitions']} PASS | "
                f"{cell['bytes_matched_each_trial']}/1,024 per trial | "
                f"{timing['min']} / {timing['median']} / {timing['max']} |"
            )
    lines.extend([
        "",
        "Both boards restored the app-only IQTEL2 radio-off baseline and passed final preflight.",
        "The measured timing spans task-context observation from before RX start through RX/TX EOF and idle-state observation. It is not isolated DMA bus time or a sustained-throughput rate.",
        "",
        "## Receipt hashes",
        "",
        f"- Candidate image: `{report['image']['path']}` — `{report['image']['sha256']}`",
        f"- Build receipt: `{report['build_receipt']['path']}` — `{report['build_receipt']['sha256']}`",
    ])
    for board in report["boards"].values():
        lines.append(f"- {board['board_id']}: candidate, capture, restore and final-preflight receipts are enumerated in the JSON comparison.")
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
    print(json.dumps({"result": report["result"], "trials": report["aggregate"]["physical_trials"],
                      "json": str(json_path), "markdown": str(markdown_path)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

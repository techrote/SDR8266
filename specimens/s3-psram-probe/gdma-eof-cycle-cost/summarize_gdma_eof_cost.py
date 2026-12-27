#!/usr/bin/env python3
"""Receipt-check and compare matched RX_DONE callback-cycle samples."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
import statistics
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
IMAGE_SHA256 = "8BA90B1C3FFB04103541A59C315A716EA52D4C67F1C0525884200F07BC6A3A2A"
BOARD_PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
TRIALS = ("nonfinal", "final")
MODES = ("count", "observe")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def file_record(repo_root: Path, path: Path) -> dict[str, str]:
    return {"path": path.resolve().relative_to(repo_root.resolve()).as_posix(),
            "sha256": sha256(path)}


def distribution(values: list[int]) -> dict[str, int | float]:
    require(bool(values), "cannot summarize an empty cycle sample list")
    return {"count": len(values), "minimum": min(values),
            "median": statistics.median(values), "maximum": max(values)}


def paired_cycle_statistics(samples_by_board: dict[str, dict[tuple[int, str, str], dict[str, Any]]]
                             ) -> tuple[dict[str, Any], list[int]]:
    paired: dict[str, Any] = {}
    all_deltas: list[int] = []
    for board in BOARD_PORTS:
        for trial in TRIALS:
            count_values = []
            observe_values = []
            deltas = []
            for repetition in range(3):
                count = samples_by_board[board][(repetition, trial, "count")]["cycles"]
                observe = samples_by_board[board][(repetition, trial, "observe")]["cycles"]
                if len(count) != 16 or len(observe) != 16:
                    raise ValueError(f"{board}/{trial}/{repetition}: expected 16 paired callbacks")
                count_values.extend(count)
                observe_values.extend(observe)
                deltas.extend([measured - control for measured, control in zip(observe, count)])
            all_deltas.extend(deltas)
            paired[f"{board}/{trial}"] = {
                "repeats": 3,
                "callback_samples_per_arm": 48,
                "count_arm_cycles": distribution(count_values),
                "pointer_observer_cycles": distribution(observe_values),
                "paired_observer_minus_count_cycles": distribution(deltas),
            }
    return paired, all_deltas


def validate_board(attempt: Path, repo_root: Path, board: str,
                   image_sha: str) -> tuple[dict[str, Any], dict[tuple[int, str, str], dict[str, Any]]]:
    folder = attempt / board
    paths = {
        "preflight": attempt / f"preflight-{board}.json",
        "candidate": folder / f"candidate-flash-{board}.json",
        "capture": folder / f"capture-{board}.json",
        "restore": folder / f"restore-{board}.json",
        "final_preflight": folder / f"final-preflight-{board}.json",
    }
    receipts = {key: load_json(path) for key, path in paths.items()}
    for key, receipt in receipts.items():
        require(receipt.get("board_id") == board and receipt.get("port") == BOARD_PORTS[board]
                and receipt.get("chip") == "ESP32-S3", f"{board} identity mismatch in {key} receipt")
    preflight = receipts["preflight"]
    require(preflight.get("result") == "PASS_PREFLIGHT"
            and preflight.get("pre_flash_status_verified") is True
            and preflight.get("image_sha256") == BASELINE_SHA256,
            f"{board} baseline preflight failed")
    candidate = receipts["candidate"]
    require(candidate.get("result") == "PASS"
            and candidate.get("image_sha256") == image_sha
            and candidate.get("app_offset") == "0x10000"
            and candidate.get("bootloader_partition_nvs_otp_writes") is False
            and candidate.get("pre_flash_status_verified") is True
            and candidate.get("rom_identity_verified") is True
            and candidate.get("app_write_verified") is True
            and candidate.get("post_flash_status_verified") is True,
            f"{board} candidate app-only write failed")
    capture = receipts["capture"]
    require(capture.get("schema") == "s3-gdma-eof-progress-capture/1"
            and capture.get("result") == "PASS"
            and capture.get("board_id") == board
            and capture.get("radio_initialized") is False
            and capture.get("memory_domain") == "internal_sram"
            and capture.get("firmware_version_reply") ==
                'VERSION {"revision":"s3-gdma-eof-cycle-cost-0.1.0","profile":"esp32s3"}'
            and capture.get("firmware_caps_reply") == "CAPS SAFEINFO GDMA_EOF_CYCLE_COST_V1",
            f"{board} capture identity or scope invalid")
    runs = capture.get("runs")
    require(isinstance(runs, list) and len(runs) == 12,
            f"{board} capture must contain 12 runs")
    sample_map: dict[tuple[int, str, str], dict[str, Any]] = {}
    for run in runs:
        sequence = run.get("sequence")
        trial = run.get("trial")
        mode = run.get("observer_mode")
        require(type(sequence) is int and 1 <= sequence <= 12,
                f"{board} has invalid run sequence")
        require(trial in TRIALS and mode in MODES, f"{board} has invalid run condition")
        require(run.get("result") == "PASS" and run.get("transfer_result") == "PASS"
                and run.get("cycle_measurement_result") == "PASS",
                f"{board} sequence {sequence} is not a complete PASS")
        completion = run.get("completion", {})
        require(completion.get("matching_bytes") == 49152
                and completion.get("expected_bytes") == 49152
                and completion.get("rx_done_count") == 16
                and completion.get("rx_eof_count") == 1
                and completion.get("rx_error_count") == 0
                and completion.get("tx_eof_count") == 1
                and completion.get("rx_owner_cpu_mask") == 0xFFFF
                and completion.get("rx_engine_idle") is True
                and completion.get("callback_cycle_sample_count") == 16
                and completion.get("callback_cycle_overflow") == 0,
                f"{board} sequence {sequence} transfer or cycle receipt failed")
        timing = run.get("callback_cycle_measurement", {})
        require(timing.get("counter") == "esp_cpu_get_cycle_count"
                and timing.get("interval") == "callback-entry-to-after-observer"
                and timing.get("sample_count") == 16,
                f"{board} sequence {sequence} timing contract invalid")
        samples = timing.get("ordered_samples")
        require(isinstance(samples, list) and len(samples) == 16
                and [item.get("callback_ordinal") for item in samples] == list(range(1, 17))
                and all(type(item.get("cycles")) is int and 0 <= item["cycles"] <= 10_000_000
                        for item in samples),
                f"{board} sequence {sequence} cycle samples invalid")
        # The runner uses four counterbalanced conditions per repeat. Thus the
        # capture sequence preserves a directly matched repeat index.
        repetition = (sequence - 1) // 4
        key = (repetition, trial, mode)
        require(key not in sample_map, f"{board} has duplicate matched cell {key}")
        sample_map[key] = {"sequence": sequence,
                           "cycles": [item["cycles"] for item in samples],
                           "summary": distribution([item["cycles"] for item in samples])}
    require(len(sample_map) == 12, f"{board} matched schedule is incomplete")
    for repetition in range(3):
        for trial in TRIALS:
            for mode in MODES:
                require((repetition, trial, mode) in sample_map,
                        f"{board} missing {repetition}/{trial}/{mode} cell")

    restore = receipts["restore"]
    require(restore.get("result") == "PASS"
            and restore.get("image_sha256") == BASELINE_SHA256
            and restore.get("app_offset") == "0x10000"
            and restore.get("bootloader_partition_nvs_otp_writes") is False
            and restore.get("rom_identity_verified") is True
            and restore.get("app_write_verified") is True
            and restore.get("post_flash_status_verified") is True
            and "radio=off" in restore.get("safeinfo_reply", ""),
            f"{board} baseline restore failed")
    final_preflight = receipts["final_preflight"]
    require(final_preflight.get("result") == "PASS_PREFLIGHT"
            and final_preflight.get("pre_flash_status_verified") is True
            and final_preflight.get("image_sha256") == BASELINE_SHA256,
            f"{board} final baseline preflight failed")

    board_summary = {
        "board_id": board,
        "port": BOARD_PORTS[board],
        "physical_runs": 12,
        "transfer_integrity": "PASS 12/12",
        "candidate_app_only_flash": "PASS",
        "baseline_restoration": "PASS",
        "restored_application_sha256": BASELINE_SHA256,
        "radio_off_after_restore": True,
        "receipt_hashes": [file_record(repo_root, path) for path in paths.values()],
    }
    return board_summary, sample_map


def build_comparison(repo_root: Path = REPO_ROOT,
                     attempt: Path | None = None) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    attempt = (attempt or (repo_root / "evidence/physical/auxiliary/"
                           "s3-gdma-eof-cycle-cost-20261204/physical-attempt01")).resolve()
    artifact_dir = repo_root / "specimens/s3-psram-probe/artifacts"
    image = artifact_dir / "s3-gdma-eof-cycle-cost-0.1.0.bin"
    build_receipt_path = artifact_dir / "s3-gdma-eof-cycle-cost-0.1.0.build.json"
    size_report = artifact_dir / "s3-gdma-eof-cycle-cost-0.1.0.size.txt"
    build = load_json(build_receipt_path)
    image_sha = sha256(image)
    require(image_sha == IMAGE_SHA256, "candidate firmware hash changed")
    require(build.get("schema") == "s3-gdma-eof-cycle-cost-build/1"
            and build.get("profile") == "s3-gdma-eof-cycle-cost-0.1.0"
            and build.get("image", {}).get("sha256") == image_sha
            and build.get("image", {}).get("flash_offset") == "0x10000"
            and build.get("image", {}).get("application_only") is True
            and build.get("build", {}).get("radio_initialization_in_source") is False
            and build.get("build", {}).get("psram_or_rf_path_in_source") is False,
            "build receipt does not match the radio-off cycle-cost specimen")

    board_summaries = []
    samples_by_board = {}
    for board in BOARD_PORTS:
        summary, samples = validate_board(attempt, repo_root, board, image_sha)
        board_summaries.append(summary)
        samples_by_board[board] = samples

    paired, all_deltas = paired_cycle_statistics(samples_by_board)

    return {
        "schema": "s3-gdma-eof-cycle-cost-comparison/1",
        "result": "PASS_TRANSFER_RESTORATION_AND_CYCLE_CAPTURE",
        "created_utc": "2026-12-04",
        "firmware": {
            "profile": build["profile"],
            "image": file_record(repo_root, image),
            "build_receipt": file_record(repo_root, build_receipt_path),
            "size_report": file_record(repo_root, size_report),
            "idf_version": build["idf"]["version"],
            "idf_base_commit": build["idf"]["base_commit"],
            "gdma_patch_sha256": build["idf"]["instrumentation_patch_sha256"],
        },
        "campaign": {
            "input_directory": attempt.resolve().relative_to(repo_root).as_posix(),
            "board_count": 2,
            "physical_runs": 24,
            "runs_per_board": 12,
            "runs_per_board_condition": 3,
            "descriptor_count": 16,
            "descriptor_bytes": 3072,
            "transfer_bytes": 49152,
            "radio_initialized": False,
            "memory_domain": "internal_sram",
            "boards": board_summaries,
        },
        "measurement": {
            "counter": "esp_cpu_get_cycle_count",
            "interval": "callback-entry-to-after-observer",
            "cpu_freq_configuration_mhz": 240,
            "counter_read_count_per_callback": 2,
            "count_arm_includes": "entry/exit CCOUNT reads, empty observer branch, one result store after the measured interval",
            "observe_arm_includes": "entry/exit CCOUNT reads, pointer MMIO reads and pointer snapshot stores before the measured interval ends, one result store after it",
            "paired_conditions": paired,
            "all_matched_observer_minus_count_cycles": distribution(all_deltas),
            "paired_sample_count": len(all_deltas),
            "interpretation_limit": (
                "The paired delta estimates the added bounded observer branch, MMIO reads, and snapshot stores "
                "for this exact internal-SRAM callback path. It is not complete ISR latency, interrupt-to-sample "
                "delay, transfer duration, PSRAM behavior, or a cause of the mapped-PSRAM timeout. Any interrupt "
                "preemption inside the CCOUNT interval contributes to the measured elapsed cycle count."
            ),
        },
        "aggregate": {
            "transfer_integrity_pass": 24,
            "callback_cycle_capture_pass": 24,
            "cycle_samples_per_run": 16,
            "cycle_sample_overflows": 0,
            "restorations_pass": 2,
            "final_radio_off_preflights_pass": 2,
        },
        "limitations": [
            "This is an internal-SRAM AHB-GDMA memory-to-memory test, not a PSRAM transfer.",
            "The measured interval excludes interrupt-dispatch delay before the first CCOUNT read and code after the second read.",
            "The observer-on delta includes the branch, MMIO reads, and volatile snapshot stores; it is not an isolated hardware-read latency.",
            "Cycle counts can include interrupt preemption during the measured interval.",
            "No RF, Wi-Fi/PHY, PSRAM, receiver acquisition, or custom transmission path was used.",
        ],
    }


def render_markdown(report: dict[str, Any]) -> str:
    measurement = report["measurement"]
    lines = [
        "# Paired GDMA callback cycle-cost capture — 2026-12-04",
        "",
        f"**Disposition:** `{report['result']}`.",
        "",
        "The radio-off firmware measured CCOUNT from callback entry until immediately after the optional bounded pointer snapshot. Both arms execute the same entry/exit CCOUNT reads and save one cycle delta per RX_DONE callback. The observe arm additionally reads the pointer MMIO registers and stores their values.",
        "",
        "| Board / EOF placement | Count-only cycles, median [min–max] | Pointer observer cycles, median [min–max] | Paired observer − count, median [min–max] |",
        "|---|---:|---:|---:|",
    ]
    for condition, values in measurement["paired_conditions"].items():
        count = values["count_arm_cycles"]
        observe = values["pointer_observer_cycles"]
        delta = values["paired_observer_minus_count_cycles"]
        lines.append(
            f"| {condition} | {count['median']} [{count['minimum']}–{count['maximum']}] | "
            f"{observe['median']} [{observe['minimum']}–{observe['maximum']}] | "
            f"{delta['median']} [{delta['minimum']}–{delta['maximum']}] |"
        )
    overall = measurement["all_matched_observer_minus_count_cycles"]
    lines.extend([
        "",
        f"Across {measurement['paired_sample_count']} matched callback ordinals, the observer-minus-count delta median was {overall['median']} cycles (range {overall['minimum']}–{overall['maximum']}). These paired samples cover three repeats per board and EOF placement.",
        "",
        "All 24 transfers passed 49,152-byte integrity, 16 RX_DONE callbacks, one RX EOF and TX EOF, zero RX errors, owner mask `0xFFFF`, and RX idle. Cycle samples were complete in all runs. Both boards passed app-only restoration and final radio-off preflight to IQTEL2 baseline SHA-256 `E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA`.",
        "",
        "Interpretation is limited to the measured interval: it includes the observer branch, MMIO reads and pointer-snapshot stores in the observe arm, and can include interrupt preemption. It excludes interrupt-dispatch delay before the entry sample and callback work after the exit sample. This is not full ISR latency or a transfer-duration measure. The test uses internal SRAM only, so it does not establish PSRAM timing or explain the mapped-PSRAM timeout.",
        "",
        f"Candidate SHA-256: `{report['firmware']['image']['sha256']}`. Build receipt SHA-256: `{report['firmware']['build_receipt']['sha256']}`.",
        "",
        "## Receipt hashes",
        "",
    ])
    for name in ("image", "build_receipt", "size_report"):
        item = report["firmware"][name]
        lines.append(f"- `{item['path']}` — SHA-256 `{item['sha256']}`")
    for board in report["campaign"]["boards"]:
        for item in board["receipt_hashes"]:
            lines.append(f"- `{item['path']}` — SHA-256 `{item['sha256']}`")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", type=Path)
    parser.add_argument("--output-directory", type=Path)
    args = parser.parse_args()
    report = build_comparison(attempt=args.attempt)
    output_dir = args.output_directory or (args.attempt or (
        REPO_ROOT / "evidence/physical/auxiliary/"
        "s3-gdma-eof-cycle-cost-20261204/physical-attempt01"
    ))
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "derived-comparison.json"
    markdown_path = output_dir / "derived-comparison.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({"result": report["result"],
                      "json_sha256": sha256(json_path),
                      "markdown_sha256": sha256(markdown_path)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

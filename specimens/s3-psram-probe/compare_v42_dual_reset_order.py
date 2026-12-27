#!/usr/bin/env python3
"""Validate and summarize the v4.2 dual-reset order experiment."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median


ROOT = Path(__file__).resolve().parents[2]
AUX = ROOT / "evidence" / "physical" / "auxiliary"
IMAGE_SHA256 = "7F2963A3143BD0385221F191E0FF41E16D2A02867B38F8BEED8965C68248464C"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
COPY_CRC32 = "76505282"
CANARY_CRC32 = "F45CB9A4"
SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)
PROFILE = (
    "s3-quad-psram-copybench-4.2.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-order-control"
)

ARMS = (
    ("S3-B", "COM27", "pair1", "RX-TX", "s3-psram-copybench-20261202-v4.2-dual-reset-order-pair"),
    ("S3-B", "COM27", "pair1", "TX-RX", "s3-psram-copybench-20261202-v4.2-dual-reset-order-pair"),
    ("S3-B", "COM27", "pair2", "TX-RX", "s3-psram-copybench-20261202-v4.2-dual-reset-order-counterbalanced-pair"),
    ("S3-B", "COM27", "pair2", "RX-TX", "s3-psram-copybench-20261202-v4.2-dual-reset-order-counterbalanced-pair"),
    ("S3-A", "COM16", "replication", "TX-RX", "s3-psram-copybench-20261202-v4.2-dual-reset-order-s3a-replication"),
    ("S3-A", "COM16", "replication", "RX-TX", "s3-psram-copybench-20261202-v4.2-dual-reset-order-s3a-replication"),
)


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest().upper()


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def validate_run(run: dict, *, board: str, port: str, order: str) -> dict:
    if (run.get("result") != "PASS" or
            run.get("experiment_outcome") != "BOUNDARY_DUAL_RESET_EPOCH_COMPLETED" or
            run.get("copy_integrity_result") != "PASS" or
            run.get("board_id") != board or run.get("port") != port or
            run.get("dual_reset_order") != order or
            run.get("reset_mode") != "BOUNDARY_DUAL_ORDER" or
            run.get("safeinfo_before") != SAFEINFO or run.get("safeinfo_after") != SAFEINFO or
            not str(run.get("causal_attribution", "")).startswith("NOT_ESTABLISHED")):
        raise ValueError(f"{board}/{order} run identity, disposition, or radio-off contract mismatch")

    summary = run.get("summary", {})
    if (summary.get("reset_api_calls") != 2 or summary.get("reset_events") != 2 or
            summary.get("reset_sequence_order") != order or
            summary.get("reset_channels") != order.split("-") or
            summary.get("boundary_reset_attempt") != 1755 or
            summary.get("internal_canary") != "PASS"):
        raise ValueError(f"{board}/{order} summary does not prove the two ordered resets and canary")

    resets = run.get("boundary_reset_records", [])
    if len(resets) != 2:
        raise ValueError(f"{board}/{order} must contain exactly two reset records")
    for step, (record, channel) in enumerate(zip(resets, order.split("-")), start=1):
        mask = 1 if channel == "RX" else 2
        if (record.get("type") != "boundary_reset" or record.get("result") != "PASS" or
                record.get("current_start_attempt") != 1755 or
                record.get("operation_index") != 655 or
                record.get("reset_sequence_order") != order or
                record.get("reset_sequence_step") != step or
                record.get("selected_reset_channel") != channel or
                record.get("selected_mask") != mask or record.get("reset_selected_mask") != mask or
                record.get("reset_api_attempted") is not True or
                record.get("reset_api_calls") != 1 or record.get("reset_error") != 0 or
                record.get("radio_initialized") is not False):
            raise ValueError(f"{board}/{order} reset step {step} is not the guarded {channel} call")

    snapshots = run.get("boundary_reset_hw_snapshots", [])
    expected_stages = ["before_step1", "after_step1", "before_step2", "after_step2"]
    if len(snapshots) != 4:
        raise ValueError(f"{board}/{order} must contain four reset hardware snapshots")
    for snapshot, stage in zip(snapshots, expected_stages):
        if (snapshot.get("type") != "boundary_reset_hw_snapshot" or
                snapshot.get("stage") != stage or snapshot.get("valid") is not True or
                snapshot.get("snapshot_error") != 0 or
                snapshot.get("rx_link_parked") != 1 or snapshot.get("tx_link_parked") != 1 or
                snapshot.get("radio_initialized") is not False):
            raise ValueError(f"{board}/{order} snapshot {stage} failed its parked/radio-off check")

    canaries = run.get("boundary_internal_canaries", [])
    if (len(canaries) != 1 or canaries[0].get("result") != "PASS" or
            canaries[0].get("bytes") != 1052 or
            canaries[0].get("source_memory") != "internal_dma" or
            canaries[0].get("destination_memory") != "internal_dma" or
            canaries[0].get("expected_crc32") != CANARY_CRC32 or
            canaries[0].get("actual_crc32") != CANARY_CRC32 or
            canaries[0].get("data_errors") != 0 or
            canaries[0].get("radio_initialized") is not False):
        raise ValueError(f"{board}/{order} lacks the passing 1,052-byte internal-memory canary")

    trials = run.get("trials", [])
    if len(trials) != 2:
        raise ValueError(f"{board}/{order} must contain baseline and mapped follow-up trials")
    trial_summary = []
    operations_at_reset_boundary = resets[0]["operation_index"]
    for index, (trial, expected_operations) in enumerate(zip(trials, (1099, 1755))):
        if (trial.get("result") != "PASS" or trial.get("operations") != expected_operations or
                trial.get("actual_crc32") != COPY_CRC32 or
                trial.get("expected_crc32") != COPY_CRC32 or
                trial.get("data_errors") != 0 or trial.get("guards_ok") is not True or
                trial.get("radio_initialized") is not False):
            raise ValueError(f"{board}/{order} trial {index} failed copy, guard, or radio-off checks")
        trial_summary.append({
            "role": "baseline" if index == 0 else "post_reset_mapped_epoch",
            "operations": trial["operations"],
            "operations_completed_before_reset_boundary": (
                operations_at_reset_boundary if index == 1 else None
            ),
            "mapped_operations_after_canary": (
                trial["operations"] - operations_at_reset_boundary if index == 1 else None
            ),
            "bytes": trial.get("bytes"),
            "elapsed_us": trial.get("elapsed_us"),
            "bytes_per_second": trial.get("bytes_per_second"),
            "crc32": trial["actual_crc32"],
            "data_errors": trial["data_errors"],
            "guards_ok": trial["guards_ok"],
        })

    return {
        "board_id": board,
        "port": port,
        "reset_order": order,
        "result": "PASS",
        "experiment_outcome": run["experiment_outcome"],
        "trials": trial_summary,
        "reset_api_calls": summary["reset_api_calls"],
        "reset_records": resets,
        "reset_snapshot_stages": expected_stages,
        "internal_canary": {
            "result": "PASS", "bytes": canaries[0]["bytes"],
            "crc32": canaries[0]["actual_crc32"],
        },
    }


def validate_arm(board: str, port: str, pair: str, order: str, directory: Path) -> dict:
    files = {
        "run": directory / "copy-benchmark.json",
        "uart": directory / "copy-benchmark.uart.jsonl",
        "firmware": directory / "firmware.bin",
        "build": directory / "build-receipt.json",
        "flash": directory / f"flash-copybench-{board}.json",
        "restore": directory / f"restore-{board}-baseline.json",
    }
    missing = [name for name, path in files.items() if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"{board}/{order} missing evidence: {', '.join(missing)}")

    run, build, flashed, restored = (
        read_json(files[name]) for name in ("run", "build", "flash", "restore")
    )
    firmware_sha = digest(files["firmware"])
    if (firmware_sha != IMAGE_SHA256 or build.get("sha256") != IMAGE_SHA256 or
            build.get("profile") != PROFILE or build.get("radio_initialization") != "absent" or
            build.get("target") != "esp32s3" or build.get("psram_mode") != "quad" or
            build.get("psram_clock_mhz") != 40):
        raise ValueError(f"{board}/{order} build receipt does not identify the pinned radio-off image")

    for receipt, expected_sha, label in (
        (flashed, IMAGE_SHA256, "candidate install"),
        (restored, BASELINE_SHA256, "baseline restore"),
    ):
        if (receipt.get("schema") != "s3-app-only-flash/1" or
                receipt.get("result") != "PASS" or receipt.get("board_id") != board or
                receipt.get("port") != port or receipt.get("rom_identity_verified") is not True or
                receipt.get("app_write_verified") is not True or
                receipt.get("post_flash_status_verified") is not True or
                receipt.get("image_sha256") != expected_sha or
                receipt.get("safeinfo_reply") != SAFEINFO):
            raise ValueError(f"{board}/{order} {label} was not identity-verified radio-off app-only")

    validated = validate_run(run, board=board, port=port, order=order)
    relative = directory.relative_to(ROOT).as_posix()
    return {
        "pair": pair,
        **validated,
        "baseline_restore": "PASS_RADIO_OFF",
        "candidate_sha256": firmware_sha,
        "evidence": {
            "directory": relative,
            "copy_benchmark_sha256": digest(files["run"]),
            "uart_jsonl_sha256": digest(files["uart"]),
            "firmware_sha256": firmware_sha,
            "build_receipt_sha256": digest(files["build"]),
            "candidate_flash_receipt_sha256": digest(files["flash"]),
            "baseline_restore_receipt_sha256": digest(files["restore"]),
        },
    }


def build_summary(root: Path = ROOT) -> dict:
    arms = []
    for board, port, pair, order, evidence_root in ARMS:
        directory = root / "evidence" / "physical" / "auxiliary" / evidence_root / f"dual-reset-order-{order}"
        arms.append(validate_arm(board, port, pair, order, directory))

    per_order = {}
    for order in ("RX-TX", "TX-RX"):
        selected = [arm for arm in arms if arm["reset_order"] == order]
        post_rates = [arm["trials"][1]["bytes_per_second"] for arm in selected]
        baseline_rates = [arm["trials"][0]["bytes_per_second"] for arm in selected]
        per_order[order] = {
            "runs": len(selected),
            "all_completed_1100_mapped_operations_after_canary": all(
                arm["trials"][1]["mapped_operations_after_canary"] == 1100 for arm in selected
            ),
            "second_trial_bytes_per_second_including_reset_and_canary": {
                "min": min(post_rates), "median": median(post_rates), "max": max(post_rates),
            },
            "baseline_bytes_per_second": {
                "min": min(baseline_rates), "median": median(baseline_rates), "max": max(baseline_rates),
            },
        }

    return {
        "schema": "s3-psram-v4.2-dual-reset-order-comparison/1",
        "result": "PASS",
        "comparison_disposition": "NO_ORDER_DEPENDENT_DIFFERENCE_OBSERVED_IN_SIX_RUNS",
        "candidate_profile": PROFILE,
        "candidate_sha256": IMAGE_SHA256,
        "baseline_sha256": BASELINE_SHA256,
        "target": "ESP32-S3; quad PSRAM at 40 MHz; pinned ESP-IDF 5.5.5 / GDMA v3.6",
        "radio_initialization": "absent",
        "rf_commands": [],
        "boards": ["S3-A/COM16", "S3-B/COM27"],
        "arms": arms,
        "per_order": per_order,
        "interpretation": (
            "All six accepted runs (four on S3-B in counterbalanced execution order, "
            "and one TX-RX/RX-TX pair on S3-A) passed the 1,099-copy baseline and "
            "the 1,755-operation second trial. The first 655 second-trial mapped "
            "copies preceded the reset boundary. Before mapped operation index 655, "
            "the two separately guarded one-channel resets, four parked/radio-off "
            "snapshots, and 1,052-byte internal-memory canary passed; then 1,100 "
            "mapped copies completed with CRC32 76505282, zero data errors, and "
            "intact guards. Both "
            "reset orders completed on both specimens. This shows no order-dependent "
            "difference in the tested runs. It does not isolate whether the RX reset, "
            "the TX reset, or their combination is necessary, establish a GDMA/PSRAM "
            "mechanism, or qualify radio capture/streaming. Each candidate was followed "
            "by an identity-verified app-only IQTEL2 restore with SAFEINFO radio=off."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path,
        default=AUX / "s3-psram-copybench-20261202-v4.2-dual-reset-order-comparison.json",
    )
    parser.add_argument(
        "--overwrite", action="store_true",
        help="replace a derived comparison after correcting its analysis; raw per-arm evidence is never changed",
    )
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() and not args.overwrite:
        raise FileExistsError(f"refusing to overwrite prior comparison evidence: {output}")
    summary = build_summary()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "result": summary["result"],
        "comparison_disposition": summary["comparison_disposition"],
        "arms": len(summary["arms"]),
        "order_counts": {key: value["runs"] for key, value in summary["per_order"].items()},
        "output": output.relative_to(ROOT).as_posix() if output.is_relative_to(ROOT) else str(output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

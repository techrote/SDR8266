#!/usr/bin/env python3
"""Validate the four radio-off v4.16.0/+87 board and reset-order arms."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
PAIR_ROOTS = {
    ("S3-B", "RX-TX"): ROOT / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.16.0-shift87-setupfix-retry3/S3-B",
    ("S3-B", "TX-RX"): ROOT / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.16.0-shift87-boardB-TX-RX/S3-B",
    ("S3-A", "RX-TX"): ROOT / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.16.0-shift87-S3A-RX-TX/S3-A",
    ("S3-A", "TX-RX"): ROOT / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.16.0-shift87-S3A-TX-RX/S3-A",
}
PROFILE = (
    "s3-quad-psram-copybench-4.16.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate3-base-shift87-control"
)
IMAGE_SHA256 = "9F6738E7061DE200768504A220E2D748289DFBDBB79C0F83074041B026231D64"
BUILD_RECEIPT_SHA256 = "DB060B6CD4F88178D3FB480E7275CEE4E24BF8131A0F216724E0D3FC6FB4EF4E"
SOURCE_SHA256 = "B76D0041595CB3867C1D3582A98D8D3AD594943EF5FB1E742EBEF2948613D18C"
IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)
MAPPING = "source_frame_i_to_slot_i_plus_3_after_operation_655_mod_1098_at_1084_byte_stride"
EXPECTED_TRIALS = (
    (0, 1099, "76505282", "sequential_1084_byte_stride_phase_cycling_psram_destination", 1099),
    (1, 5920, "1A4E76D8", MAPPING, 7020),
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def uart_events(path: Path) -> list[dict]:
    events = []
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        envelope = json.loads(raw)
        line = envelope.get("line") if isinstance(envelope, dict) else None
        if isinstance(line, str) and line.startswith("MCOPY "):
            event = json.loads(line[6:])
            if isinstance(event, dict):
                events.append(event)
    return events


def validate_arm(board: str, order: str) -> dict:
    if board not in PORTS or order not in {"RX-TX", "TX-RX"}:
        raise ValueError(f"unsupported board/reset order: {board}/{order}")
    port = PORTS[board]
    directory = PAIR_ROOTS[(board, order)] / f"dual-reset-order-{order}"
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
        raise FileNotFoundError(f"v4.16.0 {board} {order} arm is missing: {', '.join(missing)}")

    run, build, flashed, restored = (
        read_json(files[name]) for name in ("run", "build", "flash", "restore")
    )
    if (
        sha256(files["firmware"]) != IMAGE_SHA256
        or build.get("sha256") != IMAGE_SHA256
        or build.get("profile") != PROFILE
        or build.get("idf_commit") != IDF_COMMIT
        or build.get("target") != "esp32s3"
        or build.get("flash_size") != "4MB"
        or build.get("psram_mode") != "quad"
        or build.get("psram_clock_mhz") != 40
        or build.get("radio_initialization") != "absent"
        or build.get("source_files_sha256", {}).get("main/copy_benchmark.c") != SOURCE_SHA256
        or build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift87_control_instrumentation") is not True
        or build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation") is not False
        or sha256(files["build"]) != BUILD_RECEIPT_SHA256
        or run.get("build_receipt_sha256") != BUILD_RECEIPT_SHA256
    ):
        raise ValueError(f"v4.16.0 {board} {order}: image or pinned build identity mismatch")

    if (
        run.get("board_id") != board
        or run.get("port") != port
        or run.get("mode") != "phasecycle-gap32-source1-rotate8-1084"
        or run.get("result") != "PASS"
        or run.get("experiment_outcome") != "BOUNDARY_DUAL_RESET_EPOCH_COMPLETED"
        or run.get("errors") != []
        or run.get("dual_reset_order") != order
        or run.get("selected_reset_channel") != order.split("-")[0]
        or run.get("firmware_info", {}).get("profile") != PROFILE
        or run.get("firmware_info", {}).get("radio_initialized") is not False
        or run.get("safeinfo_before") != SAFEINFO
        or run.get("safeinfo_after") != SAFEINFO
        or run.get("post_reset_destination_rotation") != 3
        or run.get("destination_rotation_scope") != "post_canary_only"
        or run.get("post_canary_destination_base_shift_bytes") != 87
        or run.get("destination_base_shift_scope") != "mapped_trial_1_only"
        or run.get("copy_integrity_result") != "PASS"
        or run.get("gdma_diagnostic_status") != "PASS"
        or run.get("rf_commands_sent", []) != []
        or run.get("causal_attribution", "").startswith("NOT_ESTABLISHED") is False
    ):
        raise ValueError(f"v4.16.0 {board} {order}: run identity, configuration, disposition, or radio state mismatch")

    setup = run.get("setup", {})
    if (
        setup.get("operations") != 5920
        or setup.get("baseline_operations") != 1099
        or setup.get("reset_sequence_order") != order
        or setup.get("post_reset_destination_rotation") != 3
        or setup.get("destination_rotation_scope") != "post_canary_only"
        or setup.get("post_canary_destination_base_shift_bytes") != 87
        or setup.get("destination_base_shift_scope") != "mapped_trial_1_only"
        or setup.get("destination_allocation_bytes") != 1191315
        or setup.get("radio_initialized") is not False
    ):
        raise ValueError(f"v4.16.0 {board} {order}: setup does not match the registered configuration")

    trials = run.get("trials", [])
    if len(trials) != len(EXPECTED_TRIALS):
        raise ValueError(f"v4.16.0 {board} {order}: expected exactly two completed trials")
    for trial, expected in zip(trials, EXPECTED_TRIALS):
        index, operations, crc, mapping, callbacks = expected
        if (
            trial.get("trial") != index
            or trial.get("result") != "PASS"
            or trial.get("operations") != operations
            or trial.get("expected_crc32") != crc
            or trial.get("actual_crc32") != crc
            or trial.get("destination_mapping") != mapping
            or trial.get("application_callbacks") != callbacks
            or trial.get("data_errors") != 0
            or trial.get("guards_ok") is not True
            or trial.get("prefix_canary_errors") != 0
            or trial.get("trailing_canary_errors") != 0
        ):
            raise ValueError(f"v4.16.0 {board} {order}: trial {index} integrity or mapping mismatch")

    expected_channels = order.split("-")
    reset_records = run.get("boundary_reset_records", [])
    if (
        len(reset_records) != 2
        or [record.get("selected_reset_channel") for record in reset_records] != expected_channels
        or any(
            record.get("result") != "PASS"
            or record.get("reset_sequence_order") != order
            or record.get("reset_sequence_step") != index
            or record.get("reset_api_attempted") is not True
            or record.get("reset_api_calls") != 1
            or record.get("reset_error") != 0
            or record.get("current_start_attempt") != 1755
            or record.get("operation_index") != 655
            or record.get("dma_may_be_active_before") is not False
            or record.get("dma_may_be_active_after") is not False
            or record.get("radio_initialized") is not False
            for index, record in enumerate(reset_records, start=1)
        )
    ):
        raise ValueError(f"v4.16.0 {board} {order}: ordered reset records mismatch")

    snapshots = run.get("boundary_reset_hw_snapshots", [])
    canaries = run.get("boundary_internal_canaries", [])
    boundary_snapshots = run.get("boundary_snapshots", [])
    if (
        len(snapshots) != 4
        or any(snapshot.get("valid") is not True or snapshot.get("snapshot_error") != 0 or snapshot.get("radio_initialized") is not False for snapshot in snapshots)
        or len(canaries) != 1
        or canaries[0].get("result") != "PASS"
        or canaries[0].get("expected_crc32") != "F45CB9A4"
        or canaries[0].get("actual_crc32") != "F45CB9A4"
        or canaries[0].get("data_errors") != 0
        or canaries[0].get("radio_initialized") is not False
        or len(boundary_snapshots) != 2
        or [snapshot.get("current_start_attempt") for snapshot in boundary_snapshots] != [1755, 2854]
        or [snapshot.get("operation_index") for snapshot in boundary_snapshots] != [655, 1753]
    ):
        raise ValueError(f"v4.16.0 {board} {order}: hardware snapshots, canary, or boundary metadata mismatch")

    diagnostics = run.get("summary", {}).get("gdma_diagnostics", {})
    if (
        run.get("device_event_order") != [
            "trial:0", "boundary_snapshot:1755", "boundary_reset:1", "boundary_reset:2",
            "boundary_internal_canary", "boundary_snapshot:2854", "trial:1",
        ]
        or run.get("dual_reset_disposition") != "COMPLETED_BOTH_RESETS_AND_CANARY"
        or diagnostics.get("application_callback_counts") != [1099, 7020]
        or diagnostics.get("rx_normal_eof_counts") != [1099, 7020]
        or diagnostics.get("rx_descriptor_error_counts") != [0, 0]
        or diagnostics.get("tx_eof_counts") != [1099, 7020]
        or diagnostics.get("tx_descriptor_error_counts") != [0, 0]
        or diagnostics.get("rx_start_failure_counts") != [0, 0]
        or diagnostics.get("tx_start_failure_counts") != [0, 0]
        or not run.get("causal_attribution", "").startswith("NOT_ESTABLISHED")
    ):
        raise ValueError(f"v4.16.0 {board} {order}: event order or GDMA summary mismatch")

    events = uart_events(files["uart"])
    uart_resets = [event for event in events if event.get("type") == "boundary_reset"]
    uart_canaries = [event for event in events if event.get("type") == "boundary_internal_canary"]
    uart_trials = [event for event in events if event.get("type") == "trial"]
    if (
        [record.get("selected_reset_channel") for record in uart_resets] != expected_channels
        or uart_resets != reset_records
        or uart_canaries != canaries
        or len(uart_trials) != 2
        or any(event.get("actual_crc32") != expected[2] or event.get("operations") != expected[1]
               for event, expected in zip(uart_trials, EXPECTED_TRIALS))
    ):
        raise ValueError(f"v4.16.0 {board} {order}: JSON report differs from raw UART event stream")

    for receipt, expected_image in ((flashed, IMAGE_SHA256), (restored, BASELINE_SHA256)):
        if (
            receipt.get("result") != "PASS"
            or receipt.get("board_id") != board
            or receipt.get("port") != port
            or receipt.get("chip") != "ESP32-S3"
            or receipt.get("flash_bytes") != 4194304
            or receipt.get("rom_identity_verified") is not True
            or receipt.get("app_write_verified") is not True
            or receipt.get("post_flash_status_verified") is not True
            or receipt.get("image_sha256") != expected_image
            or receipt.get("safeinfo_reply") != SAFEINFO
            or receipt.get("backup_performed") is not False
        ):
            raise ValueError(f"v4.16.0 {board} {order}: candidate install or baseline restoration mismatch")

    throughput = run.get("summary", {}).get("dma_frame_phasecycle_gap_destination", {}).get("bytes_per_second", {})
    return {
        "board": board,
        "reset_order": order,
        "result": "PASS",
        "radio": "OFF",
        "baseline": {"operations": 1099, "crc32": "76505282"},
        "mapped_trial": {"operations": 5920, "crc32": "1A4E76D8", "callbacks": 7020, "mapping": MAPPING},
        "reset_sequence": expected_channels,
        "internal_canary": {"result": "PASS", "crc32": "F45CB9A4"},
        "throughput_bytes_per_second": throughput,
        "restore": "PASS_RADIO_OFF",
        "evidence": {
            "directory": directory.relative_to(ROOT).as_posix(),
            "copy_benchmark_sha256": sha256(files["run"]),
            "uart_jsonl_sha256": sha256(files["uart"]),
            "firmware_sha256": sha256(files["firmware"]),
            "build_receipt_sha256": sha256(files["build"]),
            "candidate_flash_receipt_sha256": sha256(files["flash"]),
            "baseline_restore_receipt_sha256": sha256(files["restore"]),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path,
        default=ROOT / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.16.0-shift87-cross-board-pair-comparison.json",
    )
    args = parser.parse_args()
    current = [validate_arm(board, order) for board, order in (
        ("S3-B", "RX-TX"), ("S3-B", "TX-RX"), ("S3-A", "RX-TX"), ("S3-A", "TX-RX"),
    )]
    mapped = [arm["mapped_trial"] for arm in current]
    if any(value != mapped[0] for value in mapped[1:]):
        raise ValueError("S3-A/S3-B or RX-TX/TX-RX v4.16.0 mapped-epoch integrity results disagree")

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import compare_v4150_destination_rotate3_base_shift86 as v4150

    prior = [
        v4150.validate_arm(order, board)
        for board in ("S3-A", "S3-B")
        for order in ("RX-TX", "TX-RX")
    ]
    if any(arm["mapped_trial"] != mapped[0] for arm in prior):
        raise ValueError("the validated +86 reference and +87 mapped-epoch integrity results disagree")

    tool = Path(__file__).resolve()
    receipt = {
        "schema": "s3-psram-v4160-rotate3-base-shift87-cross-board-comparison/1",
        "result": "INCONCLUSIVE",
        "physical_disposition": "PASS_BOTH_RESET_ORDERS_ON_BOTH_BOARDS",
        "causal_attribution": "NOT_ESTABLISHED",
        "scope": "S3-A/COM16 and S3-B/COM27; radio-disabled internal-source to quad-PSRAM GDMA copy experiment; no RF capture or transmission",
        "configuration": {
            "firmware_profile": PROFILE,
            "image_sha256": IMAGE_SHA256,
            "idf_commit": IDF_COMMIT,
            "post_canary_destination_rotation": 3,
            "rotation_scope": "post_canary_only",
            "destination_base_shift_bytes": 87,
            "base_shift_scope": "mapped_trial_1_only",
            "mapped_epoch_operations": 5920,
            "radio_initialization": "absent",
        },
        "finding": (
            "All four S3-A/S3-B by RX-TX/TX-RX arms passed the 1,099-copy baseline (CRC32 76505282), "
            "performed both guarded channel resets at operation 655 in the requested order, passed the internal-memory "
            "canary (CRC32 F45CB9A4), and completed the 5,920-operation mapped epoch (CRC32 1A4E76D8; 7,020 "
            "application callbacks). All four runs reported clean copy integrity and GDMA counters, and each restored "
            "the pinned IQTEL2 baseline with radio off. The validated +86 reference arms also completed the same mapped "
            "epoch. This establishes repeatability for the +87 image across reset order and the two enrolled specimens; "
            "it does not isolate destination-base shift as a cause or identify the underlying GDMA/PSRAM mechanism."
        ),
        "v4_16_0_plus87_arms": current,
        "v4_15_0_plus86_reference_arms": prior,
        "interpretation_limits": [
            "The +86 and +87 profiles change destination base and firmware image/build together, so this comparison does not isolate base shift as the cause of completion.",
            "Board replication uses the same v4.16.0 binary and build on both enrolled boards; it is not independent firmware-build replication or a population estimate.",
            "Sources are internal synthetic memory copies. No RF capture, radio reception, antenna performance, PHY behavior, or wireless stability was measured.",
            "The successful epochs establish completion and data integrity for these settings; causal attribution remains inconclusive.",
        ],
        "comparison_tool": {"path": tool.relative_to(ROOT).as_posix(), "sha256": sha256(tool)},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": args.output.resolve().relative_to(ROOT).as_posix(),
        "physical_disposition": receipt["physical_disposition"],
        "boards": sorted(PORTS),
        "reset_orders": ["RX-TX", "TX-RX"],
        "arms": len(current),
        "mapped_epoch_operations": mapped[0]["operations"],
        "mapped_epoch_crc32": mapped[0]["crc32"],
        "causal_attribution": receipt["causal_attribution"],
        "restore": [arm["restore"] for arm in current],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

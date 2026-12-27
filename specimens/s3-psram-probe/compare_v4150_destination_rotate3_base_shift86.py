#!/usr/bin/env python3
"""Revalidate the v4.15.0/+86 radio-off pair and compare it with +85."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
PAIR_ROOTS = {
    "S3-A": ROOT / (
        "evidence/physical/auxiliary/"
        "s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.15.0-shift86-board-replication"
    ),
    "S3-B": ROOT / (
        "evidence/physical/auxiliary/"
        "s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.15.0-shift86"
    ),
}
PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
PROFILE = (
    "s3-quad-psram-copybench-4.15.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate3-base-shift86-control"
)
IMAGE_SHA256 = "0563267E9C7EF61BF17A3AEA3FC4DCA3CACA2A3DD1DAF5980388D448A262AE62"
SOURCE_SHA256 = "8DD10A9B382BBEFE06F666AEFB0799193D40B1AA6CDB15B8945A373C60A31E6E"
BUILD_RECEIPT_SHA256 = "5A09E88E2E00DEBACC080D4C0D16429149D9634A971E1EF550072801C9CBAEA6"
IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)
MAPPING = "source_frame_i_to_slot_i_plus_3_after_operation_655_mod_1098_at_1084_byte_stride"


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


def validate_arm(order: str, board: str = "S3-B", pair_root: Path | None = None) -> dict:
    if board not in PORTS:
        raise ValueError(f"unsupported enrolled board: {board}")
    port = PORTS[board]
    directory = (pair_root or PAIR_ROOTS[board]) / f"dual-reset-order-{order}"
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
        raise FileNotFoundError(f"v4.15.0 {order} arm is missing: {', '.join(missing)}")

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
        or build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift86_control_instrumentation") is not True
        or build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation") is not False
        or sha256(files["build"]) != BUILD_RECEIPT_SHA256
        or run.get("build_receipt_sha256") != BUILD_RECEIPT_SHA256
    ):
        raise ValueError(f"v4.15.0 {order}: image or pinned build identity mismatch")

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
        or run.get("post_canary_destination_base_shift_bytes") != 86
        or run.get("destination_base_shift_scope") != "mapped_trial_1_only"
        or run.get("copy_integrity_result") != "PASS"
    ):
        raise ValueError(f"v4.15.0 {order}: run identity, configuration, disposition, or radio state mismatch")

    setup = run.get("setup", {})
    if (
        setup.get("operations") != 5920
        or setup.get("baseline_operations") != 1099
        or setup.get("reset_sequence_order") != order
        or setup.get("post_reset_destination_rotation") != 3
        or setup.get("destination_rotation_scope") != "post_canary_only"
        or setup.get("post_canary_destination_base_shift_bytes") != 86
        or setup.get("destination_base_shift_scope") != "mapped_trial_1_only"
        or setup.get("destination_allocation_bytes") != 1191314
        or setup.get("radio_initialized") is not False
    ):
        raise ValueError(f"v4.15.0 {order}: setup does not match the registered configuration")

    expected_trials = [
        (0, 1099, "76505282", "sequential_1084_byte_stride_phase_cycling_psram_destination", 1099),
        (1, 5920, "1A4E76D8", MAPPING, 7020),
    ]
    trials = run.get("trials", [])
    if len(trials) != len(expected_trials):
        raise ValueError(f"v4.15.0 {order}: expected exactly two completed trials")
    for trial, expected in zip(trials, expected_trials):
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
            raise ValueError(f"v4.15.0 {order}: trial {index} integrity or mapping mismatch")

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
            for index, record in enumerate(reset_records, start=1)
        )
    ):
        raise ValueError(f"v4.15.0 {order}: selective reset records mismatch")

    snapshots = run.get("boundary_reset_hw_snapshots", [])
    canaries = run.get("boundary_internal_canaries", [])
    if (
        len(snapshots) != 4
        or any(snapshot.get("valid") is not True or snapshot.get("snapshot_error") != 0 or snapshot.get("radio_initialized") is not False for snapshot in snapshots)
        or len(canaries) != 1
        or canaries[0].get("result") != "PASS"
        or canaries[0].get("expected_crc32") != "F45CB9A4"
        or canaries[0].get("actual_crc32") != "F45CB9A4"
        or canaries[0].get("data_errors") != 0
        or canaries[0].get("radio_initialized") is not False
    ):
        raise ValueError(f"v4.15.0 {order}: hardware snapshots or internal canary mismatch")

    diagnostics = run.get("summary", {}).get("gdma_diagnostics", {})
    if (
        run.get("device_event_order") != [
            "trial:0", "boundary_snapshot:1755", "boundary_reset:1", "boundary_reset:2",
            "boundary_internal_canary", "boundary_snapshot:2854", "trial:1",
        ]
        or run.get("dual_reset_disposition") != "COMPLETED_BOTH_RESETS_AND_CANARY"
        or run.get("gdma_diagnostic_status") != "PASS"
        or len(run.get("boundary_snapshots", [])) != 2
        or [snapshot.get("current_start_attempt") for snapshot in run.get("boundary_snapshots", [])] != [1755, 2854]
        or [snapshot.get("operation_index") for snapshot in run.get("boundary_snapshots", [])] != [655, 1753]
        or diagnostics.get("application_callback_counts") != [1099, 7020]
        or diagnostics.get("rx_normal_eof_counts") != [1099, 7020]
        or diagnostics.get("rx_descriptor_error_counts") != [0, 0]
        or diagnostics.get("tx_eof_counts") != [1099, 7020]
        or diagnostics.get("tx_descriptor_error_counts") != [0, 0]
        or diagnostics.get("rx_start_failure_counts") != [0, 0]
        or diagnostics.get("tx_start_failure_counts") != [0, 0]
        or not run.get("causal_attribution", "").startswith("NOT_ESTABLISHED")
    ):
        raise ValueError(f"v4.15.0 {order}: event order or summary mismatch")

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
               for event, expected in zip(uart_trials, expected_trials))
    ):
        raise ValueError(f"v4.15.0 {order}: JSON report differs from raw UART event stream")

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
            raise ValueError(f"v4.15.0 {order}: candidate install or baseline restoration mismatch")

    throughput = run.get("summary", {}).get("dma_frame_phasecycle_gap_destination", {}).get("bytes_per_second", {})
    return {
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
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=tuple(PORTS), default="S3-B")
    parser.add_argument("--pair-root", type=Path)
    args = parser.parse_args()
    board = args.board_id
    pair_root = (args.pair_root or PAIR_ROOTS[board]).resolve()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    current = [validate_arm(order, board, pair_root) for order in ("RX-TX", "TX-RX")]
    if current[0]["mapped_trial"] != current[1]["mapped_trial"]:
        raise ValueError("v4.15.0 +86 reset-order arms disagree")

    prior = None
    peer = None
    if board == "S3-B":
        import compare_v4140_destination_rotate3_base_shift85 as v4140

        prior = [v4140.validate_arm("RX-TX"), v4140.validate_arm("TX-RX")]
        if prior[0]["mapped_trial"] != prior[1]["mapped_trial"]:
            raise ValueError("v4.14.0 +85 reset-order reference arms disagree")
        if current[0]["mapped_trial"] != prior[0]["mapped_trial"]:
            raise ValueError("+85 and +86 mapped-epoch integrity results differ")
    else:
        peer = [validate_arm(order, "S3-B", PAIR_ROOTS["S3-B"]) for order in ("RX-TX", "TX-RX")]
        if any(arm["mapped_trial"] != current[0]["mapped_trial"] for arm in peer):
            raise ValueError("S3-A and S3-B +86 mapped-epoch integrity results differ")

    tool = Path(__file__).resolve()
    receipt = {
        "schema": "s3-psram-v4150-rotate3-base-shift86-comparison/1",
        "result": "INCONCLUSIVE",
        "physical_pair_disposition": "PASS_BOTH_RESET_ORDERS",
        "causal_attribution": "NOT_ESTABLISHED",
        "scope": f"{board} {PORTS[board]}; radio-disabled internal-source to quad-PSRAM GDMA copy experiment; no RF capture or transmission",
        "configuration": {
            "board": board,
            "port": PORTS[board],
            "post_canary_destination_rotation": 3,
            "rotation_scope": "post_canary_only",
            "destination_base_shift_bytes": 86,
            "base_shift_scope": "mapped_trial_1_only",
            "mapped_epoch_operations": 5920,
            "radio_initialization": "absent",
        },
        "finding": (
            (
                "Both finalized v4.15.0/+86 arms passed the 1,099-copy baseline (CRC32 76505282), applied RX and TX "
                "channel resets in opposite orders at operation 655, passed the internal-memory canary (CRC32 F45CB9A4), "
                "and completed the mapped epoch of 5,920 operations (CRC32 1A4E76D8; 7,020 application callbacks). "
                "The validated v4.14.0/+85 reference pair completed the same mapped epoch in both reset orders. This "
                "establishes repeatability across reset order for the same-board, single-image settings; it does not "
                "isolate destination base shift as a cause or diagnose the GDMA/PSRAM mechanism."
            )
            if board == "S3-B"
            else
            "S3-A and S3-B both passed the v4.15.0/+86 baseline (CRC32 76505282), opposite RX-TX/TX-RX channel-reset orders at operation 655, internal-memory canary (CRC32 F45CB9A4), and 5,920-operation mapped epoch (CRC32 1A4E76D8; 7,020 application callbacks). This is same-image replication across the two enrolled boards; it does not isolate destination base shift as a cause or diagnose the GDMA/PSRAM mechanism."
        ),
        "v4_14_0_plus85_reference_arms": prior,
        "v4_15_0_plus86_arms": current,
        "same_image_other_board_plus86_arms": peer,
        "interpretation_limits": (
            [
                "The +85 and +86 profiles each use one physical board and one firmware image; reversing reset order is not independent board or image replication.",
                "The comparison changes destination base shift and firmware profile/build together, so it does not isolate a root cause.",
                "All source data are internal synthetic memory copies. No RF, radio acquisition, antenna, PHY, throughput or wireless-stability claim follows.",
            ]
            if board == "S3-B"
            else [
                "Both boards ran the same +86 binary and build; this adds board replication but not independent firmware-build replication.",
                "Two enrolled specimens do not represent the ESP32-S3 population or other board layouts.",
                "All source data are internal synthetic memory copies. No RF, radio acquisition, antenna, PHY, throughput or wireless-stability claim follows.",
            ]
        ),
        "comparison_tool": {"path": tool.relative_to(ROOT).as_posix(), "sha256": sha256(tool)},
    }
    output = pair_root / "dual-reset-order-RX-TX" / "destination-base-shift-comparison.json"
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": output.relative_to(ROOT).as_posix(),
        "comparison_result": receipt["result"],
        "physical_pair_disposition": receipt["physical_pair_disposition"],
        "baseline_crc32": current[0]["baseline"]["crc32"],
        "mapped_epoch_operations": current[0]["mapped_trial"]["operations"],
        "mapped_epoch_crc32": current[0]["mapped_trial"]["crc32"],
        "reset_orders": [arm["reset_order"] for arm in current],
        "restore": [arm["restore"] for arm in current],
        "causal_attribution": receipt["causal_attribution"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

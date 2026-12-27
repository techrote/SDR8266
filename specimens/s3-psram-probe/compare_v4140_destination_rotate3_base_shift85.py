#!/usr/bin/env python3
"""Revalidate the v4.13.1/+84 and v4.14.0/+85 radio-off PSRAM evidence pair."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
PAIR_ROOT = ROOT / (
    "evidence/physical/auxiliary/"
    "s3-psram-copybench-20261202-v4.14.0-final-host-fix"
)
PROFILE = (
    "s3-quad-psram-copybench-4.14.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate3-base-shift85-control"
)
IMAGE_SHA256 = "7647C03239BB6447A08F004502C0E382DD1F57CB5573E5787B799C4D44570307"
SOURCE_SHA256 = "028426637D68AB881CD1ED1D6FABAC8A98195AAFF17E110D8CEF92003B207892"
IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
BUILD_RECEIPT_SHA256 = "F1B87B1BEB09B2F91C38472BBDECA6CE5B1EA9017D02EBC2C52B01D89280874C"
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


def validate_arm(order: str) -> dict:
    board, port = "S3-B", "COM27"
    directory = PAIR_ROOT / f"dual-reset-order-{order}"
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
        raise FileNotFoundError(f"v4.14.0 {order} arm is missing: {', '.join(missing)}")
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
        or build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift85_control_instrumentation") is not True
        or build.get("boundary_dual_reset_extended_epoch_post_canary_destination_rotate3_base_shift84_control_instrumentation") is not False
        or sha256(files["build"]) != BUILD_RECEIPT_SHA256
        or run.get("build_receipt_sha256") != BUILD_RECEIPT_SHA256
    ):
        raise ValueError(f"v4.14.0 {order}: image or pinned build identity mismatch")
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
        or run.get("post_canary_destination_base_shift_bytes") != 85
        or run.get("destination_base_shift_scope") != "mapped_trial_1_only"
        or run.get("copy_integrity_result") != "PASS"
    ):
        raise ValueError(f"v4.14.0 {order}: run identity, configuration, disposition, or radio state mismatch")
    setup = run.get("setup", {})
    if (
        setup.get("operations") != 5920
        or setup.get("baseline_operations") != 1099
        or setup.get("reset_sequence_order") != order
        or setup.get("post_reset_destination_rotation") != 3
        or setup.get("destination_rotation_scope") != "post_canary_only"
        or setup.get("post_canary_destination_base_shift_bytes") != 85
        or setup.get("destination_base_shift_scope") != "mapped_trial_1_only"
        or setup.get("destination_allocation_bytes") != 1191313
        or setup.get("radio_initialized") is not False
    ):
        raise ValueError(f"v4.14.0 {order}: setup does not match the registered configuration")
    trials = run.get("trials", [])
    expected_trials = [
        (0, 1099, "76505282", "sequential_1084_byte_stride_phase_cycling_psram_destination", 1099),
        (1, 5920, "1A4E76D8", MAPPING, 7020),
    ]
    if len(trials) != len(expected_trials):
        raise ValueError(f"v4.14.0 {order}: expected exactly two completed trials")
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
            raise ValueError(f"v4.14.0 {order}: trial {index} integrity or mapping mismatch")
    expected_channels = order.split("-")
    reset_records = run.get("boundary_reset_records", [])
    if (
        len(reset_records) != 2
        or [r.get("selected_reset_channel") for r in reset_records] != expected_channels
        or any(
            r.get("result") != "PASS"
            or r.get("reset_sequence_order") != order
            or r.get("reset_sequence_step") != i
            or r.get("reset_api_attempted") is not True
            or r.get("reset_api_calls") != 1
            or r.get("reset_error") != 0
            or r.get("current_start_attempt") != 1755
            or r.get("operation_index") != 655
            or r.get("dma_may_be_active_before") is not False
            or r.get("dma_may_be_active_after") is not False
            for i, r in enumerate(reset_records, start=1)
        )
    ):
        raise ValueError(f"v4.14.0 {order}: selective reset records mismatch")
    snapshots = run.get("boundary_reset_hw_snapshots", [])
    canaries = run.get("boundary_internal_canaries", [])
    if (
        len(snapshots) != 4
        or any(s.get("valid") is not True or s.get("snapshot_error") != 0 or s.get("radio_initialized") is not False for s in snapshots)
        or len(canaries) != 1
        or canaries[0].get("result") != "PASS"
        or canaries[0].get("expected_crc32") != "F45CB9A4"
        or canaries[0].get("actual_crc32") != "F45CB9A4"
        or canaries[0].get("data_errors") != 0
        or canaries[0].get("radio_initialized") is not False
    ):
        raise ValueError(f"v4.14.0 {order}: hardware snapshots or internal canary mismatch")
    diagnostics = run.get("summary", {}).get("gdma_diagnostics", {})
    if (
        run.get("device_event_order") != [
            "trial:0", "boundary_snapshot:1755", "boundary_reset:1", "boundary_reset:2",
            "boundary_internal_canary", "boundary_snapshot:2854", "trial:1",
        ]
        or run.get("dual_reset_disposition") != "COMPLETED_BOTH_RESETS_AND_CANARY"
        or run.get("gdma_diagnostic_status") != "PASS"
        or len(run.get("boundary_snapshots", [])) != 2
        or [s.get("current_start_attempt") for s in run.get("boundary_snapshots", [])] != [1755, 2854]
        or [s.get("operation_index") for s in run.get("boundary_snapshots", [])] != [655, 1753]
        or diagnostics.get("application_callback_counts") != [1099, 7020]
        or diagnostics.get("rx_normal_eof_counts") != [1099, 7020]
        or diagnostics.get("rx_descriptor_error_counts") != [0, 0]
        or diagnostics.get("tx_eof_counts") != [1099, 7020]
        or diagnostics.get("tx_descriptor_error_counts") != [0, 0]
        or diagnostics.get("rx_start_failure_counts") != [0, 0]
        or diagnostics.get("tx_start_failure_counts") != [0, 0]
        or not run.get("causal_attribution", "").startswith("NOT_ESTABLISHED")
    ):
        raise ValueError(f"v4.14.0 {order}: event order or summary mismatch")
    events = uart_events(files["uart"])
    uart_resets = [event for event in events if event.get("type") == "boundary_reset"]
    uart_canaries = [event for event in events if event.get("type") == "boundary_internal_canary"]
    uart_trials = [event for event in events if event.get("type") == "trial"]
    if (
        [r.get("selected_reset_channel") for r in uart_resets] != expected_channels
        or uart_resets != reset_records
        or uart_canaries != canaries
        or len(uart_trials) != 2
        or any(u.get("actual_crc32") != expected[2] or u.get("operations") != expected[1] for u, expected in zip(uart_trials, expected_trials))
    ):
        raise ValueError(f"v4.14.0 {order}: JSON report differs from raw UART event stream")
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
            raise ValueError(f"v4.14.0 {order}: candidate installation or baseline restoration mismatch")
    return {
        "reset_order": order,
        "result": "PASS",
        "radio": "OFF",
        "baseline": {"operations": 1099, "crc32": "76505282"},
        "mapped_trial": {"operations": 5920, "crc32": "1A4E76D8", "callbacks": 7020, "mapping": MAPPING},
        "reset_sequence": expected_channels,
        "internal_canary": {"result": "PASS", "crc32": "F45CB9A4"},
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
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import compare_v4131_destination_rotate3_base_shift84 as v4131

    prior = [v4131.validate_arm("TX-RX"), v4131.validate_arm("RX-TX")]
    current = [validate_arm("TX-RX"), validate_arm("RX-TX")]
    for arm in prior:
        timeout = arm["timeout"]
        if (
            timeout["global_start_attempt"] != 1753
            or timeout["trial_operation_index"] != 652
            or timeout["source_offset_bytes"] != 12624
            or timeout["destination_offset_bytes"] != 706768
            or timeout["destination_address"] != "0x3C0DD17C"
            or timeout["destination_phase_mod32"] != 28
        ):
            raise ValueError("corrected v4.13.1 timeout does not match the preserved +84 signature")
    if prior[0]["timeout"] != prior[1]["timeout"]:
        raise ValueError("corrected v4.13.1 timeout differs by reset order")
    predecessor = ROOT / (
        "evidence/physical/auxiliary/"
        "s3-psram-copybench-20261202-v4.13.1-corrected-base-shift84-retry1"
    )
    prior_paths = [predecessor / f"dual-reset-order-{order}" / "copy-benchmark.json" for order in ("TX-RX", "RX-TX")]
    shifted = []
    for p in prior_paths:
        run = read_json(p)
        event = run.get("expected_boundary_timeout_record", {})
        shifted.append({
            "address": event.get("dst_address"),
            "phase_mod32": event.get("dst_phase_mod32"),
            "logical_operation": event.get("operation_index"),
            "source_offset_bytes": event.get("src_offset"),
            "destination_offset_bytes": event.get("dst_offset"),
        })
    if shifted[0] != shifted[1]:
        raise ValueError("corrected +84 arms do not share the same timeout signature")
    prior = {
        "result": "INCONCLUSIVE",
        "scope": "same-board +84 predecessor pair; timeout before reset/canary",
        "orders": prior,
        "observed_signature": shifted[0],
    }
    if current[0]["mapped_trial"] != current[1]["mapped_trial"]:
        raise ValueError("v4.14.0 reset orders differ in mapped-trial results")
    tool = Path(__file__).resolve()
    receipt = {
        "schema": "s3-psram-v4140-rotate3-base-shift85-comparison/1",
        "result": "INCONCLUSIVE",
        "physical_pair_disposition": "PASS_BOTH_RESET_ORDERS",
        "causal_attribution": "NOT_ESTABLISHED",
        "scope": "S3-B COM27; radio-disabled internal-source to quad-PSRAM GDMA copy experiment; no RF capture or transmission",
        "configuration": {
            "board": "S3-B",
            "port": "COM27",
            "post_canary_destination_rotation": 3,
            "rotation_scope": "post_canary_only",
            "destination_base_shift_bytes": 85,
            "base_shift_scope": "mapped_trial_1_only",
            "mapped_epoch_operations": 5920,
            "radio_initialization": "absent",
        },
        "finding": (
            "Both finalized v4.14.0/+85 arms passed the 1,099-copy baseline (CRC32 76505282), applied the two "
            "channel resets in opposite orders at operation 655, passed the internal-memory canary (CRC32 F45CB9A4), "
            "and completed the mapped epoch of 5,920 operations (CRC32 1A4E76D8; 7,020 application callbacks). "
            "The corrected v4.13.1/+84 pair instead timed out before reset at operation 652 / slot 652 / source "
            "offset 12,624 / destination offset 706,768 / address 0x3C0DD17C / phase 28. A +85 address at the "
            "same logical offset would be 0x3C0DD17D / phase 29; the +85 run progressed past that location and "
            "completed. This is an observed intervention-associated difference, not proof that the one-byte shift "
            "caused the change or a diagnosis of the GDMA/PSRAM mechanism."
        ),
        "v4_13_1_plus84_predecessor": prior,
        "v4_14_0_plus85_arms": current,
        "interpretation_limits": [
            "One physical board and one finalized firmware image per base-shift setting; order reversal does not supply independent board or image replication.",
            "The +84 arms stop before either reset or the canary, so reset-order effects are unobservable in that setting.",
            "The comparison changes destination base shift and the firmware profile/build together; the result does not isolate a root cause.",
            "All source data are internal synthetic memory copies. No RF, radio acquisition, antenna, PHY, throughput or wireless-stability claim follows.",
        ],
        "comparison_tool": {"path": tool.relative_to(ROOT).as_posix(), "sha256": sha256(tool)},
    }
    output = PAIR_ROOT / "dual-reset-order-RX-TX" / "destination-base-shift-comparison.json"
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

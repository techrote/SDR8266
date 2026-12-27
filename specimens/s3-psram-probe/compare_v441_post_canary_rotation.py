#!/usr/bin/env python3
"""Validate and compare the v4.4.1 post-canary destination-rotation arms."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
AUX = ROOT / "evidence" / "physical" / "auxiliary"
PROFILE = (
    "s3-quad-psram-copybench-4.4.1-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate1-control"
)
IMAGE_SHA256 = "B492AEF74E6EFFB18094B6C6F0AE4CE221E770F08CAA9C94ADACBE5F65E1C558"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
BUILD_RECEIPT = ROOT / "specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.4.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-post-canary-destination-rotate1-control.json"
BUILD_IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
CANARY_CRC32 = "F45CB9A4"
COPY_CRC32 = "76505282"
SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest().upper()


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def uart_events(path: Path) -> list[dict]:
    events: list[dict] = []
    for number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        envelope = json.loads(raw)
        line = envelope.get("line") if isinstance(envelope, dict) else None
        if not isinstance(line, str) or not line.startswith("MCOPY "):
            continue
        try:
            event = json.loads(line[6:])
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid MCOPY JSON at UART line {number}") from exc
        if isinstance(event, dict):
            events.append(event)
    return events


def validate_arm(directory: Path, *, board: str, port: str, order: str) -> dict:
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
    channels = order.split("-")
    firmware_sha = digest(files["firmware"])
    if (firmware_sha != IMAGE_SHA256 or build.get("sha256") != IMAGE_SHA256 or
            build.get("profile") != PROFILE or build.get("idf_commit") != BUILD_IDF_COMMIT or
            build.get("radio_initialization") != "absent" or
            build.get("target") != "esp32s3" or build.get("psram_mode") != "quad" or
            build.get("psram_clock_mhz") != 40 or
            run.get("build_receipt_sha256") != digest(files["build"])):
        raise ValueError(f"{board}/{order} firmware or build identity mismatch")

    if (run.get("board_id") != board or run.get("port") != port or
            run.get("dual_reset_order") != order or run.get("result") != "INCONCLUSIVE" or
            run.get("experiment_outcome") != "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3513" or
            run.get("expected_boundary_timeout") is not True or
            run.get("copy_integrity_result") != "INCONCLUSIVE" or
            run.get("firmware_info", {}).get("radio_initialized") is not False or
            run.get("safeinfo_before") != SAFEINFO or run.get("safeinfo_after") != SAFEINFO):
        raise ValueError(f"{board}/{order} disposition, identity, or radio-off state mismatch")

    setup = run.get("setup", {})
    summary = run.get("summary", {})
    if (setup.get("operations") != 5920 or setup.get("bytes") != 6227120 or
            setup.get("baseline_operations") != 1099 or
            setup.get("reset_sequence_order") != order or
            setup.get("global_boundary_attempts") != [1755, 2854] or
            setup.get("post_reset_destination_rotation") != 1 or
            setup.get("destination_rotation_scope") != "post_canary_only" or
            summary.get("timed_out_attempt") != 3513 or
            summary.get("completed_mapped_operations_before_timeout") != 2412 or
            summary.get("post_reset_internal_canary") != "PASS"):
        raise ValueError(f"{board}/{order} setup or summary does not match the registered arm")

    trials = run.get("trials", [])
    if (len(trials) != 1 or trials[0].get("trial") != 0 or
            trials[0].get("result") != "PASS" or trials[0].get("operations") != 1099 or
            trials[0].get("actual_crc32") != COPY_CRC32 or
            trials[0].get("data_errors") != 0 or trials[0].get("guards_ok") is not True):
        raise ValueError(f"{board}/{order} baseline trial did not pass")

    resets = run.get("boundary_reset_records", [])
    if len(resets) != 2:
        raise ValueError(f"{board}/{order} must contain two guarded reset records")
    for step, (record, channel) in enumerate(zip(resets, channels), 1):
        expected_mask = 1 if channel == "RX" else 2
        if (record.get("result") != "PASS" or record.get("reset_sequence_step") != step or
                record.get("reset_sequence_order") != order or
                record.get("selected_reset_channel") != channel or
                record.get("selected_mask") != expected_mask or
                record.get("reset_api_calls") != 1 or record.get("reset_error") != 0 or
                record.get("radio_initialized") is not False):
            raise ValueError(f"{board}/{order} reset {step} is not the guarded {channel} reset")

    canaries = run.get("boundary_internal_canaries", [])
    if (len(canaries) != 1 or canaries[0].get("result") != "PASS" or
            canaries[0].get("bytes") != 1052 or
            canaries[0].get("actual_crc32") != CANARY_CRC32 or
            canaries[0].get("selected_reset_channel") != channels[1] or
            canaries[0].get("radio_initialized") is not False):
        raise ValueError(f"{board}/{order} internal-SRAM canary did not pass")

    hardware_snapshots = run.get("boundary_reset_hw_snapshots", [])
    stages = ("before_step1", "after_step1", "before_step2", "after_step2")
    if len(hardware_snapshots) != len(stages):
        raise ValueError(f"{board}/{order} must contain four reset hardware snapshots")
    for snapshot, stage in zip(hardware_snapshots, stages):
        if (snapshot.get("stage") != stage or snapshot.get("valid") is not True or
                snapshot.get("snapshot_error") != 0 or
                snapshot.get("rx_link_parked") != 1 or snapshot.get("tx_link_parked") != 1 or
                snapshot.get("radio_initialized") is not False):
            raise ValueError(f"{board}/{order} reset snapshot {stage} failed validation")

    boundaries = run.get("boundary_snapshots", [])
    if len(boundaries) != 2:
        raise ValueError(f"{board}/{order} must contain both planned boundary snapshots")
    for boundary, attempt, prior, operation in zip(
        boundaries, (1755, 2854), (1754, 2853), (655, 1753)
    ):
        gdma = boundary.get("gdma_snapshot", {})
        if (boundary.get("current_start_attempt") != attempt or
                boundary.get("global_prior_completions") != prior or
                boundary.get("operation_index") != operation or
                boundary.get("reset_sequence_order") != order or
                boundary.get("radio_initialized") is not False or
                gdma.get("snapshot_error") != 0 or gdma.get("fsm_state") != 1 or
                gdma.get("rx_link_parked") != 1 or gdma.get("tx_link_parked") != 1 or
                gdma.get("rx_descriptor_error_count") != 0 or
                gdma.get("tx_descriptor_error_count") != 0):
            raise ValueError(f"{board}/{order} boundary snapshot at {attempt} is incomplete")

    timeout = run.get("expected_boundary_timeout_record", {})
    gdma = timeout.get("gdma_snapshot", {})
    expected_timeout = {
        "operation_index": 2412,
        "destination_slot": 215,
        "src_offset": 23144,
        "dst_offset": 233060,
        "dst_address": "0x3C0696BC",
        "dst_phase_mod32": 28,
        "bytes": 1052,
        "application_callbacks": 3512,
        "callback_timeout_ms": 5000,
    }
    if (any(timeout.get(key) != value for key, value in expected_timeout.items()) or
            gdma.get("rx_start_attempt_count") != 3513 or
            gdma.get("tx_start_attempt_count") != 3513 or
            gdma.get("rx_normal_eof_count") != 3512 or gdma.get("tx_eof_count") != 3512 or
            gdma.get("fsm_state") != 3 or gdma.get("rx_link_parked") != 0 or
            gdma.get("tx_link_parked") != 1 or
            gdma.get("rx_descriptor_error_count") != 0 or
            gdma.get("tx_descriptor_error_count") != 0 or
            gdma.get("extmem_reject_status") != "0x0"):
        raise ValueError(f"{board}/{order} timeout signature differs from the measured v4.4.1 arm")

    events = uart_events(files["uart"])
    uart_timeout = next((event for event in events if event.get("type") == "error" and
                         event.get("stage") == "dma_completion_timeout"), None)
    if (uart_timeout is None or any(uart_timeout.get(key) != value for key, value in
                                    (("operation_index", 2412), ("destination_slot", 215),
                                     ("src_offset", 23144), ("dst_offset", 233060),
                                     ("dst_address", "0x3C0696BC"),
                                     ("dst_phase_mod32", 28)))):
        raise ValueError(f"{board}/{order} raw UART timeout does not match the receipt")
    if run.get("device_event_order") != [
        "trial:0", "boundary_snapshot:1755", "boundary_reset:1", "boundary_reset:2",
        "boundary_internal_canary", "boundary_snapshot:2854", "boundary_dual_reset_timeout:3513",
    ]:
        raise ValueError(f"{board}/{order} event sequence differs from the registered boundary plan")

    for receipt, image_sha in ((flashed, IMAGE_SHA256), (restored, BASELINE_SHA256)):
        if (receipt.get("result") != "PASS" or receipt.get("board_id") != board or
                receipt.get("port") != port or receipt.get("rom_identity_verified") is not True or
                receipt.get("app_write_verified") is not True or
                receipt.get("post_flash_status_verified") is not True or
                receipt.get("image_sha256") != image_sha or
                receipt.get("safeinfo_reply") != SAFEINFO or
                receipt.get("backup_performed") is not False):
            raise ValueError(f"{board}/{order} install/restore identity or radio-off check failed")

    relative = directory.relative_to(ROOT).as_posix()
    return {
        "board_id": board,
        "port": port,
        "reset_order": order,
        "result": "INCONCLUSIVE",
        "baseline": {"result": "PASS", "operations": 1099, "crc32": COPY_CRC32},
        "reset_channels": channels,
        "internal_canary": {"result": "PASS", "bytes": 1052, "crc32": CANARY_CRC32},
        "timeout": {
            "global_start_attempt": 3513,
            "trial_operation_index": 2412,
            "destination_slot": 215,
            "source_offset_bytes": 23144,
            "destination_offset_bytes": 233060,
            "destination_address": "0x3C0696BC",
            "destination_phase_mod32": 28,
            "length_bytes": 1052,
            "callbacks_and_rx_tx_eof_count": 3512,
            "rx_tx_start_count": 3513,
            "fsm_state": 3,
            "rx_link_parked": 0,
            "tx_link_parked": 1,
            "descriptor_errors": 0,
            "external_memory_reject": False,
        },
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


def build_summary() -> dict:
    roots = (
        (AUX / "s3-psram-copybench-20261202-v4.4.1-post-canary-slot-rotation-control"
         / "dual-reset-order-RX-TX", "S3-B", "COM27", "RX-TX"),
        (AUX / "s3-psram-copybench-20261202-v4.4.1-post-canary-slot-rotation-control-txrx"
         / "dual-reset-order-TX-RX", "S3-B", "COM27", "TX-RX"),
        (AUX / "s3-psram-copybench-20261202-v4.4.1-s3a-replication-txrx"
         / "dual-reset-order-TX-RX", "S3-A", "COM16", "TX-RX"),
    )
    arms = [validate_arm(root, board=board, port=port, order=order)
            for root, board, port, order in roots]
    v431_path = AUX / "s3-psram-copybench-20261202-v4.3.1-three-arm-replication-comparison.json"
    v431 = read_json(v431_path)
    old = v431.get("comparison", {})
    if (v431.get("candidate_sha256") != "8EF636A5FD9709DA7E400A770AFFC69A3A01E9E245B92C20C1AE838BFB6793FE" or
            old.get("timeout_signature_identical_across_all_arms") is not True or
            old.get("destination_slot") != 215 or old.get("destination_offset_bytes") != 233060 or
            old.get("source_offset_bytes") != 24196 or old.get("trial_operation_index") != 2413 or
            old.get("current_start_attempt") != 3514):
        raise ValueError("the accepted v4.3.1 comparison is missing its registered timeout signature")

    # The earlier v4.4.0 global-rotation arm timed out before its reset/canary
    # boundary, so it is recorded only as contextual UART evidence.
    v440_dir = AUX / "s3-psram-copybench-20261202-v4.4.0-slot-rotation-control-attempt02/dual-reset-order-RX-TX"
    v440_uart = v440_dir / "copy-benchmark.uart.jsonl"
    v440_timeout = next((event for event in uart_events(v440_uart)
                         if event.get("type") == "error" and
                         event.get("stage") == "dma_completion_timeout"), None)
    if (v440_timeout is None or v440_timeout.get("operation_index") != 654 or
            v440_timeout.get("destination_slot") != 655 or
            v440_timeout.get("dst_address") != "0x3C0DDDDC"):
        raise ValueError("the contextual v4.4.0 pre-canary timeout signature changed")

    first = arms[0]["timeout"]
    if any(arm["timeout"] != first for arm in arms[1:]):
        raise ValueError("the three v4.4.1 arms do not share one timeout signature")

    return {
        "schema": "s3-psram-v4.4.1-post-canary-rotation-comparison/1",
        "result": "INCONCLUSIVE",
        "comparison_disposition": "ROTATED_DESTINATION_SIGNATURE_REPLICATED_ACROSS_RESET_ORDER_AND_TWO_SPECIMENS",
        "candidate_profile": PROFILE,
        "candidate_sha256": IMAGE_SHA256,
        "build_receipt_sha256": digest(BUILD_RECEIPT),
        "build_idf_commit": BUILD_IDF_COMMIT,
        "baseline_sha256": BASELINE_SHA256,
        "target": "ESP32-S3; quad PSRAM at 40 MHz; pinned ESP-IDF 5.5.5 / selective-reset GDMA v3.6",
        "radio_initialization": "absent",
        "rf_commands": [],
        "arms": arms,
        "v431_control": {
            "comparison_receipt": v431_path.relative_to(ROOT).as_posix(),
            "comparison_receipt_sha256": digest(v431_path),
            "global_start_attempt": 3514,
            "trial_operation_index": 2413,
            "destination_slot": 215,
            "source_offset_bytes": 24196,
            "destination_offset_bytes": 233060,
            "destination_address": "0x3C0696BC",
            "destination_phase_mod32": 28,
        },
        "v440_context": {
            "uart_jsonl": (v440_dir / "copy-benchmark.uart.jsonl").relative_to(ROOT).as_posix(),
            "uart_jsonl_sha256": digest(v440_uart),
            "classification": "PRE_CANARY_GLOBAL_ROTATION_RUN; not part of the accepted v4.4.1 comparison",
            "trial_operation_index": 654,
            "destination_slot": 655,
            "destination_address": "0x3C0DDDDC",
            "destination_phase_mod32": 28,
        },
        "comparison": {
            "accepted_v441_arms": len(arms),
            "specimens": ["S3-A/COM16", "S3-B/COM27"],
            "both_reset_orders_tested_on_s3b": True,
            "s3a_reset_order": "TX-RX",
            "same_v441_timeout_across_all_arms": True,
            "reset_order_difference_observed": False,
            "v431_to_v441_trial_operation_delta": -1,
            "v431_to_v441_global_start_attempt_delta": -1,
            "source_offset_delta_bytes": -1052,
            "destination_slot_unchanged": True,
            "destination_relative_offset_unchanged": True,
            "destination_absolute_address_unchanged": True,
            "destination_phase_unchanged": True,
            "source_offset_or_fixed_attempt_count_is_less_likely": True,
            "causal_mechanism_established": False,
            "copy_integrity_after_timeout": "INCONCLUSIVE",
        },
        "interpretation": (
            "All three accepted v4.4.1 radio-off arms passed the 1,099-copy CRC baseline, "
            "the two separately guarded channel resets, the internal-SRAM canary, and the "
            "second boundary snapshot. The S3-B RX-TX and TX-RX arms and one S3-A TX-RX "
            "replication then timed out at the same mapped destination: operation 2,412, "
            "slot 215, relative offset 233,060, address 0x3C0696BC, phase 28. Compared with "
            "the accepted v4.3.1 arms, source offset changes by -1,052 bytes and both the "
            "operation index and global start attempt move by -1, while the destination "
            "slot and address remain fixed. The signature is therefore more consistent "
            "with a destination-mapping association than with one particular source offset "
            "or a fixed cumulative attempt count. This is localization evidence, not proof: "
            "the experiment does not isolate destination address, slot metadata, cache-line "
            "interaction, or another coupled effect. The mapped transfer never completes, "
            "so copy integrity remains INCONCLUSIVE. The earlier v4.4.0 global-rotation run "
            "stalled before its canary boundary and is contextual only. All three v4.4.1 "
            "candidate installs and app-only IQTEL2 restores passed identity and radio-off "
            "checks; no RF command was issued."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path,
        default=AUX / "s3-psram-copybench-20261202-v4.4.1-post-canary-slot-rotation-control/rotation-comparison.json",
    )
    parser.add_argument(
        "--overwrite", action="store_true",
        help="replace only the derived summary after its validation logic changes; raw arm evidence is never changed",
    )
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() and not args.overwrite:
        raise FileExistsError(f"refusing to overwrite comparison evidence: {output}")
    summary = build_summary()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "result": summary["result"],
        "disposition": summary["comparison_disposition"],
        "output": output.relative_to(ROOT).as_posix(),
        "arms": len(summary["arms"]),
        "same_timeout": summary["comparison"]["same_v441_timeout_across_all_arms"],
        "causal_mechanism_established": summary["comparison"]["causal_mechanism_established"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

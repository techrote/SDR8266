#!/usr/bin/env python3
"""Validate the S3-B radio-off v4.18 equal-phase address discriminator."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
BOARD_PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
PROFILE = (
    "s3-quad-psram-copybench-4.18.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate3-runtime-phase-address-84-85-116-117-control"
)
IMAGE_SHA256 = "B654D668869834DBA943E56B42815F7F196ED7FAB6D7C8E0355A08124195DC4C"
BUILD_RECEIPT_SHA256 = "53AFB753E68871C5991973D636161DD4C0FF83570107D34E6E8686F4E96B5AF3"
IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)
DESTINATION_ALLOCATION_BYTES = 1_191_345
BASELINE_CRC32 = "76505282"
MAPPED_CRC32 = "1A4E76D8"
CANARY_CRC32 = "F45CB9A4"

ARMS = (
    ("S3-B", "RX-TX", 84, "s3-psram-copybench-20261202-v418-84-casefold-fix/runtime-shift-84-RX-TX", "timeout"),
    ("S3-B", "RX-TX", 116, "s3-psram-copybench-20261202-v418-matrix-S3B-RXTX/runtime-shift-116-RX-TX", "timeout"),
    ("S3-B", "RX-TX", 85, "s3-psram-copybench-20261202-v418-matrix-S3B-RXTX/runtime-shift-85-RX-TX", "complete"),
    ("S3-B", "RX-TX", 117, "s3-psram-copybench-20261202-v418-matrix-S3B-RXTX/runtime-shift-117-RX-TX", "complete"),
    ("S3-B", "TX-RX", 84, "s3-psram-copybench-20261202-v418-matrix-S3B-TXRX/runtime-shift-84-TX-RX", "timeout"),
    ("S3-B", "TX-RX", 116, "s3-psram-copybench-20261202-v418-matrix-S3B-TXRX/runtime-shift-116-TX-RX", "timeout"),
    ("S3-B", "TX-RX", 85, "s3-psram-copybench-20261202-v418-matrix-S3B-TXRX/runtime-shift-85-TX-RX", "complete"),
    ("S3-B", "TX-RX", 117, "s3-psram-copybench-20261202-v418-matrix-S3B-TXRX/runtime-shift-117-TX-RX", "complete"),
    ("S3-A", "RX-TX", 84, "s3-psram-copybench-20261202-v418-matrix-S3A-RXTX/runtime-shift-84-RX-TX", "timeout"),
    ("S3-A", "RX-TX", 116, "s3-psram-copybench-20261202-v418-matrix-S3A-RXTX/runtime-shift-116-RX-TX", "timeout"),
    ("S3-A", "RX-TX", 85, "s3-psram-copybench-20261202-v418-matrix-S3A-RXTX/runtime-shift-85-RX-TX", "complete"),
    ("S3-A", "RX-TX", 117, "s3-psram-copybench-20261202-v418-matrix-S3A-RXTX/runtime-shift-117-RX-TX", "complete"),
    ("S3-A", "TX-RX", 84, "s3-psram-copybench-20261202-v418-matrix-S3A-TXRX/runtime-shift-84-TX-RX", "timeout"),
    ("S3-A", "TX-RX", 116, "s3-psram-copybench-20261202-v418-matrix-S3A-TXRX/runtime-shift-116-TX-RX", "timeout"),
    ("S3-A", "TX-RX", 85, "s3-psram-copybench-20261202-v418-matrix-S3A-TXRX/runtime-shift-85-TX-RX", "complete"),
    ("S3-A", "TX-RX", 117, "s3-psram-copybench-20261202-v418-matrix-S3A-TXRX/runtime-shift-117-TX-RX", "complete"),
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


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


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


def trial_signature(trial: dict) -> tuple:
    return (
        trial.get("trial"), trial.get("result"), trial.get("operations"),
        trial.get("actual_crc32"), trial.get("expected_crc32"),
        trial.get("application_callbacks"), trial.get("data_errors"),
        trial.get("guards_ok"),
    )


def event_signature(event: dict) -> tuple:
    return (
        event.get("operation_index"), event.get("destination_slot"),
        event.get("src_offset"), event.get("dst_offset"),
        str(event.get("dst_address", "")).lower(), event.get("dst_phase_mod32"),
        event.get("application_callbacks"), event.get("type"), event.get("stage"),
        event.get("trial"), event.get("radio_initialized"),
    )


def validate_arm(board: str, order: str, shift: int, relative_directory: str, expected: str) -> dict:
    require(board in BOARD_PORTS and order in {"RX-TX", "TX-RX"},
            f"unsupported board/reset order: {board}/{order}")
    port = BOARD_PORTS[board]
    directory = ROOT / "evidence" / "physical" / "auxiliary" / relative_directory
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
        raise FileNotFoundError(f"v4.18 +{shift} arm is missing: {', '.join(missing)}")

    run, build, flashed, restored = (
        read_json(files[name]) for name in ("run", "build", "flash", "restore")
    )
    build_sha = sha256(files["build"])
    require(sha256(files["firmware"]) == IMAGE_SHA256, f"+{shift}: firmware hash mismatch")
    require(build_sha == BUILD_RECEIPT_SHA256, f"+{shift}: build-receipt hash mismatch")
    require(
        build.get("sha256") == IMAGE_SHA256
        and build.get("profile") == PROFILE
        and build.get("idf_commit") == IDF_COMMIT
        and build.get("target") == "esp32s3"
        and build.get("flash_size") == "4MB"
        and build.get("psram_mode") == "quad"
        and build.get("psram_clock_mhz") == 40
        and build.get("radio_initialization") == "absent"
        and build.get("runtime_phase_address_discriminator_84_85_116_117_control_instrumentation") is True,
        f"+{shift}: pinned v4.18 build identity mismatch",
    )
    require(
        run.get("board_id") == board
        and run.get("port") == port
        and run.get("mode") == "phasecycle-gap32-source1-rotate8-1084"
        and run.get("image_sha256") == IMAGE_SHA256
        and run.get("build_receipt_sha256") == BUILD_RECEIPT_SHA256
        and run.get("dual_reset_order") == order
        and run.get("runtime_destination_base_shift_bytes") == shift
        and run.get("runtime_phase_address_discriminator_84_85_116_117_control_instrumentation") is True
        and run.get("destination_base_shift_scope") == "mapped_trial_1_only"
        and run.get("post_canary_destination_base_shift_bytes") == shift
        and run.get("post_reset_destination_rotation") == 3
        and run.get("destination_rotation_scope") == "post_canary_only"
        and run.get("firmware_info", {}).get("profile") == PROFILE
        and run.get("firmware_info", {}).get("radio_initialized") is False
        and run.get("runtime_destination_shift_ack") == f"DSTSHIFT OK bytes={shift} allocation_slack_bytes=117"
        and run.get("safeinfo_before") == SAFEINFO
        and run.get("safeinfo_after") == SAFEINFO
        and run.get("rf_commands_sent", []) == [],
        f"+{shift}: run identity, setting acknowledgement, or radio state mismatch",
    )
    setup = run.get("setup", {})
    base_text = setup.get("mapped_trial_1_destination_base_address")
    require(
        isinstance(base_text, str) and base_text.lower().startswith("0x"),
        f"+{shift}: missing effective mapped-trial destination base",
    )
    try:
        effective_base = int(base_text, 16)
    except ValueError as exc:
        raise ValueError(f"+{shift}: invalid effective destination base") from exc
    target_address = effective_base + 706_768
    target_phase = target_address % 32
    require(
        setup.get("operations") == 5920
        and setup.get("baseline_operations") == 1099
        and setup.get("destination_stride_bytes") == 1084
        and setup.get("destination_origin_mod32") == 24
        and setup.get("destination_allocation_bytes") == DESTINATION_ALLOCATION_BYTES
        and setup.get("destination_allocation_shift_slack_bytes") == 117
        and setup.get("post_canary_destination_base_shift_bytes") == shift
        and setup.get("destination_base_shift_scope") == "mapped_trial_1_only"
        and setup.get("destination_base_shift_selection") == "runtime_operator_command"
        and setup.get("reset_sequence_order") == order
        and setup.get("post_reset_destination_rotation") == 3
        and setup.get("radio_initialized") is False
        and target_phase == (28 if shift in {84, 116} else 29),
        f"+{shift}: effective address, fixed allocation, phase, or workload mismatch",
    )
    require(
        flashed.get("result") == "PASS"
        and flashed.get("board_id") == board
        and flashed.get("port") == port
        and flashed.get("chip") == "ESP32-S3"
        and flashed.get("image_sha256") == IMAGE_SHA256
        and flashed.get("post_flash_status_verified") is True
        and flashed.get("safeinfo_reply", "").startswith("SAFEINFO radio=off "),
        f"+{shift}: identity-bound candidate flash or radio-off admission failed",
    )
    require(
        restored.get("result") == "PASS"
        and restored.get("board_id") == board
        and restored.get("port") == port
        and restored.get("chip") == "ESP32-S3"
        and restored.get("image_sha256") == BASELINE_SHA256
        and restored.get("post_flash_status_verified") is True
        and restored.get("safeinfo_reply", "").startswith("SAFEINFO radio=off "),
        f"+{shift}: IQTEL2 restore or radio-off verification failed",
    )

    trials = run.get("trials", [])
    if expected == "timeout":
        require(
            run.get("result") == "INCONCLUSIVE"
            and run.get("experiment_outcome") == "BOUNDARY_DUAL_RESET_TIMEOUT_AT_1753"
            and run.get("expected_boundary_timeout") is True
            and run.get("copy_integrity_result") == "INCONCLUSIVE"
            and run.get("summary", {}).get("timeout_signature_validated") is True
            and run.get("summary", {}).get("timed_out_attempt") == 1753
            and run.get("summary", {}).get("completed_mapped_operations_before_timeout") == 652
            and len(trials) == 1
            and trial_signature(trials[0]) == (0, "PASS", 1099, BASELINE_CRC32, BASELINE_CRC32, 1099, 0, True),
            f"+{shift}: expected validated pre-reset timeout after baseline PASS",
        )
        error = run.get("expected_boundary_timeout_record", {})
        gdma = error.get("gdma_snapshot", {})
        require(
            error.get("type") == "error"
            and error.get("stage") == "dma_completion_timeout"
            and error.get("trial") == 1
            and error.get("operation_index") == 652
            and error.get("destination_slot") == 652
            and error.get("src_offset") == 12624
            and error.get("dst_offset") == 706768
            and str(error.get("dst_address", "")).lower() == f"0x{target_address:x}"
            and error.get("dst_phase_mod32") == target_phase
            and error.get("application_callbacks") == 1751
            and error.get("radio_initialized") is False
            and run.get("gdma_diagnostic_status") == "INCONCLUSIVE"
            and gdma.get("rx_normal_eof_count") == 1751
            and gdma.get("tx_eof_count") == 1751
            and gdma.get("rx_start_attempt_count") == 1752
            and gdma.get("tx_start_attempt_count") == 1752
            and gdma.get("rx_abnormal_eof_count") == 0
            and gdma.get("rx_descriptor_error_count") == 0
            and gdma.get("tx_descriptor_error_count") == 0
            and gdma.get("rx_link_parked") == 0
            and gdma.get("tx_link_parked") == 1
            and gdma.get("rx_mount_result") == 0
            and gdma.get("tx_mount_result") == 0
            and gdma.get("extmem_reject_raw") == "0x0"
            and gdma.get("extmem_reject_status") == "0x0"
            and gdma.get("extmem_reject_address") == "0x0"
            and run.get("boundary_reset_records") == []
            and run.get("boundary_internal_canaries") == []
            and run.get("summary", {}).get("post_reset_internal_canary") == "NOT-RUN",
            f"+{shift}: timeout signature or reset/canary scope mismatch",
        )
        disposition = "REGISTERED_TIMEOUT_REPRODUCED"
    elif expected == "complete":
        require(
            run.get("result") == "PASS"
            and run.get("experiment_outcome") == "BOUNDARY_DUAL_RESET_EPOCH_COMPLETED"
            and run.get("copy_integrity_result") == "PASS"
            and run.get("gdma_diagnostic_status") == "PASS"
            and run.get("expected_boundary_timeout") is False
            and len(trials) == 2
            and tuple(map(trial_signature, trials)) == (
                (0, "PASS", 1099, BASELINE_CRC32, BASELINE_CRC32, 1099, 0, True),
                (1, "PASS", 5920, MAPPED_CRC32, MAPPED_CRC32, 7020, 0, True),
            ),
            f"+{shift}: expected two-trial mapped epoch did not pass",
        )
        require(
            all(trial.get("prefix_canary_errors") == 0
                and trial.get("trailing_canary_errors") == 0
                and trial.get("radio_initialized") is False for trial in trials),
            f"+{shift}: trial guards or radio state failed",
        )
        resets = run.get("boundary_reset_records", [])
        require(
            len(resets) == 2
            and [reset.get("selected_reset_channel") for reset in resets] == order.split("-")
            and all(reset.get("result") == "PASS"
                    and reset.get("reset_sequence_order") == order
                    and reset.get("reset_sequence_step") == index
                    and reset.get("reset_api_attempted") is True
                    and reset.get("reset_api_calls") == 1
                    and reset.get("reset_error") == 0
                    and reset.get("current_start_attempt") == 1755
                    and reset.get("operation_index") == 655
                    and reset.get("dma_may_be_active_before") is False
                    and reset.get("dma_may_be_active_after") is False
                    and reset.get("radio_initialized") is False
                    for index, reset in enumerate(resets, start=1)),
            f"+{shift}: ordered reset records differ",
        )
        canaries = run.get("boundary_internal_canaries", [])
        require(
            len(canaries) == 1
            and canaries[0].get("result") == "PASS"
            and canaries[0].get("selected_reset_channel") == order.split("-")[1]
            and canaries[0].get("expected_crc32") == CANARY_CRC32
            and canaries[0].get("actual_crc32") == CANARY_CRC32
            and canaries[0].get("data_errors") == 0
            and canaries[0].get("radio_initialized") is False,
            f"+{shift}: post-reset internal canary failed",
        )
        snapshots = run.get("boundary_reset_hw_snapshots", [])
        require(
            len(snapshots) == 4
            and [item.get("stage") for item in snapshots] ==
                ["before_step1", "after_step1", "before_step2", "after_step2"]
            and all(item.get("valid") is True
                    and item.get("snapshot_error") == 0
                    and item.get("rx_link_parked") == 1
                    and item.get("tx_link_parked") == 1
                    and item.get("radio_initialized") is False for item in snapshots),
            f"+{shift}: guarded reset-state snapshots did not all validate",
        )
        require(
            run.get("device_event_order") == [
                "trial:0", "boundary_snapshot:1755", "boundary_reset:1",
                "boundary_reset:2", "boundary_internal_canary",
                "boundary_snapshot:2854", "trial:1",
            ],
            f"+{shift}: mapped epoch event ordering differs",
        )
        boundary_snapshots = run.get("boundary_snapshots", [])
        require(
            len(boundary_snapshots) == 2
            and [(item.get("current_start_attempt"), item.get("selected_reset_channel"))
                 for item in boundary_snapshots] == [(1755, order.split("-")[0]),
                                                     (2854, order.split("-")[1])]
            and all(item.get("radio_initialized") is False for item in boundary_snapshots),
            f"+{shift}: boundary snapshot order differs",
        )
        disposition = "PASS_TWO_TRIAL_EPOCH"
    else:
        raise ValueError(f"+{shift}: unknown expected disposition {expected!r}")

    events = uart_events(files["uart"])
    uart_setup = next((event for event in events if event.get("type") == "setup"), None)
    uart_trials = [event for event in events if event.get("type") == "trial"]
    require(
        uart_setup is not None
        and uart_setup.get("destination_allocation_bytes") == DESTINATION_ALLOCATION_BYTES
        and uart_setup.get("destination_allocation_shift_slack_bytes") == 117
        and uart_setup.get("destination_base_shift_selection") == "runtime_operator_command"
        and uart_setup.get("post_canary_destination_base_shift_bytes") == shift
        and uart_setup.get("mapped_trial_1_destination_base_address") == base_text
        and uart_setup.get("radio_initialized") is False
        and [trial_signature(event) for event in uart_trials] ==
            [trial_signature(trial) for trial in trials],
        f"+{shift}: UART setup/trial records differ from the host receipt",
    )
    uart_errors = [event for event in events if event.get("type") == "error"]
    if expected == "timeout":
        require(len(uart_errors) == 1
                and event_signature(uart_errors[0]) == event_signature(error),
                f"+{shift}: UART timeout differs from validated host receipt")
    else:
        uart_resets = [event for event in events if event.get("type") == "boundary_reset"]
        uart_canaries = [event for event in events if event.get("type") == "boundary_internal_canary"]
        require(
            not uart_errors
            and len(uart_resets) == 2
            and [event.get("selected_reset_channel") for event in uart_resets] == order.split("-")
            and len(uart_canaries) == 1
            and uart_canaries[0].get("actual_crc32") == CANARY_CRC32
            and uart_canaries[0].get("radio_initialized") is False,
            f"+{shift}: raw UART reset/canary sequence differs from receipt",
        )

    return {
        "board": board,
        "port": port,
        "runtime_shift_bytes": shift,
        "reset_order": order,
        "target_trial1_operation652_address": f"0x{target_address:x}",
        "target_phase_mod32": target_phase,
        "disposition": disposition,
        "result": run["result"],
        "experiment_outcome": run["experiment_outcome"],
        "timeout_dma_diagnostic": ({
            "rx_normal_eofs": error["gdma_snapshot"]["rx_normal_eof_count"],
            "tx_eofs": error["gdma_snapshot"]["tx_eof_count"],
            "rx_starts": error["gdma_snapshot"]["rx_start_attempt_count"],
            "tx_starts": error["gdma_snapshot"]["tx_start_attempt_count"],
            "rx_link_parked": error["gdma_snapshot"]["rx_link_parked"],
            "tx_link_parked": error["gdma_snapshot"]["tx_link_parked"],
            "descriptor_errors": 0,
            "extmem_reject_raw": error["gdma_snapshot"]["extmem_reject_raw"],
            "extmem_reject_address": error["gdma_snapshot"]["extmem_reject_address"],
        } if expected == "timeout" else None),
        "trials": [
            {key: trial.get(key) for key in (
                "trial", "result", "operations", "actual_crc32", "expected_crc32",
                "application_callbacks", "data_errors", "guards_ok", "bytes_per_second",
            )}
            for trial in trials
        ],
        "boundary_reset_channels": [record.get("selected_reset_channel")
                                     for record in run.get("boundary_reset_records", [])],
        "internal_canary_crc32": (run.get("boundary_internal_canaries") or [{}])[0].get("actual_crc32"),
        "image_sha256": IMAGE_SHA256,
        "restored_iqtel2_sha256": BASELINE_SHA256,
        "restore": "PASS_RADIO_OFF",
        "evidence_directory": directory.relative_to(ROOT).as_posix(),
    }


def compare_equal_phase_pairs(arms: list[dict]) -> dict:
    by_shift = {arm["runtime_shift_bytes"]: arm for arm in arms}
    pairs = ((84, 116), (85, 117))
    output = []
    for lower, upper in pairs:
        first, second = by_shift[lower], by_shift[upper]
        address_delta = int(second["target_trial1_operation652_address"], 16) - int(
            first["target_trial1_operation652_address"], 16)
        require(address_delta == 32, f"+{lower}/+{upper}: target addresses are not 32 bytes apart")
        require(first["target_phase_mod32"] == second["target_phase_mod32"],
                f"+{lower}/+{upper}: target modulo-32 phase changed")
        require(first["disposition"] == second["disposition"],
                f"+{lower}/+{upper}: equal-phase outcomes differ")
        output.append({
            "offsets_bytes": [lower, upper],
            "target_addresses": [first["target_trial1_operation652_address"],
                                 second["target_trial1_operation652_address"]],
            "absolute_address_delta_bytes": address_delta,
            "target_phase_mod32": first["target_phase_mod32"],
            "disposition_at_both_addresses": first["disposition"],
        })
    require(by_shift[84]["disposition"] == "REGISTERED_TIMEOUT_REPRODUCED"
            and by_shift[116]["disposition"] == "REGISTERED_TIMEOUT_REPRODUCED"
            and by_shift[85]["disposition"] == "PASS_TWO_TRIAL_EPOCH"
            and by_shift[117]["disposition"] == "PASS_TWO_TRIAL_EPOCH",
            "v4.18 physical phase/outcome pattern does not match the registered matrix")
    return {
        "equal_phase_pairs": output,
        "phase28_outcome": "REGISTERED_TIMEOUT_AT_ATTEMPT_1753",
        "phase29_outcome": "PASS_TWO_TRIAL_5920_OPERATION_EPOCH",
        "assessment": "ADDRESS_MOD32_ASSOCIATION; MECHANISM_NOT_ESTABLISHED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path,
        default=ROOT / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.18-runtime-phase-address-discriminator.json",
    )
    args = parser.parse_args()
    arms = [validate_arm(*spec) for spec in ARMS]
    timeout_diagnostics = [arm["timeout_dma_diagnostic"] for arm in arms
                           if arm["disposition"] == "REGISTERED_TIMEOUT_REPRODUCED"]
    require(len(timeout_diagnostics) == 8 and
            all(item == timeout_diagnostics[0] for item in timeout_diagnostics),
            "the eight preregistered timeouts do not share the same DMA snapshot signature")
    matrices = []
    for board in ("S3-A", "S3-B"):
        for order in ("RX-TX", "TX-RX"):
            matrix_arms = [arm for arm in arms
                           if arm["board"] == board and arm["reset_order"] == order]
            require(len(matrix_arms) == 4,
                    f"{board}/{order}: v4.18 matrix does not contain all four offsets")
            matrix = compare_equal_phase_pairs(matrix_arms)
            matrix.update({"board": board, "port": BOARD_PORTS[board], "reset_order": order})
            matrices.append(matrix)
    pairs = {
        "board_reset_order_matrices": matrices,
        "phase28_outcome": "REGISTERED_TIMEOUT_AT_ATTEMPT_1753",
        "phase29_outcome": "PASS_TWO_TRIAL_5920_OPERATION_EPOCH",
        "assessment": "ADDRESS_MOD32_ASSOCIATION; MECHANISM_NOT_ESTABLISHED",
    }
    tool_path = Path(__file__).resolve()
    receipt = {
        "schema": "s3-psram-v418-runtime-phase-address-discriminator/2",
        "result": "INCONCLUSIVE",
        "physical_disposition": (
            "BOTH_BOARDS_BOTH_RESET_ORDERS_PHASE28_TIMEOUT_AT_+84_AND_+116; "
            "PHASE29_TWO_TRIAL_EPOCH_PASS_AT_+85_AND_+117"
        ),
        "causal_attribution": pairs["assessment"],
        "scope": (
            "S3-A/COM16 and S3-B/COM27; radio-off internal-source to quad-PSRAM GDMA copy; "
            "RX-TX and TX-RX boundary reset orders; no RF capture or transmission"
        ),
        "configuration": {
            "firmware_profile": PROFILE,
            "image_sha256": IMAGE_SHA256,
            "build_receipt_sha256": BUILD_RECEIPT_SHA256,
            "idf_commit": IDF_COMMIT,
            "runtime_offsets_bytes": [84, 85, 116, 117],
            "fixed_destination_allocation_bytes": DESTINATION_ALLOCATION_BYTES,
            "fixed_destination_allocation_shift_slack_bytes": 117,
            "destination_stride_bytes": 1084,
            "destination_origin_mod32": 24,
            "post_canary_destination_rotation": 3,
            "rotation_scope": "post_canary_only",
            "boards": BOARD_PORTS,
            "reset_orders": ["RX-TX", "TX-RX"],
            "mapped_epoch_operations": 5920,
            "radio_initialization": "absent",
        },
        "finding": (
            "The same v4.18 image and fixed 1,191,345-byte destination allocation produced the same phase/outcome "
            "pattern in all four board-by-reset-order matrices. On both S3 boards and in both reset orders, +84 and "
            "+116 produced the validated attempt-1,753 timeout at modulo-32 target phase 28, with their operation-652 "
            "target addresses 32 bytes apart. In those eight timeout arms, the 1,099-operation baseline passed but "
            "mapped-copy integrity remains inconclusive because no arm reached reset. +85 and +117 completed the "
            "5,920-operation epoch at modulo-32 phase 29, also at addresses 32 bytes apart, in all eight remaining "
            "arms. Each completed arm passed the baseline, both guarded ordered resets, the internal canary, and the "
            "mapped epoch CRC. The association repeats across the enrolled board/order matrix; it still does not "
            "separate low-address phase from other 32-byte-periodic hardware effects or establish population-wide "
            "behavior. All 16 candidate writes and IQTEL2 restores passed, and every run ended radio off."
        ),
        "pairs": pairs,
        "timeout_dma_snapshot_signature": timeout_diagnostics[0],
        "arms": arms,
        "limitations": [
            "The matrix covers only the two enrolled development boards and these two configured reset orders.",
            "The +84 and +116 arms stop before reset/canary and have no mapped-trial integrity result.",
            "An outcome that repeats for addresses 32 bytes apart supports a modulo-32 association, but cannot distinguish alignment phase from other 32-byte-periodic internal/GDMA/PSRAM behavior.",
            "Results apply to this image, per-board allocator placement, firmware/IDF patch, and radio-disabled internal-memory source workload; no RF properties were measured.",
        ],
        "implementation_retries": [
            {
                "evidence": "evidence/physical/auxiliary/s3-psram-copybench-20261202-phasecycle-gap32-source1-rotate8-1084-v4.18.0-runtime-phase-address-shift84-RX-TX",
                "disposition": "FLASH_TOOL_ADMISSION_REJECTED_BEFORE_BENCHMARK; baseline restore PASS",
            },
            {
                "evidence": "evidence/physical/auxiliary/s3-psram-copybench-20261202-v418-admission-retry/runtime-shift-84-RX-TX",
                "disposition": "HOST_RUNNER_REJECTED_V4.18_PROFILE_BEFORE_BENCHMARK; baseline restore PASS",
            },
            {
                "evidence": "evidence/physical/auxiliary/s3-psram-copybench-20261202-v418-runner-retry/runtime-shift-84-RX-TX",
                "disposition": "SETUP_ALLOCATION_DIAGNOSTIC_CAUGHT_87_VS_117_BYTE_MISMATCH_BEFORE_MAPPED_COPY; baseline restore PASS",
            },
            {
                "evidence": "evidence/physical/auxiliary/s3-psram-copybench-20261202-v418-allocation-fix/runtime-shift-84-RX-TX",
                "disposition": "MATCHING_TIMEOUT_ADDRESS_WAS_CASE_MISMATCHED_BY_HOST_CLASSIFIER; wrapper rejected receipt; baseline restore PASS",
            },
        ],
        "comparison_tool": {"path": tool_path.relative_to(ROOT).as_posix(), "sha256": sha256(tool_path)},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": args.output.resolve().relative_to(ROOT).as_posix(),
        "arms": len(arms),
        "board_reset_order_matrices": len(matrices),
        "registered_timeouts": sum(arm["disposition"] == "REGISTERED_TIMEOUT_REPRODUCED" for arm in arms),
        "completed_epochs": sum(arm["disposition"] == "PASS_TWO_TRIAL_EPOCH" for arm in arms),
        "all_restored_radio_off": all(arm["restore"] == "PASS_RADIO_OFF" for arm in arms),
        "causal_attribution": receipt["causal_attribution"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"v4.18 comparison failed: {exc}", file=sys.stderr)
        raise SystemExit(1)

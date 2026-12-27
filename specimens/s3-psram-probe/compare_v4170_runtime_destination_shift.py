#!/usr/bin/env python3
"""Validate the radio-off v4.17 runtime destination-offset matrix."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
PROFILE = (
    "s3-quad-psram-copybench-4.17.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate3-runtime-base-shift84-87-control"
)
IMAGE_SHA256 = "236BB9E6FF05100D261371BD1B9FCA36E98D9F93E538DC7D2D2F4DE89D8AF134"
BUILD_RECEIPT_SHA256 = "4B33386C06A0D21B4AB44AAB6EFD1CEB565584E79DAAB4C646F3C197F1D2DFC3"
IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)
MAPPING = "source_frame_i_to_slot_i_plus_3_after_operation_655_mod_1098_at_1084_byte_stride"
ATTEMPTS = (
    (11, "S3-B", 84, "TX-RX", "timeout"),
    (12, "S3-B", 85, "TX-RX", "complete"),
    (13, "S3-B", 86, "TX-RX", "complete"),
    (14, "S3-B", 87, "TX-RX", "complete"),
    (15, "S3-B", 85, "RX-TX", "complete"),
    (16, "S3-A", 85, "TX-RX", "complete"),
    (17, "S3-A", 85, "RX-TX", "complete"),
    (18, "S3-A", 84, "TX-RX", "timeout"),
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
    events: list[dict] = []
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        envelope = json.loads(raw)
        line = envelope.get("line") if isinstance(envelope, dict) else None
        if isinstance(line, str) and line.startswith("MCOPY "):
            event = json.loads(line[6:])
            if isinstance(event, dict):
                events.append(event)
    return events


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def trial_signature(trial: dict) -> tuple:
    return (
        trial.get("trial"),
        trial.get("result"),
        trial.get("operations"),
        trial.get("actual_crc32"),
        trial.get("expected_crc32"),
        trial.get("application_callbacks"),
        trial.get("data_errors"),
        trial.get("guards_ok"),
    )


def validate_arm(attempt: int, board: str, shift: int, order: str, expected: str) -> dict:
    if board not in PORTS or order not in {"RX-TX", "TX-RX"}:
        raise ValueError(f"unsupported board/reset order: {board}/{order}")
    port = PORTS[board]
    directory = (
        ROOT
        / "evidence/physical/auxiliary"
        / f"s3-psram-copybench-20261202-v4.17-attempt{attempt}"
        / f"runtime-shift-{shift}-{order}"
    )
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
        raise FileNotFoundError(f"v4.17 attempt {attempt} is missing: {', '.join(missing)}")

    run, build, flashed, restored = (
        read_json(files[name]) for name in ("run", "build", "flash", "restore")
    )
    require(sha256(files["firmware"]) == IMAGE_SHA256, f"attempt {attempt}: candidate image hash mismatch")
    require(sha256(files["build"]) == BUILD_RECEIPT_SHA256, f"attempt {attempt}: build receipt hash mismatch")
    require(
        build.get("sha256") == IMAGE_SHA256
        and build.get("profile") == PROFILE
        and build.get("idf_commit") == IDF_COMMIT
        and build.get("target") == "esp32s3"
        and build.get("flash_size") == "4MB"
        and build.get("psram_mode") == "quad"
        and build.get("psram_clock_mhz") == 40
        and build.get("radio_initialization") == "absent"
        and build.get("runtime_destination_base_shift_84_87_control_instrumentation") is True,
        f"attempt {attempt}: pinned build identity mismatch",
    )
    require(
        run.get("board_id") == board
        and run.get("port") == port
        and run.get("mode") == "phasecycle-gap32-source1-rotate8-1084"
        and run.get("image_sha256") == IMAGE_SHA256
        and run.get("build_receipt_sha256") == BUILD_RECEIPT_SHA256
        and run.get("dual_reset_order") == order
        and run.get("runtime_destination_base_shift_bytes") == shift
        and run.get("destination_base_shift_scope") == "mapped_trial_1_only"
        and run.get("post_canary_destination_base_shift_bytes") == shift
        and run.get("post_reset_destination_rotation") == 3
        and run.get("destination_rotation_scope") == "post_canary_only"
        and run.get("firmware_info", {}).get("profile") == PROFILE
        and run.get("firmware_info", {}).get("radio_initialized") is False
        and run.get("runtime_destination_shift_ack") == f"DSTSHIFT OK bytes={shift} allocation_slack_bytes=87"
        and run.get("safeinfo_before") == SAFEINFO
        and run.get("safeinfo_after") == SAFEINFO
        and run.get("rf_commands_sent", []) == [],
        f"attempt {attempt}: run identity, runtime offset, or radio state mismatch",
    )

    setup = run.get("setup", {})
    require(
        setup.get("operations") == 5920
        and setup.get("baseline_operations") == 1099
        and setup.get("destination_stride_bytes") == 1084
        and setup.get("destination_origin_mod32") == 24
        and setup.get("destination_allocation_bytes") == 1191315
        and setup.get("destination_allocation_shift_slack_bytes") == 87
        and setup.get("post_canary_destination_base_shift_bytes") == shift
        and setup.get("destination_base_shift_scope") == "mapped_trial_1_only"
        and setup.get("destination_base_shift_selection") == "runtime_operator_command"
        and setup.get("reset_sequence_order") == order
        and setup.get("post_reset_destination_rotation") == 3
        and setup.get("radio_initialized") is False,
        f"attempt {attempt}: runtime configuration or fixed allocation mismatch",
    )

    trials = run.get("trials", [])
    if expected == "complete":
        require(
            run.get("result") == "PASS"
            and run.get("experiment_outcome") == "BOUNDARY_DUAL_RESET_EPOCH_COMPLETED"
            and run.get("copy_integrity_result") == "PASS"
            and run.get("gdma_diagnostic_status") == "PASS"
            and len(trials) == 2,
            f"attempt {attempt}: expected completed two-trial epoch",
        )
        expected_trials = (
            (0, "PASS", 1099, "76505282", "76505282", 1099, 0, True),
            (1, "PASS", 5920, "1A4E76D8", "1A4E76D8", 7020, 0, True),
        )
        require(
            tuple(trial_signature(trial) for trial in trials) == expected_trials,
            f"attempt {attempt}: trial integrity/callback results mismatch",
        )
        require(
            all(
                trial.get("prefix_canary_errors") == 0
                and trial.get("trailing_canary_errors") == 0
                and trial.get("radio_initialized") is False
                for trial in trials
            ),
            f"attempt {attempt}: guard or radio-state check failed",
        )

        expected_channels = order.split("-")
        resets = run.get("boundary_reset_records", [])
        require(
            len(resets) == 2
            and [record.get("selected_reset_channel") for record in resets] == expected_channels
            and all(
                record.get("result") == "PASS"
                and record.get("reset_sequence_order") == order
                and record.get("reset_sequence_step") == index
                and record.get("reset_api_attempted") is True
                and record.get("reset_api_calls") == 1
                and record.get("reset_error") == 0
                and record.get("current_start_attempt") == 1755
                and record.get("operation_index") == 655
                and record.get("dma_may_be_active_before") is False
                and record.get("dma_may_be_active_after") is False
                and record.get("radio_initialized") is False
                for index, record in enumerate(resets, start=1)
            ),
            f"attempt {attempt}: ordered reset records mismatch",
        )
        canaries = run.get("boundary_internal_canaries", [])
        require(
            len(canaries) == 1
            and canaries[0].get("result") == "PASS"
            and canaries[0].get("expected_crc32") == "F45CB9A4"
            and canaries[0].get("actual_crc32") == "F45CB9A4"
            and canaries[0].get("data_errors") == 0
            and canaries[0].get("radio_initialized") is False
            and run.get("dual_reset_disposition") == "COMPLETED_BOTH_RESETS_AND_CANARY"
            and run.get("summary", {}).get("causal_attribution") == "NOT_ESTABLISHED",
            f"attempt {attempt}: boundary canary/reset or causal metadata mismatch",
        )
        record = {
            "attempt": attempt,
            "board": board,
            "port": port,
            "runtime_shift_bytes": shift,
            "reset_order": order,
            "disposition": "PASS_TWO_TRIAL_EPOCH",
            "mapped_epoch_operations": 5920,
            "mapped_epoch_crc32": "1A4E76D8",
            "boundary_resets": expected_channels,
            "canary_crc32": "F45CB9A4",
            "mapped_bytes_per_second": trials[1].get("bytes_per_second"),
        }
    elif expected == "timeout":
        require(
            run.get("result") == "INCONCLUSIVE"
            and run.get("experiment_outcome") == "BOUNDARY_DUAL_RESET_TIMEOUT_AT_1753"
            and run.get("expected_boundary_timeout") is True
            and run.get("copy_integrity_result") == "INCONCLUSIVE"
            and run.get("gdma_diagnostic_status") == "INCONCLUSIVE"
            and len(trials) == 1,
            f"attempt {attempt}: expected registered mapped-trial timeout",
        )
        require(
            trial_signature(trials[0]) == (0, "PASS", 1099, "76505282", "76505282", 1099, 0, True),
            f"attempt {attempt}: baseline trial mismatch before timeout",
        )
        error = run.get("expected_boundary_timeout_record", {})
        require(
            run.get("summary", {}).get("timeout_signature_validated") is True
            and run.get("summary", {}).get("timed_out_attempt") == 1753
            and run.get("summary", {}).get("completed_mapped_operations_before_timeout") == 652
            and error.get("type") == "error"
            and error.get("stage") == "dma_completion_timeout"
            and error.get("trial") == 1
            and error.get("operation_index") == 652
            and error.get("destination_slot") == 652
            and error.get("dst_offset") == 706768
            and error.get("dst_address") == "0x3C0DD17C"
            and error.get("dst_phase_mod32") == 28
            and error.get("application_callbacks") == 1751
            and error.get("radio_initialized") is False,
            f"attempt {attempt}: preregistered +84 timeout signature mismatch",
        )
        require(
            run.get("boundary_reset_records") == []
            and run.get("boundary_internal_canaries") == []
            and run.get("summary", {}).get("post_reset_internal_canary") == "NOT-RUN",
            f"attempt {attempt}: timeout unexpectedly crossed the reset/canary boundary",
        )
        record = {
            "attempt": attempt,
            "board": board,
            "port": port,
            "runtime_shift_bytes": shift,
            "reset_order": order,
            "disposition": "REGISTERED_TIMEOUT_REPRODUCED",
            "timeout_attempt": 1753,
            "mapped_operations_completed": 652,
            "destination_offset": 706768,
            "destination_address": "0x3C0DD17C",
            "destination_phase_mod32": 28,
        }
    else:
        raise ValueError(f"attempt {attempt}: unknown expected disposition {expected!r}")

    events = uart_events(files["uart"])
    uart_setup = next((event for event in events if event.get("type") == "setup"), None)
    uart_trials = [event for event in events if event.get("type") == "trial"]
    uart_resets = [event for event in events if event.get("type") == "boundary_reset"]
    uart_canaries = [event for event in events if event.get("type") == "boundary_internal_canary"]
    uart_errors = [event for event in events if event.get("type") == "error"]
    require(
        uart_setup is not None
        and uart_setup.get("operations") == 5920
        and uart_setup.get("reset_sequence_order") == order
        and uart_setup.get("post_canary_destination_base_shift_bytes") == shift
        and uart_setup.get("destination_allocation_shift_slack_bytes") == 87
        and uart_setup.get("radio_initialized") is False,
        f"attempt {attempt}: raw UART setup differs from JSON configuration",
    )
    require(
        [trial_signature(event) for event in uart_trials] == [trial_signature(trial) for trial in trials],
        f"attempt {attempt}: JSON trial results do not match raw UART events",
    )
    require(uart_resets == run.get("boundary_reset_records", []), f"attempt {attempt}: UART reset events mismatch")
    require(uart_canaries == run.get("boundary_internal_canaries", []), f"attempt {attempt}: UART canary events mismatch")
    if expected == "timeout":
        require(
            len(uart_errors) == 1
            and uart_errors[0] == run.get("expected_boundary_timeout_record"),
            f"attempt {attempt}: JSON timeout differs from raw UART error event",
        )
    else:
        require(not uart_errors, f"attempt {attempt}: unexpected UART error event")

    for receipt, expected_image in ((flashed, IMAGE_SHA256), (restored, BASELINE_SHA256)):
        require(
            receipt.get("result") == "PASS"
            and receipt.get("board_id") == board
            and receipt.get("port") == port
            and receipt.get("chip") == "ESP32-S3"
            and receipt.get("flash_bytes") == 4194304
            and receipt.get("rom_identity_verified") is True
            and receipt.get("app_write_verified") is True
            and receipt.get("post_flash_status_verified") is True
            and receipt.get("image_sha256") == expected_image
            and receipt.get("safeinfo_reply") == SAFEINFO
            and receipt.get("backup_performed") is False,
            f"attempt {attempt}: identity-bound flash or radio-off restore receipt mismatch",
        )

    record["restore"] = "PASS_RADIO_OFF"
    record["evidence"] = {
        "directory": directory.relative_to(ROOT).as_posix(),
        "copy_benchmark_sha256": sha256(files["run"]),
        "uart_jsonl_sha256": sha256(files["uart"]),
        "firmware_sha256": sha256(files["firmware"]),
        "build_receipt_sha256": sha256(files["build"]),
        "candidate_flash_receipt_sha256": sha256(files["flash"]),
        "baseline_restore_receipt_sha256": sha256(files["restore"]),
    }
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "evidence/physical/auxiliary/s3-psram-copybench-20261202-v4.17-runtime-offset-cross-board-comparison.json",
    )
    args = parser.parse_args()

    arms = [validate_arm(*attempt) for attempt in ATTEMPTS]
    completed = [arm for arm in arms if arm["disposition"] == "PASS_TWO_TRIAL_EPOCH"]
    timeouts = [arm for arm in arms if arm["disposition"] == "REGISTERED_TIMEOUT_REPRODUCED"]
    require(len(completed) == 6 and len(timeouts) == 2, "v4.17 matrix does not contain the registered 6/2 outcome split")
    require(
        {(arm["board"], arm["reset_order"]) for arm in completed if arm["runtime_shift_bytes"] == 85}
        == {(board, order) for board in PORTS for order in ("RX-TX", "TX-RX")},
        "the +85 control does not cover both reset orders on both boards",
    )
    require(
        {(arm["board"], arm["runtime_shift_bytes"]) for arm in timeouts}
        == {(board, 84) for board in PORTS},
        "the +84 timeout was not reproduced on both boards",
    )

    tool = Path(__file__).resolve()
    receipt = {
        "schema": "s3-psram-v417-runtime-destination-shift-cross-board-comparison/1",
        "result": "INCONCLUSIVE",
        "physical_disposition": "PLUS84_REGISTERED_TIMEOUT_REPRODUCED_ON_BOTH_BOARDS; PLUS85_PASS_BOTH_ORDERS_ON_BOTH_BOARDS; PLUS86_AND_PLUS87_PASS_ON_S3_B_TX_RX",
        "causal_attribution": "DESTINATION_BYTE_OFFSET_ASSOCIATED; MODULO32_PHASE_VS_ABSOLUTE_ADDRESS_NOT_ISOLATED",
        "scope": "S3-A/COM16 and S3-B/COM27; radio-disabled internal-source to quad-PSRAM GDMA copy experiment; no RF capture or transmission",
        "configuration": {
            "firmware_profile": PROFILE,
            "image_sha256": IMAGE_SHA256,
            "build_receipt_sha256": BUILD_RECEIPT_SHA256,
            "idf_commit": IDF_COMMIT,
            "runtime_destination_offsets_bytes": [84, 85, 86, 87],
            "fixed_destination_allocation_shift_slack_bytes": 87,
            "destination_stride_bytes": 1084,
            "destination_origin_mod32": 24,
            "post_canary_destination_rotation": 3,
            "rotation_scope": "post_canary_only",
            "mapped_epoch_operations": 5920,
            "radio_initialization": "absent",
        },
        "finding": (
            "The single-image runtime-offset intervention reproduced the preregistered +84-byte mapped-trial timeout "
            "on both enrolled S3 boards: attempt 1,753, operation/slot 652, destination offset 706,768, address "
            "0x3C0DD17C, phase 28. Each +84 arm passed its 1,099-operation baseline before the timeout, and each "
            "timeout signature matched the independent receipt validator. At +85, all four board-by-reset-order arms "
            "completed both trials (1,099 and 5,920 operations), both ordered boundary resets, and the internal canary; "
            "+86 and +87 also completed on S3-B in TX-RX order. Candidate writes and app-only IQTEL2 restores passed "
            "identity checks, and every arm ended with radio off. Because runtime offset changes both the absolute "
            "destination address and its modulo-32 phase, this matrix associates the one-byte setting change with the "
            "outcome boundary but does not identify phase versus absolute-address mechanism."
        ),
        "arms": arms,
        "interpretation_limits": [
            "The two +84 arms time out before the boundary reset sequence and do not provide a completed mapped-trial integrity result.",
            "+86 and +87 have only one physical arm each, on S3-B in TX-RX order.",
            "A one-byte shift changes both absolute address and address phase; the comparison does not separate these variables.",
            "These are internal synthetic memory-to-PSRAM copies. No RF reception, transmission, antenna behavior, or regulatory property was measured.",
            "The results apply to the two enrolled boards and this image, allocator state, SDK patch, and run configuration; they are not a population estimate.",
        ],
        "comparison_tool": {"path": tool.relative_to(ROOT).as_posix(), "sha256": sha256(tool)},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": args.output.resolve().relative_to(ROOT).as_posix(),
        "physical_disposition": receipt["physical_disposition"],
        "arms": len(arms),
        "plus84_reproductions": len(timeouts),
        "completed_epochs": len(completed),
        "plus85_cross_board_order_arms": 4,
        "all_restored_radio_off": all(arm["restore"] == "PASS_RADIO_OFF" for arm in arms),
        "causal_attribution": receipt["causal_attribution"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"v4.17 comparison failed: {exc}", file=sys.stderr)
        raise SystemExit(1)

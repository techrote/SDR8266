#!/usr/bin/env python3
"""Validate and compare the v4.3.1 extended-epoch dual-reset physical pair."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
AUX = ROOT / "evidence" / "physical" / "auxiliary"
PAIR = AUX / "s3-psram-copybench-20261202-v4.3.1-extended-epoch-order-pair-attempt03"
IMAGE_SHA256 = "8EF636A5FD9709DA7E400A770AFFC69A3A01E9E245B92C20C1AE838BFB6793FE"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
COPY_CRC32 = "76505282"
CANARY_CRC32 = "F45CB9A4"
SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)
PROFILE = (
    "s3-quad-psram-copybench-4.3.1-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-control"
)
RESET_ORDERS = ("RX-TX", "TX-RX")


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


def read_uart_events(path: Path) -> list[dict]:
    events: list[dict] = []
    for line_number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        try:
            envelope = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid UART JSONL envelope at line {line_number}") from exc
        line = envelope.get("line") if isinstance(envelope, dict) else None
        if not isinstance(line, str) or not line.startswith("MCOPY "):
            continue
        try:
            event = json.loads(line[6:])
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid MCOPY JSON at UART line {line_number}") from exc
        if isinstance(event, dict):
            events.append(event)
    return events


def validate_run(run: dict, *, order: str, board: str = "S3-B", port: str = "COM27") -> dict:
    channels = order.split("-")
    if (order not in RESET_ORDERS or run.get("result") != "INCONCLUSIVE" or
            run.get("experiment_outcome") != "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3514" or
            run.get("copy_integrity_result") != "INCONCLUSIVE" or
            run.get("device_completion_result") != "STALLED_AFTER_BOUNDARY_DUAL_RESET" or
            run.get("board_id") != board or run.get("port") != port or
            run.get("dual_reset_order") != order or
            run.get("reset_mode") != "BOUNDARY_DUAL_ORDER" or
            run.get("safeinfo_before") != SAFEINFO or run.get("safeinfo_after") != SAFEINFO or
            not str(run.get("causal_attribution", "")).startswith("NOT_ESTABLISHED")):
        raise ValueError(f"S3-B/{order} identity, disposition, or radio-off contract mismatch")

    firmware_info = run.get("firmware_info", {})
    if (run.get("image_sha256") != IMAGE_SHA256 or
            firmware_info.get("profile") != PROFILE or
            firmware_info.get("radio_initialized") is not False or
            run.get("scope", "").find("no RF capture or transmission") < 0):
        raise ValueError(f"S3-B/{order} run does not identify the pinned radio-off profile")

    setup = run.get("setup", {})
    if (setup.get("operations") != 5920 or setup.get("bytes") != 6227120 or
            setup.get("baseline_operations") != 1099 or
            setup.get("reset_interval_operations") != 5920 or
            setup.get("mapping_cycle_operations") != 1099 or
            setup.get("reset_mode") != "BOUNDARY_DUAL_ORDER" or
            setup.get("reset_sequence_order") != order or
            setup.get("reset_events_planned") != 2 or
            setup.get("boundary_reset_attempt") != 1755 or
            setup.get("global_boundary_attempts") != [1755, 2854] or
            setup.get("radio_initialized") is not False):
        raise ValueError(f"S3-B/{order} setup does not match the bounded 5,920-operation plan")

    summary = run.get("summary", {})
    if (summary.get("status") != "BOUNDARY_DUAL_RESET_TIMEOUT_AT_3514" or
            summary.get("reset_mode") != "BOUNDARY_DUAL_ORDER" or
            summary.get("reset_sequence_order") != order or
            summary.get("reset_events") != 2 or summary.get("reset_api_calls") != 2 or
            summary.get("boundary_reset_attempt") != 1755 or
            summary.get("timed_out_attempt") != 3514 or
            summary.get("global_boundary_attempts_observed") != [1755, 2854] or
            summary.get("post_reset_internal_canary") != "PASS" or
            summary.get("completed_mapped_operations_before_timeout") != 2413 or
            summary.get("copy_integrity") != "INCONCLUSIVE"):
        raise ValueError(f"S3-B/{order} summary does not support the recorded inconclusive outcome")

    trials = run.get("trials", [])
    if len(trials) != 1:
        raise ValueError(f"S3-B/{order} must contain only the completed baseline trial")
    baseline = trials[0]
    if (baseline.get("trial") != 0 or baseline.get("result") != "PASS" or
            baseline.get("operations") != 1099 or baseline.get("bytes") != 1156004 or
            baseline.get("expected_crc32") != COPY_CRC32 or
            baseline.get("actual_crc32") != COPY_CRC32 or
            baseline.get("data_errors") != 0 or baseline.get("guards_ok") is not True or
            baseline.get("radio_initialized") is not False):
        raise ValueError(f"S3-B/{order} baseline trial failed copy, guard, or radio-off checks")

    reset_records = run.get("boundary_reset_records", [])
    if len(reset_records) != 2:
        raise ValueError(f"S3-B/{order} must contain exactly two reset records")
    for step, (record, channel) in enumerate(zip(reset_records, channels), start=1):
        mask = 1 if channel == "RX" else 2
        if (record.get("type") != "boundary_reset" or record.get("result") != "PASS" or
                record.get("current_start_attempt") != 1755 or
                record.get("operation_index") != 655 or record.get("trial") != 1 or
                record.get("reset_sequence_order") != order or
                record.get("reset_sequence_step") != step or
                record.get("selected_reset_channel") != channel or
                record.get("selected_mask") != mask or
                record.get("reset_selected_mask") != mask or
                record.get("reset_api_attempted") is not True or
                record.get("reset_api_calls") != 1 or record.get("reset_error") != 0 or
                record.get("dma_may_be_active_before") is not False or
                record.get("dma_may_be_active_after") is not False or
                record.get("application_callbacks_before") != 1754 or
                record.get("application_callbacks_after") != 1754 or
                record.get("radio_initialized") is not False):
            raise ValueError(f"S3-B/{order} reset step {step} is not the guarded {channel} call")

    snapshots = run.get("boundary_reset_hw_snapshots", [])
    expected_stages = ("before_step1", "after_step1", "before_step2", "after_step2")
    if len(snapshots) != len(expected_stages):
        raise ValueError(f"S3-B/{order} must contain four reset hardware snapshots")
    for snapshot, stage in zip(snapshots, expected_stages):
        if (snapshot.get("type") != "boundary_reset_hw_snapshot" or
                snapshot.get("stage") != stage or snapshot.get("valid") is not True or
                snapshot.get("snapshot_error") != 0 or
                snapshot.get("rx_link_parked") != 1 or snapshot.get("tx_link_parked") != 1 or
                snapshot.get("radio_initialized") is not False):
            raise ValueError(f"S3-B/{order} snapshot {stage} failed its parked/radio-off check")

    canaries = run.get("boundary_internal_canaries", [])
    if (len(canaries) != 1 or canaries[0].get("result") != "PASS" or
            canaries[0].get("bytes") != 1052 or
            canaries[0].get("source_memory") != "internal_dma" or
            canaries[0].get("destination_memory") != "internal_dma" or
            canaries[0].get("expected_crc32") != CANARY_CRC32 or
            canaries[0].get("actual_crc32") != CANARY_CRC32 or
            canaries[0].get("data_errors") != 0 or
            canaries[0].get("radio_initialized") is not False):
        raise ValueError(f"S3-B/{order} lacks the passing 1,052-byte internal-memory canary")

    boundary_snapshots = run.get("boundary_snapshots", [])
    if len(boundary_snapshots) != 2:
        raise ValueError(f"S3-B/{order} must contain the two planned boundary snapshots")
    for boundary, attempt, prior, op_index in zip(
        boundary_snapshots, (1755, 2854), (1754, 2853), (655, 1753)
    ):
        gdma = boundary.get("gdma_snapshot", {})
        if (boundary.get("type") != "boundary_snapshot" or
                boundary.get("current_start_attempt") != attempt or
                boundary.get("global_prior_completions") != prior or
                boundary.get("operation_index") != op_index or
                boundary.get("reset_sequence_order") != order or
                boundary.get("radio_initialized") is not False or
                gdma.get("snapshot_error") != 0 or gdma.get("fsm_state") != 1 or
                gdma.get("rx_link_parked") != 1 or gdma.get("tx_link_parked") != 1 or
                gdma.get("rx_descriptor_error_count") != 0 or
                gdma.get("tx_descriptor_error_count") != 0):
            raise ValueError(f"S3-B/{order} boundary snapshot at {attempt} is incomplete")

    timeout = run.get("expected_boundary_timeout_record", {})
    gdma = timeout.get("gdma_snapshot", {})
    if (not run.get("expected_boundary_timeout") or
            timeout.get("type") != "error" or timeout.get("stage") != "dma_completion_timeout" or
            timeout.get("trial") != 1 or timeout.get("operation_index") != 2413 or
            timeout.get("destination_slot") != 215 or timeout.get("src_offset") != 24196 or
            timeout.get("dst_offset") != 233060 or timeout.get("bytes") != 1052 or
            timeout.get("application_callbacks") != 3513 or
            timeout.get("semaphore_give_failures") != 0 or
            timeout.get("callback_timeout_ms") != 5000 or
            gdma.get("snapshot_error") != 0 or
            gdma.get("rx_normal_eof_count") != 3513 or gdma.get("tx_eof_count") != 3513 or
            gdma.get("rx_abnormal_eof_count") != 0 or
            gdma.get("rx_descriptor_error_count") != 0 or
            gdma.get("tx_descriptor_error_count") != 0 or
            gdma.get("rx_start_attempt_count") != 3514 or
            gdma.get("tx_start_attempt_count") != 3514 or
            gdma.get("rx_start_failure_count") != 0 or gdma.get("tx_start_failure_count") != 0 or
            gdma.get("fsm_state") != 3 or gdma.get("rx_link_parked") != 0 or
            gdma.get("tx_link_parked") != 1 or
            gdma.get("extmem_reject_raw") != "0x0" or
            gdma.get("extmem_reject_status") != "0x0" or
            timeout.get("radio_initialized") is not False):
        raise ValueError(f"S3-B/{order} timeout record does not match the measured GDMA stall")

    if (run.get("device_event_order") != [
            "trial:0", "boundary_snapshot:1755", "boundary_reset:1", "boundary_reset:2",
            "boundary_internal_canary", "boundary_snapshot:2854", "boundary_dual_reset_timeout:3514"
        ] or run.get("dma_channel_resets") not in ([], None)):
        raise ValueError(f"S3-B/{order} contains an unexpected event or extra channel reset")

    return {
        "board_id": board,
        "port": port,
        "reset_order": order,
        "result": "INCONCLUSIVE",
        "experiment_outcome": run["experiment_outcome"],
        "baseline": {
            "result": baseline["result"],
            "operations": baseline["operations"],
            "bytes": baseline["bytes"],
            "crc32": baseline["actual_crc32"],
        },
        "reset_api_calls": summary["reset_api_calls"],
        "reset_channels": channels,
        "reset_attempt": summary["boundary_reset_attempt"],
        "internal_canary": {
            "result": "PASS", "bytes": canaries[0]["bytes"],
            "crc32": canaries[0]["actual_crc32"],
        },
        "timeout": {
            "current_start_attempt": summary["timed_out_attempt"],
            "trial": timeout["trial"],
            "operation_index": timeout["operation_index"],
            "completed_mapped_operations_before_timeout": summary["completed_mapped_operations_before_timeout"],
            "destination_slot": timeout["destination_slot"],
            "source_offset": timeout["src_offset"],
            "destination_offset": timeout["dst_offset"],
            "length_bytes": timeout["bytes"],
            "callback_timeout_ms": timeout["callback_timeout_ms"],
            "callbacks_and_rx_tx_eof_count": timeout["application_callbacks"],
            "rx_tx_start_count": gdma["rx_start_attempt_count"],
            "fsm_state": gdma["fsm_state"],
            "rx_link_parked": gdma["rx_link_parked"],
            "tx_link_parked": gdma["tx_link_parked"],
            "descriptor_errors": 0,
            "external_memory_reject": False,
        },
    }


def validate_arm(root: Path, order: str, *, board: str = "S3-B", port: str = "COM27") -> dict:
    directory = root / f"dual-reset-order-{order}"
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
        raise FileNotFoundError(f"S3-B/{order} missing evidence: {', '.join(missing)}")

    run, build, flashed, restored = (
        read_json(files[name]) for name in ("run", "build", "flash", "restore")
    )
    firmware_sha = digest(files["firmware"])
    if (firmware_sha != IMAGE_SHA256 or build.get("sha256") != IMAGE_SHA256 or
            build.get("profile") != PROFILE or build.get("radio_initialization") != "absent" or
            build.get("target") != "esp32s3" or build.get("psram_mode") != "quad" or
            build.get("psram_clock_mhz") != 40 or
            run.get("build_receipt_sha256") != digest(files["build"])):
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
    if flashed.get("backup_performed") is not False or restored.get("backup_performed") is not False:
        raise ValueError(f"{board}/{order} flash receipts do not match the authorized no-backup run")

    uart_events = read_uart_events(files["uart"])
    uart_types = [event.get("type") for event in uart_events]
    uart_setup = next((event for event in uart_events if event.get("type") == "setup"), {})
    uart_timeout = next((event for event in uart_events
                         if event.get("type") == "error" and
                         event.get("stage") == "dma_completion_timeout"), {})
    if (uart_setup.get("operations") != 5920 or uart_setup.get("radio_initialized") is not False or
            uart_timeout.get("operation_index") != 2413 or
            uart_timeout.get("destination_slot") != 215 or
            "trial" not in uart_types or "boundary_reset" not in uart_types or
            "boundary_internal_canary" not in uart_types):
        raise ValueError(f"{board}/{order} UART transcript does not contain the setup, resets, canary, and timeout")

    validated = validate_run(run, order=order, board=board, port=port)
    relative = directory.relative_to(ROOT).as_posix() if directory.is_relative_to(ROOT) else str(directory)
    return {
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


def build_summary(root: Path = PAIR) -> dict:
    arms = [validate_arm(root, order) for order in RESET_ORDERS]
    timeouts = [arm["timeout"] for arm in arms]
    same_timeout = all(
        item["current_start_attempt"] == 3514 and
        item["operation_index"] == 2413 and
        item["destination_slot"] == 215 and
        item["source_offset"] == 24196 and
        item["destination_offset"] == 233060
        for item in timeouts
    )
    if not same_timeout:
        raise ValueError("the order pair does not share the predeclared timeout signature")
    return {
        "schema": "s3-psram-v4.3.1-extended-epoch-order-comparison/1",
        "result": "INCONCLUSIVE",
        "comparison_disposition": "BOTH_RESET_ORDERS_STALLED_AT_THE_SAME_MAPPED_OPERATION",
        "candidate_profile": PROFILE,
        "candidate_sha256": IMAGE_SHA256,
        "baseline_sha256": BASELINE_SHA256,
        "target": "ESP32-S3; quad PSRAM at 40 MHz; pinned ESP-IDF 5.5.5 / GDMA v3.6",
        "radio_initialization": "absent",
        "rf_commands": [],
        "arms": arms,
        "comparison": {
            "same_order_independent_timeout_signature": True,
            "current_start_attempt": 3514,
            "trial_operation_index": 2413,
            "completed_mapped_operations_before_timeout": 2413,
            "destination_slot": 215,
            "destination_offset_bytes": 233060,
            "source_offset_bytes": 24196,
            "baseline_copy_crc32": COPY_CRC32,
            "internal_canary_crc32": CANARY_CRC32,
            "reset_order_explains_stall_in_these_runs": False,
            "causal_mechanism_established": False,
        },
        "interpretation": (
            "On S3-B, both reset orders passed the 1,099-copy baseline, two guarded "
            "channel resets at global start attempt 1,755, four valid parked/radio-off "
            "reset snapshots, a 1,052-byte internal-memory canary, and a second state "
            "snapshot at attempt 2,854. Both then timed out on the copy at trial operation "
            "index 2,413 (destination slot 215, relative destination offset 233,060, "
            "source offset 24,196) at global start attempt 3,514. At timeout, 3,513 "
            "callbacks and RX/TX EOFs had been counted, the driver FSM remained RUN, "
            "the RX link was not parked, the TX link was parked, and no descriptor error "
            "or external-memory reject was reported. This repeated signature makes the "
            "reset order an unlikely explanation within this tested profile. It does not "
            "establish whether the stall follows the repeated destination slot, source "
            "data, cumulative DMA transaction count, or another interaction. Copy "
            "integrity after the timeout remains INCONCLUSIVE. Candidate installs and "
            "app-only baseline restores were identity-verified; SAFEINFO remained "
            "radio-off."
        ),
    }


def build_replication_summary() -> dict:
    s3a_root = AUX / "s3-psram-copybench-20261202-v4.3.1-s3a-extended-epoch-replication"
    arms = [
        validate_arm(PAIR, "RX-TX", board="S3-B", port="COM27"),
        validate_arm(PAIR, "TX-RX", board="S3-B", port="COM27"),
        validate_arm(s3a_root, "RX-TX", board="S3-A", port="COM16"),
    ]
    timeout_keys = (
        "current_start_attempt", "operation_index", "destination_slot",
        "source_offset", "destination_offset", "callbacks_and_rx_tx_eof_count",
    )
    reference = arms[0]["timeout"]
    if any(any(arm["timeout"][key] != reference[key] for key in timeout_keys)
           for arm in arms[1:]):
        raise ValueError("the three accepted arms do not share the registered timeout signature")
    return {
        "schema": "s3-psram-v4.3.1-extended-epoch-three-arm-replication/1",
        "result": "INCONCLUSIVE",
        "comparison_disposition": "S3_A_REPLICATED_S3_B_TIMEOUT_SIGNATURE_IN_ONE_ORDER",
        "candidate_profile": PROFILE,
        "candidate_sha256": IMAGE_SHA256,
        "baseline_sha256": BASELINE_SHA256,
        "target": "ESP32-S3; quad PSRAM at 40 MHz; pinned ESP-IDF 5.5.5 / GDMA v3.6",
        "radio_initialization": "absent",
        "rf_commands": [],
        "arms": arms,
        "comparison": {
            "accepted_arms": len(arms),
            "specimens": ["S3-A/COM16", "S3-B/COM27"],
            "both_reset_orders_tested_on_s3b": True,
            "s3a_order": "RX-TX",
            "timeout_signature_identical_across_all_arms": True,
            "current_start_attempt": reference["current_start_attempt"],
            "trial_operation_index": reference["operation_index"],
            "destination_slot": reference["destination_slot"],
            "destination_offset_bytes": reference["destination_offset"],
            "source_offset_bytes": reference["source_offset"],
            "reset_order_explains_stall_in_s3b_pair": False,
            "single_board_anomaly_less_likely": True,
            "causal_mechanism_established": False,
        },
        "interpretation": (
            "The two S3-B reset-order arms and one RX-TX replication on S3-A share "
            "the same result: the 1,099-copy baseline, guarded resets, parked/radio-off "
            "snapshots, internal-memory canary, and attempt-2,854 state snapshot pass; "
            "the mapped transfer at operation index 2,413 (slot 215, destination offset "
            "233,060, source offset 24,196) times out at global attempt 3,514. This makes "
            "a single-board anomaly less likely and gives no evidence that reset order "
            "explains the S3-B result. There is one S3-A arm, so order replication on S3-A "
            "remains outstanding. These observations do not distinguish repeated-address "
            "behavior from cumulative DMA transaction count, source data, or another "
            "interaction. Copy integrity after each timeout is INCONCLUSIVE. All candidate "
            "writes and restores were identity-verified and app-only; each restore verified "
            "radio-off. No RF command was issued."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair-root", type=Path, default=PAIR)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--overwrite", action="store_true",
        help="replace only the derived comparison after correcting its analysis; raw arm evidence is never changed",
    )
    parser.add_argument(
        "--include-s3a-replication", action="store_true",
        help="validate the S3-A RX-TX replication and emit a three-arm comparison",
    )
    args = parser.parse_args()
    default_output = (
        AUX / "s3-psram-copybench-20261202-v4.3.1-three-arm-replication-comparison.json"
        if args.include_s3a_replication else PAIR / "comparison-receipt.json"
    )
    output = (args.output or default_output).resolve()
    if output.exists() and not args.overwrite:
        raise FileExistsError(f"refusing to overwrite prior comparison evidence: {output}")
    if args.include_s3a_replication:
        if args.pair_root.resolve() != PAIR.resolve():
            raise ValueError("the S3-A replication comparison uses the registered S3-B attempt03 pair root")
        summary = build_replication_summary()
    else:
        summary = build_summary(args.pair_root.resolve())
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "result": summary["result"],
        "comparison_disposition": summary["comparison_disposition"],
        "arms": len(summary["arms"]),
        "same_timeout_signature": summary["comparison"].get(
            "same_order_independent_timeout_signature",
            summary["comparison"].get("timeout_signature_identical_across_all_arms"),
        ),
        "output": output.relative_to(ROOT).as_posix() if output.is_relative_to(ROOT) else str(output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

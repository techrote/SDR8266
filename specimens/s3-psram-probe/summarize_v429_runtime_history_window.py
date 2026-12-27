#!/usr/bin/env python3
"""Validate and summarize the twelve radio-off v4.29 runtime-history cells."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "evidence" / "physical" / "auxiliary"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v429_runtime_history_window as plan  # noqa: E402
from op651_prefix_crossover import (  # noqa: E402
    BASELINE_OPERATION_COUNT,
    FIXED_TARGET_ADDRESS,
    expected_host_go_command,
    validate_host_ack_event,
    validate_layout_event,
    validate_prefix_baseline_trial,
    validate_prefix_setup,
    verify_prefix_trial,
)
from run_op651_prefix_crossover import (  # noqa: E402
    RUNTIME_HISTORY_WINDOW_CROSSOVER_CAPS_TOKEN,
    RUNTIME_HISTORY_WINDOW_CROSSOVER_PROFILE,
)


IMAGE_NAME = "s3-psram-spool-copybench-4.29.0-op651-runtime-history-window-crossover-v3.7-control.bin"
BUILD_NAME = "copybench-build-receipt-4.29.0-op651-runtime-history-window-crossover-v3.7-control.json"
IMAGE_SHA256 = "F3ABD7102EB3262D77D9CA9CE716D89B76B9D4DEE8ED050B3C1F7102498EAD09"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
BASELINE_CRC32 = "76505282"
PREFIX_CRC32 = "76C6B656"
PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
RUN_ROOTS = {
    "S3-A": "s3-psram-copybench-20261203-v429-runtime-history-window-S3-A",
    "S3-B": "s3-psram-copybench-20261203-v429-runtime-history-window-S3-B",
}
RADIO_SCOPE = "radio disabled; no RF receive or transmit; PSRAM GDMA memory copy only"
SESSION_RADIO_SCOPE = "radio disabled; PSRAM GDMA memory-copy test only"
SESSION_CELL_SCHEMAS = frozenset({
    "sdr8266.s3-v429-runtime-history-window-session-cell.v1",
    # v4.30 adds attempt-1752 telemetry while preserving v4.29 cell accounting.
    "sdr8266.s3-v430-runtime-history-prestart-1752-session-cell.v1",
    # v4.31 adds the immediately-post-start sample with the same cell accounting.
    "sdr8266.s3-v431-runtime-history-poststart-1752-session-cell.v1",
})


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def evrel(path: Path) -> str:
    return path.resolve().relative_to(EVIDENCE.resolve()).as_posix()


def validate_timeout(run: dict, label: str) -> dict:
    error = run.get("device_error") or {}
    expected = {
        "stage": "dma_completion_timeout",
        "trial": 1,
        "operation_index": 652,
        "destination_slot": 652,
        "src_offset": 12624,
        "dst_offset": 706776,
        "dst_address": "0x3C0DE4FC",
        "dst_phase_mod32": 28,
        "bytes": 1052,
        "application_callbacks": 1751,
        "semaphore_give_failures": 0,
        "callback_timeout_ms": 5000,
        "global_start_attempt_derived": 1752,
        "radio_initialized": False,
    }
    require(all(error.get(key) == value for key, value in expected.items()),
            f"{label}: timeout signature differs from the expected op-652 record")
    snapshot = error.get("gdma_snapshot") or {}
    geometry = snapshot.get("transaction_geometry") or {}
    expected_geometry = {
        "valid": True,
        "current_start_attempt": 1752,
        "destination_addr": "0x3C0DE4FC",
        "transfer_length": 1052,
        "cache_line_size": 32,
        "rx_head_length": 4,
        "rx_body_length": 1024,
        "rx_tail_length": 24,
        "rx_mount_result": 0,
        "tx_mount_result": 0,
    }
    require(all(geometry.get(key) == value for key, value in expected_geometry.items()) and
            snapshot.get("rx_normal_eof_count") == 1751 and
            snapshot.get("rx_abnormal_eof_count") == 0 and
            snapshot.get("rx_descriptor_error_count") == 0 and
            snapshot.get("rx_start_attempt_count") == 1752 and
            snapshot.get("rx_start_failure_count") == 0 and
            snapshot.get("tx_eof_count") == 1751 and
            snapshot.get("tx_start_attempt_count") == 1752 and
            snapshot.get("tx_start_failure_count") == 0,
            f"{label}: timeout GDMA snapshot or transaction geometry differs")
    return {
        "operation_index": error["operation_index"],
        "dst_address": error["dst_address"],
        "dst_phase_mod32": error["dst_phase_mod32"],
        "bytes": error["bytes"],
        "application_callbacks": error["application_callbacks"],
        "semaphore_give_failures": error["semaphore_give_failures"],
        "callback_timeout_ms": error["callback_timeout_ms"],
        "global_start_attempt_derived": error["global_start_attempt_derived"],
        "gdma_snapshot": {
            "rx_normal_eof_count": snapshot["rx_normal_eof_count"],
            "rx_abnormal_eof_count": snapshot["rx_abnormal_eof_count"],
            "rx_descriptor_error_count": snapshot["rx_descriptor_error_count"],
            "rx_start_attempt_count": snapshot["rx_start_attempt_count"],
            "rx_start_failure_count": snapshot["rx_start_failure_count"],
            "tx_eof_count": snapshot["tx_eof_count"],
            "tx_start_attempt_count": snapshot["tx_start_attempt_count"],
            "tx_start_failure_count": snapshot["tx_start_failure_count"],
        },
    }


def validate_uart_lifecycle(directory: Path, mode: str, label: str) -> dict:
    uart_path = directory / "fixed-target-prefix-run.uart.jsonl"
    records = [json.loads(line) for line in uart_path.read_text(
        encoding="utf-8-sig"
    ).splitlines() if line.strip()]
    lines = [record.get("line", "") for record in records]
    events = []
    for index, line in enumerate(lines):
        if line.startswith("MCOPY "):
            try:
                events.append((index, json.loads(line[len("MCOPY "):])))
            except json.JSONDecodeError as error:
                raise ValueError(f"{label}: malformed MCOPY line in UART transcript") from error
    errors = [(i, event) for i, event in events if event.get("type") == "error"]
    done = [(i, event) for i, event in events if event.get("type") == "done"]
    trials = [(i, event) for i, event in events if event.get("type") == "trial"]
    resets = [(i, line) for i, line in enumerate(lines) if line.startswith("rst:")]
    safeinfo = [(i, line) for i, line in enumerate(lines)
                if line.startswith("SAFEINFO radio=off")]
    require(len(done) == 1 and len(safeinfo) == 2 and
            safeinfo[0][0] < done[0][0] < safeinfo[-1][0],
            f"{label}: UART completion/radio-off lifecycle is incomplete")
    if mode == "head":
        require(len(errors) == 1 and len(resets) == 1 and len(trials) == 1 and
                errors[0][1].get("stage") == "dma_completion_timeout" and
                errors[0][1].get("operation_index") == 652 and
                done[0][1].get("result") == "FAIL" and
                errors[0][0] < done[0][0] < resets[0][0] < safeinfo[-1][0] and
                resets[0][1].startswith(
                    "rst:0xc (RTC_SW_CPU_RST),boot:0x28 (SPI_FAST_FLASH_BOOT)"
                ),
                f"{label}: timeout software-reset and radio-off recovery differ")
        return {
            "timeout_error_then_done_fail": True,
            "software_reset_reason": "RTC_SW_CPU_RST",
            "radio_off_safeinfo_after_restart": True,
        }
    require(not errors and not resets and len(trials) == 2 and done[0][0] > trials[-1][0],
            f"{label}: successful prefix UART lifecycle contains an error/reset or misses records")
    return {
        "timeout_error_then_done_fail": False,
        "software_reset_reason": None,
        "radio_off_safeinfo_after_restart": False,
    }


def summarize_cell(board: str, index: int, mode: str, repeat: int,
                   root: Path, oracle: dict) -> dict:
    name = f"{mode}-r{repeat}"
    label = f"{board}/{name}"
    directory = root / name
    run = read_json(directory / "fixed-target-prefix-run.json")
    session = read_json(directory / "session-summary.json")
    preflight = read_json(directory / "pre-flash-baseline-check.json")
    candidate = read_json(directory / "candidate-flash.json")
    restore = read_json(directory / "restore-baseline.json")
    uart_lifecycle = validate_uart_lifecycle(directory, mode, label)

    require((run.get("board_id"), run.get("port")) == (board, PORTS[board]),
            f"{label}: board/port identity mismatch")
    require(run.get("profile") == RUNTIME_HISTORY_WINDOW_CROSSOVER_PROFILE and
            run.get("image_sha256", "").upper() == IMAGE_SHA256 and
            run.get("runtime_history_window_crossover_control") is True and
            run.get("history_window_relocation_control") is False and
            run.get("head_pitch_window_control") is False,
            f"{label}: candidate profile, hash, or runtime-mode flags differ")
    require(run.get("radio_scope") == RADIO_SCOPE and
            run.get("firmware_info", {}).get("radio_initialized") is False and
            run.get("safeinfo_before", "").startswith("SAFEINFO radio=off") and
            run.get("safeinfo_after", "").startswith("SAFEINFO radio=off") and
            RUNTIME_HISTORY_WINDOW_CROSSOVER_CAPS_TOKEN in run.get("capabilities", ""),
            f"{label}: radio-off state or v4.29 capability was not verified")

    config = {
        "shift": 5068,
        "stride": 1084,
        "pre_boundary_rotation": 0,
        "operation_651_bias_bytes": 0,
        "mapped_operation_count": 653,
        "fixed_operation_652_address": f"0x{FIXED_TARGET_ADDRESS:08x}",
        "history_order": mode,
    }
    require(run.get("configuration") == config,
            f"{label}: configuration differs from its preregistered history mode")
    base = validate_prefix_setup(
        run.get("setup") or {}, shift=5068, stride=1084, pre_rotation=0, bias=0,
        fixed_target=True, history_order=mode,
    )
    layout = validate_layout_event(
        run.get("operation_651_layout") or {}, shift=5068, stride=1084,
        pre_rotation=0, bias=0, fixed_target=True, history_order=mode,
    )
    common = oracle["common_mapping"]
    endpoints = oracle["history_modes"][mode]["endpoints"]
    require(base == int(endpoints["mapped_base_address"], 16) and
            layout.op651_address == int(common["operation_651_address"], 16) and
            layout.op652_address == int(common["operation_652_address"], 16) and
            layout.op651_split.as_list() == common["operation_651_rx_split"] and
            layout.op652_split.as_list() == common["operation_652_rx_split"] and
            layout.gap_before_op652 == common["gap_before_operation_652_bytes"] and
            endpoints["operation_651_address"] == common["operation_651_address"] and
            endpoints["operation_652_address"] == common["operation_652_address"],
            f"{label}: live map or fixed target geometry differs from the independent oracle")
    require(run.get("runtime_map_ack") ==
            "DSTMAP OK shift=5068 stride=1084 pre_rotation=0" and
            run.get("operation_651_bias_ack") == "OP651BIAS OK bytes=0" and
            run.get("operation_651_history_ack") == f"OP651HISTORY OK mode={mode}" and
            run.get("host_go_authorization_stage") == "validated-setup-prediction" and
            run.get("host_go_command") == expected_host_go_command(layout) and
            run.get("host_ack", {}).get("verified") is True,
            f"{label}: runtime configuration or host GO acknowledgment differs")
    validate_host_ack_event(run["host_ack"], expected_host_go_command(layout))

    trials = run.get("trials") or []
    require(len(trials) >= 1, f"{label}: baseline record is missing")
    validate_prefix_baseline_trial(trials[0])
    require(trials[0].get("operations") == BASELINE_OPERATION_COUNT and
            trials[0].get("actual_crc32") == BASELINE_CRC32,
            f"{label}: baseline CRC does not match the deterministic oracle")

    if mode == "head":
        require(len(trials) == 1 and run.get("result") == "INCONCLUSIVE" and
                run.get("device_completion_result") == "DMA_COMPLETION_TIMEOUT_IN_PREFIX" and
                run.get("copy_integrity_result") == "INCONCLUSIVE" and
                session.get("prefix_result") == "INCONCLUSIVE",
                f"{label}: timeout was promoted or an unexpected mapped trial exists")
        timeout = validate_timeout(run, label)
        mapped_trial = None
        disposition = "INCONCLUSIVE"
    else:
        require(len(trials) == 2 and run.get("result") == "PASS_PREFIX" and
                run.get("device_completion_result") ==
                "VERIFIED_PREFIX_THROUGH_OPERATION_652" and
                run.get("copy_integrity_result") == "PASS_PREFIX" and
                session.get("prefix_result") == "PASS_PREFIX",
                f"{label}: mapped-prefix disposition or record count differs")
        verify_prefix_trial(
            trials[1], shift=5068, stride=1084, pre_rotation=0, bias=0,
            fixed_target=True, history_order=mode,
            runtime_history_window_crossover=True,
        )
        require(trials[1].get("actual_crc32") == PREFIX_CRC32 and
                trials[1].get("expected_crc32") == PREFIX_CRC32 and
                trials[1].get("history_order") == mode,
                f"{label}: mapped-prefix CRC or selected history mode differs")
        timeout = None
        mapped_trial = {
            key: trials[1][key] for key in (
                "operations", "verified_through_operation_index", "bytes", "elapsed_us",
                "actual_crc32", "application_callbacks", "data_errors", "guards_ok",
                "prefix_canary_errors", "trailing_canary_errors", "complete_mapped_epoch",
                "boundary_reached",
            )
        }
        disposition = "PASS_PREFIX"

    require(preflight.get("result") == "PASS_PREFLIGHT" and
            (preflight.get("board_id"), preflight.get("port")) == (board, PORTS[board]) and
            preflight.get("pre_flash_status_verified") is True and
            preflight.get("pre_flash_capability_mode") == "baseline",
            f"{label}: radio-off baseline preflight failed")
    require(candidate.get("result") == "PASS" and
            (candidate.get("board_id"), candidate.get("port")) == (board, PORTS[board]) and
            candidate.get("image_sha256", "").upper() == IMAGE_SHA256 and
            candidate.get("post_flash_status_verified") is True and
            candidate.get("safeinfo_reply", "").startswith("SAFEINFO radio=off"),
            f"{label}: candidate application flash or radio-off check failed")
    require(restore.get("result") == "PASS" and
            (restore.get("board_id"), restore.get("port")) == (board, PORTS[board]) and
            restore.get("image_sha256", "").upper() == BASELINE_SHA256 and
            restore.get("post_flash_status_verified") is True and
            restore.get("safeinfo_reply", "").startswith("SAFEINFO radio=off") and
            session.get("restore_radio_off_verified") is True and
            session.get("restore_result") == "PASS",
            f"{label}: radio-off baseline restoration failed")
    require(session.get("schema") in SESSION_CELL_SCHEMAS and
            session.get("board_id") == board and session.get("cell") == name and
            session.get("candidate_image_sha256", "").upper() == IMAGE_SHA256 and
            session.get("restore_image_sha256", "").upper() == BASELINE_SHA256 and
            session.get("candidate_flash_result") == "PASS" and
            session.get("result") == f"{disposition}_RESTORED" and
            session.get("runner_exit_code") == (0 if disposition == "PASS_PREFIX" else 1) and
            session.get("error") is None and
            session.get("restore_error") is None and
            session.get("radio_scope") == SESSION_RADIO_SCOPE,
            f"{label}: final session summary or restoration accounting differs")

    return {
        "board_id": board,
        "port": PORTS[board],
        "order_index": index,
        "repeat": repeat,
        "history_order": mode,
        "pitch_window_steps": [
            oracle["history_modes"][mode]["first_pitch_step"],
            oracle["history_modes"][mode]["first_pitch_step"] + 15,
        ],
        "configuration": config,
        "mapped_base_address": f"0x{base:08x}",
        "operation_651_address": f"0x{layout.op651_address:08x}",
        "operation_651_rx_split": layout.op651_split.as_list(),
        "operation_652_address": f"0x{layout.op652_address:08x}",
        "operation_652_rx_split": layout.op652_split.as_list(),
        "gap_before_operation_652_bytes": layout.gap_before_op652,
        "baseline_operations": trials[0]["operations"],
        "baseline_crc32": trials[0]["actual_crc32"],
        "device_completion_result": run["device_completion_result"],
        "copy_integrity_result": run["copy_integrity_result"],
        "mapped_trial": mapped_trial,
        "timeout": timeout,
        "uart_lifecycle": uart_lifecycle,
        "disposition": disposition,
        "candidate_flash": candidate["result"],
        "restore": restore["result"],
        "restore_radio_off_verified": True,
        "receipts": {
            "preflight": evrel(directory / "pre-flash-baseline-check.json"),
            "candidate_flash": evrel(directory / "candidate-flash.json"),
            "prefix_run": evrel(directory / "fixed-target-prefix-run.json"),
            "uart_transcript": evrel(directory / "fixed-target-prefix-run.uart.jsonl"),
            "restore": evrel(directory / "restore-baseline.json"),
            "session_summary": evrel(directory / "session-summary.json"),
        },
    }


def build_summary() -> dict:
    image = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / IMAGE_NAME
    build_path = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / BUILD_NAME
    require(hashlib.sha256(image.read_bytes()).hexdigest().upper() == IMAGE_SHA256,
            "firmware image SHA-256 differs from physical candidate receipts")
    build = read_json(build_path)
    require(build.get("profile") == RUNTIME_HISTORY_WINDOW_CROSSOVER_PROFILE and
            build.get("artifact") == IMAGE_NAME and build.get("sha256", "").upper() == IMAGE_SHA256 and
            build.get("target") == "esp32s3" and build.get("radio_initialization") == "absent" and
            build.get("op651_runtime_history_window_crossover_control_instrumentation") is True and
            build.get("op651_runtime_history_window_crossover_compile_definition_verified") is True,
            "build receipt does not identify the exact radio-off v4.29 image")
    oracle = plan.build_plan()
    cells = []
    roots = {board: EVIDENCE / name for board, name in RUN_ROOTS.items()}
    orders = oracle["counterbalanced_execution_order"]
    for board in ("S3-A", "S3-B"):
        require(len(orders[board]) == 6, f"{board}: preregistration does not contain six cells")
        counts: dict[str, int] = {}
        for index, mode in enumerate(orders[board], start=1):
            counts[mode] = counts.get(mode, 0) + 1
            cells.append(summarize_cell(
                board, index, mode, counts[mode], roots[board], oracle,
            ))
    require(len(cells) == 12 and all(cell["restore"] == "PASS" for cell in cells),
            "physical campaign is incomplete or contains a failed restore")
    for board in ("S3-A", "S3-B"):
        board_cells = [cell for cell in cells if cell["board_id"] == board]
        require([cell["history_order"] for cell in board_cells] == orders[board],
                f"{board}: actual cell order differs from preregistration")
    by_mode = {mode: [c for c in cells if c["history_order"] == mode]
               for mode in ("head", "early", "late")}
    require(all(len(by_mode[mode]) == 4 for mode in by_mode) and
            all(c["disposition"] == "INCONCLUSIVE" for c in by_mode["head"]) and
            all(c["disposition"] == "PASS_PREFIX" for mode in ("early", "late")
                for c in by_mode[mode]),
            "repeated mode outcomes differ from the twelve physical receipts")
    signatures = {json.dumps(c["timeout"], sort_keys=True) for c in by_mode["head"]}
    require(len(signatures) == 1, "head cells did not reproduce one timeout signature")
    require(all(c["uart_lifecycle"]["software_reset_reason"] == "RTC_SW_CPU_RST" and
                c["uart_lifecycle"]["radio_off_safeinfo_after_restart"]
                for c in by_mode["head"]),
            "one or more head timeout cells lack the observed safe restart sequence")
    return {
        "schema": "sdr8266.s3-v429-runtime-history-window-twelve-cell-summary.v1",
        "experiment": "Same-image runtime selection of head, early, and late operation-651 histories",
        "physical_disposition": "INCONCLUSIVE_REPEATED_HISTORY_MODE_ASSOCIATION",
        "firmware_profile": RUNTIME_HISTORY_WINDOW_CROSSOVER_PROFILE,
        "firmware_sha256": IMAGE_SHA256,
        "build_receipt_sha256": hashlib.sha256(build_path.read_bytes()).hexdigest().upper(),
        "baseline_restore_sha256": BASELINE_SHA256,
        "baseline_crc32": BASELINE_CRC32,
        "verified_prefix_crc32": PREFIX_CRC32,
        "radio_scope": RADIO_SCOPE,
        "boards": [{"id": b, "chip": "ESP32-S3", "port": PORTS[b]}
                   for b in ("S3-A", "S3-B")],
        "preregistered_configuration": oracle["common_mapping"],
        "history_modes": oracle["history_modes"],
        "address_history_differences": oracle["address_history_differences"],
        "counterbalanced_execution_order": orders,
        "mode_outcomes": {
            mode: {
                "cells": len(items),
                "pass_prefix": sum(c["disposition"] == "PASS_PREFIX" for c in items),
                "inconclusive": sum(c["disposition"] == "INCONCLUSIVE" for c in items),
            }
            for mode, items in by_mode.items()
        },
        "head_timeout_recovery": {
            "head_cells": len(by_mode["head"]),
            "software_resets_observed": sum(
                c["uart_lifecycle"]["software_reset_reason"] == "RTC_SW_CPU_RST"
                for c in by_mode["head"]
            ),
            "radio_off_safeinfo_after_restart": sum(
                c["uart_lifecycle"]["radio_off_safeinfo_after_restart"]
                for c in by_mode["head"]
            ),
            "source_guard": (
                "copy_benchmark.c emits FAIL, waits 100 ms, and calls esp_restart() "
                "when DMA may still own buffers, before releasing state"
            ),
        },
        "cells": cells,
        "interpretation": (
            "Using one firmware image, all four early and all four late cells passed the "
            "1,099-operation deterministic baseline and the mapped prefix through operation 652, "
            "with CRC 76C6B656 and intact prefix/trailing canaries. All four head cells passed the "
            "same baseline, then timed out at mapped operation 652 with the same GDMA snapshot "
            "signature; they produced no mapped trial or integrity result. This is a repeated "
            "association with these selected address histories under the tested board and host "
            "conditions. It does not prove history alone caused the timeout or identify a GDMA, "
            "PSRAM, cache, or silicon mechanism."
        ),
        "limitations": [
            "Only the bounded 653-copy prefix (operation indices 0 through 652) was qualified; the full 5,920-operation epoch and next boundary were not reached.",
            "Head timeout cells have no mapped trial record, CRC, or canary result. Their copy integrity remains INCONCLUSIVE.",
            "The twelve cells cover two enrolled boards with this host/toolchain; they do not establish reproducibility across boards, temperature, power, or host configurations.",
            "Radio initialization was absent. This is PSRAM GDMA memory-copy evidence, not RF reception or transmission evidence.",
        ],
        "next_experiment": (
            "Compare the exact per-cell GDMA transaction snapshots and UART event streams for "
            "mode-dependent differences. Then design one minimal same-image discriminator to test "
            "whether the head timeout follows its early address history when moved within the fixed "
            "allocation, retaining bounded-prefix classification and radio-off restoration."
        ),
    }


def render_markdown(summary: dict) -> str:
    rows = []
    receipts = []
    for cell in summary["cells"]:
        if cell["mapped_trial"] is None:
            outcome = (f"INCONCLUSIVE op {cell['timeout']['operation_index']} "
                       f"({cell['timeout']['dst_address']} phase "
                       f"{cell['timeout']['dst_phase_mod32']})")
            crc = "no mapped result"
        else:
            outcome = "PASS_PREFIX through op 652"
            crc = cell["mapped_trial"]["actual_crc32"]
        rows.append(
            f"| {cell['board_id']} / {cell['port']} | {cell['order_index']} | "
            f"{cell['history_order']} r{cell['repeat']} | {cell['baseline_crc32']} | "
            f"{outcome} | {crc} | {cell['restore']} |"
        )
        refs = cell["receipts"]
        label = f"{cell['board_id']} order {cell['order_index']} ({cell['history_order']} r{cell['repeat']})"
        receipts.append(
            f"- {label}: [run JSON]({refs['prefix_run']}), "
            f"[UART log]({refs['uart_transcript']}), "
            f"[restore]({refs['restore']}), [session]({refs['session_summary']})"
        )
    modes = "\n".join(
        f"| {mode} | {data['cells']} | {data['pass_prefix']} | {data['inconclusive']} |"
        for mode, data in summary["mode_outcomes"].items()
    )
    orders = "\n".join(
        f"| {board} | {' → '.join(summary['counterbalanced_execution_order'][board])} |"
        for board in ("S3-A", "S3-B")
    )
    limits = "\n".join(f"- {item}" for item in summary["limitations"])
    return f"""# v4.29 same-image runtime history-window physical comparison

**Disposition:** {summary['physical_disposition']}. The twelve counterbalanced cells used one firmware image on S3-A and S3-B. Every cell passed radio-off preflight, candidate verification, and restoration of the enrolled radio-off baseline.

Firmware profile: {summary['firmware_profile']}. Image SHA-256: {summary['firmware_sha256']}. Build receipt SHA-256: {summary['build_receipt_sha256']}. The candidate initializes no radio and performs PSRAM GDMA memory copies only. See the [firmware image](../../../specimens/s3-psram-probe/artifacts/{IMAGE_NAME}), [build receipt](../../../specimens/s3-psram-probe/artifacts/{BUILD_NAME}), and [offline preregistration](../../offline/s3-psram-copybench-20261203-v429-runtime-history-window-plan.md).

| Board / port | Order | History | Baseline CRC32 | Mapped result | Mapped CRC32 | Restore |
|---|---:|---|---|---|---|---|
{chr(10).join(rows)}

| History | Cells | PASS_PREFIX | INCONCLUSIVE |
|---|---:|---:|---:|
{modes}

| Board | Counterbalanced order |
|---|---|
{orders}

All modes retained mapped base 0x3c031c24, operation 651 at 0x3c0de0c0 (RX split 0/1024/28), operation 652 at 0x3c0de4fc (split 4/1024/24), and a 32-byte gap. The successful early/late cells completed 653 mapped copies with CRC 76C6B656, zero data errors, and intact prefix/trailing canaries. The four head cells passed the 1,099-operation baseline with CRC 76505282, then timed out at operation 652 after 1,751 application callbacks and zero semaphore-give failures. Each timeout waited 5,000 ms; the common snapshot recorded 1,751 RX/TX EOFs, no abnormal RX EOF, no descriptor errors, and no start failures. No head mapped-trial record, CRC, or canary result exists.

The same-image contrast strengthens the address-history association relative to v4.27/v4.28, which used different images. It does not prove that history alone caused the timeout or identify a GDMA, PSRAM, cache, or silicon mechanism. This is a bounded-prefix result; the full 5,920-operation epoch and next boundary were not reached.

All four head timeouts followed the firmware fail-safe path: after reporting
FAIL while DMA might still own buffers, the target issued a software restart
(rst:0xc, RTC_SW_CPU_RST), then returned SAFEINFO radio=off. The enrolled
radio-off baseline was restored and verified after each restart.

## Raw receipts

{chr(10).join(receipts)}

## Limitations and next experiment

{limits}

{summary['next_experiment']}

Regenerate this receipt-validated comparison with:

    py specimens/s3-psram-probe/summarize_v429_runtime_history_window.py
"""


def main() -> int:
    summary = build_summary()
    output = EVIDENCE / "s3-psram-copybench-20261203-v429-runtime-history-window-comparison"
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(summary), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

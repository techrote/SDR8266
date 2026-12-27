#!/usr/bin/env python3
"""Validate and summarize the two-board v4.26 local-history-order prefix test."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "evidence" / "physical" / "auxiliary"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v426_local_history_order as plan  # noqa: E402
from op651_prefix_crossover import (  # noqa: E402
    BASELINE_OPERATION_COUNT,
    FIXED_TARGET_ADDRESS,
    FRAME_BYTES,
    PREFIX_OPERATION_COUNT,
    expected_host_go_command,
    validate_host_ack_event,
    validate_layout_event,
    validate_prefix_baseline_trial,
    validate_prefix_setup,
    verify_prefix_trial,
)
from run_op651_prefix_crossover import (  # noqa: E402
    LOCAL_HISTORY_ORDER_CAPS_TOKEN,
    LOCAL_HISTORY_ORDER_PROFILE,
)


IMAGE_SHA256 = "3BB157852B1F684C10F6B888BC9E4E989392F9AB94D399ACBE40A0268A25AD95"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
RUN_ROOTS = {
    "S3-A": "s3-psram-copybench-20261203-v426-op651-local-history-order-S3-A",
    "S3-B": "s3-psram-copybench-20261203-v426-op651-local-history-order-S3-B-attempt02",
}
BLOCKED_S3B_ROOT = "s3-psram-copybench-20261203-v426-op651-local-history-order-S3-B"
RADIO_SCOPE = "radio disabled; no RF receive or transmit; PSRAM GDMA memory copy only"
CELL_SPECS = (
    ("grouped", "grouped"),
    ("alternating", "alternating"),
)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def summarize_cell(run_root: Path, board_id: str, cell_name: str, history_order: str) -> dict:
    port = PORTS[board_id]
    directory = run_root / cell_name
    run = read_json(directory / "fixed-target-prefix-run.json")
    session = read_json(directory / "session-summary.json")
    candidate = read_json(directory / "candidate-flash.json")
    restore = read_json(directory / "restore-baseline.json")
    preflight = read_json(directory / "pre-flash-baseline-check.json")

    require((run.get("board_id"), run.get("port")) == (board_id, port),
            f"{board_id}/{cell_name}: enrolled board or COM port mismatch")
    require(run.get("profile") == LOCAL_HISTORY_ORDER_PROFILE and
            run.get("image_sha256") == IMAGE_SHA256,
            f"{board_id}/{cell_name}: candidate profile or exact image hash mismatch")
    require(candidate.get("result") == "PASS" and candidate.get("board_id") == board_id and
            candidate.get("port") == port and candidate.get("image_sha256") == IMAGE_SHA256,
            f"{board_id}/{cell_name}: candidate flash receipt mismatch")
    require(preflight.get("result") == "PASS_PREFLIGHT" and
            preflight.get("pre_flash_status_verified") is True and
            preflight.get("pre_flash_capability_mode") == "baseline",
            f"{board_id}/{cell_name}: radio-off baseline preflight did not pass")
    require(restore.get("result") == "PASS" and restore.get("board_id") == board_id and
            restore.get("port") == port and restore.get("image_sha256") == BASELINE_SHA256 and
            restore.get("safeinfo_reply", "").startswith("SAFEINFO radio=off") and
            session.get("restore_radio_off_verified") is True,
            f"{board_id}/{cell_name}: original radio-off baseline restore did not pass")
    require(session.get("prefix_result") == "PASS_PREFIX" and
            session.get("candidate_flash_result") == "PASS" and
            session.get("restore_result") == "PASS" and
            session.get("result") == "PASS_PREFIX_RESTORED",
            f"{board_id}/{cell_name}: session disposition or restoration differs")
    require(run.get("safeinfo_before", "").startswith("SAFEINFO radio=off") and
            run.get("safeinfo_after", "").startswith("SAFEINFO radio=off") and
            run.get("radio_scope") == RADIO_SCOPE and
            run.get("firmware_info", {}).get("radio_initialized") is False and
            LOCAL_HISTORY_ORDER_CAPS_TOKEN in run.get("capabilities", ""),
            f"{board_id}/{cell_name}: radio-off state or v4.26 capability not verified")

    expected_config = {
        "shift": 5068,
        "stride": 1084,
        "pre_boundary_rotation": 0,
        "operation_651_bias_bytes": 0,
        "mapped_operation_count": PREFIX_OPERATION_COUNT,
        "fixed_operation_652_address": f"0x{FIXED_TARGET_ADDRESS:08x}",
        "history_order": history_order,
    }
    require(run.get("configuration") == expected_config,
            f"{board_id}/{cell_name}: configuration differs from preregistration")
    setup = run.get("setup") or {}
    mapped_base = validate_prefix_setup(
        setup, shift=5068, stride=1084, pre_rotation=0, bias=0,
        fixed_target=True, history_order=history_order,
    )
    layout_record = run.get("operation_651_layout") or {}
    layout = validate_layout_event(
        layout_record, shift=5068, stride=1084, pre_rotation=0, bias=0,
        fixed_target=True, history_order=history_order,
    )
    require(layout.mapped_base == mapped_base and
            layout.op651_address == plan.OP651_TARGET and
            layout.op652_address == FIXED_TARGET_ADDRESS and
            layout.op651_split.as_list() == [0, 1024, 28] and
            layout.op652_split.as_list() == [4, 1024, 24] and
            layout.gap_before_op652 == 32,
            f"{board_id}/{cell_name}: live operation target or split differs from preregistration")
    require(run.get("runtime_map_ack") ==
            "DSTMAP OK shift=5068 stride=1084 pre_rotation=0" and
            run.get("operation_651_bias_ack") == "OP651BIAS OK bytes=0" and
            run.get("operation_651_history_ack") ==
            f"OP651HISTORY OK mode={history_order}" and
            run.get("host_ack", {}).get("verified") is True,
            f"{board_id}/{cell_name}: runtime configuration/host acknowledgment mismatch")
    validate_host_ack_event(run["host_ack"], expected_host_go_command(layout))

    trials = run.get("trials", [])
    require(len(trials) == 2, f"{board_id}/{cell_name}: expected baseline and mapped prefix trials")
    validate_prefix_baseline_trial(trials[0])
    require(trials[0].get("operations") == BASELINE_OPERATION_COUNT,
            f"{board_id}/{cell_name}: baseline operation count differs")
    require(run.get("result") == "PASS_PREFIX" and
            run.get("device_completion_result") == "VERIFIED_PREFIX_THROUGH_OPERATION_652" and
            run.get("copy_integrity_result") == "PASS_PREFIX",
            f"{board_id}/{cell_name}: device completion is not a verified bounded prefix")
    verify_prefix_trial(
        trials[1], shift=5068, stride=1084, pre_rotation=0, bias=0,
        fixed_target=True, history_order=history_order,
    )
    mapped = trials[1]
    transaction = mapped["gdma_snapshot"]["transaction_geometry"]
    require(transaction.get("valid") is True and
            transaction.get("destination_addr", "").lower() == "0x3c0de4fc" and
            transaction.get("transfer_length") == FRAME_BYTES and
            transaction.get("cache_line_size") == 32 and
            transaction.get("rx_head_length") == 4 and
            transaction.get("rx_body_length") == 1024 and
            transaction.get("rx_tail_length") == 24 and
            transaction.get("rx_mount_result") == 0 and
            transaction.get("tx_mount_result") == 0,
            f"{board_id}/{cell_name}: live GDMA transaction geometry differs")

    return {
        "board_id": board_id,
        "port": port,
        "cell": cell_name,
        "history_order": history_order,
        "configuration": expected_config,
        "mapped_base_address": layout_record["mapped_base_address"],
        "operation_651_address": layout_record["operation_651_address"],
        "operation_651_rx_split": layout_record["operation_651_rx_split"],
        "operation_652_address": layout_record["operation_652_address"],
        "operation_652_rx_split": layout_record["operation_652_rx_split"],
        "gap_before_operation_652_bytes": layout_record["gap_before_operation_652_bytes"],
        "mapped_prefix_operations": mapped["operations"],
        "verified_through_operation_index": mapped["verified_through_operation_index"],
        "mapped_bytes": mapped["bytes"],
        "elapsed_us": mapped["elapsed_us"],
        "bytes_per_second": mapped["bytes_per_second"],
        "latency_p50_cycles": mapped["latency_p50_cycles"],
        "latency_p95_cycles": mapped["latency_p95_cycles"],
        "latency_max_cycles": mapped["latency_max_cycles"],
        "crc32": mapped["actual_crc32"],
        "data_errors": mapped["data_errors"],
        "prefix_canary_errors": mapped["prefix_canary_errors"],
        "trailing_canary_errors": mapped["trailing_canary_errors"],
        "rx_start_failures": mapped["gdma_snapshot"]["rx_start_failure_count"],
        "rx_descriptor_errors": mapped["gdma_snapshot"]["rx_descriptor_error_count"],
        "disposition": "PASS_PREFIX",
        "baseline_preflight": "PASS_PREFLIGHT",
        "candidate_flash": "PASS",
        "restore": "PASS",
        "restore_radio_off_verified": True,
        "radio_off_before_and_after": True,
        "receipts": {
            "preflight": relative(directory / "pre-flash-baseline-check.json"),
            "candidate_flash": relative(directory / "candidate-flash.json"),
            "prefix_run": relative(directory / "fixed-target-prefix-run.json"),
            "uart_transcript": relative(directory / "fixed-target-prefix-run.uart.jsonl"),
            "restore": relative(directory / "restore-baseline.json"),
            "session_summary": relative(directory / "session-summary.json"),
        },
    }


def validate_initial_cli_rejection() -> dict:
    directory = EVIDENCE / BLOCKED_S3B_ROOT / "grouped"
    session = read_json(directory / "session-summary.json")
    require(session.get("result") == "PREFLIGHT_BLOCKED_NO_WRITE" and
            session.get("candidate_flash_attempted") is False and
            session.get("preflight_result") is None and
            str(session.get("error", "")).startswith("usage: flash_s3_app.py"),
            "the initial v4.26 flash CLI rejection no longer matches its no-write record")
    return {
        "result": "HOST_CLI_REJECTED_BEFORE_DEVICE_PREFLIGHT",
        "reason": "v4.26 was missing from the flash tool's candidate capability-mode choices",
        "device_query_or_flash": "NOT-RUN",
        "candidate_flash_attempted": False,
        "evidence": relative(directory / "session-summary.json"),
        "followup": "registered the v4.26 mode; clean physical retries passed on both boards",
    }


def build_summary(roots: dict[str, Path] | None = None) -> dict:
    roots = roots or {board: EVIDENCE / root for board, root in RUN_ROOTS.items()}
    cells = [summarize_cell(roots[board], board, name, order)
             for board in ("S3-A", "S3-B") for name, order in CELL_SPECS]
    grouped = {cell["board_id"]: cell for cell in cells if cell["cell"] == "grouped"}
    alternating = {cell["board_id"]: cell for cell in cells if cell["cell"] == "alternating"}
    timing = {
        board: {
            "alternating_minus_grouped_elapsed_us": alternating[board]["elapsed_us"] - grouped[board]["elapsed_us"],
            "alternating_minus_grouped_bytes_per_second": alternating[board]["bytes_per_second"] - grouped[board]["bytes_per_second"],
        }
        for board in PORTS
    }
    require(all(cell["crc32"] == "76C6B656" and cell["data_errors"] == 0 and
                cell["prefix_canary_errors"] == 0 and cell["trailing_canary_errors"] == 0 and
                cell["rx_start_failures"] == 0 and cell["rx_descriptor_errors"] == 0
                for cell in cells), "one or more cells failed deterministic copy or GDMA checks")
    require(all(cell["operation_651_address"].lower() == "0x3c0de0c0" and
                cell["operation_652_address"].lower() == "0x3c0de4fc" for cell in cells),
            "the two adjacent operation targets were not held fixed")
    return {
        "schema": "sdr8266.s3-v426-local-history-order-two-board-summary.v1",
        "experiment": "v4.26 local history-order crossover at the fixed operation-651 and operation-652 addresses",
        "firmware_profile": LOCAL_HISTORY_ORDER_PROFILE,
        "firmware_sha256": IMAGE_SHA256,
        "baseline_restore_sha256": BASELINE_SHA256,
        "radio_scope": RADIO_SCOPE,
        "boards": [{"id": board, "chip": "ESP32-S3", "port": PORTS[board]} for board in PORTS],
        "preregistered_configuration": {
            "destination_base_shift_bytes": 5068,
            "destination_stride_bytes": 1084,
            "pre_boundary_rotation": 0,
            "operation_651_bias_bytes": 0,
            "operation_651_address": "0x3c0de0c0",
            "operation_651_rx_split": [0, 1024, 28],
            "operation_652_address": "0x3c0de4fc",
            "operation_652_rx_split": [4, 1024, 24],
            "gap_before_operation_652_bytes": 32,
            "history_schedules_differ_at_operation_indices": list(range(622, 635)),
        },
        "cells": cells,
        "paired_timing_differences": timing,
        "initial_host_rejection": validate_initial_cli_rejection(),
        "interpretation": (
            "Both local destination histories passed the same 653-operation mapped prefix on both S3 boards. "
            "All four CRCs were 76C6B656, with zero data, guard, RX-start, or descriptor errors. "
            "The observed alternating-minus-grouped elapsed-time deltas were 14 us on S3-A and 19 us on S3-B "
            "over roughly 426.7 ms. This small single-run difference is not evidence of a performance effect. "
            "The result shows only that both preregistered schedules are compatible with this bounded prefix; "
            "it does not identify a hardware mechanism or establish a full-epoch result."
        ),
        "limitations": [
            "Each cell contains one mapped 653-operation prefix after a 1,099-operation baseline trial; the 5,920-operation epoch and next boundary were not reached.",
            "Only mapped destination addresses for operation indices 622 through 634 differed between grouped and alternating schedules; all earlier and later addresses in the prefix matched.",
            "Cells ran in fixed grouped-then-alternating order on each board; these timings are descriptive and not randomized benchmark estimates.",
            "The experiment was radio-off PSRAM GDMA memory copying only; it provides no RF acquisition or transmission result.",
            "The first S3-B attempt was rejected by host CLI validation before device preflight and flash; it is retained separately and excluded from physical results.",
        ],
    }


def render_markdown(summary: dict) -> str:
    rows = []
    for cell in summary["cells"]:
        rows.append(
            f"| {cell['board_id']} / {cell['port']} | {cell['history_order']} | {cell['operation_651_address']} | "
            f"{cell['operation_652_address']} | {cell['elapsed_us']} | {cell['bytes_per_second']:,} | "
            f"{cell['crc32']} | {cell['data_errors']} | {cell['restore']} |"
        )
    timing_rows = "\n".join(
        f"| {board} | {values['alternating_minus_grouped_elapsed_us']:+} | "
        f"{values['alternating_minus_grouped_bytes_per_second']:+,} |"
        for board, values in summary["paired_timing_differences"].items()
    )
    limits = "\n".join(f"- {item}" for item in summary["limitations"])
    return f"""# v4.26 local history-order crossover

Firmware: `{summary['firmware_profile']}`. SHA-256: `{summary['firmware_sha256']}`. Radio initialization was absent. The experiment used PSRAM GDMA memory copies only.

| Board | Schedule | Operation 651 target | Operation 652 target | Mapped-prefix elapsed (μs) | Goodput (B/s) | CRC32 | Data errors | Baseline restore |
|---|---|---|---|---:|---:|---|---:|---|
{chr(10).join(rows)}

Both schedules held operation 651 at `0x3c0de0c0` (RX split 0/1024/28) and operation 652 at `0x3c0de4fc` (RX split 4/1024/24), leaving the same 32-byte gap. The histories differ only at mapped operation indices 622–634. Every cell validated a 1,099-operation baseline and 653 mapped operations through index 652; all four mapped CRCs were `76C6B656`. No data, canary, RX-start, or descriptor errors were reported. Each candidate was followed by a passing radio-off IQTEL2 restore.

| Board | Alternating − grouped elapsed (μs) | Alternating − grouped goodput (B/s) |
|---|---:|---:|
{timing_rows}

The measured elapsed-time deltas were 14 μs and 19 μs across approximately 426.7 ms runs. These single-run differences are too small to support a performance claim. The result establishes that both preregistered local schedules can pass this bounded prefix on both boards; it does not identify a hardware mechanism or establish full-epoch behavior.

{limits}

The first S3-B launch failed at host argument validation because the flash tool's candidate-mode choices omitted v4.26. No device preflight or candidate write occurred. The profile was registered before the successful retries, and the failed launch is preserved at `{summary['initial_host_rejection']['evidence']}`.

The JSON summary validates board/port identity, exact firmware hashes, radio-off status, preregistered configuration, live target addresses and RX splits, acknowledgments, CRCs, GDMA transaction geometry, and restores. Regenerate with:

    py specimens/s3-psram-probe/summarize_v426_local_history_order.py
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--s3-a-root", default=RUN_ROOTS["S3-A"])
    parser.add_argument("--s3-b-root", default=RUN_ROOTS["S3-B"])
    args = parser.parse_args()
    roots = {
        "S3-A": (EVIDENCE / args.s3_a_root).resolve(),
        "S3-B": (EVIDENCE / args.s3_b_root).resolve(),
    }
    if any(EVIDENCE.resolve() not in root.parents for root in roots.values()):
        raise ValueError("run roots must remain inside the physical auxiliary evidence directory")
    summary = build_summary(roots)
    output = EVIDENCE / "s3-psram-copybench-20261203-v426-op651-local-history-order-comparison"
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(summary), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

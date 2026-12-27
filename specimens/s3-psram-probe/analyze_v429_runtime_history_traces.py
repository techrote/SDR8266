#!/usr/bin/env python3
"""Compare terminal GDMA snapshots and UART timing from validated v4.29 cells."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import summarize_v429_runtime_history_window as qualification


ROOT = qualification.ROOT
EVIDENCE = qualification.EVIDENCE
SUMMARY_JSON = EVIDENCE / "s3-psram-copybench-20261203-v429-runtime-history-window-comparison.json"


def flatten(value, prefix: str = "") -> dict[str, str]:
    if isinstance(value, dict):
        result = {}
        for key in sorted(value):
            name = f"{prefix}.{key}" if prefix else key
            result.update(flatten(value[key], name))
        return result
    if isinstance(value, list):
        result = {}
        for index, item in enumerate(value):
            result.update(flatten(item, f"{prefix}[{index}]"))
        return result
    return {prefix: json.dumps(value, sort_keys=True)}


def read_uart(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines()
            if line.strip()]


def build_analysis() -> dict:
    summary = qualification.build_summary()
    cells = []
    snapshots = {}
    terminal_by_mode = {"head": [], "early": [], "late": []}
    for cell in summary["cells"]:
        run_path = EVIDENCE / cell["receipts"]["prefix_run"]
        uart_path = EVIDENCE / cell["receipts"]["uart_transcript"]
        run = qualification.read_json(run_path)
        if cell["mapped_trial"] is None:
            snapshot = run["device_error"]["gdma_snapshot"]
            terminal_event = "DMA_COMPLETION_TIMEOUT"
        else:
            snapshot = run["trials"][-1]["gdma_snapshot"]
            terminal_event = "PREFIX_COMPLETE"
        pre_start = snapshot.get("pre_start_snapshots") or []
        if len(pre_start) != 3 or any(item.get("valid") for item in pre_start):
            raise ValueError(
                f"{cell['board_id']}/{cell['history_order']}-r{cell['repeat']}: "
                "expected the three later-attempt pre-start slots to remain invalid"
            )
        snapshots[cell["board_id"] + "/" + cell["history_order"] +
                  f"-r{cell['repeat']}"] = flatten(snapshot)
        terminal_by_mode[cell["history_order"]].append(snapshot)

        uart = read_uart(uart_path)
        lines = [record["line"] for record in uart]
        error_times = [
            record["elapsed_seconds"] for record in uart
            if record["line"].startswith("MCOPY ") and
            json.loads(record["line"][len("MCOPY "):]).get("type") == "error"
        ]
        reset_times = [
            record["elapsed_seconds"] for record in uart
            if record["line"].startswith("rst:")
        ]
        safeinfo_times = [
            record["elapsed_seconds"] for record in uart
            if record["line"].startswith("SAFEINFO radio=off")
        ]
        cells.append({
            "board_id": cell["board_id"],
            "port": cell["port"],
            "order_index": cell["order_index"],
            "history_order": cell["history_order"],
            "repeat": cell["repeat"],
            "terminal_event": terminal_event,
            "terminal_snapshot": snapshot,
            "gdma_snapshot_sha256": hashlib.sha256(
                json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest().upper(),
            "uart_transcript_sha256": hashlib.sha256(uart_path.read_bytes()).hexdigest().upper(),
            "uart_line_count": len(lines),
            "timeout_error_elapsed_seconds": error_times[0] if error_times else None,
            "software_reset_elapsed_seconds": reset_times[0] if reset_times else None,
            "final_radio_off_safeinfo_elapsed_seconds": (
                safeinfo_times[-1] if safeinfo_times else None
            ),
        })

    all_paths = sorted({path for flat in snapshots.values() for path in flat})
    stable_by_mode = {}
    within_mode_variation = {}
    invariant = []
    for path in all_paths:
        values = {
            mode: [snapshots[name].get(path) for name in snapshots
                   if f"/{mode}-" in name]
            for mode in ("head", "early", "late")
        }
        unique = {mode: sorted(set(items), key=lambda item: str(item))
                  for mode, items in values.items()}
        if all(len(items) == 1 for items in unique.values()):
            mode_values = {mode: items[0] for mode, items in unique.items()}
            if len(set(mode_values.values())) == 1:
                invariant.append({"field": path, "value": next(iter(mode_values.values()))})
            else:
                stable_by_mode[path] = mode_values
        else:
            within_mode_variation[path] = {mode: items for mode, items in unique.items()
                                           if len(items) > 1}

    representative = {
        mode: {
            "cells": len(terminal_by_mode[mode]),
            "rx_normal_eof_count": sorted({
                snap.get("rx_normal_eof_count") for snap in terminal_by_mode[mode]
            }),
            "rx_abnormal_eof_count": sorted({
                snap.get("rx_abnormal_eof_count") for snap in terminal_by_mode[mode]
            }),
            "rx_descriptor_error_count": sorted({
                snap.get("rx_descriptor_error_count") for snap in terminal_by_mode[mode]
            }),
            "rx_start_attempt_count": sorted({
                snap.get("rx_start_attempt_count") for snap in terminal_by_mode[mode]
            }),
            "rx_start_failure_count": sorted({
                snap.get("rx_start_failure_count") for snap in terminal_by_mode[mode]
            }),
            "tx_eof_count": sorted({
                snap.get("tx_eof_count") for snap in terminal_by_mode[mode]
            }),
            "tx_start_attempt_count": sorted({
                snap.get("tx_start_attempt_count") for snap in terminal_by_mode[mode]
            }),
            "tx_start_failure_count": sorted({
                snap.get("tx_start_failure_count") for snap in terminal_by_mode[mode]
            }),
            "transaction_geometry": {
                "destination_addr": sorted({
                    (snap.get("transaction_geometry") or {}).get("destination_addr")
                    for snap in terminal_by_mode[mode]
                }),
                "transfer_length": sorted({
                    (snap.get("transaction_geometry") or {}).get("transfer_length")
                    for snap in terminal_by_mode[mode]
                }),
                "rx_split_lengths": sorted({
                    tuple((snap.get("transaction_geometry") or {}).get(key)
                          for key in ("rx_head_length", "rx_body_length", "rx_tail_length"))
                    for snap in terminal_by_mode[mode]
                }),
            },
        }
        for mode in ("head", "early", "late")
    }
    return {
        "schema": "sdr8266.s3-v429-runtime-history-terminal-trace-analysis.v1",
        "source_comparison": "s3-psram-copybench-20261203-v429-runtime-history-window-comparison.json",
        "firmware_sha256": summary["firmware_sha256"],
        "radio_scope": summary["radio_scope"],
        "terminal_gdma_counts_by_mode": representative,
        "gdma_fields_invariant_across_all_cells": invariant,
        "gdma_fields_constant_within_each_mode_but_different_between_modes": stable_by_mode,
        "gdma_fields_varying_within_at_least_one_mode": within_mode_variation,
        "uart_and_gdma_cells": cells,
        "source_interpretation": {
            "fsm_state": {
                "head": "3 = MCP_FSM_RUN",
                "early_late": "1 = MCP_FSM_IDLE",
                "source": "ESP-IDF esp_async_memcpy_debug.h numeric state definitions",
            },
            "pending_rx_raw_status": {
                "head_value_hex": "0x21",
                "set_bits": [
                    "bit 0: IN_DONE_CH_INT",
                    "bit 5: INFIFO_FULL_WM_CH_INT",
                ],
                "source": "ESP32-S3 gdma_struct.h raw interrupt status bitfields",
                "limit": "The captured status is a point-in-time raw register value, not a proven cause.",
            },
            "mount_result": {
                "head_value": 0,
                "completed_cells_value": 259,
                "completed_cells_meaning": (
                    "ESP_ERR_INVALID_STATE sentinel because current_transaction was null "
                    "when the freeze-frame was sampled"
                ),
                "head_meaning": (
                    "The active transaction was still present and its recorded mount result was zero"
                ),
                "source": "Patched async_memcpy_gdma.c freeze-frame snapshot path",
            },
            "pre_start_snapshots": {
                "slots": 3,
                "captured_in_cells": 0,
                "configured_attempts": [1755, 1757, 2854],
                "prefix_last_attempt": 1752,
                "meaning": (
                    "Existing pre-start slots miss the operation-652 attempt; the timeout "
                    "freeze-frame has terminal state but no immediate before-start register state"
                ),
            },
        },
        "interpretation": (
            "The selected terminal snapshots all identify the same fixed operation-652 "
            "destination transaction geometry. Head remains in MCP_FSM_RUN with the current "
            "transaction still mounted and one fewer completed RX/TX EOF than start attempts; "
            "early and late snapshots are idle after all completions. Raw RX status includes "
            "IN_DONE and the FIFO-full-watermark bit. This narrows the observed state to an "
            "active, incomplete transaction but does not explain why its completion stalled."
        ),
        "next_experiment": (
            "Add one pre-start register snapshot at global attempt 1752 while retaining the "
            "existing slots at 1755, 1757, and 2854. Rebuild one radio-off image with the same "
            "runtime head/early/late selector, then run a preregistered counterbalanced comparison "
            "on both boards. This would capture RX/TX status, FIFO state, descriptor heads, and FSM "
            "immediately before the common fixed operation-652 transfer."
        ),
    }


def render_markdown(analysis: dict) -> str:
    rows = []
    for cell in analysis["uart_and_gdma_cells"]:
        rows.append(
            f"| {cell['board_id']} / {cell['port']} | {cell['history_order']} r{cell['repeat']} | "
            f"{cell['terminal_event']} | {cell['terminal_snapshot'].get('rx_normal_eof_count')} | "
            f"{cell['terminal_snapshot'].get('tx_eof_count')} | "
            f"{cell['terminal_snapshot'].get('rx_start_attempt_count')} | "
            f"{cell['software_reset_elapsed_seconds']} | {cell['uart_transcript_sha256']} |"
        )
    mode_rows = []
    for mode, data in analysis["terminal_gdma_counts_by_mode"].items():
        geometry = data["transaction_geometry"]
        mode_rows.append(
            f"| {mode} | {data['cells']} | {data['rx_start_attempt_count']} | "
            f"{data['rx_normal_eof_count']} | {data['tx_eof_count']} | "
            f"{data['rx_abnormal_eof_count']} / {data['rx_descriptor_error_count']} | "
            f"{geometry['destination_addr']} / {geometry['transfer_length']} B / "
            f"{geometry['rx_split_lengths']} |"
        )
    diff_rows = [
        f"| {field} | {values['head']} | {values['early']} | {values['late']} |"
        for field, values in analysis[
            "gdma_fields_constant_within_each_mode_but_different_between_modes"
        ].items()
    ]
    return f"""# v4.29 terminal GDMA and UART trace comparison

**Scope:** receipt-derived analysis of the twelve validated v4.29 cells. Firmware SHA-256: {analysis['firmware_sha256']}. No additional board or radio action was taken.

| History | Cells | RX start attempts | RX normal EOF | TX EOF | RX abnormal / descriptor errors | Terminal transaction geometry |
|---|---:|---:|---:|---:|---|---|
{chr(10).join(mode_rows)}

The operation-652 destination, length, and 4/1024/24 RX split are identical across modes. Head has one missing RX and TX EOF relative to the 1,752 start attempts, while all early and late snapshots include all 1,752 completions. This confirms that the timeout is an uncompleted final transaction; it does not explain why the prior address history changes completion.

The debug enum maps head fsm_state 3 to MCP_FSM_RUN and early/late state 1 to MCP_FSM_IDLE. Head RX raw pending status 0x21 has bits 0 (IN_DONE) and 5 (INFIFO_FULL_WM) set in the ESP32-S3 register layout. The mount-result field needs special care: the freeze-frame initializes it to ESP_ERR_INVALID_STATE (259) when no current transaction exists, then overwrites it only if a transaction is present. Thus 259 in completed snapshots is an absence sentinel; head's value 0 is the still-present transaction's successful mount result, not a failed mount. FIFO and interrupt snapshots remain point-in-time evidence and do not identify the cause.

The v3.7 pre-start capture slots target global attempts 1755, 1757, and 2854. All three remained invalid in all twelve cells because this bounded prefix only attempted through 1752. Therefore the next targeted step is to add a pre-start register snapshot for attempt 1752, preserving all current slots and the same-image runtime history selector.

All four head UART streams contain the timeout error, MCOPY FAIL, a software-reset ROM banner (rst:0xc, RTC_SW_CPU_RST), then radio-off SAFEINFO. The firmware explicitly waits and calls esp_restart when DMA may still own buffers, before freeing state. The runner restored the enrolled baseline after each observed restart.

| Board / port | Cell | Terminal event | RX normal EOF | TX EOF | RX starts | Reset elapsed (s) | UART SHA-256 |
|---|---|---|---:|---:|---:|---:|---|
{chr(10).join(rows)}

## Other mode-stable GDMA field differences

| Field | Head | Early | Late |
|---|---|---|---|
{chr(10).join(diff_rows) if diff_rows else '| No additional fields | — | — | — |'}

The full raw terminal snapshots, flattened field comparison, and UART transcript hashes are in the adjacent JSON artifact. These are post-run diagnostics and do not establish a GDMA, cache, PSRAM, or silicon cause.

## Next experiment

{analysis['next_experiment']}

Rebuild the analysis from the validated raw receipts with:

    py specimens/s3-psram-probe/analyze_v429_runtime_history_traces.py
"""


def main() -> int:
    analysis = build_analysis()
    base = EVIDENCE / "s3-psram-copybench-20261203-v429-runtime-history-trace-analysis"
    base.with_suffix(".json").write_text(json.dumps(analysis, indent=2) + "\n", encoding="utf-8")
    base.with_suffix(".md").write_text(render_markdown(analysis), encoding="utf-8")
    print(base.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Validate and summarize v4.43.0 post-result GDMA state observations."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

import plan_v4430_gdma_interrupt_status as plan
import run_op651_prefix_crossover as runner


ROOT = plan.ROOT
EVIDENCE = ROOT / "evidence/physical/auxiliary"
REQUESTED_MS = (0, 10, 100, 1000)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def validate_sample(item: dict, index: int, board: str, cell: str) -> dict:
    label = f"{board}/{cell}/sample-{index}"
    try:
        runner.validate_post_result_gdma_snapshot(
            item, index, require_descriptors=True, require_interrupt_status=True
        )
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError(f"{label}: invalid delayed descriptor/state snapshot: {exc}") from exc
    require(item.get("type") == "post_result_gdma_snapshot", f"{label}: wrong event type")
    require(item.get("sample_index") == index, f"{label}: sample index mismatch")
    requested = item.get("requested_elapsed_ms")
    actual_us = item.get("actual_elapsed_us")
    require(requested == REQUESTED_MS[index], f"{label}: requested timestamp mismatch")
    require(type(actual_us) is int and actual_us >= requested * 1000, f"{label}: actual timestamp is early or invalid")
    require(item.get("capture_result") == "OK", f"{label}: state-register read failed")
    require(item.get("radio_initialized") is False, f"{label}: radio state was not off")
    snapshot = item.get("gdma_snapshot")
    require(isinstance(snapshot, dict) and snapshot.get("snapshot_error") == 0, f"{label}: missing GDMA snapshot")
    runner.validate_post_result_interrupt_status(snapshot)
    states = {}
    for direction in ("rx", "tx"):
        raw_text = snapshot.get(f"{direction}_state_register_raw")
        low18_text = snapshot.get(f"{direction}_state_desc_addr_low18")
        require(isinstance(raw_text, str) and raw_text.startswith("0x"), f"{label}: {direction} raw word missing")
        require(isinstance(low18_text, str) and low18_text.startswith("0x"), f"{label}: {direction} low18 missing")
        try:
            raw = int(raw_text[2:], 16)
            low18 = int(low18_text[2:], 16)
        except ValueError as exc:
            raise ValueError(f"{label}: {direction} state fields are not hexadecimal") from exc
        require(0 <= raw <= 0xFFFFFFFF and low18 == (raw & 0x3FFFF), f"{label}: {direction} low18 decode mismatch")
        states[direction] = {"raw": f"0x{raw:08X}", "current_descriptor_addr_low18": f"0x{low18:05X}"}
    return {
        "sample_index": index,
        "requested_elapsed_ms": requested,
        "actual_elapsed_us": actual_us,
        "states": states,
        "descriptor_snapshots": {
            "completed_op652": snapshot["completed_op652_descriptor_snapshot"],
            "active": snapshot["active_descriptor_snapshot"],
        },
        "interrupt_status": {
            key: snapshot[key] for key in runner._POST_RESULT_INTERRUPT_STATUS_FIELDS
        },
    }


def validate_history_receipt(receipt: dict, expected_history: str, label: str) -> None:
    """The runner records the selected history in config and its device ACK, not a top-level field."""
    observed = (receipt.get("configuration") or {}).get("history_order")
    acknowledgement = receipt.get("operation_651_history_ack")
    require(observed == expected_history, f"{label}: runner history configuration mismatch")
    require(acknowledgement == f"OP651HISTORY OK mode={expected_history}",
            f"{label}: device history acknowledgement mismatch")


def summarize_descriptor_observations(cells: list[dict]) -> dict:
    objects = ("completed_op652", "active")
    directions = ("rx", "tx")
    snapshot_counts = {
        name: Counter({
            "valid_samples": 0,
            "invalid_samples": 0,
            "active_transaction_true_samples": 0,
            "active_transaction_false_samples": 0,
        })
        for name in objects
    }
    start_attempts = {name: Counter() for name in objects}
    list_counts = {
        f"{name}_{direction}": Counter({
            "valid_observations": 0,
            "invalid_observations": 0,
            "truncated_observations": 0,
            "repeated_read_equal_valid": 0,
            "repeated_read_unequal_valid": 0,
        })
        for name in objects
        for direction in directions
    }
    control_patterns: dict[str, dict[str, dict[str, Counter]]] = {}
    for disposition in sorted({cell["disposition"] for cell in cells}):
        control_patterns[disposition] = {
            name: {direction: Counter() for direction in directions}
            for name in objects
        }
    per_cell = []
    sample_records = 0

    for cell in cells:
        cell_counts = {
            name: Counter({"valid_samples": 0, "active_transaction_true_samples": 0})
            for name in objects
        }
        for sample in cell["post_result_samples"]:
            sample_records += 1
            for name in objects:
                descriptor = sample["descriptor_snapshots"][name]
                valid = descriptor["valid"]
                snapshot_counts[name]["valid_samples" if valid else "invalid_samples"] += 1
                snapshot_counts[name][
                    "active_transaction_true_samples" if descriptor["active_transaction"]
                    else "active_transaction_false_samples"
                ] += 1
                start_attempts[name][str(descriptor["current_start_attempt"])] += 1
                if valid:
                    cell_counts[name]["valid_samples"] += 1
                if descriptor["active_transaction"]:
                    cell_counts[name]["active_transaction_true_samples"] += 1

                for direction in directions:
                    descriptor_list = descriptor[direction]
                    counts = list_counts[f"{name}_{direction}"]
                    if descriptor_list["valid"]:
                        counts["valid_observations"] += 1
                        if descriptor_list["repeated_read_equal"]:
                            counts["repeated_read_equal_valid"] += 1
                        else:
                            counts["repeated_read_unequal_valid"] += 1
                    else:
                        counts["invalid_observations"] += 1
                    if descriptor_list["truncated"]:
                        counts["truncated_observations"] += 1
                    counts[f"capture_error_{descriptor_list['capture_error']}"] += 1
                    if descriptor_list["valid"]:
                        counts[f"valid_item_count_{descriptor_list['item_count']}"] += 1
                        counts[f"stored_item_count_{descriptor_list['stored_item_count']}"] += 1
                        control_words = tuple(
                            item["control_word"]
                            for item in descriptor_list["read_pass"][0]
                        )
                        control_patterns[cell["disposition"]][name][direction][control_words] += 1

        per_cell.append({
            "board_id": cell["board_id"],
            "cell": cell["cell"],
            "disposition": cell["disposition"],
            "completed_op652_valid_samples": cell_counts["completed_op652"]["valid_samples"],
            "active_snapshot_valid_samples": cell_counts["active"]["valid_samples"],
            "active_transaction_true_samples": cell_counts["active"]["active_transaction_true_samples"],
        })

    serialized_lists = {name: dict(counts) for name, counts in list_counts.items()}
    serialized_patterns = {}
    for disposition, by_object in control_patterns.items():
        serialized_patterns[disposition] = {}
        for name, by_direction in by_object.items():
            serialized_patterns[disposition][name] = {}
            for direction, patterns in by_direction.items():
                serialized_patterns[disposition][name][direction] = [
                    {
                        "control_words": list(words),
                        "owner_sequence": [
                            "DMA" if (int(word, 16) & 0x80000000) else "CPU"
                            for word in words
                        ],
                        "suc_eof_indices": [
                            index for index, word in enumerate(words)
                            if int(word, 16) & 0x40000000
                        ],
                        "observations": count,
                    }
                    for words, count in sorted(patterns.items())
                ]
    valid_list_observations = sum(item["valid_observations"] for item in serialized_lists.values())
    equal_valid_lists = sum(item["repeated_read_equal_valid"] for item in serialized_lists.values())
    return {
        "sample_records": sample_records,
        "snapshot_metadata": {
            name: {
                **dict(counts),
                "current_start_attempt_counts": dict(sorted(start_attempts[name].items())),
            }
            for name, counts in snapshot_counts.items()
        },
        "descriptor_lists": serialized_lists,
        "control_word_interpretation": {
            "owner_bit": 31,
            "owner_values": {"0": "CPU", "1": "DMA"},
            "suc_eof_bit": 30,
            "suc_eof_meaning": "descriptor is the last one in the link",
            "source": "ESP-IDF v5.5.5 components/hal/include/hal/dma_types.h",
            "source_sha256": "29513EB49717FDA37F0693DDDCC958BB156CE16D1808FE129895F67D5445BCBF",
        },
        "control_word_patterns_by_disposition": serialized_patterns,
        "valid_list_observations": valid_list_observations,
        "valid_list_two_pass_equal_observations": equal_valid_lists,
        "all_valid_lists_two_pass_equal": valid_list_observations > 0 and equal_valid_lists == valid_list_observations,
        "per_cell": per_cell,
        "interpretation": (
            "The completed operation-652 snapshot is recorded only after a normal EOF for start attempt 1752. "
            "The active snapshot reflects a driver current-transaction observation. These task-context reads "
            "and two-pass comparisons do not freeze GDMA, establish hardware ownership, or explain a timeout."
        ),
    }


def summarize_interrupt_status_observations(cells: list[dict]) -> dict:
    slots: dict[str, list[dict]] = defaultdict(list)
    for cell in cells:
        for sample in cell["post_result_samples"]:
            slots[f"post_result_{sample['requested_elapsed_ms']}ms"].append(sample["interrupt_status"])
        post_reset = cell["post_reset_snapshot"]["gdma_snapshot"]
        slots["post_reset"].append({
            key: post_reset[key] for key in runner._POST_RESULT_INTERRUPT_STATUS_FIELDS
        })
    summarized = {}
    for slot, records in sorted(slots.items()):
        rx_gaps = Counter(
            record["rx_start_attempt_count"] - record["rx_normal_eof_count"] - record["rx_abnormal_eof_count"]
            for record in records
        )
        tx_gaps = Counter(
            record["tx_start_attempt_count"] - record["tx_eof_count"]
            for record in records
        )
        summarized[slot] = {
            "observations": len(records),
            "rx_start_minus_eof_callback_counts": dict(sorted(rx_gaps.items())),
            "tx_start_minus_eof_callback_counts": dict(sorted(tx_gaps.items())),
            "rx_pending_raw_status": dict(sorted(Counter(
                f"0x{record['rx_pending_raw_intr_status']:08X}" for record in records
            ).items())),
            "rx_pending_masked_status": dict(sorted(Counter(
                f"0x{record['rx_pending_masked_intr_status']:08X}" for record in records
            ).items())),
            "rx_interrupt_enable_masks": dict(sorted(Counter(
                f"0x{record['rx_live_intr_enable']:08X}" for record in records
            ).items())),
            "last_rx_eof_callback_raw_status": dict(sorted(Counter(
                f"0x{record['last_rx_eof_raw_intr_status']:08X}" for record in records
            ).items())),
            "last_rx_eof_callback_masked_status": dict(sorted(Counter(
                f"0x{record['last_rx_eof_masked_intr_status']:08X}" for record in records
            ).items())),
        }
    return {
        "sample_slots": summarized,
        "interpretation_limit": (
            "These are snapshots after trial return and after the guarded reset call. They do not timestamp or "
            "recover a status transition that was cleared between samples; last-EOF fields describe the most "
            "recent callback, while pending fields describe the sampled raw and enabled status registers."
        ),
    }


def load_cell(board: str, cell: str, attempt: int) -> dict:
    root = EVIDENCE / f"{plan.CAPTURE_ROOT_PREFIX}{attempt:02d}-{board}" / cell
    summary_path = root / "session-summary.json"
    runner_path = root / "fixed-target-prefix-run.json"
    require(summary_path.is_file() and runner_path.is_file(), f"{board}/{cell}: missing session or runner receipt")
    summary = read_json(summary_path)
    receipt = read_json(runner_path)
    expected_history = cell.split("-", 1)[0]
    expected_hash = plan.IMAGE_SHA256
    require(summary.get("board_id") == board and summary.get("cell") == cell, f"{board}/{cell}: session identity mismatch")
    require(summary.get("candidate_profile") == plan.PROFILE, f"{board}/{cell}: profile mismatch")
    require(summary.get("candidate_image_sha256", "").upper() == expected_hash, f"{board}/{cell}: candidate image mismatch")
    require(summary.get("result") in {"PASS_PREFIX_RESTORED", "INCONCLUSIVE_RESTORED"}, f"{board}/{cell}: not a retained accepted result")
    require(summary.get("restore_result") == "PASS" and summary.get("restore_radio_off_verified") is True, f"{board}/{cell}: radio-off restore did not pass")
    require(summary.get("restore_image_sha256", "").upper() == plan.RESTORE_SHA256, f"{board}/{cell}: restore image mismatch")
    require(receipt.get("result") in {"PASS_PREFIX", "INCONCLUSIVE"}, f"{board}/{cell}: runner result is not bounded")
    require(receipt.get("profile") == plan.PROFILE, f"{board}/{cell}: runner profile mismatch")
    validate_history_receipt(receipt, expected_history, f"{board}/{cell}")
    require(receipt.get("image_sha256", "").upper() == expected_hash, f"{board}/{cell}: runner image mismatch")
    require(receipt.get("setup_only_requested") is False, f"{board}/{cell}: capture is marked setup-only")
    require(str(receipt.get("safeinfo_after", "")).startswith("SAFEINFO radio=off"), f"{board}/{cell}: candidate radio-off state not verified")
    samples = receipt.get("post_result_gdma_snapshots")
    require(isinstance(samples, list) and len(samples) == len(REQUESTED_MS), f"{board}/{cell}: four post-result samples are required")
    validated = [validate_sample(item, index, board, cell) for index, item in enumerate(samples)]
    require([item["actual_elapsed_us"] for item in validated] == sorted(item["actual_elapsed_us"] for item in validated), f"{board}/{cell}: sample times moved backwards")
    strict_idle_reset = receipt.get("post_result_strict_idle_reset")
    post_reset_snapshot = receipt.get("post_reset_gdma_snapshot")
    require(isinstance(strict_idle_reset, dict), f"{board}/{cell}: strict-idle reset receipt is missing")
    require(isinstance(post_reset_snapshot, dict), f"{board}/{cell}: post-reset snapshot is missing")
    try:
        runner.validate_post_result_strict_idle_reset(strict_idle_reset)
        runner.validate_post_reset_gdma_snapshot(post_reset_snapshot, require_interrupt_status=True)
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError(f"{board}/{cell}: invalid v4.43.0 recovery receipt: {exc}") from exc
    copy_trials = []
    for item in receipt.get("trials") or []:
        copy_trials.append({
            key: item.get(key) for key in (
                "trial", "result", "bytes", "operations", "elapsed_us", "bytes_per_second",
                "expected_crc32", "actual_crc32", "data_errors", "guards_ok",
            )
        })
    device_error = receipt.get("device_error") or {}
    terminal_error = None if not device_error else {
        "stage": device_error.get("stage"),
        "trial": device_error.get("trial"),
        "operation_index": device_error.get("operation_index"),
        "target_address": device_error.get("dst_address"),
        "bytes": device_error.get("bytes"),
        "completed_callbacks": device_error.get("application_callbacks"),
        "expected_callbacks": device_error.get("global_start_attempt_derived"),
        "radio_initialized": device_error.get("radio_initialized"),
    }
    return {
        "board_id": board,
        "cell": cell,
        "history_window": expected_history,
        "repeat": int(cell.rsplit("r", 1)[1]),
        "disposition": summary["result"],
        "runner_result": receipt["result"],
        "trial_count": len(copy_trials),
        "completed_copy_trials": copy_trials,
        "device_completion_result": receipt.get("device_completion_result"),
        "terminal_error": terminal_error,
        "post_result_samples": validated,
        "strict_idle_reset": strict_idle_reset,
        "post_reset_snapshot": post_reset_snapshot,
        "pre_reset_active_transaction": validated[-1]["descriptor_snapshots"]["active"]["active_transaction"],
        "post_reset_active_transaction": (
            post_reset_snapshot["gdma_snapshot"]["active_descriptor_snapshot"]["active_transaction"]
        ),
        "session_summary": summary_path.relative_to(ROOT).as_posix(),
        "runner_receipt": runner_path.relative_to(ROOT).as_posix(),
        "restore_receipt": summary.get("restore_receipt"),
    }


def build_summary(attempt: int) -> dict:
    image = plan.IMAGE
    require(image.is_file() and sha256(image) == plan.IMAGE_SHA256, "v4.43.0 image is missing or changed")
    build_receipt = ROOT / "specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.43.0-post-result-gdma-interrupt-status-strict-idle-rx-reset-v3.18-control.json"
    require(build_receipt.is_file(), "v4.43.0 build receipt is missing")
    build = read_json(build_receipt)
    require(
        build.get("profile") == plan.PROFILE and build.get("sha256", "").upper() == plan.IMAGE_SHA256 and
        build.get("op651_runtime_history_window_state_registers_1752_post_result_interrupt_status_control_instrumentation") is True and
        build.get("op651_runtime_history_window_state_registers_1752_post_result_interrupt_status_compile_definition_verified") is True,
        "build receipt does not match the v4.43.0 candidate image and interrupt-status instrumentation",
    )
    cells = []
    for board, names in plan.SCHEDULES.items():
        for name, *_ in names:
            cells.append(load_cell(board, name, attempt))
    require(len(cells) == 12, "expected exactly 12 counterbalanced capture cells")
    counts = Counter(cell["disposition"] for cell in cells)
    if counts["PASS_PREFIX_RESTORED"] == 12:
        disposition = "PASS_ALL_12"
    else:
        disposition = f"MIXED: {counts['PASS_PREFIX_RESTORED']} PASS_PREFIX_RESTORED; {counts['INCONCLUSIVE_RESTORED']} INCONCLUSIVE_RESTORED"
    by_history: dict[str, list[dict]] = defaultdict(list)
    for cell in cells:
        by_history[cell["history_window"]].append(cell)
    copy_trials = [trial for cell in cells for trial in cell["completed_copy_trials"]]
    require(copy_trials and all(
        trial.get("result") == "PASS" and
        trial.get("expected_crc32") == trial.get("actual_crc32") and
        trial.get("data_errors") == 0 and trial.get("guards_ok") is True
        for trial in copy_trials
    ), "one or more completed copy trials failed their CRC/error/guard checks")
    rates = [trial["bytes_per_second"] for trial in copy_trials]
    timeout_cells = [
        {"board_id": cell["board_id"], "cell": cell["cell"], **cell["terminal_error"]}
        for cell in cells if cell["terminal_error"] is not None
    ]
    descriptor_observations = summarize_descriptor_observations(cells)
    interrupt_observations = summarize_interrupt_status_observations(cells)
    reset_gate_counts = Counter(
        "RESET_API_ISSUED" if cell["strict_idle_reset"]["api_result"] == 0
        else "REJECTED_BY_STRICT_IDLE_GUARD"
        for cell in cells
    )
    reset_by_history = {}
    for history, history_cells in sorted(by_history.items()):
        reset_by_history[history] = dict(Counter(
            "RESET_API_ISSUED" if cell["strict_idle_reset"]["api_result"] == 0
            else "REJECTED_BY_STRICT_IDLE_GUARD"
            for cell in history_cells
        ))
    return {
        "schema": "sdr8266.s3-v4430-post-result-interrupt-status-observation-comparison.v1",
        "candidate_profile": plan.PROFILE,
        "image_sha256": plan.IMAGE_SHA256,
        "build_receipt": build_receipt.relative_to(ROOT).as_posix(),
        "build_receipt_sha256": sha256(build_receipt),
        "gdma_instrumentation_patch_sha256": build.get("gdma_instrumentation_patch_sha256"),
        "capture_cells": len(cells),
        "physical_disposition": disposition,
        "cell_results": dict(counts),
        "completed_copy_trials": len(copy_trials),
        "completed_copy_integrity": "PASS_ALL_CRC_GUARDS_AND_ERROR_COUNTS",
        "completed_copy_rate_bytes_per_second": {
            "min": min(rates), "median": median(rates), "max": max(rates),
        },
        "timeout_cells": timeout_cells,
        "strict_idle_reset_gate_results": dict(reset_gate_counts),
        "strict_idle_reset_gate_results_by_history": reset_by_history,
        "descriptor_observations": descriptor_observations,
        "interrupt_status_observations": interrupt_observations,
        "samples_by_history": {key: value for key, value in sorted(by_history.items())},
        "cells": cells,
        "interpretation_limits": [
            "Each state-register sample is a task-context read; GDMA was not frozen.",
            "Only bits 17:0 are decoded as the current descriptor address; upper raw bits are uninterpreted.",
            "Post-timeout samples are not completed descriptor snapshots or proof of ownership.",
            "Pending raw/masked statuses are sampled after the trial and do not reveal interrupt events that occurred and were cleared before a sample.",
            "Last EOF callback status is historical; it is not the pending interrupt register value.",
            "The measurement is a radio-off internal-memory-to-quad-PSRAM GDMA experiment, not RF evidence.",
        ],
        "radio_scope": "radio initialization absent; no RF receive or transmit; internal-memory-to-quad-PSRAM GDMA only",
    }


def render_markdown(summary: dict, json_hash: str) -> str:
    rows = []
    reset_rows = []
    for cell in summary["cells"]:
        last = cell["post_result_samples"][-1]
        timeout = cell["terminal_error"]
        timeout_text = (
            f"{timeout['operation_index']} / {timeout['completed_callbacks']}/{timeout['expected_callbacks']}"
            if timeout else "—"
        )
        rows.append(
            f"| {cell['board_id']} | {cell['cell']} | {cell['history_window']} | {cell['disposition']} | "
            f"{cell['trial_count']} | {timeout_text} | "
            f"{last['states']['rx']['raw']} / {last['states']['rx']['current_descriptor_addr_low18']} | "
            f"{last['states']['tx']['raw']} / {last['states']['tx']['current_descriptor_addr_low18']} |"
        )
        reset = cell["strict_idle_reset"]
        reset_rows.append(
            f"| {cell['board_id']} | {cell['cell']} | {cell['pre_reset_active_transaction']} | "
            f"{reset['api_result']} | {reset['reset_api_issued']} | {reset['rx_result']} | "
            f"{cell['post_reset_active_transaction']} |"
        )
    pattern_rows = []
    for disposition, by_object in summary["descriptor_observations"]["control_word_patterns_by_disposition"].items():
        for object_name, by_direction in by_object.items():
            for direction, patterns in by_direction.items():
                for pattern in patterns:
                    pattern_rows.append(
                        f"| {disposition} | {object_name} | {direction.upper()} | "
                        f"{' / '.join(f'`{word}`' for word in pattern['control_words'])} | "
                        f"{' / '.join(pattern['owner_sequence'])} | "
                        f"{', '.join(map(str, pattern['suc_eof_indices'])) or '—'} | {pattern['observations']} |"
                    )
    interrupt_rows = []
    for slot, observations in summary["interrupt_status_observations"]["sample_slots"].items():
        interrupt_rows.append(
            f"| {slot} | {observations['observations']} | "
            f"{'; '.join(f'{value} gap: {count}' for value, count in observations['rx_start_minus_eof_callback_counts'].items())} | "
            f"{'; '.join(f'{value} gap: {count}' for value, count in observations['tx_start_minus_eof_callback_counts'].items())} | "
            f"{observations['rx_pending_raw_status']} / {observations['rx_pending_masked_status']} | "
            f"{observations['rx_interrupt_enable_masks']} |"
        )
    return f"""# v4.43.0 post-result GDMA state, descriptor, and recovery observations

## Result

- Physical disposition: **{summary['physical_disposition']}** across {summary['capture_cells']} cells.
- Completed copy trials: {summary['completed_copy_trials']}; CRC, guard and data-error checks: **{summary['completed_copy_integrity']}**.
- Completed-copy throughput range: {summary['completed_copy_rate_bytes_per_second']['min']:,} to {summary['completed_copy_rate_bytes_per_second']['max']:,} bytes/s (median {summary['completed_copy_rate_bytes_per_second']['median']:,.0f} bytes/s).
- Bounded timeout cells: {len(summary['timeout_cells'])}; each is retained with the callback and destination evidence below.
- Candidate image SHA-256: `{summary['image_sha256']}`.
- Build receipt SHA-256: `{summary['build_receipt_sha256']}`.
- Radio scope: {summary['radio_scope']}.
- Every accepted cell includes a verified IQTEL2 restore with radio off.

## One-second state samples

Each cell retains the ordered 0, 10, 100 and 1000 ms post-result reads. The table shows the raw RX/TX words and documented low18 address decode at 1000 ms. The JSON also retains both bounded two-pass descriptor snapshots, including every RX/TX descriptor address and control word, at every delay.

| Board | Cell | History | Result | Completed copies | Timeout operation / callbacks | RX raw / low18 | TX raw / low18 |
|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

## Strict-idle RX reset

After the 1000 ms sample, the firmware called the documented RX-only reset API once. API result 0 means the API issued GDMA reset; the selected RX result reports the peripheral reset result. A nonzero API result is retained as strict-idle rejection, with both channel results left not-attempted. The final snapshot follows immediately. These results describe guarded recovery behavior; they do not make an active timeout safe to force-reset.

| Board | Cell | Pre-reset transaction active | API result | Reset issued | RX reset result | Post-reset transaction active |
|---|---|---:|---:|---:|---:|---:|
{chr(10).join(reset_rows)}

Gate result counts: {summary['strict_idle_reset_gate_results']}; by history: {summary['strict_idle_reset_gate_results_by_history']}.

## EOF callback and interrupt status

The rows aggregate the raw driver counters and interrupt registers recorded with each delayed snapshot, then the post-reset snapshot. A positive start-minus-EOF gap means the sampled callback total is below the sampled start-attempt count; it does not by itself identify where progress stopped. Pending raw bits are interpreted alongside the current interrupt-enable mask. The JSON also preserves each exact count and the last EOF callback's raw/masked status.

| Snapshot slot | Records | RX starts minus EOF callbacks | TX starts minus EOF callbacks | RX pending raw / masked | RX enabled mask |
|---|---:|---|---|---|---|
{chr(10).join(interrupt_rows)}

{summary['interrupt_status_observations']['interpretation_limit']}

## Descriptor observation summary

- Delayed samples: {summary['descriptor_observations']['sample_records']}.
- Valid completed-operation-652 descriptor snapshots: {summary['descriptor_observations']['snapshot_metadata']['completed_op652']['valid_samples']}.
- Valid driver-current descriptor snapshots: {summary['descriptor_observations']['snapshot_metadata']['active']['valid_samples']}.
- Valid descriptor-list observations: {summary['descriptor_observations']['valid_list_observations']}; two-pass-equal: {summary['descriptor_observations']['valid_list_two_pass_equal_observations']}.
- All valid descriptor lists were non-truncated and had zero capture errors: {all(item['truncated_observations'] == 0 and sum(value for key, value in item.items() if key.startswith('capture_error_') and key != 'capture_error_0') == 0 for item in summary['descriptor_observations']['descriptor_lists'].values())}.

The completed-operation-652 and driver-current snapshot counts are retained per cell in JSON. Their timing and validity are observations of the instrumented driver state, not proof of DMA ownership or the cause of a timeout.

## Descriptor control-word patterns

The pinned descriptor layout in `{summary['descriptor_observations']['control_word_interpretation']['source']}` (SHA-256 `{summary['descriptor_observations']['control_word_interpretation']['source_sha256']}`) places owner at bit 31 and `suc_eof` at bit 30. The JSON records each raw control-word sequence, decoded owner sequence and `suc_eof` descriptor index by outcome. Those decoded fields describe the task-context descriptor reads; they are not a causal explanation of the operation-652 timeout.

| Result | Snapshot | Direction | Control words (list order) | Owner bit 31 | `suc_eof` indices | Observations |
|---|---|---|---|---|---:|---:|
{chr(10).join(pattern_rows)}

## Interpretation limits

""" + "\n".join(f"- {item}" for item in summary["interpretation_limits"]) + f"""

The per-sample records and restoration receipts are linked in the JSON artifact. JSON SHA-256: `{json_hash}`.
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", type=int, default=1)
    parser.add_argument(
        "--output-tag",
        default="",
        help="optional new artifact tag (for example 'detail'); existing evidence is never overwritten",
    )
    args = parser.parse_args()
    if args.attempt < 1:
        parser.error("--attempt must be positive")
    if args.output_tag and not all(ch.isalnum() or ch in "-_" for ch in args.output_tag):
        parser.error("--output-tag may contain only letters, digits, hyphens and underscores")
    summary = build_summary(args.attempt)
    tag = f"-{args.output_tag}" if args.output_tag else ""
    stem = f"s3-psram-copybench-20261204-v4430-post-result-gdma-interrupt-status-strict-idle-rx-reset-campaign-attempt{args.attempt:02d}-comparison{tag}"
    output = EVIDENCE / stem
    output.parent.mkdir(parents=True, exist_ok=True)
    json_path = output.with_suffix(".json")
    markdown_path = output.with_suffix(".md")
    if json_path.exists() or markdown_path.exists():
        parser.error(f"refusing to overwrite existing evidence: {json_path.relative_to(ROOT)}")
    json_payload = json.dumps(summary, indent=2) + "\n"
    json_hash = hashlib.sha256(json_payload.encode("utf-8")).hexdigest().upper()
    markdown_payload = render_markdown(summary, json_hash) + "\n"
    json_path.write_bytes(json_payload.encode("utf-8"))
    markdown_path.write_bytes(markdown_payload.encode("utf-8"))
    print(f"validated {summary['capture_cells']} cells: {summary['physical_disposition']}")
    print(f"JSON SHA-256 {json_hash}")
    print(markdown_path.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

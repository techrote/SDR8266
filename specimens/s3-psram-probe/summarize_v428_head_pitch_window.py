#!/usr/bin/env python3
"""Validate and summarize the four radio-off v4.28 head-window runs."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "evidence" / "physical" / "auxiliary"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v428_head_pitch_window as plan  # noqa: E402
from op651_prefix_crossover import (  # noqa: E402
    BASELINE_OPERATION_COUNT,
    FIXED_TARGET_ADDRESS,
    expected_host_go_command,
    validate_host_ack_event,
    validate_layout_event,
    validate_prefix_baseline_trial,
    validate_prefix_setup,
)
from run_op651_prefix_crossover import (  # noqa: E402
    HEAD_PITCH_WINDOW_CAPS_TOKEN,
    HEAD_PITCH_WINDOW_PROFILE,
)


IMAGE_SHA256 = "8E1500B09B9DEE6ADED95732B8F06CAED746571C96FDD5E983BA35E4D42793CB"
BUILD_RECEIPT = (
    ROOT / "specimens" / "s3-psram-probe" / "artifacts" /
    "copybench-build-receipt-4.28.0-op651-head-pitch-window-v3.7-control.json"
)
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
RUN_ROOTS = {
    "S3-A": (
        "s3-psram-copybench-20261203-v428-head-pitch-window-S3-A",
        "s3-psram-copybench-20261203-v428-head-pitch-window-S3-A-repeat2",
    ),
    "S3-B": (
        "s3-psram-copybench-20261203-v428-head-pitch-window-S3-B",
        "s3-psram-copybench-20261203-v428-head-pitch-window-S3-B-repeat2",
    ),
}
RADIO_SCOPE = "radio disabled; no RF receive or transmit; PSRAM GDMA memory copy only"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def summarize_cell(run_root: Path, board_id: str, repeat: int) -> dict:
    port = PORTS[board_id]
    directory = run_root / "head"
    run = read_json(directory / "fixed-target-prefix-run.json")
    session = read_json(directory / "session-summary.json")
    candidate = read_json(directory / "candidate-flash.json")
    restore = read_json(directory / "restore-baseline.json")
    preflight = read_json(directory / "pre-flash-baseline-check.json")

    cell = f"{board_id} repeat {repeat}"
    require((run.get("board_id"), run.get("port")) == (board_id, port),
            f"{cell}: enrolled board or COM port mismatch")
    require(run.get("profile") == HEAD_PITCH_WINDOW_PROFILE and
            run.get("image_sha256") == IMAGE_SHA256,
            f"{cell}: candidate profile or exact image hash mismatch")
    require(candidate.get("result") == "PASS" and
            (candidate.get("board_id"), candidate.get("port")) == (board_id, port) and
            candidate.get("image_sha256") == IMAGE_SHA256 and
            candidate.get("post_flash_status_verified") is True and
            candidate.get("safeinfo_reply", "").startswith("SAFEINFO radio=off"),
            f"{cell}: candidate flash or radio-off verification mismatch")
    require(preflight.get("result") == "PASS_PREFLIGHT" and
            (preflight.get("board_id"), preflight.get("port")) == (board_id, port) and
            preflight.get("pre_flash_status_verified") is True and
            preflight.get("pre_flash_capability_mode") == "baseline",
            f"{cell}: radio-off baseline preflight did not pass")
    require(restore.get("result") == "PASS" and
            (restore.get("board_id"), restore.get("port")) == (board_id, port) and
            restore.get("image_sha256") == BASELINE_SHA256 and
            restore.get("post_flash_status_verified") is True and
            restore.get("safeinfo_reply", "").startswith("SAFEINFO radio=off") and
            session.get("restore_radio_off_verified") is True,
            f"{cell}: enrolled radio-off baseline restore did not pass")
    require(session.get("preflight_result") == "PASS_PREFLIGHT" and
            session.get("candidate_flash_result") == "PASS" and
            session.get("prefix_result") == "INCONCLUSIVE" and
            session.get("restore_result") == "PASS" and
            session.get("result") == "INCONCLUSIVE_RESTORED",
            f"{cell}: session disposition or restoration differs")
    require(run.get("safeinfo_before", "").startswith("SAFEINFO radio=off") and
            run.get("safeinfo_after", "").startswith("SAFEINFO radio=off") and
            run.get("radio_scope") == RADIO_SCOPE and
            run.get("firmware_info", {}).get("radio_initialized") is False and
            HEAD_PITCH_WINDOW_CAPS_TOKEN in run.get("capabilities", "") and
            run.get("history_window_relocation_control") is True and
            run.get("head_pitch_window_control") is True,
            f"{cell}: radio-off state or v4.28 capability not verified")

    expected_config = {
        "shift": 5068,
        "stride": 1084,
        "pre_boundary_rotation": 0,
        "operation_651_bias_bytes": 0,
        "mapped_operation_count": 653,
        "fixed_operation_652_address": f"0x{FIXED_TARGET_ADDRESS:08x}",
        "history_order": "head",
    }
    require(run.get("configuration") == expected_config,
            f"{cell}: configuration differs from preregistration")
    mapped_base = validate_prefix_setup(
        run.get("setup") or {}, shift=5068, stride=1084, pre_rotation=0, bias=0,
        fixed_target=True, history_order="head",
    )
    layout_record = run.get("operation_651_layout") or {}
    layout = validate_layout_event(
        layout_record, shift=5068, stride=1084, pre_rotation=0, bias=0,
        fixed_target=True, history_order="head",
    )
    expected_cell = plan.build_plan()["cell"]
    require(mapped_base == int(expected_cell["mapped_base_address"], 16) and
            layout.op651_address == plan.OP651_TARGET and
            layout.op652_address == FIXED_TARGET_ADDRESS and
            layout.op651_split.as_list() == [0, 1024, 28] and
            layout.op652_split.as_list() == [4, 1024, 24] and
            layout.gap_before_op652 == 32,
            f"{cell}: live layout differs from the independently generated address oracle")
    require(run.get("runtime_map_ack") ==
            "DSTMAP OK shift=5068 stride=1084 pre_rotation=0" and
            run.get("operation_651_bias_ack") == "OP651BIAS OK bytes=0" and
            run.get("operation_651_history_ack") == "OP651HISTORY OK mode=head" and
            run.get("host_go_authorization_stage") == "validated-setup-prediction" and
            run.get("host_go_command") == expected_host_go_command(layout) and
            run.get("host_ack", {}).get("verified") is True,
            f"{cell}: runtime configuration or host acknowledgment mismatch")
    validate_host_ack_event(run["host_ack"], expected_host_go_command(layout))

    trials = run.get("trials", [])
    require(len(trials) == 1,
            f"{cell}: expected only the completed baseline; mapped run must remain unvalidated")
    validate_prefix_baseline_trial(trials[0])
    require(trials[0].get("operations") == BASELINE_OPERATION_COUNT and
            trials[0].get("actual_crc32") == "76505282",
            f"{cell}: baseline completion differs from the deterministic oracle")
    require(run.get("result") == "INCONCLUSIVE" and
            run.get("device_completion_result") == "DMA_COMPLETION_TIMEOUT_IN_PREFIX" and
            run.get("copy_integrity_result") == "INCONCLUSIVE",
            f"{cell}: mapped trial was promoted beyond its physical completion state")

    error = run.get("device_error") or {}
    expected_error = {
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
    require(all(error.get(key) == value for key, value in expected_error.items()),
            f"{cell}: device timeout signature differs from the repeated observation")
    snapshot = error.get("gdma_snapshot") or {}
    transaction = snapshot.get("transaction_geometry") or {}
    expected_transaction = {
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
    require(all(transaction.get(key) == value for key, value in expected_transaction.items()) and
            snapshot.get("rx_normal_eof_count") == 1751 and
            snapshot.get("rx_abnormal_eof_count") == 0 and
            snapshot.get("rx_descriptor_error_count") == 0 and
            snapshot.get("rx_start_attempt_count") == 1752 and
            snapshot.get("rx_start_failure_count") == 0 and
            snapshot.get("tx_eof_count") == 1751 and
            snapshot.get("tx_start_attempt_count") == 1752 and
            snapshot.get("tx_start_failure_count") == 0,
            f"{cell}: timeout GDMA snapshot/transaction differs")

    return {
        "board_id": board_id,
        "port": port,
        "repeat": repeat,
        "configuration": expected_config,
        "mapped_base_address": layout_record["mapped_base_address"],
        "operation_651_address": layout_record["operation_651_address"],
        "operation_651_rx_split": layout_record["operation_651_rx_split"],
        "operation_652_address": layout_record["operation_652_address"],
        "operation_652_rx_split": layout_record["operation_652_rx_split"],
        "gap_before_operation_652_bytes": layout_record["gap_before_operation_652_bytes"],
        "baseline_operations": trials[0]["operations"],
        "baseline_crc32": trials[0]["actual_crc32"],
        "mapped_trial_record_count": 0,
        "device_completion_result": run["device_completion_result"],
        "copy_integrity_result": run["copy_integrity_result"],
        "timeout": {key: error[key] for key in expected_error if key != "stage"} |
                   {"stage": error["stage"],
                    "transaction_geometry": {key: transaction[key] for key in expected_transaction}},
        "disposition": "INCONCLUSIVE_REPLICATED_DMA_COMPLETION_TIMEOUT",
        "baseline_preflight": preflight["result"],
        "candidate_flash": candidate["result"],
        "restore": restore["result"],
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


def build_summary(roots: dict[str, tuple[Path, Path]] | None = None) -> dict:
    image_path = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / (
        "s3-psram-spool-copybench-4.28.0-op651-head-pitch-window-v3.7-control.bin"
    )
    require(hashlib.sha256(image_path.read_bytes()).hexdigest().upper() == IMAGE_SHA256,
            "v4.28 firmware image hash differs from the enrolled physical candidate")
    build_receipt = read_json(BUILD_RECEIPT)
    require(build_receipt.get("profile") == HEAD_PITCH_WINDOW_PROFILE and
            build_receipt.get("sha256", "").upper() == IMAGE_SHA256 and
            build_receipt.get("radio_initialization") == "absent" and
            build_receipt.get("target") == "esp32s3",
            "v4.28 build receipt does not identify the exact radio-off ESP32-S3 image")
    build_receipt_sha256 = hashlib.sha256(BUILD_RECEIPT.read_bytes()).hexdigest().upper()

    if roots is None:
        roots = {
            board: tuple(EVIDENCE / dirname for dirname in names)
            for board, names in RUN_ROOTS.items()
        }
    cells = [summarize_cell(root, board, repeat)
             for board in ("S3-A", "S3-B")
             for repeat, root in enumerate(roots[board], start=1)]
    signatures = {
        json.dumps(cell["timeout"], sort_keys=True)
        for cell in cells
    }
    require(len(signatures) == 1,
            "four v4.28 cells did not reproduce one identical timeout signature")
    require(all(cell["baseline_crc32"] == "76505282" and
                cell["operation_651_address"].lower() == "0x3c0de0c0" and
                cell["operation_652_address"].lower() == "0x3c0de4fc" and
                cell["disposition"] == "INCONCLUSIVE_REPLICATED_DMA_COMPLETION_TIMEOUT"
                for cell in cells),
            "one or more head-window cells disagree on baseline, fixed targets, or disposition")

    v427_path = EVIDENCE / "s3-psram-copybench-20261203-v427-op651-history-window-relocation-comparison.json"
    v427 = read_json(v427_path)
    require(v427.get("schema") == "sdr8266.s3-v427-history-window-relocation-two-board-summary.v1" and
            len(v427.get("cells", [])) == 4 and
            all(cell.get("disposition") == "PASS_PREFIX" and
                cell.get("verified_through_operation_index") == 652
                for cell in v427["cells"]),
            "the referenced v4.27 early/late PASS controls are incomplete")
    require(all(cell.get("operation_651_address", "").lower() == "0x3c0de0c0" and
                cell.get("operation_652_address", "").lower() == "0x3c0de4fc"
                for cell in v427["cells"]),
            "the v4.27 early/late controls did not retain the same endpoint addresses")

    oracle = plan.build_plan()
    return {
        "schema": "sdr8266.s3-v428-head-pitch-window-four-run-summary.v1",
        "experiment": "v4.28 head (steps 0-15) pitch-window schedule at fixed operation-651/652 addresses",
        "firmware_profile": HEAD_PITCH_WINDOW_PROFILE,
        "firmware_sha256": IMAGE_SHA256,
        "build_receipt_sha256": build_receipt_sha256,
        "baseline_restore_sha256": BASELINE_SHA256,
        "radio_scope": RADIO_SCOPE,
        "physical_disposition": "INCONCLUSIVE_REPLICATED_DMA_COMPLETION_TIMEOUT",
        "runner_metadata_correction": {
            "raw_receipt_history_window_relocation_control": True,
            "raw_receipt_head_pitch_window_control": True,
            "corrected_history_window_relocation_control": False,
            "corrected_head_pitch_window_control": True,
            "reason": "The pre-correction host runner treated any selected history window as v4.27 relocation; the v4.28 head schedule is a distinct control.",
            "physical_evidence_changed": False,
        },
        "boards": [{"id": board, "chip": "ESP32-S3", "port": PORTS[board]}
                   for board in PORTS],
        "preregistered_configuration": oracle["intervention"] | {
            "mapped_base_address": oracle["cell"]["mapped_base_address"],
            "destination_base_shift_bytes": 5068,
            "destination_stride_bytes": 1084,
            "pre_boundary_rotation": 0,
            "operation_651_bias_bytes": 0,
            "operation_651_address": f"0x{plan.OP651_TARGET:08x}",
            "operation_651_rx_split": [0, 1024, 28],
            "operation_652_address": f"0x{FIXED_TARGET_ADDRESS:08x}",
            "operation_652_rx_split": [4, 1024, 24],
            "gap_before_operation_652_bytes": 32,
            "mapped_operations": 653,
            "allocation_capacity_bytes": oracle["allocation"]["capacity_bytes"],
            "allocation_margin_bytes": oracle["allocation"]["capacity_margin_bytes"],
        },
        "cells": cells,
        "v427_controls": {
            "comparison": relative(v427_path),
            "early_window_steps": [100, 115],
            "late_window_steps": [620, 635],
            "all_four_v427_cells_passed_through_operation_index": 652,
            "head_vs_early_changed_operation_indices": oracle[
                "historical_address_comparisons"]["head_vs_v4_27_early_changed_operations"],
            "head_vs_late_changed_operation_indices": oracle[
                "historical_address_comparisons"]["head_vs_v4_27_late_changed_operations"],
        },
        "interpretation": (
            "The same head-window timeout signature recurred twice on each board at operation 652. "
            "Every completed baseline passed its deterministic CRC, all four radio-off app-only "
            "candidate flashes and IQTEL2 restores passed, and the live mapped setup, fixed targets, "
            "splits, GO acknowledgment, and transfer geometry matched the independent oracle. "
            "No mapped trial record or mapped CRC/canary result exists. v4.27 early and late schedules "
            "both passed through operation 652, but they used a distinct firmware profile/build. "
            "The contrast is a repeated schedule-associated observation, not proof that the head "
            "address history caused the timeout or that a GDMA mechanism has been identified."
        ),
        "limitations": [
            "Each v4.28 cell completed one 1,099-operation deterministic baseline, then timed out during mapped operation 652. No mapped-prefix CRC or mapped canary result was produced.",
            "The four repeat runs used the same v4.28 image; they establish repeatability on S3-A and S3-B under these connected-board conditions, not broad environmental reproducibility.",
            "v4.27 early and late passing controls used a different firmware profile/image. Firmware image/code-layout effects are therefore a confound in a direct head-versus-early/late interpretation.",
            "The host sends a setup-derived exact GO command before receiving the layout JSON record. Firmware checks the full command against its live layout before DMA, then the host validates the reported layout; all four receipts record validated-setup-prediction.",
            "Original run JSON records set history_window_relocation_control=true for the head mode. The runner source is corrected to report that flag false for head while keeping head_pitch_window_control true; raw receipts are preserved and the correction is metadata-only.",
            "The test kept radio initialization absent and exercised PSRAM GDMA memory copies only; it provides no RF receive or transmit evidence.",
            "The 5,920-operation epoch and next boundary were not reached.",
        ],
        "next_experiment": (
            "Build one radio-off candidate image exposing head, early, and late schedules as runtime "
            "options. Run randomized or counterbalanced repeated cells on both S3 boards with the same "
            "binary, targets, baseline, allocation, and host protocol, then compare timeout location and "
            "GDMA snapshots. This removes the v4.27/v4.28 image difference from the primary contrast."
        ),
    }


def render_markdown(summary: dict) -> str:
    rows = []
    for cell in summary["cells"]:
        timeout = cell["timeout"]
        rows.append(
            f"| {cell['board_id']} / {cell['port']} | {cell['repeat']} | "
            f"{cell['baseline_crc32']} | {timeout['operation_index']} | "
            f"`{timeout['dst_address']}` / phase {timeout['dst_phase_mod32']} | "
            f"{timeout['application_callbacks']} | {cell['candidate_flash']} | {cell['restore']} |"
        )
    limits = "\n".join(f"- {item}" for item in summary["limitations"])
    receipts = []
    for cell in summary["cells"]:
        label = f"{cell['board_id']} repeat {cell['repeat']}"
        run = Path(cell["receipts"]["prefix_run"]).relative_to(EVIDENCE.relative_to(ROOT)).as_posix()
        uart = Path(cell["receipts"]["uart_transcript"]).relative_to(EVIDENCE.relative_to(ROOT)).as_posix()
        restore = Path(cell["receipts"]["restore"]).relative_to(EVIDENCE.relative_to(ROOT)).as_posix()
        receipts.append(f"- {label}: [run receipt]({run}), [UART log]({uart}), [restore]({restore})")
    return f"""# v4.28 head pitch-window physical result

**Disposition:** `{summary['physical_disposition']}`. The v4.28 head schedule was repeated twice on each ESP32-S3 board. All four runs reached and passed the deterministic 1,099-operation baseline, then reported a DMA completion timeout at mapped operation 652. No mapped-trial record, mapped CRC, or mapped canary result was produced.

Firmware profile: `{summary['firmware_profile']}`. Image SHA-256: `{summary['firmware_sha256']}`. Build receipt SHA-256: `{summary['build_receipt_sha256']}`. Radio initialization was absent; these were PSRAM GDMA memory-copy tests only. See the [firmware image](../../../specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.28.0-op651-head-pitch-window-v3.7-control.bin), [build receipt](../../../specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.28.0-op651-head-pitch-window-v3.7-control.json), and [offline plan](../../offline/s3-psram-copybench-20261203-v428-head-pitch-window-plan.md).

| Board / port | Repeat | Baseline CRC32 | Timeout operation | Destination / phase | Callbacks | Candidate flash | Baseline restore |
|---|---:|---|---:|---|---:|---|---|
{chr(10).join(rows)}

All four live layouts matched the independent oracle: mapped base `0x3c031c24`, operation 651 at `0x3c0de0c0` with RX split 0/1024/28, operation 652 at `0x3c0de4fc` with split 4/1024/24, and a 32-byte gap. The timeout was at destination `0x3c0de4fc`, phase 28, length 1,052 bytes, source offset 12,624, destination offset 706,776, global start attempt 1,752, 1,751 completed application callbacks, zero semaphore-give failures, and a 5,000 ms callback timeout. No RX/TX start failure, descriptor error, or abnormal RX EOF was recorded in the timeout snapshot.

Every cell passed radio-off IQTEL2 baseline preflight, candidate app verification, and baseline restoration with radio-off SAFEINFO. The baseline CRC was `76505282` in each run. The exact per-run receipts are:

{chr(10).join(receipts)}

## Comparison and interpretation

The v4.27 early (steps 100–115) and late (620–635) pitch windows passed their bounded prefixes through operation 652 on both boards. The v4.28 head schedule differs from v4.27 early at operation indices 9–115 and from v4.27 late at indices 9–635, while retaining the same mapped base, operation-651/652 addresses, transaction splits, and total allocation. The repeatable contrast is consistent with a schedule-associated effect on operation-652 completion. It does not establish that history alone caused the timeout: v4.27 and v4.28 used different firmware profiles and binaries, and no mapped integrity result exists for these v4.28 runs.

{limits}

## Next experiment

{summary['next_experiment']}

The [summary generator](../../../specimens/s3-psram-probe/summarize_v428_head_pitch_window.py) regenerates the receipt-validated report with:

    py specimens/s3-psram-probe/summarize_v428_head_pitch_window.py
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--s3-a-first-root", default=RUN_ROOTS["S3-A"][0])
    parser.add_argument("--s3-a-repeat-root", default=RUN_ROOTS["S3-A"][1])
    parser.add_argument("--s3-b-first-root", default=RUN_ROOTS["S3-B"][0])
    parser.add_argument("--s3-b-repeat-root", default=RUN_ROOTS["S3-B"][1])
    args = parser.parse_args()
    roots = {
        "S3-A": (EVIDENCE / args.s3_a_first_root, EVIDENCE / args.s3_a_repeat_root),
        "S3-B": (EVIDENCE / args.s3_b_first_root, EVIDENCE / args.s3_b_repeat_root),
    }
    for board_roots in roots.values():
        for root in board_roots:
            resolved = root.resolve()
            if EVIDENCE.resolve() not in resolved.parents:
                raise ValueError("run roots must remain inside the physical auxiliary evidence directory")
    summary = build_summary(roots)
    output = EVIDENCE / "s3-psram-copybench-20261203-v428-op651-head-pitch-window-comparison"
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(summary), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

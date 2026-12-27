#!/usr/bin/env python3
"""Validate and summarize the two-board v4.27 history-window prefix test."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "evidence" / "physical" / "auxiliary"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v427_history_window_relocation as plan  # noqa: E402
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
    HISTORY_WINDOW_RELOCATION_CAPS_TOKEN,
    HISTORY_WINDOW_RELOCATION_PROFILE,
)


IMAGE_SHA256 = "B4498E9727FC60DE9DE8BA63A7B35FE9699F80BB76826FFB62230363E08BC3F7"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
RUN_ROOTS = {
    "S3-A": "s3-psram-copybench-20261203-v427-history-window-relocation-S3-A-replica1",
    "S3-B": "s3-psram-copybench-20261203-v427-history-window-relocation-S3-B-retry2",
}
FAILED_ATTEMPT_ROOTS = {
    "flash_verifier": "s3-psram-copybench-20261203-v427-history-window-relocation-S3-B",
    "ack_timeout": "s3-psram-copybench-20261203-v427-history-window-relocation-S3-B-retry1",
}
RADIO_SCOPE = "radio disabled; no RF receive or transmit; PSRAM GDMA memory copy only"
CELL_SPECS = (("early", "early"), ("late", "late"))
EXPECTED_CONFIGURATION = {
    "shift": 5068,
    "stride": 1084,
    "pre_boundary_rotation": 0,
    "operation_651_bias_bytes": 0,
    "mapped_operation_count": PREFIX_OPERATION_COUNT,
    "fixed_operation_652_address": f"0x{FIXED_TARGET_ADDRESS:08x}",
}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def summarize_cell(run_root: Path, board_id: str, cell_name: str, history_window: str) -> dict:
    port = PORTS[board_id]
    directory = run_root / cell_name
    run = read_json(directory / "fixed-target-prefix-run.json")
    session = read_json(directory / "session-summary.json")
    candidate = read_json(directory / "candidate-flash.json")
    restore = read_json(directory / "restore-baseline.json")
    preflight = read_json(directory / "pre-flash-baseline-check.json")

    require((run.get("board_id"), run.get("port")) == (board_id, port),
            f"{board_id}/{cell_name}: enrolled board or COM port mismatch")
    require(run.get("profile") == HISTORY_WINDOW_RELOCATION_PROFILE and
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
            f"{board_id}/{cell_name}: enrolled radio-off baseline restore did not pass")
    require(session.get("prefix_result") == "PASS_PREFIX" and
            session.get("candidate_flash_result") == "PASS" and
            session.get("restore_result") == "PASS" and
            session.get("result") == "PASS_PREFIX_RESTORED",
            f"{board_id}/{cell_name}: session disposition or restoration differs")
    require(run.get("safeinfo_before", "").startswith("SAFEINFO radio=off") and
            run.get("safeinfo_after", "").startswith("SAFEINFO radio=off") and
            run.get("radio_scope") == RADIO_SCOPE and
            run.get("firmware_info", {}).get("radio_initialized") is False and
            HISTORY_WINDOW_RELOCATION_CAPS_TOKEN in run.get("capabilities", ""),
            f"{board_id}/{cell_name}: radio-off state or v4.27 capability not verified")

    expected_config = {**EXPECTED_CONFIGURATION, "history_order": history_window}
    require(run.get("configuration") == expected_config,
            f"{board_id}/{cell_name}: configuration differs from preregistration")
    mapped_base = validate_prefix_setup(
        run.get("setup") or {}, shift=5068, stride=1084, pre_rotation=0, bias=0,
        fixed_target=True, history_order=history_window,
    )
    layout_record = run.get("operation_651_layout") or {}
    layout = validate_layout_event(
        layout_record, shift=5068, stride=1084, pre_rotation=0, bias=0,
        fixed_target=True, history_order=history_window,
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
            f"OP651HISTORY OK mode={history_window}" and
            run.get("host_go_authorization_stage") == "validated-setup-prediction" and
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
        fixed_target=True, history_order=history_window,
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
        "history_window": history_window,
        "configuration": expected_config,
        "mapped_base_address": layout_record["mapped_base_address"],
        "operation_651_address": layout_record["operation_651_address"],
        "operation_651_rx_split": layout_record["operation_651_rx_split"],
        "operation_652_address": layout_record["operation_652_address"],
        "operation_652_rx_split": layout_record["operation_652_rx_split"],
        "gap_before_operation_652_bytes": layout_record["gap_before_operation_652_bytes"],
        "baseline_operations": trials[0]["operations"],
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


def summarize_failed_attempts() -> dict:
    verifier_dir = EVIDENCE / FAILED_ATTEMPT_ROOTS["flash_verifier"] / "early"
    candidate = read_json(verifier_dir / "candidate-flash.json")
    restore = read_json(verifier_dir / "restore-baseline.json")
    session = read_json(verifier_dir / "session-summary.json")
    error = candidate.get("post_flash_error", "")
    require(candidate.get("result") == "FAIL" and candidate.get("app_write_verified") is True and
            "observed_caps" in error and restore.get("result") == "PASS" and
            session.get("prefix_result") is None and session.get("restore_result") == "PASS",
            "retained candidate-verifier failure or baseline restore differs")
    verifier_attempt = {
        "disposition": "CANDIDATE_APP_WRITTEN_POSTFLASH_VERIFIER_EXCEPTION",
        "cause": "v4.27 capability verifier referenced observed_caps before assignment",
        "candidate_flash_result": candidate["result"],
        "candidate_app_write_verified": candidate["app_write_verified"],
        "prefix_dma": "NOT-RUN",
        "restore": restore["result"],
        "evidence": relative(verifier_dir),
    }

    ack_dir = EVIDENCE / FAILED_ATTEMPT_ROOTS["ack_timeout"] / "early"
    ack_run = read_json(ack_dir / "fixed-target-prefix-run.json")
    ack_candidate = read_json(ack_dir / "candidate-flash.json")
    ack_restore = read_json(ack_dir / "restore-baseline.json")
    ack_session = read_json(ack_dir / "session-summary.json")
    device_error = ack_run.get("device_error") or {}
    require(ack_candidate.get("result") == "PASS" and
            ack_run.get("result") == "FAIL" and not ack_run.get("trials") and
            ack_run.get("device_completion_result") == "DMA_NOT_STARTED_HOST_ACK_REJECTED" and
            device_error.get("stage") == "op651_host_ack_timeout" and
            ack_restore.get("result") == "PASS" and ack_session.get("restore_result") == "PASS",
            "retained five-second acknowledgment timeout did not remain a no-DMA restored failure")
    ack_attempt = {
        "disposition": "HOST_ACK_TIMEOUT_DMA_NOT_STARTED",
        "cause": "device acknowledgment window expired before exact layout acknowledgment was received",
        "candidate_flash_result": ack_candidate["result"],
        "prefix_result": ack_run["result"],
        "device_error_stage": device_error["stage"],
        "mapped_trials": len(ack_run.get("trials", [])),
        "restore": ack_restore["result"],
        "evidence": relative(ack_dir),
    }
    return {"flash_verifier_failure": verifier_attempt, "host_ack_timeout": ack_attempt}


def build_summary(roots: dict[str, Path] | None = None) -> dict:
    roots = roots or {board: EVIDENCE / root for board, root in RUN_ROOTS.items()}
    cells = [summarize_cell(roots[board], board, name, order)
             for board in ("S3-A", "S3-B") for name, order in CELL_SPECS]
    early = {cell["board_id"]: cell for cell in cells if cell["cell"] == "early"}
    late = {cell["board_id"]: cell for cell in cells if cell["cell"] == "late"}
    timing = {
        board: {
            "late_minus_early_elapsed_us": late[board]["elapsed_us"] - early[board]["elapsed_us"],
            "late_minus_early_bytes_per_second": late[board]["bytes_per_second"] - early[board]["bytes_per_second"],
        }
        for board in PORTS
    }
    require(all(cell["crc32"] == "76C6B656" and cell["data_errors"] == 0 and
                cell["prefix_canary_errors"] == 0 and cell["trailing_canary_errors"] == 0 and
                cell["rx_start_failures"] == 0 and cell["rx_descriptor_errors"] == 0
                for cell in cells), "one or more cells failed deterministic copy or GDMA checks")
    require(all(cell["operation_651_address"].lower() == "0x3c0de0c0" and
                cell["operation_652_address"].lower() == "0x3c0de4fc" for cell in cells),
            "operation-651/652 destinations were not held fixed")
    failed_attempts = summarize_failed_attempts()
    return {
        "schema": "sdr8266.s3-v427-history-window-relocation-two-board-summary.v1",
        "experiment": "v4.27 early-versus-late grouped pitch-window relocation at fixed operation-651/652 addresses",
        "firmware_profile": HISTORY_WINDOW_RELOCATION_PROFILE,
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
            "history_windows": {
                "early": {"first_pitch_step": plan.EARLY_FIRST_STEP, "pitch_steps": 16},
                "late": {"first_pitch_step": plan.LATE_FIRST_STEP, "pitch_steps": 16},
            },
            "address_histories_differ_at_operation_indices": list(range(109, 636)),
        },
        "cells": cells,
        "paired_timing_differences": timing,
        "retained_failed_attempts": failed_attempts,
        "execution_protocol_amendment": {
            "trigger": "The first verified candidate run timed out at the five-second host-ack gate before any DMA; its baseline restore passed.",
            "preregistered_order": "The host reads and validates the live op651 layout JSON before sending the exact GO command.",
            "executed_order": "After validating the live setup record and mapped base, the host predicts and sends the exact GO command; firmware compares it with its independently computed live layout before DMA; the host then validates the layout JSON before accepting any trial.",
            "scope": "Command ordering only. The mapped workload, candidate image, address schedule, fixed targets, and restore procedure were unchanged.",
            "deviation_status": "DOCUMENTED; all passing-cell receipts record host_go_authorization_stage=validated-setup-prediction",
        },
        "interpretation": (
            "Both early and late pitch-window placements passed the same 653-operation mapped prefix on both boards. "
            "All four CRCs were 76C6B656, with zero data, guard, RX-start, or descriptor errors. "
            "The late-minus-early elapsed-time deltas were -265 us on S3-A and -270 us on S3-B over roughly 426.8 ms. "
            "These single-run, fixed-order timing differences are descriptive and are not evidence of a performance effect. "
            "The result establishes compatibility of both preregistered address histories with this bounded prefix; "
            "it does not identify a hardware mechanism or establish full-epoch behavior."
        ),
        "limitations": [
            "Each cell contains one 1,099-operation baseline and one 653-operation mapped prefix through index 652; the 5,920-operation epoch and next boundary were not reached.",
            "The two schedules differ in mapped destination addresses only at operation indices 109 through 635; op651 and op652 targets, transaction geometry, operation count and allocation are fixed.",
            "Each board ran early then late with one mapped repetition per schedule; timing differences are descriptive, not randomized benchmark estimates.",
            "The experiment was radio-off PSRAM GDMA memory copying only; it provides no RF acquisition or transmission result.",
            "Two failed S3-B attempts are retained separately: one post-flash verifier exception after a verified app write, and one host-ack timeout before any DMA. Both restored the enrolled radio-off baseline.",
            "The passing v4.27 host runner sends its exact setup-derived layout command before receiving the layout JSON record; firmware independently checks the full command against its live layout before DMA, and the host validates the reported layout before accepting the result.",
        ],
    }


def render_markdown(summary: dict) -> str:
    rows = []
    for cell in summary["cells"]:
        rows.append(
            f"| {cell['board_id']} / {cell['port']} | {cell['history_window']} | {cell['operation_651_address']} | "
            f"{cell['operation_652_address']} | {cell['elapsed_us']} | {cell['bytes_per_second']:,} | "
            f"{cell['crc32']} | {cell['data_errors']} | {cell['restore']} |"
        )
    timing_rows = "\n".join(
        f"| {board} | {values['late_minus_early_elapsed_us']:+} | "
        f"{values['late_minus_early_bytes_per_second']:+,} |"
        for board, values in summary["paired_timing_differences"].items()
    )
    limits = "\n".join(f"- {item}" for item in summary["limitations"])
    failed = summary["retained_failed_attempts"]
    amendment = summary["execution_protocol_amendment"]
    return f"""# v4.27 early/late history-window relocation

Firmware: `{summary['firmware_profile']}`. SHA-256: `{summary['firmware_sha256']}`. Radio initialization was absent. The test used PSRAM GDMA memory copies only.

| Board | History window | Operation 651 target | Operation 652 target | Mapped-prefix elapsed (μs) | Goodput (B/s) | CRC32 | Data errors | Baseline restore |
|---|---|---|---|---:|---:|---|---:|---|
{chr(10).join(rows)}

Both schedules used base shift 5068, stride 1084, rotation 0 and bias 0. The early window starts at pitch step {plan.EARLY_FIRST_STEP}; the late window starts at {plan.LATE_FIRST_STEP}. Each relocates eight 1085-byte pitches within a 16-step window. Both held operation 651 at `0x3c0de0c0` (RX split 0/1024/28) and operation 652 at `0x3c0de4fc` (RX split 4/1024/24), preserving the 32-byte gap. The address histories differ at operation indices 109–635.

Every cell validated a 1,099-operation baseline and 653 mapped operations through index 652. All four mapped CRCs were `76C6B656`; data, prefix/trailing canary, RX-start and descriptor errors were zero. Each cell ended with a passing radio-off IQTEL2 baseline restore.

| Board | Late − early elapsed (μs) | Late − early goodput (B/s) |
|---|---:|---:|
{timing_rows}

The observed deltas were -265 μs on S3-A and -270 μs on S3-B across approximately 426.8 ms runs. These single-run, fixed-order differences do not support a performance claim. The result shows that both address histories can pass this bounded prefix on both boards; it does not identify a hardware mechanism or establish full-epoch behavior.

### Retained failed attempts

- Candidate-verifier attempt: the v4.27 app write was verified, then the host capability verifier raised `UnboundLocalError` for `observed_caps`. No prefix run started; IQTEL2 baseline restore passed. Evidence: `{failed['flash_verifier_failure']['evidence']}`.
- First acknowledgment attempt: candidate verification passed, but the device's five-second host-ack gate timed out before any trial or DMA. IQTEL2 baseline restore passed. The runner was then changed to send a setup-derived exact layout command while firmware still independently checks it against its live layout. Evidence: `{failed['host_ack_timeout']['evidence']}`.

### Execution protocol amendment

The offline plan originally required the host to read the op651 layout JSON before sending GO. After the five-second no-DMA timeout, the passing runner changed only this ordering: it validates the live setup record, sends the exact predicted layout command, relies on the firmware's full live-command comparison before DMA, and validates the subsequent layout JSON before accepting any trial. This is a documented protocol deviation; the mapped workload and image did not change. Every passing run receipt records `{amendment['deviation_status']}`.

{limits}

The JSON summary validates enrolled board/port identities, candidate and restore hashes, radio-off states, preregistered schedules, live addresses and RX splits, exact host acknowledgment, CRCs, canaries, GDMA transaction geometry, and both retained failures. Regenerate with:

    .venv/Scripts/python.exe specimens/s3-psram-probe/summarize_v427_history_window_relocation.py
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
    output = EVIDENCE / "s3-psram-copybench-20261203-v427-op651-history-window-relocation-comparison"
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(summary), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

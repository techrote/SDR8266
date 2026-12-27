#!/usr/bin/env python3
"""Validate and summarize the S3-B v4.24 fixed-operation-652 crossover."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from op651_prefix_crossover import (  # noqa: E402
    BASELINE_OPERATION_COUNT,
    FIXED_TARGET_ADDRESS,
    FRAME_BYTES,
    PREFIX_LAST_OPERATION,
    PREFIX_OPERATION_COUNT,
    expected_host_go_command,
    validate_host_ack_event,
    validate_layout_event,
    validate_prefix_baseline_trial,
    validate_prefix_setup,
    verify_prefix_trial,
)
from run_op651_prefix_crossover import (  # noqa: E402
    FIXED_TARGET_CAPS_TOKEN,
    FIXED_TARGET_PROFILE,
)


EVIDENCE = ROOT / "evidence" / "physical" / "auxiliary"
IMAGE_SHA256 = "D3D10C28EC3B09E1134A1CE733F6FA24FDAEFEDCD515A6DF2DDA3BBE432DA825"
INITIAL_GATE_IMAGE_SHA256 = "663067F74EBD6DF370E336A5FBA917A64481DBB9511A405EB9881C9D17D6E18C"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
MATRIX = (
    ("1084-r0", "s3-psram-copybench-20261203-v424-op652-fixed-target-1084-r0-S3-B", 5076, 1084, 0, "INCONCLUSIVE"),
    ("1084-r4", "s3-psram-copybench-20261203-v424-op652-fixed-target-1084-r4-S3-B", 740, 1084, 4, "INCONCLUSIVE"),
    ("1085-r0", "s3-psram-copybench-20261203-v424-op652-fixed-target-1085-r0-S3-B", 4424, 1085, 0, "PASS_PREFIX"),
    ("1085-r4", "s3-psram-copybench-20261203-v424-op652-fixed-target-anchor-retry1-S3-B", 84, 1085, 4, "PASS_PREFIX"),
)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def transaction_for(run: dict, disposition: str) -> dict:
    if disposition == "PASS_PREFIX":
        mapped_trials = [trial for trial in run.get("trials", []) if trial.get("trial") == 1]
        require(len(mapped_trials) == 1, "passing cell lacks exactly one mapped prefix trial")
        return mapped_trials[0]["gdma_snapshot"]["transaction_geometry"]
    error = run.get("device_error") or {}
    return error["gdma_snapshot"]["transaction_geometry"]


def validate_transaction(transaction: dict, *, label: str, disposition: str,
                         target_address: str) -> None:
    require(transaction.get("valid") is True and
            transaction.get("current_start_attempt") == 1752 and
            int(transaction.get("destination_addr", "0"), 16) == int(target_address, 16) and
            transaction.get("source_addr") == "0x3FCB0E50" and
            transaction.get("stash_addr") == "0x3FCEC4D4" and
            transaction.get("transfer_length") == FRAME_BYTES and
            transaction.get("cache_line_size") == 32 and
            transaction.get("tx_data_node_count") == 1 and
            transaction.get("rx_data_node_count") == 1 and
            transaction.get("rx_link_item_count") == 4 and
            transaction.get("rx_mount_result") == 0 and
            transaction.get("tx_mount_result") == 0 and
            (transaction.get("rx_head_length"), transaction.get("rx_body_length"),
             transaction.get("rx_tail_length")) == (4, 1024, 24),
            f"{label}: operation-652 transaction geometry mismatch")
    if disposition == "INCONCLUSIVE":
        require(transaction["destination_addr"].lower() == f"0x{FIXED_TARGET_ADDRESS:08x}",
                f"{label}: timeout was not at the fixed operation-652 address")


def summarize_cell(spec: tuple) -> dict:
    label, root, shift, stride, rotation, disposition = spec
    directory = EVIDENCE / root / label
    run = read_json(directory / "fixed-target-prefix-run.json")
    session = read_json(directory / "session-summary.json")
    candidate = read_json(directory / "candidate-flash.json")
    restore = read_json(directory / "restore-baseline.json")
    preflight = read_json(directory / "pre-flash-baseline-check.json")

    require((run.get("board_id"), run.get("port")) == ("S3-B", "COM27"),
            f"{label}: incorrect physical board identity")
    require(run.get("profile") == FIXED_TARGET_PROFILE and run.get("image_sha256") == IMAGE_SHA256,
            f"{label}: firmware profile or image hash mismatch")
    require(candidate.get("result") == "PASS" and candidate.get("board_id") == "S3-B" and
            candidate.get("port") == "COM27" and candidate.get("image_sha256") == IMAGE_SHA256,
            f"{label}: candidate app install failed or image differs")
    require(preflight.get("result") == "PASS_PREFLIGHT" and
            preflight.get("pre_flash_capability_mode") == "baseline",
            f"{label}: radio-off baseline preflight did not pass")
    require(restore.get("result") == "PASS" and restore.get("image_sha256") == BASELINE_SHA256 and
            restore.get("safeinfo_reply", "").startswith("SAFEINFO radio=off") and
            session.get("restore_radio_off_verified") is True,
            f"{label}: IQTEL2 app-only restoration or radio-off verification failed")
    require(session.get("prefix_result") == disposition and session.get("restore_result") == "PASS",
            f"{label}: session disposition or restoration mismatch")
    require(run.get("safeinfo_before", "").startswith("SAFEINFO radio=off") and
            run.get("safeinfo_after", "").startswith("SAFEINFO radio=off") and
            run.get("radio_scope") == "radio disabled; no RF receive or transmit; PSRAM GDMA memory copy only",
            f"{label}: radio-off state or experiment scope mismatch")
    require(run.get("firmware_info", {}).get("radio_initialized") is False and
            FIXED_TARGET_CAPS_TOKEN in run.get("capabilities", ""),
            f"{label}: firmware radio state or capability identity mismatch")
    require(run.get("configuration") == {
        "shift": shift,
        "stride": stride,
        "pre_boundary_rotation": rotation,
        "operation_651_bias_bytes": 0,
        "mapped_operation_count": PREFIX_OPERATION_COUNT,
        "fixed_operation_652_address": f"0x{FIXED_TARGET_ADDRESS:08x}",
    }, f"{label}: recorded configuration differs from the registered cell")
    require(run.get("runtime_map_ack") == f"DSTMAP OK shift={shift} stride={stride} pre_rotation={rotation}" and
            run.get("operation_651_bias_ack") == "OP651BIAS OK bytes=0" and
            run.get("host_ack", {}).get("verified") is True,
            f"{label}: firmware/host pre-DMA acknowledgments do not match")

    setup = run.get("setup") or {}
    live_base = validate_prefix_setup(setup, shift=shift, stride=stride,
                                      pre_rotation=rotation, bias=0, fixed_target=True)
    layout_record = run.get("operation_651_layout") or {}
    layout = validate_layout_event(layout_record, shift=shift, stride=stride,
                                   pre_rotation=rotation, bias=0, fixed_target=True)
    require(layout.mapped_base == live_base and layout.op652_address == FIXED_TARGET_ADDRESS,
            f"{label}: live operation-652 address did not match the fixed target")
    validate_host_ack_event(run["host_ack"], expected_host_go_command(layout))

    trials = run.get("trials", [])
    require(bool(trials), f"{label}: baseline trial is absent")
    validate_prefix_baseline_trial(trials[0])
    require(trials[0].get("operations") == BASELINE_OPERATION_COUNT,
            f"{label}: baseline operation count differs")
    transaction = validate_transaction(transaction_for(run, disposition), label=label,
                                       disposition=disposition,
                                       target_address=layout_record["operation_652_address"])

    if disposition == "PASS_PREFIX":
        require(run.get("result") == disposition and len(trials) == 2,
                f"{label}: prefix pass receipt is incomplete")
        verify_prefix_trial(trials[1], shift=shift, stride=stride,
                            pre_rotation=rotation, bias=0, fixed_target=True)
        require(run.get("device_completion_result") == "VERIFIED_PREFIX_THROUGH_OPERATION_652" and
                run.get("copy_integrity_result") == "PASS_PREFIX",
                f"{label}: prefix result classification differs")
        mapped = trials[1]
        completion = "CRC_AND_GUARDS_VERIFIED_THROUGH_OPERATION_INDEX_652"
    else:
        error = run.get("device_error") or {}
        require(run.get("result") == disposition and len(trials) == 1 and
                error.get("stage") == "dma_completion_timeout" and
                error.get("trial") == 1 and error.get("operation_index") == PREFIX_LAST_OPERATION and
                error.get("global_start_attempt_derived") == 1752 and
                run.get("device_completion_result") == "DMA_COMPLETION_TIMEOUT_IN_PREFIX" and
                run.get("copy_integrity_result") == "INCONCLUSIVE",
                f"{label}: timeout was not the registered operation-652 inconclusive")
        mapped = None
        completion = "DMA_TIMEOUT_AT_OPERATION_652_COPY_INTEGRITY_INCONCLUSIVE"

    rel = lambda filename: str((directory / filename).relative_to(ROOT)).replace("\\", "/")
    return {
        "label": label,
        "board_id": "S3-B",
        "port": "COM27",
        "shift": shift,
        "stride": stride,
        "pre_boundary_rotation": rotation,
        "operation_651_bias_bytes": 0,
        "mapped_base_address": layout_record["mapped_base_address"],
        "operation_651_address": layout_record["operation_651_address"],
        "operation_651_rx_split": layout_record["operation_651_rx_split"],
        "gap_before_operation_652_bytes": layout_record["gap_before_operation_652_bytes"],
        "operation_652_address": layout_record["operation_652_address"],
        "operation_652_phase_mod32": layout.op652_address % 32,
        "operation_652_rx_split": layout_record["operation_652_rx_split"],
        "allocation_bytes": setup["destination_allocation_bytes"],
        "psram_free_after_setup_bytes": setup["psram_free_after_alloc"],
        "baseline_result": trials[0]["result"],
        "mapped_prefix_result": mapped.get("result") if mapped else None,
        "mapped_prefix_operations": mapped.get("operations") if mapped else None,
        "mapped_prefix_through_index": mapped.get("verified_through_operation_index") if mapped else None,
        "mapped_prefix_crc32": mapped.get("actual_crc32") if mapped else None,
        "operation_652_transaction": transaction,
        "result": disposition,
        "device_completion_result": completion,
        "candidate_flash": "PASS",
        "baseline_restore": "PASS",
        "restore_radio_off_verified": True,
        "candidate_receipt": rel("candidate-flash.json"),
        "prefix_receipt": rel("fixed-target-prefix-run.json"),
        "uart_transcript": rel("fixed-target-prefix-run.uart.jsonl"),
        "restore_receipt": rel("restore-baseline.json"),
    }


def validate_initial_capacity_gate_rejection() -> dict:
    directory = EVIDENCE / "s3-psram-copybench-20261203-v424-op652-fixed-target-anchor-S3-B" / "1085-r4"
    run = read_json(directory / "fixed-target-prefix-run.json")
    session = read_json(directory / "session-summary.json")
    candidate = read_json(directory / "candidate-flash.json")
    restore = read_json(directory / "restore-baseline.json")
    setup_events = [event for event in run.get("device_events", []) if event.get("type") == "setup"]
    require(run.get("image_sha256") == INITIAL_GATE_IMAGE_SHA256 and
            candidate.get("image_sha256") == INITIAL_GATE_IMAGE_SHA256 and
            candidate.get("result") == "PASS" and
            len(setup_events) == 1 and run.get("result") == "FAIL" and
            run.get("copy_integrity_result") == "NOT-RUN" and
            not run.get("trials") and run.get("operation_651_layout") is None and
            run.get("host_ack") is None and run.get("safeinfo_before", "").startswith("SAFEINFO radio=off"),
            "initial allocation-capacity mismatch attempt was not a pre-DMA gate rejection")
    setup = setup_events[0]
    require(setup.get("destination_allocation_bytes") == 1_192_443 and
            setup.get("destination_allocation_capacity_bytes") == 1_192_443 and
            run.get("errors") == [
                "ValueError: operation-651 setup destination_allocation_bytes: expected 1197432, received 1192443"
            ], "initial fixed-target capacity mismatch record changed")
    require(session.get("restore_result") == "PASS" and
            session.get("restore_radio_off_verified") is True and
            restore.get("image_sha256") == BASELINE_SHA256 and
            restore.get("safeinfo_reply", "").startswith("SAFEINFO radio=off"),
            "initial capacity-gate rejection was not restored to the radio-off baseline")
    rel = lambda filename: str((directory / filename).relative_to(ROOT)).replace("\\", "/")
    return {
        "result": "PRE_DMA_REJECTED_AND_RESTORED",
        "image_sha256": INITIAL_GATE_IMAGE_SHA256,
        "device_reported_allocation_bytes": setup["destination_allocation_bytes"],
        "required_allocation_bytes": 1_197_432,
        "host_ack_sent": False,
        "mapped_dma_started": False,
        "copy_integrity": "NOT-RUN",
        "cause": "The first corrected-build attempt exposed the stale second allocation-size calculation; host rejected the setup before the layout/GO handshake.",
        "restore_radio_off_verified": True,
        "run_receipt": rel("fixed-target-prefix-run.json"),
        "restore_receipt": rel("restore-baseline.json"),
    }


def build_summary() -> dict:
    cells = [summarize_cell(spec) for spec in MATRIX]
    by_label = {cell["label"]: cell for cell in cells}
    require(len({cell["operation_652_address"] for cell in cells}) == 1 and
            by_label["1084-r0"]["operation_652_address"].lower() == f"0x{FIXED_TARGET_ADDRESS:08x}",
            "the four cells do not share the registered absolute operation-652 target")
    require(all(cell["operation_652_phase_mod32"] == 28 and
                cell["operation_652_rx_split"] == [4, 1024, 24] for cell in cells),
            "the fixed target phase or measured RX split changed")
    require(all(by_label[f"1084-r{rotation}"]["result"] == "INCONCLUSIVE" and
                by_label[f"1085-r{rotation}"]["result"] == "PASS_PREFIX"
                for rotation in (0, 4)),
            "the observed disposition did not repeat across both pre-boundary rotations")
    return {
        "schema": "sdr8266.s3-v424-op652-fixed-target-summary.v1",
        "board": {"id": "S3-B", "chip": "ESP32-S3", "port": "COM27"},
        "firmware_profile": FIXED_TARGET_PROFILE,
        "image_sha256": IMAGE_SHA256,
        "initial_gate_rejection_image_sha256": INITIAL_GATE_IMAGE_SHA256,
        "baseline_image_sha256": BASELINE_SHA256,
        "radio_scope": "radio disabled; no RF receive or transmit; PSRAM GDMA memory-copy test only",
        "fixed_operation_652_address": f"0x{FIXED_TARGET_ADDRESS:08x}",
        "fixed_operation_652_phase_mod32": 28,
        "fixed_operation_652_rx_split": [4, 1024, 24],
        "cells": cells,
        "initial_capacity_gate_rejection": validate_initial_capacity_gate_rejection(),
        "interpretation": (
            "With the operation-652 absolute destination, phase, RX split, source, transfer size, and measured descriptor geometry held constant, both stride-1084 cells timed out at operation 652 and both stride-1085 cells passed the CRC-checked prefix, independent of the two tested pre-boundary rotations. This is evidence that the outcome follows the tested stride-associated address sequence/predecessor geometry under this instrumented S3-B profile. Stride is not isolated from operation-651 address/split/gap and the full preceding address history; no GDMA, cache, PSRAM, address-decoder, or silicon mechanism is established."
        ),
        "limits": [
            "PASS_PREFIX means the baseline plus 653 mapped operations were CRC- and guard-checked through operation index 652; it is not a complete 5,920-operation epoch.",
            "The operation-652 DMA timeout is INCONCLUSIVE for the unfinished transfer's copy integrity.",
            "All four cells ran on S3-B / COM27 with one firmware image and one fixed target; replication on another board remains unperformed.",
            "The first setup-capacity mismatch was rejected before host GO and mapped DMA, then restored; it is not a DMA outcome.",
            "Radio initialization was absent; no RF reception or transmission was used.",
        ],
    }


def render_markdown(summary: dict) -> str:
    rows = []
    for cell in summary["cells"]:
        rows.append(
            f"| {cell['stride']} | {cell['pre_boundary_rotation']} | {cell['shift']} | "
            f"{cell['operation_651_address']} ({'/'.join(map(str, cell['operation_651_rx_split']))}) | "
            f"{cell['operation_652_address']} | {cell['operation_652_phase_mod32']} / "
            f"{'/'.join(map(str, cell['operation_652_rx_split']))} | {cell['result']} |"
        )
    limits = "\n".join(f"- {item}" for item in summary["limits"])
    return f"""# v4.24 fixed operation-652 target crossover

Board: S3-B / COM27. Profile: `{summary['firmware_profile']}`. Image SHA-256: `{summary['image_sha256']}`. Radio initialization was absent; this was PSRAM GDMA memory-copy testing only.

| Stride | Pre-rotation | Base shift (bytes) | Operation 651 address (RX split) | Operation 652 address | Operation 652 phase / RX split | Disposition |
|---:|---:|---:|---|---|---|---|
{chr(10).join(rows)}

All four cells reached the registered operation-652 destination `0x{FIXED_TARGET_ADDRESS:08x}`, phase 28, with RX split 4/1024/24. Each 1,099-operation baseline passed. Both stride-1085 arms passed and CRC-checked 653 mapped operations through index 652. Both stride-1084 arms timed out at operation index 652 / global start attempt 1,752 after 1,751 mapped callbacks; their copy integrity remains **INCONCLUSIVE**. All candidate app installs, IQTEL2 app-only restores, and radio-off checks passed.

The operation-652 transaction had the same source, destination, stash, 1,052-byte transfer, 32-byte cache line, one TX node, one RX node, four RX link items, and 4/1024/24 RX split in every arm. Outcome followed the stride-associated tuple across both rotations at one fixed target. The immediate predecessor address/split/gap and earlier destination history still covary with stride, so this does not isolate a cause or establish a GDMA, cache, PSRAM, address-decoder, or silicon mechanism.

The initial corrected-build attempt reported a 1,192,443-byte allocation rather than the required 1,197,432 bytes. The host rejected the setup before the operation-651 layout/GO handshake; mapped DMA did not start. That failed gate and its successful radio-off restoration are retained and validated below.

{limits}

The JSON summary contains individual candidate, preflight, UART, prefix, and restoration receipt paths. Reproduce its receipt validation and regenerate this document with:

    py specimens/s3-psram-probe/summarize_v424_op652_fixed_target.py
"""


def main() -> int:
    summary = build_summary()
    output = EVIDENCE / "s3-psram-copybench-20261203-v424-op652-fixed-target-comparison"
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(summary), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

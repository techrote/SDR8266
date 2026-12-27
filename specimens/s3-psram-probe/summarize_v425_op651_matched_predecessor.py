#!/usr/bin/env python3
"""Strictly validate and summarize the S3-B v4.25 matched-predecessor matrix."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from op651_prefix_crossover import (  # noqa: E402
    BASELINE_OPERATION_COUNT,
    FIXED_TARGET_ADDRESS,
    FRAME_BYTES,
    MATCHED_PREDECESSOR_TUPLES,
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
    MATCHED_PREDECESSOR_CAPS_TOKEN,
    MATCHED_PREDECESSOR_PROFILE,
)


EVIDENCE = ROOT / "evidence" / "physical" / "auxiliary"
IMAGE_SHA256 = "1D874273E908EEA96EE086E8C6CD38EDBC3998D5054BF7C1B3D7388F8C5F9000"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
DEFAULT_RUN_ROOT = "s3-psram-copybench-20261203-v425-op651-matched-predecessor-retry1-S3-B"
FIRST_REJECTED_ROOT = "s3-psram-copybench-20261203-v425-op651-matched-predecessor-S3-B"
DEFAULT_RUN_ROOTS = {
    "S3-A": "s3-psram-copybench-20261203-v425-op651-matched-predecessor-replica1-S3-A",
    "S3-B": DEFAULT_RUN_ROOT,
}
PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
RADIO_SCOPE = "radio disabled; no RF receive or transmit; PSRAM GDMA memory copy only"
MATRIX = (
    ("1084-r0", 5076, 1084, 0, 0, "INCONCLUSIVE"),
    ("1084-r4", 740, 1084, 4, 0, "INCONCLUSIVE"),
    ("1085-r0", 4424, 1085, 0, 1, "PASS_PREFIX"),
    ("1085-r4", 84, 1085, 4, 1, "PASS_PREFIX"),
)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def transaction_for(run: dict, disposition: str) -> dict:
    if disposition == "PASS_PREFIX":
        mapped = [trial for trial in run.get("trials", []) if trial.get("trial") == 1]
        require(len(mapped) == 1, "passing cell lacks exactly one mapped prefix trial")
        return mapped[0]["gdma_snapshot"]["transaction_geometry"]
    return run["device_error"]["gdma_snapshot"]["transaction_geometry"]


def validate_transaction(transaction: dict, label: str) -> None:
    expected = {
        "valid": True,
        "current_start_attempt": 1752,
        "source_addr": "0x3FCB0E50",
        "destination_addr": f"0x{FIXED_TARGET_ADDRESS:08X}",
        "stash_addr": "0x3FCEC4D4",
        "transfer_length": FRAME_BYTES,
        "cache_line_size": 32,
        "tx_data_node_count": 1,
        "rx_data_node_count": 1,
        "rx_link_item_count": 4,
        "rx_head_length": 4,
        "rx_body_length": 1024,
        "rx_tail_length": 24,
        "rx_mount_result": 0,
        "tx_mount_result": 0,
    }
    for key, value in expected.items():
        if type(transaction.get(key)) is not type(value) or transaction.get(key) != value:
            raise ValueError(f"{label}: transaction {key} mismatch: expected {value!r}, received {transaction.get(key)!r}")


def summarize_cell(run_root: Path, spec: tuple, board_id: str) -> dict:
    label, shift, stride, rotation, bias, disposition = spec
    port = PORTS[board_id]
    directory = run_root / label
    run = read_json(directory / "fixed-target-prefix-run.json")
    session = read_json(directory / "session-summary.json")
    candidate = read_json(directory / "candidate-flash.json")
    restore = read_json(directory / "restore-baseline.json")
    preflight = read_json(directory / "pre-flash-baseline-check.json")

    require((run.get("board_id"), run.get("port")) == (board_id, port),
            f"{label}: physical board identity mismatch")
    require(run.get("profile") == MATCHED_PREDECESSOR_PROFILE and
            run.get("image_sha256") == IMAGE_SHA256,
            f"{label}: firmware profile or image digest mismatch")
    require(candidate.get("result") == "PASS" and
            candidate.get("board_id") == board_id and candidate.get("port") == port and
            candidate.get("image_sha256") == IMAGE_SHA256,
            f"{label}: candidate install receipt mismatch")
    require(preflight.get("result") == "PASS_PREFLIGHT" and
            preflight.get("pre_flash_capability_mode") == "baseline",
            f"{label}: baseline preflight did not pass")
    require(restore.get("result") == "PASS" and restore.get("board_id") == board_id and
            restore.get("port") == port and restore.get("image_sha256") == BASELINE_SHA256 and
            restore.get("safeinfo_reply", "").startswith("SAFEINFO radio=off") and
            session.get("restore_radio_off_verified") is True,
            f"{label}: baseline restore or radio-off verification failed")
    require(session.get("prefix_result") == disposition and
            session.get("restore_result") == "PASS" and
            session.get("result") in {"PASS_PREFIX_RESTORED", "INCONCLUSIVE_RESTORED"},
            f"{label}: session classification/restoration mismatch")
    require(run.get("safeinfo_before", "").startswith("SAFEINFO radio=off") and
            run.get("safeinfo_after", "").startswith("SAFEINFO radio=off") and
            run.get("radio_scope") == RADIO_SCOPE and
            run.get("firmware_info", {}).get("radio_initialized") is False and
            MATCHED_PREDECESSOR_CAPS_TOKEN in run.get("capabilities", ""),
            f"{label}: radio-off scope or exact specimen identity was not verified")

    require(run.get("configuration") == {
        "shift": shift,
        "stride": stride,
        "pre_boundary_rotation": rotation,
        "operation_651_bias_bytes": bias,
        "mapped_operation_count": PREFIX_OPERATION_COUNT,
        "fixed_operation_652_address": f"0x{FIXED_TARGET_ADDRESS:08x}",
    }, f"{label}: recorded cell differs from preregistration")
    setup = run.get("setup") or {}
    base = validate_prefix_setup(setup, shift=shift, stride=stride,
                                 pre_rotation=rotation, bias=bias,
                                 fixed_target=True, matched_predecessor=True)
    layout_record = run.get("operation_651_layout") or {}
    layout = validate_layout_event(layout_record, shift=shift, stride=stride,
                                   pre_rotation=rotation, bias=bias,
                                   fixed_target=True, matched_predecessor=True)
    require(layout.mapped_base == base and layout.op651_address == 0x3C0DE0C0 and
            layout.op652_address == FIXED_TARGET_ADDRESS and
            layout.op651_split.as_list() == [0, 1024, 28] and
            layout.op652_split.as_list() == [4, 1024, 24] and
            layout.gap_before_op652 == 32,
            f"{label}: matched adjacent destination geometry differs")
    require(run.get("runtime_map_ack") ==
            f"DSTMAP OK shift={shift} stride={stride} pre_rotation={rotation}" and
            run.get("operation_651_bias_ack") == f"OP651BIAS OK bytes={bias}" and
            run.get("host_ack", {}).get("verified") is True,
            f"{label}: runtime map/bias/host acknowledgments differ")
    validate_host_ack_event(run["host_ack"], expected_host_go_command(layout))

    trials = run.get("trials", [])
    require(bool(trials), f"{label}: 1,099-operation baseline trial missing")
    validate_prefix_baseline_trial(trials[0])
    require(trials[0].get("operations") == BASELINE_OPERATION_COUNT,
            f"{label}: baseline operation count differs")
    transaction = transaction_for(run, disposition)
    validate_transaction(transaction, label)

    if disposition == "PASS_PREFIX":
        require(run.get("result") == "PASS_PREFIX" and len(trials) == 2 and
                run.get("device_completion_result") == "VERIFIED_PREFIX_THROUGH_OPERATION_652" and
                run.get("copy_integrity_result") == "PASS_PREFIX",
                f"{label}: prefix pass classification is incomplete")
        verify_prefix_trial(trials[1], shift=shift, stride=stride,
                            pre_rotation=rotation, bias=bias,
                            fixed_target=True, matched_predecessor=True)
        mapped = trials[1]
        completion = "CRC_AND_GUARDS_VERIFIED_THROUGH_OPERATION_INDEX_652"
    else:
        error = run.get("device_error") or {}
        require(run.get("result") == "INCONCLUSIVE" and len(trials) == 1 and
                error.get("stage") == "dma_completion_timeout" and
                error.get("trial") == 1 and
                error.get("operation_index") == PREFIX_LAST_OPERATION and
                error.get("dst_address", "").lower() == f"0x{FIXED_TARGET_ADDRESS:08x}" and
                error.get("global_start_attempt_derived") == 1752 and
                error.get("application_callbacks") == 1751 and
                error.get("semaphore_give_failures") == 0 and
                run.get("device_completion_result") == "DMA_COMPLETION_TIMEOUT_IN_PREFIX" and
                run.get("copy_integrity_result") == "INCONCLUSIVE",
                f"{label}: timeout was not the preregistered op652 inconclusive")
        mapped = None
        completion = "DMA_TIMEOUT_AT_OPERATION_652_COPY_INTEGRITY_INCONCLUSIVE"

    relative = lambda filename: str((directory / filename).relative_to(ROOT)).replace("\\", "/")
    return {
        "label": label,
        "board_id": board_id,
        "port": port,
        "shift": shift,
        "stride": stride,
        "pre_boundary_rotation": rotation,
        "operation_651_bias_bytes": bias,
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
        "candidate_receipt": relative("candidate-flash.json"),
        "preflight_receipt": relative("pre-flash-baseline-check.json"),
        "prefix_receipt": relative("fixed-target-prefix-run.json"),
        "uart_transcript": relative("fixed-target-prefix-run.uart.jsonl"),
        "restore_receipt": relative("restore-baseline.json"),
    }


def validate_host_rejected_attempt(board_id: str) -> dict | None:
    if board_id != "S3-B":
        return None
    directory = EVIDENCE / FIRST_REJECTED_ROOT / "1084-r0"
    session = read_json(directory / "session-summary.json")
    candidate = read_json(directory / "candidate-flash.json")
    restore = read_json(directory / "restore-baseline.json")
    preflight = read_json(directory / "pre-flash-baseline-check.json")
    console = (directory / "prefix-run-console.txt").read_text(encoding="utf-8")
    machine_receipt = directory / "fixed-target-prefix-run.json"
    require(preflight.get("result") == "PASS_PREFLIGHT" and
            candidate.get("result") == "PASS" and candidate.get("image_sha256") == IMAGE_SHA256 and
            "ValueError: select one fixed-target mode" in console and
            not machine_receipt.exists() and
            session.get("prefix_result") is None and
            session.get("error") == "Prefix runner produced no machine-readable result",
            "the initial host-side mode-validation rejection changed")
    require(session.get("candidate_flash_attempted") is True and
            session.get("restore_result") == "PASS" and
            session.get("restore_radio_off_verified") is True and
            restore.get("result") == "PASS" and
            restore.get("image_sha256") == BASELINE_SHA256 and
            restore.get("safeinfo_reply", "").startswith("SAFEINFO radio=off"),
            "the host-rejected attempt was not safely restored")
    relative = lambda filename: str((directory / filename).relative_to(ROOT)).replace("\\", "/")
    return {
        "result": "HOST_REJECTED_BEFORE_DMA_AND_RESTORED",
        "host_error": "ValueError: select one fixed-target mode",
        "candidate_app_install": "PASS",
        "host_go_sent": False,
        "mapped_dma_started": False,
        "copy_integrity": "NOT-RUN",
        "baseline_restore": "PASS",
        "restore_radio_off_verified": True,
        "preflight_receipt": relative("pre-flash-baseline-check.json"),
        "candidate_receipt": relative("candidate-flash.json"),
        "console_receipt": relative("prefix-run-console.txt"),
        "restore_receipt": relative("restore-baseline.json"),
    }


def build_summary(run_root: Path | None = None, board_id: str = "S3-B") -> dict:
    if board_id not in PORTS:
        raise ValueError(f"unsupported board id {board_id!r}")
    run_root = run_root or (EVIDENCE / DEFAULT_RUN_ROOTS[board_id])
    cells = [summarize_cell(run_root, spec, board_id) for spec in MATRIX]
    by_label = {cell["label"]: cell for cell in cells}
    require(len({cell["operation_651_address"] for cell in cells}) == 1 and
            len({cell["operation_652_address"] for cell in cells}) == 1 and
            by_label["1084-r0"]["operation_651_address"].lower() == "0x3c0de0c0" and
            by_label["1084-r0"]["operation_652_address"].lower() == f"0x{FIXED_TARGET_ADDRESS:08x}",
            "the matrix did not hold both adjacent write destinations fixed")
    require(all(cell["operation_651_rx_split"] == [0, 1024, 28] and
                cell["gap_before_operation_652_bytes"] == 32 and
                cell["operation_652_phase_mod32"] == 28 and
                cell["operation_652_rx_split"] == [4, 1024, 24] for cell in cells),
            "the matched adjacent destination geometry changed")
    require(all(by_label[f"1084-r{rotation}"]["result"] == "INCONCLUSIVE" and
                by_label[f"1085-r{rotation}"]["result"] == "PASS_PREFIX"
                for rotation in (0, 4)),
            "the stride-associated disposition did not repeat at both rotations")

    return {
        "schema": "sdr8266.s3-v425-op651-matched-predecessor-summary.v1",
        "board": {"id": board_id, "chip": "ESP32-S3", "port": PORTS[board_id]},
        "firmware_profile": MATCHED_PREDECESSOR_PROFILE,
        "image_sha256": IMAGE_SHA256,
        "baseline_image_sha256": BASELINE_SHA256,
        "radio_scope": RADIO_SCOPE,
        "fixed_operation_651_address": "0x3c0de0c0",
        "fixed_operation_651_rx_split": [0, 1024, 28],
        "gap_before_operation_652_bytes": 32,
        "fixed_operation_652_address": f"0x{FIXED_TARGET_ADDRESS:08x}",
        "fixed_operation_652_phase_mod32": 28,
        "fixed_operation_652_rx_split": [4, 1024, 24],
        "cells": cells,
        "host_rejected_pre_dma_attempt": validate_host_rejected_attempt(board_id),
        "interpretation": (
            f"Across four {board_id} runs, the absolute destination, cache split, and 32-byte gap of both "
            "operation 651 and operation 652 were held constant. Both stride-1084 cells timed out "
            "inconclusively at operation 652; both stride-1085 cells passed CRC and guard checks "
            "through operation 652. The disposition repeated across pre-boundary rotations 0 and 4. "
            "This moves the observed association upstream of the immediate predecessor pair and "
            "toward the preceding address history/stride-associated sequence. The mapped histories "
            "before operation 651 still differ, so no single DMA, cache, PSRAM, address-decoder, or "
            "silicon mechanism is established."
        ),
        "limits": [
            "PASS_PREFIX means 1,099 baseline operations and 653 mapped operations were checked, through operation index 652; the 5,920-operation epoch was not completed.",
            "The two operation-652 timeouts are INCONCLUSIVE for copy integrity of the unfinished transfer.",
            "Both adjacent destinations were matched, but destination address history before operation 651 still differs with stride.",
            "For a fixed stride and operation-651 target, pre-rotation 0/4 is canceled by the base-shift adjustment; it does not create an independent address schedule in this bounded prefix.",
            f"All four cells used one v4.25 firmware image on {board_id} / {PORTS[board_id]}; the other-board summary is maintained separately.",
            "The first v4.25 launch on S3-B was rejected by a host mode-validation bug before host GO or mapped DMA; it is recorded separately and was restored to the radio-off baseline." if board_id == "S3-B" else "S3-A replicated all four preregistered cells after a read-only baseline preflight.",
            "Radio initialization was absent; the runs exercised PSRAM GDMA memory copies only, with no RF receive or transmit.",
        ],
    }


def render_markdown(summary: dict) -> str:
    rows = []
    for cell in summary["cells"]:
        rows.append(
            f"| {cell['stride']} | {cell['pre_boundary_rotation']} | {cell['operation_651_bias_bytes']} | "
            f"{cell['operation_651_address']} ({'/'.join(map(str, cell['operation_651_rx_split']))}) | "
            f"{cell['operation_652_address']} ({'/'.join(map(str, cell['operation_652_rx_split']))}) | "
            f"{cell['result']} | {cell['baseline_restore']} |"
        )
    limits = "\n".join(f"- {item}" for item in summary["limits"])
    rejected = summary["host_rejected_pre_dma_attempt"]
    rejected_note = (
        f"The first v4.25 launch was **{rejected['result']}**: the candidate installed, but a host validation conflict stopped before host GO and mapped DMA; IQTEL2 restoration and radio-off verification passed. This attempt is retained as a host/tooling event and is not a physical test result."
        if rejected else
        "This is an independent-board replication; the earlier S3-B host-side validation rejection is not part of this board's run."
    )
    return f"""# v4.25 matched operation-651 predecessor crossover

Board: S3-B / COM27. Profile: `{summary['firmware_profile']}`. Image SHA-256: `{summary['image_sha256']}`. Radio initialization was absent; this was PSRAM GDMA memory-copy testing only.

| Stride | Pre-rotation | Bias | Operation 651 address (RX split) | Operation 652 address (RX split) | Disposition | Restore |
|---:|---:|---:|---|---|---|---|
{chr(10).join(rows)}

Both adjacent write destinations were held fixed: operation 651 at `0x3c0de0c0`, RX split 0/1024/28; operation 652 at `0x{FIXED_TARGET_ADDRESS:08x}`, RX split 4/1024/24, with a 32-byte gap. All four 1,099-operation baseline trials passed. Both stride-1085 arms passed and CRC/guard-checked 653 mapped operations through index 652. Both stride-1084 arms timed out at operation 652 / global start attempt 1,752 after 1,751 mapped callbacks; copy integrity is **INCONCLUSIVE**. Each app install and IQTEL2 app-only radio-off restore passed.

The repeated outcome now tracks the stride-associated address history before the matched adjacent pair across two pre-boundary rotations. Earlier destination history still differs, so this narrows the location of the association without identifying a particular GDMA, cache, PSRAM, address-decoder, or silicon mechanism.

{rejected_note}

{limits}

The JSON receipt validates each cell's identity, image hash, radio-off state, allocation, live operation addresses, split/gap, host acknowledgments, deterministic baseline/prefix CRCs, transaction geometry, timeout endpoint, and restoration. Regenerate with:

    py specimens/s3-psram-probe/summarize_v425_op651_matched_predecessor.py
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=tuple(PORTS), default="S3-B")
    parser.add_argument("--evidence-root", default=None)
    args = parser.parse_args()
    run_root = (EVIDENCE / (args.evidence_root or DEFAULT_RUN_ROOTS[args.board_id])).resolve()
    if EVIDENCE.resolve() not in run_root.parents:
        raise ValueError("evidence root must remain inside the physical auxiliary evidence directory")
    summary = build_summary(run_root, args.board_id)
    suffix = "" if args.board_id == "S3-B" else f"-{args.board_id}"
    output = EVIDENCE / f"s3-psram-copybench-20261203-v425-op651-matched-predecessor-comparison{suffix}"
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(summary), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

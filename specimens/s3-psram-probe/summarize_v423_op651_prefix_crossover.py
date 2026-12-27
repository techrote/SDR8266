#!/usr/bin/env python3
"""Validate and summarize the S3-B v4.23 operation-651 prefix crossover."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from op651_prefix_crossover import (  # noqa: E402
    validate_prefix_baseline_trial,
    verify_prefix_trial,
)
from run_op651_prefix_crossover import (  # noqa: E402
    PROFILE,
    successful_prefix_completion,
)


EVIDENCE = ROOT / "evidence" / "physical" / "auxiliary"
IMAGE_SHA256 = "A322F627967A0B77F0B44EC0563B20E71BD5A3F00876C4BC78F9B068D31C548D"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
MATRIX = (
    ("1084-r0-b0", "s3-psram-copybench-20261203-v423-op651-prefix-crossover-S3-B",
     "1084-r0-b0", 1084, 0, 0, "INCONCLUSIVE"),
    ("1084-r0-bm1", "s3-psram-copybench-20261203-v423-op651-prefix-crossover-1084-r0-bm1-S3-B",
     "1084-r0-bm1", 1084, 0, -1, "INCONCLUSIVE"),
    ("1085-r4-b0", "s3-psram-copybench-20261203-v423-op651-prefix-crossover-1085-r4-b0-S3-B-retry-classifierfix",
     "1085-r4-b0", 1085, 4, 0, "PASS_PREFIX"),
    ("1085-r4-bp1", "s3-psram-copybench-20261203-v423-op651-prefix-crossover-1085-r4-bp1-S3-B",
     "1085-r4-bp1", 1085, 4, 1, "PASS_PREFIX"),
)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def summarize_cell(spec: tuple) -> dict:
    label, root, cell, stride, rotation, bias, disposition = spec
    directory = EVIDENCE / root / cell
    run = read_json(directory / "prefix-run.json")
    session = read_json(directory / "session-summary.json")
    candidate = read_json(directory / "candidate-flash.json")
    restore = read_json(directory / "restore-baseline.json")
    preflight = read_json(directory / "pre-flash-baseline-check.json")

    require((run.get("board_id"), run.get("port")) == ("S3-B", "COM27"),
            f"{label}: wrong board identity")
    require(run.get("profile") == PROFILE and run.get("image_sha256") == IMAGE_SHA256,
            f"{label}: v4.23 image identity mismatch")
    require(candidate.get("result") == "PASS" and
            candidate.get("image_sha256") == IMAGE_SHA256,
            f"{label}: candidate install failed or mismatched")
    require(preflight.get("result") == "PASS_PREFLIGHT" and
            preflight.get("pre_flash_capability_mode") == "baseline",
            f"{label}: radio-off baseline preflight failed")
    require(restore.get("result") == "PASS" and
            restore.get("image_sha256") == BASELINE_SHA256 and
            session.get("restore_radio_off_verified") is True,
            f"{label}: verified IQTEL2 restoration failed")
    require(run.get("safeinfo_before", "").startswith("SAFEINFO radio=off") and
            run.get("safeinfo_after", "").startswith("SAFEINFO radio=off"),
            f"{label}: radio-off state was not verified")
    require(run.get("runtime_map_ack") ==
            f"DSTMAP OK shift=84 stride={stride} pre_rotation={rotation}" and
            run.get("operation_651_bias_ack") == f"OP651BIAS OK bytes={bias}" and
            run.get("host_ack", {}).get("verified") is True,
            f"{label}: acknowledged configuration mismatch")
    require(run.get("configuration") == {
        "shift": 84, "stride": stride, "pre_boundary_rotation": rotation,
        "operation_651_bias_bytes": bias, "mapped_operation_count": 653,
    }, f"{label}: recorded configuration mismatch")

    trials = run.get("trials", [])
    require(bool(trials), f"{label}: baseline trial is missing")
    validate_prefix_baseline_trial(trials[0])
    require(session.get("prefix_result") == disposition,
            f"{label}: session disposition mismatch")
    layout = run["operation_651_layout"]

    if disposition == "PASS_PREFIX":
        require(run.get("result") == disposition and len(trials) == 2,
                f"{label}: complete prefix record is missing")
        verify_prefix_trial(trials[1], shift=84, stride=stride,
                            pre_rotation=rotation, bias=bias)
        mapped = trials[1]
        transaction = mapped["gdma_snapshot"]["transaction_geometry"]
        completion = "VERIFIED_PREFIX_THROUGH_OPERATION_652"
    else:
        require(run.get("result") == disposition and len(trials) == 1,
                f"{label}: timeout integrity must remain inconclusive")
        error = run.get("device_error") or {}
        require(error.get("stage") == "dma_completion_timeout" and
                error.get("trial") == 1 and error.get("operation_index") == 652 and
                error.get("global_start_attempt_derived") == 1752,
                f"{label}: endpoint differs from the registered timeout")
        mapped = None
        transaction = error["gdma_snapshot"]["transaction_geometry"]
        completion = "DMA_COMPLETION_TIMEOUT_IN_PREFIX"

    require(transaction.get("valid") is True and
            transaction.get("current_start_attempt") == 1752 and
            int(transaction.get("destination_addr", "0"), 16) ==
            int(layout["operation_652_address"], 16) and
            transaction.get("source_addr") == "0x3FCB0E50" and
            transaction.get("stash_addr") == "0x3FCEC4D4" and
            transaction.get("transfer_length") == 1052 and
            transaction.get("cache_line_size") == 32 and
            transaction.get("tx_data_node_count") == 1 and
            transaction.get("rx_data_node_count") == 1 and
            transaction.get("rx_link_item_count") == 4 and
            transaction.get("rx_mount_result") == 0 and
            transaction.get("tx_mount_result") == 0 and
            (transaction.get("rx_head_length"),
             transaction.get("rx_body_length"),
             transaction.get("rx_tail_length")) == (4, 1024, 24),
            f"{label}: measured operation-652 geometry mismatch")

    return {
        "label": label, "board_id": "S3-B", "port": "COM27",
        "shift": 84, "stride": stride, "pre_boundary_rotation": rotation,
        "operation_651_bias_bytes": bias,
        "operation_651_address": layout["operation_651_address"],
        "operation_651_rx_split": layout["operation_651_rx_split"],
        "gap_before_operation_652_bytes": layout["gap_before_operation_652_bytes"],
        "operation_652_address": layout["operation_652_address"],
        "operation_652_phase_mod32": int(layout["operation_652_address"], 16) % 32,
        "operation_652_rx_split": layout["operation_652_rx_split"],
        "baseline_result": trials[0]["result"],
        "mapped_prefix_result": mapped.get("result") if mapped else None,
        "mapped_prefix_operations": mapped.get("operations") if mapped else None,
        "mapped_prefix_through_index": mapped.get("verified_through_operation_index") if mapped else None,
        "mapped_prefix_crc32": mapped.get("actual_crc32") if mapped else None,
        "operation_652_transaction": transaction,
        "result": disposition, "device_completion_result": completion,
        "candidate_flash": "PASS", "baseline_restore": "PASS",
        "restore_radio_off_verified": True,
        "uart_transcript": str((directory / "prefix-run.uart.jsonl").relative_to(ROOT)).replace("\\", "/"),
        "prefix_receipt": str((directory / "prefix-run.json").relative_to(ROOT)).replace("\\", "/"),
        "restore_receipt": str((directory / "restore-baseline.json").relative_to(ROOT)).replace("\\", "/"),
    }


def validate_historical_classifier_attempt() -> dict:
    directory = EVIDENCE / "s3-psram-copybench-20261203-v423-op651-prefix-crossover-1085-r4-b0-S3-B" / "1085-r4-b0"
    run = read_json(directory / "prefix-run.json")
    session = read_json(directory / "session-summary.json")
    trials = run.get("trials", [])
    require(run.get("result") == "FAIL" and
            run.get("device_completion_result") == "INCOMPLETE_OR_FAILED_PREFIX" and
            len(trials) == 2, "retained classifier-defect evidence changed unexpectedly")
    validate_prefix_baseline_trial(trials[0])
    verify_prefix_trial(trials[1], shift=84, stride=1085, pre_rotation=4, bias=0)
    done = next((event for event in run.get("device_events", [])
                 if event.get("type") == "done"), None)
    require(done is not None and "result" not in done and
            successful_prefix_completion(done, len(trials),
                                         run.get("host_ack", {}).get("verified") is True),
            "retained firmware completion does not match the corrected success rule")
    require(session.get("restore_result") == "PASS" and
            session.get("restore_radio_off_verified") is True,
            "classifier-defect attempt did not restore safely")
    return {
        "old_session_result": session.get("result"),
        "raw_trial_disposition": "PASS_PREFIX",
        "replayed_with_corrected_classifier": "PASS_PREFIX",
        "cause": "Successful firmware done record omits a result field; earlier host runner required result=PASS.",
        "repeated_after_fix": True,
        "uart_transcript": str((directory / "prefix-run.uart.jsonl").relative_to(ROOT)).replace("\\", "/"),
    }


def build_summary() -> dict:
    cells = [summarize_cell(spec) for spec in MATRIX]
    by_label = {cell["label"]: cell for cell in cells}
    require(by_label["1084-r0-b0"]["operation_652_address"] ==
            by_label["1084-r0-bm1"]["operation_652_address"],
            "operation-651 bias moved the 1084/rotation-0 target")
    require(by_label["1085-r4-b0"]["operation_652_address"] ==
            by_label["1085-r4-bp1"]["operation_652_address"],
            "operation-651 bias moved the 1085/rotation-4 target")
    require(by_label["1084-r0-b0"]["result"] ==
            by_label["1084-r0-bm1"]["result"] == "INCONCLUSIVE" and
            by_label["1085-r4-b0"]["result"] ==
            by_label["1085-r4-bp1"]["result"] == "PASS_PREFIX",
            "outcome did not replicate across both predecessor biases")
    delta = (int(by_label["1085-r4-b0"]["operation_652_address"], 16) -
             int(by_label["1084-r0-b0"]["operation_652_address"], 16))
    require(delta == 4992, "operation-652 address delta changed")
    return {
        "schema": "sdr8266.s3-v423-op651-prefix-crossover-summary.v1",
        "board": {"id": "S3-B", "chip": "ESP32-S3", "port": "COM27"},
        "image_sha256": IMAGE_SHA256, "baseline_image_sha256": BASELINE_SHA256,
        "radio_scope": "radio disabled; PSRAM GDMA memory-copy test only",
        "cells": cells, "operation_652_destination_delta_bytes": delta,
        "interpretation": (
            "Each mapping tuple kept its disposition across the two operation-651 "
            "bias settings. The predecessor split/gap therefore is not sufficient "
            "to explain the contrast. Operation 652 remained phase 28 with the "
            "same measured RX split, but its absolute destination moved by 4,992 "
            "bytes between tuples. Stride, pre-boundary rotation, address sequence, "
            "and phase history still covary; no mechanism is isolated."
        ),
        "limits": [
            "PASS_PREFIX means the baseline plus 653 mapped operations were CRC- and guard-checked through operation index 652; it is not a complete 5920-operation epoch.",
            "The operation-652 timeout is INCONCLUSIVE for the unfinished transfer's copy integrity.",
            "All evidence is from S3-B / COM27 and this instrumented firmware profile.",
            "Radio initialization was absent; no RF receive or transmission was used.",
        ],
        "historical_classifier_attempt": validate_historical_classifier_attempt(),
    }


def render_markdown(summary: dict) -> str:
    rows = []
    for cell in summary["cells"]:
        rows.append(
            f"| {cell['stride']} / {cell['pre_boundary_rotation']} / "
            f"{cell['operation_651_bias_bytes']:+d} | "
            f"{cell['operation_651_rx_split']} / {cell['gap_before_operation_652_bytes']} | "
            f"{cell['operation_652_address']} | {cell['operation_652_phase_mod32']} / "
            f"{cell['operation_652_rx_split']} | {cell['result']} |"
        )
    limits = "\n".join(f"- {item}" for item in summary["limits"])
    return f"""# v4.23 operation-651 prefix crossover

Board: S3-B / COM27. Image SHA-256: {summary['image_sha256']}. Radio initialization was absent; this was PSRAM GDMA memory-copy testing only.

| Stride / pre-rotation / op651 bias | Operation 651 RX split / gap | Operation 652 destination | Operation 652 phase / RX split | Disposition |
|---|---|---|---|---|
{chr(10).join(rows)}

Each mapping tuple kept its disposition across its two operation-651 bias settings. Changing the predecessor address, RX split, and inter-write gap did not change the outcome. Both 1084/rotation-0 arms timed out at mapped operation 652 (global start attempt 1752) after the 1099-operation baseline passed. Both 1085/rotation-4 arms passed the baseline and CRC-checked all 653 mapped operations through operation index 652.

The physical operation-652 records share source 0x3FCB0E50, stash 0x3FCEC4D4, a 1052-byte transfer, 32-byte cache line, one TX node, one RX node, four RX link items, zero mount results, phase 28, and RX split 4/1024/24 bytes. The destination moves from 0x3C0DD17C in the timeout tuple to 0x3C0DE4FC in the passing tuple, a 4992-byte displacement. This does not identify a cause: stride and pre-rotation covary, as do absolute address sequence and prior phase history.

All candidate app installs and IQTEL2 app-only restores passed. SAFEINFO verified radio off after every run. The first 1085/rotation-4/bias-0 run is retained with an incorrect host FAIL: both raw trial records show PASS, but the success completion omits a result field that the initial host classifier required. The classifier was corrected and a repeated arm passed with a matching PASS_PREFIX receipt. The paired JSON records the replay validation.

{limits}

Reproduce the validation with:

    py specimens/s3-psram-probe/summarize_v423_op651_prefix_crossover.py
"""


def main() -> int:
    summary = build_summary()
    output = EVIDENCE / "s3-psram-copybench-20261203-v423-op651-prefix-crossover-comparison"
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(summary), encoding="utf-8")
    print(output.with_suffix(".md"))
    print(output.with_suffix(".json"))
    print(json.dumps({
        "cells": [{"label": cell["label"], "result": cell["result"]}
                  for cell in summary["cells"]],
        "operation_652_destination_delta_bytes": summary["operation_652_destination_delta_bytes"],
        "historical_classifier_replay": summary["historical_classifier_attempt"]["replayed_with_corrected_classifier"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(2)

#!/usr/bin/env python3
"""Validate and summarize v4.40.4 post-result GDMA state observations."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

import plan_v4404_post_result_state_only as plan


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
    return {"sample_index": index, "requested_elapsed_ms": requested, "actual_elapsed_us": actual_us, "states": states}


def validate_history_receipt(receipt: dict, expected_history: str, label: str) -> None:
    """The runner records the selected history in config and its device ACK, not a top-level field."""
    observed = (receipt.get("configuration") or {}).get("history_order")
    acknowledgement = receipt.get("operation_651_history_ack")
    require(observed == expected_history, f"{label}: runner history configuration mismatch")
    require(acknowledgement == f"OP651HISTORY OK mode={expected_history}",
            f"{label}: device history acknowledgement mismatch")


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
        "session_summary": summary_path.relative_to(ROOT).as_posix(),
        "runner_receipt": runner_path.relative_to(ROOT).as_posix(),
        "restore_receipt": summary.get("restore_receipt"),
    }


def build_summary(attempt: int) -> dict:
    image = plan.IMAGE
    require(image.is_file() and sha256(image) == plan.IMAGE_SHA256, "v4.40.4 image is missing or changed")
    build_receipt = ROOT / "specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.40.4-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control.json"
    require(build_receipt.is_file(), "v4.40.4 build receipt is missing")
    build = read_json(build_receipt)
    require(build.get("profile") == plan.PROFILE and build.get("sha256", "").upper() == plan.IMAGE_SHA256, "build receipt does not match the candidate image")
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
    return {
        "schema": "sdr8266.s3-v4404-post-result-state-only-gdma-state-observation-comparison.v1",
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
        "samples_by_history": {key: value for key, value in sorted(by_history.items())},
        "cells": cells,
        "interpretation_limits": [
            "Each state-register sample is a task-context read; GDMA was not frozen.",
            "Only bits 17:0 are decoded as the current descriptor address; upper raw bits are uninterpreted.",
            "Post-timeout samples are not completed descriptor snapshots or proof of ownership.",
            "The measurement is a radio-off internal-memory-to-quad-PSRAM GDMA experiment, not RF evidence.",
        ],
        "radio_scope": "radio initialization absent; no RF receive or transmit; internal-memory-to-quad-PSRAM GDMA only",
    }


def render_markdown(summary: dict, json_hash: str) -> str:
    rows = []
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
    return f"""# v4.40.4 post-result GDMA state observations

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

Each cell retains the ordered 0, 10, 100 and 1000 ms post-result reads. The table shows the raw RX/TX words and documented low18 address decode at 1000 ms.

| Board | Cell | History | Result | Completed copies | Timeout operation / callbacks | RX raw / low18 | TX raw / low18 |
|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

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
    stem = f"s3-psram-copybench-20261204-v4404-post-result-ceil-delay-state-only-campaign-attempt{args.attempt:02d}-comparison{tag}"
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

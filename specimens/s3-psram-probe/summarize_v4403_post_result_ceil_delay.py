#!/usr/bin/env python3
"""Validate and summarize v4.40.3 post-result GDMA state observations."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import plan_v4403_post_result as plan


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
    require(receipt.get("profile") == plan.PROFILE and receipt.get("history_window") == expected_history, f"{board}/{cell}: runner profile/history mismatch")
    require(receipt.get("image_sha256", "").upper() == expected_hash, f"{board}/{cell}: runner image mismatch")
    require(receipt.get("setup_only_requested") is False, f"{board}/{cell}: capture is marked setup-only")
    require(str(receipt.get("safeinfo_after", "")).startswith("SAFEINFO radio=off"), f"{board}/{cell}: candidate radio-off state not verified")
    samples = receipt.get("post_result_gdma_snapshots")
    require(isinstance(samples, list) and len(samples) == len(REQUESTED_MS), f"{board}/{cell}: four post-result samples are required")
    validated = [validate_sample(item, index, board, cell) for index, item in enumerate(samples)]
    require([item["actual_elapsed_us"] for item in validated] == sorted(item["actual_elapsed_us"] for item in validated), f"{board}/{cell}: sample times moved backwards")
    return {
        "board_id": board,
        "cell": cell,
        "history_window": expected_history,
        "repeat": int(cell.rsplit("r", 1)[1]),
        "disposition": summary["result"],
        "runner_result": receipt["result"],
        "trial_count": len(receipt.get("trials") or []),
        "post_result_samples": validated,
        "session_summary": summary_path.relative_to(ROOT).as_posix(),
        "runner_receipt": runner_path.relative_to(ROOT).as_posix(),
        "restore_receipt": summary.get("restore_receipt"),
    }


def build_summary(attempt: int) -> dict:
    image = plan.IMAGE
    require(image.is_file() and sha256(image) == plan.IMAGE_SHA256, "v4.40.3 image is missing or changed")
    build_receipt = ROOT / "specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.40.3-state-registers-1752-post-result-ceil-delay-v3.18-control.json"
    require(build_receipt.is_file(), "v4.40.3 build receipt is missing")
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
    return {
        "schema": "sdr8266.s3-v4403-post-result-ceil-delay-state-observation-comparison.v1",
        "candidate_profile": plan.PROFILE,
        "image_sha256": plan.IMAGE_SHA256,
        "build_receipt": build_receipt.relative_to(ROOT).as_posix(),
        "build_receipt_sha256": sha256(build_receipt),
        "gdma_instrumentation_patch_sha256": build.get("gdma_instrumentation_patch_sha256"),
        "capture_cells": len(cells),
        "physical_disposition": disposition,
        "cell_results": dict(counts),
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
        rows.append(
            f"| {cell['board_id']} | {cell['cell']} | {cell['history_window']} | {cell['disposition']} | "
            f"{last['states']['rx']['raw']} / {last['states']['rx']['current_descriptor_addr_low18']} | "
            f"{last['states']['tx']['raw']} / {last['states']['tx']['current_descriptor_addr_low18']} |"
        )
    return f"""# v4.40.3 post-result GDMA state observations

## Result

- Physical disposition: **{summary['physical_disposition']}** across {summary['capture_cells']} cells.
- Candidate image SHA-256: `{summary['image_sha256']}`.
- Build receipt SHA-256: `{summary['build_receipt_sha256']}`.
- Radio scope: {summary['radio_scope']}.
- Every accepted cell includes a verified IQTEL2 restore with radio off.

## One-second state samples

Each cell retains the ordered 0, 10, 100 and 1000 ms post-result reads. The table shows the raw RX/TX words and documented low18 address decode at 1000 ms.

| Board | Cell | History | Result | RX raw / low18 | TX raw / low18 |
|---|---|---|---|---|---|
{chr(10).join(rows)}

## Interpretation limits

""" + "\n".join(f"- {item}" for item in summary["interpretation_limits"]) + f"""

The per-sample records and restoration receipts are linked in the JSON artifact. JSON SHA-256: `{json_hash}`.
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", type=int, default=1)
    args = parser.parse_args()
    if args.attempt < 1:
        parser.error("--attempt must be positive")
    summary = build_summary(args.attempt)
    stem = f"s3-psram-copybench-20261204-v4403-post-result-ceil-delay-campaign-attempt{args.attempt:02d}-comparison"
    output = EVIDENCE / stem
    output.parent.mkdir(parents=True, exist_ok=True)
    json_path = output.with_suffix(".json")
    markdown_path = output.with_suffix(".md")
    json_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    json_hash = sha256(json_path)
    markdown_path.write_text(render_markdown(summary, json_hash) + "\n", encoding="utf-8")
    print(f"validated {summary['capture_cells']} cells: {summary['physical_disposition']}")
    print(f"JSON SHA-256 {json_hash}")
    print(markdown_path.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Validate the v4.25 matched-predecessor replication across both S3 boards."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from summarize_v425_op651_matched_predecessor import (
    BASELINE_SHA256,
    DEFAULT_RUN_ROOTS,
    EVIDENCE,
    IMAGE_SHA256,
    MATRIX,
    build_summary,
    read_json,
    require,
)


INITIAL_PREFLIGHT = EVIDENCE / "s3-luna-ready-20261203-preflight" / "S3-A-COM16.json"


def build_pair_summary() -> dict:
    preflight = read_json(INITIAL_PREFLIGHT)
    require(preflight.get("schema") == "s3-app-only-flash/1" and
            preflight.get("result") == "PASS_PREFLIGHT" and
            preflight.get("board_id") == "S3-A" and preflight.get("port") == "COM16" and
            preflight.get("image_sha256") == BASELINE_SHA256 and
            preflight.get("pre_flash_capability_mode") == "baseline" and
            preflight.get("pre_flash_status_verified") is True,
            "S3-A read-only baseline preflight did not pass on COM16")

    summaries = {
        board_id: build_summary(EVIDENCE / DEFAULT_RUN_ROOTS[board_id], board_id)
        for board_id in ("S3-A", "S3-B")
    }
    a, b = summaries["S3-A"], summaries["S3-B"]
    require(a["image_sha256"] == b["image_sha256"] == IMAGE_SHA256 and
            a["baseline_image_sha256"] == b["baseline_image_sha256"] == BASELINE_SHA256,
            "board runs do not use the same registered candidate and restore images")
    require(a["firmware_profile"] == b["firmware_profile"],
            "firmware profile differs between boards")

    by_label = {board: {cell["label"]: cell for cell in summary["cells"]}
                for board, summary in summaries.items()}
    comparisons = []
    for label, _shift, stride, rotation, bias, disposition in MATRIX:
        ca, cb = by_label["S3-A"][label], by_label["S3-B"][label]
        require((ca["stride"], ca["pre_boundary_rotation"], ca["operation_651_bias_bytes"], ca["result"]) ==
                (stride, rotation, bias, disposition),
                f"S3-A {label}: disposition/configuration differs from preregistration")
        require((cb["stride"], cb["pre_boundary_rotation"], cb["operation_651_bias_bytes"], cb["result"]) ==
                (stride, rotation, bias, disposition),
                f"S3-B {label}: disposition/configuration differs from preregistration")
        for cell in (ca, cb):
            require(cell["operation_651_address"].lower() == "0x3c0de0c0" and
                    cell["operation_651_rx_split"] == [0, 1024, 28] and
                    cell["operation_652_address"].lower() == "0x3c0de4fc" and
                    cell["operation_652_rx_split"] == [4, 1024, 24] and
                    cell["gap_before_operation_652_bytes"] == 32 and
                    cell["restore_radio_off_verified"] is True,
                    f"{cell['board_id']} {label}: target geometry or restore mismatch")
        comparisons.append({
            "cell": label,
            "stride": stride,
            "pre_boundary_rotation": rotation,
            "operation_651_bias_bytes": bias,
            "S3-A_COM16": ca["result"],
            "S3-B_COM27": cb["result"],
            "replicated": ca["result"] == cb["result"] == disposition,
        })

    return {
        "schema": "sdr8266.s3-v425-two-board-replication.v1",
        "comparison_result": "PASS_REPLICATED_CONFIGURATION_DISPOSITION",
        "firmware_profile": a["firmware_profile"],
        "candidate_image_sha256": IMAGE_SHA256,
        "baseline_image_sha256": BASELINE_SHA256,
        "radio_scope": "radio disabled; no RF receive or transmit; PSRAM GDMA memory copy only",
        "boards": {
            board: {
                "port": summary["board"]["port"],
                "chip": summary["board"]["chip"],
                "matrix_summary": str((EVIDENCE / (
                    "s3-psram-copybench-20261203-v425-op651-matched-predecessor-comparison"
                    if board == "S3-B" else
                    "s3-psram-copybench-20261203-v425-op651-matched-predecessor-comparison-S3-A"
                )).relative_to(EVIDENCE)).replace("\\", "/") + ".json",
                "baseline_restored_and_radio_off": all(
                    cell["restore_radio_off_verified"] for cell in summary["cells"]
                ),
            }
            for board, summary in summaries.items()
        },
        "s3a_read_only_preflight": {
            "result": "PASS_PREFLIGHT",
            "receipt": str(INITIAL_PREFLIGHT.relative_to(EVIDENCE)).replace("\\", "/"),
            "write_performed": False,
        },
        "cells": comparisons,
        "interpretation": (
            "All four preregistered dispositions replicated on both enrolled ESP32-S3 boards: "
            "stride 1084 timed out inconclusively at operation 652 for rotations 0 and 4; "
            "stride 1085 passed CRC and guard checks through the 653-operation prefix for both "
            "rotations. The effective operation-651/652 addresses, splits, and gap were held "
            "constant. This establishes repeatability across these two specimens for this image "
            "and test profile, not the underlying hardware mechanism or full-epoch reliability. "
            "Because the fixed operation-651 target makes the base shift absorb pre-rotation 0/4, "
            "each stride contributes one unique operation-index address schedule, not two independent histories."
        ),
        "limits": [
            "The comparison validates configuration-level replication on two boards; both share the same model, firmware image, USB host, and environment.",
            "PASS_PREFIX covers 1,099 baseline operations plus 653 mapped operations through index 652, not the complete 5,920-operation epoch.",
            "Stride-associated address history before operation 651 differs; no GDMA, cache, PSRAM, address-decoder, or silicon mechanism is identified.",
            "Within each stride, rotations 0 and 4 produce the same bounded operation-index address history after the base shift is chosen to hold operation 651 fixed.",
            "Stride-1084 timeouts remain INCONCLUSIVE for the unfinished transfer's copy integrity.",
            "No RF receive or transmit occurred; all eight candidate/restore arms and final radio-off checks passed.",
        ],
    }


def render_markdown(summary: dict) -> str:
    rows = "\n".join(
        f"| {cell['stride']} | {cell['pre_boundary_rotation']} | {cell['S3-A_COM16']} | {cell['S3-B_COM27']} | {cell['replicated']} |"
        for cell in summary["cells"]
    )
    limits = "\n".join(f"- {item}" for item in summary["limits"])
    return f"""# v4.25 S3-pair matched-predecessor replication

Comparison: **{summary['comparison_result']}**. Candidate image SHA-256: `{summary['candidate_image_sha256']}`. Radio initialization was absent; the experiment used PSRAM GDMA memory copies only.

| Stride | Pre-rotation | S3-A / COM16 | S3-B / COM27 | Same disposition |
|---:|---:|---|---|---|
{rows}

Both boards held operation 651 at `0x3C0DE0C0` / RX split 0/1024/28 and operation 652 at `0x3C0DE4FC` / RX split 4/1024/24, separated by 32 bytes. The 1084 timeout / 1085 prefix-pass pattern replicated across both boards and both rotations. Each physical cell restored the IQTEL2 baseline and verified radio off. S3-A had an additional read-only baseline preflight before flashing.

The agreement establishes configuration-level repeatability across the two enrolled specimens for this firmware and host setup. The preceding mapped address history still covaries with stride, so no lower-level mechanism or full-epoch reliability is established.

{limits}

Each board's linked JSON summary validates its individual cell receipts; this pair comparison rebuilds both summaries from those raw receipts.
"""


def main() -> int:
    summary = build_pair_summary()
    output = EVIDENCE / "s3-psram-copybench-20261203-v425-s3-pair-replication"
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(summary), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

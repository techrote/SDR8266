#!/usr/bin/env python3
"""Validate and compare the twelve radio-off v4.33 attempt-1752 cells."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "evidence" / "physical" / "auxiliary"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v433_tx_start_fifo_1752 as plan  # noqa: E402
import summarize_v432_pretx_rx_fifo_1752 as v432  # noqa: E402


PROFILE = plan.PROFILE
CAPS_TOKEN = "COPYBENCH_V4330_OP651_RUNTIME_HISTORY_WINDOW_TX_START_RX_FIFO_1752_V311_CONTROL"
IMAGE_NAME = "s3-psram-spool-copybench-4.33.0-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control.bin"
BUILD_NAME = "copybench-build-receipt-4.33.0-op651-runtime-history-window-tx-start-rx-fifo-1752-capture-v3.11-control.json"
SESSION_CELL_SCHEMA = "sdr8266.s3-v433-runtime-history-tx-start-rx-fifo-1752-session-cell.v1"
RUN_ROOTS = {
    "S3-A": "s3-psram-copybench-20261203-v433-runtime-history-tx-start-rx-fifo-1752-S3-A",
    "S3-B": "s3-psram-copybench-20261203-v433-runtime-history-tx-start-rx-fifo-1752-S3-B",
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def validate_tx_start_snapshot(snapshot: dict, label: str) -> dict:
    require(isinstance(snapshot, dict) and snapshot.get("valid") is True and
            snapshot.get("current_start_attempt") == 1752 and
            snapshot.get("completed_start_attempts_before") == 1751 and
            snapshot.get("sample_stage") == 2,
            f"{label}: attempt-1752 in-TX-start RX FIFO sample is absent or misindexed")
    require(type(snapshot.get("rx_start_result")) is int and snapshot["rx_start_result"] == 0 and
            type(snapshot.get("tx_start_result")) is int and snapshot["tx_start_result"] == 0 and
            type(snapshot.get("rx_fifo_status")) is int and
            0 <= snapshot["rx_fifo_status"] <= 0xFFFFFFFF,
            f"{label}: inside-TX-start sample has invalid start results/register value")
    return snapshot


def configure_v433() -> None:
    build_path = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / BUILD_NAME
    image_path = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / IMAGE_NAME
    build = json.loads(build_path.read_text(encoding="utf-8-sig"))
    image_sha = hashlib.sha256(image_path.read_bytes()).hexdigest().upper()
    require(build.get("profile") == PROFILE and build.get("artifact") == IMAGE_NAME and
            build.get("sha256", "").upper() == image_sha and
            build.get("radio_initialization") == "absent" and
            build.get("op651_runtime_history_window_tx_start_rx_fifo_1752_control_instrumentation") is True and
            build.get("op651_runtime_history_window_tx_start_rx_fifo_1752_compile_definition_verified") is True and
            build.get("op651_runtime_history_window_pre_tx_rx_fifo_1752_control_instrumentation") is True and
            build.get("op651_runtime_history_window_pre_tx_rx_fifo_1752_compile_definition_verified") is True,
            "v4.33 build receipt does not match the exact radio-off candidate image")

    v432.PROFILE = PROFILE
    v432.CAPS_TOKEN = CAPS_TOKEN
    v432.IMAGE_NAME = IMAGE_NAME
    v432.BUILD_NAME = BUILD_NAME
    v432.SESSION_CELL_SCHEMA = SESSION_CELL_SCHEMA
    v432.POST_START_SAMPLE_STAGE = 3
    v432.RUN_ROOTS = RUN_ROOTS
    v432.plan = plan


def decode_rx_l1_fifo_status(raw: int) -> dict:
    return v432.decode_rx_l1_fifo_status(raw)


def build_summary() -> dict:
    configure_v433()
    summary = v432.build_summary()
    summary["schema"] = "sdr8266.s3-v433-runtime-history-tx-start-rx-fifo-1752-twelve-cell-summary.v1"
    summary["experiment"] = (
        "Same-image runtime history crossover with one RX FIFO status read inside TX gdma_start "
        "after the TX hardware start request at operation 652"
    )
    summary["firmware_profile"] = PROFILE
    summary["tx_start_rx_fifo_snapshot_contract"] = plan.build_plan()["tx_start_rx_fifo_snapshot_contract"]
    summary["post_start_snapshot_comparison"]["capture_stage"] = (
        "after both RX and TX gdma_start calls return; sample_stage=3 for v4.33"
    )

    for cell in summary["cells"]:
        root = EVIDENCE / RUN_ROOTS[cell["board_id"]]
        run_path = root / f"{cell['history_order']}-r{cell['repeat']}" / "fixed-target-prefix-run.json"
        run = v432.v431.base.read_json(run_path)
        error = run.get("device_error") or {}
        gdma = error.get("gdma_snapshot")
        if not isinstance(gdma, dict):
            trials = run.get("trials") or []
            gdma = trials[-1].get("gdma_snapshot") if trials else None
        sample = validate_tx_start_snapshot(
            (gdma or {}).get("tx_start_rx_fifo_snapshot_1752") if isinstance(gdma, dict) else None,
            f"{cell['board_id']}/{cell['history_order']}-r{cell['repeat']}",
        )
        cell["tx_start_rx_fifo_snapshot_1752"] = sample
        cell["tx_start_rx_l1_fifo"] = decode_rx_l1_fifo_status(sample["rx_fifo_status"])

    by_mode = {}
    for mode in ("head", "early", "late"):
        cells = [cell for cell in summary["cells"] if cell["history_order"] == mode]
        by_mode[mode] = {
            "cells": len(cells),
            "samples": [cell["tx_start_rx_fifo_snapshot_1752"] for cell in cells],
            "raw_status_values": sorted({
                cell["tx_start_rx_fifo_snapshot_1752"]["rx_fifo_status"] for cell in cells
            }),
            "decoded_rx_l1_fifo": [cell["tx_start_rx_l1_fifo"] for cell in cells],
        }
    summary["tx_start_rx_fifo_comparison"] = {
        "captured_cells": len(summary["cells"]),
        "capture_stage": (
            "inside TX gdma_start immediately after gdma_hal_start_with_desc() and before "
            "the TX channel critical section exits; status may advance between the start request and read"
        ),
        "by_history_mode": by_mode,
        "interpretation_limit": (
            "This read localizes when a history-associated value is observable relative to the software "
            "start path. It is not atomic at the hardware start edge, does not prove cause, and may perturb "
            "asynchronous timing."
        ),
    }
    summary["rx_l1_fifo_comparison"]["by_history_mode"] = {
        mode: {
            "cells": len([cell for cell in summary["cells"] if cell["history_order"] == mode]),
            "pre_start": [cell["pre_start_rx_l1_fifo"] for cell in summary["cells"]
                          if cell["history_order"] == mode],
            "pre_tx": [cell["pre_tx_rx_l1_fifo"] for cell in summary["cells"]
                       if cell["history_order"] == mode],
            "inside_tx_start": [cell["tx_start_rx_l1_fifo"] for cell in summary["cells"]
                                if cell["history_order"] == mode],
            "post_start": [cell["post_start_rx_l1_fifo"] for cell in summary["cells"]
                           if cell["history_order"] == mode],
        }
        for mode in ("head", "early", "late")
    }
    by_stage = {
        stage: {
            mode: [
                cell[f"{field}_rx_l1_fifo"]
                for cell in summary["cells"]
                if cell["history_order"] == mode
            ]
            for mode in ("head", "early", "late")
        }
        for stage, field in (
            ("pre_start", "pre_start"),
            ("pre_tx", "pre_tx"),
            ("inside_tx_start", "tx_start"),
            ("after_both", "post_start"),
        )
    }
    inside_signatures = {
        (value["byte_count"], value["full"], value["empty"])
        for values in by_stage["inside_tx_start"].values()
        for value in values
    }
    post_signatures = {
        mode: {
            (value["byte_count"], value["full"], value["empty"])
            for value in values
        }
        for mode, values in by_stage["after_both"].items()
    }
    history_separates_after_both = (
        len(inside_signatures) == 1 and
        len(post_signatures["head"]) == 1 and
        len(post_signatures["early"]) == 1 and
        len(post_signatures["late"]) == 1 and
        post_signatures["head"] != post_signatures["early"] and
        post_signatures["early"] == post_signatures["late"]
    )
    summary["history_state_localization"] = {
        "by_stage_and_history": by_stage,
        "inside_tx_start_uniform_across_modes": len(inside_signatures) == 1,
        "after_both_head_differs_from_early_late": history_separates_after_both,
        "first_observed_separation": (
            "after_both_start_calls; the inside-TX-start sample is uniform across all history modes"
            if history_separates_after_both else
            "not established by the observed stage signatures"
        ),
        "temporal_interval": (
            "after the inside-TX-start sample and before the after-both-start snapshot"
            if history_separates_after_both else "not established"
        ),
        "interpretation_limit": (
            "The bracket contains hardware progress and the added MMIO read; it is temporal localization, "
            "not causal proof."
        ),
    }
    summary["next_experiment"] = (
        "Add one attempt-1752 RX INFIFO_STATUS read immediately after the TX channel critical section exits "
        "but before gdma_start_with_rx_fifo_status() returns. Compare it with the current inside-lock stage "
        "2 sample and after-both stage 3 snapshot across the same twelve counterbalanced cells. This locates "
        "whether the head-history 24-to-20-byte change is already visible at unlock or later in the RX EOF "
        "callback interval; retain the result as temporal evidence only."
    )
    return summary


def render_markdown(summary: dict) -> str:
    report = v432.render_markdown(summary)
    report = report.replace(
        "# v4.32 attempt-1752 pre-TX RX FIFO comparison",
        "# v4.33 attempt-1752 TX-start RX FIFO comparison",
        1,
    )
    report = report.replace(
        "This radio-off PSRAM copy experiment retains the v4.30 pre-start snapshot and the v4.31 after-both-start snapshot. It adds one read of RX INFIFO_STATUS immediately after RX gdma_start() returns and before TX gdma_start() is called. The read value is stored after TX returns. It performs no status clear, descriptor-memory read, or RF initialization.",
        "This radio-off PSRAM copy experiment retains the v4.30 pre-start and v4.32 pre-TX samples. It adds one RX INFIFO_STATUS read inside TX gdma_start immediately after the TX start request, before the TX channel lock exits. The after-both snapshot is stage 3. No status is cleared, descriptor memory is read, or RF initialized.",
        1,
    )
    report = report.replace(
        "The v4.32 comparison found identical empty RX FIFO state immediately before TX start, followed by a history-linked difference after both start calls. The extra inside-call sample tests when this state becomes visible. It does not prove that a state transition caused the separate head-history timeout, and the added MMIO read may perturb the sequence.",
        "Across all twelve cells, the pre-start and pre-TX samples are empty. The new inside-TX-start sample is 24 bytes/full in head, early, and late modes. The after-both snapshot first separates the history modes: head is 20 bytes/not-full while early and late remain 24 bytes/full. The sampled change therefore falls after the inside-TX read and before the after-both read; this interval includes hardware progress and instrumentation effects, so causality is not established.",
        1,
    )
    report = report.replace(
        "A history-linked state before TX start localizes the association to the RX start interval or earlier. A difference visible only after both calls localizes it to the interval containing TX start. Neither result proves cause, and the extra MMIO read may change timing.",
        "The inside-TX-start value is uniform across history modes; the first sampled separation appears only after both start calls return. The next discriminator samples once immediately after the TX critical section exits and before the instrumented start function returns. The new read may also perturb timing, and the result will remain temporal rather than causal evidence.",
        1,
    )
    comparison = summary["tx_start_rx_fifo_comparison"]["by_history_mode"]
    lines = [
        "",
        "## RX FIFO at the TX start boundary",
        "",
        "| History | Cells | Inside-TX raw status values | Decoded L1 states |",
        "|---|---:|---|---|",
    ]
    for mode in ("head", "early", "late"):
        item = comparison[mode]
        decoded = ", ".join(
            f"{value['byte_count']} B/full={int(value['full'])}/empty={int(value['empty'])}"
            for value in item["decoded_rx_l1_fifo"]
        )
        values = ", ".join(f"0x{value:08X}" for value in item["raw_status_values"])
        lines.append(f"| {mode} | {item['cells']} | {values} | {decoded} |")
    lines.extend([
        "",
        "The ESP32-S3 INFIFO_STATUS L1 byte count is bits [11:6], full is bit 0, and empty is bit 1. "
        "The sampled status may advance after the TX start request and before the CPU read. This temporal "
        "association does not establish a hardware cause; the additional MMIO read can perturb timing.",
        "",
    ])
    return report + "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root-s3-a", default=RUN_ROOTS["S3-A"])
    parser.add_argument("--run-root-s3-b", default=RUN_ROOTS["S3-B"])
    parser.add_argument(
        "--output-stem",
        default="s3-psram-copybench-20261203-v433-runtime-history-tx-start-rx-fifo-1752-comparison",
    )
    args = parser.parse_args(argv)
    RUN_ROOTS["S3-A"] = args.run_root_s3_a
    RUN_ROOTS["S3-B"] = args.run_root_s3_b
    v432.RUN_ROOTS = RUN_ROOTS
    summary = build_summary()
    output = EVIDENCE / args.output_stem
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(summary), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

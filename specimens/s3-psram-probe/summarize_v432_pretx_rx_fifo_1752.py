#!/usr/bin/env python3
"""Validate and compare the twelve radio-off v4.32 attempt-1752 cells."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "evidence" / "physical" / "auxiliary"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v432_pretx_rx_fifo_1752 as plan  # noqa: E402
import summarize_v431_runtime_history_poststart_1752 as v431  # noqa: E402


PROFILE = plan.PROFILE
CAPS_TOKEN = "COPYBENCH_V4320_OP651_RUNTIME_HISTORY_WINDOW_PRETX_RX_FIFO_1752_V310_CONTROL"
IMAGE_NAME = "s3-psram-spool-copybench-4.32.0-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control.bin"
BUILD_NAME = "copybench-build-receipt-4.32.0-op651-runtime-history-window-pretx-rx-fifo-1752-capture-v3.10-control.json"
SESSION_CELL_SCHEMA = "sdr8266.s3-v432-runtime-history-pretx-rx-fifo-1752-session-cell.v1"
POST_START_SAMPLE_STAGE = 2
RUN_ROOTS = {
    "S3-A": "s3-psram-copybench-20261203-v432-runtime-history-pretx-rx-fifo-1752-S3-A",
    "S3-B": "s3-psram-copybench-20261203-v432-runtime-history-pretx-rx-fifo-1752-S3-B",
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def decode_rx_l1_fifo_status(raw: int) -> dict:
    require(type(raw) is int and 0 <= raw <= 0xFFFFFFFF,
            "RX INFIFO_STATUS is not a 32-bit unsigned value")
    return {"byte_count": (raw >> 6) & 0x3F,
            "full": bool(raw & 0x01), "empty": bool(raw & 0x02)}


def validate_pre_tx_snapshot(snapshot: dict, label: str) -> dict:
    require(isinstance(snapshot, dict) and snapshot.get("valid") is True and
            snapshot.get("current_start_attempt") == 1752 and
            snapshot.get("completed_start_attempts_before") == 1751 and
            snapshot.get("sample_stage") == 1,
            f"{label}: attempt-1752 pre-TX RX FIFO sample is absent or misindexed")
    require(type(snapshot.get("rx_start_result")) is int and
            -(1 << 31) <= snapshot["rx_start_result"] <= 0xFFFFFFFF and
            type(snapshot.get("rx_fifo_status")) is int and
            0 <= snapshot["rx_fifo_status"] <= 0xFFFFFFFF,
            f"{label}: pre-TX RX FIFO sample has invalid result/register fields")
    return snapshot


def install_configuration() -> str:
    build_path = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / BUILD_NAME
    image_path = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / IMAGE_NAME
    build = v431.base.read_json(build_path)
    image_sha = hashlib.sha256(image_path.read_bytes()).hexdigest().upper()
    require(build.get("profile") == PROFILE and build.get("artifact") == IMAGE_NAME and
            build.get("sha256", "").upper() == image_sha and
            build.get("radio_initialization") == "absent" and
            build.get("op651_runtime_history_window_prestart_1752_control_instrumentation") is True and
            build.get("op651_runtime_history_window_prestart_1752_compile_definition_verified") is True and
            build.get("op651_runtime_history_window_poststart_1752_control_instrumentation") is True and
            build.get("op651_runtime_history_window_poststart_1752_compile_definition_verified") is True and
            build.get("op651_runtime_history_window_pre_tx_rx_fifo_1752_control_instrumentation") is True and
            build.get("op651_runtime_history_window_pre_tx_rx_fifo_1752_compile_definition_verified") is True,
            "v4.32 build receipt does not match the exact radio-off candidate image")

    v431.PROFILE = PROFILE
    v431.CAPS_TOKEN = CAPS_TOKEN
    v431.IMAGE_NAME = IMAGE_NAME
    v431.BUILD_NAME = BUILD_NAME
    v431.RUN_ROOTS = RUN_ROOTS
    v431.plan = plan
    v431.base.SESSION_CELL_SCHEMAS = frozenset(
        {*v431.base.SESSION_CELL_SCHEMAS, SESSION_CELL_SCHEMA}
    )

    original_post_validator = v431.validate_post_start_snapshot

    def validate_post_start_stage(snapshot: dict, label: str) -> dict:
        checked = dict(snapshot or {})
        checked["sample_stage"] = (
            1 if checked.get("sample_stage") == POST_START_SAMPLE_STAGE else checked.get("sample_stage")
        )
        result = original_post_validator(checked, label)
        result["sample_stage"] = POST_START_SAMPLE_STAGE
        return result

    v431.validate_post_start_snapshot = validate_post_start_stage
    v431.install_v431_configuration()
    return image_sha


def build_summary() -> dict:
    image_sha = install_configuration()
    summary = v431.build_summary()
    summary["schema"] = "sdr8266.s3-v432-runtime-history-pretx-rx-fifo-1752-twelve-cell-summary.v1"
    summary["experiment"] = "Same-image runtime history crossover with one RX FIFO read between RX and TX start at operation 652"
    summary["firmware_profile"] = PROFILE
    summary["firmware_sha256"] = image_sha
    summary["pre_tx_rx_fifo_snapshot_contract"] = plan.build_plan()["pre_tx_rx_fifo_snapshot_contract"]

    for cell in summary["cells"]:
        root = EVIDENCE / RUN_ROOTS[cell["board_id"]]
        run_path = root / f"{cell['history_order']}-r{cell['repeat']}" / "fixed-target-prefix-run.json"
        run = v431.base.read_json(run_path)
        error = run.get("device_error") or {}
        gdma = error.get("gdma_snapshot")
        if not isinstance(gdma, dict):
            trials = run.get("trials") or []
            gdma = trials[-1].get("gdma_snapshot") if trials else None
        sample = validate_pre_tx_snapshot(
            (gdma or {}).get("pre_tx_rx_fifo_snapshot_1752") if isinstance(gdma, dict) else None,
            f"{cell['board_id']}/{cell['history_order']}-r{cell['repeat']}",
        )
        cell["pre_tx_rx_fifo_snapshot_1752"] = sample
        cell["pre_tx_rx_l1_fifo"] = decode_rx_l1_fifo_status(sample["rx_fifo_status"])

    modes = {}
    for mode in ("head", "early", "late"):
        cells = [cell for cell in summary["cells"] if cell["history_order"] == mode]
        modes[mode] = {
            "cells": len(cells),
            "attempt_1752_snapshots": [cell["pre_tx_rx_fifo_snapshot_1752"] for cell in cells],
            "field_values": {
                field: sorted({str(cell["pre_tx_rx_fifo_snapshot_1752"][field]) for cell in cells})
                for field in ("sample_stage", "rx_start_result", "rx_fifo_status")
            },
            "decoded_rx_l1_fifo": [cell["pre_tx_rx_l1_fifo"] for cell in cells],
        }
    summary["pre_tx_rx_fifo_comparison"] = {
        "captured_cells": sum(item["cells"] for item in modes.values()),
        "capture_stage": "immediately after RX gdma_start returns and before TX gdma_start is called",
        "by_history_mode": modes,
        "interpretation_limit": (
            "The one-read state sample is an association at a specific point in the start sequence. "
            "It does not establish causality; the MMIO read may also perturb asynchronous timing."
        ),
    }
    summary["post_start_snapshot_comparison"]["capture_stage"] = (
        "after both RX and TX gdma_start calls return; sample_stage=2"
    )
    summary["rx_l1_fifo_comparison"]["by_history_mode"] = {
        mode: {
            "cells": len([cell for cell in summary["cells"] if cell["history_order"] == mode]),
            "pre_start": [cell["pre_start_rx_l1_fifo"] for cell in summary["cells"]
                          if cell["history_order"] == mode],
            "pre_tx": [cell["pre_tx_rx_l1_fifo"] for cell in summary["cells"]
                       if cell["history_order"] == mode],
            "post_start": [cell["post_start_rx_l1_fifo"] for cell in summary["cells"]
                           if cell["history_order"] == mode],
        }
        for mode in ("head", "early", "late")
    }
    summary["next_experiment_origin"] = plan.build_plan()["next_discriminator"]
    summary["next_experiment"] = (
        "Use the observed pre-TX versus after-both samples to choose the next narrow discriminator. "
        "If they already separate by history before TX start, preserve this association and test a "
        "single controlled perturbation of that interval. If separation appears only after TX start, "
        "localize the RX-to-TX start interval while retaining the same counterbalanced workload."
    )
    return summary


def render_markdown(summary: dict) -> str:
    by_mode = summary["pre_tx_rx_fifo_comparison"]["by_history_mode"]
    lines = [
        "# v4.32 attempt-1752 pre-TX RX FIFO comparison",
        "",
        f"Candidate image SHA-256: `{summary['firmware_sha256']}`.",
        "",
        "This radio-off PSRAM copy experiment retains the v4.30 pre-start snapshot and the v4.31 after-both-start snapshot. It adds one read of RX INFIFO_STATUS immediately after RX gdma_start() returns and before TX gdma_start() is called. The read value is stored after TX returns. It performs no status clear, descriptor-memory read, or RF initialization.",
        "",
        f"The two-board run contains {len(summary['cells'])} counterbalanced cells. Overall disposition: {summary['physical_disposition']}. All cells must pass candidate identity, radio-off preflight, and IQTEL2 restoration for this report to validate.",
        "",
        "## Cell results",
        "",
        "| Board | Port | History / repeat | Prefix | Pre-start RX FIFO | Pre-TX RX FIFO | After-both RX FIFO | Restore |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for cell in summary["cells"]:
        pre = cell["pre_start_rx_l1_fifo"]
        between = cell["pre_tx_rx_l1_fifo"]
        post = cell["post_start_rx_l1_fifo"]
        lines.append(
            f"| {cell['board_id']} | {cell['port']} | {cell['history_order']} r{cell['repeat']} | "
            f"{cell['disposition']} | {pre['byte_count']} B/full={int(pre['full'])}/empty={int(pre['empty'])} | "
            f"{between['byte_count']} B/full={int(between['full'])}/empty={int(between['empty'])} "
            f"(RX start {cell['pre_tx_rx_fifo_snapshot_1752']['rx_start_result']}) | "
            f"{post['byte_count']} B/full={int(post['full'])}/empty={int(post['empty'])} "
            f"(stage {cell['post_start_snapshot_1752']['sample_stage']}) | {cell['restore']} |"
        )
    lines.extend(["", "## Pre-TX state by history", ""])
    for mode in ("head", "early", "late"):
        item = by_mode[mode]
        decoded = ", ".join(
            f"{value['byte_count']} B/full={int(value['full'])}/empty={int(value['empty'])}"
            for value in item["decoded_rx_l1_fifo"]
        )
        lines.append(f"- **{mode}:** {item['cells']} cells; {decoded}.")
    lines.extend([
        "",
        "The ESP32-S3 GDMA RX INFIFO_STATUS L1 count is bits [11:6], full is bit 0, and empty is bit 1 in pinned ESP-IDF v5.5.5 base commit `b774170ff46c393eeb5e495ea37936038d3f4f4f` (`components/soc/esp32s3/register/soc/gdma_reg.h`).",
        "",
        "A history-linked state before TX start localizes the association to the RX start interval or earlier. A difference visible only after both calls localizes it to the interval containing TX start. Neither result proves cause, and the extra MMIO read may change timing.",
        "",
        f"Next: {summary['next_experiment']}",
        "",
        "## Cell evidence",
        "",
    ])
    for cell in summary["cells"]:
        run = cell["receipts"]["prefix_run"]
        lines.append(f"- [{cell['board_id']} {cell['history_order']} r{cell['repeat']} run receipt]({run})")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root-s3-a", default=RUN_ROOTS["S3-A"])
    parser.add_argument("--run-root-s3-b", default=RUN_ROOTS["S3-B"])
    parser.add_argument("--output-stem", default="s3-psram-copybench-20261203-v432-runtime-history-pretx-rx-fifo-1752-comparison")
    args = parser.parse_args(argv)
    RUN_ROOTS["S3-A"] = args.run_root_s3_a
    RUN_ROOTS["S3-B"] = args.run_root_s3_b
    summary = build_summary()
    output = EVIDENCE / args.output_stem
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(summary), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

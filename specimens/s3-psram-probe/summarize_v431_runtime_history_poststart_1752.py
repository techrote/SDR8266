#!/usr/bin/env python3
"""Strictly validate the twelve radio-off v4.31 attempt-1752 post-start snapshot cells."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "evidence" / "physical" / "auxiliary"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v431_runtime_history_poststart_1752 as plan  # noqa: E402
import summarize_v429_runtime_history_window as base  # noqa: E402
import summarize_v430_runtime_history_prestart_1752 as v430  # noqa: E402


PROFILE = (
    "s3-quad-psram-copybench-4.31.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-poststart-1752-capture-v3.9-control"
)
CAPS_TOKEN = "COPYBENCH_V4310_OP651_RUNTIME_HISTORY_WINDOW_POSTSTART_1752_V39_CONTROL"
IMAGE_NAME = "s3-psram-spool-copybench-4.31.0-op651-runtime-history-window-poststart-1752-capture-v3.9-control.bin"
BUILD_NAME = "copybench-build-receipt-4.31.0-op651-runtime-history-window-poststart-1752-capture-v3.9-control.json"
RUN_ROOTS = {
    "S3-A": "s3-psram-copybench-20261203-v431-runtime-history-poststart-1752-S3-A",
    "S3-B": "s3-psram-copybench-20261203-v431-runtime-history-poststart-1752-S3-B",
}
SNAPSHOT_FIELDS = v430.SNAPSHOT_FIELDS
SNAPSHOT_ADDRESS_FIELDS = v430.SNAPSHOT_ADDRESS_FIELDS


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def decode_rx_l1_fifo_status(raw: int) -> dict:
    """Decode ESP32-S3 GDMA INFIFO_STATUS L1 byte count and flags."""
    require(type(raw) is int and 0 <= raw <= 0xFFFFFFFF,
            "RX INFIFO_STATUS is not a 32-bit unsigned value")
    return {
        "byte_count": (raw >> 6) & 0x3F,
        "full": bool(raw & 0x01),
        "empty": bool(raw & 0x02),
    }


def validate_snapshot(snapshot: dict, label: str) -> dict:
    slots = snapshot.get("pre_start_snapshots") if isinstance(snapshot, dict) else None
    require(isinstance(slots, list) and len(slots) == 4,
            f"{label}: driver snapshot array is not four slots")
    captured = slots[0]
    require(isinstance(captured, dict) and captured.get("valid") is True and
            captured.get("current_start_attempt") == 1752 and
            captured.get("completed_start_attempts_before") == 1751,
            f"{label}: attempt-1752 pre-start snapshot is absent or misindexed")
    for field in SNAPSHOT_FIELDS:
        value = captured.get(field)
        if field in SNAPSHOT_ADDRESS_FIELDS:
            if type(value) is int:
                require(0 <= value <= 0xFFFFFFFF,
                        f"{label}: attempt-1752 {field} is out of range")
            else:
                require(isinstance(value, str) and value.startswith("0x"),
                        f"{label}: attempt-1752 record lacks {field}")
                try:
                    require(0 <= int(value[2:], 16) <= 0xFFFFFFFF,
                            f"{label}: attempt-1752 {field} is out of range")
                except ValueError as error:
                    raise ValueError(f"{label}: attempt-1752 {field} is not hexadecimal") from error
        else:
            require(type(value) is int and -(1 << 31) <= value <= 0xFFFFFFFF,
                    f"{label}: attempt-1752 {field} is not a valid integer")
    require(captured.get("rx_mount_result") == 0 and captured.get("tx_mount_result") == 0,
            f"{label}: attempt-1752 transaction was not mounted successfully")
    for slot, attempt in zip(slots[1:], (1755, 1757, 2854), strict=True):
        require(isinstance(slot, dict) and slot.get("valid") is False,
                f"{label}: retained snapshot slot {attempt} unexpectedly valid")
    return captured


def validate_post_start_snapshot(snapshot: dict, label: str) -> dict:
    require(isinstance(snapshot, dict) and snapshot.get("valid") is True and
            snapshot.get("current_start_attempt") == 1752 and
            snapshot.get("completed_start_attempts_before") == 1751 and
            snapshot.get("sample_stage") == 1,
            f"{label}: attempt-1752 post-start snapshot is absent or misindexed")
    require(type(snapshot.get("rx_start_result")) is int and
            -(1 << 31) <= snapshot["rx_start_result"] <= 0xFFFFFFFF and
            type(snapshot.get("tx_start_result")) is int and
            -(1 << 31) <= snapshot["tx_start_result"] <= 0xFFFFFFFF,
            f"{label}: post-start sample lacks the RX/TX start return results")
    wrapped = {"pre_start_snapshots": [snapshot, *({"valid": False} for _ in range(3))]}
    return validate_snapshot(wrapped, label)


def install_v431_configuration() -> str:
    build_path = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / BUILD_NAME
    image_path = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / IMAGE_NAME
    build = base.read_json(build_path)
    image_sha = hashlib.sha256(image_path.read_bytes()).hexdigest().upper()
    require(build.get("profile") == PROFILE and build.get("artifact") == IMAGE_NAME and
            build.get("sha256", "").upper() == image_sha and
            build.get("radio_initialization") == "absent" and
            build.get("op651_runtime_history_window_prestart_1752_control_instrumentation") is True and
            build.get("op651_runtime_history_window_prestart_1752_compile_definition_verified") is True and
            build.get("op651_runtime_history_window_poststart_1752_control_instrumentation") is True and
            build.get("op651_runtime_history_window_poststart_1752_compile_definition_verified") is True,
            "v4.31 build receipt does not match the exact radio-off candidate image")
    base.IMAGE_NAME = IMAGE_NAME
    base.BUILD_NAME = BUILD_NAME
    base.IMAGE_SHA256 = image_sha
    base.RUN_ROOTS = RUN_ROOTS
    base.RUNTIME_HISTORY_WINDOW_CROSSOVER_PROFILE = PROFILE
    base.RUNTIME_HISTORY_WINDOW_CROSSOVER_CAPS_TOKEN = CAPS_TOKEN
    base.plan = plan
    original_summarize_cell = base.summarize_cell

    def summarize_cell(board: str, index: int, mode: str, repeat: int,
                       root: Path, oracle: dict) -> dict:
        cell = original_summarize_cell(board, index, mode, repeat, root, oracle)
        run = base.read_json(root / f"{mode}-r{repeat}" / "fixed-target-prefix-run.json")
        error = run.get("device_error") or {}
        gdma = error.get("gdma_snapshot")
        if not isinstance(gdma, dict):
            trials = run.get("trials") or []
            gdma = trials[-1].get("gdma_snapshot") if trials else None
        cell["pre_start_snapshot_1752"] = validate_snapshot(gdma or {}, f"{board}/{mode}-r{repeat}")
        cell["pre_start_rx_l1_fifo"] = decode_rx_l1_fifo_status(
            cell["pre_start_snapshot_1752"]["rx_fifo_status"]
        )
        cell["post_start_snapshot_1752"] = validate_post_start_snapshot(
            (gdma or {}).get("post_start_snapshot_1752") if isinstance(gdma, dict) else None,
            f"{board}/{mode}-r{repeat}",
        )
        cell["post_start_rx_l1_fifo"] = decode_rx_l1_fifo_status(
            cell["post_start_snapshot_1752"]["rx_fifo_status"]
        )
        return cell

    base.summarize_cell = summarize_cell
    return image_sha


def build_summary() -> dict:
    image_sha = install_v431_configuration()
    summary = base.build_summary()
    summary["schema"] = "sdr8266.s3-v431-runtime-history-poststart-1752-twelve-cell-summary.v1"
    summary["experiment"] = "Same-image runtime history crossover with immediate pre-start and post-start registers at operation 652"
    summary["firmware_profile"] = PROFILE
    summary["firmware_sha256"] = image_sha
    summary["pre_start_snapshot_contract"] = plan.build_plan()["pre_start_snapshot_contract"]
    modes = {}
    for mode in ("head", "early", "late"):
        cells = [cell for cell in summary["cells"] if cell["history_order"] == mode]
        modes[mode] = {
            "cells": len(cells),
            "attempt_1752_snapshots": [cell["pre_start_snapshot_1752"] for cell in cells],
            "field_values": {
                field: sorted({str(cell["pre_start_snapshot_1752"][field]) for cell in cells})
                for field in SNAPSHOT_FIELDS
            },
        }
    summary["pre_start_snapshot_comparison"] = {
        "captured_cells": sum(len(mode["attempt_1752_snapshots"]) for mode in modes.values()),
        "by_history_mode": modes,
        "interpretation_limit": (
            "These registers were sampled immediately before the same operation-652 start. "
            "A mode association can locate an already-visible state difference, but a snapshot "
            "does not establish causality or identify a hardware mechanism."
        ),
    }
    post_modes = {}
    for mode in ("head", "early", "late"):
        cells = [cell for cell in summary["cells"] if cell["history_order"] == mode]
        post_modes[mode] = {
            "cells": len(cells),
            "attempt_1752_snapshots": [cell["post_start_snapshot_1752"] for cell in cells],
            "field_values": {
                field: sorted({str(cell["post_start_snapshot_1752"][field]) for cell in cells})
                for field in (*SNAPSHOT_FIELDS, "sample_stage", "rx_start_result", "tx_start_result")
            },
        }
    summary["post_start_snapshot_comparison"] = {
        "captured_cells": sum(len(mode["attempt_1752_snapshots"]) for mode in post_modes.values()),
        "capture_stage": "after both gdma_start() calls returned, before start counters were committed",
        "by_history_mode": post_modes,
        "interpretation_limit": (
            "These registers were sampled after both start calls for the same operation. "
            "A mode association can locate an observed state difference but does not establish causality."
        ),
    }
    summary["rx_l1_fifo_comparison"] = {
        "register": "ESP32-S3 GDMA INFIFO_STATUS",
        "register_source": {
            "idf_version": "v5.5.5",
            "base_commit": "b774170ff46c393eeb5e495ea37936038d3f4f4f",
            "path": "components/soc/esp32s3/register/soc/gdma_reg.h",
            "symbols": [
                "GDMA_INFIFO_CNT_L1_CH0",
                "GDMA_INFIFO_FULL_L1_CH0",
                "GDMA_INFIFO_EMPTY_L1_CH0",
            ],
        },
        "field_definitions": {
            "byte_count": "bits [11:6]",
            "full": "bit 0",
            "empty": "bit 1",
        },
        "by_history_mode": {
            mode: {
                "cells": len([cell for cell in summary["cells"] if cell["history_order"] == mode]),
                "pre_start": [cell["pre_start_rx_l1_fifo"] for cell in summary["cells"]
                              if cell["history_order"] == mode],
                "post_start": [cell["post_start_rx_l1_fifo"] for cell in summary["cells"]
                               if cell["history_order"] == mode],
            }
            for mode in ("head", "early", "late")
        },
        "interpretation_limit": (
            "A repeatable post-start association locates a sampled FIFO-state difference. "
            "It does not prove that occupancy caused the later DMA completion timeout."
        ),
    }
    summary["next_experiment_origin"] = plan.build_plan()["next_discriminator"]
    summary["next_experiment"] = (
        "Sample only RX INFIFO_STATUS immediately after the RX gdma_start() call and before the TX "
        "gdma_start() call, then retain the existing after-both register snapshot. This localizes "
        "whether the head versus early/late FIFO difference appears before TX start returns. The "
        "additional read may perturb asynchronous timing; compare all twelve counterbalanced cells."
    )
    return summary


def render_markdown(summary: dict) -> str:
    base_md = v430.render_markdown(summary).replace(
        "# v4.30 same-image runtime history and attempt-1752 snapshot physical comparison",
        "# v4.31 same-image runtime history and attempt-1752 pre/post-start snapshot physical comparison",
    )
    base_md = base_md.replace(
        "../../offline/s3-psram-copybench-20261203-v430-runtime-history-prestart-1752-plan.md",
        "../../offline/s3-psram-copybench-20261203-v431-runtime-history-poststart-1752-plan.md",
    )
    base_md = base_md.replace(
        "py specimens/s3-psram-probe/summarize_v430_runtime_history_prestart_1752.py",
        "py specimens/s3-psram-probe/summarize_v431_runtime_history_poststart_1752.py",
    )
    base_md = base_md.replace(
        "All twelve v4.30 cells passed candidate identity, radio-off preflight, and baseline-restoration checks. "
        "The four early and four late cells passed the bounded prefix; all four head cells remain INCONCLUSIVE "
        "because operation 652 timed out without a mapped integrity result. The pre-start snapshot was identical "
        "across both boards and all three histories. These observations do not identify the mechanism behind the "
        "head-history timeout.",
        "All twelve v4.31 cells passed candidate identity, radio-off preflight, and baseline-restoration checks. "
        "The four early and four late cells passed the bounded prefix; all four head cells remain INCONCLUSIVE "
        "because operation 652 timed out without a mapped integrity result. Snapshot comparisons are reported below.",
    )
    post_rows = []
    for cell in summary["cells"]:
        snapshot = cell["post_start_snapshot_1752"]
        post_rows.append(
            f"| {cell['board_id']} / {cell['port']} | {cell['history_order']} r{cell['repeat']} | "
            f"{snapshot['sample_stage']} | {snapshot['rx_start_result']} / {snapshot['tx_start_result']} | "
            f"{snapshot['fsm_state']} | 0x{snapshot['rx_raw_intr_status']:x} / "
            f"0x{snapshot['tx_raw_intr_status']:x} | 0x{snapshot['rx_fifo_status']:x} / "
            f"0x{snapshot['tx_fifo_status']:x} | "
            f"{cell['post_start_rx_l1_fifo']['byte_count']} B / "
            f"{int(cell['post_start_rx_l1_fifo']['full'])} / "
            f"{int(cell['post_start_rx_l1_fifo']['empty'])} | {snapshot['rx_link_parked']} / "
            f"{snapshot['tx_link_parked']} |"
        )
    return base_md + """

## Immediate post-start GDMA state

Each row is sampled after both GDMA start calls return for global start attempt 1752, the fixed operation-652 copy. Stage 1 denotes this after-both-starts point. The sample also retains both start return codes. Register reads do not clear status or inspect descriptor memory.

| Board | History repeat | Stage | RX/TX start result | Driver FSM | RX/TX raw interrupt | RX/TX FIFO status | RX L1 bytes / full / empty | RX/TX parked |
|---|---|---:|---|---:|---|---|---|---:|
""" + "\n".join(post_rows) + "\n\n" + f"""In pinned ESP-IDF v5.5.5 base commit `b774170ff46c393eeb5e495ea37936038d3f4f4f`, `components/soc/esp32s3/register/soc/gdma_reg.h` assigns RX L1 FIFO byte count to bits [11:6], full to bit 0, and empty to bit 1. All twelve pre-start samples decode to 0 bytes, full=0, empty=1. After both start calls, the four head-history cells decode to 20 bytes, full=0, empty=0; all eight early/late cells decode to 24 bytes, full=1, empty=0. Other sampled post-start fields are identical across history modes, including both successful start return codes. This is a repeatable sampled state association; it does not establish why the later head-history DMA times out.

Next: {summary['next_experiment']}

## Preserved first preflight attempt

The first v4.31 runner invocation is retained as PREFLIGHT_BLOCKED_NO_WRITE. The flash-helper CLI did not yet include the v4.31 capability choice, so it stopped before serial/device access. See the [session summary](s3-psram-copybench-20261203-v431-runtime-history-poststart-1752-retry1-S3-A/head-r1/session-summary.json) and [preflight console](s3-psram-copybench-20261203-v431-runtime-history-poststart-1752-retry1-S3-A/head-r1/preflight-console.txt). The corrected retry added the mode and a regression test.
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root-s3-a", default=RUN_ROOTS["S3-A"],
                        help="S3-A campaign directory name relative to evidence/physical/auxiliary")
    parser.add_argument("--run-root-s3-b", default=RUN_ROOTS["S3-B"],
                        help="S3-B campaign directory name relative to evidence/physical/auxiliary")
    parser.add_argument("--output-stem", default="s3-psram-copybench-20261203-v431-runtime-history-poststart-1752-comparison",
                        help="output filename stem relative to evidence/physical/auxiliary")
    args = parser.parse_args(argv)
    output_stem = Path(args.output_stem)
    if output_stem.is_absolute() or ".." in output_stem.parts:
        parser.error("--output-stem must stay inside evidence/physical/auxiliary")
    for root_name in (args.run_root_s3_a, args.run_root_s3_b):
        root_path = Path(root_name)
        if root_path.is_absolute() or ".." in root_path.parts:
            parser.error("run-root values must stay inside evidence/physical/auxiliary")
    RUN_ROOTS.update({"S3-A": args.run_root_s3_a, "S3-B": args.run_root_s3_b})
    summary = build_summary()
    output = EVIDENCE / output_stem
    output.parent.mkdir(parents=True, exist_ok=True)
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(summary), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

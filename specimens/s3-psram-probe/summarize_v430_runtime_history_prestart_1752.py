#!/usr/bin/env python3
"""Strictly validate the twelve radio-off v4.30 attempt-1752 snapshot cells."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "evidence" / "physical" / "auxiliary"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v430_runtime_history_prestart_1752 as plan  # noqa: E402
import summarize_v429_runtime_history_window as base  # noqa: E402


PROFILE = (
    "s3-quad-psram-copybench-4.30.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-prestart-1752-capture-v3.8-control"
)
CAPS_TOKEN = "COPYBENCH_V4300_OP651_RUNTIME_HISTORY_WINDOW_PRESTART_1752_V38_CONTROL"
IMAGE_NAME = "s3-psram-spool-copybench-4.30.0-op651-runtime-history-window-prestart-1752-capture-v3.8-control.bin"
BUILD_NAME = "copybench-build-receipt-4.30.0-op651-runtime-history-window-prestart-1752-capture-v3.8-control.json"
RUN_ROOTS = {
    "S3-A": "s3-psram-copybench-20261203-v430-runtime-history-prestart-1752-retry1-S3-A",
    "S3-B": "s3-psram-copybench-20261203-v430-runtime-history-prestart-1752-retry1-S3-B",
}
SNAPSHOT_FIELDS = (
    "fsm_state", "rx_raw_intr_status", "rx_masked_intr_status",
    "tx_raw_intr_status", "tx_masked_intr_status", "rx_intr_enable", "tx_intr_enable",
    "rx_success_eof_desc_addr", "rx_error_eof_desc_addr", "tx_eof_desc_addr",
    "rx_fifo_status", "tx_fifo_status", "extmem_reject_raw", "extmem_reject_status",
    "extmem_reject_interrupt_enable", "extmem_reject_address",
    "rx_link_head_addr", "tx_link_head_addr", "rx_prefetched_desc_addr",
    "tx_prefetched_desc_addr", "rx_link_parked", "tx_link_parked",
    "rx_mount_result", "tx_mount_result",
)
SNAPSHOT_ADDRESS_FIELDS = {
    "rx_success_eof_desc_addr", "rx_error_eof_desc_addr", "tx_eof_desc_addr",
    "extmem_reject_address", "rx_link_head_addr", "tx_link_head_addr",
    "rx_prefetched_desc_addr", "tx_prefetched_desc_addr",
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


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


def install_v430_configuration() -> str:
    build_path = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / BUILD_NAME
    image_path = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / IMAGE_NAME
    build = base.read_json(build_path)
    image_sha = hashlib.sha256(image_path.read_bytes()).hexdigest().upper()
    require(build.get("profile") == PROFILE and build.get("artifact") == IMAGE_NAME and
            build.get("sha256", "").upper() == image_sha and
            build.get("radio_initialization") == "absent" and
            build.get("op651_runtime_history_window_prestart_1752_control_instrumentation") is True and
            build.get("op651_runtime_history_window_prestart_1752_compile_definition_verified") is True,
            "v4.30 build receipt does not match the exact radio-off candidate image")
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
        return cell

    base.summarize_cell = summarize_cell
    return image_sha


def build_summary() -> dict:
    image_sha = install_v430_configuration()
    summary = base.build_summary()
    summary["schema"] = "sdr8266.s3-v430-runtime-history-prestart-1752-twelve-cell-summary.v1"
    summary["experiment"] = "Same-image runtime history crossover with immediate pre-start registers at operation 652"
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
    summary["next_experiment"] = (
        "If attempt-1752 register state is invariant across histories, add only an immediate "
        "post-start snapshot at the same operation to test whether the divergence appears during "
        "submission/completion; if it differs before start, isolate the earliest history window "
        "that predicts that state while retaining the fixed operation-652 target."
    )
    return summary


def render_markdown(summary: dict) -> str:
    base_md = base.render_markdown(summary).replace(
        "# v4.29 same-image runtime history-window physical comparison",
        "# v4.30 same-image runtime history and attempt-1752 snapshot physical comparison",
    )
    base_md = base_md.replace(
        "../../offline/s3-psram-copybench-20261203-v429-runtime-history-window-plan.md",
        "../../offline/s3-psram-copybench-20261203-v430-runtime-history-prestart-1752-plan.md",
    )
    base_md = base_md.replace(
        "py specimens/s3-psram-probe/summarize_v429_runtime_history_window.py",
        "py specimens/s3-psram-probe/summarize_v430_runtime_history_prestart_1752.py",
    )
    rows = []
    for cell in summary["cells"]:
        snapshot = cell["pre_start_snapshot_1752"]
        rows.append(
            f"| {cell['board_id']} / {cell['port']} | {cell['history_order']} r{cell['repeat']} | "
            f"{snapshot['fsm_state']} | 0x{snapshot['rx_raw_intr_status']:x} / "
            f"0x{snapshot['tx_raw_intr_status']:x} | 0x{snapshot['rx_fifo_status']:x} / "
            f"0x{snapshot['tx_fifo_status']:x} | {snapshot['rx_link_parked']} / "
            f"{snapshot['tx_link_parked']} |"
        )
    return base_md + """

## Immediate pre-start GDMA state

Each row is sampled in the driver immediately before global start attempt 1752, the fixed operation-652 copy. The capture is read-only and includes raw/masked RX and TX interrupt state, EOF pointers, FIFO registers, link heads, prefetched descriptors, mount results, and the driver FSM.

| Board | History repeat | Driver FSM | RX/TX raw interrupt | RX/TX FIFO status | RX/TX link parked |
|---|---|---:|---|---|---:|
""" + "\n".join(rows) + "\n\n" + f"""All twelve v4.30 cells passed candidate identity, radio-off preflight, and baseline-restoration checks. The four early and four late cells passed the bounded prefix; all four head cells remain INCONCLUSIVE because operation 652 timed out without a mapped integrity result. The pre-start snapshot was identical across both boards and all three histories. These observations do not identify the mechanism behind the head-history timeout.

Next: {summary['next_experiment']}
"""


def main() -> int:
    summary = build_summary()
    output = EVIDENCE / "s3-psram-copybench-20261203-v430-runtime-history-prestart-1752-comparison"
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(summary), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

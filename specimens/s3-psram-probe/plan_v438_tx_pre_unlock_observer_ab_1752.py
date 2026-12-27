#!/usr/bin/env python3
"""Preregister the same-image v4.38 TX-pre-unlock observer A/B."""

from __future__ import annotations

import json
import hashlib
from pathlib import Path

import plan_v437_tx_pre_unlock_rx_fifo_1752 as v437


ROOT = Path(__file__).resolve().parents[2]
PROFILE = (
    "s3-quad-psram-copybench-4.38.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-observer-ab-1752-capture-v3.16-control"
)
TARGET_651 = "0x3c0ee0c0"
TARGET_652 = "0x3c0ee4fc"
IMAGE = ROOT / "specimens/s3-psram-probe/artifacts/" / (
    "s3-psram-spool-copybench-4.38.0-op651-tx-pre-unlock-observer-ab-1752-v3.16-control.bin"
)
RESTORE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"

SCHEDULES = {
    "S3-A": [
        ("head-r1-on", "head", 1, "enabled"),
        ("head-r1-off", "head", 1, "disabled"),
        ("early-r1-off", "early", 1, "disabled"),
        ("early-r1-on", "early", 1, "enabled"),
        ("late-r1-on", "late", 1, "enabled"),
        ("late-r1-off", "late", 1, "disabled"),
        ("head-r2-off", "head", 2, "disabled"),
        ("head-r2-on", "head", 2, "enabled"),
        ("early-r2-on", "early", 2, "enabled"),
        ("early-r2-off", "early", 2, "disabled"),
        ("late-r2-off", "late", 2, "disabled"),
        ("late-r2-on", "late", 2, "enabled"),
    ],
    "S3-B": [
        ("head-r1-off", "head", 1, "disabled"),
        ("head-r1-on", "head", 1, "enabled"),
        ("early-r1-on", "early", 1, "enabled"),
        ("early-r1-off", "early", 1, "disabled"),
        ("late-r1-off", "late", 1, "disabled"),
        ("late-r1-on", "late", 1, "enabled"),
        ("head-r2-on", "head", 2, "enabled"),
        ("head-r2-off", "head", 2, "disabled"),
        ("early-r2-off", "early", 2, "disabled"),
        ("early-r2-on", "early", 2, "enabled"),
        ("late-r2-on", "late", 2, "enabled"),
        ("late-r2-off", "late", 2, "disabled"),
    ],
}


def build_plan() -> dict:
    base = v437.build_plan()
    base.pop("physical_target_calibration", None)
    base.update({
        "schema": "sdr8266.s3-v438-runtime-history-tx-pre-unlock-observer-ab-1752-plan.v1",
        "candidate_profile": PROFILE,
        "candidate_image": IMAGE.as_posix(),
        "fixed_operation_651_address": TARGET_651,
        "fixed_operation_652_address": TARGET_652,
        "target_recalibration": {
            "reason": "v4.38 is a new image and adds an idle-only observer gate; calibrate its live target independently on both boards before DMA.",
            "operation_651_address": TARGET_651,
            "operation_652_address": TARGET_652,
            "pre_dma_guard_required": True,
            "calibration_scope": "PENDING: setup-only, radio-off, zero DMA operations on S3-A and S3-B",
            "required_geometry": {
                "mapped_base_address": "0x3c041c24",
                "operation_651_rx_split": [0, 1024, 28],
                "operation_652_rx_split": [4, 1024, 24],
                "gap_before_operation_652_bytes": 32,
                "operations": 653,
                "destination_allocation_bytes": 1197432,
            },
            "disposition": "stop before DMA on any mismatch; do not carry forward v4.37 calibration",
        },
        "observer_ab": {
            "one_image_for_both_arms": True,
            "runtime_command": "OP651TXPREUNLOCK 1|0, accepted only after admitted DSTMAP, OP651BIAS 0, and selected history",
            "enabled_arm": "one additional paired-RX INFIFO_STATUS read immediately before TX channel unlock at start attempt 1752; stage 3 valid",
            "disabled_arm": "no stage-3 MMIO read; stages 2 and 4-7 remain enabled and should stay valid",
            "default": "disabled before any runtime command; firmware startup radio initialization absent",
            "interpretation_limit": "the enabled arm extends the TX critical section by one MMIO read; a difference is an observer/workload effect, not evidence that the readout itself caused the underlying hardware state",
        },
        "factorial_design": {
            "boards": ["S3-A", "S3-B"],
            "history_windows": ["head", "early", "late"],
            "observer_states": ["enabled", "disabled"],
            "repeats_per_board_history_state": 2,
            "capture_cells": 24,
            "schedule": {board: [name for name, *_ in cells] for board, cells in SCHEDULES.items()},
            "counterbalancing": "within each history/repeat pair, board order is reversed between S3-A and S3-B; each history has one enabled-first and one disabled-first repeat per board",
        },
        "required_cell_controls": [
            "Verify enrolled radio-off IQTEL2 identity before every candidate application flash.",
            "Flash the same v4.38 image SHA-256 for enabled and disabled arms.",
            "Require exact fixed target and geometry from live setup before GO; stop on mismatch.",
            "Check exact OP651TXPREUNLOCK acknowledgment and record selected state in the run receipt.",
            "Require bounded completion accounting, mapped CRC and both canaries; classify timeout as INCONCLUSIVE.",
            "Restore enrolled IQTEL2 after every cell and verify SAFEINFO reports radio off.",
            "No RF reception or transmission; this is an internal-memory-to-quad-PSRAM GDMA copy workload.",
        ],
        "stage_comparison": {
            "stage_2": "inside TX start after hardware start request",
            "stage_3": "pre-unlock observer, present only in enabled arm",
            "stage_4": "after TX channel unlock",
            "stages_5_to_7": "pre-return, caller-return, and both-starts-returned samples retained in both arms",
            "primary_question": "does omitting the extra stage-3 read alter stage-2/stage-4-to-7 signatures, prefix completion, mapped CRC, or canaries under identical history and mapping?",
        },
        "physical_status": "NOT-RUN",
        "radio_scope": "radio disabled; no RX or TX; GDMA memory-to-PSRAM workload only",
        "restore_sha256": RESTORE_SHA256,
    })
    calibration = load_physical_target_calibration()
    if calibration is not None:
        base["physical_target_calibration"] = calibration
        base["target_recalibration"]["calibration_scope"] = (
            "PASS: S3-A and S3-B independently confirmed the registered operation addresses, mapped base, "
            "split/gap geometry, 653-operation layout, and 1,197,432-byte allocation with zero DMA trials."
        )
    return base


def load_physical_target_calibration() -> dict | None:
    expected_layout = {
        "registered_operation_651_address": TARGET_651,
        "registered_operation_652_address": TARGET_652,
        "observed_operation_651_address": TARGET_651,
        "observed_operation_652_address": TARGET_652,
        "operation_652_matches_registered_target": True,
        "operation_651_rx_split": [0, 1024, 28],
        "operation_652_rx_split": [4, 1024, 24],
        "gap_before_operation_652_bytes": 32,
        "mapped_base_address": "0x3c041c24",
    }
    image_sha = hashlib.sha256(IMAGE.read_bytes()).hexdigest().upper() if IMAGE.is_file() else None
    boards = []
    for board, cell in (("S3-A", "head-r1-on"), ("S3-B", "head-r1-off")):
        root = ROOT / "evidence/physical/auxiliary" / (
            "s3-psram-copybench-20261203-v438-tx-pre-unlock-observer-ab-1752-setup-only-attempt02-" + board
        ) / cell
        summary_path = root / "session-summary.json"
        prefix_path = root / "fixed-target-prefix-run.json"
        if not summary_path.is_file() or not prefix_path.is_file() or image_sha is None:
            return None
        summary = json.loads(summary_path.read_text(encoding="utf-8-sig"))
        prefix = json.loads(prefix_path.read_text(encoding="utf-8-sig"))
        setup = prefix.get("setup") or {}
        observed = prefix.get("live_target_validation") or {}
        if (
            summary.get("board_id") != board or summary.get("result") != "SETUP_ONLY_RESTORED"
            or summary.get("candidate_image_sha256") != image_sha
            or summary.get("candidate_flash_result") != "PASS"
            or summary.get("restore_image_sha256") != RESTORE_SHA256
            or summary.get("restore_result") != "PASS"
            or summary.get("restore_radio_off_verified") is not True
            or prefix.get("result") != "SETUP_ONLY_LAYOUT_VALIDATED"
            or prefix.get("setup_only_requested") is not True
            or not str(prefix.get("safeinfo_after", "")).startswith("SAFEINFO radio=off")
            or setup.get("operations") != 653
            or setup.get("destination_allocation_bytes") != 1197432
            or setup.get("radio_initialized") is not False
            or prefix.get("trials")
            or observed != expected_layout
        ):
            raise ValueError(f"{board} v4.38 setup-only calibration is incomplete or mismatched")
        boards.append({
            "board_id": board,
            "cell": cell,
            "result": summary["result"],
            "candidate_image_sha256": image_sha,
            "restore_image_sha256": RESTORE_SHA256,
            "restore_radio_off_verified": True,
            "live_target_validation": observed,
            "operations": setup["operations"],
            "destination_allocation_bytes": setup["destination_allocation_bytes"],
            "dma_trials": 0,
            "session_summary": summary_path.as_posix(),
            "prefix_receipt": prefix_path.as_posix(),
        })
    if boards[0]["live_target_validation"] != boards[1]["live_target_validation"]:
        raise ValueError("S3-A and S3-B v4.38 calibration geometry differs")
    return {
        "result": "PASS_BOTH_BOARD_SETUP_ONLY_CALIBRATION",
        "radio_scope": "radio disabled; zero DMA trials during setup-only target validation",
        "boards": boards,
    }


def render_markdown(plan: dict) -> str:
    rows = []
    for board, cells in plan["factorial_design"]["schedule"].items():
        for name in cells:
            rows.append(f"| {board} | {name} |")
    return f"""# v4.38 TX-pre-unlock observer A/B plan

Candidate image profile: `{PROFILE}`. The same radio-off image is used for all 24 capture cells. Only the idle-set observer state, history window, and registered repeat schedule vary.

## Safety and target gate

This is a radio-disabled internal-memory-to-quad-PSRAM GDMA test. The host must first verify the enrolled IQTEL2 baseline, flash the v4.38 app, then run setup-only calibration with zero DMA operations. Both boards must report operation 651 `{TARGET_651}`, operation 652 `{TARGET_652}`, mapped base `0x3c041c24`, the registered split/gap geometry, 653 operations, and a 1,197,432-byte destination allocation. Any mismatch stops before DMA. Every capture cell restores the enrolled baseline and verifies radio-off state.

## Observer control

`OP651TXPREUNLOCK 1` enables the stage-3 RX FIFO read; `OP651TXPREUNLOCK 0` disables only that read. The setting defaults to disabled and the device accepts it only when async memcpy is idle. Stages 2 and 4–7 remain available in both arms. The enabled read extends the TX critical section, so this measures the effect of that observer on the existing experiment; it cannot establish an unperturbed causal trace.

## Paired schedule

Each board runs two repeats for each of three history windows in both observer states. Pair order is reversed across boards and across repeats.

| Board | Cell |
|---|---|
{chr(10).join(rows)}

Physical disposition: `{plan['physical_status']}`. Capture results must retain timeouts as inconclusive, preserve raw receipts, and independently report flash, run, integrity, and restore outcomes.
"""


def main() -> int:
    plan = build_plan()
    output = ROOT / "evidence/offline/s3-psram-copybench-20261203-v438-tx-pre-unlock-observer-ab-1752-plan"
    output.with_suffix(".json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(plan), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

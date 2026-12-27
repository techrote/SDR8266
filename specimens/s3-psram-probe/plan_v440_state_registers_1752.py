#!/usr/bin/env python3
"""Preregister the same-image v4.40 state registers capture."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import plan_v438_tx_pre_unlock_observer_ab_1752 as v438


ROOT = Path(__file__).resolve().parents[2]
PROFILE = (
    "s3-quad-psram-copybench-4.40.1-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-compact-caps-v3.18-control"
)
TARGET_651 = v438.TARGET_651
TARGET_652 = v438.TARGET_652
IMAGE = ROOT / "specimens/s3-psram-probe/artifacts/" / (
    "s3-psram-spool-copybench-4.40.1-state-registers-1752-compact-caps-v3.18-control.bin"
)
RESTORE_SHA256 = v438.RESTORE_SHA256

SCHEDULES = {
    "S3-A": [
        ("head-r1", "head", 1),
        ("early-r1", "early", 1),
        ("late-r1", "late", 1),
        ("late-r2", "late", 2),
        ("early-r2", "early", 2),
        ("head-r2", "head", 2),
    ],
    "S3-B": [
        ("late-r1", "late", 1),
        ("early-r1", "early", 1),
        ("head-r1", "head", 1),
        ("head-r2", "head", 2),
        ("early-r2", "early", 2),
        ("late-r2", "late", 2),
    ],
}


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
    if image_sha is None:
        return None
    boards = []
    for board, cell in (("S3-A", "head-r1"), ("S3-B", "late-r1")):
        attempts = sorted(
            (ROOT / "evidence/physical/auxiliary").glob(
                f"s3-psram-copybench-20261203-v440-state-registers-1752-setup-only-attempt*-{board}"
            ),
            key=lambda path: int(path.name.split("-attempt", 1)[1].split("-", 1)[0]),
            reverse=True,
        )
        found = None
        for attempt_root in attempts:
            root = attempt_root / cell
            summary_path = root / "session-summary.json"
            prefix_path = root / "fixed-target-prefix-run.json"
            if not summary_path.is_file():
                continue
            summary = json.loads(summary_path.read_text(encoding="utf-8-sig"))
            if (summary.get("candidate_image_sha256", "").upper() != image_sha
                    or (summary.get("result") == "PREFLIGHT_BLOCKED_NO_WRITE"
                        and summary.get("candidate_flash_attempted") is False)):
                continue
            if not prefix_path.is_file():
                raise ValueError(f"{board} latest v4.40 setup attempt lacks its target receipt")
            prefix = json.loads(prefix_path.read_text(encoding="utf-8-sig"))
            setup = prefix.get("setup") or {}
            observed = prefix.get("live_target_validation") or {}
            if (
                summary.get("board_id") != board
                or summary.get("result") != "SETUP_ONLY_RESTORED"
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
                or prefix.get("profile") != PROFILE
                or prefix.get("configuration", {}).get("tx_pre_unlock_observer") != "disabled"
            ):
                raise ValueError(f"{board} latest v4.40 setup-only calibration is incomplete or mismatched")
            found = {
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
                "session_summary": summary_path.relative_to(ROOT).as_posix(),
                "prefix_receipt": prefix_path.relative_to(ROOT).as_posix(),
            }
            break
        if found is None:
            return None
        boards.append(found)
    if boards[0]["live_target_validation"] != boards[1]["live_target_validation"]:
        raise ValueError("S3-A and S3-B v4.40 calibration geometry differs")
    return {
        "result": "PASS_BOTH_BOARD_SETUP_ONLY_CALIBRATION",
        "radio_scope": "radio disabled; zero DMA trials during setup-only target validation",
        "boards": boards,
    }


def load_physical_capture_comparison() -> dict | None:
    path = ROOT / "evidence/physical/auxiliary/s3-psram-copybench-20261203-v440-state-registers-1752-confirmed-target-comparison.json"
    if not path.is_file():
        return None
    comparison = json.loads(path.read_text(encoding="utf-8-sig"))
    if (
        comparison.get("schema") != "sdr8266.s3-v440-runtime-history-state-registers-1752-comparison.v1"
        or comparison.get("image_sha256", "").upper() != hashlib.sha256(IMAGE.read_bytes()).hexdigest().upper()
        or len(comparison.get("cells") or []) != 12
        or not comparison.get("physical_disposition")
        or any(cell.get("restore_radio_off_verified") is not True for cell in comparison.get("cells") or [])
    ):
        raise ValueError("v4.40 physical comparison summary exists but does not match the preregistered capture set")
    return {
        "result": "RECEIPT_VALIDATED_CAPTURE_COMPARISON",
        "path": path.relative_to(ROOT).as_posix(),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest().upper(),
        "physical_disposition": comparison["physical_disposition"],
        "capture_cells": len(comparison["cells"]),
    }


def build_plan() -> dict:
    calibration = load_physical_target_calibration()
    capture_comparison = load_physical_capture_comparison()
    return {
        "schema": "sdr8266.s3-v440-runtime-history-state-registers-1752-plan.v1",
        "candidate_profile": PROFILE,
        "candidate_image": IMAGE.as_posix(),
        "candidate_image_sha256": hashlib.sha256(IMAGE.read_bytes()).hexdigest().upper()
        if IMAGE.is_file() else None,
        "fixed_operation_651_address": TARGET_651,
        "fixed_operation_652_address": TARGET_652,
        "physical_status": "CAPTURE_COMPLETE"
        if capture_comparison is not None
        else "READY_FOR_RADIO_OFF_SETUP_ONLY_CALIBRATION"
        if IMAGE.is_file() and calibration is None
        else "READY_FOR_CAPTURE"
        if calibration is not None
        else "BLOCKED_ON_TARGET_BUILD",
        "target_recalibration": {
            "reason": "v4.40 is a new image with raw RX/TX state-register capture alongside inherited descriptor-list capture; independently validate its live target before DMA.",
            "operation_651_address": TARGET_651,
            "operation_652_address": TARGET_652,
            "pre_dma_guard_required": True,
            "calibration_scope": "radio-off setup-only; zero DMA operations on S3-A and S3-B",
            "required_geometry": {
                "mapped_base_address": "0x3c041c24",
                "operation_651_rx_split": [0, 1024, 28],
                "operation_652_rx_split": [4, 1024, 24],
                "gap_before_operation_652_bytes": 32,
                "operations": 653,
                "destination_allocation_bytes": 1197432,
            },
            "disposition": "stop before DMA on any mismatch; do not reuse v4.38 calibration",
        },
        "descriptor_capture": {
            "target_start_attempt": 1752,
            "completed_capture": "at normal RX EOF before descriptor reuse; captures bounded RX and TX list snapshots",
            "active_capture": "task-context double-read while stats are requested; best-effort repeated_read_equal only, with no hardware freeze",
            "software_link_list_bases_are_not_dma_heads": True,
            "capture_limit_items_per_pass": 8,
            "interpretation_limit": "descriptor reads may race hardware ownership; a repeated equal read is not proof of an atomic snapshot or hardware ownership",
            "observer_scope": "OP651TXPREUNLOCK is explicitly set disabled, omitting the extra stage-3 RX FIFO read",
        },
        "state_register_capture": {
            "registers": {"rx": "GDMA_IN_STATE_CH0_REG +0x24", "tx": "GDMA_OUT_STATE_CH0_REG +0x84"},
            "raw_fields": ["rx_state_register_raw", "tx_state_register_raw"],
            "decoded_field": "low 18 current-descriptor-address bits; upper fields retained raw and reserved fields are not interpreted",
            "capture_scope": "read-only task-context GDMA snapshot after each trial completion or timeout",
        },
        "factorial_design": {
            "boards": ["S3-A", "S3-B"],
            "history_windows": ["head", "early", "late"],
            "repeats_per_board_history_state": 2,
            "capture_cells": 12,
            "schedule": {
                board: [name for name, *_ in cells]
                for board, cells in SCHEDULES.items()
            },
            "counterbalancing": "each board reverses the head/early/late first-repeat order; the second repeat reverses the first",
        },
        "required_cell_controls": [
            "Verify enrolled radio-off IQTEL2 identity before every candidate application flash.",
            "Use the same v4.40 image hash for all cells.",
            "Require independent v4.40 setup-only target calibration on both boards before any DMA.",
            "Use OP651TXPREUNLOCK disabled for every cell and verify its exact acknowledgment.",
            "Require the exact history selection, fixed target, 653 operations and 1,197,432-byte destination allocation before GO.",
            "Retain completed snapshots, active snapshots, and capture errors without inferring ownership from software list-base addresses.",
            "Classify head-history timeout as INCONCLUSIVE; do not treat absent completion snapshots as capture success.",
            "Restore enrolled IQTEL2 after every cell and verify SAFEINFO reports radio off.",
            "No RF reception or transmission; this is an internal-memory-to-quad-PSRAM GDMA copy workload.",
        ],
        "physical_target_calibration": calibration or {
            "result": "PENDING",
            "required": ["S3-A", "S3-B"],
            "dma_trials": 0,
        },
        "physical_capture_comparison": capture_comparison or {"result": "PENDING"},
        "physical_disposition": capture_comparison["physical_disposition"] if capture_comparison else "NOT-RUN",
        "physical_reason": (
            "The strict comparison validated all preregistered capture cells, raw state fields, and per-cell radio-off restores."
            if capture_comparison
            else "No receipt-validated v4.40 descriptor-capture comparison exists yet."
        ),
        "radio_scope": "radio disabled; no RF receive or transmit; internal-memory-to-quad-PSRAM GDMA only",
    }


def render_markdown(plan: dict) -> str:
    rows = [
        f"| {board} | {name} | {history} | {repeat} |"
        for board, cells in SCHEDULES.items()
        for name, history, repeat in cells
    ]
    return f"""# v4.40 operation-1752 GDMA state-register plan

Candidate image: {PROFILE}. The radio-off image remains identical across all capture cells. Only history placement and the preregistered repeat schedule vary.

## Safety and target gate

This is an internal-memory-to-quad-PSRAM GDMA experiment. First flash the exact v4.40 app and run setup-only calibration, with zero DMA operations, on S3-A and S3-B. Both must validate operation 651 {TARGET_651}, operation 652 {TARGET_652}, mapped base 0x3c041c24, the registered split/gap geometry, 653 operations, and a 1,197,432-byte destination allocation. Stop before DMA on mismatch. Restore the enrolled IQTEL2 image and verify radio off after every setup and capture session.

## Descriptor snapshots and state-register interpretation

v4.40 inherits bounded RX and TX descriptor-list snapshots at operation 1752 and adds raw channel IN_STATE/OUT_STATE words to the task-context statistics snapshot. The completed snapshot is taken after normal RX EOF and before descriptor reuse. The active snapshot is taken when task code requests GDMA statistics and uses two matching reads as a best-effort stability indicator. It does not freeze GDMA or prove atomic ownership. Software link-list-base addresses remain separate from actual descriptor addresses. The pinned ESP32-S3 definition documents only state-word bits 17:0 as current descriptor address; upper fields remain raw and reserved. OP651TXPREUNLOCK is explicitly disabled so the v4.38 stage-3 FIFO observer is absent.

## Capture schedule

Run two repeats of each history window on both boards using identical image, target and radio-off settings.

| Board | Cell | History | Repeat |
|---|---|---|---:|
{chr(10).join(rows)}

Physical disposition: {plan['physical_disposition']}. Preserve raw receipts, list-read errors and timeouts. Do not infer completed ownership from a head-history timeout.
{('Receipt-validated comparison: ' + '[' + plan['physical_capture_comparison']['path'] + '](' + '../../' + plan['physical_capture_comparison']['path'] + '), JSON SHA-256 `' + plan['physical_capture_comparison']['sha256'] + '`.') if plan['physical_capture_comparison'].get('path') else ''}
"""


def main() -> int:
    plan = build_plan()
    output = ROOT / "evidence/offline/s3-psram-copybench-20261203-v440-state-registers-1752-plan"
    output.with_suffix(".json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(plan) + "\n", encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

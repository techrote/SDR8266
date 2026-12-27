#!/usr/bin/env python3
"""Preregister the v4.37 RX FIFO read immediately before TX channel unlock."""

from __future__ import annotations

import json
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v436_tx_pre_return_rx_fifo_1752 as v436  # noqa: E402


PROFILE = (
    "s3-quad-psram-copybench-4.37.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control"
)
EXPECTED_OPERATION_651 = "0x3c0ee0c0"
EXPECTED_OPERATION_652 = "0x3c0ee4fc"
CALIBRATION_ROOT = ROOT / "evidence/physical/auxiliary/s3-psram-copybench-20261203-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-"
CANDIDATE_IMAGE = ROOT / "specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.37.0-op651-runtime-history-window-tx-pre-unlock-rx-fifo-1752-capture-v3.15-control.bin"


def load_physical_target_calibration() -> dict | None:
    expected = {
        "registered_operation_651_address": EXPECTED_OPERATION_651,
        "registered_operation_652_address": EXPECTED_OPERATION_652,
        "observed_operation_651_address": EXPECTED_OPERATION_651,
        "observed_operation_652_address": EXPECTED_OPERATION_652,
        "operation_652_matches_registered_target": True,
        "operation_651_rx_split": [0, 1024, 28],
        "operation_652_rx_split": [4, 1024, 24],
        "gap_before_operation_652_bytes": 32,
        "mapped_base_address": "0x3c041c24",
    }
    boards = []
    for board_id, cell in (("S3-A", "head-r1"), ("S3-B", "late-r1")):
        arm = CALIBRATION_ROOT.with_name(CALIBRATION_ROOT.name + board_id) / cell
        summary_path = arm / "session-summary.json"
        prefix_path = arm / "fixed-target-prefix-run.json"
        if not summary_path.is_file() or not prefix_path.is_file():
            return None
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        prefix = json.loads(prefix_path.read_text(encoding="utf-8"))
        if summary.get("board_id") != board_id or summary.get("result") != "SETUP_ONLY_RESTORED":
            raise ValueError(f"{board_id} setup calibration did not restore successfully")
        if not CANDIDATE_IMAGE.is_file():
            raise ValueError("v4.37 candidate image is not built; target calibration cannot be reconciled")
        expected_image_sha256 = hashlib.sha256(CANDIDATE_IMAGE.read_bytes()).hexdigest().upper()
        if summary.get("candidate_image_sha256") != expected_image_sha256:
            raise ValueError(f"{board_id} setup calibration used an unexpected candidate image")
        if summary.get("restore_image_sha256") != "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA":
            raise ValueError(f"{board_id} setup calibration restored an unexpected image")
        if summary.get("restore_radio_off_verified") is not True:
            raise ValueError(f"{board_id} setup calibration did not verify radio-off restoration")
        observed = summary.get("live_target_validation", {})
        if observed != expected:
            raise ValueError(f"{board_id} live target geometry differs from the v4.37 registration")
        setup = prefix.get("setup", {})
        if (
            prefix.get("result") != "SETUP_ONLY_LAYOUT_VALIDATED"
            or setup.get("destination_allocation_bytes") != 1197432
            or setup.get("operations") != 653
            or setup.get("radio_initialized") is not False
        ):
            raise ValueError(f"{board_id} setup allocation or radio state failed calibration")
        boards.append({
            "board_id": board_id,
            "cell": cell,
            "result": summary["result"],
            "candidate_image_sha256": summary["candidate_image_sha256"],
            "restore_image_sha256": summary["restore_image_sha256"],
            "restore_radio_off_verified": summary["restore_radio_off_verified"],
            "layout": observed,
            "operation_count": setup["operations"],
            "destination_allocation_bytes": setup["destination_allocation_bytes"],
            "session_summary": summary_path.as_posix(),
            "prefix_receipt": prefix_path.as_posix(),
        })
    if boards[0]["layout"] != boards[1]["layout"]:
        raise ValueError("S3-A and S3-B setup calibrations do not match")
    return {
        "result": "PASS_BOTH_BOARD_SETUP_ONLY_CALIBRATION",
        "radio_scope": "radio disabled; setup-only layout query; no DMA started",
        "boards": boards,
    }


def build_plan() -> dict:
    result = v436.build_plan()
    result.pop("physical_target_calibration", None)
    result["schema"] = "sdr8266.s3-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-plan.v1"
    result["candidate_profile"] = PROFILE
    result["fixed_operation_651_address"] = EXPECTED_OPERATION_651
    result["fixed_operation_652_address"] = EXPECTED_OPERATION_652
    result["target_recalibration"] = {
        "reason": (
            "v4.37 retains the v4.36 registered operation-652 address, but inserts a new RX MMIO read and "
            "uses a newly built application. Repeat setup-only calibration on both boards before any DMA."
        ),
        "v436_operation_651": "0x3c0ee0c0",
        "v436_operation_652": "0x3c0ee4fc",
        "v437_initial_operation_651": EXPECTED_OPERATION_651,
        "v437_initial_operation_652": EXPECTED_OPERATION_652,
        "pre_dma_guard_required": True,
        "preserved_geometry": {
            "operation_651_rx_split": [0, 1024, 28],
            "operation_652_rx_split": [4, 1024, 24],
            "gap_before_operation_652_bytes": 32,
            "destination_allocation_bytes": 1197432,
        },
        "calibration_scope": "pending",
        "interpretation": (
            "Stop before DMA on any mismatch. Do not carry the v4.36 calibration across a firmware change."
        ),
    }
    result["tx_unlock_rx_fifo_snapshot_contract"]["sample_stage"] = 4
    result["tx_unlock_rx_fifo_snapshot_contract"]["sample_stage_name"] = "after_tx_lock_exit"
    result["tx_pre_unlock_rx_fifo_snapshot_contract"] = {
        "capture_point": (
            "immediately before portEXIT_CRITICAL_SAFE() in gdma_start_with_rx_fifo_status_staged(), "
            "after the existing stage-2 post-start FIFO read"
        ),
        "current_start_attempt": 1752,
        "completed_start_attempts_before": 1751,
        "sample_stage": 3,
        "sample_stage_name": "immediately_before_tx_lock_exit",
        "fields": ["rx_fifo_status", "rx_start_result", "tx_start_result"],
        "register_access": (
            "one added read of paired RX INFIFO_STATUS on attempt 1752; it extends the TX critical section "
            "by one MMIO read and performs no status clear or descriptor-memory access"
        ),
        "timing_limit": (
            "this read is adjacent to the stage-2 read and observer work changes critical-section duration; "
            "the FIFO advances asynchronously so it is a temporal discriminator, not a causal intervention"
        ),
        "storage": "capture raw FIFO value into attempt-1752 debug stats and serialize with the bounded prefix receipt",
        "scope": "ESP32-S3-only opt-in debug API for the radio-off memory-copy experiment",
    }
    result["tx_pre_return_rx_fifo_snapshot_contract"]["sample_stage"] = 5
    result["tx_pre_return_rx_fifo_snapshot_contract"]["sample_stage_name"] = "before_staged_tx_start_helper_returns"
    result["tx_pre_return_rx_fifo_snapshot_contract"]["timing_limit"] = (
        "the sample follows the stage-4 post-unlock read and precedes function return; hardware can advance "
        "between reads and MMIO observation can perturb progress"
    )
    result["tx_pre_return_rx_fifo_snapshot_contract"] = {
        "capture_point": (
            "immediately before gdma_start_with_rx_fifo_status_staged() returns successfully, after its "
            "post-unlock RX FIFO read and before returning ESP_OK"
        ),
        "current_start_attempt": 1752,
        "completed_start_attempts_before": 1751,
        "sample_stage": 4,
        "sample_stage_name": "before_staged_tx_start_helper_returns",
        "fields": ["rx_fifo_status", "rx_start_result", "tx_start_result"],
        "register_access": (
            "one read of paired RX INFIFO_STATUS on attempt 1752 after the channel critical section has exited; "
            "no status clear or descriptor-memory access"
        ),
        "timing_limit": (
            "the sample follows the stage-3 post-unlock read and precedes function return; hardware can advance "
            "between reads and MMIO observation can perturb progress"
        ),
        "storage": "capture raw FIFO value into attempt-1752 debug stats and serialize with the bounded prefix receipt",
        "scope": "ESP32-S3-only opt-in debug API for the radio-off memory-copy experiment",
    }
    result["tx_return_rx_fifo_snapshot_contract"] = {
        **result["tx_return_rx_fifo_snapshot_contract"],
        "sample_stage": 6,
        "sample_stage_name": "after_staged_tx_start_helper_returns",
        "preceding_sample": "pre-return RX FIFO read at stage 5",
    }
    result["post_start_snapshot_contract"] = {
        **result["post_start_snapshot_contract"],
        "sample_stage": 7,
        "sample_stage_name": "after_both_start_calls_return",
        "preceding_sample": "caller-return RX FIFO read at stage 6",
    }
    result["primary_outcomes"] = [
        "PASS_PREFIX with deterministic mapped CRC and intact prefix/trailing canaries",
        "INCONCLUSIVE on bounded op-652 timeout, retaining stage-2 through stage-7 snapshots",
        "PREFLIGHT_BLOCKED_NO_WRITE if enrolled radio-off identity or recovery checks fail",
    ]
    result["execution_controls"] = [
        "Use one exact v4.37 image SHA-256 across the cells; change only OP651HISTORY mode.",
        "Run v4.37 setup-only calibration on each board; require the complete registered target and geometry before DMA.",
        "Verify enrolled radio-off IQTEL2 state before each candidate application flash.",
        "Validate the exact GO acknowledgment and live mapped layout before each DMA prefix.",
        "Retain v4.30 pre-start, v4.32 pre-TX, v4.33 inside-TX-start, v4.37 pre-unlock, v4.34 post-unlock, v4.36 pre-return, v4.35 caller-return, and after-both samples at attempt 1752.",
        "Keep new RX FIFO sampling opt-in and disabled in ordinary firmware profiles.",
        "Restore enrolled radio-off IQTEL2 after every cell and verify SAFEINFO radio=off.",
        "Use both registered six-cell palindromic schedules without reordering the result sequence.",
        "Treat every additional MMIO read as a timing perturbation and do not infer causality from sampled state.",
    ]
    result["next_discriminator"] = (
        "Compare the new stage 3 immediately before TX unlock with stage 2 inside TX start and stage 4 after unlock; "
        "then compare the retained stage-5 pre-return, stage-6 caller-return, and stage-7 after-both samples. "
        "This bisects the previously observed stage-2/stage-3 transition in time. FIFO progress and observer MMIO "
        "can perturb timing, so no stage proves cause."
    )
    calibration = load_physical_target_calibration()
    if calibration is not None:
        result["physical_target_calibration"] = calibration
        result["target_recalibration"]["calibration_scope"] = (
            "PASS: S3-A and S3-B independently confirmed the full mapped base, operation addresses, split/gap "
            "geometry, 653-operation setup and 1,197,432-byte destination allocation before DMA."
        )
    return result


def render_markdown(plan: dict) -> str:
    new_sample = plan["tx_pre_unlock_rx_fifo_snapshot_contract"]
    returned = plan["tx_return_rx_fifo_snapshot_contract"]
    post = plan["post_start_snapshot_contract"]
    target = plan["target_recalibration"]
    return f"""# v4.37 attempt-1752 pre-unlock RX FIFO plan

Candidate profile: `{PROFILE}`.

## Target gate

v4.37 retains the provisional operation-651/652 target `{target['v437_initial_operation_651']}` / `\
{target['v437_initial_operation_652']}` from v4.36. Since this is a new image, repeat setup-only calibration on
S3-A and S3-B. Confirm the complete mapping and split/gap geometry before any DMA. A mismatch must stop at the
pre-DMA guard and remain in the evidence.

{f"Physical setup-only calibration: `{plan['physical_target_calibration']['result']}` on S3-A and S3-B. " + f"Both measured base `{plan['physical_target_calibration']['boards'][0]['layout']['mapped_base_address']}`, " + f"operation addresses `{plan['physical_target_calibration']['boards'][0]['layout']['observed_operation_651_address']}` / `{plan['physical_target_calibration']['boards'][0]['layout']['observed_operation_652_address']}`, " + "splits `[0, 1024, 28]` / `[4, 1024, 24]`, 32-byte gap, and 1,197,432-byte allocation; both restored the radio-off IQTEL2 baseline." if plan.get('physical_target_calibration') else 'Physical setup-only calibration remains pending; no DMA may start until both boards pass the registered geometry gate.'}

## New sample

The radio-off image retains the earlier snapshots and adds one RX FIFO read `{new_sample['capture_point']}`.
It is stage {new_sample['sample_stage']}; the existing caller-return sample moves to stage
{returned['sample_stage']}, and the after-both sample moves to stage {post['sample_stage']}.

This samples inside the TX critical section immediately before unlock. It does not establish causality: FIFO
progress occurs between reads and each MMIO read can perturb the operation. All cells remain radio-off internal
memory-to-quad-PSRAM GDMA copies, with per-cell baseline restoration.

Next discriminator: {plan['next_discriminator']}
"""


def main() -> int:
    plan = build_plan()
    output = ROOT / "evidence" / "offline" / "s3-psram-copybench-20261203-v437-tx-pre-unlock-rx-fifo-1752-plan"
    output.with_suffix(".json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(plan), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

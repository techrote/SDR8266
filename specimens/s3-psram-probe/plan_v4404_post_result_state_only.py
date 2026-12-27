#!/usr/bin/env python3
"""Preregister the v4.40.4 post-result GDMA-state observation campaign."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import plan_v440_state_registers_1752 as previous


ROOT = Path(__file__).resolve().parents[2]
PROFILE = (
    "s3-quad-psram-copybench-4.40.4-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-"
    "post-result-ceil-delay-state-only-v3.18-control"
)
CAPABILITY_MODE = (
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-"
    "post-result-ceil-delay-state-only-v3.18-control"
)
IMAGE = ROOT / "specimens/s3-psram-probe/artifacts/" / (
    "s3-psram-spool-copybench-4.40.4-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control.bin"
)
RESTORE_SHA256 = previous.RESTORE_SHA256
TARGET_651 = previous.TARGET_651
TARGET_652 = previous.TARGET_652
SCHEDULES = previous.SCHEDULES
IMAGE_SHA256 = "53AC2FE1860B692047E8CEF0BCAA07D1025DA55C11880057B37C6EE07131DB21"
SETUP_ROOT_PREFIX = "s3-psram-copybench-20261204-v4404-post-result-ceil-delay-state-only-setup-only-attempt"
CAPTURE_ROOT_PREFIX = "s3-psram-copybench-20261204-v4404-post-result-ceil-delay-state-only-capture-attempt"
EXPECTED_LAYOUT = {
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


def setup_samples_valid(samples: object) -> bool:
    if not isinstance(samples, list) or len(samples) != 4:
        return False
    for index, (item, requested_ms) in enumerate(zip(samples, (0, 10, 100, 1000), strict=True)):
        if (
            not isinstance(item, dict)
            or item.get("type") != "post_result_gdma_snapshot"
            or item.get("sample_index") != index
            or item.get("requested_elapsed_ms") != requested_ms
            or type(item.get("actual_elapsed_us")) is not int
            or item["actual_elapsed_us"] < requested_ms * 1000
            or item.get("capture_result") != "OK"
            or item.get("radio_initialized") is not False
        ):
            return False
        snapshot = item.get("gdma_snapshot")
        if not isinstance(snapshot, dict) or snapshot.get("snapshot_error") != 0:
            return False
        for direction in ("rx", "tx"):
            raw_text = snapshot.get(f"{direction}_state_register_raw")
            low18_text = snapshot.get(f"{direction}_state_desc_addr_low18")
            try:
                raw = int(raw_text, 16) if isinstance(raw_text, str) and raw_text.startswith("0x") else -1
                low18 = int(low18_text, 16) if isinstance(low18_text, str) and low18_text.startswith("0x") else -1
            except ValueError:
                return False
            if not 0 <= raw <= 0xFFFFFFFF or low18 != (raw & 0x3FFFF):
                return False
    return True


def image_sha256() -> str | None:
    if not IMAGE.is_file():
        return None
    return hashlib.sha256(IMAGE.read_bytes()).hexdigest().upper()


def load_physical_target_calibration() -> dict | None:
    digest = image_sha256()
    if digest is None:
        return None
    if digest != IMAGE_SHA256:
        raise ValueError("v4.40.4 image hash differs from the built candidate")
    boards = []
    for board, cell in (("S3-A", "head-r1"), ("S3-B", "late-r1")):
        attempts = sorted(
            (ROOT / "evidence/physical/auxiliary").glob(f"{SETUP_ROOT_PREFIX}*-{board}"),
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
            if summary.get("candidate_image_sha256", "").upper() != digest:
                continue
            if (summary.get("result") == "PREFLIGHT_BLOCKED_NO_WRITE"
                    and summary.get("candidate_flash_attempted") is False):
                continue
            if not prefix_path.is_file():
                raise ValueError(f"{board} setup attempt lacks its v4.40.4 runner receipt")
            prefix = json.loads(prefix_path.read_text(encoding="utf-8-sig"))
            setup = prefix.get("setup") or {}
            observed = prefix.get("live_target_validation") or {}
            post_result = prefix.get("post_result_gdma_snapshots") or []
            if (
                summary.get("board_id") != board
                or summary.get("result") != "SETUP_ONLY_RESTORED"
                or summary.get("candidate_profile") != PROFILE
                or summary.get("restore_image_sha256", "").upper() != RESTORE_SHA256
                or summary.get("restore_result") != "PASS"
                or summary.get("restore_radio_off_verified") is not True
                or prefix.get("result") != "SETUP_ONLY_LAYOUT_VALIDATED"
                or prefix.get("setup_only_requested") is not True
                or not str(prefix.get("safeinfo_after", "")).startswith("SAFEINFO radio=off")
                or setup.get("operations") != 653
                or setup.get("destination_allocation_bytes") != 1197432
                or setup.get("radio_initialized") is not False
                or prefix.get("trials")
                or observed != EXPECTED_LAYOUT
                or prefix.get("profile") != PROFILE
                or prefix.get("configuration", {}).get("tx_pre_unlock_observer") != "disabled"
                or not setup_samples_valid(post_result)
            ):
                raise ValueError(f"{board} v4.40.4 setup calibration is incomplete or mismatched")
            found = {
                "board_id": board,
                "cell": cell,
                "result": summary["result"],
                "candidate_image_sha256": digest,
                "restore_image_sha256": RESTORE_SHA256,
                "restore_radio_off_verified": True,
                "live_target_validation": observed,
                "operations": setup["operations"],
                "destination_allocation_bytes": setup["destination_allocation_bytes"],
                "dma_trials": 0,
                "post_result_snapshots": post_result,
                "session_summary": summary_path.relative_to(ROOT).as_posix(),
                "prefix_receipt": prefix_path.relative_to(ROOT).as_posix(),
            }
            break
        if found is None:
            return None
        boards.append(found)
    if boards[0]["live_target_validation"] != boards[1]["live_target_validation"]:
        raise ValueError("S3-A and S3-B v4.40.4 setup geometry differs")
    return {
        "result": "PASS_BOTH_BOARD_SETUP_ONLY_CALIBRATION",
        "radio_scope": "radio disabled; zero DMA trials; four post-result register samples are observational reads",
        "boards": boards,
    }


def load_physical_capture_comparison() -> dict | None:
    path = ROOT / "evidence/physical/auxiliary/s3-psram-copybench-20261204-v4404-post-result-ceil-delay-state-only-campaign-attempt01-comparison.json"
    if not path.is_file():
        return None
    comparison = json.loads(path.read_text(encoding="utf-8-sig"))
    if (
        comparison.get("schema") != "sdr8266.s3-v4404-post-result-state-only-gdma-state-observation-comparison.v1"
        or comparison.get("image_sha256", "").upper() != IMAGE_SHA256
        or len(comparison.get("cells") or []) != 12
        or any(cell.get("disposition") not in {"PASS_PREFIX_RESTORED", "INCONCLUSIVE_RESTORED"}
               for cell in comparison.get("cells") or [])
    ):
        raise ValueError("v4.40.4 comparison artifact does not validate all restored capture cells")
    return {
        "result": "RECEIPT_VALIDATED_CAPTURE_COMPARISON",
        "path": path.relative_to(ROOT).as_posix(),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest().upper(),
        "physical_disposition": comparison.get("physical_disposition"),
        "capture_cells": len(comparison["cells"]),
    }


def load_capture_cell_ledger() -> list[dict]:
    """Expose retained partial cells even when a campaign stops on its first failure."""
    cells = []
    for board, scheduled in SCHEDULES.items():
        board_root = ROOT / "evidence/physical/auxiliary" / f"{CAPTURE_ROOT_PREFIX}01-{board}"
        for cell, *_ in scheduled:
            root = board_root / cell
            summary_path = root / "session-summary.json"
            if not summary_path.is_file():
                continue
            summary = json.loads(summary_path.read_text(encoding="utf-8-sig"))
            if (summary.get("board_id") != board or summary.get("cell") != cell or
                    summary.get("candidate_profile") != PROFILE or
                    summary.get("candidate_image_sha256", "").upper() != IMAGE_SHA256):
                raise ValueError(f"{board}/{cell} capture receipt does not match the registered v4.40.4 image")
            cells.append({
                "board_id": board,
                "cell": cell,
                "result": summary.get("result"),
                "candidate_flash_attempted": summary.get("candidate_flash_attempted"),
                "restore_result": summary.get("restore_result"),
                "restore_radio_off_verified": summary.get("restore_radio_off_verified") is True,
                "session_summary": summary_path.relative_to(ROOT).as_posix(),
                "runner_receipt": (root / "fixed-target-prefix-run.json").relative_to(ROOT).as_posix()
                if (root / "fixed-target-prefix-run.json").is_file() else None,
            })
    return cells


def build_plan() -> dict:
    digest = image_sha256()
    if digest is not None and digest != IMAGE_SHA256:
        raise ValueError("v4.40.4 candidate image hash does not match its recorded build")
    calibration = load_physical_target_calibration()
    capture_comparison = load_physical_capture_comparison()
    capture_cells = load_capture_cell_ledger()
    capture_failures = [cell for cell in capture_cells if cell["result"] not in {
        "PASS_PREFIX_RESTORED", "INCONCLUSIVE_RESTORED"
    }]
    capture_restore_failures = [cell for cell in capture_cells if
                                cell["candidate_flash_attempted"] and
                                not cell["restore_radio_off_verified"]]
    physical_status = (
        "CAPTURE_COMPLETE" if capture_comparison else
        "CAPTURE_RESTORE_UNVERIFIED" if capture_restore_failures else
        "CAPTURE_STOPPED_AFTER_RESTORED_FAILURE" if capture_failures else
        "CAPTURE_IN_PROGRESS" if capture_cells else
        "READY_FOR_CAPTURE" if calibration else
        "READY_FOR_RADIO_OFF_SETUP_ONLY_CALIBRATION" if digest else
        "BLOCKED_ON_TARGET_BUILD"
    )
    return {
        "schema": "sdr8266.s3-v4404-post-result-state-only-gdma-state-observation-plan.v1",
        "candidate_profile": PROFILE,
        "candidate_image": IMAGE.as_posix(),
        "candidate_image_sha256": digest,
        "build_receipt": "specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.40.4-state-registers-1752-post-result-ceil-delay-state-only-v3.18-control.json",
        "fixed_operation_651_address": TARGET_651,
        "fixed_operation_652_address": TARGET_652,
        "physical_status": physical_status,
        "target_recalibration": {
            "reason": "v4.40.4 preserves the v4.40.2 four task-context raw GDMA state-register observations and replaces truncating RTOS tick waits with a deadline-safe ceil-plus-one-tick delay. A v4.40.2 setup-only observation requested at 1000 ms arrived at 989694 us and was rejected as early; revalidate the exact v4.40.4 image before any DMA capture.",
            "calibration_scope": "radio-off setup-only; zero DMA trials on both boards",
            "required_geometry": {
                "mapped_base_address": "0x3c041c24",
                "operation_651_rx_split": [0, 1024, 28],
                "operation_652_rx_split": [4, 1024, 24],
                "gap_before_operation_652_bytes": 32,
                "operations": 653,
                "destination_allocation_bytes": 1197432,
            },
            "post_result_schedule_ms": [0, 10, 100, 1000],
            "disposition": "stop before DMA on any mismatch; do not reuse earlier image calibration",
        },
        "post_result_observation": {
            "schedule_ms": [0, 10, 100, 1000],
            "scope": "raw task-context GDMA RX/TX state-register reads after trial return and before terminal done/reset",
            "registers": {"rx": "GDMA_IN_STATE_CH0_REG +0x24", "tx": "GDMA_OUT_STATE_CH0_REG +0x84"},
            "decode": "retain full 32-bit words; validate only documented low18 current-descriptor address bits",
            "limits": [
                "reads do not freeze GDMA and are not atomic ownership snapshots",
                "timeout observations remain distinct from completed capture snapshots",
                "waiting for the 1000 ms sample extends the pre-reset interval on timeout; buffers remain retained until the existing reset path",
            ],
        },
        "predecessor_failure": {
            "profile": "s3-quad-psram-copybench-4.40.2-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-v3.18-control",
            "requested_elapsed_ms": 1000,
            "observed_elapsed_us": 989694,
            "result": "FAIL_RESTORED",
            "radio_off_restored": True,
            "evidence": "evidence/physical/auxiliary/s3-psram-copybench-20261204-v4402-post-result-setup-only-attempt01-S3-A/head-r1/fixed-target-prefix-run.uart.jsonl",
            "meaning": "RTOS tick quantization allowed the final task-context observation to precede its requested deadline; the source remains preserved unchanged as the failed predecessor.",
        },
        "superseded_version_identity_failure": {
            "candidate_image_sha256": "D27F31A7A8FFAF934C081DC3EC2264B5A93EC1D2FCA8A8B1CB4C21D4592FFE73",
            "result": "FAIL_RESTORED",
            "candidate_flash_result": "FAIL",
            "restore_result": "PASS",
            "restore_radio_off_verified": True,
            "reason": "The exact ceil-delay image was written and verified, but its inherited VERSION? branch identified it as v4.40.2; the strict capability-mode check rejected it before any setup/DMA operation.",
            "evidence": "evidence/physical/auxiliary/s3-psram-copybench-20261204-v4403-post-result-ceil-delay-setup-only-attempt01-S3-A/head-r1/session-summary.json",
        },
        "superseded_capture_attempt": {
            "profile": "s3-quad-psram-copybench-4.40.3-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-boundary-dual-reset-extended-epoch-op651-runtime-history-window-state-registers-1752-post-result-ceil-delay-v3.18-control",
            "board": "S3-A",
            "cell": "head-r1",
            "result": "FAIL_RESTORED",
            "restore_result": "PASS",
            "restore_radio_off_verified": True,
            "trial_0": {
                "result": "PASS",
                "bytes": 1156004,
                "operations": 1099,
                "elapsed_us": 190389,
                "bytes_per_second": 6071800,
                "crc32_expected": "76505282",
                "crc32_actual": "76505282",
                "error_count": 0,
                "guards_ok": True,
            },
            "trial_1": {
                "result": "TIMEOUT",
                "operation_index": 652,
                "completed_callbacks": 1751,
                "expected_callbacks": 1752,
                "target_address": "0x3C0EE4FC",
                "radio_initialized": False,
            },
            "host_receipt_issue": "The 100 ms post-result UART event was truncated and concatenated with the following sample in the captured stream; JSON parsing failed. The source does not establish the specific transport cause.",
            "evidence": "evidence/physical/auxiliary/s3-psram-copybench-20261204-v4403-post-result-ceil-delay-capture-attempt01-S3-A/head-r1/",
            "meaning": "A completed valid copy and a boundary timeout coexisted in the first capture cell. The next profile preserves all state words and scheduled deadlines while reducing post-result telemetry to bounded RX/TX raw and low18 words.",
        },
        "factorial_design": {
            "boards": ["S3-A", "S3-B"],
            "history_windows": ["head", "early", "late"],
            "repeats_per_board_history_state": 2,
            "capture_cells": 12,
            "schedule": {board: [name for name, *_ in cells] for board, cells in SCHEDULES.items()},
            "counterbalancing": "each board reverses the head/early/late first-repeat order; the second repeat reverses the first",
        },
        "required_cell_controls": [
            "Verify the enrolled radio-off IQTEL2 identity before each application write.",
            "Use the exact radio-off v4.40.4 state-only image hash in every cell.",
            "Require fresh exact-image setup-only calibration on both boards before DMA.",
            "Keep OP651TXPREUNLOCK disabled and verify its acknowledged setting.",
            "Require fixed target, expected 653-operation geometry and 1,197,432-byte destination before GO.",
            "Require the four ordered, not-early post-result state-word records before accepting the terminal record.",
            "Retain failures and classify missing/early snapshots as invalid or inconclusive.",
            "Restore enrolled IQTEL2 after each cell and verify radio off.",
            "No RF reception or transmission; this measures internal-memory-to-quad-PSRAM GDMA only.",
        ],
        "physical_target_calibration": calibration or {"result": "PENDING", "required": ["S3-A", "S3-B"], "dma_trials": 0},
        "physical_capture_cells": capture_cells,
        "physical_capture_comparison": capture_comparison or {"result": "PENDING"},
        "physical_disposition": capture_comparison["physical_disposition"] if capture_comparison else physical_status,
        "radio_scope": "radio disabled; no RF receive or transmit; internal-memory-to-quad-PSRAM GDMA only",
    }


def render_markdown(plan: dict) -> str:
    rows = [
        f"| {board} | {name} | {history} | {repeat} |"
        for board, cells in SCHEDULES.items()
        for name, history, repeat in cells
    ]
    return f"""# v4.40.4 post-result GDMA state observation plan

Candidate profile: `{PROFILE}`  
Image SHA-256: `{plan['candidate_image_sha256'] or 'NOT-BUILT'}`  
Physical status: **{plan['physical_status']}**

## Scope and limits

This is an internal-memory-to-quad-PSRAM DMA experiment. Radio initialization is absent. The firmware records only the full RX/TX GDMA state-register words and their low18 decodes at 0, 10, 100 and 1000 ms after the trial routine returns, then emits its terminal record. Only the documented low 18 bits are interpreted as current-descriptor address. These task-context reads do not freeze DMA or prove atomic ownership. The 1000 ms observation extends the pre-reset interval after a timeout; buffers remain retained until the existing reset path. This compact event bounds post-result UART payload after the prior full-snapshot capture produced a malformed host line.

## Physical gate

Flash the exact candidate only after identity and baseline checks pass. First run setup-only calibration on S3-A and S3-B, with zero DMA trials. Require the registered operation 651/652 target, mapped base `0x3c041c24`, split/gap geometry, 653 operations, 1,197,432-byte allocation, four ordered post-result samples and radio-off restoration. Stop before DMA on mismatch. Do not reuse calibration from earlier firmware images.

## Counterbalanced capture order

| Board | Cell | History | Repeat |
|---|---|---|---:|
{chr(10).join(rows)}

No RF reception or transmission is involved. Retain every failed or inconclusive cell and its verified restoration receipt.

Physical disposition: {plan['physical_disposition']}.
{('Receipt-validated comparison: [' + plan['physical_capture_comparison']['path'] + '](../../' + plan['physical_capture_comparison']['path'] + '), SHA-256 `' + plan['physical_capture_comparison']['sha256'] + '`.') if plan['physical_capture_comparison'].get('path') else ''}
"""


def main() -> int:
    plan = build_plan()
    output = ROOT / "evidence/offline/s3-psram-copybench-20261204-v4404-post-result-state-only-plan"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.with_suffix(".json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(plan) + "\n", encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

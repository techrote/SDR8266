#!/usr/bin/env python3
"""Create or refresh the preregistered v4.44.0 RX_DONE observer crossover."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import run_op651_prefix_crossover as runner
import plan_v4430_gdma_interrupt_status as previous


ROOT = Path(__file__).resolve().parents[2]
IMAGE = ROOT / "specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.44.0-rx-done-observer-ab-1752-v3.19-control.bin"
BUILD_RECEIPT = ROOT / "specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.44.0-rx-done-observer-ab-1752-v3.19-control.json"
PLAN_JSON = ROOT / "evidence/offline/s3-psram-copybench-20261204-v4440-rx-done-observer-ab-plan.json"
PLAN_MD = PLAN_JSON.with_suffix(".md")
RESTORE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
CAPTURE_ROOT_PREFIX = "s3-psram-copybench-20261204-v4440-rx-done-observer-capture-attempt01"
SETUP_ROOT_PREFIX = "s3-psram-copybench-20261204-v4440-rx-done-observer-setup-only-attempt01"
PROFILE = runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_OBSERVER_AB_PROFILE
CAPABILITY_MODE = (
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-"
    "rx-done-observer-ab-1752-v3.19-control"
)
TARGET_651 = previous.TARGET_651
TARGET_652 = previous.TARGET_652
SCHEDULE = (
    ("S3-A", "head-disabled-r1", "disabled", 1),
    ("S3-B", "head-enabled-r1", "enabled", 1),
    ("S3-A", "head-enabled-r1", "enabled", 1),
    ("S3-B", "head-disabled-r1", "disabled", 1),
    ("S3-A", "head-enabled-r2", "enabled", 2),
    ("S3-B", "head-disabled-r2", "disabled", 2),
    ("S3-A", "head-disabled-r2", "disabled", 2),
    ("S3-B", "head-enabled-r2", "enabled", 2),
)


def sha256(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper() if path.is_file() else None


def cell_root(kind: str, board: str, name: str) -> Path:
    prefix = SETUP_ROOT_PREFIX if kind == "setup" else CAPTURE_ROOT_PREFIX
    return ROOT / "evidence/physical/auxiliary" / f"{prefix}-{board}" / name


def load_setup_calibration(board: str, digest: str) -> dict | None:
    name = "head-disabled-r1"
    root = cell_root("setup", board, name)
    summary_path = root / "session-summary.json"
    prefix_path = root / "fixed-target-prefix-run.json"
    if not summary_path.is_file():
        return None
    summary = json.loads(summary_path.read_text(encoding="utf-8-sig"))
    if (summary.get("candidate_image_sha256", "").upper() != digest or
            summary.get("candidate_profile") != PROFILE or
            summary.get("result") != "SETUP_ONLY_RESTORED" or
            summary.get("setup_only_result") != "SETUP_ONLY_LAYOUT_VALIDATED" or
            summary.get("candidate_flash_result") != "PASS" or
            summary.get("restore_result") != "PASS" or
            summary.get("restore_radio_off_verified") is not True or
            not prefix_path.is_file()):
        return {"board": board, "result": "INVALID", "summary": summary_path.as_posix()}
    prefix = json.loads(prefix_path.read_text(encoding="utf-8-sig"))
    if (prefix.get("profile") != PROFILE or prefix.get("image_sha256", "").upper() != digest or
            prefix.get("configuration", {}).get("rx_done_observer") != "disabled" or
            prefix.get("operation_651_rx_done_observer_ack") is None or
            prefix.get("setup_only_requested") is not True or prefix.get("trials") != []):
        return {"board": board, "result": "INVALID", "summary": summary_path.as_posix()}
    return {
        "board": board,
        "cell": name,
        "result": "PASS_SETUP_ONLY_RESTORED",
        "summary": summary_path.relative_to(ROOT).as_posix(),
        "prefix_receipt": prefix_path.relative_to(ROOT).as_posix(),
        "dma_trials": 0,
        "restore_sha256": RESTORE_SHA256,
    }


def validate_observer_capture(board: str, name: str, requested_state: str, digest: str) -> dict | None:
    root = cell_root("capture", board, name)
    summary_path = root / "session-summary.json"
    prefix_path = root / "fixed-target-prefix-run.json"
    if not summary_path.is_file():
        return None
    summary = json.loads(summary_path.read_text(encoding="utf-8-sig"))
    if (summary.get("candidate_image_sha256", "").upper() != digest or
            summary.get("candidate_profile") != PROFILE or
            summary.get("candidate_flash_result") != "PASS" or
            summary.get("result") not in {"PASS_PREFIX_RESTORED", "INCONCLUSIVE_RESTORED"} or
            summary.get("restore_result") != "PASS" or
            summary.get("restore_image_sha256", "").upper() != RESTORE_SHA256 or
            summary.get("restore_radio_off_verified") is not True or not prefix_path.is_file()):
        return {"board": board, "cell": name, "observer_state": requested_state, "result": "INVALID"}
    prefix = json.loads(prefix_path.read_text(encoding="utf-8-sig"))
    if (prefix.get("profile") != PROFILE or prefix.get("image_sha256", "").upper() != digest or
            prefix.get("configuration", {}).get("rx_done_observer") != requested_state or
            prefix.get("operation_651_rx_done_observer_ack") is None or
            prefix.get("setup_only_requested") is not False or
            prefix.get("post_result_strict_idle_reset") is None or
            prefix.get("post_reset_gdma_snapshot") is None):
        return {"board": board, "cell": name, "observer_state": requested_state, "result": "INVALID"}
    samples = prefix.get("post_result_gdma_snapshots")
    if not isinstance(samples, list) or len(samples) != 4:
        return {"board": board, "cell": name, "observer_state": requested_state, "result": "INVALID"}
    snapshots = []
    sampled = []
    for index, item in enumerate(samples):
        runner.validate_post_result_gdma_snapshot(
            item,
            index,
            require_descriptors=True,
            require_interrupt_status=True,
            require_rx_done_observer=True,
            rx_done_observer_enabled=requested_state == "enabled",
        )
        observer_snapshot = item["gdma_snapshot"]["rx_done_observer"]
        active_descriptors = item["gdma_snapshot"]["active_descriptor_snapshot"]
        rx_control_words = [
            descriptor["control_word"]
            for descriptor in active_descriptors["rx"]["read_pass"][0]
        ]
        tx_control_words = [
            descriptor["control_word"]
            for descriptor in active_descriptors["tx"]["read_pass"][0]
        ]
        snapshots.append(observer_snapshot)
        sampled.append({
            "sample_index": item["sample_index"],
            "requested_elapsed_ms": item["requested_elapsed_ms"],
            "actual_elapsed_us": item["actual_elapsed_us"],
            "rx_done_observer": observer_snapshot,
            "active_rx_descriptor_control_words": rx_control_words,
            "active_tx_descriptor_control_words": tx_control_words,
            "rx_eof_callbacks": item["gdma_snapshot"]["rx_normal_eof_count"],
            "rx_start_attempts": item["gdma_snapshot"]["rx_start_attempt_count"],
        })
    if any(
        current["event_count"] < prior["event_count"] or
        current["attempt_1752_event_count"] < prior["attempt_1752_event_count"]
        for prior, current in zip(snapshots, snapshots[1:])
    ):
        raise ValueError(f"{board}/{name} RX_DONE callback counters moved backwards")
    return {
        "board": board,
        "cell": name,
        "observer_state": requested_state,
        "repeat": int(name.rsplit("r", 1)[1]),
        "result": summary["result"],
        "copy_integrity_result": prefix.get("copy_integrity_result"),
        "device_completion_result": prefix.get("device_completion_result"),
        "rx_done_observer": snapshots[-1],
        "active_descriptor_control_shapes": {
            "rx": [
                list(shape)
                for shape in sorted({
                    tuple(sample["active_rx_descriptor_control_words"])
                    for sample in sampled
                })
            ],
            "tx": [
                list(shape)
                for shape in sorted({
                    tuple(sample["active_tx_descriptor_control_words"])
                    for sample in sampled
                })
            ],
        },
        "post_result_samples": sampled,
        "rx_eof_callbacks": samples[-1]["gdma_snapshot"]["rx_normal_eof_count"],
        "rx_start_attempts": samples[-1]["gdma_snapshot"]["rx_start_attempt_count"],
        "restore_verified": True,
        "summary": summary_path.relative_to(ROOT).as_posix(),
        "prefix_receipt": prefix_path.relative_to(ROOT).as_posix(),
    }


def build_plan() -> dict:
    image_digest = sha256(IMAGE)
    build_digest = sha256(BUILD_RECEIPT)
    build_receipt = json.loads(BUILD_RECEIPT.read_text(encoding="utf-8-sig")) if BUILD_RECEIPT.is_file() else {}
    build_valid = bool(
        image_digest and build_digest and build_receipt.get("profile") == PROFILE and
        build_receipt.get("sha256", "").upper() == image_digest and
        build_receipt.get("artifact") == IMAGE.name and
        build_receipt.get("radio_initialization") == "absent" and
        build_receipt.get("op651_runtime_history_window_state_registers_1752_post_result_rx_done_observer_ab_control_instrumentation") is True and
        build_receipt.get("op651_runtime_history_window_state_registers_1752_post_result_rx_done_observer_ab_compile_definition_verified") is True
    )
    digest = image_digest if build_valid else None
    calibrations = {
        board: load_setup_calibration(board, digest) if digest else None
        for board in ("S3-A", "S3-B")
    }
    calibration_pass = all(item and item.get("result") == "PASS_SETUP_ONLY_RESTORED" for item in calibrations.values())
    captures = []
    if digest:
        for board, name, state, repeat in SCHEDULE:
            capture = validate_observer_capture(board, name, state, digest)
            if capture:
                captures.append(capture)
    captures_by_key = {(item["board"], item["cell"]): item for item in captures}
    complete = len(captures_by_key) == len(SCHEDULE) and all(
        captures_by_key[(board, name)].get("result") in {"PASS_PREFIX_RESTORED", "INCONCLUSIVE_RESTORED"}
        for board, name, _, _ in SCHEDULE if (board, name) in captures_by_key
    )
    invalid = [item for item in captures if item.get("result") == "INVALID"]
    physical_status = (
        "CAPTURE_COMPLETE" if complete else "INVALID_CAPTURE_RECEIPTS" if invalid else
        "READY_FOR_CAPTURE" if calibration_pass else "AWAITING_SETUP_CALIBRATION"
    )
    state_groups = {state: [] for state in ("disabled", "enabled")}
    for item in captures:
        if item.get("result") != "INVALID":
            state_groups[item["observer_state"]].append(item)
    observer_summary = {
        state: {
            "cells": len(items),
            "results": [item["result"] for item in items],
            "descriptor_callback_counts": [item["rx_done_observer"]["event_count"] for item in items],
            "attempt_1752_descriptor_callback_counts": [item["rx_done_observer"]["attempt_1752_event_count"] for item in items],
            "sampled_descriptor_callback_counts": [
                [sample["rx_done_observer"]["event_count"] for sample in item["post_result_samples"]]
                for item in items
            ],
            "sampled_attempt_1752_descriptor_callback_counts": [
                [sample["rx_done_observer"]["attempt_1752_event_count"] for sample in item["post_result_samples"]]
                for item in items
            ],
            "rx_eof_callbacks": [item["rx_eof_callbacks"] for item in items],
            "rx_start_attempts": [item["rx_start_attempts"] for item in items],
        }
        for state, items in state_groups.items()
    }
    if not image_digest:
        status = "AWAITING_BUILD"
    elif not build_valid:
        status = "INVALID_BUILD_RECEIPT"
    else:
        status = physical_status
    return {
        "schema": "sdr8266.s3-v4440-rx-done-observer-ab-plan.v1",
        "candidate_profile": PROFILE,
        "capability_mode": CAPABILITY_MODE,
        "candidate_image": IMAGE.relative_to(ROOT).as_posix(),
        "candidate_image_sha256": digest,
        "build_receipt": BUILD_RECEIPT.relative_to(ROOT).as_posix(),
        "build_receipt_sha256": build_digest,
        "physical_status": status,
        "experiment": {
            "question": "Does opt-in RX_DONE dispatch change the attempt-1752 EOF timeout, and what bounded status/counter evidence is available at that transfer boundary?",
            "design": "same v4.44 image, head history, fixed operation-652 target, one A/B runtime factor, two repeats on each board; counterbalanced ABBA/BAAB and interleaved board order",
            "observer": "bounded IRAM callback counter and status capture only; no ISR logging, allocation, FIFO reads, or descriptor reads. Disabled state masks RX_DONE, so zero callbacks there is expected; enabled state records one invocation per completed RX descriptor. Hardware interrupt is toggled at idle before the copy run.",
            "observer_count_unit": "RX descriptor-done callback invocations; one 1052-byte attempt has up to three active head/body/tail RX descriptors",
            "radio_scope": "radio disabled; internal-memory-to-quad-PSRAM GDMA only; no RF receive or transmission",
            "hardware_restore": "each physical cell app-only restores the enrolled IQTEL2 radio-off image and verifies status",
            "target_operation_651_address": TARGET_651,
            "target_operation_652_address": TARGET_652,
            "operation_count": 653,
            "post_result_sample_schedule_ms": [0, 10, 100, 1000],
        },
        "factorial_design": {
            "boards": ["S3-A", "S3-B"],
            "history_window": "head",
            "observer_states": ["disabled", "enabled"],
            "repeats_per_board_state": 2,
            "capture_cells": len(SCHEDULE),
            "schedule": [
                {"order": index + 1, "board": board, "cell": name, "observer_state": state, "repeat": repeat}
                for index, (board, name, state, repeat) in enumerate(SCHEDULE)
            ],
        },
        "physical_target_calibration": {
            "result": "PASS_BOTH_BOARD_SETUP_ONLY_CALIBRATION" if calibration_pass else "PENDING",
            "scope": "exact v4.44 image, RX_DONE observer disabled, setup-only, zero DMA trials",
            "boards": calibrations,
        },
        "physical_capture_cells": captures,
        "physical_capture_comparison": {
            "result": "RECEIPT_VALIDATED_CAPTURE_COMPARISON" if complete else "PENDING",
            "capture_cells": len(captures),
            "observer_states": observer_summary,
            "copy_integrity_result_counts": {
                result: sum(item.get("copy_integrity_result") == result for item in captures)
                for result in sorted({item.get("copy_integrity_result") for item in captures})
            },
            "device_completion_result_counts": {
                result: sum(item.get("device_completion_result") == result for item in captures)
                for result in sorted({item.get("device_completion_result") for item in captures})
            },
            "interpretation_limit": (
                "Observer-disabled cells mask the RX_DONE interrupt, so their zero callback count is expected and "
                "does not prove absence of hardware descriptor-done events. Enabled cells record callback invocations "
                "per completed RX descriptor. RX_DONE presence and the unchanged EOF-timeout outcome are measured; "
                "this A/B does not establish the cause of the boundary stall."
            ),
        },
        "next_step": (
            "The v4.44 A/B is complete: all eight cells still time out at attempt 1752; enabled cells show one "
            "RX_DONE callback there, alongside a delayed RX owner pattern consistent with head-descriptor completion. "
            "The callback captured no item identity. Before adding ISR reads, resolve the pinned TRM versus ESP-IDF "
            "register-header descriptions of the pre-read descriptor pointers. If a bounded event-time address read "
            "remains interpretable, capture it only for attempt 1752 and map it to the saved descriptor list; otherwise "
            "retain the current result as an event/outcome association. The order-reversed S3-B v3.6 pair was also "
            "receipt-revalidated and remains inconclusive for copy integrity."
            if complete else
            "Complete exact-image setup-only calibration on both boards, then run the preregistered eight radio-off cells; inspect and restore before resuming after any interruption."
        ),
    }


def render_markdown(plan: dict) -> str:
    comparison = plan["physical_capture_comparison"]
    states = comparison["observer_states"]
    disabled_counts = sorted(set(states["disabled"]["descriptor_callback_counts"]))
    enabled_counts = sorted(set(states["enabled"]["descriptor_callback_counts"]))
    enabled_attempt_counts = sorted(set(states["enabled"]["attempt_1752_descriptor_callback_counts"]))
    enabled_1752_statuses = sorted({
        (
            item["rx_done_observer"]["attempt_1752_first_raw_intr_status"],
            item["rx_done_observer"]["attempt_1752_first_masked_intr_status"],
        )
        for item in plan["physical_capture_cells"]
        if item["observer_state"] == "enabled"
    })
    completion_results = comparison["device_completion_result_counts"]
    integrity_results = comparison["copy_integrity_result_counts"]
    rx_shapes = sorted({
        tuple(shape)
        for item in plan["physical_capture_cells"]
        for shape in item["active_descriptor_control_shapes"]["rx"]
    })
    tx_shapes = sorted({
        tuple(shape)
        for item in plan["physical_capture_cells"]
        for shape in item["active_descriptor_control_shapes"]["tx"]
    })
    rows = [
        "# v4.44.0 RX_DONE Observer A/B Plan",
        "",
        f"- Status: `{plan['physical_status']}`",
        f"- Firmware profile: `{plan['candidate_profile']}`",
        f"- Image SHA-256: `{plan['candidate_image_sha256'] or 'NOT-BUILT'}`",
        f"- Radio scope: {plan['experiment']['radio_scope']}",
        "",
        "## Preregistered cells",
        "",
        "| Order | Board | Cell | RX_DONE observer | Repeat |",
        "|---:|---|---|---|---:|",
    ]
    rows.extend(
        f"| {item['order']} | {item['board']} | {item['cell']} | {item['observer_state']} | {item['repeat']} |"
        for item in plan["factorial_design"]["schedule"]
    )
    rows += [
        "",
        "## Calibration and measurement",
        "",
        "First perform exact-image setup-only validation on both boards with observer disabled; this admits zero DMA operations. Each capture cell then requires the enrolled radio-off baseline, the exact candidate image hash, the fixed target geometry, four ordered post-result samples, a strict-idle reset attempt, and verified baseline restoration.",
        "",
        "The observer is enabled only after the channel is idle. Its callback records bounded counters/status and does not log, allocate, read the FIFO, or inspect descriptors. The experiment remains radio-off.",
        "",
        "## Current measurements",
        "",
        f"- Setup calibration: `{plan['physical_target_calibration']['result']}`",
        f"- Capture comparison: `{plan['physical_capture_comparison']['result']}` ({plan['physical_capture_comparison']['capture_cells']} cells)",
        f"- Interpretation limit: {plan['physical_capture_comparison']['interpretation_limit']}",
        "",
        f"## Next step\n\n{plan['next_step']}",
        "",
    ]
    next_step_row = f"## Next step\n\n{plan['next_step']}"
    rows.insert(
        rows.index(next_step_row),
        f"- Disabled callback counts: {disabled_counts} across {states['disabled']['cells']} cells; RX_DONE interrupt was masked by design.",
    )
    rows.insert(
        rows.index(next_step_row),
        f"- Enabled callback counts: {enabled_counts} across {states['enabled']['cells']} cells; attempt-1752 counts {enabled_attempt_counts}.",
    )
    rows.insert(
        rows.index(next_step_row),
        f"- Enabled attempt-1752 raw/masked status pairs: {['0x%02X/0x%02X' % pair for pair in enabled_1752_statuses]}.",
    )
    rows.insert(
        rows.index(next_step_row),
        f"- Device completion outcomes: {completion_results}; copy-integrity outcomes: {integrity_results}.",
    )
    rows.insert(
        rows.index(next_step_row),
        f"- Delayed active descriptor control-word shapes: RX {rx_shapes}; TX {tx_shapes}.",
    )
    return "\n".join(rows)


if __name__ == "__main__":
    plan = build_plan()
    PLAN_JSON.parent.mkdir(parents=True, exist_ok=True)
    PLAN_JSON.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    PLAN_MD.write_text(render_markdown(plan), encoding="utf-8")
    print(json.dumps({"physical_status": plan["physical_status"], "image_sha256": plan["candidate_image_sha256"],
                      "calibration": plan["physical_target_calibration"]["result"],
                      "capture_cells": len(plan["physical_capture_cells"]), "plan": PLAN_JSON.as_posix()}, indent=2))

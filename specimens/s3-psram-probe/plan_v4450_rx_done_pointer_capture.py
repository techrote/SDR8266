#!/usr/bin/env python3
"""Create or refresh the preregistered v4.45.0 RX_DONE pointer-capture crossover."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import run_op651_prefix_crossover as runner
import plan_v4430_gdma_interrupt_status as previous


ROOT = Path(__file__).resolve().parents[2]
IMAGE = ROOT / "specimens/s3-psram-probe/artifacts/s3-psram-spool-copybench-4.45.0-rx-done-pointer-capture-ab-1752-v3.20-control.bin"
BUILD_RECEIPT = ROOT / "specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.45.0-rx-done-pointer-capture-ab-1752-v3.20-control.json"
PLAN_JSON = ROOT / "evidence/offline/s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-ab-plan.json"
PLAN_MD = PLAN_JSON.with_suffix(".md")
RESTORE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
CAPTURE_ROOT_PREFIX = "s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-attempt01"
SETUP_ROOT_PREFIX = "s3-psram-copybench-20261204-v4450-rx-done-pointer-capture-setup-only-attempt02"
PROFILE = runner.RUNTIME_HISTORY_WINDOW_STATE_REGISTERS_1752_POST_RESULT_RX_DONE_POINTER_CAPTURE_AB_PROFILE
CAPABILITY_MODE = (
    "copybench-gdma-freeze-frame-rx-null-extmem-phasecycle-gap32-source1-rotate8-origin24-"
    "boundary-dual-reset-extended-epoch-op651-runtime-history-window-"
    "rx-done-pointer-capture-ab-1752-v3.20-control"
)
TARGET_651 = previous.TARGET_651
TARGET_652 = previous.TARGET_652
SCHEDULE = (
    ("S3-A", "head-pointer-disabled-r1", "disabled", 1),
    ("S3-B", "head-pointer-enabled-r1", "enabled", 1),
    ("S3-A", "head-pointer-enabled-r1", "enabled", 1),
    ("S3-B", "head-pointer-disabled-r1", "disabled", 1),
    ("S3-A", "head-pointer-enabled-r2", "enabled", 2),
    ("S3-B", "head-pointer-disabled-r2", "disabled", 2),
    ("S3-A", "head-pointer-disabled-r2", "disabled", 2),
    ("S3-B", "head-pointer-enabled-r2", "enabled", 2),
)


def sha256(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper() if path.is_file() else None


def cell_root(kind: str, board: str, name: str) -> Path:
    prefix = SETUP_ROOT_PREFIX if kind == "setup" else CAPTURE_ROOT_PREFIX
    return ROOT / "evidence/physical/auxiliary" / f"{prefix}-{board}" / name


def load_setup_calibration(board: str, digest: str) -> dict | None:
    name = "head-pointer-disabled-r1"
    root = cell_root("setup", board, name)
    summary_path = root / "session-summary.json"
    prefix_path = root / "fixed-target-prefix-run.json"
    if not summary_path.is_file():
        return None
    summary = json.loads(summary_path.read_text(encoding="utf-8-sig"))
    if (summary.get("candidate_image_sha256", "").upper() != digest or
            summary.get("candidate_profile") != PROFILE or
            summary.get("result") != "SETUP_ONLY_RESTORED" or
            summary.get("rx_done_observer_state") != "enabled" or
            summary.get("pointer_capture_state") != "disabled" or
            summary.get("setup_only_result") != "SETUP_ONLY_LAYOUT_VALIDATED" or
            summary.get("candidate_flash_result") != "PASS" or
            summary.get("restore_result") != "PASS" or
            summary.get("restore_radio_off_verified") is not True or
            not prefix_path.is_file()):
        return {"board": board, "result": "INVALID", "summary": summary_path.as_posix()}
    prefix = json.loads(prefix_path.read_text(encoding="utf-8-sig"))
    if (prefix.get("profile") != PROFILE or prefix.get("image_sha256", "").upper() != digest or
            prefix.get("configuration", {}).get("rx_done_observer") != "enabled" or
            prefix.get("configuration", {}).get("rx_done_pointer_capture") != "disabled" or
            prefix.get("operation_651_rx_done_observer_ack") is None or
            prefix.get("operation_651_rx_done_pointer_capture_ack") is None or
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


def validate_pointer_capture(board: str, name: str, requested_state: str, digest: str) -> dict | None:
    root = cell_root("capture", board, name)
    summary_path = root / "session-summary.json"
    prefix_path = root / "fixed-target-prefix-run.json"
    if not summary_path.is_file():
        return None
    summary = json.loads(summary_path.read_text(encoding="utf-8-sig"))
    if (summary.get("candidate_image_sha256", "").upper() != digest or
            summary.get("candidate_profile") != PROFILE or
            summary.get("pointer_capture_state") != requested_state or
            summary.get("rx_done_observer_state") != "enabled" or
            summary.get("candidate_flash_result") != "PASS" or
            summary.get("result") not in {"PASS_PREFIX_RESTORED", "INCONCLUSIVE_RESTORED"} or
            summary.get("restore_result") != "PASS" or
            summary.get("restore_image_sha256", "").upper() != RESTORE_SHA256 or
            summary.get("restore_radio_off_verified") is not True or not prefix_path.is_file()):
        return {"board": board, "cell": name, "pointer_capture_state": requested_state, "result": "INVALID"}
    prefix = json.loads(prefix_path.read_text(encoding="utf-8-sig"))
    if (prefix.get("profile") != PROFILE or prefix.get("image_sha256", "").upper() != digest or
            prefix.get("configuration", {}).get("rx_done_observer") != "enabled" or
            prefix.get("configuration", {}).get("rx_done_pointer_capture") != requested_state or
            prefix.get("operation_651_rx_done_observer_ack") is None or
            prefix.get("operation_651_rx_done_pointer_capture_ack") is None or
            prefix.get("setup_only_requested") is not False or
            not isinstance(prefix.get("post_result_strict_idle_reset"), dict) or
            prefix.get("post_result_strict_idle_reset", {}).get("api_result") != 259 or
            prefix.get("post_result_strict_idle_reset", {}).get("reset_api_issued") is not False or
            prefix.get("post_result_strict_idle_reset", {}).get("radio_initialized") is not False or
            prefix.get("post_reset_gdma_snapshot") is None):
        return {"board": board, "cell": name, "pointer_capture_state": requested_state, "result": "INVALID"}
    samples = prefix.get("post_result_gdma_snapshots")
    if not isinstance(samples, list) or len(samples) != 4:
        return {"board": board, "cell": name, "pointer_capture_state": requested_state, "result": "INVALID"}
    snapshots = []
    pointer_snapshots = []
    sampled = []
    for index, item in enumerate(samples):
        runner.validate_post_result_gdma_snapshot(
            item,
            index,
            require_descriptors=True,
            require_interrupt_status=True,
            require_rx_done_observer=True,
            rx_done_observer_enabled=True,
            require_rx_done_pointer_capture=True,
            rx_done_pointer_capture_enabled=requested_state == "enabled",
        )
        observer_snapshot = item["gdma_snapshot"]["rx_done_observer"]
        pointer_snapshot = item["gdma_snapshot"]["rx_done_pointer_capture"]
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
        pointer_snapshots.append(pointer_snapshot)
        sampled.append({
            "sample_index": item["sample_index"],
            "requested_elapsed_ms": item["requested_elapsed_ms"],
            "actual_elapsed_us": item["actual_elapsed_us"],
            "rx_done_observer": observer_snapshot,
            "rx_done_pointer_capture": pointer_snapshot,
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
    for prior, current in zip(pointer_snapshots, pointer_snapshots[1:]):
        for attempt_name in ("attempt1", "attempt1752"):
            if current[attempt_name]["record_count"] < prior[attempt_name]["record_count"]:
                raise ValueError(f"{board}/{name} {attempt_name} pointer records moved backwards")
    return {
        "board": board,
        "cell": name,
        "pointer_capture_state": requested_state,
        "repeat": int(name.rsplit("r", 1)[1]),
        "result": summary["result"],
        "copy_integrity_result": prefix.get("copy_integrity_result"),
        "device_completion_result": prefix.get("device_completion_result"),
        "rx_done_observer": snapshots[-1],
        "rx_done_pointer_capture": pointer_snapshots[-1],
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
        "strict_idle_reset": prefix["post_result_strict_idle_reset"],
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
        build_receipt.get("op651_runtime_history_window_state_registers_1752_post_result_rx_done_observer_ab_compile_definition_verified") is True and
        build_receipt.get("op651_runtime_history_window_state_registers_1752_post_result_rx_done_pointer_capture_ab_control_instrumentation") is True and
        build_receipt.get("op651_runtime_history_window_state_registers_1752_post_result_rx_done_pointer_capture_ab_compile_definition_verified") is True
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
            capture = validate_pointer_capture(board, name, state, digest)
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
            state_groups[item["pointer_capture_state"]].append(item)
    pointer_capture_summary = {
        state: {
            "cells": len(items),
            "results": [item["result"] for item in items],
            "attempt1_pointer_record_counts": [
                item["rx_done_pointer_capture"]["attempt1"]["record_count"] for item in items
            ],
            "attempt1752_pointer_record_counts": [
                item["rx_done_pointer_capture"]["attempt1752"]["record_count"] for item in items
            ],
            "attempt1_records": [
                item["rx_done_pointer_capture"]["attempt1"]["records"] for item in items
            ],
            "attempt1752_records": [
                item["rx_done_pointer_capture"]["attempt1752"]["records"] for item in items
            ],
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
        "schema": "sdr8266.s3-v4450-rx-done-pointer-capture-ab-plan.v1",
        "candidate_profile": PROFILE,
        "capability_mode": CAPABILITY_MODE,
        "candidate_image": IMAGE.relative_to(ROOT).as_posix(),
        "candidate_image_sha256": digest,
        "build_receipt": BUILD_RECEIPT.relative_to(ROOT).as_posix(),
        "build_receipt_sha256": build_digest,
        "physical_status": status,
        "experiment": {
            "question": "At RX_DONE callback time, what raw IN_STATE, IN_SUC_EOF_DES_ADDR, IN_DSCR, IN_DSCR_BF0 and IN_DSCR_BF1 values accompany the known successful attempt 1 and stalled attempt 1752, and does bounded register sampling alter the outcome?",
            "design": "same v4.45 image, head history, fixed operation-652 target, RX_DONE observer enabled in both arms, only pointer-register sampling toggled, two repeats per board; counterbalanced and interleaved board order",
            "observer": "The existing bounded RX_DONE observer remains enabled in both arms. The pointer sampler is idle-configured and disabled by default. When enabled it samples raw register words on callbacks tagged to attempts 1 and 1752 and stores at most three records per attempt. It performs no logging, allocation, buffer clearing or memory-copy helper calls in the ISR.",
            "observer_count_unit": "RX descriptor-done callback invocations; one 1052-byte attempt has up to three active head/body/tail RX descriptors",
            "pointer_sample_scope": "raw event-time register words and event RX EOF descriptor address; firmware and host assign no pointer ownership meaning",
            "pointer_a_b_factor": "pointer_register_reads disabled/enabled while RX_DONE callback observer remains enabled in both arms",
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
            "pointer_capture_states": ["disabled", "enabled"],
            "repeats_per_board_state": 2,
            "capture_cells": len(SCHEDULE),
            "schedule": [
                {"order": index + 1, "board": board, "cell": name, "pointer_capture_state": state, "repeat": repeat}
                for index, (board, name, state, repeat) in enumerate(SCHEDULE)
            ],
        },
        "physical_target_calibration": {
            "result": "PASS_BOTH_BOARD_SETUP_ONLY_CALIBRATION" if calibration_pass else "PENDING",
            "scope": "exact v4.45 image, RX_DONE observer enabled and pointer sampling disabled, setup-only, zero DMA trials",
            "boards": calibrations,
        },
        "physical_capture_cells": captures,
        "physical_capture_comparison": {
            "result": "RECEIPT_VALIDATED_CAPTURE_COMPARISON" if complete else "PENDING",
            "capture_cells": len(captures),
            "pointer_capture_states": pointer_capture_summary,
            "copy_integrity_result_counts": {
                result: sum(item.get("copy_integrity_result") == result for item in captures)
                for result in sorted({item.get("copy_integrity_result") for item in captures})
            },
            "device_completion_result_counts": {
                result: sum(item.get("device_completion_result") == result for item in captures)
                for result in sorted({item.get("device_completion_result") for item in captures})
            },
            "interpretation_limit": (
                "At the attempt-1 successful EOF callback, event EOF, IN_SUC_EOF_DES_ADDR, IN_STATE low 18 bits, and "
                "BF0 agree on one descriptor address; IN_DSCR is zero and BF1 contains the preceding address. This "
                "terminal-event pattern is consistent with the TRM's special final-descriptor description and does not "
                "match a literal reading of the pinned ESP-IDF comments. At attempt 1752, the callback has no event EOF "
                "address while IN_SUC_EOF_DES_ADDR matches the preceding last-success record and BF0/BF1 match entries "
                "in the active RX list. These observations do not establish general intermediate-state semantics, "
                "descriptor ownership, or the timeout cause. RX remains disabled; only internal-memory-to-PSRAM GDMA runs."
            ),
        },
        "next_step": (
            "The v4.45 report has compared the eight cells and shows no callback-count or timeout-outcome change. Follow "
            "with a minimal one-descriptor and controlled multi-descriptor GDMA specimen that captures the same raw "
            "registers at known non-final and final EOF events. Use it to test whether the attempt-1 terminal-event "
            "pattern generalizes beyond the special final-descriptor case; preserve the attempt-1752 timeout association "
            "as separate evidence and do not infer its cause."
            if complete else
            "Complete exact-image setup-only calibration on both boards, then run the preregistered eight radio-off pointer-sampling cells; inspect and restore before resuming after any interruption."
        ),
    }


def render_markdown(plan: dict) -> str:
    comparison = plan["physical_capture_comparison"]
    states = comparison["pointer_capture_states"]
    disabled_attempt1_counts = sorted(set(states["disabled"]["attempt1_pointer_record_counts"]))
    disabled_attempt1752_counts = sorted(set(states["disabled"]["attempt1752_pointer_record_counts"]))
    enabled_attempt1_counts = sorted(set(states["enabled"]["attempt1_pointer_record_counts"]))
    enabled_attempt1752_counts = sorted(set(states["enabled"]["attempt1752_pointer_record_counts"]))
    observer_callback_counts = sorted({
        count
        for state in ("disabled", "enabled")
        for count in states[state]["descriptor_callback_counts"]
    })
    enabled_register_words = sorted({
        (record[field], field)
        for item in plan["physical_capture_cells"]
        if item["pointer_capture_state"] == "enabled"
        for attempt_name in ("attempt1", "attempt1752")
        for record in item["rx_done_pointer_capture"][attempt_name]["records"]
        for field in (
            "in_state_raw", "in_suc_eof_desc_addr_raw", "in_dscr_raw",
            "in_dscr_bf0_raw", "in_dscr_bf1_raw",
        )
    })
    rx_done_1752_statuses = sorted({
        (
            item["rx_done_observer"]["attempt_1752_first_raw_intr_status"],
            item["rx_done_observer"]["attempt_1752_first_masked_intr_status"],
        )
        for item in plan["physical_capture_cells"]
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
        "# v4.45.0 RX_DONE Pointer-Capture A/B Plan",
        "",
        f"- Status: `{plan['physical_status']}`",
        f"- Firmware profile: `{plan['candidate_profile']}`",
        f"- Image SHA-256: `{plan['candidate_image_sha256'] or 'NOT-BUILT'}`",
        f"- Radio scope: {plan['experiment']['radio_scope']}",
        "",
        "## Preregistered cells",
        "",
        "| Order | Board | Cell | Pointer capture | Repeat |",
        "|---:|---|---|---|---:|",
    ]
    rows.extend(
        f"| {item['order']} | {item['board']} | {item['cell']} | {item['pointer_capture_state']} | {item['repeat']} |"
        for item in plan["factorial_design"]["schedule"]
    )
    rows += [
        "",
        "## Calibration and measurement",
        "",
        "First validate the exact image on both boards with setup-only admission, RX_DONE observer enabled, pointer sampling disabled and zero DMA operations. Each capture cell then requires the enrolled radio-off baseline, exact candidate image, fixed target geometry, four ordered post-result samples, strict-idle reset attempt and verified baseline restoration.",
        "",
        "Keep RX_DONE observation enabled in every cell. The A/B factor only toggles bounded raw register sampling inside that callback. Sampling is limited to attempts 1 and 1752 and at most three records per attempt. The experiment performs no RF operation.",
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
        f"- Observer callback counts with pointer sampling disabled or enabled: {observer_callback_counts}; RX_DONE remains enabled in both arms.",
    )
    rows.insert(
        rows.index(next_step_row),
        f"- Pointer records per cell, disabled arm: attempt 1 {disabled_attempt1_counts}, attempt 1752 {disabled_attempt1752_counts}; enabled arm: attempt 1 {enabled_attempt1_counts}, attempt 1752 {enabled_attempt1752_counts}.",
    )
    rows.insert(
        rows.index(next_step_row),
        f"- RX_DONE attempt-1752 raw/masked status pairs: {['0x%02X/0x%02X' % pair for pair in rx_done_1752_statuses]}.",
    )
    rows.insert(
        rows.index(next_step_row),
        f"- Distinct captured raw pointer register words: {enabled_register_words}.",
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

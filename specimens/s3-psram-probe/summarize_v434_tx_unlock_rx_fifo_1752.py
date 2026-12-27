#!/usr/bin/env python3
"""Join and validate the v4.34 two-board post-unlock FIFO experiment."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v434_tx_unlock_rx_fifo_1752 as plan  # noqa: E402
import summarize_v433_tx_start_rx_fifo_1752 as v433  # noqa: E402


PROFILE = plan.PROFILE
IMAGE_NAME = (
    "s3-psram-spool-copybench-4.34.0-op651-runtime-history-window-"
    "tx-unlock-rx-fifo-1752-capture-v3.12-control.bin"
)
BUILD_NAME = (
    "copybench-build-receipt-4.34.0-op651-runtime-history-window-"
    "tx-unlock-rx-fifo-1752-capture-v3.12-control.json"
)
IMAGE_SHA256 = "40AE75D5E37B25A88F1FAE97C9B553822FF2294C7547DF12AD5E1A59FB2AFFF4"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
BASELINE_CRC32 = "76505282"
PREFIX_CRC32 = "76C6B656"
TARGET_OLD = "0x3c0de4fc"
TARGET_NEW = "0x3c0ee4fc"
RUN_ROOTS = {
    "S3-A": "s3-psram-copybench-20261203-v434-runtime-history-tx-unlock-rx-fifo-1752-rebased-target-S3-A",
    "S3-B": "s3-psram-copybench-20261203-v434-runtime-history-tx-unlock-rx-fifo-1752-rebased-target-S3-B",
}
CALIBRATION_ROOTS = {
    "S3-A": "s3-psram-copybench-20261203-v434-runtime-history-tx-unlock-rx-fifo-1752-S3-A",
    "S3-B": "s3-psram-copybench-20261203-v434-runtime-history-tx-unlock-rx-fifo-1752-S3-B",
}
SCHEDULES = {
    "S3-A": ["head-r1", "early-r1", "late-r1", "late-r2", "early-r2", "head-r2"],
    "S3-B": ["late-r1", "early-r1", "head-r1", "head-r2", "early-r2", "late-r2"],
}
CELL_MODE = {
    "head-r1": ("head", 1), "early-r1": ("early", 1), "late-r1": ("late", 1),
    "head-r2": ("head", 2), "early-r2": ("early", 2), "late-r2": ("late", 2),
}
SAMPLE_NAMES = {
    2: "tx_start_rx_fifo_snapshot_1752",
    3: "tx_unlock_rx_fifo_snapshot_1752",
    4: "post_start_snapshot_1752",
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def decode_fifo(snapshot: dict) -> dict:
    return v433.decode_rx_l1_fifo_status(snapshot["rx_fifo_status"])


def get_gdma_snapshot(run: dict, label: str) -> dict:
    device_error = run.get("device_error") or {}
    snapshot = device_error.get("gdma_snapshot")
    if not isinstance(snapshot, dict):
        trials = run.get("trials") or []
        snapshot = trials[-1].get("gdma_snapshot") if trials else None
    require(isinstance(snapshot, dict), f"{label}: no GDMA snapshot on completion or timeout")
    return snapshot


def validate_sample(snapshot: dict, stage: int, label: str) -> dict:
    require(isinstance(snapshot, dict) and snapshot.get("valid") is True,
            f"{label}: stage-{stage} snapshot missing or invalid")
    require(snapshot.get("current_start_attempt") == 1752 and
            snapshot.get("completed_start_attempts_before") == 1751,
            f"{label}: sample is not indexed to start attempt 1752 after 1751 completions")
    require(snapshot.get("sample_stage") == stage,
            f"{label}: expected stage {stage}, got {snapshot.get('sample_stage')!r}")
    require(snapshot.get("rx_start_result") == 0 and snapshot.get("tx_start_result") == 0,
            f"{label}: RX or TX GDMA start failed")
    value = snapshot.get("rx_fifo_status")
    require(type(value) is int and 0 <= value <= 0xFFFFFFFF,
            f"{label}: invalid RX FIFO register value")
    decoded = decode_fifo(snapshot)
    require(decoded.get("byte_count") in (20, 24) and type(decoded.get("full")) is bool,
            f"{label}: unexpected decoded L1 FIFO state {decoded!r}")
    return {**snapshot, "rx_l1_fifo": decoded}


def validate_calibration_attempt(board_id: str) -> dict:
    root = ROOT / "evidence" / "physical" / "auxiliary" / CALIBRATION_ROOTS[board_id] / "head-r1"
    run = read_json(root / "fixed-target-prefix-run.json")
    candidate = read_json(root / "candidate-flash.json")
    restore = read_json(root / "restore-baseline.json")
    require(run.get("result") == "FAIL" and not run.get("trials"),
            f"{board_id}: expected the target-mismatch attempt to stop before any DMA trial")
    require(TARGET_OLD in " ".join(run.get("errors") or []) and TARGET_NEW in " ".join(run.get("errors") or []),
            f"{board_id}: target recalibration reason not present in guarded failure")
    require(run.get("setup", {}).get("mapped_trial_1_destination_base_address") == "0x3c041c24",
            f"{board_id}: setup-only mapped base differs from the paired recalibration")
    require(candidate.get("result") == "PASS" and candidate.get("image_sha256", "").upper() == IMAGE_SHA256,
            f"{board_id}: setup-only candidate image did not match the v4.34 artifact")
    require(restore.get("result") == "PASS" and restore.get("image_sha256", "").upper() == BASELINE_SHA256 and
            restore.get("post_flash_status_verified") is True,
            f"{board_id}: setup-only attempt did not restore and verify the radio-off baseline")
    return {
        "board_id": board_id,
        "result": "STOPPED_BEFORE_DMA",
        "mapped_base_address": run["setup"]["mapped_trial_1_destination_base_address"],
        "previous_target": TARGET_OLD,
        "observed_target": TARGET_NEW,
        "trials": 0,
        "candidate_flash": candidate["result"],
        "restore": restore["result"],
        "restore_radio_off_verified": True,
        "receipts": {
            "run": str(root / "fixed-target-prefix-run.json"),
            "candidate_flash": str(root / "candidate-flash.json"),
            "restore": str(root / "restore-baseline.json"),
        },
    }


def load_cell(board_id: str, cell_name: str) -> dict:
    mode, repeat = CELL_MODE[cell_name]
    root = ROOT / "evidence" / "physical" / "auxiliary" / RUN_ROOTS[board_id] / cell_name
    run_path = root / "fixed-target-prefix-run.json"
    run = read_json(run_path)
    preflight = read_json(root / "pre-flash-baseline-check.json")
    candidate = read_json(root / "candidate-flash.json")
    restore = read_json(root / "restore-baseline.json")
    label = f"{board_id}/{cell_name}"

    require(run.get("schema") == "s3-psram-op651-runtime-history-tx-unlock-rx-fifo-1752/2",
            f"{label}: wrong v4.34 target-rebased receipt schema")
    require(run.get("board_id") == board_id and run.get("port") == ("COM16" if board_id == "S3-A" else "COM27"),
            f"{label}: enrolled board/port mismatch")
    require(run.get("profile") == PROFILE and run.get("image_sha256", "").upper() == IMAGE_SHA256,
            f"{label}: candidate identity mismatch")
    require(run.get("firmware_info", {}).get("radio_initialized") is False and
            run.get("radio_scope", "").startswith("radio disabled"),
            f"{label}: candidate radio-off scope is not verified")
    require(run.get("configuration", {}).get("fixed_operation_652_address", "").lower() == TARGET_NEW,
            f"{label}: target does not match the recalibrated v4.34 address")
    require(preflight.get("result") == "PASS_PREFLIGHT" and
            preflight.get("pre_flash_capability_mode") == "baseline",
            f"{label}: radio-off baseline preflight failed")
    require(candidate.get("result") == "PASS" and candidate.get("image_sha256", "").upper() == IMAGE_SHA256,
            f"{label}: candidate flash did not pass image verification")
    require(restore.get("result") == "PASS" and restore.get("image_sha256", "").upper() == BASELINE_SHA256 and
            restore.get("post_flash_status_verified") is True,
            f"{label}: baseline restore or radio-off verification failed")

    layout = run.get("operation_651_layout") or {}
    require(layout.get("mapped_base_address") == "0x3c041c24" and
            layout.get("operation_651_address") == "0x3c0ee0c0" and
            layout.get("operation_652_address") == TARGET_NEW and
            layout.get("operation_651_rx_split") == [0, 1024, 28] and
            layout.get("operation_652_rx_split") == [4, 1024, 24] and
            layout.get("gap_before_operation_652_bytes") == 32,
            f"{label}: live pre-DMA layout differs from the registered target and geometry")

    gdma = get_gdma_snapshot(run, label)
    samples = {
        str(stage): validate_sample(gdma.get(name), stage, label)
        for stage, name in SAMPLE_NAMES.items()
    }
    trials = run.get("trials") or []
    require(trials and trials[0].get("trial") == 0 and trials[0].get("actual_crc32") == BASELINE_CRC32 and
            trials[0].get("guards_ok") is True,
            f"{label}: deterministic baseline trial did not pass its CRC/canaries")
    mapped = trials[1] if len(trials) > 1 else None

    if mode in ("early", "late"):
        require(run.get("result") == "PASS_PREFIX" and mapped is not None and
                mapped.get("operations") == 653 and mapped.get("actual_crc32") == PREFIX_CRC32 and
                mapped.get("data_errors") == 0 and mapped.get("guards_ok") is True and
                mapped.get("prefix_canary_errors") == 0 and mapped.get("trailing_canary_errors") == 0,
                f"{label}: early/late mapped prefix integrity did not pass")
        disposition = "PASS_PREFIX"
    else:
        require(run.get("result") == "INCONCLUSIVE" and mapped is None and
                run.get("device_completion_result") == "DMA_COMPLETION_TIMEOUT_IN_PREFIX" and
                run.get("copy_integrity_result") == "INCONCLUSIVE",
                f"{label}: head-history result is not the expected bounded timeout")
        error = run.get("device_error") or {}
        require(error.get("operation_index") == 652 and error.get("application_callbacks") == 1751,
                f"{label}: head timeout location/progress differs from the registered endpoint")
        disposition = "INCONCLUSIVE"

    return {
        "board_id": board_id,
        "port": run["port"],
        "cell": cell_name,
        "history_order": mode,
        "repeat": repeat,
        "mapped_base_address": layout["mapped_base_address"],
        "operation_651_address": layout["operation_651_address"],
        "operation_651_rx_split": layout["operation_651_rx_split"],
        "operation_652_address": layout["operation_652_address"],
        "operation_652_rx_split": layout["operation_652_rx_split"],
        "gap_before_operation_652_bytes": layout["gap_before_operation_652_bytes"],
        "baseline_crc32": trials[0]["actual_crc32"],
        "device_completion_result": run.get("device_completion_result"),
        "copy_integrity_result": run.get("copy_integrity_result"),
        "disposition": disposition,
        "mapped_trial": mapped,
        "timeout": run.get("device_error") if mapped is None else None,
        "fifo_samples": samples,
        "preflight": preflight["result"],
        "candidate_flash": candidate["result"],
        "restore": restore["result"],
        "restore_radio_off_verified": True,
        "run_receipt": str(run_path),
        "preflight_receipt": str(root / "pre-flash-baseline-check.json"),
        "candidate_receipt": str(root / "candidate-flash.json"),
        "restore_receipt": str(root / "restore-baseline.json"),
        "uart_transcript": run.get("uart_transcript"),
    }


def build_summary() -> dict:
    image = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / IMAGE_NAME
    build_path = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / BUILD_NAME
    baseline = ROOT / "specimens" / "s3-rabbit-hole" / "artifacts" / "esp-sdr-iqtel2-quad-psram-0.1.0.bin"
    build = read_json(build_path)
    image_sha = sha256(image)
    require(image_sha == IMAGE_SHA256 and build.get("sha256", "").upper() == image_sha and
            build.get("profile") == PROFILE and build.get("radio_initialization") == "absent" and
            build.get("op651_runtime_history_window_tx_unlock_rx_fifo_1752_control_instrumentation") is True and
            build.get("op651_runtime_history_window_tx_unlock_rx_fifo_1752_compile_definition_verified") is True,
            "v4.34 build receipt and image do not match the radio-off target-rebased experiment")
    require(sha256(baseline) == BASELINE_SHA256, "registered IQTEL2 baseline image identity changed")

    cells = [load_cell(board, name) for board, schedule in SCHEDULES.items() for name in schedule]
    require(len(cells) == 12 and len({cell["operation_652_address"] for cell in cells}) == 1,
            "the paired run is incomplete or operation 652 was not held fixed")
    require(all(cell["restore"] == "PASS" and cell["restore_radio_off_verified"] for cell in cells),
            "at least one physical cell lacks a passing radio-off restore")
    calibrations = [validate_calibration_attempt(board) for board in ("S3-A", "S3-B")]

    by_mode = {}
    for mode in ("head", "early", "late"):
        selected = [cell for cell in cells if cell["history_order"] == mode]
        by_mode[mode] = {
            "cells": len(selected),
            "dispositions": [cell["disposition"] for cell in selected],
            "mapped_crc32": [cell["mapped_trial"].get("actual_crc32") if cell["mapped_trial"] else None
                             for cell in selected],
            "stage_2_rx_l1_fifo": [cell["fifo_samples"]["2"]["rx_l1_fifo"] for cell in selected],
            "stage_3_rx_l1_fifo": [cell["fifo_samples"]["3"]["rx_l1_fifo"] for cell in selected],
            "stage_4_rx_l1_fifo": [cell["fifo_samples"]["4"]["rx_l1_fifo"] for cell in selected],
            "stage_raw_values": {
                stage: sorted({cell["fifo_samples"][stage]["rx_fifo_status"] for cell in selected})
                for stage in ("2", "3", "4")
            },
        }

    stage2 = {(cell["fifo_samples"]["2"]["rx_l1_fifo"]["byte_count"],
               cell["fifo_samples"]["2"]["rx_l1_fifo"]["full"],
               cell["fifo_samples"]["2"]["rx_l1_fifo"]["empty"]) for cell in cells}
    stage3 = {(cell["fifo_samples"]["3"]["rx_l1_fifo"]["byte_count"],
               cell["fifo_samples"]["3"]["rx_l1_fifo"]["full"],
               cell["fifo_samples"]["3"]["rx_l1_fifo"]["empty"]) for cell in cells}
    stage4_by_mode = {
        mode: {(cell["fifo_samples"]["4"]["rx_l1_fifo"]["byte_count"],
                cell["fifo_samples"]["4"]["rx_l1_fifo"]["full"],
                cell["fifo_samples"]["4"]["rx_l1_fifo"]["empty"])
               for cell in cells if cell["history_order"] == mode}
        for mode in ("head", "early", "late")
    }
    split_in_stage4 = (len(stage2) == 1 and len(stage3) == 1 and
                       stage2 == {(24, True, False)} and stage3 == {(24, True, False)} and
                       stage4_by_mode["head"] == {(20, False, False)} and
                       stage4_by_mode["early"] == {(24, True, False)} and
                       stage4_by_mode["late"] == {(24, True, False)})

    return {
        "schema": "sdr8266.s3-v434-runtime-history-tx-unlock-rx-fifo-1752-twelve-cell-summary.v2",
        "experiment": "Same-image, counterbalanced runtime-history comparison with RX FIFO reads inside TX start, immediately after TX unlock, and after both start calls return.",
        "physical_disposition": "MIXED: 8 PASS_PREFIX; 4 INCONCLUSIVE at the bounded operation-652 timeout; all 12 candidate/restore cycles PASS and radio-off restore was verified.",
        "firmware_profile": PROFILE,
        "firmware_sha256": image_sha,
        "build_receipt_sha256": sha256(build_path),
        "baseline_restore_sha256": BASELINE_SHA256,
        "baseline_crc32": BASELINE_CRC32,
        "verified_prefix_crc32": PREFIX_CRC32,
        "radio_scope": "Radio initialization absent. No RF receive or transmit; synthetic memory-to-quad-PSRAM GDMA only.",
        "boards": {
            "S3-A": {"port": "COM16", "identity": "enrolled ESP32-S3 A", "cells": 6},
            "S3-B": {"port": "COM27", "identity": "enrolled ESP32-S3 B", "cells": 6},
        },
        "target_recalibration": {
            "setup_only_attempts": calibrations,
            "v433_mapped_base": "0x3c031c24",
            "v434_mapped_base_both_boards": "0x3c041c24",
            "delta_bytes": 65536,
            "v433_operation_652_target": TARGET_OLD,
            "v434_operation_651_target": "0x3c0ee0c0",
            "v434_operation_652_target": TARGET_NEW,
            "preserved_operation_651_rx_split": [0, 1024, 28],
            "preserved_operation_652_rx_split": [4, 1024, 24],
            "preserved_gap_bytes": 32,
            "destination_allocation_bytes": 1197432,
            "psram_free_after_allocation_bytes": 897680,
            "interpretation": "The absolute operation addresses shifted one 64 KiB page with the v4.34 live mapping. The pre-DMA guard correctly rejected the stale v4.33 target on both boards. A v4.34-only target was then registered and held fixed across all twelve cells; cross-version absolute-address equivalence is not claimed.",
        },
        "preregistered_configuration": {
            "operation_651_bias_bytes": 0,
            "history_modes": ["head", "early", "late"],
            "repeats_per_mode_per_board": 2,
            "operation_651_address": "0x3c0ee0c0",
            "operation_652_address": TARGET_NEW,
            "operation_652_rx_split": [4, 1024, 24],
            "gap_before_operation_652_bytes": 32,
            "history_window_observes_first_16_pitch_steps": {"early": "100-115", "late": "620-635", "head": "1090-1097"},
        },
        "counterbalanced_execution_order": SCHEDULES,
        "mode_outcomes": by_mode,
        "stage_contract": {
            "stage_2": "One RX INFIFO_STATUS read inside the TX gdma_start critical section after the hardware start request.",
            "stage_3": "One RX INFIFO_STATUS read immediately after the TX critical section exits, before gdma_start returns.",
            "stage_4": "The retained snapshot after both RX and TX start calls return.",
            "all_stages": "Attempt 1752; 1751 completed callbacks before start; successful RX/TX start return codes.",
        },
        "fifo_stage_comparison": {
            "cells": len(cells),
            "by_history_mode": by_mode,
            "stage_2_signature_count": len(stage2),
            "stage_3_signature_count": len(stage3),
            "stage_4_signatures_by_mode": {mode: sorted(stage4_by_mode[mode]) for mode in stage4_by_mode},
            "first_observed_history_separation": "after both start calls return: stage 4; stage 2 and post-unlock stage 3 are uniformly 24 bytes/full across all modes" if split_in_stage4 else "not established",
            "temporal_interval": "after the stage-3 post-unlock read and before the stage-4 after-both snapshot" if split_in_stage4 else "not established",
            "interpretation_limit": "This narrows the observation interval only. The FIFO can advance asynchronously between reads, and the added MMIO read can perturb timing; no causal claim follows.",
        },
        "cells": cells,
        "interpretation": "The v4.34 post-unlock sample remains 24 bytes/full for head, early, and late histories. The 20-byte/not-full head value is first observed only in the later after-both snapshot. Early and late histories each produce four verified 653-operation mapped prefixes with CRC 76C6B656 and intact canaries; all four head runs time out at operation 652 before a mapped CRC/canary result exists.",
        "limitations": [
            "The timeout condition remains INCONCLUSIVE for mapped-copy data integrity because the failed operation produced no mapped CRC/canary result.",
            "The capture reads are temporally ordered but are not atomic with hardware start or FIFO progress.",
            "Instrumentation may change asynchronous timing.",
            "This radio-off PSRAM memory-copy experiment is not RF reception, transmission, or receiver characterization.",
            "The fixed target is matched across the v4.34 board pair after calibration, but it is 64 KiB above the v4.33 target.",
        ],
        "next_experiment": "Retain the stage-3/4 bracket and investigate what progresses between the post-unlock read and after-both callback snapshot, using one isolated, minimal additional observation that does not broaden the physical claim. Keep head timeouts separate from successful prefix integrity.",
    }


def render_markdown(summary: dict) -> str:
    rows = []
    for cell in summary["cells"]:
        stages = cell["fifo_samples"]
        def label(stage: str) -> str:
            item = stages[stage]["rx_l1_fifo"]
            return f"{item['byte_count']}B/{'full' if item['full'] else 'not-full'}"
        crc = cell["mapped_trial"].get("actual_crc32") if cell["mapped_trial"] else "no mapped CRC"
        rows.append(
            f"| {cell['board_id']} | {cell['history_order']} r{cell['repeat']} | "
            f"{label('2')} | {label('3')} | {label('4')} | {cell['disposition']} | {crc} | "
            f"{cell['restore']} |"
        )
    calibration_rows = [
        f"| {item['board_id']} | `{item['mapped_base_address']}` | `{item['previous_target']}` -> `{item['observed_target']}` | "
        f"{item['trials']} | {item['restore']} |"
        for item in summary["target_recalibration"]["setup_only_attempts"]
    ]
    return f"""# v4.34 post-unlock RX FIFO comparison

Profile: `{summary['firmware_profile']}`  
Image SHA-256: `{summary['firmware_sha256']}`  
Build receipt SHA-256: `{summary['build_receipt_sha256']}`

## Target recalibration

The first v4.34 setup-only attempt on each board reported mapped base
`0x3c041c24`, 65,536 bytes above the v4.33 base `0x3c031c24`. The old
operation-652 target `0x3c0de4fc` was therefore stale. The host rejected the
predicted layout before sending GO; no GDMA trial ran, and both boards restored
the radio-off IQTEL2 image successfully.

| Board | v4.34 mapped base | Rejected -> registered target | DMA trials | Restore |
|---|---|---|---:|---|
{chr(10).join(calibration_rows)}

The v4.34-specific fixed targets are operation 651 at `0x3c0ee0c0` and
operation 652 at `0x3c0ee4fc`. The operation-651 split remains 0/1024/28;
operation 652 remains 4/1024/24 with a 32-byte gap. Destination allocation
remains 1,197,432 bytes and reported free PSRAM remains 897,680 bytes. The new
target is fixed across all twelve v4.34 cells; cross-version absolute-address
equivalence with v4.33 is not claimed.

## Physical cells

{summary['physical_disposition']}

All captures use the same radio-off image (`{summary['firmware_sha256']}`),
attempt 1752, after 1,751 completed callbacks. Stages 2, 3, and 4 respectively
sample inside TX start, immediately after TX unlock, and after both start calls
return.

| Board | History | Stage 2 | Stage 3 | Stage 4 | Copy result | Mapped CRC | Restore |
|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

## Findings

- Stage 2 is 24 bytes/full across all twelve cells.
- Stage 3, immediately after TX unlock, is also 24 bytes/full across all twelve.
- Stage 4 is 20 bytes/not-full in all four head cells and 24 bytes/full in all
  four early and four late cells. The first observed history split is therefore
  between stage 3 and stage 4.
- All four early and four late mapped prefixes completed 653 operations with
  CRC `{PREFIX_CRC32}`, zero data errors, and intact prefix/trailing canaries.
- All four head cells timed out on operation 652 after 1,751 mapped callbacks;
  no mapped CRC or canary result exists, so these remain **INCONCLUSIVE** for
  copy integrity.
- Every candidate image flash and IQTEL2 baseline restore passed, and
  `SAFEINFO` verified radio off. Radio initialization was absent; no RF receive
  or transmit occurred.

The stage-3/4 bracket only narrows the time at which the different FIFO value
was observed. FIFO progress is asynchronous, and the extra MMIO read can
perturb timing. This is not causal proof. The exercise is a radio-off synthetic
memory-to-quad-PSRAM copy, not an RF measurement.

## Evidence

Per-cell run, candidate-flash, preflight, restore, and UART receipts are linked
from the JSON summary. The initial setup-only target rejections are recorded
under the original v4.34 S3-A and S3-B evidence roots.
"""


def main() -> int:
    summary = build_summary()
    output = (ROOT / "evidence" / "physical" / "auxiliary" /
              "s3-psram-copybench-20261203-v434-runtime-history-tx-unlock-rx-fifo-1752-rebased-target-comparison")
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(summary), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

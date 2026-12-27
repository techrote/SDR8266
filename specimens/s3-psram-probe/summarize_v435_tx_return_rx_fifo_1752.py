#!/usr/bin/env python3
"""Receipt-validate and join the paired v4.35 caller-return FIFO experiment."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v435_tx_return_rx_fifo_1752 as plan  # noqa: E402
import summarize_v433_tx_start_rx_fifo_1752 as v433  # noqa: E402


PROFILE = plan.PROFILE
IMAGE_NAME = (
    "s3-psram-spool-copybench-4.35.0-op651-runtime-history-window-"
    "tx-return-rx-fifo-1752-capture-v3.13-control.bin"
)
BUILD_NAME = (
    "copybench-build-receipt-4.35.0-op651-runtime-history-window-"
    "tx-return-rx-fifo-1752-capture-v3.13-control.json"
)
IMAGE_SHA256 = "67E2C503CEC7E703130FAF057D2CDED338F375EE4425B4C15DF7FB7DA00D0016"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
BASELINE_CRC32 = "76505282"
PREFIX_CRC32 = "76C6B656"
TARGET_651 = "0x3c0ee0c0"
TARGET_652 = "0x3c0ee4fc"
CALIBRATION_JSON = (
    "evidence/physical/auxiliary/"
    "s3-psram-copybench-20261203-v435-runtime-history-tx-return-rx-fifo-1752-"
    "target-calibration.json"
)
RUN_ROOTS = {
    "S3-A": "s3-psram-copybench-20261203-v435-runtime-history-tx-return-rx-fifo-1752-confirmed-target-S3-A",
    "S3-B": "s3-psram-copybench-20261203-v435-runtime-history-tx-return-rx-fifo-1752-confirmed-target-S3-B",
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
    4: "tx_return_rx_fifo_snapshot_1752",
    5: "post_start_snapshot_1752",
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def get_gdma_snapshot(run: dict, label: str) -> dict:
    error = run.get("device_error") or {}
    snapshot = error.get("gdma_snapshot")
    if not isinstance(snapshot, dict):
        trials = run.get("trials") or []
        snapshot = trials[-1].get("gdma_snapshot") if trials else None
    require(isinstance(snapshot, dict), f"{label}: no GDMA debug snapshot")
    return snapshot


def validate_sample(snapshot: dict, stage: int, label: str) -> dict:
    require(isinstance(snapshot, dict) and snapshot.get("valid") is True,
            f"{label}: stage-{stage} snapshot absent or invalid")
    require(snapshot.get("current_start_attempt") == 1752 and
            snapshot.get("completed_start_attempts_before") == 1751 and
            snapshot.get("sample_stage") == stage,
            f"{label}: stage-{stage} snapshot index mismatch")
    require(snapshot.get("rx_start_result") == 0 and snapshot.get("tx_start_result") == 0,
            f"{label}: RX or TX start returned an error")
    raw = snapshot.get("rx_fifo_status")
    require(type(raw) is int and 0 <= raw <= 0xFFFFFFFF,
            f"{label}: invalid RX FIFO register value")
    return {**snapshot, "rx_l1_fifo": v433.decode_rx_l1_fifo_status(raw)}


def validate_calibration() -> dict:
    path = ROOT / CALIBRATION_JSON
    record = read_json(path)
    require(record.get("result") == "SETUP_ONLY_TARGET_MATCH_CONFIRMED",
            "v4.35 setup-only target calibration did not pass")
    boards = record.get("boards") or []
    require({item.get("board_id") for item in boards} == {"S3-A", "S3-B"},
            "calibration does not contain both enrolled boards")
    for item in boards:
        require(item.get("candidate_image_sha256", "").upper() == IMAGE_SHA256 and
                item.get("mapped_base_address") == "0x3c041c24" and
                item.get("operation_651_address") == TARGET_651 and
                item.get("operation_652_address") == TARGET_652 and
                item.get("operation_651_rx_split") == [0, 1024, 28] and
                item.get("operation_652_rx_split") == [4, 1024, 24] and
                item.get("gap_before_operation_652_bytes") == 32 and
                item.get("dma_trials") == 0 and
                item.get("candidate_flash_result") == "PASS" and
                item.get("restore_result") == "PASS" and
                item.get("restore_radio_off_verified") is True,
                f"{item.get('board_id')}: setup-only calibration evidence mismatch")
    return {
        "status": record["result"],
        "path": path.relative_to(ROOT).as_posix(),
        "sha256": sha256(path),
        "mapped_base_address": "0x3c041c24",
        "operation_651_address": TARGET_651,
        "operation_652_address": TARGET_652,
        "dma_trials": 0,
        "boards": [
            {"board_id": item["board_id"], "port": item["port"],
             "restore": item["restore_result"], "radio_off": item["restore_radio_off_verified"]}
            for item in boards
        ],
    }


def load_cell(board_id: str, name: str) -> dict:
    mode, repeat = CELL_MODE[name]
    root = ROOT / "evidence" / "physical" / "auxiliary" / RUN_ROOTS[board_id] / name
    run_path = root / "fixed-target-prefix-run.json"
    run = read_json(run_path)
    preflight = read_json(root / "pre-flash-baseline-check.json")
    candidate = read_json(root / "candidate-flash.json")
    restore = read_json(root / "restore-baseline.json")
    label = f"{board_id}/{name}"

    require(run.get("schema") == "s3-psram-op651-runtime-history-tx-return-rx-fifo-1752/1",
            f"{label}: wrong runner schema")
    require(run.get("board_id") == board_id and
            run.get("port") == ("COM16" if board_id == "S3-A" else "COM27"),
            f"{label}: board/port identity mismatch")
    require(run.get("profile") == PROFILE and run.get("image_sha256", "").upper() == IMAGE_SHA256,
            f"{label}: candidate profile or image identity mismatch")
    require(run.get("firmware_info", {}).get("radio_initialized") is False and
            run.get("radio_scope", "").startswith("radio disabled"),
            f"{label}: radio-off scope not verified")
    require(run.get("configuration", {}).get("fixed_operation_652_address", "").lower() == TARGET_652,
            f"{label}: fixed operation-652 target mismatch")
    require(preflight.get("result") == "PASS_PREFLIGHT" and
            preflight.get("pre_flash_capability_mode") == "baseline",
            f"{label}: enrolled IQTEL2 radio-off preflight failed")
    require(candidate.get("result") == "PASS" and
            candidate.get("image_sha256", "").upper() == IMAGE_SHA256,
            f"{label}: candidate flash verification failed")
    require(restore.get("result") == "PASS" and
            restore.get("image_sha256", "").upper() == BASELINE_SHA256 and
            restore.get("post_flash_status_verified") is True,
            f"{label}: radio-off IQTEL2 restore verification failed")

    layout = run.get("operation_651_layout") or {}
    require(layout.get("mapped_base_address") == "0x3c041c24" and
            layout.get("operation_651_address") == TARGET_651 and
            layout.get("operation_652_address") == TARGET_652 and
            layout.get("operation_651_rx_split") == [0, 1024, 28] and
            layout.get("operation_652_rx_split") == [4, 1024, 24] and
            layout.get("gap_before_operation_652_bytes") == 32,
            f"{label}: guarded live layout differs from calibrated geometry")

    gdma = get_gdma_snapshot(run, label)
    samples = {
        str(stage): validate_sample(gdma.get(field), stage, label)
        for stage, field in SAMPLE_NAMES.items()
    }
    trials = run.get("trials") or []
    require(trials and trials[0].get("trial") == 0 and
            trials[0].get("actual_crc32") == BASELINE_CRC32 and
            trials[0].get("guards_ok") is True,
            f"{label}: deterministic baseline trial did not pass")
    mapped = trials[1] if len(trials) > 1 else None
    if mode in ("early", "late"):
        require(run.get("result") == "PASS_PREFIX" and mapped is not None and
                mapped.get("operations") == 653 and mapped.get("actual_crc32") == PREFIX_CRC32 and
                mapped.get("data_errors") == 0 and mapped.get("guards_ok") is True and
                mapped.get("prefix_canary_errors") == 0 and
                mapped.get("trailing_canary_errors") == 0,
                f"{label}: expected fully verified 653-operation mapped prefix")
        disposition = "PASS_PREFIX"
    else:
        error = run.get("device_error") or {}
        require(run.get("result") == "INCONCLUSIVE" and mapped is None and
                run.get("device_completion_result") == "DMA_COMPLETION_TIMEOUT_IN_PREFIX" and
                run.get("copy_integrity_result") == "INCONCLUSIVE" and
                error.get("operation_index") == 652 and
                error.get("application_callbacks") == 1751,
                f"{label}: head result differs from the registered bounded op-652 timeout")
        disposition = "INCONCLUSIVE"

    return {
        "board_id": board_id,
        "port": run["port"],
        "cell": name,
        "history_order": mode,
        "repeat": repeat,
        "mapped_base_address": layout["mapped_base_address"],
        "operation_651_address": layout["operation_651_address"],
        "operation_651_rx_split": layout["operation_651_rx_split"],
        "operation_652_address": layout["operation_652_address"],
        "operation_652_rx_split": layout["operation_652_rx_split"],
        "gap_before_operation_652_bytes": layout["gap_before_operation_652_bytes"],
        "baseline_crc32": trials[0]["actual_crc32"],
        "disposition": disposition,
        "device_completion_result": run.get("device_completion_result"),
        "copy_integrity_result": run.get("copy_integrity_result"),
        "mapped_trial": mapped,
        "timeout": run.get("device_error") if mapped is None else None,
        "fifo_samples": samples,
        "preflight": preflight["result"],
        "candidate_flash": candidate["result"],
        "restore": restore["result"],
        "restore_radio_off_verified": True,
        "run_receipt": run_path.relative_to(ROOT).as_posix(),
        "run_receipt_sha256": sha256(run_path),
        "preflight_receipt": (root / "pre-flash-baseline-check.json").relative_to(ROOT).as_posix(),
        "candidate_receipt": (root / "candidate-flash.json").relative_to(ROOT).as_posix(),
        "restore_receipt": (root / "restore-baseline.json").relative_to(ROOT).as_posix(),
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
            build.get("op651_runtime_history_window_tx_return_rx_fifo_1752_control_instrumentation") is True and
            build.get("op651_runtime_history_window_tx_return_rx_fifo_1752_compile_definition_verified") is True,
            "v4.35 image/build receipt mismatch or radio initialization present")
    require(sha256(baseline) == BASELINE_SHA256,
            "registered radio-off IQTEL2 restoration image identity changed")

    cells = [load_cell(board, name) for board, schedule in SCHEDULES.items() for name in schedule]
    require(len(cells) == 12 and {cell["operation_652_address"] for cell in cells} == {TARGET_652},
            "paired capture is incomplete or the fixed target changed")
    require(all(cell["restore"] == "PASS" and cell["restore_radio_off_verified"] for cell in cells),
            "a capture cell lacks verified radio-off restoration")
    calibration = validate_calibration()

    by_mode = {}
    for mode in ("head", "early", "late"):
        selected = [cell for cell in cells if cell["history_order"] == mode]
        by_mode[mode] = {
            "cells": len(selected),
            "dispositions": [cell["disposition"] for cell in selected],
            "mapped_crc32": [cell["mapped_trial"].get("actual_crc32") if cell["mapped_trial"] else None
                             for cell in selected],
            "stage_4_rx_l1_fifo": [cell["fifo_samples"]["4"]["rx_l1_fifo"] for cell in selected],
            "stage_5_rx_l1_fifo": [cell["fifo_samples"]["5"]["rx_l1_fifo"] for cell in selected],
        }

    stage_signatures = {
        stage: {
            mode: sorted({(
                cell["fifo_samples"][str(stage)]["rx_l1_fifo"]["byte_count"],
                cell["fifo_samples"][str(stage)]["rx_l1_fifo"]["full"],
                cell["fifo_samples"][str(stage)]["rx_l1_fifo"]["empty"],
            ) for cell in cells if cell["history_order"] == mode})
            for mode in ("head", "early", "late")
        }
        for stage in (2, 3, 4, 5)
    }
    require(stage_signatures[2] == {"head": [(24, True, False)], "early": [(24, True, False)], "late": [(24, True, False)]} and
            stage_signatures[3] == {"head": [(24, True, False)], "early": [(24, True, False)], "late": [(24, True, False)]},
            "stage 2/3 did not remain uniformly 24 bytes/full")
    expected_split = {"head": [(20, False, False)], "early": [(24, True, False)], "late": [(24, True, False)]}
    require(stage_signatures[4] == expected_split and stage_signatures[5] == expected_split,
            "stage 4/5 mode split differs from the replicated head vs early/late result")

    outcomes = {
        mode: {
            "cells": len([cell for cell in cells if cell["history_order"] == mode]),
            "disposition": "INCONCLUSIVE" if mode == "head" else "PASS_PREFIX",
        }
        for mode in ("head", "early", "late")
    }
    return {
        "schema": "sdr8266.s3-v435-runtime-history-tx-return-rx-fifo-1752-twelve-cell-summary.v1",
        "experiment": "Counterbalanced radio-off runtime-history comparison with RX FIFO reads inside TX start, after TX unlock, after the staged helper returns, and after both start calls return.",
        "physical_disposition": "MIXED: 8 PASS_PREFIX; 4 INCONCLUSIVE on bounded operation-652 completion timeout; all 12 candidate flashes and radio-off IQTEL2 restores PASS.",
        "firmware_profile": PROFILE,
        "firmware_sha256": image_sha,
        "build_receipt_sha256": sha256(build_path),
        "baseline_restore_sha256": BASELINE_SHA256,
        "baseline_crc32": BASELINE_CRC32,
        "verified_prefix_crc32": PREFIX_CRC32,
        "radio_scope": "Radio initialization absent. No RF receive or transmit; synthetic internal-memory-to-quad-PSRAM GDMA only.",
        "boards": {"S3-A": {"port": "COM16", "cells": 6}, "S3-B": {"port": "COM27", "cells": 6}},
        "target_calibration": calibration,
        "preregistered_configuration": {
            "operation_651_bias_bytes": 0,
            "history_modes": ["head", "early", "late"],
            "repeats_per_mode_per_board": 2,
            "operation_651_address": TARGET_651,
            "operation_652_address": TARGET_652,
            "operation_651_rx_split": [0, 1024, 28],
            "operation_652_rx_split": [4, 1024, 24],
            "gap_before_operation_652_bytes": 32,
            "history_window_observes_first_16_pitch_steps": {"early": "100-115", "late": "620-635", "head": "1090-1097"},
        },
        "counterbalanced_execution_order": SCHEDULES,
        "mode_outcomes": outcomes,
        "stage_contract": {
            "stage_2": "One RX INFIFO_STATUS read inside the TX gdma_start critical section after the hardware start request.",
            "stage_3": "One RX INFIFO_STATUS read immediately after the TX critical section exits, before gdma_start returns.",
            "stage_4": "One RX INFIFO_STATUS read immediately after the staged TX gdma_start helper returns, before caller-side snapshot construction.",
            "stage_5": "The retained snapshot after both RX and TX start calls return.",
            "attempt": 1752,
            "completed_attempts_before": 1751,
        },
        "fifo_stage_comparison": {
            "cells": len(cells),
            "l1_fifo_signatures_by_stage_and_history": stage_signatures,
            "first_observed_history_split": "stage 4, immediately after the staged TX start helper returns",
            "later_snapshot": "stage 5 matches the stage-4 history split",
            "interpretation_limit": "The FIFO advances asynchronously and each extra MMIO read can perturb timing. This localizes an observation window; it does not establish causality.",
        },
        "cells": cells,
        "interpretation": (
            "On both boards and both repeats, stage 2 inside TX start and stage 3 after TX unlock were 24 bytes/full for all histories. "
            "The caller-return stage 4 was 20 bytes/not-full for head and 24 bytes/full for early/late; the after-both stage 5 preserved "
            "the same split. All eight early/late prefixes completed 653 mapped operations with CRC 76C6B656, zero data errors, and intact "
            "canaries. All four head cells timed out at operation 652 after 1751 callbacks, before a mapped CRC or canary result; mapped-copy "
            "integrity for head is therefore INCONCLUSIVE."
        ),
        "limitations": [
            "An operation-652 timeout provides no mapped CRC/canary result; head-history copy integrity remains INCONCLUSIVE.",
            "FIFO observations are not atomic with hardware progress; the extra reads can perturb asynchronous timing.",
            "The first observed stage-4 split narrows the temporal interval after the post-unlock sample and by caller return only; it does not identify cause.",
            "All results are from radio-off synthetic GDMA copies into quad PSRAM, not RF reception, transmission, or SDR characterization.",
        ],
        "next_experiment": "Preserve the stage-3/stage-4 interval and investigate the asynchronous progress state with a minimal independent discriminator; retain exact head timeout and successful-prefix endpoints separately.",
    }


def render_markdown(summary: dict) -> str:
    rows = []
    for cell in summary["cells"]:
        samples = cell["fifo_samples"]
        def label(stage: str) -> str:
            value = samples[stage]["rx_l1_fifo"]
            return f"{value['byte_count']}B/{'full' if value['full'] else 'not-full'}"
        crc = cell["mapped_trial"].get("actual_crc32") if cell["mapped_trial"] else "no mapped CRC"
        rows.append(
            f"| {cell['board_id']} | {cell['history_order']} r{cell['repeat']} | "
            f"{label('2')} | {label('3')} | {label('4')} | {label('5')} | "
            f"{cell['disposition']} | {crc} | {cell['restore']} |"
        )
    return f"""# v4.35 caller-return RX FIFO comparison

Profile: `{summary['firmware_profile']}`  
Image SHA-256: `{summary['firmware_sha256']}`  
Build receipt SHA-256: `{summary['build_receipt_sha256']}`

## Physical result

{summary['physical_disposition']}

The v4.35 setup-only calibration matched operation 651 at `{TARGET_651}` and
operation 652 at `{TARGET_652}` on S3-A/COM16 and S3-B/COM27. Both reported
mapped base `0x3c041c24`, RX splits 0/1024/28 and 4/1024/24, and a 32-byte gap.
The setup-only runs deliberately rejected GO before DMA; no calibration DMA
trials ran. Their candidate images were restored and radio-off status verified.
See the [calibration receipt]({CALIBRATION_JSON}).

The twelve capture cells held the same image, target, attempt 1752, and history
mode schedule. Stages 2 through 5 are the inside-TX-start, post-unlock,
caller-return, and after-both samples.

| Board | History | Stage 2 | Stage 3 | Stage 4 | Stage 5 | Copy result | Mapped CRC | Restore |
|---|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

## Findings

- Stages 2 and 3 were 24 bytes/full in every cell.
- At stage 4, immediately after the staged TX start helper returned, both
  `head` cells per board were 20 bytes/not-full; all `early` and `late` cells
  were 24 bytes/full.
- Stage 5, after both start calls returned, retained the same history split.
  The first observed difference is therefore already present at the caller-return
  sample. It is bounded to the interval after stage 3 and by stage 4; FIFO
  progress and MMIO observer effects prevent causal attribution.
- All eight `early`/`late` prefixes completed 653 mapped operations with CRC
  `{PREFIX_CRC32}`, zero data errors, and intact prefix/trailing canaries.
- All four `head` cells timed out on operation 652 after 1,751 callbacks. They
  have no mapped CRC or canary result and remain **INCONCLUSIVE** for mapped-copy
  integrity.
- Every candidate flash and IQTEL2 restore passed, with radio-off state verified.
  Radio initialization was absent; no RF receive or transmit occurred.

## Evidence

The [JSON summary](s3-psram-copybench-20261203-v435-runtime-history-tx-return-rx-fifo-1752-confirmed-target-comparison.json)
includes per-cell run receipt hashes and links to preflight, candidate flash,
restore, and UART transcripts. See also the [v4.35 source manifest](../../../specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.13-tx-return-rx-fifo-1752-manifest.json)
and [preregistered plan](../../offline/s3-psram-copybench-20261203-v435-tx-return-rx-fifo-1752-plan.md).
"""


def main() -> int:
    summary = build_summary()
    output = (ROOT / "evidence" / "physical" / "auxiliary" /
              "s3-psram-copybench-20261203-v435-runtime-history-tx-return-rx-fifo-1752-confirmed-target-comparison")
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(summary), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Strictly join the paired v4.37 radio-off attempt-1752 capture cells."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v437_tx_pre_unlock_rx_fifo_1752 as plan  # noqa: E402
import summarize_v432_pretx_rx_fifo_1752 as fifo  # noqa: E402


PROFILE = plan.PROFILE
IMAGE_NAME = (
    "s3-psram-spool-copybench-4.37.0-op651-runtime-history-window-"
    "tx-pre-unlock-rx-fifo-1752-capture-v3.15-control.bin"
)
BUILD_NAME = (
    "copybench-build-receipt-4.37.0-op651-runtime-history-window-"
    "tx-pre-unlock-rx-fifo-1752-capture-v3.15-control.json"
)
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
BASELINE_CRC32 = "76505282"
PREFIX_CRC32 = "76C6B656"
TARGET_651 = "0x3c0ee0c0"
TARGET_652 = "0x3c0ee4fc"
RUN_ROOTS = {
    "S3-A": "s3-psram-copybench-20261203-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-capture-S3-A",
    "S3-B": "s3-psram-copybench-20261203-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-capture-S3-B",
}
SCHEDULES = {
    "S3-A": ["head-r1", "early-r1", "late-r1", "late-r2", "early-r2", "head-r2"],
    "S3-B": ["late-r1", "early-r1", "head-r1", "head-r2", "early-r2", "late-r2"],
}
CELL_MODE = {
    "head-r1": ("head", 1), "early-r1": ("early", 1), "late-r1": ("late", 1),
    "head-r2": ("head", 2), "early-r2": ("early", 2), "late-r2": ("late", 2),
}
SAMPLE_FIELDS = {
    1: "pre_tx_rx_fifo_snapshot_1752",
    2: "tx_start_rx_fifo_snapshot_1752",
    3: "tx_pre_unlock_rx_fifo_snapshot_1752",
    4: "tx_unlock_rx_fifo_snapshot_1752",
    5: "tx_pre_return_rx_fifo_snapshot_1752",
    6: "tx_return_rx_fifo_snapshot_1752",
    7: "post_start_snapshot_1752",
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
    require(isinstance(snapshot, dict), f"{label}: no attempt GDMA snapshot")
    return snapshot


def validate_sample(snapshot: dict, stage: int, label: str) -> dict:
    require(isinstance(snapshot, dict) and snapshot.get("valid") is True,
            f"{label}: stage-{stage} snapshot absent or invalid")
    require(snapshot.get("current_start_attempt") == 1752 and
            snapshot.get("completed_start_attempts_before") == 1751 and
            snapshot.get("sample_stage") == stage,
            f"{label}: stage-{stage} snapshot index mismatch")
    require(snapshot.get("rx_start_result") == 0,
            f"{label}: RX start returned an error at stage {stage}")
    if stage >= 2:
        require(snapshot.get("tx_start_result") == 0,
                f"{label}: TX start returned an error at stage {stage}")
    raw = snapshot.get("rx_fifo_status")
    require(type(raw) is int and 0 <= raw <= 0xFFFFFFFF,
            f"{label}: invalid RX FIFO register value at stage {stage}")
    return {**snapshot, "rx_l1_fifo": fifo.decode_rx_l1_fifo_status(raw)}


def expected_layout(layout: dict, label: str) -> None:
    require(layout.get("mapped_base_address") == "0x3c041c24" and
            layout.get("operation_651_address") == TARGET_651 and
            layout.get("operation_652_address") == TARGET_652 and
            layout.get("operation_651_rx_split") == [0, 1024, 28] and
            layout.get("operation_652_rx_split") == [4, 1024, 24] and
            layout.get("gap_before_operation_652_bytes") == 32 and
            layout.get("history_order") in ("head", "early", "late") and
            layout.get("radio_initialized") is False,
            f"{label}: guarded live layout differs from the two-board calibration")


def load_cell(board_id: str, name: str, image_sha256: str) -> dict:
    mode, repeat = CELL_MODE[name]
    root = ROOT / "evidence" / "physical" / "auxiliary" / RUN_ROOTS[board_id] / name
    run_path = root / "fixed-target-prefix-run.json"
    summary_path = root / "session-summary.json"
    run = read_json(run_path)
    session = read_json(summary_path)
    preflight = read_json(root / "pre-flash-baseline-check.json")
    candidate = read_json(root / "candidate-flash.json")
    restore = read_json(root / "restore-baseline.json")
    label = f"{board_id}/{name}"
    expected_port = "COM16" if board_id == "S3-A" else "COM27"

    require(run.get("schema") == "s3-psram-op651-runtime-history-tx-pre-unlock-rx-fifo-1752/1",
            f"{label}: wrong v4.37 runner schema")
    require(run.get("board_id") == board_id and run.get("port") == expected_port,
            f"{label}: enrolled board/port identity mismatch")
    require(run.get("profile") == PROFILE and run.get("image_sha256", "").upper() == image_sha256,
            f"{label}: candidate profile or image identity mismatch")
    require(run.get("firmware_info", {}).get("radio_initialized") is False and
            run.get("radio_scope", "").startswith("radio disabled"),
            f"{label}: radio-off scope is not verified")
    require(run.get("configuration", {}).get("history_order") == mode and
            run.get("configuration", {}).get("fixed_operation_652_address", "").lower() == TARGET_652,
            f"{label}: registered history or fixed operation-652 target mismatch")
    require(preflight.get("result") == "PASS_PREFLIGHT" and
            preflight.get("pre_flash_capability_mode") == "baseline" and
            preflight.get("pre_flash_status_verified") is True,
            f"{label}: enrolled IQTEL2 radio-off preflight failed")
    require(candidate.get("result") == "PASS" and
            candidate.get("image_sha256", "").upper() == image_sha256,
            f"{label}: candidate flash verification failed")
    require(restore.get("result") == "PASS" and
            restore.get("image_sha256", "").upper() == BASELINE_SHA256 and
            restore.get("post_flash_status_verified") is True,
            f"{label}: radio-off IQTEL2 restore verification failed")
    require(session.get("board_id") == board_id and session.get("cell") == name and
            session.get("candidate_image_sha256", "").upper() == image_sha256 and
            session.get("restore_image_sha256", "").upper() == BASELINE_SHA256 and
            session.get("candidate_flash_result") == "PASS" and
            session.get("restore_result") == "PASS" and
            session.get("restore_radio_off_verified") is True,
            f"{label}: wrapper session record disagrees with flash/restore receipts")

    layout = run.get("operation_651_layout") or {}
    expected_layout(layout, label)
    setup = run.get("setup") or {}
    require(setup.get("operations") == 653 and
            setup.get("destination_allocation_bytes") == 1197432 and
            setup.get("radio_initialized") is False,
            f"{label}: setup operation/allocation/radio state mismatch")

    gdma = get_gdma_snapshot(run, label)
    samples = {
        str(stage): validate_sample(gdma.get(field), stage, label)
        for stage, field in SAMPLE_FIELDS.items()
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
                f"{label}: expected intact 653-operation mapped prefix")
        require(session.get("result") == "PASS_PREFIX_RESTORED",
                f"{label}: session did not record restored prefix pass")
        disposition = "PASS_PREFIX"
    else:
        error = run.get("device_error") or {}
        require(run.get("result") == "INCONCLUSIVE" and mapped is None and
                run.get("device_completion_result") == "DMA_COMPLETION_TIMEOUT_IN_PREFIX" and
                run.get("copy_integrity_result") == "INCONCLUSIVE" and
                error.get("operation_index") == 652 and
                error.get("application_callbacks") == 1751,
                f"{label}: head result differs from the registered bounded op-652 timeout")
        require(session.get("result") == "INCONCLUSIVE_RESTORED",
                f"{label}: session did not record restored inconclusive result")
        disposition = "INCONCLUSIVE"

    return {
        "board_id": board_id,
        "port": expected_port,
        "cell": name,
        "history_order": mode,
        "repeat": repeat,
        "layout": layout,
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
        "session_summary": summary_path.relative_to(ROOT).as_posix(),
        "preflight_receipt": (root / "pre-flash-baseline-check.json").relative_to(ROOT).as_posix(),
        "candidate_receipt": (root / "candidate-flash.json").relative_to(ROOT).as_posix(),
        "restore_receipt": (root / "restore-baseline.json").relative_to(ROOT).as_posix(),
        "uart_transcript": run.get("uart_transcript"),
    }


def fifo_signature(sample: dict) -> tuple[int, bool, bool]:
    decoded = sample["rx_l1_fifo"]
    return decoded["byte_count"], decoded["full"], decoded["empty"]


def previous_v436_comparison(cells: list[dict]) -> dict | None:
    path = ROOT / "evidence" / "physical" / "auxiliary" / (
        "s3-psram-copybench-20261203-v436-runtime-history-tx-pre-return-rx-fifo-1752-"
        "confirmed-target-comparison.json"
    )
    if not path.is_file():
        return None
    old = read_json(path)
    old_cells = {(cell["board_id"], cell["cell"]): cell for cell in old.get("cells", [])}
    comparisons = []
    matched_counts = {"2_to_2": 0, "3_to_4": 0, "4_to_5": 0, "5_to_6": 0, "6_to_7": 0}
    for cell in cells:
        previous = old_cells.get((cell["board_id"], cell["cell"]))
        require(previous is not None, f"{cell['board_id']}/{cell['cell']}: missing v4.36 matched cell")
        pairs = ((2, 2), (3, 4), (4, 5), (5, 6), (6, 7))
        matched = {}
        for old_stage, new_stage in pairs:
            old_sample = previous["fifo_samples"][str(old_stage)]["rx_l1_fifo"]
            new_sample = cell["fifo_samples"][str(new_stage)]["rx_l1_fifo"]
            old_sig = (old_sample["byte_count"], old_sample["full"], old_sample["empty"])
            new_sig = (new_sample["byte_count"], new_sample["full"], new_sample["empty"])
            key = f"{old_stage}_to_{new_stage}"
            matched[key] = old_sig == new_sig
            matched_counts[key] += int(old_sig == new_sig)
        comparisons.append({
            "board_id": cell["board_id"], "cell": cell["cell"],
            "history_order": cell["history_order"],
            "existing_stage_signature_matches": matched,
            "new_stage_3": cell["fifo_samples"]["3"]["rx_l1_fifo"],
        })
    all_match = all(count == len(cells) for count in matched_counts.values())
    return {
        "result": "PASS_EXISTING_STAGE_SIGNATURES_MATCH" if all_match else "OBSERVED_CROSS_BUILD_STAGE_DIFFERENCES",
        "prior_summary": path.relative_to(ROOT).as_posix(),
        "prior_summary_sha256": sha256(path),
        "stage_correspondence": {"v4.36:2": "v4.37:2", "v4.36:3": "v4.37:4",
                                 "v4.36:4": "v4.37:5", "v4.36:5": "v4.37:6",
                                 "v4.36:6": "v4.37:7"},
        "matched_cell_counts": matched_counts,
        "cross_build_interpretation": (
            "v4.36 and v4.37 use different firmware images and instrumentation. Any signature change is a cross-build "
            "observation and cannot be attributed to the newly inserted read alone."
        ),
        "cells": comparisons,
    }


def build_summary() -> dict:
    image = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / IMAGE_NAME
    build_path = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / BUILD_NAME
    baseline = ROOT / "specimens" / "s3-rabbit-hole" / "artifacts" / "esp-sdr-iqtel2-quad-psram-0.1.0.bin"
    build = read_json(build_path)
    image_sha = sha256(image)
    require(build.get("sha256", "").upper() == image_sha and
            build.get("profile") == PROFILE and build.get("radio_initialization") == "absent" and
            build.get("op651_runtime_history_window_tx_pre_unlock_rx_fifo_1752_control_instrumentation") is True and
            build.get("op651_runtime_history_window_tx_pre_unlock_rx_fifo_1752_compile_definition_verified") is True,
            "v4.37 image/build receipt mismatch or radio initialization present")
    require(sha256(baseline) == BASELINE_SHA256,
            "registered radio-off IQTEL2 restoration image identity changed")

    cells = [load_cell(board, name, image_sha) for board, schedule in SCHEDULES.items() for name in schedule]
    require(len(cells) == 12 and {cell["layout"]["operation_652_address"] for cell in cells} == {TARGET_652},
            "paired capture is incomplete or the fixed operation-652 target changed")
    require(all(cell["restore"] == "PASS" and cell["restore_radio_off_verified"] for cell in cells),
            "a capture cell lacks verified radio-off restoration")

    signatures = {
        str(stage): {
            mode: sorted({fifo_signature(cell["fifo_samples"][str(stage)])
                          for cell in cells if cell["history_order"] == mode})
            for mode in ("head", "early", "late")
        }
        for stage in range(2, 8)
    }
    split_stages = [stage for stage in range(2, 8)
                    if signatures[str(stage)]["head"] != signatures[str(stage)]["early"] or
                    signatures[str(stage)]["head"] != signatures[str(stage)]["late"]]
    first_split = split_stages[0] if split_stages else None
    outcomes = {
        mode: {
            "cells": len([cell for cell in cells if cell["history_order"] == mode]),
            "dispositions": [cell["disposition"] for cell in cells if cell["history_order"] == mode],
            "fifo_signatures_by_stage_2_through_7": {
                str(stage): signatures[str(stage)][mode] for stage in range(2, 8)
            },
        }
        for mode in ("head", "early", "late")
    }
    pass_cells = sum(cell["disposition"] == "PASS_PREFIX" for cell in cells)
    inconclusive_cells = sum(cell["disposition"] == "INCONCLUSIVE" for cell in cells)
    calibration = plan.load_physical_target_calibration()
    require(calibration is not None, "both-board v4.37 setup-only calibration evidence is absent")
    prior = previous_v436_comparison(cells)

    return {
        "schema": "sdr8266.s3-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-twelve-cell-summary.v1",
        "experiment": "Counterbalanced radio-off runtime-history comparison with RX FIFO reads inside TX start, immediately before TX unlock, after TX unlock, before helper return, after helper return, and after both start calls return.",
        "physical_disposition": f"MIXED: {pass_cells} PASS_PREFIX; {inconclusive_cells} INCONCLUSIVE on bounded operation-652 completion timeout; all 12 candidate flashes and radio-off IQTEL2 restores PASS.",
        "firmware_profile": PROFILE,
        "firmware_sha256": image_sha,
        "build_receipt_sha256": sha256(build_path),
        "baseline_restore_sha256": BASELINE_SHA256,
        "baseline_crc32": BASELINE_CRC32,
        "verified_prefix_crc32": PREFIX_CRC32,
        "radio_scope": "Radio initialization absent. No RF receive or transmit; synthetic internal-memory-to-quad-PSRAM GDMA only.",
        "boards": {"S3-A": {"port": "COM16", "cells": 6}, "S3-B": {"port": "COM27", "cells": 6}},
        "target_calibration": calibration,
        "counterbalanced_execution_order": SCHEDULES,
        "mode_outcomes": outcomes,
        "stage_contract": {
            "attempt": 1752,
            "completed_attempts_before": 1751,
            "stages": {
                "2": "One RX INFIFO_STATUS read inside the TX gdma_start critical section after the hardware start request.",
                "3": "One added RX INFIFO_STATUS read immediately before the TX critical section exits.",
                "4": "One RX INFIFO_STATUS read immediately after the TX critical section exits, before gdma_start returns.",
                "5": "One RX INFIFO_STATUS read immediately before the staged TX start helper returns.",
                "6": "One RX INFIFO_STATUS read immediately after the staged TX start helper returns.",
                "7": "The retained snapshot after both RX and TX start calls return.",
            },
        },
        "fifo_stage_comparison": {
            "cells": len(cells),
            "l1_fifo_signatures_by_stage_and_history": signatures,
            "first_stage_with_head_vs_early_late_difference": first_split,
            "all_repeats_identical_within_mode_at_each_stage": all(
                len(signatures[str(stage)][mode]) == 1
                for stage in range(2, 8) for mode in ("head", "early", "late")
            ),
            "interpretation_limit": "The FIFO advances asynchronously and every extra MMIO read can perturb timing. These samples localize observed state changes; they do not establish a cause.",
        },
        "v436_comparison": prior,
        "cells": cells,
        "interpretation": (
            f"The paired run completed {pass_cells} intact mapped prefixes and {inconclusive_cells} head-history operation-652 timeouts. "
            f"The first observed head-vs-early/late FIFO signature difference is at stage {first_split}; "
            "any such stage boundary is temporal evidence only because the FIFO advances asynchronously and the observer reads perturb it. "
            "Mapped-copy integrity for head remains INCONCLUSIVE."
        ),
        "limitations": [
            "An operation-652 timeout provides no mapped CRC/canary result; head-history copy integrity remains INCONCLUSIVE.",
            "FIFO observations are not atomic with hardware progress; additional MMIO reads may perturb it.",
            "Stage boundaries do not establish causal mechanism.",
            "All results are radio-off synthetic GDMA copies into quad PSRAM, not RF reception, transmission, or SDR characterization.",
        ],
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
            f"{label('2')} | {label('3')} | {label('4')} | {label('5')} | {label('6')} | {label('7')} | "
            f"{cell['disposition']} | {crc} | {cell['restore']} |"
        )
    comparison = summary.get("v436_comparison")
    if comparison and comparison.get("result") == "PASS_EXISTING_STAGE_SIGNATURES_MATCH":
        prior_line = (
            "Existing FIFO signatures match v4.36 at the corresponding stages: v4.36 stages 2/3/4/5/6 "
            "equal v4.37 stages 2/4/5/6/7 across all cells."
        )
    elif comparison:
        counts = comparison["matched_cell_counts"]
        prior_line = (
            "Cross-build comparison with v4.36 found signature matches in "
            f"{counts['2_to_2']}/12 stage-2, {counts['3_to_4']}/12 post-unlock, "
            f"{counts['4_to_5']}/12 pre-return, {counts['5_to_6']}/12 caller-return, and "
            f"{counts['6_to_7']}/12 after-both cells. v4.36 and v4.37 are different builds, "
            "so signature changes cannot be attributed to the new read alone."
        )
    else:
        prior_line = "A matched v4.36 per-cell comparison is unavailable."
    stage = summary["fifo_stage_comparison"]["first_stage_with_head_vs_early_late_difference"]
    return f"""# v4.37 pre-unlock RX FIFO comparison

Profile: `{summary['firmware_profile']}`  
Image SHA-256: `{summary['firmware_sha256']}`  
Build receipt SHA-256: `{summary['build_receipt_sha256']}`

## Physical result

{summary['physical_disposition']}

Both boards passed setup-only target calibration before DMA. They measured mapped base `0x3c041c24`, operation 651/652 at `{TARGET_651}` / `{TARGET_652}`, splits `[0, 1024, 28]` / `[4, 1024, 24]`, a 32-byte gap, and a 1,197,432-byte destination allocation. Each setup-only run rejected GO before DMA and restored the radio-off IQTEL2 baseline. Per-cell receipts are included in the JSON.

The twelve capture cells used counterbalanced schedules and restored the enrolled radio-off IQTEL2 image after each candidate run. Stages 2–7 are the inside-TX-start, immediately-before-unlock, post-unlock, pre-return, caller-return, and after-both samples.

| Board | History | Stage 2 | Stage 3 pre-unlock | Stage 4 post-unlock | Stage 5 pre-return | Stage 6 returned | Stage 7 after both | Copy result | Mapped CRC | Restore |
|---|---|---|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

## Findings

- The first stage at which head differs from early/late is **{stage}**.
- {prior_line}
- Early and late cells that completed the prefix have CRC `{PREFIX_CRC32}`, zero data errors, and intact canaries. Head cells timed out at operation 652 after 1,751 callbacks; they have no mapped CRC/canary result and remain **INCONCLUSIVE** for copy integrity.
- All 12 candidate flashes and IQTEL2 restores passed, and radio-off status was verified. Radio initialization was absent; no RF receive or transmit occurred.
- FIFO progress is asynchronous. The additional MMIO read can perturb timing, so the observed sample boundary does not identify cause.

## Evidence

The [JSON summary](s3-psram-copybench-20261203-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-confirmed-target-comparison.json) includes per-cell run-receipt hashes and paths to preflight, candidate flash, restore, and UART transcripts. See the [v4.37 patch manifest](../../../specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.15-tx-pre-unlock-rx-fifo-1752-manifest.json) and [preregistered plan](../../offline/s3-psram-copybench-20261203-v437-tx-pre-unlock-rx-fifo-1752-plan.md).
"""


def main() -> int:
    summary = build_summary()
    output = (ROOT / "evidence" / "physical" / "auxiliary" /
              "s3-psram-copybench-20261203-v437-runtime-history-tx-pre-unlock-rx-fifo-1752-confirmed-target-comparison")
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(summary), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

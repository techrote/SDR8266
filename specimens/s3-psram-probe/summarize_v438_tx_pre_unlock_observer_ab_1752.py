#!/usr/bin/env python3
"""Strictly validate the two-board v4.38 observer A/B capture receipts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "evidence" / "physical" / "auxiliary"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v438_tx_pre_unlock_observer_ab_1752 as plan  # noqa: E402
import summarize_v432_pretx_rx_fifo_1752 as fifo  # noqa: E402

PROFILE = plan.PROFILE
IMAGE_NAME = (
    "s3-psram-spool-copybench-4.38.0-op651-tx-pre-unlock-observer-ab-1752-"
    "v3.16-control.bin"
)
BUILD_NAME = (
    "copybench-build-receipt-4.38.0-op651-tx-pre-unlock-observer-ab-1752-"
    "v3.16-control.json"
)
BASELINE_SHA256 = plan.RESTORE_SHA256
BASELINE_CRC32 = "76505282"
PREFIX_CRC32 = "76C6B656"
TARGET_651 = plan.TARGET_651
TARGET_652 = plan.TARGET_652
RUN_ROOTS = {
    "S3-A": "s3-psram-copybench-20261203-v438-tx-pre-unlock-observer-ab-1752-capture-attempt01-S3-A",
    "S3-B": "s3-psram-copybench-20261203-v438-tx-pre-unlock-observer-ab-1752-capture-attempt01-S3-B",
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
CELL_BY_NAME = {
    name: (history, repeat, observer)
    for board_cells in plan.SCHEDULES.values()
    for name, history, repeat, observer in board_cells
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
    require(isinstance(snapshot, dict), f"{label}: stage-{stage} sample absent")
    require(snapshot.get("valid") is True and
            snapshot.get("current_start_attempt") == 1752 and
            snapshot.get("completed_start_attempts_before") == 1751 and
            snapshot.get("sample_stage") == stage,
            f"{label}: stage-{stage} sample is invalid or misindexed")
    require(snapshot.get("rx_start_result") == 0,
            f"{label}: RX start failed by stage {stage}")
    if stage >= 2:
        require(snapshot.get("tx_start_result") == 0,
                f"{label}: TX start failed by stage {stage}")
    raw = snapshot.get("rx_fifo_status")
    require(type(raw) is int and 0 <= raw <= 0xFFFFFFFF,
            f"{label}: stage-{stage} FIFO status is not uint32")
    return {**snapshot, "rx_l1_fifo": fifo.decode_rx_l1_fifo_status(raw)}


def validate_disabled_stage3(snapshot: dict, label: str) -> dict:
    require(isinstance(snapshot, dict) and snapshot.get("valid") is False and
            snapshot.get("sample_stage") == 0 and
            snapshot.get("current_start_attempt") == 0 and
            snapshot.get("rx_fifo_status") == 0,
            f"{label}: disabled observer did not leave stage 3 unread")
    return snapshot


def expected_layout(layout: dict, label: str) -> None:
    require(layout.get("mapped_base_address") == "0x3c041c24" and
            layout.get("operation_651_address", "").lower() == TARGET_651 and
            layout.get("operation_652_address", "").lower() == TARGET_652 and
            layout.get("operation_651_rx_split") == [0, 1024, 28] and
            layout.get("operation_652_rx_split") == [4, 1024, 24] and
            layout.get("gap_before_operation_652_bytes") == 32 and
            layout.get("history_order") in ("head", "early", "late") and
            layout.get("radio_initialized") is False,
            f"{label}: live target differs from the two-board v4.38 calibration")


def load_cell(board_id: str, name: str, image_sha: str, build_sha: str) -> dict:
    history, repeat, observer = CELL_BY_NAME[name]
    root = EVIDENCE / RUN_ROOTS[board_id] / name
    run_path = root / "fixed-target-prefix-run.json"
    session_path = root / "session-summary.json"
    preflight_path = root / "pre-flash-baseline-check.json"
    candidate_path = root / "candidate-flash.json"
    restore_path = root / "restore-baseline.json"
    run = read_json(run_path)
    session = read_json(session_path)
    preflight = read_json(preflight_path)
    candidate = read_json(candidate_path)
    restore = read_json(restore_path)
    label = f"{board_id}/{name}"
    port = "COM16" if board_id == "S3-A" else "COM27"
    enabled = observer == "enabled"

    require(run.get("schema") == "s3-psram-op651-runtime-history-tx-pre-unlock-observer-ab-1752/1" and
            run.get("board_id") == board_id and run.get("port") == port,
            f"{label}: runner schema or enrolled board identity mismatch")
    require(run.get("profile") == PROFILE and
            run.get("image_sha256", "").upper() == image_sha and
            run.get("build_receipt_sha256", "").upper() == build_sha,
            f"{label}: firmware image/build identity mismatch")
    require(run.get("firmware_info", {}).get("radio_initialized") is False and
            "radio disabled" in run.get("radio_scope", "").lower(),
            f"{label}: radio-off state/scope was not verified")
    config = run.get("configuration") or {}
    require(config.get("history_order") == history and
            config.get("fixed_operation_652_address", "").lower() == TARGET_652 and
            config.get("tx_pre_unlock_observer") == observer,
            f"{label}: selected history, target, or observer arm mismatch")
    expected_ack = (
        "OP651TXPREUNLOCK OK enabled=" + ("1" if enabled else "0") +
        " applied_at_idle_install=1 radio_initialized=false"
    )
    require(run.get("operation_651_tx_pre_unlock_observer_ack") == expected_ack,
            f"{label}: exact idle-only observer acknowledgement mismatch")

    require(preflight.get("result") == "PASS_PREFLIGHT" and
            preflight.get("pre_flash_capability_mode") == "baseline" and
            preflight.get("pre_flash_status_verified") is True,
            f"{label}: enrolled radio-off preflight failed")
    require(candidate.get("result") == "PASS" and
            candidate.get("image_sha256", "").upper() == image_sha,
            f"{label}: v4.38 candidate flash verification failed")
    require(restore.get("result") == "PASS" and
            restore.get("image_sha256", "").upper() == BASELINE_SHA256 and
            restore.get("post_flash_status_verified") is True,
            f"{label}: baseline restore/radio verification failed")
    require(session.get("board_id") == board_id and session.get("cell") == name and
            session.get("candidate_image_sha256", "").upper() == image_sha and
            session.get("restore_image_sha256", "").upper() == BASELINE_SHA256 and
            session.get("candidate_flash_result") == "PASS" and
            session.get("restore_result") == "PASS" and
            session.get("restore_radio_off_verified") is True,
            f"{label}: wrapper receipt disagrees with candidate/restore receipts")

    layout = run.get("operation_651_layout") or {}
    expected_layout(layout, label)
    setup = run.get("setup") or {}
    require(setup.get("operations") == 653 and
            setup.get("destination_allocation_bytes") == 1197432 and
            setup.get("radio_initialized") is False,
            f"{label}: setup operation/allocation/radio state mismatch")

    gdma = get_gdma_snapshot(run, label)
    samples = {}
    for stage, field in SAMPLE_FIELDS.items():
        raw = gdma.get(field)
        if stage == 3 and not enabled:
            sample = validate_disabled_stage3(raw, label)
        else:
            sample = validate_sample(raw, stage, label)
        samples[str(stage)] = sample

    trials = run.get("trials") or []
    require(trials and trials[0].get("trial") == 0 and
            trials[0].get("result") == "PASS" and
            trials[0].get("actual_crc32") == BASELINE_CRC32 and
            trials[0].get("guards_ok") is True,
            f"{label}: deterministic baseline trial failed")

    mapped = next((trial for trial in trials if trial.get("trial") == 1), None)
    if history in ("early", "late"):
        require(run.get("result") == "PASS_PREFIX" and mapped is not None and
                mapped.get("result") == "PASS" and mapped.get("operations") == 653 and
                mapped.get("actual_crc32") == PREFIX_CRC32 and
                mapped.get("data_errors") == 0 and mapped.get("guards_ok") is True and
                mapped.get("prefix_canary_errors") == 0 and
                mapped.get("trailing_canary_errors") == 0 and
                session.get("result") == "PASS_PREFIX_RESTORED",
                f"{label}: expected intact 653-operation mapped prefix")
        require(run.get("device_completion_result") == "VERIFIED_PREFIX_THROUGH_OPERATION_652" and
                run.get("copy_integrity_result") == "PASS_PREFIX",
                f"{label}: prefix completion/integrity disposition mismatch")
        disposition = "PASS_PREFIX"
    else:
        error = run.get("device_error") or {}
        require(run.get("result") == "INCONCLUSIVE" and mapped is None and
                run.get("device_completion_result") == "DMA_COMPLETION_TIMEOUT_IN_PREFIX" and
                run.get("copy_integrity_result") == "INCONCLUSIVE" and
                error.get("operation_index") == 652 and
                error.get("application_callbacks") == 1751 and
                session.get("result") == "INCONCLUSIVE_RESTORED",
                f"{label}: head result differs from bounded operation-652 timeout")
        disposition = "INCONCLUSIVE"

    return {
        "board_id": board_id,
        "port": port,
        "cell": name,
        "history_order": history,
        "repeat": repeat,
        "observer": observer,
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
        "session_summary": session_path.relative_to(ROOT).as_posix(),
        "session_summary_sha256": sha256(session_path),
        "preflight_receipt": preflight_path.relative_to(ROOT).as_posix(),
        "candidate_receipt": candidate_path.relative_to(ROOT).as_posix(),
        "restore_receipt": restore_path.relative_to(ROOT).as_posix(),
        "uart_transcript": run.get("uart_transcript"),
    }


def fifo_signature(sample: dict) -> tuple[int, bool, bool]:
    value = sample["rx_l1_fifo"]
    return value["byte_count"], value["full"], value["empty"]


def compare_observer_pairs(cells: list[dict]) -> dict:
    by_key = {(cell["board_id"], cell["history_order"], cell["repeat"], cell["observer"]): cell
              for cell in cells}
    pair_rows = []
    equality = {str(stage): 0 for stage in (2, 4, 5, 6, 7)}
    outcomes_equal = 0
    stage3_signature_counts: dict[str, int] = {}
    for board in ("S3-A", "S3-B"):
        for history in ("head", "early", "late"):
            for repeat in (1, 2):
                off = by_key[(board, history, repeat, "disabled")]
                on = by_key[(board, history, repeat, "enabled")]
                require(off["disposition"] == on["disposition"],
                        f"{board}/{history}-r{repeat}: observer arm changed disposition")
                outcomes_equal += 1
                stage_matches = {}
                stages = {}
                for stage in (2, 4, 5, 6, 7):
                    a = off["fifo_samples"][str(stage)]
                    b = on["fifo_samples"][str(stage)]
                    sig_a = (a["rx_fifo_status"], a["sample_stage"], a["current_start_attempt"])
                    sig_b = (b["rx_fifo_status"], b["sample_stage"], b["current_start_attempt"])
                    equal = sig_a == sig_b
                    equality[str(stage)] += int(equal)
                    stage_matches[str(stage)] = equal
                    stages[str(stage)] = {
                        "disabled": fifo_signature(a),
                        "enabled": fifo_signature(b),
                    }
                s3_off = off["fifo_samples"]["3"]
                s3_on = on["fifo_samples"]["3"]
                require(s3_off.get("valid") is False and s3_on.get("valid") is True,
                        f"{board}/{history}-r{repeat}: stage-3 read does not match arm")
                sig3 = fifo_signature(s3_on)
                stage3_signature_counts[str(sig3)] = stage3_signature_counts.get(str(sig3), 0) + 1
                pair_rows.append({
                    "board_id": board,
                    "history_order": history,
                    "repeat": repeat,
                    "disabled_disposition": off["disposition"],
                    "enabled_disposition": on["disposition"],
                    "same_disposition": True,
                    "stage_3_disabled_unread": True,
                    "stage_3_enabled_fifo_signature": {
                        "byte_count": sig3[0], "full": sig3[1], "empty": sig3[2],
                    },
                    "stages_2_and_4_through_7_match": stage_matches,
                    "stage_signatures": stages,
                })
    require(len(pair_rows) == 12 and outcomes_equal == 12,
            "observer A/B matched-pair set is incomplete")
    return {
        "matched_pairs": len(pair_rows),
        "same_outcome_pairs": outcomes_equal,
        "exact_fifo_status_and_stage_match_counts": {
            stage: {"matches": count, "pairs": len(pair_rows)}
            for stage, count in equality.items()
        },
        "enabled_stage_3_fifo_signature_counts": stage3_signature_counts,
        "pairs": pair_rows,
        "interpretation_limit": (
            "The arm comparison establishes observed equality at the retained sample points for these 12 matched pairs. "
            "It does not establish that the extra MMIO read has zero timing effect between samples or prove a DMA cause."
        ),
    }


def compare_stage7_history(cells: list[dict]) -> dict:
    """Compare the full retained stage-7 register snapshots by history."""
    by_key = {(cell["board_id"], cell["history_order"], cell["repeat"], cell["observer"]): cell
              for cell in cells}
    comparison_counts = {"head_to_early": 0, "head_to_late": 0}
    difference_counts: dict[str, int] = {}
    examples = {}
    for board in ("S3-A", "S3-B"):
        for repeat in (1, 2):
            for observer in ("enabled", "disabled"):
                head = by_key[(board, "head", repeat, observer)]["fifo_samples"]["7"]
                require(head.get("valid") is True,
                        f"{board}/head-r{repeat}/{observer}: full stage-7 snapshot unavailable")
                for history in ("early", "late"):
                    other = by_key[(board, history, repeat, observer)]["fifo_samples"]["7"]
                    require(other.get("valid") is True,
                            f"{board}/{history}-r{repeat}/{observer}: full stage-7 snapshot unavailable")
                    raw_fields = (set(head) | set(other)) - {"rx_l1_fifo"}
                    differences = sorted(field for field in raw_fields
                                         if head.get(field) != other.get(field))
                    expected = ["rx_fifo_status"]
                    require(differences == expected,
                            f"{board}/{history}-r{repeat}/{observer}: stage-7 register difference set changed: {differences}")
                    key = f"head_to_{history}"
                    comparison_counts[key] += 1
                    difference_counts["rx_fifo_status"] = difference_counts.get("rx_fifo_status", 0) + 1
                    examples[key] = {
                        "head_raw": head["rx_fifo_status"],
                        "history_raw": other["rx_fifo_status"],
                        "head_fifo": fifo_signature(head),
                        "history_fifo": fifo_signature(other),
                    }
    return {
        "comparisons": sum(comparison_counts.values()),
        "comparisons_by_history": comparison_counts,
        "non_fifo_register_fields_identical": True,
        "only_differing_raw_register_field": "rx_fifo_status",
        "raw_register_difference_count": difference_counts,
        "representative_values": examples,
        "interpretation_limit": (
            "Stage 7 is the runner's immediate post-start register snapshot. Matching non-FIFO fields show no "
            "history-associated difference in those sampled fields; they do not rule out unsampled descriptor progress, "
            "later state changes, or a causal role for FIFO timing."
        ),
    }


def build_summary() -> dict:
    image = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / IMAGE_NAME
    build_path = ROOT / "specimens" / "s3-psram-probe" / "artifacts" / BUILD_NAME
    baseline = ROOT / "specimens" / "s3-rabbit-hole" / "artifacts" / "esp-sdr-iqtel2-quad-psram-0.1.0.bin"
    require(image.is_file() and build_path.is_file() and baseline.is_file(),
            "v4.38 image, receipt, or registered restoration image is absent")
    build = read_json(build_path)
    image_sha = sha256(image)
    build_sha = sha256(build_path)
    required_instrumentation = (
        "op651_runtime_history_window_tx_pre_unlock_observer_ab_1752_control_instrumentation",
        "op651_runtime_history_window_tx_pre_unlock_observer_ab_1752_compile_definition_verified",
    )
    require(build.get("sha256", "").upper() == image_sha and
            build.get("profile") == PROFILE and
            build.get("radio_initialization") == "absent" and
            all(build.get(field) is True for field in required_instrumentation),
            "v4.38 build receipt/image mismatch or radio initialization present")
    require(sha256(baseline) == BASELINE_SHA256,
            "registered radio-off IQTEL2 restoration image identity changed")

    cells = [load_cell(board, name, image_sha, build_sha)
             for board, schedule in plan.SCHEDULES.items()
             for name, *_ in schedule]
    require(len(cells) == 24 and
            {cell["layout"]["operation_652_address"].lower() for cell in cells} == {TARGET_652},
            "paired capture is incomplete or operation-652 target changed")
    require(all(cell["restore"] == "PASS" and cell["restore_radio_off_verified"]
                for cell in cells),
            "one or more capture cells lack verified radio-off restoration")

    pair_summary = compare_observer_pairs(cells)
    stage7_summary = compare_stage7_history(cells)
    disposition_counts = {
        status: sum(cell["disposition"] == status for cell in cells)
        for status in ("PASS_PREFIX", "INCONCLUSIVE")
    }
    mode_outcomes = {}
    mode_signatures = {}
    for history in ("head", "early", "late"):
        selected = [cell for cell in cells if cell["history_order"] == history]
        mode_outcomes[history] = {
            "cells": len(selected),
            "dispositions": {status: sum(cell["disposition"] == status for cell in selected)
                             for status in ("PASS_PREFIX", "INCONCLUSIVE")},
            "observer_enabled_disabled_outcomes_match": all(
                pair["same_disposition"] for pair in pair_summary["pairs"]
                if pair["history_order"] == history
            ),
        }
        stage_signatures = {}
        for stage in range(1, 8):
            valid = [cell for cell in selected
                     if cell["observer"] == ("enabled" if stage == 3 else "disabled") and
                     cell["fifo_samples"][str(stage)].get("valid") is True]
            stage_signatures[str(stage)] = sorted({fifo_signature(cell["fifo_samples"][str(stage)])
                                                    for cell in valid})
        mode_signatures[history] = stage_signatures

    pass_count = disposition_counts["PASS_PREFIX"]
    inconclusive_count = disposition_counts["INCONCLUSIVE"]
    calibration = plan.load_physical_target_calibration()
    require(calibration is not None,
            "both-board v4.38 setup-only target calibration evidence is absent")
    return {
        "schema": "sdr8266.s3-v438-runtime-history-tx-pre-unlock-observer-ab-1752-twenty-four-cell-summary.v1",
        "experiment": (
            "Same-image, counterbalanced observer A/B at operation 651: an optional RX INFIFO_STATUS read "
            "immediately before TX-channel unlock during start attempt 1752."
        ),
        "physical_disposition": (
            f"MIXED: {pass_count} PASS_PREFIX; {inconclusive_count} INCONCLUSIVE on bounded "
            "head-history operation-652 completion timeout; all 24 candidate flashes and radio-off restores PASS."
        ),
        "firmware_profile": PROFILE,
        "firmware_sha256": image_sha,
        "build_receipt_sha256": build_sha,
        "baseline_restore_sha256": BASELINE_SHA256,
        "baseline_crc32": BASELINE_CRC32,
        "verified_prefix_crc32": PREFIX_CRC32,
        "radio_scope": (
            "Radio initialization absent. No RF receive or transmit. Synthetic internal-memory-to-quad-PSRAM GDMA only."
        ),
        "boards": {"S3-A": {"port": "COM16", "cells": 12},
                   "S3-B": {"port": "COM27", "cells": 12}},
        "target_calibration": calibration,
        "counterbalanced_execution_order": {
            board: [name for name, *_ in schedule]
            for board, schedule in plan.SCHEDULES.items()
        },
        "mode_outcomes": mode_outcomes,
        "l1_fifo_signatures_by_history_and_stage_1_through_7": mode_signatures,
        "observer_pair_comparison": pair_summary,
        "stage7_history_register_comparison": stage7_summary,
        "stage_contract": {
            "attempt": 1752,
            "completed_attempts_before": 1751,
            "stage_2": "RX FIFO sample inside TX gdma_start critical section after the start request.",
            "stage_3": "Optional RX FIFO sample immediately before TX channel unlock; absent in disabled arm.",
            "stage_4": "RX FIFO sample after TX channel unlock, before gdma_start returns.",
            "stages_5_to_7": "Pre-return, caller-return, and after-both-starts-returned samples retained in both arms.",
        },
        "findings": [
            "The optional stage-3 read was valid in all 12 enabled capture cells and decoded to a 24-byte, full, non-empty RX L1 FIFO. The disabled arm left stage 3 unread in all 12 matched cells.",
            "At stages 2 and 4–7, the raw RX FIFO register value, stage index and attempt index matched exactly between enabled and disabled arms in all 12 matched pairs across both boards.",
            "The enabled and disabled arms had identical copy outcomes in all 12 matched pairs: all early/late cells passed the mapped 653-operation prefix; all head cells timed out at operation 652 after 1,751 callbacks.",
            "Across history windows, stage 4 was the first retained post-request sample with a head versus early/late FIFO signature difference: head 20 bytes/not-full; early and late 24 bytes/full. This is a temporal observation; asynchronous FIFO progress and observer timing prevent causal attribution.",
            "At the full post-start stage-7 snapshot, head versus early/late differed only in RX INFIFO_STATUS across all 16 board/repeat/observer/history comparisons; sampled FSM, interrupt, EOF descriptor, link-head, prefetch, parked, TX FIFO, and external-memory-reject fields were identical.",
        ],
        "limitations": [
            "Head-history copy integrity remains INCONCLUSIVE: the bounded timeout occurs at operation 652, so there is no mapped-prefix CRC or canary result.",
            "Equal sampled FIFO registers and outcomes do not prove that the additional MMIO read has no timing effect between observations.",
            "FIFO snapshots are asynchronous observations, not an atomic trace; stage boundaries do not establish a DMA failure mechanism.",
            "All results are radio-off memory-to-quad-PSRAM GDMA experiments, not RF acquisition, transmission, or SDR performance measurements.",
        ],
        "cells": cells,
    }


def render_markdown(summary: dict) -> str:
    rows = []
    for cell in summary["cells"]:
        samples = cell["fifo_samples"]

        def value(stage: int) -> str:
            sample = samples[str(stage)]
            if sample.get("valid") is not True:
                return "unread" if stage == 3 and cell["observer"] == "disabled" else "invalid"
            decoded = sample["rx_l1_fifo"]
            return f"{decoded['byte_count']}B/{'full' if decoded['full'] else 'not-full'}"

        crc = cell["mapped_trial"].get("actual_crc32") if cell["mapped_trial"] else "no mapped CRC"
        rows.append(
            f"| {cell['board_id']} | {cell['history_order']} r{cell['repeat']} | {cell['observer']} | "
            f"{value(2)} | {value(3)} | {value(4)} | {value(5)} | {value(6)} | {value(7)} | "
            f"{cell['disposition']} | {crc} | {cell['restore']} |"
        )
    comparison = summary["observer_pair_comparison"]
    counts = comparison["exact_fifo_status_and_stage_match_counts"]
    return f"""# v4.38 TX-pre-unlock observer A/B result

Profile: `{summary['firmware_profile']}`  
Image SHA-256: `{summary['firmware_sha256']}`  
Build receipt SHA-256: `{summary['build_receipt_sha256']}`

## Physical result

{summary['physical_disposition']}

Both boards passed setup-only calibration before DMA. The fixed target was operation 651 `{TARGET_651}` and operation 652 `{TARGET_652}`, with mapped base `0x3c041c24`, splits `[0, 1024, 28]` / `[4, 1024, 24]`, 32-byte gap, 653 mapped operations, and a 1,197,432-byte destination allocation. Each capture cell passed candidate-image verification and restored the enrolled radio-off IQTEL2 image.

| Board | History | Observer | Stage 2 | Stage 3 pre-unlock | Stage 4 post-unlock | Stage 5 pre-return | Stage 6 returned | Stage 7 after both | Copy result | Mapped CRC | Restore |
|---|---|---|---|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

## Findings

- The optional stage-3 read returned a full 24-byte FIFO signature in all 12 enabled cells. It was not issued in any disabled cell.
- Stages 2 and 4–7 matched exactly between enabled and disabled arms in **{counts['2']['matches']}/12, {counts['4']['matches']}/12, {counts['5']['matches']}/12, {counts['6']['matches']}/12, and {counts['7']['matches']}/12** paired cells, respectively.
- Copy outcomes matched in all 12 pairs. Early and late history passed the 653-operation mapped prefix; head history timed out at operation 652 after 1,751 callbacks for both observer states. Head copy integrity remains INCONCLUSIVE.
- Stage 4 is the first retained point where head differs from early/late: head reads 20 bytes/not-full; early and late read 24 bytes/full. The sample sequence is asynchronous and the extra read can alter timing, so this locates an observation boundary without proving cause.
- The full stage-7 post-start snapshots differed only in RX `INFIFO_STATUS` in all 16 head-versus-early/late comparisons. Sampled FSM, interrupt, EOF descriptor, software link-list head, prefetch, parked, TX FIFO, and external-memory-reject fields were identical; this does not rule out unobserved descriptor progress or later state changes.
- All 24 candidate flashes and baseline restores passed, with radio off verified. No RF receive or transmit occurred.

## Evidence and limits

The [JSON summary](s3-psram-copybench-20261203-v438-tx-pre-unlock-observer-ab-1752-confirmed-target-comparison.json) contains per-cell raw snapshots, receipt hashes, and links to preflight, candidate, restore, run, and session receipts. See the [v4.38 plan](../../offline/s3-psram-copybench-20261203-v438-tx-pre-unlock-observer-ab-1752-plan.md) and [v3.16 patch manifest](../../../specimens/s3-psram-probe/patches/gdma-transaction-geometry-v3.16-tx-pre-unlock-observer-ab-1752-manifest.json).

This experiment measures only a synthetic radio-off GDMA copy to quad PSRAM. FIFO reads are non-atomic relative to hardware progress. Equal samples do not prove that the added read has no timing effect between observations.
"""


def main() -> int:
    summary = build_summary()
    output = EVIDENCE / (
        "s3-psram-copybench-20261203-v438-tx-pre-unlock-observer-ab-1752-"
        "confirmed-target-comparison"
    )
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".md").write_text(render_markdown(summary), encoding="utf-8")
    print(output.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

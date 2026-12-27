#!/usr/bin/env python3
"""Receipt-validate and compare the radio-off v4.39 descriptor captures."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "evidence" / "physical" / "auxiliary"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v439_descriptor_ownership_1752 as plan  # noqa: E402

SCHEMA = "sdr8266.s3-v439-runtime-history-descriptor-ownership-1752-comparison.v1"
IMAGE_SHA256 = "AFE712D6BC0B2A1AAAA01FD8F12307B0F8602D2438B73275EEF668DB726392D8"
BASELINE_SHA256 = plan.RESTORE_SHA256
BASELINE_CRC32 = "76505282"
PREFIX_CRC32 = "76C6B656"
BUILD_RECEIPT = ROOT / "specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.39.0-descriptor-ownership-1752-v3.17-control.json"
IMAGE = plan.IMAGE
RUN_ROOTS = {
    "S3-A": "s3-psram-copybench-20261203-v439-descriptor-ownership-1752-capture-attempt01-S3-A",
    "S3-B": "s3-psram-copybench-20261203-v439-descriptor-ownership-1752-capture-attempt01-S3-B",
}
PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
GDMA_STATUS_FIELDS = (
    "fsm_state", "rx_link_parked", "tx_link_parked",
    "rx_prefetched_desc_addr", "tx_prefetched_desc_addr",
    "rx_current_link_head_addr", "tx_current_link_head_addr",
    "rx_pending_raw_intr_status", "tx_pending_raw_intr_status",
    "rx_live_success_eof_desc_addr", "tx_live_eof_desc_addr",
    "rx_live_fifo_status", "tx_live_fifo_status",
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def expected_layout(layout: dict, history: str, label: str) -> None:
    require(
        layout.get("mapped_base_address") == "0x3c041c24"
        and layout.get("operation_651_address", "").lower() == plan.TARGET_651
        and layout.get("operation_652_address", "").lower() == plan.TARGET_652
        and layout.get("operation_651_rx_split") == [0, 1024, 28]
        and layout.get("operation_652_rx_split") == [4, 1024, 24]
        and layout.get("gap_before_operation_652_bytes") == 32
        and layout.get("history_order") == history
        and layout.get("radio_initialized") is False,
        f"{label}: live operation-651 target/layout differs from preregistration",
    )


def descriptor_side(snapshot: dict, side: str, count: int, label: str) -> list[dict]:
    value = snapshot.get(side) or {}
    require(
        value.get("valid") is True
        and value.get("item_count") == count
        and value.get("stored_item_count") == count
        and value.get("truncated") is False
        and value.get("repeated_read_equal") is True
        and value.get("capture_error") == 0,
        f"{label}: {side} descriptor capture is invalid, incomplete, or errored",
    )
    passes = value.get("read_pass")
    require(
        isinstance(passes, list)
        and len(passes) == 2
        and all(isinstance(p, list) and len(p) == count for p in passes)
        and passes[0] == passes[1],
        f"{label}: {side} double-read payloads are absent or unequal",
    )
    for row in passes[0]:
        require(
            all(field in row for field in ("descriptor_address", "control_word", "buffer_address", "next_address")),
            f"{label}: {side} descriptor row is missing raw fields",
        )
    return passes[0]


def validate_snapshot(snapshot: dict, active: bool, label: str) -> dict:
    require(
        snapshot.get("valid") is True
        and snapshot.get("current_start_attempt") == 1752
        and snapshot.get("active_transaction") is active,
        f"{label}: descriptor snapshot validity/attempt/transaction state mismatch",
    )
    rx = descriptor_side(snapshot, "rx", 4, label)
    tx = descriptor_side(snapshot, "tx", 1, label)
    return {"rx": rx, "tx": tx}


def load_cell(board: str, name: str, history: str, repeat: int, build_sha: str) -> dict:
    root = EVIDENCE / RUN_ROOTS[board] / name
    run_path = root / "fixed-target-prefix-run.json"
    session_path = root / "session-summary.json"
    preflight_path = root / "pre-flash-baseline-check.json"
    candidate_path = root / "candidate-flash.json"
    restore_path = root / "restore-baseline.json"
    uart_path = root / "fixed-target-prefix-run.uart.jsonl"
    for required_path in (run_path, session_path, preflight_path, candidate_path, restore_path, uart_path):
        require(required_path.is_file(), f"{board}/{name}: required receipt missing: {required_path.name}")

    run = read_json(run_path)
    session = read_json(session_path)
    preflight = read_json(preflight_path)
    candidate = read_json(candidate_path)
    restore = read_json(restore_path)
    label = f"{board}/{name}"
    expected_result = "PASS_PREFIX" if history in ("early", "late") else "INCONCLUSIVE"
    expected_session_result = "PASS_PREFIX_RESTORED" if expected_result == "PASS_PREFIX" else "INCONCLUSIVE_RESTORED"

    require(
        session.get("schema") == "sdr8266.s3-v439-descriptor-ownership-1752-capture-cell.v1"
        and session.get("board_id") == board
        and session.get("cell") == name
        and session.get("history_window") == history
        and session.get("repeat") == repeat
        and session.get("result") == expected_session_result
        and session.get("candidate_profile") == plan.PROFILE
        and session.get("candidate_image_sha256", "").upper() == IMAGE_SHA256
        and session.get("restore_image_sha256", "").upper() == BASELINE_SHA256
        and session.get("candidate_flash_result") == "PASS"
        and session.get("restore_result") == "PASS"
        and session.get("restore_radio_off_verified") is True,
        f"{label}: wrapper receipt identity/result/restore mismatch",
    )
    require(
        session.get("prefix_receipt")
        and Path(session["prefix_receipt"]).resolve() == run_path.resolve()
        and session.get("restore_receipt")
        and Path(session["restore_receipt"]).resolve() == restore_path.resolve(),
        f"{label}: wrapper links do not identify the receipts in this cell directory",
    )
    require(
        preflight.get("result") == "PASS_PREFLIGHT"
        and preflight.get("board_id") == board
        and preflight.get("port") == PORTS[board]
        and preflight.get("pre_flash_capability_mode") == "baseline"
        and preflight.get("pre_flash_status_verified") is True,
        f"{label}: enrolled radio-off preflight did not pass",
    )
    require(
        candidate.get("result") == "PASS"
        and candidate.get("board_id") == board
        and candidate.get("port") == PORTS[board]
        and candidate.get("chip") == "ESP32-S3"
        and candidate.get("flash_bytes") == 4194304
        and candidate.get("image_sha256", "").upper() == IMAGE_SHA256
        and candidate.get("rom_identity_verified") is True
        and candidate.get("app_write_verified") is True
        and candidate.get("post_flash_status_verified") is True
        and "COPYBENCH_V4390_DESCRIPTOR_OWNERSHIP_1752_V317_CONTROL" in candidate.get("caps_reply", "")
        and f'"profile":"{plan.PROFILE}"' in candidate.get("info_reply", "")
        and "radio=off" in candidate.get("safeinfo_reply", ""),
        f"{label}: candidate image identity check failed",
    )
    require(
        restore.get("result") == "PASS"
        and restore.get("board_id") == board
        and restore.get("port") == PORTS[board]
        and restore.get("image_sha256", "").upper() == BASELINE_SHA256
        and restore.get("rom_identity_verified") is True
        and restore.get("app_write_verified") is True
        and restore.get("post_flash_status_verified") is True
        and "radio=off" in restore.get("safeinfo_reply", ""),
        f"{label}: enrolled IQTEL2 restore or radio-off check failed",
    )
    require(
        run.get("schema") == "s3-psram-op651-runtime-history-descriptor-ownership-1752/1"
        and run.get("board_id") == board
        and run.get("port") == PORTS[board]
        and run.get("profile") == plan.PROFILE
        and run.get("image_sha256", "").upper() == IMAGE_SHA256
        and run.get("build_receipt_sha256", "").upper() == build_sha
        and run.get("result") == expected_result
        and run.get("firmware_info", {}).get("radio_initialized") is False
        and str(run.get("safeinfo_before", "")).startswith("SAFEINFO radio=off")
        and str(run.get("safeinfo_after", "")).startswith("SAFEINFO radio=off")
        and "radio disabled" in run.get("radio_scope", "").lower()
        and "no rf" in run.get("radio_scope", "").lower(),
        f"{label}: runner schema, device, build, result, or radio scope mismatch",
    )
    config = run.get("configuration") or {}
    require(
        config.get("history_order") == history
        and config.get("fixed_operation_652_address", "").lower() == plan.TARGET_652
        and config.get("tx_pre_unlock_observer") == "disabled"
        and run.get("runtime_history_window_descriptor_ownership_1752_control") is True
        and run.get("operation_651_tx_pre_unlock_observer_ack")
        == "OP651TXPREUNLOCK OK enabled=0 applied_at_idle_install=1 radio_initialized=false",
        f"{label}: requested history/descriptor mode or radio-off observer disable ack mismatch",
    )
    expected_layout(run.get("operation_651_layout") or {}, history, label)
    setup = run.get("setup") or {}
    require(
        setup.get("operations") == 653
        and setup.get("destination_allocation_bytes") == 1197432
        and setup.get("radio_initialized") is False,
        f"{label}: setup geometry/radio state mismatch",
    )
    mapped_trial = next((t for t in (run.get("trials") or []) if t.get("trial") == 1), None)
    require(
        run.get("trials")
        and run["trials"][0].get("trial") == 0
        and run["trials"][0].get("result") == "PASS"
        and run["trials"][0].get("actual_crc32") == BASELINE_CRC32
        and run["trials"][0].get("guards_ok") is True,
        f"{label}: deterministic baseline copy did not pass",
    )

    if expected_result == "PASS_PREFIX":
        require(
            mapped_trial is not None
            and mapped_trial.get("result") == "PASS"
            and mapped_trial.get("operations") == 653
            and mapped_trial.get("actual_crc32") == PREFIX_CRC32
            and mapped_trial.get("data_errors") == 0
            and mapped_trial.get("guards_ok") is True
            and mapped_trial.get("prefix_canary_errors") == 0
            and mapped_trial.get("trailing_canary_errors") == 0
            and run.get("device_completion_result") == "VERIFIED_PREFIX_THROUGH_OPERATION_652"
            and run.get("copy_integrity_result") == "PASS_PREFIX",
            f"{label}: expected intact mapped-copy prefix was not verified",
        )
        gdma = mapped_trial.get("gdma_snapshot") or {}
        completed_source = gdma.get("completed_op652_descriptor_snapshot")
        active_source = gdma.get("active_descriptor_snapshot")
        disposition = "PASS_PREFIX"
        timeout = None
    else:
        error = run.get("device_error") or {}
        gdma = error.get("gdma_snapshot") or {}
        completed_source = gdma.get("completed_op652_descriptor_snapshot")
        active_source = gdma.get("active_descriptor_snapshot")
        require(
            mapped_trial is None
            and run.get("device_completion_result") == "DMA_COMPLETION_TIMEOUT_IN_PREFIX"
            and run.get("copy_integrity_result") == "INCONCLUSIVE"
            and error.get("operation_index") == 652
            and error.get("application_callbacks") == 1751
            and gdma.get("rx_normal_eof_count") == 1751
            and gdma.get("tx_eof_count") == 1751
            and gdma.get("rx_start_attempt_count") == 1752
            and gdma.get("tx_start_attempt_count") == 1752
            and gdma.get("rx_start_failure_count") == 0
            and gdma.get("tx_start_failure_count") == 0
            and gdma.get("rx_descriptor_error_count") == 0
            and gdma.get("tx_descriptor_error_count") == 0,
            f"{label}: head result differs from the registered operation-652 timeout",
        )
        disposition = "INCONCLUSIVE"
        timeout = error

    require(isinstance(completed_source, dict) and isinstance(active_source, dict),
            f"{label}: raw runner does not retain both descriptor snapshots")
    expected_completed_valid = expected_result == "PASS_PREFIX"
    if expected_completed_valid:
        completed = validate_snapshot(completed_source, False, label + "/completed")
        require(active_source.get("valid") is False, f"{label}: unexpected active snapshot on completion")
        active = None
    else:
        require(completed_source.get("valid") is False, f"{label}: head timeout fabricated a completed snapshot")
        completed = None
        active = validate_snapshot(active_source, True, label + "/active")

    wrapper_snapshots = session.get("descriptor_snapshots") or {}
    require(
        wrapper_snapshots.get("completed_op652") == completed_source
        and wrapper_snapshots.get("active") == active_source,
        f"{label}: wrapper descriptor snapshots differ from raw runner evidence",
    )
    return {
        "board_id": board,
        "port": PORTS[board],
        "cell": name,
        "history_window": history,
        "repeat": repeat,
        "disposition": disposition,
        "candidate_image_sha256": IMAGE_SHA256,
        "candidate_flash": "PASS",
        "preflight": "PASS_PREFLIGHT",
        "restore": "PASS",
        "restore_radio_off_verified": True,
        "mapped_prefix_crc32": mapped_trial.get("actual_crc32") if mapped_trial else None,
        "timeout": timeout,
        "descriptor_snapshot_kind": "completed_op652" if completed is not None else "active_at_timeout",
        "completed_descriptor_inventory": completed,
        "active_descriptor_inventory": active,
        "gdma_status": {key: gdma.get(key) for key in GDMA_STATUS_FIELDS},
        "run_receipt": run_path.relative_to(ROOT).as_posix(),
        "run_receipt_sha256": sha256(run_path),
        "session_summary": session_path.relative_to(ROOT).as_posix(),
        "session_summary_sha256": sha256(session_path),
        "uart_transcript": uart_path.relative_to(ROOT).as_posix(),
        "uart_transcript_sha256": sha256(uart_path),
        "candidate_receipt": candidate_path.relative_to(ROOT).as_posix(),
        "restore_receipt": restore_path.relative_to(ROOT).as_posix(),
    }


def topology(rows: list[dict]) -> list[dict]:
    return [
        {
            "descriptor_address": row["descriptor_address"].upper(),
            "buffer_address": row["buffer_address"].upper(),
            "next_address": row["next_address"].upper(),
        }
        for row in rows
    ]


def decode_dw0(control_word: str) -> dict:
    value = int(control_word, 16)
    return {
        "size_bytes": value & 0xFFF,
        "length_bytes": (value >> 12) & 0xFFF,
        "err_eof": bool((value >> 28) & 1),
        "suc_eof": bool((value >> 30) & 1),
        "owner": "DMA" if (value >> 31) & 1 else "CPU",
    }


def descriptor_control_comparison(cells: list[dict]) -> dict:
    passed = [c for c in cells if c["completed_descriptor_inventory"]]
    timed_out = [c for c in cells if c["active_descriptor_inventory"]]
    require(len(passed) == 8 and len(timed_out) == 4, "unexpected descriptor capture result counts")
    rows = []
    for side in ("rx", "tx"):
        count = 4 if side == "rx" else 1
        complete_values = set()
        active_values = set()
        for cell in passed:
            inv = cell["completed_descriptor_inventory"][side]
            require(len(inv) == count, f"{cell['board_id']}/{cell['cell']}: unexpected completed {side} count")
            complete_values.add(tuple((r["descriptor_address"], r["buffer_address"], r["next_address"], r["control_word"]) for r in inv))
        for cell in timed_out:
            inv = cell["active_descriptor_inventory"][side]
            require(len(inv) == count, f"{cell['board_id']}/{cell['cell']}: unexpected active {side} count")
            active_values.add(tuple((r["descriptor_address"], r["buffer_address"], r["next_address"], r["control_word"]) for r in inv))
        require(len(complete_values) == len(active_values) == 1,
                f"{side}: descriptor list differs within completion/timeout group")
        complete_rows = next(iter(complete_values))
        active_rows = next(iter(active_values))
        complete_topology = topology([dict(zip(("descriptor_address", "buffer_address", "next_address", "control_word"), row)) for row in complete_rows])
        active_topology = topology([dict(zip(("descriptor_address", "buffer_address", "next_address", "control_word"), row)) for row in active_rows])
        require(complete_topology == active_topology, f"{side}: descriptor address/buffer/link topology changes by state")
        for index, (completed, active) in enumerate(zip(complete_rows, active_rows)):
            completed_control = int(completed[3], 16)
            active_control = int(active[3], 16)
            rows.append({
                "side": side,
                "index": index,
                "descriptor_address": completed[0],
                "buffer_address": completed[1],
                "next_address": completed[2],
                "completed_control_word": completed[3],
                "active_control_word": active[3],
                "completed_dw0": decode_dw0(completed[3]),
                "active_dw0": decode_dw0(active[3]),
                "raw_control_xor": f"0x{completed_control ^ active_control:08X}",
                "completed_cells": len(passed),
                "active_timeout_cells": len(timed_out),
            })
    return {
        "completed_cells": len(passed),
        "active_timeout_cells": len(timed_out),
        "address_buffer_link_topology_identical": True,
        "descriptor_word_format": {
            "source": "pinned ESP-IDF v5.5.5 components/hal/include/hal/dma_types.h",
            "source_sha256": "29513EB49717FDA37F0693DDDCC958BB156CE16D1808FE129895F67D5445BCBF",
            "owner_bit": 31,
            "owner_values": {"0": "CPU", "1": "DMA"},
            "suc_eof_bit": 30,
            "err_eof_bit": 28,
            "size_bits": "11:0",
            "length_bits": "23:12",
        },
        "raw_control_word_comparisons": rows,
        "interpretation_limit": (
            "The pinned ESP-IDF descriptor definition decodes owner=0 as CPU and owner=1 as DMA. "
            "These remain sequential task-context descriptor reads: repeated equality does not freeze GDMA "
            "or make the snapshot atomic, and observed owner state at timeout does not establish why progress stopped."
        ),
    }


def gdma_status_comparison(cells: list[dict]) -> dict:
    completed = [c["gdma_status"] for c in cells if c["disposition"] == "PASS_PREFIX"]
    timed_out = [c["gdma_status"] for c in cells if c["disposition"] == "INCONCLUSIVE"]
    require(len(completed) == 8 and len(timed_out) == 4, "unexpected GDMA status comparison counts")
    require(all(s["fsm_state"] == 1 and s["rx_link_parked"] == 1 and s["tx_link_parked"] == 1
                for s in completed), "completed samples do not show idle/parked GDMA state")
    require(all(s["fsm_state"] == 3 and s["rx_link_parked"] == 0 and s["tx_link_parked"] == 1
                for s in timed_out), "head timeout samples do not show the repeated active-RX state")
    require(all(s["rx_prefetched_desc_addr"] == "0x0" and s["tx_prefetched_desc_addr"] == "0x0"
                for s in completed + timed_out), "prefetched descriptor address unexpectedly nonzero")
    return {
        "completed_cells": len(completed),
        "head_timeout_cells": len(timed_out),
        "driver_fsm": {
            "source": "pinned ESP-IDF v5.5.5 components/esp_hw_support/dma/esp_async_memcpy_priv.h",
            "source_sha256": "A34414E60D92B5C021D474C793814FE19D710577403B22400AA62B2009C3B3FB",
            "enum_values": {"0": "IDLE_WAIT", "1": "IDLE", "2": "RUN_WAIT", "3": "RUN"},
            "completed_value_counts": {"1/IDLE": len(completed)},
            "head_timeout_value_counts": {"3/RUN": len(timed_out)},
        },
        "descriptor_engine_park": {
            "source": "ESP-IDF GDMA LL gdma_ll_rx_is_desc_fsm_idle maps to INLINK_PARK; gdma_reg.h defines PARK=1 idle, 0 working",
            "completed_rx_parked": 8,
            "head_timeout_rx_parked": 0,
            "tx_parked_in_all_cells": 1,
        },
        "prefetched_desc_register": {
            "source": "gdma_ll_{rx,tx}_get_prefetched_desc_addr reads channel.in/out.dscr",
            "rx_value_counts": {"0x0": 12},
            "tx_value_counts": {"0x0": 12},
            "interpretation": "The full-address prefetch registers were zero in every v4.39 capture and do not identify the active descriptor here.",
        },
        "software_link_head": {
            "head_timeout_rx": sorted({s["rx_current_link_head_addr"] for s in timed_out}),
            "head_timeout_tx": sorted({s["tx_current_link_head_addr"] for s in timed_out}),
            "completed_rx": sorted({s["rx_current_link_head_addr"] for s in completed}),
            "completed_tx": sorted({s["tx_current_link_head_addr"] for s in completed}),
            "interpretation": "These fields come from gdma_link_get_head_addr(), software list metadata, not a hardware current-descriptor pointer.",
        },
        "last_success_eof_descriptor": {
            "completed_rx": sorted({s["rx_live_success_eof_desc_addr"] for s in completed}),
            "head_timeout_rx": sorted({s["rx_live_success_eof_desc_addr"] for s in timed_out}),
            "completed_tx": sorted({s["tx_live_eof_desc_addr"] for s in completed}),
            "head_timeout_tx": sorted({s["tx_live_eof_desc_addr"] for s in timed_out}),
            "interpretation": "Head values remain at the preceding operation's EOF descriptor; v4.39 did not expose the current inlink descriptor address.",
        },
        "next_missing_signal": {
            "registers": {
                "rx": "GDMA_IN_STATE_CH0_REG, channel offset +0x24",
                "tx": "GDMA_OUT_STATE_CH0_REG, channel offset +0x84",
            },
            "pinned_definition": "ESP-IDF v5.5.5 components/soc/esp32s3/register/soc/gdma_reg.h",
            "defined_field": "low 18 bits are documented as the current inlink/outlink descriptor address; upper state fields are reserved in this IDF definition",
            "capture": "Add read-only raw RX and TX channel state words beside the existing timeout status snapshot, then compare each defined 18-bit descriptor-address field with the captured list addresses. Do not decode reserved bits.",
        },
    }


def build_summary() -> dict:
    require(IMAGE.is_file() and sha256(IMAGE) == IMAGE_SHA256, "v4.39 candidate image hash mismatch")
    require(BUILD_RECEIPT.is_file(), "v4.39 build receipt is missing")
    image_sha = sha256(IMAGE)
    build_sha = sha256(BUILD_RECEIPT)
    build = read_json(BUILD_RECEIPT)
    require(
        build.get("profile") == plan.PROFILE
        and build.get("sha256", "").upper() == image_sha
        and build.get("radio_initialization") == "absent",
        "v4.39 build receipt does not identify the exact radio-off candidate image",
    )
    setup_plan = plan.build_plan()
    require(
        setup_plan["physical_target_calibration"].get("result") == "PASS_BOTH_BOARD_SETUP_ONLY_CALIBRATION",
        "both-board zero-DMA v4.39 setup calibration is not receipt-validated",
    )
    cells = [
        load_cell(board, name, history, repeat, build_sha)
        for board, schedule in plan.SCHEDULES.items()
        for name, history, repeat in schedule
    ]
    require(len(cells) == 12, "v4.39 campaign cell count mismatch")
    pass_count = sum(c["disposition"] == "PASS_PREFIX" for c in cells)
    inconclusive_count = sum(c["disposition"] == "INCONCLUSIVE" for c in cells)
    require(pass_count == 8 and inconclusive_count == 4, "v4.39 campaign result count mismatch")
    for board in PORTS:
        board_cells = [c for c in cells if c["board_id"] == board]
        require(len(board_cells) == 6 and all(c["restore_radio_off_verified"] for c in board_cells),
                f"{board}: incomplete or unrestored capture set")
    comparison = descriptor_control_comparison(cells)
    gdma_comparison = gdma_status_comparison(cells)
    return {
        "schema": SCHEMA,
        "experiment": "v4.39 operation-1752 RX/TX descriptor capture across head/early/late history windows",
        "created_by": "specimens/s3-psram-probe/summarize_v439_descriptor_ownership_1752.py",
        "image": IMAGE.relative_to(ROOT).as_posix(),
        "image_sha256": image_sha,
        "build_receipt": BUILD_RECEIPT.relative_to(ROOT).as_posix(),
        "build_receipt_sha256": build_sha,
        "profile": plan.PROFILE,
        "boards": [{"board_id": b, "port": PORTS[b]} for b in PORTS],
        "physical_target_calibration": setup_plan["physical_target_calibration"],
        "design": {
            "capture_cells": 12,
            "history_windows": ["head", "early", "late"],
            "repeats_per_board_history": 2,
            "fixed_operation_651": plan.TARGET_651,
            "fixed_operation_652": plan.TARGET_652,
            "radio_scope": "radio disabled; internal-memory-to-quad-PSRAM GDMA copy only; no RF receive or transmit",
        },
        "physical_disposition": "MIXED: 8 PASS_PREFIX_RESTORED; 4 INCONCLUSIVE_RESTORED",
        "copy_integrity": {
            "early_late": "8/8 mapped 653-operation prefixes passed CRC32 76C6B656 with zero data errors and intact guards/canaries",
            "head": "4/4 timed out at operation 652 after 1,751 callbacks; no mapped-prefix CRC/canary result; INCONCLUSIVE",
        },
        "restore": "12/12 enrolled IQTEL2 restores and post-restore radio-off checks passed",
        "descriptor_comparison": comparison,
        "gdma_status_comparison": gdma_comparison,
        "cells": cells,
        "conclusion": (
            "The same RX/TX descriptor addresses, buffers, and next links were recorded on both boards "
            "in every history/repeat. At operation 1752, successful early/late runs have a valid completed "
            "snapshot; head-history timeouts have a valid task-context active snapshot. ESP-IDF v5.5.5 "
            "decodes owner bit 31 as CPU=0/DMA=1: the active head snapshot retains DMA ownership on RX "
            "descriptors 1 and 2 and the TX descriptor, while the completed snapshot reports CPU ownership "
            "and RX success EOF on descriptor 2. The timeout snapshots also show driver FSM RUN and RX GDMA "
            "not parked, while completed snapshots are IDLE/parked. The v4.39 prefetched-descriptor registers "
            "are zero in all cells and the saved link-head values are software metadata; the current hardware "
            "descriptor remains unlocated. These observations describe state at capture, not why the operation-652 "
            "timeout occurred."
        ),
        "limitations": [
            "Repeated reads matched, but the snapshot is not atomic and does not freeze GDMA.",
            "Owner and EOF fields are decoded from the pinned ESP-IDF descriptor layout; they do not prove the DMA engine's causal failure mechanism.",
            "The saved GDMA prefetch registers are zero in all cells; software link heads are not hardware progress cursors.",
            "Head timeout cells have no completed operation-652 descriptor snapshot and no mapped-copy integrity result.",
            "No RF reception or transmission occurred.",
        ],
    }


def render_markdown(summary: dict, json_sha256: str) -> str:
    cell_rows = "\n".join(
        f"| {c['board_id']} / {c['port']} | {c['cell']} | {c['history_window']} | {c['disposition']} | "
        f"{c['descriptor_snapshot_kind']} | PASS |"
        for c in summary["cells"]
    )
    control_rows = "\n".join(
        f"| {r['side'].upper()} {r['index']} | {r['descriptor_address']} | {r['buffer_address']} | "
        f"{r['next_address']} | {r['completed_control_word']} | {r['completed_dw0']['owner']} | "
        f"{int(r['completed_dw0']['suc_eof'])} | {r['active_control_word']} | {r['active_dw0']['owner']} | "
        f"{int(r['active_dw0']['suc_eof'])} | {r['raw_control_xor']} |"
        for r in summary["descriptor_comparison"]["raw_control_word_comparisons"]
    )
    gdma = summary["gdma_status_comparison"]
    return f"""# ESP32-S3 v4.39 operation-1752 descriptor capture comparison

**Disposition:** {summary['physical_disposition']}. Both boards used the same radio-off v4.39 image (`{summary['image_sha256']}`). All 12 per-cell restores and radio-off checks passed. No RF receive or transmit occurred.

## Physical result

The 8 early/late cells passed all 653 mapped operations with CRC32 `76C6B656`, zero data errors and intact guards/canaries. The 4 head-history cells timed out at operation 652 after 1,751 RX and TX EOF callbacks out of 1,752 starts. They have no mapped-prefix CRC/canary result and remain **INCONCLUSIVE** for copy integrity.

| Board | Cell | History | Copy result | Snapshot captured | Restore |
|---|---|---|---|---|---|
{cell_rows}

## Descriptor comparison

The completed snapshots are captured after normal RX EOF and before descriptor reuse. The head timeout snapshots are task-context active reads made when GDMA statistics are requested. All snapshots contain four RX descriptors and one TX descriptor; the two sequential read passes matched, each reports zero capture errors, and no list was truncated.

Across both boards, repeats, and history windows, descriptor addresses, buffer addresses and next links match exactly. The raw control words differ between the successful completed snapshots and the active head-timeout snapshots:

| Direction/index | Descriptor | Buffer | Next | Completed control | Owner | suc_eof | Active control | Owner | suc_eof | XOR |
|---|---|---|---|---|---|---:|---|---|---:|---|
{control_rows}

ESP-IDF v5.5.5 `dma_types.h` defines descriptor `dw0` owner bit 31 as CPU=0/DMA=1 and success-EOF bit 30. In all 4 active head snapshots, RX descriptor 0 is CPU-owned while RX descriptors 1 and 2 and the TX descriptor are DMA-owned; the RX tail descriptor has not set `suc_eof`. In all 8 completed snapshots, RX/TX descriptors are CPU-owned and the RX tail descriptor has `suc_eof` set. This state is consistent with an attempt that has not reached normal completion, but the reads are task-context and not atomic: they do not freeze GDMA, establish the exact point of hardware progress, or explain why operation 652 stopped advancing.

The independent async-memcpy driver snapshot also matches this split: the driver FSM is `RUN` (value 3) and RX descriptor engine is not parked in 4/4 head timeouts; it is `IDLE` (value 1) and parked in 8/8 completed runs. TX is parked in all 12. The existing `in.dscr`/`out.dscr` prefetch fields are zero in every cell, and the link-head values are software list metadata. The v4.39 receipts therefore still do not locate the current hardware descriptor. The ESP32-S3 GDMA RX `IN_STATE` (+`0x24`) and TX `OUT_STATE` (+`0x84`) are the narrow next candidates: their low 18 bits are documented as the current inlink/outlink descriptor address; the upper state fields are reserved in the pinned IDF definition.

## Build, target and safety scope

- Candidate: [`{summary['image']}`](../../../{summary['image']})
- Build receipt: [`{summary['build_receipt']}`](../../../{summary['build_receipt']})
- Image SHA-256: `{summary['image_sha256']}`
- Build receipt SHA-256: `{summary['build_receipt_sha256']}`
- ESP-IDF: pinned v5.5.5; patch v3.17. Descriptor `dw0` definition SHA-256: `29513EB49717FDA37F0693DDDCC958BB156CE16D1808FE129895F67D5445BCBF`.
- Target: operation 651 `{plan.TARGET_651}`, operation 652 `{plan.TARGET_652}`, mapped base `0x3c041c24`, split/gap geometry preregistered and recalibrated on both boards.
- Workload: internal-memory-to-quad-PSRAM GDMA memory copy. Radio initialization is absent.
- Restore: enrolled IQTEL2 baseline reinstalled and radio-off state verified after each of 12 cells.

Per-cell UART transcripts, run receipts, flash receipts, session summaries and restore receipts are linked in the JSON comparison record. JSON report SHA-256: `{json_sha256}`.

## Evidence-scoped conclusion

The descriptor topology was reproducible across boards and cells. Owner state, driver FSM, RX park state, and EOF pointers all separate completed operations from head timeouts, while `in.dscr`/`out.dscr` remain zero and the software list head cannot locate progress. The missing signal is now specific: raw RX `IN_STATE` (+`0x24`) and TX `OUT_STATE` (+`0x84`), preserving the documented current-descriptor address field without decoding reserved bits. Add those reads beside the existing timeout snapshot, then repeat the counterbalanced radio-off cells. The current captures remain task-context and non-atomic; they do not establish the cause of the stall.
"""


def main() -> int:
    summary = build_summary()
    outbase = EVIDENCE / "s3-psram-copybench-20261203-v439-descriptor-ownership-1752-confirmed-target-comparison"
    outbase.parent.mkdir(parents=True, exist_ok=True)
    json_path = outbase.with_suffix(".json")
    md_path = outbase.with_suffix(".md")
    json_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    json_hash = sha256(json_path)
    md_path.write_text(render_markdown(summary, json_hash), encoding="utf-8")
    print(f"validated {len(summary['cells'])} cells: {summary['physical_disposition']}")
    print(f"JSON SHA-256 {json_hash}")
    print(md_path.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

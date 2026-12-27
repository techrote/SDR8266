#!/usr/bin/env python3
"""Receipt-validate the radio-off v4.40.1 GDMA state-register capture campaign."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "evidence" / "physical" / "auxiliary"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_v440_state_registers_1752 as plan  # noqa: E402

SCHEMA = "sdr8266.s3-v440-runtime-history-state-registers-1752-comparison.v1"
IMAGE_SHA256 = "D9B8EEF6E732D2004A89DD23A1294C78CD88B0E7FC725F8FAF1072847E6FE737"
BASELINE_SHA256 = plan.RESTORE_SHA256
BASELINE_CRC32 = "76505282"
PREFIX_CRC32 = "76C6B656"
BUILD_RECEIPT = ROOT / "specimens/s3-psram-probe/artifacts/copybench-build-receipt-4.40.1-state-registers-1752-compact-caps-v3.18-control.json"
IMAGE = plan.IMAGE
RUN_ROOTS = {
    "S3-A": "s3-psram-copybench-20261203-v440-state-registers-1752-capture-attempt01-S3-A",
    "S3-B": "s3-psram-copybench-20261203-v440-state-registers-1752-capture-attempt01-S3-B",
}
PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
DESCRIPTOR_SIDES = ("rx", "tx")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def validate_state_register_snapshot(snapshot: dict, label: str) -> dict:
    require(
        isinstance(snapshot, dict) and snapshot.get("snapshot_error") == 0,
        f"{label}: GDMA task-context snapshot is missing or reports an error",
    )
    decoded = {}
    for direction in DESCRIPTOR_SIDES:
        raw_text = snapshot.get(f"{direction}_state_register_raw")
        low18_text = snapshot.get(f"{direction}_state_desc_addr_low18")
        require(
            isinstance(raw_text, str) and raw_text.startswith("0x")
            and isinstance(low18_text, str) and low18_text.startswith("0x"),
            f"{label}: {direction.upper()} raw state word or decoded low18 field is missing",
        )
        try:
            raw = int(raw_text[2:], 16)
            low18 = int(low18_text[2:], 16)
        except ValueError as exc:
            raise ValueError(f"{label}: {direction.upper()} state fields are not hexadecimal") from exc
        require(
            0 <= raw <= 0xFFFFFFFF and low18 == (raw & 0x3FFFF),
            f"{label}: {direction.upper()} low18 decode disagrees with its raw state word",
        )
        decoded[direction] = {"raw": f"0x{raw:08X}", "current_descriptor_addr_low18": f"0x{low18:05X}"}
    return decoded


def descriptor_inventory(snapshot: dict, active: bool, label: str) -> dict:
    require(
        isinstance(snapshot, dict)
        and snapshot.get("valid") is True
        and snapshot.get("current_start_attempt") == 1752
        and snapshot.get("active_transaction") is active,
        f"{label}: descriptor snapshot state or start-attempt index is invalid",
    )
    result = {}
    for direction, expected_count in (("rx", 4), ("tx", 1)):
        side = snapshot.get(direction) or {}
        passes = side.get("read_pass")
        require(
            side.get("valid") is True
            and side.get("item_count") == expected_count
            and side.get("stored_item_count") == expected_count
            and side.get("truncated") is False
            and side.get("repeated_read_equal") is True
            and side.get("capture_error") == 0
            and isinstance(passes, list) and len(passes) == 2
            and all(isinstance(rows, list) and len(rows) == expected_count for rows in passes)
            and passes[0] == passes[1],
            f"{label}: {direction.upper()} descriptor snapshot is incomplete or unequal",
        )
        for row in passes[0]:
            require(
                all(key in row for key in ("descriptor_address", "control_word", "buffer_address", "next_address")),
                f"{label}: {direction.upper()} descriptor row lacks raw address/control fields",
            )
        result[direction] = passes[0]
    return result


def _expected_layout(layout: dict, history: str, label: str) -> None:
    require(
        layout.get("mapped_base_address") == "0x3c041c24"
        and str(layout.get("operation_651_address", "")).lower() == plan.TARGET_651
        and str(layout.get("operation_652_address", "")).lower() == plan.TARGET_652
        and layout.get("operation_651_rx_split") == [0, 1024, 28]
        and layout.get("operation_652_rx_split") == [4, 1024, 24]
        and layout.get("gap_before_operation_652_bytes") == 32
        and layout.get("history_order") == history
        and layout.get("radio_initialized") is False,
        f"{label}: live target/layout differs from the preregistration",
    )


def _validate_cell(board: str, name: str, history: str, repeat: int, build_sha: str) -> dict:
    root = EVIDENCE / RUN_ROOTS[board] / name
    files = {
        "run": root / "fixed-target-prefix-run.json",
        "session": root / "session-summary.json",
        "preflight": root / "pre-flash-baseline-check.json",
        "candidate": root / "candidate-flash.json",
        "restore": root / "restore-baseline.json",
        "uart": root / "fixed-target-prefix-run.uart.jsonl",
    }
    for key, path in files.items():
        require(path.is_file(), f"{board}/{name}: required {key} evidence is missing")
    run, session, preflight, candidate, restore = (
        read_json(files[key]) for key in ("run", "session", "preflight", "candidate", "restore")
    )
    label = f"{board}/{name}"
    disposition = run.get("result")
    require(disposition in {"PASS_PREFIX", "INCONCLUSIVE"}, f"{label}: unexpected runner disposition")
    expected_wrapper = "PASS_PREFIX_RESTORED" if disposition == "PASS_PREFIX" else "INCONCLUSIVE_RESTORED"
    require(
        session.get("schema") == "sdr8266.s3-v440-state-registers-1752-capture-cell.v1"
        and session.get("board_id") == board
        and session.get("cell") == name
        and session.get("history_window") == history
        and session.get("repeat") == repeat
        and session.get("result") == expected_wrapper
        and session.get("candidate_profile") == plan.PROFILE
        and str(session.get("candidate_image_sha256", "")).upper() == IMAGE_SHA256
        and str(session.get("restore_image_sha256", "")).upper() == BASELINE_SHA256
        and session.get("candidate_flash_result") == "PASS"
        and session.get("restore_result") == "PASS"
        and session.get("restore_radio_off_verified") is True,
        f"{label}: wrapper identity, disposition, or radio-off restore mismatch",
    )
    require(
        Path(session.get("prefix_receipt", "")).resolve() == files["run"].resolve()
        and Path(session.get("restore_receipt", "")).resolve() == files["restore"].resolve(),
        f"{label}: wrapper receipt links do not identify this cell's raw evidence",
    )
    require(
        preflight.get("result") == "PASS_PREFLIGHT"
        and preflight.get("board_id") == board
        and preflight.get("port") == PORTS[board]
        and preflight.get("pre_flash_capability_mode") == "baseline"
        and preflight.get("pre_flash_status_verified") is True,
        f"{label}: enrolled radio-off baseline preflight did not pass",
    )
    require(
        candidate.get("result") == "PASS"
        and candidate.get("board_id") == board
        and candidate.get("port") == PORTS[board]
        and candidate.get("chip") == "ESP32-S3"
        and candidate.get("flash_bytes") == 4194304
        and str(candidate.get("image_sha256", "")).upper() == IMAGE_SHA256
        and candidate.get("rom_identity_verified") is True
        and candidate.get("app_write_verified") is True
        and candidate.get("post_flash_status_verified") is True
        and "COPYBENCH_V4401_GDMA_STATE_REGISTERS_1752_V318_COMPACT_CAPS" in candidate.get("caps_reply", "")
        and f'"profile":"{plan.PROFILE}"' in candidate.get("info_reply", "")
        and "radio=off" in candidate.get("safeinfo_reply", ""),
        f"{label}: exact candidate firmware identity was not verified",
    )
    require(
        restore.get("result") == "PASS"
        and restore.get("board_id") == board
        and restore.get("port") == PORTS[board]
        and str(restore.get("image_sha256", "")).upper() == BASELINE_SHA256
        and restore.get("rom_identity_verified") is True
        and restore.get("app_write_verified") is True
        and restore.get("post_flash_status_verified") is True
        and "radio=off" in restore.get("safeinfo_reply", ""),
        f"{label}: enrolled IQTEL2 restore or radio-off verification failed",
    )
    require(
        run.get("schema") == "s3-psram-op651-runtime-history-state-registers-1752/1"
        and run.get("board_id") == board
        and run.get("port") == PORTS[board]
        and run.get("profile") == plan.PROFILE
        and str(run.get("image_sha256", "")).upper() == IMAGE_SHA256
        and str(run.get("build_receipt_sha256", "")).upper() == build_sha
        and run.get("runtime_history_window_state_registers_1752_control") is True
        and run.get("operation_651_tx_pre_unlock_observer_ack")
        == "OP651TXPREUNLOCK OK enabled=0 applied_at_idle_install=1 radio_initialized=false"
        and run.get("firmware_info", {}).get("radio_initialized") is False
        and str(run.get("safeinfo_before", "")).startswith("SAFEINFO radio=off")
        and str(run.get("safeinfo_after", "")).startswith("SAFEINFO radio=off")
        and "radio disabled" in run.get("radio_scope", "").lower()
        and "no rf" in run.get("radio_scope", "").lower(),
        f"{label}: runner identity, instrumentation, observer control, or radio scope mismatch",
    )
    config = run.get("configuration") or {}
    require(
        config.get("history_order") == history
        and str(config.get("fixed_operation_652_address", "")).lower() == plan.TARGET_652
        and config.get("tx_pre_unlock_observer") == "disabled",
        f"{label}: requested history/target/observer configuration mismatch",
    )
    _expected_layout(run.get("operation_651_layout") or {}, history, label)
    setup = run.get("setup") or {}
    require(
        setup.get("operations") == 653
        and setup.get("destination_allocation_bytes") == 1197432
        and setup.get("radio_initialized") is False,
        f"{label}: setup geometry or radio state mismatch",
    )

    trials = run.get("trials") or []
    require(
        len(trials) == (2 if disposition == "PASS_PREFIX" else 1)
        and trials[0].get("trial") == 0
        and trials[0].get("result") == "PASS"
        and trials[0].get("actual_crc32") == BASELINE_CRC32
        and trials[0].get("guards_ok") is True,
        f"{label}: deterministic baseline trial did not pass",
    )
    if disposition == "PASS_PREFIX":
        mapped = trials[1]
        require(
            mapped.get("trial") == 1
            and mapped.get("result") == "PASS"
            and mapped.get("operations") == 653
            and mapped.get("actual_crc32") == PREFIX_CRC32
            and mapped.get("data_errors") == 0
            and mapped.get("guards_ok") is True
            and mapped.get("prefix_canary_errors") == 0
            and mapped.get("trailing_canary_errors") == 0
            and run.get("device_completion_result") == "VERIFIED_PREFIX_THROUGH_OPERATION_652"
            and run.get("copy_integrity_result") == "PASS_PREFIX",
            f"{label}: intact mapped-copy prefix was not verified",
        )
        gdma = mapped.get("gdma_snapshot") or {}
        completed_source = gdma.get("completed_op652_descriptor_snapshot")
        active_source = gdma.get("active_descriptor_snapshot")
        if active_source is not None:
            require(active_source.get("valid") is False, f"{label}: completion has an active snapshot")
        active = None
        completed = descriptor_inventory(completed_source, False, label + "/completed")
        timeout = None
    else:
        mapped = None
        error = run.get("device_error") or {}
        gdma = error.get("gdma_snapshot") or {}
        completed_source = gdma.get("completed_op652_descriptor_snapshot")
        active_source = gdma.get("active_descriptor_snapshot")
        require(
            run.get("device_completion_result") == "DMA_COMPLETION_TIMEOUT_IN_PREFIX"
            and run.get("copy_integrity_result") == "INCONCLUSIVE"
            and error.get("stage") == "dma_completion_timeout"
            and error.get("trial") == 1
            and isinstance(error.get("operation_index"), int),
            f"{label}: timeout did not occur during the bounded mapped-prefix operation",
        )
        require(
            isinstance(completed_source, dict) and completed_source.get("valid") is False,
            f"{label}: timeout fabricated a completed descriptor snapshot",
        )
        completed = None
        active = descriptor_inventory(active_source, True, label + "/active")
        timeout = error

    state = validate_state_register_snapshot(gdma, label)
    require(
        session.get("descriptor_snapshots", {}).get("completed_op652") == completed_source
        and session.get("descriptor_snapshots", {}).get("active") == active_source,
        f"{label}: wrapper descriptor snapshots differ from raw runner evidence",
    )
    addresses = {
        direction: [int(row["descriptor_address"], 16) & 0x3FFFF for row in rows]
        for direction, rows in (active or completed).items()
    }
    membership = {
        direction: int(state[direction]["current_descriptor_addr_low18"], 16) in addresses[direction]
        for direction in DESCRIPTOR_SIDES
    }
    return {
        "board_id": board,
        "port": PORTS[board],
        "cell": name,
        "history_window": history,
        "repeat": repeat,
        "disposition": disposition,
        "candidate_image_sha256": IMAGE_SHA256,
        "preflight": "PASS_PREFLIGHT",
        "candidate_flash": "PASS",
        "restore": "PASS",
        "restore_radio_off_verified": True,
        "mapped_prefix_crc32": mapped.get("actual_crc32") if mapped else None,
        "timeout_operation_index": timeout.get("operation_index") if timeout else None,
        "descriptor_snapshot_kind": "completed_op652" if completed is not None else "active_at_timeout",
        "state_registers": state,
        "state_address_matches_descriptor_inventory": membership,
        "gdma_status": {
            key: gdma.get(key) for key in (
                "fsm_state", "rx_link_parked", "tx_link_parked",
                "rx_prefetched_desc_addr", "tx_prefetched_desc_addr",
                "rx_current_link_head_addr", "tx_current_link_head_addr",
            )
        },
        "run_receipt": files["run"].relative_to(ROOT).as_posix(),
        "run_receipt_sha256": sha256(files["run"]),
        "session_summary": files["session"].relative_to(ROOT).as_posix(),
        "session_summary_sha256": sha256(files["session"]),
        "uart_transcript": files["uart"].relative_to(ROOT).as_posix(),
        "uart_transcript_sha256": sha256(files["uart"]),
        "candidate_receipt": files["candidate"].relative_to(ROOT).as_posix(),
        "restore_receipt": files["restore"].relative_to(ROOT).as_posix(),
    }


def _distribution(cells: list[dict], key: str) -> dict[str, int]:
    return dict(sorted(Counter(cell[key] for cell in cells).items()))


def build_summary() -> dict:
    require(IMAGE.is_file() and BUILD_RECEIPT.is_file(), "exact v4.40 image/build receipt is missing")
    require(sha256(IMAGE) == IMAGE_SHA256, "v4.40 firmware image hash changed")
    build = read_json(BUILD_RECEIPT)
    require(
        build.get("profile") == plan.PROFILE
        and build.get("radio_initialization") == "absent"
        and build.get("op651_runtime_history_window_state_registers_1752_control_instrumentation") is True
        and build.get("op651_runtime_history_window_state_registers_1752_compile_definition_verified") is True,
        "v4.40 build receipt is not the exact radio-off state-register specimen",
    )
    build_sha = sha256(BUILD_RECEIPT)
    cells = [
        _validate_cell(board, name, history, repeat, build_sha)
        for board, schedule in plan.SCHEDULES.items()
        for name, history, repeat in schedule
    ]
    counts = Counter(cell["disposition"] for cell in cells)
    require(len(cells) == 12 and sum(counts.values()) == 12, "capture schedule did not produce 12 validated cells")
    passed = counts["PASS_PREFIX"]
    inconclusive = counts["INCONCLUSIVE"]
    disposition = (
        f"MIXED: {passed} PASS_PREFIX_RESTORED; {inconclusive} INCONCLUSIVE_RESTORED"
        if passed and inconclusive
        else f"{passed} PASS_PREFIX_RESTORED"
        if passed
        else f"{inconclusive} INCONCLUSIVE_RESTORED"
    )
    address_membership = {
        direction: all(cell["state_address_matches_descriptor_inventory"][direction]
                       for cell in cells if cell["disposition"] == "INCONCLUSIVE")
        for direction in DESCRIPTOR_SIDES
    }
    return {
        "schema": SCHEMA,
        "candidate_profile": plan.PROFILE,
        "image": IMAGE.relative_to(ROOT).as_posix(),
        "image_sha256": IMAGE_SHA256,
        "build_receipt": BUILD_RECEIPT.relative_to(ROOT).as_posix(),
        "build_receipt_sha256": build_sha,
        "idf_commit": build.get("idf_commit"),
        "physical_disposition": disposition,
        "cell_counts": dict(sorted(counts.items())),
        "capture_cells": len(cells),
        "boards": [
            {
                "board_id": board,
                "cells": sum(cell["board_id"] == board for cell in cells),
                "pass_prefix": sum(cell["board_id"] == board and cell["disposition"] == "PASS_PREFIX" for cell in cells),
                "inconclusive": sum(cell["board_id"] == board and cell["disposition"] == "INCONCLUSIVE" for cell in cells),
            }
            for board in plan.SCHEDULES
        ],
        "state_register_comparison": {
            "rx_raw_word_counts": dict(sorted(Counter(c["state_registers"]["rx"]["raw"] for c in cells).items())),
            "tx_raw_word_counts": dict(sorted(Counter(c["state_registers"]["tx"]["raw"] for c in cells).items())),
            "rx_current_descriptor_low18_counts": dict(sorted(Counter(c["state_registers"]["rx"]["current_descriptor_addr_low18"] for c in cells).items())),
            "tx_current_descriptor_low18_counts": dict(sorted(Counter(c["state_registers"]["tx"]["current_descriptor_addr_low18"] for c in cells).items())),
            "timeout_address_matches_descriptor_inventory": address_membership,
            "interpretation_limit": (
                "Only bits 17:0 are interpreted as the current descriptor address, per the pinned GDMA register definition. "
                "Upper raw-word fields are retained and reserved fields are not interpreted. Reads are task-context, "
                "best-effort snapshots; they do not freeze GDMA or prove why progress stopped."
            ),
        },
        "cells": cells,
        "radio_scope": "radio initialization absent; no RF receive or transmit; internal-memory-to-quad-PSRAM GDMA only",
    }


def render_markdown(summary: dict, json_hash: str) -> str:
    rows = "\n".join(
        f"| {c['board_id']} | {c['cell']} | {c['history_window']} | {c['disposition']} | "
        f"{c['state_registers']['rx']['raw']} | {c['state_registers']['rx']['current_descriptor_addr_low18']} | "
        f"{c['state_registers']['tx']['raw']} | {c['state_registers']['tx']['current_descriptor_addr_low18']} | "
        f"{c['state_address_matches_descriptor_inventory']['rx']} / {c['state_address_matches_descriptor_inventory']['tx']} |"
        for c in summary["cells"]
    )
    comparison = summary["state_register_comparison"]
    return f"""# v4.40 operation-1752 GDMA state-register comparison

## Result

- Physical disposition: **{summary['physical_disposition']}** across {summary['capture_cells']} validated cells.
- Candidate image SHA-256: `{summary['image_sha256']}`.
- Build receipt SHA-256: `{summary['build_receipt_sha256']}`.
- Radio scope: {summary['radio_scope']}.
- Every cell restored the enrolled radio-off IQTEL2 image and verified radio off.

## State-register evidence

Each trial/timeout receipt retains the complete RX `IN_STATE` and TX `OUT_STATE` words. Only bits 17:0 are decoded as the current descriptor address; upper fields remain raw and are not interpreted. The active timeout snapshot is collected in task context and does not freeze GDMA. A low18 value's match to a descriptor inventory is reported as an observation, not as proof of atomic ownership.

| Board | Cell | History | Result | RX raw | RX current descriptor low18 | TX raw | TX current descriptor low18 | Timeout address in descriptor list RX / TX |
|---|---|---|---|---|---|---|---|---|
{rows}

## Interpretation

- Timeout address inventory matches: RX `{comparison['timeout_address_matches_descriptor_inventory']['rx']}`, TX `{comparison['timeout_address_matches_descriptor_inventory']['tx']}`.
- RX low18 counts: `{comparison['rx_current_descriptor_low18_counts']}`.
- TX low18 counts: `{comparison['tx_current_descriptor_low18_counts']}`.
- The raw fields, acquisition snapshots and restoration receipts are linked in the JSON comparison artifact.
- This remains a radio-off internal-memory-to-quad-PSRAM copy experiment. It is not RF acquisition evidence.

JSON report SHA-256: `{json_hash}`.
"""


def main() -> int:
    summary = build_summary()
    outbase = EVIDENCE / "s3-psram-copybench-20261203-v440-state-registers-1752-confirmed-target-comparison"
    outbase.parent.mkdir(parents=True, exist_ok=True)
    json_path = outbase.with_suffix(".json")
    markdown_path = outbase.with_suffix(".md")
    json_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    json_hash = sha256(json_path)
    markdown_path.write_text(render_markdown(summary, json_hash) + "\n", encoding="utf-8")
    print(f"validated {summary['capture_cells']} cells: {summary['physical_disposition']}")
    print(f"JSON SHA-256 {json_hash}")
    print(markdown_path.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

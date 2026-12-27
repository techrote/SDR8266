#!/usr/bin/env python3
"""Revalidate a captured v4.0 canary-followed-by-mapped-timeout UART run.

This narrowly scoped offline path preserves the original live-run receipt,
which may contain a host parser failure, and writes a separate validation
receipt after applying the corrected registered v4.0 validators to the raw
UART event log.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

import run_copy_benchmark as bench


PROFILE = (
    "s3-quad-psram-copybench-4.0.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-internal-canary-control"
)
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
EXPECTED_SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)
EXPECTED_EVENT_TYPES = [
    "setup", "trial", "heap_samples", "stack_watermark", "stack_watermark",
    "boundary_snapshot", "boundary_reset_hw_snapshot",
    "boundary_reset_hw_snapshot", "boundary_reset",
    "boundary_internal_canary", "error",
]
EXPECTED_EVENT_ORDER = [
    "trial:0", "boundary_snapshot:1755", "boundary_reset",
    "boundary_internal_canary", "boundary_reset_timeout:1756",
]


def _read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object: {path.name}")
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def revalidate(evidence_dir: Path, output_path: Path | None = None) -> dict:
    evidence_dir = evidence_dir.resolve()
    output = output_path.resolve() if output_path else evidence_dir / "copy-benchmark-revalidated.json"
    if output.exists():
        raise FileExistsError(f"refusing to overwrite prior validation evidence: {output}")

    paths = {
        "original_receipt": evidence_dir / "copy-benchmark.json",
        "uart_log": evidence_dir / "copy-benchmark.uart.jsonl",
        "firmware": evidence_dir / "firmware.bin",
        "build_receipt": evidence_dir / "build-receipt.json",
        "candidate_flash": evidence_dir / "flash-copybench-S3-B.json",
        "baseline_restore": evidence_dir / "restore-S3-B-baseline.json",
    }
    missing = [name for name, path in paths.items() if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"evidence bundle is incomplete: {', '.join(missing)}")

    original = _read_json(paths["original_receipt"])
    build = _read_json(paths["build_receipt"])
    candidate_flash = _read_json(paths["candidate_flash"])
    baseline_restore = _read_json(paths["baseline_restore"])

    firmware_sha = _sha256(paths["firmware"])
    if (build.get("schema") != "s3-psram-probe-build/1" or
            build.get("profile") != PROFILE or
            build.get("radio_initialization") != "absent" or
            build.get("target") != "esp32s3" or
            build.get("flash_size") != "4MB" or
            build.get("psram_mode") != "quad" or
            build.get("psram_clock_mhz") != 40 or
            build.get("sha256") != firmware_sha):
        raise ValueError("v4.0 build receipt does not identify the archived radio-off image")

    if (candidate_flash.get("schema") != "s3-app-only-flash/1" or
            candidate_flash.get("result") != "PASS" or
            candidate_flash.get("board_id") != "S3-B" or
            candidate_flash.get("port") != "COM27" or
            candidate_flash.get("chip") != "ESP32-S3" or
            candidate_flash.get("rom_identity_verified") is not True or
            candidate_flash.get("app_write_verified") is not True or
            candidate_flash.get("post_flash_status_verified") is not True or
            candidate_flash.get("image_sha256") != firmware_sha or
            candidate_flash.get("safeinfo_reply") != EXPECTED_SAFEINFO):
        raise ValueError("candidate install receipt does not verify the enrolled S3-B radio-off image")

    if (baseline_restore.get("schema") != "s3-app-only-flash/1" or
            baseline_restore.get("result") != "PASS" or
            baseline_restore.get("board_id") != "S3-B" or
            baseline_restore.get("port") != "COM27" or
            baseline_restore.get("chip") != "ESP32-S3" or
            baseline_restore.get("rom_identity_verified") is not True or
            baseline_restore.get("app_write_verified") is not True or
            baseline_restore.get("post_flash_status_verified") is not True or
            baseline_restore.get("image_sha256") != BASELINE_SHA256 or
            baseline_restore.get("safeinfo_reply") != EXPECTED_SAFEINFO):
        raise ValueError("baseline restore receipt does not prove S3-B IQTEL2 recovery and radio-off state")

    if (original.get("result") != "FAIL" or
            original.get("selected_reset_channel") != "TX" or
            original.get("boundary_internal_canary_control_instrumentation") is not True or
            original.get("boundary_state_snapshot_control_instrumentation") is not True):
        raise ValueError("original live receipt is not the captured v4.0 TX arm with a parser failure")
    errors = original.get("errors")
    if (not isinstance(errors, list) or len(errors) != 2 or
            not isinstance(errors[0], dict) or
            errors[1] != "ValueError: v3.8 timeout snapshot does not show exactly one submitted but incomplete operation"):
        raise ValueError("original failure is not the known v4.0 boundary-snapshot tag validation mismatch")

    events: list[dict] = []
    for line_number, raw_line in enumerate(paths["uart_log"].read_text(encoding="utf-8").splitlines(), 1):
        envelope = json.loads(raw_line)
        line = envelope.get("line") if isinstance(envelope, dict) else None
        if not isinstance(line, str):
            raise ValueError(f"UART log line {line_number} lacks a captured text line")
        if not line.startswith("MCOPY "):
            continue
        event = json.loads(line[len("MCOPY "):])
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            raise ValueError(f"UART log line {line_number} has an invalid MCOPY event")
        events.append(event)

    if [event["type"] for event in events] != EXPECTED_EVENT_TYPES:
        raise ValueError("captured v4.0 TX event sequence differs from the registered timeout path")
    by_type: dict[str, list[dict]] = defaultdict(list)
    for event in events:
        by_type[event["type"]].append(event)

    setup = by_type["setup"][0]
    if (setup.get("mode") != "frame_phasecycle_gap_source1_rotate8_destination" or
            setup.get("radio_initialized") is not False or
            setup.get("baseline_operations") != 1099 or
            setup.get("boundary_selective_reset_channel") != "TX" or
            setup.get("boundary_reset_attempt") != 1755 or
            setup.get("global_boundary_attempts") != [1755, 2854]):
        raise ValueError("captured setup event does not match the registered radio-off TX arm")

    trial = by_type["trial"][0]
    if original.get("trials") != [trial]:
        raise ValueError("live receipt baseline trial differs from the raw UART event")
    boundary = by_type["boundary_snapshot"][0]
    reset = by_type["boundary_reset"][0]
    canary = by_type["boundary_internal_canary"][0]
    timeout = by_type["error"][0]
    hw_snapshots = by_type["boundary_reset_hw_snapshot"]
    if (original.get("boundary_snapshots") != [boundary] or
            original.get("boundary_reset_records") != [reset] or
            original.get("boundary_internal_canaries") != [canary] or
            original.get("boundary_reset_hw_snapshots") != hw_snapshots or
            errors[0] != timeout):
        raise ValueError("live receipt event payloads differ from the preserved raw UART log")

    canary_records = [canary]
    bench.validate_boundary_selective_reset_snapshot(
        boundary, selected_channel="TX", current_start_attempt=1755,
        internal_canary=True)
    bench.validate_boundary_selective_reset_record(reset, selected_channel="TX")
    bench.validate_boundary_reset_hw_snapshots(hw_snapshots)
    bench.validate_boundary_internal_canary_record(canary, selected_channel="TX")
    if (timeout.get("stage") != "dma_completion_timeout" or
            timeout.get("operation_index") != 655):
        raise ValueError("captured event is not the first mapped-copy timeout after the canary")
    bench.validate_boundary_selective_reset_timeout(
        timeout, selected_channel="TX", current_start_attempt=1756,
        completed_trials=[trial], boundary_reset_records=[reset],
        boundary_snapshots=[boundary], internal_canary_records=canary_records,
        internal_canary=True)
    event_order = ["trial:0", "boundary_snapshot:1755", "boundary_reset",
                   "boundary_internal_canary", "boundary_reset_timeout:1756"]
    bench.validate_boundary_selective_reset_event_order(
        event_order, timed_out_attempt=1756, internal_canary=True)
    bench.validate_heap_samples(original.get("heap_samples"), expected_trials=1,
                                final_operations=bench.FULL_FRAME_COUNT + 1)

    receipt = {
        "schema": "s3-psram-v4-uart-revalidation/1",
        "result": "INCONCLUSIVE",
        "board_id": "S3-B",
        "port": "COM27",
        "selected_reset_channel": "TX",
        "profile": PROFILE,
        "firmware_sha256": firmware_sha,
        "radio_initialization": "absent",
        "rf_commands": [],
        "baseline_trial": "PASS",
        "post_reset_internal_canary": "PASS",
        "post_reset_internal_canary_crc32": canary["actual_crc32"],
        "mapped_followup": "TIMEOUT",
        "mapped_timeout_global_start_attempt": 1756,
        "mapped_timeout_operation_index": 655,
        "mapped_operations_completed_after_reset": 0,
        "copy_integrity": "INCONCLUSIVE",
        "gdma_diagnostic_status": "INCONCLUSIVE",
        "causal_attribution": "NOT_ESTABLISHED: the paired arms differ, but one order-reversed pair does not isolate arm from run-order effects",
        "device_event_order": event_order,
        "gdma_timeout_counts": {
            key: timeout["gdma_snapshot"][key]
            for key in ("register_snapshot_start_attempt", "rx_start_attempt_count",
                        "tx_start_attempt_count", "rx_normal_eof_count", "tx_eof_count",
                        "rx_pending_raw_intr_status", "rx_pending_masked_intr_status",
                        "tx_pending_raw_intr_status", "tx_pending_masked_intr_status",
                        "fsm_state", "rx_link_parked", "tx_link_parked")
        },
        "baseline_restore": "PASS_RADIO_OFF",
        "baseline_image_sha256": BASELINE_SHA256,
        "validation": "raw UART events independently passed v4.0 timeout validators; original live receipt retained unchanged",
        "input_sha256": {name: _sha256(path) for name, path in paths.items()},
        "original_live_parser_error": errors[1],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    receipt = revalidate(args.evidence_dir, args.output)
    print(json.dumps({key: receipt[key] for key in (
        "result", "board_id", "selected_reset_channel", "post_reset_internal_canary",
        "mapped_followup", "mapped_timeout_global_start_attempt",
        "mapped_timeout_operation_index", "baseline_restore")}, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileExistsError, FileNotFoundError, ValueError, OSError, json.JSONDecodeError) as error:
        print(f"v4.0 capture revalidation failed: {error}", file=sys.stderr)
        raise SystemExit(2)

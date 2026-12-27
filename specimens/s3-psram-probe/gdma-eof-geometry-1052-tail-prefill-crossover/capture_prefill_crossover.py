#!/usr/bin/env python3
"""Capture a radio-off TX-tail and destination-prefill crossover."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time
from typing import Any

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT.parents[2]
FLASH_TOOL = ROOT / "specimens" / "s3-spool" / "tools" / "flash_s3_app.py"
ARTIFACTS = ROOT / "specimens" / "s3-psram-probe" / "artifacts"
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(FLASH_TOOL.parent))

from raw_geometry_analysis import (  # noqa: E402
    SOURCE_TAIL_PATTERN_BASE, SOURCE_TAIL_TEST_BYTES, source_backing_buffer,
)
import flash_s3_app as FLASH  # noqa: E402

PROFILE = "s3-gdma-eof-geometry-1052-tail-prefill-crossover-0.1.0"
MODE = "gdma-eof-geometry-1052-tail-prefill-crossover"
CAPABILITY = "GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CROSSOVER_V1"
ANALYZER_VERSION = "tail-prefill-crossover-0.1.0"
TRANSFER_BYTES = 1052
BURST_BYTES = 32
SENTINEL_BYTES = (0xA5, 0x5A)
EXTENSIONS = (0, 4, 5, 31)
GEOMETRY_ID = "g33-1019-gap64"
RX_LENGTHS = (33, 1019)
GEOMETRIES = {GEOMETRY_ID: RX_LENGTHS}
SWEEP_EXTENSIONS = EXTENSIONS
FIRST_SEGMENT_CUTS = (33,)
DESTINATION_OFFSET = 64
DESTINATION_ALLOCATION_BYTES = 1152
MARKER_OFFSET = 1052
MARKER_DESTINATION_OFFSET = 988
MARKER_LENGTH = 31
CONDITIONS = tuple((extension, fill) for extension in EXTENSIONS for fill in SENTINEL_BYTES)
CONDITION_MATRIX = [
    {
        "geometry_id": GEOMETRY_ID,
        "memory_domain": "psram",
        "rx_descriptor_lengths": list(RX_LENGTHS),
        "rx_transfer_bytes": TRANSFER_BYTES,
        "tx_extension_bytes": extension,
        "tx_descriptor_length_bytes": TRANSFER_BYTES + extension,
        "destination_prefill_byte": fill,
        "shared_destination_offset": DESTINATION_OFFSET,
        "configured_burst_bytes": BURST_BYTES,
    }
    for extension, fill in CONDITIONS
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def control_command(port: Any, text: str, prefix: str, timeout_s: float = 3.0) -> str:
    port.write(text.encode("ascii") + b"\n")
    port.flush()
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        raw = port.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="replace").rstrip("\r\n")
        if line.startswith("ERR "):
            raise RuntimeError(f"device rejected {text}: {line}")
        if line.startswith(prefix):
            return line
    raise TimeoutError(f"device did not return {prefix.strip()} within {timeout_s:g} s")


def ordered_conditions(repetition_index: int) -> tuple[tuple[int, int], ...]:
    rows = list(CONDITIONS)
    if repetition_index % 3 == 1:
        rows.reverse()
    elif repetition_index % 3 == 2:
        rows = rows[::2] + rows[1::2]
    return tuple(rows)


def collect_run(port: Any, extension: int, fill_byte: int, command_id: int) -> list[dict[str, Any]]:
    command = (
        f"RUN PSRAM {BURST_BYTES} 0 {GEOMETRY_ID} {extension} {fill_byte:02X} {command_id}"
    )
    port.write(command.encode("ascii") + b"\n")
    port.flush()
    deadline = time.monotonic() + 8.0
    records: list[dict[str, Any]] = []
    while time.monotonic() < deadline:
        raw = port.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="replace").rstrip("\r\n")
        if line.startswith("ERR "):
            records.append({"type": "protocol_rejected", "command": command, "detail": line})
            return records
        if not line.startswith("DMPROBE "):
            records.append({"type": "unclassified_line", "raw_line": line[:512]})
            continue
        try:
            record = json.loads(line[len("DMPROBE "):])
        except json.JSONDecodeError:
            records.append({"type": "malformed", "raw_line": line[:512]})
            continue
        if not isinstance(record, dict):
            records.append({"type": "malformed", "raw_line": line[:512]})
            continue
        records.append(record)
        if (record.get("type") == "complete"
                and record.get("command_id") == command_id
                and record.get("geometry_id") == GEOMETRY_ID
                and record.get("tx_extension_bytes") == extension
                and record.get("destination_prefill_byte") == fill_byte):
            return records
    records.append({
        "type": "host_timeout",
        "command": command,
        "command_id": command_id,
        "detail": "no matching completion within eight seconds",
    })
    return records


def analyze_run(extension: int, fill_byte: int, command_id: int,
                records: list[dict[str, Any]]) -> dict[str, Any]:
    errors: list[str] = []
    correlated = [
        row for row in records
        if row.get("command_id") == command_id and row.get("type") in
        {"case", "result", "complete", "data", "gap", "allocation"}
    ]
    by_type = {
        kind: [row for row in correlated if row.get("type") == kind]
        for kind in ("case", "result", "complete", "data", "gap", "allocation")
    }
    for kind, expected_count in {
        "case": 1, "result": 1, "complete": 1, "data": 2, "gap": 1, "allocation": 1,
    }.items():
        if len(by_type[kind]) != expected_count:
            errors.append(f"expected {expected_count} {kind} record(s), observed {len(by_type[kind])}")

    expected_domain = "internal_to_psram"
    expected_tx_bytes = TRANSFER_BYTES + extension
    for row in correlated:
        for field, expected in (
            ("geometry_id", GEOMETRY_ID),
            ("memory_domain", expected_domain),
            ("tx_extension_bytes", extension),
        ):
            if row.get(field) != expected:
                errors.append(f"{row.get('type')} {field} mismatch")
    case = by_type["case"][0] if len(by_type["case"]) == 1 else {}
    result = by_type["result"][0] if len(by_type["result"]) == 1 else {}
    completion = by_type["complete"][0] if len(by_type["complete"]) == 1 else {}
    allocation_record = by_type["allocation"][0] if len(by_type["allocation"]) == 1 else {}
    for field in ("tx_descriptor_length_bytes",):
        if case.get(field) != expected_tx_bytes or completion.get(field) != expected_tx_bytes:
            errors.append(f"{field} differs from requested TX extent")
    if result.get("bytes_per_transfer") != TRANSFER_BYTES:
        errors.append("result RX accounting extent differs from 1,052 bytes")
    if result.get("radio_initialized") is not False or case.get("radio_initialized") is not False:
        errors.append("radio was initialized")
    try:
        captured_source = bytes.fromhex(case.get("source_backing_hex", ""))
    except ValueError:
        captured_source = b""
    if captured_source != source_backing_buffer():
        errors.append("captured 4 KiB source backing differs from independent fixture")
    if allocation_record.get("bytes") != DESTINATION_ALLOCATION_BYTES:
        errors.append("full shared destination allocation length is not 1,152 bytes")
    if allocation_record.get("destination_prefill_byte") != fill_byte:
        errors.append("allocation receipt does not match requested prefill byte")

    def decode_record(row: dict[str, Any], expected_bytes: int, label: str) -> bytes:
        encoded = row.get("data_hex")
        try:
            data = bytes.fromhex(encoded) if isinstance(encoded, str) else b""
        except ValueError:
            data = b""
        if len(data) != expected_bytes:
            errors.append(f"{label} has {len(data)} bytes; expected {expected_bytes}")
        return data

    segment_records = {row.get("segment_index"): row for row in by_type["data"]}
    if set(segment_records) != {0, 1}:
        errors.append("raw RX segments do not have indices 0 and 1")
    first_segment = decode_record(segment_records.get(0, {}), RX_LENGTHS[0], "RX segment 0")
    second_segment = decode_record(segment_records.get(1, {}), RX_LENGTHS[1], "RX segment 1")
    gap = decode_record(by_type["gap"][0] if len(by_type["gap"]) == 1 else {}, 31, "shared gap")
    allocation = decode_record(allocation_record, DESTINATION_ALLOCATION_BYTES,
                               "full destination allocation")
    if len(allocation) == DESTINATION_ALLOCATION_BYTES:
        if allocation[:33] != first_segment:
            errors.append("allocation bytes 0:33 differ from raw RX segment 0")
        if allocation[33:64] != gap:
            errors.append("allocation gap differs from raw gap record")
        if allocation[64:1083] != second_segment:
            errors.append("allocation bytes 64:1083 differ from raw RX segment 1")
    if len(second_segment) == RX_LENGTHS[1]:
        observed_tail = second_segment[MARKER_DESTINATION_OFFSET:]
        source = source_backing_buffer()
        expected_marker = source[MARKER_OFFSET:MARKER_OFFSET + MARKER_LENGTH]
        exact_positions = sum(a == b for a, b in zip(observed_tail, expected_marker))
        exact_prefix = 0
        for observed, expected in zip(observed_tail, expected_marker):
            if observed != expected:
                break
            exact_prefix += 1
        marker_valid = source[MARKER_OFFSET:MARKER_OFFSET + SOURCE_TAIL_TEST_BYTES]
        if marker_valid[:MARKER_LENGTH] != expected_marker:
            errors.append("independent source-tail fixture is inconsistent")
        suffix = observed_tail[extension:]
        return {
            "command_id": command_id,
            "extension_bytes": extension,
            "tx_descriptor_length_bytes": expected_tx_bytes,
            "prefill_byte": fill_byte,
            "rx_extent_bytes": TRANSFER_BYTES,
            "rx_descriptor_lengths": list(RX_LENGTHS),
            "candidate_source_offset": MARKER_OFFSET,
            "candidate_segment_offset": MARKER_DESTINATION_OFFSET,
            "exact_marker_positions": exact_positions,
            "exact_marker_prefix_bytes": exact_prefix,
            "observed_tail_hex": observed_tail.hex().upper(),
            "suffix_after_marker_hex": suffix.hex().upper(),
            "suffix_zero_bytes": suffix.count(0),
            "suffix_prefill_bytes": suffix.count(fill_byte),
            "full_allocation_sha256": hashlib.sha256(allocation).hexdigest().upper(),
            "allocation_tail_after_rx_hex": allocation[1083:].hex().upper(),
            "allocation_tail_prefill_bytes": allocation[1083:].count(fill_byte),
            "target_result": result.get("result"),
            "validation_issues": errors,
            "result": "INCONCLUSIVE" if errors else (
                "PASS" if result.get("result") == "PASS" else "FAIL"
                if result.get("result") in {"FAIL", "TIMEOUT"} else "INCONCLUSIVE"
            ),
            "case": case,
            "result_record": result,
            "completion": completion,
            "gap_hex": gap.hex().upper(),
            "raw_probe_records": records,
        }
    errors.append("second RX segment is unavailable for marker analysis")
    return {
        "command_id": command_id,
        "extension_bytes": extension,
        "tx_descriptor_length_bytes": expected_tx_bytes,
        "prefill_byte": fill_byte,
        "target_result": result.get("result"),
        "validation_issues": errors,
        "result": "INCONCLUSIVE",
        "raw_probe_records": records,
    }


def capture(board_id: str, identity_map_path: Path, flash_receipt_path: Path,
            output: Path, repetitions: int) -> dict[str, Any]:
    if output.exists():
        raise FileExistsError(f"refusing to overwrite capture receipt: {output}")
    identity_map = FLASH.read_json(identity_map_path)
    _, enrolled = FLASH.enrolled_port(identity_map, board_id)
    flash_receipt = FLASH.read_json(flash_receipt_path)
    image = ARTIFACTS / f"{PROFILE}.bin"
    build_receipt = image.with_suffix(".build.json")
    if not image.is_file() or not build_receipt.is_file():
        raise FileNotFoundError("candidate image or build receipt is missing")
    image_hash = sha256(image)
    build = json.loads(build_receipt.read_text(encoding="utf-8"))
    if (flash_receipt.get("result") != "PASS"
            or flash_receipt.get("board_id") != board_id
            or flash_receipt.get("port") != enrolled.device
            or flash_receipt.get("image_sha256") != image_hash
            or flash_receipt.get("capability_evidence_source") != "PROBE.capability"):
        raise RuntimeError("candidate flash receipt does not bind this board and image")
    try:
        import serial
    except ImportError as exc:
        raise RuntimeError("pinned Python environment must provide pyserial") from exc
    port = serial.Serial(port=None, baudrate=2_000_000, timeout=0.2, write_timeout=2.0,
                         rtscts=False, dsrdtr=False)
    port.port = enrolled.device
    port.dtr = False
    port.rts = False
    port.open()
    port.dtr = False
    port.rts = False
    runs: list[dict[str, Any]] = []
    try:
        port.reset_input_buffer()
        safe = control_command(port, "SAFEINFO?", "SAFEINFO ")
        version_line = control_command(port, "VERSION?", "VERSION ")
        probe_line = control_command(port, "PROBE?", "PROBE ")
        probe = json.loads(probe_line[len("PROBE "):])
        if (safe != FLASH.PREP.SAFEINFO
                or version_line != f'VERSION {{"revision":"{PROFILE}","profile":"esp32s3"}}'
                or probe.get("profile") != PROFILE
                or probe.get("capability") != CAPABILITY
                or probe.get("radio_initialized") is not False
                or probe.get("memory_domain") != "internal_sram_and_psram_destination"
                or probe.get("psram_initialized") is not True):
            raise RuntimeError("running candidate identity, radio-off state, or PSRAM readiness changed")
        schedule = []
        for repetition in range(repetitions):
            for extension, fill_byte in ordered_conditions(repetition):
                schedule.append({
                    "repeat": repetition + 1,
                    "extension_bytes": extension,
                    "tx_descriptor_length_bytes": TRANSFER_BYTES + extension,
                    "prefill_byte": fill_byte,
                })
        for sequence, item in enumerate(schedule, start=1):
            records = collect_run(port, item["extension_bytes"], item["prefill_byte"], sequence)
            analyzed = analyze_run(item["extension_bytes"], item["prefill_byte"], sequence, records)
            runs.append({"sequence": sequence, **item, **analyzed})
    finally:
        port.close()

    complete = len(runs) == repetitions * len(CONDITIONS)
    all_analyzed = complete and all(row["result"] in {"PASS", "FAIL"} for row in runs)
    receipt = {
        "schema": "s3-gdma-eof-geometry-1052-tail-prefill-crossover-capture/1",
        "analyzer_version": ANALYZER_VERSION,
        "analyzer_sha256": sha256(Path(__file__).resolve()),
        "started_utc": utc_now(),
        "board_id": board_id,
        "port": enrolled.device,
        "chip": "ESP32-S3",
        "firmware_version_reply": version_line,
        "firmware_probe_reply": probe_line,
        "firmware_image_sha256": image_hash,
        "build_receipt_sha256": sha256(build_receipt),
        "flash_receipt_sha256": sha256(flash_receipt_path),
        "radio_initialized": False,
        "psram_initialized": True,
        "psram_bytes": probe.get("psram_bytes"),
        "repetitions_per_condition": repetitions,
        "condition_matrix": CONDITION_MATRIX,
        "schedule": schedule,
        "runs": runs,
        "result": "COMPLETE_ANALYZED_MATRIX" if all_analyzed else (
            "INCONCLUSIVE" if runs else "NOT-RUN"
        ),
        "scope": (
            "Finite radio-off ESP32-S3 GDMA memory-to-memory transfer; RX is 1,052 bytes at cut 33/1,019, "
            "shared PSRAM destination offset 64, configured burst 32, and TX extension 0/4/5/31. "
            "The full 1,152-byte shared allocation is prefilled with 0xA5 or 0x5A and captured after "
            "CPU visibility synchronization. No Wi-Fi, PHY, RF acquisition, or transmission is used."
        ),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), required=True)
    parser.add_argument("--identity-map", required=True, type=Path)
    parser.add_argument("--flash-receipt", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--repetitions", required=True, type=int)
    args = parser.parse_args()
    if args.repetitions < 1:
        raise SystemExit("repetitions must be positive")
    receipt = capture(args.board_id, args.identity_map, args.flash_receipt,
                      args.output, args.repetitions)
    print(json.dumps({
        "board_id": receipt["board_id"],
        "output": str(args.output.resolve()),
        "result": receipt["result"],
        "runs": len(receipt["runs"]),
    }, indent=2))
    return 0 if receipt["result"] == "COMPLETE_ANALYZED_MATRIX" else 2


if __name__ == "__main__":
    raise SystemExit(main())

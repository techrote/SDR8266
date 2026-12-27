#!/usr/bin/env python3
"""Capture DMA and matched no-DMA destination-prefill controls."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import time
from typing import Any

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT.parents[2]
FLASH_TOOL = ROOT / "specimens" / "s3-spool" / "tools" / "flash_s3_app.py"
ARTIFACTS = ROOT / "specimens" / "s3-psram-probe" / "artifacts"
BASE_PROJECT = PROJECT.parent / "gdma-eof-geometry-1052-tail-prefill-crossover"
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(FLASH_TOOL.parent))
sys.path.insert(0, str(BASE_PROJECT))

import flash_s3_app as FLASH  # noqa: E402
from raw_geometry_analysis import source_backing_buffer  # noqa: E402

BASE_SPEC = importlib.util.spec_from_file_location(
    "prefill_crossover_base_capture", BASE_PROJECT / "capture_prefill_crossover.py"
)
assert BASE_SPEC is not None and BASE_SPEC.loader is not None
BASE = importlib.util.module_from_spec(BASE_SPEC)
BASE_SPEC.loader.exec_module(BASE)

PROFILE = "s3-gdma-eof-geometry-1052-tail-prefill-controls-0.1.0"
MODE = "gdma-eof-geometry-1052-tail-prefill-controls"
CAPABILITY = "GDMA_EOF_GEOMETRY_1052_TAIL_PREFILL_CONTROLS_V1"
ANALYZER_VERSION = "tail-prefill-controls-0.1.0"
TRANSFER_BYTES = 1052
SOURCE_TAIL_TEST_BYTES = BASE.SOURCE_TAIL_TEST_BYTES
SOURCE_TAIL_PATTERN_BASE = BASE.SOURCE_TAIL_PATTERN_BASE
ALLOCATION_BYTES = 1152
GEOMETRY_ID = "g33-1019-gap64"
RX_LENGTHS = (33, 1019)
PREFILLS = (0xA5, 0x5A)
DMA_EXTENSIONS = (4, 5)
CONTROL_OPERATIONS = ("NO_DMA", "CPU_ZERO")
CONDITIONS = tuple(
    [("DMA", extension, fill) for extension in DMA_EXTENSIONS for fill in PREFILLS]
    + [(operation, 5, fill) for operation in CONTROL_OPERATIONS for fill in PREFILLS]
)
CONDITION_MATRIX = [
    {
        "operation": operation,
        "geometry_id": GEOMETRY_ID,
        "memory_domain": "psram",
        "rx_descriptor_lengths": list(RX_LENGTHS),
        "rx_transfer_bytes": TRANSFER_BYTES,
        "tx_extension_bytes": extension,
        "tx_descriptor_length_bytes": TRANSFER_BYTES + extension,
        "destination_prefill_byte": fill,
        "shared_destination_offset": 64,
        "configured_burst_bytes": 32,
        "cpu_zero_write_offset_bytes": 1057 if operation == "CPU_ZERO" else 0,
        "cpu_zero_write_bytes": 26 if operation == "CPU_ZERO" else 0,
    }
    for operation, extension, fill in CONDITIONS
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


def ordered_conditions(repetition_index: int) -> tuple[tuple[str, int, int], ...]:
    rows = list(CONDITIONS)
    if repetition_index % 3 == 1:
        rows.reverse()
    elif repetition_index % 3 == 2:
        rows = rows[::2] + rows[1::2]
    return tuple(rows)


def collect_control(port: Any, operation: str, fill_byte: int,
                    command_id: int) -> list[dict[str, Any]]:
    command = f"CONTROL {operation} {fill_byte:02X} {command_id}"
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
        if (record.get("type") == "control_complete"
                and record.get("command_id") == command_id
                and record.get("operation") == operation
                and record.get("destination_prefill_byte") == fill_byte):
            return records
    records.append({"type": "host_timeout", "command": command, "command_id": command_id})
    return records


def analyze_control(operation: str, fill_byte: int, command_id: int,
                    records: list[dict[str, Any]]) -> dict[str, Any]:
    errors: list[str] = []
    types = ("control", "gap", "allocation", "control_complete")
    correlated = [row for row in records if row.get("command_id") == command_id
                  and row.get("type") in types]
    by_type = {kind: [row for row in correlated if row.get("type") == kind]
               for kind in types}
    for kind in types:
        expected = 1
        if len(by_type[kind]) != expected:
            errors.append(f"expected {expected} {kind} record(s), observed {len(by_type[kind])}")
    control = by_type["control"][0] if len(by_type["control"]) == 1 else {}
    gap_record = by_type["gap"][0] if len(by_type["gap"]) == 1 else {}
    allocation_record = by_type["allocation"][0] if len(by_type["allocation"]) == 1 else {}
    completion = by_type["control_complete"][0] if len(by_type["control_complete"]) == 1 else {}
    for row in correlated:
        if row.get("operation") != operation:
            errors.append(f"{row.get('type')} operation mismatch")
        if row.get("geometry_id") != GEOMETRY_ID:
            errors.append(f"{row.get('type')} geometry mismatch")
        # The gap record carries its bytes but, like the older DMA gap record,
        # intentionally omits the prefill scalar. Validate that scalar only on
        # records whose schema includes it; allocation and control records do.
        if (row.get("type") != "gap"
                and row.get("destination_prefill_byte") != fill_byte):
            errors.append(f"{row.get('type')} prefill mismatch")
    if control.get("radio_initialized") is not False or completion.get("radio_initialized") is not False:
        errors.append("control radio state was not false")
    if control.get("tx_extension_bytes") != 5 or control.get("tx_descriptor_length_bytes") != 1057:
        errors.append("control is not bound to the TX=1,057 comparison span")
    if completion.get("status") != "PASS":
        errors.append("control did not complete successfully")
    expected_zero_offset = 1057 if operation == "CPU_ZERO" else 0
    expected_zero_bytes = 26 if operation == "CPU_ZERO" else 0
    if (control.get("zero_write_offset") != expected_zero_offset
            or control.get("zero_write_bytes") != expected_zero_bytes):
        errors.append("control CPU-write extent differs from its definition")

    def decode(row: dict[str, Any], label: str, expected_bytes: int) -> bytes:
        encoded = row.get("data_hex")
        try:
            result = bytes.fromhex(encoded) if isinstance(encoded, str) else b""
        except ValueError:
            result = b""
        if len(result) != expected_bytes:
            errors.append(f"{label} has {len(result)} bytes; expected {expected_bytes}")
        return result

    gap = decode(gap_record, "gap", 31)
    allocation = decode(allocation_record, "full allocation", ALLOCATION_BYTES)
    expected_gap = bytes([fill_byte]) * 31
    if gap != expected_gap:
        errors.append("gap does not retain the selected canary")
    expected_allocation = bytearray([fill_byte]) * ALLOCATION_BYTES
    if operation == "CPU_ZERO":
        expected_allocation[1057:1083] = bytes(26)
    if allocation != expected_allocation:
        errors.append("full allocation differs from the defined no-DMA/CPU-write control")
    return {
        "command_id": command_id,
        "operation": operation,
        "extension_bytes": 5,
        "tx_descriptor_length_bytes": 1057,
        "prefill_byte": fill_byte,
        "target_result": "NO_DMA" if operation == "NO_DMA" else "CPU_ONLY",
        "result": "INCONCLUSIVE" if errors else "PASS",
        "validation_issues": errors,
        "zero_write_offset": expected_zero_offset,
        "zero_write_bytes": expected_zero_bytes,
        "observed_tail_hex": allocation[1052:1083].hex().upper(),
        "suffix_after_marker_hex": allocation[1057:1083].hex().upper(),
        "suffix_zero_bytes": allocation[1057:1083].count(0),
        "suffix_prefill_bytes": allocation[1057:1083].count(fill_byte),
        "full_allocation_sha256": hashlib.sha256(allocation).hexdigest().upper(),
        "allocation_tail_prefill_bytes": allocation[1083:].count(fill_byte),
        "gap_hex": gap.hex().upper(),
        "raw_probe_records": records,
    }


def full_allocation_sha256(records: list[dict[str, Any]]) -> str | None:
    """Hash the complete post-sync destination allocation in a raw capture."""
    allocations = [row for row in records if row.get("type") == "allocation"]
    if len(allocations) != 1:
        return None
    encoded = allocations[0].get("data_hex")
    if not isinstance(encoded, str):
        return None
    try:
        allocation = bytes.fromhex(encoded)
    except ValueError:
        return None
    if len(allocation) != ALLOCATION_BYTES:
        return None
    return hashlib.sha256(allocation).hexdigest().upper()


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
            for operation, extension, fill in ordered_conditions(repetition):
                schedule.append({"repeat": repetition + 1, "operation": operation,
                                 "extension_bytes": extension,
                                 "tx_descriptor_length_bytes": TRANSFER_BYTES + extension,
                                 "prefill_byte": fill})
        for sequence, item in enumerate(schedule, start=1):
            operation, extension, fill = item["operation"], item["extension_bytes"], item["prefill_byte"]
            if operation == "DMA":
                records = BASE.collect_run(port, extension, fill, sequence)
                analyzed = BASE.analyze_run(extension, fill, sequence, records)
                analyzed.update({
                    "operation": "DMA",
                    "observed_tail_hex": analyzed.get("observed_tail_hex", ""),
                    "full_allocation_sha256": full_allocation_sha256(
                        analyzed.get("raw_probe_records", [])),
                })
            else:
                records = collect_control(port, operation, fill, sequence)
                analyzed = analyze_control(operation, fill, sequence, records)
            runs.append({"sequence": sequence, **item, **analyzed})
    finally:
        port.close()

    complete = len(runs) == repetitions * len(CONDITIONS)
    all_analyzed = complete and all(row["result"] in {"PASS", "FAIL"} for row in runs)
    receipt = {
        "schema": "s3-gdma-eof-geometry-1052-tail-prefill-controls-capture/1",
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
            "Finite radio-off ESP32-S3 memory-path controls and GDMA transfers. DMA extensions 4/5 are crossed with "
            "full-allocation 0xA5/0x5A prefill. NO_DMA preserves the selected canary through the same full-allocation "
            "sync path. CPU_ZERO explicitly writes zero to bytes 1057:1083, then applies the same sync path. "
            "The full 1,152-byte allocation is captured. No Wi-Fi/PHY or RF path runs."
        ),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), required=True)
    parser.add_argument("--identity-map", required=True, type=Path)
    parser.add_argument("--flash-receipt", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--repetitions", required=True, type=int)
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 10:
        raise SystemExit("repetitions must be 1 through 10")
    receipt = capture(args.board_id, args.identity_map, args.flash_receipt,
                      args.output, args.repetitions)
    print(json.dumps({"board_id": receipt["board_id"], "port": receipt["port"],
                      "result": receipt["result"], "runs": len(receipt["runs"])}, indent=2))
    return 0 if receipt["result"] == "COMPLETE_ANALYZED_MATRIX" else 2


if __name__ == "__main__":
    raise SystemExit(main())


#!/usr/bin/env python3
"""Capture radio-off GDMA snapshots before and after the pinned M2C invalidate."""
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

BASE_SPEC = importlib.util.spec_from_file_location(
    "cache_residency_base_capture", BASE_PROJECT / "capture_prefill_crossover.py"
)
assert BASE_SPEC is not None and BASE_SPEC.loader is not None
BASE = importlib.util.module_from_spec(BASE_SPEC)
BASE_SPEC.loader.exec_module(BASE)

PROFILE = "s3-gdma-eof-geometry-1052-cache-residency-0.1.0"
MODE = "gdma-eof-geometry-1052-cache-residency"
CAPABILITY = "GDMA_EOF_GEOMETRY_1052_CACHE_RESIDENCY_V1"
ANALYZER_VERSION = "cache-residency-0.1.0"
TRANSFER_BYTES = 1052
SOURCE_TAIL_TEST_BYTES = BASE.SOURCE_TAIL_TEST_BYTES
SOURCE_TAIL_PATTERN_BASE = BASE.SOURCE_TAIL_PATTERN_BASE
ALLOCATION_BYTES = 1152
GEOMETRY_ID = "g33-1019-gap64"
RX_LENGTHS = (33, 1019)
TAIL_OFFSET = 1052
TAIL_BYTES = 31
PREFILLS = (0xA5, 0x5A)
OPERATIONS = ("DMA_COLD", "DMA_WARM", "NO_DMA_WARM", "CPU_ZERO_WARM")
CONDITIONS = tuple((operation, 5, fill) for operation in OPERATIONS for fill in PREFILLS)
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
        "cache_treatment": "cold_after_c2m_invalidate" if operation == "DMA_COLD" else "warm_read_before_operation",
        "cache_window_offset_bytes": TAIL_OFFSET,
        "cache_window_bytes": TAIL_BYTES,
        "cpu_zero_write_offset_bytes": TAIL_OFFSET + 5 if operation == "CPU_ZERO_WARM" else 0,
        "cpu_zero_write_bytes": 26 if operation == "CPU_ZERO_WARM" else 0,
    }
    for operation, extension, fill in CONDITIONS
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def command_until(port: Any, command: str, end_type: str, command_id: int,
                  timeout_s: float = 8.0) -> list[dict[str, Any]]:
    port.write(command.encode("ascii") + b"\n")
    port.flush()
    deadline = time.monotonic() + timeout_s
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
        if record.get("type") == end_type and record.get("command_id") == command_id:
            return records
    records.append({"type": "host_timeout", "command": command, "command_id": command_id})
    return records


def ordered_conditions(repetition_index: int) -> tuple[tuple[str, int, int], ...]:
    rows = list(CONDITIONS)
    if repetition_index % 3 == 1:
        rows.reverse()
    elif repetition_index % 3 == 2:
        rows = rows[::2] + rows[1::2]
    return tuple(rows)


def decode_hex(row: dict[str, Any], expected_bytes: int, label: str,
               errors: list[str]) -> bytes:
    encoded = row.get("data_hex")
    try:
        data = bytes.fromhex(encoded) if isinstance(encoded, str) else b""
    except ValueError:
        data = b""
    if len(data) != expected_bytes:
        errors.append(f"{label} has {len(data)} bytes; expected {expected_bytes}")
    return data


def analyze_control(operation: str, fill: int, command_id: int,
                    records: list[dict[str, Any]]) -> dict[str, Any]:
    base_operation = operation.removesuffix("_WARM")
    types = ("control", "gap", "allocation", "control_complete")
    correlated = [row for row in records if row.get("command_id") == command_id
                  and row.get("type") in types]
    grouped = {kind: [row for row in correlated if row.get("type") == kind] for kind in types}
    errors: list[str] = []
    for kind in types:
        if len(grouped[kind]) != 1:
            errors.append(f"expected one {kind} record, observed {len(grouped[kind])}")
    control = grouped["control"][0] if len(grouped["control"]) == 1 else {}
    gap_row = grouped["gap"][0] if len(grouped["gap"]) == 1 else {}
    allocation_row = grouped["allocation"][0] if len(grouped["allocation"]) == 1 else {}
    complete = grouped["control_complete"][0] if len(grouped["control_complete"]) == 1 else {}
    for row in correlated:
        if row.get("operation") != base_operation or row.get("geometry_id") != GEOMETRY_ID:
            errors.append(f"{row.get('type')} control identity mismatch")
        if row.get("type") != "gap" and row.get("destination_prefill_byte") != fill:
            errors.append(f"{row.get('type')} prefill mismatch")
    if control.get("radio_initialized") is not False or complete.get("radio_initialized") is not False:
        errors.append("control radio state was not false")
    if complete.get("status") != "PASS":
        errors.append("software control did not complete successfully")
    expected_zero = base_operation == "CPU_ZERO"
    if (control.get("zero_write_offset") != (1057 if expected_zero else 0)
            or control.get("zero_write_bytes") != (26 if expected_zero else 0)):
        errors.append("CPU zero-write extent differs from the preregistered span")
    gap = decode_hex(gap_row, 31, "shared gap", errors)
    allocation = decode_hex(allocation_row, ALLOCATION_BYTES, "full allocation", errors)
    if gap != bytes([fill]) * 31:
        errors.append("shared gap did not preserve the canary")
    expected = bytearray([fill]) * ALLOCATION_BYTES
    if expected_zero:
        expected[1057:1083] = bytes(26)
    if allocation != expected:
        errors.append("control allocation differs from its defined CPU-side result")
    return {
        "command_id": command_id,
        "operation": operation,
        "target_result": "NO_DMA" if base_operation == "NO_DMA" else "CPU_ONLY",
        "result": "INCONCLUSIVE" if errors else "PASS",
        "validation_issues": errors,
        "full_allocation_sha256": hashlib.sha256(allocation).hexdigest().upper(),
        "allocation_hex": allocation.hex().upper(),
        "observed_tail_hex": allocation[1052:1083].hex().upper(),
        "raw_probe_records": records,
    }


def analyze_window(operation: str, fill: int, command_id: int,
                   records: list[dict[str, Any]], allocation_hex: str | None) -> dict[str, Any]:
    errors: list[str] = []
    warm_expected = operation != "DMA_COLD"
    expected_types = {"pre_m2c_snapshot": 1, "post_m2c_snapshot": 1,
                      "warm_read": 1 if warm_expected else 0}
    correlated = [row for row in records if row.get("command_id") == command_id
                  and row.get("type") in expected_types]
    grouped = {kind: [row for row in correlated if row.get("type") == kind]
               for kind in expected_types}
    for kind, expected_count in expected_types.items():
        if len(grouped[kind]) != expected_count:
            errors.append(f"expected {expected_count} {kind} record(s), observed {len(grouped[kind])}")
    decoded: dict[str, bytes] = {}
    for kind, rows in grouped.items():
        for row in rows:
            if row.get("geometry_id") != GEOMETRY_ID or row.get("memory_domain") != "psram":
                errors.append(f"{kind} geometry or memory-domain mismatch")
            if row.get("offset_bytes") != TAIL_OFFSET or row.get("bytes") != TAIL_BYTES:
                errors.append(f"{kind} window extent mismatch")
            if row.get("cache_line_bytes") != 32:
                errors.append(f"{kind} does not report the expected 32-byte PSRAM data-cache line")
            if row.get("cache_warm_read") is not warm_expected:
                errors.append(f"{kind} cache treatment mismatch")
        if len(rows) == 1:
            decoded[kind] = decode_hex(rows[0], TAIL_BYTES, kind, errors)

    context_types = {"case", "control"}
    contexts = [row for row in records if row.get("command_id") == command_id
                and row.get("type") in context_types]
    if len(contexts) != 1:
        errors.append(f"expected one case/control context, observed {len(contexts)}")
    else:
        context = contexts[0]
        if context.get("cache_line_bytes", context.get("external_cache_line_bytes")) != 32:
            errors.append("case/control context does not report the expected 32-byte cache line")
        allocation_base = context.get("shared_allocation_base")
        try:
            base_value = int(allocation_base, 16) if isinstance(allocation_base, str) else -1
        except ValueError:
            base_value = -1
        if base_value < 0 or base_value % 32:
            errors.append("shared PSRAM allocation base is not reported as 32-byte aligned")
        if context.get("cache_warm_read") is not warm_expected and context.get("type") == "case":
            errors.append("case layout cache treatment differs from the requested arm")

    canary = bytes([fill]) * TAIL_BYTES
    warm = decoded.get("warm_read")
    pre = decoded.get("pre_m2c_snapshot")
    post = decoded.get("post_m2c_snapshot")
    if warm_expected and warm != canary:
        errors.append("warm-read bytes differ from the freshly synchronized canary")
    if allocation_hex is not None:
        try:
            allocation = bytes.fromhex(allocation_hex)
        except ValueError:
            allocation = b""
        if len(allocation) != ALLOCATION_BYTES:
            errors.append("post-M2C full-allocation record has invalid length")
        elif post is not None and post != allocation[TAIL_OFFSET:TAIL_OFFSET + TAIL_BYTES]:
            errors.append("post-M2C snapshot differs from the post-sync allocation bytes")

    base_operation = operation.removesuffix("_WARM")
    expectation = "observed"
    if base_operation == "NO_DMA":
        expectation = "prefill_preserved"
        if pre != canary or post != canary:
            errors.append("no-DMA warm control did not preserve canary in both snapshots")
    elif base_operation == "CPU_ZERO":
        expectation = "cpu_zero_visible"
        expected_cpu = bytes([fill]) * 5 + bytes(26)
        if pre != expected_cpu or post != expected_cpu:
            errors.append("CPU-zero snapshots do not show five canary bytes and a 26-byte zero span")

    if operation == "DMA_WARM":
        pre_m2c_class = "stale_prefill" if pre == canary else (
            "matches_post_m2c" if pre == post else "other_pre_m2c_view")
    elif operation == "DMA_COLD":
        pre_m2c_class = "matches_post_m2c" if pre == post else "other_pre_m2c_view"
    else:
        pre_m2c_class = expectation
    return {
        "pre_m2c_classification": pre_m2c_class,
        "warm_read_hex": warm.hex().upper() if warm is not None else None,
        "pre_m2c_snapshot_hex": pre.hex().upper() if pre is not None else None,
        "post_m2c_snapshot_hex": post.hex().upper() if post is not None else None,
        "validation_issues": errors,
        "result": "PASS" if not errors else "INCONCLUSIVE",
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
        safe = FLASH.PREP.SAFEINFO
        version_line = _read_reply(port, "VERSION?", "VERSION ")
        probe_line = _read_reply(port, "PROBE?", "PROBE ")
        probe = json.loads(probe_line[len("PROBE "):])
        safe_line = _read_reply(port, "SAFEINFO?", "SAFEINFO ")
        if (safe_line != safe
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
            op, fill = item["operation"], item["prefill_byte"]
            if op.startswith("DMA_"):
                cache_mode = op.removeprefix("DMA_")
                command = f"CACHE_RUN {cache_mode} {fill:02X} {sequence}"
                records = command_until(port, command, "complete", sequence)
                analyzed = BASE.analyze_run(5, fill, sequence, records)
                allocation = next((row.get("data_hex") for row in records
                                   if row.get("type") == "allocation"
                                   and row.get("command_id") == sequence), None)
                analyzed.update({
                    "operation": op,
                    "target_result": analyzed.get("result"),
                    "full_allocation_sha256": _allocation_sha(records),
                    "allocation_hex": allocation,
                })
            else:
                base_op = op.removesuffix("_WARM")
                command = f"CACHE_CONTROL {base_op} WARM {fill:02X} {sequence}"
                records = command_until(port, command, "control_complete", sequence)
                analyzed = analyze_control(op, fill, sequence, records)
            window = analyze_window(op, fill, sequence, records, analyzed.get("allocation_hex"))
            issues = list(analyzed.get("validation_issues", [])) + window["validation_issues"]
            analyzed.update({
                "operation": op,
                "cache_mode": "COLD" if op == "DMA_COLD" else "WARM",
                "pre_m2c_classification": window["pre_m2c_classification"],
                "warm_read_hex": window["warm_read_hex"],
                "pre_m2c_snapshot_hex": window["pre_m2c_snapshot_hex"],
                "post_m2c_snapshot_hex": window["post_m2c_snapshot_hex"],
                "validation_issues": issues,
                "result": "INCONCLUSIVE" if issues else analyzed.get("result", "INCONCLUSIVE"),
                "raw_probe_records": records,
            })
            runs.append({"sequence": sequence, **item, **analyzed})
    finally:
        port.close()

    complete = len(runs) == repetitions * len(CONDITIONS)
    matrix_analyzed = complete and all(row["result"] in {"PASS", "FAIL"} for row in runs)
    receipt = {
        "schema": "s3-gdma-eof-geometry-1052-cache-residency-capture/1",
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
        "cache_sync_contract": {
            "pre_operation_flags": ["ESP_CACHE_MSYNC_FLAG_DIR_C2M", "ESP_CACHE_MSYNC_FLAG_INVALIDATE"],
            "post_operation_flags": ["ESP_CACHE_MSYNC_FLAG_DIR_M2C"],
            "warm_window_offset_bytes": TAIL_OFFSET,
            "warm_window_bytes": TAIL_BYTES,
            "expected_external_cache_line_bytes": 32,
        },
        "condition_matrix": CONDITION_MATRIX,
        "schedule": schedule,
        "runs": runs,
        "result": "COMPLETE_ANALYZED_MATRIX" if matrix_analyzed else "INCONCLUSIVE",
        "scope": "Finite radio-off ESP32-S3 memory-to-memory DMA with explicit PSRAM cache-residency reads. Snapshots are captured before and after the pinned M2C invalidation. No Wi-Fi/PHY or RF path runs.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def _read_reply(port: Any, command: str, prefix: str, timeout_s: float = 3.0) -> str:
    port.write(command.encode("ascii") + b"\n")
    port.flush()
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        raw = port.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="replace").rstrip("\r\n")
        if line.startswith("ERR "):
            raise RuntimeError(f"device rejected {command}: {line}")
        if line.startswith(prefix):
            return line
    raise TimeoutError(f"device did not return {prefix.strip()} within {timeout_s:g} s")


def _allocation_sha(records: list[dict[str, Any]]) -> str | None:
    rows = [row for row in records if row.get("type") == "allocation"]
    if len(rows) != 1:
        return None
    try:
        data = bytes.fromhex(rows[0].get("data_hex", ""))
    except ValueError:
        return None
    return hashlib.sha256(data).hexdigest().upper() if len(data) == ALLOCATION_BYTES else None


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

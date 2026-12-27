#!/usr/bin/env python3
"""Capture a radio-off fixed-RX TX-extension dose sweep."""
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
from raw_geometry_analysis import (
    SOURCE_TAIL_PATTERN_BASE, SOURCE_TAIL_TEST_BYTES,
    best_prefix_candidate, sample_byte, source_backing_buffer, source_payload,
)  # noqa: E402

PROFILE = "s3-gdma-eof-geometry-1052-tail-dose-sweep-0.1.0"
MODE = "gdma-eof-geometry-1052-tail-dose-sweep"
CAPABILITY = "GDMA_EOF_GEOMETRY_1052_TAIL_DOSE_SWEEP_V1"
ANALYZER_VERSION = "tail-dose-sweep-capture-analyzer-0.1.0"
SHARED_GAP_BACKING_BYTES = 1152
TRANSFER_BYTES = 1052
SENTINEL_BYTE = 0xA5
BURST_BYTES = 32
BURST_SIZES = (BURST_BYTES,)
FIRST_SEGMENT_CUTS = (33,)
FIXED_DESTINATION_OFFSET = 64
GEOMETRIES: dict[str, tuple[int, ...]] = {
    "g1052": (TRANSFER_BYTES,),
    "g33-1019": (33, 1019),
    "g33-1019-gap64": (33, 1019),
}
SHARED_GAP_GEOMETRIES = {geometry_id for geometry_id in GEOMETRIES if geometry_id.endswith("-gap64")}
MATRIX_GEOMETRIES = tuple(GEOMETRIES)
SWEEP_EXTENSIONS = tuple(range(32))
EXTENSION_SWEEP_GEOMETRY = "g33-1019-gap64"
CONTROL_CONDITIONS = (
    ("g1052", "psram", BURST_BYTES, 0, 0),
    ("g33-1019", "psram", BURST_BYTES, 0, 0),
    ("g33-1019", "sram", BURST_BYTES, 0, 0),
    ("g33-1019-gap64", "sram", BURST_BYTES, 0, 0),
)
CONDITIONS = tuple(
    [(EXTENSION_SWEEP_GEOMETRY, "psram", BURST_BYTES, 0, extension)
     for extension in SWEEP_EXTENSIONS] + list(CONTROL_CONDITIONS)
)
CONDITION_MATRIX = [
    {"memory_domain": "internal_sram" if domain == "sram" else "psram",
     "burst_bytes": BURST_BYTES,
     "geometry_id": geometry_id,
     "descriptor_lengths": list(GEOMETRIES[geometry_id]),
     "tx_extension_bytes": extension,
     "tx_descriptor_length_bytes": TRANSFER_BYTES + extension,
     "implementation": (
         "shared_allocation_explicit_destination_offset"
         if geometry_id in SHARED_GAP_GEOMETRIES else
         "single_descriptor" if geometry_id == "g1052" else
         "separate_allocation_descriptor_chain"
     )}
    for geometry_id, domain, _, _, extension in CONDITIONS
]


def tx_descriptor_length_for(geometry_id: str, memory_domain: str, burst_bytes: int,
                             tx_extension_bytes: int = 0) -> int:
    """Return TX length; only shared PSRAM cut-33 sweeps extension 0..31."""
    if burst_bytes != BURST_BYTES or not 0 <= tx_extension_bytes <= 31:
        raise ValueError("unsupported burst or TX extension")
    if tx_extension_bytes and not (
            memory_domain == "psram" and geometry_id == EXTENSION_SWEEP_GEOMETRY):
        raise ValueError("nonzero TX extension is restricted to the shared PSRAM sweep")
    return TRANSFER_BYTES + tx_extension_bytes


def shared_gap_offset_for(geometry_id: str, burst_bytes: int) -> int:
    del burst_bytes
    return FIXED_DESTINATION_OFFSET if geometry_id in SHARED_GAP_GEOMETRIES else 0


def ordered_conditions_for_repeat(repetition_index: int) -> tuple[tuple[str, str, int, int, int], ...]:
    """Counterbalance ascending, descending, and bit-reversed extension orders."""
    if repetition_index % 3 == 0:
        extension_order = list(range(32))
    elif repetition_index % 3 == 1:
        extension_order = list(reversed(range(32)))
    else:
        extension_order = [int(f"{value:05b}"[::-1], 2) for value in range(32)]
    controls = list(CONTROL_CONDITIONS)
    shift = repetition_index % len(controls)
    controls = controls[shift:] + controls[:shift]
    ordered: list[tuple[str, str, int, int, int]] = []
    for index, extension in enumerate(extension_order):
        ordered.append((EXTENSION_SWEEP_GEOMETRY, "psram", BURST_BYTES, 0, extension))
        if index in (7, 15, 23, 31):
            ordered.append(controls[index // 8])
    return tuple(ordered)
sys.path.insert(0, str(FLASH_TOOL.parent))
import flash_s3_app as FLASH  # noqa: E402


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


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


def capture_case(port: Any, memory_domain: str, geometry_id: str,
                 burst_bytes: int, source_phase_bytes: int, tx_extension_bytes: int,
                 command_id: int) -> list[dict[str, Any]]:
    command_text = (f"RUN {memory_domain.upper()} {burst_bytes} {source_phase_bytes} "
                    f"{geometry_id} {tx_extension_bytes} {command_id}")
    port.write(command_text.encode("ascii") + b"\n")
    port.flush()
    deadline = time.monotonic() + 8.0
    records: list[dict[str, Any]] = []
    expected_domain = "internal_to_psram" if memory_domain == "psram" else "internal_to_internal"
    while time.monotonic() < deadline:
        raw = port.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="replace").rstrip("\r\n")
        if line.startswith("ERR "):
            records.append({"type": "protocol_rejected", "command": command_text,
                            "command_id": command_id, "detail": line})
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
        # A target-reported timeout is itself the terminal run record. It may
        # occur before RX_DONE and therefore legitimately have no COMPLETE.
        if (record.get("type") == "result"
                and record.get("command_id") == command_id
                and record.get("result") == "TIMEOUT"):
            return records
        if (record.get("type") == "complete"
                and record.get("memory_domain") == expected_domain
                and record.get("geometry_id") == geometry_id
                and record.get("command_id") == command_id
                and record.get("burst_bytes") == burst_bytes
                and record.get("tx_extension_bytes") == tx_extension_bytes
                and record.get("tx_descriptor_length_bytes") ==
                    tx_descriptor_length_for(geometry_id, memory_domain, burst_bytes,
                                             tx_extension_bytes)
                and record.get("destination_phase_bytes") == 0
                and record.get("source_phase_bytes") == source_phase_bytes):
            return records
    records.append({
        "type": "host_timeout",
        "command": command_text,
        "command_id": command_id,
        "detail": "command did not reach its matching DMPROBE complete within 8 seconds",
    })
    return records


def _address(value: Any) -> int | None:
    if not isinstance(value, str) or not value.startswith("0x"):
        return None
    try:
        return int(value, 16)
    except ValueError:
        return None


def analyze_case(memory_domain: str, geometry_id: str, burst_bytes: int, source_phase_bytes: int,
                 tx_extension_bytes: int, command_id: int,
                 records: list[dict[str, Any]]) -> dict[str, Any]:
    memory_domain = memory_domain.lower()
    expected_domain = "internal_to_psram" if memory_domain == "psram" else "internal_to_internal"
    lengths = list(GEOMETRIES[geometry_id])
    expected_mask = (1 << len(lengths)) - 1
    if any(row.get("type") == "protocol_rejected" for row in records):
        return {"memory_domain": memory_domain, "geometry_id": geometry_id,
                "burst_bytes": burst_bytes, "destination_phase_bytes": 0,
                "source_phase_bytes": source_phase_bytes,
                "tx_extension_bytes": tx_extension_bytes,
                "command_id": command_id, "descriptor_lengths": lengths,
                "result": "NOT-RUN", "reason": "firmware rejected the requested command",
                "raw_probe_records": records}
    timeout_records = [row for row in records
                       if row.get("type") == "result"
                       and row.get("command_id") == command_id
                       and row.get("result") == "TIMEOUT"]
    if timeout_records:
        timeout_record = timeout_records[0]
        timeout_issues: list[str] = []
        if len(timeout_records) != 1:
            timeout_issues.append(f"expected one correlated TIMEOUT result, observed {len(timeout_records)}")
        expected_timeout_identity = {
            "geometry_id": geometry_id,
            "memory_domain": expected_domain,
            "eof_mode": "terminal",
            "burst_bytes": burst_bytes,
            "destination_phase_bytes": 0,
            "source_phase_bytes": source_phase_bytes,
            "repetitions_requested": 1,
            "repetitions_completed": 0,
            "bytes_per_transfer": TRANSFER_BYTES,
            "tx_descriptor_length_bytes": tx_descriptor_length_for(
                geometry_id, memory_domain, burst_bytes, tx_extension_bytes),
            "tx_extension_bytes": tx_extension_bytes,
            "rx_descriptor_lengths": lengths,
            "timeout": True,
            "radio_initialized": False,
        }
        for field, expected in expected_timeout_identity.items():
            if timeout_record.get(field) != expected:
                timeout_issues.append(
                    f"TIMEOUT result {field}={timeout_record.get(field)!r}, expected {expected!r}")
        for field in ("bytes_accounted_total", "expected_bytes_total", "bytes_matched_total",
                      "bytes_sentinel_total", "bytes_other_total", "rx_done_callback_total",
                      "rx_eof_total", "tx_eof_total", "rx_error_total", "tx_error_total"):
            if timeout_record.get(field) != 0:
                timeout_issues.append(f"TIMEOUT result {field}={timeout_record.get(field)!r}, expected 0")
        disposition = "FAIL" if not timeout_issues else "INCONCLUSIVE"
        return {
            "memory_domain": memory_domain,
            "geometry_id": geometry_id,
            "burst_bytes": burst_bytes,
            "destination_phase_bytes": 0,
            "source_phase_bytes": source_phase_bytes,
            "descriptor_lengths": lengths,
            "command_id": command_id,
            "result": disposition,
            "target_result": "TIMEOUT",
            "reason": ("target reported TIMEOUT before any RX_DONE/EOF" if not timeout_issues
                       else "target TIMEOUT result failed identity/accounting checks"),
            "target_errors": [],
            "validation_issues": timeout_issues,
            "case": None,
            "source_backing_region": None,
            "result_record": timeout_record,
            "completion": None,
            "raw_data_segments": [],
            "shared_gap": {
                "expected_bytes": (
                    shared_gap_offset_for(geometry_id, burst_bytes) - lengths[0]
                    if geometry_id in SHARED_GAP_GEOMETRIES else 0
                ),
                "record_count": 0,
                "canary_intact": None,
                "raw_record": None,
            },
            "merged_payload": None,
            "raw_probe_records": records,
        }
    if any(row.get("type") == "host_timeout" for row in records):
        observed = [row for row in records if row.get("type") == "result"
                    and row.get("command_id") == command_id]
        if any(row.get("result") in {"FAIL", "TIMEOUT"} for row in observed):
            disposition = "FAIL"
            reason = "target reported an unsuccessful run before the host timeout"
        else:
            disposition = "INCONCLUSIVE"
            reason = "host did not observe the matching command completion"
        return {"memory_domain": memory_domain, "geometry_id": geometry_id,
                "burst_bytes": burst_bytes, "destination_phase_bytes": 0,
                "source_phase_bytes": source_phase_bytes,
                "command_id": command_id, "descriptor_lengths": lengths,
                "result": disposition, "reason": reason,
                "raw_probe_records": records}

    cases = [row for row in records if row.get("type") == "case"]
    results = [row for row in records if row.get("type") == "result"]
    completions = [row for row in records if row.get("type") == "complete"]
    data_records = [row for row in records if row.get("type") == "data"]
    merged_records = [row for row in records if row.get("type") == "merged_data"]
    gap_records = [row for row in records if row.get("type") == "gap"]
    errors = [row for row in records if row.get("type") == "error"]
    issues: list[str] = []
    for record in [*cases, *results, *completions, *data_records, *gap_records, *errors]:
        if record.get("command_id") != command_id:
            issues.append(f"{record.get('type')} command_id does not match requested command")
        if record.get("geometry_id") != geometry_id:
            issues.append(f"{record.get('type')} geometry identity does not match request")
        if record.get("memory_domain") != expected_domain:
            issues.append(f"{record.get('type')} memory domain does not match request")
        if record.get("burst_bytes") != burst_bytes:
            issues.append(f"{record.get('type')} burst size does not match request")
        if record.get("type") == "data" and geometry_id in SHARED_GAP_GEOMETRIES:
            segment_index = record.get("segment_index")
            expected_segment_phases = [0, shared_gap_offset_for(geometry_id, burst_bytes) % 64]
            if (type(segment_index) is not int or not 0 <= segment_index < len(expected_segment_phases)
                    or record.get("destination_phase_bytes") != expected_segment_phases[segment_index]):
                issues.append("data destination phase does not match its shared-allocation segment offset")
        elif record.get("destination_phase_bytes") != 0:
            issues.append(f"{record.get('type')} destination phase is not fixed at zero")
        if record.get("source_phase_bytes") != source_phase_bytes:
            issues.append(f"{record.get('type')} source phase does not match request")
        if record.get("tx_extension_bytes") != tx_extension_bytes:
            issues.append(f"{record.get('type')} TX extension does not match request")
    if len(cases) != 1:
        issues.append(f"expected one case record, observed {len(cases)}")
    if len(results) != 1:
        issues.append(f"expected one result record, observed {len(results)}")
    if len(completions) != 1:
        issues.append(f"expected one completion record, observed {len(completions)}")
    if errors:
        issues.append("firmware emitted a correlated target error")

    case = cases[0] if len(cases) == 1 else {}
    result = results[0] if len(results) == 1 else {}
    completion = completions[0] if len(completions) == 1 else {}
    expected_psram = memory_domain == "psram"
    expected_external_by_descriptor = (
        [True, False] if geometry_id == "idf-cache-split" and expected_psram
        else [expected_psram] * len(lengths)
    )
    raw_segments: list[dict[str, Any]] = []
    source_buffer = source_backing_buffer(source_phase_bytes)
    source_backing_sha256 = hashlib.sha256(source_buffer).hexdigest().upper()

    if case:
        identity = {
            "command_id": command_id,
            "geometry_id": geometry_id,
            "memory_domain": expected_domain,
            "eof_mode": "terminal",
            "burst_bytes": burst_bytes,
            "destination_phase_bytes": 0,
            "source_phase_bytes": source_phase_bytes,
            "source_phase_mod64": source_phase_bytes,
            "rx_descriptor_lengths": lengths,
            "tx_descriptor_length_bytes": tx_descriptor_length_for(
                geometry_id, memory_domain, burst_bytes, tx_extension_bytes),
            "tx_extension_bytes": tx_extension_bytes,
            "eof_index": len(lengths) - 1,
            "radio_initialized": False,
            "source_internal": True,
            "descriptor_lists_internal": True,
            "destination_is_external_ram_by_descriptor": expected_external_by_descriptor,
            "access_ext_mem": expected_psram,
        }
        for field, expected in identity.items():
            if case.get(field) != expected:
                issues.append(f"case {field}={case.get(field)!r}, expected {expected!r}")
        for field in ("source_address", "source_backing_address",
                      "tx_descriptor_head", "rx_descriptor_head"):
            if _address(case.get(field)) is None:
                issues.append(f"invalid hexadecimal address: {field}")
        source_address = _address(case.get("source_address"))
        source_backing_address = _address(case.get("source_backing_address"))
        backing_hex = case.get("source_backing_hex")
        if (type(case.get("source_backing_bytes")) is not int
                or case.get("source_backing_bytes") != 4096
                or not isinstance(backing_hex, str) or len(backing_hex) != 8192):
            issues.append("full source backing-region record is missing or has the wrong size")
        else:
            try:
                observed_backing = bytes.fromhex(backing_hex)
            except ValueError:
                observed_backing = b""
                issues.append("source backing-region hex is malformed")
            if observed_backing and observed_backing != source_buffer:
                issues.append("source backing-region bytes differ from the deterministic phase fixture")
        if source_address is not None and source_backing_address is not None:
            if source_backing_address % 64 != 0:
                issues.append("source backing address is not 64-byte aligned")
            if source_address != source_backing_address + source_phase_bytes:
                issues.append("source pointer does not equal the backing base plus requested phase")
            if source_address % 64 != source_phase_bytes:
                issues.append("source pointer does not have the requested modulo-64 phase")
        tx_alignment = case.get("tx_buffer_alignment")
        if (type(tx_alignment) is int and tx_alignment > 0 and source_address is not None
                and source_address % tx_alignment != 0):
            issues.append("source pointer violates the reported TX buffer alignment")
        addresses = case.get("destination_addresses")
        if not isinstance(addresses, list) or len(addresses) != len(lengths) or any(
                _address(address) is None for address in addresses):
            issues.append("destination address list does not match descriptor count")
        bases = case.get("destination_allocation_bases")
        if (not isinstance(bases, list) or len(bases) != len(lengths)
                or any(_address(address) is None for address in bases)):
            issues.append("destination allocation bases do not match descriptor count")
        elif any(int(_address(address)) % 64 != 0 for address in bases):
            issues.append("destination allocation base is not 64-byte aligned")
        shared_gap = geometry_id in SHARED_GAP_GEOMETRIES
        shared_gap_offset = shared_gap_offset_for(geometry_id, burst_bytes)
        shared_gap_bytes = shared_gap_offset - lengths[0] if shared_gap else 0
        shared_allocation_bytes = SHARED_GAP_BACKING_BYTES
        if isinstance(addresses, list) and len(addresses) == len(lengths) and all(
                _address(address) is not None for address in addresses):
            observed_addresses = [_address(address) for address in addresses]
            expected_phases = ([0, shared_gap_offset % 64] if shared_gap else [0] * len(lengths))
            if case.get("destination_phase_bytes_by_segment") != expected_phases:
                issues.append("reported per-segment destination phases do not match the selected layout")
            required_alignment = burst_bytes if expected_psram else 4
            if any(address % required_alignment != 0 for address in observed_addresses):
                issues.append("destination address violates its configured DMA burst/memory alignment")
            if shared_gap:
                base = _address(case.get("shared_allocation_base"))
                expected = {
                    "shared_allocation_used": True,
                    "shared_allocation_bytes": shared_allocation_bytes,
                    "shared_second_segment_offset": shared_gap_offset,
                    "shared_gap_bytes": shared_gap_bytes,
                }
                for field, wanted in expected.items():
                    if case.get(field) != wanted:
                        issues.append(f"case {field}={case.get(field)!r}, expected {wanted!r}")
                if base is None or base % 64 != 0:
                    issues.append("shared backing allocation base is invalid or not 64-byte aligned")
                if observed_addresses != [base, base + shared_gap_offset] if base is not None else True:
                    issues.append("shared descriptor addresses do not match the reported backing base and offset")
                if bases != [case.get("shared_allocation_base")] * 2:
                    issues.append("shared descriptors do not report one common allocation base")
                if case.get("destination_allocation_bytes") != [shared_allocation_bytes] * 2:
                    issues.append("shared descriptors do not report the same backing-allocation extent")
                if case.get("destination_allocated_bytes") != lengths:
                    issues.append("shared descriptor usable spans do not match the selected cut")
            else:
                if any(address % 64 != 0 for address in observed_addresses):
                    issues.append("separate destination addresses are not fixed at modulo-64 phase zero")
                if (case.get("shared_allocation_used") is not False
                        or case.get("shared_allocation_bytes") != 0
                        or case.get("shared_second_segment_offset") != 0
                        or case.get("shared_gap_bytes") != 0):
                    issues.append("non-shared geometry reports unexpected shared-allocation metadata")
        elif case.get("destination_phase_bytes_by_segment") != [0] * len(lengths):
            issues.append("reported destination pointer phases are invalid")
        allocation_sizes = case.get("destination_allocated_bytes")
        if (not isinstance(allocation_sizes, list) or len(allocation_sizes) != len(lengths)
                or any(type(size) is not int or size < length
                       for size, length in zip(allocation_sizes, lengths))):
            issues.append("destination allocation sizes do not cover each descriptor")
        elif isinstance(addresses, list) and len(addresses) == len(lengths) and all(
                _address(address) is not None for address in addresses):
            regions = sorted((int(_address(address)), int(_address(address)) + size)
                             for address, size in zip(addresses, allocation_sizes))
            if any(regions[index][0] < regions[index - 1][1]
                   for index in range(1, len(regions))):
                issues.append("destination descriptor allocations overlap")
        for field in ("tx_buffer_alignment", "rx_buffer_alignment"):
            value = case.get(field)
            if type(value) is not int or value <= 0:
                issues.append(f"invalid DMA alignment: {field}")
        expected_rx_alignment = burst_bytes if expected_psram else 4
        if case.get("rx_buffer_alignment") != expected_rx_alignment:
            issues.append("RX buffer alignment does not match the established memory-domain constraint")
        if type(case.get("rx_channel_id")) is not int or case["rx_channel_id"] < 0:
            issues.append("invalid RX channel identity")
        if type(case.get("psram_bytes")) is not int or case["psram_bytes"] <= 0:
            issues.append("target did not report initialized PSRAM capacity")
        if geometry_id == "idf-cache-split":
            expected_split = {
                "cache_split_helper_used": True,
                "split_head_length": 0,
                "split_body_length": 1024,
                "split_tail_length": 28,
            }
            for field, expected in expected_split.items():
                if case.get(field) != expected:
                    issues.append(f"case {field}={case.get(field)!r}, expected {expected!r}")
            if type(case.get("external_cache_line_bytes")) is not int or case["external_cache_line_bytes"] not in (32, 64):
                issues.append("IDF helper external cache line size is not 32 or 64 bytes")
            for field in ("split_original_address", "split_stash_address"):
                if _address(case.get(field)) is None:
                    issues.append(f"invalid IDF cache-split address: {field}")
            stash_address = _address(case.get("split_stash_address"))
            if stash_address is not None and stash_address % 64 != 0:
                issues.append("IDF cache-split stash is not 64-byte aligned")
            stash_bytes = case.get("split_stash_bytes")
            if type(stash_bytes) is not int or stash_bytes < 28:
                issues.append("IDF cache-split stash allocation does not cover the tail")
        if geometry_id == "raw-psram-1024-28":
            addresses = case.get("destination_addresses")
            bases = case.get("destination_allocation_bases")
            if (not isinstance(addresses, list) or len(addresses) != 2
                    or any(_address(address) is None for address in addresses)):
                issues.append("raw PSRAM tail-control destination addresses are invalid")
            elif _address(addresses[1]) != _address(addresses[0]) + 1024:
                issues.append("raw PSRAM tail descriptor is not contiguous at offset 1024")
            if bases != addresses:
                issues.append("raw PSRAM tail-control allocation bases do not match descriptor starts")
            if case.get("destination_allocation_bytes") != [1024, 64]:
                issues.append("raw PSRAM tail-control allocation spans are not [1024,64]")
            if case.get("destination_allocated_bytes") != [1024, 64]:
                issues.append("raw PSRAM tail-control usable spans are not [1024,64]")

    if result:
        identity = {
            "command_id": command_id,
            "geometry_id": geometry_id,
            "memory_domain": expected_domain,
            "eof_mode": "terminal",
            "result": "PASS",
            "repetitions_requested": 1,
            "repetitions_completed": 1,
            "bytes_per_transfer": TRANSFER_BYTES,
            "tx_descriptor_length_bytes": tx_descriptor_length_for(
                geometry_id, memory_domain, burst_bytes, tx_extension_bytes),
            "tx_extension_bytes": tx_extension_bytes,
            "burst_bytes": burst_bytes,
            "destination_phase_bytes": 0,
            "source_phase_bytes": source_phase_bytes,
            "bytes_accounted_total": TRANSFER_BYTES,
            "expected_bytes_total": TRANSFER_BYTES,
            "bytes_matched_total": TRANSFER_BYTES,
            "bytes_sentinel_total": 0,
            "bytes_other_total": 0,
            "segment_bytes_matched": lengths,
            "segment_bytes_sentinel": [0] * len(lengths),
            "segment_bytes_other": [0] * len(lengths),
            "rx_descriptor_lengths": lengths,
            "rx_eof_total": 1,
            "tx_eof_total": 1,
            "rx_error_total": 0,
            "tx_error_total": 0,
            "rx_owner_cpu_mask_first": expected_mask,
            "rx_owner_cpu_mask_last": expected_mask,
            "expected_rx_owner_cpu_mask": expected_mask,
            "rx_owner_cpu_mask_stable": True,
            "tx_owner_cpu": True,
            "rx_engine_idle": True,
            "tx_engine_idle": True,
            "timeout": False,
            "radio_initialized": False,
        }
        for field, expected in identity.items():
            if result.get(field) != expected:
                issues.append(f"result {field}={result.get(field)!r}, expected {expected!r}")
        if type(result.get("rx_done_callback_total")) is not int or result["rx_done_callback_total"] < 0:
            issues.append("RX_DONE callback count is not a valid observation")
        elapsed = result.get("task_elapsed_us")
        if type(elapsed) is not int or elapsed < 0:
            issues.append("task elapsed time is not a nonnegative integer")

        if result.get("rx_engine_idle") is True and result.get("tx_engine_idle") is True:
            source = source_payload()
            if len(data_records) != len(lengths):
                issues.append(f"expected one raw-data record per descriptor, observed {len(data_records)}")
            by_index = {record.get("segment_index"): record for record in data_records}
            if len(by_index) != len(data_records):
                issues.append("raw-data records contain duplicate descriptor indices")
            sentinel = 0xA5
            offset = 0
            observed_matching: list[int] = []
            observed_sentinel: list[int] = []
            observed_other: list[int] = []
            for segment_index, length in enumerate(lengths):
                record = by_index.get(segment_index, {})
                encoded = record.get("data_hex")
                if (record.get("segment_length") != length or not isinstance(encoded, str)
                        or len(encoded) != 2 * length):
                    issues.append(f"raw-data descriptor {segment_index} has an invalid length or hex payload")
                    offset += length
                    continue
                try:
                    observed = bytes.fromhex(encoded)
                except ValueError:
                    issues.append(f"raw-data descriptor {segment_index} contains invalid hex")
                    offset += length
                    continue
                expected = source[offset:offset + length]
                matching = sum(actual == wanted for actual, wanted in zip(observed, expected))
                sentinel_count = sum(value == sentinel for value in observed)
                other_count = length - matching - sentinel_count
                observed_matching.append(matching)
                observed_sentinel.append(sentinel_count)
                observed_other.append(other_count)
                payload_offset, payload_matching, payload_probe = best_prefix_candidate(observed, source)
                buffer_offset, buffer_matching, buffer_probe = best_prefix_candidate(observed, source_buffer)
                raw_segments.append({
                    "segment_index": segment_index,
                    "segment_length": length,
                    "sha256": hashlib.sha256(observed).hexdigest().upper(),
                    "expected_source_offset": offset,
                    "matched_expected_bytes": matching,
                    "sentinel_bytes": sentinel_count,
                    "other_bytes": other_count,
                    "tx_payload_offset_candidate": payload_offset,
                    "tx_payload_candidate_matched_bytes": payload_matching,
                    "tx_payload_candidate_prefix_bytes": payload_probe,
                    "source_buffer_offset_candidate": buffer_offset,
                    "source_buffer_logical_offset_candidate": (
                        buffer_offset - source_phase_bytes if buffer_offset is not None else None
                    ),
                    "source_backing_sha256": source_backing_sha256,
                    "source_buffer_candidate_matched_bytes": buffer_matching,
                    "source_buffer_candidate_prefix_bytes": buffer_probe,
                    "first_32_bytes_hex": observed[:32].hex().upper(),
                    "last_32_bytes_hex": observed[-32:].hex().upper(),
                })
                offset += length
            if len(observed_matching) == len(lengths):
                if (result.get("segment_bytes_matched") != observed_matching
                        or result.get("segment_bytes_sentinel") != observed_sentinel
                        or result.get("segment_bytes_other") != observed_other):
                    issues.append("firmware byte counters disagree with independent raw-data classification")

    gap_corrupted = False
    gap_valid = False
    if geometry_id in SHARED_GAP_GEOMETRIES:
        if len(gap_records) != 1:
            issues.append(f"expected one shared-allocation gap record, observed {len(gap_records)}")
        elif len(gap_records) == 1:
            gap = gap_records[0]
            encoded = gap.get("data_hex")
            expected_gap_bytes = shared_gap_offset_for(geometry_id, burst_bytes) - lengths[0]
            if (gap.get("bytes") != expected_gap_bytes or not isinstance(encoded, str)
                    or len(encoded) != 2 * expected_gap_bytes):
                issues.append("shared-allocation gap record has an invalid length or hex payload")
            else:
                try:
                    observed_gap = bytes.fromhex(encoded)
                except ValueError:
                    observed_gap = b""
                    issues.append("shared-allocation gap record contains malformed hex")
                if len(observed_gap) == expected_gap_bytes:
                    gap_corrupted = any(value != SENTINEL_BYTE for value in observed_gap)
                    gap_valid = True
                    if gap_corrupted:
                        issues.append("shared-allocation inter-segment canary changed during DMA")
    elif gap_records:
        issues.append("unexpected shared-allocation gap record outside the shared-gap geometry")

    if completion:
        identity = {
            "command_id": command_id,
            "geometry_id": geometry_id,
            "memory_domain": expected_domain,
            "eof_mode": "terminal",
            "burst_bytes": burst_bytes,
            "destination_phase_bytes": 0,
            "source_phase_bytes": source_phase_bytes,
            "tx_descriptor_length_bytes": tx_descriptor_length_for(
                geometry_id, memory_domain, burst_bytes, tx_extension_bytes),
            "tx_extension_bytes": tx_extension_bytes,
        }
        for field, expected in identity.items():
            if completion.get(field) != expected:
                issues.append(f"completion {field}={completion.get(field)!r}, expected {expected!r}")

    merged_payload: dict[str, Any] | None = None
    if geometry_id == "idf-cache-split":
        if len(merged_records) != 1:
            issues.append(f"expected one post-merge payload record, observed {len(merged_records)}")
        elif len(merged_records) == 1:
            merged = merged_records[0]
            encoded = merged.get("data_hex")
            expected_payload = source_payload()
            if (merged.get("command_id") != command_id
                    or merged.get("geometry_id") != geometry_id
                    or merged.get("memory_domain") != "internal_to_psram"
                    or merged.get("burst_bytes") != burst_bytes
                    or merged.get("bytes") != TRANSFER_BYTES
                    or not isinstance(encoded, str) or len(encoded) != 2 * TRANSFER_BYTES):
                issues.append("post-merge payload identity, length, or encoding is invalid")
            else:
                try:
                    observed_merged = bytes.fromhex(encoded)
                except ValueError:
                    observed_merged = b""
                    issues.append("post-merge payload contains invalid hex")
                if observed_merged != expected_payload:
                    issues.append("post-merge PSRAM payload differs from the deterministic TX payload")
                merged_payload = {
                    "bytes": len(observed_merged),
                    "sha256": hashlib.sha256(observed_merged).hexdigest().upper(),
                    "matched_expected_bytes": sum(a == b for a, b in zip(observed_merged, expected_payload)),
                }
    elif merged_records:
        issues.append("unexpected post-merge payload record outside the IDF helper condition")

    if gap_corrupted:
        disposition = "FAIL"
    elif errors and len(completions) == 1:
        disposition = "FAIL"
    elif issues:
        disposition = "FAIL" if result.get("result") in {"FAIL", "TIMEOUT"} else "INCONCLUSIVE"
    elif result.get("result") == "PASS":
        disposition = "PASS"
    elif result.get("result") in {"FAIL", "TIMEOUT"}:
        disposition = "FAIL"
    else:
        disposition = "INCONCLUSIVE"
    return {
        "memory_domain": memory_domain,
        "geometry_id": geometry_id,
        "burst_bytes": burst_bytes,
        "destination_phase_bytes": 0,
        "source_phase_bytes": source_phase_bytes,
        "descriptor_lengths": lengths,
        "command_id": command_id,
        "result": disposition,
        "target_result": result.get("result"),
        "target_errors": errors,
        "validation_issues": issues,
        "case": case,
        "source_backing_region": {
            "bytes": len(source_buffer),
            "sha256": source_backing_sha256,
            "pointer_phase_bytes": source_phase_bytes,
            "payload_offset": source_phase_bytes,
            "payload_bytes": TRANSFER_BYTES,
            "payload_sha256": hashlib.sha256(source_payload()).hexdigest().upper(),
        },
        "result_record": result,
        "completion": completion,
        "raw_data_segments": raw_segments,
        "shared_gap": {
            "expected_bytes": (
                shared_gap_offset_for(geometry_id, burst_bytes) - lengths[0]
                if geometry_id in SHARED_GAP_GEOMETRIES else 0
            ),
            "record_count": len(gap_records),
            "canary_intact": (not gap_corrupted) if gap_valid else None,
            "raw_record": gap_records[0] if len(gap_records) == 1 else None,
        },
        "merged_payload": merged_payload,
        "raw_probe_records": records,
    }


def capture(board_id: str, identity_map_path: Path, flash_receipt_path: Path, output: Path,
            repetitions: int) -> dict[str, Any]:
    if output.exists():
        raise FileExistsError(f"refusing to overwrite capture receipt: {output}")
    identity_map = FLASH.read_json(identity_map_path)
    _, enrolled = FLASH.enrolled_port(identity_map, board_id)
    flash_receipt = FLASH.read_json(flash_receipt_path)
    try:
        import serial
    except ImportError as exc:
        raise RuntimeError("pinned Python environment must provide pyserial") from exc

    image = ARTIFACTS / f"{PROFILE}.bin"
    build_receipt = image.with_suffix(".build.json")
    if not image.is_file() or not build_receipt.is_file():
        raise FileNotFoundError("candidate image or build receipt is missing")
    build = json.loads(build_receipt.read_text(encoding="utf-8"))
    image_hash = sha256(image)
    flash_probe_line = flash_receipt.get("probe_reply", "")
    try:
        flash_probe = json.loads(flash_probe_line[len("PROBE "):])
    except (TypeError, json.JSONDecodeError):
        flash_probe = {}
    if (flash_receipt.get("result") != "PASS"
            or flash_receipt.get("board_id") != board_id
            or flash_receipt.get("port") != enrolled.device
            or flash_receipt.get("image_sha256") != image_hash
            or flash_receipt.get("capability_evidence_source") != "PROBE.capability"
            or flash_probe.get("profile") != PROFILE
            or flash_probe.get("capability") != CAPABILITY
            or flash_probe.get("radio_initialized") is not False
            or flash_probe.get("psram_initialized") is not True
            or flash_receipt.get("safeinfo_reply") != FLASH.PREP.SAFEINFO):
        raise ValueError("candidate-flash receipt does not prove this image, profile capability, board, and radio-off state")
    expected_partitions = {name: list(lengths) for name, lengths in GEOMETRIES.items()}
    if (build.get("profile") != PROFILE
            or image_hash != build.get("image", {}).get("sha256")
            or build.get("experiment", {}).get("configured_burst_sizes") != list(BURST_SIZES)
            or build.get("experiment", {}).get("descriptor_partitions") != expected_partitions
            or build.get("experiment", {}).get("destination_phase_bytes") != 0
            or build.get("experiment", {}).get("source_phase_bytes") != 0
            or build.get("experiment", {}).get("condition_count_total") != len(CONDITIONS)
            or build.get("experiment", {}).get("condition_matrix") != CONDITION_MATRIX
            or build.get("experiment", {}).get("fixed_destination_offset", {}).get("second_segment_offset")
            != FIXED_DESTINATION_OFFSET
            or len(CONDITIONS) != 36
            or build.get("build", {}).get("radio_initialization_in_source") is not False
            or build.get("build", {}).get("rf_path_in_source") is not False):
        raise ValueError("candidate image does not match its build receipt")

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
        observed_version = control_command(port, "VERSION?", "VERSION ")
        observed_probe = control_command(port, "PROBE?", "PROBE ")
        probe = json.loads(observed_probe[len("PROBE "):])
        expected_version = f'VERSION {{"revision":"{PROFILE}","profile":"esp32s3"}}'
        if (safe != FLASH.PREP.SAFEINFO or observed_version != expected_version
                or probe.get("capability") != CAPABILITY
                or probe.get("radio_initialized") is not False
                or probe.get("memory_domain") != "internal_sram_and_psram_destination"
                or probe.get("psram_initialized") is not True):
            raise RuntimeError("running firmware identity, radio-off status, or PSRAM readiness changed")

        schedule: list[dict[str, Any]] = []
        for repetition in range(repetitions):
            ordered = ordered_conditions_for_repeat(repetition)
            schedule.extend({"geometry_id": geometry_id, "memory_domain": domain,
                             "burst_bytes": burst_bytes,
                             "destination_phase_bytes": 0,
                             "source_phase_bytes": phase_bytes,
                             "tx_extension_bytes": extension,
                             "descriptor_lengths": list(GEOMETRIES[geometry_id]),
                             "tx_descriptor_length_bytes": tx_descriptor_length_for(
                                 geometry_id, domain, burst_bytes, extension),
                             "repeat": repetition + 1}
                            for geometry_id, domain, burst_bytes, phase_bytes, extension in ordered)
        for sequence, item in enumerate(schedule, start=1):
            geometry_id = item["geometry_id"]
            domain = item["memory_domain"]
            burst_bytes = item["burst_bytes"]
            phase_bytes = item["source_phase_bytes"]
            extension = item["tx_extension_bytes"]
            try:
                records = capture_case(port, domain, geometry_id, burst_bytes,
                                       phase_bytes, extension, sequence)
                analyzed = analyze_case(domain, geometry_id, burst_bytes,
                                        phase_bytes, extension, sequence, records)
            except Exception as exc:
                analyzed = {
                    "memory_domain": domain,
                    "geometry_id": geometry_id,
                    "burst_bytes": burst_bytes,
                    "destination_phase_bytes": 0,
                    "source_phase_bytes": phase_bytes,
                    "tx_extension_bytes": extension,
                    "descriptor_lengths": item["descriptor_lengths"],
                    "command_id": sequence,
                    "result": "INCONCLUSIVE",
                    "reason": f"capture exception: {type(exc).__name__}: {exc}",
                }
            runs.append({"sequence": sequence, **item, **analyzed})
            if analyzed.get("result") in {"INCONCLUSIVE", "NOT-RUN"} and any(
                    row.get("type") == "host_timeout"
                    for row in analyzed.get("raw_probe_records", [])):
                break
    finally:
        port.close()

    expected_runs = repetitions * len(CONDITIONS)
    if len(runs) == expected_runs and all(run.get("result") in {"PASS", "FAIL"} for run in runs):
        overall = "COMPLETE_ANALYZED_MATRIX"
    elif runs:
        overall = "INCONCLUSIVE"
    else:
        overall = "NOT-RUN"
    receipt = {
        "schema": "s3-gdma-eof-geometry-1052-tail-dose-sweep-capture/1",
        "host_analyzer_version": ANALYZER_VERSION,
        "host_analyzer_sha256": sha256(Path(__file__).resolve()),
        "started_utc": utc_now(),
        "board_id": board_id,
        "port": enrolled.device,
        "chip": "ESP32-S3",
        "firmware_version_reply": observed_version,
        "firmware_capability_evidence": CAPABILITY,
        "firmware_capability_evidence_source": "candidate_flash_post_write_probe",
        "firmware_probe_reply": observed_probe,
        "radio_initialized": False,
        "psram_initialized": True,
        "psram_bytes": probe.get("psram_bytes"),
        "firmware_image_sha256": image_hash,
        "build_receipt_sha256": sha256(build_receipt),
        "repetitions_per_condition": repetitions,
        "conditions": [
            {"geometry_id": geometry_id, "descriptor_lengths": list(GEOMETRIES[geometry_id]),
             "memory_domain": domain, "burst_bytes": burst_bytes,
             "tx_extension_bytes": extension,
             "tx_descriptor_length_bytes": tx_descriptor_length_for(
                 geometry_id, domain, burst_bytes, extension),
             "destination_phase_bytes": 0,
             "source_phase_bytes": phase_bytes}
            for geometry_id, domain, burst_bytes, phase_bytes, extension in CONDITIONS
        ],
        "schedule": schedule,
        "runs": runs,
        "result": overall,
        "claim_scope": (
            "Physical radio-off ESP32-S3 AHB-GDMA memory-to-memory copy with exactly 1,052 RX bytes and "
            "a deterministic patterned source tail. The first RX cut is fixed at 33 bytes and the shared "
            "second PSRAM destination at offset 64. TX extension 0..31 is swept only for shared PSRAM; "
            "SRAM, separate-PSRAM, and single-descriptor controls keep TX at 1,052 bytes. The fixed "
            "internal-SRAM source uses configured burst 32. Thirty-six conditions comprise the dose sweep "
            "and four explicit controls. "
            "Shared cases synchronize the "
            "complete fixed 1,152-byte backing allocation and capture the inter-segment gap. This finite copy does not qualify RF acquisition, "
            "continuous streaming, or arbitrary PSRAM DMA use."
        ),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), required=True)
    parser.add_argument("--identity-map", type=Path, required=True)
    parser.add_argument("--flash-receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 10:
        raise SystemExit("repetitions must be 1 through 10")
    receipt = capture(args.board_id, args.identity_map, args.flash_receipt,
                      args.output, args.repetitions)
    print(json.dumps({"board_id": receipt["board_id"], "result": receipt["result"],
                      "runs": len(receipt["runs"]), "output": str(args.output)}, sort_keys=True))
    return 0 if receipt["result"] == "COMPLETE_ANALYZED_MATRIX" else 2


if __name__ == "__main__":
    raise SystemExit(main())

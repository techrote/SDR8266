"""Version-aware capture bridge for the opt-in BANK32 gain-step image.

This module reuses the frozen BANK32 transport validation primitives while
keeping the historical BANK32-0.1.2 parser/version allowlist unchanged.
"""
from __future__ import annotations

import hashlib
import re
import secrets
import time
import zlib
from pathlib import Path
from typing import Any, Callable

from . import rawburst_capture as rawburst
from . import rawburst_longcode_bank as _bank

BANK_ROWS = _bank.BANK_ROWS
BANK_SAMPLES = _bank.BANK_SAMPLES
BANK_FIRST_US = _bank.BANK_FIRST_US
BANK_PERIOD_US = _bank.BANK_PERIOD_US
BANK_METADATA_BYTES = _bank.BANK_METADATA_BYTES
BANK_SYNC_METADATA_BYTES = _bank.BANK_SYNC_METADATA_BYTES
BANK_PAYLOAD_BYTES = _bank.BANK_PAYLOAD_BYTES
BANK_READY_LEASE_MS = _bank.BANK_READY_LEASE_MS
BANK_PREFILL = _bank.BANK_PREFILL
BANK_PREFILL_WORDS = _bank.BANK_PREFILL_WORDS
MAX_HOST_READY_TO_GO_MS = _bank.MAX_HOST_READY_TO_GO_MS
MAX_ROW_LATENESS_US = _bank.MAX_ROW_LATENESS_US
U32_MAX = _bank.U32_MAX
_NONCE = _bank._NONCE
_TruncatedBankSection = _bank._TruncatedBankSection
_read_info = _bank._read_info
_verify_off = _bank._verify_off
_write_full_line = _bank._write_full_line
_read_result_line = _bank._read_result_line
_parse_ready = _bank._parse_ready
_parse_start = _bank._parse_start
_parse_data = _bank._parse_data
_read_bank_section = _bank._read_bank_section
_write_exclusive = _bank._write_exclusive
_parse_metadata = _bank._parse_metadata
_validate_payload_markers = _bank._validate_payload_markers
_parse_end = _bank._parse_end
_recover = _bank._recover
_write_receipt = _bank._write_receipt

GAIN_VERSION = "BANK32-GAIN-0.1.0"
_GAIN_REGISTERS = {
    0: (454, 0, 6, 50462976),
    1: (454, 0, 14, 50462976),
    2: (454, 0, 22, 50462976),
}


def _verify_gain_profile(fields: dict[str, Any], gain_index: int, *, label: str) -> None:
    expected = _GAIN_REGISTERS[gain_index]
    names = ("gain_pbus_b2_a1", "gain_pbus_b3_a1", "gain_pbus_b3_a2", "gain_layout")
    raw_index = fields.get("gain_profile_index")
    index_matches = (
        raw_index == gain_index if isinstance(raw_index, int) and not isinstance(raw_index, bool)
        else isinstance(raw_index, str) and raw_index == str(gain_index)
    )
    raw_verified = fields.get("gain_profile_readback_verified")
    verified = raw_verified is True or raw_verified == "true"
    if not index_matches or not verified:
        raise RuntimeError(f"{label} did not confirm the requested gain index/readback")
    for name, value in zip(names, expected):
        raw = fields.get(name)
        try:
            actual = int(raw)
        except (TypeError, ValueError) as exc:
            raise RuntimeError(f"{label} has no numeric {name} readback") from exc
        if str(actual) != str(raw) or actual != value:
            raise RuntimeError(f"{label} {name} readback differs from gain profile {gain_index}")


def _parse_gain_init_fields(init_text: str) -> dict[str, str]:
    """Parse an INIT ACK without losing digits embedded in PBUS field names."""
    if not isinstance(init_text, str) or not init_text.startswith("INIT ok "):
        raise RuntimeError("receiver INIT response is not a successful ACK")
    pairs = re.findall(r"([a-z][a-z0-9_]*)=([^\s]+)", init_text)
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise RuntimeError("receiver INIT response contains duplicate fields")
    return fields


def _validate_info(info: dict[str, Any], *, baud: int) -> dict[str, Any]:
    if info.get("version") != GAIN_VERSION or info.get("raw32_gain_steps") is not True:
        raise RuntimeError("INFO does not identify the opt-in BANK32 gain-step image")
    gain_index = info.get("gain_profile_index")
    if not isinstance(gain_index, int) or isinstance(gain_index, bool) or gain_index not in (0, 1, 2):
        raise RuntimeError("INFO gain_profile_index is outside the frozen 0..2 range")
    verified = info.get("gain_profile_readback_verified")
    if not isinstance(verified, bool):
        raise RuntimeError("INFO gain_profile_readback_verified must be boolean")
    if verified:
        _verify_gain_profile(info, gain_index, label="INFO")
    elif gain_index != 0 or info.get("radio") != "off":
        raise RuntimeError("unverified boot-default gain profile is not safely radio-off")
    normalized = dict(info)
    normalized["version"] = "BANK32-0.1.2"
    profile = _bank._validate_info(normalized, baud=baud)
    return {**profile, "version": GAIN_VERSION}


def capture_raw32_gain_step_bank_on_serial(
        ser: Any, output_path: str | Path, *, gain_index: int, baud: int = 115200,
        timeout_s: float = 10.0, nonce: str | None = None,
        before_go: Callable[[dict[str, Any], int], None] | None = None,
        before_go_write: Callable[[dict[str, Any], int], None] | None = None,
        after_start: Callable[[dict[str, Any], int], None] | None = None,
        on_failure: Callable[[BaseException], None] | None = None,
        ) -> dict[str, Any]:
    """Acquire one fixed 32x64 bank over an already-open serial connection.

    Output files are created exclusively: ``<output>.metadata.bin``, the RAW32
    payload at ``output_path``, and ``<output>.bank.json``.  The receiver is
    explicitly initialized for channel 1 at center and must end independently
    verified radio-off.
    """
    if not isinstance(gain_index, int) or isinstance(gain_index, bool) or gain_index not in (0, 1, 2):
        raise ValueError("gain_index must be 0, 1 or 2")
    rawburst._validate_serial_baud(baud)
    if baud != 115200:
        raise ValueError("the fixed RAW32 bank protocol requires 115200 baud")
    if not isinstance(timeout_s, (int, float)) or isinstance(timeout_s, bool) or not 1 <= timeout_s <= 30:
        raise ValueError("bank timeout must be in 1..30 seconds")
    nonce = nonce or secrets.token_hex(4).upper()
    if not _NONCE.fullmatch(nonce):
        raise ValueError("bank nonce must be eight uppercase hexadecimal digits")
    output_path = Path(output_path)
    if output_path.suffix.lower() != ".raw32":
        raise ValueError("RAW32 bank output path must use the .raw32 suffix")
    metadata_path = output_path.with_suffix(".metadata.bin")
    receipt_path = output_path.with_suffix(".bank.json")
    for path in (output_path, metadata_path, receipt_path):
        if path.exists():
            raise FileExistsError(f"refusing to overwrite existing bank evidence: {path}")

    receipt: dict[str, Any] = {
        "schema": "sdr8266-raw32-bank-capture/1",
        "result": "FAIL",
        "nonce": nonce,
        "bank_profile": {
            "rows": BANK_ROWS, "samples_per_row": BANK_SAMPLES,
            "metadata_bytes": BANK_METADATA_BYTES,
            "payload_bytes": BANK_PAYLOAD_BYTES,
            "first_us": BANK_FIRST_US, "period_us": BANK_PERIOD_US,
            "time_sync": True, "longcode_profile": True,
            "max_row_lateness_us": MAX_ROW_LATENESS_US,
        },
        "radio_mode": "finite-bank-rx-open during acquisition; full radioOff required at completion",
        "host_timing_scope": "host serial command and delivery timing only; not a shared RF or sample clock",
        "device_timing_scope": "reported micros/CCOUNT values describe ESP8266 CPU scheduling and capture duration only",
        "go_attempted": False,
        "files": {
            "payload": output_path.as_posix(),
            "metadata": metadata_path.as_posix(),
            "receipt": receipt_path.as_posix(),
        },
    }
    go_attempted = False
    bank_end_seen = False
    receiver_validated = False
    saved_metadata = False
    saved_payload = False
    before_go_hook_start_ns: int | None = None
    before_go_hook_complete_ns: int | None = None
    before_go_write_hook_start_ns: int | None = None
    before_go_write_hook_complete_ns: int | None = None
    after_start_hook_start_ns: int | None = None
    after_start_hook_complete_ns: int | None = None
    ready_received_ns: int | None = None
    go_write_start_ns: int | None = None
    go_write_complete_ns: int | None = None
    start_received_ns: int | None = None
    data_header_received_ns: int | None = None
    payload_complete_ns: int | None = None
    end_received_ns: int | None = None
    try:
        info = _read_info(ser)
        bank_profile = _validate_info(info, baud=baud)
        receiver_validated = True
        receipt["initial_info"] = info
        receipt["bank_profile"].update({
            "version": bank_profile["version"],
            "period_us": bank_profile["period_us"],
            "metadata_bytes": bank_profile["metadata_bytes"],
            "time_sync": bank_profile["time_sync"],
            "longcode_profile": bank_profile["longcode_profile"],
        })
        _verify_off(info)

        init_command = f"INIT 1 0 {gain_index}\n".encode("ascii")
        _write_full_line(ser, init_command)
        init_line = rawburst._read_result_line(
            ser, time.monotonic() + 3.0, (b"INIT ", b"ERR "))
        if not init_line.startswith(b"INIT ok "):
            raise RuntimeError(f"receiver INIT failed: {init_line.decode('ascii', errors='replace')}")
        init_text = init_line.decode("ascii")
        init_fields = _parse_gain_init_fields(init_text)
        if (init_fields.get("channel") != "1" or
                init_fields.get("rx_pll_offset_units") != "0" or
                init_fields.get("pll_offset_readback") != "false"):
            raise RuntimeError("receiver INIT did not confirm channel 1, centered, no-offset-helper profile")
        _verify_gain_profile(init_fields, gain_index, label="INIT")
        receipt["init"] = init_text
        receipt["gain_profile"] = {
            "gain_profile_index": gain_index,
            "gain_profile_readback_verified": True,
            "gain_pbus_b2_a1": _GAIN_REGISTERS[gain_index][0],
            "gain_pbus_b3_a1": _GAIN_REGISTERS[gain_index][1],
            "gain_pbus_b3_a2": _GAIN_REGISTERS[gain_index][2],
            "gain_layout": _GAIN_REGISTERS[gain_index][3],
            "scope": "readback-verified uncalibrated PBUS profile index; not dB or RF power",
        }

        prepare = f"BANK PREPARE {nonce}\n".encode("ascii")
        _write_full_line(ser, prepare)
        ready_line = _read_result_line(ser, timeout_s, b"BANKREADY ")
        ready_received_ns = time.perf_counter_ns()
        ready = _parse_ready(ready_line, nonce)
        receipt["ready_wire_line"] = ready_line.decode("ascii")
        receipt["ready"] = ready

        if before_go is not None:
            before_go_hook_start_ns = time.perf_counter_ns()
            before_go(ready, before_go_hook_start_ns)
            before_go_hook_complete_ns = time.perf_counter_ns()
            receipt["external_before_go_hook_ms"] = (
                before_go_hook_complete_ns - before_go_hook_start_ns) / 1_000_000.0
        ready_age_ns = time.perf_counter_ns() - ready_received_ns
        go_command = f"BANK GO {nonce}\n".encode("ascii")
        wire_estimate_us = (len(go_command) * 10_000_000 + baud - 1) // baud
        if ready_age_ns < 0 or ready_age_ns > MAX_HOST_READY_TO_GO_MS * 1_000_000:
            raise RuntimeError("host BANK READY-to-GO bound expired; no GO was sent")
        if before_go_write is not None:
            before_go_write_hook_start_ns = time.perf_counter_ns()
            before_go_write(ready, before_go_write_hook_start_ns)
            before_go_write_hook_complete_ns = time.perf_counter_ns()
            receipt["external_before_go_write_hook_ms"] = (
                before_go_write_hook_complete_ns - before_go_write_hook_start_ns) / 1_000_000.0
        go_attempted = True
        receipt["go_attempted"] = True
        go_write_start_ns = time.perf_counter_ns()
        _write_full_line(ser, go_command)
        go_write_complete_ns = time.perf_counter_ns()
        receipt["go_wire_bytes"] = len(go_command)
        receipt["go_wire_time_estimate_us"] = wire_estimate_us
        receipt["ready_to_go_host_ms"] = ready_age_ns / 1_000_000.0
        start_line = _read_result_line(ser, timeout_s, b"BANKSTART ")
        start_received_ns = time.perf_counter_ns()
        start = _parse_start(start_line, nonce, ready,
                             period_us=bank_profile["period_us"])
        receipt["start_wire_line"] = start_line.decode("ascii")
        receipt["start"] = start
        if after_start is not None:
            after_start_hook_start_ns = time.perf_counter_ns()
            after_start(start, start_received_ns)
            after_start_hook_complete_ns = time.perf_counter_ns()
            receipt["external_after_start_hook_ms"] = (
                after_start_hook_complete_ns - after_start_hook_start_ns) / 1_000_000.0

        data_line = _read_result_line(ser, timeout_s, b"BANKDATA ")
        data_header_received_ns = time.perf_counter_ns()
        data = _parse_data(data_line, ready,
                           metadata_bytes=bank_profile["metadata_bytes"])
        receipt["data_wire_line"] = data_line.decode("ascii")
        receipt["data"] = {**data,
                            "metadata_crc32": f"{data['metadata_crc32']:08X}",
                            "payload_crc32": f"{data['payload_crc32']:08X}"}
        binary_deadline = time.monotonic() + timeout_s
        try:
            metadata = _read_bank_section(
                ser, bank_profile["metadata_bytes"], binary_deadline, "metadata")
        except _TruncatedBankSection:
            raise
        _write_exclusive(metadata_path, metadata)
        saved_metadata = True
        payload = _read_bank_section(
            ser, BANK_PAYLOAD_BYTES, binary_deadline, "payload")
        payload_complete_ns = time.perf_counter_ns()
        _write_exclusive(output_path, payload)
        saved_payload = True
        metadata_crc = zlib.crc32(metadata) & U32_MAX
        payload_crc = zlib.crc32(payload) & U32_MAX
        receipt["metadata_sha256"] = hashlib.sha256(metadata).hexdigest().upper()
        receipt["payload_sha256"] = hashlib.sha256(payload).hexdigest().upper()
        receipt["metadata_crc32_host"] = f"{metadata_crc:08X}"
        receipt["payload_crc32_host"] = f"{payload_crc:08X}"
        if (metadata_crc != data["metadata_crc32"] or
                payload_crc != data["payload_crc32"]):
            raise RuntimeError("BANKDATA metadata or payload CRC-32 mismatch")

        rows, max_lateness = _parse_metadata(
            metadata, period_us=bank_profile["period_us"],
            time_sync=bank_profile["time_sync"])
        receipt["rows"] = rows
        receipt["metadata_start_lateness_us_max"] = max_lateness
        marker_mismatches = _validate_payload_markers(payload, ready["first_seq"])
        if marker_mismatches:
            raise RuntimeError(f"RAW32 marker check failed for rows {marker_mismatches}")
        end_line = _read_result_line(ser, timeout_s, b"BANKEND ")
        end_received_ns = time.perf_counter_ns()
        bank_end_seen = True
        receipt["end_wire_line"] = end_line.decode("ascii")
        end = _parse_end(end_line, rows, max_lateness, ready,
                         time_sync=bank_profile["time_sync"])
        receipt["end"] = end
        receipt["schedule_timing"] = {
            "firmware_wait_release_max_lateness_us": end["max_lateness_us"],
            "row_metadata_start_max_lateness_us": max_lateness,
            "scope": (
                "independent CPU-local checkpoints: firmware wait release precedes "
                "guard/register setup; row metadata start is recorded just before "
                "the capture pulse. Both are bounded by 1000 us; no RF/sample clock."),
        }
        receipt["host_timing"] = {
            "bankready_line_received_monotonic_ns": ready_received_ns,
            "before_go_hook_start_monotonic_ns": before_go_hook_start_ns,
            "before_go_hook_complete_monotonic_ns": before_go_hook_complete_ns,
            "before_go_write_hook_start_monotonic_ns": before_go_write_hook_start_ns,
            "before_go_write_hook_complete_monotonic_ns": before_go_write_hook_complete_ns,
            "go_write_start_monotonic_ns": go_write_start_ns,
            "go_write_complete_monotonic_ns": go_write_complete_ns,
            "bankstart_line_received_monotonic_ns": start_received_ns,
            "after_start_hook_start_monotonic_ns": after_start_hook_start_ns,
            "after_start_hook_complete_monotonic_ns": after_start_hook_complete_ns,
            "bankdata_header_received_monotonic_ns": data_header_received_ns,
            "binary_complete_monotonic_ns": payload_complete_ns,
            "bankend_line_received_monotonic_ns": end_received_ns,
            "go_write_to_bankstart_ms": (start_received_ns - go_write_start_ns) / 1_000_000.0,
            "go_write_to_binary_complete_ms": (payload_complete_ns - go_write_start_ns) / 1_000_000.0,
            "scope": "host serial request/delivery path; includes device operation, UART, host scheduling and buffering",
        }
        receipt["integrity"] = {
            "metadata_crc32": "PASS", "payload_crc32": "PASS",
            "row_count": "PASS", "row_status": "PASS",
            "changed_count": "PASS", "prefill_marker": "PASS",
            "schedule_lateness": "PASS", "firmware_end_gates": "PASS",
        }

        final_info = _read_info(ser)
        _validate_info(final_info, baud=baud)
        _verify_off(final_info)
        _verify_gain_profile(final_info, gain_index, label="final INFO")
        receipt["final_info"] = final_info
        receipt["radio_off_verified"] = True
        receipt["result"] = "PASS"
        receipt["receipt_file"] = receipt_path.as_posix()
        _write_receipt(receipt_path, receipt)
        return receipt
    except (Exception, KeyboardInterrupt) as exc:
        if on_failure is not None:
            receipt["external_failure_hook_attempted"] = True
            try:
                on_failure(exc)
                receipt["external_failure_hook_result"] = "RETURNED"
            except Exception as hook_exc:
                receipt["external_failure_hook_result"] = "FAILED"
                receipt["external_failure_hook_error"] = (
                    f"{type(hook_exc).__name__}: {hook_exc}")
        if isinstance(exc, _TruncatedBankSection) and exc.partial:
            partial_path = (metadata_path.with_suffix(metadata_path.suffix + ".partial")
                            if exc.section == "metadata" else
                            output_path.with_suffix(output_path.suffix + ".partial"))
            try:
                _write_exclusive(partial_path, exc.partial)
                receipt["partial_section_file"] = partial_path.as_posix()
            except FileExistsError:
                receipt["partial_section_file_error"] = "refused to overwrite existing partial data"
            receipt["partial_section"] = {
                "name": exc.section,
                "received_bytes": len(exc.partial),
                "expected_bytes": exc.expected,
            }
        recovery = _recover(ser, receiver_validated=receiver_validated,
                            bank_go_attempted=go_attempted and not bank_end_seen,
                            baud=baud)
        receipt["recovery"] = recovery
        receipt["radio_off_verified"] = recovery.get("radio_off_verified") is True
        receipt["error"] = f"{type(exc).__name__}: {exc}"
        receipt["partial_evidence_saved"] = {
            "metadata": saved_metadata, "payload": saved_payload,
        }
        if bank_end_seen:
            receipt["bank_end_seen"] = True
        receipt["host_timing"] = {
            "bankready_line_received_monotonic_ns": ready_received_ns,
            "before_go_hook_start_monotonic_ns": before_go_hook_start_ns,
            "before_go_hook_complete_monotonic_ns": before_go_hook_complete_ns,
            "before_go_write_hook_start_monotonic_ns": before_go_write_hook_start_ns,
            "before_go_write_hook_complete_monotonic_ns": before_go_write_hook_complete_ns,
            "go_write_start_monotonic_ns": go_write_start_ns,
            "go_write_complete_monotonic_ns": go_write_complete_ns,
            "bankstart_line_received_monotonic_ns": start_received_ns,
            "after_start_hook_start_monotonic_ns": after_start_hook_start_ns,
            "after_start_hook_complete_monotonic_ns": after_start_hook_complete_ns,
            "bankdata_header_received_monotonic_ns": data_header_received_ns,
            "binary_complete_monotonic_ns": payload_complete_ns,
            "bankend_line_received_monotonic_ns": end_received_ns,
            "scope": "host serial ordering only; no shared RF/sample clock",
        }
        try:
            _write_receipt(receipt_path, receipt)
        except FileExistsError:
            pass
        if isinstance(exc, KeyboardInterrupt):
            raise RuntimeError("bank capture interrupted; OFF recovery was attempted") from exc
        raise

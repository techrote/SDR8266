"""Versioned .002 gate-query receipt hook for Board B.

The recorded times are host serial-API observations, not wire timestamps or an
RF/sample-clock reference. This module performs only the explicitly requested
``TX GATE?`` query and records the bytes and response used by a .002 receipt.
"""

from __future__ import annotations

import hashlib
import time
from typing import Any, Mapping

GATE_QUERY_SCHEMA = "sdr8266-iqest-source-association-002-gate-query-v1"
GATE_QUERY_COMMAND = b"TX GATE?\n"
GATE_QUERY_TEXT = "TX GATE?"


def _query_id(evidence: Mapping[str, Any]) -> str:
    binding = "|".join(str(evidence.get(key, "")) for key in (
        "receipt_context", "phase", "port_locator", "firmware_version",
        "query_started_monotonic_ns", "response_received_monotonic_ns",
        "response_bytes_sha256",
    ))
    return hashlib.sha256(binding.encode("utf-8")).hexdigest()[:32]


def _off_response(response: str, firmware_version: str) -> bool:
    expected = "TG 0 0 0 0 63" if firmware_version == "0.1.19" else "TG 0 0 0 0"
    return firmware_version in {"0.1.18", "0.1.19"} and response == expected


def validate_gate_query_evidence(evidence: Any, *, port: str,
                                 firmware_version: str,
                                 response: str | None = None,
                                 receipt_context: str | None = None,
                                 phase: str | None = None) -> dict[str, Any]:
    """Fail closed unless evidence proves the exact host API query and safe reply."""
    if not isinstance(evidence, Mapping):
        raise ValueError("Board B TX GATE? query evidence is missing")
    item = dict(evidence)
    if (item.get("schema") != GATE_QUERY_SCHEMA
            or item.get("result") != "PASS"
            or item.get("command") != GATE_QUERY_TEXT
            or item.get("command_bytes_hex") != GATE_QUERY_COMMAND.hex().upper()
            or item.get("command_bytes_written") != len(GATE_QUERY_COMMAND)
            or item.get("port_locator") != str(port).upper()
            or item.get("firmware_version") != firmware_version
            or (receipt_context is not None
                and item.get("receipt_context") != receipt_context)
            or (phase is not None and item.get("phase") != phase)
            or not isinstance(item.get("query_id"), str)
            or len(item["query_id"]) != 32
            or item.get("clock_domain") != "host perf_counter_ns around serial API calls"
            or item.get("timestamps_are_wire_times") is not False
            or item.get("gate_off_verified") is not True):
        raise ValueError("Board B TX GATE? query evidence does not bind the exact command, port, and firmware")
    started = item.get("query_started_monotonic_ns")
    received = item.get("response_received_monotonic_ns")
    if (not isinstance(started, int) or isinstance(started, bool)
            or not isinstance(received, int) or isinstance(received, bool)
            or started < 0 or received <= started):
        raise ValueError("Board B TX GATE? host query timestamps are invalid")
    line = item.get("response_line")
    raw_hex = item.get("response_bytes_hex")
    raw_sha = item.get("response_bytes_sha256")
    if (not isinstance(line, str) or not _off_response(line, firmware_version)
            or (response is not None and line != response)
            or not isinstance(raw_hex, str)
            or not isinstance(raw_sha, str)):
        raise ValueError("Board B TX GATE? evidence lacks the exact gate-off response bytes")
    try:
        raw = bytes.fromhex(raw_hex)
    except ValueError as exc:
        raise ValueError("Board B TX GATE? response byte encoding is invalid") from exc
    if (not raw or hashlib.sha256(raw).hexdigest().upper() != raw_sha
            or raw.decode("ascii", errors="replace").strip() != line):
        raise ValueError("Board B TX GATE? response bytes do not match the recorded line/hash")
    if item.get("query_id") != _query_id(item):
        raise ValueError("Board B TX GATE? query ID does not bind its session, phase, timing, and response")
    return item


def query_gate(ser: Any, *, port: str, firmware_version: str,
               receipt_context: str, phase: str,
               timeout_s: float = 2.0) -> dict[str, Any]:
    """Issue and record one bounded gate query on an already-open serial port."""
    ser.reset_input_buffer()
    start_ns = time.perf_counter_ns()
    written = ser.write(GATE_QUERY_COMMAND)
    if hasattr(ser, "flush"):
        ser.flush()
    deadline = time.perf_counter() + timeout_s
    response_bytes = b""
    line = ""
    while time.perf_counter() < deadline:
        response_bytes = ser.readline()
        if isinstance(response_bytes, str):
            response_bytes = response_bytes.encode("ascii", errors="replace")
        line = response_bytes.decode("ascii", errors="replace").strip()
        if line.startswith("TG ") or line.startswith("ERR "):
            break
    received_ns = time.perf_counter_ns()
    evidence: dict[str, Any] = {
        "schema": GATE_QUERY_SCHEMA,
        "command": GATE_QUERY_TEXT,
        "command_bytes_hex": GATE_QUERY_COMMAND.hex().upper(),
        "command_bytes_written": written,
        "port_locator": str(port).upper(),
        "firmware_version": firmware_version,
        "receipt_context": receipt_context,
        "phase": phase,
        "query_id": None,
        "response_line": line,
        "response_bytes_hex": response_bytes.hex().upper(),
        "response_bytes_sha256": hashlib.sha256(response_bytes).hexdigest().upper(),
        "query_started_monotonic_ns": start_ns,
        "response_received_monotonic_ns": received_ns,
        "clock_domain": "host perf_counter_ns around serial API calls",
        "timestamps_are_wire_times": False,
        "gate_off_verified": _off_response(line, firmware_version),
        "result": "PASS" if written == len(GATE_QUERY_COMMAND)
                  and _off_response(line, firmware_version) else "FAIL",
    }
    evidence["query_id"] = _query_id(evidence)
    if evidence["result"] != "PASS":
        raise RuntimeError(f"Board B TX gate query did not prove safe-off: {line!r}")
    return validate_gate_query_evidence(evidence, port=port,
                                        firmware_version=firmware_version,
                                        response=line,
                                        receipt_context=receipt_context,
                                        phase=phase)


def attach_gate_query_evidence(receipt: Mapping[str, Any],
                               evidence: Mapping[str, Any], *,
                               session_id: str, phase: str) -> dict[str, Any]:
    """Return a preflight/role receipt augmented with a separately issued query."""
    result = dict(receipt)
    ports = result.get("ports_by_board")
    devices = result.get("devices_by_board")
    if (not isinstance(ports, Mapping) or not isinstance(devices, Mapping)
            or not isinstance(devices.get("Board B"), Mapping)):
        raise ValueError(".002 receipt lacks Board B port/device identity")
    board = dict(devices["Board B"])
    status = board.get("firmware_status")
    version = status.get("version") if isinstance(status, Mapping) else None
    proof = validate_gate_query_evidence(
        evidence, port=str(ports.get("Board B", "")),
        firmware_version=str(version or ""),
        response=str(board.get("gate_response", "")),
        receipt_context=f"{session_id}:{phase}", phase=phase,
    )
    board["gate_query_command"] = GATE_QUERY_TEXT
    board["gate_query_evidence"] = proof
    devices_copy = dict(devices)
    devices_copy["Board B"] = board
    result["devices_by_board"] = devices_copy
    result["gate_query_session_id"] = session_id
    result["gate_query_phase"] = phase
    return result

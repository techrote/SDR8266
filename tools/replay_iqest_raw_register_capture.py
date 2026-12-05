#!/usr/bin/env python3
"""Independently replay a saved IQ_EST raw-register S26B capture."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.iqest_raw_replay import (
    capture_cycle_span_from_wire, replay_raw_register_wire,
)

_RAWREG_PROFILES = {
    "0.2.0-rawreg": "rxrawreg160",
    "0.2.1-rawreg": "rxrawreg160timing",
    "0.2.2-rawreg": "rxrawreg160accept",
}


def replay_capture(capture_path: Path, output_path: Path) -> dict[str, Any]:
    capture_path = capture_path.resolve()
    output_path = output_path.resolve()
    capture = json.loads(capture_path.read_text(encoding="utf-8"))
    if not isinstance(capture, dict) or capture.get("result") not in {"PASS", "FAIL"}:
        raise ValueError("capture receipt is missing or is not a complete PASS/FAIL capture")
    if capture.get("acquisition_integrity") != "PASS":
        raise ValueError("capture receipt does not pass acquisition integrity")
    expected_identity = capture.get("firmware_identity_expected")
    readback = capture.get("firmware_readback_provenance")
    if not isinstance(expected_identity, dict) or not isinstance(readback, dict):
        raise ValueError("capture receipt lacks pinned candidate identity and flash readback provenance")
    expected_version = expected_identity.get("version")
    expected_environment = _RAWREG_PROFILES.get(expected_version)
    if (expected_environment is None
            or expected_identity.get("cpu_mhz") != 160
            or expected_identity.get("flash_bytes") != 4 * 1024 * 1024
            or expected_identity.get("chip") != "ESP8266EX"
            or readback.get("schema") != "sdr8266-iqest-rawreg-flash-v1"
            or readback.get("result") != "PASS"
            or readback.get("readback_result") != "PASS"
            or readback.get("firmware_version") != expected_version
            or readback.get("image_sha256") != expected_identity.get("image_sha256")
            or readback.get("readback_sha256") != expected_identity.get("image_sha256")
            or readback.get("port") != capture.get("port")):
        raise ValueError("capture firmware identity is inconsistent with exact flash readback")
    flash_name = readback.get("flash_receipt_file")
    flash_digest = readback.get("flash_receipt_sha256")
    build_relative = readback.get("build_receipt_path")
    if (not isinstance(flash_name, str) or Path(flash_name).name != flash_name
            or not isinstance(flash_digest, str) or len(flash_digest) != 64
            or not isinstance(build_relative, str)):
        raise ValueError("capture receipt lacks safe paths and hashes for its flash/build evidence")
    flash_path = capture_path.parent / flash_name
    if not flash_path.is_file() or hashlib.sha256(flash_path.read_bytes()).hexdigest().upper() != flash_digest:
        raise ValueError("flash readback receipt is missing or its SHA-256 differs")
    flash_file_receipt = json.loads(flash_path.read_text(encoding="utf-8"))
    if any(flash_file_receipt.get(key) != readback.get(key) for key in (
            "schema", "result", "board", "port", "chip", "firmware_version",
            "cpu_mhz", "flash_bytes", "image_sha256", "readback_sha256",
            "readback_result", "preflight_result", "preflight_radio_off",
            "build_receipt_sha256")):
        raise ValueError("embedded flash provenance differs from the saved flash receipt")
    from pathlib import PurePosixPath

    build_path_part = PurePosixPath(build_relative)
    if build_path_part.is_absolute() or ".." in build_path_part.parts:
        raise ValueError("build receipt path escapes the repository")
    build_path = ROOT / Path(*build_path_part.parts)
    if (not build_path.is_file()
            or hashlib.sha256(build_path.read_bytes()).hexdigest().upper()
            != flash_file_receipt.get("build_receipt_sha256")):
        raise ValueError("source-bound build receipt is missing or its SHA-256 differs")
    build_file_receipt = json.loads(build_path.read_text(encoding="utf-8"))
    if (build_file_receipt.get("result") != "PASS"
            or build_file_receipt.get("environment") != expected_environment
            or build_file_receipt.get("firmware_version") != expected_version
            or build_file_receipt.get("image", {}).get("sha256")
            != expected_identity.get("image_sha256")):
        raise ValueError("saved build receipt does not identify the candidate image")
    capture_time_result = capture.get("raw_register_replay", {}).get("result")
    if capture_time_result not in {"PASS", "FAIL"}:
        raise ValueError("capture-time raw-register replay lacks a PASS/FAIL disposition")
    if capture.get("result") != capture_time_result:
        raise ValueError("capture summary disagrees with its application-transform disposition")
    if capture.get("terminal_acknowledgment_received") is not True:
        raise ValueError("capture receipt lacks the verified RX_END radio-off acknowledgment")
    if capture.get("radio_off_before_serial_transfer") is not True:
        raise ValueError("capture receipt does not establish radio-off before serial transfer")
    wire_name = capture.get("raw_wire_file")
    if not isinstance(wire_name, str) or Path(wire_name).name != wire_name:
        raise ValueError("capture receipt raw wire path is invalid")
    wire_path = capture_path.parent / wire_name
    wire = wire_path.read_bytes()
    begin_line = capture.get("rx_begin_line")
    if not isinstance(begin_line, str) or not begin_line.startswith("RX_BEGIN_RAWREG "):
        raise ValueError("capture receipt does not preserve RX_BEGIN_RAWREG")
    result = replay_raw_register_wire(
        wire, begin_line.encode("ascii"), capture.get("raw_wire_sha256")
    )
    if expected_version in {"0.2.1-rawreg", "0.2.2-rawreg"}:
        result["cycle_timing"] = capture_cycle_span_from_wire(
            wire, begin_line.encode("ascii"), capture.get("raw_wire_sha256"),
            expected_samples=64, expected_cpu_mhz=160, require_accept_timing=True,
        )
    if expected_version == "0.2.2-rawreg":
        measurements = capture.get("measurements")
        if not isinstance(measurements, dict):
            raise ValueError("v0.2.2 capture lacks host and receiver timing measurements")
        accept_line = measurements.get("rx_accept_line")
        top_level_accept_line = capture.get("rx_accept_line")
        if top_level_accept_line is not None and top_level_accept_line != accept_line:
            raise ValueError("top-level and measured RX_ACCEPT_RAWREG lines disagree")
        match = (re.fullmatch(r"RX_ACCEPT_RAWREG ccount=(\d+)", accept_line)
                 if isinstance(accept_line, str) else None)
        if match is None:
            raise ValueError("v0.2.2 capture lacks a complete RX_ACCEPT_RAWREG line")
        ack_ccount = int(match.group(1))
        if ack_ccount > 0xFFFFFFFF:
            raise ValueError("RX_ACCEPT_RAWREG CCOUNT is outside the uint32 range")
        host_timing = measurements.get("host_capture_timing")
        if (not isinstance(host_timing, dict)
                or host_timing.get("clock_domain") != (
                    "host time.perf_counter_ns; serial API and host-read observations"
                )
                or host_timing.get("timestamps_are_wire_times") is not False):
            raise ValueError("v0.2.2 capture lacks the declared host timestamp clock domain")
        write_start = host_timing.get("capture_request_write_api_start_perf_counter_ns")
        accept_complete = host_timing.get("rx_accept_line_complete_perf_counter_ns")
        stored_accept_elapsed = host_timing.get(
            "capture_request_write_start_to_accept_line_complete_ns"
        )
        if any(isinstance(value, bool) or not isinstance(value, int)
               for value in (write_start, accept_complete, stored_accept_elapsed)):
            raise ValueError("v0.2.2 capture lacks complete host acceptance timestamps")
        accept_elapsed = accept_complete - write_start
        if (accept_elapsed < 0 or accept_elapsed != stored_accept_elapsed
                or accept_elapsed > 200_000_000
                or host_timing.get("acceptance_deadline_passed") is not True):
            raise ValueError("v0.2.2 host acceptance receipt fails the frozen 200 ms gate")
        begin_complete = host_timing.get("rx_begin_line_complete_perf_counter_ns")
        stored_accept_to_begin = host_timing.get(
            "accept_line_complete_to_begin_line_complete_ns"
        )
        if any(isinstance(value, bool) or not isinstance(value, int)
               for value in (begin_complete, stored_accept_to_begin)):
            raise ValueError("v0.2.2 capture lacks the post-acquisition header receipt time")
        if (begin_complete < accept_complete
                or begin_complete - accept_complete != stored_accept_to_begin):
            raise ValueError("v0.2.2 host header timing endpoints are inconsistent")
        if (measurements.get("capture_acceptance_state") != "accepted"
                or measurements.get("rx_begin_received") is not True
                or measurements.get("rx_accept_ccount") != ack_ccount
                or result["cycle_timing"].get("command_accept_cycle_counter_u32") != ack_ccount):
            raise ValueError("RX_ACCEPT_RAWREG CCOUNT does not match the saved capture header/wire")
        result["acceptance_timing"] = {
            "host_write_start_to_ack_line_complete_ns": accept_elapsed,
            "clock_domain": host_timing["clock_domain"],
            "timestamps_are_wire_times": False,
            "command_accept_ccount": ack_ccount,
            "header_ccount_matches_ack": True,
        }
    offline_result = result["result"]
    result["result"] = (
        offline_result if offline_result == capture_time_result else "INCONCLUSIVE"
    )
    result.update({
        "capture_receipt_file": capture_path.name,
        "capture_receipt_sha256": hashlib.sha256(capture_path.read_bytes()).hexdigest(),
        "raw_wire_file": wire_path.name,
        "claim_class": "OFFLINE-REPLAY-OF-PHYSICAL-REGISTER-WORDS",
        "input_capture_receipt_result": capture["result"],
        "capture_time_transform_result": capture_time_result,
        "offline_transform_result": offline_result,
        "capture_time_offline_agreement": offline_result == capture_time_result,
    })
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="physical capture.json receipt")
    parser.add_argument("--output", type=Path, required=True,
                        help="new JSON replay receipt path")
    args = parser.parse_args()
    try:
        result = replay_capture(args.capture, args.output)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

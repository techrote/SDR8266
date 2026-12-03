#!/usr/bin/env python3
"""Estimate ESP8266 CPU CCOUNT rate with radio-off host-timed queries."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PREREGISTRATION = ROOT / "evidence" / "physical" / "rx" / "rawburst-ccount-calibration-preregistration-20261130.json"
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.ccount_calibration import analyze_clock_samples  # noqa: E402
from sdr8266.rawburst_capture import (  # noqa: E402
    _request_rawburst_info, _validate_rawburst_info,
)
from sdr8266.serialbench import _connect, validate_candidate  # noqa: E402


def _read_ccount_reply(ser: Any, deadline: float, expected_sequence: int) -> int:
    while time.monotonic() < deadline:
        line = ser.readline()
        if not line:
            continue
        if line.startswith(b"ERR "):
            raise RuntimeError(line.decode("ascii", errors="replace").strip())
        if not line.startswith(b"CCOUNT "):
            continue
        fields = line.decode("ascii").split()
        if len(fields) != 3:
            raise ValueError(f"malformed CCOUNT response: {line!r}")
        sequence = int(fields[1], 10)
        value = int(fields[2], 10)
        if sequence != expected_sequence or not 0 <= value <= 0xFFFFFFFF:
            raise ValueError(f"unexpected CCOUNT sequence/value: {line!r}")
        return value
    raise TimeoutError(f"no CCOUNT response for query {expected_sequence}")


def calibrate(port: str, board: str, *, sample_count: int = 101,
              duration_s: float = 20.0, max_rtt_ms: float = 20.0,
              minimum_fit_samples: int = 91,
              minimum_r_squared: float = 0.9999,
              maximum_split_difference_ppm: float = 500.0,
              expected_firmware_version: str = "0.1.3",
              preregistration_file: str = "",
              preregistration_sha256: str = "") -> dict[str, Any]:
    if not 3 <= sample_count <= 301:
        raise ValueError("sample_count must be in 3..301")
    if not math.isfinite(duration_s) or not 2.0 <= duration_s <= 60.0:
        raise ValueError("duration_s must be finite and in 2..60 seconds")
    if not math.isfinite(max_rtt_ms) or not 1.0 <= max_rtt_ms <= 100.0:
        raise ValueError("max_rtt_ms must be finite and in 1..100 milliseconds")
    validate_candidate(port)
    points: list[dict[str, int]] = []
    failure: dict[str, str] | None = None
    info_before: dict[str, Any] | None = None
    info_after: dict[str, Any] | None = None
    max_rtt_ns = int(max_rtt_ms * 1_000_000)

    with _connect(port, 115200, timeout=0.05) as ser:
        try:
            info_before = _request_rawburst_info(ser)
            _validate_rawburst_info(info_before)
            if info_before.get("version") != expected_firmware_version:
                raise RuntimeError(
                    f"CCOUNT calibration requires rawburst firmware {expected_firmware_version}")
            start_ns = time.perf_counter_ns()
            span_ns = int(duration_s * 1_000_000_000)
            for index in range(sample_count):
                sequence = index + 1
                scheduled_ns = start_ns + round(span_ns * index / (sample_count - 1))
                delay_ns = scheduled_ns - time.perf_counter_ns()
                if delay_ns > 0:
                    time.sleep(delay_ns / 1_000_000_000.0)
                host_send_ns = time.perf_counter_ns()
                ser.write(f"CCOUNT? {sequence}\n".encode("ascii"))
                ser.flush()
                ccount = _read_ccount_reply(
                    ser, time.monotonic() + 2.0, sequence)
                host_reply_ns = time.perf_counter_ns()
                points.append({
                    "sequence": sequence,
                    "ccount": ccount,
                    "host_send_monotonic_ns": host_send_ns,
                    "host_reply_monotonic_ns": host_reply_ns,
                })
            info_after = _request_rawburst_info(ser)
            _validate_rawburst_info(info_after)
            if (info_after.get("version") != info_before.get("version") or
                    info_after.get("radio") != "off"):
                raise RuntimeError("post-calibration firmware/radio state changed")
        except Exception as exc:
            failure = {"type": type(exc).__name__, "message": str(exc)}

    analysis = None
    if failure is None:
        try:
            analysis = analyze_clock_samples(
                points,
                max_rtt_ns=max_rtt_ns,
                minimum_fit_samples=minimum_fit_samples,
                minimum_r_squared=minimum_r_squared,
                maximum_split_difference_ppm=maximum_split_difference_ppm,
            )
        except Exception as exc:
            failure = {"type": type(exc).__name__, "message": str(exc)}
    passed = failure is None and analysis is not None and analysis["result"] == "PASS"
    return {
        "schema": "sdr8266-ccount-clock-calibration/1",
        "mission": "SDR8266-RX-001",
        "claim_class": "PHYSICAL-RADIO-OFF-CLOCK-CALIBRATION",
        "result": "PASS" if passed else "FAIL",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "device_alias": f"Board {board}",
        "port": port,
        "baud": 115200,
        "serial_format": "115200 baud, 8N1",
        "radio_enabled": False,
        "query_count_requested": sample_count,
        "duration_s_requested": duration_s,
        "max_rtt_ms": max_rtt_ms,
        "preregistration_file": preregistration_file,
        "preregistration_sha256": preregistration_sha256,
        "firmware_before": info_before,
        "firmware_after": info_after,
        "analysis": analysis,
        "samples": points,
        "failure": failure,
        "scope": "Radio-off target CCOUNT cycles/s estimated from host request/reply midpoints. This calibrates processor CCOUNT rate, not the rawburst RF acquisition clock.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", choices=("A", "B", "C"), required=True)
    parser.add_argument("--port", required=True,
                        help="explicit current serial port for the preregistered rawburst board")
    parser.add_argument("--preregistration", type=Path, default=PREREGISTRATION,
                        help="fixed physical clock-calibration protocol")
    parser.add_argument("--output", required=True, type=Path,
                        help="new JSON receipt; existing files are never overwritten")
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"refusing to overwrite existing receipt: {args.output}")
    try:
        prereg_path = args.preregistration.resolve()
        raw_plan = prereg_path.read_bytes()
        preregistration = json.loads(raw_plan)
        method = preregistration["method"]
        required_firmware = preregistration.get("specimen", {}).get("required_firmware", "")
        if (preregistration.get("schema") != "sdr8266-ccount-clock-calibration-preregistration/1" or
                preregistration.get("claim_class") != "PREREGISTERED-RADIO-OFF-CLOCK-METHOD" or
                required_firmware not in {"sdr8266-rawburst 0.1.3",
                                          "sdr8266-rawburst 0.1.4"} or
                args.board != preregistration.get("specimen", {}).get("board") or
                args.port.casefold() != preregistration.get("specimen", {}).get(
                    "port_at_registration", "").casefold()):
            raise ValueError("unexpected radio-off CCOUNT preregistration")
        try:
            preregistration_file = prereg_path.relative_to(ROOT).as_posix()
        except ValueError as exc:
            raise ValueError("preregistration must be inside the SDR8266 repository") from exc
        receipt = calibrate(
            args.port, args.board,
            sample_count=method["sample_count"],
            duration_s=method["duration_s"],
            max_rtt_ms=method["maximum_rtt_ms_in_fit"],
            minimum_fit_samples=method["minimum_samples_in_fit"],
            minimum_r_squared=preregistration["predeclared_gates"]["clock_fit"]["minimum_r_squared"],
            maximum_split_difference_ppm=preregistration["predeclared_gates"]["clock_fit"][
                "maximum_absolute_first_second_half_difference_ppm"],
            expected_firmware_version=required_firmware.split()[-1],
            preregistration_file=preregistration_file,
            preregistration_sha256=hashlib.sha256(raw_plan).hexdigest().upper(),
        )
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

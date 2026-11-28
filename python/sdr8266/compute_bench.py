"""Bounded on-target ESP8266 float/Q15 FIR cost comparison."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import serial

from . import __version__
from .serialbench import DEFAULT_BAUD, _connect, _read_info

FIRMWARE = "sdr8266-foundation"
FIRMWARE_VERSION = "0.1.3"
_INTEGER_FIELDS = (
    "cpu_mhz", "trials", "repetitions", "samples", "taps",
    "float_cycles_min", "float_cycles_median", "float_cycles_max",
    "q15_cycles_min", "q15_cycles_median", "q15_cycles_max",
    "error_rms_micro_lsb", "error_peak_micro_lsb",
    "float_scratch_bytes", "q15_scratch_bytes", "heap_free_start", "heap_free_end",
)


def parse_bench_result(line: bytes | str) -> dict[str, Any]:
    """Parse and validate one firmware DSPBENCH JSON result line."""
    if isinstance(line, bytes):
        try:
            line = line.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise ValueError("benchmark response is not UTF-8") from exc
    try:
        data = json.loads(line)
    except json.JSONDecodeError as exc:
        raise ValueError("benchmark response is not valid JSON") from exc
    if not isinstance(data, dict) or data.get("type") != "dspbench":
        raise ValueError("unexpected response type; expected dspbench")
    if data.get("firmware") != FIRMWARE or data.get("version") != FIRMWARE_VERSION:
        raise ValueError("response is not foundation diagnostic firmware 0.1.3")
    if data.get("radio") != "off":
        raise ValueError("DSP benchmark requires the firmware radio state to be off")
    for name in _INTEGER_FIELDS:
        value = data.get(name)
        if type(value) is not int or value < 0:
            raise ValueError(f"{name} must be a nonnegative integer")
    if type(data.get("numeric_match")) is not bool:
        raise ValueError("numeric_match must be a boolean")
    if data["cpu_mhz"] != 80:
        raise ValueError("DSPBENCH is qualified only at the pinned 80 MHz target clock")
    if not 3 <= data["trials"] <= 15 or data["repetitions"] != 8:
        raise ValueError("benchmark work count differs from the bounded specimen configuration")
    if data["samples"] != 256 or data["taps"] != 17:
        raise ValueError("benchmark kernel dimensions differ from the qualified specimen")
    for prefix in ("float", "q15"):
        low, mid, high = (data[f"{prefix}_cycles_{suffix}"] for suffix in ("min", "median", "max"))
        if low <= 0 or not low <= mid <= high:
            raise ValueError(f"invalid {prefix} cycle distribution")
    if data["heap_free_end"] > data["heap_free_start"] + 1024:
        raise ValueError("heap increased implausibly during the fixed-work benchmark")
    return data


def _read_bench_result(ser: serial.Serial, timeout_s: float) -> tuple[dict[str, Any], str]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        line = ser.readline()
        if not line:
            continue
        try:
            parsed = json.loads(line.decode("utf-8", errors="strict"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if isinstance(parsed, dict) and parsed.get("type") == "error":
            raise RuntimeError(f"firmware rejected DSPBENCH: {parsed}")
        if isinstance(parsed, dict) and parsed.get("type") == "dspbench":
            return parse_bench_result(line), line.decode("utf-8").strip()
    raise TimeoutError("firmware did not return a DSPBENCH result before timeout")


def run_compute_benchmark(port: str, board: str, trials: int = 7,
                          timeout_s: float = 15.0) -> dict[str, Any]:
    """Identify one enumerated CH340 device and collect a bounded DSP result."""
    if board not in {"A", "B"}:
        raise ValueError("board must be A or B")
    if not 3 <= trials <= 15:
        raise ValueError("trials must be in 3..15")
    if not 3.0 <= timeout_s <= 60.0:
        raise ValueError("timeout must be in 3..60 seconds")

    with _connect(port, DEFAULT_BAUD, timeout=0.25) as ser:
        identity = _read_info(ser, timeout_s=3.0)
        if identity.get("version") != FIRMWARE_VERSION:
            raise RuntimeError("identified foundation image is not DSPBENCH-capable version 0.1.3")
        ser.reset_input_buffer()
        ser.write(f"DSPBENCH {trials}\n".encode("ascii"))
        ser.flush()
        result, raw_response = _read_bench_result(ser, timeout_s)

    observations = result["samples"] * result["repetitions"]
    float_per_sample = result["float_cycles_median"] / observations
    q15_per_sample = result["q15_cycles_median"] / observations
    speedup = (result["float_cycles_median"] / result["q15_cycles_median"]
               if result["q15_cycles_median"] else None)
    numeric_pass = (result["numeric_match"] and
                    result["error_rms_micro_lsb"] <= 2_000_000 and
                    result["error_peak_micro_lsb"] <= 4_000_000)
    return {
        "mission": "SDR8266-FOUND-001",
        "claim_class": "PHYSICAL",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "device_alias": f"Board {board}",
        "serial_port": port,
        "result": "PASS" if numeric_pass else "FAIL",
        "firmware": {
            "name": FIRMWARE,
            "version": FIRMWARE_VERSION,
            "radio": "off",
            "identity_chip": identity.get("chip"),
            "identity_cpu_mhz": identity.get("cpu_mhz"),
            "identity_flash_bytes": identity.get("flash_bytes"),
        },
        "kernel": "17-tap scalar real low-pass FIR; deterministic Q15 input; 80 MHz target build",
        "measurement": {
            **result,
            "float_median_cycles_per_output": float_per_sample,
            "q15_median_cycles_per_output": q15_per_sample,
            "float_to_q15_speedup": speedup,
            "numeric_equivalence": "PASS" if numeric_pass else "FAIL",
            "interpretation": "Cycles include one 8-block, 256-output batch; not a general modem throughput or RF-bandwidth measurement.",
        },
        "host": {"software_version": __version__, "baud": DEFAULT_BAUD, "data_bits": 8, "stop_bits": 1},
        "firmware_response_utf8": raw_response,
        "scope": "Finite radio-disabled scalar FIR timing and scratch-size comparison on an ESP8266 target; no RF acquisition or transmission was performed.",
        "build_receipt": f"../../build/foundation-{FIRMWARE_VERSION}.json",
    }


def write_receipt(path: str | Path, receipt: dict[str, Any]) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return output

"""Run the bounded radio-off DSP specimen on explicitly named S3 ports."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

from s3_dspbench_oracle import run as host_oracle

EXPECTED_SOURCE_DIGEST = "4006f37926d8a4a3000ad41dfba33f652f7a3f73c3b62c7cc502a719a7f2c071"


def read_json_line(port, expected_type: str, timeout_s: float) -> tuple[dict, float, str]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        raw = port.readline()
        if not raw:
            continue
        text = raw.decode("utf-8", errors="replace").strip()
        if not text.startswith("S3DSP "):
            continue
        message = text[len("S3DSP "):]
        try:
            obj = json.loads(message)
        except json.JSONDecodeError:
            continue
        if obj.get("type") == expected_type:
            return obj, time.monotonic(), text
        if obj.get("type") == "error":
            raise RuntimeError(f"target rejected command: {text}")
    raise TimeoutError(f"no S3DSP {expected_type} response within {timeout_s:g}s")


def request(port, command: str, expected_type: str, timeout_s: float) -> tuple[dict, float, float, str]:
    start = time.monotonic()
    port.write((command + "\n").encode("ascii"))
    port.flush()
    obj, received, raw = read_json_line(port, expected_type, timeout_s)
    return obj, (received - start) * 1000.0, received, raw


def verify_info(info: dict) -> list[str]:
    problems = []
    for key, expected in {
        "type": "info",
        "profile": "s3-dspbench",
        "version": "0.1.0",
        "source_digest": EXPECTED_SOURCE_DIGEST,
        "init_mode": "none",
        "wifi_driver_initialized": False,
        "phy_initialized": False,
        "rf_init_called": False,
        "cpu_hz": 240_000_000,
        "flash_bytes": 4_194_304,
    }.items():
        if info.get(key) != expected:
            problems.append(f"INFO {key}={info.get(key)!r}; expected {expected!r}")
    if not info.get("source_digest"):
        problems.append("INFO has no source_digest")
    return problems


def verify_bench(bench: dict, oracle: dict) -> list[str]:
    problems = []
    for key, expected in {
        "type": "dspbench",
        "profile": "s3-dspbench",
        "trials": 7,
        "repetitions": 8,
        "samples": 256,
        "taps": 17,
        "cpu_hz": 240_000_000,
    }.items():
        if bench.get(key) != expected:
            problems.append(f"DSP {key}={bench.get(key)!r}; expected {expected!r}")
    for key in ("input_crc32", "float_output_crc32", "q15_output_crc32"):
        if bench.get(key) != oracle[key]:
            problems.append(f"DSP {key}={bench.get(key)!r}; oracle={oracle[key]!r}")
    if len(bench.get("float_cycles", [])) != 7:
        problems.append("DSP float_cycles must contain seven raw intervals")
    if len(bench.get("q15_cycles", [])) != 7:
        problems.append("DSP q15_cycles must contain seven raw intervals")
    for key in ("source_digest",):
        if bench.get(key) != bench.get("_info_source_digest"):
            problems.append("DSP and INFO source digests differ")
    for key in ("error_rms_micro_lsb", "error_peak_micro_lsb"):
        if not isinstance(bench.get(key), int) or abs(bench[key] - oracle[key]) > 4:
            problems.append(f"DSP {key}={bench.get(key)!r}; oracle={oracle[key]!r} (tolerance 4 micro-LSB)")
    return problems


def run_device(port_name: str, oracle: dict) -> dict:
    try:
        import serial
    except ImportError as exc:
        raise RuntimeError("pyserial is required; use the SDR8266 project virtual environment") from exc

    port = serial.Serial()
    port.port = port_name
    port.baudrate = 115200
    port.timeout = 0.25
    port.write_timeout = 5
    port.dtr = False
    port.rts = False
    port.open()
    try:
        info, info_ms, _, raw_info = request(port, "S3DSP INFO", "info", 8.0)
        problems = verify_info(info)
        if problems:
            return {"port": port_name, "status": "FAIL", "problems": problems,
                    "info": info, "info_response_ms": round(info_ms, 3), "raw_info": raw_info}

        bench, bench_ms, _, raw_bench = request(port, "S3DSP DSPBENCH", "dspbench", 25.0)
        bench["_info_source_digest"] = info.get("source_digest")
        problems = verify_bench(bench, oracle)
        bench.pop("_info_source_digest", None)
        return {
            "port": port_name,
            "status": "PASS" if not problems else "FAIL",
            "problems": problems,
            "info": info,
            "info_response_ms": round(info_ms, 3),
            "dspbench": bench,
            "dspbench_response_ms": round(bench_ms, 3),
            "raw_info": raw_info,
            "raw_dspbench": raw_bench,
        }
    finally:
        port.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--com16", required=True, help="explicit COM port assigned to S3 specimen 1")
    parser.add_argument("--com27", required=True, help="explicit COM port assigned to S3 specimen 2")
    parser.add_argument("--output", required=True, type=Path, help="sanitized JSON evidence receipt")
    args = parser.parse_args()

    oracle = host_oracle()
    receipt = {
        "schema": 1,
        "experiment": "radio-disabled matched scalar FIR comparison",
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "stimulus": {"samples": 256, "taps": 17, "repetitions": 8, "trials": 7,
                     "input_crc32": oracle["input_crc32"]},
        "host_oracle": oracle,
        "devices": [],
    }
    for port_name in (args.com16, args.com27):
        try:
            result = run_device(port_name, oracle)
        except Exception as exc:  # Preserve an actionable receipt for partial/failed runs.
            result = {"port": port_name, "status": "FAIL", "problems": [f"{type(exc).__name__}: {exc}"]}
        receipt["devices"].append(result)

    receipt["finished_utc"] = datetime.now(timezone.utc).isoformat()
    receipt["status"] = "PASS" if all(d.get("status") == "PASS" for d in receipt["devices"]) else "FAIL"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": receipt["status"], "output": str(args.output),
                      "devices": [{"port": d["port"], "status": d["status"],
                                   "problems": d.get("problems", [])} for d in receipt["devices"]]}, indent=2))
    return 0 if receipt["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())

\n
#!/usr/bin/env python3
"""Compare finite CAP20 DONE cadence at 80 and 160 MHz on one ESP8266."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _board_c_artifact(path: Path) -> str:
    resolved = path.resolve()
    try:
        relative = resolved.relative_to(ROOT).as_posix()
    except ValueError as exc:
        raise ValueError("comparison artifacts must be inside the SDR8266 repository") from exc
    return relative


def _measurement(scan_path: Path, clock_path: Path, expected_mhz: int,
                 expected_version: str) -> dict[str, Any]:
    scan = _read_json(scan_path)
    clock = _read_json(clock_path)
    relative = scan.get("relative_cpu_cycle_cadence", {})
    fit = relative.get("ordinary_least_squares_cycles_vs_requested_samples", {})
    clock_fit = clock.get("analysis", {}).get("overall_fit", {})
    observed_version = clock.get("firmware_before", {}).get("version")
    observed_mhz = clock.get("firmware_before", {}).get("cpu_mhz")
    cycles_per_word = fit.get("slope")
    cycles_per_second = clock_fit.get("cycles_per_second")
    if (scan.get("schema") != "sdr8266-rawburst-cadence-analysis/1" or
            scan.get("capture_integrity") != "PASS" or
            relative.get("result") != "PASS" or
            clock.get("schema") != "sdr8266-ccount-clock-calibration/1" or
            clock.get("result") != "PASS" or
            clock.get("radio_enabled") is not False or
            clock.get("analysis", {}).get("result") != "PASS" or
            observed_version != expected_version or observed_mhz != expected_mhz or
            clock.get("firmware_after", {}).get("radio") != "off" or
            clock.get("firmware_after", {}).get("version") != expected_version or
            clock.get("firmware_after", {}).get("cpu_mhz") != expected_mhz or
            not isinstance(cycles_per_word, (int, float)) or
            not isinstance(cycles_per_second, (int, float)) or
            not math.isfinite(float(cycles_per_word)) or
            not math.isfinite(float(cycles_per_second)) or
            cycles_per_word <= 0 or cycles_per_second <= 0):
        raise ValueError(f"{expected_mhz} MHz scan/calibration identity or PASS gate failed")
    return {
        "cpu_mhz_reported": expected_mhz,
        "firmware_version": expected_version,
        "capture_integrity": scan["capture_integrity"],
        "relative_cadence_result": relative["result"],
        "capture_start_to_done_cycles_per_requested_word": float(cycles_per_word),
        "ccount_cycles_per_second_estimated": float(cycles_per_second),
        "ccount_calibration_r_squared": clock_fit.get("r_squared"),
        "normalized_microseconds_per_requested_word":
            float(cycles_per_word) / float(cycles_per_second) * 1_000_000.0,
        "scan_file": _board_c_artifact(scan_path),
        "scan_sha256": _digest(scan_path),
        "clock_calibration_file": _board_c_artifact(clock_path),
        "clock_calibration_sha256": _digest(clock_path),
        "scan_preregistration_file": scan.get("preregistration_file"),
        "scan_preregistration_sha256": scan.get("preregistration_sha256"),
        "clock_preregistration_file": clock.get("preregistration_file"),
        "clock_preregistration_sha256": clock.get("preregistration_sha256"),
    }


def compare(scan_80_path: Path, clock_80_path: Path,
            scan_160_path: Path, clock_160_path: Path,
            preregistration_path: Path) -> dict[str, Any]:
    preregistration_raw = preregistration_path.read_bytes()
    preregistration = json.loads(preregistration_raw)
    board = preregistration.get("specimens", {}).get("receiver", {}).get("board")
    if (preregistration.get("schema") != "sdr8266-rawburst-cadence-preregistration/1" or
            board not in {"A", "C"} or
            preregistration.get("specimens", {}).get("receiver", {}).get("required_firmware") !=
            "sdr8266-rawburst 0.1.4" or
            preregistration.get("specimens", {}).get("receiver", {}).get(
                "cpu_mhz_reported") != 160):
        raise ValueError("160 MHz preregistration does not identify Board C rawburst 0.1.4")
    interpretation = preregistration.get("predeclared_gates", {}).get(
        "clock_scaling_interpretation", {})
    if (_board_c_artifact(scan_80_path) != interpretation.get("reference_80mhz_scan") or
            _board_c_artifact(clock_80_path) != interpretation.get("reference_80mhz_calibration") or
            not _board_c_artifact(preregistration_path)):
        raise ValueError("comparison inputs do not match the preregistered 80 MHz reference")
    scan_160_relative = _board_c_artifact(scan_160_path)
    clock_160_relative = _board_c_artifact(clock_160_path)
    scan_160 = _read_json(scan_160_path)
    clock_160 = _read_json(clock_160_path)
    clock_prereg_path = (ROOT / str(interpretation.get(
        "reference_160mhz_clock_calibration_preregistration", ""))).resolve()
    clock_prereg_raw = clock_prereg_path.read_bytes()
    clock_preregistration = json.loads(clock_prereg_raw)
    if (scan_160.get("preregistration_file") != _board_c_artifact(preregistration_path) or
            scan_160.get("preregistration_sha256") !=
            hashlib.sha256(preregistration_raw).hexdigest().upper() or
            clock_160.get("preregistration_file") !=
            interpretation.get("reference_160mhz_clock_calibration_preregistration") or
            clock_160.get("preregistration_sha256") !=
            hashlib.sha256(clock_prereg_raw).hexdigest().upper() or
            clock_preregistration.get("specimen", {}).get("required_firmware") !=
            "sdr8266-rawburst 0.1.4" or not clock_160_relative):
        raise ValueError("160 MHz artifacts are not bound to the declared scan preregistration")
    low = _measurement(scan_80_path, clock_80_path, 80, "0.1.3")
    high = _measurement(scan_160_path, clock_160_path, 160, "0.1.4")
    high["scan_file"] = scan_160_relative
    high["clock_calibration_file"] = clock_160_relative
    ratio = (high["normalized_microseconds_per_requested_word"] /
             low["normalized_microseconds_per_requested_word"])
    wall_interval = interpretation.get("wall_clock_cadence_invariant_ratio_interval")
    cycle_interval = interpretation.get("cpu_cycle_cadence_invariant_ratio_interval")
    if (not isinstance(wall_interval, list) or len(wall_interval) != 2 or
            not isinstance(cycle_interval, list) or len(cycle_interval) != 2):
        raise ValueError("comparison preregistration is missing ratio intervals")
    if float(wall_interval[0]) <= ratio <= float(wall_interval[1]):
        result = "PASS_WALL_CLOCK_CADENCE_INVARIANT"
        interpretation_text = "Normalized finite DONE cadence is stable in wall-clock time across the CPU clock change."
    elif float(cycle_interval[0]) <= ratio <= float(cycle_interval[1]):
        result = "PASS_CPU_CYCLE_CADENCE_INVARIANT"
        interpretation_text = "Finite DONE cadence is stable in CPU cycles per word and takes about half the wall time at 160 MHz."
    else:
        result = "INCONCLUSIVE"
        interpretation_text = "The normalized timing ratio matches neither predeclared explanatory interval."
    return {
        "schema": "sdr8266-rawburst-clock-scaling-comparison/1",
        "mission": "SDR8266-RX-001",
        "claim_class": "PHYSICAL-FINITE-RAWBURST-CLOCK-SCALING",
        "result": result,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "board": board,
        "preregistration_file": _board_c_artifact(preregistration_path),
        "preregistration_sha256": hashlib.sha256(preregistration_raw).hexdigest().upper(),
        "measurements": {"80_mhz": low, "160_mhz": high},
        "ratio_160_to_80_normalized_microseconds_per_requested_word": ratio,
        "predeclared_intervals": {
            "wall_clock_cadence_invariant": wall_interval,
            "cpu_cycle_cadence_invariant": cycle_interval,
        },
        "interpretation": interpretation_text,
        "scope": "This compares requested finite capture words to first-observed DONE using target CCOUNT cycles and independent radio-off CCOUNT calibration. It does not measure or infer a calibrated RF ADC/sample clock, RF bandwidth, sensitivity, or continuous capture rate.",
        "absolute_rf_sample_rate_hz": "INCONCLUSIVE",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan-80", required=True, type=Path)
    parser.add_argument("--clock-80", required=True, type=Path)
    parser.add_argument("--scan-160", required=True, type=Path)
    parser.add_argument("--clock-160", required=True, type=Path)
    parser.add_argument("--preregistration", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"refusing to overwrite existing receipt: {args.output}")
    try:
        receipt = compare(args.scan_80, args.clock_80, args.scan_160,
                          args.clock_160, args.preregistration)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] != "INCONCLUSIVE" else 2


if __name__ == "__main__":
    raise SystemExit(main())

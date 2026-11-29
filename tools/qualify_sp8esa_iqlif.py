#!/usr/bin/env python3
"""Qualify the deterministic host reconstruction of SP8ESA IQLIF arithmetic.

This command is offline. It synthesizes estimator register words and never
accesses an ESP8266, initializes a radio, or emits RF.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from research.sp8esa_iqlif_reference import (  # noqa: E402
    DEFAULT_CPU_HZ,
    make_synthetic_tone_registers,
    run_sp8esa_iqlif,
)


REFERENCE_REVISION = "a5bc0f3dcf3f2ef9fabe61e0bdf4ad8158166b3e"


def _dominant_complex_frequency(i: np.ndarray, q: np.ndarray, rate_hz: float) -> float:
    complex_samples = i.astype(np.float64) + 1j * q.astype(np.float64)
    complex_samples = complex_samples[len(complex_samples) // 8 :]
    complex_samples -= np.mean(complex_samples)
    windowed = complex_samples * np.hanning(len(complex_samples))
    spectrum = np.fft.fft(windowed)
    frequencies = np.fft.fftfreq(len(windowed), d=1.0 / rate_hz)
    return float(frequencies[int(np.argmax(np.abs(spectrum)))])


def _tone_case(residual_hz: float) -> dict[str, Any]:
    sums_i, sums_q, cycles, fixture = make_synthetic_tone_registers(
        residual_hz=residual_hz,
        duration_s=0.12,
        counter_start=0xFFFF_FF00,
    )
    result = run_sp8esa_iqlif(sums_i, sums_q, cycles)
    measured_hz = _dominant_complex_frequency(
        result.i, result.q, result.sample_rate_hz
    )
    return {
        "expected_residual_hz": residual_hz,
        "measured_peak_hz": measured_hz,
        "absolute_error_hz": abs(measured_hz - residual_hz),
        "sample_rate_hz": result.sample_rate_hz,
        "output_samples": int(result.i.size),
        "normalization_shift": result.normalization_shift,
        "cycle_counter_wrap_crossed": int(cycles[-1]) < int(cycles[0]),
        "fixture": fixture,
    }


def qualify() -> dict[str, Any]:
    tone_cases = [_tone_case(-4_000.0), _tone_case(4_000.0)]
    sums_i, sums_q, cycles, dc_fixture = make_synthetic_tone_registers(
        residual_hz=0.0,
        duration_s=0.2,
        amplitude_units=0.0,
        dc_i_units=160.0,
        dc_q_units=-96.0,
    )
    dc_result = run_sp8esa_iqlif(sums_i, sums_q, cycles)
    dc_tail = (
        dc_result.i[dc_result.i.size // 10 :].astype(np.float64)
        + 1j * dc_result.q[dc_result.q.size // 10 :].astype(np.float64)
    )
    dc_rms = float(np.sqrt(np.mean(np.abs(dc_tail) ** 2)))
    all_tones_close = all(case["absolute_error_hz"] <= 50.0 for case in tone_cases)
    passed = all_tones_close and dc_rms < 3.0 and all(
        case["cycle_counter_wrap_crossed"] for case in tone_cases
    )
    return {
        "schema": "sdr8266.sp8esa-iqlif-host-reference.v1",
        "status": "PASS" if passed else "FAIL",
        "claim_class": "DERIVED/SIMULATED",
        "hardware_accessed": False,
        "radio_emission": False,
        "reference": {
            "repository": "https://github.com/SP8ESA/ESP8266_2.4GHz_SSB_TRX",
            "revision": REFERENCE_REVISION,
            "source_file": "CW_CARRIER_TEST/CW_CARRIER_TEST.ino",
            "loop_lines": "961-1038 at the pinned revision",
        },
        "model": {
            "estimator_window_conversions": 32,
            "cpu_hz": DEFAULT_CPU_HZ,
            "nco_hz": 100_000.0,
            "decimation": 15,
            "normalization_shift": 13,
            "input_rate_hz_requested": 550_000.0,
            "arithmetic": [
                "signed IQ_SUM_I/Q register interpretation followed by arithmetic shift 8",
                "Q8 first-order DC tracker",
                "cycle-counter phase lookup-table NCO",
                "two-stage modulo-u32 CIC with decimation",
                "upstream output normalization and int16 saturation",
            ],
            "known_approximation": (
                "The generated 1024-entry sine table uses host double-precision libm and can differ "
                "from target sinf/lroundf by one count; packet timestamps are acquisition-loop "
                "anchors and omit the target's UART emission latency."
            ),
        },
        "checks": {
            "positive_and_negative_4khz_residual_peak_error_at_most_50hz": all_tones_close,
            "both_cases_cross_cycle_counter_wrap": all(
                case["cycle_counter_wrap_crossed"] for case in tone_cases
            ),
            "dc_only_tail_rms_below_3_output_counts": dc_rms < 3.0,
        },
        "tone_cases": tone_cases,
        "dc_only_case": {
            "tail_rms_output_counts": dc_rms,
            "output_samples": int(dc_result.i.size),
            "fixture": dc_fixture,
        },
        "limitations": [
            "This qualifies only a synthetic arithmetic reconstruction, not the ROM estimator or physical receiver.",
            "It does not model ESP8266 analog RF, estimator noise/quantization, AGC, estimator cadence variation, UART behavior, or thermal behavior.",
            "It does not establish RF sensitivity, bandwidth, calibrated frequency accuracy, or reception of a physical signal.",
            "The reported input cadence is generated by a deterministic host fixture and is not a Board A/B measurement.",
        ],
    }


def _write_json(path: Path, receipt: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(receipt, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "evidence/offline/sp8esa-iqlif-reference-20261129.json",
        help="receipt path (default: checked-in deterministic evidence location)",
    )
    args = parser.parse_args()
    receipt = qualify()
    output = args.output if args.output.is_absolute() else ROOT / args.output
    _write_json(output, receipt)
    print(json.dumps({"status": receipt["status"], "receipt": str(output)}, sort_keys=True))
    return 0 if receipt["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

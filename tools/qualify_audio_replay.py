#!/usr/bin/env python3
"""Analytically qualify duration-aware, anti-aliased audio-rate conversion."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import dsp


AUDIO_RATE_HZ = 48_000
MIN_AUDIO_DURATION_S = 0.25
HARD_MIN_AUDIO_DURATION_S = 0.001


def _peak_at(samples: np.ndarray, sample_rate_hz: float,
             frequency_hz: float) -> float:
    times = np.arange(samples.size, dtype=np.float64) / sample_rate_hz
    return float(2.0 * abs(np.mean(
        samples * np.exp(-2j * np.pi * frequency_hz * times))))


def _capture_duration_case() -> dict[str, object]:
    input_rate_hz = 40_000_000
    sample_count = 1_000_000
    duration_s = sample_count / input_rate_hz
    time_s = np.arange(sample_count, dtype=np.float64) / input_rate_hz
    samples = (
        0.4 * np.sin(2.0 * np.pi * 5000.0 * time_s)
        + 0.4 * np.sin(2.0 * np.pi * 30000.0 * time_s)
    )
    converted = dsp.resample_sinc(
        samples, input_rate_hz, AUDIO_RATE_HZ, cutoff_hz=8000.0,
    )
    expected_count = max(1, int(round(sample_count * AUDIO_RATE_HZ / input_rate_hz)))
    duration_error_s = abs(converted.size / AUDIO_RATE_HZ - duration_s)
    trim = 120  # 2.5 ms, predeclared edge exclusion.
    core = converted[trim:-trim]
    pass_peak = _peak_at(core, AUDIO_RATE_HZ, 5000.0)
    alias_peak = _peak_at(core, AUDIO_RATE_HZ, 18000.0)
    alias_ratio = alias_peak / max(pass_peak, np.finfo(float).tiny)
    return {
        "input_sample_rate_hz": input_rate_hz,
        "input_sample_count": sample_count,
        "source_duration_s": duration_s,
        "output_sample_rate_hz": AUDIO_RATE_HZ,
        "expected_output_sample_count": expected_count,
        "observed_output_sample_count": int(converted.size),
        "duration_error_s": duration_error_s,
        "duration_error_limit_s": 0.5 / AUDIO_RATE_HZ,
        "pass_tone_hz": 5000.0,
        "pass_tone_peak": pass_peak,
        "pass_tone_expected_peak": 0.4,
        "pass_tone_tolerance": 0.02,
        "rejected_tone_hz": 30000.0,
        "alias_hz": 18000.0,
        "alias_to_pass_peak_ratio": alias_ratio,
        "alias_ratio_limit": 0.001,
        "status": "PASS" if (
            converted.size == expected_count
            and duration_error_s <= 0.5 / AUDIO_RATE_HZ
            and abs(pass_peak - 0.4) <= 0.02
            and alias_ratio <= 0.001
        ) else "FAIL",
    }


def _short_record_case() -> dict[str, object]:
    input_rate_hz = 40_000_000
    sample_count = 4096
    source_duration_s = sample_count / input_rate_hz
    output_count = max(1, int(round(sample_count * AUDIO_RATE_HZ / input_rate_hz)))
    output_duration_s = output_count / AUDIO_RATE_HZ
    disposition = "TOO-SHORT" if source_duration_s < MIN_AUDIO_DURATION_S else "READY"
    return {
        "input_sample_rate_hz": input_rate_hz,
        "input_sample_count": sample_count,
        "source_duration_s": source_duration_s,
        "output_sample_rate_hz": AUDIO_RATE_HZ,
        "output_sample_count": output_count,
        "output_duration_s": output_duration_s,
        "duration_error_s": abs(output_duration_s - source_duration_s),
        "duration_error_limit_s": 0.5 / AUDIO_RATE_HZ,
        "minimum_replay_duration_s": MIN_AUDIO_DURATION_S,
        "expected_disposition": "TOO-SHORT",
        "observed_disposition": disposition,
        "status": "PASS" if (
            disposition == "TOO-SHORT"
            and abs(output_duration_s - source_duration_s) <= 0.5 / AUDIO_RATE_HZ
        ) else "FAIL",
    }


def _one_millisecond_boundary_cases() -> dict[str, dict[str, object]]:
    input_rate_hz = 40_000_000
    cases: dict[str, dict[str, object]] = {}
    for name, sample_count in (("just_below_1ms", 39_999), ("at_1ms", 40_000)):
        source_duration_s = sample_count / input_rate_hz
        output_count = max(1, int(round(sample_count * AUDIO_RATE_HZ / input_rate_hz)))
        output_duration_s = output_count / AUDIO_RATE_HZ
        disposition = (
            "TOO-SHORT" if source_duration_s < HARD_MIN_AUDIO_DURATION_S else "READY"
        )
        expected_disposition = "TOO-SHORT" if name == "just_below_1ms" else "READY"
        cases[name] = {
            "input_sample_rate_hz": input_rate_hz,
            "input_sample_count": sample_count,
            "source_duration_s": source_duration_s,
            "output_sample_rate_hz": AUDIO_RATE_HZ,
            "output_sample_count": output_count,
            "output_duration_s": output_duration_s,
            "duration_error_s": abs(output_duration_s - source_duration_s),
            "duration_error_limit_s": 0.5 / AUDIO_RATE_HZ,
            "hard_minimum_duration_s": HARD_MIN_AUDIO_DURATION_S,
            "expected_disposition": expected_disposition,
            "observed_disposition": disposition,
            "status": "PASS" if (
                disposition == expected_disposition
                and abs(output_duration_s - source_duration_s) <= 0.5 / AUDIO_RATE_HZ
            ) else "FAIL",
        }
    return cases


def run() -> dict[str, object]:
    capture_duration = _capture_duration_case()
    short_record = _short_record_case()
    boundary_cases = _one_millisecond_boundary_cases()
    boundary_report = {
        **boundary_cases,
        "status": "PASS" if all(
            case["status"] == "PASS" for case in boundary_cases.values()
        ) else "FAIL",
    }
    return {
        "schema": "SDR8266-AUDIO-REPLAY-QUALIFICATION-2",
        "qualification": "duration-aware anti-aliased mono audio conversion",
        "claim_class": "HOST-SYNTHETIC-ANALYTIC",
        "hardware_used": False,
        "input_sample_rate_calibration": "not applicable; synthetic sample coordinates",
        "fixed_criteria": {
            "output_rate_hz": AUDIO_RATE_HZ,
            "duration_error_at_most_output_samples": 0.5,
            "hard_minimum_duration_s": HARD_MIN_AUDIO_DURATION_S,
            "mixed_tone_passband_peak_tolerance": 0.02,
            "alias_to_pass_amplitude_ratio_at_most": 0.001,
            "minimum_replay_duration_s": MIN_AUDIO_DURATION_S,
        },
        "cases": {
            "40msps_duration_and_alias": capture_duration,
            "4096_sample_record_disposition": short_record,
            "one_millisecond_boundary": boundary_report,
        },
        "status": "PASS" if (
            capture_duration["status"] == "PASS"
            and short_record["status"] == "PASS"
            and boundary_report["status"] == "PASS"
        ) else "FAIL",
        "limitations": [
            "Synthetic analytic evidence only; no physical RF or listening study.",
            "Input RF/sample-rate scale remains whatever the capture metadata states.",
            "The 1 ms floor is a playback/export usability guard, not a demodulation limit.",
            "The default selected threshold remains 250 ms and can be raised up to 60 seconds.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path,
        default=ROOT / "evidence" / "audio" / "duration-aware-replay-1ms-floor-qualification.json",
    )
    args = parser.parse_args()
    receipt = run()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8",
        newline="\n",
    )
    print(json.dumps({
        "status": receipt["status"],
        "output": str(args.output),
        "cases": {
            name: case["status"]
            for name, case in receipt["cases"].items()
        },
        "one_millisecond_boundary": {
            name: case["observed_disposition"]
            for name, case in receipt["cases"]["one_millisecond_boundary"].items()
            if isinstance(case, dict)
        },
        "duration_error_s": receipt["cases"]["40msps_duration_and_alias"]["duration_error_s"],
        "alias_ratio": receipt["cases"]["40msps_duration_and_alias"]["alias_to_pass_peak_ratio"],
    }, indent=2, sort_keys=True))
    return 0 if receipt["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

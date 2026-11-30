#!/usr/bin/env python3
"""Qualify the rawburst single-tone fit on deterministic synthetic controls."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_tonefit import fit_complex_tone


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def qualify() -> dict[str, Any]:
    count = 2048
    index = np.arange(count, dtype=np.float64)
    frequency = 0.071234
    rng = np.random.default_rng(8266)
    noise = (rng.normal(size=count) + 1j * rng.normal(size=count)) * (0.01 / np.sqrt(2.0))
    noisy_tone = 0.31 - 0.2j + 0.12 * np.exp(1j * (2 * np.pi * frequency * index + 0.9)) + noise
    noisy_report = fit_complex_tone(noisy_tone, 40_000_000.0)
    noisy_selected = noisy_report["single_tone_model"]
    noisy_fit = noisy_report["fit"]
    noisy_qualified = (
        abs(noisy_selected["frequency_cycles_per_sample"] - frequency) < 2e-5
        and noisy_fit["explained_fraction_of_centered_power"] > 0.98
    )

    dominant = 128 / count
    secondary = -333 / count
    two_tone = (0.15 + 0.2j
                + 0.7 * np.exp(2j * np.pi * dominant * index)
                + 0.35j * np.exp(2j * np.pi * secondary * index))
    two_report = fit_complex_tone(two_tone, 40_000_000.0)
    two_selected = two_report["single_tone_model"]
    two_fit = two_report["fit"]
    two_qualified = (
        abs(two_selected["frequency_cycles_per_sample"] - dominant) < 2e-7
        and abs(two_fit["explained_fraction_of_centered_power"] - 0.8) < 2e-7
    )

    noise_rng = np.random.default_rng(4302)
    noise_only = noise_rng.normal(size=count) + 1j * noise_rng.normal(size=count)
    noise_report = fit_complex_tone(noise_only, 40_000_000.0)
    noise_fraction = noise_report["fit"]["explained_fraction_of_centered_power"]
    noise_qualified = 0.0 <= noise_fraction < 0.03

    cases = [
        {
            "case": "complex-tone-plus-dc-and-awgn",
            "truth": {"frequency_cycles_per_sample": frequency,
                      "tone_amplitude": 0.12, "complex_noise_rms": 0.01,
                      "seed": 8266},
            "fit": noisy_report,
            "qualified": bool(noisy_qualified),
        },
        {
            "case": "two-orthogonal-tones-select-strongest",
            "truth": {"dominant_frequency_cycles_per_sample": dominant,
                      "dominant_amplitude": 0.7,
                      "secondary_frequency_cycles_per_sample": secondary,
                      "secondary_amplitude": 0.35},
            "fit": two_report,
            "qualified": bool(two_qualified),
            "expected_explained_centered_power_fraction": 0.8,
        },
        {
            "case": "single-seed-complex-noise-control",
            "truth": {"kind": "independent complex Gaussian noise", "seed": 4302},
            "fit": noise_report,
            "qualified": bool(noise_qualified),
            "interpretation": (
                "One seeded noise record exercises numerical bounds only; it is not a significance "
                "threshold or a false-positive-rate measurement."
            ),
        },
    ]
    return {
        "schema": "sdr8266-rawburst-tonefit-synthetic-qualification/1",
        "claim_class": "SIMULATED",
        "result": "PASS" if all(case["qualified"] for case in cases) else "FAIL",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hardware_accessed": False,
        "cases": cases,
        "code_sha256": {
            "analysis_module": _sha256(ROOT / "python/sdr8266/rawburst_tonefit.py"),
            "capture_cli": _sha256(ROOT / "tools/analyze_rawburst_tonefit.py"),
            "qualification_tool": _sha256(Path(__file__)),
        },
        "scope": (
            "Synthetic DSP checks of the fitted DC-plus-one-complex-tone model, including AWGN, "
            "a stronger/secondary tone mixture, and one noise-only record. A fitted component is "
            "descriptive; this qualification does not establish physical performance, source "
            "association, calibrated RF frequency or sample rate, amplitude or power."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=Path("evidence/offline/rawburst-single-tone-fit-20261130.json"),
                        help="new qualification receipt; existing files are never overwritten")
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        parser.error(f"refusing to overwrite existing receipt: {output}")
    report = qualify()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8", newline="\n")
    print(f"{output}: {report['result']}; {sum(row['qualified'] for row in report['cases'])}/"
          f"{len(report['cases'])} synthetic cases; no hardware")
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

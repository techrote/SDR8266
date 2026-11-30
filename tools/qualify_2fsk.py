#!/usr/bin/env python3
"""Run deterministic offline 2-FSK positive, wrong-frame and noise controls."""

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

from sdr8266.fsk import (  # noqa: E402
    DEFAULT_DEVIATION_HZ,
    FSK_FRAME,
    SYMBOL_RATE_BPS,
    decode_2fsk,
    frame_bits,
    make_frame,
    modulate_2fsk,
)


def _with_tone_guards(frame: bytes, *, sample_rate: float, cfo: float,
                      phase: float, noise_rms: float, seed: int,
                      prefix_samples: int = 137) -> np.ndarray:
    signal = modulate_2fsk(
        frame_bits(frame), sample_rate, SYMBOL_RATE_BPS, DEFAULT_DEVIATION_HZ,
        carrier_offset_hz=cfo, phase_rad=phase, noise_rms=noise_rms, seed=seed,
    )
    guard_count = max(prefix_samples, 180)
    t = np.arange(guard_count, dtype=np.float64) / sample_rate
    guard = np.exp(1j * (phase + 2.0 * np.pi * cfo * t))
    rng = np.random.default_rng(seed + 1000)
    guard_noise = (rng.normal(0.0, noise_rms / np.sqrt(2.0), guard_count)
                   + 1j * rng.normal(0.0, noise_rms / np.sqrt(2.0), guard_count))
    return np.concatenate((guard + guard_noise, signal, guard[::-1] + guard_noise))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _qualify() -> dict[str, Any]:
    sample_rate = 1116.0
    cases: list[dict[str, Any]] = []

    for name, cfo, phase, noise, seed in (
        ("positive-cfo-low-snr", 71.0, 2.6, 0.12, 8266),
        ("negative-cfo-low-snr", -93.0, -1.8, 0.12, 1802),
    ):
        iq = _with_tone_guards(
            FSK_FRAME, sample_rate=sample_rate, cfo=cfo, phase=phase,
            noise_rms=noise, seed=seed,
        )
        report = decode_2fsk(iq, sample_rate)
        selected = report.get("selected_candidate") or {}
        cases.append({
            "case": name,
            "truth": {"carrier_offset_hz": cfo, "deviation_hz": DEFAULT_DEVIATION_HZ,
                      "phase_rad": phase, "awgn_rms": noise, "seed": seed},
            "decoder": report,
            "expected": "PASS",
            "qualified": (
                report["result"] == "PASS"
                and selected.get("crc_valid") is True
                and selected.get("expected_frame_match") is True
                and abs(selected.get("estimated_carrier_offset_hz_record_relative", 1e9) - cfo) < 8.0
                and abs(selected.get("estimated_deviation_hz_record_relative", 1e9)
                        - DEFAULT_DEVIATION_HZ) < 8.0
            ),
        })

    other_frame = make_frame(sequence=2, payload=0x3C)
    wrong_iq = _with_tone_guards(
        other_frame, sample_rate=sample_rate, cfo=44.0, phase=0.4,
        noise_rms=0.08, seed=2907,
    )
    wrong = decode_2fsk(wrong_iq, sample_rate)
    cases.append({
        "case": "crc-valid-wrong-expected-frame",
        "truth": {"frame_hex": other_frame.hex(), "carrier_offset_hz": 44.0,
                  "awgn_rms": 0.08, "seed": 2907},
        "decoder": wrong,
        "expected": "INCONCLUSIVE",
        "qualified": (wrong["result"] == "INCONCLUSIVE" and wrong["crc_valid"]
                      and not wrong["expected_frame_match"]),
    })

    rng = np.random.default_rng(4302)
    noise = (rng.normal(size=4096) + 1j * rng.normal(size=4096)).astype(np.complex64)
    noise_report = decode_2fsk(noise, sample_rate)
    cases.append({
        "case": "noise-only-negative-control",
        "truth": {"kind": "independent-complex-gaussian", "seed": 4302},
        "decoder": noise_report,
        "expected": "no PASS; no CRC-valid frame",
        "qualified": noise_report["result"] != "PASS" and not noise_report["crc_valid"],
        "interpretation": (
            "A plausible preamble/sync candidate without a valid CRC is reported INCONCLUSIVE. "
            "One deterministic noise record is not a false-alarm-rate measurement."
        ),
    })

    return {
        "schema": "sdr8266-2fsk-synthetic-qualification-v1",
        "claim_class": "SIMULATED",
        "result": "PASS" if all(case["qualified"] for case in cases) else "FAIL",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hardware_accessed": False,
        "sample_rate_hz_assumption": sample_rate,
        "sample_rate_is_physical_measurement": False,
        "symbol_rate_bps": SYMBOL_RATE_BPS,
        "deviation_hz": DEFAULT_DEVIATION_HZ,
        "expected_frame_hex": FSK_FRAME.hex(),
        "cases": cases,
        "code_sha256": {
            "decoder": _sha256(ROOT / "python/sdr8266/fsk.py"),
            "qualification_tool": _sha256(Path(__file__)),
            "replay_cli": _sha256(ROOT / "tools/replay_2fsk.py"),
        },
        "scope": (
            "Deterministic synthetic continuous-phase 2-FSK with AWGN, phase rotation, "
            "record-relative carrier offsets and fractional samples per symbol. Qualification "
            "does not establish performance on ESP8266 captures, an RF sample clock, RF frequency, "
            "power, sensitivity, spectrum, EIRP or compliance."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=Path("evidence/offline/2fsk-synthetic-20261130.json"),
                        help="new JSON qualification receipt; existing files are never overwritten")
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        parser.error(f"refusing to overwrite existing qualification receipt: {output}")
    report = _qualify()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8", newline="\n")
    print(f"{output}: {report['result']}; {sum(bool(row['qualified']) for row in report['cases'])}/"
          f"{len(report['cases'])} cases; SIMULATED, no hardware access")
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Fit a descriptive single complex tone to one hash-validated CAP20 capture."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_replay import read_cap20
from sdr8266.rawburst_tonefit import fit_complex_tone


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def analyze(input_path: Path, *, oversample: int = 16,
            minimum_frequency_cycles_per_sample: float | None = None) -> dict[str, object]:
    if input_path.suffix.lower() != ".cap20":
        raise ValueError("input must be a validated .cap20 capture")
    iq, metadata = read_cap20(input_path)
    report = fit_complex_tone(
        iq,
        float(metadata["sample_rate_hz"]),
        oversample=oversample,
        minimum_frequency_cycles_per_sample=minimum_frequency_cycles_per_sample,
    )
    receipt_path = Path(f"{input_path}.capture.json")
    return {
        "schema": "sdr8266-rawburst-single-tone-fit/1",
        "claim_class": "DESCRIPTIVE-FINITE-RAWBURST-DSP",
        "result": "DESCRIPTIVE",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hardware_accessed": False,
        "input": {
            "payload_file": input_path.name,
            "payload_sha256": metadata["source_payload_sha256"],
            "capture_receipt_file": receipt_path.name,
            "capture_receipt_sha256": _sha256(receipt_path),
            "sample_count": metadata["sample_count"],
            "sample_rate_hz_user_supplied": metadata["sample_rate_hz_user_supplied"],
            "sample_rate_is_physical_measurement": False,
            "complex_convention": metadata["complex_convention"],
            "normalization": metadata["normalization"],
        },
        "analysis": report,
        "scope": (
            "Offline least-squares description of a single complex sinusoid plus fitted DC in a "
            "finite CAP20 record. It neither identifies the source nor measures RF frequency, "
            "sample clock, received power, sensitivity or compliance."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True,
                        help="CAP20 payload with a passing adjacent capture receipt")
    parser.add_argument("--output", type=Path, required=True,
                        help="new JSON analysis receipt; existing outputs are never overwritten")
    parser.add_argument("--oversample", type=int, default=16,
                        help="coarse FFT frequency-grid factor (2..64; default 16)")
    parser.add_argument("--minimum-frequency-cycles-per-sample", type=float,
                        help="search bound; default is one cycle across the finite capture")
    args = parser.parse_args()
    input_path = args.input if args.input.is_absolute() else ROOT / args.input
    output_path = args.output if args.output.is_absolute() else ROOT / args.output
    if output_path.exists():
        parser.error(f"refusing to overwrite existing analysis receipt: {output_path}")
    try:
        report = analyze(
            input_path,
            oversample=args.oversample,
            minimum_frequency_cycles_per_sample=args.minimum_frequency_cycles_per_sample,
        )
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"rawburst tone fit failed: {exc}", file=sys.stderr)
        return 2
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    tone = report["analysis"]["single_tone_model"]
    fit = report["analysis"]["fit"]
    print(f"{output_path}: DESCRIPTIVE; peak {tone['frequency_cycles_per_sample']:.9g} cycles/sample; "
          f"{100.0 * fit['explained_fraction_of_centered_power']:.2f}% of centered code power; "
          "rate uncalibrated, source unassigned")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

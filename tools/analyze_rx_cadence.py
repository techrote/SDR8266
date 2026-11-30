#!/usr/bin/env python3
"""Analyze cycle-counter cadence in an archived ESP8266 IQ_EST wire capture."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rxcadence import analyze_iq_est_wire_file  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wire", type=Path, help="S26B raw wire capture from the ESP8266 RX specimen")
    parser.add_argument("--cpu-mhz", required=True, type=float,
                        help="reported CPU clock used to convert CCOUNT intervals into rates")
    parser.add_argument("--expected-samples", type=int,
                        help="optional expected IQ_EST record count")
    parser.add_argument("--threshold", type=float, default=0.10,
                        help="relative interval-deviation threshold around the median (default: 0.10)")
    parser.add_argument("--output", type=Path,
                        help="optional JSON receipt path; JSON is also printed to stdout")
    args = parser.parse_args()
    if not args.wire.is_file():
        parser.error(f"wire capture does not exist: {args.wire}")
    try:
        result = analyze_iq_est_wire_file(
            args.wire,
            args.cpu_mhz,
            expected_samples=args.expected_samples,
            relative_deviation_threshold=args.threshold,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    encoded = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output is not None:
        args.output.write_text(encoded, encoding="utf-8")
    sys.stdout.write(encoded)
    return 0 if result["capture_integrity"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

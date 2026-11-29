#!/usr/bin/env python3
"""Analyze a preregistered raw-burst TX-offset scan with a fixed RX LO shift."""

from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266.rawburst_offset import analyze_receiver_lo_offset_scan


def _bounded_int(minimum: int, maximum: int):
    def parse(value: str) -> int:
        try:
            number = int(value, 10)
        except ValueError as exc:
            raise argparse.ArgumentTypeError("expected an integer") from exc
        if not minimum <= number <= maximum:
            raise argparse.ArgumentTypeError(f"must be in {minimum}..{maximum}")
        return number
    return parse


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    capture_input = parser.add_mutually_exclusive_group(required=True)
    capture_input.add_argument("--capture-receipt", type=Path, action="append",
                               help="physical CAP20 receipt; repeat for every capture")
    capture_input.add_argument("--capture-dir", type=Path,
                               help="directory containing CAP20 capture sidecars")
    parser.add_argument("--sample-rate-hz", type=float, required=True,
                        help="explicit replay assumption; not a calibrated clock")
    parser.add_argument("--receiver-pll-offset-units", type=_bounded_int(-12, 12), required=True,
                        help="one fixed, explicitly requested RX offset for the complete scan")
    parser.add_argument("--source-pll-offset-units", type=_bounded_int(-12, 12),
                        action="append", required=True,
                        help="expected source setting; repeat in preregistered order")
    parser.add_argument("--minimum-repeats", type=int, default=2)
    parser.add_argument("--minimum-absolute-relative-offset-units", type=int, default=6)
    parser.add_argument("--output", type=Path, required=True,
                        help="new JSON analysis receipt; existing files are not overwritten")
    args = parser.parse_args()
    if not math.isfinite(args.sample_rate_hz) or args.sample_rate_hz <= 0:
        parser.error("--sample-rate-hz must be finite and positive")
    receipt_paths = (sorted(args.capture_dir.glob("*.cap20.capture.json"))
                     if args.capture_dir else args.capture_receipt)
    if not receipt_paths:
        parser.error("--capture-dir contains no *.cap20.capture.json files")
    if args.output.exists():
        parser.error(f"refusing to overwrite existing receipt: {args.output}")
    try:
        receipt = analyze_receiver_lo_offset_scan(
            receipt_paths,
            args.sample_rate_hz,
            expected_receiver_offset_units=args.receiver_pll_offset_units,
            expected_source_offsets_units=args.source_pll_offset_units,
            minimum_repeats=args.minimum_repeats,
            minimum_absolute_relative_offset_units=args.minimum_absolute_relative_offset_units,
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    receipt["created_utc"] = datetime.now(timezone.utc).isoformat()
    output_path = args.output.resolve()
    try:
        receipt["receipt_file"] = output_path.relative_to(Path(__file__).resolve().parents[1]).as_posix()
    except ValueError:
        receipt["receipt_file"] = output_path.as_posix()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

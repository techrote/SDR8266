#!/usr/bin/env python3
"""Compare raw-I/Q phase slopes from the controlled TX PLL-offset screen."""

from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266.rawburst_offset import analyze_offset_receipts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-receipt", type=Path, action="append", required=True,
                        help="physical CAP20 capture receipt; repeat for each run")
    parser.add_argument("--sample-rate-hz", type=float, required=True,
                        help="explicit replay assumption, not a calibrated clock")
    parser.add_argument("--minimum-repeats", type=int, default=2,
                        help="minimum captures at both ±12 PLL offsets (default: 2)")
    parser.add_argument("--output", type=Path, required=True,
                        help="new JSON analysis receipt; existing files are not overwritten")
    args = parser.parse_args()
    if not math.isfinite(args.sample_rate_hz) or args.sample_rate_hz <= 0:
        parser.error("--sample-rate-hz must be finite and positive")
    if args.output.exists():
        parser.error(f"refusing to overwrite existing receipt: {args.output}")
    try:
        receipt = analyze_offset_receipts(
            args.capture_receipt, args.sample_rate_hz, args.minimum_repeats)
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

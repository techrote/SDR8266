#!/usr/bin/env python3
"""Reanalyze hash-verified saved long-code captures without opening serial ports."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.longcode_replay import replay_long_code_pilot
from sdr8266.pilot import FIXED_VECTOR_PILOT_PERIOD_TOLERANCE


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comparison", type=Path, required=True,
                        help="saved .long-code-pilot.json physical comparison receipt")
    parser.add_argument("--output", type=Path, required=True,
                        help="new replay receipt path; existing files are never overwritten")
    parser.add_argument("--e4-period-tolerance", type=float,
                        default=FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
                        help="fractional E4 symbol-period search tolerance (default: 0.005, plus or minus 0.5 percent)")
    args = parser.parse_args()

    comparison = args.comparison if args.comparison.is_absolute() else ROOT / args.comparison
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        parser.error(f"refusing to overwrite existing receipt: {output}")
    try:
        receipt = replay_long_code_pilot(
            comparison, ROOT,
            e4_period_tolerance=args.e4_period_tolerance,
        )
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"replay failed: {exc}", file=sys.stderr)
        return 2
    receipt["created_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    try:
        label = output.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        label = str(output.resolve())
    print(label)
    print(f"result {receipt['result']}; capture integrity {receipt['capture_integrity']}; "
          f"TX control {receipt['source_control_integrity']}")
    for row in receipt["pair_results"]:
        detector_name = next(
            name for name in ("complex_iq", "low_if_iq_magnitude_envelope")
            if name in row
        )
        detector = row[detector_name]
        if detector_name == "low_if_iq_magnitude_envelope":
            print(f"pair {row['pair']}: low-IF envelope {detector['active_absolute_correlation']:.4f} "
                  f"(base {detector['baseline_absolute_correlation']:.4f}, "
                  f"margin {detector['active_minus_baseline']:.4f}); E4 diagnostic "
                  f"{row['e4_raw_register_diagnostic']['active_signed_correlation']:.4f}")
        else:
            e4 = row["e4_raw_register"]
            print(f"pair {row['pair']}: IQ {detector['active_absolute_correlation']:.4f} "
                  f"(base {detector['baseline_absolute_correlation']:.4f}, "
                  f"margin {detector['active_minus_baseline']:.4f}); E4 "
                  f"{e4['active_signed_correlation']:.4f} "
                  f"(base {e4['baseline_signed_correlation']:.4f}, "
                  f"margin {e4['active_minus_baseline']:.4f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

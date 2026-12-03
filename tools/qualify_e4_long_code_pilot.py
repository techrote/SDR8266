#!/usr/bin/env python3
"""Run seeded scalar controls for the fixed 31-chip E4 envelope detector."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.codedpilot_qualification import (
    DEFAULT_SEED,
    DEFAULT_TRIALS,
    E4_DEFAULT_SAMPLE_COUNT,
    E4_DEFAULT_SAMPLE_RATE_HZ,
    run_e4_long_code_screen,
)
from sdr8266.pilot import FIXED_VECTOR_PILOT_PERIOD_TOLERANCE


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=DEFAULT_TRIALS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--sample-rate-hz", type=float, default=E4_DEFAULT_SAMPLE_RATE_HZ)
    parser.add_argument("--samples", type=int, default=E4_DEFAULT_SAMPLE_COUNT)
    parser.add_argument("--period-tolerance", type=float,
                        default=FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
                        help="fractional symbol-period search and positive-control spread")
    parser.add_argument("--output", type=Path,
                        help="write JSON receipt; existing files are never overwritten")
    args = parser.parse_args()

    output = None
    if args.output:
        output = args.output if args.output.is_absolute() else ROOT / args.output
        if output.exists():
            parser.error(f"refusing to overwrite existing receipt: {output}")

    receipt = run_e4_long_code_screen(
        trials=args.trials,
        seed=args.seed,
        sample_rate_hz=args.sample_rate_hz,
        sample_count=args.samples,
        period_tolerance=args.period_tolerance,
    )
    receipt["created_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered, encoding="utf-8")
        try:
            label = output.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            label = str(output.resolve())
        print(label)
    else:
        print(rendered, end="")

    positive = receipt["positive_control"]
    print(f"positive {positive['pass_count']}/{positive['trial_count']} "
          f"({positive['pass_rate']:.3%})")
    for case, result in receipt["negative_controls"].items():
        print(f"{case}: {result['false_positive_count']}/{result['trial_count']} "
              f"false hits ({result['false_positive_rate']:.3%})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

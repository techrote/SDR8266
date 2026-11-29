#!/usr/bin/env python3
"""Measure seeded synthetic false-hit behavior of the exploratory I/Q pilot fit."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.pilot_qualification import (
    DEFAULT_SAMPLE_COUNT,
    DEFAULT_SAMPLE_RATE_HZ,
    DEFAULT_SEED,
    DEFAULT_TRIALS,
    run_vector_null_screen,
)
from sdr8266.pilot import PILOT_PERIOD_TOLERANCE, PILOT_START_SEARCH_S


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=DEFAULT_TRIALS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--sample-rate-hz", type=float, default=DEFAULT_SAMPLE_RATE_HZ)
    parser.add_argument("--samples", type=int, default=DEFAULT_SAMPLE_COUNT)
    parser.add_argument("--start-search-ms", type=float, default=PILOT_START_SEARCH_S * 1000.0)
    parser.add_argument("--period-tolerance", type=float, default=PILOT_PERIOD_TOLERANCE)
    parser.add_argument("--output", type=Path, help="write JSON receipt; existing files are never overwritten")
    args = parser.parse_args()

    output = None
    if args.output:
        output = args.output if args.output.is_absolute() else ROOT / args.output
        if output.exists():
            parser.error(f"refusing to overwrite existing receipt: {output}")

    receipt = run_vector_null_screen(
        trials=args.trials,
        seed=args.seed,
        sample_rate_hz=args.sample_rate_hz,
        sample_count=args.samples,
        start_search_s=args.start_search_ms / 1000.0,
        period_tolerance=args.period_tolerance,
    )
    receipt["created_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered, encoding="utf-8")
        resolved = output.resolve()
        try:
            label = resolved.relative_to(ROOT).as_posix()
        except ValueError:
            label = str(resolved)
        print(label)
    else:
        print(rendered, end="")
    for case, result in receipt["negative_controls"].items():
        print(
            f"{case}: {result['false_any_pattern_count']}/{result['trial_count']} "
            f"false pattern hits ({result['false_any_pattern_rate']:.3%})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

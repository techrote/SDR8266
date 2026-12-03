#!/usr/bin/env python3
"""Run deterministic synthetic controls for low-IF I/Q-magnitude pilot timing."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT))

from research.lowif_pilot import (  # noqa: E402
    DEFAULT_SAMPLE_COUNT,
    DEFAULT_SAMPLE_RATE_HZ,
    run_lowif_envelope_screen,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=100)
    parser.add_argument("--seed", type=int, default=8266)
    parser.add_argument("--sample-rate-hz", type=float, default=DEFAULT_SAMPLE_RATE_HZ)
    parser.add_argument("--samples", type=int, default=DEFAULT_SAMPLE_COUNT)
    parser.add_argument(
        "--output", type=Path,
        help="write a JSON receipt; existing files are never overwritten",
    )
    args = parser.parse_args()

    output = None
    if args.output:
        output = args.output if args.output.is_absolute() else ROOT / args.output
        if output.exists():
            parser.error(f"refusing to overwrite existing receipt: {output}")

    receipt = run_lowif_envelope_screen(
        trials=args.trials,
        seed=args.seed,
        sample_rate_hz=args.sample_rate_hz,
        sample_count=args.samples,
    )
    receipt["created_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered, encoding="utf-8", newline="\n")
        try:
            print(output.resolve().relative_to(ROOT).as_posix())
        except ValueError:
            print(output.resolve())
    else:
        print(rendered, end="")

    positive = receipt["positive_control"]
    print(
        f"positive {positive['pass_count']}/{positive['trial_count']} "
        f"({positive['pass_rate']:.3%})"
    )
    for case, result in receipt["negative_controls"].items():
        print(
            f"{case}: {result['false_positive_count']}/{result['trial_count']} "
            "false hits"
        )
    return 0 if receipt["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

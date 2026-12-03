#!/usr/bin/env python3
"""Summarize post-hoc one-tone fits across a complete paired CAP20 run."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_tonefit_batch import analyze_run_order


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-order", type=Path, required=True,
                        help="run-order.json for a complete 24-capture CAP20 run")
    parser.add_argument("--output", type=Path, required=True,
                        help="new JSON report; existing files are never overwritten")
    args = parser.parse_args()
    run_order = args.run_order if args.run_order.is_absolute() else ROOT / args.run_order
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        parser.error(f"refusing to overwrite existing report: {output}")
    try:
        report = analyze_run_order(run_order, ROOT)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"rawburst tonefit batch failed: {exc}", file=sys.stderr)
        return 2
    report["created_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8", newline="\n")
    summary = report["summary"]
    print(f"{output}: descriptive post-hoc; tone-fraction increase "
          f"{summary['source_on_fraction_higher_pair_count']}/12 pairs; "
          f"median paired delta {summary['median_paired_fraction_difference']:.4f}; "
          "registered result unchanged: INCONCLUSIVE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

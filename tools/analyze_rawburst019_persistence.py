#!/usr/bin/env python3
"""Strictly replay and summarize fixed-window RAW32 code persistence."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst019_persistence import analyze, write_report  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = analyze(args.preregistration, args.run_order)
        output = args.run_order.resolve().parent / "persistence-analysis.json"
        if args.output is not None and args.output.resolve() != output:
            raise ValueError("output must be persistence-analysis.json beside the selected run order")
        written = write_report(report, output)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": report["result"],
        "analysis_completion_result": report["analysis_completion_result"],
        "scientific_disposition": report["scientific_disposition"],
        "capture_count": report["capture_count"],
        "output": written.as_posix(),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

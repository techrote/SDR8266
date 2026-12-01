#!/usr/bin/env python3
"""Validate and summarize one completed 24-bank RAW32 pulse-envelope run."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_pulse_envelope_analysis import analyze


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True,
                        help="immutable frozen 24-bank preregistration")
    parser.add_argument("--run", type=Path, required=True,
                        help="completed run.json from the 24-bank coordinator")
    parser.add_argument("--output", type=Path, required=True,
                        help="new JSON analysis receipt; existing files are preserved")
    args = parser.parse_args()
    result = analyze(args.plan, args.run)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({
        "result": result["result"],
        "scientific_disposition": result["scientific_disposition"],
        "bank_count": result["bank_count"],
        "output": str(args.output),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

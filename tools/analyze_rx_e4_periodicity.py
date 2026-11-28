#!/usr/bin/env python3
"""Create a reproducible descriptive periodicity receipt from RX E4 captures."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rxanalysis import analyze_e4_response  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("response_json", type=Path,
                        help="physical RX response report that links raw E4 series")
    parser.add_argument("--period-min", type=float, default=0.09,
                        help="minimum autocorrelation period in seconds (default: 0.09)")
    parser.add_argument("--period-max", type=float, default=0.11,
                        help="maximum autocorrelation period in seconds (default: 0.11)")
    parser.add_argument("--output", type=Path,
                        help="analysis receipt path; defaults beside the response JSON")
    args = parser.parse_args()

    receipt = analyze_e4_response(args.response_json, args.period_min, args.period_max)
    output = args.output or args.response_json.with_name(
        args.response_json.stem + ".e4-periodicity.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "result": receipt["result"],
        "pairs": len(receipt["pairs"]),
        "period_window_s": [args.period_min, args.period_max],
        "output": str(output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Report bounded lagged word recurrence from receipt-validated RAW32 captures."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_inspector import validate_report_destination  # noqa: E402
from sdr8266.raw32_lag_structure import (  # noqa: E402
    MAX_CAPTURE_COUNT,
    MAX_LAG,
    analyze_raw32_lag_structure,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", nargs="+", type=Path,
                        help="one or more .raw32 payloads with adjacent capture receipts")
    parser.add_argument("--max-lag", type=int, default=MAX_LAG,
                        help=f"maximum word-index lag to analyze (1-{MAX_LAG}; default {MAX_LAG})")
    parser.add_argument("--output", type=Path,
                        help="optional JSON report destination; existing files require --force")
    parser.add_argument("--force", action="store_true",
                        help="replace an existing report when --output is provided")
    args = parser.parse_args()
    if args.force and not args.output:
        parser.error("--force requires --output")
    if args.output:
        try:
            validate_report_destination(args.output, args.captures)
        except ValueError as exc:
            parser.error(str(exc))
    if len(args.captures) > MAX_CAPTURE_COUNT:
        parser.error(f"at most {MAX_CAPTURE_COUNT} RAW32 captures can be analyzed at once")
    if not 1 <= args.max_lag <= MAX_LAG:
        parser.error(f"--max-lag must be from 1 to {MAX_LAG}")
    try:
        report = analyze_raw32_lag_structure(args.captures, args.max_lag)
        serialized = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            mode = "w" if args.force else "x"
            with args.output.open(mode, encoding="utf-8", newline="\n") as stream:
                stream.write(serialized)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.output:
        print(json.dumps({
            "result": report["result"],
            "capture_count": report["capture_count"],
            "lag_profile_count": sum(len(item["lag_profiles"])
                                     for item in report["captures"]),
            "report_file": str(args.output),
        }, indent=2, sort_keys=True))
    else:
        print(serialized, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

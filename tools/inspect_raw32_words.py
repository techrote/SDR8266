#!/usr/bin/env python3
"""Inspect exact RAW32 transport words from receipt-validated captures."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_inspector import (  # noqa: E402
    inspect_raw32_captures,
    validate_report_destination,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", nargs="+", type=Path,
                        help="one or more .raw32 payloads with adjacent capture receipts")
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
    try:
        report = inspect_raw32_captures(args.captures)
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
            "pairwise_contrast_count": len(report["pairwise_distribution_contrasts"]),
            "report_file": str(args.output),
        }, indent=2, sort_keys=True))
    else:
        print(serialized, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

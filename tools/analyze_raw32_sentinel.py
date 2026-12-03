#!/usr/bin/env python3
"""Validate RAW32 capture receipts and describe upper-word sentinel matches."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_raw32 import summarize_raw32_sentinel_batch  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, action="append", required=True,
                        help="validated .raw32 capture; repeat in preregistered order")
    parser.add_argument("--output", type=Path, required=True,
                        help="analysis JSON output")
    args = parser.parse_args()
    report = summarize_raw32_sentinel_batch(args.input)
    report["inputs"] = [path.name for path in args.input]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

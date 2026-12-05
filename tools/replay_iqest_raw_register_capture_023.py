#!/usr/bin/env python3
"""Independently replay one saved .2.3 raw-register capture and diagnostics."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from sdr8266.rxrawreg023 import replay_capture_023


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, required=True,
                        help=".2.3 .capture.json receipt with adjacent .s26wire")
    parser.add_argument("--output", type=Path, required=True,
                        help="new offline replay receipt path")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("refusing to overwrite the offline replay receipt")
    try:
        result = replay_capture_023(args.capture)
    except Exception as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

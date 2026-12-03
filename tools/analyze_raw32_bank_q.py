#!/usr/bin/env python3
"""Validate a saved RAW32 32x64 bank and write its TX021 q receipt offline."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_bank_q import analyze_bank


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--payload", type=Path, required=True,
                        help="saved .raw32 32x64 payload")
    parser.add_argument("--sidecar", type=Path, required=True,
                        help="completed .bank.json acquisition sidecar")
    parser.add_argument("--metadata", type=Path,
                        help="binary .metadata.bin path; defaults beside the payload")
    parser.add_argument("--output", type=Path, required=True,
                        help="new JSON analysis receipt; existing files are preserved")
    args = parser.parse_args()
    result = analyze_bank(args.payload, args.sidecar, args.metadata)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({
        "result": result["result"],
        "full_bank_q": result["metric"]["full_bank_q"],
        "threshold_position": result["metric"]["threshold_position"],
        "output": str(args.output),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Strictly replay and summarize a RAW32 0.1.9 acquisition diagnostic run."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst019_acqdiag import analyze_file  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-order", type=Path, required=True,
                        help="eight-row hash-linked acquisition diagnostic run order")
    parser.add_argument("--output", type=Path, required=True,
                        help="new JSON analysis path; existing files are not overwritten")
    args = parser.parse_args()
    try:
        result = analyze_file(args.run_order, args.output)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("analysis_result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

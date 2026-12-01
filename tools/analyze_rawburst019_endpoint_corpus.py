#!/usr/bin/env python3
"""Replay the fixed RAW32 and historical CAP20 component-code endpoint corpus."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst019_endpoint_audit import audit_corpus


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="write the full evidence report to a new JSON file")
    args = parser.parse_args()
    try:
        report = audit_corpus(ROOT)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("x", encoding="utf-8", newline="\n") as stream:
                json.dump(report, stream, indent=2, sort_keys=True, allow_nan=False)
                stream.write("\n")
        for cohort in report["cohorts"]:
            for mode, summary in cohort["source_modes"].items():
                print(f"{cohort['name']} / {mode}: {summary['rows_with_inner_endpoint']}/"
                      f"{summary['capture_rows']} rows contain an inner endpoint")
    except (OSError, KeyError, TypeError, ValueError) as exc:
        print(f"Endpoint corpus audit failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

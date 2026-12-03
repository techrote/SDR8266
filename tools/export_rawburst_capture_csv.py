#!/usr/bin/env python3
"""Export a hash-validated CAP20 capture to CSV for Windows inspection."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_csv import export_cap20_csv  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="CAP20 payload with adjacent .capture.json receipt")
    parser.add_argument("--output", type=Path, required=True,
                        help="destination CSV path; a .csv.json provenance companion is also written")
    parser.add_argument("--force", action="store_true",
                        help="replace existing CSV and companion files explicitly")
    args = parser.parse_args()
    try:
        result = export_cap20_csv(args.input, args.output, overwrite=args.force)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

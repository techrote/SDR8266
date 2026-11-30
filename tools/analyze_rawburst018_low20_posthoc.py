#!/usr/bin/env python3
"""Hash-check and explore lower-20-bit response in a completed 0.1.8 screen."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst018_low20 import analyze  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--registered-analysis", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--force", action="store_true",
                        help="replace the selected exploratory analysis receipt")
    args = parser.parse_args()
    try:
        report = analyze(args.preregistration, args.run_order, args.registered_analysis)
    except Exception as exc:
        parser.error(str(exc))
    output = args.output.resolve() if args.output.is_absolute() else (ROOT / args.output).resolve()
    if not output.is_relative_to(ROOT.resolve()):
        parser.error("output must stay inside the repository")
    if output.exists() and not args.force:
        parser.error(f"refusing to overwrite existing analysis receipt: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")
    temporary.replace(output)
    summary = {
        "result": report["result"],
        "scientific_disposition": report["scientific_disposition"],
        "registered_screen_scientific_disposition": report["registered_screen_scientific_disposition"],
        "capture_count": report["capture_count"],
        "paired_ratio": report["paired_lower20_code_norm_rms_ratio"],
        "per_receiver": report["per_receiver"],
        "output": str(output.relative_to(ROOT)),
    }
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

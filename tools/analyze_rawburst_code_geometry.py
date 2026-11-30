#!/usr/bin/env python3
"""Report post-hoc code geometry for one completed matched rawburst run."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_code_geometry_batch import analyze_run_order


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-order", type=Path, required=True,
                        help="run-order.json for the completed 56-capture matched A/C run")
    parser.add_argument("--output", type=Path, required=True,
                        help="new JSON report; existing files are never overwritten")
    args = parser.parse_args()
    run_order = args.run_order if args.run_order.is_absolute() else ROOT / args.run_order
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        parser.error(f"refusing to overwrite existing report: {output}")
    try:
        report = analyze_run_order(run_order, ROOT)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"rawburst code-geometry analysis failed: {exc}", file=sys.stderr)
        return 2
    report["created_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8", newline="\n")
    for receiver, summary in report["by_receiver"].items():
        active_summary = summary["source_on"]
        sham_summary = summary["source_off"]
        active = active_summary["median_circularity_coefficient"]
        sham = sham_summary["median_circularity_coefficient"]
        print(f"Board {receiver}: source-on median circularity={active:.4f}; "
              f"source-off={sham:.4f}; defined {active_summary['circularity_defined_capture_count']}/"
              f"{active_summary['capture_count']} active; descriptive only")
    print(f"{output}: {report['capture_count']} hash-validated captures; "
          "registered result preserved as INCONCLUSIVE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

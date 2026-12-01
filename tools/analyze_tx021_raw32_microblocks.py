#!/usr/bin/env python3
"""Reanalyse completed TX021 RAW32 records in fixed contiguous sample windows."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.tx021_microblocks import analyze_tx021_microblocks  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True,
                        help="frozen TX021 preregistration JSON")
    parser.add_argument("--run-order", type=Path, required=True,
                        help="completed TX021 run-order JSON")
    parser.add_argument("--output", type=Path, required=True,
                        help="new derived JSON receipt")
    parser.add_argument("--force", action="store_true",
                        help="replace an existing derived receipt explicitly")
    args = parser.parse_args()

    try:
        output_path = args.output if args.output.is_absolute() else ROOT / args.output
        output_path = output_path.resolve()
        if output_path.exists() and not args.force:
            raise ValueError("output exists; pass --force to replace it explicitly")
        report = analyze_tx021_microblocks(
            args.plan, args.run_order, repo_root=ROOT,
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="utf-8", newline="\n",
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    print(json.dumps({
        "integrity_result": report["integrity_result"],
        "scientific_disposition": report["scientific_disposition"],
        "capture_count": report["capture_count"],
        "condition_capture_counts": report["condition_capture_counts"],
        "window_sizes_samples": report["analysis_method"]["window_sizes_samples"],
        "output": output_path.relative_to(ROOT).as_posix()
            if output_path.is_relative_to(ROOT) else str(output_path),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

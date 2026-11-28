#!/usr/bin/env python3
"""Validate and summarize a balanced, matched-duration RX estimator window-k screen."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rxwindow import analyze_rx_window_k_screen  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("comparison_json", nargs="+", type=Path,
                        help="six receipts, or twelve for the two complementary balanced orders")
    parser.add_argument("--repository-root", type=Path, default=ROOT,
                        help="root for repository-relative capture links")
    parser.add_argument("--target-duration-ms", type=float, default=40.0)
    parser.add_argument("--duration-tolerance-ms", type=float, default=0.2)
    parser.add_argument("--output", type=Path,
                        help="derived analysis receipt; defaults beside the first comparison")
    args = parser.parse_args()

    receipt = analyze_rx_window_k_screen(
        args.comparison_json,
        repository_root=args.repository_root,
        target_duration_ms=args.target_duration_ms,
        duration_tolerance_ms=args.duration_tolerance_ms,
    )
    output = args.output or args.comparison_json[0].with_name(
        args.comparison_json[0].stem.rsplit("-", 3)[0] + ".window-k-screen.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "result": receipt["result"],
        "pairs": receipt["screen_design"]["pair_count"],
        "duration_ms": {
            "min": receipt["screen_design"]["duration_ms_min"],
            "median": receipt["screen_design"]["duration_ms_median"],
            "max": receipt["screen_design"]["duration_ms_max"],
        },
        "output": str(output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Aggregate balanced, stratified ESP8266 receiver-channel comparisons."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.txchannel import analyze_tx_channel_screen  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("comparison_json", nargs="+", type=Path,
                        help="one-pair physical comparisons in acquisition order")
    parser.add_argument("--on-channel", type=int, choices=range(1, 14), default=1)
    parser.add_argument("--off-channel", type=int, choices=range(1, 14), default=6)
    parser.add_argument("--repository-root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True,
                        help="derived JSON receipt; use a new path for each analysis")
    args = parser.parse_args()

    receipt = analyze_tx_channel_screen(
        args.comparison_json,
        on_channel=args.on_channel,
        off_channel=args.off_channel,
        repository_root=args.repository_root,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    print(json.dumps({
        "result": receipt["result"],
        "selectivity_disposition": receipt["selectivity_disposition"],
        "tuning_response_disposition": receipt["tuning_response_disposition"],
        "measurement_disposition": receipt["measurement_disposition"],
        "channel_schedule": receipt["channel_schedule"],
        "relative_on_to_off_channel_ratio": receipt["relative_on_to_off_channel_ratio"],
        "output": str(args.output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

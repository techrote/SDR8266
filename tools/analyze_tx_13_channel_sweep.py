#!/usr/bin/env python3
"""Validate the two-order ESP8266 13-channel physical receiver sweep."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.txsweep import analyze_tx_channel_sweep  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("comparison_json", nargs="+", type=Path,
                        help="26 one-pair comparison receipts, in any order")
    parser.add_argument("--repository-root", type=Path, default=ROOT)
    parser.add_argument("--board-a-status", type=Path, required=True,
                        help="post-run radio-off RX 0.1.4 status receipt")
    parser.add_argument("--board-b-status", type=Path, required=True,
                        help="post-run radio-off TX 0.1.1 status receipt")
    parser.add_argument("--output", type=Path, required=True,
                        help="derived receipt; use a new path for each analysis")
    args = parser.parse_args()

    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite analysis receipt: {args.output}")
    receipt = analyze_tx_channel_sweep(
        args.comparison_json,
        args.board_a_status,
        args.board_b_status,
        args.repository_root,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    print(json.dumps({
        "result": receipt["result"],
        "selectivity_disposition": receipt["selectivity_disposition"],
        "tuning_response_disposition": receipt["tuning_response_disposition"],
        "comparison_count": receipt["comparison_count"],
        "capture_count": receipt["capture_count"],
        "source_stop_count": receipt["source_stop_count"],
        "post_run_boards_radio_off": len(receipt["post_run_radio_off_status"]) == 2,
        "source_to_maximum_off_channel_ratio": receipt[
            "source_to_maximum_off_channel_ratio"],
        "output": str(args.output),
    }, indent=2))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

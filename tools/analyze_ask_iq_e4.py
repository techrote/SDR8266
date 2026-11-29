#!/usr/bin/env python3
"""Analyze paired CF32/IQ_EST and E4 streams from a saved ASK link receipt."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.askiq import analyze_link_receipt  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--link-receipt", type=Path, required=True,
                        help="physical ASK link aggregate receipt")
    parser.add_argument("--output", type=Path, required=True,
                        help="new offline analysis JSON; existing files are never overwritten")
    args = parser.parse_args()

    link = args.link_receipt if args.link_receipt.is_absolute() else ROOT / args.link_receipt
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        parser.error(f"refusing to overwrite existing analysis: {output}")
    try:
        receipt = analyze_link_receipt(link)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"analysis failed: {exc}", file=sys.stderr)
        return 2
    receipt["created_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps({
        "result": receipt["result"],
        "pair_count": receipt["pair_count"],
        "capture_integrity": receipt["capture_integrity"],
        "analysis_disposition": receipt["analysis_disposition"],
        "hardware_accessed": receipt["hardware_accessed"],
        "output": output.as_posix(),
    }, indent=2))
    return 0 if receipt["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

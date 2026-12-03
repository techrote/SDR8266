#!/usr/bin/env python3
"""Hash-check and summarize ESP8266 raw RX_IQ moment sidecars offline."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rxmoment_analysis import analyze_rx_iq_moments


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--link-receipt", type=Path, required=True,
                        help="passing .ask-link.json with paired moment-enabled captures")
    parser.add_argument("--output", type=Path, required=True,
                        help="new offline receipt; existing files are never overwritten")
    args = parser.parse_args()
    link = args.link_receipt if args.link_receipt.is_absolute() else ROOT / args.link_receipt
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        parser.error(f"refusing to overwrite existing analysis receipt: {output}")
    try:
        receipt = analyze_rx_iq_moments(link)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"RX_IQ moment analysis failed: {exc}", file=sys.stderr)
        return 2
    receipt["created_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8")
    try:
        output_label = output.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        output_label = str(output.resolve())
    print(f"{output_label}: PASS; {len(receipt['pairs'])} baseline/active pairs; "
          "field semantics unverified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

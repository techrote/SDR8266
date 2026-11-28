#!/usr/bin/env python3
"""Replay fixed ASK pilot candidates against saved SDR8266 capture receipts."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.pilot import PILOT_PATTERNS, PILOT_PATTERN_BITS
from sdr8266.txcontrol import _analyze_pilot_metrics


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def analyze_receipt(path: Path) -> dict[str, Any]:
    if not path.is_file() or not path.name.endswith(".capture.json"):
        raise ValueError(f"capture receipt must be an existing *.capture.json file: {path}")
    capture = json.loads(path.read_text(encoding="utf-8"))
    prefix = path.with_name(path.name[:-len(".capture.json")])
    _selected, pattern_analyses = _analyze_pilot_metrics(
        prefix, capture, PILOT_PATTERN_BITS,
    )
    return {
        "capture_receipt": _relative(path),
        "capture_result": capture.get("result"),
        "device_alias": capture.get("device_alias"),
        "firmware": capture.get("firmware"),
        "channel": capture.get("channel"),
        "window_k": capture.get("window_k"),
        "sample_count": capture.get("sample_count"),
        "sample_rate_hz_observed_median": capture.get("sample_rate_hz_observed_median"),
        "receiver_gain_profile": capture.get("receiver_gain_profile_requested"),
        "owned_source_label": capture.get("owned_source_label"),
        "frame_stats": capture.get("frame_stats"),
        "e4_series": capture.get("e4_series"),
        "pattern_analyses": pattern_analyses,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture_receipts", nargs="+", type=Path,
                        help="saved physical capture receipts (*.capture.json)")
    parser.add_argument("--output", type=Path,
                        help="write the derived JSON receipt here (refuses overwrite)")
    args = parser.parse_args()

    captures = [analyze_receipt(path) for path in args.capture_receipts]
    integrity_pass = all(
        item["capture_result"] == "PASS"
        and isinstance(item.get("frame_stats"), dict)
        and item["frame_stats"].get("crc_errors") == 0
        and item["frame_stats"].get("sequence_gaps") == 0
        for item in captures
    )
    receipt = {
        "claim_class": "DERIVED-ANALYSIS",
        "result": "PASS" if integrity_pass else "FAIL",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "scored_pattern_bits": list(PILOT_PATTERNS),
        "capture_integrity": "PASS" if integrity_pass else "FAIL",
        "captures": captures,
        "scope": (
            "Offline correlation replay on saved finite IQ_EST-magnitude and E4 captures. "
            "CF32 and E4 sidecar hashes and sample counts are checked before analysis. "
            "The correlation is a relative envelope fit, not payload decoding or calibrated RF measurement."
        ),
    }
    if args.output:
        if args.output.exists():
            raise FileExistsError(f"refusing to overwrite {args.output}")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        receipt["receipt_file"] = _relative(args.output)
    encoded = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded, end="")
    return 0 if integrity_pass else 2


if __name__ == "__main__":
    raise SystemExit(main())

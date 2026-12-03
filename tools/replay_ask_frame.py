#!/usr/bin/env python3
"""Hash-check and replay one saved ESP8266 ASK profile RX capture."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.askreplay import replay_ask_capture


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, required=True,
                        help="saved physical .capture.json receipt")
    parser.add_argument("--output", type=Path, required=True,
                        help="new offline replay receipt; existing files are never overwritten")
    parser.add_argument("--frame-id", type=int, choices=(0, 1, 2),
                        help="expected fixed profile for a capture without TX metadata, such as an off baseline")
    args = parser.parse_args()

    capture = args.capture if args.capture.is_absolute() else ROOT / args.capture
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        parser.error(f"refusing to overwrite existing replay receipt: {output}")
    try:
        receipt = replay_ask_capture(capture, expected_profile_id=args.frame_id)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"replay failed: {exc}", file=sys.stderr)
        return 2
    receipt["created_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    try:
        label = output.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        label = str(output.resolve())
    selected = receipt["selected_decode"]
    print(f"{label}: {receipt['result']}; integrity {receipt['capture_integrity']}; "
          f"frame {receipt['fixed_frame_decoding']} via {receipt['selected_metric']}; "
          f"decoded {selected.get('decoded_bytes', 'none')}")
    return 0 if receipt["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

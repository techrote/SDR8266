#!/usr/bin/env python3
"""Read the status-only identity and radio-off state of a rawburst ESP8266."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_capture import identify_rawburst_port  # noqa: E402


def probe(port: str, board: str, baud: int = 115200) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    try:
        info = identify_rawburst_port(port, baud=baud)
        return {
            "mission": "SDR8266-RX-001",
            "claim_class": "PHYSICAL",
            "result": "PASS",
            "created_utc": now,
            "device_alias": f"Board {board}",
            "port": port,
            "host_serial": {"baud": baud, "format": "8N1"},
            "firmware": info,
            "capture_started": False,
            "rf_stimulus_used": False,
            "scope": "Status-only rawburst INFO identity, linked map gate and radio-off check.",
        }
    except Exception as exc:
        return {
            "mission": "SDR8266-RX-001",
            "claim_class": "PHYSICAL",
            "result": "FAIL",
            "created_utc": now,
            "device_alias": f"Board {board}",
            "port": port,
            "capture_started": False,
            "rf_stimulus_used": False,
            "failure": {"type": type(exc).__name__, "message": str(exc)},
            "scope": "Status-only rawburst identity check failed; no capture or RF stimulus was started.",
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", choices=("A", "B", "C"), required=True,
                        help="safe project alias for the identified ESP8266")
    parser.add_argument("--port", required=True, help="current explicitly identified CH340 port")
    parser.add_argument("--baud", type=int, choices=(115200, 460800), default=115200,
                        help="runtime UART profile; must match firmware INFO (default: 115200)")
    parser.add_argument("--output", type=Path, help="optional status receipt JSON")
    args = parser.parse_args()
    receipt = probe(args.port, args.board, baud=args.baud)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                               encoding="utf-8", newline="\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

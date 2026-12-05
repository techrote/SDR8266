#!/usr/bin/env python3
"""Read identity/status from explicit Board A/B/C COM ports.

Opening a selected CH340 can reset its ESP8266 automatically. This command
sends INFO/INFO? and a read-only Board B TX GATE? query; it never reads or
writes flash, captures samples, or arms/transmits RF. Use only after positively
identifying the authorized ESP8266 endpoints and rechecking the current port map.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.e4_board_c_v2_identity import (  # noqa: E402
    E4BoardCV2IdentityError,
    run_current_state_preflight,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port-a", required=True, help="explicit current COM locator for Board A")
    parser.add_argument("--port-b", required=True, help="explicit current COM locator for Board B")
    parser.add_argument("--port-c", required=True, help="explicit current COM locator for Board C")
    parser.add_argument(
        "--output", type=Path, required=True,
        help=("new JSON receipt path inside evidence/physical/receiver-inference-002; "
              "its parent directory must already exist"),
    )
    args = parser.parse_args()
    try:
        receipt = run_current_state_preflight(
            {"Board A": args.port_a, "Board B": args.port_b, "Board C": args.port_c},
            args.output,
        )
    except E4BoardCV2IdentityError as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

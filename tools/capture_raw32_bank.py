#!/usr/bin/env python3
"""Capture one explicit, finite 32x64 ESP8266 RAW32 snapshot bank."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266.rawburst_bank import capture_raw32_bank_port


def _sha256(value: str) -> str:
    if not re.fullmatch(r"[0-9A-Fa-f]{64}", value):
        raise argparse.ArgumentTypeError("expected a 64-digit SHA-256 fingerprint")
    return value.upper()


def _nonce(value: str) -> str:
    if not re.fullmatch(r"[0-9A-F]{8}", value):
        raise argparse.ArgumentTypeError("expected eight uppercase hexadecimal digits")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="explicit, freshly identified ESP8266 COM port")
    parser.add_argument("--identity-sha256", required=True, type=_sha256,
                        help="preflight USB bridge identity fingerprint")
    parser.add_argument("--output", required=True, type=Path,
                        help="new .raw32 payload path; .metadata.bin and .bank.json are adjacent")
    parser.add_argument("--nonce", type=_nonce,
                        help="optional fixed eight-digit token (generated when omitted)")
    parser.add_argument("--timeout", type=float, default=10.0,
                        help="bounded serial wait in seconds (1..30; default 10)")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".raw32":
        parser.error("--output must use the .raw32 suffix")
    try:
        receipt = capture_raw32_bank_port(
            args.port, args.output,
            receiver_usb_identity_sha256=args.identity_sha256,
            timeout_s=args.timeout, nonce=args.nonce)
    except Exception as exc:
        parser.error(f"{type(exc).__name__}: {exc}")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

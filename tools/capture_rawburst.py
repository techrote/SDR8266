#!/usr/bin/env python3
"""Capture one operator-requested finite ESP8266 CAP20 or RAW32 burst."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266.rawburst_capture import capture_port


def _bounded_int(minimum: int, maximum: int):
    def parse(value: str) -> int:
        try:
            number = int(value, 10)
        except ValueError as exc:
            raise argparse.ArgumentTypeError("expected an integer") from exc
        if not minimum <= number <= maximum:
            raise argparse.ArgumentTypeError(f"must be in {minimum}..{maximum}")
        return number
    return parse


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="explicit COM port, e.g. COM21")
    parser.add_argument("--source-port", help="peer ESP8266 COM port running fixed TX 0.1.18 or newer")
    parser.add_argument("--source-off-control", action="store_true",
                        help="mark a preregistered source-off control; requires an independently verified off source")
    parser.add_argument("--encoding", choices=("cap20", "raw32"), default="cap20",
                        help="wire encoding (RAW32 requires the explicitly capable 0.1.7 profile)")
    parser.add_argument(
        "--source-pll-offset-units", type=_bounded_int(-12, 12), metavar="-12..12", default=0,
        help="bounded nominal TX offset; requires --source-port; not frequency calibrated",
    )
    parser.add_argument(
        "--receiver-pll-offset-units", type=_bounded_int(-12, 12), metavar="-12..12", default=0,
        help="bounded nominal RX LO offset; requires --source-port; not hardware-read back",
    )
    parser.add_argument("--output", type=Path, required=True,
                        help="raw .cap20 or .raw32 payload destination to match --encoding")
    parser.add_argument("--channel", type=_bounded_int(1, 13), metavar="1..13", default=1)
    parser.add_argument("--samples", type=_bounded_int(2, 2048), metavar="2..2048", default=256)
    parser.add_argument("--sample-rate-hz", type=float, required=True,
                        help="explicit replay rate; the instrument does not calibrate it")
    parser.add_argument("--source-label", required=True,
                        help="name of the owner-controlled test source; ambient capture is unsupported")
    parser.add_argument("--baud", type=int, choices=(115200, 460800), default=115200,
                        help="runtime UART profile; must match firmware INFO (default: 115200)")
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args()
    expected_suffix = ".raw32" if args.encoding == "raw32" else ".cap20"
    if args.output.suffix.lower() != expected_suffix:
        parser.error(f"--output must use {expected_suffix} for {args.encoding}")
    try:
        receipt = capture_port(args.port, args.output, channel=args.channel,
                               sample_count=args.samples,
                               sample_rate_hz=args.sample_rate_hz,
                               source_label=args.source_label,
                               baud=args.baud, timeout_s=args.timeout,
                               source_port=args.source_port,
                               source_pll_offset_units=args.source_pll_offset_units,
                               receiver_pll_offset_units=args.receiver_pll_offset_units,
                               source_off_control=args.source_off_control,
                               capture_encoding=args.encoding)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

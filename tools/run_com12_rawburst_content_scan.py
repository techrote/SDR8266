#!/usr/bin/env python3
"""Run the Board C rawburst phase-slope replication with a profiled UART rate.

This bounded scan reuses the original interleaved TX-offset schedule and
analysis format, while explicitly preflighting the COM12-era 0.1.5 / 460800
receiver profile. The fixed TX peer is independently checked by the existing
capture controller before every one-shot source pulse.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(1, str(ROOT / "tools"))

from sdr8266.rawburst_capture import capture_port, identify_rawburst_port
from run_rawburst_rxlo_scan import (
    RECEIVER_OFFSET_UNITS,
    SAMPLE_COUNT,
    SAMPLE_RATE_ASSUMPTION_HZ,
    SOURCE_OFFSET_SEQUENCE,
    run_scan as run_base_scan,
)

EXPECTED_RECEIVER_VERSION = "0.1.5"
EXPECTED_RECEIVER_BAUD = 460800
EXPECTED_RECEIVER_CPU_MHZ = 160


def run_content_scan(receiver_port: str, source_port: str, output_dir: Path, *,
                     receiver_baud: int = EXPECTED_RECEIVER_BAUD,
                     receiver_offset_units: int = RECEIVER_OFFSET_UNITS,
                     source_offset_sequence: tuple[int, ...] = SOURCE_OFFSET_SEQUENCE,
                     identify_fn: Callable[..., dict[str, Any]] | None = None,
                     capture_fn: Callable[..., dict[str, Any]] | None = None) -> dict[str, Any]:
    """Preflight Board C, then run the bounded and hash-receipted offset scan."""
    if receiver_baud != EXPECTED_RECEIVER_BAUD:
        raise ValueError(
            f"this Board C scan is pinned to the {EXPECTED_RECEIVER_BAUD} baud 0.1.5 profile"
        )
    if not receiver_port.strip() or not source_port.strip():
        raise ValueError("explicit receiver and source ports are required")
    if receiver_port.casefold() == source_port.casefold():
        raise ValueError("receiver and source ports must identify different boards")

    identify_fn = identify_fn or identify_rawburst_port
    capture_fn = capture_fn or capture_port
    receiver_info = identify_fn(receiver_port, baud=receiver_baud)
    if (receiver_info.get("firmware") != "sdr8266-rawburst" or
            receiver_info.get("version") != EXPECTED_RECEIVER_VERSION or
            receiver_info.get("chip") != "ESP8266EX" or
            receiver_info.get("flash_bytes") != 4_194_304 or
            receiver_info.get("cpu_mhz") != EXPECTED_RECEIVER_CPU_MHZ or
            receiver_info.get("serial_baud") != receiver_baud or
            receiver_info.get("serial_format") != "8N1" or
            receiver_info.get("radio") != "off"):
        raise RuntimeError(
            "receiver preflight must identify the radio-off ESP8266EX / 4 MiB / "
            "160 MHz rawburst 0.1.5 / 460800 8N1 profile"
        )

    def capture_with_profile(port: str, output_path: Path, **kwargs: Any) -> dict[str, Any]:
        # The shared original runner uses 115200. Override that argument only
        # for capture_port; its own firmware INFO check enforces 0.1.5/460800.
        kwargs["baud"] = receiver_baud
        return capture_fn(port, output_path, **kwargs)

    summary = run_base_scan(
        receiver_port,
        source_port,
        output_dir,
        receiver_offset_units=receiver_offset_units,
        source_offset_sequence=source_offset_sequence,
        capture_fn=capture_with_profile,
    )
    summary["receiver_specimen"] = "Board C / auxiliary ESP8266"
    summary["receiver_firmware_preflight"] = {
        "firmware": receiver_info.get("firmware"),
        "version": receiver_info.get("version"),
        "chip": receiver_info.get("chip"),
        "flash_bytes": receiver_info.get("flash_bytes"),
        "cpu_mhz": receiver_info.get("cpu_mhz"),
        "serial_baud": receiver_info.get("serial_baud"),
        "serial_format": receiver_info.get("serial_format"),
        "radio": receiver_info.get("radio"),
    }
    summary["receiver_serial"] = {"baud": receiver_baud, "format": "8N1"}
    summary["source_specimen"] = "Board B / fixed bounded TX peer"
    summary["source_constraint"] = (
        "Existing capture controller verifies the 80 MHz / 4 MiB ESP8266 fixed-TX "
        "rawburst-window profile, radio-off preflight, one 30 ms channel-1 pulse, "
        "live gate margin, source stop and radio-off/center-restoration readback "
        "for every capture. No automatic or continuous TX."
    )
    summary["sample_rate_scope"] = (
        f"{SAMPLE_RATE_ASSUMPTION_HZ} Hz replay assumption only; not physically measured"
    )
    summary_path = Path(output_dir) / "scan-run.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receiver-port", required=True,
                        help="explicit Board C rawburst receiver port")
    parser.add_argument("--source-port", required=True,
                        help="explicit fixed-TX source port (Board B in this experiment)")
    parser.add_argument("--receiver-baud", type=int, default=EXPECTED_RECEIVER_BAUD,
                        choices=(EXPECTED_RECEIVER_BAUD,),
                        help="pinned receiver profile: 460800 baud, 8N1")
    parser.add_argument("--receiver-pll-offset-units", type=int,
                        default=RECEIVER_OFFSET_UNITS,
                        choices=range(-12, 13),
                        help="fixed RX offset; default +12, units are uncalibrated")
    parser.add_argument("--source-pll-offset-units", type=int, action="append",
                        choices=range(-12, 13),
                        help="repeat in capture order; defaults to the prior 14-point schedule")
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="new empty directory; existing capture artifacts are never overwritten")
    args = parser.parse_args()
    sequence = tuple(args.source_pll_offset_units or SOURCE_OFFSET_SEQUENCE)
    try:
        summary = run_content_scan(
            args.receiver_port,
            args.source_port,
            args.output_dir,
            receiver_baud=args.receiver_baud,
            receiver_offset_units=args.receiver_pll_offset_units,
            source_offset_sequence=sequence,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary["result"] == "CAPTURES_COMPLETE_PENDING_ANALYSIS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Run an interleaved rawburst scan with explicit receiver/source PLL offsets."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_capture import capture_port


RECEIVER_OFFSET_UNITS = 12
SOURCE_OFFSET_SEQUENCE = (-12, 3, -6, 0, -9, 6, -3,
                          6, -12, 0, -6, 3, -9, -3)
SAMPLE_COUNT = 2048
SAMPLE_RATE_ASSUMPTION_HZ = 40_000_000


def run_scan(receiver_port: str, source_port: str, output_dir: Path, *,
             receiver_offset_units: int = RECEIVER_OFFSET_UNITS,
             source_offset_sequence: tuple[int, ...] = SOURCE_OFFSET_SEQUENCE,
             capture_fn: Callable[..., dict[str, Any]] | None = None) -> dict[str, Any]:
    """Execute every preregistered capture, retaining failures and never overwriting."""
    if not receiver_port.strip() or not source_port.strip():
        raise ValueError("explicit receiver and source ports are required")
    if receiver_port.casefold() == source_port.casefold():
        raise ValueError("receiver and source ports must identify different boards")
    if (not isinstance(receiver_offset_units, int) or isinstance(receiver_offset_units, bool)
            or abs(receiver_offset_units) > 12):
        raise ValueError("receiver PLL offset must be within -12..12")
    if (not source_offset_sequence or any(
            not isinstance(value, int) or isinstance(value, bool) or abs(value) > 12
            for value in source_offset_sequence)):
        raise ValueError("source PLL offset sequence must contain values within -12..12")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    if any(output_dir.iterdir()):
        raise FileExistsError(f"scan output directory must be empty: {output_dir}")
    capture_fn = capture_fn or capture_port
    captures: list[dict[str, Any]] = []
    source_label = ("Owner-controlled peer fixed TX 0.1.18 single 30 ms channel-1 "
                    "capture-window pulse with live gate check; preregistered PLL-offset scan")

    for index, source_offset in enumerate(source_offset_sequence, start=1):
        sign = "plus" if source_offset > 0 else "minus" if source_offset < 0 else "center"
        stem = f"rawburst-rxlo-scan-{index:02d}-tx-{sign}{abs(source_offset):02d}"
        payload_path = output_dir / f"{stem}.cap20"
        receipt_path = payload_path.with_suffix(payload_path.suffix + ".capture.json")
        if payload_path.exists() or receipt_path.exists():
            raise FileExistsError(f"refusing to overwrite capture {stem}")
        row: dict[str, Any] = {
            "sequence_index": index,
            "source_pll_offset_units_requested": source_offset,
            "receiver_pll_offset_units_requested": receiver_offset_units,
            "capture_file": _relative(payload_path),
            "capture_receipt_file": _relative(receipt_path),
        }
        try:
            receipt = capture_fn(
                receiver_port,
                payload_path,
                channel=1,
                sample_count=SAMPLE_COUNT,
                sample_rate_hz=SAMPLE_RATE_ASSUMPTION_HZ,
                source_label=source_label,
                baud=115200,
                timeout_s=10.0,
                source_port=source_port,
                source_pll_offset_units=source_offset,
                receiver_pll_offset_units=receiver_offset_units,
            )
            if not payload_path.is_file() or not receipt_path.is_file():
                raise RuntimeError("capture returned without both payload and sidecar receipt")
            row["capture_result"] = receipt.get("result", "UNKNOWN")
            row["payload_sha256"] = receipt.get("payload_sha256")
            row["source_stop_and_rx_center_restore_checked"] = True
        except Exception as exc:  # preserve this attempt and continue the declared schedule
            row["capture_result"] = "FAIL"
            row["failure"] = {"type": type(exc).__name__, "message": str(exc)}
            recovery = getattr(exc, "capture_recovery", None)
            if isinstance(recovery, dict):
                row["recovery"] = recovery
                receiver = recovery.get("receiver", {})
                source = recovery.get("source", {})
                row["source_stop_and_rx_center_restore_checked"] = (
                    receiver.get("radio_off_verified") is True and
                    receiver.get("pll_center_verified") is True and
                    source.get("radio_off_verified") is True and
                    source.get("pll_offset_center_restore_verified") is True
                )
            else:
                row["source_stop_and_rx_center_restore_checked"] = False
        captures.append(row)

    completed = all(row["capture_result"] == "PASS" for row in captures)
    summary: dict[str, Any] = {
        "mission": "SDR8266-RX-001",
        "claim_class": "PHYSICAL",
        "result": "CAPTURES_COMPLETE_PENDING_ANALYSIS" if completed else "INCOMPLETE",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "receiver_port": receiver_port,
        "source_port": source_port,
        "channel": 1,
        "center_frequency_hz_nominal": 2_412_000_000,
        "receiver_pll_offset_units_requested": receiver_offset_units,
        "source_pll_offset_units_sequence": list(source_offset_sequence),
        "sample_count": SAMPLE_COUNT,
        "sample_rate_hz_user_supplied": SAMPLE_RATE_ASSUMPTION_HZ,
        "sample_rate_is_physical_measurement": False,
        "captures": captures,
        "scope": (
            "Run accounting only. A complete schedule does not pass the phase-slope gate; "
            "analyze hash-checked capture receipts separately. Requested PLL settings and "
            "replay sample rate are uncalibrated, and the TX gate has no readback at the "
            "raw capture instant."
        ),
    }
    summary_path = output_dir / "scan-run.json"
    if summary_path.exists():
        raise FileExistsError(f"refusing to overwrite {summary_path}")
    summary["receipt_file"] = _relative(summary_path)
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
    return summary


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receiver-port", required=True, help="explicit receiver COM port")
    parser.add_argument("--source-port", required=True, help="explicit fixed TX COM port")
    parser.add_argument("--receiver-pll-offset-units", type=int, default=RECEIVER_OFFSET_UNITS,
                        help="requested RX LO offset in -12..12 units; not calibrated")
    parser.add_argument("--source-pll-offset-units", type=int, action="append",
                        help="requested TX offset in -12..12 units; repeat in capture order")
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="new empty directory; existing capture artifacts are never overwritten")
    args = parser.parse_args()
    if abs(args.receiver_pll_offset_units) > 12:
        parser.error("--receiver-pll-offset-units must be in -12..12")
    source_offsets = tuple(args.source_pll_offset_units or SOURCE_OFFSET_SEQUENCE)
    if any(abs(value) > 12 for value in source_offsets):
        parser.error("every --source-pll-offset-units value must be in -12..12")
    try:
        summary = run_scan(args.receiver_port, args.source_port, args.output_dir,
                           receiver_offset_units=args.receiver_pll_offset_units,
                           source_offset_sequence=source_offsets)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary["result"] == "CAPTURES_COMPLETE_PENDING_ANALYSIS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

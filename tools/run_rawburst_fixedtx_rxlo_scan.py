#!/usr/bin/env python3
"""Run a balanced fixed-TX rawburst screen across three requested RX LO offsets."""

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


SOURCE_OFFSET_UNITS = 6
RECEIVER_OFFSETS_UNITS = (12, 0, -12)
SAMPLE_COUNT = 2048
SAMPLE_RATE_ASSUMPTION_HZ = 40_000_000
PREREGISTRATION_FILE = (
    "evidence/physical/rx/rawburst-fixedtx-rxlo-preregistration-20261129T1935Z.json"
)
_BLOCKS = ((12, 0, -12), (0, -12, 12), (-12, 12, 0))
RECEIVER_OFFSET_SEQUENCE = tuple(
    value for _repeat in range(4) for block in _BLOCKS for value in block
)


def run_scan(receiver_port: str, source_port: str, output_dir: Path, *,
             source_offset_units: int = SOURCE_OFFSET_UNITS,
             receiver_offset_sequence: tuple[int, ...] = RECEIVER_OFFSET_SEQUENCE,
             capture_fn: Callable[..., dict[str, Any]] | None = None) -> dict[str, Any]:
    """Collect a new ordered run; every failure retains its recovery receipt."""
    if not receiver_port.strip() or not source_port.strip():
        raise ValueError("explicit receiver and source ports are required")
    if receiver_port.casefold() == source_port.casefold():
        raise ValueError("receiver and source ports must identify different boards")
    if source_offset_units != SOURCE_OFFSET_UNITS:
        raise ValueError("this preregistered comparison holds TX at +6 units")
    if (not receiver_offset_sequence or any(
            not isinstance(value, int) or isinstance(value, bool) or abs(value) > 12
            for value in receiver_offset_sequence)):
        raise ValueError("receiver PLL offset sequence must contain values within -12..12")
    if len(receiver_offset_sequence) % len(RECEIVER_OFFSETS_UNITS):
        raise ValueError("receiver PLL offset sequence must contain complete three-setting blocks")
    for index in range(0, len(receiver_offset_sequence), len(RECEIVER_OFFSETS_UNITS)):
        if set(receiver_offset_sequence[index:index + len(RECEIVER_OFFSETS_UNITS)]) != set(RECEIVER_OFFSETS_UNITS):
            raise ValueError("each block must contain RX offsets +12, 0 and -12 exactly once")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    if any(output_dir.iterdir()):
        raise FileExistsError(f"scan output directory must be empty: {output_dir}")
    capture_fn = capture_fn or capture_port
    source_label = (
        "Owner-controlled peer fixed TX 0.1.18 single 30 ms channel-1 capture-window pulse "
        "with live gate check; fixed TX offset and balanced RX-LO comparison"
    )

    captures: list[dict[str, Any]] = []
    for index, receiver_offset in enumerate(receiver_offset_sequence, start=1):
        sign = "plus" if receiver_offset > 0 else "minus" if receiver_offset < 0 else "center"
        stem = (f"rawburst-fixedtx-rxlo-{index:02d}-rx-{sign}{abs(receiver_offset):02d}-"
                f"tx-plus{source_offset_units:02d}")
        payload_path = output_dir / f"{stem}.cap20"
        receipt_path = payload_path.with_suffix(payload_path.suffix + ".capture.json")
        if payload_path.exists() or receipt_path.exists():
            raise FileExistsError(f"refusing to overwrite capture {stem}")
        row: dict[str, Any] = {
            "sequence_index": index,
            "source_pll_offset_units_requested": source_offset_units,
            "receiver_pll_offset_units_requested": receiver_offset,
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
                source_pll_offset_units=source_offset_units,
                receiver_pll_offset_units=receiver_offset,
            )
            if not payload_path.is_file() or not receipt_path.is_file():
                raise RuntimeError("capture returned without both payload and sidecar receipt")
            row["capture_result"] = receipt.get("result", "UNKNOWN")
            row["payload_sha256"] = receipt.get("payload_sha256")
            row["source_stop_and_rx_center_restore_checked"] = True
        except Exception as exc:  # retain failed attempts and continue the balanced schedule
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

    complete = all(row["capture_result"] == "PASS" for row in captures)
    summary: dict[str, Any] = {
        "mission": "SDR8266-RX-001",
        "claim_class": "PHYSICAL",
        "result": "CAPTURES_COMPLETE_PENDING_ANALYSIS" if complete else "INCOMPLETE",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": PREREGISTRATION_FILE,
        "receiver_port": receiver_port,
        "source_port": source_port,
        "channel": 1,
        "center_frequency_hz_nominal": 2_412_000_000,
        "source_pll_offset_units_requested": source_offset_units,
        "receiver_pll_offset_units_sequence": list(receiver_offset_sequence),
        "receiver_offset_settings_units": list(RECEIVER_OFFSETS_UNITS),
        "minimum_repeats_per_receiver_setting": len(receiver_offset_sequence) // 3,
        "sample_count": SAMPLE_COUNT,
        "sample_rate_hz_user_supplied": SAMPLE_RATE_ASSUMPTION_HZ,
        "sample_rate_is_physical_measurement": False,
        "captures": captures,
        "scope": (
            "Run accounting only. Analyze the ordered hash-checked receipts separately. "
            "Each block holds the requested TX setting fixed and visits all three requested RX "
            "offsets once; PLL units and the replay rate are uncalibrated, and the TX gate query "
            "does not timestamp the internal sample trigger."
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
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="new empty directory; existing captures are never overwritten")
    args = parser.parse_args()
    try:
        summary = run_scan(args.receiver_port, args.source_port, args.output_dir)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary["result"] == "CAPTURES_COMPLETE_PENDING_ANALYSIS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Replay one finite CF32 capture through the experimental 2-FSK decoder."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.formats import read_cf32
from sdr8266.fsk import DEFAULT_DEVIATION_HZ, FSK_FRAME, SYMBOL_RATE_BPS, decode_2fsk


def _resolve(path: Path) -> Path:
    return path if path.is_absolute() else ROOT / path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="finite CF32 input with its JSON sidecar")
    parser.add_argument("--output", type=Path, required=True, help="new JSON replay receipt")
    parser.add_argument("--symbol-rate-bps", type=float, default=SYMBOL_RATE_BPS)
    parser.add_argument("--deviation-hz", type=float, default=DEFAULT_DEVIATION_HZ,
                        help="nominal half-separation of the two FSK tones")
    parser.add_argument("--expected-frame-hex", default=FSK_FRAME.hex(),
                        help="five-byte frame in hex; preamble/sync are fixed and CRC-8 is checked")
    parser.add_argument("--clock-search-fraction", type=float, default=0.03)
    parser.add_argument("--iq-sense", choices=("normal", "inverted", "auto"), default="normal",
                        help="complex-frequency orientation; auto tries both I/Q senses")
    args = parser.parse_args()

    input_path = _resolve(args.input)
    output_path = _resolve(args.output)
    if input_path.suffix.lower() != ".cf32":
        parser.error("input must be a finite .cf32 capture")
    if output_path.exists():
        parser.error(f"refusing to overwrite existing replay receipt: {output_path}")
    try:
        expected_frame = bytes.fromhex(args.expected_frame_hex)
        iq, metadata = read_cf32(input_path)
        report = decode_2fsk(
            iq,
            float(metadata["sample_rate_hz"]),
            args.symbol_rate_bps,
            args.deviation_hz,
            expected_frame=expected_frame,
            clock_search_fraction=args.clock_search_fraction,
            iq_sense=args.iq_sense,
        )
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"replay failed: {exc}", file=sys.stderr)
        return 2

    sidecar = input_path.with_suffix(input_path.suffix + ".json")
    report["hardware_accessed"] = False
    report["inputs"] = {
        "cf32_file": input_path.name,
        "cf32_sha256": hashlib.sha256(input_path.read_bytes()).hexdigest().upper(),
        "metadata_file": sidecar.name,
        "metadata_sha256": hashlib.sha256(sidecar.read_bytes()).hexdigest().upper(),
        "sample_rate_basis": metadata.get("sample_rate_basis", "CF32 metadata; unverified here"),
        "capture_mode": metadata.get("capture_mode"),
        "continuity_status": metadata.get("continuity_status"),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    try:
        label = output_path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        label = str(output_path.resolve())
    selected = report.get("selected_candidate") or {}
    print(f"{label}: {report['result']}; CRC {report['crc_valid']}; "
          f"I/Q sense {report['iq_sense_selected']}; "
          f"frame {selected.get('frame_hex', 'none')}; CFO record-relative "
          f"{selected.get('estimated_carrier_offset_hz_record_relative', 'n/a')} Hz")
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

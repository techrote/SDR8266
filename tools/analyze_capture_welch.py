#!/usr/bin/env python3
"""Write a two-sided Welch PSD report for a validated finite complex capture."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.welch import analyze_capture_welch  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path,
                        help="validated .raw32/.cap20 or metadata-backed complex-float capture")
    parser.add_argument("--sample-rate-hz", type=float, required=True,
                        help="explicit frequency scale; never inferred as a calibrated rate")
    parser.add_argument("--segment-length", type=int, default=256,
                        help="periodogram length in samples (default: 256)")
    parser.add_argument("--overlap", type=int,
                        help="overlap in samples (default: half a segment)")
    parser.add_argument("--nfft", type=int,
                        help="FFT length; zero-pads above segment length")
    parser.add_argument("--window", choices=("hann", "rect"), default="hann")
    parser.add_argument("--remove-segment-mean", action="store_true",
                        help="remove each segment mean before calculating its periodogram")
    parser.add_argument("--output", type=Path, required=True,
                        help="JSON report destination")
    parser.add_argument("--force", action="store_true",
                        help="replace an existing report explicitly")
    args = parser.parse_args()

    try:
        input_path = args.input.resolve()
        output_path = args.output.resolve()
        companion_paths = {
            Path(f"{input_path}.capture.json"),
            Path(f"{input_path}.json"),
        }
        if output_path == input_path or output_path in companion_paths:
            raise ValueError("output must not overwrite the input capture or its receipt/metadata")
        if output_path.exists() and not args.force:
            raise ValueError("output exists; pass --force to replace it")
        report = analyze_capture_welch(
            input_path, args.sample_rate_hz,
            segment_length=args.segment_length, overlap=args.overlap,
            nfft=args.nfft, window=args.window,
            remove_segment_mean=args.remove_segment_mean,
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8", newline="\n",
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": report["result"],
        "scientific_disposition": report["scientific_disposition"],
        "sample_count": report["input"]["sample_count"],
        "segment_count": report["transform"]["segment_count"],
        "nfft": report["transform"]["nfft"],
        "bin_width_hz": report["transform"]["bin_width_hz"],
        "integrated_power_input_units2": report["transform"]["integrated_power_input_units2"],
        "output": str(output_path),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

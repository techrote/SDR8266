#!/usr/bin/env python3
"""Write a descriptive Hann spectrum from a validated finite RAW32 capture."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_spectrum import analyze_raw32_spectrum  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path,
                        help="integrity-validated .raw32 with adjacent capture receipt")
    parser.add_argument("--output", type=Path, required=True,
                        help="JSON spectrum report destination")
    parser.add_argument("--sample-rate-hz", type=float,
                        help="explicit frequency-axis scale; not independently calibrated")
    parser.add_argument("--retain-dc", action="store_true",
                        help="keep the record mean in the displayed spectrum (default removes it)")
    parser.add_argument("--force", action="store_true",
                        help="replace an existing report explicitly")
    args = parser.parse_args()

    try:
        input_path = args.input.resolve()
        output_path = args.output.resolve()
        receipt_path = Path(f"{input_path}.capture.json")
        if output_path in {input_path, receipt_path}:
            raise ValueError("output must not overwrite the RAW32 payload or its receipt")
        if output_path.exists() and not args.force:
            raise ValueError("output exists; pass --force to replace it")
        report = analyze_raw32_spectrum(
            input_path, sample_rate_hz=args.sample_rate_hz,
            remove_mean=not args.retain_dc)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                               encoding="utf-8", newline="\n")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": report["result"],
        "scientific_disposition": report["scientific_disposition"],
        "sample_count": report["input"]["sample_count"],
        "bin_spacing_cycles_per_sample": report["transform"]["bin_spacing_cycles_per_sample"],
        "explicit_sample_rate_hz": report["transform"]["explicit_sample_rate_hz"],
        "displayed_spectrum_status": report["display_summary"]["displayed_spectrum_status"],
        "displayed_spectrum_bin_count": report["display_summary"]["displayed_spectrum_bin_count"],
        "stored_spectrum_bin_count": report["display_summary"]["stored_spectrum_bin_count"],
        "windowed_ac_content": report["display_summary"]["windowed_ac_content"],
        "largest_displayed_bin": report["display_summary"]["largest_displayed_bin"],
        "output": str(output_path),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

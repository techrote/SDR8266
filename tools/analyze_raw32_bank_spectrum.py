#!/usr/bin/env python3
"""Write descriptive per-row spectra from a validated sparse RAW32 bank."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
from pathlib import Path
import sys
import subprocess
from datetime import datetime, timezone

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_bank_spectrum import analyze_raw32_bank_spectrum  # noqa: E402


def _sha256_text(path: Path) -> str:
    with path.open("r", encoding="utf-8", newline=None) as handle:
        content = handle.read()
    return hashlib.sha256(content.encode("utf-8")).hexdigest().upper()


def _analysis_provenance() -> dict[str, object]:
    reference = ROOT / "tests" / "test_raw32_bank_spectrum.py"
    module = ROOT / "python" / "sdr8266" / "raw32_bank_spectrum.py"
    tool = Path(__file__).resolve()
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
        capture_output=True, text=True).stdout.strip()
    return {
        "analysis_utc": datetime.now(timezone.utc).isoformat(),
        "repository_head": head,
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "source_hash_semantics": (
            "SHA-256 of UTF-8 text after CRLF and CR newlines are normalized to LF"),
        "source_sha256": {
            "tool": _sha256_text(tool),
            "analysis_module": _sha256_text(module),
            "independent_direct_dft_test": _sha256_text(reference),
        },
        "independent_reference": (
            "test module compares per-row Hann FFT amplitudes and averaged bin powers "
            "with a direct complex DFT implemented with Python math and complex arithmetic"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--payload", type=Path, required=True,
                        help="saved .raw32 32x64 bank payload")
    parser.add_argument("--sidecar", type=Path, required=True,
                        help="completed .bank.json acquisition receipt")
    parser.add_argument("--metadata", type=Path,
                        help="binary .metadata.bin path; defaults beside the payload")
    parser.add_argument("--output", type=Path, required=True,
                        help="new JSON spectrum report; existing files are preserved")
    parser.add_argument("--retain-row-means", action="store_true",
                        help="retain each row mean in its spectrum (default removes each row mean)")
    args = parser.parse_args()

    try:
        payload_path = args.payload.resolve()
        sidecar_path = args.sidecar.resolve()
        metadata_path = (args.metadata.resolve() if args.metadata is not None else
                         payload_path.with_suffix(".metadata.bin"))
        output_path = args.output.resolve()
        if output_path in {payload_path, sidecar_path, metadata_path}:
            raise ValueError("output must not overwrite a bank input")
        report = analyze_raw32_bank_spectrum(
            payload_path, sidecar_path, metadata_path,
            remove_row_mean=not args.retain_row_means)
        report["analysis_provenance"] = _analysis_provenance()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    print(json.dumps({
        "result": report["result"],
        "scientific_disposition": report["scientific_disposition"],
        "rows": report["bank"]["rows"],
        "samples_per_row": report["bank"]["samples_per_row"],
        "rows_concatenated": report["bank"]["rows_concatenated"],
        "bin_spacing_cycles_per_sample": report["transform"][
            "bin_spacing_cycles_per_sample"],
        "zero_spectrum_rows": report["variation_across_rows"][
            "rows_with_zero_mean_removed_spectrum"],
        "output": str(output_path),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

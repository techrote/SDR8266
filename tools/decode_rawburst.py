#!/usr/bin/env python3
"""Convert a packed ESP8266 raw-I/Q burst payload to replayable CF32."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266.formats import write_cf32
from sdr8266.rawburst import decode_raw_burst


SOURCE_REVISION = "6f50a340946980ca5411afb172490515c110f8dd"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def convert(input_path: Path, output_path: Path, encoding: str,
            sample_count: int, sample_rate_hz: float,
            receipt_path: Path | None = None) -> dict[str, Any]:
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be finite and positive")
    raw = input_path.read_bytes()
    iq, decode = decode_raw_burst(raw, sample_count, encoding)
    out, sidecar = write_cf32(output_path, iq, sample_rate_hz, {
        "claim_class": "NATIVE-EXECUTED",
        "capture_mode": "finite raw-burst replay",
        "source_sample_format": f"ESPBoOm8266 {encoding.upper()} signed-10 A/B words",
        "source_reference_revision": SOURCE_REVISION,
        "sample_representation": "I=A/512, Q=-B/512; dimensionless linear codes, not calibrated RF amplitude",
        "complex_convention": "A - jB",
        "sample_rate_basis": "explicit converter input; not measured by this decoder",
        "gap_count": None,
        "dropped_samples": None,
        "continuity_status": "unknown outside this finite payload; sample clock and inter-burst gaps are not encoded",
        "decode": decode,
    })
    magnitude = abs(iq)
    result: dict[str, Any] = {
        "mission": "SDR8266-RX-001",
        "claim_class": "NATIVE-EXECUTED",
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "input_file": input_path.as_posix(),
        "input_bytes": len(raw),
        "input_sha256": _sha256(input_path),
        "encoding": encoding,
        "source_reference_revision": SOURCE_REVISION,
        "sample_count": int(iq.size),
        "sample_rate_hz_user_supplied": float(sample_rate_hz),
        "sample_rate_is_physical_measurement": False,
        "complex_convention": "A - jB",
        "normalization": "signed-10-bit component codes divided by 512; dimensionless and uncalibrated",
        "magnitude_rms": float(math.sqrt(float((magnitude * magnitude).mean()))),
        "magnitude_peak": float(magnitude.max()),
        "output_file": out.as_posix(),
        "output_bytes": out.stat().st_size,
        "output_sha256": _sha256(out),
        "output_metadata_file": sidecar.as_posix(),
        "output_metadata_sha256": _sha256(sidecar),
        "scope": "Host-only binary format conversion. No board, RF capture, frequency calibration, or continuity claim.",
    }
    if receipt_path is None:
        receipt_path = output_path.with_suffix(output_path.suffix + ".conversion.json")
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
    result["receipt_file"] = receipt_path.as_posix()
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--encoding", choices=("raw32", "cap20"), required=True)
    parser.add_argument("--samples", type=int, required=True)
    parser.add_argument("--sample-rate-hz", type=float, required=True,
                        help="explicit replay rate; the converter does not measure the capture clock")
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    try:
        result = convert(args.input, args.output, args.encoding, args.samples,
                         args.sample_rate_hz, args.receipt)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

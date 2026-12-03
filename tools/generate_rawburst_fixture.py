#!/usr/bin/env python3
"""Generate a deterministic integer-I/Q tone in raw32 and CAP20 burst forms."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
from pathlib import Path

import numpy as np


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def generate(output_dir: Path, sample_count: int = 256) -> dict[str, object]:
    if not 1 <= sample_count <= 2048:
        raise ValueError("sample_count must be from 1 to 2048")
    output_dir.mkdir(parents=True, exist_ok=True)
    index = np.arange(sample_count, dtype=np.float64)
    tone_hz = 128_000.0
    sample_rate_hz = 2_048_000.0
    phase = 2.0 * math.pi * tone_hz * index / sample_rate_hz
    a = np.rint(240.0 * np.cos(phase)).astype(np.int16)
    q = np.rint(240.0 * np.sin(phase)).astype(np.int16)
    b = -q
    words = [((int(bi) & 0x3FF) << 10) | (int(ai) & 0x3FF)
             for ai, bi in zip(a, b, strict=True)]
    raw = b"".join(struct.pack("<I", word) for word in words)
    packed_value = sum((word & 0xFFFFF) << (20 * i) for i, word in enumerate(words))
    compact = packed_value.to_bytes((20 * sample_count + 7) // 8, "little")
    raw_path = output_dir / f"tone-128khz-{sample_count}.raw32"
    cap_path = output_dir / f"tone-128khz-{sample_count}.cap20"
    raw_path.write_bytes(raw)
    cap_path.write_bytes(compact)
    receipt = {
        "claim_class": "DERIVED/SIMULATED",
        "result": "PASS",
        "fixture": "original 128 kHz complex tone quantized to signed 10-bit A/B codes",
        "sample_count": sample_count,
        "sample_rate_hz": sample_rate_hz,
        "tone_hz": tone_hz,
        "tone_amplitude_codes": 240,
        "complex_convention": "A - jB",
        "representations": {
            "raw32": {"file": raw_path.name, "bytes": len(raw), "sha256": _sha256(raw_path)},
            "cap20": {"file": cap_path.name, "bytes": len(compact), "sha256": _sha256(cap_path)},
        },
        "scope": "Synthetic host fixture only; no ESP8266, capture engine, RF front end or transmission was used.",
    }
    receipt_path = output_dir / "fixture.json"
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
    receipt["receipt_file"] = receipt_path.name
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=256)
    args = parser.parse_args()
    try:
        result = generate(args.output_dir, args.samples)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Generate a deterministic, CRC-framed complex tone in raw IQS1 format."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
from typing import Sequence
import zlib

IQS_HEADER = struct.Struct("<4sIQHBBHBB")
MAX_PAYLOAD_BYTES = 1024
DEFAULT_AMPLITUDE = {4: 5, 8: 80, 16: 10_000}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def build_iqs1_tone(
    *,
    bits: int = 4,
    sample_count: int = 4096,
    tone_bin: int = 17,
    fft_size: int = 256,
    amplitude: int | None = None,
    input_rate_hz: int = 16_000_000,
    decimation: int = 64,
    gain: int = 73,
) -> tuple[bytes, dict]:
    if bits not in (4, 8, 16):
        raise ValueError("bits must be 4, 8, or 16")
    if sample_count <= 0 or sample_count > 10_000_000:
        raise ValueError("sample_count must be in 1..10,000,000")
    if fft_size < 64 or fft_size & (fft_size - 1):
        raise ValueError("fft_size must be a power of two >= 64")
    if not 0 < tone_bin < fft_size // 2:
        raise ValueError("tone_bin must be strictly between DC and Nyquist")
    if not 64 <= decimation <= 1024 or decimation & (decimation - 1):
        raise ValueError("decimation must be a power of two from 64 through 1024")
    if not 0 < input_rate_hz <= 0xFFFFFFFF or input_rate_hz % decimation:
        raise ValueError("input rate must be a positive uint32 divisible by decimation")
    if not 0 <= gain <= 255:
        raise ValueError("gain metadata must be in 0..255")
    if amplitude is None:
        amplitude = DEFAULT_AMPLITUDE[bits]
    maximum_code = (1 << (bits - 1)) - 1
    if not 1 <= amplitude <= maximum_code:
        raise ValueError(f"amplitude must be in 1..{maximum_code} for {bits}-bit components")

    shift = max(0, 15 - bits)
    payload_bytes_per_pair = bits // 4
    pairs_per_frame = MAX_PAYLOAD_BYTES // payload_bytes_per_pair
    sample_rate_hz = input_rate_hz // decimation
    stream = bytearray()
    sample_index = 0
    sequence = 0
    while sample_index < sample_count:
        count = min(pairs_per_frame, sample_count - sample_index)
        payload = bytearray()
        for index in range(sample_index, sample_index + count):
            phase = 2.0 * math.pi * tone_bin * index / fft_size
            i = round(amplitude * math.cos(phase))
            q = round(amplitude * math.sin(phase))
            if bits == 4:
                payload.append((i & 0x0F) | ((q & 0x0F) << 4))
            elif bits == 8:
                payload.extend((i & 0xFF, q & 0xFF))
            else:
                payload.extend(struct.pack("<hh", i, q))
        header = IQS_HEADER.pack(
            b"IQS1", sequence, sample_index, count, bits, 0, decimation, gain, shift,
        )
        frame = header + payload
        stream.extend(frame)
        stream.extend(struct.pack("<I", zlib.crc32(frame) & 0xFFFFFFFF))
        sample_index += count
        sequence += 1

    raw = bytes(stream)
    receipt = {
        "schema": "s3-iqs1-synthetic-tone/1",
        "source_class": "synthetic; no hardware or RF",
        "component_bits": bits,
        "sample_count": sample_count,
        "frame_count": sequence,
        "input_rate_hz": input_rate_hz,
        "decimation": decimation,
        "configured_complex_sample_rate_hz": sample_rate_hz,
        "shift": shift,
        "gain_metadata": gain,
        "tone_fft_size": fft_size,
        "tone_bin": tone_bin,
        "tone_frequency_hz": tone_bin * sample_rate_hz / fft_size,
        "tone_amplitude_codes": amplitude,
        "iqs1_bytes": len(raw),
        "iqs1_sha256": sha256(raw),
        "iqs1_encoding": (
            "signed I/Q; 4-bit I in low nibble and Q in high nibble"
            if bits == 4 else "signed interleaved I then Q; little-endian components"
        ),
    }
    return raw, receipt


def write_fixture(output: Path, *, force: bool = False,
                  **settings: int | None) -> tuple[Path, Path]:
    raw, receipt = build_iqs1_tone(**settings)
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt_path = output.with_suffix(output.suffix + ".json")
    if not force and (output.exists() or receipt_path.exists()):
        raise FileExistsError("fixture output already exists; pass --force to replace it")
    output.write_bytes(raw)
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return output, receipt_path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="destination .iqs file")
    parser.add_argument("--bits", type=int, choices=(4, 8, 16), default=4)
    parser.add_argument("--sample-count", type=int, default=4096)
    parser.add_argument("--tone-bin", type=int, default=17)
    parser.add_argument("--fft-size", type=int, default=256)
    parser.add_argument("--amplitude", type=int,
                        help="peak component code (defaults to 5/80/10000 for 4/8/16 bits)")
    parser.add_argument("--input-rate-hz", type=int, default=16_000_000)
    parser.add_argument("--decimation", type=int, default=64)
    parser.add_argument("--force", action="store_true", help="replace existing fixture and receipt")
    args = parser.parse_args(argv)
    try:
        paths = write_fixture(
            args.output,
            bits=args.bits,
            sample_count=args.sample_count,
            tone_bin=args.tone_bin,
            fft_size=args.fft_size,
            amplitude=args.amplitude,
            input_rate_hz=args.input_rate_hz,
            decimation=args.decimation,
            force=args.force,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    for path in paths:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

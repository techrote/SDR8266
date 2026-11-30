"""Bit-exact host reference for the radio-disabled S3 FIR specimen."""

from __future__ import annotations

import math
import struct
import zlib

SAMPLES = 256
TAPS_FLOAT = (
    0.00311301068, 0.00356453967, -0.00282061287, -0.0219401094,
    -0.03296522, 0.0094802757, 0.124059175, 0.258210342,
    0.318597199, 0.258210342, 0.124059175, 0.0094802757,
    -0.03296522, -0.0219401094, -0.00282061287, 0.00356453967,
    0.00311301068,
)
TAPS_Q15 = (102, 117, -92, -719, -1080, 311, 4065, 8461, 10440,
            8461, 4065, 311, -1080, -719, -92, 117, 102)


def f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def trunc_div(numerator: int, denominator: int) -> int:
    return numerator // denominator if numerator >= 0 else -((-numerator) // denominator)


def fixture() -> tuple[list[int], list[float]]:
    q15 = [0] * 16
    state = 0x8266
    for _ in range(SAMPLES):
        state = (state * 1664525 + 1013904223) & 0xFFFFFFFF
        raw = (state >> 16) & 0xFFFF
        if raw >= 0x8000:
            raw -= 0x10000
        q15.append(trunc_div(raw * 3, 8))
    return q15, [f32(sample / 32768.0) for sample in q15]


def run() -> dict[str, object]:
    q15_input, float_input = fixture()
    float_output: list[float] = []
    q15_output: list[int] = []
    for index in range(SAMPLES):
        acc = f32(0.0)
        for tap, coefficient in enumerate(TAPS_FLOAT):
            product = f32(float_input[16 + index - tap] * f32(coefficient))
            acc = f32(acc + product)
        float_output.append(acc)

        accumulator = 0
        for tap, coefficient in enumerate(TAPS_Q15):
            accumulator += q15_input[16 + index - tap] * coefficient
        rounded = accumulator + 16384 if accumulator >= 0 else accumulator - 16384
        q15_output.append(trunc_div(rounded, 32768))

    squared_error = f32(0.0)
    peak_error = f32(0.0)
    for float_value, fixed_value in zip(float_output, q15_output, strict=True):
        error = f32(float_value - f32(fixed_value / 32768.0))
        squared_error = f32(squared_error + f32(error * error))
        peak_error = max(peak_error, abs(error))
    rms_error_lsb = f32(f32(math.sqrt(f32(squared_error / f32(SAMPLES)))) * f32(32768.0))
    peak_error_lsb = f32(peak_error * f32(32768.0))

    input_bytes = struct.pack("<272h", *q15_input)
    float_bytes = struct.pack("<256f", *float_output)
    q15_bytes = struct.pack("<256h", *q15_output)
    return {
        "input_crc32": f"{zlib.crc32(input_bytes):08x}",
        "float_output_crc32": f"{zlib.crc32(float_bytes):08x}",
        "q15_output_crc32": f"{zlib.crc32(q15_bytes):08x}",
        "error_rms_micro_lsb": int(rms_error_lsb * 1_000_000.0 + 0.5),
        "error_peak_micro_lsb": int(peak_error_lsb * 1_000_000.0 + 0.5),
    }

\n
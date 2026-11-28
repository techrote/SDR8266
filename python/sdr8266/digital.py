"""Offline BPSK frame experiment with a deterministic channel oracle."""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

import numpy as np

from .dsp import add_awgn

MAGIC = b"S26D"
PREAMBLE = bytes.fromhex("d391")
HEADER = struct.Struct("<4sIH")
CRC = struct.Struct("<I")


@dataclass(frozen=True)
class DecodeResult:
    sequence: int | None
    payload: bytes | None
    bit_errors: int
    frame_valid: bool
    sample_offset: int


def _bits(data: bytes) -> np.ndarray:
    return np.unpackbits(np.frombuffer(data, dtype=np.uint8), bitorder="big")


def encode_frame(payload: bytes, sequence: int, samples_per_symbol: int = 8,
                 sample_rate_hz: float = 24000.0) -> np.ndarray:
    if not 2 <= samples_per_symbol <= 128 or len(payload) > 65535:
        raise ValueError("invalid symbol rate or payload length")
    header = HEADER.pack(MAGIC, sequence & 0xFFFFFFFF, len(payload))
    body = header + payload
    packet = PREAMBLE + body + CRC.pack(zlib.crc32(body) & 0xFFFFFFFF)
    symbols = 2.0 * _bits(packet).astype(np.float64) - 1.0
    return np.repeat(symbols.astype(np.complex128), samples_per_symbol)


def channel(samples: np.ndarray, sample_rate_hz: float, snr_db: float = 30.0,
            cfo_hz: float = 0.0, phase_rad: float = 0.0,
            timing_offset_samples: int = 0, seed: int = 8266) -> np.ndarray:
    x = np.asarray(samples, dtype=np.complex128).reshape(-1)
    t = np.arange(x.size, dtype=np.float64) / sample_rate_hz
    shifted = x * np.exp(1j * (phase_rad + 2 * np.pi * cfo_hz * t))
    if timing_offset_samples > 0:
        shifted = np.concatenate((np.zeros(timing_offset_samples, dtype=np.complex128), shifted))
    return add_awgn(shifted, snr_db, seed)


def decode_frame(samples: np.ndarray, samples_per_symbol: int = 8,
                 max_timing_offset: int | None = None) -> DecodeResult:
    """Acquire preamble over bounded sample phase and recover one framed packet."""
    x = np.asarray(samples, dtype=np.complex128).reshape(-1)
    sps = samples_per_symbol
    if sps < 2 or x.size < sps * len(PREAMBLE) * 8:
        return DecodeResult(None, None, 0, False, 0)
    pre_bits = _bits(PREAMBLE)
    offsets = range(min(sps, max_timing_offset if max_timing_offset is not None else sps))
    best: tuple[float, int, complex] | None = None
    for offset in offsets:
        symbol_count = (x.size - offset) // sps
        if symbol_count < pre_bits.size:
            continue
        # Rectangular matched integrate-and-dump. Remove phase with the known preamble.
        soft = np.array([np.mean(x[offset + i * sps:offset + (i + 1) * sps])
                         for i in range(symbol_count)])
        pre_symbols = 2.0 * pre_bits - 1.0
        correlations = np.convolve(soft, pre_symbols[::-1], mode="valid") / pre_bits.size
        index = int(np.argmax(np.abs(correlations)))
        score = float(abs(correlations[index]))
        if best is None or score > best[0]:
            best = (score, offset + index * sps, correlations[index])
    if best is None:
        return DecodeResult(None, None, 0, False, 0)
    _, start_sample, _phase_reference = best
    symbol_values = []
    for symbol_start in range(start_sample, x.size, sps):
        block = x[symbol_start:symbol_start + sps]
        if block.size < sps:
            break
        symbol_values.append(np.mean(block))
    soft = np.asarray(symbol_values, dtype=np.complex128)
    # The known preamble resolves the BPSK phase/polarity ambiguity.
    pre_count = pre_bits.size
    if soft.size < pre_count + 8 * (HEADER.size + CRC.size):
        return DecodeResult(None, None, 0, False, start_sample)
    estimated_phase = np.angle(np.sum(soft[:pre_count] * (2.0 * pre_bits - 1.0)))
    corrected = soft * np.exp(-1j * estimated_phase)
    bits = (corrected.real >= 0).astype(np.uint8)
    pre_errors = int(np.count_nonzero(bits[:pre_count] != pre_bits))
    packet_bits = bits[pre_count:]
    packet_bytes_count = packet_bits.size // 8
    packet = np.packbits(packet_bits[:packet_bytes_count * 8], bitorder="big").tobytes()
    if len(packet) < HEADER.size + CRC.size:
        return DecodeResult(None, None, pre_errors, False, start_sample)
    magic, sequence, length = HEADER.unpack_from(packet)
    total = HEADER.size + length + CRC.size
    if magic != MAGIC or len(packet) < total:
        return DecodeResult(sequence if magic == MAGIC else None, None, pre_errors, False, start_sample)
    body = packet[:HEADER.size + length]
    expected_crc = CRC.unpack_from(packet, HEADER.size + length)[0]
    actual_crc = zlib.crc32(body) & 0xFFFFFFFF
    return DecodeResult(sequence, body[HEADER.size:], pre_errors,
                        expected_crc == actual_crc, start_sample)

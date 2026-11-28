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
_MIN_SYNC_COHERENCE = 0.5
_SYNC_SCORE_TIE_TOLERANCE = 1e-5


@dataclass(frozen=True)
class DecodeResult:
    sequence: int | None
    payload: bytes | None
    bit_errors: int
    frame_valid: bool
    sample_offset: int
    # Carrier offset normalized to cycles per BPSK symbol.  This form does not
    # assume a sample clock; callers can convert it to Hz using their measured
    # sample rate and samples_per_symbol.
    cfo_cycles_per_symbol: float = 0.0


def _bits(data: bytes) -> np.ndarray:
    return np.unpackbits(np.frombuffer(data, dtype=np.uint8), bitorder="big")


def _refine_cfo_cycles_per_symbol(observed: np.ndarray, expected_symbols: np.ndarray,
                                 coarse_cfo: float) -> float:
    """Refine CFO across a decoded frame whose CRC verifies its known symbols."""
    count = min(observed.size, expected_symbols.size)
    if count < 2:
        return coarse_cfo
    indices = np.arange(count, dtype=np.float64)
    corrected = (observed[:count] * expected_symbols[:count]
                 * np.exp(-2j * np.pi * coarse_cfo * indices))
    phase = np.unwrap(np.angle(corrected))
    weights = np.abs(corrected) ** 2
    weight_sum = float(np.sum(weights))
    if not np.isfinite(weight_sum) or weight_sum <= np.finfo(float).tiny:
        return coarse_cfo
    mean_index = float(np.sum(weights * indices) / weight_sum)
    mean_phase = float(np.sum(weights * phase) / weight_sum)
    centered_index = indices - mean_index
    denominator = float(np.sum(weights * centered_index ** 2))
    if not np.isfinite(denominator) or denominator <= np.finfo(float).tiny:
        return coarse_cfo
    residual_slope = float(np.sum(weights * centered_index * (phase - mean_phase))
                           / denominator)
    refined = coarse_cfo + residual_slope / (2.0 * np.pi)
    return refined if np.isfinite(refined) else coarse_cfo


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
                 max_timing_offset: int | None = None,
                 max_cfo_cycles_per_symbol: float = 0.25) -> DecodeResult:
    """Acquire and decode one BPSK frame with bounded preamble-based CFO correction.

    The phase slope across the known, polarity-wiped preamble estimates CFO
    modulo one cycle per symbol. Acquisition is restricted to
    ``max_cfo_cycles_per_symbol`` (which must be below the +/-0.5-symbol-rate
    ambiguity limit). Pass zero to disable CFO search and correction.
    """
    if (not isinstance(samples_per_symbol, int) or isinstance(samples_per_symbol, bool)
            or not 2 <= samples_per_symbol <= 128):
        raise ValueError("samples per symbol must be an integer in 2..128")
    sps = samples_per_symbol
    if (max_timing_offset is not None
            and (not isinstance(max_timing_offset, int) or isinstance(max_timing_offset, bool)
                 or not 1 <= max_timing_offset <= sps)):
        raise ValueError("max timing offset must be an integer in 1..samples_per_symbol")
    if (isinstance(max_cfo_cycles_per_symbol, bool)
            or not isinstance(max_cfo_cycles_per_symbol,
                              (int, float, np.integer, np.floating))
            or not np.isfinite(max_cfo_cycles_per_symbol)
            or max_cfo_cycles_per_symbol < 0.0
            or max_cfo_cycles_per_symbol >= 0.5):
        raise ValueError("max CFO must be finite and in [0, 0.5) cycles/symbol")
    x = np.asarray(samples, dtype=np.complex128).reshape(-1)
    if not np.all(np.isfinite(x)):
        raise ValueError("input samples must be finite")
    if x.size < sps * len(PREAMBLE) * 8:
        return DecodeResult(None, None, 0, False, 0)

    pre_bits = _bits(PREAMBLE)
    pre_symbols = 2.0 * pre_bits - 1.0
    offsets = range(min(sps, max_timing_offset if max_timing_offset is not None else sps))
    candidates: list[tuple[float, int, float]] = []
    for offset in offsets:
        symbol_count = (x.size - offset) // sps
        if symbol_count < pre_bits.size:
            continue
        # Rectangular matched integrate-and-dump, one sample phase at a time.
        usable = x[offset:offset + symbol_count * sps]
        soft = usable.reshape(symbol_count, sps).mean(axis=1)
        if max_cfo_cycles_per_symbol == 0.0:
            # Normalize by observed window magnitude so a later high-amplitude
            # payload pattern cannot outrank a true, lower-amplitude preamble.
            windows = np.lib.stride_tricks.sliding_window_view(soft, pre_bits.size)
            correlations = np.mean(windows * pre_symbols, axis=1)
            scale = np.mean(np.abs(windows), axis=1)
            scores = np.abs(correlations) / np.maximum(scale, np.finfo(float).tiny)
            peak_score = float(np.max(scores))
            index = int(np.flatnonzero(scores >= peak_score - _SYNC_SCORE_TIE_TOLERANCE)[0])
            score = float(scores[index])
            cfo = 0.0
        else:
            windows = np.lib.stride_tricks.sliding_window_view(soft, pre_bits.size)
            wiped = windows * pre_symbols
            # Correct preamble hypotheses leave a linear phase progression
            # after wiping BPSK polarity. Fit its slope over all preamble
            # symbols; unlike adjacent-pair averaging, the fit suppresses
            # small-CFO noise enough to preserve the legacy near-zero case.
            phase = np.unwrap(np.angle(wiped), axis=1)
            symbol_indices = np.arange(pre_bits.size, dtype=np.float64)
            centered_indices = symbol_indices - np.mean(symbol_indices)
            phase_centered = phase - np.mean(phase, axis=1, keepdims=True)
            phase_step = (np.sum(phase_centered * centered_indices[None, :], axis=1)
                          / np.sum(centered_indices ** 2))
            cfo_candidates = phase_step / (2.0 * np.pi)
            allowed = np.abs(cfo_candidates) <= max_cfo_cycles_per_symbol + 1e-12
            if not np.any(allowed):
                continue
            de_rotator = np.exp(-1j * phase_step[:, None] * symbol_indices[None, :])
            scale = np.mean(np.abs(windows), axis=1)
            scores = np.abs(np.mean(wiped * de_rotator, axis=1))
            scores /= np.maximum(scale, np.finfo(float).tiny)
            scores[~allowed] = -np.inf
            peak_score = float(np.max(scores))
            index = int(np.flatnonzero(scores >= peak_score - _SYNC_SCORE_TIE_TOLERANCE)[0])
            score = float(scores[index])
            cfo = float(cfo_candidates[index])
        candidates.append((score, offset + index * sps, cfo))
    if not candidates:
        return DecodeResult(None, None, 0, False, 0)
    peak_score = max(candidate[0] for candidate in candidates)
    if peak_score < _MIN_SYNC_COHERENCE:
        start_sample = max(candidates, key=lambda candidate: candidate[0])[1]
        estimated_cfo = max(candidates, key=lambda candidate: candidate[0])[2]
        return DecodeResult(None, None, 0, False, start_sample, estimated_cfo)
    # An exact preamble may also occur later in the payload. Treat scores
    # within the small noise tolerance as equal and choose the earliest match
    # instead of letting a tiny amplitude fluctuation shift frame origin.
    near_peak = [candidate for candidate in candidates
                 if candidate[0] >= peak_score - _SYNC_SCORE_TIE_TOLERANCE]
    _, start_sample, estimated_cfo = min(near_peak, key=lambda candidate: candidate[1])
    symbol_values = []
    for symbol_start in range(start_sample, x.size, sps):
        block = x[symbol_start:symbol_start + sps]
        if block.size < sps:
            break
        symbol_values.append(np.mean(block))
    soft = np.asarray(symbol_values, dtype=np.complex128)
    # The known preamble resolves the BPSK phase/polarity ambiguity after CFO
    # correction, including a 180-degree phase reversal.
    pre_count = pre_bits.size
    if soft.size < pre_count + 8 * (HEADER.size + CRC.size):
        return DecodeResult(None, None, 0, False, start_sample, estimated_cfo)
    symbol_indices = np.arange(soft.size, dtype=np.float64)
    cfo_corrected = soft * np.exp(-2j * np.pi * estimated_cfo * symbol_indices)
    estimated_phase = np.angle(np.sum(cfo_corrected[:pre_count] * pre_symbols))
    corrected = cfo_corrected * np.exp(-1j * estimated_phase)
    bits = (corrected.real >= 0).astype(np.uint8)
    pre_errors = int(np.count_nonzero(bits[:pre_count] != pre_bits))
    packet_bits = bits[pre_count:]
    packet_bytes_count = packet_bits.size // 8
    packet = np.packbits(packet_bits[:packet_bytes_count * 8], bitorder="big").tobytes()
    if len(packet) < HEADER.size + CRC.size:
        return DecodeResult(None, None, pre_errors, False, start_sample, estimated_cfo)
    magic, sequence, length = HEADER.unpack_from(packet)
    total = HEADER.size + length + CRC.size
    if magic != MAGIC or len(packet) < total:
        return DecodeResult(sequence if magic == MAGIC else None, None, pre_errors,
                            False, start_sample, estimated_cfo)
    body = packet[:HEADER.size + length]
    expected_crc = CRC.unpack_from(packet, HEADER.size + length)[0]
    actual_crc = zlib.crc32(body) & 0xFFFFFFFF
    frame_valid = expected_crc == actual_crc
    if frame_valid and max_cfo_cycles_per_symbol > 0.0:
        # The CRC-valid bytes reveal every BPSK symbol in the frame. Use this
        # longer coherent observation to refine the short-preamble estimate.
        # Keep the preamble estimate when the decoded frame is invalid because
        # corrupted payload decisions must not become their own oracle.
        expected_symbols = (2.0 * _bits(PREAMBLE + packet[:total]).astype(np.float64) - 1.0)
        refined_cfo = _refine_cfo_cycles_per_symbol(soft, expected_symbols,
                                                    estimated_cfo)
        if abs(refined_cfo) <= max_cfo_cycles_per_symbol + 1e-12:
            estimated_cfo = refined_cfo
    return DecodeResult(sequence, body[HEADER.size:], pre_errors,
                        frame_valid, start_sample, estimated_cfo)

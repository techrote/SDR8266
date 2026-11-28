"""Bounded, MSB-first one-bit encoders and explicit reconstruction models.

No function in this module controls hardware. Levels are normalized *digital*
duty fractions, not volts. Sigma-delta retains its integrator between calls.
"""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np

MAX_SAMPLES = 8_000_000
ENCODERS = ("pwm", "pdm", "sigma-delta")


def _levels(values) -> np.ndarray:
    a = np.asarray(values, dtype=np.float64)
    if a.ndim != 1 or not 0 < a.size <= MAX_SAMPLES:
        raise ValueError(f"levels must contain 1..{MAX_SAMPLES} samples")
    if not np.isfinite(a).all() or np.any(a < 0) or np.any(a > 1):
        raise ValueError("levels must be finite normalized values in [0, 1]")
    return a


def _word_bits(word_bits: int) -> int:
    if isinstance(word_bits, bool) or word_bits not in (8, 16, 32):
        raise ValueError("word_bits must be 8, 16 or 32")
    return word_bits


def pack_bits(bits) -> np.ndarray:
    a = np.asarray(bits)
    if a.ndim != 1 or not 0 < a.size <= MAX_SAMPLES:
        raise ValueError("bits must be a nonempty bounded vector")
    if not np.isin(a, [0, 1]).all():
        raise ValueError("bits must contain only zero and one")
    return np.packbits(a.astype(np.uint8), bitorder="big")


def unpack_bits(packed, bit_count: int | None = None) -> np.ndarray:
    if isinstance(packed, (bytes, bytearray, memoryview)):
        a = np.frombuffer(packed, dtype=np.uint8)
    else:
        a = np.asarray(packed)
        if a.dtype != np.uint8 or a.ndim != 1:
            raise ValueError("packed input must be a uint8 vector or bytes")
    if bit_count is None:
        bit_count = int(a.size * 8)
    if isinstance(bit_count, bool) or not isinstance(bit_count, (int, np.integer)):
        raise ValueError("bit_count must be an integer")
    if not 0 < bit_count <= MAX_SAMPLES or a.size != (bit_count + 7) // 8:
        raise ValueError("packed length does not match bounded bit_count")
    padding = 8 * a.size - bit_count
    if padding and (int(a[-1]) & ((1 << padding) - 1)):
        raise ValueError("nonzero padding bits")
    return np.unpackbits(a, bitorder="big", count=int(bit_count))


@dataclass
class EncoderState:
    """A fractional first-order sigma-delta integrator in [0, 1)."""

    residual: float = 0.0

    def validate(self):
        if not np.isfinite(self.residual) or not 0 <= self.residual < 1:
            raise ValueError("invalid encoder residual")


def encode_bits(levels, method="sigma-delta", word_bits=8,
                state: EncoderState | None = None) -> np.ndarray:
    a = _levels(levels)
    _word_bits(word_bits)
    if method not in ENCODERS:
        raise ValueError(f"unknown encoder {method!r}; choose {ENCODERS}")
    if method == "sigma-delta":
        state = state if state is not None else EncoderState()
        state.validate()
        # Cumulative-area quantization is the analytic equivalent of the
        # first-order unipolar error accumulator. No per-pattern reset.
        integrated = np.cumsum(a, dtype=np.float64) + state.residual
        quantized = np.floor(integrated)
        before = np.concatenate(([0.0], quantized[:-1]))
        bits = (quantized - before).astype(np.uint8)
        state.residual = float(integrated[-1] - quantized[-1])
        return bits
    # PWM and dictionary PDM intentionally quantize each word independently.
    # A short final word is calculated at its actual length, not padded levels.
    bits = np.empty(a.size, dtype=np.uint8)
    full = a.size // word_bits
    if full:
        means = a[: full * word_bits].reshape(full, word_bits).mean(axis=1)
        counts = np.floor(means * word_bits + 0.5).astype(np.int64)
        j = np.arange(word_bits, dtype=np.int64)[None, :]
        if method == "pwm":
            words = j < counts[:, None]
        else:
            words = ((j + 1) * counts[:, None] // word_bits
                     != j * counts[:, None] // word_bits)
        bits[: full * word_bits] = words.reshape(-1)
    if full * word_bits < a.size:
        start = full * word_bits
        n = a.size - start
        count = int(np.floor(a[start:].mean() * n + 0.5))
        j = np.arange(n)
        bits[start:] = (j < count) if method == "pwm" else (
            (j + 1) * count // n != j * count // n)
    return bits


def encode_levels(levels, method="sigma-delta", word_bits=8,
                  state: EncoderState | None = None) -> np.ndarray:
    """Encode one level per output bit, MSB first; trailing byte bits are zero."""
    return np.packbits(encode_bits(levels, method, word_bits, state), bitorder="big")


def moving_average(values, window=16) -> np.ndarray:
    """Centered rectangular low-pass, edge-extended; no undocumented RC model."""
    a = np.asarray(values, dtype=np.float64)
    if a.ndim != 1 or not 0 < a.size <= MAX_SAMPLES or not np.isfinite(a).all():
        raise ValueError("invalid reconstruction samples")
    if isinstance(window, bool) or not isinstance(window, (int, np.integer)) or not 1 <= window <= 4096:
        raise ValueError("window must be an integer in [1, 4096]")
    left = (window - 1) // 2
    right = window - 1 - left
    padded = np.pad(a, (left, right), mode="edge")
    integral = np.concatenate(([0.0], np.cumsum(padded, dtype=np.float64)))
    return (integral[window:] - integral[:-window]) / window


def reconstruct(packed, bit_count=None, window=16) -> np.ndarray:
    return moving_average(unpack_bits(packed, bit_count), window)


def pattern_dictionary(word_bits=8, *, optimize=False) -> np.ndarray:
    """One word per popcount, optionally rotate to reduce transition disparity.

    The optimization is finite exhaustive cyclic-phase search. Its objective is
    cumulative-area error after a preceding all-zero word, *not* a universal
    claim about an analogue load's spectrum. Every candidate preserves count.
    """
    n = _word_bits(word_bits)
    result = np.empty((n + 1, n), dtype=np.uint8)
    j = np.arange(n)
    for count in range(n + 1):
        word = (((j + 1) * count // n) != (j * count // n)).astype(np.uint8)
        if optimize and 0 < count < n:
            candidates = np.array([np.roll(word, s) for s in range(n)])
            area_error = np.cumsum(candidates - count / n, axis=1)
            score = np.square(area_error).sum(axis=1)
            word = candidates[int(np.argmin(score))]
        result[count] = word
    return result


def encode_sigma_delta2(levels) -> np.ndarray:
    """Experimental bounded second-order error-feedback model, max 262144 bits.

    Kept separate from the production baseline. It rejects overloaded levels
    and aborts if either state escapes its declared bound. The nonlinearity
    can exhibit idle tones; successful execution does not imply better audio.
    """
    a = _levels(levels)
    if a.size > 262144 or np.any(a < 0.05) or np.any(a > 0.95):
        raise ValueError("SD2 experiment requires <=262144 levels in [0.05,0.95]")
    e1 = e2 = 0.0
    bits = np.empty(a.size, dtype=np.uint8)
    for i, sample in enumerate(a):
        v = float(sample) + 2 * e1 - e2
        q = 1.0 if v >= 0.5 else 0.0
        e = v - q
        if abs(e) > 8:
            raise ValueError("second-order state exceeded experimental bound")
        bits[i] = int(q)
        e2, e1 = e1, e
    return np.packbits(bits, bitorder="big")

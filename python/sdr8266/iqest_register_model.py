"""Model the ESP8266 IQ_EST application's register-word conversion.

This module models the application arithmetic after three 32-bit register
reads under the pinned Xtensa GCC two's-complement/arithmetic-shift behavior.
It does not model the ROM producer, establish register meaning, or calibrate
the resulting codes.
"""

from __future__ import annotations

from dataclasses import dataclass
from operator import index as integer_index
from typing import Sequence


U32_MAX = (1 << 32) - 1
I16_MIN = -(1 << 15)
I16_MAX = (1 << 15) - 1
WINDOW_K_VALUES = frozenset(range(8, 13))
DECIMATION_VALUES = frozenset((1, 4, 16))
E4_OUTPUT_STRIDE = 4
MAX_OUTPUT_SAMPLES = 4096


@dataclass(frozen=True)
class RegisterModelResult:
    """Exact application-level outputs from input register bit patterns."""

    iq_i16: tuple[tuple[int, int], ...]
    e4_decimated_u32: tuple[int, ...]
    e4_series_u32: tuple[int, ...]
    e4_raw_count: int
    e4_raw_mean_u32: int
    e4_raw_min_u32: int
    e4_raw_max_u32: int


def _integer(value: object, field: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{field} must be an integer, not bool")
    try:
        return integer_index(value)
    except TypeError as exc:
        raise ValueError(f"{field} must be an integer") from exc


def _u32_words(words: Sequence[int], field: str) -> tuple[int, ...]:
    if isinstance(words, (str, bytes, bytearray)):
        raise ValueError(f"{field} must be a sequence of 32-bit words")
    try:
        values = tuple(_integer(word, f"{field}[{offset}]")
                       for offset, word in enumerate(words))
    except TypeError as exc:
        raise ValueError(f"{field} must be a sequence of 32-bit words") from exc
    for offset, word in enumerate(values):
        if not 0 <= word <= U32_MAX:
            raise ValueError(f"{field}[{offset}] is outside uint32 range")
    return values


def reinterpret_i32(word: int) -> int:
    """Interpret a uint32 register bit pattern as two's-complement int32."""
    value = _integer(word, "word")
    if not 0 <= value <= U32_MAX:
        raise ValueError("word is outside uint32 range")
    return value if value < (1 << 31) else value - (1 << 32)


def arithmetic_shift_i32(word: int, window_k: int) -> int:
    """Apply the target's arithmetic right shift to a uint32 register word."""
    k = _integer(window_k, "window_k")
    if not 0 <= k <= 31:
        raise ValueError("window_k must be between 0 and 31")
    return reinterpret_i32(word) >> k


def trunc_div(numerator: int, denominator: int) -> int:
    """Divide integers with C++ signed division's truncation toward zero."""
    n = _integer(numerator, "numerator")
    d = _integer(denominator, "denominator")
    if d <= 0:
        raise ValueError("denominator must be positive")
    magnitude = abs(n) // d
    return -magnitude if n < 0 else magnitude


def saturate_i16(value: int) -> int:
    """Clamp an integer to the signed 16-bit estimator record range."""
    number = _integer(value, "value")
    return min(I16_MAX, max(I16_MIN, number))


def normalize_i16_to_complex(i_values: Sequence[int],
                             q_values: Sequence[int]) -> tuple[complex, ...]:
    """Mirror the host's signed-code / 32768 complex normalization."""
    i_codes = tuple(_integer(value, f"i_values[{offset}]")
                    for offset, value in enumerate(i_values))
    q_codes = tuple(_integer(value, f"q_values[{offset}]")
                    for offset, value in enumerate(q_values))
    if len(i_codes) != len(q_codes):
        raise ValueError("I and Q code counts differ")
    for field, codes in (("I", i_codes), ("Q", q_codes)):
        if any(not I16_MIN <= value <= I16_MAX for value in codes):
            raise ValueError(f"{field} code is outside int16 range")
    return tuple(complex(i / 32768.0, q / 32768.0)
                 for i, q in zip(i_codes, q_codes))


def model_register_words(i_words: Sequence[int], q_words: Sequence[int],
                         e4_words: Sequence[int], window_k: int,
                         decimation: int) -> RegisterModelResult:
    """Model the direct IQ_EST register postprocessing in RX firmware.

    The firmware shifts each signed I/Q register word before averaging D
    windows. Signed average division truncates toward zero, then the result is
    clamped to int16. E4 uses unsigned words, averages D readings with floor
    division, and retains output records 0, 4, 8, ... for its sparse stream.
    """
    k = _integer(window_k, "window_k")
    d = _integer(decimation, "decimation")
    if k not in WINDOW_K_VALUES:
        raise ValueError("window_k must be one of 8, 9, 10, 11, or 12")
    if d not in DECIMATION_VALUES:
        raise ValueError("decimation must be one of 1, 4, or 16")

    i_raw = _u32_words(i_words, "i_words")
    q_raw = _u32_words(q_words, "q_words")
    e_raw = _u32_words(e4_words, "e4_words")
    if not i_raw or len(i_raw) != len(q_raw) or len(i_raw) != len(e_raw):
        raise ValueError("I, Q, and E4 input counts must match and be nonzero")
    if len(i_raw) % d:
        raise ValueError("raw register count must be divisible by decimation")
    output_count = len(i_raw) // d
    if output_count > MAX_OUTPUT_SAMPLES:
        raise ValueError("output count exceeds the firmware's 4096-sample limit")

    iq: list[tuple[int, int]] = []
    e4_groups: list[int] = []
    for start in range(0, len(i_raw), d):
        stop = start + d
        sum_i = sum(arithmetic_shift_i32(word, k)
                    for word in i_raw[start:stop])
        sum_q = sum(arithmetic_shift_i32(word, k)
                    for word in q_raw[start:stop])
        mean_i = saturate_i16(trunc_div(sum_i, d))
        mean_q = saturate_i16(trunc_div(sum_q, d))
        iq.append((mean_i, mean_q))
        # All E4 words are uint32, so the target's uint64 sum is nonnegative.
        # The enforced firmware sample limit keeps this sum below uint64 max.
        e4_groups.append(sum(e_raw[start:stop]) // d)

    return RegisterModelResult(
        iq_i16=tuple(iq),
        e4_decimated_u32=tuple(e4_groups),
        e4_series_u32=tuple(e4_groups[::E4_OUTPUT_STRIDE]),
        e4_raw_count=len(e_raw),
        e4_raw_mean_u32=sum(e_raw) // len(e_raw),
        e4_raw_min_u32=min(e_raw),
        e4_raw_max_u32=max(e_raw),
    )

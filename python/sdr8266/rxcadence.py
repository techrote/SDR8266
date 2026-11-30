"""Cycle-counter timing analysis for finite ESP8266 IQ_EST captures.

The IQ_EST record timestamp is an ESP8266 CPU CCOUNT value sampled by the
receiver firmware. This module describes the delivered timestamp cadence; it
does not interpret estimator output as raw ADC samples or infer RF acquisition
loss from a long timestamp interval.
"""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from .protocol import FrameParser, KIND_IQ_CF32


U32_MASK = (1 << 32) - 1
U32_HALF = 1 << 31
IQ_RECORD_DTYPE = np.dtype([("cycles", "<u4"), ("i", "<i2"), ("q", "<i2")])


def _unwrap_u32_cycles(cycles: Sequence[int] | np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    raw = np.asarray(cycles)
    if raw.ndim != 1 or raw.size < 2:
        raise ValueError("at least two one-dimensional cycle-counter samples are required")
    if not np.issubdtype(raw.dtype, np.integer) or np.issubdtype(raw.dtype, np.bool_):
        raise ValueError("cycle-counter samples must be integers")
    if np.any(raw < 0) or np.any(raw.astype(object) > U32_MASK):
        raise ValueError("cycle-counter samples must fit unsigned 32-bit values")

    words = raw.astype(np.uint64)
    deltas = ((words[1:] - words[:-1]) & U32_MASK).astype(np.uint64)
    if np.any(deltas == 0):
        raise ValueError("cycle-counter timestamps contain a duplicate")
    if np.any(deltas >= U32_HALF):
        raise ValueError("cycle-counter interval is ambiguous or moves backwards")
    if int(np.sum(deltas, dtype=np.uint64)) > np.iinfo(np.int64).max:
        raise ValueError("unwrapped cycle-counter span exceeds signed 64-bit range")

    unwrapped = np.empty(raw.size, dtype=np.int64)
    unwrapped[0] = 0
    unwrapped[1:] = np.cumsum(deltas, dtype=np.uint64).astype(np.int64)
    return words.astype(np.uint32), deltas


def analyze_iq_est_cadence(
    cycles: Sequence[int] | np.ndarray,
    cpu_mhz: float,
    *,
    relative_deviation_threshold: float = 0.10,
) -> dict[str, Any]:
    """Summarize IQ_EST CCOUNT intervals, wrap handling and timing residuals.

    Intervals outside ±``relative_deviation_threshold`` of the median are
    listed as timing deviations. Their meaning is deliberately left open:
    they do not by themselves prove a missed estimator result or RF sample.
    """
    if isinstance(cpu_mhz, bool) or not math.isfinite(cpu_mhz) or cpu_mhz <= 0:
        raise ValueError("CPU clock must be finite and positive")
    if (isinstance(relative_deviation_threshold, bool)
            or not math.isfinite(relative_deviation_threshold)
            or not 0 < relative_deviation_threshold < 1):
        raise ValueError("relative deviation threshold must be between zero and one")

    words, delta_words = _unwrap_u32_cycles(cycles)
    intervals = delta_words.astype(np.float64)
    median = float(np.median(intervals))
    mean = float(np.mean(intervals))
    centered_index = np.arange(words.size, dtype=np.float64)
    centered_index -= float(np.mean(centered_index))
    unwrapped = np.empty(words.size, dtype=np.float64)
    unwrapped[0] = 0.0
    unwrapped[1:] = np.cumsum(intervals)
    centered_cycles = unwrapped - float(np.mean(unwrapped))
    fitted_cycles_per_sample = float(
        np.dot(centered_index, centered_cycles) / np.dot(centered_index, centered_index)
    )
    fitted_cycles = float(np.mean(unwrapped)) + fitted_cycles_per_sample * centered_index
    residuals = unwrapped - fitted_cycles
    absolute_residuals = np.abs(residuals)

    lower = median * (1.0 - relative_deviation_threshold)
    upper = median * (1.0 + relative_deviation_threshold)
    deviating = np.flatnonzero((intervals < lower) | (intervals > upper))
    events = [
        {
            "interval_index": int(index),
            "cycle_delta": int(delta_words[index]),
            "ratio_to_median": float(intervals[index] / median),
            "direction": "long" if intervals[index] > median else "short",
        }
        for index in deviating[:64]
    ]

    unique, counts = np.unique(delta_words, return_counts=True)
    frequent_intervals = sorted(
        ((int(delta), int(count)) for delta, count in zip(unique, counts)),
        key=lambda item: (-item[1], item[0]),
    )[:16]
    midpoint = intervals.size // 2
    first_half_median = float(np.median(intervals[:midpoint]))
    second_half_median = float(np.median(intervals[midpoint:]))
    wraps = int(np.count_nonzero(words[1:] < words[:-1]))
    interval_mad = float(np.median(np.abs(intervals - median)))

    return {
        "schema": "sdr8266-iq-est-cadence-analysis-v1",
        "claim_class": "DERIVED_FROM_PHYSICAL_OR_SYNTHETIC_TIMESTAMP_DATA",
        "hardware_accessed": False,
        "radio_command_sent": False,
        "sample_count": int(words.size),
        "interval_count": int(intervals.size),
        "cpu_clock_mhz_assumed": float(cpu_mhz),
        "cycle_counter_wrap_count": wraps,
        "interval_cycles": {
            "minimum": int(np.min(delta_words)),
            "p01": float(np.percentile(intervals, 1)),
            "p05": float(np.percentile(intervals, 5)),
            "median": median,
            "mean": mean,
            "p95": float(np.percentile(intervals, 95)),
            "p99": float(np.percentile(intervals, 99)),
            "maximum": int(np.max(delta_words)),
            "standard_deviation": float(np.std(intervals)),
            "median_absolute_deviation": interval_mad,
            "median_absolute_deviation_fraction": float(interval_mad / median),
            "coefficient_of_variation": float(np.std(intervals) / mean),
            "frequent_values": [
                {"cycle_delta": delta, "count": count} for delta, count in frequent_intervals
            ],
        },
        "rate_hz": {
            "from_median_interval": float(cpu_mhz * 1e6 / median),
            "from_mean_interval": float(cpu_mhz * 1e6 / mean),
            "from_linear_fit": float(cpu_mhz * 1e6 / fitted_cycles_per_sample),
        },
        "linear_fit": {
            "fitted_cycles_per_sample": fitted_cycles_per_sample,
            "residual_rms_cycles": float(np.sqrt(np.mean(residuals * residuals))),
            "absolute_residual_p99_cycles": float(np.percentile(absolute_residuals, 99)),
            "absolute_residual_max_cycles": float(np.max(absolute_residuals)),
        },
        "halves": {
            "first_median_interval_cycles": first_half_median,
            "second_median_interval_cycles": second_half_median,
            "second_minus_first_fraction": float(second_half_median / first_half_median - 1.0),
        },
        "deviation_screen": {
            "median_relative_threshold": relative_deviation_threshold,
            "count": int(deviating.size),
            "events_truncated": bool(deviating.size > len(events)),
            "events": events,
            "interpretation": (
                "Timestamp interval deviations only; these do not establish a dropped "
                "IQ_EST result, missed RF sample, RF sample rate, or cause."
            ),
        },
        "limitations": [
            "The ESP8266 IQ_EST record is a windowed estimator result, not a raw ADC sample.",
            "The CPU clock is an input assumption from firmware/device metadata, not calibrated here.",
            "CCOUNT interval variation can describe firmware-loop timing but does not alone prove RF acquisition loss.",
            "No RF frequency, bandwidth, amplitude, sensitivity, source identity, or calibration is inferred.",
        ],
    }


def analyze_iq_est_wire_file(
    wire_path: str | Path,
    cpu_mhz: float,
    *,
    expected_samples: int | None = None,
    relative_deviation_threshold: float = 0.10,
) -> dict[str, Any]:
    """Parse an S26B raw wire file and analyze its embedded IQ_EST timestamps."""
    path = Path(wire_path)
    raw = path.read_bytes()
    parser = FrameParser()
    frames = parser.feed(raw)
    iq_frames = [frame for frame in frames if frame.kind == KIND_IQ_CF32]
    records: list[np.ndarray] = []
    for frame in iq_frames:
        if not frame.payload or len(frame.payload) % IQ_RECORD_DTYPE.itemsize:
            raise ValueError(f"IQ_EST frame {frame.sequence} has a partial or empty record payload")
        records.append(np.frombuffer(frame.payload, dtype=IQ_RECORD_DTYPE))
    if not records:
        raise ValueError("raw wire file contains no valid IQ_EST frames")
    all_records = np.concatenate(records)
    count_matches = expected_samples is None or all_records.size == expected_samples
    parser_stats = {
        "bytes_seen": parser.stats.bytes_seen,
        "frames_ok": parser.stats.frames_ok,
        "crc_errors": parser.stats.crc_errors,
        "malformed": parser.stats.malformed,
        "resync_bytes": parser.stats.resync_bytes,
        "sequence_gaps": parser.stats.sequence_gaps,
        "duplicate_or_reordered": parser.stats.duplicate_or_reordered,
    }
    parser_clean = not any((
        parser.stats.crc_errors,
        parser.stats.malformed,
        parser.stats.sequence_gaps,
        parser.stats.duplicate_or_reordered,
    ))
    result = analyze_iq_est_cadence(
        all_records["cycles"], cpu_mhz,
        relative_deviation_threshold=relative_deviation_threshold,
    )
    result.update({
        "source_wire_file": path.name,
        "source_wire_sha256": hashlib.sha256(raw).hexdigest(),
        "source_wire_bytes": len(raw),
        "iq_frame_count": len(iq_frames),
        "parsed_frame_count": len(frames),
        "frame_parser": parser_stats,
        "expected_sample_count": expected_samples,
        "sample_count_matches_expectation": count_matches,
        "capture_integrity": "PASS" if parser_clean and count_matches else "INCOMPLETE",
        "claim_class": "DERIVED_FROM_PHYSICAL_WIRE_CAPTURE",
    })
    return result

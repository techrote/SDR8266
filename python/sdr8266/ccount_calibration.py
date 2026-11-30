"""Host-timed ESP8266 CCOUNT clock calibration helpers."""

from __future__ import annotations

import math
from typing import Any


def _fit(x_seconds: list[float], cycles: list[float]) -> dict[str, Any]:
    if len(x_seconds) != len(cycles) or len(x_seconds) < 3:
        raise ValueError("CCOUNT rate fit requires at least three paired samples")
    x_mean = math.fsum(x_seconds) / len(x_seconds)
    y_mean = math.fsum(cycles) / len(cycles)
    ss_x = math.fsum((value - x_mean) ** 2 for value in x_seconds)
    ss_y = math.fsum((value - y_mean) ** 2 for value in cycles)
    if ss_x <= 0 or ss_y <= 0:
        raise ValueError("CCOUNT rate fit requires varying time and counter values")
    slope = math.fsum((x - x_mean) * (y - y_mean)
                      for x, y in zip(x_seconds, cycles, strict=True)) / ss_x
    intercept = y_mean - slope * x_mean
    residuals = [y - (intercept + slope * x)
                 for x, y in zip(x_seconds, cycles, strict=True)]
    residual_ss = math.fsum(value * value for value in residuals)
    slope_se = math.sqrt((residual_ss / (len(x_seconds) - 2)) / ss_x)
    return {
        "cycles_per_second": slope,
        "cpu_mhz_estimated": slope / 1_000_000.0,
        "r_squared": max(0.0, 1.0 - residual_ss / ss_y),
        "slope_standard_error_cycles_per_second": slope_se,
        "slope_95pct_normal_approx_cycles_per_second": [
            slope - 1.96 * slope_se, slope + 1.96 * slope_se,
        ],
        "residual_rms_cycles": math.sqrt(residual_ss / len(x_seconds)),
    }


def _percentile(values: list[float], fraction: float) -> float:
    if not values:
        raise ValueError("cannot calculate percentile of an empty set")
    ordered = sorted(values)
    index = round((len(ordered) - 1) * fraction)
    return ordered[index]


def analyze_clock_samples(samples: list[dict[str, int]], *, max_rtt_ns: int = 20_000_000,
                          minimum_fit_samples: int = 90,
                          minimum_r_squared: float = 0.9999,
                          maximum_split_difference_ppm: float = 500.0) -> dict[str, Any]:
    """Fit unwrapped CCOUNT against host request/reply midpoints."""
    if len(samples) < 3 or max_rtt_ns <= 0:
        raise ValueError("insufficient samples or invalid RTT limit")
    unwrapped: list[int] = []
    wraps = 0
    previous: int | None = None
    for sample in samples:
        sequence = sample.get("sequence")
        ccount = sample.get("ccount")
        sent = sample.get("host_send_monotonic_ns")
        reply = sample.get("host_reply_monotonic_ns")
        if (not all(isinstance(value, int) and not isinstance(value, bool)
                    for value in (sequence, ccount, sent, reply)) or
                not 0 <= int(ccount) <= 0xFFFFFFFF or int(reply) <= int(sent)):
            raise ValueError("malformed CCOUNT sample")
        if sequence != len(unwrapped) + 1:
            raise ValueError("CCOUNT sequence is missing, duplicated, or reordered")
        if previous is None:
            value = int(ccount)
        else:
            delta = (int(ccount) - previous) & 0xFFFFFFFF
            if delta >= 0x80000000:
                raise ValueError("CCOUNT moved backward or crossed more than half a wrap")
            if int(ccount) < previous:
                wraps += 1
            value = unwrapped[-1] + delta
        unwrapped.append(value)
        previous = int(ccount)

    rows = []
    for sample, counter in zip(samples, unwrapped, strict=True):
        rtt = sample["host_reply_monotonic_ns"] - sample["host_send_monotonic_ns"]
        midpoint = (sample["host_reply_monotonic_ns"] + sample["host_send_monotonic_ns"]) / 2.0
        rows.append({"sequence": sample["sequence"], "counter_unwrapped": counter,
                     "midpoint_ns": midpoint, "rtt_ns": rtt,
                     "used_in_fit": rtt <= max_rtt_ns})
    included = [row for row in rows if row["used_in_fit"]]
    if len(included) < minimum_fit_samples:
        raise ValueError(f"only {len(included)} samples meet the RTT limit; require {minimum_fit_samples}")
    origin_ns = included[0]["midpoint_ns"]
    times = [(row["midpoint_ns"] - origin_ns) / 1_000_000_000.0 for row in included]
    counters = [float(row["counter_unwrapped"]) for row in included]
    fit = _fit(times, counters)
    split = len(included) // 2
    first_fit = _fit(times[:split], counters[:split])
    second_fit = _fit(times[split:], counters[split:])
    split_difference_ppm = (
        (second_fit["cycles_per_second"] - first_fit["cycles_per_second"])
        / fit["cycles_per_second"] * 1_000_000.0
    )
    rtts_ms = [row["rtt_ns"] / 1_000_000.0 for row in rows]
    fit_pass = (
        fit["r_squared"] >= minimum_r_squared and
        abs(split_difference_ppm) <= maximum_split_difference_ppm
    )
    return {
        "result": "PASS" if fit_pass else "FAIL",
        "samples_received": len(samples),
        "samples_used_in_fit": len(included),
        "samples_excluded_for_rtt": len(samples) - len(included),
        "rtt_limit_ms": max_rtt_ns / 1_000_000.0,
        "rtt_ms": {
            "median": _percentile(rtts_ms, 0.5),
            "p95": _percentile(rtts_ms, 0.95),
            "maximum": max(rtts_ms),
        },
        "counter_wraps": wraps,
        "overall_fit": fit,
        "first_half_fit": first_fit,
        "second_half_fit": second_fit,
        "split_difference_ppm": split_difference_ppm,
        "minimum_fit_samples": minimum_fit_samples,
        "minimum_r_squared": minimum_r_squared,
        "maximum_absolute_split_difference_ppm": maximum_split_difference_ppm,
        "samples": rows,
        "scope": "ESP8266 CCOUNT cycles/s estimated from host QPC/perf_counter request-reply midpoints; query/reply bracket width and USB/host latency are retained, and split-fit difference exposes gross timing drift.",
    }

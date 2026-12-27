"""Exact affine clock bounds from causal host/target timestamp brackets."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import math
import re
from typing import Iterable


_UNSIGNED_DECIMAL = re.compile(r"[0-9]+\Z", re.ASCII)


@dataclass(frozen=True)
class ClockBracket:
    sequence: int
    target_us: int
    host_send_ns: int
    host_write_return_ns: int
    host_receive_ns: int

    def __post_init__(self) -> None:
        values = (
            self.sequence,
            self.target_us,
            self.host_send_ns,
            self.host_write_return_ns,
            self.host_receive_ns,
        )
        if any(type(value) is not int for value in values):
            raise ValueError("clock bracket fields must be integers")
        if not 0 <= self.sequence <= 65_535:
            raise ValueError("clock sequence must be from 0 through 65535")
        if self.target_us < 0 or self.host_send_ns < 0 or self.host_write_return_ns < 0:
            raise ValueError("clock timestamps must be nonnegative")
        if not self.host_send_ns <= self.host_write_return_ns < self.host_receive_ns:
            raise ValueError("host write and reply timestamps are not causally ordered")


def parse_clock_reply(line: str, expected_sequence: int) -> int:
    """Return the target microsecond timestamp from an exact CLOCK reply."""
    fields = line.split()
    if len(fields) != 3 or fields[0] != "CLOCK":
        raise ValueError(f"malformed target clock reply: {line!r}")
    if not _UNSIGNED_DECIMAL.fullmatch(fields[1]) or not _UNSIGNED_DECIMAL.fullmatch(fields[2]):
        raise ValueError(f"target clock reply fields must be unsigned decimal: {line!r}")
    sequence, target_us = map(int, fields[1:])
    if sequence != expected_sequence:
        raise ValueError(f"target clock sequence mismatch: expected {expected_sequence}, got {sequence}")
    if sequence > 65_535 or target_us > 0x7FFF_FFFF_FFFF_FFFF:
        raise ValueError("target clock reply exceeds the supported integer range")
    return target_us


def _ceil_fraction(value: Fraction) -> int:
    return -((-value.numerator) // value.denominator)


def _line_extreme(
    lines: list[tuple[Fraction, Fraction]],
    slope_low: Fraction,
    slope_high: Fraction,
    *,
    maximize: bool,
) -> Fraction:
    """Extremize a piecewise-linear envelope over a closed slope interval."""
    candidates = {slope_low, slope_high}
    for index, (slope_a, intercept_a) in enumerate(lines):
        for slope_b, intercept_b in lines[index + 1 :]:
            if slope_a == slope_b:
                continue
            crossing = (intercept_b - intercept_a) / (slope_a - slope_b)
            if slope_low <= crossing <= slope_high:
                candidates.add(crossing)

    values = []
    for slope in candidates:
        line_values = [line_slope * slope + intercept for line_slope, intercept in lines]
        values.append(min(line_values) if maximize else max(line_values))
    return max(values) if maximize else min(values)


def analyze_affine_clock(
    brackets: Iterable[ClockBracket],
    target_points_us: dict[str, int],
) -> dict:
    """Bound host nanoseconds for target timestamps under H=aT+b.

    Each observation contributes the causal inequality
    host_send_ns <= a * target_us + b <= host_receive_ns. The solver keeps
    the entire feasible affine family and rounds event bounds outward to
    integer nanoseconds; it does not assume symmetric serial delay.
    """
    observations = list(brackets)
    if len(observations) < 2:
        raise ValueError("at least two target clock brackets are required")
    if not target_points_us:
        raise ValueError("at least one target event timestamp is required")
    if any(type(value) is not int or value < 0 for value in target_points_us.values()):
        raise ValueError("target event timestamps must be nonnegative integers")
    if len({item.sequence for item in observations}) != len(observations):
        raise ValueError("clock bracket sequence identifiers must be unique")
    if any(
        later.host_send_ns <= earlier.host_send_ns
        or later.host_receive_ns <= earlier.host_receive_ns
        or later.target_us < earlier.target_us
        for earlier, later in zip(observations, observations[1:])
    ):
        raise ValueError("clock brackets must be ordered by host and target time")
    target_min = min(item.target_us for item in observations)
    target_max = max(item.target_us for item in observations)
    if target_min == target_max:
        raise ValueError("target clock observations do not span time")
    for name, target_us in target_points_us.items():
        if not target_min <= target_us <= target_max:
            raise ValueError(f"target event {name!r} falls outside the observed clock interval")

    slope_low = Fraction(0)
    slope_high: Fraction | None = None
    for left_index, left in enumerate(observations):
        for right in observations[left_index + 1 :]:
            delta_target = left.target_us - right.target_us
            if delta_target == 0:
                if left.host_send_ns > right.host_receive_ns or right.host_send_ns > left.host_receive_ns:
                    raise ValueError("same-tick clock brackets have disjoint host intervals")
                continue
            first = Fraction(left.host_send_ns - right.host_receive_ns, delta_target)
            second = Fraction(left.host_receive_ns - right.host_send_ns, delta_target)
            pair_low, pair_high = sorted((first, second))
            slope_low = max(slope_low, pair_low)
            slope_high = pair_high if slope_high is None else min(slope_high, pair_high)
    if slope_high is None:
        raise ValueError("target clock observations do not span time")
    if slope_low > slope_high:
        raise ValueError("host/target clock brackets have no feasible affine mapping")

    mapped: dict[str, dict] = {}
    for name, target_us in target_points_us.items():
        lower_lines = [
            (Fraction(target_us - item.target_us), Fraction(item.host_send_ns))
            for item in observations
        ]
        upper_lines = [
            (Fraction(target_us - item.target_us), Fraction(item.host_receive_ns))
            for item in observations
        ]
        lower_ns = _line_extreme(lower_lines, slope_low, slope_high, maximize=False)
        upper_ns = _line_extreme(upper_lines, slope_low, slope_high, maximize=True)
        if lower_ns > upper_ns:
            raise ValueError(f"target event {name!r} has an empty host-time interval")
        lower_integer = math.floor(lower_ns)
        upper_integer = _ceil_fraction(upper_ns)
        mapped[name] = {
            "target_us": target_us,
            "host_time_interval_ns": [lower_integer, upper_integer],
            "host_time_interval_width_ns": upper_integer - lower_integer,
        }

    assert slope_high is not None
    return {
        "schema": "s3-target-clock-correlation/1",
        "clock_model": "host_time_ns = rate_ns_per_target_us * target_time_us + offset_ns",
        "rate_interval_ns_per_target_us": {
            "lower": str(slope_low),
            "upper": str(slope_high),
        },
        "query_count": len(observations),
        "target_clock_observation_interval_us": [target_min, target_max],
        "mapped_events": mapped,
        "causal_bound": "host_send_ns <= target timer sample <= host_receive_ns",
        "delay_model": "No symmetric USB or scheduling delay assumption; all feasible affine mappings retained.",
        "scope_limit": (
            "Maps reported software timer epochs under a constant-rate affine model. "
            "It does not calibrate RF/ADC aperture, sample rate, filter delay, or RF onset."
        ),
    }

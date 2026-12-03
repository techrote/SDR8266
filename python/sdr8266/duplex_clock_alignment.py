"""Map device ``micros()`` timestamps into the host monotonic clock.

The mapping is a software-clock aid for ordering events recorded by separate
CPU clocks. It does not align RF/sample clocks, identify sample phase, or
measure the time at which a gate radiates RF.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable, Mapping


_MICROS_MODULUS = 1 << 32
_MICROS_MASK = _MICROS_MODULUS - 1
_MICROS_HALF_RANGE = _MICROS_MODULUS >> 1
_NANOSECONDS_PER_MICROSECOND = 1_000


@dataclass(frozen=True)
class SyncExchange:
    """One sequential host/device SYNC request and response.

    Host values must be readings from the same ``time.perf_counter_ns()``
    clock. Device values are unsigned 32-bit ``micros()`` readings.
    """

    host_send_perf_counter_ns: int
    device_receive_micros: int
    device_send_micros: int
    host_receive_perf_counter_ns: int


@dataclass(frozen=True)
class MappedTimestamp:
    """A device timestamp mapped to host nanoseconds with a symmetric bound."""

    device_micros: int
    unwrapped_device_micros: int
    host_monotonic_ns: float
    uncertainty_ns: int

    @property
    def earliest_host_ns(self) -> float:
        return self.host_monotonic_ns - self.uncertainty_ns

    @property
    def latest_host_ns(self) -> float:
        return self.host_monotonic_ns + self.uncertainty_ns


@dataclass(frozen=True)
class MappedDeviceInterval:
    """A device event interval with uncertain mapped start and end times."""

    start: MappedTimestamp
    end: MappedTimestamp

    @property
    def definitely_active_start_ns(self) -> float:
        """Latest possible start; activity is guaranteed after this time."""
        return self.start.latest_host_ns

    @property
    def definitely_active_end_ns(self) -> float:
        """Earliest possible end; activity is guaranteed before this time."""
        return self.end.earliest_host_ns

    @property
    def possibly_active_start_ns(self) -> float:
        return self.start.earliest_host_ns

    @property
    def possibly_active_end_ns(self) -> float:
        return self.end.latest_host_ns


@dataclass(frozen=True)
class SyncFitPoint:
    device_midpoint_micros: float
    host_midpoint_ns: float
    non_device_rtt_ns: int
    half_non_device_rtt_ns: float
    fit_residual_ns: float


def _integer(value: Any, label: str, *, minimum: int = 0,
             maximum: int | None = None) -> int:
    if (not isinstance(value, int) or isinstance(value, bool) or value < minimum or
            (maximum is not None and value > maximum)):
        bound = (f" in {minimum}..{maximum}" if maximum is not None else
                 f" >= {minimum}")
        raise ValueError(f"{label} must be an integer{bound}")
    return value


def _coerce_exchange(value: SyncExchange | Mapping[str, Any]) -> SyncExchange:
    if isinstance(value, SyncExchange):
        return value
    if not isinstance(value, Mapping):
        raise ValueError("each SYNC exchange must be a SyncExchange or mapping")
    names = (
        "host_send_perf_counter_ns", "device_receive_micros",
        "device_send_micros", "host_receive_perf_counter_ns",
    )
    if any(name not in value for name in names):
        raise ValueError("SYNC exchange is missing a required timestamp")
    return SyncExchange(*(value[name] for name in names))


class DeviceClockMap:
    """Affine map from one device's 32-bit ``micros()`` clock to host ns.

    Fit points pair the midpoint of each host request/response with the
    midpoint of the device's receive/send timestamps. The reported empirical
    timing envelope is ``ceil(max(half non-device RTT) + max absolute fit
    residual)``. It is a software-clock estimate over the fitted span, not a
    formal bound against unobserved path asymmetry or nonlinear clock drift.

    Device times separated by at least half the uint32 range are ambiguous and
    rejected: their wrap count cannot be recovered from the exchanges alone.
    Requests are accepted only within the fitted device-midpoint span; no
    extrapolation is performed.
    """

    def __init__(self, *, slope_ns_per_microsecond: float,
                 intercept_ns: float, uncertainty_ns: int,
                 max_half_non_device_rtt_ns: float,
                 max_fit_residual_ns: float,
                 fit_points: tuple[SyncFitPoint, ...],
                 device_span_micros: tuple[float, float]) -> None:
        self.slope_ns_per_microsecond = slope_ns_per_microsecond
        self.intercept_ns = intercept_ns
        self.uncertainty_ns = uncertainty_ns
        self.max_half_non_device_rtt_ns = max_half_non_device_rtt_ns
        self.max_fit_residual_ns = max_fit_residual_ns
        self.fit_points = fit_points
        self.device_span_micros = device_span_micros

    @classmethod
    def fit(cls, exchanges: Iterable[SyncExchange | Mapping[str, Any]]) -> DeviceClockMap:
        """Fit a map from two or more ordered SYNC exchanges."""
        rows = [_coerce_exchange(row) for row in exchanges]
        if len(rows) < 2:
            raise ValueError("at least two SYNC exchanges are required to fit a clock map")

        unwrapped: list[tuple[int, int, int]] = []
        previous_host_receive: int | None = None
        previous_device_send_raw: int | None = None
        previous_device_send_unwrapped: int | None = None
        for index, row in enumerate(rows):
            host_send = _integer(row.host_send_perf_counter_ns,
                                 f"exchange {index} host send")
            host_receive = _integer(row.host_receive_perf_counter_ns,
                                    f"exchange {index} host receive")
            device_receive = _integer(row.device_receive_micros,
                                      f"exchange {index} device receive",
                                      maximum=_MICROS_MASK)
            device_send = _integer(row.device_send_micros,
                                   f"exchange {index} device send",
                                   maximum=_MICROS_MASK)
            if host_receive <= host_send:
                raise ValueError(f"exchange {index} host receive must follow host send")
            if previous_host_receive is not None and host_send < previous_host_receive:
                raise ValueError("host SYNC exchanges overlap or are not ordered")

            device_elapsed = (device_send - device_receive) & _MICROS_MASK
            if device_elapsed >= _MICROS_HALF_RANGE:
                raise ValueError(
                    f"exchange {index} device receive/send order is ambiguous across uint32 wrap")
            if previous_device_send_raw is None:
                receive_unwrapped = device_receive
            else:
                gap = (device_receive - previous_device_send_raw) & _MICROS_MASK
                if gap >= _MICROS_HALF_RANGE:
                    raise ValueError(
                        f"exchange {index} device time is nonmonotonic or spans an ambiguous wrap")
                assert previous_device_send_unwrapped is not None
                receive_unwrapped = previous_device_send_unwrapped + gap
            send_unwrapped = receive_unwrapped + device_elapsed
            if (previous_device_send_unwrapped is not None and
                    receive_unwrapped < previous_device_send_unwrapped):
                raise ValueError("device SYNC exchanges are not monotonic")

            unwrapped.append((receive_unwrapped, send_unwrapped, device_elapsed))
            previous_host_receive = host_receive
            previous_device_send_raw = device_send
            previous_device_send_unwrapped = send_unwrapped

        host_midpoints: list[float] = []
        device_midpoints: list[float] = []
        non_device_rtts: list[int] = []
        for row, (device_receive, device_send, device_elapsed) in zip(rows, unwrapped):
            host_elapsed = row.host_receive_perf_counter_ns - row.host_send_perf_counter_ns
            non_device_rtt = host_elapsed - device_elapsed * _NANOSECONDS_PER_MICROSECOND
            if non_device_rtt < 0:
                raise ValueError("device service time exceeds the host SYNC round trip")
            host_midpoints.append(
                row.host_send_perf_counter_ns + host_elapsed / 2.0)
            device_midpoints.append((device_receive + device_send) / 2.0)
            non_device_rtts.append(non_device_rtt)

        if any(current <= previous for previous, current in
               zip(device_midpoints, device_midpoints[1:])):
            raise ValueError("device SYNC midpoint timestamps must be strictly increasing")

        x_mean = math.fsum(device_midpoints) / len(device_midpoints)
        y_mean = math.fsum(host_midpoints) / len(host_midpoints)
        x_variance_sum = math.fsum((value - x_mean) ** 2 for value in device_midpoints)
        if x_variance_sum <= 0:
            raise ValueError("device SYNC exchanges do not span distinct clock times")
        slope = math.fsum(
            (x - x_mean) * (y - y_mean)
            for x, y in zip(device_midpoints, host_midpoints)
        ) / x_variance_sum
        if not math.isfinite(slope) or slope <= 0:
            raise ValueError("fitted device-to-host clock slope must be finite and positive")
        intercept = y_mean - slope * x_mean
        residuals = tuple(abs(y - (slope * x + intercept))
                          for x, y in zip(device_midpoints, host_midpoints))
        max_residual = max(residuals)
        max_half_rtt = max(non_device_rtts) / 2.0
        uncertainty = math.ceil(max_half_rtt + max_residual)
        points = tuple(
            SyncFitPoint(
                device_midpoint_micros=device_midpoints[index],
                host_midpoint_ns=host_midpoints[index],
                non_device_rtt_ns=non_device_rtts[index],
                half_non_device_rtt_ns=non_device_rtts[index] / 2.0,
                fit_residual_ns=residuals[index],
            )
            for index in range(len(rows))
        )
        return cls(
            slope_ns_per_microsecond=slope,
            intercept_ns=intercept,
            uncertainty_ns=uncertainty,
            max_half_non_device_rtt_ns=max_half_rtt,
            max_fit_residual_ns=max_residual,
            fit_points=points,
            device_span_micros=(device_midpoints[0], device_midpoints[-1]),
        )

    def _unwrap_request(self, device_micros: int) -> int:
        raw = _integer(device_micros, "device timestamp", maximum=_MICROS_MASK)
        span_start, span_end = self.device_span_micros
        minimum_wrap = math.ceil((span_start - raw) / _MICROS_MODULUS)
        maximum_wrap = math.floor((span_end - raw) / _MICROS_MODULUS)
        if minimum_wrap > maximum_wrap:
            raise ValueError("device timestamp is outside the fitted SYNC span")
        if minimum_wrap != maximum_wrap:
            raise ValueError("device timestamp has multiple uint32 unwraps in the SYNC span")
        return raw + minimum_wrap * _MICROS_MODULUS

    def map_timestamp(self, device_micros: int) -> MappedTimestamp:
        """Map a raw uint32 device timestamp without extrapolating."""
        unwrapped = self._unwrap_request(device_micros)
        host_ns = self.slope_ns_per_microsecond * unwrapped + self.intercept_ns
        if not math.isfinite(host_ns):
            raise ValueError("mapped host timestamp is not finite")
        return MappedTimestamp(
            device_micros=device_micros,
            unwrapped_device_micros=unwrapped,
            host_monotonic_ns=host_ns,
            uncertainty_ns=self.uncertainty_ns,
        )

    def map_interval(self, start_device_micros: int,
                     end_device_micros: int) -> MappedDeviceInterval:
        """Map an event interval; uint32 wrap is allowed when it is unambiguous."""
        start = self.map_timestamp(start_device_micros)
        end = self.map_timestamp(end_device_micros)
        if end.unwrapped_device_micros < start.unwrapped_device_micros:
            raise ValueError("device event end precedes its start")
        return MappedDeviceInterval(start=start, end=end)

    def report(self) -> dict[str, Any]:
        """Return serializable fit parameters and their software-clock scope."""
        return {
            "mapping": "host_perf_counter_ns = slope * unwrapped_device_micros + intercept",
            "slope_ns_per_microsecond": self.slope_ns_per_microsecond,
            "intercept_ns": self.intercept_ns,
            "sync_device_midpoint_span_micros": list(self.device_span_micros),
            "exchange_count": len(self.fit_points),
            "max_half_non_device_rtt_ns": self.max_half_non_device_rtt_ns,
            "max_fit_residual_ns": self.max_fit_residual_ns,
            "uncertainty_ns": self.uncertainty_ns,
            "fit_points": [
                {
                    "device_midpoint_micros": point.device_midpoint_micros,
                    "host_midpoint_ns": point.host_midpoint_ns,
                    "non_device_rtt_ns": point.non_device_rtt_ns,
                    "half_non_device_rtt_ns": point.half_non_device_rtt_ns,
                    "fit_residual_ns": point.fit_residual_ns,
                }
                for point in self.fit_points
            ],
            "scope": (
                "software CPU clocks only; does not align RF/sample clocks, "
                "identify sample phase, or measure gate radiation"),
            "uncertainty_interpretation": (
                "empirical envelope from observed non-device round-trip time and fit residual; "
                "not a formal bound against unobserved path asymmetry or nonlinear drift"),
            "extrapolation": "rejected outside the fitted device-midpoint span",
        }


def classify_mapped_timestamp(timestamp: MappedTimestamp,
                              event: MappedDeviceInterval) -> str:
    """Classify a mapped timestamp's full uncertainty interval against an event.

    ``definitely-on`` requires the timestamp interval to lie inside the
    guaranteed-active portion of the event. ``definitely-off`` requires it to
    lie outside the event's possible-active portion. Overlap with either
    boundary is ``ambiguous``. Each endpoint keeps its own clock-map
    uncertainty, so this includes uncertainty from both independent mappings.
    """
    if not isinstance(timestamp, MappedTimestamp) or not isinstance(
            event, MappedDeviceInterval):
        raise ValueError("classification requires a mapped timestamp and event interval")
    timestamp_low = timestamp.earliest_host_ns
    timestamp_high = timestamp.latest_host_ns
    if (timestamp_low >= event.definitely_active_start_ns and
            timestamp_high <= event.definitely_active_end_ns):
        return "definitely-on"
    if (timestamp_high < event.possibly_active_start_ns or
            timestamp_low > event.possibly_active_end_ns):
        return "definitely-off"
    return "ambiguous"


def classify_mapped_interval(
        observation: MappedDeviceInterval,
        active_events: Iterable[MappedDeviceInterval]) -> str:
    """Classify a complete software observation interval against active spans.

    Both endpoints share one affine device-to-host clock fit. The observation
    is therefore kept as an ordered interval and expanded to its earliest
    possible start and latest possible end; independently treating the two
    endpoints as unrelated timestamps would mark every short acquisition
    ambiguous whenever the absolute clock-map envelope exceeds its duration.
    ``definitely-on`` requires that expanded interval to fit inside one event's
    guaranteed-active interval. ``definitely-off`` requires it not to overlap
    any event's possible-active interval. All other cases are ``ambiguous``.
    Intervals are half-open at their endpoints.
    """
    if not isinstance(observation, MappedDeviceInterval):
        raise ValueError("observation must be a mapped device interval")
    events = tuple(active_events)
    if any(not isinstance(event, MappedDeviceInterval) for event in events):
        raise ValueError("active events must be mapped device intervals")
    if observation.end.host_monotonic_ns < observation.start.host_monotonic_ns:
        raise ValueError("observation interval end precedes its start")
    obs_start_earliest = observation.start.earliest_host_ns
    obs_end_latest = observation.end.latest_host_ns

    any_possible_overlap = False
    for event in events:
        if (obs_start_earliest >= event.start.latest_host_ns and
                obs_end_latest <= event.end.earliest_host_ns):
            return "definitely-on"
        overlaps = not (
            obs_end_latest <= event.start.earliest_host_ns or
            obs_start_earliest >= event.end.latest_host_ns)
        any_possible_overlap |= overlaps
    return "ambiguous" if any_possible_overlap else "definitely-off"

from __future__ import annotations

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.duplex_clock_alignment import (  # noqa: E402
    DeviceClockMap,
    MappedDeviceInterval,
    MappedTimestamp,
    SyncExchange,
    classify_mapped_interval,
    classify_mapped_timestamp,
)


MICROS_MODULUS = 1 << 32


def _linear_exchanges(device_receives: list[int], *,
                      host_midpoint_offsets_ns: list[int] | None = None,
                      host_rtt_ns: int = 20_000,
                      device_service_us: int = 10,
                      intercept_ns: int = 1_000_000) -> list[SyncExchange]:
    offsets = host_midpoint_offsets_ns or [0] * len(device_receives)
    result = []
    for receive_us, offset in zip(device_receives, offsets):
        midpoint_us = receive_us + device_service_us / 2
        host_midpoint_ns = intercept_ns + midpoint_us * 1_000 + offset
        result.append(SyncExchange(
            host_send_perf_counter_ns=int(host_midpoint_ns - host_rtt_ns / 2),
            device_receive_micros=receive_us % MICROS_MODULUS,
            device_send_micros=(receive_us + device_service_us) % MICROS_MODULUS,
            host_receive_perf_counter_ns=int(host_midpoint_ns + host_rtt_ns / 2),
        ))
    return result


class DeviceClockMapTests(unittest.TestCase):
    def test_affine_map_uses_midpoints_and_reports_software_scope(self) -> None:
        exchanges = _linear_exchanges([100, 1_100, 2_100])
        mapper = DeviceClockMap.fit(exchanges)
        mapped = mapper.map_timestamp(1_600)

        self.assertAlmostEqual(mapper.slope_ns_per_microsecond, 1_000.0)
        self.assertAlmostEqual(mapper.intercept_ns, 1_000_000.0)
        self.assertEqual(mapped.host_monotonic_ns, 2_600_000.0)
        self.assertEqual(mapped.uncertainty_ns, 5_000)
        self.assertEqual(mapper.report()["exchange_count"], 3)
        self.assertIn("does not align RF/sample clocks", mapper.report()["scope"])

    def test_uint32_wrap_is_unwrapped_for_timestamps_and_event_intervals(self) -> None:
        first_receive = MICROS_MODULUS - 2_000
        second_receive = 1_005
        exchanges = [
            SyncExchange(990_000, first_receive, MICROS_MODULUS - 1_990,
                         1_010_000),
            SyncExchange(3_995_000, second_receive, 1_015, 4_015_000),
        ]
        mapper = DeviceClockMap.fit(exchanges)

        mapped = mapper.map_timestamp(50)
        self.assertEqual(mapped.unwrapped_device_micros, MICROS_MODULUS + 50)
        self.assertAlmostEqual(mapped.host_monotonic_ns, 3_045_000.0)
        event = mapper.map_interval(0xFFFFFFF0, 50)
        self.assertEqual(event.start.unwrapped_device_micros, MICROS_MODULUS - 16)
        self.assertEqual(event.end.unwrapped_device_micros, MICROS_MODULUS + 50)

    def test_asymmetric_transit_and_fit_residual_both_expand_uncertainty(self) -> None:
        exchanges = _linear_exchanges(
            [100, 1_100, 2_100], host_midpoint_offsets_ns=[0, 6_000, 0])
        mapper = DeviceClockMap.fit(exchanges)

        self.assertEqual(mapper.max_half_non_device_rtt_ns, 5_000.0)
        self.assertAlmostEqual(mapper.max_fit_residual_ns, 4_000.0)
        self.assertEqual(mapper.uncertainty_ns, 9_000)

    def test_interval_classification_uses_both_mapping_uncertainties(self) -> None:
        event = MappedDeviceInterval(
            start=MappedTimestamp(20, 20, 20.0, 3),
            end=MappedTimestamp(80, 80, 80.0, 4),
        )
        on = MappedTimestamp(50, 50, 50.0, 5)
        off = MappedTimestamp(10, 10, 10.0, 5)
        boundary_overlap = MappedTimestamp(20, 20, 20.0, 5)

        self.assertEqual(classify_mapped_timestamp(on, event), "definitely-on")
        self.assertEqual(classify_mapped_timestamp(off, event), "definitely-off")
        self.assertEqual(classify_mapped_timestamp(boundary_overlap, event), "ambiguous")

    def test_capture_interval_must_clear_gate_edges_and_all_gaps(self) -> None:
        events = (
            MappedDeviceInterval(
                start=MappedTimestamp(20, 20, 20.0, 2),
                end=MappedTimestamp(30, 30, 30.0, 2)),
            MappedDeviceInterval(
                start=MappedTimestamp(40, 40, 40.0, 2),
                end=MappedTimestamp(50, 50, 50.0, 2)),
        )
        on = MappedDeviceInterval(
            start=MappedTimestamp(24, 24, 24.0, 1),
            end=MappedTimestamp(26, 26, 26.0, 1))
        gap = MappedDeviceInterval(
            start=MappedTimestamp(34, 34, 34.0, 1),
            end=MappedTimestamp(36, 36, 36.0, 1))
        boundary = MappedDeviceInterval(
            start=MappedTimestamp(28, 28, 28.0, 1),
            end=MappedTimestamp(32, 32, 32.0, 1))

        self.assertEqual(classify_mapped_interval(on, events), "definitely-on")
        self.assertEqual(classify_mapped_interval(gap, events), "definitely-off")
        self.assertEqual(classify_mapped_interval(boundary, events), "ambiguous")

    def test_short_capture_uses_correlated_clock_map_uncertainty(self) -> None:
        event = MappedDeviceInterval(
            start=MappedTimestamp(0, 0, -500_000.0, 1_000),
            end=MappedTimestamp(1, 1, 500_000.0, 1_000),
        )
        capture = MappedDeviceInterval(
            start=MappedTimestamp(100, 100, 10_000.0, 100_000),
            end=MappedTimestamp(101, 101, 11_000.0, 100_000),
        )
        self.assertEqual(classify_mapped_interval(capture, [event]), "definitely-on")

    def test_interval_rejects_reversed_observation_and_bad_event_items(self) -> None:
        reversed_interval = MappedDeviceInterval(
            start=MappedTimestamp(2, 2, 20.0, 2),
            end=MappedTimestamp(1, 1, 10.0, 2))
        event = MappedDeviceInterval(
            start=MappedTimestamp(0, 0, 0.0, 0),
            end=MappedTimestamp(10, 10, 10.0, 0))
        with self.assertRaisesRegex(ValueError, "end precedes its start"):
            classify_mapped_interval(reversed_interval, [event])
        with self.assertRaisesRegex(ValueError, "mapped device intervals"):
            classify_mapped_interval(event, [object()])

    def test_requests_outside_the_fit_span_are_rejected_without_extrapolation(self) -> None:
        mapper = DeviceClockMap.fit(_linear_exchanges([100, 1_100]))
        for outside in (50, 1_200):
            with self.subTest(outside=outside), self.assertRaisesRegex(
                    ValueError, "outside the fitted SYNC span"):
                mapper.map_timestamp(outside)

    def test_malformed_nonmonotonic_and_impossible_exchanges_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "at least two"):
            DeviceClockMap.fit(_linear_exchanges([100]))

        with self.assertRaisesRegex(ValueError, "host receive must follow"):
            DeviceClockMap.fit([
                SyncExchange(10_000, 100, 110, 9_999),
                SyncExchange(20_000, 1_100, 1_110, 40_000),
            ])

        with self.assertRaisesRegex(ValueError, "overlap or are not ordered"):
            DeviceClockMap.fit([
                SyncExchange(10_000, 100, 110, 30_000),
                SyncExchange(29_999, 1_100, 1_110, 50_000),
            ])

        with self.assertRaisesRegex(ValueError, "device time is nonmonotonic"):
            DeviceClockMap.fit([
                SyncExchange(10_000, 2_000, 2_010, 30_000),
                SyncExchange(40_000, 1_000, 1_010, 60_000),
            ])

        with self.assertRaisesRegex(ValueError, "device service time exceeds"):
            DeviceClockMap.fit([
                SyncExchange(10_000, 100, 110, 10_500),
                SyncExchange(20_000, 1_100, 1_110, 20_500),
            ])

        with self.assertRaisesRegex(ValueError, "device receive must be an integer"):
            DeviceClockMap.fit([
                SyncExchange(10_000, True, 110, 30_000),
                SyncExchange(40_000, 1_100, 1_110, 60_000),
            ])

    def test_invalid_raw_range_and_reversed_event_interval_are_rejected(self) -> None:
        mapper = DeviceClockMap.fit(_linear_exchanges([100, 1_100]))
        with self.assertRaisesRegex(ValueError, "device timestamp must be an integer"):
            mapper.map_timestamp(True)
        with self.assertRaisesRegex(ValueError, "device timestamp must be an integer"):
            mapper.map_timestamp(MICROS_MODULUS)
        with self.assertRaisesRegex(ValueError, "end precedes its start"):
            mapper.map_interval(900, 200)


if __name__ == "__main__":
    unittest.main()

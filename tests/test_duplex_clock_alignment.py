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
                      intercept_ns: int = 1_000_000,
                      device_rate_ppm: float = 0.0) -> list[SyncExchange]:
    offsets = host_midpoint_offsets_ns or [0] * len(device_receives)
    host_ns_per_device_us = 1_000.0 / (1.0 + device_rate_ppm / 1_000_000.0)
    result = []
    for receive_us, offset in zip(device_receives, offsets):
        midpoint_us = receive_us + device_service_us / 2
        host_midpoint_ns = int(round(
            intercept_ns + midpoint_us * host_ns_per_device_us + offset))
        result.append(SyncExchange(
            host_send_perf_counter_ns=int(round(host_midpoint_ns - host_rtt_ns / 2)),
            device_receive_micros=receive_us % MICROS_MODULUS,
            device_send_micros=(receive_us + device_service_us) % MICROS_MODULUS,
            host_receive_perf_counter_ns=int(round(host_midpoint_ns + host_rtt_ns / 2)),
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

    def test_independent_clock_skews_recover_across_wrap_and_classify_conservatively(self) -> None:
        base_us = MICROS_MODULUS - 50_000
        receives = [base_us, base_us + 1_000,
                    base_us + 100_000, base_us + 101_000]
        host_anchor_ns = 10_000_000_000
        clock_maps = {}

        for name, rate_ppm in (("source_fast", 300.0), ("receiver_slow", -450.0)):
            host_ns_per_device_us = 1_000.0 / (1.0 + rate_ppm / 1_000_000.0)
            intercept_ns = int(round(
                host_anchor_ns - base_us * host_ns_per_device_us))
            exchanges = _linear_exchanges(
                receives, host_rtt_ns=20_000, device_service_us=10,
                intercept_ns=intercept_ns, device_rate_ppm=rate_ppm)
            self.assertGreater(exchanges[1].device_receive_micros,
                              exchanges[2].device_receive_micros)

            mapper = DeviceClockMap.fit(exchanges)
            inferred_rate_ppm = (
                1_000.0 / mapper.slope_ns_per_microsecond - 1.0) * 1_000_000.0
            self.assertAlmostEqual(inferred_rate_ppm, rate_ppm, delta=1.0)
            self.assertGreater(mapper.uncertainty_ns, 0)
            self.assertEqual(mapper.map_timestamp(50).unwrapped_device_micros,
                             MICROS_MODULUS + 50)
            clock_maps[name] = mapper

        source_clock = clock_maps["source_fast"]
        receiver_clock = clock_maps["receiver_slow"]

        def raw_at_host_time(mapper: DeviceClockMap, host_ns: int) -> int:
            unwrapped_us = round(
                (host_ns - mapper.intercept_ns) /
                mapper.slope_ns_per_microsecond)
            return unwrapped_us % MICROS_MODULUS

        event = source_clock.map_interval(
            raw_at_host_time(source_clock, host_anchor_ns + 20_000_000),
            raw_at_host_time(source_clock, host_anchor_ns + 80_000_000),
        )
        observation_on = receiver_clock.map_interval(
            raw_at_host_time(receiver_clock, host_anchor_ns + 40_000_000),
            raw_at_host_time(receiver_clock, host_anchor_ns + 60_000_000),
        )
        observation_off = receiver_clock.map_interval(
            raw_at_host_time(receiver_clock, host_anchor_ns + 5_000_000),
            raw_at_host_time(receiver_clock, host_anchor_ns + 10_000_000),
        )
        observation_at_edge = receiver_clock.map_interval(
            raw_at_host_time(receiver_clock, host_anchor_ns + 19_995_000),
            raw_at_host_time(receiver_clock, host_anchor_ns + 20_005_000),
        )

        self.assertEqual(classify_mapped_interval(observation_on, [event]),
                         "definitely-on")
        self.assertEqual(classify_mapped_interval(observation_off, [event]),
                         "definitely-off")
        self.assertEqual(classify_mapped_interval(observation_at_edge, [event]),
                         "ambiguous")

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

    def test_legal_worst_case_envelopes_can_leave_a_pulse_without_a_row(self) -> None:
        # A legal 8 ms fourth pulse at [68.2, 76.2] ms, with each independent
        # clock at its 1.25 ms bound and a 100 us edge bracket, leaves only
        # [70.70005, 73.69995] ms for a complete 2 us row transaction.
        event = MappedDeviceInterval(
            start=MappedTimestamp(0, 0, 68_200_000, 1_250_050),
            end=MappedTimestamp(1, 1, 76_200_000, 1_250_050),
        )

        def row(start_ns: int) -> MappedDeviceInterval:
            uncertainty = 1_250_000
            return MappedDeviceInterval(
                start=MappedTimestamp(0, 0, start_ns, uncertainty),
                end=MappedTimestamp(2, 2, start_ns + 2_000, uncertainty),
            )

        # Row 23 is at +70 ms. Row 24 is nominally +73 ms and is legally
        # 1 ms late at +74 ms.
        states = [classify_mapped_interval(candidate, [event])
                  for candidate in (row(70_000_000), row(74_000_000))]
        self.assertEqual(states, ["ambiguous", "ambiguous"])
        self.assertNotIn("definitely-on", states)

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

from __future__ import annotations

import math
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266.burst_template import (  # noqa: E402
    BANK_FIRST_OFFSET_US,
    BANK_ROW_PERIOD_US,
    EDGE_LATENESS_BUDGET_US,
    EDGE_LATENESS_SCENARIOS,
    PULSE_GAP_US,
    PULSE_ON_US,
    PULSE_TOTAL_US,
    SEARCH_MAX_OFFSET_US,
    SEARCH_MIN_OFFSET_US,
    SEARCH_STEP_US,
    _pulse_on,
    _template,
    _template_with_edge_lateness,
    analyze_burst_template,
    load_tx021_q_distributions,
    q_windows_raw32,
    score_bank,
)


def _word(a: int, b: int, upper: int = 0) -> int:
    return (upper << 20) | ((b & 0x3FF) << 10) | (a & 0x3FF)


def _reference_q(payload: bytes, sample_count: int, window_size: int) -> tuple[float, ...]:
    values = []
    for offset in range(0, sample_count, window_size):
        norm2 = 0.0
        for index in range(offset, offset + window_size):
            word = struct.unpack_from("<I", payload, index * 4)[0]
            a = word & 1023
            b = (word >> 10) & 1023
            if a >= 512:
                a -= 1024
            if b >= 512:
                b -= 1024
            norm2 += (a * a + b * b) / (512.0 * 512.0)
        values.append(math.sqrt(norm2 / window_size))
    return tuple(values)


def _reference_score(q_values: tuple[float, ...], row_count: int) -> float:
    best = -1.0
    for delta in range(SEARCH_MIN_OFFSET_US, SEARCH_MAX_OFFSET_US + 1, SEARCH_STEP_US):
        labels = [
            int(_pulse_on(BANK_FIRST_OFFSET_US + i * BANK_ROW_PERIOD_US - delta))
            for i in range(row_count)
        ]
        mean_x = sum(q_values) / len(q_values)
        mean_y = sum(labels) / len(labels)
        covariance = sum((x - mean_x) * (y - mean_y)
                         for x, y in zip(q_values, labels))
        scale_x = sum((x - mean_x) ** 2 for x in q_values)
        scale_y = sum((y - mean_y) ** 2 for y in labels)
        value = covariance / math.sqrt(scale_x * scale_y) if scale_x and scale_y else 0.0
        best = max(best, value)
    return best


class BurstTemplateTests(unittest.TestCase):
    def test_q_windows_match_independent_signed10_reference_and_ignore_upper_bits(self) -> None:
        components = [(-512, 511), (-1, 1), (0, 0), (511, -512)] * 2
        payload = b"".join(
            struct.pack("<I", _word(a, b, upper=0xA5 + index))
            for index, (a, b) in enumerate(components)
        )
        self.assertEqual(q_windows_raw32(payload, 8, 4),
                         _reference_q(payload, 8, 4))

    def test_q_windows_reject_bad_lengths_and_non_dividing_windows(self) -> None:
        with self.assertRaises(ValueError):
            q_windows_raw32(b"\0" * 8, 4, 4)
        with self.assertRaises(ValueError):
            q_windows_raw32(b"\0" * 16, 4, 3)

    def test_template_covers_four_fixed_pulses_and_stops_at_seventy_ms(self) -> None:
        self.assertEqual(PULSE_TOTAL_US, 70_000)
        self.assertTrue(_pulse_on(0))
        self.assertTrue(_pulse_on(PULSE_ON_US - 1))
        self.assertFalse(_pulse_on(PULSE_ON_US))
        self.assertFalse(_pulse_on(PULSE_ON_US + PULSE_GAP_US - 1))
        self.assertTrue(_pulse_on(2 * (PULSE_ON_US + PULSE_GAP_US)))
        self.assertTrue(_pulse_on(PULSE_TOTAL_US - 1))
        self.assertFalse(_pulse_on(PULSE_TOTAL_US))

    def test_32_rows_extend_coverage_to_final_on_interval(self) -> None:
        for delta in (-5000, 0, 5000):
            labels31 = _template(31, delta)
            labels32 = _template(32, delta)
            self.assertEqual(len(labels31), 31)
            self.assertEqual(len(labels32), 32)
            source_time31 = BANK_FIRST_OFFSET_US + 30 * BANK_ROW_PERIOD_US - delta
            source_time32 = BANK_FIRST_OFFSET_US + 31 * BANK_ROW_PERIOD_US - delta
            self.assertEqual(labels31[-1], int(_pulse_on(source_time31)))
            self.assertEqual(labels32[-1], int(_pulse_on(source_time32)))
        self.assertEqual(BANK_FIRST_OFFSET_US + 30 * BANK_ROW_PERIOD_US, 67_000)
        self.assertEqual(BANK_FIRST_OFFSET_US + 31 * BANK_ROW_PERIOD_US, 69_200)

    def test_fixed_phase_search_recovers_synthetic_template_with_independent_reference(self) -> None:
        row_count = 32
        true_delta = 2750
        labels = _template(row_count, true_delta)
        q_values = tuple(0.62 if bit else 0.008 for bit in labels)
        result = score_bank(q_values)
        self.assertAlmostEqual(result["score_r_max"], 1.0, places=12)
        self.assertEqual(
            tuple(_pulse_on(BANK_FIRST_OFFSET_US + index * BANK_ROW_PERIOD_US
                            - result["best_phase_offset_us"])
                  for index in range(row_count)),
            tuple(bool(value) for value in labels),
        )
        self.assertAlmostEqual(result["score_r_max"],
                               _reference_score(q_values, row_count), places=12)

    def test_constant_stationary_bank_has_zero_template_score(self) -> None:
        self.assertEqual(score_bank([0.01] * 31)["score_r_max"], 0.0)

    def test_fixed_search_grid_is_symmetric_and_includes_both_bounds(self) -> None:
        deltas = tuple(range(SEARCH_MIN_OFFSET_US,
                             SEARCH_MAX_OFFSET_US + 1, SEARCH_STEP_US))
        self.assertEqual(deltas[0], -5000)
        self.assertEqual(deltas[-1], 5000)
        self.assertEqual(len(deltas), 41)

    def test_edge_lateness_scenarios_stay_within_fixed_budget(self) -> None:
        self.assertEqual(len(next(iter(EDGE_LATENESS_SCENARIOS.values()))), 8)
        for scenario, lateness in EDGE_LATENESS_SCENARIOS.items():
            self.assertEqual(lateness[0], 0, scenario)
            self.assertLessEqual(max(lateness), EDGE_LATENESS_BUDGET_US, scenario)
        for delta in (-5000, 0, 5000):
            self.assertEqual(
                _template_with_edge_lateness(
                    32, delta, EDGE_LATENESS_SCENARIOS["edges_on_time"]
                ),
                _template(32, delta),
            )
        delayed_on = _template_with_edge_lateness(
            32, 0, EDGE_LATENESS_SCENARIOS["on_edges_2ms_late"]
        )
        self.assertEqual(delayed_on[9], 0)  # second pulse starts at 22 ms
        delayed_off = _template_with_edge_lateness(
            32, 0, EDGE_LATENESS_SCENARIOS["off_edges_2ms_late"]
        )
        self.assertEqual(delayed_off[4], 1)  # first pulse ends at 12 ms

    def test_small_analysis_reports_fixed_gate_and_edge_sensitivity(self) -> None:
        root = Path(__file__).resolve().parents[1]
        result = analyze_burst_template(root, banks_per_class=100)
        for row_count in ("31", "32"):
            simulation = result["simulation_results"][row_count]
            self.assertEqual(simulation["fixed_score_gate_r"], 0.65)
            zero_late = simulation["positive_edge_lateness_sensitivity"]
            self.assertEqual(zero_late["scenarios"]["edges_on_time"]
                             ["hit_count_at_same_fixed_gate"],
                             simulation["positive"]["hit_count_at_fixed_gate"])
            self.assertEqual(zero_late["scenarios"]["edges_on_time"]
                             ["score_quantiles"],
                             simulation["positive"]["score_quantiles"])
            self.assertIn("with replacement", simulation["interpretation"])
            self.assertIn("bounded-active-stationary", simulation["null"])

    def test_tx021_corpus_is_hash_bound_and_uses_flat_30ms_activity(self) -> None:
        root = Path(__file__).resolve().parents[1]
        result = load_tx021_q_distributions(root)
        self.assertEqual(result["condition_capture_counts"], {
            "source-off": 6, "arm-only": 6, "bounded-active": 6,
        })
        self.assertFalse(result["source_pattern"]["four_pulse_toneburst_labeled_in_TX021"])
        self.assertEqual(result["source_pattern"]["commanded_pulse_ms"], 30)
        self.assertEqual({len(row["q64"]) for row in result["captures"]}, {32})


if __name__ == "__main__":
    unittest.main()

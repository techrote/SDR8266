from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266.rawburst_placement import (  # noqa: E402
    CELLS, MAX_ASSIGNMENT_MEDIAN_DELTA, analyze_metrics, build_schedule,
    registered_gates_spec,
    validate_schedule,
)
from sdr8266.rawburst_gates import (  # noqa: E402
    MIN_SOURCE_GATE_MARGIN_AT_CAP20_WRITE_US,
)


def metrics(*, source_dplus: float = 0.00027,
            active_coherence: float = 0.99,
            receiver_selectors: tuple[int, ...] = (1,),
            source_selectors: tuple[int, ...] = (1,)) -> list[dict[str, object]]:
    schedule = build_schedule(8266)
    slopes = {
        "receiver_dminus6": 0.00010,
        "source_dminus6": 0.00011,
        "receiver_dplus6": 0.00025,
        "source_dplus6": source_dplus,
    }
    result = []
    for row in schedule:
        active = row["condition"] == "active"
        index = sum(1 for prior in result if prior["condition"] == "active")
        result.append({
            "pair_id": row["pair_id"], "cell_id": row["cell_id"],
            "condition": row["condition"],
            "sequence_index": row["sequence_index"],
            "block": row["block"],
            "active": row["active"],
            "source_off_control": row["source_off_control"],
            "source_pll_offset_units_requested": row["source_pll_offset_units_requested"],
            "receiver_pll_offset_units_requested": row["receiver_pll_offset_units_requested"],
            "relative_tx_to_rx_pll_offset_units_requested": (
                row["relative_tx_to_rx_pll_offset_units_requested"]),
            "sample_count": 2048,
            "phase_slope_cycles_per_sample": slopes[row["cell_id"]],
            "lag1_coherence": active_coherence if active else 0.2,
            "receiver_requested_offset_helper_called": row["receiver_pll_offset_units_requested"] != 0,
            "source_requested_offset_helper_called": (
                row["source_pll_offset_units_requested"] != 0 if active else None),
            "receiver_phy_xtal_selector_sampled": receiver_selectors[index % len(receiver_selectors)],
            "source_phy_xtal_selector_sampled": (
                source_selectors[index % len(source_selectors)] if active else None),
        })
    return result


class RawburstPlacementScheduleTests(unittest.TestCase):
    def test_registered_gates_pin_source_admission_margin(self) -> None:
        gate = registered_gates_spec()["source_gate_admission"]
        self.assertEqual(gate["required_active_captures"], 16)
        self.assertEqual(
            gate["minimum_margin_at_cap20_host_write_us"],
            MIN_SOURCE_GATE_MARGIN_AT_CAP20_WRITE_US,
        )
        self.assertIn("gate_readback_reply_to_cap20_write_ms", gate["margin_calculation"])

    def test_schedule_is_balanced_randomized_and_sham_tx_is_really_zero(self) -> None:
        schedule = build_schedule(8266)
        validate_schedule(schedule)
        self.assertEqual(len(schedule), 32)
        self.assertEqual(sum(row["active"] for row in schedule), 16)
        for cell_id in CELLS:
            cell = [row for row in schedule if row["cell_id"] == cell_id]
            self.assertEqual(sum(row["active"] for row in cell), 4)
            self.assertEqual(sum(not row["active"] for row in cell), 4)
            self.assertEqual(sum(row["condition"] == "active"
                                 for row in cell if min(
                                     (x for x in cell if x["pair_id"] == row["pair_id"]),
                                     key=lambda x: x["sequence_index"]) is row), 2)
            for row in cell:
                if not row["active"]:
                    self.assertEqual(row["source_pll_offset_units_requested"], 0)
                    self.assertEqual(row["relative_tx_to_rx_pll_offset_units_requested"],
                                     -row["receiver_pll_offset_units_requested"])

    def test_schedule_rejects_sham_that_claims_active_tx_offset(self) -> None:
        schedule = build_schedule(8266)
        sham = next(row for row in schedule
                    if row["condition"] == "source_off" and
                    row["paired_active_source_offset_units"] != 0)
        sham["source_pll_offset_units_requested"] = sham["paired_active_source_offset_units"]
        with self.assertRaisesRegex(ValueError, "source offset"):
            validate_schedule(schedule)

    def test_consistent_assignment_passes_only_with_source_association_and_selector_stability(self) -> None:
        result = analyze_metrics(metrics(), schedule=build_schedule(8266))
        self.assertEqual(result["source_association_gate"]["result"], "PASS")
        self.assertEqual(result["phase_interpretability_gate"]["result"], "PASS")
        self.assertEqual(result["result"], "ASSIGNMENT-CONSISTENT-WITHIN-SCREEN-TOLERANCE")
        self.assertLessEqual(
            result["same_relative_setting_assignment_comparisons"]["+6"]
            ["median_source_minus_receiver_cycles_per_sample"], MAX_ASSIGNMENT_MEDIAN_DELTA)

    def test_assignment_difference_is_reported_as_board_pair_result(self) -> None:
        result = analyze_metrics(metrics(source_dplus=0.00040), schedule=build_schedule(8266))
        self.assertEqual(result["result"], "ASSIGNMENT-DEPENDENT-ON-THIS-BOARD-PAIR")
        self.assertFalse(result["same_relative_setting_assignment_comparisons"]["+6"]
                         ["within_screen_tolerance_gate_pass"])

    def test_single_block_outlier_does_not_create_assignment_dependence(self) -> None:
        rows = metrics()
        outlier = next(row for row in rows if row["cell_id"] == "source_dplus6" and
                       row["condition"] == "active")
        outlier["phase_slope_cycles_per_sample"] = 0.00080
        result = analyze_metrics(rows, schedule=build_schedule(8266))
        sign = result["same_relative_setting_assignment_comparisons"]["+6"]
        self.assertFalse(sign["assignment_dependent_gate_pass"])
        self.assertEqual(result["result"], "ASSIGNMENT-CONSISTENT-WITHIN-SCREEN-TOLERANCE")

    def test_analysis_rejects_mismatched_frozen_sequence_or_helper_state(self) -> None:
        rows = metrics()
        rows[0]["condition"] = "source_off"
        with self.assertRaises(ValueError):
            analyze_metrics(rows, schedule=build_schedule(8266))
        rows = metrics()
        active_offset = next(row for row in rows if row["condition"] == "active" and
                             row["source_pll_offset_units_requested"] != 0)
        active_offset["source_requested_offset_helper_called"] = False
        with self.assertRaisesRegex(ValueError, "source offset-helper state"):
            analyze_metrics(rows, schedule=build_schedule(8266))

    def test_failed_association_or_phase_coherence_stays_inconclusive(self) -> None:
        rows = metrics()
        for row in rows[:12]:
            if row["condition"] == "active":
                row["lag1_coherence"] = 0.75
        result = analyze_metrics(rows, schedule=build_schedule(8266))
        self.assertEqual(result["phase_interpretability_gate"]["result"], "INCONCLUSIVE")
        self.assertEqual(result["result"], "INCONCLUSIVE")

    def test_unassociated_assignment_cell_cannot_drive_global_result(self) -> None:
        rows = metrics(source_dplus=0.00040)
        for row in rows:
            if row["cell_id"] == "source_dplus6" and row["condition"] == "source_off":
                row["lag1_coherence"] = 0.99
        result = analyze_metrics(rows, schedule=build_schedule(8266))
        association = result["source_association_gate"]
        self.assertEqual(association["pooled_diagnostic_result"], "PASS")
        self.assertEqual(association["active_coherence_greater_than_paired_source_off"], 12)
        self.assertEqual(association["per_cell"]["source_dplus6"]["result"], "INCONCLUSIVE")
        plus = result["same_relative_setting_assignment_comparisons"]["+6"]
        self.assertFalse(plus["both_assignment_cells_source_associated"])
        self.assertFalse(plus["assignment_dependent_gate_pass"])
        self.assertEqual(result["result"], "INCONCLUSIVE")

    def test_selector_change_blocks_assignment_comparison(self) -> None:
        result = analyze_metrics(
            metrics(receiver_selectors=(1, 2)), schedule=build_schedule(8266))
        self.assertFalse(result["phy_xtal_selector_values"]["values_valid_and_stable"])
        self.assertEqual(result["result"], "INCONCLUSIVE")


if __name__ == "__main__":
    unittest.main()

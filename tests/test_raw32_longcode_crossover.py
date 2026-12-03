from __future__ import annotations

import sys
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_longcode_crossover import (  # noqa: E402
    ACTIVE_EVENT_COUNT,
    BLOCK_COUNT,
    CAPTURE_COUNT,
    COMMAND_DURATION_CAP_MS,
    CONDITIONS,
    GEOMETRY_SCHEMA,
    POSITION_SCHEMA,
    PositionConfirmationSequence,
    RECEIVERS,
    assignment_for_block,
    confirmation_token,
    confirm_block_positions,
    crossover_contract,
    expected_schedule,
    validate_position_geometry,
    validate_schedule,
)
from preview_raw32_longcode_crossover import preview  # noqa: E402


def _positions() -> dict[str, object]:
    return {
        "schema": GEOMETRY_SCHEMA,
        "coordinate_datum": {
            "source_point": "center of Board B antenna element at fixed bench mark",
            "receiver_point": "center of receiver antenna element at P1/P2 mark",
            "bearing_zero_mark": "bench tape line from source mark toward north wall",
        },
        "bearing_convention": "degrees clockwise from bearing_zero_mark viewed from above",
        "height_datum": "vertical distance from tabletop to antenna element center",
        "orientation_convention": "0 degrees is the receiver antenna axis toward the bench front",
        "source": {
            "height_cm": 90,
            "orientation_deg": 0,
            "cable_route": "behind source along the marked north bench edge",
            "nearby_conductors": {
                "status": "NONE_OBSERVED",
                "description": "none observed within the recorded 30 cm inspection zone",
            },
            "placement_fixation": "Board B cradle fixed to the marked source point",
        },
        "P1": {
            "distance_cm_from_B": 40,
            "bearing_deg_from_B": 15,
            "height_cm": 90,
            "orientation_deg": 0,
            "distance_method": "steel tape between the defined antenna centers",
            "cable_route": "along north edge, 20 cm slack",
            "nearby_conductors": {
                "status": "NONE_OBSERVED",
                "description": "none observed within the recorded 30 cm inspection zone",
            },
            "placement_fixation": "position marked on bench with removable tape",
        },
        "P2": {
            "distance_cm_from_B": 80,
            "bearing_deg_from_B": 195,
            "height_cm": 90,
            "orientation_deg": 0,
            "distance_method": "steel tape between the defined antenna centers",
            "cable_route": "along south edge, 20 cm slack",
            "nearby_conductors": {
                "status": "OBSERVED",
                "description": "USB cable and bench frame within the inspection zone",
            },
            "placement_fixation": "position marked on bench with removable tape",
        },
    }


class Raw32LongCodeCrossoverTests(unittest.TestCase):
    def test_schedule_is_seeded_randomized_balanced_and_temporally_stratified(self):
        first = expected_schedule(0x8266C0DE)
        self.assertEqual(first, expected_schedule(0x8266C0DE))
        self.assertEqual(len(first), CAPTURE_COUNT)
        self.assertEqual([row["sequence"] for row in first], list(range(1, 49)))
        self.assertEqual(sum(row["condition"] == "bounded-active" for row in first),
                         ACTIVE_EVENT_COUNT)
        cells = Counter((row["receiver_alias"], row["receiver_position"], row["condition"])
                        for row in first)
        for receiver in RECEIVERS:
            for position in ("P1", "P2"):
                for condition in CONDITIONS:
                    self.assertEqual(cells[(receiver, position, condition)], 4)
        assignments = [assignment_for_block(first, block)["position_assignment_id"]
                       for block in range(1, BLOCK_COUNT + 1)]
        self.assertEqual(len(set(assignments)), 2)
        for start in (0, 4):
            self.assertEqual(Counter(assignments[start:start + 4]),
                             Counter({"A-P1_C-P2": 2, "A-P2_C-P1": 2}))
        self.assertFalse(all(a != b for a, b in zip(assignments, assignments[1:])))
        self.assertTrue(all(not (assignments[i] == assignments[i + 1] == assignments[i + 2])
                            for i in range(len(assignments) - 2)))
        orders = {
            tuple(assignment_for_block(expected_schedule(seed), block)["position_assignment_id"]
                  for block in range(1, BLOCK_COUNT + 1))
            for seed in range(64)
        }
        self.assertGreater(len(orders), 1)
        validate_schedule(first, 0x8266C0DE)

    def test_schedule_rejects_position_assignment_mutation(self):
        schedule = expected_schedule(7)
        schedule[0]["receiver_position"] = "P2" if schedule[0]["receiver_position"] == "P1" else "P1"
        with self.assertRaisesRegex(ValueError, "deterministic 8-block"):
            validate_schedule(schedule, 7)

    def test_position_geometry_requires_distinct_marked_locations(self):
        normalized = validate_position_geometry(_positions())
        self.assertEqual(normalized["P1"]["distance_cm_from_B"], 40.0)
        self.assertEqual(normalized["coordinate_datum"]["source_point"],
                         _positions()["coordinate_datum"]["source_point"])
        self.assertEqual(normalized["P1"]["nearby_conductors"]["status"],
                         "NONE_OBSERVED")
        self.assertEqual(normalized["source"]["height_cm"], 90.0)
        self.assertEqual(normalized["source"]["orientation_deg"], 0.0)
        self.assertIn("not a pure translation", crossover_contract()["position_effect_scope"])
        same = _positions()
        same["P2"] = dict(same["P1"])
        with self.assertRaisesRegex(ValueError, "distinct"):
            validate_position_geometry(same)
        same = _positions()
        same["P2"] = {**same["P1"], "cable_route": "separate cable route"}
        with self.assertRaisesRegex(ValueError, "distinct"):
            validate_position_geometry(same)

    def test_position_geometry_rejects_nonfinite_and_missing_cable_record(self):
        bad = _positions()
        bad["P1"]["bearing_deg_from_B"] = float("nan")
        with self.assertRaisesRegex(ValueError, "finite"):
            validate_position_geometry(bad)
        bad = _positions()
        bad["P2"]["cable_route"] = " "
        with self.assertRaisesRegex(ValueError, "non-empty"):
            validate_position_geometry(bad)

    def test_position_geometry_requires_shared_conventions_and_explicit_conductor_status(self):
        bad = _positions()
        del bad["height_datum"]
        with self.assertRaisesRegex(ValueError, "versioned datum, Board B source setup"):
            validate_position_geometry(bad)
        bad = _positions()
        bad["P1"]["nearby_conductors"] = {
            "status": "NONE_OBSERVED", "description": "unknown",
        }
        with self.assertRaisesRegex(ValueError, "explicitly say none observed"):
            validate_position_geometry(bad)

    def test_confirmation_checks_radio_off_before_and_after_placement(self):
        schedule = expected_schedule(4)
        assignment = assignment_for_block(schedule, 3)
        token = confirmation_token(assignment)
        checks = iter((True, True))
        record = confirm_block_positions(
            assignment,
            position_geometry=_positions(),
            all_radios_off=lambda: next(checks),
            input_fn=lambda prompt: token)
        self.assertEqual(record["schema"], POSITION_SCHEMA)
        self.assertEqual(record["receiver_positions"], assignment["receiver_positions"])
        self.assertTrue(record["all_radios_off_before_and_after"])
        self.assertIn("not a pure translation", record["position_measurement_scope"])

    def test_confirmation_refuses_move_without_initial_radio_off(self):
        assignment = assignment_for_block(expected_schedule(3), 1)
        ask = mock.Mock(return_value=confirmation_token(assignment))
        with self.assertRaisesRegex(RuntimeError, "before moving"):
            confirm_block_positions(assignment, position_geometry=_positions(),
                                    all_radios_off=lambda: False, input_fn=ask)
        ask.assert_not_called()

    def test_confirmation_refuses_non_radio_off_after_move(self):
        assignment = assignment_for_block(expected_schedule(3), 1)
        token = confirmation_token(assignment)
        off_checks = iter((True, False))
        with self.assertRaisesRegex(RuntimeError, "after the placement"):
            confirm_block_positions(assignment, position_geometry=_positions(),
                                    all_radios_off=lambda: next(off_checks),
                                    input_fn=lambda _prompt: token)

    def test_confirmation_token_must_match_exact_block_assignment(self):
        assignment = assignment_for_block(expected_schedule(8), 4)
        off_checks = mock.Mock(return_value=True)
        with self.assertRaisesRegex(PermissionError, "did not match"):
            confirm_block_positions(assignment, position_geometry=_positions(),
                                    all_radios_off=off_checks,
                                    input_fn=lambda _prompt: "CONFIRM-THE-OTHER-ASSIGNMENT")
        self.assertEqual(off_checks.call_count, 1)

    def test_position_confirmation_sequence_requires_blocks_in_order(self):
        seed = 8
        schedule = expected_schedule(seed)
        sequence = PositionConfirmationSequence(schedule, seed, _positions())
        with self.assertRaisesRegex(ValueError, "expected placement confirmation for block 1"):
            sequence.confirm_next_block(
                2, all_radios_off=lambda: True, input_fn=lambda _prompt: "")
        assignment = assignment_for_block(schedule, 1)
        receipt = sequence.confirm_next_block(
            1, all_radios_off=lambda: True,
            input_fn=lambda _prompt: confirmation_token(assignment))
        self.assertEqual(receipt["block"], 1)
        self.assertEqual(sequence.next_block, 2)

    def test_preview_is_never_a_physical_plan(self):
        candidate = preview(0x8266C0DE, validate_position_geometry(_positions()))
        self.assertEqual(candidate["result"], "SCHEDULE-PREVIEW-ONLY")
        self.assertTrue(candidate["not_a_physical_plan"])
        self.assertEqual(candidate["contract"]["maximum_commanded_duration_ms"],
                         COMMAND_DURATION_CAP_MS)
        self.assertEqual(candidate["contract"]["score"]["threshold"], 0.80)
        self.assertFalse(candidate["contract"]["score"]["new_gate"])
        self.assertEqual(candidate["position_effect_scope"], crossover_contract()["position_effect_scope"])


if __name__ == "__main__":
    unittest.main()

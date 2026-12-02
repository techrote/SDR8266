from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_longcode_crossover import (  # noqa: E402
    COMMAND_DURATION_CAP_MS,
    GEOMETRY_SCHEMA,
    crossover_contract,
    expected_schedule,
    validate_position_geometry,
)
import preregister_raw32_longcode_pilot as pilot_plan  # noqa: E402
import preregister_raw32_longcode_crossover as plan_tool  # noqa: E402


def _geometry():
    return validate_position_geometry({
        "schema": GEOMETRY_SCHEMA,
        "coordinate_datum": {
            "source_point": "Board B antenna element center at fixed bench mark",
            "receiver_point": "receiver antenna element center at P1/P2 mark",
            "bearing_zero_mark": "bench line from source mark toward north wall",
        },
        "bearing_convention": "degrees clockwise from zero mark viewed from above",
        "height_datum": "vertical from tabletop to antenna element center",
        "orientation_convention": "0 degrees points receiver antenna axis to bench front",
        "source": {
            "height_cm": 90,
            "orientation_deg": 0,
            "cable_route": "USB exits behind Board B and follows north bench edge",
            "nearby_conductors": {"status": "NONE_OBSERVED",
                                  "description": "none observed within 30 cm zone"},
            "placement_fixation": "Board B held in a marked nonconductive cradle",
        },
        "P1": {"distance_cm_from_B": 40, "bearing_deg_from_B": 10,
               "height_cm": 90, "orientation_deg": 0,
               "distance_method": "steel tape between defined antenna centers",
               "cable_route": "north bench edge",
               "nearby_conductors": {"status": "NONE_OBSERVED",
                                     "description": "none observed in 30 cm zone"},
               "placement_fixation": "removable tape mark on bench"},
        "P2": {"distance_cm_from_B": 80, "bearing_deg_from_B": 190,
               "height_cm": 90, "orientation_deg": 0,
               "distance_method": "steel tape between defined antenna centers",
               "cable_route": "south bench edge",
               "nearby_conductors": {"status": "OBSERVED",
                                     "description": "bench frame within 30 cm zone"},
               "placement_fixation": "removable tape mark on bench"},
    })


class CrossoverPlanValidationTests(unittest.TestCase):
    def _fixture(self, folder: Path):
        plan_path = folder / "preregistration.json"
        preflight_path = folder / "preflight" / "collection.json"
        preflight_path.parent.mkdir(parents=True)
        preflight_path.write_text("{}\n", encoding="utf-8")
        geometry = _geometry()
        identities = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}
        boards = {alias: {"usb_identity_sha256": identities[alias],
                          "port_at_preflight": f"COM-{alias}"}
                  for alias in "ABC"}
        collection_ref = {"file": plan_tool._relative(preflight_path),
                          "sha256": plan_tool._sha256(preflight_path.read_bytes())}
        board_refs = {alias: {"file": f"preflight/{alias}.json", "sha256": str(i) * 64}
                      for i, alias in enumerate("ABC", start=1)}
        implementation = {
            relative: plan_tool._source_sha256(plan_tool._repo_path(relative, "source"))
            for relative in plan_tool.IMPLEMENTATION_FILES
        }
        artifacts = {key: {"image_file": f"fake/{key}.bin", "image_sha256": "B" * 64,
                           "image_bytes": 1, "receipt_file": f"fake/{key}.json",
                           "receipt_sha256": "C" * 64}
                     for key in plan_tool.ARTIFACT_KEYS}
        seed = 0x8266C0DE
        contract = crossover_contract()
        plan = {
            "schema": plan_tool.PLAN_SCHEMA,
            "mission": plan_tool.MISSION,
            "result": "NOT-RUN",
            "scientific_question": plan_tool.SCIENTIFIC_QUESTION,
            "hypotheses": dict(plan_tool.SCIENTIFIC_HYPOTHESES),
            "repository_head_at_freeze": "1" * 40,
            "created_utc": datetime(2026, 12, 2, 10, tzinfo=timezone.utc).isoformat(),
            "schedule_seed": f"{seed:016X}",
            "schedule": expected_schedule(seed),
            "position_geometry": geometry,
            "position_geometry_sha256": plan_tool._position_geometry_hash(geometry),
            "source_setup_sha256": plan_tool._position_geometry_hash(geometry["source"]),
            "position_effect_scope": contract["position_effect_scope"],
            "source_location": {
                "board_alias": "B",
                "movement": "fixed for every block and capture",
                "reference_origin": geometry["coordinate_datum"]["source_point"],
            },
            "position_confirmation": {
                "per_block_operator_confirmation_required": True,
                "confirmation_schema": "sdr8266-raw32-position-record/2",
                "exact_token_template": "CONFIRM-BLOCK-{block:02d}-A@{P1|P2}-C@{P1|P2}-RADIOS-OFF",
                "identity_bound_all_board_off_receipts_before_and_after": True,
                "position_receipt_persisted_before_first_block_capture": True,
            },
            "experiment_contract": contract,
            "replication": {
                "assignment_randomization": contract["assignment_randomization"],
            },
            "resource_limits": {
                "max_bounded_active_events": 16,
                "commanded_duration_per_event_ms": 3100,
                "maximum_commanded_duration_ms": COMMAND_DURATION_CAP_MS,
                "firmware_hard_stop_ms": 3300,
            },
            "usb_identity_sha256_by_alias": identities,
            "boards": boards,
            "ports": {a: boards[a]["port_at_preflight"] for a in "ABC"},
            "preflight": {"created_utc": "2026-12-02T10:00:00+00:00",
                          "max_age_seconds_at_run": plan_tool.MAX_PREFLIGHT_AGE_S,
                          "collection": collection_ref,
                          "board_receipts": board_refs},
            "implementation_file_sha256_normalized_lf": implementation,
            "artifacts": artifacts,
            "source_profile": pilot_plan._LONG_CODE_TX_PROFILE_021,
            "analysis": {
                "metric": "absolute Pearson correlation of signed-10 q rows 0..30 against the fixed code",
                "threshold": 0.80,
                "alignment_search": False,
                "polarity_search": "absolute value only",
                "guard_row_31_included": False,
                "same_detector_applied_to": ["source-off", "arm-only", "bounded-active"],
                "receiver_position_outcomes": "four separate A/C-by-P1/P2 station-bundle cells; no pooling",
                "position_effect_scope": contract["position_effect_scope"],
                "cell_pass_rule": contract["score"]["cell_pass_rule"],
                "endpoint_occupancy": "SIGNED9-RANGE-BOUNDARY-ONLY-DESCRIPTIVE; cannot change the fixed score gate",
            },
            "outputs": plan_tool._expected_outputs(plan_path),
        }
        plan_path.write_bytes(plan_tool._json_bytes(plan))
        preflight = {"created_utc": "2026-12-02T10:00:00+00:00", "boards": boards}
        bindings = {"collection": collection_ref, "boards": board_refs}
        return plan, plan_path, preflight, bindings

    def _validate(self, plan, path, preflight, bindings):
        with mock.patch.object(plan_tool, "_validate_preflight",
                               return_value=(preflight, bindings)), \
                mock.patch.object(plan_tool, "_check_artifacts"):
            return plan_tool.validate_plan_data(plan, path, live=False)

    def test_mock_plan_contract_validates_without_freezing_a_campaign(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            plan, path, preflight, bindings = self._fixture(Path(temporary))
            self.assertEqual(self._validate(plan, path, preflight, bindings), plan)

    def test_schema_three_plan_is_rejected_by_successor_contract(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            plan, path, preflight, bindings = self._fixture(Path(temporary))
            plan["schema"] = "sdr8266-raw32-longcode-crossover-plan/3"
            path.write_bytes(plan_tool._json_bytes(plan))
            with self.assertRaisesRegex(ValueError, "immutable NOT-RUN crossover plan"):
                self._validate(plan, path, preflight, bindings)

    def test_source_setup_fields_are_required_and_range_checked(self):
        geometry = _geometry()
        geometry["schema"] = "sdr8266-raw32-longcode-position-geometry/1"
        with self.assertRaisesRegex(ValueError, "schema must be sdr8266-raw32-longcode-position-geometry/2"):
            validate_position_geometry(geometry)

        geometry = _geometry()
        del geometry["source"]["cable_route"]
        with self.assertRaisesRegex(ValueError, "Board B height, orientation, cable route"):
            validate_position_geometry(geometry)

        geometry = _geometry()
        geometry["source"]["orientation_deg"] = 360
        with self.assertRaisesRegex(ValueError, "source orientation"):
            validate_position_geometry(geometry)

        geometry = _geometry()
        geometry["source"]["nearby_conductors"] = {
            "status": "NONE_OBSERVED", "description": "unknown",
        }
        with self.assertRaisesRegex(ValueError, "source.nearby_conductors must explicitly say none observed"):
            validate_position_geometry(geometry)

    def test_schedule_assignment_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            plan, path, preflight, bindings = self._fixture(Path(temporary))
            plan["schedule"][0]["receiver_position"] = (
                "P2" if plan["schedule"][0]["receiver_position"] == "P1" else "P1")
            path.write_bytes(plan_tool._json_bytes(plan))
            with self.assertRaisesRegex(ValueError, "deterministic crossover seed"):
                self._validate(plan, path, preflight, bindings)

    def test_replication_randomization_declaration_is_bound(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            plan, path, preflight, bindings = self._fixture(Path(temporary))
            plan["replication"]["assignment_randomization"] = {
                **plan["replication"]["assignment_randomization"],
                "strict_alternation_excluded": False,
            }
            path.write_bytes(plan_tool._json_bytes(plan))
            with self.assertRaisesRegex(ValueError, "replication assignment randomization"):
                self._validate(plan, path, preflight, bindings)

    def test_geometry_and_cap_tampering_are_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            plan, path, preflight, bindings = self._fixture(Path(temporary))
            plan["position_geometry"]["P1"]["distance_cm_from_B"] += 1
            path.write_bytes(plan_tool._json_bytes(plan))
            with self.assertRaisesRegex(ValueError, "geometry"):
                self._validate(plan, path, preflight, bindings)

            plan, path, preflight, bindings = self._fixture(Path(temporary) / "source")
            plan["position_geometry"]["source"]["cable_route"] = "changed source route"
            path.write_bytes(plan_tool._json_bytes(plan))
            with self.assertRaisesRegex(ValueError, "geometry"):
                self._validate(plan, path, preflight, bindings)

            plan, path, preflight, bindings = self._fixture(Path(temporary) / "scope")
            plan["analysis"]["position_effect_scope"] = "pure translation"
            path.write_bytes(plan_tool._json_bytes(plan))
            with self.assertRaisesRegex(ValueError, "fixed score definition"):
                self._validate(plan, path, preflight, bindings)

            plan, path, preflight, bindings = self._fixture(Path(temporary) / "next")
            plan["resource_limits"]["maximum_commanded_duration_ms"] += 3100
            path.write_bytes(plan_tool._json_bytes(plan))
            with self.assertRaisesRegex(ValueError, "resource limits"):
                self._validate(plan, path, preflight, bindings)

    def test_position_confirmation_schema_is_version_bound(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            plan, path, preflight, bindings = self._fixture(Path(temporary))
            plan["position_confirmation"]["confirmation_schema"] = (
                "sdr8266-raw32-position-record/1")
            path.write_bytes(plan_tool._json_bytes(plan))
            with self.assertRaisesRegex(ValueError, "position confirmation schema"):
                self._validate(plan, path, preflight, bindings)

    def test_source_location_must_match_frozen_source_coordinate_datum(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            plan, path, preflight, bindings = self._fixture(Path(temporary))
            plan["source_location"]["reference_origin"] = "unrecorded source point"
            path.write_bytes(plan_tool._json_bytes(plan))
            with self.assertRaisesRegex(ValueError, "exact frozen coordinate datum"):
                self._validate(plan, path, preflight, bindings)

    def test_question_and_hypotheses_keep_position_effect_as_station_bundle(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            plan, path, preflight, bindings = self._fixture(Path(temporary))
            plan["hypotheses"]["H_position"] = "pure translation follows P1/P2"
            path.write_bytes(plan_tool._json_bytes(plan))
            with self.assertRaisesRegex(ValueError, "distinguish receiver identity from station bundle"):
                self._validate(plan, path, preflight, bindings)

    def test_implementation_closure_hash_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            plan, path, preflight, bindings = self._fixture(Path(temporary))
            key = "tools/run_raw32_longcode_crossover.py"
            plan["implementation_file_sha256_normalized_lf"][key] = "0" * 64
            path.write_bytes(plan_tool._json_bytes(plan))
            with self.assertRaisesRegex(ValueError, "implementation changed"):
                self._validate(plan, path, preflight, bindings)

    def test_recovery_ignores_unrelated_source_but_rejects_changed_restore_helper(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            plan, path, preflight, bindings = self._fixture(Path(temporary))
            source_key = "tools/analyze_raw32_longcode_crossover.py"
            plan["implementation_file_sha256_normalized_lf"][source_key] = "0" * 64
            path.write_bytes(plan_tool._json_bytes(plan))
            with mock.patch.object(plan_tool, "_validate_preflight",
                                   return_value=(preflight, bindings)), \
                    mock.patch.object(plan_tool, "_check_artifacts") as check_artifacts:
                self.assertEqual(
                    plan_tool.validate_plan_data(plan, path, live=False, recovery=True), plan)
                check_artifacts.assert_called_once_with(plan, recovery=True)
                original_source_hash = plan_tool._source_sha256

                def changed_pilot_runner(path):
                    if path.name == "run_raw32_longcode_pilot.py":
                        return "E" * 64
                    return original_source_hash(path)

                with mock.patch.object(plan_tool, "_source_sha256",
                                       side_effect=changed_pilot_runner):
                    with self.assertRaisesRegex(ValueError, "recovery helper changed.*repository_head_at_freeze"):
                        plan_tool.validate_plan_data(plan, path, live=False, recovery=True)

    def test_recovery_artifact_hash_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            folder = Path(temporary)
            artifacts = {key: {"image_file": "unused.bin", "image_sha256": "A" * 64,
                               "image_bytes": 1, "receipt_file": "unused.json",
                               "receipt_sha256": "B" * 64}
                         for key in plan_tool.ARTIFACT_KEYS}
            for alias in "ABC":
                image = folder / f"restore-{alias}.bin"
                receipt = folder / f"restore-{alias}.json"
                image.write_bytes(bytes([ord(alias)]))
                receipt.write_bytes((alias + " build receipt\n").encode("ascii"))
                artifacts[f"restore_{alias}"] = {
                    "image_file": plan_tool._relative(image),
                    "image_sha256": plan_tool._sha256(image.read_bytes()),
                    "image_bytes": image.stat().st_size,
                    "receipt_file": plan_tool._relative(receipt),
                    "receipt_sha256": plan_tool._sha256(receipt.read_bytes()),
                }
            plan_tool._check_artifacts({"artifacts": artifacts}, recovery=True)
            (folder / "restore-B.bin").write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "restore_B image or build receipt changed"):
                plan_tool._check_artifacts({"artifacts": artifacts}, recovery=True)


if __name__ == "__main__":
    unittest.main()

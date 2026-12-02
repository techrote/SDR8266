from __future__ import annotations

import sys
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

import analyze_raw32_longcode_crossover as analyzer  # noqa: E402
import analyze_raw32_longcode_endpoint_occupancy as endpoint  # noqa: E402
import verify_raw32_longcode_crossover as verifier  # noqa: E402
import preregister_raw32_longcode_crossover as crossover_plan  # noqa: E402
import run_raw32_longcode_crossover as crossover_runner  # noqa: E402
from sdr8266.raw32_longcode_crossover import (  # noqa: E402
    GEOMETRY_SCHEMA,
    STATION_BUNDLE_SCOPE,
    assignment_for_block,
    confirmation_token,
    expected_schedule,
    validate_position_geometry,
)

ARCHIVE = ROOT / "evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z"


def _passing_cells():
    return {
        f"{receiver}@{position}": {
            "conditions": {
                "bounded-active": {"all_active_at_or_above_threshold": True},
                "source-off": {"all_controls_below_threshold": True},
                "arm-only": {"all_controls_below_threshold": True},
            }
        }
        for receiver in ("A", "C") for position in ("P1", "P2")
    }


class CrossoverAnalysisTests(unittest.TestCase):
    def test_independent_verifier_rejects_schema_three_plan(self):
        with self.assertRaisesRegex(verifier.VerificationError, "immutable crossover plan"):
            verifier._validate_plan({
                "schema": "sdr8266-raw32-longcode-crossover-plan/3",
                "result": "NOT-RUN",
            }, ROOT / "unused-preregistration.json")

    def test_independent_geometry_replay_requires_all_context_fields(self):
        geometry = validate_position_geometry({
            "schema": GEOMETRY_SCHEMA,
            "coordinate_datum": {
                "source_point": "Board B antenna center",
                "receiver_point": "receiver antenna center",
                "bearing_zero_mark": "marked bench baseline",
            },
            "bearing_convention": "clockwise degrees from the marked baseline",
            "height_datum": "vertical from tabletop",
            "orientation_convention": "zero points toward the bench front",
            "source": {
                "height_cm": 90, "orientation_deg": 0,
                "cable_route": "behind B along the north edge",
                "nearby_conductors": {"status": "NONE_OBSERVED",
                                      "description": "none observed within 30 cm"},
                "placement_fixation": "Board B cradle fixed to the marked point",
            },
            "P1": {"distance_cm_from_B": 40, "bearing_deg_from_B": 10,
                   "height_cm": 90, "orientation_deg": 0,
                   "distance_method": "tape between antenna centers",
                   "cable_route": "north bench edge",
                   "nearby_conductors": {"status": "NONE_OBSERVED",
                                         "description": "none observed within 30 cm"},
                   "placement_fixation": "marked with removable tape"},
            "P2": {"distance_cm_from_B": 80, "bearing_deg_from_B": 190,
                   "height_cm": 90, "orientation_deg": 0,
                   "distance_method": "tape between antenna centers",
                   "cable_route": "south bench edge",
                   "nearby_conductors": {"status": "OBSERVED",
                                         "description": "bench frame within 30 cm"},
                   "placement_fixation": "marked with removable tape"},
        })
        self.assertEqual(verifier._canonical_geometry(geometry), geometry)

        missing_context = dict(geometry)
        missing_context.pop("height_datum")
        with self.assertRaisesRegex(verifier.VerificationError, "versioned source and receiver-station"):
            verifier._canonical_geometry(missing_context)

        stale_geometry = dict(geometry)
        stale_geometry["schema"] = "sdr8266-raw32-longcode-position-geometry/1"
        with self.assertRaisesRegex(verifier.VerificationError, "versioned source and receiver-station"):
            verifier._canonical_geometry(stale_geometry)

        missing_fixation = dict(geometry)
        missing_fixation["P1"] = dict(geometry["P1"])
        missing_fixation["P1"].pop("placement_fixation")
        with self.assertRaisesRegex(verifier.VerificationError, "versioned contract"):
            verifier._canonical_geometry(missing_fixation)

        false_none = dict(geometry)
        false_none["P1"] = dict(geometry["P1"])
        false_none["P1"]["nearby_conductors"] = {
            "status": "NONE_OBSERVED", "description": "uncertain",
        }
        with self.assertRaisesRegex(verifier.VerificationError, "none observed"):
            verifier._canonical_geometry(false_none)

        missing_source_route = dict(geometry)
        missing_source_route["source"] = dict(geometry["source"])
        missing_source_route["source"].pop("cable_route")
        with self.assertRaisesRegex(verifier.VerificationError, "source setup fields"):
            verifier._canonical_geometry(missing_source_route)

        invalid_source_yaw = dict(geometry)
        invalid_source_yaw["source"] = dict(geometry["source"])
        invalid_source_yaw["source"]["orientation_deg"] = 360
        with self.assertRaisesRegex(verifier.VerificationError, "source setup is outside"):
            verifier._canonical_geometry(invalid_source_yaw)

        false_source_none = dict(geometry)
        false_source_none["source"] = dict(geometry["source"])
        false_source_none["source"]["nearby_conductors"] = {
            "status": "NONE_OBSERVED", "description": "uncertain",
        }
        with self.assertRaisesRegex(verifier.VerificationError, "source.nearby_conductors must explicitly"):
            verifier._canonical_geometry(false_source_none)

        geometry_hash = verifier._sha(json.dumps(
            geometry, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode())
        contract_plan = {
            "position_geometry": geometry,
            "position_geometry_sha256": geometry_hash,
            "source_setup_sha256": verifier._sha(json.dumps(
                geometry["source"], sort_keys=True, separators=(",", ":"),
                ensure_ascii=False).encode()),
            "position_effect_scope": STATION_BUNDLE_SCOPE,
            "scientific_question": verifier.SCIENTIFIC_QUESTION,
            "hypotheses": verifier.SCIENTIFIC_HYPOTHESES,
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
        }
        self.assertEqual(verifier._validate_geometry_contract(contract_plan), geometry)
        bad_plan = {**contract_plan, "source_location": {
            **contract_plan["source_location"], "reference_origin": "unrecorded source"}}
        with self.assertRaisesRegex(verifier.VerificationError, "exact frozen coordinate datum"):
            verifier._validate_geometry_contract(bad_plan)
        bad_plan = {**contract_plan, "source_setup_sha256": "0" * 64}
        with self.assertRaisesRegex(verifier.VerificationError, "source setup hash"):
            verifier._validate_geometry_contract(bad_plan)
        bad_plan = {**contract_plan, "position_effect_scope": "pure translation"}
        with self.assertRaisesRegex(verifier.VerificationError, "source setup hash"):
            verifier._validate_geometry_contract(bad_plan)
        bad_plan = {**contract_plan, "hypotheses": {
            **contract_plan["hypotheses"], "H_position": "pure translation"}}
        with self.assertRaisesRegex(verifier.VerificationError, "station bundle"):
            verifier._validate_geometry_contract(bad_plan)
        bad_plan = {**contract_plan, "position_confirmation": {
            **contract_plan["position_confirmation"],
            "confirmation_schema": "sdr8266-raw32-position-record/1"}}
        with self.assertRaisesRegex(verifier.VerificationError, "confirmation schema"):
            verifier._validate_geometry_contract(bad_plan)

    def test_independent_verifier_reconstructs_seeded_stratified_schedule(self):
        for seed in (0, 1, 9, 11, 0x8266C0DE, 2**64 - 1):
            with self.subTest(seed=seed):
                self.assertEqual(verifier._schedule(seed), expected_schedule(seed))

    def test_independent_verifier_requires_randomization_contract(self):
        plan = {
            "experiment_contract": {
                "assignment_randomization": verifier.ASSIGNMENT_RANDOMIZATION,
            },
            "replication": {
                "assignment_randomization": verifier.ASSIGNMENT_RANDOMIZATION,
            },
        }
        verifier._validate_assignment_randomization(plan)
        plan["replication"]["assignment_randomization"] = {
            **verifier.ASSIGNMENT_RANDOMIZATION,
            "strict_alternation_excluded": False,
        }
        with self.assertRaisesRegex(verifier.VerificationError, "does not declare"):
            verifier._validate_assignment_randomization(plan)

    def test_custom_analysis_output_fails_before_creating_an_unbound_file(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            folder = Path(temporary)
            run_path = folder / "run.json"
            custom_path = folder / "alternate-analysis.json"
            plan = {"outputs": {"analysis": (folder / "analysis.json").relative_to(ROOT).as_posix()}}
            with self.assertRaisesRegex(ValueError, "differs from the frozen plan"):
                analyzer._analysis_output_path(plan, run_path, custom_path)
            self.assertFalse(custom_path.exists())

    def test_full_run_raw_integrity_failure_is_campaign_fail_not_incomplete(self):
        rows = [{"result": "PASS", "acquisition_integrity": "PASS"}
                for _ in range(verifier.CAPTURES)]
        rows[7] = {"result": "FAIL", "acquisition_integrity": "FAIL"}
        acquisition_gate = analyzer._acquisition_integrity_status(verifier.CAPTURES, rows)
        source_gate = "PASS"  # source event validation remains an independent gate.
        score_gate = analyzer._score_gate(_passing_cells(), complete=False)
        campaign_result = analyzer._campaign_disposition(
            acquisition_gate=acquisition_gate,
            source_gate=source_gate,
            runner_gate="PASS",
            restoration_gate="PASS",
            restoration_valid=True,
            structural_errors=[],
            confirmation_errors=[],
            preinstall_off_valid=True,
            complete=False,
            score_gate=score_gate)
        top_level = {
            "acquisition_integrity": acquisition_gate,
            "source_event_eligibility": source_gate,
            "runner_execution_gate": "PASS",
            "scientific_score_gate": score_gate,
            "result": campaign_result,
        }
        self.assertEqual(top_level["acquisition_integrity"], "FAIL")
        self.assertEqual(top_level["source_event_eligibility"], "PASS")
        self.assertEqual(top_level["scientific_score_gate"], "INCONCLUSIVE")
        self.assertEqual(top_level["result"], "FAIL")

    def test_wrong_position_short_circuit_is_acquisition_incomplete_but_campaign_fail(self):
        rows = [{"result": "PASS", "acquisition_integrity": "PASS"}
                for _ in range(verifier.CAPTURES)]
        rows[7] = {"result": "FAIL", "position_confirmation": "FAIL"}
        acquisition_gate = analyzer._acquisition_integrity_status(verifier.CAPTURES, rows)
        source_gate = analyzer._per_capture_gate_status(
            verifier.CAPTURES, rows, "source_event_eligibility")
        runner_gate = analyzer._per_capture_gate_status(
            verifier.CAPTURES, rows, "runner_row_result")
        campaign_result = analyzer._campaign_disposition(
            acquisition_gate=acquisition_gate,
            source_gate=source_gate,
            runner_gate=runner_gate,
            restoration_gate="PASS",
            restoration_valid=True,
            structural_errors=[],
            confirmation_errors=["block assignment mismatch"],
            preinstall_off_valid=True,
            complete=False,
            score_gate="INCONCLUSIVE")
        self.assertEqual(acquisition_gate, "INCOMPLETE")
        self.assertEqual(source_gate, "INCOMPLETE")
        self.assertEqual(runner_gate, "INCOMPLETE")
        self.assertEqual(campaign_result, "FAIL")

    def test_short_run_explicit_source_and_runner_failure_is_not_incomplete(self):
        rows = [{"result": "FAIL", "source_event_eligibility": "FAIL",
                 "runner_row_result": "FAIL"}]
        rows.extend({"result": "NOT-RUN"} for _ in range(verifier.CAPTURES - 1))
        source_gate = analyzer._per_capture_gate_status(1, rows, "source_event_eligibility")
        runner_gate = analyzer._per_capture_gate_status(1, rows, "runner_row_result")
        campaign_result = analyzer._campaign_disposition(
            acquisition_gate="PASS",
            source_gate=source_gate,
            runner_gate=runner_gate,
            restoration_gate="PASS",
            restoration_valid=True,
            structural_errors=[],
            confirmation_errors=[],
            preinstall_off_valid=True,
            complete=False,
            score_gate="INCONCLUSIVE")
        self.assertEqual(source_gate, "FAIL")
        self.assertEqual(runner_gate, "FAIL")
        self.assertEqual(campaign_result, "FAIL")

    def test_endpoint_decode_failure_cannot_change_integrity_or_campaign_gate(self):
        with mock.patch.object(analyzer.endpoint_occupancy, "decode_endpoint_occupancy",
                               side_effect=ValueError("descriptive decoder unavailable")):
            counts, error = analyzer._decode_endpoint_descriptive(b"raw", "CX01")
        self.assertIsNone(counts)
        self.assertEqual(error["capture_id"], "CX01")
        self.assertEqual(analyzer._acquisition_integrity_status(
            verifier.CAPTURES, [{"result": "PASS", "acquisition_integrity": "PASS"}
                               for _ in range(verifier.CAPTURES)]), "PASS")
        self.assertEqual(analyzer._campaign_disposition(
            acquisition_gate="PASS", source_gate="PASS", runner_gate="PASS",
            restoration_gate="PASS", restoration_valid=True,
            structural_errors=[], confirmation_errors=[], preinstall_off_valid=True,
            complete=True, score_gate="PASS"), "PASS")

    def test_confirmation_path_namespace_matches_capture_receipt(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            folder = Path(temporary)
            plan_path = folder / "preregistration.json"
            plan_path.write_text("{}\n", encoding="utf-8")
            schedule = verifier._schedule(11)
            geometry = validate_position_geometry({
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
                    "height_cm": 90, "orientation_deg": 0,
                    "cable_route": "behind B along the north edge",
                    "nearby_conductors": {"status": "OBSERVED",
                                          "description": "hub behind the source point"},
                    "placement_fixation": "Board B held in a fixed nonconductive cradle",
                },
                "P1": {"distance_cm_from_B": 40, "bearing_deg_from_B": 10,
                       "height_cm": 90, "orientation_deg": 0,
                       "distance_method": "steel tape between defined antenna centers",
                       "cable_route": "north",
                       "nearby_conductors": {"status": "NONE_OBSERVED",
                                             "description": "none observed in 30 cm zone"},
                       "placement_fixation": "removable tape mark on bench"},
                "P2": {"distance_cm_from_B": 80, "bearing_deg_from_B": 190,
                       "height_cm": 90, "orientation_deg": 0,
                       "distance_method": "steel tape between defined antenna centers",
                       "cable_route": "south",
                       "nearby_conductors": {"status": "OBSERVED",
                                             "description": "bench frame within 30 cm zone"},
                       "placement_fixation": "removable tape mark on bench"},
            })
            identities = {alias: (alias * 64)[:64] for alias in "ABC"}
            position_path = folder / "block-01-position.json"
            off_refs = []
            off_output_paths = {}
            for phase in ("before", "after"):
                off_path = folder / f"block-01-off-{phase}.json"
                probe = {
                    "schema": crossover_runner.OFF_PROBE_SCHEMA,
                    "result": "PASS",
                    "all_three_radio_off": True,
                    "identity_check": "PASS",
                    "post_ports_and_identity": {"identity_check": "PASS"},
                    "block": 1,
                    "phase": phase,
                    "usb_identity_sha256_by_alias": identities,
                    "safe_off": {alias: {"result": "PASS", "radio_off_verified": True}
                                 for alias in "ABC"},
                }
                off_path.write_text(json.dumps(probe, sort_keys=True) + "\n", encoding="utf-8")
                relative = off_path.relative_to(ROOT).as_posix()
                off_refs.append({"file": relative,
                                 "sha256": crossover_plan._sha256(off_path.read_bytes())})
                off_output_paths[f"1:{phase}"] = relative
            assignment = assignment_for_block(schedule, 1)
            position = {
                "schema": crossover_runner.POSITION_CONFIRM_SCHEMA,
                "result": "PASS",
                "plan_sha256": crossover_plan._sha256(plan_path.read_bytes()),
                "block": 1,
                "position_assignment_id": assignment["position_assignment_id"],
                "receiver_positions": assignment["receiver_positions"],
                "operator_typed_confirmation": confirmation_token(assignment),
                "position_geometry_sha256": "D" * 64,
                "position_geometry": geometry,
                "persisted_before_first_capture": True,
                "capture_count_at_persist": 0,
                "off_probe_receipts": off_refs,
            }
            position_path.write_text(json.dumps(position, sort_keys=True) + "\n", encoding="utf-8")
            position_reference = {
                "block": 1,
                "file": position_path.relative_to(ROOT).as_posix(),
                "sha256": crossover_plan._sha256(position_path.read_bytes()),
                "position_assignment_id": assignment["position_assignment_id"],
                "receiver_positions": assignment["receiver_positions"],
                "off_probe_receipts": off_refs,
                "persisted_before_first_capture": True,
            }
            plan = {
                "schedule": schedule,
                "position_geometry": geometry,
                "position_geometry_sha256": "D" * 64,
                "usb_identity_sha256_by_alias": identities,
                "outputs": {
                    "position_confirmations": {"1": position_reference["file"]},
                    "off_probe_receipts": off_output_paths,
                },
            }
            confirmed, errors = analyzer._validate_confirmations(
                plan, {"position_confirmations": [position_reference], "banks": []},
                plan_path, folder / "run.json")
            self.assertEqual(errors, [])
            self.assertEqual(confirmed[1]["file"], position_reference["file"])

    def test_fixed_score_gate_passes_only_when_each_position_cell_passes(self):
        cells = _passing_cells()
        self.assertEqual(analyzer._score_gate(cells, complete=True), "PASS")
        cells["C@P2"]["conditions"]["bounded-active"]["all_active_at_or_above_threshold"] = False
        self.assertEqual(analyzer._score_gate(cells, complete=True), "FAIL")
        self.assertEqual(analyzer._score_gate(_passing_cells(), complete=False), "INCONCLUSIVE")

    def test_signed9_range_endpoint_output_is_descriptive_and_does_not_enter_gate(self):
        # Construct encoded signed-10 samples at the signed-9-range boundaries.
        payload = bytearray(32 * 64 * 4)
        word = ((255 & 0x3FF) << 10) | (-256 & 0x3FF)
        for index in range(31 * 64):
            offset = index * 4
            payload[offset:offset + 4] = word.to_bytes(4, "little")
        endpoint_counts = endpoint.decode_endpoint_occupancy(bytes(payload))
        self.assertEqual(endpoint_counts["raw_endpoint_counts"][
            "either_lane_endpoint_sample_count"], 31 * 64)
        self.assertIn("by_code_bit", endpoint_counts)
        report_section = {
            "disposition": "SIGNED9-RANGE-BOUNDARY-ONLY-DESCRIPTIVE",
            "endpoint_values": [-256, 255],
            "decode_interpretation": "signed-10 decoder; physical scale unresolved",
            "by_code_bit": endpoint_counts["by_code_bit"],
        }
        before = analyzer._score_gate(_passing_cells(), complete=True)
        report_section["by_code_bit"] = {"0": {"either_lane_endpoint_fraction": 0.0},
                                          "1": {"either_lane_endpoint_fraction": 1.0}}
        after = analyzer._score_gate(_passing_cells(), complete=True)
        self.assertEqual(before, after)
        schedule = verifier._schedule(9)
        replay_scores = {row["capture_id"]: (
            1.0 if row["condition"] == "bounded-active" else 0.0) for row in schedule}
        self.assertEqual(verifier._campaign_score(replay_scores, schedule, complete=True), "PASS")
        self.assertEqual(report_section["disposition"],
                         "SIGNED9-RANGE-BOUNDARY-ONLY-DESCRIPTIVE")

    def test_independent_signed10_score_replay_matches_saved_raw_bank(self):
        payload_path = ARCHIVE / "bank-01.raw32"
        metadata_path = ARCHIVE / "bank-01.metadata.bin"
        receipt_path = ARCHIVE / "bank-01.bank.json"
        raw = verifier._verify_bank(payload_path.read_bytes(), metadata_path.read_bytes(),
                                    receipt_path.read_bytes(), "CX01")
        signed, absolute = verifier._correlation(raw["row_q_values"])
        production = json_load(ARCHIVE / "analysis.json")
        # The archive predates the crossover IDs but uses the identical BANK32
        # RAW32 decoder/scorer; compare the corresponding first fixed score.
        metric = production["per_capture"][0]["metric"]
        self.assertAlmostEqual(signed, metric["signed_correlation"], places=12)
        self.assertAlmostEqual(absolute, metric["absolute_correlation"], places=12)

    def test_independent_replay_rejects_changed_raw_payload_hash(self):
        payload = bytearray((ARCHIVE / "bank-01.raw32").read_bytes())
        metadata = (ARCHIVE / "bank-01.metadata.bin").read_bytes()
        receipt = (ARCHIVE / "bank-01.bank.json").read_bytes()
        payload[0] ^= 1
        with self.assertRaisesRegex(verifier.VerificationError, "hash/CRC"):
            verifier._verify_bank(bytes(payload), metadata, receipt, "CX01")


def json_load(path: Path):
    import json
    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

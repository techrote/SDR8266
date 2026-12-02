from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_longcode_crossover import (  # noqa: E402
    GEOMETRY_SCHEMA,
    ACTIVE_DURATION_MS,
    ACTIVE_EVENT_COUNT,
    COMMAND_DURATION_CAP_MS,
    expected_schedule,
    validate_position_geometry,
)
import preregister_raw32_longcode_crossover as plan_tool  # noqa: E402
import run_raw32_longcode_crossover as runner  # noqa: E402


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
            "cable_route": "USB exits behind the fixed source and follows the north edge",
            "nearby_conductors": {"status": "OBSERVED",
                                  "description": "host hub 40 cm behind the source point"},
            "placement_fixation": "Board B retained in the fixed nonconductive cradle",
        },
        "P1": {"distance_cm_from_B": 40, "bearing_deg_from_B": 0,
               "height_cm": 90, "orientation_deg": 0,
               "distance_method": "steel tape between defined antenna centers",
               "cable_route": "left bench path",
               "nearby_conductors": {"status": "NONE_OBSERVED",
                                     "description": "none observed in 30 cm zone"},
               "placement_fixation": "removable tape mark on bench"},
        "P2": {"distance_cm_from_B": 70, "bearing_deg_from_B": 180,
               "height_cm": 90, "orientation_deg": 0,
               "distance_method": "steel tape between defined antenna centers",
               "cable_route": "right bench path",
               "nearby_conductors": {"status": "OBSERVED",
                                     "description": "bench frame within 30 cm zone"},
               "placement_fixation": "removable tape mark on bench"},
    })


def _plan(path: Path):
    geometry = _geometry()
    seed = 9
    identities = {a: (a * 64)[:64] for a in "ABC"}
    plan = {
        "schedule_seed": f"{seed:016X}",
        "schedule": expected_schedule(seed),
        "position_geometry": geometry,
        "position_geometry_sha256": plan_tool._position_geometry_hash(geometry),
        "source_setup_sha256": plan_tool._position_geometry_hash(geometry["source"]),
        "position_effect_scope": plan_tool.STATION_BUNDLE_SCOPE,
        "usb_identity_sha256_by_alias": identities,
        "artifacts": {"source_target": {"image_sha256": "F" * 64}},
        "outputs": plan_tool._expected_outputs(path),
    }
    path.write_text("synthetic test fixture; not a campaign plan\n", encoding="utf-8")
    return plan


def _probe(ports, plan, *, block, phase, probe_path=None):
    states = {a: {"result": "PASS", "radio_off_verified": True} for a in "ABC"}
    return {
        "schema": runner.OFF_PROBE_SCHEMA,
        "result": "PASS",
        "block": block,
        "phase": phase,
        "identity_check": "PASS",
        "usb_identity_sha256_by_alias": plan["usb_identity_sha256_by_alias"],
        "safe_off": states,
        "all_three_radio_off": True,
        "post_ports_and_identity": {"identity_check": "PASS"},
    }


def _restore(_plan, _hash, _ports, _output_dir):
    return {"schema": runner.RESTORE_SCHEMA, "result": "PASS",
            "all_restored": True, "all_board_radio_off": True}


class CrossoverRunnerTests(unittest.TestCase):
    def _directory(self):
        temporary = tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical")
        self.addCleanup(temporary.cleanup)
        output_dir = Path(temporary.name) / "campaign"
        output_dir.mkdir()
        plan_path = output_dir / "preregistration.json"
        plan = _plan(plan_path)
        return output_dir, plan_path, plan

    def _run(self, output_dir, plan_path, plan, *, input_fn, capture_fn,
             probe_fn=_probe, initial_probe_fn=_probe, restore_fn=_restore):
        with mock.patch.object(runner.pilot_runner, "_refresh_ports", return_value={}):
            return runner._execute(
                plan_path, plan, "D" * 64, {a: f"TEST-{a}" for a in "ABC"},
                operator_confirmation=runner.OPERATOR_CONFIRMATION,
                input_fn=input_fn, probe_fn=probe_fn, initial_probe_fn=initial_probe_fn,
                capture_fn=capture_fn, install_fn=lambda *_args: True,
                restore_fn=restore_fn)

    def test_active_command_budget_allows_exact_cap_and_rejects_seventeenth(self):
        budget = runner.ActiveCommandBudget()
        for _ in range(ACTIVE_EVENT_COUNT):
            budget.reserve_active_attempt()
        self.assertEqual(budget.attempts_reserved, 16)
        self.assertEqual(budget.duration_ms_reserved, COMMAND_DURATION_CAP_MS)
        self.assertEqual(budget.duration_ms_reserved, ACTIVE_EVENT_COUNT * ACTIVE_DURATION_MS)
        with self.assertRaisesRegex(RuntimeError, "16 events / 49.6 s cap"):
            budget.reserve_active_attempt()

    def test_wrong_block_assignment_stops_before_first_capture_and_restores(self):
        output_dir, plan_path, plan = self._directory()
        captures = mock.Mock()
        restores = mock.Mock(side_effect=_restore)
        wrong = "CONFIRM-BLOCK-02-A@P2-C@P1-RADIOS-OFF"
        result = self._run(output_dir, plan_path, plan,
                           input_fn=lambda _prompt: wrong,
                           capture_fn=captures, restore_fn=restores)
        self.assertEqual(result["result"], "STOPPED_FIRST_FAILURE")
        self.assertEqual(result["banks"], [])
        captures.assert_not_called()
        restores.assert_called_once()
        self.assertFalse((output_dir / "block-01-position.json").exists())
        self.assertTrue((output_dir / "block-01-off-before.json").is_file())
        self.assertEqual(result["restoration_result"], "PASS")

    def test_every_capture_follows_persisted_assignment_and_preserves_controls(self):
        output_dir, plan_path, plan = self._directory()
        observed = []

        def input_fn(prompt):
            return prompt.rsplit("Type ", 1)[1].split(":", 1)[0]

        def capture(spec, _plan, _ports, payload_path):
            run_now = json.loads((output_dir / "run.json").read_text(encoding="utf-8"))
            block = spec["block"]
            self.assertTrue((output_dir / f"block-{block:02d}-position.json").is_file())
            self.assertEqual(run_now["last_confirmed_block"], block)
            self.assertEqual(len(run_now["position_confirmations"]), block)
            self.assertEqual(run_now["banks"][-1]["position_assignment_id"],
                             spec["position_assignment_id"])
            observed.append((spec["receiver_alias"], spec["receiver_position"], spec["condition"]))
            payload_path.write_bytes(b"fixture payload")
            payload_path.with_suffix(".metadata.bin").write_bytes(b"fixture metadata")
            payload_path.with_suffix(".bank.json").write_text("{}\n", encoding="utf-8")
            condition = spec["condition"]
            state = {
                "result": "PASS",
                "condition": condition,
                "arm_command_attempted": condition != "source-off",
                "start_command_attempted": condition == "bounded-active",
                "stop_command_attempted": condition == "arm-only",
            }
            return {"result": "PASS", "bank": {"result": "PASS"},
                    "source_state": state}

        result = self._run(output_dir, plan_path, plan, input_fn=input_fn, capture_fn=capture)
        self.assertEqual(result["result"], "PASS", result.get("failure"))
        self.assertEqual(len(result["banks"]), 48)
        self.assertEqual(result["active_start_attempts"], 16)
        self.assertEqual(result["active_event_count_reserved"], 16)
        self.assertEqual(result["commanded_duration_ms_reserved"], 49_600)
        self.assertEqual(result["source_setup_sha256"], plan["source_setup_sha256"])
        self.assertEqual(result["position_effect_scope"], plan["position_effect_scope"])
        self.assertFalse(result["station_outcomes_are_pure_translation"])
        self.assertEqual(len(result["position_confirmations"]), 8)
        first_position = json.loads(
            (output_dir / "block-01-position.json").read_text(encoding="utf-8"))
        self.assertEqual(first_position["schema"], runner.POSITION_CONFIRM_SCHEMA)
        self.assertEqual(first_position["position_geometry"], plan["position_geometry"])
        self.assertEqual(first_position["position_geometry_sha256"],
                         plan["position_geometry_sha256"])
        for condition in ("source-off", "arm-only", "bounded-active"):
            self.assertEqual(sum(item[2] == condition for item in observed), 16)
        off_rows = [item for item in observed if item[2] == "source-off"]
        arm_rows = [item for item in observed if item[2] == "arm-only"]
        active_rows = [item for item in observed if item[2] == "bounded-active"]
        self.assertEqual(len(off_rows), 16)
        self.assertEqual(len(arm_rows), 16)
        self.assertEqual(len(active_rows), 16)
        again = self._run
        with self.assertRaisesRegex(FileExistsError, "never resume"):
            again(output_dir, plan_path, plan, input_fn=input_fn, capture_fn=capture)

    def test_keyboard_interrupt_restores_and_never_resumes(self):
        output_dir, plan_path, plan = self._directory()
        captures = mock.Mock()
        restores = mock.Mock(side_effect=_restore)

        def interrupted(_prompt):
            raise KeyboardInterrupt()

        result = self._run(output_dir, plan_path, plan, input_fn=interrupted,
                           capture_fn=captures, restore_fn=restores)
        self.assertEqual(result["result"], "INTERRUPTED")
        self.assertIn("do not resume", result["failure"])
        self.assertEqual(result["banks"], [])
        captures.assert_not_called()
        restores.assert_called_once()
        self.assertEqual(result["restoration_result"], "PASS")
        with self.assertRaisesRegex(FileExistsError, "never resume"):
            self._run(output_dir, plan_path, plan, input_fn=lambda _prompt: "",
                      capture_fn=captures)

    def test_restore_only_uses_plan_bound_checkpoint_and_never_captures(self):
        output_dir, plan_path, plan = self._directory()
        plan_hash = "D" * 64
        checkpoint_path = output_dir / "installation.json"
        checkpoint_path.write_text(json.dumps({
            "schema": runner.INSTALL_SCHEMA,
            "preregistration_sha256": plan_hash,
            "usb_identity_sha256_by_alias": plan["usb_identity_sha256_by_alias"],
            "flash_attempted_any": True,
        }), encoding="utf-8")
        ports = {a: f"TEST-{a}" for a in "ABC"}
        capture = mock.Mock()

        def restore_helper(_ports, _plan, path, *, plan_hash, recovery_checkpoint):
            path.write_text("{}\n", encoding="utf-8")
            return {
                "result": "PASS", "created_utc": "2026-12-02T10:00:00+00:00",
                "completed_utc": "2026-12-02T10:01:00+00:00",
                "all_restored": True, "all_board_radio_off": True,
                "restored": {}, "final_safe_off": {},
                "pre_restore_safe_off": {"all_off": True},
                "recovery_checkpoint": recovery_checkpoint,
            }

        with mock.patch.object(runner, "_verify_recovery_plan", return_value=(plan, plan_hash)) as verify_recovery, \
                mock.patch.object(runner, "_resolve_ports", return_value=ports), \
                mock.patch.object(runner.pilot_runner, "_force_source_off_for_recovery",
                                  return_value={"result": "PASS", "radio_off_verified": True}), \
                mock.patch.object(runner.pilot_runner, "_target_safe_off",
                                  return_value={"all_off": True}), \
                mock.patch.object(runner.pilot_runner, "_restore_all",
                                  side_effect=restore_helper):
            result = runner.restore_only(plan_path, checkpoint_path)
        verify_recovery.assert_called_once_with(plan_path)
        self.assertEqual(result["result"], "PASS")
        self.assertTrue(result["all_restored"])
        self.assertTrue(result["all_board_radio_off"])
        self.assertTrue((output_dir / "restoration-recovery.json").is_file())
        capture.assert_not_called()


if __name__ == "__main__":
    unittest.main()

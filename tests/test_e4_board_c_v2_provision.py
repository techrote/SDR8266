"""Offline-only role/provision/restore state-machine tests for Board C v2."""

from __future__ import annotations

import copy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import e4_board_c_v2_provision as provision


PORTS = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}


class E4BoardCV2ProvisionDryRunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _preview(self, *, output: str = "planned/session") -> dict:
        return provision.e4_board_c_v2_provision_dry_run(
            synthesis_root=self.root,
            output_dir=output,
            ports_by_board=PORTS,
        )

    def test_provision_dry_run_binds_images_roles_and_physical_stop(self) -> None:
        result = self._preview()
        self.assertEqual(result["schema"], provision.PROVISION_DRY_RUN_SCHEMA)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["draft_status"], "DRAFT_NOT_EXECUTABLE")
        self.assertFalse(result["physical_execution_permitted"])
        self.assertFalse(result["physical_execution_available"])
        for field in ("serial_accessed", "hardware_accessed", "flash_read", "flash_write", "radio_emission"):
            self.assertFalse(result[field], field)
        self.assertEqual(result["tx_arm_commands_sent"], 0)
        self.assertEqual(result["tx_start_commands_sent"], 0)
        self.assertEqual(result["roles_by_board"], {
            "Board A": "idle", "Board B": "source", "Board C": "receiver",
        })
        self.assertEqual(result["planned_flash_write_boards"], ["Board B", "Board C"])
        self.assertEqual(result["planned_restore_write_boards"], ["Board B", "Board C"])
        self.assertTrue(result["board_a_flash_write_prohibited"])
        self.assertTrue(result["tx_start_during_provision_prohibited"])
        self.assertEqual(result["geometry"]["antenna_center_spacing_cm"], 31)
        self.assertEqual(result["geometry"]["pcb_edge_gap_cm"], 29)
        self.assertEqual(result["image_bindings"]["Board A"]["original"]["sha256"],
                         result["image_bindings"]["Board A"]["session"]["sha256"])
        self.assertNotEqual(result["image_bindings"]["Board B"]["original"]["sha256"],
                            result["image_bindings"]["Board B"]["session"]["sha256"])
        self.assertNotEqual(result["image_bindings"]["Board C"]["original"]["sha256"],
                            result["image_bindings"]["Board C"]["session"]["sha256"])
        self.assertFalse((self.root / "planned" / "session").exists())

    def test_image_artifact_hash_mismatch_is_rejected_offline(self) -> None:
        temp_path = self.root / "wrong.bin"
        temp_path.write_bytes(b"not the pinned firmware")
        mutated = copy.deepcopy(provision._IMAGE_PATHS)
        mutated["Board C"]["session"] = temp_path
        with mock.patch.object(provision, "_IMAGE_PATHS", mutated):
            with self.assertRaisesRegex(provision.E4BoardCV2ProvisionError, "differs from the draft profile"):
                self._preview()
        self.assertFalse((self.root / "planned" / "session").exists())

    def test_output_collision_prevents_decision(self) -> None:
        occupied = self.root / "occupied"
        occupied.mkdir()
        (occupied / "keep.txt").write_text("keep", encoding="utf-8")
        with self.assertRaisesRegex(provision.E4BoardCV2ProvisionError, "occupied"):
            self._preview(output="occupied")
        self.assertEqual((occupied / "keep.txt").read_text(encoding="utf-8"), "keep")


class E4BoardCV2RestoreDecisionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.original = provision.original_profile_state()
        self.provision_preview = provision.e4_board_c_v2_provision_dry_run(
            synthesis_root=self.root,
            output_dir="planned/provision",
            ports_by_board=PORTS,
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _decide(self, observed: dict) -> dict:
        return provision.e4_board_c_v2_restore_decision(
            synthesis_root=self.root,
            output_dir="restore-decision",
            provision_output_dir="planned/provision",
            ports_by_board=PORTS,
            provision_preview=self.provision_preview,
            observed_profiles=observed,
        )

    def _all_session(self) -> dict:
        plan, _digest = provision.load_board_c_v2_draft_plan()
        observed = copy.deepcopy(self.original)
        for alias in ("Board B", "Board C"):
            profile = plan["role_profiles"][alias]["session"]
            observed[alias].update({
                "firmware": profile["firmware"],
                "version": profile["version"],
                "cpu_mhz": profile["cpu_mhz"],
                "serial_baud": profile["serial_baud"],
                "app_image_sha256": profile["app_image_sha256"],
            })
        return observed

    def test_original_state_is_verify_only_and_never_suggests_write(self) -> None:
        result = self._decide(copy.deepcopy(self.original))
        self.assertEqual(result["schema"], provision.RESTORE_DECISION_SCHEMA)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["planned_flash_write_boards"], [])
        self.assertEqual(result["board_decisions"]["Board A"]["decision"], "verify-only")
        for alias in ("Board B", "Board C"):
            self.assertEqual(result["board_decisions"][alias]["decision"], "verify-original-readback-only")
        for alias in ("Board A", "Board B", "Board C"):
            self.assertEqual(result["board_decisions"][alias]["chip"], "ESP8266EX")
            self.assertEqual(result["board_decisions"][alias]["flash_bytes"], 4 * 1024 * 1024)
        self.assertFalse(result["physical_execution_available"])
        self.assertFalse(result["serial_accessed"])
        self.assertFalse(result["flash_write"])
        self.assertFalse(result["radio_emission"])
        self.assertEqual(result["receipt_contract"]["result_from_this_function"],
                         "DECISION_ONLY; not a physical restoration receipt")

    def test_session_profiles_schedule_only_b_and_c_for_restore(self) -> None:
        result = self._decide(self._all_session())
        self.assertEqual(result["planned_flash_write_boards"], ["Board B", "Board C"])
        self.assertEqual(result["board_decisions"]["Board A"]["decision"], "verify-only")
        self.assertEqual(result["board_decisions"]["Board B"]["decision"],
                         "write-pinned-original-then-readback")
        self.assertEqual(result["board_decisions"]["Board C"]["decision"],
                         "write-pinned-original-then-readback")

    def test_partial_restore_retry_schedules_only_still_session_board(self) -> None:
        observed = self._all_session()
        observed["Board B"] = copy.deepcopy(self.original["Board B"])
        result = self._decide(observed)
        self.assertEqual(result["planned_flash_write_boards"], ["Board C"])
        self.assertEqual(result["board_decisions"]["Board B"]["decision"],
                         "verify-original-readback-only")

    def test_unknown_profile_wrong_image_radio_on_and_board_a_target_reject(self) -> None:
        cases = []
        unknown = self._all_session()
        unknown["Board C"]["app_image_sha256"] = "0" * 64
        cases.append(("Board C", unknown, "match exactly one admitted profile"))

        radio_on = self._all_session()
        radio_on["Board B"]["radio"] = "on"
        cases.append(("Board B", radio_on, "radio off"))

        target_a = copy.deepcopy(self.original)
        target_a["Board A"]["version"] = "0.1.10"
        target_a["Board A"]["firmware"] = "sdr8266-rx-iqest"
        target_a["Board A"]["app_image_sha256"] = "981086e380bd114d418414f664a13cd4823f0eb6e4da7291969aff467bfa7359"
        cases.append(("Board A", target_a, "may never require a restore write"))

        wrong_baud = self._all_session()
        wrong_baud["Board C"]["serial_baud"] = 460800
        cases.append(("Board C", wrong_baud, "match exactly one admitted profile"))

        wrong_clock = self._all_session()
        wrong_clock["Board B"]["cpu_mhz"] = 160
        cases.append(("Board B", wrong_clock, "match exactly one admitted profile"))

        missing_clock = self._all_session()
        del missing_clock["Board C"]["cpu_mhz"]
        cases.append(("Board C", missing_clock, "exact integers"))

        float_clock = self._all_session()
        float_clock["Board C"]["cpu_mhz"] = 80.0
        cases.append(("Board C", float_clock, "exact integers"))

        bool_baud = self._all_session()
        bool_baud["Board B"]["serial_baud"] = True
        cases.append(("Board B", bool_baud, "exact integers"))

        for alias, observed, message in cases:
            with self.subTest(alias=alias, message=message):
                with self.assertRaisesRegex(provision.E4BoardCV2ProvisionError, message):
                    self._decide(observed)
                self.assertFalse((self.root / "restore-decision").exists())

    def test_restore_requires_exact_alias_set_and_all_radio_off(self) -> None:
        with self.assertRaisesRegex(provision.E4BoardCV2ProvisionError, "exactly once"):
            self._decide({"Board A": self.original["Board A"]})
        observed = copy.deepcopy(self.original)
        observed["Board C"]["radio"] = "unknown"
        with self.assertRaisesRegex(provision.E4BoardCV2ProvisionError, "radio off"):
            self._decide(observed)

    def test_restore_requires_esp8266_family_and_exact_flash_capacity(self) -> None:
        cases = []
        wrong_chip = copy.deepcopy(self.original)
        wrong_chip["Board C"]["chip"] = "ESP32"
        cases.append((wrong_chip, "chip identity and 4 MiB flash capacity"))

        wrong_capacity = copy.deepcopy(self.original)
        wrong_capacity["Board B"]["flash_bytes"] = 2 * 1024 * 1024
        cases.append((wrong_capacity, "chip identity and 4 MiB flash capacity"))

        bool_capacity = copy.deepcopy(self.original)
        bool_capacity["Board A"]["flash_bytes"] = True
        cases.append((bool_capacity, "chip identity and 4 MiB flash capacity"))

        for observed, message in cases:
            with self.subTest(message=message, observed=observed):
                with self.assertRaisesRegex(provision.E4BoardCV2ProvisionError, message):
                    self._decide(observed)
                self.assertFalse((self.root / "restore-decision").exists())

    def test_restore_requires_matching_plan_and_current_port_binding(self) -> None:
        with self.assertRaisesRegex(provision.E4BoardCV2ProvisionError, "port map differs"):
            provision.e4_board_c_v2_restore_decision(
                synthesis_root=self.root,
                output_dir="changed-ports",
                provision_output_dir="planned/provision",
                ports_by_board={**PORTS, "Board C": "COM99"},
                provision_preview=self.provision_preview,
                observed_profiles=self.original,
            )

        changed_preview = dict(self.provision_preview)
        changed_preview["planned_restore_steps"] = ["altered"]
        with self.assertRaisesRegex(provision.E4BoardCV2ProvisionError, "differs from the current full offline preview"):
            provision.e4_board_c_v2_restore_decision(
                synthesis_root=self.root,
                output_dir="invalid-preview",
                provision_output_dir="planned/provision",
                ports_by_board=PORTS,
                provision_preview=changed_preview,
                observed_profiles=self.original,
            )


if __name__ == "__main__":
    unittest.main()

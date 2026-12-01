from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import run_raw32_pulse_envelope as runner  # noqa: E402


def _preflight_binding_fixture() -> tuple[dict, dict]:
    ports = {"A": "COM21", "B": "COM24", "C": "COM12"}
    identities = {alias: f"{index:064X}" for index, alias in enumerate("ABC", 1)}
    collection = {
        "schema": "sdr8266-raw32-preflight-collection/1",
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preflight_profiles_passed": True,
        "all_devices_radio_off_verified": True,
        "selected_ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "preflight_safe_off": {
            alias: {"device_alias": f"Board {alias}", "result": "PASS",
                    "radio_off_verified": True, "port": ports[alias],
                    "usb_identity_sha256": identities[alias]}
            for alias in "ABC"
        },
    }
    plan = {"boards": {alias: {"port_at_preflight": ports[alias],
                                "usb_identity_sha256": identities[alias]}
                        for alias in "ABC"}}
    return collection, plan


class PulseEnvelopeRestorationTests(unittest.TestCase):
    def test_runner_accepts_producer_shaped_preflight_safe_off(self) -> None:
        collection, plan = _preflight_binding_fixture()
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            collection_path = Path(temporary) / "collection.json"
            collection_path.write_text(json.dumps(collection), encoding="utf-8")
            age = runner._verify_preflight_collection(plan, collection_path)

        self.assertGreaterEqual(age, 0)
        self.assertLess(age, 2)

    def test_runner_rejects_mismatched_per_board_safe_off_identity(self) -> None:
        collection, plan = _preflight_binding_fixture()
        collection["preflight_safe_off"]["C"]["usb_identity_sha256"] = "F" * 64
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            collection_path = Path(temporary) / "collection.json"
            collection_path.write_text(json.dumps(collection), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Board C final safe-off receipt"):
                runner._verify_preflight_collection(plan, collection_path)

    def test_runner_rejects_false_collection_radio_off_aggregate(self) -> None:
        collection, plan = _preflight_binding_fixture()
        collection["all_devices_radio_off_verified"] = False
        with tempfile.TemporaryDirectory(dir=ROOT / "evidence" / "physical") as temporary:
            collection_path = Path(temporary) / "collection.json"
            collection_path.write_text(json.dumps(collection), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "A/B/C all-board safe-off"):
                runner._verify_preflight_collection(plan, collection_path)

    def test_runner_rejects_unfrozen_coverage_failure_policy(self) -> None:
        seed = runner.DEFAULT_SCHEDULE_SEED
        plan = {
            "schema": runner.PLAN_SCHEMA,
            "result": "NOT-RUN",
            "schedule_seed": seed,
            "schedule": runner.make_schedule(seed),
            "analysis_plan": runner.EXPECTED_ANALYSIS_DESIGN,
            "coverage_failure_policy": "stop immediately on inadequate coverage",
            "post_run_interpretation_gates": [],
        }
        output_root = ROOT / "evidence" / "physical"
        with tempfile.TemporaryDirectory(dir=output_root) as temporary:
            plan_path = Path(temporary) / "policy-plan.json"
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "preregistered coverage policy differs"):
                runner.verify_plan(plan_path)

    def test_runner_rejects_v1_plan_and_pins_bank32_011_target(self) -> None:
        self.assertEqual(runner.TARGET_PROFILE["A"],
                         ("sdr8266-rawburst", "BANK32-0.1.1", 80))
        output_root = ROOT / "evidence" / "physical"
        with tempfile.TemporaryDirectory(dir=output_root) as temporary:
            plan_path = Path(temporary) / "old-plan.json"
            plan_path.write_text(
                '{"schema":"sdr8266-raw32-pulse-envelope-preregistration/1",'
                '"result":"NOT-RUN"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "frozen NOT-RUN pulse-envelope plan"):
                runner.verify_plan(plan_path)

    def test_target_status_requires_exact_off_firmware_profile(self) -> None:
        rx_good = {"result": "PASS", "radio_off_verified": True,
                   "final": {"firmware": "sdr8266-rawburst", "version": "BANK32-0.1.1",
                             "chip": "ESP8266EX", "cpu_mhz": 80, "radio": "off"}}
        runner._verify_target_status("A", rx_good)
        rx_good["final"]["version"] = "BANK32-0.1.0"
        with self.assertRaisesRegex(RuntimeError, "exact target profile"):
            runner._verify_target_status("A", rx_good)

    def test_run_receipt_write_failure_after_flash_attempt_still_calls_restore(self) -> None:
        plan_path = ROOT / "evidence" / "physical" / "pulse-envelope-runner-test-plan.json"
        identities = {alias: f"{index:064X}" for index, alias in enumerate("ABC", 1)}
        plan = {"boards": {alias: {"usb_identity_sha256": identities[alias]}
                            for alias in "ABC"},
                "schedule": []}
        ports = {"A": "COM21", "B": "COM24", "C": "COM12"}
        output_root = ROOT / "evidence" / "physical"
        with tempfile.TemporaryDirectory(dir=output_root) as temporary:
            output_dir = Path(temporary) / "run"
            calls = {"run": 0}
            real_write_json = runner._write_json

            def fail_one_post_flash_run_checkpoint(path, value, *, exclusive=False):
                if path.name == "run.json":
                    calls["run"] += 1
                    if calls["run"] == 2:
                        raise OSError("injected run receipt write failure")
                return real_write_json(path, value, exclusive=exclusive)

            restore_calls = []

            def install_attempted(_ports, _plan, receipt):
                receipt["flash_attempted_any"] = True
                return True

            def restore(_ports, _plan, _receipt_path):
                restore_calls.append("restore")
                return {"result": "PASS", "all_restored": True,
                        "all_board_radio_off": True,
                        "restored": {alias: {"result": "PASS"} for alias in "ABC"},
                        "final_safe_off": {alias: {"result": "PASS"} for alias in "ABC"}}

            def verified_rx(*_args, **_kwargs):
                return {"result": "PASS", "radio_off_verified": True,
                        "final": {"firmware": "sdr8266-rawburst",
                                  "version": "BANK32-0.1.1", "chip": "ESP8266EX",
                                  "cpu_mhz": 80, "radio": "off"}}

            def verified_tx(*_args, **_kwargs):
                return {"result": "PASS", "radio_off_verified": True,
                        "final_info": {"firmware": "sdr8266-tx-fixed-2412",
                                       "version": "0.1.24", "chip": "ESP8266EX",
                                       "cpu_mhz": 80, "radio": "off"}}

            with patch.object(runner, "verify_plan", return_value=(plan, "A" * 64)), \
                    patch.object(runner, "_ports", return_value=ports), \
                    patch.object(runner, "_live_restore_profiles", return_value={}), \
                    patch.object(runner, "_install_targets", side_effect=install_attempted), \
                    patch.object(runner, "verify_bank32_off_port", side_effect=verified_rx), \
                    patch.object(runner, "verify_tx_off_port", side_effect=verified_tx), \
                    patch.object(runner, "_restore_all", side_effect=restore), \
                    patch.object(runner, "_write_json", side_effect=fail_one_post_flash_run_checkpoint):
                result = runner.run(plan_path, output_dir)

        self.assertEqual(calls["run"], 3)
        self.assertEqual(restore_calls, ["restore"])
        self.assertEqual(result["restoration_result"], "PASS")
        self.assertIn("injected run receipt write failure", result["failure"])

    def test_post_bank_checkpoint_failure_has_terminal_result_and_restores(self) -> None:
        plan_path = ROOT / "evidence" / "physical" / "pulse-envelope-runner-post-bank-test-plan.json"
        identities = {alias: f"{index:064X}" for index, alias in enumerate("ABC", 1)}
        plan = {
            "boards": {alias: {"usb_identity_sha256": identities[alias]}
                       for alias in "ABC"},
            "schedule": [{"receiver": "A", "condition": "source-off",
                          "block": 1, "bank_index": 1}],
        }
        ports = {"A": "COM21", "B": "COM24", "C": "COM12"}
        output_root = ROOT / "evidence" / "physical"
        with tempfile.TemporaryDirectory(dir=output_root) as temporary:
            output_dir = Path(temporary) / "run"
            calls = {"run": 0}
            real_write_json = runner._write_json

            def fail_after_bank(path, value, *, exclusive=False):
                if path.name == "run.json":
                    calls["run"] += 1
                    if calls["run"] == 4:
                        raise OSError("injected post-bank checkpoint failure")
                return real_write_json(path, value, exclusive=exclusive)

            def install_attempted(_ports, _plan, receipt):
                receipt["flash_attempted_any"] = True
                return True

            def capture(_receiver_port, _source_port, payload_path, **_kwargs):
                for path in (payload_path, payload_path.with_suffix(".metadata.bin"),
                             payload_path.with_suffix(".bank.json"),
                             payload_path.with_suffix(".duplex.json")):
                    path.write_bytes(b"fixture")
                return {"result": "PASS"}

            def verified_rx(*_args, **_kwargs):
                return {"result": "PASS", "radio_off_verified": True,
                        "final": {"firmware": "sdr8266-rawburst",
                                  "version": "BANK32-0.1.1", "chip": "ESP8266EX",
                                  "cpu_mhz": 80, "radio": "off"}}

            def verified_tx(*_args, **_kwargs):
                return {"result": "PASS", "radio_off_verified": True,
                        "final_info": {"firmware": "sdr8266-tx-fixed-2412",
                                       "version": "0.1.24", "chip": "ESP8266EX",
                                       "cpu_mhz": 80, "radio": "off"}}

            restore_calls = []

            def restore(_ports, _plan, _receipt_path):
                restore_calls.append("restore")
                return {"result": "PASS", "all_restored": True,
                        "all_board_radio_off": True,
                        "restored": {alias: {"result": "PASS"} for alias in "ABC"},
                        "final_safe_off": {alias: {"result": "PASS"} for alias in "ABC"}}

            with patch.object(runner, "verify_plan", return_value=(plan, "A" * 64)), \
                    patch.object(runner, "_ports", return_value=ports), \
                    patch.object(runner, "_live_restore_profiles", return_value={}), \
                    patch.object(runner, "_install_targets", side_effect=install_attempted), \
                    patch.object(runner, "capture_raw32_pulse_envelope_bank", side_effect=capture), \
                    patch.object(runner, "verify_bank32_off_port", side_effect=verified_rx), \
                    patch.object(runner, "verify_tx_off_port", side_effect=verified_tx), \
                    patch.object(runner, "_restore_all", side_effect=restore), \
                    patch.object(runner, "_write_json", side_effect=fail_after_bank):
                result = runner.run(plan_path, output_dir)

        self.assertEqual(calls["run"], 5)
        self.assertEqual(restore_calls, ["restore"])
        self.assertEqual(result["result"], "RUNNER-FAIL")
        self.assertEqual(result["restoration_result"], "PASS")
        self.assertIn("injected post-bank checkpoint failure", result["failure"])

    def test_restoration_continues_all_boards_when_checkpoint_writes_fail(self) -> None:
        identities = {alias: f"{index:064X}" for index, alias in enumerate("ABC", 1)}
        plan = {
            "boards": {alias: {"usb_identity_sha256": identities[alias]}
                       for alias in "ABC"},
            "artifacts": {f"restore_{alias}": {
                "image_file": f"restore-{alias}.bin", "image_sha256": f"{alias * 64}",
                "image_bytes": 123,
            } for alias in "ABC"},
        }
        ports = {"A": "COM21", "B": "COM24", "C": "COM12"}
        flashed = []

        def flash(port, identity, image_file, image_hash, image_bytes):
            flashed.append((port, image_file))
            return {"result": "PASS"}

        def receiver_off(port, *, baud):
            alias = "A" if port == "COM21" else "C"
            firmware, version, cpu = runner.RESTORE_PROFILE[alias]
            return {"radio_off_verified": True,
                    "firmware": {"firmware": firmware, "version": version,
                                 "cpu_mhz": cpu, "radio": "off"}}

        def source_off(port, device_alias, action):
            firmware, version, cpu = runner.RESTORE_PROFILE["B"]
            return {"radio_off_verified": True, "shutdown_checks_passed": True,
                    "firmware": {"firmware": firmware, "version": version,
                                 "cpu_mhz": cpu, "radio": "off"}}

        with patch.object(runner, "verify_bank32_off_port",
                          return_value={"result": "PASS", "radio_off_verified": True}), \
                patch.object(runner, "verify_tx_off_port",
                             return_value={"result": "PASS", "radio_off_verified": True}), \
                patch.object(runner, "_flash_image", side_effect=flash), \
                patch.object(runner, "emergency_rawburst_off", side_effect=receiver_off), \
                patch.object(runner, "operate_tx_fixture", side_effect=source_off), \
                patch.object(runner, "_write_json", side_effect=OSError("disk full")):
            result = runner._restore_all(ports, plan, Path("restoration.json"))

        self.assertEqual(len(flashed), 3)
        self.assertEqual(result["result"], "PASS")
        self.assertTrue(result["all_restored"])
        self.assertTrue(result["all_board_radio_off"])
        self.assertGreaterEqual(len(result["checkpoint_write_errors"]), 1)


if __name__ == "__main__":
    unittest.main()

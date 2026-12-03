from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import run_raw32_gain_step as gain_runner  # noqa: E402
import run_raw32_gain_step_selector_smoke as selector  # noqa: E402


def _preflight() -> tuple[dict[str, object], dict[str, object]]:
    identities = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}
    ports = {"A": "COM21", "B": "COM24", "C": "COM12"}
    row: dict[str, object] = {
        "created_utc": "2026-12-02T14:31:54+00:00",
        "age_seconds_at_freeze": 0.0,
        "boards": {
            alias: {
                "usb_identity_sha256": identities[alias],
                "port_at_preflight": ports[alias],
            } for alias in "ABC"
        },
    }
    bindings: dict[str, object] = {
        "collection": {"file": "evidence/physical/fake-preflight/collection.json",
                       "sha256": "1" * 64},
        "boards": {alias: {"file": f"evidence/physical/fake-preflight/board-{alias.lower()}.json",
                           "sha256": str(index) * 64}
                   for index, alias in enumerate("ABC", start=2)},
    }
    return row, bindings


def _safe_off() -> dict[str, object]:
    return {
        "all_off": True,
        **{alias: {"result": "PASS", "radio_off_verified": True}
           for alias in "ABC"},
    }


def _source_info() -> dict[str, object]:
    return {
        "radio": "off", "channel": 0, "center_mhz": 0,
        "tx_pll_offset_units": 0, "ask": 63, "apwr_code": 32,
        "tone_gate_off_readback": True, "pbus_teardown_ok": True,
        "manual_mode_off_readback": True, "wifi_off_readback": True,
        "shutdown_checks_passed": True, "tx_clock_disable_issued": True,
        "tx_clock_readback": False, "tx_clock_readback_available": False,
    }


def _gain_info(index: int) -> dict[str, object]:
    return {
        "gain_profile_index": index,
        "gain_profile_readback_verified": True,
        "gain_pbus_b2_a1": 454,
        "gain_pbus_b3_a1": 0,
        "gain_pbus_b3_a2": 6 + 8 * index,
        "gain_layout": 50462976,
        "radio": "off",
    }


def _selector_smoke() -> dict[str, object]:
    profiles = []
    for index in (0, 1, 2):
        profiles.append({
            "gain_index": index,
            "init": (
                f"INIT ok channel=1 rx_pll_offset_units=0 pll_offset_readback=false "
                f"gain_profile_index={index} gain_profile_readback_verified=true "
                f"gain_pbus_b2_a1=454 gain_pbus_b3_a1=0 "
                f"gain_pbus_b3_a2={6 + 8 * index} gain_layout=50462976"),
            "final_info": _gain_info(index),
            "off_ack": "OFF ok",
            "result": "PASS",
            "capture_started": False,
            "tx_started": False,
        })
    return {
        "result": "PASS", "profiles": profiles,
        "source_before": {"firmware": _source_info()},
        "source_after": {"firmware": _source_info()},
        "capture_started": False, "tx_started": False,
    }


class Raw32GainStepSelectorSmokeTests(unittest.TestCase):
    def test_source_serial_uses_shared_no_reset_opener_and_pinned_uart_profile(self):
        source_ser = object()
        with patch.object(gain_runner, "_connect_serial", return_value=source_ser) as connect:
            observed = gain_runner._connect_source_serial("COM24")

        self.assertIs(observed, source_ser)
        connect.assert_called_once_with(
            "COM24", gain_runner.SOURCE_BAUD, timeout=0.05, write_timeout=1.0)

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="gain-step-selector-smoke-", dir=ROOT)
        self.root = Path(self.temp.name)
        self.output = self.root / "evidence"
        self.output.mkdir()
        self.preflight_path = (
            ROOT / "evidence/physical/raw32-gain-step-20261202/"
            "preflight-resume-20261202T1431Z/collection.json")
        self.ports = {"A": "COM21", "B": "COM24", "C": "COM12"}
        self.preflight_row, self.bindings = _preflight()
        self.artifacts = selector._build_artifacts()
        self.restore_artifact = self.artifacts["restore_A"]

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _readback(self, _port: str, _identity: str, length: int) -> dict[str, object]:
        if length == self.restore_artifact["image_bytes"]:
            return {"readback_bytes": self.restore_artifact["image_bytes"],
                    "readback_sha256": self.restore_artifact["image_sha256"]}
        return {"readback_bytes": length, "readback_sha256": "F" * 64}

    def _patches(self, *, flash_side_effect: object = None,
                 smoke_side_effect: object = None,
                 initial_readback_side_effect: object = None):
        from contextlib import ExitStack

        stack = ExitStack()
        stack.enter_context(patch.object(
            selector, "_validate_preflight",
            return_value=(self.preflight_row, self.bindings)))
        stack.enter_context(patch.object(gain_runner, "_resolve_ports",
                                         return_value=dict(self.ports)))
        stack.enter_context(patch.object(gain_runner, "_refresh_ports", return_value={}))
        stack.enter_context(patch.object(selector, "_safe_off", return_value=_safe_off()))
        readback = initial_readback_side_effect or self._readback
        stack.enter_context(patch.object(selector.bank_smoke, "_read_flash_hash",
                                         side_effect=readback))
        if flash_side_effect is None:
            flash_side_effect = [{"write_verify": "PASS"}, {"write_verify": "PASS"}]
        flash_patch = stack.enter_context(patch.object(
            selector.bank_smoke, "_flash_image", side_effect=flash_side_effect))
        stack.enter_context(patch.object(gain_runner, "_verify_gain_target",
                                         return_value={"result": "PASS", "radio_off_verified": True}))
        smoke_patch = stack.enter_context(patch.object(
            gain_runner, "_smoke_gain_profiles",
            side_effect=smoke_side_effect or (lambda *_args: _selector_smoke())))
        return stack, flash_patch, smoke_patch

    def _run(self) -> dict[str, object]:
        return selector.run(
            self.preflight_path, self.output,
            operator_confirmation=selector.OPERATOR_CONFIRMATION)

    def test_normal_path_flashes_only_a_smokes_three_profiles_and_restores_exactly(self):
        stack, flash_patch, smoke_patch = self._patches()
        with stack:
            result = self._run()

        self.assertEqual(result["result"], "PASS", json.dumps(result, indent=2))
        self.assertEqual(result["restoration_result"], "PASS")
        self.assertTrue(result["restored_exact_A_image"])
        self.assertTrue(result["all_devices_radio_off_verified"])
        self.assertFalse(result["capture_started"])
        self.assertFalse(result["tx_started"])
        self.assertEqual(flash_patch.call_count, 2)
        self.assertEqual([call.args[0] for call in flash_patch.call_args_list],
                         ["COM21", "COM21"])
        smoke_patch.assert_called_once()
        main_receipt = json.loads((self.output / "selector-smoke.json").read_text())
        restoration = json.loads((self.output / "restoration.json").read_text())
        self.assertEqual(main_receipt["schema"], selector.SCHEMA)
        self.assertIn("tools/run_raw32_gain_step_selector_smoke.py",
                      main_receipt["prerequisite_code_sha256_normalized_lf"])
        self.assertIn("receiver_target", main_receipt["artifacts"])
        self.assertIn("restore_A", main_receipt["artifacts"])
        self.assertEqual(restoration["result"], "PASS")
        self.assertEqual(restoration["attempts"][0]["smoke_checkpoint_sha256"],
                         main_receipt["pre_restore_smoke_sha256"])
        self.assertEqual(main_receipt["restoration_sha256"],
                         selector._sha256(self.output / "restoration.json"))

    def test_partial_target_flash_exception_still_restores_a_and_verifies_all_off(self):
        stack, flash_patch, _ = self._patches(
            flash_side_effect=[RuntimeError("simulated partial target write"),
                               {"write_verify": "PASS"}])
        with stack:
            result = self._run()

        self.assertEqual(result["result"], "FAIL")
        self.assertTrue(result["target_flash_attempted"])
        self.assertEqual(result["restoration_result"], "PASS")
        self.assertTrue(result["restored_exact_A_image"])
        self.assertTrue(result["all_devices_radio_off_verified"])
        self.assertEqual(flash_patch.call_count, 2)
        self.assertEqual([call.args[0] for call in flash_patch.call_args_list],
                         ["COM21", "COM21"])
        self.assertEqual(result["failure"]["message"], "simulated partial target write")

    def test_profile_smoke_failure_triggers_restore_without_retrying_selector(self):
        stack, flash_patch, smoke_patch = self._patches(
            smoke_side_effect=RuntimeError("simulated INIT readback mismatch"))
        with stack:
            result = self._run()

        self.assertEqual(result["result"], "FAIL")
        self.assertTrue(result["target_flash_attempted"])
        self.assertEqual(result["restoration_result"], "PASS")
        self.assertTrue(result["restored_exact_A_image"])
        self.assertEqual(flash_patch.call_count, 2)
        smoke_patch.assert_called_once()
        self.assertEqual(result["failure"]["message"], "simulated INIT readback mismatch")

    def test_failed_restore_is_recorded_and_restore_only_recovers_it(self):
        stack, flash_patch, _ = self._patches(
            flash_side_effect=[{"write_verify": "PASS"}, RuntimeError("simulated restore outage")])
        with stack:
            first = self._run()

        self.assertEqual(first["result"], "FAIL")
        self.assertTrue(first["target_flash_attempted"])
        self.assertEqual(first["restoration_result"], "FAIL")
        self.assertFalse(first["restored_exact_A_image"])
        self.assertTrue(first["all_devices_radio_off_verified"])
        self.assertEqual(flash_patch.call_count, 2)
        smoke_path = self.output / "selector-smoke.json"

        with patch.object(selector.bank_smoke, "_currently_identified_ports",
                          return_value=(dict(self.ports), {})), \
             patch.object(gain_runner, "_refresh_ports", return_value={}), \
             patch.object(gain_runner, "validate_candidate_fingerprint"), \
             patch.object(selector, "_safe_off", return_value=_safe_off()), \
             patch.object(selector.bank_smoke, "_read_flash_hash", side_effect=self._readback), \
             patch.object(selector.bank_smoke, "_flash_image", return_value={"write_verify": "PASS"}) as retry_flash:
            recovered = selector.restore_only(
                smoke_path, operator_confirmation=selector.OPERATOR_CONFIRMATION)

        self.assertEqual(recovered["restore_only_result"], "PASS")
        self.assertTrue(recovered["restored_exact_A_image"])
        self.assertTrue(recovered["all_devices_radio_off_verified"])
        retry_flash.assert_called_once()
        self.assertEqual(retry_flash.call_args.args[0], "COM21")
        restoration = json.loads((self.output / "restoration.json").read_text())
        self.assertEqual([row["result"] for row in restoration["attempts"]],
                         ["FAIL", "PASS"])

    def test_restore_only_flashes_a_when_only_a_is_present_and_reports_missing_off_checks(self):
        stack, _flash_patch, _ = self._patches(
            flash_side_effect=[{"write_verify": "PASS"},
                               RuntimeError("simulated restore outage")])
        with stack:
            first = self._run()

        self.assertEqual(first["restoration_result"], "FAIL")
        smoke_path = self.output / "selector-smoke.json"
        missing = {"B": "not enumerated", "C": "not enumerated"}
        partial_safe_off = {
            "all_off": False,
            "A": {"result": "PASS", "radio_off_verified": True},
            "B": {"result": "FAIL", "radio_off_verified": False,
                  "error": "not present during recovery"},
            "C": {"result": "FAIL", "radio_off_verified": False,
                  "error": "not present during recovery"},
        }
        with patch.object(selector.bank_smoke, "_currently_identified_ports",
                          return_value=({"A": "COM21"}, missing)), \
             patch.object(gain_runner, "_refresh_ports", return_value=missing), \
             patch.object(gain_runner, "validate_candidate_fingerprint"), \
             patch.object(selector, "_safe_off", return_value=partial_safe_off), \
             patch.object(selector.bank_smoke, "_read_flash_hash", side_effect=self._readback), \
             patch.object(selector.bank_smoke, "_flash_image",
                          return_value={"write_verify": "PASS"}) as restore_flash:
            recovered = selector.restore_only(
                smoke_path, operator_confirmation=selector.OPERATOR_CONFIRMATION)

        self.assertEqual(recovered["restore_only_result"], "FAIL")
        self.assertTrue(recovered["restored_exact_A_image"])
        self.assertFalse(recovered["all_devices_radio_off_verified"])
        restore_flash.assert_called_once()
        self.assertEqual(restore_flash.call_args.args[0], "COM21")

    def test_restore_only_still_attempts_flash_if_smoke_checkpoint_write_fails(self):
        stack, _flash_patch, _ = self._patches(
            flash_side_effect=[{"write_verify": "PASS"},
                               RuntimeError("simulated restore outage")])
        with stack:
            first = self._run()
        self.assertEqual(first["restoration_result"], "FAIL")

        smoke_path = self.output / "selector-smoke.json"
        original_write = selector._write_json
        smoke_write_count = 0

        def fail_one_smoke_write(path: Path, value: dict[str, object], *,
                                 exclusive: bool = False) -> None:
            nonlocal smoke_write_count
            if path == smoke_path:
                smoke_write_count += 1
                if smoke_write_count == 1:
                    raise OSError("simulated smoke receipt write failure")
            original_write(path, value, exclusive=exclusive)

        with patch.object(selector.bank_smoke, "_currently_identified_ports",
                          return_value=(dict(self.ports), {})), \
             patch.object(gain_runner, "_refresh_ports", return_value={}), \
             patch.object(gain_runner, "validate_candidate_fingerprint"), \
             patch.object(selector, "_safe_off", return_value=_safe_off()), \
             patch.object(selector.bank_smoke, "_read_flash_hash", side_effect=self._readback), \
             patch.object(selector.bank_smoke, "_flash_image",
                          return_value={"write_verify": "PASS"}) as restore_flash, \
             patch.object(selector, "_write_json", side_effect=fail_one_smoke_write):
            recovered = selector.restore_only(
                smoke_path, operator_confirmation=selector.OPERATOR_CONFIRMATION)

        self.assertEqual(smoke_write_count, 2)
        self.assertEqual(recovered["restore_only_result"], "FAIL")
        self.assertTrue(recovered["restored_exact_A_image"])
        restore_flash.assert_called_once()
        restoration = json.loads((self.output / "restoration.json").read_text())
        self.assertEqual(
            restoration["attempts"][-1]["checkpoint_errors"][0]["phase"],
            "RESTORE-ONLY-PRE-RESTORE-SMOKE-CHECKPOINT")

    def test_failed_preflash_off_gate_prevents_any_target_write(self):
        failed_off = {
            "all_off": False,
            **{alias: {"result": "FAIL", "radio_off_verified": False}
               for alias in "ABC"},
        }
        stack, flash_patch, _ = self._patches()
        with stack, patch.object(selector, "_safe_off", side_effect=[failed_off, failed_off]):
            result = self._run()

        self.assertEqual(result["result"], "FAIL")
        self.assertFalse(result["target_flash_attempted"])
        self.assertFalse(result["all_devices_radio_off_verified"])
        flash_patch.assert_not_called()

    def test_final_off_failure_keeps_restoration_success_but_fails_batch(self):
        failed_off = {
            "all_off": False,
            "A": {"result": "PASS", "radio_off_verified": True},
            "B": {"result": "FAIL", "radio_off_verified": False},
            "C": {"result": "PASS", "radio_off_verified": True},
        }
        stack, flash_patch, _ = self._patches()
        with stack, patch.object(selector, "_safe_off",
                                 side_effect=[_safe_off(), _safe_off(), failed_off]):
            result = self._run()

        self.assertEqual(result["result"], "FAIL")
        self.assertTrue(result["restored_exact_A_image"])
        self.assertEqual(result["restoration_result"], "FAIL")
        self.assertFalse(result["all_devices_radio_off_verified"])
        self.assertEqual(flash_patch.call_count, 2)

    def test_restore_readback_mismatch_is_a_failure_even_if_off_checks_pass(self):
        read_count = 0

        def bad_restore_readback(_port: str, _identity: str,
                                 length: int) -> dict[str, object]:
            nonlocal read_count
            read_count += 1
            if read_count == 1:
                return self._readback(_port, _identity, length)
            return {"readback_bytes": length, "readback_sha256": "0" * 64}

        stack, flash_patch, _ = self._patches(
            initial_readback_side_effect=bad_restore_readback)
        with stack:
            result = self._run()

        self.assertEqual(result["result"], "FAIL")
        self.assertTrue(result["target_flash_attempted"])
        self.assertEqual(result["restoration_result"], "FAIL")
        self.assertFalse(result["restored_exact_A_image"])
        self.assertTrue(result["all_devices_radio_off_verified"])
        self.assertEqual(flash_patch.call_count, 2)
        restoration = json.loads((self.output / "restoration.json").read_text())
        self.assertFalse(restoration["attempts"][0]["restore_exact_verified"])
        self.assertIn("readback differs", restoration["attempts"][0]["failure"]["message"])

    def test_mismatched_initial_a_image_prevents_any_target_flash(self):
        def wrong_image(*_args: object) -> dict[str, object]:
            return {"readback_bytes": self.restore_artifact["image_bytes"],
                    "readback_sha256": "0" * 64}

        stack, flash_patch, _ = self._patches(initial_readback_side_effect=wrong_image)
        with stack:
            result = self._run()

        self.assertEqual(result["result"], "FAIL")
        self.assertFalse(result["target_flash_attempted"])
        self.assertEqual(result["restoration_result"], "NOT-REQUIRED")
        self.assertTrue(result["all_devices_radio_off_verified"])
        flash_patch.assert_not_called()

    def test_operator_token_and_empty_directory_are_required_before_device_work(self):
        stack, flash_patch, _ = self._patches()
        with stack:
            with self.assertRaises(PermissionError):
                selector.run(self.preflight_path, self.output,
                             operator_confirmation="wrong-token")
            (self.output / "keep.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                self._run()
        flash_patch.assert_not_called()

    def test_board_b_status_adapter_is_identity_bound_and_status_only(self):
        status = {
            "result": "PASS", "claim_class": "PHYSICAL", "device_alias": "Board B",
            "action": "status", "radio_off_verified": True,
            "shutdown_checks_passed": True, "tx_clock_readback_available": False,
            "firmware": {
                "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
                "protocol": 1, "chip": "ESP8266EX", "flash_bytes": 4_194_304,
                "cpu_mhz": 80, "radio": "off", "channel": 0, "center_mhz": 0,
                "tx_pll_offset_units": 0, "ask": 63, "apwr_code": 32,
                "capabilities": "fixed-long-code-pilot", "tone_gate_off_readback": True,
                "tx_clock_disable_issued": True, "tx_clock_readback": False,
                "pbus_teardown_ok": True, "manual_mode_off_readback": True,
                "wifi_off_readback": True, "shutdown_checks_passed": True,
            },
        }
        with patch.object(gain_runner, "validate_candidate_fingerprint") as fingerprint, \
             patch.object(selector, "operate_tx_fixture", return_value=status) as operate:
            observed = selector._board_b_018_status("COM24", "B" * 64)

        fingerprint.assert_called_once_with("COM24", "B" * 64)
        operate.assert_called_once_with("COM24", "Board B", "status")
        self.assertEqual(observed["firmware"]["version"], "0.1.18")
        self.assertEqual(observed["action"], "status")
        self.assertTrue(gain_runner.pilot._source_safe_off(observed["firmware"]))
        self.assertIn("no ARM/START/ESTOP", observed["scope"])

    def test_shared_selector_helper_status_hook_is_restored_after_failure(self):
        pilot = gain_runner.pilot
        original = pilot._source_status
        with patch.object(gain_runner, "_smoke_gain_profiles",
                          side_effect=RuntimeError("smoke failed")):
            with self.assertRaisesRegex(RuntimeError, "smoke failed"):
                selector._selector_profile_smoke(self.ports, {a: a * 64 for a in "ABC"})
        self.assertIs(pilot._source_status, original)


if __name__ == "__main__":
    unittest.main()

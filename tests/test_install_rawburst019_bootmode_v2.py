from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

import install_rawburst019_bootmode_v2 as installer  # noqa: E402
from preregister_rawburst019_bootmode_v2 import SCHEMA  # noqa: E402


class Rawburst019BootmodeV2InstallerTests(unittest.TestCase):
    def _fixture(self, root: Path):
        ports = {"A": "A", "B": "B", "C": "C"}
        identities = {alias: str(index) * 64
                      for index, alias in enumerate("ABC", start=1)}
        plan = {
            "schema": SCHEMA,
            "mission": "SDR8266-RX-001",
            "outputs": {"installation_checkpoint": "evidence/v2-install/installation.json"},
            "artifacts": {"rawburst019_target": {}, "restore_C": {"image_sha256": "R" * 64}},
        }
        preregistration = root / "evidence/v2-install/preregistration.json"
        preregistration.parent.mkdir(parents=True, exist_ok=True)
        preregistration.write_text("{}\n", encoding="utf-8")
        output = root / plan["outputs"]["installation_checkpoint"]
        return plan, preregistration, output, ports, identities

    @staticmethod
    def _status(alias: str, *, active: bool = False) -> dict:
        version = {"A": "0.1.3", "B": "0.1.18", "C": "0.1.5"}[alias]
        return {
            "result": "FAIL" if active else "PASS",
            "known_supported_profile": True,
            "radio_off_verified": not active,
            "device_alias": f"Board {alias}",
            "firmware": {"version": version},
        }

    def test_active_known_board_b_is_stopped_identity_bound_then_install_aborts(self) -> None:
        with tempfile.TemporaryDirectory(prefix="bootmode-v2-install-", dir=ROOT / "evidence") as tmp:
            root = Path(tmp)
            plan, preregistration, output, ports, identities = self._fixture(root)
            safe_off = {
                alias: {"result": "PASS", "radio_off_verified": True}
                for alias in "ABC"
            }

            def checkpoint(path, receipt):
                path = Path(path)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(receipt), encoding="utf-8")

            with (
                patch.object(installer, "ROOT", root),
                patch.object(installer, "validate_plan",
                             return_value=(plan, ports, identities)) as validate,
                patch.object(installer, "validate_preflight_freshness", return_value=None),
                patch.object(installer, "_initial_receiver_status", side_effect=lambda alias, *a, **k:
                             self._status(alias)),
                patch.object(installer, "_initial_source_status",
                             return_value=self._status("B", active=True)),
                patch.object(installer, "safe_all_off", return_value=safe_off) as safe_off_mock,
                patch.object(installer, "write_checkpoint", side_effect=checkpoint),
                patch.object(installer, "_install_image") as flash_mock,
            ):
                with self.assertRaisesRegex(RuntimeError,
                                            r"supported Board\(s\) B reported active.*safe-off verification=PASS"):
                    installer.install(preregistration, output)

            validate.assert_called_once_with(preregistration.resolve(), live=True)
            safe_off_mock.assert_called_once_with(ports, identities)
            flash_mock.assert_not_called()
            recovery = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(recovery["phase"], "PRE-FLASH-ACTIVE-STATE-SAFE-OFF")
            self.assertTrue(recovery["all_devices_radio_off_verified"])
            self.assertEqual(recovery["pre_install_safe_off_result"], "PASS")
            self.assertTrue(recovery["pre_install_status"]["B"]["known_supported_profile"])

    def test_fingerprint_validation_failure_never_attempts_safe_off_or_status(self) -> None:
        with tempfile.TemporaryDirectory(prefix="bootmode-v2-fingerprint-", dir=ROOT / "evidence") as tmp:
            root = Path(tmp)
            plan, preregistration, output, _, _ = self._fixture(root)
            with (
                patch.object(installer, "ROOT", root),
                patch.object(installer, "validate_plan",
                             side_effect=ValueError("fingerprint mismatch")),
                patch.object(installer, "safe_all_off") as safe_off_mock,
                patch.object(installer, "_initial_receiver_status") as receiver_mock,
                patch.object(installer, "_initial_source_status") as source_mock,
            ):
                with self.assertRaisesRegex(ValueError, "fingerprint mismatch"):
                    installer.install(preregistration, output)

            safe_off_mock.assert_not_called()
            receiver_mock.assert_not_called()
            source_mock.assert_not_called()
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()

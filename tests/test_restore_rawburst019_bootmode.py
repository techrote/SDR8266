from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import restore_rawburst019_bootmode as restorer  # noqa: E402


class Rawburst019BootmodeRestoreTests(unittest.TestCase):
    def test_checkpoint_error_does_not_skip_image_restore_or_final_safe_off(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            outputs = {
                "preregistration": "evidence/test-restore/preregistration.json",
                "installation_checkpoint": "evidence/test-restore/installation.json",
                "restoration_checkpoint": "evidence/test-restore/restoration.json",
            }
            plan = {
                "mission": "SDR8266-RX-001",
                "outputs": outputs,
                "artifacts": {"restore_C": {
                    "image_file": "dist/restore.bin",
                    "image_sha256": "A" * 64,
                }},
            }
            plan_path = root / outputs["preregistration"]
            install_path = root / outputs["installation_checkpoint"]
            output_path = root / outputs["restoration_checkpoint"]
            plan_path.parent.mkdir(parents=True)
            plan_path.write_text("{}", encoding="utf-8")
            plan_hash = hashlib.sha256(plan_path.read_bytes()).hexdigest().upper()
            installation = {
                "schema": "sdr8266-rawburst019-bootmode-installation/1",
                "preregistration_sha256": plan_hash,
                "ports": {"A": "A", "B": "B", "C": "C"},
                "usb_identity_sha256_by_alias": {
                    "A": "1" * 64, "B": "2" * 64, "C": "3" * 64,
                },
            }
            install_path.parent.mkdir(parents=True, exist_ok=True)
            install_path.write_text(json.dumps(installation), encoding="utf-8")
            writes = 0

            def checkpoint(path: Path, value: dict) -> None:
                nonlocal writes
                writes += 1
                if writes == 1:
                    raise OSError("synthetic initial checkpoint failure")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(value), encoding="utf-8")

            safe_status = {
                alias: {"result": "PASS", "radio_off_verified": True}
                for alias in "ABC"
            }
            with (
                patch.object(restorer, "ROOT", root),
                patch.object(restorer, "validate_plan", return_value=(
                    plan, {"A": "A", "B": "B", "C": "C"}, installation[
                        "usb_identity_sha256_by_alias"])),
                patch.object(restorer, "safe_all_off", return_value=safe_status),
                patch.object(restorer, "receiver_status", return_value={
                    "radio_off_verified": True,
                    "firmware": {"version": "0.1.5"},
                }),
                patch.object(restorer, "_install_image", return_value={
                    "image_sha256": "A" * 64,
                    "readback_sha256": "A" * 64,
                    "write_verify": "PASS",
                    "readback_sha256_check": "PASS",
                }) as flash_mock,
                patch.object(restorer, "write_checkpoint", side_effect=checkpoint),
            ):
                receipt = restorer.restore(plan_path, install_path, None, output_path)

            self.assertEqual(receipt["result"], "FAIL")
            self.assertTrue(receipt["restored_profile_verified"])
            self.assertTrue(receipt["all_devices_radio_off_verified"])
            self.assertIn("synthetic initial checkpoint failure",
                          receipt["checkpoint_failures"][0]["message"])
            self.assertEqual(flash_mock.call_count, 1)
            self.assertEqual(writes, 3)
            self.assertTrue(output_path.is_file())


if __name__ == "__main__":
    unittest.main()

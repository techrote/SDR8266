from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import install_rawburst019_prepare_go_receivers as installer
import restore_rawburst019_prepare_go_receivers as restorer


class Rawburst019RestorationTests(unittest.TestCase):
    def _transaction(self, root: Path) -> tuple[Path, Path, dict[str, object]]:
        ports = {"A": "COM21", "B": "COM24", "C": "COM12"}
        identities = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}
        plan = {
            "receivers": {
                "A": {"port_at_preflight": ports["A"], "usb_identity_sha256": identities["A"]},
                "C": {"port_at_preflight": ports["C"], "usb_identity_sha256": identities["C"]},
            },
            "source_profile": {"port_at_preflight": ports["B"],
                               "usb_identity_sha256": identities["B"]},
            "receiver_profiles_before_install": {
                "A": {"version": "0.1.3", "baud": 115200, "cpu_mhz": 80},
                "C": {"version": "0.1.5", "baud": 460800, "cpu_mhz": 160},
            },
            "artifacts": {
                "rawburst019_target": {
                    "image_file": "dist/rawburst-0.1.9/target.bin",
                    "image_sha256": "D" * 64, "receipt_sha256": "E" * 64,
                },
                "restore_A": {"image_file": "dist/a.bin", "image_sha256": "1" * 64},
                "restore_C": {"image_file": "dist/c.bin", "image_sha256": "2" * 64},
            },
        }
        plan_path = root / "plan.json"
        plan_path.write_text(json.dumps(plan), encoding="utf-8")
        checkpoint = root / "installation.json"
        return plan_path, checkpoint, plan

    def test_install_writes_running_checkpoint_before_first_flash(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root = Path(directory)
            plan_path, checkpoint, plan = self._transaction(root)
            ports = installer._ports(plan)
            identities = installer._identities(plan)
            profiles = plan["receiver_profiles_before_install"]
            calls = 0

            def flash(*_args, **_kwargs):
                nonlocal calls
                calls += 1
                saved = json.loads(checkpoint.read_text(encoding="utf-8"))
                self.assertEqual(saved["result"], "RUNNING")
                self.assertEqual(saved["phase"], "FLASHING")
                self.assertEqual(saved["in_progress_board"], "A")
                raise SystemExit(17)

            with patch.object(installer, "_validate_plan", return_value=(ports, identities)), \
                    patch.object(installer, "_receiver_status", side_effect=lambda alias, port, identity, **kw: {
                        "result": "PASS", "firmware": {"version": kw["version"], "radio": "off"},
                        "host_baud": kw["baud"], "radio_off_verified": True}), \
                    patch.object(installer, "_source_status", return_value={
                        "result": "PASS", "radio_off_verified": True}), \
                    patch.object(installer, "_install_image", side_effect=flash):
                with self.assertRaises(SystemExit):
                    installer.install(plan_path, checkpoint)

            self.assertEqual(calls, 1)
            saved = json.loads(checkpoint.read_text(encoding="utf-8"))
            self.assertEqual(saved["result"], "RUNNING")
            self.assertEqual(saved["target_image_sha256"], "D" * 64)
            self.assertEqual(saved["restore_image_sha256_by_alias"], {"A": "1" * 64, "C": "2" * 64})

    def test_restore_accepts_matching_running_checkpoint_and_restores_both_images(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root = Path(directory)
            plan_path, checkpoint, plan = self._transaction(root)
            ports, identities = installer._ports(plan), installer._identities(plan)
            checkpoint.write_text(json.dumps({
                "schema": installer.INSTALL_SCHEMA, "result": "RUNNING",
                "preregistration_sha256": installer._hash(plan_path),
                "ports": ports, "usb_identity_sha256_by_alias": identities,
                "target_image_sha256": "D" * 64,
                "restore_image_sha256_by_alias": {"A": "1" * 64, "C": "2" * 64},
            }), encoding="utf-8")
            output = root / "restoration.json"
            flashed: list[str] = []

            def fake_flash(_port, artifact, _identity):
                flashed.append(artifact["image_sha256"])
                return {"write_verify": "PASS", "readback_sha256_check": "PASS"}

            def status(alias, port, identity, *, version, baud):
                return {"result": "PASS", "device_alias": f"Board {alias}",
                        "port": port, "usb_identity_sha256": identity,
                        "host_baud": baud,
                        "firmware": {"version": version,
                                     "cpu_mhz": 160 if version == "0.1.5" else 80},
                        "radio_off_verified": True}

            final = {
                alias: {"result": "PASS", "device_alias": f"Board {alias}",
                        "port": ports[alias], "usb_identity_sha256": identities[alias],
                        "host_baud": plan["receiver_profiles_before_install"][alias]["baud"],
                        "firmware": {"version": plan["receiver_profiles_before_install"][alias]["version"],
                                     "cpu_mhz": plan["receiver_profiles_before_install"][alias]["cpu_mhz"]},
                        "radio_off_verified": True}
                for alias in ("A", "C")
            }
            final["B"] = {"result": "PASS", "radio_off_verified": True,
                           "device_alias": "Board B", "port": ports["B"],
                           "usb_identity_sha256": identities["B"]}
            with patch.object(restorer, "_validate_plan"), \
                    patch.object(restorer, "validate_candidate_fingerprint"), \
                    patch.object(restorer, "_install_image", side_effect=fake_flash), \
                    patch.object(restorer, "_receiver_status", side_effect=status), \
                    patch.object(restorer, "_safe_final", return_value=final):
                receipt = restorer.restore(plan_path, checkpoint, None, output)

            self.assertEqual(flashed, ["1" * 64, "2" * 64])
            self.assertEqual(receipt["result"], "RESTORED-UNVERIFIED")
            self.assertTrue(receipt["restored_profiles_verified"])
            self.assertTrue(receipt["all_devices_radio_off_verified"])

    def test_restore_rejects_checkpoint_bound_to_another_identity_map(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root = Path(directory)
            plan_path, checkpoint, plan = self._transaction(root)
            ports, identities = installer._ports(plan), installer._identities(plan)
            checkpoint.write_text(json.dumps({
                "schema": installer.INSTALL_SCHEMA, "result": "RUNNING",
                "preregistration_sha256": installer._hash(plan_path),
                "ports": ports, "usb_identity_sha256_by_alias": {**identities, "A": "F" * 64},
                "target_image_sha256": "D" * 64,
                "restore_image_sha256_by_alias": {"A": "1" * 64, "C": "2" * 64},
            }), encoding="utf-8")
            with patch.object(restorer, "_validate_plan"):
                with self.assertRaisesRegex(ValueError, "does not bind"):
                    restorer.restore(plan_path, checkpoint, None, root / "restore.json")


if __name__ == "__main__":
    unittest.main()

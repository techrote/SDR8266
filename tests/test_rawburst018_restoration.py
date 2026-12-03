from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from verify_rawburst018_prefill_restoration import verify


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


class Rawburst018RestorationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(
            dir=ROOT, prefix=".rawburst018-restoration-test-")
        self.root = Path(self.temp.name)
        self.ports = {"A": "COM21", "B": "COM24", "C": "COM12"}
        self.identities = {alias: alias * 64 for alias in "ABC"}
        profiles = {
            "A": {"version": "0.1.3", "cpu_mhz": 80, "baud": 115200},
            "C": {"version": "0.1.5", "cpu_mhz": 160, "baud": 460800},
        }
        artifacts = {}
        steps = []
        for alias in ("A", "C"):
            image = self.root / f"restore-{alias}.bin"
            image.write_bytes(f"restore image {alias}".encode("ascii"))
            receipt = self.root / f"restore-{alias}.json"
            receipt.write_text('{"result":"PASS"}\n', encoding="utf-8")
            image_sha = _sha(image)
            artifacts[f"restore_{alias}"] = {
                "image_file": image.relative_to(ROOT).as_posix(),
                "image_sha256": image_sha,
                "image_bytes": image.stat().st_size,
                "receipt_file": receipt.relative_to(ROOT).as_posix(),
                "receipt_sha256": _sha(receipt),
            }
            profile = profiles[alias]
            status = {
                "result": "PASS", "device_alias": f"Board {alias}",
                "port": self.ports[alias],
                "usb_identity_sha256": self.identities[alias],
                "host_baud": profile["baud"], "radio_off_verified": True,
                "firmware": {
                    "version": profile["version"], "cpu_mhz": profile["cpu_mhz"],
                    "channel": 0, "rx_pll_offset_units": 0, "map_safe": True,
                },
            }
            steps.append({
                "board_alias": alias, "result": "PASS", "port": self.ports[alias],
                "usb_identity_sha256": self.identities[alias],
                "flash": {"image_sha256": image_sha,
                          "readback_sha256": image_sha,
                          "readback_bytes": image.stat().st_size,
                          "write_verify": "PASS"},
                "post_restore_status": status,
            })

        self.plan = {
            "schema": "sdr8266-rawburst018-prefill-preregistration/1",
            "receivers": {
                alias: {"port_at_preflight": self.ports[alias],
                        "usb_identity_sha256": self.identities[alias]}
                for alias in ("A", "C")
            },
            "source_profile": {
                "port_at_preflight": self.ports["B"],
                "usb_identity_sha256": self.identities["B"],
            },
            "receiver_profiles_before_install": profiles,
            "artifacts": artifacts,
        }
        self.plan_path = self.root / "preregistration.json"
        self.plan_path.write_text(json.dumps(self.plan, sort_keys=True) + "\n",
                                  encoding="utf-8")
        self.installation = {
            "schema": "sdr8266-rawburst018-prefill-installation/1",
            "result": "PASS", "preregistration_sha256": _sha(self.plan_path),
            "ports": self.ports,
            "usb_identity_sha256_by_alias": self.identities,
            "installation_order": ["A", "C"],
        }
        self.installation_path = self.root / "installation.json"
        self.installation_path.write_text(
            json.dumps(self.installation, sort_keys=True) + "\n", encoding="utf-8")
        self.run_order = {
            "schema": "sdr8266-rawburst018-prefill-run-order/1",
            "preregistration_sha256": _sha(self.plan_path),
            "installation_receipt_sha256": _sha(self.installation_path),
            "usb_identity_sha256_by_alias": self.identities,
        }
        self.run_order_path = self.root / "run-order.json"
        self.run_order_path.write_text(
            json.dumps(self.run_order, sort_keys=True) + "\n", encoding="utf-8")
        final = {}
        for alias in "ABC":
            if alias in "AC":
                profile = profiles[alias]
                info = {"chip": "ESP8266EX", "flash_bytes": 4_194_304,
                        "radio": "off", "channel": 0,
                        "rx_pll_offset_units": 0,
                        "version": profile["version"],
                        "cpu_mhz": profile["cpu_mhz"]}
                baud = profile["baud"]
            else:
                info = {"chip": "ESP8266EX", "flash_bytes": 4_194_304,
                        "radio": "off", "version": "0.1.18",
                        "shutdown_checks_passed": True,
                        "tx_clock_readback": False}
                baud = None
            final[alias] = {
                "device_alias": f"Board {alias}", "port": self.ports[alias],
                "usb_identity_sha256": self.identities[alias],
                "radio_off_verified": True, "host_baud": baud,
                "firmware": info,
            }
        self.restoration = {
            "schema": "sdr8266-rawburst018-prefill-restoration/1",
            "result": "PASS", "preregistration_sha256": _sha(self.plan_path),
            "installation_receipt_sha256": _sha(self.installation_path),
            "run_order_sha256": _sha(self.run_order_path),
            "ports": self.ports,
            "usb_identity_sha256_by_alias": self.identities,
            "restoration_order": ["A", "C"],
            "restored_profiles_verified": True,
            "all_devices_radio_off_verified": True,
            "steps": steps, "final_safe_off_status": final,
        }
        self.restoration_path = self.root / "restoration.json"
        self._write_restoration()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _write_restoration(self) -> None:
        self.restoration_path.write_text(
            json.dumps(self.restoration, sort_keys=True) + "\n", encoding="utf-8")

    def test_exact_readback_and_final_identity_pass(self) -> None:
        report = verify(self.plan_path, self.installation_path,
                        self.run_order_path, self.restoration_path)
        self.assertEqual(report["result"], "PASS")

    def test_final_safe_off_identity_mismatch_fails(self) -> None:
        self.restoration["final_safe_off_status"]["A"]["usb_identity_sha256"] = "F" * 64
        self._write_restoration()
        report = verify(self.plan_path, self.installation_path,
                        self.run_order_path, self.restoration_path)
        self.assertEqual(report["result"], "FAIL")
        self.assertTrue(any("Board A lacks a verified final" in issue
                            for issue in report["issues"]))

    def test_recovery_without_full_run_order_cannot_pass_verification(self) -> None:
        self.restoration["result"] = "RESTORED-UNVERIFIED"
        self._write_restoration()
        report = verify(self.plan_path, self.installation_path,
                        self.run_order_path, self.restoration_path)
        self.assertEqual(report["result"], "FAIL")


if __name__ == "__main__":
    unittest.main()

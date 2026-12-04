from __future__ import annotations

import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.firmware_receipts import TARGETS, _source_provenance, _version_and_settings


class FirmwareReceiptConfigTests(unittest.TestCase):
    def test_rx80_and_rx160_are_distinct_pinned_specimens(self) -> None:
        self.assertIn(("rx", "rx", "rx-iqest"), TARGETS)
        self.assertIn(("rx", "rx160", "rx-iqest"), TARGETS)
        self.assertIn(("rawburst", "rawburst", "rx-rawburst"), TARGETS)
        self.assertIn(("rawburst", "rawburst160", "rx-rawburst-160"), TARGETS)
        self.assertIn(("rawburst", "rawburst460800", "rx-rawburst-460800"), TARGETS)
        self.assertIn(("rawburst", "rawburst015115200", "rx-rawburst-160-115200"), TARGETS)

        version80, settings80 = _version_and_settings("rx", "rx")
        version160, settings160 = _version_and_settings("rx", "rx160")

        self.assertEqual(version80, "0.1.16")
        self.assertEqual(version160, "0.1.17")
        self.assertEqual(settings80["cpu_hz"], "80000000L")
        self.assertEqual(settings160["cpu_hz"], "160000000L")
        for key in ("platform", "framework", "board_profile", "flash_hz", "flash_mode"):
            with self.subTest(setting=key):
                self.assertEqual(settings80[key], settings160[key])

    def test_rawburst_is_pinned_to_the_80mhz_esp8266_profile(self) -> None:
        version, settings = _version_and_settings("rawburst", "rawburst")
        self.assertEqual(version, "0.1.3")
        self.assertEqual(settings["cpu_hz"], "80000000L")
        self.assertEqual(settings["board_profile"], "esp12e")
        self.assertEqual(settings["platform"], "espressif8266@4.2.1")

        version160, settings160 = _version_and_settings("rawburst", "rawburst160")
        self.assertEqual(version160, "0.1.4")
        self.assertEqual(settings160["cpu_hz"], "160000000L")
        self.assertEqual(settings160["board_profile"], settings["board_profile"])
        self.assertEqual(settings160["platform"], settings["platform"])

    def test_rawburst_015_uart_profiles_match_except_for_runtime_baud(self) -> None:
        version_low, settings_low = _version_and_settings("rawburst", "rawburst015115200")
        version_high, settings_high = _version_and_settings("rawburst", "rawburst460800")
        self.assertEqual(version_low, "0.1.5")
        self.assertEqual(version_high, version_low)
        self.assertEqual(settings_low["cpu_hz"], "160000000L")
        self.assertEqual(settings_high["cpu_hz"], settings_low["cpu_hz"])
        self.assertEqual(settings_low["runtime_serial_baud"], "115200")
        self.assertEqual(settings_high["runtime_serial_baud"], "460800")
        self.assertEqual(settings_low["runtime_serial_format"], "8N1")
        self.assertEqual(settings_high["runtime_serial_format"], "8N1")
        for key in ("platform", "framework", "board_profile", "cpu_hz", "flash_hz", "flash_mode"):
            with self.subTest(setting=key):
                self.assertEqual(settings_low[key], settings_high[key])

    def test_source_provenance_binds_clean_revision_and_tracked_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            specimen = root / "specimens" / "rx"
            (specimen / "src").mkdir(parents=True)
            (specimen / "src" / "main.cpp").write_text("int main() {}\n", encoding="utf-8")
            (specimen / "platformio.ini").write_text("[env:rx]\n", encoding="utf-8")
            (root / "requirements-build.txt").write_text("platformio==6.2.0\n", encoding="utf-8")
            (root / "requirements.txt").write_text("pyserial==3.5\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run([
                "git", "-c", "user.name=Receipt Test", "-c", "user.email=receipt@example.invalid",
                "commit", "-qm", "fixture",
            ], cwd=root, check=True)

            receipt = _source_provenance(root, "rx", "rx")
            self.assertRegex(receipt["source_commit"], r"^[0-9a-f]{40}$")
            self.assertRegex(receipt["source_tree"], r"^[0-9a-f]{40}$")
            self.assertIs(receipt["working_tree_clean"], True)
            self.assertEqual(receipt["build_command"], ["pio", "run", "-e", "rx"])
            self.assertIn("specimens/rx/src/main.cpp", receipt["source_input_sha256"])
            self.assertIn("specimens/rx/platformio.ini", receipt["source_input_sha256"])
            self.assertIn("requirements-build.txt", receipt["source_input_sha256"])
            self.assertIn("requirements.txt", receipt["source_input_sha256"])
            source_blob = subprocess.check_output(
                ["git", "show", "HEAD:specimens/rx/src/main.cpp"], cwd=root
            )
            self.assertEqual(
                receipt["source_input_sha256"]["specimens/rx/src/main.cpp"],
                hashlib.sha256(source_blob).hexdigest(),
            )

            (specimen / "src" / "main.cpp").write_text("int main() { return 1; }\n", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "clean Git worktree"):
                _source_provenance(root, "rx", "rx")


if __name__ == "__main__":
    unittest.main()

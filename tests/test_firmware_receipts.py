from __future__ import annotations

import unittest
from pathlib import Path

from tools.firmware_receipts import TARGETS, _version_and_settings


class FirmwareReceiptConfigTests(unittest.TestCase):
    def test_ci_builds_each_tx_timing_receipt_target(self) -> None:
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github" / "workflows" / "qualification.yml").read_text(
            encoding="utf-8")
        for specimen, environment, _ in TARGETS:
            if specimen.startswith("tx-burst-timing"):
                command = (f"pio run -d specimens/{specimen} -e {environment}"
                           if specimen == "tx-burst-timing" else
                           f"python -m platformio run -d specimens/{specimen} -e {environment}")
                with self.subTest(target=specimen, environment=environment):
                    self.assertIn(command, workflow)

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


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import unittest

from tools.firmware_receipts import TARGETS, _version_and_settings


class FirmwareReceiptConfigTests(unittest.TestCase):
    def test_rx80_and_rx160_are_distinct_pinned_specimens(self) -> None:
        self.assertIn(("rx", "rx", "rx-iqest"), TARGETS)
        self.assertIn(("rx", "rx160", "rx-iqest"), TARGETS)
        self.assertIn(("rawburst", "rawburst", "rx-rawburst"), TARGETS)
        self.assertIn(("rawburst", "rawburst160", "rx-rawburst-160"), TARGETS)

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


if __name__ == "__main__":
    unittest.main()

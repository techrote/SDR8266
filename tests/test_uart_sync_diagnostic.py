from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "uart-sync-diagnostic-0.1.0"


class UartSyncDiagnosticFirmwareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = (SPECIMEN / "src" / "main.cpp").read_text(encoding="utf-8")
        cls.config = (SPECIMEN / "platformio.ini").read_text(encoding="utf-8")

    def test_target_has_no_radio_or_transmit_api_surface(self) -> None:
        self.assertNotRegex(self.source, r"(?i)#\s*include\s*[<\"](?:ESP8266WiFi|user_interface)")
        for forbidden in ("WiFi.", "wifi_", "wifi_set_", "phy_", "TX START", "TX ARM"):
            with self.subTest(token=forbidden):
                self.assertNotIn(forbidden, self.source)
        self.assertIn("Serial.begin(kBootBaud)", self.source)

    def test_only_registered_reply_lengths_are_accepted(self) -> None:
        self.assertIn("constexpr size_t kSyncReplyLengths[] = {9u, 41u, 73u};", self.source)
        self.assertIn('strncmp(line, "LEN ", 4u)', self.source)
        self.assertIn("if (!parseDecimal(line + 4u, requested) ||", self.source)

    def test_sync_prefix_matches_the_existing_nine_byte_clock_layout(self) -> None:
        self.assertIn("reply[0] = static_cast<uint8_t>('R');", self.source)
        self.assertIn("memcpy(reply + 1u, &commandReceivedUs, sizeof(commandReceivedUs));", self.source)
        self.assertIn("memcpy(reply + 5u, &responseStartedUs, sizeof(responseStartedUs));", self.source)
        self.assertIn("Serial.write(reply, syncReplyBytes);", self.source)
        self.assertIn("Serial.flush();", self.source)

    def test_response_start_timestamp_follows_padding_and_precedes_write(self) -> None:
        body = re.search(r"void sendSyncReply\(uint32_t commandReceivedUs\) \{(.*?)\n\}",
                         self.source, re.DOTALL)
        self.assertIsNotNone(body)
        section = body.group(1)
        padding = section.index("for (size_t index = kMinimumReplyBytes")
        timestamp = section.index("const uint32_t responseStartedUs = micros();")
        write = section.index("Serial.write(reply, syncReplyBytes);")
        self.assertLess(padding, timestamp)
        self.assertLess(timestamp, write)
        self.assertRegex(
            section,
            r"memcpy\(reply \+ 5u, &responseStartedUs, sizeof\(responseStartedUs\)\);\s*"
            r"Serial\.write\(reply, syncReplyBytes\);",
        )

    def test_platformio_has_pinned_compile_time_baud_profiles(self) -> None:
        self.assertIn("platform = espressif8266@4.2.1", self.config)
        self.assertIn("framework-arduinoespressif8266 @ 3.30102.0", self.config)
        self.assertIn("board = esp12e", self.config)
        self.assertIn("SDR_SYNC_DIAG_BOOT_BAUD=115200", self.config)
        self.assertIn("SDR_SYNC_DIAG_BOOT_BAUD=460800", self.config)
        self.assertIn("monitor_speed = 115200", self.config)
        self.assertIn("monitor_speed = 460800", self.config)
        self.assertNotIn("Serial.end()", self.source)
        self.assertNotIn("BAUD-SWITCH", self.source)

    def test_build_script_and_ci_include_both_baud_profiles(self) -> None:
        script = (ROOT / "tools" / "build_uart_sync_diagnostic.py").read_text(
            encoding="utf-8")
        workflow = (ROOT / ".github" / "workflows" / "qualification.yml").read_text(
            encoding="utf-8")
        self.assertIn('("uart_sync_diag_0_1_0_115200", 115200)', script)
        self.assertIn('("uart_sync_diag_0_1_0_460800", 460800)', script)
        self.assertIn('ROOT / "dist" / SPECIMEN_ID', script)
        self.assertIn('ROOT / "evidence" / "build"', script)
        self.assertIn("python tools/build_uart_sync_diagnostic.py", workflow)


if __name__ == "__main__":
    unittest.main()

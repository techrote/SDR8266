from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from tools.run_com12_rawburst_content_scan import (
    EXPECTED_RECEIVER_BAUD,
    EXPECTED_RECEIVER_CPU_MHZ,
    EXPECTED_RECEIVER_VERSION,
    run_content_scan,
)
from tools.run_rawburst_rxlo_scan import RECEIVER_OFFSET_UNITS, SOURCE_OFFSET_SEQUENCE


def valid_receiver_info(**updates: Any) -> dict[str, Any]:
    info = {
        "firmware": "sdr8266-rawburst",
        "version": EXPECTED_RECEIVER_VERSION,
        "chip": "ESP8266EX",
        "flash_bytes": 4_194_304,
        "cpu_mhz": EXPECTED_RECEIVER_CPU_MHZ,
        "serial_baud": EXPECTED_RECEIVER_BAUD,
        "serial_format": "8N1",
        "radio": "off",
        "map_safe": True,
        "encoding": "CAP20-LSB20-S10",
        "rx_pll_offset_units": 0,
        "rx_pll_offset_readback_available": False,
    }
    info.update(updates)
    return info


class Com12RawburstContentScanTests(unittest.TestCase):
    def test_preflight_and_default_scan_use_the_com12_uart_profile(self) -> None:
        identify_calls: list[tuple[str, int]] = []
        captures: list[tuple[str, dict[str, Any]]] = []

        def identify(port: str, *, baud: int) -> dict[str, Any]:
            identify_calls.append((port, baud))
            return valid_receiver_info()

        def capture(port: str, output_path: Path, **kwargs: Any) -> dict[str, Any]:
            captures.append((port, kwargs.copy()))
            output_path.write_bytes(b"test CAP20")
            output_path.with_suffix(output_path.suffix + ".capture.json").write_text(
                json.dumps({"result": "PASS"}), encoding="utf-8"
            )
            return {"result": "PASS", "payload_sha256": f"sha-{len(captures)}"}

        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "scan"
            receipt = run_content_scan(
                "COM12", "COM24", output,
                identify_fn=identify,
                capture_fn=capture,
            )
            persisted = json.loads((output / "scan-run.json").read_text(encoding="utf-8"))

        self.assertEqual(identify_calls, [("COM12", EXPECTED_RECEIVER_BAUD)])
        self.assertEqual(receipt["result"], "CAPTURES_COMPLETE_PENDING_ANALYSIS")
        self.assertEqual(receipt["receiver_specimen"], "Board C / auxiliary ESP8266")
        self.assertEqual(receipt["receiver_serial"], {"baud": 460800, "format": "8N1"})
        self.assertEqual(receipt["receiver_pll_offset_units_requested"], RECEIVER_OFFSET_UNITS)
        self.assertEqual(receipt["source_pll_offset_units_sequence"], list(SOURCE_OFFSET_SEQUENCE))
        self.assertEqual(len(captures), len(SOURCE_OFFSET_SEQUENCE))
        self.assertTrue(all(port == "COM12" for port, _kwargs in captures))
        self.assertTrue(all(kwargs["baud"] == EXPECTED_RECEIVER_BAUD
                            for _port, kwargs in captures))
        self.assertTrue(all(kwargs["source_port"] == "COM24"
                            for _port, kwargs in captures))
        self.assertTrue(all(kwargs["receiver_pll_offset_units"] == 12
                            for _port, kwargs in captures))
        self.assertEqual(persisted["receiver_firmware_preflight"]["version"], "0.1.5")
        self.assertEqual(persisted["source_specimen"], "Board B / fixed bounded TX peer")
        self.assertIn("not physically measured", persisted["sample_rate_scope"])

    def test_wrong_receiver_identity_fails_before_output_or_source_activity(self) -> None:
        captures = 0

        def identify(_port: str, *, baud: int) -> dict[str, Any]:
            self.assertEqual(baud, EXPECTED_RECEIVER_BAUD)
            return valid_receiver_info(version="0.1.4", serial_baud=115200)

        def capture(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
            nonlocal captures
            captures += 1
            raise AssertionError("capture must not start after profile mismatch")

        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "scan"
            with self.assertRaisesRegex(RuntimeError, "profile"):
                run_content_scan("COM12", "COM24", output,
                                 identify_fn=identify, capture_fn=capture)
            self.assertFalse(output.exists())
        self.assertEqual(captures, 0)

    def test_only_pinned_baud_and_distinct_explicit_ports_are_accepted(self) -> None:
        identify_calls = 0

        def identify(_port: str, *, baud: int) -> dict[str, Any]:
            nonlocal identify_calls
            identify_calls += 1
            return valid_receiver_info()

        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "pinned"):
                run_content_scan("COM12", "COM24", Path(temp) / "baud",
                                 receiver_baud=115200, identify_fn=identify)
            with self.assertRaisesRegex(ValueError, "different boards"):
                run_content_scan("COM12", "com12", Path(temp) / "same",
                                 identify_fn=identify)
            self.assertEqual(identify_calls, 0)
            self.assertFalse((Path(temp) / "baud").exists())
            self.assertFalse((Path(temp) / "same").exists())


if __name__ == "__main__":
    unittest.main()

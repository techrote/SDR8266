from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from build_rawburst_longcode_bank import (
    validate_metadata_only_bss_delta,
    validate_target_settings,
)


class LongCodeBankBuildSettingsTests(unittest.TestCase):
    def test_exact_012_receive_only_profile_and_coverage(self) -> None:
        settings = validate_target_settings()
        self.assertEqual(settings["reported_version"], "BANK32-0.1.2")
        self.assertEqual(settings["bank_rows"], 32)
        self.assertEqual(settings["samples_per_row"], 64)
        self.assertEqual(settings["row_period_us"], 100_000)
        self.assertEqual(settings["row_schedule_span_us"], 3_100_000)
        self.assertEqual(settings["fixed_pilot_duration_ms"], 3_100)
        self.assertEqual(settings["metadata_bytes"], 640)
        self.assertTrue(settings["raw32_bank_time_sync"])
        self.assertTrue(settings["raw32_bank_longcode_profile"])
        self.assertEqual(settings["transmit_path"], "NOT-PRESENT")
        self.assertEqual(settings["startup_radio_state"], "OFF; source inspection only")

    def test_rejects_a_profile_missing_the_longcode_build_flag(self) -> None:
        original = Path(__file__).resolve().parents[1] / \
            "specimens/rawburst019longcodebankruntime/platformio.ini"
        text = original.read_text(encoding="utf-8")
        modified = text.replace("    -D SDR_RAWBURST_ENABLE_RAW32_LONGCODE=1\n", "", 1)
        self.assertNotEqual(text, modified)
        with tempfile.TemporaryDirectory() as temporary:
            config_path = Path(temporary) / "platformio.ini"
            config_path.write_text(modified, encoding="utf-8")
            with patch("build_rawburst_longcode_bank.PLATFORMIO_FILE", config_path):
                with self.assertRaisesRegex(ValueError, "build flags/source markers"):
                    validate_target_settings()

    def test_symbol_level_bss_gate_accepts_only_the_metadata_array(self) -> None:
        baseline = """
00001000 00002000 B sdr8266_raw_saved_words
00003000 00000008 b local_state
"""
        target = """
00002000 00002000 B sdr8266_raw_saved_words
00004000 00000280 B sdr8266_zz_bank_candidate_metadata
00005000 00000008 b local_state
"""
        result = validate_metadata_only_bss_delta(
            baseline, target, metadata_bytes=640)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["added_symbols"], [{
            "type": "B",
            "name": "sdr8266_zz_bank_candidate_metadata",
            "bytes": 640,
            "count": 1,
        }])
        self.assertEqual(result["removed_symbols"], [])

    def test_symbol_level_bss_gate_rejects_any_unplanned_change(self) -> None:
        baseline = "00001000 00002000 B sdr8266_raw_saved_words\n"
        target = (
            "00002000 00002000 B sdr8266_raw_saved_words\n"
            "00004000 00000280 B sdr8266_zz_bank_candidate_metadata\n"
            "00005000 00000004 b unexpected_state\n"
        )
        result = validate_metadata_only_bss_delta(
            baseline, target, metadata_bytes=640)
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["added_symbols"][-1]["name"], "unexpected_state")


if __name__ == "__main__":
    unittest.main()

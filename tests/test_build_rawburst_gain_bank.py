from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from build_rawburst_gain_bank import (
    GAIN_STATE_BYTES,
    METADATA_BYTES,
    validate_gain_state_bss_delta,
    validate_target_settings,
)


class GainBankBuildSettingsTests(unittest.TestCase):
    def test_exact_gain_candidate_profile_and_research_scope(self) -> None:
        settings = validate_target_settings()
        self.assertEqual(settings["reported_version"], "BANK32-GAIN-0.1.0")
        self.assertEqual(settings["bank_rows"], 32)
        self.assertEqual(settings["samples_per_row"], 64)
        self.assertEqual(settings["row_period_us"], 100_000)
        self.assertEqual(settings["row_schedule_span_us"], 3_100_000)
        self.assertEqual(settings["receiver_lease_ms"], 8_000)
        self.assertEqual(settings["gain_indices"], [0, 1, 2])
        self.assertEqual(settings["gain_profiles_pbus_bank3_address_1_2"], {
            "0": [0, 6], "1": [0, 14], "2": [0, 22],
        })
        self.assertEqual(settings["gain_state_bss_bytes"], GAIN_STATE_BYTES)
        self.assertEqual(settings["transmit_path"], "NOT-PRESENT")
        self.assertEqual(settings["startup_radio_state"], "OFF; source inspection only")
        self.assertEqual(settings["source_off_physical_qualification"], "NOT-RUN")

    def test_rejects_missing_gain_candidate_flag(self) -> None:
        config = (ROOT / "specimens/rawburst019longcodebankruntime/platformio.ini").read_text(
            encoding="utf-8")
        altered = config.replace("    -D SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS=1\n", "", 1)
        self.assertNotEqual(config, altered)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "platformio.ini"
            path.write_text(altered, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "exact profile"):
                validate_target_settings(config_path=path)

    def test_rejects_private_gain_abi_or_missing_safe_readback_contract(self) -> None:
        source = (ROOT / "specimens/rawburst019longcodebankruntime/src/main.cpp").read_text(
            encoding="utf-8")
        self.assertNotIn("pbus_set_rxbbgain", source)
        self.assertIn("gain_profile_readback_verified", source)
        self.assertIn("layoutReadback == kExpectedLayout", source)
        self.assertIn("uint8_t gainIndex = sdr8266_gain_profile_readback.selectedIndex;", source)
        self.assertIn("zero is the boot default", source)
        self.assertIn("radio_off=%u", source)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "main.cpp"
            path.write_text(source.replace("layoutReadback == kExpectedLayout", "false", 1),
                            encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "exact profile"):
                validate_target_settings(source_path=path)


class GainBankBssDeltaTests(unittest.TestCase):
    BASELINE = f"""
00001000 00002000 B sdr8266_raw_saved_words
00002000 {METADATA_BYTES:08x} B sdr8266_zz_bank_candidate_metadata
00003000 00000008 b local_state
"""

    def test_accepts_only_metadata_and_gain_readback_state(self) -> None:
        target = self.BASELINE + f"00004000 {GAIN_STATE_BYTES:08x} B sdr8266_gain_profile_readback\n"
        result = validate_gain_state_bss_delta(self.BASELINE, target)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["added_symbols"], [{
            "type": "B", "name": "sdr8266_gain_profile_readback",
            "bytes": GAIN_STATE_BYTES, "count": 1,
        }])
        self.assertEqual(result["removed_symbols"], [])

    def test_rejects_missing_gain_state_or_unplanned_bss(self) -> None:
        target = (self.BASELINE +
                  f"00004000 {GAIN_STATE_BYTES:08x} B sdr8266_gain_profile_readback\n"
                  "00006000 00000004 b unexpected_state\n")
        result = validate_gain_state_bss_delta(self.BASELINE, target)
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["added_symbols"][-1]["name"], "unexpected_state")

        missing = validate_gain_state_bss_delta(
            self.BASELINE,
            self.BASELINE)
        self.assertEqual(missing["result"], "FAIL")


if __name__ == "__main__":
    unittest.main()

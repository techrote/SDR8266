from __future__ import annotations

import unittest

from tools.build_rawburst_bank_runtime import validate_target_settings
from tools.qualify_rawburst_bank_runtime import validate_runtime_layout


class RawburstBankRuntimeMapTests(unittest.TestCase):
    def setUp(self) -> None:
        self.symbols = {
            "_data_start": 0x3FFE8000,
            "sdr8266_raw_capture_storage": 0x3FFE8000,
            "_bss_start": 0x3FFEB708,
            "sdr8266_zz_bank_candidate_metadata": 0x3FFF12D0,
            "sdr8266_raw_saved_words": 0x3FFF14D0,
            "_bss_end": 0x3FFF3E18,
            "_heap_start": 0x3FFF3E18,
        }
        self.symbol_sizes = {
            "sdr8266_raw_capture_storage": 0x2040,
            "sdr8266_zz_bank_candidate_metadata": 512,
            "sdr8266_raw_saved_words": 8192,
        }
        self.sections = {
            ".data": {"bytes": 9736, "address": 0x3FFE8000},
            ".rodata": {"bytes": 4292, "address": 0x3FFEA640},
            ".bss": {"bytes": 34576, "address": 0x3FFEB708},
            ".noinit": {"bytes": 56, "address": 0x3FFEA608},
        }
        self.baseline_sections = {
            ".data": {"bytes": 9736, "address": 0x3FFE8000},
            ".rodata": {"bytes": 3032, "address": 0x3FFEA640},
            ".bss": {"bytes": 34064, "address": 0x3FFEB218},
            ".noinit": {"bytes": 56, "address": 0x3FFEA608},
        }

    def test_runtime_map_passes_with_metadata_only_bss_growth(self) -> None:
        result = validate_runtime_layout(
            self.symbols, self.symbol_sizes, self.sections, self.baseline_sections,
        )
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["bss_growth_bytes"], 512)
        self.assertEqual(result["read_only_data_growth_bytes"], 1260)

    def test_rejects_unexplained_bss_growth(self) -> None:
        sections = {name: dict(value) for name, value in self.sections.items()}
        sections[".bss"]["bytes"] += 4
        result = validate_runtime_layout(
            self.symbols, self.symbol_sizes, sections, self.baseline_sections,
        )
        self.assertEqual(result["result"], "FAIL")
        self.assertIn("bss_growth_is_metadata_only", result["issues"])

    def test_rejects_saved_metadata_overlap(self) -> None:
        symbols = dict(self.symbols)
        symbols["sdr8266_raw_saved_words"] = symbols[
            "sdr8266_zz_bank_candidate_metadata"
        ] + 256
        result = validate_runtime_layout(
            symbols, self.symbol_sizes, self.sections, self.baseline_sections,
        )
        self.assertEqual(result["result"], "FAIL")
        self.assertIn("saved_metadata_disjoint", result["issues"])

    def test_rejects_changed_capture_guard(self) -> None:
        sizes = dict(self.symbol_sizes)
        sizes["sdr8266_raw_capture_storage"] -= 4
        result = validate_runtime_layout(
            self.symbols, sizes, self.sections, self.baseline_sections,
        )
        self.assertEqual(result["result"], "FAIL")
        self.assertIn("capture_and_guard_exact", result["issues"])

    def test_time_sync_map_accepts_exact_640_byte_transaction_metadata(self) -> None:
        symbols = dict(self.symbols)
        symbols["sdr8266_raw_saved_words"] += 128
        symbols["_bss_end"] += 128
        symbols["_heap_start"] += 128
        sizes = dict(self.symbol_sizes)
        sizes["sdr8266_zz_bank_candidate_metadata"] = 640
        sections = {name: dict(value) for name, value in self.sections.items()}
        sections[".bss"]["bytes"] += 128
        result = validate_runtime_layout(
            symbols, sizes, sections, self.baseline_sections, metadata_bytes=640,
        )
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["bss_growth_bytes"], 640)
        self.assertEqual(result["metadata_bytes"], 640)

    def test_time_sync_target_has_distinct_version_and_three_ms_row_period(self) -> None:
        settings = validate_target_settings(time_sync=True)
        self.assertEqual(settings["environment"],
                         "rawburst019bankruntime080raw32_bank32_sync")
        self.assertEqual(settings["reported_version"], "BANK32-0.1.1")
        self.assertEqual(settings["row_period_us"], 3000)
        self.assertEqual(settings["metadata_bytes"], 640)
        self.assertTrue(settings["raw32_bank_time_sync"])
        self.assertIn("-D SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC=1",
                      settings["build_flags"])


if __name__ == "__main__":
    unittest.main()

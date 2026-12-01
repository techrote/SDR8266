from __future__ import annotations

import unittest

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


if __name__ == "__main__":
    unittest.main()

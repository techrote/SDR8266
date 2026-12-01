from __future__ import annotations

import unittest

from tools.build_rawburst019_bank_layout_candidate import (
    validate_pinned_sources,
    validate_target_settings,
)
from tools.qualify_rawburst_bank_layout import (
    BANK_PAYLOAD_WORDS,
    CAPTURE_BYTES,
    GUARD_BYTES,
    candidate_geometry,
    validate_candidate_symbols,
)


class RawBurstBankGeometryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.symbols = {
            "_data_start": 0x3FFE8000,
            "sdr8266_raw_capture_storage": 0x3FFE8000,
            "_bss_start": 0x3FFEA200,
            "sdr8266_raw_saved_words": 0x3FFF0DC0,
            "sdr8266_zz_bank_candidate_metadata": 0x3FFF3708,
            "_bss_end": 0x3FFF38F8,
            "_heap_start": 0x3FFF38F8,
        }
        self.sizes = {
            "sdr8266_raw_capture_storage": 0x2040,
            "sdr8266_raw_saved_words": CAPTURE_BYTES,
            "sdr8266_zz_bank_candidate_metadata": 496,
        }
        self.baseline_map = {
            "result": "PASS",
            "symbols": {"_bss_end": "0x3FFF3708"},
        }

    def test_geometry_fits_exact_saved_buffer_without_changing_guard(self) -> None:
        self.assertEqual(BANK_PAYLOAD_WORDS, 31 * 64)
        self.assertEqual(64 + BANK_PAYLOAD_WORDS, 2048)
        scratch = candidate_geometry("31x64-scratch64")
        direct = candidate_geometry("32x64-direct")
        self.assertEqual(scratch["used_words"], 2048)
        self.assertEqual(scratch["metadata_bytes_total"], 496)
        self.assertEqual(direct["scratch_samples"], 0)
        self.assertEqual(direct["payload_words"], 2048)
        self.assertEqual(direct["metadata_bytes_total"], 512)
        self.assertEqual(CAPTURE_BYTES, 8192)
        self.assertEqual(GUARD_BYTES, 64)

    def test_accepts_exact_linked_candidate_and_bss_growth(self) -> None:
        report = validate_candidate_symbols(self.symbols, self.sizes,
                                            self.baseline_map)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["bss_growth_bytes"], 496)
        self.assertTrue(report["checks"][
            "saved_buffer_exact_fit_for_selected_geometry"])
        self.assertTrue(report["checks"]["capture_base_and_guard_unchanged"])

    def test_accepts_32_direct_destination_rows_and_512_byte_metadata(self) -> None:
        symbols = dict(self.symbols)
        symbols["sdr8266_zz_bank_candidate_metadata"] = 0x3FFF3708
        symbols["_bss_end"] = 0x3FFF3908
        symbols["_heap_start"] = 0x3FFF3908
        sizes = dict(self.sizes)
        sizes["sdr8266_zz_bank_candidate_metadata"] = 512
        report = validate_candidate_symbols(
            symbols, sizes, self.baseline_map, layout="32x64-direct",
        )
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["bss_growth_bytes"], 512)
        self.assertEqual(report["geometry"]["used_words"], 2048)

    def test_rejects_wrong_metadata_symbol_size(self) -> None:
        sizes = dict(self.sizes)
        sizes["sdr8266_zz_bank_candidate_metadata"] -= 4
        report = validate_candidate_symbols(self.symbols, sizes,
                                            self.baseline_map)
        self.assertEqual(report["result"], "FAIL")
        self.assertIn("metadata is not exactly 31 records of 16 bytes",
                      report["issues"])

    def test_rejects_metadata_overlap_with_saved_words(self) -> None:
        symbols = dict(self.symbols)
        symbols["sdr8266_zz_bank_candidate_metadata"] = (
            symbols["sdr8266_raw_saved_words"] + 4000
        )
        report = validate_candidate_symbols(symbols, self.sizes,
                                            self.baseline_map)
        self.assertEqual(report["result"], "FAIL")
        self.assertIn("metadata array overlaps the saved-word buffer",
                      report["issues"])

    def test_rejects_unexpected_bss_growth(self) -> None:
        symbols = dict(self.symbols)
        symbols["_bss_end"] += 4
        symbols["_heap_start"] += 4
        report = validate_candidate_symbols(symbols, self.sizes,
                                            self.baseline_map)
        self.assertEqual(report["result"], "FAIL")
        self.assertTrue(any("expected 496" in item for item in report["issues"]))

    def test_requires_separate_compile_only_target_settings(self) -> None:
        settings = validate_target_settings()
        self.assertEqual(settings["environment"],
                         "rawburst019banklayout080raw32_31x64")
        self.assertEqual(settings["reported_version"],
                         "B31x4")
        self.assertEqual(settings["bank_runtime"], "NOT-IMPLEMENTED")
        self.assertEqual(settings["source_tx_path"], "UNCHANGED")
        settings32 = validate_target_settings(
            "rawburst019banklayout080raw32_32x64", "32x64-direct",
        )
        self.assertEqual(settings32["reported_version"], "B32x4")

    def test_frozen_rawburst019_source_and_config_remain_byte_exact(self) -> None:
        pinned = validate_pinned_sources()
        self.assertEqual(
            pinned["specimens/rawburst019/src/main.cpp"],
            "21322F5E3D8EA9BA1E36B378981650F8010DCF50A585F50D766E0593FFFB8D8D",
        )
        self.assertEqual(
            pinned["specimens/rawburst019/platformio.ini"],
            "19C81B882268B3D255ABCF1CE70EE9BD1B4A1496142629152D61D8823064278F",
        )


if __name__ == "__main__":
    unittest.main()

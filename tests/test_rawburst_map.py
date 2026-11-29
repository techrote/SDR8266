from __future__ import annotations

import unittest

from tools.qualify_rawburst_map import _symbols


class RawBurstMapParserTests(unittest.TestCase):
    def test_parses_sorted_xtensa_nm_output(self) -> None:
        symbols = _symbols("""3ffe8000 A _data_start
3ffe8000 00002040 D sdr8266_raw_capture_storage
3ffead30 A _bss_start
3fff08b8 00002000 B sdr8266_raw_saved_words
3fff3200 A _bss_end
""")
        self.assertEqual(symbols["_data_start"], 0x3FFE8000)
        self.assertEqual(symbols["sdr8266_raw_saved_words"], 0x3FFF08B8)

    def test_ignores_nm_symbols_without_a_hex_address(self) -> None:
        self.assertEqual(_symbols("U undefined_symbol\n"), {})

    def test_requires_symbol_sizes_for_capture_and_saved_copy(self) -> None:
        from tools.qualify_rawburst_map import _symbol_sizes

        sizes = _symbol_sizes("""3ffe8000 00002040 D sdr8266_raw_capture_storage
3fff08b8 00002000 B sdr8266_raw_saved_words
""")
        self.assertEqual(sizes["sdr8266_raw_capture_storage"], 0x2040)
        self.assertEqual(sizes["sdr8266_raw_saved_words"], 0x2000)


if __name__ == "__main__":
    unittest.main()

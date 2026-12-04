from __future__ import annotations

import unittest

from tools.qualify_iqest_raw_register_map import inspect_nm_output


def nm_text(raw_address: int = 0x3FFEA000, raw_size: int = 12288,
            raw_kind: str = "B", bss_end: int = 0x3FFF1000) -> str:
    return "\n".join((
        "3ffe8000 A _data_start",
        "3ffe9000 A _bss_start",
        f"{raw_address:08x} {raw_size:08x} {raw_kind} sdr8266_rx_raw_register_capture",
        f"{bss_end:08x} A _bss_end",
        f"{bss_end:08x} A _heap_start",
    ))


class IqEstimatorRawRegisterMapTests(unittest.TestCase):
    def test_expected_bss_buffer_and_static_headroom_pass(self) -> None:
        result = inspect_nm_output(nm_text(), "abc")
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["raw_register_buffer_bytes"], 12288)
        self.assertGreaterEqual(result["linked_static_headroom_bytes"], 16 * 1024)

    def test_wrong_size_or_data_section_fails(self) -> None:
        result = inspect_nm_output(nm_text(raw_size=12284))
        self.assertEqual(result["result"], "FAIL")
        self.assertIn("raw-register capture buffer size", " ".join(result["issues"]))

    def test_missing_symbols_fail_closed(self) -> None:
        result = inspect_nm_output("3ffe8000 A _data_start\n")
        self.assertEqual(result["result"], "FAIL")
        self.assertTrue(result["issues"])

    def test_small_static_headroom_fails(self) -> None:
        result = inspect_nm_output(nm_text(bss_end=0x3FFFB000))
        self.assertEqual(result["result"], "FAIL")
        self.assertIn("less than 16 KiB", " ".join(result["issues"]))


if __name__ == "__main__":
    unittest.main()

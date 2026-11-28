import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.serialbench import _redacted_info_line


class SerialbenchTests(unittest.TestCase):
    def test_info_exchange_redacts_unique_chip_and_flash_ids(self):
        raw = (b'{"type":"info","chip_id":"private-chip",'
               b'"flash_chip_id":"private-flash","radio":"off"}\r\n')
        cleaned = _redacted_info_line(raw)
        self.assertIn('"chip_id":"<redacted>"', cleaned)
        self.assertIn('"flash_chip_id":"<redacted>"', cleaned)
        self.assertNotIn("private-chip", cleaned)
        self.assertNotIn("private-flash", cleaned)
        self.assertIn('"radio":"off"', cleaned)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "python"), str(ROOT / "tests")]

from sdr8266 import rawburst_longcode_bank
from test_rawburst_bank import FakeBankReceiver


class LongCodeBankReceiver(FakeBankReceiver):
    def __init__(self, *, fault: str | None = None) -> None:
        super().__init__(fault=fault, time_sync=True)
        self.longcode = True
        self.version = "BANK32-0.1.2"
        self.period_us = rawburst_longcode_bank.BANK_PERIOD_US
        self.metadata, self.payload = self._binary()

    def _info(self) -> bytes:
        line = super()._info()
        value = json.loads(line.decode("ascii").split(" ", 1)[1])
        value["raw32_bank_longcode_profile"] = True
        return ("INFO " + json.dumps(value) + "\n").encode("ascii")


class RawburstLongCodeBankTests(unittest.TestCase):
    def test_012_capture_keeps_100ms_cpu_local_schedule_and_exact_metadata(self) -> None:
        serial = LongCodeBankReceiver()
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "bank.raw32"
            receipt = rawburst_longcode_bank.capture_raw32_bank_on_serial(
                serial, output, nonce="A1B2C3D4")
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["bank_profile"]["version"], "BANK32-0.1.2")
            self.assertEqual(receipt["bank_profile"]["period_us"], 100_000)
            self.assertEqual(receipt["bank_profile"]["metadata_bytes"], 640)
            self.assertTrue(receipt["bank_profile"]["time_sync"])
            self.assertTrue(receipt["bank_profile"]["longcode_profile"])
            self.assertEqual(receipt["rows"][0]["expected_start_us"], 1_000)
            self.assertEqual(receipt["rows"][-1]["expected_start_us"], 3_101_000)
            self.assertEqual(receipt["rows"][-1]["capture_end_us"], 3_101_020)
            self.assertEqual(len(output.read_bytes()), 8192)
            self.assertEqual(len(output.with_suffix(".metadata.bin").read_bytes()), 640)
            self.assertEqual(serial.commands[-1], b"INFO?\n")

    def test_rejects_missing_profile_marker_and_other_bank_profiles(self) -> None:
        serial = LongCodeBankReceiver()
        info = json.loads(serial._info().decode("ascii").split(" ", 1)[1])
        info.pop("raw32_bank_longcode_profile")
        with self.assertRaisesRegex(RuntimeError, "long-code profile"):
            rawburst_longcode_bank._validate_info(info, baud=115200)
        info["raw32_bank_longcode_profile"] = True
        info["version"] = "BANK32-0.1.1"
        with self.assertRaisesRegex(RuntimeError, "supported RAW32 bank"):
            rawburst_longcode_bank._validate_info(info, baud=115200)


if __name__ == "__main__":
    unittest.main()

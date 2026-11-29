from __future__ import annotations

import json
import struct
import tempfile
import unittest
from pathlib import Path

import numpy as np

from sdr8266.formats import read_cf32
from tools.decode_rawburst import convert


def _pack_cap20(words: list[int]) -> bytes:
    packed = sum((word & 0xFFFFF) << (index * 20) for index, word in enumerate(words))
    return packed.to_bytes((20 * len(words) + 7) // 8, "little")


class RawBurstConversionTests(unittest.TestCase):
    def test_both_encodings_convert_to_identical_cf32_with_explicit_limits(self) -> None:
        words = [
            ((b & 0x3FF) << 10) | (a & 0x3FF)
            for a, b in ((256, 0), (0, -256), (-256, 0), (0, 256), (0, 0))
        ]
        payloads = {
            "raw32": b"".join(struct.pack("<I", word) for word in words),
            "cap20": _pack_cap20(words),
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            outputs = []
            for encoding, payload in payloads.items():
                source = root / f"source.{encoding}"
                output = root / f"decoded-{encoding}.cf32"
                receipt_path = root / f"decoded-{encoding}.receipt.json"
                source.write_bytes(payload)
                receipt = convert(source, output, encoding, len(words), 1024_000,
                                  receipt_path)
                iq, metadata = read_cf32(output)
                outputs.append(iq)
                self.assertEqual(receipt["result"], "PASS")
                self.assertEqual(receipt["sample_rate_is_physical_measurement"], False)
                self.assertIsNone(metadata["gap_count"])
                self.assertIsNone(metadata["dropped_samples"])
                self.assertEqual(metadata["complex_convention"], "A - jB")
                self.assertEqual(json.loads(receipt_path.read_text())["sample_count"], len(words))
            np.testing.assert_array_equal(outputs[0], outputs[1])
            np.testing.assert_array_equal(outputs[0],
                np.array([0.5 + 0j, 0 + 0.5j, -0.5 + 0j, 0 - 0.5j, 0 + 0j]))


if __name__ == "__main__":
    unittest.main()

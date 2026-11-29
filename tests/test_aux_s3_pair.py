import binascii
import json
import math
import struct
import tempfile
import unittest
from pathlib import Path

from tools import capture_aux_s3_pair as capture


class FakeSerial:
    def __init__(self, value):
        self.value = bytearray(value)

    def readline(self):
        index = self.value.find(b"\n")
        if index < 0:
            return b""
        result = bytes(self.value[:index + 1])
        del self.value[:index + 1]
        return result

    def read(self, count):
        result = bytes(self.value[:count])
        del self.value[:len(result)]
        return result


def snapshot_wire(payload, crc=None):
    record = {"schema": 1, "type": "snapshot", "id": "test", "repetition": 1,
              "sample_count": len(payload) // 4, "raw_bytes": len(payload),
              "raw_format": capture.RAW_FORMAT,
              "crc32": crc or f"{binascii.crc32(payload) & 0xffffffff:08x}"}
    return b"METAL " + json.dumps(record).encode() + b"\n" + payload + b"\n"


class AuxiliaryS3PairTests(unittest.TestCase):
    def test_native_snapshot_parser_checks_exact_binary_boundary_and_crc(self):
        payload = struct.pack("<I", (5 << 10) | 7)
        endpoint = object.__new__(capture.S3)
        endpoint.port = "COM16"
        endpoint.ser = FakeSerial(snapshot_wire(payload))
        record, raw = endpoint.metal_record(timeout=1)
        self.assertEqual(record["id"], "test")
        self.assertEqual(raw, payload)

        endpoint.ser = FakeSerial(snapshot_wire(payload, "00000000"))
        with self.assertRaisesRegex(ValueError, "CRC mismatch"):
            endpoint.metal_record(timeout=1)

    def test_tx_preflight_requires_matching_firmware_and_radio_off_readbacks(self):
        info = {"firmware": "sdr8266-tx-fixed-2412", "version": "0.1.16",
                "chip": "ESP8266EX", "flash_bytes": 4194304, "radio": "off",
                "shutdown_checks_passed": True, "tone_gate_off_readback": True,
                "pbus_teardown_ok": True, "manual_mode_off_readback": True,
                "wifi_off_readback": True}
        capture.require_tx_off(info)
        with self.assertRaisesRegex(RuntimeError, "radio-off state"):
            capture.require_tx_off({**info, "radio": "tx"})

    def test_native_summary_sign_extends_i_and_negative_q_codes(self):
        # (I=1, stored -Q=-2) and (I=-3, stored -Q=4).
        words = struct.pack("<II", (1022 << 10) | 1, (4 << 10) | 1021)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "samples.native32le"
            path.write_bytes(words)
            result = capture.summarize_native(path)
        self.assertEqual(result["sample_count"], 2)
        self.assertEqual(result["mean_i_code"], -1)
        self.assertEqual(result["mean_q_code"], -1)
        self.assertAlmostEqual(result["complex_rms_code"], math.sqrt(15))
        self.assertEqual(result["nonzero_complex_words"], 2)


if __name__ == "__main__":
    unittest.main()

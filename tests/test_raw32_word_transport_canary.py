from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import tempfile
import unittest
import zlib

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_inspector import inspect_raw32_captures  # noqa: E402
from sdr8266.rawburst import decode_raw32  # noqa: E402
from sdr8266.rawburst_replay import (  # noqa: E402
    CAP20_CONVENTION,
    RAW32_ENCODING,
    RAW32_NORMALIZATION,
    read_raw32,
)


RAWBURST019_SOURCE = ROOT / "specimens/rawburst019/src/main.cpp"
RAWBURST019_SOURCE_SHA256 = (
    "21322F5E3D8EA9BA1E36B378981650F8010DCF50A585F50D766E0593FFFB8D8D"
)
HIGH_WORD_VALUES = (0x000, 0x003, 0x5AA, 0xA55, 0xFFF)
LOW_WORD_VALUES = (0x00000, 0x00001, 0x00200, 0x7FFFF, 0xFFFFF)


def _crc32_bitwise(payload: bytes) -> int:
    """Independent small reference for CRC-32/ISO-HDLC over all payload bytes."""
    crc = 0xFFFFFFFF
    for byte in payload:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xEDB88320 if crc & 1 else 0)
    return crc ^ 0xFFFFFFFF


def _function_body(source: str, signature: str) -> str:
    start = source.index(signature)
    opening = source.index("{", start)
    depth = 0
    for index in range(opening, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[opening + 1:index]
    raise AssertionError(f"unclosed C++ function body for {signature}")


def _write_raw32_capture(path: Path, words: list[int]) -> bytes:
    payload = b"".join(struct.pack("<I", word) for word in words)
    path.write_bytes(payload)
    crc = _crc32_bitwise(payload)
    receipt = {
        "result": "PASS",
        "encoding": RAW32_ENCODING,
        "complex_convention": CAP20_CONVENTION,
        "normalization": RAW32_NORMALIZATION,
        "sample_rate_hz_user_supplied": 40_000_000,
        "sample_rate_is_physical_measurement": False,
        "continuity_status": "synthetic canary; no physical clock claim",
        "radio_state_after_capture": "off",
        "sample_count": len(words),
        "received_sample_count": len(words),
        "capture_sequence": 1,
        "payload_bytes": len(payload),
        "payload_crc32_expected": f"{crc:08X}",
        "payload_crc32_actual": f"{crc:08X}",
        "payload_crc32_algorithm": (
            "CRC-32/ISO-HDLC over all four little-endian bytes per sample word"
        ),
        "payload_sha256": hashlib.sha256(payload).hexdigest().upper(),
        "capture_end_checks": {
            "changed": len(words),
            "outside": 0,
            "guard": 0,
            "radio_off": 1,
        },
        "device": {
            "firmware": "sdr8266-rawburst",
            "version": "0.1.7",
            "chip": "ESP8266EX",
            "flash_bytes": 4_194_304,
            "cpu_mhz": 80,
            "capture_map_safe": True,
            "raw32_capable": True,
            "raw32_encoding": RAW32_ENCODING,
        },
        "claim_class": "SYNTHETIC-FORMAT-CANARY",
    }
    Path(f"{path}.capture.json").write_text(
        json.dumps(receipt, sort_keys=True), encoding="utf-8", newline="\n")
    return payload


class Raw32WordTransportCanaryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_pinned_firmware_source_preserves_all_raw32_word_bytes(self) -> None:
        source_bytes = RAWBURST019_SOURCE.read_bytes()
        self.assertEqual(hashlib.sha256(source_bytes).hexdigest().upper(),
                         RAWBURST019_SOURCE_SHA256)
        source = source_bytes.decode("utf-8")

        self.assertRegex(
            source,
            re.compile(
                r"sdr8266_raw_saved_words\[i\]\s*=\s*readReg\(\s*"
                r"kCaptureBase\s*\+\s*i\s*\*\s*sizeof\(uint32_t\)\s*\);"
            ),
        )
        crc_body = _function_body(source, "uint32_t raw32Crc(uint16_t count)")
        send_body = _function_body(source, "bool sendRaw32(uint16_t count)")
        for shift in (8, 16, 24):
            expression = rf"static_cast<uint8_t>\(word\s*>>\s*{shift}\)"
            self.assertRegex(crc_body, re.compile(expression))
            self.assertRegex(send_body, re.compile(expression))
        self.assertRegex(crc_body, re.compile(r"static_cast<uint8_t>\(word\)"))
        self.assertRegex(send_body, re.compile(r"static_cast<uint8_t>\(word\)"))
        self.assertNotRegex(send_body, re.compile(r"word\s*&\s*0x[0-9a-f]+", re.I))

        cap20_body = _function_body(source, "bool sendCap20(uint16_t count)")
        self.assertIn("sdr8266_raw_saved_words[i] & 0xfffffu", cap20_body)

    def test_synthetic_high_word_canaries_survive_crc_replay_and_inspection(self) -> None:
        words = [(upper << 20) | lower
                 for lower in LOW_WORD_VALUES for upper in HIGH_WORD_VALUES]
        path = self.root / "canary.raw32"
        payload = _write_raw32_capture(path, words)

        # The byte oracle is separate from the production zlib CRC path.
        self.assertEqual(zlib.crc32(payload) & 0xFFFFFFFF,
                         _crc32_bitwise(payload))
        self.assertEqual(list(struct.iter_unpack("<I", payload)),
                         [(word,) for word in words])

        iq, metadata = read_raw32(path)
        decoded, decode_metadata = decode_raw32(payload, len(words))
        expected = []
        for lower in LOW_WORD_VALUES:
            a = lower & 0x3FF
            b = (lower >> 10) & 0x3FF
            signed_a = a - 1024 if a & 0x200 else a
            signed_b = b - 1024 if b & 0x200 else b
            expected.extend([complex(signed_a / 512, -signed_b / 512)] * 5)
        np.testing.assert_array_equal(iq, np.asarray(expected, dtype=np.complex64))
        np.testing.assert_array_equal(decoded, iq)
        self.assertEqual(metadata["source_payload_sha256"],
                         hashlib.sha256(payload).hexdigest().upper())

        report = inspect_raw32_captures([path])
        capture = report["captures"][0]
        upper_histogram = capture["transport_words"]["histogram"]
        self.assertEqual(capture["payload_sha256"], metadata["source_payload_sha256"])
        self.assertEqual(capture["transport_words"]["distinct_word_count"], len(words))
        self.assertEqual(decode_metadata["upper_twelve_bits_value_histogram"], [
            {"value_hex": f"0x{upper:03X}", "count": len(LOW_WORD_VALUES)}
            for upper in HIGH_WORD_VALUES
        ])
        self.assertEqual(len(upper_histogram), len(words))


if __name__ == "__main__":
    unittest.main()

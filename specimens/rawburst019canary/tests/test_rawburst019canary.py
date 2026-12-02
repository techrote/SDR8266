from __future__ import annotations

import json
import struct
import sys
import unittest
import zlib
from pathlib import Path


SPECIMEN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SPECIMEN / "tools"))

import rawburst019canary_tool as canary  # noqa: E402


def _function(source: str, signature: str) -> str:
    start = source.index(signature)
    opening = source.index("{", start)
    depth = 0
    for index in range(opening, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[start : index + 1]
    raise AssertionError(f"unterminated function: {signature}")


class FakeSerial:
    def __init__(self, lines: list[bytes], payload: bytes):
        self.lines = list(lines)
        self.payload = bytearray(payload)
        self.writes: list[bytes] = []
        self.timeout = 0.01

    def write(self, data: bytes) -> int:
        self.writes.append(data)
        return len(data)

    def readline(self) -> bytes:
        return self.lines.pop(0) if self.lines else b""

    def read(self, size: int = 1) -> bytes:
        result = bytes(self.payload[:size])
        del self.payload[:size]
        return result


def _valid_session(*, radio_off: int = 1, corrupt_crc: bool = False) -> FakeSerial:
    payload = struct.pack("<5I", *canary.EXPECTED_WORDS)
    crc = zlib.crc32(payload) & 0xFFFFFFFF
    header_crc = crc ^ (1 if corrupt_crc else 0)
    identity = {
        "firmware": "sdr8266-rawburst",
        "version": "0.1.9-canary.1",
        "cpu_mhz": 80,
        "serial_baud": 115200,
        "radio": "off",
        "channel": 0,
        "rx_pll_offset_units": 0,
        "raw32_capable": True,
        "raw32_encoding": "raw32-le-u32",
        "map_safe": True,
    }
    return FakeSerial(
        [
            b"READY sdr8266-rawburst 0.1.9-canary.1 radio_off=1 map_safe=1\n",
            b"INFO " + json.dumps(identity).encode("ascii") + b"\n",
            f"RAW32DATA 5 {header_crc:08x} 0 0\n".encode("ascii"),
            f"CANARYEND count=5 crc32={crc:08x} radio_off={radio_off}\n".encode("ascii"),
        ],
        payload,
    )


class CanaryPatternTests(unittest.TestCase):
    def test_fixed_pattern_keeps_low_twenty_bits_constant(self) -> None:
        self.assertEqual(
            canary.EXPECTED_WORDS,
            (0x00054321, 0x00354321, 0x5AA54321, 0xA5554321, 0xFFF54321),
        )
        self.assertEqual({word & 0xFFFFF for word in canary.EXPECTED_WORDS}, {0x54321})
        self.assertEqual(
            tuple(word >> 20 for word in canary.EXPECTED_WORDS), canary.UPPER12
        )

    def test_tool_sends_only_identity_query_then_explicit_canary(self) -> None:
        session = _valid_session()
        result = canary.run_canary(session)
        self.assertEqual(session.writes, [b"INFO?\n", b"CANARY\n"])
        self.assertEqual(result["result"], "PASS")
        self.assertTrue(result["transport_qualified"])
        self.assertEqual(result["physical_sample_field_semantics"], "not qualified")
        self.assertEqual(result["crc32"], f"{zlib.crc32(struct.pack('<5I', *canary.EXPECTED_WORDS)) & 0xFFFFFFFF:08X}")

    def test_tool_rejects_crc_mismatch(self) -> None:
        with self.assertRaisesRegex(canary.CanaryError, "CRC mismatch"):
            canary.run_canary(_valid_session(corrupt_crc=True))

    def test_tool_requires_radio_off_trailer(self) -> None:
        with self.assertRaisesRegex(canary.CanaryError, "radio-off"):
            canary.run_canary(_valid_session(radio_off=0))


class FirmwareWiringTests(unittest.TestCase):
    def test_canary_reasserts_off_before_synthesis_and_uses_target_serializer(self) -> None:
        firmware = (SPECIMEN / "src" / "main.cpp").read_text(encoding="utf-8")
        canary_function = _function(firmware, "bool handleRaw32Canary()")
        off = canary_function.index("const bool offBefore = radioOff();")
        write = canary_function.index("sdr8266_raw_saved_words[i] =")
        serializer = canary_function.index("sendRaw32(kCanaryCount)")
        self.assertLess(off, write)
        self.assertLess(write, serializer)
        self.assertIn("CANARYEND count=%u crc32=%08lx radio_off=%u", canary_function)
        for forbidden in ("initializeReceiver(", "capture(", "sendCap20("):
            self.assertNotIn(forbidden, canary_function)

    def test_compiled_serializer_is_byte_for_byte_source_copy(self) -> None:
        specimen_source = (SPECIMEN / "src" / "main.cpp").read_text(encoding="utf-8")
        historical_source = (
            SPECIMEN.parent / "rawburst019" / "src" / "main.cpp"
        ).read_text(encoding="utf-8")
        self.assertEqual(
            _function(specimen_source, "bool sendRaw32(uint16_t count)"),
            _function(historical_source, "bool sendRaw32(uint16_t count)"),
        )


if __name__ == "__main__":
    unittest.main()

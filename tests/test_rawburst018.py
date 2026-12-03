from __future__ import annotations

import json
import struct
import sys
import tempfile
import unittest
import zlib
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import rawburst_capture
from sdr8266.rawburst018 import (
    RAWBURST_018_VERSION, _Rawburst018SerialAdapter, _canonical_prefill,
    _expected_prefill_crc32, _validate_018_info, capture_raw32_018_port,
)


def _info(*, radio: str = "off", version: str = RAWBURST_018_VERSION) -> dict[str, object]:
    return {
        "firmware": "sdr8266-rawburst",
        "version": version,
        "chip": "ESP8266EX",
        "cpu_mhz": 80,
        "serial_baud": 115200,
        "serial_format": "8N1",
        "flash_bytes": 4_194_304,
        "radio": radio,
        "channel": 0,
        "rx_pll_offset_units": 0,
        "rx_pll_offset_readback_available": False,
        "rx_pll_center_restore_issued": False,
        "max_samples": 2048,
        "encoding": "CAP20-LSB20-S10",
        "raw32_capable": True,
        "raw32_encoding": "raw32-le-u32",
        "raw32_prefill_patterns": "5AA,A55",
        "raw32_prefill_echo": True,
        "raw32_prefill_readback": True,
        "map_safe": True,
    }


class Fake018Serial:
    def __init__(self, *, prefill: str = "5AA", sequence: int = 7,
                 command_start_cycles: int = 1200,
                 trailer_changes: dict[str, str] | None = None,
                 omit_prefill: bool = False) -> None:
        self.prefill = prefill
        self.sequence = sequence
        self.command_start_cycles = command_start_cycles
        self.trailer_changes = trailer_changes or {}
        self.omit_prefill = omit_prefill
        self.buffer = bytearray()
        self.commands: list[bytes] = []
        self.payload = b"".join(struct.pack("<I", word) for word in (
            0x00300001, 0x00300002, 0x00300003, 0x00300004, 0x00300005))

    def __enter__(self) -> "Fake018Serial":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def reset_input_buffer(self) -> None:
        self.buffer.clear()

    def flush(self) -> None:
        return None

    def write(self, data: bytes) -> int:
        self.commands.append(data)
        if data == b"INFO?\n":
            self.buffer.extend(("INFO " + json.dumps(_info()) + "\n").encode("ascii"))
        elif data.startswith(b"INIT "):
            self.buffer.extend(b"INIT ok channel=1 rx_pll_offset_units=0 pll_offset_readback=false\n")
        elif data.startswith(b"RAW32 "):
            fields = data.strip().split()
            count = int(fields[1], 10)
            self.prefill = fields[2].decode("ascii")
            payload = self.payload[:count * 4]
            payload_crc = zlib.crc32(payload) & 0xFFFFFFFF
            self.buffer.extend(
                f"RAW32DATA {count} {payload_crc:08x} 600 {self.command_start_cycles}\n".encode("ascii"))
            self.buffer.extend(payload)
            trailer = {
                "seq": str(self.sequence),
                "changed": str(count),
                "outside": "0",
                "guard": "0",
                "radio_off": "1",
                "prefill": self.prefill,
                "prefill_words": "2048",
                "prefill_mismatches": "0",
                "prefill_crc32": f"{_expected_prefill_crc32(self.prefill, count, self.sequence):08X}",
            }
            trailer.update(self.trailer_changes)
            if self.omit_prefill:
                trailer.pop("prefill", None)
            rendered = " ".join(f"{name}={value}" for name, value in trailer.items())
            self.buffer.extend((f"RAW32END {rendered}\n").encode("ascii"))
        elif data == b"OFF\n":
            self.buffer.extend(b"OFF ok\n")
        return len(data)

    def readline(self) -> bytes:
        try:
            end = self.buffer.index(ord("\n")) + 1
        except ValueError:
            return b""
        line = bytes(self.buffer[:end])
        del self.buffer[:end]
        return line

    def read(self, size: int = 1) -> bytes:
        count = min(size, len(self.buffer))
        result = bytes(self.buffer[:count])
        del self.buffer[:count]
        return result


class Rawburst018Tests(unittest.TestCase):
    def test_firmware_prefill_readback_failure_never_continues_capture(self) -> None:
        source = (ROOT / "specimens/rawburst018/src/main.cpp").read_text(encoding="utf-8")
        marker = "if (lastCapture.prefillReadbackMismatches != 0u) {"
        self.assertIn(marker, source)
        branch = source.split(marker, 1)[1].split("\n  }", 1)[0]
        self.assertIn("lastCapture.radioOff = radioOff() ? 1u : 0u;", branch)
        self.assertIn("return false;", branch)
        self.assertNotIn("return lastCapture.radioOff", branch)

    def test_prefill_allowlist_rejects_bool_and_other_patterns(self) -> None:
        self.assertEqual(_canonical_prefill(0x5AA), "5AA")
        self.assertEqual(_canonical_prefill(0xA55), "A55")
        for value in (True, 0x000, 0xFFF, "5AA"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                _canonical_prefill(value)  # type: ignore[arg-type]

    def test_info_requires_exact_018_selector_and_readback_advertisement(self) -> None:
        _validate_018_info(_info())
        with self.assertRaisesRegex(RuntimeError, "exact firmware version 0.1.8"):
            _validate_018_info(_info(version="0.1.7"))
        for key, value in (("raw32_prefill_patterns", "5AA"),
                           ("raw32_prefill_echo", False),
                           ("raw32_prefill_readback", False)):
            candidate = _info()
            candidate[key] = value
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError, "selector, trailer echo, or prefill-readback"):
                _validate_018_info(candidate)

    def test_raw32_request_adapter_adds_one_exact_pattern_token(self) -> None:
        serial = Fake018Serial()
        adapter = _Rawburst018SerialAdapter(serial, "A55")
        adapter.write(b"RAW32 2048\n")
        self.assertEqual(serial.commands, [b"RAW32 2048 A55\n"])
        with self.assertRaisesRegex(ValueError, "one legacy-shaped"):
            adapter.write(b"RAW32 5\n")

    def test_trailer_requires_exact_echo_full_readback_and_independent_crc(self) -> None:
        serial = Fake018Serial(prefill="5AA")
        adapter = _Rawburst018SerialAdapter(serial, "5AA")
        adapter.command_seen = True
        adapter.sample_count = 5
        serial.write(b"RAW32 5 5AA\n")
        serial.readline()  # header
        serial.read(len(serial.payload))
        trailer = serial.readline()
        self.assertTrue(trailer.startswith(b"RAW32END "))
        self.assertEqual(adapter.readline(), b"")  # no unrelated line is transformed

        adapter.end_fields = None
        serial.buffer.extend(trailer)
        self.assertEqual(adapter.readline(), trailer)
        self.assertEqual(adapter.echo_seen, "5AA")
        self.assertEqual(adapter.end_fields["prefill_crc32"],
                         f"{_expected_prefill_crc32('5AA', 5, 7):08X}")

    def test_trailer_rejects_missing_mismatched_lowercase_and_duplicate_echo(self) -> None:
        valid = {
            "seq": "7", "changed": "5", "outside": "0", "guard": "0",
            "radio_off": "1", "prefill": "5AA", "prefill_words": "2048",
            "prefill_mismatches": "0",
            "prefill_crc32": f"{_expected_prefill_crc32('5AA', 5, 7):08X}",
        }
        bad_trailers: list[tuple[bytes, str]] = []
        for label, mutate in (
                ("missing", lambda d: d.pop("prefill")),
                ("mismatch", lambda d: d.__setitem__("prefill", "A55")),
                ("lowercase", lambda d: d.__setitem__("prefill", "5aa")),
                ("partial-readback", lambda d: d.__setitem__("prefill_words", "2047")),
                ("readback-mismatch", lambda d: d.__setitem__("prefill_mismatches", "1")),
                ("wrong-crc", lambda d: d.__setitem__("prefill_crc32", "00000000")),
        ):
            fields = dict(valid)
            mutate(fields)
            rendered = " ".join(f"{name}={value}" for name, value in fields.items())
            bad_trailers.append((f"RAW32END {rendered}\n".encode("ascii"), label))
        duplicate = " ".join(f"{name}={value}" for name, value in valid.items())
        bad_trailers.append((f"RAW32END {duplicate} prefill=5AA\n".encode("ascii"), "duplicate"))

        for trailer, label in bad_trailers:
            with self.subTest(label=label):
                serial = Fake018Serial()
                adapter = _Rawburst018SerialAdapter(serial, "5AA")
                adapter.command_seen = True
                adapter.sample_count = 5
                serial.buffer.extend(trailer)
                with self.assertRaises((ValueError, RuntimeError)):
                    adapter.readline()

    def test_capture_integration_records_host_verified_prefill_without_global_patching(self) -> None:
        # 0.1.8's command-to-capture CCOUNT includes its full prefill write and
        # readback; a value above the legacy 80,000-cycle cap remains valid.
        serial = Fake018Serial(command_start_cycles=250_000)
        timed_headers_before = set(rawburst_capture.RAWBURST_VERSION_TIMED_HEADER)
        validator_before = rawburst_capture._validate_rawburst_info

        @contextmanager
        def connect(*_args: object, **_kwargs: object):
            yield serial

        with tempfile.TemporaryDirectory() as temp, \
                patch("sdr8266.rawburst018.validate_candidate_fingerprint"), \
                patch.object(rawburst_capture, "_connect", side_effect=connect):
            output = Path(temp) / "screen.raw32"
            receipt = capture_raw32_018_port(
                "COM21", output, prefill=0xA55, channel=1, sample_count=5,
                sample_rate_hz=40_000_000, source_label="registered source-off control",
                receiver_usb_identity_sha256="A" * 64, source_off_control=True)
            saved = json.loads(Path(receipt["receipt_file"]).read_text(encoding="utf-8"))
            payload_saved = output.read_bytes()

        self.assertIn(b"RAW32 5 A55\n", serial.commands)
        self.assertEqual(receipt["device"]["version"], "0.1.8")
        self.assertEqual(receipt["raw32_prefill_requested"], "0xA55")
        self.assertEqual(receipt["prefill_readback"]["result"], "PASS")
        self.assertEqual(receipt["prefill_readback"]["words_reported"], 2048)
        self.assertEqual(receipt["prefill_readback"]["mismatches_reported"], 0)
        self.assertEqual(receipt["command_recognition_to_capture_counter_start_cpu_cycles"],
                         250_000)
        self.assertEqual(receipt["command_recognition_to_capture_start_counter_limit_cycles"],
                         0xFFFFFFFF)
        self.assertIn("no legacy 80,000-cycle timing gate",
                      receipt["command_recognition_to_capture_start_counter_interpretation"])
        self.assertIn("before sample-count parsing",
                      receipt["command_recognition_to_capture_counter_start_scope"])
        self.assertEqual(saved["raw32_prefill_echoed"], "0xA55")
        self.assertEqual(payload_saved, serial.payload)
        self.assertEqual(set(rawburst_capture.RAWBURST_VERSION_TIMED_HEADER), timed_headers_before)
        self.assertIs(rawburst_capture._validate_rawburst_info, validator_before)

    def test_capture_rejects_018_timing_header_outside_uint32(self) -> None:
        serial = Fake018Serial(command_start_cycles=0x1_0000_0000)

        @contextmanager
        def connect(*_args: object, **_kwargs: object):
            yield serial

        with tempfile.TemporaryDirectory() as temp, \
                patch("sdr8266.rawburst018.validate_candidate_fingerprint"), \
                patch.object(rawburst_capture, "_connect", side_effect=connect):
            output = Path(temp) / "overflow.raw32"
            with self.assertRaisesRegex(ValueError, "outside its configured range"):
                capture_raw32_018_port(
                    "COM21", output, prefill=0x5AA, channel=1, sample_count=5,
                    sample_rate_hz=40_000_000, source_label="invalid uint32 timing control",
                    receiver_usb_identity_sha256="C" * 64, source_off_control=True)
            self.assertFalse(output.exists())
            self.assertIn(b"OFF\n", serial.commands)

    def test_bad_prefill_receipt_causes_off_recovery_and_no_capture_file(self) -> None:
        serial = Fake018Serial(trailer_changes={"prefill_crc32": "00000000"})

        @contextmanager
        def connect(*_args: object, **_kwargs: object):
            yield serial

        with tempfile.TemporaryDirectory() as temp, \
                patch("sdr8266.rawburst018.validate_candidate_fingerprint"), \
                patch.object(rawburst_capture, "_connect", side_effect=connect):
            output = Path(temp) / "bad.raw32"
            with self.assertRaisesRegex(RuntimeError, "prefill CRC"):
                capture_raw32_018_port(
                    "COM21", output, prefill=0x5AA, channel=1, sample_count=5,
                    sample_rate_hz=40_000_000, source_label="invalid readback control",
                    receiver_usb_identity_sha256="B" * 64, source_off_control=True)
            self.assertFalse(output.exists())
            self.assertTrue(any(command == b"OFF\n" for command in serial.commands))


if __name__ == "__main__":
    unittest.main()

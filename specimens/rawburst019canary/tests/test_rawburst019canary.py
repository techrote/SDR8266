from __future__ import annotations

import io
import json
import struct
import sys
import time
import unittest
from unittest.mock import patch
import zlib
from pathlib import Path
from contextlib import redirect_stdout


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
    def __init__(self, lines: list[bytes], payload: bytes,
                 responses: dict[bytes, list[bytes]] | None = None):
        self.lines = list(lines)
        self.payload = bytearray(payload)
        self.responses = responses or {}
        self.writes: list[bytes] = []
        self.events: list[tuple[str, bytes]] = []
        self.reset_calls = 0
        self.discard_commands_until_ready = False
        self.discarded_writes: list[bytes] = []
        self.ready_seen = False
        self.ready_after_s: float | None = None
        self.ready_line = (
            b"\x00\x83\xffboot-garbage"
            b"READY sdr8266-rawburst 0.1.9-canary.1 radio_off=1 map_safe=1 "
            b"cpu=80 flash=4194304\n"
        )
        self.started = time.monotonic()
        self.timeout = 0.01

    def write(self, data: bytes) -> int:
        self.writes.append(data)
        self.events.append(("write", data))
        if self.discard_commands_until_ready and not self.ready_seen:
            self.discarded_writes.append(data)
            return len(data)
        self.lines.extend(self.responses.get(data, []))
        return len(data)

    def readline(self) -> bytes:
        if (self.ready_after_s is not None and not self.ready_seen and
                time.monotonic() - self.started >= self.ready_after_s):
            self.lines.append(self.ready_line)
            self.ready_after_s = None
        line = self.lines.pop(0) if self.lines else b""
        if line:
            self.events.append(("readline", line))
            self.ready_seen = self.ready_seen or b"READY " in line
        return line

    def read(self, size: int = 1) -> bytes:
        result = bytes(self.payload[:size])
        del self.payload[:size]
        return result

    def reset_input_buffer(self) -> None:
        self.reset_calls += 1
        self.lines.clear()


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
        [b"READY sdr8266-rawburst 0.1.9-canary.1 radio_off=1 map_safe=1 cpu=80 flash=4194304\n"],
        payload,
        {
            b"INFO?\n": [b"INFO " + json.dumps(identity).encode("ascii") + b"\n"],
            b"CANARY\n": [
                f"RAW32DATA 5 {header_crc:08x} 0 0\n".encode("ascii"),
                f"CANARYEND count=5 crc32={crc:08x} radio_off={radio_off}\n".encode("ascii"),
            ],
        },
    )


class CanarySerialOpenTests(unittest.TestCase):
    def test_cli_deasserts_control_lines_before_opening_the_explicit_port(self) -> None:
        events: list[tuple[object, ...]] = []

        class SerialProbe:
            def __init__(self, **kwargs):
                events.append(("init", kwargs))
                self._dtr = True
                self._rts = True
                self._port = None

            @property
            def dtr(self):
                return self._dtr

            @dtr.setter
            def dtr(self, value):
                self._dtr = value
                events.append(("dtr", value))

            @property
            def rts(self):
                return self._rts

            @rts.setter
            def rts(self, value):
                self._rts = value
                events.append(("rts", value))

            @property
            def port(self):
                return self._port

            @port.setter
            def port(self, value):
                self._port = value
                events.append(("port", value))

            def open(self):
                events.append(("open", self._dtr, self._rts, self._port))

            def close(self):
                events.append(("close",))

            def __enter__(self):
                return self

            def __exit__(self, *_exc):
                return False

        serial_module = type("SerialModule", (), {"Serial": SerialProbe})()
        with patch.dict(sys.modules, {"serial": serial_module}), \
             patch.object(canary, "run_canary", return_value={"result": "PASS"}) as run_canary, \
             redirect_stdout(io.StringIO()):
            result = canary.main(["--port", "COM12", "--timeout", "2.0"])

        self.assertEqual(result, 0)
        run_canary.assert_called_once()
        self.assertIsInstance(run_canary.call_args.args[0], SerialProbe)
        self.assertEqual(run_canary.call_args.kwargs, {"timeout_s": 2.0})
        self.assertEqual(events, [
            ("init", {"port": None, "baudrate": 115200, "timeout": 1.0,
                      "rtscts": False, "dsrdtr": False}),
            ("dtr", False),
            ("rts", False),
            ("port", "COM12"),
            ("open", False, False, "COM12"),
        ])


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
        session.lines[0] = session.ready_line
        result = canary.run_canary(session)
        self.assertEqual(session.writes, [b"INFO?\n", b"CANARY\n"])
        self.assertEqual(session.reset_calls, 0)
        self.assertTrue(result["startup_ready_observed"])
        first_read = next(index for index, event in enumerate(session.events)
                          if event[0] == "readline")
        info_write = session.events.index(("write", b"INFO?\n"))
        self.assertLess(first_read, info_write)
        self.assertEqual(result["result"], "PASS")
        self.assertTrue(result["transport_qualified"])
        self.assertEqual(result["physical_sample_field_semantics"], "not qualified")
        self.assertEqual(result["crc32"], f"{zlib.crc32(struct.pack('<5I', *canary.EXPECTED_WORDS)) & 0xFFFFFFFF:08X}")

    def test_no_ready_banner_falls_back_to_single_centered_off_info_query(self) -> None:
        session = _valid_session()
        session.lines.clear()
        with patch.object(canary, "STARTUP_READY_WINDOW_S", 0.01):
            result = canary.run_canary(session)
        self.assertFalse(result["startup_ready_observed"])
        self.assertEqual(
            result["startup_sync"],
            "READY not observed; centered/off INFO verified",
        )
        self.assertEqual(session.writes, [b"INFO?\n", b"CANARY\n"])
        self.assertEqual(session.reset_calls, 0)

    def test_delayed_ready_after_one_second_precedes_the_only_info_query(self) -> None:
        session = _valid_session()
        session.lines.clear()
        session.ready_after_s = 1.2
        session.discard_commands_until_ready = True

        result = canary.run_canary(session, timeout_s=4.0)

        self.assertTrue(result["startup_ready_observed"])
        self.assertEqual(session.discarded_writes, [])
        self.assertEqual(session.writes, [b"INFO?\n", b"CANARY\n"])
        self.assertEqual(session.reset_calls, 0)
        ready_read = next(index for index, event in enumerate(session.events)
                          if event[0] == "readline" and b"READY " in event[1])
        info_write = session.events.index(("write", b"INFO?\n"))
        canary_write = session.events.index(("write", b"CANARY\n"))
        self.assertLess(ready_read, info_write)
        self.assertLess(info_write, canary_write)

    def test_unsafe_startup_ready_banner_stops_before_any_host_command(self) -> None:
        session = _valid_session()
        session.lines[0] = (
            b"READY sdr8266-rawburst 0.1.9-canary.1 radio_off=0 map_safe=1 "
            b"cpu=80 flash=4194304\n"
        )
        with self.assertRaisesRegex(canary.CanaryError, "startup banner"):
            canary.run_canary(session)
        self.assertEqual(session.writes, [])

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

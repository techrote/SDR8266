from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import zlib
from contextlib import nullcontext
from pathlib import Path
from typing import Any
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266 import rawburst018, rawburst_capture, rawburst019
from sdr8266.rawburst018 import _expected_prefill_crc32
from sdr8266.rawburst_replay import read_raw32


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
    raise AssertionError(f"unterminated C++ function: {signature}")


class Fake019Receiver:
    def __init__(self, payload: bytes, *, wrong_ready_nonce: bool = False,
                 wrong_end_nonce: bool = False, short_go: bool = False,
                 events: list[str] | None = None, reject_go: bool = False) -> None:
        self.payload = payload
        self.wrong_ready_nonce = wrong_ready_nonce
        self.wrong_end_nonce = wrong_end_nonce
        self.short_go = short_go
        self.reject_go = reject_go
        self.events = events if events is not None else []
        self.buffer = bytearray()
        self.commands: list[bytes] = []
        self.radio = "off"
        self.rx_offset = 0
        self.center_restore = False
        self.sequence = 7
        self.ready_nonce = ""
        self.ready_prefill = ""
        self.sample_count = 0
        self.consumed_go = False

    def reset_input_buffer(self) -> None:
        self.buffer.clear()

    def _info(self) -> bytes:
        value = {
            "firmware": "sdr8266-rawburst", "version": "0.1.9",
            "chip": "ESP8266EX", "cpu_mhz": 80, "serial_baud": 115200,
            "serial_format": "8N1", "flash_bytes": 4194304,
            "radio": self.radio, "channel": 1 if self.radio == "rx-idle" else 0,
            "rx_pll_offset_units": self.rx_offset,
            "rx_pll_offset_unit_hz_nominal": 976.5625,
            "rx_pll_offset_readback_available": False,
            "rx_pll_center_restore_issued": self.center_restore,
            "max_samples": 2048, "encoding": "CAP20-LSB20-S10",
            "raw32_capable": True, "raw32_encoding": "raw32-le-u32",
            "raw32_prefill_patterns": "5AA,A55", "raw32_prefill_echo": True,
            "raw32_prefill_readback": True, "raw32_prepare_go": True,
            "raw32_ready_lease_ms": 1500,
            "data_start": "0x3FFE8000", "capture_storage": "0x3FFE8000",
            "saved_words": "0x3FFEA040", "bss_end": "0x3FFF0000",
            "map_safe": True, "heap_free": 32000,
        }
        return ("INFO " + json.dumps(value) + "\n").encode()

    def write(self, data: bytes) -> int:
        self.commands.append(data)
        if data.startswith(b"RAW32 GO ") and self.short_go:
            self.short_go = False
            received = data[:8]
            self.events.append("rx:partial-go")
            return len(received)
        self.events.append("rx:" + data.decode("ascii", errors="replace").strip())
        if data == b"INFO?\n":
            self.buffer.extend(self._info())
        elif data.startswith(b"INIT "):
            self.rx_offset = int(data.decode().split()[2])
            self.center_restore = False
            self.radio = "rx-idle"
            self.buffer.extend((
                f"INIT ok channel=1 lease_ms=8000 gain=RF0/VGA0 "
                f"rx_pll_offset_units={self.rx_offset} pll_offset_readback=false\n"
            ).encode())
        elif data.startswith(b"RAW32 PREPARE "):
            _, _, count, prefill, nonce = data.decode().strip().split()
            self.sample_count = int(count)
            self.ready_prefill = prefill
            self.ready_nonce = "DEADBEEF" if self.wrong_ready_nonce else nonce
            crc = _expected_prefill_crc32(prefill, self.sample_count, self.sequence)
            self.buffer.extend((
                f"RAW32READY seq={self.sequence} nonce={self.ready_nonce} "
                f"count={self.sample_count} prefill={prefill} crc32={crc:08X} "
                "lease_ms=1500 prefill_words=2048 prefill_mismatches=0\n"
            ).encode())
        elif data.startswith(b"RAW32 GO "):
            _, _, sequence, nonce = data.decode().strip().split()
            if (sequence != str(self.sequence) or nonce != self.ready_nonce or
                    self.reject_go or self.consumed_go):
                self.buffer.extend(b"ERR RAW32 GO token-or-lease radio_off=1\n")
                self.radio = "off"
                return len(data)
            self.consumed_go = True
            self.radio = "off"
            if self.rx_offset:
                self.rx_offset = 0
                self.center_restore = True
            crc = zlib.crc32(self.payload) & 0xFFFFFFFF
            self.buffer.extend(
                f"RAW32DATA {self.sample_count} {crc:08X} 4200 1200\n".encode())
            self.buffer.extend(self.payload)
            trailer_nonce = "BAD0C0DE" if self.wrong_end_nonce else nonce
            prefill_crc = _expected_prefill_crc32(
                self.ready_prefill, self.sample_count, self.sequence)
            self.buffer.extend((
                f"RAW32END seq={self.sequence} nonce={trailer_nonce} "
                f"changed={self.sample_count} outside=0 guard=0 radio_off=1 "
                f"prefill={self.ready_prefill} prefill_words=2048 "
                f"prefill_mismatches=0 prefill_crc32={prefill_crc:08X}\n"
            ).encode())
        elif data == b"OFF\n":
            self.radio = "off"
            if self.rx_offset:
                self.rx_offset = 0
                self.center_restore = True
            self.buffer.extend(b"OFF ok\n")
        return len(data)

    def flush(self) -> None:
        pass

    def readline(self) -> bytes:
        try:
            end = self.buffer.index(10) + 1
        except ValueError:
            return b""
        result = bytes(self.buffer[:end])
        del self.buffer[:end]
        return result

    def read(self, size: int = 1) -> bytes:
        take = min(size, len(self.buffer))
        result = bytes(self.buffer[:take])
        del self.buffer[:take]
        return result


class Fake019Tx:
    def __init__(self, *, stop_before_gate: bool = False,
                 gate_remaining_us: int = 28000,
                 gate_active_after_stop: bool = False,
                 events: list[str] | None = None) -> None:
        self.stop_before_gate = stop_before_gate
        self.gate_remaining_us = gate_remaining_us
        self.gate_active_after_stop = gate_active_after_stop
        self.events = events if events is not None else []
        self.buffer = bytearray()
        self.commands: list[bytes] = []
        self.read_lines: list[bytes] = []
        self.pending_stop = b""
        self.reset_count = 0

    def reset_input_buffer(self) -> None:
        self.reset_count += 1
        self.buffer.clear()

    def write(self, data: bytes) -> int:
        self.commands.append(data)
        command = data.decode("ascii", errors="replace").strip()
        self.events.append("tx:" + command)
        if data == b"INFO\n":
            info = {
                "type": "info", "firmware": "sdr8266-tx-fixed-2412",
                "version": "0.1.18", "protocol": 1, "chip": "ESP8266EX",
                "cpu_mhz": 80, "flash_bytes": 4194304, "heap_free": 47000,
                "capabilities": "fixed-toneburst,rawburst-window",
                "radio": "off", "channel": 0, "center_mhz": 0,
                "ask": 63, "apwr_code": 32,
                "tx_pll_offset_supported": True, "tx_pll_offset_max_units": 12,
                "tx_pll_offset_units": 0,
                "tx_pll_offset_center_restore_issued": True,
                "shutdown_checks_passed": True, "tone_gate_off_readback": True,
                "pbus_teardown_ok": True, "manual_mode_off_readback": True,
                "wifi_off_readback": True, "tx_clock_disable_issued": True,
                "tx_clock_readback": False,
            }
            self.buffer.extend((json.dumps(info) + "\n").encode())
        elif data.startswith(b"TX ARM LOW_POWER_ISM_2412"):
            self.buffer.extend(
                b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 "
                b"apwr_code=32 arm_ms=5000 radio=armed\n")
        elif data == b"TX START RAWBURST_WINDOW\n":
            self.buffer.extend(
                b"TX_STARTING mode=rawburst-window pulse_ms=30 "
                b"sdk_timer_gate_deadline_ms=100 channel=1 center_mhz=2412 "
                b"tone_k=0 ask=63 apwr_code=32 analog_scale_return_code=32 "
                b"measured_rf_power=false\n")
            self.pending_stop = (
                b"TX_STOPPED reason=rawburst-window-complete radio=off "
                b"shutdown_checks_passed=1 gate_off_readback=1 pbus_teardown_ok=1 "
                b"manual_mode_off_readback=1 wifi_off_readback=1 "
                b"tx_clock_disable_issued=1 tx_clock_readback=false "
                b"previous_active=1 previous_gate_active=0 tx_mode=rawburst-window "
                b"previous_pll_offset_units=0 pll_offset_center_restore_issued=1\n")
        elif data == b"TX GATE?\n":
            if self.stop_before_gate and self.pending_stop:
                self.buffer.extend(self.pending_stop)
                self.pending_stop = b""
                if self.gate_active_after_stop:
                    self.buffer.extend(f"TG 1 1 0 {self.gate_remaining_us}\n".encode())
                else:
                    self.buffer.extend(b"TG 0 0 0 0\n")
            else:
                self.buffer.extend(f"TG 1 1 0 {self.gate_remaining_us}\n".encode())
        elif data == b"TX ESTOP\n":
            self.buffer.extend(self.pending_stop)
            self.pending_stop = b""
        return len(data)

    def readline(self) -> bytes:
        if b"\n" not in self.buffer and self.pending_stop:
            self.buffer.extend(self.pending_stop)
            self.pending_stop = b""
        try:
            end = self.buffer.index(10) + 1
        except ValueError:
            return b""
        result = bytes(self.buffer[:end])
        del self.buffer[:end]
        self.read_lines.append(result)
        return result


class Rawburst019Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.payload = b"".join((i + 1).to_bytes(4, "little") for i in range(5))

    def test_profile_requires_exact_prepare_go_capability(self) -> None:
        base = {
            "firmware": "sdr8266-rawburst", "version": "0.1.9",
            "chip": "ESP8266EX", "cpu_mhz": 80, "serial_baud": 115200,
            "serial_format": "8N1", "flash_bytes": 4194304, "radio": "off",
            "rx_pll_offset_units": 0, "rx_pll_offset_readback_available": False,
            "max_samples": 2048, "encoding": "CAP20-LSB20-S10", "map_safe": True,
            "raw32_capable": True, "raw32_encoding": "raw32-le-u32",
            "raw32_prefill_patterns": "5AA,A55", "raw32_prefill_echo": True,
            "raw32_prefill_readback": True, "raw32_prepare_go": True,
            "raw32_ready_lease_ms": 1500,
        }
        rawburst019._validate_019_info(base)
        for change in ({"version": "0.1.8"}, {"raw32_prepare_go": False},
                       {"raw32_ready_lease_ms": 1501}, {"raw32_prefill_readback": False}):
            invalid = {**base, **change}
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                rawburst019._validate_019_info(invalid)

    def test_018_and_019_profile_compatibility_contexts_share_one_lock(self) -> None:
        first_entered = threading.Event()
        release_first = threading.Event()
        second_entered = threading.Event()
        failures: list[BaseException] = []
        original_validator = rawburst_capture._validate_rawburst_info
        original_timed = rawburst_capture.RAWBURST_VERSION_TIMED_HEADER

        def hold_018() -> None:
            try:
                with rawburst018._allow_018_profile():
                    first_entered.set()
                    if not release_first.wait(2.0):
                        raise TimeoutError("test did not release the 0.1.8 compatibility context")
            except BaseException as exc:
                failures.append(exc)

        def enter_019() -> None:
            try:
                with rawburst019._allow_019_profile():
                    second_entered.set()
            except BaseException as exc:
                failures.append(exc)

        first = threading.Thread(target=hold_018)
        second = threading.Thread(target=enter_019)
        first.start()
        self.assertTrue(first_entered.wait(1.0))
        second.start()
        try:
            self.assertFalse(second_entered.wait(0.05))
        finally:
            release_first.set()
        first.join(1.0)
        second.join(1.0)
        self.assertFalse(first.is_alive())
        self.assertFalse(second.is_alive())
        self.assertEqual(failures, [])
        self.assertTrue(second_entered.is_set())
        self.assertIs(rawburst_capture._validate_rawburst_info, original_validator)
        self.assertEqual(rawburst_capture.RAWBURST_VERSION_TIMED_HEADER, original_timed)

    def test_emergency_off_resynchronizes_with_a_newline_before_info(self) -> None:
        receiver = Fake019Receiver(self.payload)

        def connect(_port: str, *args: Any, **kwargs: Any):
            return nullcontext(receiver)

        with patch("sdr8266.rawburst019.validate_candidate_fingerprint"), \
                patch.object(rawburst_capture, "_connect", side_effect=connect):
            result = rawburst019.emergency_rawburst019_off(
                "RX", expected_usb_identity_sha256="A" * 64)
        self.assertTrue(result["radio_off_verified"])
        self.assertEqual(receiver.commands[:3], [b"\n", b"INFO?\n", b"OFF\n"])

    def test_negative_probe_never_sends_a_valid_go_and_records_expiry(self) -> None:
        receiver = Fake019Receiver(self.payload, reject_go=True)

        def connect(_port: str, *args: Any, **kwargs: Any):
            return nullcontext(receiver)

        with patch("sdr8266.rawburst019.validate_candidate_fingerprint"), \
                patch.object(rawburst_capture, "_connect", side_effect=connect), \
                patch("sdr8266.rawburst019.time.sleep") as sleep:
            result = rawburst019.probe_rawburst019_rejections(
                "RX", expected_usb_identity_sha256="A" * 64)
        self.assertEqual(result["result"], "PASS")
        self.assertFalse(result["valid_go_sent"])
        self.assertEqual(result["wrong_nonce_rejection"]["result"], "PASS")
        self.assertEqual(result["expired_ready_rejection"]["result"], "PASS")
        self.assertEqual(result["expired_ready_rejection"]["wait_ms_after_ready"], 1600)
        self.assertEqual(result["wrong_nonce_rejection"]["sequence_sent"],
                         result["wrong_nonce_rejection"]["sequence"])
        self.assertNotEqual(result["wrong_nonce_rejection"]["nonce_sent"],
                            result["wrong_nonce_rejection"]["nonce_prepared"])
        self.assertEqual(result["expired_ready_rejection"]["sequence_sent"],
                         result["expired_ready_rejection"]["sequence"])
        self.assertEqual(result["expired_ready_rejection"]["nonce_sent"],
                         result["expired_ready_rejection"]["nonce"])
        self.assertGreater(result["expired_ready_rejection"]["wait_ms_after_ready"],
                           result["expired_ready_rejection"]["lease_ms"])
        self.assertEqual(sum(command.startswith(b"RAW32 GO ") for command in receiver.commands), 2)
        init_commands = [i for i, command in enumerate(receiver.commands)
                         if command == b"INIT 1 0\n"]
        prepare_commands = [i for i, command in enumerate(receiver.commands)
                            if command.startswith(b"RAW32 PREPARE ")]
        go_commands = [i for i, command in enumerate(receiver.commands)
                       if command.startswith(b"RAW32 GO ")]
        off_commands = [i for i, command in enumerate(receiver.commands)
                        if command == b"OFF\n"]
        self.assertEqual((len(init_commands), len(prepare_commands),
                          len(go_commands), len(off_commands)), (2, 2, 2, 2))
        self.assertLess(init_commands[0], prepare_commands[0])
        self.assertLess(prepare_commands[0], go_commands[0])
        self.assertLess(go_commands[0], off_commands[0])
        self.assertLess(off_commands[0], init_commands[1])
        self.assertLess(init_commands[1], prepare_commands[1])
        self.assertLess(prepare_commands[1], go_commands[1])
        self.assertTrue(result["receiver_init_before_wrong_nonce_probe"][
            "radio_rx_idle_verified"])
        self.assertTrue(result["receiver_init_before_expired_probe"][
            "radio_rx_idle_verified"])
        self.assertEqual(receiver.radio, "off")
        sleep.assert_called_once_with(1.6)

    def test_duplicate_go_probe_checks_consumed_token_is_not_replayed(self) -> None:
        receiver = Fake019Receiver(self.payload)
        source = Fake019Tx()
        connections = {"RX": receiver, "TX": source}

        def connect(port: str, *args: Any, **kwargs: Any):
            return nullcontext(connections[port])

        with tempfile.TemporaryDirectory() as temp, \
                patch("sdr8266.rawburst019.validate_candidate_fingerprint"), \
                patch.object(rawburst_capture, "_connect", side_effect=connect):
            capture = rawburst019.capture_raw32_019_port(
                "RX", Path(temp) / "once.raw32", prefill=0x5AA, channel=1,
                sample_count=5, sample_rate_hz=40_000_000,
                source_label="source-off consumed-token fixture",
                receiver_usb_identity_sha256="A" * 64,
                source_port="TX", source_usb_identity_sha256="B" * 64,
                nonce="1234ABCD", source_active=False)
            protocol = rawburst019.probe_rawburst019_duplicate_go(
                "RX", expected_usb_identity_sha256="A" * 64,
                sequence=capture["capture_sequence"],
                nonce=capture["raw32_prepare_go"]["trailer_nonce"])
        self.assertEqual(protocol["result"], "PASS")
        self.assertFalse(protocol["valid_go_sent"])
        self.assertEqual(sum(command.startswith(b"RAW32 GO ") for command in receiver.commands), 2)

    def test_firmware_source_binds_one_shot_ready_and_fail_closed_expiry(self) -> None:
        source_path = (Path(__file__).resolve().parents[1] /
                       "specimens" / "rawburst019" / "src" / "main.cpp")
        source = source_path.read_text(encoding="utf-8")
        off = _function_body(source, "bool radioOff()")
        prepare = _function_body(source, "bool prepareRaw32(")
        command = _function_body(source, "void handleRaw32PrepareGo(")
        loop = _function_body(source, "void loop()")

        self.assertIn("preparedCapture.valid = false", off)
        self.assertIn("preparedCapture.valid", prepare)
        self.assertIn("millis() - rxDeadline", prepare)
        self.assertLess(prepare.index("if (mismatches != 0u)"),
                        prepare.index("preparedCapture.valid = true"))
        self.assertIn("preparedCapture.expiresAtMs = millis() + kRaw32ReadyLeaseMs", prepare)
        for gate in ("!preparedCapture.valid", "millis() - rxDeadline",
                     "millis() - preparedCapture.expiresAtMs",
                     "sequence != preparedCapture.sequence",
                     "nonce != preparedCapture.nonce"):
            self.assertIn(gate, command)
        consume = command.index("preparedCapture.valid = false")
        capture = command.index("capture(selected.count")
        stream = command.index("sendRaw32(selected.count)")
        self.assertLess(consume, capture)
        self.assertLess(capture, stream)
        self.assertIn("millis() - preparedCapture.expiresAtMs", loop)
        self.assertIn("radioOff()", loop)
        route = source.index("handleRaw32PrepareGo(space)")
        legacy = source.index("if ((cap20Command || raw32Command) && space)")
        self.assertLess(route, legacy)

    def test_ready_is_bound_to_count_nonce_prefill_and_host_crc(self) -> None:
        wire = Fake019Receiver(self.payload)
        adapter = rawburst019._Rawburst019SerialAdapter(wire, "5AA", "1234ABCD")
        ready = adapter.prepare(5)
        self.assertEqual(ready["sequence"], 7)
        self.assertEqual(ready["prefill_crc32"], ready["prefill_crc32_host_expected"])
        self.assertIn(b"RAW32 PREPARE 5 5AA 1234ABCD\n", wire.commands)

    def test_ready_rejects_wrong_nonce_before_any_go(self) -> None:
        wire = Fake019Receiver(self.payload, wrong_ready_nonce=True)
        adapter = rawburst019._Rawburst019SerialAdapter(wire, "5AA", "1234ABCD")
        with self.assertRaisesRegex(RuntimeError, "does not match"):
            adapter.prepare(5)
        with self.assertRaisesRegex(RuntimeError, "without validated PREPARE"):
            adapter.write(b"RAW32 5\n")
        self.assertFalse(any(command.startswith(b"RAW32 GO ") for command in wire.commands))

    def test_adapter_allows_only_one_go_attempt(self) -> None:
        wire = Fake019Receiver(self.payload)
        adapter = rawburst019._Rawburst019SerialAdapter(wire, "A55", "ABCDEF01")
        adapter.prepare(5)
        adapter.write(b"RAW32 5\n")
        with self.assertRaisesRegex(ValueError, "one RAW32 count request"):
            adapter.write(b"RAW32 5\n")
        self.assertEqual(sum(command.startswith(b"RAW32 GO ") for command in wire.commands), 1)

    def test_trailer_rejects_nonce_substitution(self) -> None:
        wire = Fake019Receiver(self.payload, wrong_end_nonce=True)
        adapter = rawburst019._Rawburst019SerialAdapter(wire, "5AA", "1234ABCD")
        adapter.prepare(5)
        adapter.write(b"RAW32 5\n")
        self.assertTrue(adapter.readline().startswith(b"RAW32DATA "))
        self.assertEqual(len(adapter.read(20)), 20)
        with self.assertRaisesRegex(RuntimeError, "readiness-token"):
            adapter.readline()

    def test_ambiguous_short_go_is_not_retried_and_off_gets_a_delimiter(self) -> None:
        wire = Fake019Receiver(self.payload, short_go=True)
        adapter = rawburst019._Rawburst019SerialAdapter(wire, "5AA", "1234ABCD")
        adapter.prepare(5)
        with self.assertRaisesRegex(IOError, "will not be retried"):
            adapter.write(b"RAW32 5\n")
        adapter.write(b"OFF\n")
        self.assertTrue(adapter.go_attempted)
        self.assertFalse(adapter.go_write_complete)
        self.assertEqual(sum(command.startswith(b"RAW32 GO ") for command in wire.commands), 1)
        self.assertEqual(wire.commands[-2:], [b"\n", b"OFF\n"])

    def test_full_capture_orders_prepare_before_source_and_one_shot_go(self) -> None:
        events: list[str] = []
        receiver = Fake019Receiver(self.payload, events=events)
        source = Fake019Tx(events=events)
        connections = {"RX": receiver, "TX": source}

        def connect(port: str, *args: Any, **kwargs: Any):
            return nullcontext(connections[port])

        with tempfile.TemporaryDirectory() as temp, \
                patch("sdr8266.rawburst019.validate_candidate_fingerprint"), \
                patch.object(rawburst_capture, "_connect", side_effect=connect):
            output = Path(temp) / "capture.raw32"
            receipt = rawburst019.capture_raw32_019_port(
                "RX", output, prefill=0x5AA, channel=1, sample_count=5,
                sample_rate_hz=40_000_000, source_label="bounded owned source",
                receiver_usb_identity_sha256="A" * 64,
                source_port="TX", source_usb_identity_sha256="B" * 64,
                nonce="1234ABCD")
            saved = json.loads(Path(receipt["receipt_file"]).read_text(encoding="utf-8"))
            captured = output.read_bytes()
            decoded, replay_metadata = read_raw32(output)

        self.assertEqual(captured, self.payload)
        self.assertEqual(receipt["device"]["version"], "0.1.9")
        self.assertIs(receipt["device"]["raw32_prepare_go"], True)
        self.assertEqual(receipt["device"]["raw32_ready_lease_ms"], 1500)
        self.assertEqual(decoded.size, 5)
        self.assertFalse(replay_metadata["sample_rate_is_physical_measurement"])
        self.assertEqual(receipt["receiver_preparation"]["nonce"], "1234ABCD")
        self.assertEqual(receipt["raw32_prepare_go"]["trailer_sequence"], 7)
        self.assertEqual(saved["raw32_prepare_go"]["trailer_nonce"], "1234ABCD")
        self.assertEqual(saved["raw32_prepare_go"]["ready_wire_fields"]["seq"], "7")
        self.assertEqual(saved["raw32_prepare_go"]["ready_wire_fields"]["prefill_words"], "2048")
        self.assertEqual(saved["raw32_prepare_go"]["end_wire_fields"]["prefill_crc32"],
                         saved["raw32_prepare_go"]["ready_wire_fields"]["crc32"])
        self.assertTrue(receipt["source_control"]["finish"]["shutdown_checks_passed"])
        self.assertEqual(receiver.radio, "off")
        self.assertLess(events.index("rx:INIT 1 0"), events.index("rx:RAW32 PREPARE 5 5AA 1234ABCD"))
        self.assertLess(events.index("rx:RAW32 PREPARE 5 5AA 1234ABCD"),
                        events.index("tx:TX START RAWBURST_WINDOW"))
        self.assertLess(events.index("tx:TX GATE?"), events.index("rx:RAW32 GO 7 1234ABCD"))
        self.assertEqual(sum(event.startswith("rx:RAW32 GO ") for event in events), 1)

    def test_gate_stop_race_restores_both_devices_without_issuing_go(self) -> None:
        events: list[str] = []
        receiver = Fake019Receiver(self.payload, events=events)
        source = Fake019Tx(stop_before_gate=True, gate_active_after_stop=True,
                           events=events)
        connections = {"RX": receiver, "TX": source}

        def connect(port: str, *args: Any, **kwargs: Any):
            return nullcontext(connections[port])

        with tempfile.TemporaryDirectory() as temp, \
                patch("sdr8266.rawburst019.validate_candidate_fingerprint"), \
                patch.object(rawburst_capture, "_connect", side_effect=connect):
            with self.assertRaisesRegex(RuntimeError, "source stopped") as caught:
                rawburst019.capture_raw32_019_port(
                    "RX", Path(temp) / "gate-race.raw32", prefill=0x5AA,
                    channel=1, sample_count=5, sample_rate_hz=40_000_000,
                    source_label="bounded owned source",
                    receiver_usb_identity_sha256="A" * 64,
                    source_port="TX", source_usb_identity_sha256="B" * 64,
                    nonce="1234ABCD")
        self.assertEqual(receiver.radio, "off")
        self.assertTrue(caught.exception.capture_recovery["receiver"]["radio_off_verified"])
        self.assertTrue(caught.exception.capture_recovery["source"]["radio_off_verified"])
        self.assertFalse(any(command.startswith(b"RAW32 GO ") for command in receiver.commands))
        self.assertFalse(any(command == b"TX ESTOP\n" for command in source.commands))
        self.assertTrue(any(line.startswith(b"TX_STOPPED reason=rawburst-window-complete")
                            for line in source.read_lines))

    def test_go_admission_rejects_a_short_gate_before_any_go_write(self) -> None:
        receiver = Fake019Receiver(self.payload)
        source = Fake019Tx(gate_remaining_us=11000)
        connections = {"RX": receiver, "TX": source}

        def connect(port: str, *args: Any, **kwargs: Any):
            return nullcontext(connections[port])

        with tempfile.TemporaryDirectory() as temp, \
                patch("sdr8266.rawburst019.validate_candidate_fingerprint"), \
                patch.object(rawburst_capture, "_connect", side_effect=connect):
            with self.assertRaisesRegex(RuntimeError, "insufficient after host delay") as caught:
                rawburst019.capture_raw32_019_port(
                    "RX", Path(temp) / "short-margin.raw32", prefill=0x5AA,
                    channel=1, sample_count=5, sample_rate_hz=40_000_000,
                    source_label="bounded owned source",
                    receiver_usb_identity_sha256="A" * 64,
                    source_port="TX", source_usb_identity_sha256="B" * 64,
                    nonce="1234ABCD")
        self.assertFalse(any(command.startswith(b"RAW32 GO ") for command in receiver.commands))
        self.assertTrue(caught.exception.capture_recovery["receiver"]["radio_off_verified"])
        self.assertTrue(caught.exception.capture_recovery["source"]["radio_off_verified"])

    def test_source_off_control_uses_same_prepare_go_path_without_tx_start(self) -> None:
        events: list[str] = []
        receiver = Fake019Receiver(self.payload, events=events)
        source = Fake019Tx(events=events)
        connections = {"RX": receiver, "TX": source}

        def connect(port: str, *args: Any, **kwargs: Any):
            return nullcontext(connections[port])

        with tempfile.TemporaryDirectory() as temp, \
                patch("sdr8266.rawburst019.validate_candidate_fingerprint"), \
                patch.object(rawburst_capture, "_connect", side_effect=connect):
            receipt = rawburst019.capture_raw32_019_port(
                "RX", Path(temp) / "source-off.raw32", prefill=0x5AA,
                channel=1, sample_count=5, sample_rate_hz=40_000_000,
                source_label="verified source-off control",
                receiver_usb_identity_sha256="A" * 64,
                source_port="TX", source_usb_identity_sha256="B" * 64,
                nonce="1234ABCD", source_active=False)
        self.assertTrue(receipt["source_off_control"])
        self.assertTrue(receipt["source_off_status"]["radio_off_verified"])
        self.assertFalse(any(command.startswith(b"TX START ") for command in source.commands))
        self.assertEqual(sum(command.startswith(b"RAW32 GO ") for command in receiver.commands), 1)

    def test_source_off_post_capture_failure_is_durable_and_preserves_acquisition(self) -> None:
        receiver = Fake019Receiver(self.payload)
        source = Fake019Tx()
        connections = {"RX": receiver, "TX": source}

        def connect(port: str, *args: Any, **kwargs: Any):
            return nullcontext(connections[port])

        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "source-off-status-failure.raw32"
            with patch("sdr8266.rawburst019.validate_candidate_fingerprint"), \
                    patch.object(rawburst_capture, "_connect", side_effect=connect), \
                    patch.object(rawburst_capture.FixedToneburstPeer, "preflight",
                                 side_effect=[{"radio": "off"}, {"radio": "off"},
                                              RuntimeError("final TX INFO timeout")]), \
                    patch.object(rawburst_capture.FixedToneburstPeer, "abort",
                                 return_value={"radio_off_verified": True,
                                               "shutdown_checks_passed": True}):
                with self.assertRaisesRegex(RuntimeError, "source-off control gate failed"):
                    rawburst019.capture_raw32_019_port(
                        "RX", output, prefill=0x5AA, channel=1, sample_count=5,
                        sample_rate_hz=40_000_000,
                        source_label="verified source-off control",
                        receiver_usb_identity_sha256="A" * 64,
                        source_port="TX", source_usb_identity_sha256="B" * 64,
                        nonce="1234ABCD", source_active=False)
            receipt_path = output.with_suffix(output.suffix + ".capture.json")
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            self.assertTrue(output.is_file())
        self.assertEqual(receipt["acquisition_result"], "PASS")
        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["source_state_gate"]["result"], "FAIL")
        self.assertIn("final TX INFO timeout",
                      receipt["source_off_status"]["after_capture"]["error"])

    def test_fixed_channel_mismatch_is_rejected_before_opening_devices(self) -> None:
        with patch("sdr8266.rawburst019.validate_candidate_fingerprint") as fingerprint, \
                patch.object(rawburst_capture, "_connect") as connect:
            with self.assertRaisesRegex(ValueError, "channel 1 only"):
                rawburst019.capture_raw32_019_port(
                    "RX", Path("capture.raw32"), prefill=0x5AA, channel=2,
                    sample_count=5, sample_rate_hz=40_000_000,
                    source_label="channel mismatch",
                    receiver_usb_identity_sha256="A" * 64,
                    source_port="TX", source_usb_identity_sha256="B" * 64,
                    nonce="1234ABCD")
        fingerprint.assert_not_called()
        connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()

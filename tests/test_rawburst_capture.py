from __future__ import annotations

import json
import struct
import sys
import tempfile
import time
import unittest
import zlib
from contextlib import nullcontext
from unittest.mock import patch
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266.rawburst_capture import (
    FixedAskFramePeer, FixedToneburstPeer, _parse_info, _request_rawburst_info,
    _validate_rawburst_info, _validate_serial_baud, capture_on_serial, capture_port,
    emergency_rawburst_off,
)
from sdr8266.rawburst_gates import MIN_SOURCE_GATE_MARGIN_AT_CAP20_WRITE_US


def _cap20(words: list[int]) -> bytes:
    packed = sum((word & 0xFFFFF) << (20 * index)
                 for index, word in enumerate(words))
    return packed.to_bytes((20 * len(words) + 7) // 8, "little")


def _info(radio: str, *, version: str = "0.1.1", receiver_offset: int = 0,
          center_restore_issued: bool = False, serial_baud: int = 460800,
          serial_format: str = "8N1", phy_xtal_selector: int | None = None,
          raw32_capable: bool = True) -> bytes:
    return ("INFO " + json.dumps({
        "firmware": "sdr8266-rawburst", "version": version,
        "chip": "ESP8266EX", "cpu_mhz": 160 if version in {"0.1.4", "0.1.5"} else 80,
        "flash_bytes": 4194304,
        "radio": radio, "map_safe": True, "encoding": "CAP20-LSB20-S10",
        "rx_pll_offset_units": receiver_offset,
        "rx_pll_offset_readback_available": False,
        "rx_pll_center_restore_issued": center_restore_issued,
        **({"serial_baud": serial_baud, "serial_format": serial_format}
           if version == "0.1.5" else {}),
        **({"phy_xtal_selector": phy_xtal_selector if phy_xtal_selector is not None else -1,
            "phy_xtal_selector_known": phy_xtal_selector is not None}
           if version == "0.1.6" else {}),
        **({"raw32_capable": True, "raw32_encoding": "raw32-le-u32"}
           if version == "0.1.7" and raw32_capable else {}),
    }) + "\n").encode()


class FakeSerial:
    def __init__(self, payload: bytes, *, corrupt_crc: bool = False,
                 end: bytes | None = None, restore_rx_pll: bool = True,
                 rawburst_version: str = "0.1.1",
                 serial_baud: int = 460800,
                 command_recognition_to_capture_start_cycles: int = 1200,
                 drop_info_replies: int = 0,
                 raw32_capable: bool = True,
                 initial_radio: str = "off",
                 reported_firmware: str = "sdr8266-rawburst") -> None:
        self.buffer = bytearray()
        self.payload = payload
        self.corrupt_crc = corrupt_crc
        self.end = end or b"END seq=7 changed=5 outside=0 guard=0 radio_off=1\n"
        self.commands: list[bytes] = []
        self.receiver_offset = 0
        self.restore_rx_pll = restore_rx_pll
        self.rawburst_version = rawburst_version
        self.serial_baud = serial_baud
        self.command_recognition_to_capture_start_cycles = command_recognition_to_capture_start_cycles
        self.drop_info_replies = drop_info_replies
        self.raw32_capable = raw32_capable
        self.radio_state = initial_radio
        self.reported_firmware = reported_firmware
        self.center_restore_issued = False
        self.phy_xtal_selector: int | None = None

    def write(self, data: bytes) -> int:
        self.commands.append(data)
        if data == b"INFO?\n":
            if self.drop_info_replies:
                self.drop_info_replies -= 1
            else:
                info_line = _info(
                    self.radio_state, receiver_offset=self.receiver_offset,
                    version=self.rawburst_version,
                    serial_baud=self.serial_baud,
                    center_restore_issued=self.center_restore_issued,
                    phy_xtal_selector=self.phy_xtal_selector,
                    raw32_capable=self.raw32_capable)
                value = json.loads(info_line[len(b"INFO "):])
                value["firmware"] = self.reported_firmware
                self.buffer.extend(("INFO " + json.dumps(value) + "\n").encode())
        elif data.startswith(b"INIT "):
            fields = data.decode("ascii").strip().split()
            self.receiver_offset = int(fields[2])
            self.center_restore_issued = False
            self.phy_xtal_selector = 1 if self.rawburst_version == "0.1.6" else None
            selector_ack = (f" phy_xtal_selector={self.phy_xtal_selector}"
                            if self.phy_xtal_selector is not None else "")
            if self.phy_xtal_selector is not None:
                selector_ack = (f" phy_xtal_selector_sampled={self.phy_xtal_selector}"
                                f" requested_offset_helper_called={'true' if self.receiver_offset else 'false'}")
            self.buffer.extend((
                "INIT ok channel=1 lease_ms=8000 gain=RF0/VGA0 "
                f"rx_pll_offset_units={self.receiver_offset} pll_offset_readback=false"
                f"{selector_ack}\n"
            ).encode())
        elif data == b"CAP20 5\n":
            if self.receiver_offset and self.restore_rx_pll:
                self.receiver_offset = 0
                self.center_restore_issued = True
            crc = zlib.crc32(self.payload) & 0xFFFFFFFF
            if self.corrupt_crc:
                crc ^= 1
            data = f"DATA 5 {crc:08x} 4200"
            if self.rawburst_version in {"0.1.2", "0.1.3", "0.1.4", "0.1.5", "0.1.6", "0.1.7"}:
                data += f" {self.command_recognition_to_capture_start_cycles}"
            self.buffer.extend((data + "\n").encode())
            self.buffer.extend(self.payload)
            self.buffer.extend(self.end)
        elif data == b"OFF\n":
            self.radio_state = "off"
            if self.receiver_offset:
                self.receiver_offset = 0
                self.center_restore_issued = True
            self.buffer.extend(b"OFF ok\n")
        return len(data)

    def flush(self) -> None:
        pass

    def reset_input_buffer(self) -> None:
        self.buffer.clear()

    def readline(self) -> bytes:
        try:
            end = self.buffer.index(10) + 1
        except ValueError:
            return b""
        line = bytes(self.buffer[:end])
        del self.buffer[:end]
        return line

    def read(self, size: int = 1) -> bytes:
        take = min(size, len(self.buffer))
        result = bytes(self.buffer[:take])
        del self.buffer[:take]
        return result


class FakeRaw32Serial(FakeSerial):
    def __init__(self, payload: bytes, *, corrupt_crc: bool = False,
                 header_count: int = 5,
                 command_start_cycles: int = 1200,
                 end: bytes = b"RAW32END seq=7 changed=5 outside=0 guard=0 radio_off=1\n",
                 raw32_capable: bool = True, truncate_payload: bool = False) -> None:
        super().__init__(payload, rawburst_version="0.1.7",
                         raw32_capable=raw32_capable)
        self.corrupt_raw32_crc = corrupt_crc
        self.header_count = header_count
        self.command_start_cycles = command_start_cycles
        self.raw32_end = end
        self.truncate_payload = truncate_payload

    def write(self, data: bytes) -> int:
        if data == b"RAW32 5\n":
            self.commands.append(data)
            crc = zlib.crc32(self.payload) & 0xFFFFFFFF
            if self.corrupt_raw32_crc:
                crc ^= 1
            self.buffer.extend(
                f"RAW32DATA {self.header_count} {crc:08x} 4200 {self.command_start_cycles}\n".encode())
            self.buffer.extend(self.payload[:-1] if self.truncate_payload else self.payload)
            self.buffer.extend(self.raw32_end)
            return len(data)
        return super().write(data)


class FakeToneburstSerial:
    def __init__(self, offset: int, *, restore_offset: bool = True,
                 gate_line: bytes = b"TG 1 1 0 28000\n",
                 version: str = "0.1.18", phy_xtal_selector: int | None = 1,
                 stop_before_gate: bool = False) -> None:
        self.offset = offset
        self.restore_offset = restore_offset
        self.gate_line = gate_line
        self.version = version
        self.phy_xtal_selector = phy_xtal_selector
        self.stop_before_gate = stop_before_gate
        self.buffer = bytearray()
        self.commands: list[bytes] = []
        self.pending_stop = b""
        self.reset_input_buffer_calls = 0

    def reset_input_buffer(self) -> None:
        self.reset_input_buffer_calls += 1
        self.buffer.clear()

    def write(self, data: bytes) -> int:
        self.commands.append(data)
        if data == b"INFO\n":
            info = {
                "type": "hello" if len(self.commands) == 1 else "info",
                "firmware": "sdr8266-tx-fixed-2412", "version": self.version,
                "protocol": 1, "chip": "ESP8266EX", "cpu_mhz": 80,
                "flash_bytes": 4194304, "heap_free": 47000,
                "capabilities": "fixed-toneburst,rawburst-window,fixed-ask-frame-profiles-0-1-2",
                "radio": "off", "channel": 0, "center_mhz": 0,
                "ask": 63, "apwr_code": 32,
                "tx_pll_offset_supported": True, "tx_pll_offset_max_units": 12,
                "tx_pll_offset_units": 0,
                "tx_pll_offset_center_restore_issued": self.restore_offset,
                "shutdown_checks_passed": True, "tone_gate_off_readback": True,
                "pbus_teardown_ok": True, "manual_mode_off_readback": True,
                "wifi_off_readback": True, "tx_clock_disable_issued": True,
                "tx_clock_readback": False,
            }
            if self.version == "0.1.20":
                info["phy_xtal_selector"] = -1
                info["phy_xtal_selector_known"] = False
            self.buffer.extend((json.dumps(info) + "\n").encode())
        elif data.startswith(b"TX ARM LOW_POWER_ISM_2412"):
            suffix = "" if self.offset == 0 else f" pll_offset_units={self.offset}"
            selector = (f" phy_xtal_selector_sampled={self.phy_xtal_selector} "
                        f"requested_offset_helper_called={'true' if self.offset else 'false'}"
                        if self.version == "0.1.20" and self.phy_xtal_selector is not None else "")
            self.buffer.extend((
                "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
                f"arm_ms=5000 radio=armed{selector}{suffix}\n"
            ).encode())
        elif data == b"TX START RAWBURST_WINDOW\n":
            suffix = "" if self.offset == 0 else f" pll_offset_units={self.offset}"
            started = (
                "TX_STARTING mode=rawburst-window pulse_ms=30 sdk_timer_gate_deadline_ms=100 "
                "channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32"
                f"{suffix} analog_scale_return_code=32 measured_rf_power=false\n"
            )
            stopped = (
                "TX_STOPPED reason=rawburst-window-complete radio=off shutdown_checks_passed=1 "
                "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
                "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
                "previous_active=1 previous_gate_active=0 tx_mode=rawburst-window "
                f"previous_pll_offset_units={self.offset} "
                f"pll_offset_center_restore_issued={int(self.restore_offset)}\n"
            )
            self.buffer.extend(started.encode())
            self.pending_stop = stopped.encode()
        elif data == b"TX GATE?\n":
            if self.stop_before_gate and self.pending_stop:
                self.buffer.extend(self.pending_stop)
                self.pending_stop = b""
            self.buffer.extend(self.gate_line)
        elif data == b"TX ESTOP\n":
            self.buffer.extend(self.pending_stop)
            self.pending_stop = b""
        return len(data)

    def readline(self) -> bytes:
        try:
            end = self.buffer.index(10) + 1
        except ValueError:
            if self.pending_stop:
                self.buffer.extend(self.pending_stop)
                self.pending_stop = b""
                end = self.buffer.index(10) + 1
            else:
                return b""
        line = bytes(self.buffer[:end])
        del self.buffer[:end]
        return line


class FakeAskFrameSerial:
    def __init__(self, offset: int = 0, *, symbol_index: int = 1,
                 gate_line: bytes | None = None, restore_offset: bool = True,
                 signal_mode: str = "ook") -> None:
        self.offset = offset
        self.symbol_index = symbol_index
        self.signal_mode = signal_mode
        self.restore_offset = restore_offset
        gate = 1 if signal_mode == "ask-level" or symbol_index == 1 else 0
        ask = (32 if symbol_index == 1 else 63) if signal_mode == "ask-level" else 63
        self.gate_line = gate_line or f"TG 1 {gate} {symbol_index} 27000 {ask}\n".encode()
        self.buffer = bytearray()
        self.commands: list[bytes] = []
        self.pending_stop = b""

    def reset_input_buffer(self) -> None:
        self.buffer.clear()

    def write(self, data: bytes) -> int:
        self.commands.append(data)
        if data == b"INFO\n":
            info = {
                "type": "hello", "firmware": "sdr8266-tx-fixed-2412",
                "version": "0.1.19", "protocol": 1,
                "chip": "ESP8266EX", "cpu_mhz": 80,
                "flash_bytes": 4194304, "heap_free": 47000,
                "capabilities": "fixed-toneburst,rawburst-window,fixed-ook-frame,fixed-ask-frame",
                "radio": "off", "channel": 0, "center_mhz": 0,
                "ask": 63, "apwr_code": 32,
                "tx_pll_offset_supported": True, "tx_pll_offset_max_units": 12,
                "tx_pll_offset_units": 0,
                "tx_pll_offset_center_restore_issued": self.restore_offset,
                "shutdown_checks_passed": True, "tone_gate_off_readback": True,
                "pbus_teardown_ok": True, "manual_mode_off_readback": True,
                "wifi_off_readback": True, "tx_clock_disable_issued": True,
                "tx_clock_readback": False,
            }
            self.buffer.extend((json.dumps(info) + "\n").encode())
        elif data.startswith(b"TX ARM LOW_POWER_ISM_2412"):
            suffix = "" if self.offset == 0 else f" pll_offset_units={self.offset}"
            self.buffer.extend((
                "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 "
                f"apwr_code=32 arm_ms=5000 radio=armed{suffix}\n"
            ).encode())
        elif data in {b"TX START ASK_FRAME\n", b"TX START ASK_LEVEL_FRAME\n"}:
            suffix = "" if self.offset == 0 else f" pll_offset_units={self.offset}"
            if self.signal_mode == "ask-level":
                start = (
                    "TX_STARTING mode=fixed-ask-frame frame_profile_id=0 "
                    "frame_hex=55d301a5f5 bits=40 symbol_ms=30 ask_mark=32 "
                    "ask_space=63 space_gate=on gate=ASK sdk_timer_gate_deadline_ms=1400 "
                    f"channel=1 center_mhz=2412 tone_k=0 apwr_code=32{suffix}\n"
                )
            else:
                start = (
                    "TX_STARTING mode=fixed-ook-frame frame_profile_id=0 "
                    "frame_hex=55d301a5f5 bits=40 symbol_ms=30 ask_mark=63 "
                    "ask_space=128 space_gate=off gate=OOK sdk_timer_gate_deadline_ms=1400 "
                    f"channel=1 center_mhz=2412 tone_k=0 apwr_code=32{suffix}\n"
                )
            self.buffer.extend((
                start.encode()
            ))
        elif data in {b"TX STOP\n", b"TX ESTOP\n"}:
            reason = "operator-stop" if data == b"TX STOP\n" else "emergency-stop"
            self.pending_stop = (
                "TX_STOPPED reason=" + reason + " radio=off shutdown_checks_passed=1 "
                "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
                "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
                "previous_active=1 tx_mode=" +
                ("fixed-ask-frame" if self.signal_mode == "ask-level" else "fixed-ook-frame") +
                " frame_bits_started=2 " +
                f"previous_pll_offset_units={self.offset} "
                f"pll_offset_center_restore_issued={int(self.restore_offset)}\n"
            ).encode()
        elif data == b"TX GATE?\n":
            self.buffer.extend(self.gate_line)
        return len(data)

    def readline(self) -> bytes:
        if b"\n" not in self.buffer and self.pending_stop:
            self.buffer.extend(self.pending_stop)
            self.pending_stop = b""
        try:
            end = self.buffer.index(10) + 1
        except ValueError:
            return b""
        line = bytes(self.buffer[:end])
        del self.buffer[:end]
        return line


class RawBurstCaptureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.payload = _cap20([0x00100, 0x80200, 0xFFE00, 0x001FF, 0x00401])
        self.raw32_payload = b"".join(struct.pack("<I", value) for value in (
            0x5AA00001, 0x12345678, 0xFEDCBA98, 0x000A000D, 0xABCDEF01))

    def test_rawburst_status_accepts_only_identified_radio_off_receiver(self) -> None:
        _validate_rawburst_info(_parse_info(_info("off", version="0.1.3")))
        with self.assertRaisesRegex(RuntimeError, "radio off"):
            _validate_rawburst_info(_parse_info(_info("rx-idle", version="0.1.3")))
        with self.assertRaisesRegex(RuntimeError, "raw-burst specimen"):
            _validate_rawburst_info({"firmware": "unrelated", "version": "0.1.3"})

    def test_rawburst_015_baud_profile_must_match_host_selection(self) -> None:
        info_015 = _parse_info(_info("off", version="0.1.5"))
        _validate_rawburst_info(info_015, selected_baud=460800)
        with self.assertRaisesRegex(RuntimeError, "does not match firmware profile baud"):
            _validate_rawburst_info(info_015, selected_baud=115200)
        info_014 = _parse_info(_info("off", version="0.1.4"))
        _validate_rawburst_info(info_014, selected_baud=115200)
        with self.assertRaisesRegex(RuntimeError, "does not match firmware profile baud"):
            _validate_rawburst_info(info_014, selected_baud=460800)

    def test_rawburst_015_115200_profile_is_explicit_and_supported(self) -> None:
        info_015_low = _parse_info(_info("off", version="0.1.5", serial_baud=115200))
        _validate_rawburst_info(info_015_low, selected_baud=115200)
        with self.assertRaisesRegex(RuntimeError, "does not match firmware profile baud"):
            _validate_rawburst_info(info_015_low, selected_baud=460800)
        info_015_unsupported = _parse_info(
            _info("off", version="0.1.5", serial_baud=921600))
        with self.assertRaisesRegex(RuntimeError, "unsupported serial baud"):
            _validate_rawburst_info(info_015_unsupported, selected_baud=115200)
        info_015_bad_format = _parse_info(
            _info("off", version="0.1.5", serial_format="8N2"))
        with self.assertRaisesRegex(RuntimeError, "explicitly report serial format 8N1"):
            _validate_rawburst_info(info_015_bad_format, selected_baud=460800)

    def test_rawburst_017_requires_advertised_raw32_capability(self) -> None:
        info = _parse_info(_info("off", version="0.1.7"))
        _validate_rawburst_info(info, selected_baud=115200)
        missing = _parse_info(_info("off", version="0.1.7", raw32_capable=False))
        with self.assertRaisesRegex(RuntimeError, "must advertise its RAW32 capability"):
            _validate_rawburst_info(missing, selected_baud=115200)

    def test_rawburst_017_keeps_the_cap20_wire_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            fake = FakeSerial(self.payload, rawburst_version="0.1.7")
            receipt = capture_on_serial(
                fake, Path(temp) / "legacy.cap20", channel=1, sample_count=5,
                sample_rate_hz=40_000_000, source_label="CAP20 compatibility")
        self.assertEqual(fake.commands, [b"INFO?\n", b"INIT 1 0\n",
                                         b"CAP20 5\n", b"INFO?\n"])
        self.assertEqual(receipt["encoding"], "cap20-lsb-first-signed-10-bit-A-B")

    def test_raw32_capture_reads_binary_newlines_and_records_full_word_crc(self) -> None:
        payload = b"".join(struct.pack("<I", (upper << 20) | 0x00A0D)
                           for upper in (0x000, 0x003, 0x5AA, 0xA55, 0xFFF))
        self.assertEqual(len(payload), 20)
        self.assertIn(b"\r\n", payload)
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "capture.raw32"
            fake = FakeRaw32Serial(payload)
            receipt = capture_on_serial(
                fake, output, channel=1, sample_count=5,
                sample_rate_hz=40_000_000,
                source_label="owned bounded channel-1 test source",
                capture_encoding="raw32")
            self.assertEqual(output.read_bytes(), payload)
            saved = json.loads(Path(receipt["receipt_file"]).read_text(encoding="utf-8"))
        self.assertEqual(receipt["encoding"], "raw32-le-u32")
        self.assertEqual(receipt["capture_sequence"], 7)
        self.assertEqual(receipt["payload_crc32_expected"],
                         f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}")
        self.assertEqual(receipt["payload_crc32_actual"], receipt["payload_crc32_expected"])
        self.assertEqual(receipt["payload_bytes"], 20)
        self.assertEqual(receipt["capture_end_checks"]["radio_off"], 1)
        self.assertEqual(saved["capture_sequence"], 7)
        self.assertIn(b"RAW32 5\n", fake.commands)
        self.assertNotIn(b"CAP20 5\n", fake.commands)

    def test_rawburst_017_retains_legacy_command_to_capture_counter_bound(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "late.raw32"
            fake = FakeRaw32Serial(self.raw32_payload, command_start_cycles=80_000)
            with self.assertRaisesRegex(ValueError, "command-to-capture-start counter"):
                capture_on_serial(
                    fake, output, channel=1, sample_count=5,
                    sample_rate_hz=40_000_000,
                    source_label="legacy 0.1.7 timing-bound control",
                    capture_encoding="raw32")
            self.assertFalse(output.exists())
        self.assertIn(b"OFF\n", fake.commands)

    def test_raw32_missing_capability_fails_before_receiver_or_capture_command(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            fake = FakeRaw32Serial(self.payload, raw32_capable=False)
            with self.assertRaisesRegex(RuntimeError, "must advertise its RAW32 capability"):
                capture_on_serial(
                    fake, Path(temp) / "capture.raw32", channel=1, sample_count=5,
                    sample_rate_hz=40_000_000, source_label="must fail closed",
                    capture_encoding="raw32")
        self.assertEqual(fake.commands, [b"INFO?\n"])

    def test_raw32_bad_crc_and_malformed_trailer_attempt_receiver_recovery(self) -> None:
        failures = (
            (FakeRaw32Serial(self.raw32_payload, corrupt_crc=True), "CRC-32 mismatch"),
            (FakeRaw32Serial(self.raw32_payload,
                             end=b"RAW32END seq=7 changed=5 outside=0 guard=1 radio_off=1\n"),
             "integrity or post-capture"),
        )
        for fake, message in failures:
            with self.subTest(message=message), tempfile.TemporaryDirectory() as temp:
                with self.assertRaisesRegex((ValueError, RuntimeError), message) as caught:
                    capture_on_serial(
                        fake, Path(temp) / "capture.raw32", channel=1, sample_count=5,
                        sample_rate_hz=40_000_000, source_label="recovery fixture",
                        capture_encoding="raw32", timeout_s=0.01)
                self.assertIn(b"OFF\n", fake.commands)
                self.assertIn(b"INFO?\n", fake.commands)
                self.assertTrue(getattr(caught.exception, "capture_recovery", {})
                                .get("receiver", {}).get("radio_off_verified"))

    def test_raw32_truncated_payload_is_rejected_and_recovers(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            fake = FakeRaw32Serial(self.raw32_payload, truncate_payload=True, end=b"")
            with self.assertRaisesRegex(TimeoutError, "truncated raw burst") as caught:
                capture_on_serial(
                    fake, Path(temp) / "capture.raw32", channel=1, sample_count=5,
                    sample_rate_hz=40_000_000, source_label="truncated fixture",
                    capture_encoding="raw32", timeout_s=0.01)
        self.assertIn(b"OFF\n", fake.commands)
        self.assertTrue(caught.exception.capture_recovery["receiver"]["radio_off_verified"])

    def test_rawburst_rejects_unprofiled_serial_rates(self) -> None:
        with self.assertRaisesRegex(ValueError, "supported rates: 115200, 460800"):
            _validate_serial_baud(921600)
        with patch("sdr8266.rawburst_capture.validate_candidate") as inspect_port:
            with self.assertRaisesRegex(ValueError, "unsupported raw-burst serial baud"):
                capture_port("COM21", Path("unused.cap20"), channel=1,
                             sample_count=5, sample_rate_hz=1.0,
                             source_label="offline rejection", baud=921600)
            inspect_port.assert_not_called()

    def test_emergency_off_command_confirms_centered_radio_off_status(self) -> None:
        fake = FakeSerial(b"", rawburst_version="0.1.7", initial_radio="rx")
        with (patch("sdr8266.rawburst_capture._connect", return_value=nullcontext(fake)),
              patch("sdr8266.rawburst_capture.validate_candidate")):
            status = emergency_rawburst_off("COM21", baud=115200)
        self.assertEqual(fake.commands, [b"INFO?\n", b"OFF\n", b"INFO?\n"])
        self.assertEqual(status["off_ack"], "OFF ok")
        self.assertTrue(status["radio_off_verified"])
        self.assertTrue(status["centered"])

    def test_emergency_off_refuses_unidentified_firmware_before_off_command(self) -> None:
        fake = FakeSerial(b"", rawburst_version="0.1.7",
                          initial_radio="tx", reported_firmware="other-firmware")
        with (patch("sdr8266.rawburst_capture._connect", return_value=nullcontext(fake)),
              patch("sdr8266.rawburst_capture.validate_candidate")):
            with self.assertRaisesRegex(RuntimeError, "refusing receiver OFF"):
                emergency_rawburst_off("COM21", baud=115200)
        self.assertEqual(fake.commands, [b"INFO?\n"])

    def test_rawburst_info_retries_after_a_startup_query_is_missed(self) -> None:
        fake = FakeSerial(self.payload, drop_info_replies=1)
        info = _request_rawburst_info(fake, timeout_s=0.01)
        self.assertEqual(info["version"], "0.1.1")
        self.assertEqual(fake.commands, [b"INFO?\n", b"INFO?\n"])

    def test_capture_requires_identity_and_records_sanitized_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "capture.cap20"
            fake = FakeSerial(self.payload)
            receipt = capture_on_serial(
                fake, output, channel=1, sample_count=5,
                sample_rate_hz=40_000_000, source_label="board-b-owned-fixture")
            self.assertEqual(output.read_bytes(), self.payload)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["payload_bytes"], len(self.payload))
            self.assertFalse(receipt["sample_rate_is_physical_measurement"])
            self.assertEqual(receipt["radio_state_after_capture"], "off")
            self.assertNotIn("chip_id", receipt["device"])
            timing = receipt["transport_timing"]
            self.assertGreaterEqual(timing["payload_complete_ms"], 0.0)
            self.assertGreaterEqual(timing["end_line_complete_ms"],
                                    timing["payload_complete_ms"])
            self.assertGreater(timing["request_to_payload_effective_kbps"], 0.0)
            self.assertIn("not pure UART", timing["scope"])
            self.assertTrue(Path(receipt["receipt_file"]).is_file())
            self.assertEqual(receipt["payload_crc32_expected"],
                             receipt["payload_crc32_actual"])
            self.assertTrue(receipt["capture_integrity_gates"][
                "target_unwritten_and_overrun_error_gates_passed"])
            self.assertEqual(fake.commands, [b"INFO?\n", b"INIT 1 0\n",
                                             b"CAP20 5\n", b"INFO?\n"])

    def test_rawburst_013_records_correct_counter_boundaries(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            receipt = capture_on_serial(
                FakeSerial(self.payload, rawburst_version="0.1.3",
                           command_recognition_to_capture_start_cycles=1536),
                Path(temp) / "capture.cap20", channel=1, sample_count=5,
                sample_rate_hz=40_000_000, source_label="owned-fixture")
        self.assertEqual(receipt["device"]["version"], "0.1.3")
        self.assertEqual(receipt["capture_counter_start_to_done_cpu_cycles"], 4200)
        self.assertEqual(receipt["command_recognition_to_capture_counter_start_cpu_cycles"], 1536)
        self.assertIn("after the armed register read", receipt["capture_counter_start_to_done_scope"])
        self.assertIn("count/arm register setup",
                      receipt["command_recognition_to_capture_counter_start_scope"])

    def test_rawburst_016_requires_and_records_runtime_phy_selector(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            receipt = capture_on_serial(
                FakeSerial(self.payload, rawburst_version="0.1.6"),
                Path(temp) / "capture.cap20", channel=1, sample_count=5,
                sample_rate_hz=40_000_000, source_label="selector telemetry fixture")
        self.assertEqual(receipt["device"]["version"], "0.1.6")
        self.assertEqual(receipt["receiver_phy_xtal_selector_sampled"], 1)
        self.assertFalse(receipt["receiver_requested_offset_helper_called"])
        self.assertIn("phy_xtal_selector_sampled=1", receipt["receiver_pll_offset_init_ack"])
        self.assertEqual(receipt["device"]["phy_xtal_selector_initial_info"], -1)
        self.assertFalse(receipt["device"]["phy_xtal_selector_initial_info_known"])

    def test_rawburst_014_160mhz_records_counter_boundaries(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            receipt = capture_on_serial(
                FakeSerial(self.payload, rawburst_version="0.1.4",
                           command_recognition_to_capture_start_cycles=3072),
                Path(temp) / "capture.cap20", channel=1, sample_count=5,
                sample_rate_hz=40_000_000, source_label="owned-fixture")
        self.assertEqual(receipt["device"]["version"], "0.1.4")
        self.assertEqual(receipt["device"]["cpu_mhz"], 160)
        self.assertEqual(receipt["capture_counter_start_to_done_cpu_cycles"], 4200)
        self.assertEqual(receipt["command_recognition_to_capture_counter_start_cpu_cycles"], 3072)
        self.assertIn("after the armed register read", receipt["capture_counter_start_to_done_scope"])

    def test_rawburst_015_receipt_records_uart_profile_and_source_off_scope(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "capture.cap20"
            receipt = capture_on_serial(
                FakeSerial(self.payload, rawburst_version="0.1.5"), output,
                channel=1, sample_count=5, sample_rate_hz=40_000_000,
                source_label="source-off transport check; no RF stimulus commanded",
                baud=460800, capture_port="COM12")
            saved = json.loads(Path(receipt["receipt_file"]).read_text(encoding="utf-8"))
        for serialized in (receipt, saved):
            self.assertEqual(serialized["capture_port"], "COM12")
            self.assertEqual(serialized["serial_baud"], 460800)
            self.assertEqual(serialized["serial_format"], "8N1")
            self.assertEqual(serialized["serial_baud_validation"], "firmware-reported")
            self.assertEqual(serialized["received_sample_count"], 5)
            self.assertEqual(serialized["payload_crc32_expected"], serialized["payload_crc32_actual"])
            self.assertEqual(serialized["capture_end_checks"], {
                "changed": 5, "outside": 0, "guard": 0, "radio_off": 1,
            })
            self.assertFalse(serialized["source_rf_stimulus_commanded_by_capture_host"])
            self.assertIn("ambient RF presence was not characterized",
                          serialized["source_state_scope"])

    def test_rawburst_015_115200_receipt_records_matched_uart_profile(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            receipt = capture_on_serial(
                FakeSerial(self.payload, rawburst_version="0.1.5", serial_baud=115200),
                Path(temp) / "capture.cap20", channel=1, sample_count=5,
                sample_rate_hz=40_000_000,
                source_label="controlled fixture; no IQ analysis",
                baud=115200)
        self.assertEqual(receipt["device"]["version"], "0.1.5")
        self.assertEqual(receipt["serial_baud"], 115200)
        self.assertEqual(receipt["serial_format"], "8N1")
        self.assertEqual(receipt["serial_baud_validation"], "firmware-reported")

    def test_rawburst_014_rejects_80mhz_info(self) -> None:
        info = _parse_info(_info("off", version="0.1.4").replace(b'"cpu_mhz": 160', b'"cpu_mhz": 80'))
        with self.assertRaisesRegex(RuntimeError, "clock"):
            _validate_rawburst_info(info)

    def test_rawburst_012_receipt_preserves_earlier_counter_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            receipt = capture_on_serial(
                FakeSerial(self.payload, rawburst_version="0.1.2"),
                Path(temp) / "capture.cap20", channel=1, sample_count=5,
                sample_rate_hz=40_000_000, source_label="owned-fixture")
        self.assertEqual(receipt["device"]["version"], "0.1.2")
        self.assertIn("before count/arm/pulse register writes",
                      receipt["capture_counter_start_to_done_scope"])

    def test_controlled_source_callbacks_bracket_the_capture(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            fake = FakeSerial(self.payload)
            events: list[str] = []
            receipt = capture_on_serial(
                fake, Path(temp) / "capture.cap20", channel=1, sample_count=5,
                sample_rate_hz=40_000_000, source_label="board-b-owned-fixture",
                source_start=lambda: events.append("start") or {"ack": "started"},
                source_capture_guard=lambda: events.append("guard") or {
                    "tx_active_readback": True,
                    "tone_gate_register_readback": True,
                    "remaining_us_lower_bound_at_host_reply": 5000,
                    "_host_reply_monotonic_ns": time.perf_counter_ns(),
                },
                source_finish=lambda: events.append("finish") or {"ack": "stopped"},
                source_abort=lambda: events.append("abort"),
                receiver_pll_offset_units=12)
            self.assertEqual(events, ["start", "guard", "finish"])
            self.assertEqual(receipt["source_control"]["start"]["ack"], "started")
            self.assertEqual(receipt["source_control"]["finish"]["ack"], "stopped")
            self.assertTrue(receipt["source_control"]["capture_gate_check"][
                "tone_gate_register_readback"])
            self.assertNotIn("_host_reply_monotonic_ns",
                             receipt["source_control"]["capture_gate_check"])
            self.assertGreaterEqual(receipt["source_control"]["capture_timing"][
                "gate_readback_reply_to_cap20_write_ms"], 0.0)
            self.assertIn(b"CAP20 5\n", fake.commands)
            self.assertEqual(receipt["receiver_pll_offset_units_requested"], 12)
            self.assertTrue(receipt["receiver_pll_center_restore_issued"])
            self.assertFalse(receipt["receiver_pll_offset_hardware_readback"])

    def test_receiver_prepare_hook_runs_after_init_before_source_start(self) -> None:
        events: list[str] = []
        with tempfile.TemporaryDirectory() as temp:
            fake = FakeSerial(self.payload)
            receipt = capture_on_serial(
                fake, Path(temp) / "prepared.cap20", channel=1, sample_count=5,
                sample_rate_hz=40_000_000, source_label="prepared fixture",
                receiver_prepare=lambda: events.append("prepare") or {
                    "result": "READY", "sequence": 7, "nonce": "1234ABCD"},
                source_start=lambda: events.append("start") or {"ack": "started"})
        self.assertEqual(events, ["prepare", "start"])
        self.assertLess(fake.commands.index(b"INIT 1 0\n"), fake.commands.index(b"CAP20 5\n"))
        self.assertEqual(receipt["receiver_preparation"]["sequence"], 7)
        self.assertEqual(receipt["source_control"]["receiver_prepare"]["nonce"], "1234ABCD")

    def test_post_capture_source_check_is_written_with_the_capture_receipt(self) -> None:
        raw32_payload = struct.pack("<5I", 1, 2, 3, 4, 5)
        with tempfile.TemporaryDirectory() as temp:
            receipt = capture_on_serial(
                FakeRaw32Serial(raw32_payload),
                Path(temp) / "post-check.raw32", channel=1, sample_count=5,
                sample_rate_hz=40_000_000, source_label="status-check fixture",
                capture_encoding="raw32",
                source_post_capture_check=lambda: {
                    "result": "PASS", "radio_off_verified": True,
                    "firmware": {"radio": "off"},
                })
            saved = json.loads(Path(receipt["receipt_file"]).read_text(encoding="utf-8"))
        self.assertEqual(receipt["source_post_capture_status"]["result"], "PASS")
        self.assertEqual(saved["source_post_capture_status"]["firmware"]["radio"], "off")

    def test_receiver_prepare_record_is_attached_to_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            fake = FakeSerial(self.payload)
            with self.assertRaisesRegex(RuntimeError, "gate readback failed") as caught:
                capture_on_serial(
                    fake, Path(temp) / "prepared-failure.cap20", channel=1,
                    sample_count=5, sample_rate_hz=40_000_000,
                    source_label="prepared failure fixture",
                    receiver_prepare=lambda: {"result": "READY", "sequence": 9},
                    source_start=lambda: {"ack": "started"},
                    source_capture_guard=lambda: (_ for _ in ()).throw(
                        RuntimeError("gate readback failed")),
                    source_abort=lambda: {"radio_off_verified": True})
        self.assertEqual(caught.exception.capture_recovery["receiver_preparation"],
                         {"result": "READY", "sequence": 9})

    def test_source_can_stop_after_data_header_before_payload_drain(self) -> None:
        events: list[str] = []

        class TrackingFakeSerial(FakeSerial):
            def read(inner_self, size: int = 1) -> bytes:
                if "payload-read" not in events:
                    events.append("payload-read")
                return super().read(size)

        with tempfile.TemporaryDirectory() as temp:
            fake = TrackingFakeSerial(self.payload)
            def finish_source() -> dict[str, Any]:
                now_ns = time.perf_counter_ns()
                events.append("stop")
                return {
                    "ack": "stopped",
                    "_host_stop_request_monotonic_ns": now_ns - 10_000,
                    "_host_stop_ack_received_monotonic_ns": now_ns,
                }

            receipt = capture_on_serial(
                fake, Path(temp) / "capture.cap20", channel=1, sample_count=5,
                sample_rate_hz=40_000_000, source_label="owned-source",
                source_start=lambda: events.append("start") or {"ack": "started"},
                source_capture_guard=lambda: events.append("guard") or {
                    "tx_active_readback": True,
                    "tone_gate_register_readback": True,
                    "_host_reply_monotonic_ns": time.perf_counter_ns(),
                },
                source_finish=finish_source,
                source_finish_after_data_header=True)
        self.assertLess(events.index("stop"), events.index("payload-read"))
        timing = receipt["source_control"]["capture_timing"]
        self.assertTrue(timing["source_finish_after_data_header"])
        self.assertGreaterEqual(timing["data_header_to_source_stop_command_write_ms"], 0.0)
        self.assertGreaterEqual(timing["data_header_to_source_stop_ack_received_ms"], 0.0)
        self.assertGreaterEqual(timing["data_header_to_source_stop_complete_ms"], 0.0)
        self.assertNotIn("_host_stop_ack_received_monotonic_ns",
                         receipt["source_control"]["finish"])

    def test_fixed_ook_peer_checks_off_and_on_symbols_and_stops_safely(self) -> None:
        for symbol_index, expected_gate in ((0, 0), (1, 1)):
            with self.subTest(symbol_index=symbol_index):
                fake = FakeAskFrameSerial(6, symbol_index=symbol_index)
                peer = FixedAskFramePeer(fake, 6, symbol_index=symbol_index)
                initial = peer.preflight()
                self.assertEqual(initial["version"], "0.1.19")
                started = peer.start()
                self.assertEqual(started["target_symbol_gate_expected"], expected_gate)
                self.assertIn(b"TX START ASK_FRAME\n", fake.commands)
                self.assertIn(b"TX ARM LOW_POWER_ISM_2412 OFFSET 6\n", fake.commands)
                gate = peer.verify_capture_gate()
                self.assertEqual(gate["pattern_symbol_index"], symbol_index)
                self.assertEqual(gate["pattern_gate_expected"], expected_gate)
                self.assertEqual(gate["ask_code_readback"], 63)
                stopped = peer.finish()
                self.assertTrue(stopped["shutdown_checks_passed"])
                self.assertTrue(stopped["pll_offset_center_restore_verified"])
                self.assertGreater(stopped["_host_stop_ack_received_monotonic_ns"],
                                   stopped["_host_stop_request_monotonic_ns"])
                self.assertIn(b"TX STOP\n", fake.commands)

    def test_fixed_ook_peer_rejects_wrong_symbol_and_unsafe_offset_restore(self) -> None:
        fake = FakeAskFrameSerial(symbol_index=1, gate_line=b"TG 1 0 1 27000 63\n")
        peer = FixedAskFramePeer(fake, symbol_index=1)
        peer.preflight()
        peer.start()
        with self.assertRaisesRegex(RuntimeError, "expected bounded symbol"):
            peer.verify_capture_gate()

        fake = FakeAskFrameSerial(6, symbol_index=1, restore_offset=False)
        peer = FixedAskFramePeer(fake, 6, symbol_index=1)
        peer.preflight()
        peer.start()
        with self.assertRaisesRegex(RuntimeError, "operator stop"):
            peer.finish()

    def test_fixed_ask_level_peer_checks_both_levels_with_gate_on(self) -> None:
        for symbol_index, expected_ask in ((0, 63), (1, 32)):
            with self.subTest(symbol_index=symbol_index):
                fake = FakeAskFrameSerial(
                    6, symbol_index=symbol_index, signal_mode="ask-level")
                peer = FixedAskFramePeer(
                    fake, 6, symbol_index=symbol_index, signal_mode="ask-level")
                peer.preflight()
                started = peer.start()
                self.assertIn(b"TX START ASK_LEVEL_FRAME\n", fake.commands)
                self.assertIn("ASK-level", started["requested_profile"])
                gate = peer.verify_capture_gate()
                self.assertEqual(gate["pattern_mode"], "fixed-ask-level-frame")
                self.assertEqual(gate["pattern_gate_expected"], 1)
                self.assertEqual(gate["ask_code_readback"], expected_ask)
                stopped = peer.finish()
                self.assertTrue(stopped["shutdown_checks_passed"])

    def test_fixed_ask_level_peer_rejects_wrong_level_readback(self) -> None:
        fake = FakeAskFrameSerial(
            symbol_index=1, signal_mode="ask-level",
            gate_line=b"TG 1 1 1 27000 63\n")
        peer = FixedAskFramePeer(fake, symbol_index=1, signal_mode="ask-level")
        peer.preflight()
        peer.start()
        with self.assertRaisesRegex(RuntimeError, "expected bounded symbol"):
            peer.verify_capture_gate()

    def test_fixed_ook_abort_requests_estop_and_checks_radio_off(self) -> None:
        fake = FakeAskFrameSerial(6, symbol_index=1)
        peer = FixedAskFramePeer(fake, 6, symbol_index=1)
        peer.preflight()
        peer.start()
        result = peer.abort()
        self.assertIn(b"TX ESTOP\n", fake.commands)
        self.assertTrue(result["radio_off_verified"])
        self.assertTrue(result["pll_offset_center_restore_verified"])

    def test_receiver_offset_requires_controlled_source_or_explicit_off_control(self) -> None:
        fake = FakeSerial(self.payload)
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "requires a controlled TX source"):
                capture_on_serial(
                    fake, Path(temp) / "capture.cap20", channel=1, sample_count=5,
                    sample_rate_hz=40_000_000, source_label="owned-source",
                    receiver_pll_offset_units=-12)

            receipt = capture_on_serial(
                FakeSerial(self.payload), Path(temp) / "source-off.cap20", channel=1,
                sample_count=5, sample_rate_hz=40_000_000,
                source_label="verified source-off control",
                receiver_pll_offset_units=12, source_off_control=True)

        self.assertTrue(receipt["source_off_control"])
        self.assertFalse(receipt["source_rf_stimulus_commanded_by_capture_host"])
        self.assertNotIn("source_control", receipt)
        self.assertIn("independent transmitter status is linked", receipt["source_state_scope"])
        self.assertTrue(receipt["receiver_pll_center_restore_issued"])

    def test_source_off_control_cannot_start_or_open_a_source(self) -> None:
        fake = FakeSerial(self.payload)
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "cannot start a controlled source"):
                capture_on_serial(
                    fake, Path(temp) / "capture.cap20", channel=1, sample_count=5,
                    sample_rate_hz=40_000_000, source_label="invalid source-off control",
                    source_start=lambda: {"ack": "started"}, source_off_control=True)

            with patch("sdr8266.rawburst_capture.validate_candidate"), \
                    patch("sdr8266.rawburst_capture._connect") as connect:
                connect.return_value.__enter__.return_value = FakeSerial(self.payload)
                with self.assertRaisesRegex(ValueError, "cannot be combined with --source-port"):
                    capture_port(
                        "COM21", Path(temp) / "invalid.cap20", channel=1,
                        sample_count=5, sample_rate_hz=40_000_000,
                        source_label="invalid source-off control", source_port="COM24",
                        receiver_pll_offset_units=12, source_off_control=True)
                connect.assert_not_called()

    def test_capture_port_applies_receiver_offset_without_opening_off_source(self) -> None:
        fake = FakeSerial(self.payload)
        with tempfile.TemporaryDirectory() as temp:
            with patch("sdr8266.rawburst_capture.validate_candidate"), \
                    patch("sdr8266.rawburst_capture._connect") as connect:
                connect.return_value.__enter__.return_value = fake
                receipt = capture_port(
                    "COM21", Path(temp) / "source-off.cap20", channel=1,
                    sample_count=5, sample_rate_hz=40_000_000,
                    source_label="verified source-off control", baud=115200,
                    receiver_pll_offset_units=12, source_off_control=True)
                self.assertEqual(connect.call_count, 1)
                self.assertEqual(connect.call_args.args[0], "COM21")
        self.assertTrue(receipt["source_off_control"])
        self.assertEqual(receipt["receiver_pll_offset_units_requested"], 12)
        self.assertIn(b"INIT 1 12\n", fake.commands)

    def test_receiver_offset_fails_closed_without_center_restore_issuance(self) -> None:
        fake = FakeSerial(self.payload, restore_rx_pll=False)
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(RuntimeError, "RX PLL state"):
                capture_on_serial(
                    fake, Path(temp) / "capture.cap20", channel=1, sample_count=5,
                    sample_rate_hz=40_000_000, source_label="owned-source",
                    source_start=lambda: {"ack": "started"},
                    receiver_pll_offset_units=12)
            self.assertIn(b"OFF\n", fake.commands)

    def test_offset_capture_window_requires_center_restore_readback(self) -> None:
        fake = FakeToneburstSerial(-12)
        peer = FixedToneburstPeer(fake, -12)
        peer.preflight()
        started = peer.start()
        self.assertIn(b"TX ARM LOW_POWER_ISM_2412 OFFSET -12\n", fake.commands)
        self.assertIn(b"TX START RAWBURST_WINDOW\n", fake.commands)
        self.assertEqual(started["source_pll_offset_units_requested"], -12)
        finished = peer.finish()
        self.assertTrue(finished["pll_offset_center_restore_verified"])

    def test_fixed_toneburst_peer_records_tx_020_runtime_phy_selector(self) -> None:
        fake = FakeToneburstSerial(-6, version="0.1.20", phy_xtal_selector=2)
        peer = FixedToneburstPeer(fake, -6)
        self.assertEqual(peer.preflight()["version"], "0.1.20")
        started = peer.start()
        self.assertEqual(started["phy_xtal_selector_sampled"], 2)
        self.assertTrue(started["requested_offset_helper_called"])
        self.assertIn(b"TX START RAWBURST_WINDOW\n", fake.commands)

    def test_fixed_toneburst_peer_fails_before_start_without_tx_020_selector(self) -> None:
        fake = FakeToneburstSerial(6, version="0.1.20", phy_xtal_selector=None)
        peer = FixedToneburstPeer(fake, 6)
        peer.preflight()
        with self.assertRaisesRegex(RuntimeError, "PHY crystal selector"):
            peer.start()
        self.assertNotIn(b"TX START RAWBURST_WINDOW\n", fake.commands)

    def test_capture_window_gate_readback_passes_with_active_pulse_margin(self) -> None:
        fake = FakeToneburstSerial(-12)
        peer = FixedToneburstPeer(fake, -12)
        peer.preflight()
        peer.start()
        guard = peer.verify_capture_gate()
        self.assertTrue(guard["tx_active_readback"])
        self.assertTrue(guard["tone_gate_register_readback"])
        self.assertEqual(guard["pulse_index"], 0)
        self.assertEqual(guard["remaining_us_at_firmware_readback"], 28000)
        self.assertGreaterEqual(
            guard["remaining_us_lower_bound_at_host_reply"],
            MIN_SOURCE_GATE_MARGIN_AT_CAP20_WRITE_US,
        )
        self.assertGreater(guard["_host_reply_monotonic_ns"], 0)
        self.assertTrue(peer.finish()["shutdown_checks_passed"])

    def test_capture_window_gate_readback_rejects_stale_or_inactive_states(self) -> None:
        for gate_line in (b"TG 0 1 0 28000\n", b"TG 1 0 0 28000\n",
                          b"TG 1 1 1 28000\n", b"TG 1 1 0 1000\n"):
            with self.subTest(gate_line=gate_line):
                fake = FakeToneburstSerial(0, gate_line=gate_line)
                peer = FixedToneburstPeer(fake)
                peer.preflight()
                peer.start()
                with self.assertRaisesRegex(RuntimeError, "active-pulse capture margin"):
                    peer.verify_capture_gate()

    def test_capture_window_gate_rejects_unexpected_or_malformed_lines(self) -> None:
        class NoisyToneburstSerial(FakeToneburstSerial):
            def write(self, data: bytes) -> int:
                result = super().write(data)
                if data == b"TX GATE?\n":
                    self.buffer[:0] = b"DEBUG unexpected\n"
                return result

        fake = NoisyToneburstSerial(0)
        peer = FixedToneburstPeer(fake)
        peer.preflight()
        peer.start()
        with self.assertRaisesRegex(RuntimeError, "unexpected toneburst"):
            peer.verify_capture_gate()
        self.assertTrue(peer.abort()["radio_off_verified"])

        malformed = FakeToneburstSerial(0, stop_before_gate=True)
        peer = FixedToneburstPeer(malformed)
        peer.preflight()
        peer.start()
        malformed.pending_stop = b"TX_STOPPED\n"
        with self.assertRaisesRegex(RuntimeError, "malformed toneburst stop"):
            peer.verify_capture_gate()

    def test_capture_gate_preserves_a_natural_stop_that_arrives_before_tg(self) -> None:
        fake = FakeToneburstSerial(
            0, gate_line=b"TG 0 0 0 0\n", stop_before_gate=True)
        peer = FixedToneburstPeer(fake)
        peer.preflight()
        peer.start()
        reset_count = fake.reset_input_buffer_calls
        with self.assertRaisesRegex(RuntimeError, "source stopped"):
            peer.verify_capture_gate()
        result = peer.abort()
        self.assertTrue(result["radio_off_verified"])
        self.assertTrue(result["abort_stop_ack"].startswith(
            "TX_STOPPED reason=rawburst-window-complete"))
        self.assertNotIn(b"TX ESTOP\n", fake.commands)
        # The only reset after the gate query comes from final INFO after the
        # cached stop line has already been consumed and recorded.
        self.assertEqual(fake.reset_input_buffer_calls, reset_count + 1)
        self.assertIn(b"INFO\n", fake.commands)

    def test_capture_guard_failure_requests_receiver_off_and_source_abort(self) -> None:
        fake = FakeSerial(self.payload)
        aborted: list[bool] = []
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(RuntimeError, "gate readback failed") as caught:
                capture_on_serial(
                    fake, Path(temp) / "capture.cap20", channel=1,
                    sample_count=5, sample_rate_hz=40_000_000,
                    source_label="owned-source",
                    source_start=lambda: {"ack": "started"},
                    source_capture_guard=lambda: (_ for _ in ()).throw(
                        RuntimeError("gate readback failed")),
                    source_abort=lambda: aborted.append(True) or {
                        "radio_off_verified": True,
                        "pll_offset_center_restore_verified": True,
                    },
                    receiver_pll_offset_units=12)
        self.assertIn(b"OFF\n", fake.commands)
        self.assertIn(b"INFO?\n", fake.commands)
        self.assertEqual(aborted, [True])
        self.assertNotIn(b"CAP20 5\n", fake.commands)
        recovery = caught.exception.capture_recovery
        self.assertTrue(recovery["receiver"]["radio_off_verified"])
        self.assertTrue(recovery["receiver"]["pll_center_verified"])
        self.assertTrue(recovery["source"]["radio_off_verified"])

    def test_keyboard_interrupt_during_capture_runs_receiver_and_source_recovery(self) -> None:
        fake = FakeSerial(self.payload)
        aborted: list[bool] = []
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(KeyboardInterrupt) as caught:
                capture_on_serial(
                    fake, Path(temp) / "capture.cap20", channel=1,
                    sample_count=5, sample_rate_hz=40_000_000,
                    source_label="owned-source",
                    source_start=lambda: {"ack": "started"},
                    source_capture_guard=lambda: (_ for _ in ()).throw(KeyboardInterrupt()),
                    source_abort=lambda: aborted.append(True) or {
                        "radio_off_verified": True,
                        "pll_offset_center_restore_verified": True,
                    })
        self.assertIn(b"OFF\n", fake.commands)
        self.assertIn(b"INFO?\n", fake.commands)
        self.assertNotIn(b"CAP20 5\n", fake.commands)
        self.assertEqual(aborted, [True])
        self.assertTrue(caught.exception.capture_recovery["receiver"]["radio_off_verified"])
        self.assertTrue(caught.exception.capture_recovery["source"]["radio_off_verified"])

    def test_offset_toneburst_fails_closed_without_center_restore(self) -> None:
        fake = FakeToneburstSerial(12, restore_offset=False)
        peer = FixedToneburstPeer(fake, 12)
        peer.preflight()
        peer.start()
        with self.assertRaisesRegex(RuntimeError, "shutdown"):
            peer.finish()

    def test_rejects_crc_damage_and_requests_off(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            fake = FakeSerial(self.payload, corrupt_crc=True)
            aborted: list[bool] = []
            with self.assertRaisesRegex(ValueError, "CRC-32"):
                capture_on_serial(
                    fake, Path(temp) / "capture.cap20", channel=1,
                    sample_count=5, sample_rate_hz=40_000_000,
                    source_label="owned-source",
                    source_abort=lambda: aborted.append(True))
            self.assertIn(b"OFF\n", fake.commands)
            self.assertEqual(aborted, [True])

    def test_rejects_guard_damage(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            fake = FakeSerial(
                self.payload, end=b"END seq=7 changed=5 outside=0 guard=1 radio_off=1\n")
            with self.assertRaisesRegex(RuntimeError, "integrity"):
                capture_on_serial(
                    fake, Path(temp) / "capture.cap20", channel=1,
                    sample_count=5, sample_rate_hz=40_000_000,
                    source_label="owned-source")
            self.assertIn(b"OFF\n", fake.commands)

    def test_rejects_non_radio_off_or_wrong_firmware(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            fake = FakeSerial(self.payload)
            fake.buffer.clear()
            fake.write = lambda data: (fake.buffer.extend(_info("rx-idle")) or len(data))
            with self.assertRaisesRegex(RuntimeError, "radio off"):
                capture_on_serial(
                    fake, Path(temp) / "capture.cap20", channel=1,
                    sample_count=5, sample_rate_hz=40_000_000,
                    source_label="owned-source")

    def test_nonzero_tx_offset_requires_controlled_source_callback(self) -> None:
        fake = FakeSerial(self.payload)
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "requires a controlled TX source"):
                capture_on_serial(
                    fake, Path(temp) / "capture.cap20", channel=1, sample_count=5,
                    sample_rate_hz=40_000_000, source_label="owned-source",
                    source_pll_offset_units=1)


if __name__ == "__main__":
    unittest.main()

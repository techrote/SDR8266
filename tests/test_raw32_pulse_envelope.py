from __future__ import annotations

import sys
import struct
import tempfile
import time
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266 import raw32_pulse_envelope as envelope


class FakeTxLinePort:
    def __init__(self, response: bytes) -> None:
        self.responses = response.splitlines(keepends=True)
        self.pending = bytearray()
        self.commands: list[bytes] = []
        self.timeout = 0.25

    def write(self, data: bytes) -> int:
        self.commands.append(data)
        return len(data)

    def flush(self) -> None:
        pass

    def readline(self) -> bytes:
        return self.responses.pop(0) if self.responses else b""

    def read(self, size: int) -> bytes:
        if not self.pending and self.responses:
            self.pending.extend(self.responses.pop(0))
        result = bytes(self.pending[:size])
        del self.pending[:size]
        return result


class FakeTxSerial:
    def __init__(self, *, start_delay_s: float = 0.0) -> None:
        self.lines: list[bytes] = []
        self.text = bytearray()
        self.binary = bytearray()
        self.commands: list[bytes] = []
        self.timeout: float | None = 0.25
        self.start_delay_s = start_delay_s
        self.clock_offset_us = 123_000
        self.epoch_us: int | None = None
        self.info = {
            "type": "info", "firmware": envelope.TX_FIRMWARE,
            "version": envelope.TX_VERSION, "protocol": 1,
            "chip": "ESP8266EX", "capabilities": "fixed-toneburst",
            "radio": "off", "channel": 0, "center_mhz": 0,
            "tx_pll_offset_units": 0, "shutdown_checks_passed": True,
            "tone_gate_off_readback": True, "pbus_teardown_ok": True,
            "manual_mode_off_readback": True, "wifi_off_readback": True,
            "tx_clock_disable_issued": True, "tx_clock_readback": False,
        }

    def reset_input_buffer(self) -> None:
        self.lines.clear()
        self.text.clear()
        self.binary.clear()

    def write(self, payload: bytes) -> int:
        self.commands.append(payload)
        if payload == b"INFO\n":
            import json
            self.lines.append((json.dumps(self.info) + "\r\n").encode())
        elif payload == b"TX SYNC\n":
            device_us = (time.perf_counter_ns() // 1_000 +
                         self.clock_offset_us) & 0xFFFFFFFF
            self.binary.extend(b"T" + struct.pack("<II", device_us, device_us))
        elif payload == envelope.TX_ARM:
            self.lines.append(
                b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
                b"arm_ms=5000 radio=armed tx_clock_disable_issued=1 "
                b"tx_clock_readback_available=false "
                b"arm_tone_register_readback=0x00030400 "
                b"arm_tone_gate_off_readback=1 phy_xtal_selector_sampled=1 "
                b"requested_offset_helper_called=false\r\n")
        elif payload == envelope.TX_START:
            self.epoch_us = (time.perf_counter_ns() // 1_000 +
                             self.clock_offset_us + 3_000) & 0xFFFFFFFF
            if self.start_delay_s:
                time.sleep(self.start_delay_s)
            edges = ",".join(
                f"{1 if index % 2 == 0 else 0}:{offset}:{offset + 2}"
                for index, offset in enumerate(range(0, 80_000, 10_000)))
            self.lines.extend([
                b"TX_BURST_ACK profile=4x10ms gate=off\r\n",
                b"TX_BURST_STARTED profile=4x10ms gate_on_readback=1\r\n",
                b"TX_STOPPED reason=pattern-complete radio=off "
                b"shutdown_checks_passed=1 gate_off_readback=1 pbus_teardown_ok=1 "
                b"manual_mode_off_readback=1 wifi_off_readback=1 "
                b"tx_clock_disable_issued=1 tx_clock_readback=false "
                b"previous_active=1 previous_gate_active=0 tx_mode=toneburst\r\n",
                (f"TX_BURST_TIMING clock=micros_gate_readback epoch_us={self.epoch_us:08X} "
                 f"radio_off=1 trace_complete=1 edge_count=8 expected_count=8 overflow=0 "
                 f"max_lateness_us=2 edges_us={edges}\r\n").encode(),
            ])
        elif payload == envelope.TX_ESTOP:
            self.info["radio"] = "off"
            self.info["channel"] = 0
            self.info["center_mhz"] = 0
            self.lines.append(
                b"TX_STOPPED reason=emergency-stop radio=off "
                b"shutdown_checks_passed=1 gate_off_readback=1 pbus_teardown_ok=1 "
                b"manual_mode_off_readback=1 wifi_off_readback=1 "
                b"tx_clock_disable_issued=1 tx_clock_readback=false "
                b"previous_active=0 previous_gate_active=0 tx_mode=none\r\n")
        return len(payload)

    def flush(self) -> None:
        pass

    def readline(self) -> bytes:
        return self.lines.pop(0) if self.lines else b""

    def read(self, size: int) -> bytes:
        if not self.text and self.lines:
            self.text.extend(self.lines.pop(0))
        if self.text:
            result = bytes(self.text[:size])
            del self.text[:size]
            return result
        result = bytes(self.binary[:size])
        del self.binary[:size]
        return result


class FakeReceiverSerial:
    def __init__(self) -> None:
        self.lines: list[bytes] = []
        self.binary = bytearray()
        self.commands: list[bytes] = []
        self.clock_offset_us = 456_000
        self.info = {
            "type": "info", "firmware": "sdr8266-rawburst",
            "version": "BANK32-0.1.1", "chip": "ESP8266EX",
            "flash_bytes": 4_194_304, "cpu_mhz": 80,
            "serial_baud": 115200, "serial_format": "8N1",
            "map_safe": True, "heap_free": 20_000,
            "rx_pll_offset_units": 0,
            "rx_pll_offset_readback_available": False,
            "encoding": "CAP20-LSB20-S10", "raw32_capable": True,
            "raw32_encoding": "raw32-le-u32", "max_samples": 2048,
            "raw32_bank_capable": True, "raw32_bank_rows": 32,
            "raw32_bank_samples_per_row": 64,
            "raw32_bank_first_us": 1000,
            "raw32_bank_period_us": 3000,
            "raw32_bank_metadata_bytes": 640,
            "raw32_bank_time_sync": True,
            "radio": "off", "channel": 0, "center_mhz": 0,
        }

    def reset_input_buffer(self) -> None:
        self.lines.clear()
        self.binary.clear()

    def write(self, payload: bytes) -> int:
        import json
        self.commands.append(payload)
        if payload == b"INFO?\n":
            self.lines.append((b"INFO " + json.dumps(self.info).encode() + b"\r\n"))
        elif payload == b"SYNC\n":
            device_us = (time.perf_counter_ns() // 1_000 +
                         self.clock_offset_us) & 0xFFFFFFFF
            self.binary.extend(b"R" + struct.pack("<II", device_us, device_us))
        return len(payload)

    def flush(self) -> None:
        pass

    def readline(self) -> bytes:
        return self.lines.pop(0) if self.lines else b""

    def read(self, size: int) -> bytes:
        result = bytes(self.binary[:size])
        del self.binary[:size]
        return result


class Raw32PulseEnvelopeTests(unittest.TestCase):
    def test_schedule_is_seeded_balanced_and_interleaves_receiver_at_block_boundaries(self) -> None:
        schedule = envelope.make_schedule(20261201)
        self.assertEqual(schedule, envelope.make_schedule(20261201))
        self.assertEqual(len(schedule), 24)
        self.assertEqual([item["bank_index"] for item in schedule], list(range(1, 25)))
        self.assertNotEqual(schedule[5]["receiver"], schedule[6]["receiver"])

        counts = {
            (receiver, condition): sum(
                item["receiver"] == receiver and item["condition"] == condition
                for item in schedule)
            for receiver in ("A", "C") for condition in envelope.CONDITIONS
        }
        self.assertEqual(set(counts.values()), {4})
        for block in range(1, 5):
            current = [item for item in schedule if item["block"] == block]
            self.assertEqual(len(current), 6)
            self.assertEqual({(item["receiver"], item["condition"]) for item in current},
                             {(rx, condition) for rx in ("A", "C")
                              for condition in envelope.CONDITIONS})

    def test_active_bank_requires_an_explicit_operator_flag_before_serial_lookup(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "active.raw32"
            with patch.object(envelope, "validate_candidate_fingerprint",
                              side_effect=AssertionError("serial lookup must not occur")):
                with self.assertRaisesRegex(PermissionError, "explicit operator TX flag"):
                    envelope.capture_raw32_pulse_envelope_bank(
                        "COM21", "COM24", output, receiver_alias="A", source_alias="B",
                        receiver_usb_identity_sha256="A" * 64,
                        source_usb_identity_sha256="B" * 64,
                        condition="bounded-active", operator_enabled_tx=False)

    def test_arm_ack_checks_fixed_gate_off_preparation(self) -> None:
        ack = (
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
            b"arm_ms=5000 radio=armed tx_clock_disable_issued=1 "
            b"tx_clock_readback_available=false arm_tone_register_readback=0x00030400 "
            b"arm_tone_gate_off_readback=1 phy_xtal_selector_sampled=1 "
            b"requested_offset_helper_called=false\r\n"
        )
        port = FakeTxLinePort(ack)
        control: dict[str, object] = {}
        envelope._arm(port, control)
        self.assertEqual(port.commands, [envelope.TX_ARM])
        self.assertTrue(control["arm_verified"])
        self.assertIn("arm_tone_gate_off_readback=1", str(control["arm_response"]))

    def test_start_requires_post_gate_register_readback_ack(self) -> None:
        ack = (b"TX_BURST_ACK profile=4x10ms gate=off\r\n"
               b"TX_BURST_STARTED profile=4x10ms gate_on_readback=1\r\n")
        port = FakeTxLinePort(ack)
        control: dict[str, object] = {}
        envelope._start(port, control)
        self.assertEqual(port.commands, [envelope.TX_START])
        self.assertEqual(control["pre_gate_ack_wire_bytes"], 38)
        self.assertTrue(control["gate_on_readback_acknowledged"])
        self.assertEqual(
            control["gate_on_ack_wire_bytes"],
            len(b"TX_BURST_STARTED profile=4x10ms gate_on_readback=1\r\n"))
        self.assertNotIn("start_verified", control)

    def test_shutdown_readback_requires_every_independent_off_gate(self) -> None:
        passed, fields = envelope._safe_stop_line(
            "TX_STOPPED reason=pattern-complete radio=off shutdown_checks_passed=1 "
            "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
            "previous_active=1 previous_gate_active=0 tx_mode=toneburst")
        self.assertTrue(passed)
        self.assertEqual(fields["reason"], "pattern-complete")
        passed, _ = envelope._safe_stop_line(
            "TX_STOPPED reason=pattern-complete radio=off shutdown_checks_passed=1 "
            "gate_off_readback=0 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false")
        self.assertFalse(passed)

    def test_dual_serial_bank_starts_tx_after_receiver_bankstart(self) -> None:
        events: list[str] = []
        source = FakeTxSerial()
        receiver = FakeReceiverSerial()

        def fake_bank_capture(_receiver, output, **kwargs):
            events.append("BANKREADY")
            kwargs["before_go"]({"nonce": "A1B2C3D4"}, time.perf_counter_ns())
            events.append("TX ARM")
            kwargs["before_go_write"]({"nonce": "A1B2C3D4"},
                                       time.perf_counter_ns())
            events.append("BANK GO")
            events.append("BANKSTART")
            bankstart_ns = time.perf_counter_ns()
            receiver_epoch_us = (bankstart_ns // 1_000 +
                                 receiver.clock_offset_us) & 0xFFFFFFFF
            try:
                kwargs["after_start"]({"first_us": 1000, "period_us": 3000},
                                      bankstart_ns)
            except Exception as exc:
                kwargs["on_failure"](exc)
                raise
            events.append("TX START after BANKSTART")
            time.sleep(0.095)
            return {
                "result": "PASS", "radio_off_verified": True,
                "end": {"epoch_us": receiver_epoch_us},
                "receipt_file": str(output.with_suffix(".bank.json")),
            }

        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "bank.raw32"
            with patch.object(envelope, "validate_candidate_fingerprint"), \
                    patch("sdr8266.rawburst_capture._connect",
                          side_effect=lambda port, *_a, **_k:
                          nullcontext(source if port == "COM24" else receiver)), \
                    patch.object(envelope, "capture_raw32_bank_on_serial",
                                 side_effect=fake_bank_capture):
                receipt = envelope.capture_raw32_pulse_envelope_bank(
                    "COM21", "COM24", output, receiver_alias="A", source_alias="B",
                    receiver_usb_identity_sha256="A" * 64,
                    source_usb_identity_sha256="B" * 64,
                    condition="bounded-active", operator_enabled_tx=True)

        self.assertEqual(events, ["BANKREADY", "TX ARM", "BANK GO", "BANKSTART",
                                  "TX START after BANKSTART"])
        self.assertLess(source.commands.index(envelope.TX_ARM),
                        source.commands.index(envelope.TX_START))
        self.assertLess(events.index("TX ARM"), events.index("BANK GO"))
        self.assertLess(events.index("BANKSTART"), events.index("TX START after BANKSTART"))
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["source_control_result"], "PASS")
        self.assertTrue(receipt["source_control"]["radio_off_verified"])
        self.assertEqual(receipt["source_control"]["host_bankstart_to_gate_ack_gate"], "PASS")
        self.assertLessEqual(
            receipt["source_control"]["host_bankstart_to_gate_ack_ms"],
            envelope.MAX_BANKSTART_TO_GATE_ACK_MS)
        self.assertGreaterEqual(
            receipt["source_control"]["start_command_write_start_monotonic_ns"],
            receipt["source_control"]["receiver_bankstart_line_received_monotonic_ns"] +
            2_000_000)

    def test_late_bankstart_to_gate_ack_stops_source_and_fails_the_bank(self) -> None:
        source = FakeTxSerial(start_delay_s=0.02)
        receiver = FakeReceiverSerial()
        events: list[str] = []

        def fake_bank_capture(_receiver, _output, **kwargs):
            kwargs["before_go"]({"nonce": "A1B2C3D4"}, time.perf_counter_ns())
            kwargs["before_go_write"]({"nonce": "A1B2C3D4"}, time.perf_counter_ns())
            events.append("BANK GO")
            events.append("BANKSTART")
            bankstart_ns = time.perf_counter_ns()
            try:
                kwargs["after_start"]({"first_us": 1000, "period_us": 3000},
                                      bankstart_ns)
            except Exception as exc:
                kwargs["on_failure"](exc)
                raise

        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "late.raw32"
            with patch.object(envelope, "validate_candidate_fingerprint"), \
                    patch("sdr8266.rawburst_capture._connect",
                          side_effect=lambda port, *_a, **_k:
                          nullcontext(source if port == "COM24" else receiver)), \
                    patch.object(envelope, "capture_raw32_bank_on_serial",
                                 side_effect=fake_bank_capture):
                with self.assertRaises(envelope.PulseEnvelopeBankError):
                    envelope.capture_raw32_pulse_envelope_bank(
                        "COM21", "COM24", output, receiver_alias="A", source_alias="B",
                        receiver_usb_identity_sha256="A" * 64,
                        source_usb_identity_sha256="B" * 64,
                        condition="bounded-active", operator_enabled_tx=True)

            receipt = __import__("json").loads(
                output.with_suffix(".duplex.json").read_text(encoding="utf-8"))

        self.assertEqual(events, ["BANK GO", "BANKSTART"])
        self.assertIn(envelope.TX_ESTOP, source.commands)
        self.assertEqual(receipt["source_control"]["host_bankstart_to_gate_ack_gate"], "FAIL")
        self.assertTrue(receipt["source_control"]["radio_off_verified"])

    def test_identified_but_not_off_source_is_estopped_and_final_info_is_saved(self) -> None:
        source = FakeTxSerial()
        source.info["radio"] = "tx"
        source.info["channel"] = 1
        source.info["center_mhz"] = 2412
        receiver = FakeReceiverSerial()

        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "bank.raw32"
            with patch.object(envelope, "validate_candidate_fingerprint"), \
                    patch("sdr8266.rawburst_capture._connect",
                          side_effect=lambda port, *_a, **_k:
                          nullcontext(source if port == "COM24" else receiver)), \
                    patch.object(envelope, "capture_raw32_bank_on_serial",
                                 side_effect=AssertionError("unsafe source must block GO")):
                with self.assertRaises(envelope.PulseEnvelopeBankError):
                    envelope.capture_raw32_pulse_envelope_bank(
                        "COM21", "COM24", output, receiver_alias="A", source_alias="B",
                        receiver_usb_identity_sha256="A" * 64,
                        source_usb_identity_sha256="B" * 64,
                        condition="bounded-active", operator_enabled_tx=True)
            self.assertIn(envelope.TX_ESTOP, source.commands)
            receipt = __import__("json").loads(
                output.with_suffix(".duplex.json").read_text(encoding="utf-8"))
            self.assertFalse(receipt["source_control"]["initial_radio_off_verified"])
            self.assertTrue(receipt["source_control"]["radio_off_verified"])
            self.assertIn("final_info", receipt["source_control"])

    def test_active_start_not_attempted_skips_trace_wait_and_still_reads_final_info(self) -> None:
        port = FakeTxSerial()
        control: dict[str, object] = {"start_command_sent": False}
        envelope._stop_source(port, "bounded-active", control, force_stop=False)
        self.assertFalse(control["source_event_passed"])
        self.assertTrue(control["radio_off_verified"])
        self.assertIsNone(control["timing_trace"])
        self.assertIn(envelope.TX_ESTOP, port.commands)
        self.assertIn("final_info", control)


if __name__ == "__main__":
    unittest.main()

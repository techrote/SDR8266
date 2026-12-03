from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266 import raw32_pulse_envelope as envelope


def _ack(**overrides: str) -> bytes:
    fields = {
        "channel": "1",
        "center_mhz": "2412",
        "tone_k": "0",
        "ask": "63",
        "apwr_code": "32",
        "arm_ms": "5000",
        "radio": "armed",
        "tx_clock_disable_issued": "1",
        "tx_clock_readback_available": "false",
        "arm_tone_register_readback": "0x00030400",
        "arm_tone_gate_off_readback": "1",
        "phy_xtal_selector_sampled": "1",
        "requested_offset_helper_called": "false",
    }
    fields.update(overrides)
    body = "TX_ARMED " + " ".join(f"{key}={value}" for key, value in fields.items())
    return body.encode("ascii") + b"\r\n"


class FakeByteSerial:
    def __init__(self, response: bytes, *, first_byte_delay_s: float = 0.0) -> None:
        self.response = bytearray(response)
        self._timeout: float | None = 0.25
        self.timeout_set_calls: list[float | None] = []
        self.commands: list[bytes] = []
        self.first_byte_delay_s = first_byte_delay_s
        self.first_byte_at: float | None = None

    @property
    def timeout(self) -> float | None:
        return self._timeout

    @timeout.setter
    def timeout(self, value: float | None) -> None:
        self.timeout_set_calls.append(value)
        self._timeout = value

    def write(self, payload: bytes) -> int:
        self.commands.append(payload)
        self.first_byte_at = time.perf_counter() + self.first_byte_delay_s
        return len(payload)

    def flush(self) -> None:
        pass

    def read(self, size: int) -> bytes:
        if size != 1:
            raise AssertionError(f"ARM reader requested an unbounded read: {size}")
        if self.first_byte_at is None:
            self.first_byte_at = time.perf_counter() + self.first_byte_delay_s
        remaining_to_arrival = self.first_byte_at - time.perf_counter()
        if remaining_to_arrival > 0:
            pause = min(float(self.timeout or 0.0), remaining_to_arrival)
            if pause > 0:
                time.sleep(pause)
            if time.perf_counter() < self.first_byte_at:
                return b""
        if self.response:
            value = bytes(self.response[:1])
            del self.response[:1]
            return value
        pause = float(self.timeout or 0.0)
        if pause > 0:
            time.sleep(pause)
        return b""


class TimeoutOverrunByteSerial(FakeByteSerial):
    def __init__(self, response: bytes) -> None:
        super().__init__(response)
        self.injected_overrun = False

    def read(self, size: int) -> bytes:
        if not self.injected_overrun:
            self.injected_overrun = True
            time.sleep(float(self.timeout or 0.0) + 0.04)
            value = bytes(self.response[:1])
            del self.response[:1]
            return value
        return super().read(size)


class TxArmResponseTests(unittest.TestCase):
    def test_delayed_281_byte_crlf_ack_is_captured_and_fully_validated(self) -> None:
        expected = _ack()
        self.assertEqual(len(expected), 281)
        port = FakeByteSerial(expected, first_byte_delay_s=0.246)
        control: dict[str, object] = {}
        prior_timeout = port.timeout

        envelope._arm(port, control)

        receipt = control["arm_response_capture"]
        self.assertEqual(port.commands, [envelope.TX_ARM])
        self.assertEqual(port.timeout, prior_timeout)
        self.assertEqual(port.timeout_set_calls, [0.05, prior_timeout])
        self.assertTrue(control["arm_verified"])
        self.assertEqual(control["arm_response"], expected[:-2].decode("ascii"))
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(len(receipt["lines"]), 1)
        line = receipt["lines"][0]
        self.assertEqual(line["raw_bytes_hex"], expected.hex().upper())
        self.assertEqual(line["raw_bytes_length"], 281)
        self.assertEqual(line["terminator"], "CRLF")
        self.assertEqual(line["completion_reason"], "terminator")
        self.assertTrue(line["reads"])
        first_nonempty = next(item for item in line["reads"] if item["data_hex"])
        self.assertGreaterEqual(
            first_nonempty["complete_monotonic_ns"] - line["started_monotonic_ns"],
            240_000_000)
        self.assertLessEqual(
            line["completed_monotonic_ns"] - line["started_monotonic_ns"],
            int(envelope.TX_ARM_RESPONSE_TIMEOUT_S * 1_000_000_000))
        self.assertEqual(
            control["arm_response_received_monotonic_ns"],
            line["completed_monotonic_ns"])

    def test_malformed_center_mhz_24_is_retained_and_cannot_reach_start(self) -> None:
        port = FakeByteSerial(_ack(center_mhz="24"))
        control: dict[str, object] = {}

        def arm_then_start() -> None:
            envelope._arm(port, control)
            envelope._start(port, {})

        with self.assertRaisesRegex(RuntimeError, "center_mhz"):
            arm_then_start()

        receipt = control["arm_response_capture"]
        self.assertEqual(receipt["result"], "FAIL")
        line = receipt["lines"][0]
        self.assertEqual(bytes.fromhex(line["raw_bytes_hex"]), _ack(center_mhz="24"))
        self.assertFalse(control.get("arm_verified", False))
        self.assertEqual(port.commands, [envelope.TX_ARM])

    def test_arm_ack_must_have_exact_crlf_terminator(self) -> None:
        port = FakeByteSerial(_ack()[:-2] + b"\n")
        control: dict[str, object] = {}
        with self.assertRaisesRegex(ValueError, "exact CRLF"):
            envelope._arm(port, control)

        line = control["arm_response_capture"]["lines"][0]
        self.assertEqual(line["terminator"], "LF")
        self.assertEqual(line["completion_reason"], "terminator")
        self.assertFalse(control.get("arm_verified", False))
        self.assertEqual(port.commands, [envelope.TX_ARM])

    def test_missing_fixed_arm_field_is_rejected(self) -> None:
        ack = _ack().replace(b" phy_xtal_selector_sampled=1", b"")
        port = FakeByteSerial(ack)
        control: dict[str, object] = {}
        with self.assertRaisesRegex(ValueError, "missing=.*phy_xtal_selector_sampled"):
            envelope._arm(port, control)

        receipt = control["arm_response_capture"]
        self.assertEqual(receipt["lines"][0]["raw_bytes_hex"], ack.hex().upper())
        self.assertEqual(port.commands, [envelope.TX_ARM])

    def test_partial_timeout_preserves_exact_bytes_and_never_verifies_arm(self) -> None:
        partial = _ack()[:34]
        port = FakeByteSerial(partial)
        control: dict[str, object] = {}
        with patch.object(envelope, "TX_ARM_RESPONSE_TIMEOUT_S", 0.03), \
                patch.object(envelope, "TX_ARM_RESPONSE_READ_POLL_S", 0.005):
            with self.assertRaisesRegex(TimeoutError, "incomplete TX_ARMED"):
                envelope._arm(port, control)

        receipt = control["arm_response_capture"]
        self.assertEqual(receipt["result"], "FAIL")
        line = receipt["lines"][0]
        self.assertEqual(bytes.fromhex(line["raw_bytes_hex"]), partial)
        self.assertIsNone(line["terminator"])
        self.assertEqual(line["completion_reason"], "deadline")
        self.assertFalse(control.get("arm_verified", False))
        self.assertEqual(port.commands, [envelope.TX_ARM])

    def test_absolute_deadline_rejects_line_that_arrives_after_deadline(self) -> None:
        ack = _ack()
        port = FakeByteSerial(ack, first_byte_delay_s=0.1)
        control: dict[str, object] = {}
        with patch.object(envelope, "TX_ARM_RESPONSE_TIMEOUT_S", 0.02), \
                patch.object(envelope, "TX_ARM_RESPONSE_READ_POLL_S", 0.005):
            with self.assertRaisesRegex(TimeoutError, "timed out waiting"):
                envelope._arm(port, control)

        receipt = control["arm_response_capture"]
        self.assertEqual(receipt["result"], "FAIL")
        self.assertFalse(control.get("arm_verified", False))
        self.assertEqual(port.commands, [envelope.TX_ARM])

    def test_empty_reads_obey_a_fixed_read_count_bound(self) -> None:
        port = FakeByteSerial(b"")
        control: dict[str, object] = {}
        with patch.object(envelope, "TX_ARM_RESPONSE_TIMEOUT_S", 0.02), \
                patch.object(envelope, "TX_ARM_RESPONSE_READ_POLL_S", 0.001), \
                patch.object(envelope, "TX_ARM_RESPONSE_MAX_READS_PER_LINE", 3):
            with self.assertRaisesRegex(TimeoutError, "read-count bound"):
                envelope._arm(port, control)

        line = control["arm_response_capture"]["lines"][0]
        self.assertEqual(line["completion_reason"], "max_reads")
        self.assertEqual(len(line["reads"]), 3)
        self.assertTrue(line["empty_read_observed"])
        self.assertEqual(port.commands, [envelope.TX_ARM])

    def test_read_call_overrun_beyond_scheduling_tolerance_fails_closed(self) -> None:
        port = TimeoutOverrunByteSerial(_ack())
        control: dict[str, object] = {}

        with self.assertRaisesRegex(TimeoutError, "serial read exceeded its timeout"):
            envelope._arm(port, control)

        line = control["arm_response_capture"]["lines"][0]
        read = line["reads"][0]
        duration_ns = read["complete_monotonic_ns"] - read["start_monotonic_ns"]
        allowed_ns = int((read["timeout_s_applied"] +
                          envelope.TX_ARM_RESPONSE_READ_OVERRUN_TOLERANCE_S) *
                         1_000_000_000)
        self.assertGreater(duration_ns, allowed_ns)
        self.assertEqual(line["completion_reason"], "read_timeout_overrun")
        self.assertFalse(control.get("arm_verified", False))
        self.assertEqual(port.commands, [envelope.TX_ARM])


if __name__ == "__main__":
    unittest.main()

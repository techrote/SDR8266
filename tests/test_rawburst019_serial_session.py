from __future__ import annotations

import json
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sdr8266 import rawburst_capture, rawburst019_serial_session  # noqa: E402
from test_rawburst019 import Fake019Receiver, Fake019Tx  # noqa: E402


class BorrowedReceiver(Fake019Receiver):
    def __init__(self, payload: bytes, *, events: list[str]) -> None:
        super().__init__(payload, events=events)
        self.port = "RX"
        self.baudrate = 115200
        self.is_open = True
        self.reset_input_buffer_calls = 0
        self.close_calls = 0

    def reset_input_buffer(self) -> None:
        self.reset_input_buffer_calls += 1
        super().reset_input_buffer()

    def close(self) -> None:
        self.close_calls += 1
        self.is_open = False

    def write(self, data: bytes) -> int:
        if data.startswith(b"RAW32 PREPARE "):
            self.consumed_go = False
        result = super().write(data)
        if data.startswith(b"RAW32 GO ") and self.consumed_go:
            self.sequence += 1
        return result


class SessionSource(Fake019Tx):
    def __init__(self, *, events: list[str]) -> None:
        super().__init__(events=events)
        self.close_calls = 0

    def close(self) -> None:
        self.close_calls += 1


class Rawburst019SerialSessionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.payload = b"".join((i + 1).to_bytes(4, "little") for i in range(5))

    def _options(self, nonce: str, *, source_active: bool = True) -> dict[str, Any]:
        return {
            "prefill": 0x5AA,
            "channel": 1,
            "sample_count": 5,
            "sample_rate_hz": 40_000_000,
            "source_label": "borrowed receiver serial-session fixture",
            "receiver_usb_identity_sha256": "A" * 64,
            "source_port": "TX",
            "source_usb_identity_sha256": "B" * 64,
            "nonce": nonce,
            "source_active": source_active,
        }

    def test_repeated_capture_neither_resets_nor_closes_borrowed_receiver(self) -> None:
        events: list[str] = []
        receiver = BorrowedReceiver(self.payload, events=events)
        sources: list[SessionSource] = []
        opened_ports: list[str] = []

        def connect(port: str, *args: Any, **kwargs: Any):
            opened_ports.append(port)
            if port != "TX":
                raise AssertionError("borrowed receiver API must not reopen its receiver port")
            source = SessionSource(events=events)
            sources.append(source)
            return closing(source)

        with tempfile.TemporaryDirectory() as temp, \
                patch("sdr8266.rawburst019_serial_session.validate_candidate_fingerprint"), \
                patch.object(rawburst_capture, "_connect", side_effect=connect):
            first = rawburst019_serial_session.capture_raw32_019_serial(
                receiver, "RX", Path(temp) / "first.raw32",
                **self._options("1234ABCD", source_active=True))
            second = rawburst019_serial_session.capture_raw32_019_serial(
                receiver, "RX", Path(temp) / "second.raw32",
                **self._options("2345BCDE", source_active=False))
            first_sidecar = json.loads(Path(first["receipt_file"]).read_text(encoding="utf-8"))
            second_sidecar = json.loads(Path(second["receipt_file"]).read_text(encoding="utf-8"))

        self.assertEqual(opened_ports, ["TX", "TX"])
        self.assertEqual(receiver.commands.count(b"INIT 1 0\n"), 2)
        self.assertEqual(sum(command.startswith(b"RAW32 PREPARE ")
                             for command in receiver.commands), 2)
        self.assertEqual(sum(command.startswith(b"RAW32 GO ")
                             for command in receiver.commands), 2)
        self.assertEqual([first["capture_sequence"], second["capture_sequence"]], [7, 8])
        self.assertEqual(receiver.reset_input_buffer_calls, 0)
        self.assertEqual(receiver.close_calls, 0)
        self.assertTrue(receiver.is_open)
        self.assertEqual([source.close_calls for source in sources], [1, 1])
        self.assertEqual(first_sidecar["raw32_prepare_go"]["ready_wire_fields"]["seq"], "7")
        self.assertEqual(second_sidecar["raw32_prepare_go"]["ready_wire_fields"]["seq"], "8")
        self.assertTrue(second_sidecar["source_off_status"]["radio_off_verified"])

    def test_rejects_closed_or_wrong_port_receiver_before_opening_source(self) -> None:
        for state in ((False, "RX"), (True, "OTHER")):
            with self.subTest(is_open=state[0], port=state[1]):
                receiver = BorrowedReceiver(self.payload, events=[])
                receiver.is_open, receiver.port = state
                opened_ports: list[str] = []

                def connect(port: str, *args: Any, **kwargs: Any):
                    opened_ports.append(port)
                    raise AssertionError("invalid borrowed receiver must fail before source open")

                with tempfile.TemporaryDirectory() as temp, \
                        patch("sdr8266.rawburst019_serial_session.validate_candidate_fingerprint"), \
                        patch.object(rawburst_capture, "_connect", side_effect=connect):
                    with self.assertRaises(ValueError):
                        rawburst019_serial_session.capture_raw32_019_serial(
                            receiver, "RX", Path(temp) / "never.raw32",
                            **self._options("3456CDEF"))
                self.assertEqual(opened_ports, [])


if __name__ == "__main__":
    unittest.main()

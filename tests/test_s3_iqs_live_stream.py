from __future__ import annotations

from pathlib import Path
import struct
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
import zlib

ROOT = Path(__file__).parents[1]
TOOLS_PATH = ROOT / "specimens" / "s3-rabbit-hole" / "tools"
if str(TOOLS_PATH) not in sys.path:
    sys.path.insert(0, str(TOOLS_PATH))
try:
    import serial  # type: ignore[import-not-found]  # noqa: F401
except ModuleNotFoundError:
    serial_stub = types.ModuleType("serial")
    serial_stub.Serial = object  # type: ignore[attr-defined]
    sys.modules["serial"] = serial_stub
import run_rx_experiment as runner


def make_frame(
    *, bits: int, decimation: int = 64, shift: int | None = None, flags: int = 0,
    sequence: int = 0, sample_index: int = 0, corrupt_crc: bool = False,
    sample_count: int = 250,
) -> bytes:
    seed_values = {
        4: [(-8, -1), (0, 7), (-2, 3)],
        8: [(-128, 127), (-1, -128), (0, 1)],
        16: [(-32768, 32767), (-1, -32768), (0, 1)],
    }[bits]
    values = (seed_values * ((sample_count + len(seed_values) - 1) // len(seed_values)))[:sample_count]
    if shift is None:
        shift = max(0, 15 - bits)
    if bits == 4:
        payload = bytes((i & 0x0F) | ((q & 0x0F) << 4) for i, q in values)
    elif bits == 8:
        payload = bytes(value & 0xFF for pair in values for value in pair)
    else:
        payload = b"".join(struct.pack("<hh", i, q) for i, q in values)
    header = runner.IQS_HEADER.pack(
        b"IQS1", sequence, sample_index, len(values), bits, flags,
        decimation, 73, shift,
    )
    crc = zlib.crc32(header + payload) & 0xFFFFFFFF
    if corrupt_crc:
        crc ^= 1
    return header + payload + struct.pack("<I", crc)


class FakeSerial:
    def __init__(self) -> None:
        self.writes: list[bytes] = []

    def write(self, data: bytes) -> int:
        self.writes.append(data)
        return len(data)


class FakeCapturePort:
    def __init__(
        self,
        *,
        bits: int,
        frame: bytes,
        decimation: int = 64,
        shift: int | None = None,
        input_rate_hz: int = 16_000_000,
        mode: int = 0,
        center_mhz: int = 2412,
        terminal_fields: tuple[int, ...] = (0, 0, 1, 16_000, 1_000, 0, 0, 1, 0, 0, 0, 0),
    ) -> None:
        if shift is None:
            shift = max(0, 15 - bits)
        self.serial = FakeSerial()
        self.trace_phase = "unassigned"
        self.read_trace = None
        self.lines = [
            "RXACTIVE bounded",
            f"IQS {input_rate_hz} {decimation} {bits} {shift} {mode} {center_mhz}",
            "RXIDLE",
        ]
        fields = " ".join(str(value) for value in terminal_fields)
        self.binary = bytearray(frame + f"IQSEND {fields}\r\n".encode("ascii"))

    def line(self) -> str:
        return self.lines.pop(0)

    def read_exact(self, size: int) -> bytes:
        if size < 0 or len(self.binary) < size:
            raise AssertionError(f"synthetic stream has only {len(self.binary)} bytes; requested {size}")
        result = bytes(self.binary[:size])
        del self.binary[:size]
        return result

    def read_line_bytes(self) -> bytes:
        end = self.binary.find(b"\n")
        if end < 0:
            raise AssertionError("synthetic IQSEND terminal line is incomplete")
        result = bytes(self.binary[:end + 1])
        del self.binary[:end + 1]
        return result


class LiveIqsStreamTests(unittest.TestCase):
    def capture(
        self,
        bits: int,
        frame: bytes,
        *,
        configured_bits: int | None = None,
        firmware_sha256: str | None = None,
        terminal_fields: tuple[int, ...] = (0, 0, 1, 16_000, 1_000, 0, 0, 1, 0, 0, 0, 0),
    ) -> tuple[dict, bytes, FakeCapturePort]:
        configured_bits = configured_bits if configured_bits is not None else bits
        port = FakeCapturePort(bits=configured_bits, frame=frame, terminal_fields=terminal_fields)
        with tempfile.TemporaryDirectory() as directory:
            result = None
            with patch.object(
                runner,
                "verify_idle",
                side_effect=lambda _port, stage: {"stage": stage, "result": "PASS"},
            ):
                result = runner.capture_iqs(
                    port,
                    "COM16",
                    Path(directory),
                    f"synthetic_{bits}bit",
                    1,
                    64,
                    configured_bits,
                    firmware_sha256=firmware_sha256,
                )
            artifact = (Path(directory) / result["artifact"]).read_bytes()
            return result, artifact, port

    def test_signed_iqs_payload_widths_are_framed_and_counted_correctly(self) -> None:
        expected_payload_bytes = {4: 250, 8: 500, 16: 1000}
        for bits in (4, 8, 16):
            with self.subTest(bits=bits):
                frame = make_frame(bits=bits)
                result, artifact, port = self.capture(bits, frame)
                self.assertEqual(result["result"], "PASS")
                self.assertEqual(result["continuity"], "PASS")
                self.assertEqual(result["component_bits"], bits)
                self.assertEqual(result["frames_received"], 1)
                self.assertEqual(result["samples_received"], 250)
                self.assertEqual(result["payload_bytes"], expected_payload_bytes[bits])
                self.assertEqual(result["frame_configuration_error_frames"], 0)
                self.assertEqual(artifact, frame)
                self.assertEqual(port.serial.writes, [f"RX IQS 1 64 {bits} 6\n".encode("ascii")])

    def test_frame_settings_must_match_the_command_configuration(self) -> None:
        frame = make_frame(bits=4, decimation=128, shift=6)
        result, artifact, _ = self.capture(4, frame, configured_bits=8)
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["continuity"], "FAIL")
        self.assertEqual(result["frame_configuration_error_frames"], 1)
        self.assertEqual(artifact, frame)

    def test_echoed_rate_shift_mode_and_tune_must_match_request(self) -> None:
        overrides = (
            {"input_rate_hz": 40_000_000},
            {"shift": 6},
            {"mode": 2},
            {"center_mhz": 2437},
        )
        for profile_override in overrides:
            with self.subTest(profile_override=profile_override):
                port = FakeCapturePort(bits=8, frame=make_frame(bits=8), **profile_override)
                with tempfile.TemporaryDirectory() as directory, patch.object(runner, "verify_idle"):
                    with self.assertRaisesRegex(RuntimeError, "unexpected IQS configuration"):
                        runner.capture_iqs(port, "COM16", Path(directory), "profile-mismatch", 1, 64, 8)

    def test_frame_sequence_must_start_at_zero(self) -> None:
        result, _, _ = self.capture(8, make_frame(bits=8, sequence=1))
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["sequence_gap_events"], 1)

    def test_first_sample_index_must_start_at_zero(self) -> None:
        result, _, _ = self.capture(8, make_frame(bits=8, sample_index=1))
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["continuity"], "FAIL")
        self.assertEqual(result["sample_index_gap_events"], 1)

    def test_supplied_firmware_hash_is_kept_in_capture_result(self) -> None:
        firmware_sha256 = "AB" * 32
        result, _, _ = self.capture(
            8, make_frame(bits=8), firmware_sha256=firmware_sha256,
        )
        self.assertEqual(result["firmware_image_sha256_supplied"], firmware_sha256)

    def test_reserved_frame_flags_are_counted_as_protocol_errors(self) -> None:
        frame = make_frame(bits=8, flags=0x04)
        result, _, _ = self.capture(8, frame)
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["frame_configuration_error_frames"], 1)

    def test_corrupt_crc_is_retained_but_cannot_pass_continuity(self) -> None:
        frame = make_frame(bits=4, corrupt_crc=True)
        result, artifact, _ = self.capture(4, frame)
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["continuity"], "FAIL")
        self.assertEqual(result["crc_errors"], 1)
        self.assertEqual(artifact, frame)

    def test_payload_larger_than_upstream_frame_bound_is_rejected(self) -> None:
        header = runner.IQS_HEADER.pack(b"IQS1", 0, 0, 1025, 4, 0, 64, 73, 11)
        port = FakeCapturePort(bits=4, frame=header)
        with tempfile.TemporaryDirectory() as directory, patch.object(runner, "verify_idle"):
            with self.assertRaisesRegex(RuntimeError, "exceeds 1024-byte frame bound"):
                runner.capture_iqs(port, "COM16", Path(directory), "oversized", 1, 64, 4)


if __name__ == "__main__":
    unittest.main()

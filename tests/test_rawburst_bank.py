from __future__ import annotations

import hashlib
import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from sdr8266 import rawburst_bank
from sdr8266.rawburst018 import _expected_prefill_crc32


NONCE = "A1B2C3D4"
FIRST_SEQ = 41


def _marker(sequence: int, index: int) -> int:
    return ((0x5AA << 20) | (0x00050000 ^ ((sequence & 0xFFF) << 4))) ^ index


class FakeBankReceiver:
    def __init__(self, *, fault: str | None = None, time_sync: bool = False) -> None:
        self.fault = fault
        self.time_sync = time_sync
        self.version = "BANK32-0.1.1" if time_sync else "BANK32-0.1.0"
        self.period_us = (rawburst_bank.BANK_SYNC_PERIOD_US if time_sync
                          else rawburst_bank.BANK_PERIOD_US)
        self.buffer = bytearray()
        self.commands: list[bytes] = []
        self.radio = "rx-idle" if fault == "initial_radio_on" else "off"
        self.bank_active = False
        self.info_queries = 0
        self.metadata, self.payload = self._binary()

    def reset_input_buffer(self) -> None:
        self.buffer.clear()

    def _info(self) -> bytes:
        value = {
            "firmware": "sdr8266-rawburst", "version": self.version,
            "chip": "ESP8266EX", "cpu_mhz": 80, "serial_baud": 115200,
            "serial_format": "8N1", "flash_bytes": 4_194_304,
            "radio": self.radio, "channel": 1 if self.radio == "rx-idle" else 0,
            "rx_pll_offset_units": 0, "rx_pll_offset_readback_available": False,
            "max_samples": 2048, "encoding": "CAP20-LSB20-S10",
            "raw32_capable": True, "raw32_encoding": "raw32-le-u32",
            "raw32_bank_capable": self.fault != "bank_capability",
            "raw32_bank_rows": 32, "raw32_bank_samples_per_row": 64,
            "raw32_bank_first_us": 1000, "raw32_bank_period_us": self.period_us,
            "raw32_bank_metadata_bytes": (rawburst_bank.BANK_SYNC_METADATA_BYTES
                                         if self.time_sync else
                                         rawburst_bank.BANK_METADATA_BYTES),
            "map_safe": True, "heap_free": 28_000,
            "raw32_bank_armed": False,
        }
        if self.time_sync:
            value["raw32_bank_time_sync"] = True
        return ("INFO " + json.dumps(value) + "\n").encode("ascii")

    def _binary(self) -> tuple[bytes, bytes]:
        metadata = bytearray()
        payload = bytearray()
        for row in range(32):
            if self.fault == "metadata_lateness_above_firmware_max":
                row_lateness = 4 if row == 5 else 0
            else:
                row_lateness = 1 if row == 5 else 0
            start_us = 1000 + row * self.period_us + row_lateness
            elapsed_cycles = 800 + row
            status_word = rawburst_bank.ROW_STATUS_OK
            changed = 64
            if self.fault == "bad_status" and row == 7:
                status_word ^= 1
            if self.fault == "bad_changed" and row == 7:
                changed = 63
            if self.time_sync:
                metadata.extend(struct.pack("<IIIII", start_us, start_us + 20,
                                             elapsed_cycles, status_word, changed))
            else:
                metadata.extend(struct.pack("<IIII", start_us, elapsed_cycles,
                                             status_word, changed))
            sequence = FIRST_SEQ + row
            for index in range(64):
                word = 0x13570000 | ((row & 0xFF) << 8) | index
                if self.fault == "bad_marker" and row == 7 and index == 2:
                    word = _marker(sequence, index)
                payload.extend(struct.pack("<I", word))
        return bytes(metadata), bytes(payload)

    def write(self, data: bytes) -> int:
        self.commands.append(data)
        if data == b"INFO?\n":
            self.info_queries += 1
            self.buffer.extend(self._info())
        elif data == b"INIT 1 0\n":
            self.radio = "rx-idle"
            self.buffer.extend(
                b"INIT ok channel=1 lease_ms=8000 gain=RF0/VGA0 "
                b"rx_pll_offset_units=0 pll_offset_readback=false\n")
        elif data.startswith(b"BANK PREPARE "):
            nonce = data.decode("ascii").strip().split()[-1]
            echoed = "00000000" if self.fault == "ready_nonce" else nonce
            crc = _expected_prefill_crc32("5AA", 2048, FIRST_SEQ)
            self.buffer.extend((
                f"BANKREADY nonce={echoed} first_seq={FIRST_SEQ} rows=32 samples=64 "
                f"prefill=5AA prefill_words=2048 prefill_mismatches=0 "
                f"prefill_crc32={crc:08X} lease_ms=1500\n"
            ).encode("ascii"))
        elif data.startswith(b"BANK GO "):
            nonce = data.decode("ascii").strip().split()[-1]
            self.bank_active = True
            if self.fault == "hold_active":
                return len(data)
            self.buffer.extend((
                f"BANKSTART nonce={nonce} first_seq={FIRST_SEQ} rows=32 samples=64 "
                f"first_us=1000 period_us={self.period_us}\n"
            ).encode("ascii"))
            meta_crc = zlib.crc32(self.metadata) & 0xFFFFFFFF
            data_crc = zlib.crc32(self.payload) & 0xFFFFFFFF
            if self.fault == "bad_metadata_crc":
                meta_crc ^= 1
            if self.fault == "bad_payload_crc":
                data_crc ^= 1
            rows = 31 if self.fault == "bad_data_count" else 32
            self.buffer.extend((
                f"BANKDATA rows={rows} samples=64 metadata_bytes={len(self.metadata)} payload_bytes=8192 "
                f"metadata_crc32={meta_crc:08X} payload_crc32={data_crc:08X} "
                f"first_seq={FIRST_SEQ} prefill=5AA\n"
            ).encode("ascii"))
            self.buffer.extend(self.metadata)
            if self.fault == "truncated_payload":
                self.buffer.extend(self.payload[:100])
                return len(data)
            self.buffer.extend(self.payload)
            changed = 2047 if self.fault == "bad_end_count" else 2048
            prefill_crc = _expected_prefill_crc32("5AA", 2048, FIRST_SEQ)
            firmware_lateness = 1
            if self.fault == "lower_firmware_lateness":
                firmware_lateness = 0
            elif self.fault == "higher_firmware_lateness":
                firmware_lateness = 2
            elif self.fault == "over_bound_firmware_lateness":
                firmware_lateness = 1001
            elif self.fault == "metadata_lateness_above_firmware_max":
                firmware_lateness = 2
            epoch_field = " epoch_us=FFFFFFF0" if self.time_sync else ""
            acquisition_us = (rawburst_bank.BANK_FIRST_US +
                              (rawburst_bank.BANK_ROWS - 1) * self.period_us + 20)
            self.buffer.extend((
                f"BANKEND rows=32 changed={changed} outside=0 guard=0 radio_off=1 "
                f"prefill_words=2048 prefill_mismatches=0 prefill_crc32={prefill_crc:08X} "
                f"acquisition_us={acquisition_us} "
                f"max_lateness_us={firmware_lateness} missed_deadlines=0 lease_ok=1"
                f"{epoch_field}\n"
            ).encode("ascii"))
            self.radio = "off"
            self.bank_active = False
        elif data == b"BANK ABORT\n":
            if self.bank_active:
                self.bank_active = False
                self.radio = "off"
                self.buffer.extend(b"ERR BANK aborted row=4 radio_off=1\n")
            else:
                self.buffer.extend(b"ERR BANK no-active-bank radio_off=1\n")
        elif data == b"OFF\n":
            self.radio = "off"
            self.buffer.extend(b"OFF ok\n")
        elif data == b"\n":
            pass
        else:
            raise AssertionError(f"unexpected serial command: {data!r}")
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


class RawburstBankTests(unittest.TestCase):
    def run_capture(self, fault: str | None = None, *, time_sync: bool = False):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        output = Path(temporary.name) / "bank.raw32"
        serial = FakeBankReceiver(fault=fault, time_sync=time_sync)
        return temporary, output, serial

    def test_success_writes_binary_evidence_and_verifies_end_state(self):
        _, output, serial = self.run_capture()
        receipt = rawburst_bank.capture_raw32_bank_on_serial(
            serial, output, nonce=NONCE)
        metadata_path = output.with_suffix(".metadata.bin")
        receipt_path = output.with_suffix(".bank.json")
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(len(output.read_bytes()), 8192)
        self.assertEqual(len(metadata_path.read_bytes()), 512)
        self.assertEqual(receipt["payload_sha256"],
                         hashlib.sha256(output.read_bytes()).hexdigest().upper())
        self.assertEqual(receipt["metadata_crc32_host"], receipt["data"]["metadata_crc32"])
        self.assertTrue(receipt["radio_off_verified"])
        self.assertEqual(receipt["integrity"]["prefill_marker"], "PASS")
        self.assertEqual(receipt["rows"][5]["lateness_us"], 1)
        self.assertEqual(receipt["schedule_timing"][
            "firmware_wait_release_max_lateness_us"], 1)
        self.assertEqual(receipt["schedule_timing"][
            "row_metadata_start_max_lateness_us"], 1)
        self.assertTrue(receipt_path.is_file())
        self.assertEqual(json.loads(receipt_path.read_text())["result"], "PASS")
        self.assertIn(b"INIT 1 0\n", serial.commands)
        self.assertIn(f"BANK PREPARE {NONCE}\n".encode(), serial.commands)
        self.assertIn(f"BANK GO {NONCE}\n".encode(), serial.commands)
        self.assertFalse(any(command == b"BANK ABORT\n" for command in serial.commands))
        self.assertEqual(serial.commands[-1], b"INFO?\n")

    def test_bank32_011_parses_3000us_rows_and_absolute_cpu_epoch(self):
        _, output, serial = self.run_capture(time_sync=True)
        receipt = rawburst_bank.capture_raw32_bank_on_serial(
            serial, output, nonce=NONCE)
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["bank_profile"]["version"], "BANK32-0.1.1")
        self.assertEqual(receipt["bank_profile"]["period_us"], 3000)
        self.assertEqual(receipt["bank_profile"]["metadata_bytes"], 640)
        self.assertTrue(receipt["bank_profile"]["time_sync"])
        self.assertEqual(receipt["rows"][-1]["expected_start_us"], 94_000)
        self.assertEqual(receipt["rows"][-1]["capture_end_us"], 94_020)
        self.assertEqual(receipt["end"]["epoch_us"], 0xFFFFFFF0)

    def test_earlier_firmware_lateness_metric_is_compared_as_a_bounded_checkpoint(self):
        _, output, serial = self.run_capture("lower_firmware_lateness")
        receipt = rawburst_bank.capture_raw32_bank_on_serial(
            serial, output, nonce=NONCE)

        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["schedule_timing"][
            "firmware_wait_release_max_lateness_us"], 0)
        self.assertEqual(receipt["schedule_timing"][
            "row_metadata_start_max_lateness_us"], 1)

    def test_later_metadata_maximum_can_exceed_firmware_aggregate_maximum(self):
        _, output, serial = self.run_capture("metadata_lateness_above_firmware_max")
        receipt = rawburst_bank.capture_raw32_bank_on_serial(
            serial, output, nonce=NONCE)

        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["schedule_timing"][
            "firmware_wait_release_max_lateness_us"], 2)
        self.assertEqual(receipt["schedule_timing"][
            "row_metadata_start_max_lateness_us"], 4)

    def test_external_hooks_bracket_go_and_bankstart_without_reordering_wire_protocol(self):
        _, output, serial = self.run_capture()
        events = []

        def before_go(ready, hook_ns):
            self.assertEqual(ready["nonce"], NONCE)
            self.assertIsInstance(hook_ns, int)
            self.assertNotIn(f"BANK GO {NONCE}\n".encode(), serial.commands)
            events.append("before-go")

        def before_go_write(ready, hook_ns):
            self.assertEqual(ready["nonce"], NONCE)
            self.assertIsInstance(hook_ns, int)
            self.assertNotIn(f"BANK GO {NONCE}\n".encode(), serial.commands)
            events.append("before-go-write")

        def after_start(start, received_ns):
            self.assertEqual(start["rows"], 32)
            self.assertIsInstance(received_ns, int)
            self.assertIn(f"BANK GO {NONCE}\n".encode(), serial.commands)
            events.append("after-start")

        receipt = rawburst_bank.capture_raw32_bank_on_serial(
            serial, output, nonce=NONCE, before_go=before_go,
            before_go_write=before_go_write,
            after_start=after_start)

        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(events, ["before-go", "before-go-write", "after-start"])
        self.assertGreaterEqual(
            receipt["host_timing"]["bankstart_line_received_monotonic_ns"],
            receipt["host_timing"]["go_write_start_monotonic_ns"])
        self.assertIsNotNone(receipt["host_timing"]["before_go_hook_complete_monotonic_ns"])
        self.assertIsNotNone(receipt["host_timing"]["before_go_write_hook_complete_monotonic_ns"])
        self.assertIsNotNone(receipt["host_timing"]["after_start_hook_complete_monotonic_ns"])

    def test_pre_go_write_guard_failure_never_attempts_go(self):
        _, output, serial = self.run_capture()

        def fail_pre_go_write(_ready, _hook_ns):
            raise RuntimeError("TX gate-readback ACK window expired")

        with self.assertRaisesRegex(RuntimeError, "ACK window expired"):
            rawburst_bank.capture_raw32_bank_on_serial(
                serial, output, nonce=NONCE, before_go_write=fail_pre_go_write)

        self.assertNotIn(f"BANK GO {NONCE}\n".encode(), serial.commands)
        self.assertIn(b"OFF\n", serial.commands)
        receipt = json.loads(output.with_suffix(".bank.json").read_text())
        self.assertFalse(receipt["go_attempted"])
        self.assertIsNone(receipt["host_timing"]["go_write_start_monotonic_ns"])
        self.assertTrue(receipt["radio_off_verified"])

    def test_pre_go_hook_failure_never_sends_bank_go_and_receiver_recovers_off(self):
        _, output, serial = self.run_capture()

        def fail_pre_go(_ready, _hook_ns):
            raise RuntimeError("source arm rejected")

        with self.assertRaisesRegex(RuntimeError, "source arm rejected"):
            rawburst_bank.capture_raw32_bank_on_serial(
                serial, output, nonce=NONCE, before_go=fail_pre_go)

        self.assertNotIn(f"BANK GO {NONCE}\n".encode(), serial.commands)
        self.assertIn(b"OFF\n", serial.commands)
        receipt = json.loads(output.with_suffix(".bank.json").read_text())
        self.assertFalse(receipt["go_attempted"])
        self.assertTrue(receipt["radio_off_verified"])

    def test_external_failure_hook_runs_before_receiver_abort_recovery(self):
        _, output, serial = self.run_capture("hold_active")
        events = []

        def on_failure(error):
            self.assertIsInstance(error, TimeoutError)
            self.assertNotIn(b"BANK ABORT\n", serial.commands)
            events.append("external-stop")

        with self.assertRaisesRegex(TimeoutError, "BANKSTART"):
            rawburst_bank.capture_raw32_bank_on_serial(
                serial, output, nonce=NONCE, timeout_s=1, on_failure=on_failure)

        self.assertEqual(events, ["external-stop"])
        self.assertLess(serial.commands.index(b"BANK GO " + NONCE.encode() + b"\n"),
                        serial.commands.index(b"BANK ABORT\n"))
        receipt = json.loads(output.with_suffix(".bank.json").read_text())
        self.assertEqual(receipt["external_failure_hook_result"], "RETURNED")
        self.assertTrue(receipt["radio_off_verified"])

    def test_end_summary_lateness_failure_preserves_wire_line_and_rows(self):
        _, output, serial = self.run_capture("higher_firmware_lateness")
        with self.assertRaisesRegex(
                RuntimeError, "firmware lateness 2 us exceeds later row-metadata"):
            rawburst_bank.capture_raw32_bank_on_serial(serial, output, nonce=NONCE)

        receipt = json.loads(output.with_suffix(".bank.json").read_text())
        self.assertIn("max_lateness_us=2", receipt["end_wire_line"])
        self.assertEqual(len(receipt["rows"]), 32)
        self.assertEqual(receipt["metadata_start_lateness_us_max"], 1)
        self.assertTrue(receipt["radio_off_verified"])

    def test_end_summary_cannot_exceed_fixed_row_lateness_bound(self):
        _, output, serial = self.run_capture("over_bound_firmware_lateness")
        with self.assertRaisesRegex(
                RuntimeError, "firmware schedule lateness 1001 us exceeds"):
            rawburst_bank.capture_raw32_bank_on_serial(serial, output, nonce=NONCE)

        receipt = json.loads(output.with_suffix(".bank.json").read_text())
        self.assertIn("max_lateness_us=1001", receipt["end_wire_line"])
        self.assertTrue(receipt["radio_off_verified"])

    def test_info_capability_failure_sends_no_mutating_commands(self):
        _, output, serial = self.run_capture("bank_capability")
        with self.assertRaisesRegex(RuntimeError, "exact 32x64 bank profile"):
            rawburst_bank.capture_raw32_bank_on_serial(serial, output, nonce=NONCE)
        self.assertEqual(serial.commands, [b"INFO?\n"])
        receipt = json.loads(output.with_suffix(".bank.json").read_text())
        self.assertFalse(receipt["radio_off_verified"])

    def test_non_off_preflight_is_recovered_without_starting_a_bank(self):
        _, output, serial = self.run_capture("initial_radio_on")
        with self.assertRaisesRegex(RuntimeError, "radio=off"):
            rawburst_bank.capture_raw32_bank_on_serial(serial, output, nonce=NONCE)
        self.assertIn(b"OFF\n", serial.commands)
        self.assertNotIn(b"INIT 1 0\n", serial.commands)
        self.assertTrue(json.loads(output.with_suffix(".bank.json").read_text())[
            "radio_off_verified"])

    def test_ready_nonce_mismatch_never_sends_go_and_recovers_off(self):
        _, output, serial = self.run_capture("ready_nonce")
        with self.assertRaisesRegex(ValueError, "BANKREADY nonce"):
            rawburst_bank.capture_raw32_bank_on_serial(serial, output, nonce=NONCE)
        self.assertFalse(any(command.startswith(b"BANK GO ") for command in serial.commands))
        self.assertIn(b"OFF\n", serial.commands)
        self.assertTrue(json.loads(output.with_suffix(".bank.json").read_text())[
            "radio_off_verified"])

    def test_data_header_count_mismatch_stops_and_recovers(self):
        _, output, serial = self.run_capture("bad_data_count")
        with self.assertRaisesRegex(RuntimeError, "BANKDATA does not match"):
            rawburst_bank.capture_raw32_bank_on_serial(serial, output, nonce=NONCE)
        self.assertTrue(any(command == b"BANK ABORT\n" for command in serial.commands))
        self.assertTrue(json.loads(output.with_suffix(".bank.json").read_text())[
            "radio_off_verified"])
        self.assertFalse(output.exists())

    def test_crc_mismatch_preserves_raw_bytes_and_runs_off_recovery(self):
        _, output, serial = self.run_capture("bad_payload_crc")
        with self.assertRaisesRegex(RuntimeError, "CRC-32 mismatch"):
            rawburst_bank.capture_raw32_bank_on_serial(serial, output, nonce=NONCE)
        self.assertEqual(output.read_bytes(), serial.payload)
        self.assertEqual(output.with_suffix(".metadata.bin").read_bytes(), serial.metadata)
        receipt = json.loads(output.with_suffix(".bank.json").read_text())
        self.assertEqual(receipt["result"], "FAIL")
        self.assertTrue(receipt["radio_off_verified"])

    def test_metadata_crc_mismatch_is_also_preserved_and_recovered(self):
        _, output, serial = self.run_capture("bad_metadata_crc")
        with self.assertRaisesRegex(RuntimeError, "CRC-32 mismatch"):
            rawburst_bank.capture_raw32_bank_on_serial(serial, output, nonce=NONCE)
        self.assertTrue(output.exists())
        self.assertTrue(output.with_suffix(".metadata.bin").exists())
        self.assertTrue(json.loads(output.with_suffix(".bank.json").read_text())[
            "radio_off_verified"])

    def test_truncated_payload_is_preserved_as_partial_with_recovery(self):
        _, output, serial = self.run_capture("truncated_payload")
        with self.assertRaisesRegex(TimeoutError, "truncated RAW32 bank payload"):
            rawburst_bank.capture_raw32_bank_on_serial(
                serial, output, nonce=NONCE, timeout_s=1)
        partial = output.with_suffix(".raw32.partial")
        self.assertEqual(partial.read_bytes(), serial.payload[:100])
        self.assertTrue(output.with_suffix(".metadata.bin").is_file())
        self.assertIn(b"BANK ABORT\n", serial.commands)
        receipt = json.loads(output.with_suffix(".bank.json").read_text())
        self.assertTrue(receipt["radio_off_verified"])
        self.assertEqual(receipt["partial_section"]["received_bytes"], 100)

    def test_row_status_changed_and_marker_failures_are_independent(self):
        for fault, message in (("bad_status", "status word"),
                               ("bad_changed", "changed count"),
                               ("bad_marker", "marker check")):
            with self.subTest(fault=fault):
                _, output, serial = self.run_capture(fault)
                with self.assertRaisesRegex(RuntimeError, message):
                    rawburst_bank.capture_raw32_bank_on_serial(
                        serial, output, nonce=NONCE)
                self.assertTrue(json.loads(output.with_suffix(".bank.json").read_text())[
                    "radio_off_verified"])

    def test_end_total_count_must_match_rows_and_payload(self):
        _, output, serial = self.run_capture("bad_end_count")
        with self.assertRaisesRegex(RuntimeError, "BANKEND acquisition"):
            rawburst_bank.capture_raw32_bank_on_serial(serial, output, nonce=NONCE)
        self.assertTrue(json.loads(output.with_suffix(".bank.json").read_text())[
            "radio_off_verified"])

    def test_existing_evidence_is_never_overwritten(self):
        _, output, serial = self.run_capture()
        output.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            rawburst_bank.capture_raw32_bank_on_serial(serial, output, nonce=NONCE)
        self.assertEqual(output.read_bytes(), b"keep")
        self.assertEqual(serial.commands, [])

    def test_cancel_sends_abort_then_off_and_records_ack(self):
        _, output, serial = self.run_capture("hold_active")
        read_result_line = rawburst_bank._read_result_line

        def interrupt_at_start(target, timeout_s, expected_prefix):
            if expected_prefix == b"BANKSTART ":
                raise KeyboardInterrupt
            return read_result_line(target, timeout_s, expected_prefix)

        with patch("sdr8266.rawburst_bank._read_result_line",
                   side_effect=interrupt_at_start):
            with self.assertRaisesRegex(RuntimeError, "capture interrupted"):
                rawburst_bank.capture_raw32_bank_on_serial(
                    serial, output, nonce=NONCE)
        self.assertIn(b"BANK ABORT\n", serial.commands)
        self.assertIn(b"OFF\n", serial.commands)
        receipt = json.loads(output.with_suffix(".bank.json").read_text())
        self.assertEqual(receipt["recovery"]["abort_ack"],
                         "ERR BANK aborted row=4 radio_off=1")
        self.assertTrue(receipt["radio_off_verified"])

    def test_nonce_is_canonical_uppercase(self):
        _, output, serial = self.run_capture()
        with self.assertRaisesRegex(ValueError, "uppercase hexadecimal"):
            rawburst_bank.capture_raw32_bank_on_serial(serial, output, nonce="a1b2c3d4")
        self.assertEqual(serial.commands, [])


if __name__ == "__main__":
    unittest.main()

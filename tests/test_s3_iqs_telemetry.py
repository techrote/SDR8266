from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import types
import unittest
import zlib

MODULE_PATH = Path(__file__).parents[1] / "specimens" / "s3-rabbit-hole" / "tools" / "iqs_telemetry.py"
SPEC = importlib.util.spec_from_file_location("s3_iqs_telemetry", MODULE_PATH)
assert SPEC and SPEC.loader
telemetry = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = telemetry
SPEC.loader.exec_module(telemetry)

# The receipt evaluator lives beside the serial runner, but importing this
# pure decision path must not require pyserial or open any hardware.
TOOLS_PATH = str(MODULE_PATH.parent)
if TOOLS_PATH not in sys.path:
    sys.path.insert(0, TOOLS_PATH)
try:
    import serial  # type: ignore[import-not-found]
except ModuleNotFoundError:
    serial_stub = types.ModuleType("serial")
    serial_stub.Serial = object  # type: ignore[attr-defined]
    sys.modules["serial"] = serial_stub
import run_rx_experiment as runner


def make_block(events=None, *, flags=telemetry.FLAG_CAPTURE_OK, total_elapsed_us=5_000, queue_remaining=0):
    if events is None:
        events = [
            (0, 0, 1052, 1, 0),
            (4100, 512, 2104, 1, 0),
        ]
    payload = b"".join(telemetry.RECORD.pack(*event) for event in events)
    record_count = len(events)
    pump_hist = [0, 1, 0, 0, 0, 0, 0, 0]
    accepted_hist = [1, 0, 0, 0, 0, 0, 0, 0]
    fields = [
        telemetry.MAGIC,
        telemetry.VERSION,
        telemetry.HEADER_BYTES,
        telemetry.RECORD_BYTES,
        flags,
        record_count,
        len(payload),
        zlib.crc32(payload) & 0xFFFFFFFF,
        4500000,
        total_elapsed_us,
        sum(event[3] for event in events),
        sum(1 - event[3] for event in events),
        2104,
        0,
        2,
        2,
        128,
        0,
        0,
        0,
        queue_remaining,
        0,
        *pump_hist,
        *accepted_hist,
    ]
    return telemetry.HEADER.pack(*fields) + payload


class IqsTelemetryTests(unittest.TestCase):
    def test_firmware_record_capacity_matches_host_reader(self):
        patch_path = MODULE_PATH.parents[1] / "patches" / "safe-rx-adaptation.patch"
        patch_text = patch_path.read_text(encoding="utf-8")
        self.assertRegex(
            patch_text,
            rf"(?m)^\+#define IQS_TEL_MAX_RECORDS {telemetry.MAX_RECORDS}u$",
        )

    def test_valid_block_decodes_fixed_record_layout_and_counts(self):
        block = telemetry.parse_block(make_block())
        self.assertTrue(block.complete)
        self.assertEqual(block.header["record_count"], 2)
        self.assertEqual(block.header["queue_capacity_bytes"], 16384)
        self.assertEqual(block.events[1]["sample_index"], 512)
        self.assertEqual(block.events[1]["enqueue_us_from_start"], 4100)
        self.assertEqual(block.events[1]["frame_sequence"], 1)
        self.assertEqual(block.header["pump_interval_histogram_cycles"], [0, 1, 0, 0, 0, 0, 0, 0])

    def test_crc_and_exact_length_are_required(self):
        valid = make_block()
        corrupted = bytearray(valid)
        corrupted[-1] ^= 0x80
        with self.assertRaisesRegex(ValueError, "CRC"):
            telemetry.parse_block(bytes(corrupted))
        with self.assertRaisesRegex(ValueError, "length mismatch"):
            telemetry.parse_block(valid + b"\0")

    def test_record_reserved_and_queue_bounds_are_checked(self):
        with self.assertRaisesRegex(ValueError, "invalid IQTEL2 event"):
            telemetry.parse_block(make_block([(0, 0, 16385, 1, 0)]))
        with self.assertRaisesRegex(ValueError, "invalid IQTEL2 event"):
            telemetry.parse_block(make_block([(0, 0, 12, 1, 1)]))

    def test_firmware_record_capacity_is_enforced_by_reader(self):
        events = [(i, i * 512, 0, 1, 0) for i in range(telemetry.MAX_RECORDS + 1)]
        with self.assertRaisesRegex(ValueError, "record count/payload length mismatch"):
            telemetry.parse_block(make_block(events, total_elapsed_us=telemetry.MAX_RECORDS + 1))

    def test_header_reserved_fields_are_checked(self):
        fields = list(telemetry.HEADER.unpack_from(make_block()))
        fields[13] = 1
        with self.assertRaisesRegex(ValueError, "reserved header"):
            telemetry.parse_block(telemetry.HEADER.pack(*fields) + make_block()[telemetry.HEADER_BYTES :])

    def test_event_time_and_sample_index_must_be_ordered(self):
        cases = [
            [(10, 0, 1, 1, 0), (9, 512, 2, 1, 0)],
            [(0, 512, 1, 1, 0), (1, 512, 2, 1, 0)],
        ]
        messages = ("timestamps move backward", "sample indices do not advance")
        for events, message in zip(cases, messages):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                telemetry.parse_block(make_block(events))

    def test_frame_sequence_is_reconstructed_across_drops(self):
        events = [
            (0, 0, 64, 1, 0),
            (10, 512, 128, 0, 0),
            (20, 1024, 192, 1, 0),
        ]
        block = telemetry.parse_block(make_block(events))
        self.assertEqual([event["frame_sequence"] for event in block.events], [0, 1, 1])

    def test_summary_counters_and_histograms_must_reconcile(self):
        valid = bytearray(make_block())
        # Header field 14 is pump_nonempty_calls; bumping it alone breaks its outcome and histogram totals.
        fields = list(telemetry.HEADER.unpack_from(valid))
        fields[14] += 1
        payload = bytes(valid[telemetry.HEADER_BYTES :])
        with self.assertRaisesRegex(ValueError, "pump outcome counters"):
            telemetry.parse_block(telemetry.HEADER.pack(*fields) + payload)

    def test_queue_drain_flag_and_capture_disposition_are_required(self):
        with self.assertRaisesRegex(ValueError, "drain flag"):
            telemetry.parse_block(make_block(flags=telemetry.FLAG_CAPTURE_OK, queue_remaining=64))
        with self.assertRaisesRegex(ValueError, "exactly one capture disposition"):
            telemetry.parse_block(make_block(flags=0))

    def test_overflow_is_validly_reported_but_not_complete(self):
        block = telemetry.parse_block(make_block(flags=telemetry.FLAG_CAPTURE_OK | telemetry.FLAG_OVERFLOW))
        self.assertFalse(block.complete)


class IqsReceiptDispositionTests(unittest.TestCase):
    def setUp(self):
        self.reports = {"status": 0, "frames": 2, "drops": 0}
        self.telemetry_summary = {
            "complete": True,
            "frames_enqueued": 2,
            "frames_dropped": 0,
            "accepted_bytes": 1200,
            "queue_remaining_bytes": 0,
        }

    def evaluate(self, **overrides):
        args = {
            "reports": self.reports,
            "frame_count": 2,
            "sample_count": 1024,
            "crc_errors": 0,
            "sequence_gaps": 0,
            "sample_index_gaps": 0,
            "gap_flags": 0,
            "drop_flags": 0,
            "bytes_total": 1200,
            "telemetry_requested": True,
            "telemetry_summary": self.telemetry_summary,
        }
        args.update(overrides)
        return runner.evaluate_iqs_capture(**args)

    def test_contiguous_capture_and_reconciled_complete_telemetry_pass(self):
        continuity, consistent, result = self.evaluate()
        self.assertEqual((continuity, consistent, result), ("PASS", True, "PASS"))

    def test_gaps_and_drop_flags_cannot_yield_top_level_pass(self):
        for field in ("sequence_gaps", "sample_index_gaps", "gap_flags", "drop_flags", "crc_errors"):
            with self.subTest(field=field):
                continuity, _, result = self.evaluate(**{field: 1})
                self.assertEqual(continuity, "FAIL")
                self.assertEqual(result, "FAIL")

    def test_telemetry_mode_requires_a_complete_block(self):
        for summary in (None, {**self.telemetry_summary, "complete": False}):
            with self.subTest(summary=summary):
                continuity, consistent, result = self.evaluate(telemetry_summary=summary)
                self.assertEqual(continuity, "PASS")
                self.assertFalse(consistent)
                self.assertEqual(result, "FAIL")

    def test_telemetry_counters_must_reconcile_with_iqs(self):
        summary = {**self.telemetry_summary, "accepted_bytes": 1199}
        _, consistent, result = self.evaluate(telemetry_summary=summary)
        self.assertFalse(consistent)
        self.assertEqual(result, "FAIL")

    def test_empty_capture_cannot_pass_even_when_telemetry_reconciles(self):
        reports = {"status": 0, "frames": 0, "drops": 0}
        summary = {
            "complete": True,
            "frames_enqueued": 0,
            "frames_dropped": 0,
            "accepted_bytes": 0,
            "queue_remaining_bytes": 0,
        }
        continuity, consistent, result = self.evaluate(
            reports=reports,
            frame_count=0,
            sample_count=0,
            bytes_total=0,
            telemetry_summary=summary,
        )
        self.assertTrue(consistent)
        self.assertEqual(continuity, "FAIL")
        self.assertEqual(result, "FAIL")


class FirmwareTelemetryErrorTests(unittest.TestCase):
    def test_error_sharing_the_binary_prefix_is_reconstructed(self):
        error = runner.classify_iqs_telemetry_error(b"IQTELE", b"RR\n")
        self.assertEqual(error["code"], "IQTELERR")
        self.assertEqual(bytes.fromhex(error["response_hex"]), b"IQTELERR\n")

    def test_unexpected_prefix_remains_distinguishable(self):
        error = runner.classify_iqs_telemetry_error(b"garbag", b"e\n")
        self.assertEqual(error["code"], "unexpected_telemetry_prefix")


if __name__ == "__main__":
    unittest.main()

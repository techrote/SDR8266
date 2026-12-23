from __future__ import annotations

import importlib.util
import hashlib
import json
from pathlib import Path
import sys
import struct
import tempfile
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


def make_block(events=None, *, flags=telemetry.FLAG_CAPTURE_OK, total_elapsed_us=5_000, queue_remaining=0,
               queue_high_water=2104):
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
        queue_high_water,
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


def make_v3_block():
    v2 = make_block()
    fields = list(telemetry.HEADER.unpack_from(v2))
    fields[0] = telemetry.MAGIC_V3
    fields[1] = telemetry.VERSION_V3
    fields[2] = telemetry.HEADER_BYTES_V3
    fields[14] = 3  # two accepted writes and one failed FIFO attempt
    fields[17] = 1
    fields[18] = 1
    fields[19] = 1
    fields[22:30] = [2, 0, 0, 0, 0, 0, 0, 0]
    fields[30:38] = [1, 0, 0, 0, 0, 0, 0, 0]
    fields.extend([
        240_000_000, 900, *([1] + [0] * 7),
        2_000, 800, *([3] + [0] * 7),
    ])
    payload = v2[telemetry.HEADER_BYTES:]
    return telemetry.HEADER_V3.pack(*fields) + payload


def make_v4_block(*, t_start_us=1_234_567, index0_us=1_235_111):
    v3 = make_v3_block()
    fields = list(telemetry.HEADER_V3.unpack_from(v3))
    fields[0] = telemetry.MAGIC_V4
    fields[1] = telemetry.VERSION_V4
    fields[2] = telemetry.HEADER_BYTES_V4
    epoch_bytes = struct.pack("<QQ", t_start_us, index0_us)
    fields.extend([t_start_us, index0_us, zlib.crc32(epoch_bytes) & 0xFFFFFFFF])
    payload = v3[telemetry.HEADER_BYTES_V3:]
    return telemetry.HEADER_V4.pack(*fields) + payload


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

    def test_valid_iqtel3_decodes_timing_fields_and_keeps_metric_scope_explicit(self):
        block = telemetry.parse_block(make_v3_block(), queue_capacity_bytes=32768)
        self.assertEqual(block.header["magic"], "IQTEL3")
        self.assertEqual(block.header["header_bytes"], 216)
        self.assertEqual(block.header["cpu_frequency_hz"], 240_000_000)
        self.assertEqual(block.header["fifo_block_count"], 1)
        self.assertEqual(block.header["fifo_block_max_cycles"], 900)
        self.assertEqual(sum(block.header["pump_work_histogram_cycles"]), 3)
        self.assertIn("includes time between pump calls", block.header["fifo_block_interval_definition"])

    def test_valid_iqtel4_decodes_epoch_fields_and_retains_iqtel3_metrics(self):
        block = telemetry.parse_block(make_v4_block(), queue_capacity_bytes=32768)
        self.assertEqual(block.header["magic"], "IQTEL4")
        self.assertEqual(block.header["header_bytes"], 236)
        self.assertEqual(block.header["cpu_frequency_hz"], 240_000_000)
        self.assertEqual(block.header["timebase"], "esp_timer_get_time_us_since_boot")
        self.assertEqual(block.header["t_start_us"], 1_234_567)
        self.assertEqual(block.header["iqs_index0_materialized_us"], 1_235_111)
        self.assertEqual(block.header["iqs_index0_materialized_offset_us"], 544)
        self.assertEqual(block.header["epoch_fields_crc32"], f"{zlib.crc32(struct.pack('<QQ', 1_234_567, 1_235_111)) & 0xFFFFFFFF:08X}")
        self.assertIn("not an RF sample aperture", block.header["sample_time_interpretation"])

    def test_iqtel4_accepts_missing_index_zero_event_with_explicit_sentinel(self):
        block = telemetry.parse_block(
            make_v4_block(index0_us=telemetry.NO_IQS_INDEX0_TIMESTAMP), queue_capacity_bytes=32768
        )
        self.assertIsNone(block.header["iqs_index0_materialized_us"])
        self.assertIsNone(block.header["iqs_index0_materialized_offset_us"])

    def test_iqtel4_rejects_bad_epoch_crc_and_impossible_timestamps(self):
        valid = make_v4_block()
        fields = list(telemetry.HEADER_V4.unpack_from(valid))
        fields[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "epoch fields CRC"):
            telemetry.parse_block(telemetry.HEADER_V4.pack(*fields) + valid[telemetry.HEADER_BYTES_V4:])
        with self.assertRaisesRegex(ValueError, "precedes t_start_us"):
            telemetry.parse_block(make_v4_block(index0_us=1_234_566), queue_capacity_bytes=32768)
        with self.assertRaisesRegex(ValueError, "reported run end"):
            telemetry.parse_block(make_v4_block(index0_us=1_239_568), queue_capacity_bytes=32768)

    def test_iqtel3_rejects_bad_timing_histograms_and_header_length(self):
        valid = make_v3_block()
        fields = list(telemetry.HEADER_V3.unpack_from(valid))
        fields[38] = 0
        with self.assertRaisesRegex(ValueError, "CPU frequency"):
            telemetry.parse_block(telemetry.HEADER_V3.pack(*fields) + valid[telemetry.HEADER_BYTES_V3:])
        fields = list(telemetry.HEADER_V3.unpack_from(valid))
        fields[51] += 1  # pump-work histogram count no longer matches pump calls
        with self.assertRaisesRegex(ValueError, "pump-work histogram"):
            telemetry.parse_block(telemetry.HEADER_V3.pack(*fields) + valid[telemetry.HEADER_BYTES_V3:])
        with self.assertRaisesRegex(ValueError, "unsupported IQTEL header"):
            telemetry.parse_block(b"IQTEL3\x03\x88" + valid[8:])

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

    def test_32k_queue_requires_explicit_capacity_and_reports_it(self):
        raw = make_block([(0, 0, 32768, 1, 0)], queue_high_water=32768)
        with self.assertRaisesRegex(ValueError, "queue"):
            telemetry.parse_block(raw)
        block = telemetry.parse_block(raw, queue_capacity_bytes=32768)
        self.assertEqual(block.header["queue_capacity_bytes"], 32768)
        with self.assertRaisesRegex(ValueError, "unsupported TX queue capacity"):
            telemetry.parse_block(raw, queue_capacity_bytes=65536)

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
        self.reports = {
            "status": 0,
            "frames": 2,
            "drops": 0,
            "abandoned": 0,
            "ffts": 0,
            "stopped_by_host": 0,
        }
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

    def test_terminal_only_loss_and_early_stop_cannot_yield_pass(self):
        for field in ("drops", "abandoned", "ffts", "stopped_by_host"):
            with self.subTest(field=field):
                reports = {**self.reports, field: 1}
                continuity, _, result = self.evaluate(
                    reports=reports,
                    telemetry_requested=False,
                    telemetry_summary=None,
                )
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


class QueueAdmissionTests(unittest.TestCase):
    THRESHOLDS = {
        "pre_rx_min_free_bytes": 40_960,
        "pre_rx_min_largest_block_bytes": 8_192,
        "after_wifi_min_free_bytes": 20_480,
        "after_wifi_min_largest_block_bytes": 4_096,
    }

    def test_queue_admission_pass_is_capacity_and_threshold_checked(self):
        line = (
            "IQSQUEUE capacity=32768 free_before=180000 largest_before=150000 "
            "free_alloc=140000 largest_alloc=130000 free_wifi=100000 "
            "largest_wifi=90000 result=PASS"
        )
        result = runner.parse_iqs_queue_admission(line, 32_768, self.THRESHOLDS)
        self.assertEqual(result["capacity"], 32_768)
        self.assertEqual(result["result"], "PASS")
        with self.assertRaisesRegex(RuntimeError, "disagrees"):
            runner.parse_iqs_queue_admission(line, 16_384, self.THRESHOLDS)

    def test_firmware_queue_denial_is_not_reported_as_pass(self):
        line = (
            "IQSQUEUE capacity=32768 free_before=180000 largest_before=150000 "
            "free_alloc=110000 largest_alloc=90000 free_wifi=60000 "
            "largest_wifi=12000 result=FAIL"
        )
        with self.assertRaisesRegex(RuntimeError, "denied"):
            runner.parse_iqs_queue_admission(line, 32_768, self.THRESHOLDS)

    def test_pre_rx_admission_failure_requires_idle_confirmation_before_raise(self):
        safeinfo = (
            "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
            "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
        )

        class FakeSerial:
            def __init__(self):
                self.writes = []

            def write(self, data):
                self.writes.append(data)

        class FakePort:
            def __init__(self):
                self.serial = FakeSerial()
                self.lines = [
                    "IQSQUEUE capacity=32768 free_before=1 largest_before=1 free_alloc=1 "
                    "largest_alloc=1 free_wifi=1 largest_wifi=1 result=FAIL reason=internal_heap_reserve",
                    "RXIDLE",
                    safeinfo,
                ]
                self.trace_phase = "unassigned"
                self.read_trace = None

            def line(self):
                return self.lines.pop(0)

        with tempfile.TemporaryDirectory() as directory:
            port = FakePort()
            with self.assertRaisesRegex(RuntimeError, "pre_radio_queue_preparation"):
                runner.capture_iqs(
                    port, "COM27", Path(directory), "pilot", 4500, 128, 8,
                    telemetry=True, firmware_sha256="A" * 64, txq_capacity_bytes=32_768,
                    txq_internal_admission=self.THRESHOLDS,
                )
            self.assertEqual(port.serial.writes, [b"RX IQSTEL\n", b"SAFEINFO?\n"])
            refusal = json.loads((Path(directory) / "pre-rx-refusal.json").read_text())
            self.assertFalse(refusal["radio_path_started"])
            self.assertFalse(refusal["wifi_radio_startup_attempted"])
            self.assertEqual(refusal["failure_phase"], "pre_radio_queue_preparation")
            self.assertEqual(refusal["txq_capacity_bytes"], 32_768)
            self.assertIn("reason=internal_heap_reserve", refusal["firmware_reply"])


class CandidateReceiptTests(unittest.TestCase):
    def make_candidate(
        self,
        directory: Path,
        segment_memory: list[str],
        *,
        timing: bool = False,
        epoch: bool = False,
        clock: bool = False,
    ) -> tuple[Path, Path, str]:
        image = directory / "candidate.bin"
        image.write_bytes(b"firmware-image")
        patch = directory / "candidate.patch"
        patch.write_bytes(b"source patch\r\n")
        receipt = directory / "candidate.json"
        image_sha = hashlib.sha256(image.read_bytes()).hexdigest().upper()
        patch_sha = hashlib.sha256(patch.read_bytes().replace(b"\r\n", b"\n")).hexdigest().upper()
        receipt.write_text(json.dumps({
            "schema": (
                "s3-psram-spool-build/5" if clock else
                "s3-psram-spool-build/4" if epoch else
                "s3-psram-spool-build/3" if timing else
                "s3-psram-spool-build/2"
            ),
            "artifact": image.name,
            "bytes": image.stat().st_size,
            "sha256": image_sha,
            "source_patch_sha256_lf": patch_sha,
            "txq_capacity_bytes": 32768,
            "txq_segment_bytes": 16384,
            "txq_segment_count": 2,
            "txq_segment_memory": segment_memory,
            "txq_timing_telemetry": timing,
            "iqs_epoch_telemetry": epoch,
            "target_clock_bracket": clock,
        }), encoding="utf-8")
        return receipt, patch, image_sha

    def test_hybrid_internal_psram_layout_is_accepted(self):
        with tempfile.TemporaryDirectory() as temporary:
            receipt, patch, image_sha = self.make_candidate(Path(temporary), ["internal", "psram"])
            candidate = runner.validate_spool_candidate(receipt, image_sha, patch)
            self.assertEqual(candidate["txq_segment_memory"], ["internal", "psram"])

    def test_timed_hybrid_candidate_requires_timing_schema(self):
        with tempfile.TemporaryDirectory() as temporary:
            receipt, patch, image_sha = self.make_candidate(Path(temporary), ["internal", "psram"], timing=True)
            candidate = runner.validate_spool_candidate(receipt, image_sha, patch)
            self.assertTrue(candidate["txq_timing_telemetry"])

    def test_epoch_candidate_requires_v4_receipt_and_is_exposed(self):
        with tempfile.TemporaryDirectory() as temporary:
            receipt, patch, image_sha = self.make_candidate(
                Path(temporary), ["internal", "psram"], timing=True, epoch=True
            )
            candidate = runner.validate_spool_candidate(receipt, image_sha, patch)
            self.assertTrue(candidate["txq_timing_telemetry"])
            self.assertTrue(candidate["iqs_epoch_telemetry"])

    def test_epoch_candidate_cannot_use_v3_schema(self):
        with tempfile.TemporaryDirectory() as temporary:
            receipt, patch, image_sha = self.make_candidate(
                Path(temporary), ["internal", "psram"], timing=True
            )
            data = json.loads(receipt.read_text(encoding="utf-8"))
            data["schema"] = "s3-psram-spool-build/3"
            data["iqs_epoch_telemetry"] = True
            receipt.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "epoch telemetry flag"):
                runner.validate_spool_candidate(receipt, image_sha, patch)

    def test_target_clock_candidate_requires_v5_receipt_and_is_exposed(self):
        with tempfile.TemporaryDirectory() as temporary:
            receipt, patch, image_sha = self.make_candidate(
                Path(temporary), ["internal", "psram"], timing=True, epoch=True, clock=True
            )
            candidate = runner.validate_spool_candidate(receipt, image_sha, patch)
            self.assertTrue(candidate["iqs_epoch_telemetry"])
            self.assertTrue(candidate["target_clock_bracket"])

    def test_target_clock_flag_is_rejected_in_v4_receipt(self):
        with tempfile.TemporaryDirectory() as temporary:
            receipt, patch, image_sha = self.make_candidate(
                Path(temporary), ["internal", "psram"], timing=True, epoch=True
            )
            data = json.loads(receipt.read_text(encoding="utf-8"))
            data["target_clock_bracket"] = True
            receipt.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "target clock bracket flag"):
                runner.validate_spool_candidate(receipt, image_sha, patch)

    def test_v3_candidate_accepts_unset_epoch_telemetry_flag(self):
        with tempfile.TemporaryDirectory() as temporary:
            receipt, patch, image_sha = self.make_candidate(
                Path(temporary), ["internal", "psram"], timing=True
            )
            data = json.loads(receipt.read_text(encoding="utf-8"))
            data["iqs_epoch_telemetry"] = None
            receipt.write_text(json.dumps(data), encoding="utf-8")
            candidate = runner.validate_spool_candidate(receipt, image_sha, patch)
            self.assertFalse(candidate["iqs_epoch_telemetry"])

    def test_invalid_queue_memory_layout_is_rejected(self):
        for layout in (["internal"], ["internal", "external"]):
            with self.subTest(layout=layout), tempfile.TemporaryDirectory() as temporary:
                receipt, patch, image_sha = self.make_candidate(Path(temporary), layout)
                with self.assertRaisesRegex(RuntimeError, "memory layout"):
                    runner.validate_spool_candidate(receipt, image_sha, patch)


class TargetClockCollectionTests(unittest.TestCase):
    def test_collector_records_causal_queries_and_restores_trace_state(self):
        class FakeSerial:
            def __init__(self):
                self.writes = []
                self.replies = []

            def write(self, payload: bytes) -> int:
                self.writes.append(payload)
                sequence = int(payload.decode("ascii").split()[1])
                self.replies.append(f"CLOCK {sequence} {1_000_000 + sequence * 100}\n".encode("ascii"))
                return len(payload)

        class FakePort:
            def __init__(self):
                self.serial = FakeSerial()
                self.read_trace = [{"existing": True}]
                self.trace_phase = "preserved-phase"

            def read_line_bytes(self) -> bytes:
                return self.serial.replies.pop(0)

        port = FakePort()
        old_trace = port.read_trace
        brackets = runner.collect_target_clock_brackets(port, count=3, first_sequence=7)
        self.assertEqual(port.serial.writes, [b"CLOCK? 7\n", b"CLOCK? 8\n", b"CLOCK? 9\n"])
        self.assertEqual([item["target_us"] for item in brackets], [1_000_700, 1_000_800, 1_000_900])
        self.assertIs(port.read_trace, old_trace)
        self.assertEqual(port.trace_phase, "preserved-phase")
        self.assertTrue(all(item["host_send_ns"] < item["host_receive_ns"] for item in brackets))


if __name__ == "__main__":
    unittest.main()

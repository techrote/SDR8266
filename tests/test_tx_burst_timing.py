from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
SOURCE_PATH = ROOT / "specimens/tx-burst-timing/src/main.cpp"
PIO_PATH = ROOT / "specimens/tx-burst-timing/platformio.ini"
IMAGE_PATH = ROOT / (
    "dist/tx-burst-timing-0.1.22/"
    "sdr8266-tx-fixed-2412-timing-0.1.22.bin"
)
RECEIPT_PATH = ROOT / "evidence/build/tx-fixed-2412-timing-0.1.22.json"
GLOBAL_CHECKSUMS = ROOT / "dist/SHA256SUMS.txt"
LOCAL_CHECKSUMS = ROOT / "dist/tx-burst-timing-0.1.22/SHA256SUMS.txt"
SOURCE_0124_PATH = ROOT / "specimens/tx-burst-timing-0.1.24/src/main.cpp"
PIO_0124_PATH = ROOT / "specimens/tx-burst-timing-0.1.24/platformio.ini"
IMAGE_0124_PATH = ROOT / (
    "dist/tx-burst-timing-0.1.24/"
    "sdr8266-tx-fixed-2412-timing-0.1.24.bin"
)
RECEIPT_0124_PATH = ROOT / "evidence/build/tx-fixed-2412-timing-0.1.24.json"
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.tx_burst_timing import (  # noqa: E402
    EXPECTED_EDGE_OFFSETS_US,
    EXPECTED_GATE_STATES,
    parse_toneburst_timing_line,
)


def _trace_line(offsets: tuple[int, ...], *, radio_off: int = 1,
                overflow: int = 0, complete: int | None = None,
                max_lateness_us: int | None = None,
                gates: tuple[bool, ...] = EXPECTED_GATE_STATES,
                epoch_us: str | None = "12345678",
                brackets: bool = True) -> str:
    edges = [f"{1 if gates[i] else 0}:{offsets[i]}:{offsets[i]}"
             if brackets else f"{1 if gates[i] else 0}:{offsets[i]}"
             for i in range(len(offsets))]
    errors = [offset - EXPECTED_EDGE_OFFSETS_US[i]
              for i, offset in enumerate(offsets)]
    actual_lateness = max((max(0, error) for error in errors), default=0)
    if complete is None:
        complete = int(len(offsets) == len(EXPECTED_GATE_STATES) and not overflow)
    if max_lateness_us is None:
        max_lateness_us = actual_lateness
    encoded = ",".join(edges) if edges else "none"
    epoch_field = f"epoch_us={epoch_us} " if epoch_us is not None else ""
    return (
        f"TX_BURST_TIMING clock=micros_gate_readback {epoch_field}"
        f"radio_off={radio_off} trace_complete={complete} edge_count={len(edges)} "
        f"expected_count={len(EXPECTED_GATE_STATES)} overflow={overflow} "
        f"max_lateness_us={max_lateness_us} edges_us={encoded}"
    )


def _normalized_lf_sha256_bytes(data: bytes) -> str:
    data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(data).hexdigest().upper()


def _normalized_lf_sha256(path: Path) -> str:
    return _normalized_lf_sha256_bytes(path.read_bytes())


class TxBurstTimingFirmwareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = SOURCE_PATH.read_text(encoding="utf-8")
        cls.ini = PIO_PATH.read_text(encoding="utf-8")

    def test_0_1_22_target_gates_timing_telemetry_to_versioned_profile(self) -> None:
        profile = self.ini.split("[env:fixed2412timing]", 1)[1]
        self.assertIn('SDR_FIRMWARE_VERSION=\\"0.1.22\\"', profile)
        self.assertIn("SDR_REPORT_TONEBURST_TIMING=1", profile)
        self.assertIn("SDR_REPORT_PHY_XTAL_SELECTOR=1", profile)
        self.assertIn("SDR_REPORT_ARM_READBACK=1", profile)

        legacy = self.ini.split("[env:fixed2412timing]", 1)[0]
        self.assertNotIn("SDR_REPORT_TONEBURST_TIMING=1", legacy)
        self.assertIn('#define SDR_REPORT_TONEBURST_TIMING 0', self.source)

    def test_fixed_waveform_and_hard_stop_are_unchanged(self) -> None:
        self.assertIn("constexpr uint8_t kPulseCount = 4;", self.source)
        self.assertIn("constexpr uint16_t kPulseMs = 10;", self.source)
        self.assertIn("constexpr uint16_t kGapMs = 10;", self.source)
        self.assertIn("constexpr uint16_t kToneburstHardDeadlineMs = 100;", self.source)
        self.assertEqual(EXPECTED_EDGE_OFFSETS_US,
                         (0, 10000, 20000, 30000, 40000, 50000, 60000, 70000))
        self.assertEqual(EXPECTED_GATE_STATES,
                         (True, False, True, False, True, False, True, False))
        self.assertIn('sdkTimerGate.once_ms(kToneburstHardDeadlineMs, hardGateOff);',
                      self.source)
        self.assertIn('command == "TX ESTOP" ? "emergency-stop" : "operator-stop"',
                      self.source)

    def test_trace_is_reset_for_new_starts_and_records_each_readback_edge(self) -> None:
        self.assertIn("ToneburstEdge toneburstEdges[kToneburstExpectedEdgeCount]", self.source)
        self.assertIn("if (txMode != TxMode::kToneburst) return;", self.source)
        self.assertIn("recordToneburstEdge(true, micros());", self.source)
        self.assertIn("recordToneburstEdge(false, micros());", self.source)
        self.assertIn("toneburstMaxLatenessUs", self.source)
        start = self.source[self.source.index("void startTx("):self.source.index("void printToneburstGate(")]
        self.assertIn("resetToneburstTiming();", start)
        self.assertIn("toneburstEpochUs = pulseStartedUs;", start)
        self.assertIn("Serial.flush();", start)
        self.assertLess(start.index("Serial.flush();"), start.index("setGate(true)"))

    def test_trace_prints_only_after_full_source_shutdown(self) -> None:
        stop = self.source[self.source.index("bool stopTx("):self.source.index("void printInfo(")]
        radio_off_at = stop.index("const bool offOk = radioOff();")
        stopped_line_at = stop.index('Serial.printf("TX_STOPPED')
        timing_line_at = stop.index("printToneburstTiming(offOk)")
        self.assertLess(radio_off_at, stopped_line_at)
        self.assertLess(stopped_line_at, timing_line_at)
        burst = self.source[self.source.index("void updateBurst("):self.source.index("void updateRawburstWindow(")]
        self.assertNotIn("Serial.", burst)


class TxBurstTimingTraceParserTests(unittest.TestCase):
    def test_complete_nominal_trace_recomputes_as_pass(self) -> None:
        parsed = parse_toneburst_timing_line(_trace_line(EXPECTED_EDGE_OFFSETS_US))
        self.assertEqual(parsed["trace_integrity"], "PASS")
        self.assertEqual(parsed["trace_completion"], "COMPLETE")
        self.assertEqual(parsed["lateness_gate"], "NOT-APPLIED")
        self.assertEqual(parsed["radio_off_result"], "PASS")
        self.assertEqual(parsed["max_lateness_us"], 0)
        self.assertEqual(parsed["schedule_errors_us"], [0] * 8)
        self.assertEqual(parsed["epoch_us"], 0x12345678)
        self.assertTrue(parsed["edge_brackets_available"])
        self.assertFalse(parsed["rf_edge_measured"])

    def test_legacy_trace_without_absolute_epoch_remains_parseable(self) -> None:
        parsed = parse_toneburst_timing_line(
            _trace_line(EXPECTED_EDGE_OFFSETS_US, epoch_us=None, brackets=False))
        self.assertIsNone(parsed["epoch_us"])
        self.assertFalse(parsed["edge_brackets_available"])

    def test_gate_register_request_and_readback_brackets_are_preserved(self) -> None:
        line = (
            "TX_BURST_TIMING clock=micros_gate_readback epoch_us=12345678 "
            "radio_off=1 trace_complete=0 edge_count=2 expected_count=8 overflow=0 "
            "max_lateness_us=3 edges_us=1:0:3,0:10001:10003")
        parsed = parse_toneburst_timing_line(line)
        self.assertTrue(parsed["edge_brackets_available"])
        self.assertEqual(parsed["edges"][0]["request_offset_us"], 0)
        self.assertEqual(parsed["edges"][0]["readback_offset_us"], 3)
        self.assertEqual(parsed["max_lateness_us"], 3)

    def test_epoch_must_be_exact_uppercase_hex(self) -> None:
        for epoch in ("1234567", "1234567g", "1234567a"):
            with self.subTest(epoch=epoch):
                with self.assertRaisesRegex(ValueError, "epoch_us"):
                    parse_toneburst_timing_line(
                        _trace_line(EXPECTED_EDGE_OFFSETS_US, epoch_us=epoch))

    def test_late_edges_are_recomputed_from_fixed_targets(self) -> None:
        offsets = (0, 10000, 20500, 30000, 40100, 50000, 60100, 70000)
        parsed = parse_toneburst_timing_line(_trace_line(offsets))
        self.assertEqual(parsed["schedule_errors_us"], [0, 0, 500, 0, 100, 0, 100, 0])
        self.assertEqual(parsed["max_lateness_us"], 500)

    def test_estop_or_timeout_keeps_an_incomplete_trace_and_radio_off_result(self) -> None:
        offsets = EXPECTED_EDGE_OFFSETS_US[:3]
        parsed = parse_toneburst_timing_line(_trace_line(offsets, complete=0))
        self.assertEqual(parsed["trace_completion"], "INCOMPLETE")
        self.assertEqual(parsed["edge_count"], 3)
        self.assertEqual(parsed["radio_off_result"], "PASS")

        fault = parse_toneburst_timing_line(
            _trace_line(offsets, radio_off=0, complete=0)
        )
        self.assertEqual(fault["radio_off_result"], "FAIL")
        self.assertEqual(fault["trace_completion"], "INCOMPLETE")

    def test_empty_and_overflow_traces_are_not_misreported_complete(self) -> None:
        empty = parse_toneburst_timing_line(_trace_line((), complete=0))
        self.assertEqual(empty["trace_completion"], "INCOMPLETE")
        self.assertEqual(empty["max_lateness_us"], 0)

        overflow = parse_toneburst_timing_line(
            _trace_line(EXPECTED_EDGE_OFFSETS_US, overflow=1, complete=0)
        )
        self.assertEqual(overflow["trace_completion"], "INCOMPLETE")
        self.assertTrue(overflow["overflow"])

    def test_parser_rejects_count_gate_order_flag_and_lateness_mismatches(self) -> None:
        nominal = _trace_line(EXPECTED_EDGE_OFFSETS_US)
        with self.assertRaisesRegex(ValueError, "maximum lateness"):
            parse_toneburst_timing_line(nominal.replace(
                "max_lateness_us=0", "max_lateness_us=1"))
        with self.assertRaisesRegex(ValueError, "gate sequence"):
            parse_toneburst_timing_line(_trace_line(
                EXPECTED_EDGE_OFFSETS_US[:2],
                gates=(False, True) + EXPECTED_GATE_STATES[2:],
                complete=0,
            ))
        with self.assertRaisesRegex(ValueError, "edge count"):
            parse_toneburst_timing_line(nominal.replace(
                "edge_count=8", "edge_count=7"))
        with self.assertRaisesRegex(ValueError, "complete flag"):
            parse_toneburst_timing_line(nominal.replace(
                "trace_complete=1", "trace_complete=0"))

    def test_parser_rejects_edge_readback_earlier_than_fixed_target(self) -> None:
        early = list(EXPECTED_EDGE_OFFSETS_US)
        early[1] -= 1
        with self.assertRaisesRegex(ValueError, "before its fixed schedule target"):
            parse_toneburst_timing_line(_trace_line(tuple(early)))

    def test_parser_rejects_non_monotonic_or_malformed_offsets(self) -> None:
        with self.assertRaisesRegex(ValueError, "not monotonic"):
            parse_toneburst_timing_line(_trace_line((0, 11000, 10000), complete=0))
        with self.assertRaisesRegex(ValueError, "decimal"):
            parse_toneburst_timing_line(
                "TX_BURST_TIMING clock=micros_gate_readback radio_off=1 "
                "trace_complete=0 edge_count=1 expected_count=8 overflow=0 "
                "max_lateness_us=0 edges_us=1:nope"
            )
        with self.assertRaisesRegex(ValueError, "readback precedes"):
            parse_toneburst_timing_line(
                "TX_BURST_TIMING clock=micros_gate_readback radio_off=1 "
                "trace_complete=0 edge_count=1 expected_count=8 overflow=0 "
                "max_lateness_us=0 edges_us=1:10:9"
            )

    def test_parser_rejects_overlapping_register_write_brackets(self) -> None:
        with self.assertRaisesRegex(ValueError, "write brackets overlap"):
            parse_toneburst_timing_line(
                "TX_BURST_TIMING clock=micros_gate_readback epoch_us=12345678 "
                "radio_off=1 trace_complete=0 edge_count=2 expected_count=8 overflow=0 "
                "max_lateness_us=2 edges_us=1:0:2,0:1:2")

    def test_parser_rejects_unsupported_or_duplicate_fields(self) -> None:
        nominal = _trace_line(EXPECTED_EDGE_OFFSETS_US)
        with self.assertRaisesRegex(ValueError, "clock label"):
            parse_toneburst_timing_line(nominal.replace(
                "clock=micros_gate_readback", "clock=rf_calibrated"))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            parse_toneburst_timing_line(nominal + " trace_complete=1")


class TxBurstTimingBuildTests(unittest.TestCase):
    def test_normalized_source_hash_is_line_ending_invariant(self) -> None:
        self.assertEqual(
            _normalized_lf_sha256_bytes(b"one\ntwo\n"),
            _normalized_lf_sha256_bytes(b"one\r\ntwo\r\n"),
        )
        self.assertEqual(
            _normalized_lf_sha256_bytes(b"one\ntwo\n"),
            _normalized_lf_sha256_bytes(b"one\rtwo\r"),
        )

    def test_built_image_and_receipt_bind_exact_target_source(self) -> None:
        receipt = json.loads(RECEIPT_PATH.read_text(encoding="utf-8"))
        image = IMAGE_PATH.read_bytes()
        image_hash = hashlib.sha256(image).hexdigest().upper()
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["claim_class"], "TARGET-BUILD")
        self.assertEqual(receipt["specimen"], "tx-fixed-2412-timing-0.1.22")
        self.assertEqual(receipt["build_environment"], "fixed2412timing")
        self.assertEqual(receipt["execution_scope"],
                         "Built and image-validated; not flashed or run on hardware")
        self.assertEqual(receipt["sha256"], image_hash)
        self.assertEqual(receipt["bytes"], len(image))
        self.assertEqual(receipt["source_hash_semantics"],
                         "source_sha256 is SHA-256 after CRLF and CR newlines are normalized to LF")
        self.assertEqual(receipt["source_sha256"]["specimens/tx-burst-timing/src/main.cpp"],
                         _normalized_lf_sha256(SOURCE_PATH))
        self.assertEqual(receipt["source_sha256"]["specimens/tx-burst-timing/platformio.ini"],
                         _normalized_lf_sha256(PIO_PATH))
        self.assertRegex(
            receipt["source_sha256_raw_worktree_bytes"]["specimens/tx-burst-timing/src/main.cpp"],
            r"^[0-9A-F]{64}$",
        )
        self.assertRegex(
            receipt["source_sha256_raw_worktree_bytes"]["specimens/tx-burst-timing/platformio.ini"],
            r"^[0-9A-F]{64}$",
        )
        legacy = receipt["pinned_legacy_reference"]
        self.assertEqual(legacy["source_path"], "specimens/tx/src/main.cpp")
        legacy_path = ROOT / legacy["source_path"]
        self.assertEqual(legacy["source_sha256"], _normalized_lf_sha256(legacy_path))
        self.assertRegex(legacy["source_sha256_raw_worktree_bytes"], r"^[0-9A-F]{64}$")
        self.assertEqual(legacy["source_sha256"],
                         "BE83A2E346AD8CDC0FF60BE468AB2F25112734C94D1007613469E60E21D25C8D")
        self.assertTrue(legacy["source_file_preserved"])
        self.assertEqual(legacy["baseline_image_sha256"],
                         "21C74452627063A7196C37582053A726B266EC0D7051A0D337C2CAAFC0302E6B")
        self.assertEqual(receipt["telemetry_scope"]["rf_edge_measurement"], False)
        self.assertEqual(receipt["telemetry_scope"]["sdk_hard_gate_deadline_ms"], 100)

        local_line = f"{image_hash}  {IMAGE_PATH.name}"
        global_line = f"{image_hash}  tx-burst-timing-0.1.22/{IMAGE_PATH.name}"
        self.assertIn(local_line, LOCAL_CHECKSUMS.read_text(encoding="ascii").splitlines())
        self.assertIn(global_line, GLOBAL_CHECKSUMS.read_text(encoding="ascii").splitlines())

        for token in (
            b"TX_BURST_TIMING clock=micros_gate_readback",
            b"radio_off=%u trace_complete=%u edge_count=%u",
            b"max_lateness_us=%lu edges_us=",
            b"TX_STARTING pattern=4x10ms-on/10ms-off",
        ):
            with self.subTest(token=token):
                self.assertIn(token, image)


class TxGateReadbackAck0124Tests(unittest.TestCase):
    def test_target_reports_absolute_cpu_epoch_and_off_state_binary_sync(self) -> None:
        source = SOURCE_0124_PATH.read_text(encoding="utf-8")
        self.assertIn("epoch_us=%08lX", source)
        self.assertIn('command == "TX SYNC"', source)
        self.assertIn("requestOffsetUs", source)
        self.assertIn("readbackOffsetUs", source)
        self.assertIn("setToneburstGate", source)
        self.assertIn('uint8_t response[9] = {\'T\'};', source)
        self.assertIn("memcpy(response + 1, &commandReceivedUs", source)
        self.assertIn("memcpy(response + 5, &responseStartedUs", source)
        self.assertIn("toneburstEpochUs = firstGateRequestUs", source)

    def test_versioned_target_emits_gate_on_readback_before_receiver_go_can_follow(self) -> None:
        source = SOURCE_0124_PATH.read_text(encoding="utf-8")
        profile = PIO_0124_PATH.read_text(encoding="utf-8")
        self.assertIn('SDR_FIRMWARE_VERSION=\\"0.1.24\\"', profile)
        active = source[source.index("void startTx("):source.index("void printToneburstGate(")]
        pre_gate = active.index('Serial.println("TX_BURST_ACK profile=4x10ms gate=off")')
        flush = active.index("Serial.flush();", pre_gate)
        gate = active.index(
            "setToneburstGate(true, firstGateRequestUs, firstGateReadbackUs)", flush)
        edge = active.index("recordToneburstEdge(true, firstGateRequestUs,", gate)
        readback_ack = active.index(
            'Serial.println("TX_BURST_STARTED profile=4x10ms gate_on_readback=1")', edge)
        self.assertLess(pre_gate, flush)
        self.assertLess(flush, gate)
        self.assertLess(gate, edge)
        self.assertLess(edge, readback_ack)
        self.assertIn("software readback, not an RF edge", active)

    def test_receipt_and_image_bind_both_bounded_start_acknowledgements(self) -> None:
        receipt = json.loads(RECEIPT_0124_PATH.read_text(encoding="utf-8"))
        image = IMAGE_0124_PATH.read_bytes()
        self.assertEqual(receipt["specimen"], "tx-fixed-2412-timing-0.1.24")
        self.assertEqual(receipt["build_environment"], "fixed2412timing0124")
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["sha256"], hashlib.sha256(image).hexdigest().upper())
        self.assertTrue(receipt["command_ack"]["emitted_before_first_gate_enable"])
        self.assertEqual(receipt["post_gate_readback_ack"]["wire_line_body"],
                         "TX_BURST_STARTED profile=4x10ms gate_on_readback=1")
        self.assertTrue(receipt["post_gate_readback_ack"][
            "emitted_after_gate_register_on_readback"])
        self.assertEqual(receipt["absolute_toneburst_epoch"]["meaning"],
                         "ESP8266 micros() value immediately before the first gate-register-on write")
        self.assertEqual(receipt["telemetry_scope"]["schedule"],
                         "absolute micros() targets from the first gate-on register-write request")
        self.assertIn(b"TX_BURST_STARTED profile=4x10ms gate_on_readback=1", image)


if __name__ == "__main__":
    unittest.main()

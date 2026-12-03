from __future__ import annotations

import sys
import unittest
import json
import shutil
import tempfile
from unittest.mock import patch
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(1, str(ROOT / "tools"))

from sdr8266.raw32_tx_arm_probe import (  # noqa: E402
    ARM_COMMAND,
    ARM_RESPONSE_MAX_BYTES,
    ESTOP_COMMAND,
    FORBIDDEN_START_COMMAND,
    classify_arm_capture,
    parse_fields,
    parse_info_capture,
    stop_capture_passes,
    tx_info_safe_off,
)
from sdr8266.serial_byte_capture import (  # noqa: E402
    BufferedSerialReader,
    SerialLineCapture,
    SerialReadChunk,
    capture_serial_line,
)
from sdr8266.raw32_tx_arm_probe import procedure_manifest  # noqa: E402
from analyze_raw32_tx_arm_probe import (  # noqa: E402
    _arm_pre_write_guard_matches,
    _arm_response_timing,
    _capture_from_receipt,
    _capture_order_ok,
    _command_write_ok,
    _restore_guard_passes,
    _tx_off_helper_report_passes,
)
from run_raw32_tx_arm_probe import (  # noqa: E402
    _capture_protocol,
    _pre_restore_safe_off_guard,
    _restore_board_b,
)
from preregister_raw32_tx_arm_probe import validate_preflight  # noqa: E402
from sdr8266 import rawburst_capture, serialbench  # noqa: E402


class BytesSerial:
    def __init__(self, payload: bytes, timeout: float | None = 0.02) -> None:
        self.payload = bytearray(payload)
        self.timeout = timeout

    def read(self, size: int) -> bytes:
        result = bytes(self.payload[:size])
        del self.payload[:size]
        return result


class AvailableBytesSerial(BytesSerial):
    @property
    def in_waiting(self) -> int:
        return len(self.payload)


class ProbeSerial:
    def __init__(self, *, fail_arm_read: bool = False,
                 startup_bytes: bytes = b"") -> None:
        self.timeout: float | None = 0.25
        self.incoming = bytearray(startup_bytes)
        self.writes: list[bytes] = []
        self.fail_arm_read = fail_arm_read
        self.fail_next_read = False

    @property
    def in_waiting(self) -> int:
        return len(self.incoming)

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    @staticmethod
    def info_line() -> bytes:
        info = {
            "type": "info", "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.24",
            "protocol": 1, "chip": "ESP8266EX", "flash_bytes": 4_194_304,
            "cpu_mhz": 80, "serial_baud": 115200, "radio": "off", "channel": 0,
            "center_mhz": 0, "tx_pll_offset_units": 0, "tone_gate_off_readback": True,
            "pbus_teardown_ok": True, "manual_mode_off_readback": True,
            "wifi_off_readback": True, "tx_clock_disable_issued": True,
            "tx_clock_readback": False, "tx_clock_readback_available": False,
            "shutdown_checks_passed": True,
        }
        return json.dumps(info).encode("ascii") + b"\n"

    def write(self, command: bytes) -> int:
        self.writes.append(command)
        if command == b"INFO\n":
            self.incoming.extend(self.info_line())
        elif command == ARM_COMMAND:
            if self.fail_arm_read:
                self.fail_next_read = True
            else:
                self.incoming.extend(
                    b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
                    b"arm_ms=5000 radio=armed tx_clock_disable_issued=1 "
                    b"arm_tone_gate_off_readback=1\n")
        elif command == ESTOP_COMMAND:
            self.incoming.extend(
                b"TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 "
                b"previous_active=0 previous_gate_active=0 tx_mode=none gate_off_readback=1 "
                b"pbus_teardown_ok=1 manual_mode_off_readback=1 wifi_off_readback=1 "
                b"tx_clock_disable_issued=1 tx_clock_readback=false\n")
        return len(command)

    def flush(self) -> None:
        pass

    def read(self, size: int) -> bytes:
        if self.fail_next_read:
            self.fail_next_read = False
            raise OSError("synthetic byte-read failure after ARM")
        result = bytes(self.incoming[:size])
        del self.incoming[:size]
        return result


class TrailingInfoProbeSerial(ProbeSerial):
    def write(self, command: bytes) -> int:
        written = super().write(command)
        if command == b"INFO\n":
            self.incoming.extend(b"UNEXPECTED\n")
        return written


class DriverQueuedTrailingInfoProbeSerial(ProbeSerial):
    def __init__(self) -> None:
        super().__init__()
        self._visible_info_bytes: int | None = None
        self._extra_visible = False

    @property
    def in_waiting(self) -> int:
        if self._visible_info_bytes is not None and not self._extra_visible:
            return min(len(self.incoming), self._visible_info_bytes)
        return len(self.incoming)

    def write(self, command: bytes) -> int:
        written = super().write(command)
        if command == b"INFO\n":
            self._visible_info_bytes = len(ProbeSerial.info_line())
            self.incoming.extend(b"UNEXPECTED\n")
        return written

    def read(self, size: int) -> bytes:
        result = super().read(size)
        if (self._visible_info_bytes is not None and
                len(self.incoming) == len(b"UNEXPECTED\n")):
            self._extra_visible = True
        return result


def _capture(payload: bytes, *, timeout_s: float = 0.05):
    return capture_serial_line(BytesSerial(payload), timeout_s=timeout_s)


class Raw32TxArmProbeProtocolTests(unittest.TestCase):
    def test_preflight_validator_accepts_collector_receiver_end_state_schema(self) -> None:
        preflight_dir = ROOT / "evidence/physical/raw32-tx-arm-probe/preflight-20261202T033352Z"
        collection, bindings = validate_preflight(
            preflight_dir / "collection.json", require_fresh=False)
        self.assertEqual(set(bindings["boards"]), set("ABC"))
        self.assertTrue(collection["all_devices_radio_off_verified"])
        board_a = json.loads((preflight_dir / "board-a.json").read_text(encoding="utf-8"))
        self.assertNotIn("radio_off_verified", board_a)
        self.assertTrue(board_a["radio_off_verified_at_collection_end"])

        with tempfile.TemporaryDirectory(
                prefix="preflight-schema-test-",
                dir=ROOT / "evidence/physical/raw32-tx-arm-probe") as temporary:
            copied = Path(temporary)
            for source in preflight_dir.iterdir():
                shutil.copy2(source, copied / source.name)
            altered = json.loads((copied / "board-a.json").read_text(encoding="utf-8"))
            altered["radio_off_verified_at_collection_end"] = False
            (copied / "board-a.json").write_text(
                json.dumps(altered), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not centered and firmware-radio-off"):
                validate_preflight(copied / "collection.json", require_fresh=False)

    def test_probe_commands_have_no_tx_start(self) -> None:
        self.assertEqual(ARM_COMMAND, b"TX ARM LOW_POWER_ISM_2412\n")
        self.assertEqual(ESTOP_COMMAND, b"TX ESTOP\n")
        self.assertEqual(FORBIDDEN_START_COMMAND, b"TX START\n")

    def test_frozen_procedure_binds_arm_stop_and_safe_off_caps(self) -> None:
        procedure = procedure_manifest()
        self.assertEqual(procedure["arm_command_max_count"], 1)
        self.assertEqual(procedure["start_command_max_count"], 0)
        self.assertEqual(procedure["arm_response_max_bytes"], 512)
        self.assertEqual(procedure["initial_run_board_b_estop_write_max_count"], 9)
        self.assertEqual(procedure["manual_recovery_attempt_board_b_estop_write_max_count"], 4)
        self.assertIn("Append-only", procedure["manual_recovery_attempts"])
        self.assertIn("Additional unique", procedure["arm_ack_extra_fields_policy"])
        self.assertIn("not a radio-off", procedure["arm_condition_rf_interpretation"])

    def test_complete_expected_arm_ack_passes(self) -> None:
        response = (
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
            b"arm_ms=5000 radio=armed tx_clock_disable_issued=1 "
            b"arm_tone_gate_off_readback=1\r\n")
        result = classify_arm_capture(_capture(response))
        self.assertEqual(result["classification"], "COMPLETE_EXPECTED_ACK")
        self.assertEqual(result["terminator"], "CRLF")
        self.assertTrue(result["expected_fields_match"])

    def test_full_retained_tx024_arm_ack_fits_and_replays(self) -> None:
        line = (
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
            b"arm_ms=5000 radio=armed tx_clock_disable_issued=1 "
            b"tx_clock_readback_available=false arm_tone_register_readback=0x00030400 "
            b"arm_tone_gate_off_readback=1 phy_xtal_selector_sampled=1 "
            b"requested_offset_helper_called=false\r\n")
        self.assertEqual(len(line), 281)
        self.assertGreaterEqual(ARM_RESPONSE_MAX_BYTES, len(line))
        result = classify_arm_capture(capture_serial_line(
            BytesSerial(line), timeout_s=1.0, max_bytes=ARM_RESPONSE_MAX_BYTES))
        self.assertEqual(result["classification"], "COMPLETE_EXPECTED_ACK")
        self.assertEqual(result["raw_bytes_length"], len(line))

    def test_complete_center_24_is_profile_mismatch(self) -> None:
        result = classify_arm_capture(
            _capture(b"TX_ARMED channel=1 center_mhz=24\n"))
        self.assertEqual(result["classification"], "COMPLETE_PROFILE_MISMATCH")
        self.assertFalse(result["expected_fields_match"])

    def test_partial_center_24_is_truncated_not_a_profile_result(self) -> None:
        capture = capture_serial_line(BytesSerial(b"TX_ARMED channel=1 center_mhz=24"),
                                      timeout_s=0.05)
        result = classify_arm_capture(capture)
        self.assertEqual(result["classification"], "TRUNCATED")
        self.assertFalse(result["complete_line"])
        self.assertEqual(result["raw_bytes_hex"],
                         b"TX_ARMED channel=1 center_mhz=24".hex().upper())

    def test_zero_byte_timeout_is_distinct_from_partial_timeout(self) -> None:
        result = classify_arm_capture(_capture(b""))
        self.assertEqual(result["classification"], "EMPTY_TIMEOUT")
        self.assertEqual(result["raw_bytes_length"], 0)

    def test_analyzer_replays_complete_capture_metadata(self) -> None:
        capture = capture_serial_line(BytesSerial(b"TX_ARMED channel=1\n"),
                                      timeout_s=0.05, max_bytes=256)
        replay, valid = _capture_from_receipt(capture.to_dict())
        self.assertTrue(valid)
        self.assertEqual(replay.data, b"TX_ARMED channel=1\n")

    def test_analyzer_rejects_terminator_not_supported_by_raw_bytes(self) -> None:
        capture = capture_serial_line(BytesSerial(b"TX_ARMED channel=1\n"),
                                      timeout_s=0.05, max_bytes=256)
        receipt = capture.to_dict()
        receipt["terminator"] = "CRLF"
        _replay, valid = _capture_from_receipt(receipt)
        self.assertFalse(valid)

    def test_analyzer_rejects_nonmonotonic_chunk_timing(self) -> None:
        capture = capture_serial_line(BytesSerial(b"OK\n"), timeout_s=0.05)
        receipt = capture.to_dict()
        receipt["chunks"][1]["start_monotonic_ns"] = receipt["chunks"][0]["complete_monotonic_ns"] - 1
        _replay, valid = _capture_from_receipt(receipt)
        self.assertFalse(valid)

    def test_analyzer_accepts_batched_serial_and_replay_buffer_chunks(self) -> None:
        reader = BufferedSerialReader(AvailableBytesSerial(b"ACK\nNEXT\n"))
        first = capture_serial_line(reader, timeout_s=0.05, read_available=True)
        reader.unread(first.trailing_bytes)
        second = capture_serial_line(reader, timeout_s=0.05, read_available=True)
        for capture in (first, second):
            with self.subTest(read_source=capture.chunks[0].read_source):
                replay, valid = _capture_from_receipt(capture.to_dict())
                self.assertTrue(valid)
                self.assertEqual(replay.data, capture.data)
        self.assertGreater(first.chunks[0].requested_bytes, 1)
        self.assertEqual(second.chunks[0].read_source, "replay-buffer")

    def test_analyzer_rejects_unbounded_chunk_request_and_missing_source(self) -> None:
        capture = capture_serial_line(
            AvailableBytesSerial(b"ACK\n"), timeout_s=0.05,
            max_bytes=16, read_available=True)
        oversized = capture.to_dict()
        oversized["chunks"][0]["requested_bytes"] = 17
        _replay, valid_oversized = _capture_from_receipt(oversized)
        self.assertFalse(valid_oversized)
        missing_source = capture.to_dict()
        del missing_source["chunks"][0]["read_source"]
        _replay, valid_missing_source = _capture_from_receipt(missing_source)
        self.assertFalse(valid_missing_source)

    def test_analyzer_ties_capture_to_command_order_and_deadline(self) -> None:
        timeout_s = 0.05
        capture = capture_serial_line(BytesSerial(b"OK\n"), timeout_s=timeout_s)
        receipt = capture.to_dict()
        prior = {"write_complete_monotonic_ns": capture.started_monotonic_ns - 1}
        next_write = {"write_start_monotonic_ns": capture.completed_monotonic_ns + 1}
        self.assertTrue(_capture_order_ok(receipt, prior, next_write, timeout_s=timeout_s))
        prior["write_complete_monotonic_ns"] += 2
        self.assertFalse(_capture_order_ok(receipt, prior, next_write, timeout_s=timeout_s))
        prior["write_complete_monotonic_ns"] = capture.started_monotonic_ns - 1
        shorter = dict(receipt)
        shorter["deadline_monotonic_ns"] = capture.started_monotonic_ns + 1_000_000
        self.assertTrue(_capture_order_ok(
            shorter, prior, next_write, timeout_s=timeout_s, exact_deadline=False))

    def test_empty_timeout_is_not_reported_as_a_late_reply(self) -> None:
        capture = capture_serial_line(BytesSerial(b""), timeout_s=0.01)
        timing = _arm_response_timing(
            capture, capture.started_monotonic_ns - 300_000_000)
        self.assertIsNone(timing["first_nonempty_chunk_read_completion_after_arm_write_ns"])
        self.assertIsNone(timing["complete_line_after_arm_write_ns"])
        self.assertFalse(timing["first_chunk_completion_elapsed_exceeds_prior_read_timeout"])

    def test_complete_line_latency_uses_first_chunk_read_completion(self) -> None:
        capture = capture_serial_line(BytesSerial(b"ACK\n"), timeout_s=0.05)
        timing = _arm_response_timing(
            capture, capture.started_monotonic_ns - 300_000_000)
        self.assertEqual(timing["first_nonempty_chunk_read_completion_after_arm_write_ns"],
                         capture.chunks[0].complete_monotonic_ns -
                         (capture.started_monotonic_ns - 300_000_000))
        self.assertEqual(timing["complete_line_after_arm_write_ns"],
                         capture.completed_monotonic_ns -
                         (capture.started_monotonic_ns - 300_000_000))
        self.assertGreater(timing["complete_line_after_arm_write_ns"], 250_000_000)
        self.assertTrue(timing["first_chunk_completion_elapsed_exceeds_prior_read_timeout"])

    def test_first_nonempty_read_after_prefix_is_the_timeout_metric(self) -> None:
        prefix = b"TX_ARMED channel=1 center_mhz=24"
        payload = prefix + b"12\n"
        started = 1_000_000_000
        chunks = []
        cursor = started
        for index, value in enumerate(payload):
            wait_ns = 300_000_000 if index == len(prefix) else 1_000
            chunks.append(SerialReadChunk(
                data=bytes([value]), requested_bytes=1, timeout_s_applied=1.0,
                start_monotonic_ns=cursor, complete_monotonic_ns=cursor + wait_ns))
            cursor += wait_ns + 1_000
        capture = SerialLineCapture(
            data=payload, trailing_bytes=b"", chunks=tuple(chunks), terminator="LF",
            completion_reason="terminator", empty_read_observed=False,
            empty_read_monotonic_ns=None, started_monotonic_ns=started,
            completed_monotonic_ns=chunks[-1].complete_monotonic_ns,
            deadline_monotonic_ns=started + 1_000_000_000, max_bytes=512)
        timing = _arm_response_timing(capture, started - 10_000_000)
        self.assertEqual(timing["first_post_prefix_nonempty_serial_read_wait_ns"],
                         300_000_000)
        self.assertTrue(timing["read_wait_after_historical_partial_prefix_exceeds_prior_timeout"])

    def test_historical_prefix_and_remainder_in_one_chunk_has_no_interbyte_wait(self) -> None:
        payload = b"TX_ARMED channel=1 center_mhz=24" + b"12\n"
        capture = capture_serial_line(
            AvailableBytesSerial(payload), timeout_s=0.05,
            read_available=True)
        timing = _arm_response_timing(
            capture, capture.started_monotonic_ns - 10_000_000)
        self.assertTrue(timing["historical_prefix_observed"])
        self.assertTrue(timing["historical_prefix_and_remainder_shared_serial_chunk"])
        self.assertIsNone(timing["first_post_prefix_nonempty_serial_read_wait_ns"])
        self.assertEqual(
            timing["historical_prefix_timing_status"],
            "PREFIX_AND_REMAINDER_SHARED_SERIAL_CHUNK; later reads do not measure inter-byte wait")

    def test_later_empty_timeout_cannot_masquerade_as_shared_chunk_interbyte_wait(self) -> None:
        prefix = b"TX_ARMED channel=1 center_mhz=24"
        first = SerialReadChunk(
            data=prefix + b"12", requested_bytes=len(prefix) + 2,
            timeout_s_applied=0.25, start_monotonic_ns=1_000_000_000,
            complete_monotonic_ns=1_001_000_000)
        empty = SerialReadChunk(
            data=b"", requested_bytes=1, timeout_s_applied=0.25,
            start_monotonic_ns=1_002_000_000,
            complete_monotonic_ns=1_302_000_000)
        capture = SerialLineCapture(
            data=prefix + b"12", trailing_bytes=b"", chunks=(first, empty),
            terminator=None, completion_reason="empty-read", empty_read_observed=True,
            empty_read_monotonic_ns=empty.complete_monotonic_ns,
            started_monotonic_ns=first.start_monotonic_ns,
            completed_monotonic_ns=empty.complete_monotonic_ns,
            deadline_monotonic_ns=1_500_000_000, max_bytes=512)
        timing = _arm_response_timing(capture, first.start_monotonic_ns - 10_000_000)
        self.assertTrue(timing["historical_prefix_and_remainder_shared_serial_chunk"])
        self.assertTrue(timing["first_post_prefix_serial_read_was_empty"])
        self.assertEqual(timing["first_post_prefix_serial_read_wait_ns"], 300_000_000)
        self.assertIsNone(timing["first_post_prefix_nonempty_serial_read_wait_ns"])
        self.assertFalse(
            timing["read_wait_after_historical_partial_prefix_exceeds_prior_timeout"])

    def test_empty_serial_read_after_historical_prefix_is_reported(self) -> None:
        prefix = b"TX_ARMED channel=1 center_mhz=24"
        first = SerialReadChunk(
            data=prefix, requested_bytes=len(prefix), timeout_s_applied=0.25,
            start_monotonic_ns=1_000_000_000,
            complete_monotonic_ns=1_001_000_000)
        empty = SerialReadChunk(
            data=b"", requested_bytes=1, timeout_s_applied=0.25,
            start_monotonic_ns=1_002_000_000,
            complete_monotonic_ns=1_302_000_000)
        capture = SerialLineCapture(
            data=prefix, trailing_bytes=b"", chunks=(first, empty), terminator=None,
            completion_reason="empty-read", empty_read_observed=True,
            empty_read_monotonic_ns=empty.complete_monotonic_ns,
            started_monotonic_ns=first.start_monotonic_ns,
            completed_monotonic_ns=empty.complete_monotonic_ns,
            deadline_monotonic_ns=1_500_000_000, max_bytes=512)
        timing = _arm_response_timing(capture, first.start_monotonic_ns - 10_000_000)
        self.assertTrue(timing["post_prefix_serial_read_observed"])
        self.assertTrue(timing["post_prefix_empty_serial_read_observed"])
        self.assertEqual(timing["first_post_prefix_serial_read_wait_ns"],
                         300_000_000)
        self.assertEqual(
            timing["historical_prefix_timing_status"],
            "EMPTY_POST_PREFIX_SERIAL_READ_OBSERVED")

    def test_helper_estop_receipt_replays_and_enforces_write_cap(self) -> None:
        stop_line = (
            "TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 "
            "previous_active=0 previous_gate_active=0 tx_mode=none gate_off_readback=1 "
            "pbus_teardown_ok=1 manual_mode_off_readback=1 wifi_off_readback=1 "
            "tx_clock_disable_issued=1 tx_clock_readback=false")
        stop_fields = parse_fields(stop_line, "TX_STOPPED ")
        report = {
            "result": "PASS", "radio_off_verified": True,
            "stop_command_attempt_count": 2,
            "stop_response": stop_line, "stop_fields": stop_fields,
            "final_info": ProbeSerial.info_line()[:-1],
        }
        import json
        report["final_info"] = json.loads(report["final_info"])
        self.assertTrue(_tx_off_helper_report_passes(report))
        report["stop_command_attempt_count"] = 3
        self.assertFalse(_tx_off_helper_report_passes(report))

    @staticmethod
    def _tx018_safe_info() -> dict[str, object]:
        return {
            "type": "info", "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
            "protocol": 1, "chip": "ESP8266EX", "cpu_mhz": 80,
            "flash_bytes": 4_194_304, "radio": "off", "channel": 0, "center_mhz": 0,
            "tx_pll_offset_units": 0, "shutdown_checks_passed": True,
            "tone_gate_off_readback": True, "pbus_teardown_ok": True,
            "manual_mode_off_readback": True, "wifi_off_readback": True,
            "tx_clock_disable_issued": True, "tx_clock_readback": False,
            "tx_clock_readback_available": False,
        }

    def test_restore_guard_accepts_exact_restored_tx018_status_only(self) -> None:
        info = self._tx018_safe_info()
        observed = dict(info)
        status = {
            "result": "PASS", "action": "status", "radio_off_verified": True,
            "shutdown_checks_passed": True, "firmware": info,
        }
        with (patch("run_raw32_tx_arm_probe.txprobe.validate_candidate_fingerprint"),
              patch("run_raw32_tx_arm_probe.rawburst._connect", return_value=ProbeSerial()),
              patch("run_raw32_tx_arm_probe.txprobe._read_info", return_value=observed),
              patch("run_raw32_tx_arm_probe.txcontrol.operate_tx_fixture", return_value=status)):
            guard = _pre_restore_safe_off_guard("COM24", "fingerprint")
        self.assertEqual(guard["guard_kind"], "already-restored-tx018-status")
        self.assertEqual(guard["result"], "PASS")
        self.assertEqual(guard["stop_command_attempt_count"], 0)
        self.assertTrue(_restore_guard_passes(guard))

    def test_restore_guard_rejects_unsupported_or_unsafe_tx018_profiles(self) -> None:
        observed = self._tx018_safe_info()
        observed["version"] = "0.1.17"
        with (patch("run_raw32_tx_arm_probe.txprobe.validate_candidate_fingerprint"),
              patch("run_raw32_tx_arm_probe.rawburst._connect", return_value=ProbeSerial()),
              patch("run_raw32_tx_arm_probe.txprobe._read_info", return_value=observed),
              patch("run_raw32_tx_arm_probe.txcontrol.operate_tx_fixture") as status):
            unsupported = _pre_restore_safe_off_guard("COM24", "fingerprint")
        self.assertEqual(unsupported["result"], "FAIL")
        status.assert_not_called()
        info = self._tx018_safe_info()
        with (patch("run_raw32_tx_arm_probe.txprobe.validate_candidate_fingerprint"),
              patch("run_raw32_tx_arm_probe.rawburst._connect", return_value=ProbeSerial()),
              patch("run_raw32_tx_arm_probe.txprobe._read_info", return_value=info),
              patch("run_raw32_tx_arm_probe.txcontrol.operate_tx_fixture",
                    side_effect=RuntimeError("not safe-off"))):
            unsafe = _pre_restore_safe_off_guard("COM24", "fingerprint")
        self.assertEqual(unsafe["result"], "FAIL")
        self.assertFalse(_restore_guard_passes(unsafe))

    def test_restore_guard_keeps_tx024_estop_path(self) -> None:
        info = ProbeSerial.info_line()
        import json
        observed = json.loads(info)
        expected = {"result": "PASS", "radio_off_verified": True,
                    "stop_command_attempt_count": 1}
        with (patch("run_raw32_tx_arm_probe.txprobe.validate_candidate_fingerprint"),
              patch("run_raw32_tx_arm_probe.rawburst._connect", return_value=ProbeSerial()),
              patch("run_raw32_tx_arm_probe.txprobe._read_info", return_value=observed),
              patch("run_raw32_tx_arm_probe.txprobe.verify_tx_off_port",
                    return_value=dict(expected)) as estop):
            guard = _pre_restore_safe_off_guard("COM24", "fingerprint")
        self.assertEqual(guard["guard_kind"], "tx024-estop")
        self.assertEqual(guard["result"], "PASS")
        estop.assert_called_once_with("COM24", "fingerprint")

    def test_analyzer_checks_tx018_status_profile_instead_of_trusting_label(self) -> None:
        info = self._tx018_safe_info()
        guard = {
            "guard_kind": "already-restored-tx018-status", "result": "PASS",
            "action": "status", "stop_command_attempt_count": 0,
            "radio_off_verified": True, "shutdown_checks_passed": True,
            "final_info": info,
        }
        self.assertTrue(_restore_guard_passes(guard))
        guard["final_info"] = {**info, "version": "0.1.17"}
        self.assertFalse(_restore_guard_passes(guard))
        guard["final_info"] = {**info, "radio": "tx"}
        self.assertFalse(_restore_guard_passes(guard))

    def test_manual_restore_retry_passes_after_exact_tx018_is_already_running(self) -> None:
        info = self._tx018_safe_info()
        status = {
            "result": "PASS", "action": "status", "radio_off_verified": True,
            "shutdown_checks_passed": True, "firmware": info,
        }
        plan = {
            "boards": {"B": {"usb_identity_sha256": "fingerprint"}},
            "artifacts": {"restore_B": {
                "image_file": "dist/tx-0.1.18/image.bin",
                "image_sha256": "A" * 64, "image_bytes": 4,
            }},
        }
        flash_result = {
            "readback_sha256_check": "PASS",
            "readback": {"readback_sha256": "A" * 64, "readback_bytes": 4},
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            restoration_path = root / "restoration.json"
            output_dir = root / "run"
            with (patch("run_raw32_tx_arm_probe.txprobe.validate_candidate_fingerprint"),
                  patch("run_raw32_tx_arm_probe.rawburst._connect", return_value=ProbeSerial()),
                  patch("run_raw32_tx_arm_probe.txprobe._read_info", return_value=info),
                  patch("run_raw32_tx_arm_probe.txcontrol.operate_tx_fixture",
                        return_value=status),
                  patch("run_raw32_tx_arm_probe._flash_image", return_value=flash_result) as flash,
                  patch("run_raw32_tx_arm_probe._postflight", return_value={"result": "PASS"})):
                result = _restore_board_b(
                    {"B": "COM24"}, plan, {"flash_attempted": True},
                    restoration_path, output_dir)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["target_safe_off_before_restore"]["guard_kind"],
                         "already-restored-tx018-status")
        self.assertEqual(result["restored_B"]["result"], "PASS")
        flash.assert_called_once()

    def test_arm_command_gate_requires_full_write_and_exact_bytes(self) -> None:
        expected = ARM_COMMAND
        entry = {
            "command_ascii": expected.decode("ascii"),
            "command_hex": expected.hex().upper(),
            "bytes_requested": len(expected),
            "bytes_written": len(expected),
            "write_result": "PASS",
            "write_start_monotonic_ns": 10,
            "write_complete_monotonic_ns": 20,
            "pre_write_guard_passed": True,
            "pre_write_guard": {
                "pushback_bytes": 0,
                "serial_driver_bytes_waiting": 0,
                "total_observed_bytes_waiting": 0,
                "observed_monotonic_ns": 9,
                "scope": "instantaneous host queue check; bytes arriving afterward are not covered",
            },
        }
        self.assertTrue(_command_write_ok(entry, expected))
        protocol = {"pre_arm_buffer_state_immediately_before_write":
                    dict(entry["pre_write_guard"])}
        self.assertTrue(_arm_pre_write_guard_matches(protocol, entry))
        mismatched_protocol = {"pre_arm_buffer_state_immediately_before_write": {
            **entry["pre_write_guard"], "observed_monotonic_ns": 8}}
        self.assertFalse(_arm_pre_write_guard_matches(mismatched_protocol, entry))
        entry["pre_write_guard_passed"] = False
        self.assertFalse(_command_write_ok(entry, expected))
        entry["pre_write_guard_passed"] = True
        entry["pre_write_guard"]["observed_monotonic_ns"] = 21
        self.assertFalse(_command_write_ok(entry, expected))
        self.assertFalse(_arm_pre_write_guard_matches(
            {"pre_arm_buffer_state_immediately_before_write":
             dict(entry["pre_write_guard"])}, entry))
        entry["pre_write_guard"]["observed_monotonic_ns"] = 9
        entry["bytes_written"] = len(expected) - 1
        self.assertFalse(_command_write_ok(entry, expected))

    def test_probe_sends_one_arm_then_estop_and_info(self) -> None:
        serial_port = ProbeSerial()
        with (patch.object(serialbench, "validate_candidate_fingerprint"),
              patch.object(rawburst_capture, "_connect", return_value=serial_port),
              patch("run_raw32_tx_arm_probe.time.sleep")):
            result = _capture_protocol("COM24", "fingerprint")
        self.assertEqual(serial_port.writes.count(ARM_COMMAND), 1)
        self.assertEqual(serial_port.writes.count(ESTOP_COMMAND), 1)
        self.assertNotIn(FORBIDDEN_START_COMMAND, serial_port.writes)
        self.assertTrue(result["arm_write_passed"])
        self.assertEqual(result["arm_classification"]["classification"],
                         "COMPLETE_EXPECTED_ACK")
        self.assertEqual(result["stop_result"], "PASS")
        self.assertTrue(result["post_stop_safe_off"])

    def test_chunked_boot_noise_and_hello_are_preserved_before_info(self) -> None:
        hello = b'{"type":"hello","firmware":"sdr8266-tx-fixed-2412"}\n'
        serial_port = ProbeSerial(startup_bytes=b"BOOT radio=off\n" + hello)
        with (patch.object(serialbench, "validate_candidate_fingerprint"),
              patch.object(rawburst_capture, "_connect", return_value=serial_port),
              patch("run_raw32_tx_arm_probe.time.sleep")):
            result = _capture_protocol("COM24", "fingerprint")
        self.assertEqual(result["pre_arm_info"]["result"], "PASS")
        self.assertEqual(len(result["pre_arm_info"]["lines"]), 2)
        self.assertEqual(
            result["pre_arm_info"]["lines"][0]["chunks"][0]["read_source"],
            "replay-buffer")
        self.assertEqual(result["pre_arm_info"]["info"]["type"], "info")
        self.assertEqual(
            result["pre_arm_buffer_state_after_info"]["total_observed_bytes_waiting"], 0)
        self.assertEqual(serial_port.writes.count(ARM_COMMAND), 1)
        self.assertNotIn(FORBIDDEN_START_COMMAND, serial_port.writes)

    def test_incomplete_safe_off_info_never_sends_arm(self) -> None:
        serial_port = ProbeSerial()
        with (patch.object(serialbench, "validate_candidate_fingerprint"),
              patch.object(rawburst_capture, "_connect", return_value=serial_port),
              patch("run_raw32_tx_arm_probe.time.sleep"),
              patch("run_raw32_tx_arm_probe.method.tx_info_safe_off", return_value=False)):
            with self.assertRaisesRegex(RuntimeError, "complete safe-off INFO"):
                _capture_protocol("COM24", "fingerprint")
        self.assertNotIn(ARM_COMMAND, serial_port.writes)
        self.assertNotIn(FORBIDDEN_START_COMMAND, serial_port.writes)

    def test_buffered_unexpected_bytes_after_info_never_send_arm(self) -> None:
        serial_port = TrailingInfoProbeSerial()
        with (patch.object(serialbench, "validate_candidate_fingerprint"),
              patch.object(rawburst_capture, "_connect", return_value=serial_port),
              patch("run_raw32_tx_arm_probe.time.sleep")):
            with self.assertRaisesRegex(RuntimeError, "buffered after safe-off INFO"):
                _capture_protocol("COM24", "fingerprint")
        self.assertNotIn(ARM_COMMAND, serial_port.writes)
        self.assertNotIn(FORBIDDEN_START_COMMAND, serial_port.writes)

    def test_driver_queue_after_info_terminator_never_sends_arm(self) -> None:
        serial_port = DriverQueuedTrailingInfoProbeSerial()
        with (patch.object(serialbench, "validate_candidate_fingerprint"),
              patch.object(rawburst_capture, "_connect", return_value=serial_port),
              patch("run_raw32_tx_arm_probe.time.sleep")):
            with self.assertRaisesRegex(RuntimeError, "bytes remained buffered"):
                _capture_protocol("COM24", "fingerprint")
        self.assertNotIn(ARM_COMMAND, serial_port.writes)
        self.assertNotIn(FORBIDDEN_START_COMMAND, serial_port.writes)

    def test_probe_estops_after_arm_read_exception_without_retrying_arm(self) -> None:
        serial_port = ProbeSerial(fail_arm_read=True)
        with (patch.object(serialbench, "validate_candidate_fingerprint"),
              patch.object(rawburst_capture, "_connect", return_value=serial_port),
              patch("run_raw32_tx_arm_probe.time.sleep")):
            result = _capture_protocol("COM24", "fingerprint")
        self.assertEqual(serial_port.writes.count(ARM_COMMAND), 1)
        self.assertEqual(serial_port.writes.count(ESTOP_COMMAND), 1)
        self.assertIn("synthetic byte-read failure", result["arm_io_error"]["message"])
        self.assertEqual(result["stop_result"], "PASS")
        self.assertTrue(result["post_stop_safe_off"])

    def test_failed_durable_arm_intent_checkpoint_prevents_uart_arm_write(self) -> None:
        serial_port = ProbeSerial()

        def fail_before_arm(protocol):
            if protocol.get("arm_command_intent_count") == 1:
                raise OSError("synthetic checkpoint failure")

        with (patch.object(serialbench, "validate_candidate_fingerprint"),
              patch.object(rawburst_capture, "_connect", return_value=serial_port),
              patch("run_raw32_tx_arm_probe.time.sleep")):
            with self.assertRaisesRegex(RuntimeError, "durable protocol checkpoint failed"):
                _capture_protocol("COM24", "fingerprint", checkpoint=fail_before_arm)
        self.assertNotIn(ARM_COMMAND, serial_port.writes)
        self.assertNotIn(FORBIDDEN_START_COMMAND, serial_port.writes)

    def test_driver_queue_after_arm_intent_checkpoint_blocks_uart_write(self) -> None:
        serial_port = ProbeSerial()
        injected = False

        def enqueue_after_arm_intent(protocol):
            nonlocal injected
            writes = protocol.get("command_writes", [])
            if (not injected and writes and
                    writes[-1].get("command_ascii") == ARM_COMMAND.decode("ascii") and
                    writes[-1].get("write_result") == "IN-PROGRESS"):
                serial_port.incoming.extend(b"LATE\n")
                injected = True

        with (patch.object(serialbench, "validate_candidate_fingerprint"),
              patch.object(rawburst_capture, "_connect", return_value=serial_port),
              patch("run_raw32_tx_arm_probe.time.sleep")):
            result = _capture_protocol(
                "COM24", "fingerprint", checkpoint=enqueue_after_arm_intent)
        self.assertTrue(injected)
        self.assertNotIn(ARM_COMMAND, serial_port.writes)
        self.assertNotIn(FORBIDDEN_START_COMMAND, serial_port.writes)
        self.assertEqual(result["arm_command_intent_count"], 1)
        self.assertEqual(result["arm_command_count"], 0)
        self.assertFalse(result["arm_attempted"])
        self.assertTrue(result["arm_blocked_before_write"])
        self.assertGreater(
            result["pre_arm_buffer_state_immediately_before_write"][
                "serial_driver_bytes_waiting"], 0)
        self.assertEqual(result["normal_estop_command_count"], 1)

    def test_complete_wrong_prefix_is_not_an_arm_ack(self) -> None:
        result = classify_arm_capture(_capture(b"TX_STOPPED radio=off\n"))
        self.assertEqual(result["classification"], "COMPLETE_UNEXPECTED_OR_MALFORMED")
        self.assertTrue(result["complete_line"])

    def test_stop_safe_off_fields_are_reparsed(self) -> None:
        line = (
            b"TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 "
            b"previous_active=0 previous_gate_active=0 tx_mode=none "
            b"gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            b"wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false\n")
        passed, fields, error = stop_capture_passes(
            capture_serial_line(BytesSerial(line), timeout_s=0.05, max_bytes=1024))
        self.assertTrue(passed)
        self.assertIsNone(error)
        self.assertEqual(fields["radio"], "off")

    def test_stop_without_gate_readback_fails_closed(self) -> None:
        line = b"TX_STOPPED reason=emergency-stop radio=off\n"
        passed, _fields, error = stop_capture_passes(_capture(line))
        self.assertFalse(passed)
        self.assertIsNotNone(error)

    def test_info_capture_requires_json_line_and_exact_safe_off_profile(self) -> None:
        import json

        info = {
            "type": "info", "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.24",
            "protocol": 1, "chip": "ESP8266EX", "flash_bytes": 4_194_304,
            "cpu_mhz": 80, "serial_baud": 115200, "radio": "off", "channel": 0,
            "center_mhz": 0, "tx_pll_offset_units": 0, "tone_gate_off_readback": True,
            "pbus_teardown_ok": True, "manual_mode_off_readback": True,
            "wifi_off_readback": True, "tx_clock_disable_issued": True,
            "tx_clock_readback": False, "tx_clock_readback_available": False,
            "shutdown_checks_passed": True,
        }
        capture = capture_serial_line(BytesSerial(
            json.dumps(info).encode("ascii") + b"\n"), timeout_s=0.05,
            max_bytes=2048)
        parsed = parse_info_capture(capture)
        self.assertTrue(tx_info_safe_off(parsed, version="0.1.24"))
        self.assertFalse(tx_info_safe_off(parsed, version="0.1.18"))


if __name__ == "__main__":
    unittest.main()

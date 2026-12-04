from __future__ import annotations

import hashlib
import json
import math
import struct
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.iqest_source_association import (mean_code_power,
                                               capture_code_power,
                                               mean_code_power_from_cf32,
                                               score_off_on_off_blocks,
                                               validate_source_control_record)
from sdr8266 import iqest_source_association as source_association
from sdr8266 import iqest_source_association_finalizer as source_finalizer
from sdr8266.iqest_source_association_capture import _send_estop_once
from sdr8266.iqest_source_association_finalizer import (
    _capture_span_matches_control, _session_completion_errors,
    _source_freeze_errors,
)
from tools.qualify_iqest_source_association import qualify


def _blocks(deltas: list[float], off_drift: float = 0.0) -> list[dict[str, float]]:
    rows = []
    for delta in deltas:
        rows.append({
            "off_before_code_power": 100.0,
            "middle_code_power": 100.0 + delta,
            "off_after_code_power": 100.0 + off_drift,
        })
    return rows


def _shams(deltas: list[float] | None = None) -> list[dict[str, float]]:
    values = deltas if deltas is not None else [0.0] * 12
    return [{
        "off_before_code_power": 100.0,
        "middle_code_power": 100.0 + delta,
        "off_after_code_power": 100.0,
    } for delta in values]


def _tx_off_info() -> dict[str, object]:
    return {
        "chip": "ESP8266EX", "firmware": "sdr8266-tx-fixed-2412",
        "version": "0.1.19", "radio": "off", "tx_window_ms": 0,
        "shutdown_checks_passed": True, "tone_gate_off_readback": True,
        "pbus_teardown_ok": True, "manual_mode_off_readback": True,
        "wifi_off_readback": True, "tx_clock_disable_issued": True,
        "tx_clock_readback": False,
    }


def _source_control(slot: str = "on") -> dict[str, object]:
    active = slot == "on"
    control: dict[str, object] = {
        "schema": "sdr8266-iqest-source-control-v1", "session_id": "session-test",
        "plan_sha256": "plan-sha", "runtime_preflight_sha256": "preflight-sha",
        "capture_id": "a01-on" if active else "s01-sham-center",
        "block_id": "a01" if active else "s01",
        "block_kind": "active" if active else "sham", "slot": slot,
        "source_board": "Board B/middle Wemos D1 mini", "source_port": "COM12",
        "source_enabled": active, "source_info_before": _tx_off_info(),
        "source_final_info": _tx_off_info(),
        "gate_before_capture": "TG 0 0 0 0 0",
        "gate_after_capture": "TG 0 0 0 0 0",
        "gate_after_start_pre_capture": None,
        "active_gate_query_rtt_us": None,
        "source_frame_remaining_lower_bound_us": None,
        "gate_to_capture_request_us": None,
        "start_ack_received_monotonic_ns": None,
        "active_gate_query_started_monotonic_ns": None,
        "active_gate_query_received_monotonic_ns": None,
        "receiver_capture_request_monotonic_ns": None,
        "receiver_capture_begin_received_monotonic_ns": None,
        "receiver_capture_request_to_begin_us": None,
        "capture_return_monotonic_ns": None,
        "natural_stop_response_read_monotonic_ns": None,
        "receiver_capture_span_s_from_cycles": 0.0546,
        "receiver_capture_cycle_counter_u32": [100, 8740000],
        "receiver_capture_cycle_counter_cpu_mhz": 160,
        "receiver_capture_cycle_interval_count": 63,
        "receiver_capture_invalid_cycle_intervals": 0,
        "receiver_command_accept_cycle_counter_u32": 100,
        "receiver_first_iq_cycle_counter_u32": 160100,
        "receiver_command_accept_to_first_iq_cycles": 160000,
        "receiver_command_accept_to_first_iq_s_from_cycles": 0.001,
        "arm_response": None, "start_response": None,
        "frame_stop_response": None,
        "capture_return_elapsed_from_start_ack_s": None,
        "capture_return_within_two_seconds_of_start_ack": None,
        "source_command_trace": ["TX GATE?", "TX GATE?"],
        "estop_command_sent": False,
    }
    if active:
        control.update({
            "gate_after_start_pre_capture": "TG 1 1 1 27000 32",
            "active_gate_query_rtt_us": 1500,
            "source_frame_remaining_lower_bound_us": 1_135_000,
            "gate_to_capture_request_us": 2000,
            "start_ack_received_monotonic_ns": 1_000_000_000,
            "active_gate_query_started_monotonic_ns": 1_001_000_000,
            "active_gate_query_received_monotonic_ns": 1_002_500_000,
            "receiver_capture_request_monotonic_ns": 1_004_500_000,
            "receiver_capture_begin_received_monotonic_ns": 1_054_500_000,
            "receiver_capture_request_to_begin_us": 50_000,
            "capture_return_monotonic_ns": 1_451_500_000,
            "natural_stop_response_read_monotonic_ns": 1_500_000_000,
            "arm_response": (
                "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
                "arm_ms=5000 radio=armed"
            ),
            "start_response": (
                "TX_STARTING mode=fixed-ask-frame frame_profile_id=0 "
                "frame_hex=55d301a5f5 bits=40 symbol_ms=30 ask_mark=32 ask_space=63 "
                "space_gate=on gate=ASK max_symbol_lateness_us=500 "
                "sdk_timer_gate_deadline_ms=1400 channel=1 center_mhz=2412 tone_k=0 "
                "apwr_code=32 analog_scale_return_code=32 measured_rf_power=false"
            ),
            "frame_stop_response": (
                "TX_STOPPED reason=frame-complete radio=off shutdown_checks_passed=1 "
                "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
                "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
                "previous_active=1 previous_gate_active=1 tx_mode=fixed-ask-frame "
                "frame_profile_id=0 frame_bits_started=40 frame_symbol_updates=39 "
                "frame_max_symbol_lateness_us=0"
            ),
            "capture_return_elapsed_from_start_ack_s": 0.4515,
            "capture_return_within_two_seconds_of_start_ack": True,
            "source_command_trace": [
                "TX GATE?", "TX ARM LOW_POWER_ISM_2412", "TX START ASK_LEVEL_FRAME",
                "TX GATE?", "TX GATE?",
            ],
        })
    return control


class _FakeSourceSerial:
    def __init__(self) -> None:
        self.writes: list[bytes] = []
        self.lines = [b"TX_STOPPED reason=emergency-stop radio=off\r\n"]

    def write(self, value: bytes) -> None:
        self.writes.append(value)

    def readline(self) -> bytes:
        return self.lines.pop(0) if self.lines else b""


class IqestSourceAssociationTests(unittest.TestCase):
    def test_source_control_gate_recomputes_identity_ack_symbol_and_natural_stop(self) -> None:
        expected = dict(
            expected_source_port="COM12", expected_session_id="session-test",
            expected_plan_sha256="plan-sha", expected_preflight_sha256="preflight-sha",
            expected_capture_id="a01-on", expected_block_id="a01",
            expected_block_kind="active", expected_slot="on",
        )
        control = _source_control("on")
        self.assertEqual(validate_source_control_record(control, **expected)["result"], "PASS")

        wrong_symbol_level = dict(control)
        wrong_symbol_level["gate_after_start_pre_capture"] = "TG 1 1 0 27000 32"
        self.assertEqual(validate_source_control_record(wrong_symbol_level, **expected)["result"], "FAIL")

        insufficient_window = dict(control)
        insufficient_window["source_frame_remaining_lower_bound_us"] = 599_999
        self.assertEqual(validate_source_control_record(insufficient_window, **expected)["result"], "FAIL")

        overlong_window = dict(control)
        overlong_window["receiver_capture_span_s_from_cycles"] = 0.100001
        self.assertEqual(validate_source_control_record(overlong_window, **expected)["result"], "FAIL")

        two_second_deadline = dict(control)
        two_second_deadline["capture_return_monotonic_ns"] = 3_000_000_000
        two_second_deadline["natural_stop_response_read_monotonic_ns"] = 3_100_000_000
        two_second_deadline["capture_return_elapsed_from_start_ack_s"] = 2.0
        two_second_deadline["capture_return_within_two_seconds_of_start_ack"] = True
        self.assertEqual(validate_source_control_record(two_second_deadline, **expected)["result"], "PASS")

        late_transfer = dict(two_second_deadline)
        late_transfer["capture_return_monotonic_ns"] += 1
        late_transfer["capture_return_elapsed_from_start_ack_s"] = 2.000000001
        late_transfer["capture_return_within_two_seconds_of_start_ack"] = False
        self.assertEqual(validate_source_control_record(late_transfer, **expected)["result"], "FAIL")

        delayed_request = dict(control)
        delayed_request["gate_to_capture_request_us"] = 100_001
        self.assertEqual(validate_source_control_record(delayed_request, **expected)["result"], "FAIL")

        forged_request_time = dict(control)
        forged_request_time["gate_to_capture_request_us"] = 2001
        self.assertEqual(validate_source_control_record(forged_request_time, **expected)["result"], "FAIL")

        delayed_rx_begin = dict(control)
        delayed_rx_begin["receiver_capture_begin_received_monotonic_ns"] = 1_204_600_000
        delayed_rx_begin["receiver_capture_request_to_begin_us"] = 200_100
        self.assertEqual(validate_source_control_record(delayed_rx_begin, **expected)["result"], "FAIL")

        # This is a post-capture serial read time and cannot establish sample ordering.
        stop_line_read_late = dict(control)
        stop_line_read_late["natural_stop_response_read_monotonic_ns"] = 9_000_000_000
        self.assertEqual(validate_source_control_record(stop_line_read_late, **expected)["result"], "PASS")

        stale_index_not_subtracted = dict(control)
        stale_index_not_subtracted["source_frame_remaining_lower_bound_us"] = 1_165_000
        self.assertEqual(validate_source_control_record(stale_index_not_subtracted, **expected)["result"], "FAIL")

        invalid_cycle_span = dict(control)
        invalid_cycle_span["receiver_capture_invalid_cycle_intervals"] = 1
        self.assertEqual(validate_source_control_record(invalid_cycle_span, **expected)["result"], "FAIL")

        wrong_ack = dict(control)
        wrong_ack["start_response"] = str(control["start_response"]).replace(
            "analog_scale_return_code=32", "analog_scale_return_code=not-a-number",
        )
        self.assertEqual(validate_source_control_record(wrong_ack, **expected)["result"], "FAIL")

        self.assertEqual(validate_source_control_record(
            _source_control("sham-center"),
            expected_source_port="COM12", expected_session_id="session-test",
            expected_plan_sha256="plan-sha", expected_preflight_sha256="preflight-sha",
            expected_capture_id="s01-sham-center", expected_block_id="s01",
            expected_block_kind="sham", expected_slot="sham-center",
        )["result"], "PASS")

    def test_emergency_stop_helper_never_retries_after_one_command(self) -> None:
        ser = _FakeSourceSerial()
        control: dict[str, object] = {"source_command_trace": [], "estop_command_sent": False}
        response = _send_estop_once(ser, control)
        self.assertTrue(response.startswith("TX_STOPPED reason=emergency-stop"))
        self.assertEqual(ser.writes, [b"TX ESTOP\n"])
        self.assertEqual(control["estop_command_sent"], True)
        self.assertEqual(control["estop_response"], response)
        with self.assertRaisesRegex(RuntimeError, "already issued"):
            _send_estop_once(ser, control)
        self.assertEqual(len(ser.writes), 1)

    def test_finalizer_requires_explicit_all_board_postrun_off_completion(self) -> None:
        session = {
            "result": "CAPTURE_COMPLETE_REQUIRES_OFFLINE_FINALIZATION_AND_RESTORATION",
            "completed_captures": 72, "failure": None,
            "runtime_postrun": {
                "Board A_radio_off": True, "Board B_radio_off": True,
                "Board C_radio_off": True,
            },
        }
        self.assertEqual(_session_completion_errors(session), [])
        failed = dict(session)
        failed["runtime_postrun"] = {**session["runtime_postrun"], "Board B_radio_off": False}
        self.assertTrue(_session_completion_errors(failed))

    def test_finalizer_binds_the_pre_serial_host_source_freeze_copy(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            session_dir = Path(temporary)
            receipt = {
                "schema": "sdr8266-iqest-source-association-host-freeze-v1",
                "result": "PASS", "source_commit": "1" * 40,
            }
            raw = (json.dumps(receipt) + "\n").encode("utf-8")
            (session_dir / "host-source-freeze.json").write_bytes(raw)
            digest = hashlib.sha256(raw).hexdigest().upper()
            session = {
                "host_source_freeze_file": "host-source-freeze.json",
                "host_source_freeze_sha256": digest,
                "host_source_freeze_validation": {
                    "result": "PASS",
                    "schema": receipt["schema"],
                    "freeze_sha256": digest,
                    "source_commit": receipt["source_commit"],
                    "current_commit": "2" * 40,
                    "current_tree": "3" * 40,
                    "qualified_head_sha": "2" * 40,
                    "qualified_head_verified": True,
                    "plan_sha256": source_association.PLAN_SHA256,
                    "working_tree_clean": False,
                    "source_worktree_clean": True,
                },
            }
            current_verification = {
                "result": "PASS", "freeze_sha256": digest,
                "source_commit": "1" * 40, "current_commit": "2" * 40,
                "current_tree": "3" * 40, "qualified_head_sha": "2" * 40,
                "plan_sha256": source_association.PLAN_SHA256,
            }
            with patch.object(source_finalizer, "verify_host_source_freeze",
                              return_value=current_verification):
                self.assertEqual(_source_freeze_errors(session, session_dir), [])
            with patch.object(source_finalizer, "verify_host_source_freeze",
                              side_effect=ValueError("current scorer source differs from freeze")):
                failures = _source_freeze_errors(session, session_dir)
            self.assertIn("current scorer source differs from freeze", failures[0]["error"])
            (session_dir / "host-source-freeze.json").write_bytes(raw + b"tamper")
            self.assertTrue(_source_freeze_errors(session, session_dir))

    def test_finalizer_binds_source_window_span_to_independent_wire_derivation(self) -> None:
        from sdr8266.protocol import (
            Frame, KIND_IQ_CF32, KIND_IQ_E4_U32,
            KIND_IQ_RAW_REGISTER_U32X3, encode_frame,
        )

        cycles = [1000 + 1000 * index for index in range(64)]
        iq_payload = b"".join(struct.pack("<Ihh", cycle, 0, 0) for cycle in cycles)
        accept_ccount = 0xFFFFFF00
        first_iq_ccount = cycles[0]
        accept_to_first = (first_iq_ccount - accept_ccount) & 0xFFFFFFFF
        begin = (
            "RX_BEGIN_RAWREG frames=27 sample_count=64 channel=1 k=11 cpu_mhz=160 "
            "scale=x64 decimation=16 raw_sample_count=1024 e4_count=1024 "
            "e4_mean_u32=0 e4_min_u32=0 e4_max_u32=0 e4_series_count=16 "
            "e4_series_stride=4 iq_frames=1 e4_frames=1 rawreg_count=1024 "
            "rawreg_frames=25 rawreg_record_bytes=12 rawreg_records_per_frame=42 "
            f"rawreg_command_accept_ccount={accept_ccount} "
            f"rawreg_first_iq_ccount={first_iq_ccount} "
            f"rawreg_accept_to_first_iq_cycles={accept_to_first} "
            "rawreg_admission_heap=20000 pll_offset_units=0"
        )
        frames = [
            Frame(KIND_IQ_CF32, 0, 10, iq_payload),
            Frame(KIND_IQ_E4_U32, 1, 10, b"\0" * 64),
        ]
        frames.extend(Frame(KIND_IQ_RAW_REGISTER_U32X3, index + 2, 10, b"\0" * 12)
                      for index in range(25))
        wire = b"".join(encode_frame(frame.kind, frame.sequence, frame.device_us, frame.payload)
                        for frame in frames) + b"RX_END radio=off\r\n"
        span = 63_000 / 160_000_000
        with tempfile.TemporaryDirectory() as temp:
            capture_path = Path(temp) / "sample.capture.json"
            (Path(temp) / "sample.s26wire").write_bytes(wire)
            capture = {
                "raw_wire_file": "sample.s26wire",
                "raw_wire_sha256": hashlib.sha256(wire).hexdigest(),
                "rx_begin_line": begin,
                "source_association_control": {
                    "receiver_capture_span_s_from_cycles": span,
                    "receiver_capture_cycle_counter_u32": [cycles[0], cycles[-1]],
                    "receiver_capture_cycle_counter_cpu_mhz": 160,
                    "receiver_capture_cycle_interval_count": 63,
                    "receiver_capture_invalid_cycle_intervals": 0,
                    "receiver_command_accept_cycle_counter_u32": accept_ccount,
                    "receiver_first_iq_cycle_counter_u32": first_iq_ccount,
                    "receiver_command_accept_to_first_iq_cycles": accept_to_first,
                    "receiver_command_accept_to_first_iq_s_from_cycles": accept_to_first / 160_000_000,
                    "receiver_capture_begin_received_monotonic_ns": 123456789,
                },
                "measurements": {
                    "capture_duration_s_from_cycles": span,
                    "cycle_counter_u32": [cycles[0], cycles[-1]],
                    "cycle_counter_cpu_mhz": 160,
                    "intervals_invalid": 0,
                    "command_accept_cycle_counter_u32": accept_ccount,
                    "first_iq_cycle_counter_u32": first_iq_ccount,
                    "command_accept_to_first_iq_cycles": accept_to_first,
                    "command_accept_to_first_iq_s_from_cycles": accept_to_first / 160_000_000,
                    "capture_begin_received_monotonic_ns": 123456789,
                },
            }
            self.assertTrue(_capture_span_matches_control(capture, capture_path))
            # Forging both JSON summaries consistently must not override raw-wire timestamps.
            capture["source_association_control"]["receiver_capture_span_s_from_cycles"] = span + 0.01
            capture["measurements"]["capture_duration_s_from_cycles"] = span + 0.01
            self.assertFalse(_capture_span_matches_control(capture, capture_path))

    def test_mean_code_power_uses_exactly_64_signed_iq_codes(self) -> None:
        codes = [(3, 4)] * 64
        self.assertEqual(mean_code_power(codes), 25.0)
        with self.assertRaisesRegex(ValueError, "exactly 64"):
            mean_code_power(codes[:-1])
        invalid = list(codes)
        invalid[0] = (32768, 0)
        with self.assertRaisesRegex(ValueError, "signed int16"):
            mean_code_power(invalid)

    def test_cf32_extraction_reverses_normalization_and_checks_hash(self) -> None:
        codes = [(3, 4)] * 64
        payload = b"".join(struct.pack("<ff", i / 32768.0, q / 32768.0)
                           for i, q in codes)
        digest = hashlib.sha256(payload).hexdigest()
        self.assertEqual(mean_code_power_from_cf32(payload, digest), 25.0)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            mean_code_power_from_cf32(payload, "0" * 64)
        with self.assertRaisesRegex(ValueError, "byte count"):
            mean_code_power_from_cf32(payload[:-8], digest)

    def test_capture_power_requires_bound_integrity_pass_and_exact_code_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            capture_path = directory / "sample.capture.json"
            replay_path = directory / "sample-independent-replay.json"
            wire_path = directory / "sample.s26wire"
            complex_path = directory / "sample.cf32"
            candidate_sha = source_association._CANDIDATE_SHA256
            wire = b"verified radio-off test wire"
            payload = b"".join(struct.pack("<ff", 3 / 32768.0, 4 / 32768.0)
                                for _ in range(64))
            wire_path.write_bytes(wire)
            complex_path.write_bytes(payload)
            capture = {
                "result": "PASS", "acquisition_integrity": "PASS",
                "terminal_acknowledgment_received": True,
                "radio_off_before_serial_transfer": True,
                "requested_samples": 64, "received_samples": 64,
                "sample_decimation": 16, "window_k": 11, "channel": 1,
                "receiver_gain_profile_requested": "sp8esa-rf0-vga0",
                "requested_pll_offset_units": 0,
                "raw_register_replay": {
                    "result": "PASS", "iq_transform_exact": True,
                    "e4_stride_transform_exact": True, "e4_summary_exact": True,
                },
                "firmware_identity_expected": {
                    "chip": "ESP8266EX", "cpu_mhz": 160,
                    "flash_bytes": 4 * 1024 * 1024,
                    "version": "0.2.1-rawreg",
                    "image_sha256": candidate_sha,
                },
                "firmware_readback_provenance": {
                    "result": "PASS", "readback_result": "PASS",
                    "image_sha256": candidate_sha,
                    "readback_sha256": candidate_sha,
                },
                "raw_wire_file": wire_path.name,
                "raw_wire_sha256": hashlib.sha256(wire).hexdigest(),
                "complex_file": complex_path.name,
                "complex_sha256": hashlib.sha256(payload).hexdigest(),
            }
            capture_bytes = (json.dumps(capture, sort_keys=True) + "\n").encode()
            capture_path.write_bytes(capture_bytes)
            replay_path.write_text(json.dumps({
                "result": "PASS", "capture_receipt_file": capture_path.name,
                "capture_receipt_sha256": hashlib.sha256(capture_bytes).hexdigest(),
                "capture_time_offline_agreement": True,
                "wire_sha256": hashlib.sha256(wire).hexdigest(),
            }), encoding="utf-8")

            build_path = ROOT / "evidence/build/rx-iqest-raw-register-0.2.1-160mhz.json"
            build_sha = hashlib.sha256(build_path.read_bytes()).hexdigest().upper()
            preflight_path = directory / "preflight.json"
            preflight = {
                "schema": "sdr8266-e4-board-c-v2-identity-preflight-v1",
                "result": "PASS",
                "devices_by_board": {
                    "Board C": {
                        "port_locator": "COM24", "radio_off_verified": True,
                        "firmware_status": {
                            "chip": "ESP8266EX", "firmware": "sdr8266-rawburst",
                            "version": "0.1.5", "cpu_mhz": 160, "radio": "off",
                        },
                    },
                },
            }
            preflight_bytes = (json.dumps(preflight, sort_keys=True) + "\n").encode()
            preflight_path.write_bytes(preflight_bytes)
            flash_path = directory / "flash.json"
            flash = {
                "schema": "sdr8266-iqest-rawreg-flash-v1", "result": "PASS",
                "board": "Board C/right Wemos D1 mini", "port": "COM24",
                "chip": "ESP8266EX", "firmware_version": "0.2.1-rawreg",
                "cpu_mhz": 160, "flash_bytes": 4 * 1024 * 1024,
                "result": "PASS",
                "image_sha256": candidate_sha,
                "readback_sha256": candidate_sha,
                "readback_result": "PASS", "preflight_result": "PASS",
                "preflight_radio_off": True, "build_receipt_sha256": build_sha,
                "identity_preflight_file": preflight_path.name,
                "identity_preflight_sha256": hashlib.sha256(preflight_bytes).hexdigest().upper(),
            }
            flash_bytes = (json.dumps(flash, sort_keys=True) + "\n").encode()
            flash_path.write_bytes(flash_bytes)
            capture["device_alias"] = "Board C/right Wemos D1 mini"
            capture["port"] = "COM24"
            capture["firmware"] = {
                "type": "info", "chip": "ESP8266EX", "firmware": "sdr8266-rx-iqest",
                "version": "0.2.1-rawreg", "cpu_mhz": 160,
                "flash_bytes": 4 * 1024 * 1024, "radio": "off",
                "raw_register_capture_supported": True,
                "rawreg_accept_ccount_supported": True,
                "raw_register_output_limit": 64, "raw_register_record_bytes": 12,
            }
            capture["receiver_prepared_before_capture"] = True
            capture["receiver_preparation"] = {
                "gain_profile": "sp8esa-rf0-vga0", "pll_offset_units": 0,
                "readback_verified": True, "rf_gain_code": 0, "vga_gain_code": 0,
            }
            capture["firmware_readback_provenance"] = {
                "board": "Board C/right Wemos D1 mini", "port": "COM24",
                "chip": "ESP8266EX", "firmware_version": "0.2.1-rawreg",
                "cpu_mhz": 160, "flash_bytes": 4 * 1024 * 1024,
                "result": "PASS",
                "image_sha256": candidate_sha,
                "readback_sha256": candidate_sha,
                "readback_result": "PASS", "flash_receipt_file": flash_path.name,
                "flash_receipt_sha256": hashlib.sha256(flash_bytes).hexdigest().upper(),
            }
            capture["firmware_readback_provenance"].update({
                "identity_preflight_file": preflight_path.name,
                "identity_preflight_sha256": hashlib.sha256(preflight_bytes).hexdigest().upper(),
            })
            capture_bytes = (json.dumps(capture, sort_keys=True) + "\n").encode()
            capture_path.write_bytes(capture_bytes)
            replay_path.write_text(json.dumps({
                "result": "PASS", "capture_receipt_file": capture_path.name,
                "capture_receipt_sha256": hashlib.sha256(capture_bytes).hexdigest(),
                "capture_time_offline_agreement": True,
                "wire_sha256": hashlib.sha256(wire).hexdigest(),
            }), encoding="utf-8")

            result = capture_code_power(capture_path, replay_path, "COM24")
            self.assertEqual(result["result"], "PASS")
            self.assertEqual(result["mean_i16_code_power"], 25.0)

            replay = json.loads(replay_path.read_text(encoding="utf-8"))
            replay["capture_time_offline_agreement"] = False
            replay_path.write_text(json.dumps(replay), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "does not bind and pass"):
                capture_code_power(capture_path, replay_path, "COM24")

    def test_cf32_extraction_rejects_nonfinite_and_nonintegral_codes(self) -> None:
        nonfinite = struct.pack("<ff", math.nan, 0.0) * 64
        with self.assertRaisesRegex(ValueError, "non-finite"):
            mean_code_power_from_cf32(nonfinite, hashlib.sha256(nonfinite).hexdigest())
        not_i16 = struct.pack("<ff", 0.1, 0.0) * 64
        with self.assertRaisesRegex(ValueError, "exactly encode"):
            mean_code_power_from_cf32(not_i16, hashlib.sha256(not_i16).hexdigest())

    def test_prospective_direction_and_control_ratio_gates(self) -> None:
        ten_positive = score_off_on_off_blocks(
            _blocks([4.0] * 10 + [-1.0] * 2), sham_blocks=_shams(),
            acquisition_integrity="PASS", source_state_integrity="PASS",
        )
        self.assertEqual(ten_positive["result"], "PASS")
        self.assertEqual(ten_positive["positive_delta_blocks"], 10)

        nine_positive = score_off_on_off_blocks(
            _blocks([50.0] * 9 + [-1.0] * 3), sham_blocks=_shams(),
            acquisition_integrity="PASS", source_state_integrity="PASS",
        )
        self.assertEqual(nine_positive["result"], "FAIL")

        small_effect = score_off_on_off_blocks(
            _blocks([2.0] * 12, off_drift=1.0),
            sham_blocks=_shams([1.0] * 12),
            acquisition_integrity="PASS", source_state_integrity="PASS",
        )
        self.assertEqual(small_effect["result"], "FAIL")

        middle_transient = score_off_on_off_blocks(
            _blocks([100.0] * 12), sham_blocks=_shams([100.0] * 12),
            acquisition_integrity="PASS", source_state_integrity="PASS",
        )
        self.assertEqual(middle_transient["result"], "FAIL")
        self.assertEqual(middle_transient["median_effect_control_ratio"], 1.0)

    def test_failed_integrity_gates_are_inconclusive_not_scientific_failures(self) -> None:
        result = score_off_on_off_blocks(
            _blocks([1000.0] * 12), sham_blocks=_shams(),
            acquisition_integrity="FAIL",
            source_state_integrity="PASS",
        )
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertEqual(result["scientific_result"], "NOT-RUN")
        self.assertEqual(result["acquisition_integrity"], "FAIL")

        source_fail = score_off_on_off_blocks(
            _blocks([1000.0] * 12), sham_blocks=_shams(),
            acquisition_integrity="PASS",
            source_state_integrity="INCONCLUSIVE",
        )
        self.assertEqual(source_fail["result"], "INCONCLUSIVE")
        self.assertEqual(source_fail["scientific_result"], "NOT-RUN")

    def test_block_count_and_power_values_are_validated(self) -> None:
        with self.assertRaisesRegex(ValueError, "exactly 12"):
            score_off_on_off_blocks([], sham_blocks=_shams(), acquisition_integrity="PASS",
                                    source_state_integrity="PASS")
        blocks = _blocks([4.0] * 12)
        blocks[3]["middle_code_power"] = float("nan")
        with self.assertRaisesRegex(ValueError, "invalid middle_code_power"):
            score_off_on_off_blocks(blocks, sham_blocks=_shams(), acquisition_integrity="PASS",
                                    source_state_integrity="PASS")

    def test_fixed_synthetic_positive_null_drift_and_label_swap_controls(self) -> None:
        result = qualify()
        self.assertEqual(result["result"], "PASS")
        observed = {name: case["observed"] for name, case in result["cases"].items()}
        self.assertEqual(observed, {
            "positive": "PASS",
            "null": "FAIL",
            "linear_code_power_drift": "FAIL",
            "source_state_assignment_swap": "FAIL",
            "common_middle_slot_transient": "FAIL",
        })


if __name__ == "__main__":
    unittest.main()

import json
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.formats import write_cf32
from sdr8266.artifacts import append_suffix
from sdr8266.txcontrol import (CustomTxCaptureError, _decode_ask_metrics,
                               _pilot_metric_detection_summary,
                               _frame_completion_passed, _pilot_completion_passed, _safe_shutdown,
                               _shutdown_response_passed, _ARM_ACK, _read_tx_info,
                               capture_custom_ask_frame,
                               capture_custom_envelope_pilot,
                               capture_custom_toneburst_comparison,
                               operate_tx_fixture, test_active_estop)
from sdr8266.ask import ASK_FRAME_PROFILES, FIXED_FRAME, synthesize_ask_capture


def tx_info(radio="off"):
    return {
        "type": "info",
        "firmware": "sdr8266-tx-fixed-2412",
        "version": "0.1.11",
        "chip": "ESP8266EX",
        "ask": 63,
        "apwr_code": 32,
        "radio": radio,
        "shutdown_checks_passed": radio == "off",
        "tone_gate_off_readback": radio == "off",
        "pbus_teardown_ok": radio == "off",
        "manual_mode_off_readback": radio == "off",
        "wifi_off_readback": radio == "off",
        "tx_clock_disable_issued": radio == "off",
        "tx_clock_readback": False,
        "chip_id": "must-not-escape",
    }


class FakeSerial:
    def __init__(self, replies=(), info=None):
        self.replies = list(replies)
        self.info = info or tx_info()
        self.writes = []
        self.arm_offset_units = 0
        self.restore_offset_on_stop = True

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def reset_input_buffer(self):
        pass

    def write(self, payload):
        self.writes.append(payload)
        if payload == b"INFO\n":
            self.replies.insert(0, json.dumps(self.info).encode("ascii") + b"\r\n")
        elif payload.startswith(b"TX ARM LOW_POWER_ISM_2412 OFFSET "):
            self.arm_offset_units = int(payload.decode("ascii").split()[-1])
            self.info["tx_pll_offset_units"] = self.arm_offset_units
        elif payload == b"TX START\nTX ESTOP\n":
            offset_stop = (
                f" previous_pll_offset_units={self.arm_offset_units} "
                f"pll_offset_center_restore_issued={int(self.restore_offset_on_stop)}"
                if self.arm_offset_units else ""
            )
            self.replies.insert(0, (
                "TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 "
                "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
                "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
                f"previous_active=1 previous_gate_active=1{offset_stop}\r\n"
            ).encode("ascii"))
            if self.arm_offset_units and self.restore_offset_on_stop:
                self.info["tx_pll_offset_units"] = 0
                self.info["tx_pll_offset_center_restore_issued"] = True
            self.replies.insert(0,
                b"TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=100 "
                b"channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
                b"analog_scale_return_code=0 measured_rf_power=false\r\n")
        elif payload == b"TX START ASK_FRAME\n":
            self.replies.insert(0,
                b"TX_STARTING mode=fixed-ook-frame frame_hex=55d301a5f5 bits=40 symbol_ms=30 "
                b"ask_mark=63 ask_space=128 space_gate=off gate=OOK max_symbol_lateness_us=500 "
                b"sdk_timer_gate_deadline_ms=1400 channel=1 center_mhz=2412 tone_k=0 "
                b"apwr_code=32 analog_scale_return_code=0 "
                b"measured_rf_power=false\r\n")
        elif payload == b"TX START ASK_LEVEL_FRAME\n":
            pll_offset = (
                f" pll_offset_units={self.arm_offset_units}" if self.arm_offset_units else ""
            )
            profile = " frame_profile_id=0" if self.info.get("version") == "0.1.16" else ""
            self.replies.insert(0,
                b"TX_STARTING mode=fixed-ask-frame" + profile.encode("ascii") +
                b" frame_hex=55d301a5f5 bits=40 symbol_ms=30 "
                b"ask_mark=32 ask_space=63 space_gate=on gate=ASK max_symbol_lateness_us=500 "
                b"sdk_timer_gate_deadline_ms=1400 channel=1 center_mhz=2412 tone_k=0 "
                b"apwr_code=32" + pll_offset.encode("ascii") +
                b" analog_scale_return_code=0 "
                b"measured_rf_power=false\r\n")
        elif payload in {
            b"TX START ASK_LEVEL_FRAME PROFILE 1\n",
            b"TX START ASK_LEVEL_FRAME PROFILE 2\n",
        }:
            profile_id = int(payload.decode("ascii").split()[-1])
            frame_hex = ASK_FRAME_PROFILES[profile_id].hex()
            self.replies.insert(0, (
                f"TX_STARTING mode=fixed-ask-frame frame_profile_id={profile_id} "
                f"frame_hex={frame_hex} bits=40 symbol_ms=30 ask_mark=32 ask_space=63 "
                "space_gate=on gate=ASK max_symbol_lateness_us=500 "
                "sdk_timer_gate_deadline_ms=1400 channel=1 center_mhz=2412 tone_k=0 "
                "apwr_code=32 analog_scale_return_code=0 measured_rf_power=false\r\n"
            ).encode("ascii"))

    def readline(self):
        line = self.replies.pop(0) if self.replies else b""
        if (line.startswith(b"TX_STOPPED ")
                and b"pll_offset_center_restore_issued=1" in line):
            self.info["tx_pll_offset_units"] = 0
            self.info["tx_pll_offset_center_restore_issued"] = True
        return line


class TxControlTests(unittest.TestCase):
    def test_read_only_info_accepts_selector_diagnostic_tx_version(self):
        info = {**tx_info(), "version": "0.1.20",
                "phy_xtal_selector": -1, "phy_xtal_selector_known": False}
        parsed = _read_tx_info(FakeSerial(info=info))
        self.assertEqual(parsed["version"], "0.1.20")
        self.assertFalse(parsed["phy_xtal_selector_known"])

    def test_pilot_gate_requires_one_qualified_metric_to_pass_every_pair(self):
        rows = [
            {"metric_results": {
                "complex_iq_magnitude": {"pattern_detected": False},
                "complex_iq_vector_exploratory": {"pattern_detected": False},
                "e4_raw_register": {"pattern_detected": True},
            }},
            {"metric_results": {
                "complex_iq_magnitude": {"pattern_detected": False},
                "complex_iq_vector_exploratory": {"pattern_detected": False},
                "e4_raw_register": {"pattern_detected": True},
            }},
            {"metric_results": {
                "complex_iq_magnitude": {"pattern_detected": True},
                "complex_iq_vector_exploratory": {"pattern_detected": True},
                "e4_raw_register": {"pattern_detected": False},
            }},
        ]
        summary = _pilot_metric_detection_summary(rows)
        self.assertFalse(summary["e4_raw_register"]["all_pairs_pass"])
        self.assertFalse(summary["complex_iq_magnitude"]["all_pairs_pass"])
        self.assertEqual(summary["complex_iq_magnitude"]["pair_pass_count"], 1)
        self.assertNotIn("complex_iq_vector_exploratory", summary)

    def test_ask_metrics_use_hash_verified_e4_and_keep_iq_result(self):
        sample_rate_hz = 511.443549418233
        iq = synthesize_ask_capture(
            sample_rate_hz,
            sample_count=1024,
            frame_start_s=0.05,
            symbol_duration_s=0.03012,
            carrier_hz=0.0,
            amplitude=1.0,
            noise_rms=0.015,
            seed=113,
        )
        e4 = np.rint(np.abs(iq) * 1_000_000).astype("<u4")
        raw = e4.tobytes()
        raw_hash = hashlib.sha256(raw).hexdigest()
        metadata_raw = json.dumps({"raw_sha256": raw_hash}).encode("utf-8")
        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "capture"
            append_suffix(prefix, ".e4u32").write_bytes(raw)
            append_suffix(prefix, ".e4u32.json").write_bytes(metadata_raw)
            receipt = {"e4_series": {
                "raw_sha256": raw_hash,
                "metadata_sha256": hashlib.sha256(metadata_raw).hexdigest(),
                "sample_count": int(e4.size),
                "sample_rate_hz_derived": sample_rate_hz,
            }}
            selected, decodes = _decode_ask_metrics(
                np.zeros(1024, dtype=np.complex64),
                {"sample_rate_hz": sample_rate_hz}, prefix, receipt,
            )
            self.assertEqual(selected["result"], "PASS", selected)
            self.assertEqual(selected["metric_source"], "e4_raw_register")
            self.assertEqual(decodes["complex_iq_magnitude"]["result"], "FAIL")
            self.assertEqual(decodes["e4_raw_register"]["decoded_bytes"], "d301a5f5")

            append_suffix(prefix, ".e4u32").write_bytes(raw[:-4] + b"\x00\x00\x00\x00")
            with self.assertRaisesRegex(ValueError, "input hash"):
                _decode_ask_metrics(
                    np.zeros(1024, dtype=np.complex64),
                    {"sample_rate_hz": sample_rate_hz}, prefix, receipt,
                )

    def test_frame_completion_requires_all_bits_symbol_timing_gate_and_shutdown(self):
        complete = (
            "TX_STOPPED reason=frame-complete radio=off shutdown_checks_passed=1 "
            "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
            "previous_active=1 previous_gate_active=1 tx_mode=fixed-ook-frame "
            "frame_bits_started=40 frame_symbol_updates=39 frame_max_symbol_lateness_us=500"
        )
        self.assertTrue(_frame_completion_passed(complete))
        self.assertFalse(_frame_completion_passed(complete.replace("frame_bits_started=40", "frame_bits_started=39")))
        self.assertFalse(_frame_completion_passed(complete.replace("frame_symbol_updates=39", "frame_symbol_updates=38")))
        self.assertFalse(_frame_completion_passed(complete.replace("frame_max_symbol_lateness_us=500", "frame_max_symbol_lateness_us=501")))
        self.assertFalse(_frame_completion_passed(complete.replace("pbus_teardown_ok=1", "pbus_teardown_ok=0")))
        self.assertFalse(_frame_completion_passed(complete.replace("previous_gate_active=1", "previous_gate_active=0")))
        self.assertTrue(_frame_completion_passed(complete.replace(
            "tx_mode=fixed-ook-frame", "tx_mode=fixed-ask-frame"), "fixed-ask-frame"))

    def test_pilot_completion_requires_all_states_and_active_terminal_gate_then_shutdown(self):
        complete = (
            "TX_STOPPED reason=envelope-pilot-complete radio=off shutdown_checks_passed=1 "
            "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
            "previous_active=1 previous_gate_active=1 tx_mode=fixed-envelope-pilot "
            "frame_bits_started=8 frame_symbol_updates=7 frame_max_symbol_lateness_us=2500 "
            "pilot_pattern_bits=10101010"
        )
        self.assertTrue(_pilot_completion_passed(complete))
        self.assertFalse(_pilot_completion_passed(complete.replace("frame_bits_started=8", "frame_bits_started=7")))
        self.assertFalse(_pilot_completion_passed(complete.replace("frame_symbol_updates=7", "frame_symbol_updates=6")))
        self.assertFalse(_pilot_completion_passed(complete.replace("previous_gate_active=1", "previous_gate_active=0")))
        self.assertFalse(_pilot_completion_passed(complete.replace("frame_max_symbol_lateness_us=2500", "frame_max_symbol_lateness_us=5001")))
        self.assertFalse(_pilot_completion_passed(complete.replace("wifi_off_readback=1", "wifi_off_readback=0")))
        self.assertFalse(_pilot_completion_passed(complete, "11001100"))

    def test_fixed_envelope_pilot_controller_records_pattern_and_verified_stop(self):
        pilot_stop = (
            b"TX_STOPPED reason=envelope-pilot-complete radio=off shutdown_checks_passed=1 "
            b"gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            b"wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
            b"previous_active=1 previous_gate_active=1 tx_mode=fixed-envelope-pilot "
            b"frame_bits_started=8 frame_symbol_updates=7 frame_max_symbol_lateness_us=2500 "
            b"pilot_pattern_bits=10101010\r\n"
        )

        class PilotSerial:
            def __init__(self):
                self.replies = []
                self.writes = []

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def reset_input_buffer(self):
                pass

            def write(self, payload):
                self.writes.append(payload)
                if payload == b"INFO\n":
                    info = {**tx_info(), "version": "0.1.13",
                            "capabilities": "fixed-toneburst,fixed-ook-frame,fixed-envelope-pilot,fixed-envelope-pilot-10101010,fixed-envelope-pilot-11001100"}
                    self.replies.append(json.dumps(info).encode("ascii") + b"\r\n")
                elif payload == b"TX ARM LOW_POWER_ISM_2412\n":
                    self.replies.append(
                        b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
                        b"arm_ms=5000 radio=armed\r\n"
                    )
                elif payload == b"TX START ENVELOPE_PILOT\n":
                    self.replies.append(
                        b"TX_STARTING mode=fixed-envelope-pilot pattern_bits=10101010 symbols=8 "
                        b"symbol_ms=200 total_ms=1600 ask_mark=32 ask_space=63 space_gate=on gate=ASK "
                        b"max_symbol_lateness_us=5000 sdk_timer_gate_deadline_ms=1800 "
                        b"channel=1 center_mhz=2412 tone_k=0 apwr_code=32 "
                        b"analog_scale_return_code=0 measured_rf_power=false\r\n"
                    )
                    self.replies.append(pilot_stop)

            def readline(self):
                return self.replies.pop(0) if self.replies else b""

        fake = PilotSerial()

        capture_offsets = []

        def capture(*_args, **kwargs):
            capture_offsets.append(kwargs.get("pll_offset_units"))
            prefix = Path(kwargs["output_prefix"])
            before_capture = kwargs.get("before_capture")
            active = before_capture is not None
            if active:
                before_capture()
            rng = np.random.default_rng(91 if active else 90)
            rate = 1000.0
            levels = 0.01 + rng.normal(0.0, 0.0001, 2200)
            if active:
                pattern = (1, 0, 1, 0, 1, 0, 1, 0)
                for index, state in enumerate(pattern):
                    start = 12 + index * 200
                    levels[start:start + 200] += state * 0.02
            iq = levels.astype(np.complex64)
            data_path, meta_path = write_cf32(prefix.with_suffix(".cf32"), iq, rate, {
                "sample_rate_hz": rate, "gap_count": 0, "dropped_samples": 0,
            })
            e4 = np.rint(np.abs(iq[::2]) * 1_000_000).astype("<u4")
            e4_path = append_suffix(prefix, ".e4u32")
            e4_path.write_bytes(e4.tobytes())
            e4_hash = hashlib.sha256(e4_path.read_bytes()).hexdigest()
            e4_meta_path = append_suffix(prefix, ".e4u32.json")
            e4_meta_path.write_text(json.dumps({"raw_sha256": e4_hash}) + "\n", encoding="utf-8")
            e4_meta_hash = hashlib.sha256(e4_meta_path.read_bytes()).hexdigest()
            return {
                "result": "PASS",
                "frame_stats": {"crc_errors": 0, "sequence_gaps": 0},
                "receipt_file": str(append_suffix(prefix, ".capture.json")),
                "e4_series": {
                    "sample_count": int(e4.size),
                    "sample_rate_hz_derived": rate / 2,
                    "raw_sha256": e4_hash,
                    "metadata_sha256": e4_meta_hash,
                },
            }

        with tempfile.TemporaryDirectory() as temp, \
             patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake), \
             patch("sdr8266.txcontrol.capture_rx", side_effect=capture):
            receipt = capture_custom_envelope_pilot(
                "COM24", "COM21", "Board B", "Board A", Path(temp) / "pilot", repeats=1,
                receiver_pll_offset_units=8,
            )

        self.assertEqual(receipt["result"], "PASS", receipt)
        self.assertEqual(receipt["pilot_pattern_detection"], "PASS")
        self.assertEqual(receipt["pair_results"][0]["pattern_detected"], True)
        vector = receipt["pair_results"][0]["exploratory_complex_iq_vector"]
        self.assertEqual(vector["qualification_disposition"], "EXPLORATORY_NOT_QUALIFIED")
        self.assertFalse(vector["pattern_detected"])
        self.assertGreater(vector["active_absolute_correlation"], 0.99)
        self.assertLess(vector["active_alternative_pattern_correlation"], 0.02)
        self.assertEqual(receipt["complex_iq_vector_assessment"], "EXPLORATORY_NOT_QUALIFIED")
        self.assertEqual(receipt["pilot_pattern_bits"], "10101010")
        self.assertEqual(receipt["receiver_pll_offset_units"], 8)
        self.assertEqual(receipt["receiver_pll_offset_hz_requested"], 7812.5)
        self.assertEqual(receipt["source_controls"][0]["configuration"]["receiver_pll_offset_units"], 8)
        self.assertEqual(receipt["source_controls"][0]["firmware"]["version"], "0.1.13")
        self.assertEqual(capture_offsets, [8, 8])
        self.assertTrue(receipt["source_controls"][0]["pilot_completion_verified"])
        self.assertTrue(receipt["source_controls"][0]["stop_verified"])
        self.assertEqual(receipt["source_controls"][0]["configuration"]["ask_mark"], 32)
        self.assertEqual(receipt["source_controls"][0]["configuration"]["apwr_code"], 32)
        self.assertEqual(receipt["source_controls"][0]["configuration"]["ask_space"], 63)
        self.assertIn("held on", receipt["source_controls"][0]["configuration"]["space_gate"])
        self.assertFalse(receipt["source_controls"][0]["configuration"]["power_codes_calibrated"])
        self.assertIn(b"TX START ENVELOPE_PILOT\n", fake.writes)
        self.assertNotIn(b"TX START ASK_FRAME\n", fake.writes)

    def test_envelope_pilot_receiver_pll_offset_is_bounded_and_rejects_booleans(self):
        for offset in (True, -13, 13):
            with self.subTest(offset=offset), self.assertRaisesRegex(
                ValueError, "receiver PLL offset units must be an integer"
            ):
                capture_custom_envelope_pilot(
                    "COM24", "COM21", "Board B", "Board A", "pilot",
                    repeats=1, receiver_pll_offset_units=offset,
                )

    def test_envelope_pilot_rejects_legacy_tx_before_radio_commands(self):
        fake = FakeSerial(info={**tx_info(), "version": "0.1.9"})
        with tempfile.TemporaryDirectory() as temp, \
             patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake), \
             patch("sdr8266.txcontrol.capture_rx") as capture:
            with self.assertRaisesRegex(RuntimeError, "envelope pilot .* requires"):
                capture_custom_envelope_pilot(
                    "COM24", "COM21", "Board B", "Board A", Path(temp) / "legacy", repeats=1,
                )
        self.assertEqual(fake.writes, [b"INFO\n"])
        capture.assert_not_called()

    def test_orthogonal_pilot_uses_its_fixed_command_and_verifies_pattern_identity(self):
        pattern_bits = "11001100"
        capabilities = (
            "fixed-toneburst,fixed-ook-frame,fixed-envelope-pilot,"
            "fixed-envelope-pilot-10101010,fixed-envelope-pilot-11001100"
        )
        stop_line = (
            "TX_STOPPED reason=envelope-pilot-complete radio=off shutdown_checks_passed=1 "
            "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
            "previous_active=1 previous_gate_active=1 tx_mode=fixed-envelope-pilot "
            "frame_bits_started=8 frame_symbol_updates=7 frame_max_symbol_lateness_us=2000 "
            f"pilot_pattern_bits={pattern_bits}\r\n"
        )

        class OrthogonalPilotSerial:
            def __init__(self):
                self.replies = []
                self.writes = []

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def reset_input_buffer(self):
                pass

            def write(self, payload):
                self.writes.append(payload)
                if payload == b"INFO\n":
                    info = {**tx_info(), "version": "0.1.12", "capabilities": capabilities}
                    self.replies.append(json.dumps(info).encode("ascii") + b"\r\n")
                elif payload == b"TX ARM LOW_POWER_ISM_2412\n":
                    self.replies.append(
                        b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
                        b"arm_ms=5000 radio=armed\r\n"
                    )
                elif payload == b"TX START ENVELOPE_PILOT_11001100\n":
                    self.replies.extend([
                        (
                            b"TX_STARTING mode=fixed-envelope-pilot pattern_bits=11001100 symbols=8 "
                            b"symbol_ms=200 total_ms=1600 ask_mark=32 ask_space=63 space_gate=on gate=ASK "
                            b"max_symbol_lateness_us=5000 sdk_timer_gate_deadline_ms=1800 "
                            b"channel=1 center_mhz=2412 tone_k=0 apwr_code=32 "
                            b"analog_scale_return_code=0 measured_rf_power=false\r\n"
                        ),
                        stop_line.encode("ascii"),
                    ])

            def readline(self):
                return self.replies.pop(0) if self.replies else b""

        fake = OrthogonalPilotSerial()

        def capture(*_args, **kwargs):
            if kwargs.get("before_capture") is not None:
                kwargs["before_capture"]()
                raise RuntimeError("synthetic active capture interruption after source start")
            prefix = Path(kwargs["output_prefix"])
            iq = np.full(2200, 0.01 + 0j, dtype=np.complex64)
            write_cf32(prefix.with_suffix(".cf32"), iq, 1000.0, {
                "sample_rate_hz": 1000.0, "gap_count": 0, "dropped_samples": 0,
            })
            e4 = np.full(1100, 10000, dtype="<u4")
            e4_path = append_suffix(prefix, ".e4u32")
            e4_path.write_bytes(e4.tobytes())
            e4_hash = hashlib.sha256(e4_path.read_bytes()).hexdigest()
            e4_meta_path = append_suffix(prefix, ".e4u32.json")
            e4_meta_path.write_text(json.dumps({"raw_sha256": e4_hash}) + "\n", encoding="utf-8")
            return {
                "result": "PASS",
                "frame_stats": {"crc_errors": 0, "sequence_gaps": 0},
                "receipt_file": str(append_suffix(prefix, ".capture.json")),
                "e4_series": {
                    "sample_count": int(e4.size),
                    "sample_rate_hz_derived": 500.0,
                    "raw_sha256": e4_hash,
                    "metadata_sha256": hashlib.sha256(e4_meta_path.read_bytes()).hexdigest(),
                },
            }

        with tempfile.TemporaryDirectory() as temp, \
             patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake), \
             patch("sdr8266.txcontrol.capture_rx", side_effect=capture):
            with self.assertRaises(CustomTxCaptureError) as caught:
                capture_custom_envelope_pilot(
                    "COM24", "COM21", "Board B", "Board A", Path(temp) / "orthogonal",
                    repeats=1, pattern_bits=pattern_bits,
                )

        self.assertIn(b"TX START ENVELOPE_PILOT_11001100\n", fake.writes)
        self.assertTrue(caught.exception.source_control["pilot_completion_verified"])
        self.assertTrue(caught.exception.source_control["stop_verified"])
        self.assertTrue(_pilot_completion_passed(stop_line, pattern_bits))

    def test_short_pilot_baseline_keeps_capture_receipt_and_does_not_arm_tx(self):
        fake = FakeSerial(info={
            **tx_info(),
            "version": "0.1.12",
            "capabilities": "fixed-toneburst,fixed-ook-frame,fixed-envelope-pilot,fixed-envelope-pilot-10101010,fixed-envelope-pilot-11001100",
        })

        def capture(*_args, **kwargs):
            prefix = Path(kwargs["output_prefix"])
            iq = np.full(1024, 0.01 + 0j, dtype=np.complex64)
            write_cf32(prefix.with_suffix(".cf32"), iq, 1000.0, {
                "sample_rate_hz": 1000.0, "gap_count": 0, "dropped_samples": 0,
            })
            e4 = np.full(256, 10000, dtype="<u4")
            e4_path = append_suffix(prefix, ".e4u32")
            e4_path.write_bytes(e4.tobytes())
            e4_hash = hashlib.sha256(e4_path.read_bytes()).hexdigest()
            e4_meta_path = append_suffix(prefix, ".e4u32.json")
            e4_meta_path.write_text(json.dumps({"raw_sha256": e4_hash}) + "\n", encoding="utf-8")
            receipt = {
                "result": "PASS",
                "frame_stats": {"crc_errors": 0, "sequence_gaps": 0},
                "receipt_file": str(append_suffix(prefix, ".capture.json")),
                "e4_series": {
                    "sample_count": int(e4.size),
                    "sample_rate_hz_derived": 500.0,
                    "raw_sha256": e4_hash,
                    "metadata_sha256": hashlib.sha256(e4_meta_path.read_bytes()).hexdigest(),
                },
            }
            append_suffix(prefix, ".capture.json").write_text(
                json.dumps(receipt) + "\n", encoding="utf-8")
            return receipt

        with tempfile.TemporaryDirectory() as temp, \
             patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake), \
             patch("sdr8266.txcontrol.capture_rx", side_effect=capture):
            with self.assertRaises(CustomTxCaptureError) as raised:
                capture_custom_envelope_pilot(
                    "COM24", "COM21", "Board B", "Board A", Path(temp) / "pilot", repeats=1,
                )
            error = raised.exception
            self.assertIsNone(error.source_control)
            self.assertEqual(len(error.baseline), 1)
            saved = error.baseline[0]
            self.assertTrue(saved["transmitter_state_verified_off"])
            self.assertEqual(saved["pilot_analysis"], None)
            self.assertEqual(saved["pilot_analysis_failure"]["type"], "ValueError")
            self.assertIn("too short", saved["pilot_analysis_failure"]["message"])
            capture_path = Path(temp) / "pilot-baseline-01.capture.json"
            persisted = json.loads(capture_path.read_text(encoding="utf-8"))
            self.assertEqual(persisted["pilot_analysis_failure"], saved["pilot_analysis_failure"])
            self.assertEqual(fake.writes, [b"INFO\n"])

    def test_ask_level_frame_starts_after_capture_request_and_decodes_fixed_payload(self):
        frame_stop = (
            b"TX_STOPPED reason=frame-complete radio=off shutdown_checks_passed=1 "
            b"gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            b"wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
            b"previous_active=1 previous_gate_active=1 tx_mode=fixed-ask-frame "
            b"frame_bits_started=40 frame_symbol_updates=39 frame_max_symbol_lateness_us=200\r\n"
        )
        fake = FakeSerial([
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed\r\n",
            frame_stop,
        ], info={
            **tx_info(),
            "version": "0.1.15",
            "capabilities": "fixed-toneburst,fixed-ook-frame,fixed-ask-frame,fixed-envelope-pilot",
        })
        capture_order = []
        capture_decimations = []
        capture_pll_offsets = []

        def capture(*_args, **kwargs):
            self.assertTrue(kwargs["prepare_receiver"])
            capture_decimations.append(kwargs["decimation"])
            capture_pll_offsets.append(kwargs["pll_offset_units"])
            prefix = Path(kwargs["output_prefix"])
            after_capture_request = kwargs.get("after_capture_request")
            if after_capture_request is None:
                capture_order.append("radio-off-baseline")
                iq = synthesize_ask_capture(35700.0, amplitude=0.0, noise_rms=0.0005, seed=83)
            else:
                capture_order.append("receiver-prepared")
                capture_order.append("receiver-capture-requested")
                after_capture_request()
                capture_order.append("fixed-frame-started")
                iq = synthesize_ask_capture(35700.0, noise_rms=0.004, seed=84)
            write_cf32(append_suffix(prefix, ".cf32"), iq, 35700.0, {
                "sample_rate_hz": 35700.0,
                "duration_s": len(iq) / 35700.0,
                "scale": "dimensionless",
            })
            return {
                "result": "PASS",
                "frame_stats": {"crc_errors": 0, "sequence_gaps": 0},
                "receipt_file": str(append_suffix(prefix, ".capture.json")),
                "scope": "synthetic mock IQ_EST capture",
            }

        with tempfile.TemporaryDirectory() as temp, \
             patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake), \
             patch("sdr8266.txcontrol.capture_rx", side_effect=capture):
            receipt = capture_custom_ask_frame(
                "COM24", "COM21", "Board B", "Board A", Path(temp) / "ask",
                repeats=1, receiver_decimation=4, receiver_pll_offset_units=8,
            )
            active_capture = json.loads(
                append_suffix(Path(temp) / "ask-active-01", ".capture.json")
                .read_text(encoding="utf-8")
            )
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["active_decode_results"], ["PASS"])
        self.assertEqual(receipt["decoded_payload_bytes"], ["d301a5f5"])
        self.assertEqual(receipt["receiver_capture_integrity"], "PASS")
        self.assertEqual(receipt["fixed_ask_frame_decoding"], "PASS")
        self.assertEqual(receipt["frame_modulation"], "ASK")
        self.assertEqual(receipt["receiver_sample_decimation"], 4)
        self.assertEqual(receipt["receiver_pll_offset_units"], 8)
        self.assertEqual(receipt["receiver_pll_offset_hz_requested"], 7812.5)
        self.assertEqual(capture_decimations, [4, 4])
        self.assertEqual(capture_pll_offsets, [8, 8])
        self.assertEqual(
            active_capture["transmission_control"]["configuration"]["receiver_decimation"], 4
        )
        self.assertEqual(
            active_capture["transmission_control"]["configuration"]["receiver_pll_offset_units"], 8
        )
        self.assertIn("two-level ASK frame", receipt["scope"])
        self.assertEqual(receipt["fixed_frame_hex"], FIXED_FRAME.hex())
        self.assertEqual(capture_order, [
            "radio-off-baseline", "receiver-prepared", "receiver-capture-requested",
            "fixed-frame-started",
        ])
        self.assertAlmostEqual(receipt["source_start_delay_after_rx_capture_request_s"], 0.25)
        self.assertIn(b"TX START ASK_LEVEL_FRAME\n", fake.writes)
        self.assertNotIn(b"TX START ASK_FRAME\n", fake.writes)
        self.assertNotIn(b"TX START\n", fake.writes)
        self.assertIn(b"TX ARM LOW_POWER_ISM_2412\n", fake.writes)

    def test_ask_frame_tx_pll_offset_is_acknowledged_and_center_restore_is_required(self):
        frame_stop = (
            b"TX_STOPPED reason=frame-complete radio=off shutdown_checks_passed=1 "
            b"gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            b"wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
            b"previous_active=1 previous_gate_active=1 tx_mode=fixed-ask-frame "
            b"frame_profile_id=0 frame_bits_started=40 frame_symbol_updates=39 "
            b"frame_max_symbol_lateness_us=200 previous_pll_offset_units=8 "
            b"pll_offset_center_restore_issued=1\r\n"
        )
        fake = FakeSerial([
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
            b"arm_ms=5000 radio=armed pll_offset_units=8\r\n",
            frame_stop,
        ], info={
            **tx_info(),
            "version": "0.1.16",
            "capabilities": "fixed-toneburst,fixed-ask-frame,fixed-ask-frame-profiles-0-1-2",
            "tx_pll_offset_supported": True,
            "tx_pll_offset_max_units": 12,
            "tx_pll_offset_unit_hz": 976.5625,
            "tx_pll_offset_units": 0,
            "tx_pll_offset_center_restore_issued": False,
        })

        def capture(*_args, **kwargs):
            prefix = Path(kwargs["output_prefix"])
            after_capture_request = kwargs.get("after_capture_request")
            if after_capture_request is None:
                iq = synthesize_ask_capture(35700.0, amplitude=0.0, noise_rms=0.0005, seed=83)
            else:
                after_capture_request()
                iq = synthesize_ask_capture(35700.0, noise_rms=0.004, seed=84)
            write_cf32(append_suffix(prefix, ".cf32"), iq, 35700.0, {
                "sample_rate_hz": 35700.0,
                "duration_s": len(iq) / 35700.0,
                "scale": "dimensionless",
            })
            return {
                "result": "PASS",
                "frame_stats": {"crc_errors": 0, "sequence_gaps": 0},
                "receipt_file": str(append_suffix(prefix, ".capture.json")),
                "scope": "synthetic mock IQ_EST capture",
            }

        with tempfile.TemporaryDirectory() as temp, \
             patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake), \
             patch("sdr8266.txcontrol.capture_rx", side_effect=capture):
            receipt = capture_custom_ask_frame(
                "COM24", "COM21", "Board B", "Board A", Path(temp) / "ask-tx-offset",
                repeats=1, receiver_decimation=4, source_pll_offset_units=8,
            )

        control = receipt["source_controls"][0]
        self.assertTrue(receipt["source_controls"][0]["frame_complete_verified"])
        self.assertTrue(control["pll_offset_center_restore_issued"])
        self.assertTrue(control["pll_offset_center_restore_verified"])
        self.assertTrue(control["stop_verified"])
        self.assertEqual(receipt["source_pll_offset_units"], 8)
        self.assertEqual(receipt["source_pll_offset_hz_requested"], 7812.5)
        self.assertEqual(control["final_info"]["tx_pll_offset_units"], 0)
        self.assertIn(b"TX ARM LOW_POWER_ISM_2412 OFFSET 8\n", fake.writes)
        self.assertIn("pll_offset_units=8", control["start_response"])

    def test_ask_profile_one_requires_016_and_decodes_its_sequence_payload_and_crc(self):
        frame_stop = (
            b"TX_STOPPED reason=frame-complete radio=off shutdown_checks_passed=1 "
            b"gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            b"wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
            b"previous_active=1 previous_gate_active=1 tx_mode=fixed-ask-frame "
            b"frame_profile_id=1 frame_bits_started=40 frame_symbol_updates=39 "
            b"frame_max_symbol_lateness_us=200\r\n"
        )
        fake = FakeSerial([
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed\r\n",
            frame_stop,
        ], info={
            **tx_info(),
            "version": "0.1.16",
            "capabilities": "fixed-toneburst,fixed-ook-frame,fixed-ask-frame,fixed-ask-frame-profiles-0-1-2",
        })
        frame = ASK_FRAME_PROFILES[1]

        def capture(*_args, **kwargs):
            prefix = Path(kwargs["output_prefix"])
            after_capture_request = kwargs.get("after_capture_request")
            iq = (synthesize_ask_capture(35700.0, amplitude=0.0, noise_rms=0.0005, seed=83)
                  if after_capture_request is None else None)
            if after_capture_request is not None:
                after_capture_request()
                iq = synthesize_ask_capture(
                    35700.0, frame=frame, noise_rms=0.003, seed=84,
                )
            write_cf32(append_suffix(prefix, ".cf32"), iq, 35700.0, {
                "sample_rate_hz": 35700.0,
                "duration_s": len(iq) / 35700.0,
                "scale": "dimensionless",
            })
            return {
                "result": "PASS",
                "frame_stats": {"crc_errors": 0, "sequence_gaps": 0},
                "receipt_file": str(append_suffix(prefix, ".capture.json")),
                "scope": "synthetic mock IQ_EST capture",
            }

        with tempfile.TemporaryDirectory() as temp, \
             patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake), \
             patch("sdr8266.txcontrol.capture_rx", side_effect=capture):
            receipt = capture_custom_ask_frame(
                "COM24", "COM21", "Board B", "Board A", Path(temp) / "ask-profile-1",
                repeats=1, frame_profile_id=1,
            )
            active_capture = json.loads(
                append_suffix(Path(temp) / "ask-profile-1-active-01", ".capture.json")
                .read_text(encoding="utf-8")
            )

        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["frame_profile_id"], 1)
        self.assertEqual(receipt["frame_profile_name"], "sequence-2-payload-3c")
        self.assertEqual(receipt["fixed_frame_hex"], frame.hex())
        self.assertEqual(receipt["decoded_payload_bytes"], [frame[1:].hex()])
        self.assertEqual(receipt["active_decode_results"], ["PASS"])
        self.assertIn(b"TX START ASK_LEVEL_FRAME PROFILE 1\n", fake.writes)
        self.assertEqual(active_capture["ask_decode"]["expected_frame_hex"], frame.hex())

    def test_nonzero_ask_profile_is_rejected_by_legacy_firmware_before_rx(self):
        fake = FakeSerial(info={
            **tx_info(),
            "version": "0.1.15",
            "capabilities": "fixed-toneburst,fixed-ook-frame,fixed-ask-frame",
        })
        with tempfile.TemporaryDirectory() as temp, \
             patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake), \
             patch("sdr8266.txcontrol.capture_rx") as capture:
            with self.assertRaisesRegex(RuntimeError, "profiles 1 and 2 require TX firmware 0.1.16"):
                capture_custom_ask_frame(
                    "COM24", "COM21", "Board B", "Board A", Path(temp) / "ask-profile-1",
                    repeats=1, frame_profile_id=1,
                )
        capture.assert_not_called()
        self.assertEqual(fake.writes, [b"INFO\n"])

    def test_ask_frame_rejects_014_without_fixed_ook_capability_before_receiver_capture(self):
        fake = FakeSerial(info={
            **tx_info(),
            "version": "0.1.14",
            "capabilities": "fixed-toneburst,fixed-envelope-pilot",
        })
        with tempfile.TemporaryDirectory() as temp, \
             patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake), \
             patch("sdr8266.txcontrol.capture_rx") as capture:
            with self.assertRaisesRegex(RuntimeError, "does not advertise fixed-ook-frame"):
                capture_custom_ask_frame(
                    "COM24", "COM21", "Board B", "Board A", Path(temp) / "ask", repeats=1,
                )
        capture.assert_not_called()
        self.assertEqual(fake.writes, [b"INFO\n"])

    def test_transport_integrity_stays_pass_when_frame_decode_fails(self):
        frame_stop = (
            b"TX_STOPPED reason=frame-complete radio=off shutdown_checks_passed=1 "
            b"gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            b"wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
            b"previous_active=1 previous_gate_active=1 tx_mode=fixed-ook-frame "
            b"frame_bits_started=40 frame_symbol_updates=39 frame_max_symbol_lateness_us=200\r\n"
        )
        fake = FakeSerial([
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed\r\n",
            frame_stop,
        ])

        def capture(*_args, **kwargs):
            prefix = Path(kwargs["output_prefix"])
            after_capture_request = kwargs.get("after_capture_request")
            if after_capture_request is not None:
                after_capture_request()
            iq = synthesize_ask_capture(35700.0, amplitude=0.0, noise_rms=0.0005, seed=91)
            write_cf32(append_suffix(prefix, ".cf32"), iq, 35700.0, {
                "sample_rate_hz": 35700.0,
                "duration_s": len(iq) / 35700.0,
                "scale": "dimensionless",
            })
            return {
                "result": "PASS",
                "frame_stats": {"crc_errors": 0, "sequence_gaps": 0},
                "receipt_file": str(append_suffix(prefix, ".capture.json")),
                "scope": "synthetic mock IQ_EST capture",
            }

        with tempfile.TemporaryDirectory() as temp, \
             patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake), \
             patch("sdr8266.txcontrol.capture_rx", side_effect=capture), \
             patch("sdr8266.txcontrol.decode_ask_frame", return_value={
                 "result": "FAIL", "reason": "no OOK frame in capture"
             }):
            receipt = capture_custom_ask_frame(
                "COM24", "COM21", "Board B", "Board A", Path(temp) / "ask-decode-fail",
                repeats=1,
            )
            active_capture_path = append_suffix(
                Path(temp) / "ask-decode-fail-active-01", ".capture.json")
            active_capture = json.loads(active_capture_path.read_text(encoding="utf-8"))

        self.assertEqual(receipt["result"], "INCONCLUSIVE")
        self.assertEqual(receipt["receiver_capture_integrity"], "PASS")
        self.assertEqual(receipt["active_decode_results"], ["FAIL"])
        self.assertEqual(active_capture["result"], "PASS")
        self.assertEqual(active_capture["ask_decode"]["result"], "FAIL")

    def test_ask_frame_requires_distinct_boards_before_serial_io(self):
        with patch("sdr8266.txcontrol.validate_candidate") as validate, \
             patch("sdr8266.txcontrol._connect") as connect:
            with self.assertRaisesRegex(ValueError, "distinct board aliases"):
                capture_custom_ask_frame(
                    "COM24", "COM21", "Board B", "Board B", "ask-link")
            with self.assertRaisesRegex(ValueError, "distinct serial ports"):
                capture_custom_ask_frame(
                    "COM24", "COM24", "Board B", "Board A", "ask-link")
        validate.assert_not_called()
        connect.assert_not_called()

    def test_ask_frame_rejects_unsupported_decimation_before_serial_io(self):
        with patch("sdr8266.txcontrol.validate_candidate") as validate, \
             patch("sdr8266.txcontrol._connect") as connect:
            for decimation in (1, 8, True):
                with self.subTest(decimation=decimation), self.assertRaisesRegex(
                    ValueError, "receiver decimation must be 4 or 16"
                ):
                    capture_custom_ask_frame(
                        "COM24", "COM21", "Board B", "Board A", "ask-link",
                        repeats=1, receiver_decimation=decimation,
                    )
        validate.assert_not_called()
        connect.assert_not_called()

    def test_ask_frame_rejects_out_of_range_receiver_pll_offset_before_serial_io(self):
        with patch("sdr8266.txcontrol.validate_candidate") as validate, \
             patch("sdr8266.txcontrol._connect") as connect:
            for offset in (-13, 13, True):
                with self.subTest(offset=offset), self.assertRaisesRegex(
                    ValueError, "receiver PLL offset units must be an integer"
                ):
                    capture_custom_ask_frame(
                        "COM24", "COM21", "Board B", "Board A", "ask-link",
                        repeats=1, receiver_pll_offset_units=offset,
                    )
        validate.assert_not_called()
        connect.assert_not_called()

    def test_ask_frame_rejects_invalid_or_simultaneous_tx_pll_offsets_before_serial_io(self):
        with patch("sdr8266.txcontrol.validate_candidate") as validate, \
             patch("sdr8266.txcontrol._connect") as connect:
            for offset in (-13, 13, True):
                with self.subTest(offset=offset), self.assertRaisesRegex(
                    ValueError, "source PLL offset units must be an integer"
                ):
                    capture_custom_ask_frame(
                        "COM24", "COM21", "Board B", "Board A", "ask-link",
                        repeats=1, source_pll_offset_units=offset,
                    )
            with self.assertRaisesRegex(ValueError, "must be tested separately"):
                capture_custom_ask_frame(
                    "COM24", "COM21", "Board B", "Board A", "ask-link",
                    repeats=1, receiver_pll_offset_units=4, source_pll_offset_units=-4,
                )
        validate.assert_not_called()
        connect.assert_not_called()

    def test_active_stop_queues_estop_after_one_fixed_start_and_checks_gate(self):
        fake = FakeSerial([
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed\r\n",
        ])
        with patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake):
            receipt = test_active_estop("COM24", "Board B")
        self.assertEqual(receipt["result"], "PASS")
        self.assertTrue(receipt["active_gate_stop_demonstrated"])
        self.assertIn(b"TX START\nTX ESTOP\n", fake.writes)

    def test_active_stop_with_bounded_pll_offset_requires_center_restore(self):
        offset_info = {
            **tx_info(),
            "version": "0.1.13",
            "tx_pll_offset_supported": True,
            "tx_pll_offset_max_units": 12,
            "tx_pll_offset_unit_hz": 976.5625,
            "tx_pll_offset_units": 0,
            "tx_pll_offset_center_restore_issued": False,
        }
        fake = FakeSerial([
            f"{_ARM_ACK} pll_offset_units=4\r\n".encode("ascii"),
        ], info=offset_info)
        with patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake):
            receipt = test_active_estop("COM24", "Board B", pll_offset_units=4)
        source = receipt["source_control"]
        self.assertEqual(receipt["result"], "PASS")
        self.assertTrue(source["active_state_seen_at_stop"])
        self.assertTrue(source["tone_gate_seen_on_at_stop"])
        self.assertTrue(source["pll_offset_center_restore_verified"])
        self.assertIn(b"TX ARM LOW_POWER_ISM_2412 OFFSET 4\n", fake.writes)
        self.assertIn(b"TX START\nTX ESTOP\n", fake.writes)

    def test_active_stop_fails_if_nonzero_pll_offset_is_not_restored(self):
        offset_info = {
            **tx_info(),
            "version": "0.1.13",
            "tx_pll_offset_supported": True,
            "tx_pll_offset_max_units": 12,
            "tx_pll_offset_unit_hz": 976.5625,
            "tx_pll_offset_units": 0,
            "tx_pll_offset_center_restore_issued": False,
        }
        fake = FakeSerial([
            f"{_ARM_ACK} pll_offset_units=-4\r\n".encode("ascii"),
        ], info=offset_info)
        fake.restore_offset_on_stop = False
        with patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake):
            receipt = test_active_estop("COM24", "Board B", pll_offset_units=-4)
        self.assertEqual(receipt["result"], "FAIL")
        self.assertTrue(receipt["active_gate_stop_demonstrated"])
        self.assertFalse(receipt["source_control"]["pll_offset_center_restore_verified"])

    def test_active_stop_rejects_invalid_pll_offset_before_serial_io(self):
        with patch("sdr8266.txcontrol.validate_candidate") as validate, \
             patch("sdr8266.txcontrol._connect") as connect:
            with self.assertRaisesRegex(ValueError, "PLL offset units"):
                test_active_estop("COM24", "Board B", pll_offset_units=13)
            with self.assertRaisesRegex(ValueError, "PLL offset units"):
                test_active_estop("COM24", "Board B", pll_offset_units=True)
        validate.assert_not_called()
        connect.assert_not_called()

    def test_shutdown_parser_requires_gate_pbus_wifi_and_manual_readbacks(self):
        complete = (
            "TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 "
            "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
            "previous_active=1 previous_gate_active=1"
        )
        self.assertTrue(_shutdown_response_passed(complete))
        self.assertFalse(_shutdown_response_passed(complete.replace("pbus_teardown_ok=1", "pbus_teardown_ok=0")))
        self.assertFalse(_shutdown_response_passed(complete.replace("gate_off_readback=1", "gate_off_readback=0")))

    def test_safe_state_needs_every_firmware_check(self):
        self.assertTrue(_safe_shutdown(tx_info()))
        self.assertFalse(_safe_shutdown({**tx_info(), "wifi_off_readback": False}))
        self.assertFalse(_safe_shutdown({**tx_info(), "tone_gate_off_readback": False}))

    def test_status_is_read_only_and_redacts_unique_ids(self):
        fake = FakeSerial()
        with patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake):
            receipt = operate_tx_fixture("COM24", "Board B", "status")
        self.assertEqual(receipt["result"], "PASS")
        self.assertNotIn("chip_id", receipt["firmware"])
        self.assertNotIn(b"TX START\n", fake.writes)
        self.assertNotIn(b"TX ARM LOW_POWER_ISM_2412\n", fake.writes)

    def test_estop_requires_ack_and_radio_off_info(self):
        fake = FakeSerial([
            b"TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false previous_active=1 previous_gate_active=1\r\n",
        ])
        with patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake):
            receipt = operate_tx_fixture("COM24", "Board B", "estop")
        self.assertTrue(receipt["radio_off_verified"])
        self.assertTrue(receipt["shutdown_checks_passed"])
        self.assertIn(b"TX ESTOP\n", fake.writes)

    def run_comparison(self, fake, capture_side_effect, root, repeats=1,
                       source_board="B", receiver_board="A", sample_count=4096,
                       receiver_channel=1, receiver_window_k=10,
                       receiver_pll_offset_units=0, source_pll_offset_units=0,
                       receiver_low_if_hz=None, receiver_low_if_decimation=256):
        source_port = "COM21" if source_board == "A" else "COM24"
        receiver_port = "COM21" if receiver_board == "A" else "COM24"
        with patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake), \
             patch("sdr8266.txcontrol.capture_rx", side_effect=capture_side_effect):
            return capture_custom_toneburst_comparison(
                source_port, receiver_port, f"Board {source_board}", f"Board {receiver_board}",
                root / "tone-test", repeats=repeats, sample_count=sample_count,
                receiver_channel=receiver_channel, receiver_window_k=receiver_window_k,
                receiver_pll_offset_units=receiver_pll_offset_units,
                source_pll_offset_units=source_pll_offset_units,
                receiver_low_if_hz=receiver_low_if_hz,
                receiver_low_if_decimation=receiver_low_if_decimation)

    def test_comparison_rejects_same_board_alias_before_serial_io(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch("sdr8266.txcontrol.validate_candidate") as validate:
                with self.assertRaisesRegex(ValueError, "distinct board aliases"):
                    capture_custom_toneburst_comparison(
                        "COM21", "COM24", "Board A", "Board A",
                        Path(temp) / "same-board", repeats=1)
            validate.assert_not_called()

    def test_comparison_rejects_out_of_range_receiver_sample_count_before_serial_io(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch("sdr8266.txcontrol.validate_candidate") as validate:
                with self.assertRaisesRegex(ValueError, "receiver sample count"):
                    capture_custom_toneburst_comparison(
                        "COM24", "COM21", "Board B", "Board A",
                        Path(temp) / "short-capture", repeats=1, sample_count=63)
            validate.assert_not_called()

    def test_comparison_rejects_out_of_range_receiver_channel_before_serial_io(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch("sdr8266.txcontrol.validate_candidate") as validate:
                with self.assertRaisesRegex(ValueError, "receiver channel"):
                    capture_custom_toneburst_comparison(
                        "COM24", "COM21", "Board B", "Board A",
                        Path(temp) / "bad-channel", repeats=1, receiver_channel=14)
            validate.assert_not_called()

    def test_comparison_rejects_out_of_range_receiver_window_before_serial_io(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch("sdr8266.txcontrol.validate_candidate") as validate:
                with self.assertRaisesRegex(ValueError, "receiver window k"):
                    capture_custom_toneburst_comparison(
                        "COM24", "COM21", "Board B", "Board A",
                        Path(temp) / "bad-window", repeats=1, receiver_window_k=13)
            validate.assert_not_called()

    def test_comparison_rejects_low_if_with_independent_receiver_pll_offset(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch("sdr8266.txcontrol.validate_candidate") as validate:
                with self.assertRaisesRegex(ValueError, "low-IF supplies its own"):
                    capture_custom_toneburst_comparison(
                        "COM24", "COM21", "Board B", "Board A",
                        Path(temp) / "lowif-offset-conflict", repeats=1,
                        receiver_pll_offset_units=1, receiver_low_if_hz=100_000,
                        receiver_low_if_decimation=15)
            validate.assert_not_called()

    def test_comparison_records_reversed_esp8266_roles(self):
        fake = FakeSerial([
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed\r\n",
            b"TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=100 channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 analog_scale_return_code=0 measured_rf_power=false\r\n",
            b"TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false previous_active=0 previous_gate_active=0\r\n",
        ])

        captured_channels = []
        def capture(*_args, **kwargs):
            prefix = Path(kwargs["output_prefix"])
            samples = kwargs["sample_count"]
            captured_counts.append(samples)
            captured_channels.append(kwargs["channel"])
            value = 0.001 if kwargs.get("before_capture") is None else 0.01
            write_cf32(append_suffix(prefix, ".cf32"), np.full(samples, value + 0j), 35700.0, {
                "sample_rate_hz": 35700.0, "duration_s": samples / 35700.0,
                "scale": "dimensionless",
            })
            if kwargs.get("before_capture") is not None:
                kwargs["before_capture"]()
            return {"result": "PASS", "frame_stats": {"crc_errors": 0, "sequence_gaps": 0}}

        captured_counts = []
        with tempfile.TemporaryDirectory() as temp:
            receipt = self.run_comparison(
                fake, capture, Path(temp), repeats=1,
                source_board="A", receiver_board="B", sample_count=768,
                receiver_channel=6)
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["source_device_alias"], "Board A")
        self.assertEqual(receipt["device_alias"], "Board B")
        self.assertEqual(receipt["receiver_sample_count"], 768)
        self.assertEqual(receipt["receiver_channel"], 6)
        self.assertEqual(receipt["source_channel"], 1)
        self.assertEqual(captured_counts, [768, 768])
        self.assertEqual(captured_channels, [6, 6])
        self.assertEqual(receipt["source_controls"][0]["configuration"]["receiver_channel"], 6)

    def test_comparison_propagates_receiver_window_k_to_both_captures_and_receipt(self):
        fake = FakeSerial([
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed\r\n",
            b"TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=100 channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 analog_scale_return_code=0 measured_rf_power=false\r\n",
            b"TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false previous_active=0 previous_gate_active=0\r\n",
        ])
        captured_windows = []

        def capture(*_args, **kwargs):
            prefix = Path(kwargs["output_prefix"])
            sample_count = kwargs["sample_count"]
            captured_windows.append(kwargs["window_k"])
            value = 0.001 if kwargs.get("before_capture") is None else 0.01
            write_cf32(append_suffix(prefix, ".cf32"), np.full(sample_count, value + 0j), 35700.0, {
                "sample_rate_hz": 35700.0,
                "duration_s": sample_count / 35700.0,
                "scale": "dimensionless",
            })
            if kwargs.get("before_capture") is not None:
                kwargs["before_capture"]()
            return {"result": "PASS", "frame_stats": {"crc_errors": 0, "sequence_gaps": 0}}

        with tempfile.TemporaryDirectory() as temp:
            receipt = self.run_comparison(fake, capture, Path(temp), receiver_window_k=8)

        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["receiver_window_k"], 8)
        self.assertEqual(captured_windows, [8, 8])
        self.assertEqual(receipt["source_controls"][0]["configuration"]["receiver_window_k"], 8)

    def test_low_if_d15_toneburst_comparison_uses_direct_rx_capture_path(self):
        fake = FakeSerial([
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed\r\n",
            b"TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=100 channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 analog_scale_return_code=0 measured_rf_power=false\r\n",
            b"TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false previous_active=0 previous_gate_active=0\r\n",
        ])
        requested = []
        labels = []

        def capture(*_args, **kwargs):
            prefix = Path(kwargs["output_prefix"])
            count = kwargs["sample_count"]
            requested.append({
                "low_if_hz": kwargs.get("low_if_hz"),
                "low_if_decimation": kwargs.get("low_if_decimation"),
                "window_k": kwargs["window_k"],
                "decimation": kwargs["decimation"],
                "timeout_s": kwargs["timeout_s"],
                "active": kwargs.get("before_capture") is not None,
            })
            labels.append(kwargs["owned_source_label"])
            value = 0.001 if kwargs.get("before_capture") is None else 0.01
            write_cf32(append_suffix(prefix, ".cf32"), np.full(count, value + 0j), 16_000.0, {
                "sample_rate_hz": 16_000.0,
                "duration_s": count / 16_000.0,
                "scale": "relative-i16",
            })
            if kwargs.get("before_capture") is not None:
                kwargs["before_capture"]()
            return {
                "result": "PASS",
                "frame_stats": {"crc_errors": 0, "sequence_gaps": 0},
                "scope": "mock finite low-IF capture",
            }

        with tempfile.TemporaryDirectory() as temp:
            receipt = self.run_comparison(
                fake, capture, Path(temp), repeats=1, sample_count=1024,
                receiver_low_if_hz=100_000, receiver_low_if_decimation=15)

        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["receiver_sampling_method"], "direct-iq-est-low-if-cic")
        self.assertEqual(receipt["receiver_low_if_cic_decimation"], 15)
        self.assertEqual(receipt["relative_estimator_rms_contrast"], "NOT_APPLICABLE")
        self.assertEqual(receipt["relative_low_if_iq_rms_contrast"], "PASS")
        self.assertIn("direct low-IF complex I/Q RMS contrast only.", receipt["scope"])
        self.assertEqual(requested, [
            {"low_if_hz": 100_000, "low_if_decimation": 15, "window_k": 5,
             "decimation": 1, "timeout_s": 25.0, "active": False},
            {"low_if_hz": 100_000, "low_if_decimation": 15, "window_k": 5,
             "decimation": 1, "timeout_s": 25.0, "active": True},
        ])
        self.assertIn("k=5", labels[1])

    def test_fixed_test_starts_only_after_receiver_prepare_and_passes_relative_contrast(self):
        fake = FakeSerial([
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed\r\n",
            b"TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=100 channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 analog_scale_return_code=0 measured_rf_power=false\r\n",
            b"TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false previous_active=0 previous_gate_active=0\r\n",
        ])
        capture_order = []

        def capture(*_args, **kwargs):
            self.assertTrue(kwargs["prepare_receiver"])
            prefix = Path(kwargs["output_prefix"])
            before_capture = kwargs.get("before_capture")
            capture_order.append("active" if before_capture is not None else "baseline")
            value = 0.001 if before_capture is None else 0.01
            if before_capture is not None:
                self.assertIn("APWR input code 32", kwargs["owned_source_label"])
            write_cf32(append_suffix(prefix, ".cf32"), np.full(4096, value + 0j), 35700.0, {
                "sample_rate_hz": 35700.0,
                "duration_s": 4096 / 35700.0,
                "scale": "dimensionless",
            })
            if before_capture is not None:
                before_capture()
            return {
                "result": "PASS",
                "frame_stats": {"crc_errors": 0, "sequence_gaps": 0},
                "receipt_file": str(append_suffix(prefix, ".capture.json")),
                "scope": "synthetic mock",
            }

        with tempfile.TemporaryDirectory() as temp:
            receipt = self.run_comparison(fake, capture, Path(temp))
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["relative_estimator_rms_contrast"], "PASS")
        self.assertEqual(receipt["comparison_design"],
                         "1 interleaved radio-off baseline/active pair")
        self.assertIn("single-run IQ_EST RMS contrast only.", receipt["scope"])
        self.assertEqual(receipt["comparison_order"],
                         "radio-off baseline immediately followed by active capture for each pair")
        self.assertAlmostEqual(receipt["pairwise_active_to_baseline_rms_ratios"][0], 10.0, places=5)
        self.assertEqual(capture_order, ["baseline", "active"])
        self.assertAlmostEqual(receipt["relative_contrast_db"], 20.0, places=5)
        self.assertLess(fake.writes.index(b"TX ARM LOW_POWER_ISM_2412\n"),
                        fake.writes.index(b"TX START\n"))
        self.assertIn(b"TX ESTOP\n", fake.writes)

    def test_bounded_source_pll_offset_is_reported_before_start_and_stop(self):
        info = {**tx_info(), "version": "0.1.13", "tx_pll_offset_supported": True,
                "tx_pll_offset_max_units": 12, "tx_pll_offset_unit_hz": 976.5625}
        fake = FakeSerial([
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
            b"arm_ms=5000 radio=armed pll_offset_units=4\r\n",
            b"TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=100 "
            b"channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 pll_offset_units=4 "
            b"analog_scale_return_code=0 measured_rf_power=false\r\n",
            b"TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 "
            b"gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
            b"wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
            b"previous_active=0 previous_gate_active=0 previous_pll_offset_units=4 "
            b"pll_offset_center_restore_issued=1\r\n",
        ], info=info)

        def capture(*_args, **kwargs):
            prefix = Path(kwargs["output_prefix"])
            sample_count = kwargs["sample_count"]
            value = 0.001 if kwargs.get("before_capture") is None else 0.01
            write_cf32(append_suffix(prefix, ".cf32"), np.full(sample_count, value + 0j), 35700.0, {
                "sample_rate_hz": 35700.0,
                "duration_s": sample_count / 35700.0,
                "scale": "dimensionless",
            })
            if kwargs.get("before_capture") is not None:
                kwargs["before_capture"]()
            return {"result": "PASS", "frame_stats": {"crc_errors": 0, "sequence_gaps": 0}}

        with tempfile.TemporaryDirectory() as temp:
            receipt = self.run_comparison(
                fake, capture, Path(temp), sample_count=64, source_pll_offset_units=4,
            )
        source = receipt["source_controls"][0]
        self.assertIn(b"TX ARM LOW_POWER_ISM_2412 OFFSET 4\n", fake.writes)
        self.assertEqual(source["configuration"]["source_pll_offset_units"], 4)
        self.assertEqual(source["configuration"]["source_pll_offset_hz_requested"], 3906.25)
        self.assertEqual(source["arm_response"].split()[-1], "pll_offset_units=4")
        self.assertIn("pll_offset_units=4", source["start_response"])
        self.assertIn("pll_offset_center_restore_issued=1", source["stop_response"])
        self.assertTrue(source["stop_verified"])

    def test_failed_source_stop_blocks_next_interleaved_baseline(self):
        fake = FakeSerial([
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed\r\n",
            b"TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=100 channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 analog_scale_return_code=0 measured_rf_power=false\r\n",
            b"TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 gate_off_readback=1 pbus_teardown_ok=0 manual_mode_off_readback=1 wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false previous_active=0 previous_gate_active=0\r\n",
        ])
        capture_order = []

        def capture(*_args, **kwargs):
            prefix = Path(kwargs["output_prefix"])
            before_capture = kwargs.get("before_capture")
            capture_order.append("active" if before_capture is not None else "baseline")
            write_cf32(append_suffix(prefix, ".cf32"), np.full(4096, 0.01 + 0j), 35700.0, {
                "sample_rate_hz": 35700.0, "duration_s": 4096 / 35700.0,
                "scale": "dimensionless",
            })
            if before_capture is not None:
                before_capture()
            return {
                "result": "PASS",
                "frame_stats": {"crc_errors": 0, "sequence_gaps": 0},
                "scope": "mock finite receiver capture",
                "receipt_file": str(append_suffix(prefix, ".capture.json")),
            }

        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(CustomTxCaptureError):
                self.run_comparison(fake, capture, Path(temp), repeats=2)
        self.assertEqual(capture_order, ["baseline", "active"])
        self.assertEqual(fake.writes.count(b"TX START\n"), 1)

    def test_comparison_preflights_e4_sidecars_before_serial_io(self):
        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "tone-test"
            collision = Path(temp) / "tone-test-active-01.e4u32"
            collision.write_bytes(b"existing")
            with patch("sdr8266.txcontrol.validate_candidate") as validate:
                with self.assertRaisesRegex(FileExistsError, "e4u32"):
                    capture_custom_toneburst_comparison(
                        "COM24", "COM21", "Board B", "Board A", prefix, repeats=1)
            validate.assert_not_called()

    def test_capture_failure_after_start_still_issues_estop(self):
        fake = FakeSerial([
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed\r\n",
            b"TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=100 channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 analog_scale_return_code=0 measured_rf_power=false\r\n",
            b"TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false previous_active=0 previous_gate_active=0\r\n",
        ])

        def fail_capture(*_args, **kwargs):
            before_capture = kwargs.get("before_capture")
            if before_capture is not None:
                before_capture()
                raise RuntimeError("simulated receiver failure")
            prefix = Path(kwargs["output_prefix"])
            write_cf32(append_suffix(prefix, ".cf32"), np.ones(4096, dtype=np.complex64), 35700.0, {
                "sample_rate_hz": 35700.0,
                "duration_s": 4096 / 35700.0,
                "scale": "dimensionless",
            })
            return {
                "result": "PASS",
                "frame_stats": {"crc_errors": 0, "sequence_gaps": 0},
                "receipt_file": str(append_suffix(prefix, ".capture.json")),
            }

        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(CustomTxCaptureError) as caught:
                self.run_comparison(fake, fail_capture, Path(temp))
        self.assertTrue(caught.exception.source_control["stop_verified"])
        self.assertIn(b"TX ESTOP\n", fake.writes)


if __name__ == "__main__":
    unittest.main()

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
from sdr8266.longcode import (
    _long_code_completion_passed,
    _long_code_start_verified,
    _supports_tx_long_code,
    capture_long_code_pilot,
)
from sdr8266.pilot import FIXED_VECTOR_PILOT_CODE_BITS


TX_INFO = {
    "type": "info",
    "firmware": "sdr8266-tx-fixed-2412",
    "version": "0.1.14",
    "chip": "ESP8266EX",
    "capabilities": "fixed-toneburst,fixed-ook-frame,fixed-envelope-pilot,fixed-long-code-pilot",
    "ask": 63,
    "apwr_code": 32,
    "radio": "off",
    "shutdown_checks_passed": True,
    "tone_gate_off_readback": True,
    "pbus_teardown_ok": True,
    "manual_mode_off_readback": True,
    "wifi_off_readback": True,
    "tx_clock_disable_issued": True,
    "tx_clock_readback": False,
}

START_LINE = (
    f"TX_STARTING mode=fixed-long-code-pilot code_bits={FIXED_VECTOR_PILOT_CODE_BITS} "
    "symbols=31 symbol_ms=100 total_ms=3100 ask_mark=32 ask_space=63 space_gate=on gate=ASK "
    "max_symbol_lateness_us=5000 sdk_timer_gate_deadline_ms=3300 channel=1 center_mhz=2412 "
    "tone_k=0 apwr_code=32 analog_scale_return_code=0 measured_rf_power=false"
)

STOP_LINE = (
    "TX_STOPPED reason=long-code-pilot-complete radio=off shutdown_checks_passed=1 "
    "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 wifi_off_readback=1 "
    "tx_clock_disable_issued=1 tx_clock_readback=false previous_active=1 previous_gate_active=1 "
    "tx_mode=fixed-long-code-pilot frame_bits_started=31 frame_symbol_updates=30 "
    "frame_max_symbol_lateness_us=20 pilot_pattern_bits=none "
    f"long_code_pilot_bits={FIXED_VECTOR_PILOT_CODE_BITS} long_code_pilot_symbols=31 "
    "previous_pll_offset_units=0 pll_offset_center_restore_issued=0"
)


class FakeTxSerial:
    def __init__(self, info=TX_INFO):
        self.info = dict(info)
        self.replies = []
        self.writes = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def reset_input_buffer(self):
        self.replies.clear()

    def write(self, payload):
        self.writes.append(payload)
        if payload == b"INFO\n":
            self.replies.append(json.dumps(self.info).encode("ascii") + b"\r\n")
        elif payload == b"TX ARM LOW_POWER_ISM_2412\n":
            self.replies.append(
                b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
                b"arm_ms=5000 radio=armed\r\n"
            )
        elif payload == b"TX START LONG_CODE_PILOT\n":
            self.replies.extend([START_LINE.encode("ascii") + b"\r\n",
                                 STOP_LINE.encode("ascii") + b"\r\n"])
        elif payload == b"TX ESTOP\n":
            self.replies.append(STOP_LINE.replace(
                "reason=long-code-pilot-complete", "reason=emergency-stop"
            ).encode("ascii") + b"\r\n")

    def readline(self):
        return self.replies.pop(0) if self.replies else b""


class LongCodeControllerTests(unittest.TestCase):
    def test_start_and_completion_acknowledgments_require_exact_fixed_schedule(self):
        self.assertTrue(_long_code_start_verified(START_LINE))
        self.assertFalse(_long_code_start_verified(START_LINE.replace("center_mhz=2412", "center_mhz=2437")))
        self.assertTrue(_long_code_completion_passed(STOP_LINE))
        self.assertFalse(_long_code_completion_passed(STOP_LINE.replace("long_code_pilot_symbols=31", "long_code_pilot_symbols=30")))

    def test_tx_firmware_version_is_capability_scoped_and_forward_compatible(self):
        self.assertTrue(_supports_tx_long_code(TX_INFO))
        self.assertTrue(_supports_tx_long_code({**TX_INFO, "version": "0.1.16"}))
        self.assertFalse(_supports_tx_long_code({**TX_INFO, "version": "0.1.13"}))
        self.assertFalse(_supports_tx_long_code({**TX_INFO, "version": "dev"}))
        self.assertFalse(_supports_tx_long_code({**TX_INFO, "firmware": "other-tx"}))

    def test_lowif_controller_uses_iq_magnitude_timing_not_e4_detection(self):
        fake = FakeTxSerial({**TX_INFO, "version": "0.1.16"})
        rx_calls = []
        sample_rate_hz = 976.5625

        def capture_rx(_port, _alias, channel, sample_count, window_k,
                       owned_source_label, output_prefix, **kwargs):
            prefix = Path(output_prefix)
            rx_calls.append((prefix.name, kwargs.get("low_if_hz"),
                             kwargs.get("low_if_decimation"), kwargs.get("decimation"),
                             kwargs.get("pll_offset_units"), kwargs.get("timeout_s")))
            if kwargs.get("before_capture") is not None:
                kwargs["before_capture"]()
            time_s = np.arange(sample_count, dtype=np.float64) / sample_rate_hz
            rng = np.random.default_rng(20261129 if "baseline" in prefix.name else 8266)
            if "active" in prefix.name:
                code = np.fromiter((int(bit) for bit in FIXED_VECTOR_PILOT_CODE_BITS), dtype=np.float64)
                start_s = 0.183
                period_s = 0.1002
                indices = np.floor((time_s - start_s) / period_s).astype(np.int64)
                inside = (indices >= 0) & (indices < code.size)
                envelope = np.ones(sample_count, dtype=np.float64)
                envelope[inside] = np.where(code[indices[inside]] == 1.0, 0.70, 1.0)
                iq = envelope * np.exp(1j * (2 * np.pi * 317 * time_s - 1.1))
            else:
                iq = np.zeros(sample_count, dtype=np.complex128)
            iq += 0.08 * (rng.normal(size=sample_count) + 1j * rng.normal(size=sample_count))
            write_cf32(append_suffix(prefix, ".cf32"), iq.astype(np.complex64),
                       sample_rate_hz, {"synthetic_test": True, "low_if_hz": 100000})
            return {
                "result": "PASS",
                "frame_stats": {
                    "crc_errors": 0, "sequence_gaps": 0,
                    "e4_expected": 64, "e4_valid": 64,
                },
                "firmware": {"firmware": "sdr8266-rx-iqest", "version": "0.1.15"},
                "measurements": {"sample_rate_hz_observed_median": sample_rate_hz},
                "e4_series": {"sample_count": 1024},
                "low_if": {"requested_if_hz": 100000, "cic_decimation": 256},
            }

        with tempfile.TemporaryDirectory() as temporary, \
                patch("sdr8266.longcode.validate_candidate"), \
                patch("sdr8266.longcode._connect", return_value=fake), \
                patch("sdr8266.longcode.capture_rx", side_effect=capture_rx):
            result = capture_long_code_pilot(
                "COM24", "COM21", "Board B", "Board A",
                Path(temporary) / "lowif-long-code",
                repeats=1, sample_count=4096, receiver_low_if_hz=100000,
                receiver_low_if_decimation=256,
            )

        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["receiver_sampling_method"], "low-if-iq-magnitude-envelope")
        self.assertEqual(result["receiver_low_if_hz"], 100000)
        self.assertEqual(result["fixed_code_detection_by_metric"], {
            "low_if_iq_magnitude_envelope": "PASS",
            "e4_raw_register": "NOT_RUN",
        })
        self.assertGreater(result["pair_results"][0]["active_absolute_correlation"], 0.98)
        self.assertEqual(len(rx_calls), 2)
        self.assertTrue(all(call[1:] == (100000, 256, 1, 0, 25.0) for call in rx_calls))

    def test_mocked_off_active_capture_detects_code_and_stops_source(self):
        fake = FakeTxSerial()
        captures = []
        window_ks = []

        def capture_rx(_port, _alias, channel, sample_count, window_k,
                       owned_source_label, output_prefix, **kwargs):
            prefix = Path(output_prefix)
            captures.append(prefix.name)
            window_ks.append(window_k)
            if kwargs.get("before_capture") is not None:
                kwargs["before_capture"]()
            iq = np.zeros(sample_count, dtype=np.complex64)
            if "-active-" in prefix.name:
                rate = 600.0
                start = 30
                period = 60
                for index, bit in enumerate(FIXED_VECTOR_PILOT_CODE_BITS):
                    if bit == "1":
                        lo = start + index * period
                        iq[lo:lo + period] = 1.0 + 0.5j
            else:
                rate = 600.0
            write_cf32(append_suffix(prefix, ".cf32"), iq, rate, {"synthetic_test": True})
            e4_rate = rate / 4.0
            e4_values = np.full(sample_count // 4, 25_000_000, dtype="<u4")
            if "-active-" in prefix.name:
                start = 1
                period = int(round(e4_rate * 0.1))
                for index, bit in enumerate(FIXED_VECTOR_PILOT_CODE_BITS):
                    lo = start + index * period
                    hi = min(lo + period, e4_values.size)
                    if lo < hi:
                        e4_values[lo:hi] = 26_000_000 if bit == "1" else 24_000_000
            else:
                rng = np.random.default_rng(8266)
                e4_values = (25_000_000 + rng.normal(0.0, 100_000.0, e4_values.size)).astype("<u4")
            e4_path = append_suffix(prefix, ".e4u32")
            e4_path.write_bytes(e4_values.tobytes())
            e4_metadata = {
                "format": "SDR8266-E4U32-v1",
                "endianness": "little",
                "raw_file": e4_path.name,
                "paired_iq_file": append_suffix(prefix, ".cf32").name,
                "sample_count": int(e4_values.size),
                "raw_sha256": hashlib.sha256(e4_path.read_bytes()).hexdigest(),
                "e4_sample_rate_hz_derived": e4_rate,
                "iq_sample_stride": 4,
            }
            e4_metadata_path = append_suffix(prefix, ".e4u32.json")
            e4_metadata_path.write_text(json.dumps(e4_metadata), encoding="utf-8")
            return {
                "result": "PASS",
                "frame_stats": {"crc_errors": 0, "sequence_gaps": 0},
                "firmware": {"firmware": "sdr8266-rx-iqest", "version": "0.1.10"},
                "measurements": {"sample_rate_hz_observed_median": rate},
                "e4_series": {
                    "raw_sha256": e4_metadata["raw_sha256"],
                    "metadata_sha256": hashlib.sha256(e4_metadata_path.read_bytes()).hexdigest(),
                    "sample_count": int(e4_values.size),
                },
            }

        with tempfile.TemporaryDirectory() as temporary, \
                patch("sdr8266.longcode.validate_candidate"), \
                patch("sdr8266.longcode._connect", return_value=fake), \
                patch("sdr8266.longcode.capture_rx", side_effect=capture_rx):
            result = capture_long_code_pilot(
                "COM24", "COM21", "Board B", "Board A",
                Path(temporary) / "long-code",
                repeats=1, sample_count=3072,
                receiver_window_k=11,
            )

        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["receiver_capture_integrity"], "PASS")
        self.assertTrue(result["source_shutdown_checks"] == "PASS")
        self.assertTrue(result["pilot_completion"] == "PASS")
        self.assertEqual(result["fixed_code_detection_by_metric"]["e4_raw_register"], "PASS")
        self.assertAlmostEqual(result["pair_results"][0]["active_absolute_correlation"], 1.0)
        self.assertGreaterEqual(result["pair_results"][0]["active_minus_baseline_correlation"], 0.20)
        self.assertEqual(len([write for write in fake.writes if write.startswith(b"TX START")]), 1)
        self.assertEqual(captures, ["long-code-baseline-01", "long-code-active-01"])
        self.assertEqual(window_ks, [11, 11])
        self.assertEqual(result["receiver_window_k"], 11)

    def test_invalid_window_k_is_rejected_before_serial_io(self):
        fake = FakeTxSerial()
        with tempfile.TemporaryDirectory() as temporary, \
                patch("sdr8266.longcode.validate_candidate") as validate, \
                patch("sdr8266.longcode._connect", return_value=fake) as connect:
            with self.assertRaisesRegex(ValueError, "window k"):
                capture_long_code_pilot(
                    "COM24", "COM21", "Board B", "Board A",
                    Path(temporary) / "long-code", repeats=1,
                    receiver_window_k=13,
                )
        validate.assert_not_called()
        connect.assert_not_called()
        self.assertEqual(fake.writes, [])

    def test_firmware_without_long_code_capability_never_arms(self):
        info = dict(TX_INFO)
        info["capabilities"] = "fixed-toneburst,fixed-ook-frame"
        fake = FakeTxSerial(info)
        with tempfile.TemporaryDirectory() as temporary, \
                patch("sdr8266.longcode.validate_candidate"), \
                patch("sdr8266.longcode._connect", return_value=fake), \
                patch("sdr8266.longcode.capture_rx") as capture:
            with self.assertRaisesRegex(RuntimeError, "does not advertise"):
                capture_long_code_pilot(
                    "COM24", "COM21", "Board B", "Board A",
                    Path(temporary) / "long-code", repeats=1,
                )
        self.assertNotIn(b"TX ARM LOW_POWER_ISM_2412\n", fake.writes)
        self.assertNotIn(b"TX START LONG_CODE_PILOT\n", fake.writes)
        capture.assert_not_called()


if __name__ == "__main__":
    unittest.main()

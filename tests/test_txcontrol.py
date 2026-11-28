import json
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
from sdr8266.txcontrol import (CustomTxCaptureError, _safe_shutdown,
                               _shutdown_response_passed,
                               capture_custom_toneburst_comparison,
                               operate_tx_fixture, test_active_estop)


def tx_info(radio="off"):
    return {
        "type": "info",
        "firmware": "sdr8266-tx-toneburst",
        "version": "0.1.1",
        "chip": "ESP8266EX",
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
    def __init__(self, replies=()):
        self.replies = list(replies)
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
            self.replies.insert(0, json.dumps(tx_info()).encode("ascii") + b"\r\n")
        elif payload == b"TX START\nTX ESTOP\n":
            self.replies.insert(0,
                b"TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 "
                b"gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
                b"wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
                b"previous_active=1 previous_gate_active=1\r\n")
            self.replies.insert(0,
                b"TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=100 "
                b"channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=0 "
                b"analog_scale_return_code=0 measured_rf_power=false\r\n")

    def readline(self):
        return self.replies.pop(0) if self.replies else b""


class TxControlTests(unittest.TestCase):
    def test_active_stop_queues_estop_after_one_fixed_start_and_checks_gate(self):
        fake = FakeSerial([
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=0 arm_ms=5000 radio=armed\r\n",
        ])
        with patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake):
            receipt = test_active_estop("COM24", "Board B")
        self.assertEqual(receipt["result"], "PASS")
        self.assertTrue(receipt["active_gate_stop_demonstrated"])
        self.assertIn(b"TX START\nTX ESTOP\n", fake.writes)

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
                       receiver_channel=1, receiver_window_k=10):
        source_port = "COM21" if source_board == "A" else "COM24"
        receiver_port = "COM21" if receiver_board == "A" else "COM24"
        with patch("sdr8266.txcontrol.validate_candidate"), \
             patch("sdr8266.txcontrol._connect", return_value=fake), \
             patch("sdr8266.txcontrol.capture_rx", side_effect=capture_side_effect):
            return capture_custom_toneburst_comparison(
                source_port, receiver_port, f"Board {source_board}", f"Board {receiver_board}",
                root / "tone-test", repeats=repeats, sample_count=sample_count,
                receiver_channel=receiver_channel, receiver_window_k=receiver_window_k)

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

    def test_comparison_records_reversed_esp8266_roles(self):
        fake = FakeSerial([
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=0 arm_ms=5000 radio=armed\r\n",
            b"TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=100 channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=0 analog_scale_return_code=0 measured_rf_power=false\r\n",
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
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=0 arm_ms=5000 radio=armed\r\n",
            b"TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=100 channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=0 analog_scale_return_code=0 measured_rf_power=false\r\n",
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

    def test_fixed_test_starts_only_after_receiver_prepare_and_passes_relative_contrast(self):
        fake = FakeSerial([
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=0 arm_ms=5000 radio=armed\r\n",
            b"TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=100 channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=0 analog_scale_return_code=0 measured_rf_power=false\r\n",
            b"TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false previous_active=0 previous_gate_active=0\r\n",
        ])
        capture_order = []

        def capture(*_args, **kwargs):
            self.assertTrue(kwargs["prepare_receiver"])
            prefix = Path(kwargs["output_prefix"])
            before_capture = kwargs.get("before_capture")
            capture_order.append("active" if before_capture is not None else "baseline")
            value = 0.001 if before_capture is None else 0.01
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

    def test_failed_source_stop_blocks_next_interleaved_baseline(self):
        fake = FakeSerial([
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=0 arm_ms=5000 radio=armed\r\n",
            b"TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=100 channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=0 analog_scale_return_code=0 measured_rf_power=false\r\n",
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
            b"TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=0 arm_ms=5000 radio=armed\r\n",
            b"TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=100 channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=0 analog_scale_return_code=0 measured_rf_power=false\r\n",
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

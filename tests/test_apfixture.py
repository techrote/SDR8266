import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.apfixture import (ChannelResponseExperimentError,
                               OwnedFixtureCaptureError,
                               FIXTURE_WINDOW_MS, MAX_SESSION_MS,
                               capture_channel_response,
                               capture_with_owned_fixture,
                               operate_ap_fixture)
from sdr8266.artifacts import append_suffix
from sdr8266.rxwire import RxCaptureAttemptError
from sdr8266.formats import write_cf32


class FakeSerial:
    def __init__(self, info, responses=()):
        self.info = info
        self.responses = list(responses)
        self.writes = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def reset_input_buffer(self):
        pass

    def write(self, payload):
        self.writes.append(payload)
        if payload == b"AP START\n":
            self.info["radio"] = "ap"
            self.info["channel"] = 13
        elif payload == b"AP STOP\n":
            self.info["radio"] = "off"
            self.info["channel"] = 0

    def readline(self):
        if self.writes and self.writes[-1] == b"INFO\n":
            self.writes[-1] = b"INFO\n (answered)"
            return json.dumps(self.info).encode("utf-8") + b"\r\n"
        return (self.responses.pop(0).encode("ascii") + b"\r\n") if self.responses else b""


def fixture_info(radio="off", **extra):
    return {
        "type": "info",
        "firmware": "sdr8266-ap-fixture",
        "chip": "ESP8266EX",
        "radio": radio,
        "channel": 13 if radio == "ap" else 0,
        "chip_id": "must-not-escape",
        **extra,
    }


class ApFixtureTests(unittest.TestCase):
    def run_operation(self, fake, action):
        with patch("sdr8266.apfixture.validate_candidate"), \
             patch("sdr8266.apfixture._connect", return_value=fake):
            return operate_ap_fixture("COM24", "Board B", action)

    def test_start_requires_off_and_records_bounded_channel_without_private_ids(self):
        fake = FakeSerial(fixture_info(), [
            f"AP_STARTED window_ms={FIXTURE_WINDOW_MS} channel=13 center_mhz=2472 tx_power_limit_setting_dbm=0 ssid=SDR8266-RX-TEST clients=0"
        ])
        receipt = self.run_operation(fake, "start")
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["source"]["center_frequency_hz"], 2_472_000_000)
        self.assertEqual(receipt["source"]["maximum_active_window_ms"], 30_000)
        self.assertNotIn("chip_id", receipt["firmware"])
        self.assertIn(b"AP START\n", fake.writes)

    def test_start_rejects_active_fixture_without_restarting(self):
        fake = FakeSerial(fixture_info("ap"))
        with self.assertRaisesRegex(RuntimeError, "radio=off"):
            self.run_operation(fake, "start")
        self.assertNotIn(b"AP START\n", fake.writes)

    def test_status_and_stop_are_verified(self):
        status = self.run_operation(FakeSerial(fixture_info("ap")), "status")
        self.assertTrue(status["source_active"])
        stopped = self.run_operation(
            FakeSerial(fixture_info("ap"), ["AP_STOPPED reason=operator radio=off"]), "stop")
        self.assertFalse(stopped["source_active"])

    def test_session_holds_source_uart_open_and_stops_before_firmware_bound(self):
        class SessionSerial(FakeSerial):
            def readline(self):
                if self.writes and self.writes[-1] == b"INFO\n":
                    self.writes[-1] = b"INFO\n (answered)"
                    return json.dumps(self.info).encode("utf-8") + b"\r\n"
                if self.writes and self.writes[-1] == b"AP START\n":
                    self.writes[-1] = b"AP START\n (answered)"
                    return (f"AP_STARTED window_ms={FIXTURE_WINDOW_MS} channel=13 center_mhz=2472 "
                            "tx_power_limit_setting_dbm=0 ssid=SDR8266-RX-TEST clients=0\r\n").encode()
                if self.writes and self.writes[-1] == b"AP STOP\n":
                    self.writes[-1] = b"AP STOP\n (answered)"
                    return b"AP_STOPPED reason=operator radio=off\r\n"
                return b""

        fake = SessionSerial(fixture_info())
        started = []
        with patch("sdr8266.apfixture.validate_candidate"), \
             patch("sdr8266.apfixture._connect", return_value=fake):
            receipt = operate_ap_fixture(
                "COM24", "Board B", "session", session_ms=1_000,
                on_started=started.append,
            )
        self.assertEqual(receipt["result"], "PASS")
        self.assertFalse(receipt["source_active"])
        self.assertTrue(receipt["session"]["source_uart_held_open"])
        self.assertEqual(receipt["session"]["stop_reason"], "operator")
        self.assertIn("window_ms=30000", started[0])
        self.assertLess(fake.writes.index(b"AP START\n (answered)"),
                        fake.writes.index(b"AP STOP\n (answered)"))

    def test_session_duration_stays_inside_firmware_timeout_margin(self):
        for invalid in (999, MAX_SESSION_MS + 1):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "session duration"):
                operate_ap_fixture("COM24", "Board B", "session", session_ms=invalid)

    def test_timeout_action_requires_and_records_firmware_deadline(self):
        class TimeoutSerial(FakeSerial):
            def readline(self):
                if self.writes and self.writes[-1] == b"INFO\n":
                    self.writes[-1] = b"INFO\n (answered)"
                    return json.dumps(self.info).encode("utf-8") + b"\r\n"
                if self.writes and self.writes[-1] == b"AP START\n":
                    self.writes[-1] = b"AP START\n (answered)"
                    return (f"AP_STARTED window_ms={FIXTURE_WINDOW_MS} channel=13 center_mhz=2472 "
                            "tx_power_limit_setting_dbm=0 ssid=SDR8266-RX-TEST clients=0\r\n").encode()
                self.info["radio"] = "off"
                self.info["channel"] = 0
                return b"AP_STOPPED reason=timeout radio=off\r\n"

        fake = TimeoutSerial(fixture_info())
        with patch("sdr8266.apfixture.validate_candidate"), \
             patch("sdr8266.apfixture._connect", return_value=fake):
            receipt = operate_ap_fixture("COM24", "Board B", "timeout")
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["session"]["stop_reason"], "timeout")
        self.assertTrue(receipt["session"]["radio_off_readback"])
        self.assertEqual(sum(write.startswith(b"INFO\n") for write in fake.writes), 2)

    def test_timeout_miss_triggers_emergency_stop_and_fails_timeout_gate(self):
        class FallbackSerial(FakeSerial):
            def readline(self):
                if self.writes and self.writes[-1] == b"INFO\n":
                    self.writes[-1] = b"INFO\n (answered)"
                    return json.dumps(self.info).encode("utf-8") + b"\r\n"
                if self.writes and self.writes[-1] == b"AP START\n":
                    self.writes[-1] = b"AP START\n (answered)"
                    return (f"AP_STARTED window_ms={FIXTURE_WINDOW_MS} channel=13 center_mhz=2472 "
                            "tx_power_limit_setting_dbm=0 ssid=SDR8266-RX-TEST clients=0\r\n").encode()
                if self.writes and self.writes[-1] == b"AP STOP\n":
                    self.writes[-1] = b"AP STOP\n (answered)"
                    return b"AP_STOPPED reason=operator radio=off\r\n"
                return b""

        fake = FallbackSerial(fixture_info())
        now = [0.0]

        def advancing_clock():
            now[0] += 1.0
            return now[0]

        with patch("sdr8266.apfixture.validate_candidate"), \
             patch("sdr8266.apfixture._connect", return_value=fake), \
             patch("sdr8266.apfixture.time.monotonic", side_effect=advancing_clock):
            receipt = operate_ap_fixture("COM24", "Board B", "timeout")
        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["session"]["stop_reason"], "host-emergency-stop")
        self.assertIn(b"AP STOP\n (answered)", fake.writes)

    def test_capture_holds_source_connection_until_verified_stop(self):
        fake = FakeSerial(fixture_info(), [
            f"AP_STARTED window_ms={FIXTURE_WINDOW_MS} channel=13 center_mhz=2472 tx_power_limit_setting_dbm=0 ssid=SDR8266-RX-TEST clients=0",
            "AP_STOPPED reason=operator radio=off",
        ])
        with tempfile.TemporaryDirectory() as temp, \
             patch("sdr8266.apfixture.validate_candidate"), \
             patch("sdr8266.apfixture._connect", return_value=fake), \
             patch("sdr8266.apfixture.capture_rx", return_value={"result": "PASS", "scope": "finite"}) as capture:
            output = Path(temp) / "owned-capture"
            receipt = capture_with_owned_fixture("COM24", "COM21", "Board B", "Board A", output)
            capture.assert_called_once()
            self.assertEqual(capture.call_args.kwargs["channel"], 13)
            self.assertEqual(capture.call_args.kwargs["sample_count"], 1024)
            self.assertTrue(receipt["source_control"]["start_verified"])
            self.assertTrue(receipt["source_control"]["stop_verified"])
            self.assertTrue(append_suffix(output, ".capture.json").is_file())
        self.assertLess(fake.writes.index(b"AP START\n"), fake.writes.index(b"AP STOP\n"))

    def test_capture_failure_still_stops_source(self):
        fake = FakeSerial(fixture_info(), [
            f"AP_STARTED window_ms={FIXTURE_WINDOW_MS} channel=13 center_mhz=2472 tx_power_limit_setting_dbm=0 ssid=SDR8266-RX-TEST clients=0",
            "AP_STOPPED reason=operator radio=off",
        ])
        with patch("sdr8266.apfixture.validate_candidate"), \
             patch("sdr8266.apfixture._connect", return_value=fake), \
             patch("sdr8266.apfixture.capture_rx",
                   side_effect=RxCaptureAttemptError("transfer timeout", "capture-transfer", True)):
            with self.assertRaises(OwnedFixtureCaptureError) as caught:
                capture_with_owned_fixture("COM24", "COM21", "Board B", "Board A", "unused")
        self.assertTrue(caught.exception.capture_started)
        self.assertTrue(caught.exception.source_control["stop_verified"])
        self.assertIn(b"AP STOP\n", fake.writes)

    def test_source_and_receiver_ports_must_be_distinct(self):
        with self.assertRaisesRegex(ValueError, "distinct"):
            capture_with_owned_fixture("COM24", "com24", "Board B", "Board A", "unused")

    def test_channel_response_runs_repeated_off_on_pairs_and_requires_shutdown_readback(self):
        class RepeatingSerial:
            def __init__(self):
                self.active = False
                self.queue = []
                self.writes = []
                self.starts = 0
                self.stops = 0

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def reset_input_buffer(self):
                self.queue.clear()

            def write(self, payload):
                self.writes.append(payload)
                if payload == b"INFO\n":
                    info = {
                        "type": "info",
                        "firmware": "sdr8266-ap-fixture",
                        "version": "0.1.4",
                        "chip": "ESP8266EX",
                        "radio": "ap" if self.active else "off",
                        "channel": 13 if self.active else 0,
                        "shutdown_confirmed": not self.active,
                        "session_count": self.starts,
                        "session_limit": 16,
                        "active_budget_remaining_ms": 60_000,
                        "chip_id": "redact-me",
                    }
                    self.queue.append(json.dumps(info).encode() + b"\r\n")
                elif payload == b"AP START\n":
                    self.active = True
                    self.starts += 1
                    self.queue.append(
                        (f"AP_STARTED window_ms={FIXTURE_WINDOW_MS} channel=13 center_mhz=2472 "
                         "tx_power_limit_setting_dbm=0 ssid=SDR8266-RX-TEST clients=0\r\n").encode()
                    )
                elif payload == b"AP STOP\n":
                    self.active = False
                    self.stops += 1
                    self.queue.append(b"AP_STOPPED reason=operator radio=off\r\n")

            def readline(self):
                return self.queue.pop(0) if self.queue else b""

        fake_source = RepeatingSerial()

        def capture(*_args, fail_active=False, **kwargs):
            callback = kwargs.get("before_capture")
            if callback:
                callback()
            is_active = fake_source.active
            if is_active and fail_active:
                raise RxCaptureAttemptError("simulated transfer loss", "capture-transfer", True)
            value = 0.1 if is_active else 0.01
            samples = np.full(kwargs["sample_count"], value, dtype=np.complex128)
            write_cf32(append_suffix(kwargs["output_prefix"], ".cf32"), samples, 9_440.0)
            return {
                "result": "PASS",
                "frame_stats": {"expected": 1, "valid": 1, "crc_errors": 0,
                                "sequence_gaps": 0, "dropped_samples_estimate": 0},
                "measurements": {"e4_mean_raw_u32": 1000 if is_active else 100,
                                 "e4_min_raw_u32": 900 if is_active else 90,
                                 "e4_max_raw_u32": 1100 if is_active else 110},
            }

        with tempfile.TemporaryDirectory() as temp, \
             patch("sdr8266.apfixture.validate_candidate"), \
             patch("sdr8266.apfixture._connect", return_value=fake_source), \
             patch("sdr8266.apfixture.capture_rx", side_effect=capture):
            report = capture_channel_response(
                "COM24", "COM21", "Board B", "Board A", Path(temp) / "channel.test-v0.1",
                channels=(13, 1), repeats=2, sample_count=64, window_k=12,
                timeout_s=5.0,
            )

        self.assertEqual(report["result"], "PASS")
        self.assertEqual(len(report["pairs"]), 4)
        self.assertEqual(fake_source.starts, 4)
        self.assertEqual(fake_source.stops, 4)
        self.assertFalse(fake_source.active)
        self.assertAlmostEqual(report["pairs"][0]["active_to_baseline_e4_mean_ratio"], 10.0)
        self.assertTrue(report["pairs"][0]["active"]["stop_verified"])

        fake_source.starts = 0
        fake_source.stops = 0
        with tempfile.TemporaryDirectory() as temp, \
             patch("sdr8266.apfixture.validate_candidate"), \
             patch("sdr8266.apfixture._connect", return_value=fake_source), \
             patch("sdr8266.apfixture.capture_rx",
                   side_effect=lambda *args, **kwargs: capture(*args, fail_active=True, **kwargs)), \
             patch("sdr8266.apfixture.disarm_rx", return_value={"result": "PASS"}) as disarm:
            with self.assertRaises(ChannelResponseExperimentError) as caught:
                capture_channel_response(
                    "COM24", "COM21", "Board B", "Board A", Path(temp) / "failure.test-v0.1",
                    channels=(13, 1), repeats=2, sample_count=64, window_k=12,
                    timeout_s=5.0,
                )
        self.assertEqual(fake_source.starts, 1)
        self.assertEqual(fake_source.stops, 1)
        self.assertFalse(fake_source.active)
        disarm.assert_called_once_with("COM21")
        failed_pair = caught.exception.report["pairs"][0]
        self.assertTrue(failed_pair["active"]["stop_verified"])
        self.assertEqual(failed_pair["active"]["receiver_cleanup"]["result"], "PASS")
        self.assertEqual(caught.exception.report["result"], "FAIL")

    def test_channel_response_rejects_same_board_or_port_before_serial_io(self):
        with self.assertRaisesRegex(ValueError, "distinct serial ports"):
            capture_channel_response(
                "COM24", "com24", "Board B", "Board A", "unused",
                channels=(13, 1), repeats=1, sample_count=64, window_k=12,
            )

    def test_channel_response_preflights_e4_sidecars_before_serial_io(self):
        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "screen"
            collision = Path(temp) / "screen-r01-ch13-off.e4u32.json"
            collision.write_text("existing", encoding="utf-8")
            with patch("sdr8266.apfixture.validate_candidate") as validate:
                with self.assertRaisesRegex(FileExistsError, "e4u32.json"):
                    capture_channel_response(
                        "COM24", "COM21", "Board B", "Board A", prefix,
                        channels=(13, 1), repeats=1, sample_count=64, window_k=12,
                    )
            validate.assert_not_called()
        with self.assertRaisesRegex(ValueError, "distinct board aliases"):
            capture_channel_response(
                "COM24", "COM21", "Board B", "board b", "unused",
                channels=(13, 1), repeats=1, sample_count=64, window_k=12,
            )


if __name__ == "__main__":
    unittest.main()

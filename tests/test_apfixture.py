import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.apfixture import (OwnedFixtureCaptureError,
                               FIXTURE_WINDOW_MS, MAX_SESSION_MS,
                               capture_with_owned_fixture,
                               operate_ap_fixture)
from sdr8266.rxwire import RxCaptureAttemptError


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
        with patch("sdr8266.apfixture.validate_candidate"), \
             patch("sdr8266.apfixture._connect", return_value=fake), \
             patch("sdr8266.apfixture.time.monotonic",
                   side_effect=[0.0, 0.0, 10.0, 10.0, 10.1, 43.0, 43.0, 43.0, 43.0]):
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
            self.assertTrue(output.with_suffix(".capture.json").is_file())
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


if __name__ == "__main__":
    unittest.main()

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.apfixture import (OwnedFixtureCaptureError,
                               capture_with_owned_fixture, operate_ap_fixture)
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
            "AP_STARTED window_ms=10000 channel=13 center_mhz=2472 tx_power_limit_setting_dbm=0 ssid=SDR8266-RX-TEST clients=0"
        ])
        receipt = self.run_operation(fake, "start")
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["source"]["center_frequency_hz"], 2_472_000_000)
        self.assertEqual(receipt["source"]["maximum_active_window_ms"], 10_000)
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

    def test_capture_holds_source_connection_until_verified_stop(self):
        fake = FakeSerial(fixture_info(), [
            "AP_STARTED window_ms=10000 channel=13 center_mhz=2472 tx_power_limit_setting_dbm=0 ssid=SDR8266-RX-TEST clients=0",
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
            "AP_STARTED window_ms=10000 channel=13 center_mhz=2472 tx_power_limit_setting_dbm=0 ssid=SDR8266-RX-TEST clients=0",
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

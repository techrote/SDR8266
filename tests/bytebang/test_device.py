from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))
from bytebang.device import DeviceClient, DeviceError, _bounded_command


class FakeSerial:
    def __init__(self, replies):
        self.replies = [x if isinstance(x, bytes) else (json.dumps(x) + "\n").encode() for x in replies]
        self.writes = []

    def write(self, data):
        self.writes.append(data)
        return len(data)

    def readline(self, size):
        return self.replies.pop(0) if self.replies else b""


def response(command="INFO", **kwargs):
    return dict(protocol="BYTEBANG/1", command=command, ok=True, **kwargs)


class DeviceTests(unittest.TestCase):
    def test_identity_and_boot_chatter(self):
        wire = FakeSerial([b"boot ROM\n", response(chip="ESP8266", backend="I2S_INTERNAL")])
        client = DeviceClient(wire)
        self.assertEqual(client.identify(expected_chip="ESP8266")["backend"], "I2S_INTERNAL")
        self.assertEqual(wire.writes, [b"INFO\n"])

    def test_identity_mismatch_never_arms(self):
        wire = FakeSerial([response(chip="ESP8266", backend="I2S_INTERNAL")])
        with self.assertRaisesRegex(DeviceError, "mismatch"):
            DeviceClient(wire).run(100, expected_chip="ESP32-S3", expected_backend="SPI_DMA",
                                   allow_digital_stream=True)
        self.assertEqual(wire.writes, [b"INFO\n"])

    def test_unapproved_run_performs_no_io(self):
        wire = FakeSerial([])
        with self.assertRaises(DeviceError):
            DeviceClient(wire).run(100, expected_chip="ESP8266", expected_backend="I2S_INTERNAL")
        self.assertEqual(wire.writes, [])

    def test_refuse_rf_and_injection_and_unbounded_values(self):
        for text in ["TX", "START\nTX", "ARM 999999", "ARM nan", "BENCH 1001",
                     "CONFIG TAL PLASMA PWM 9999 99 16000000", "CONFIG TAL PLASMA PWM 160 120 -1"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                _bounded_command(text)

    def test_rejected_command_and_oversized_reply(self):
        with self.assertRaisesRegex(DeviceError, "rejected"):
            DeviceClient(FakeSerial([{ "protocol": "BYTEBANG/1", "command": "START", "ok": False }])).command("START")
        with self.assertRaisesRegex(DeviceError, "size"):
            DeviceClient(FakeSerial([b"x" * 8193])).command("INFO")

    def test_start_failure_sends_stop(self):
        wire = FakeSerial([response(chip="ESP8266", backend="I2S_INTERNAL"), response("ARM"),
                           {"protocol": "BYTEBANG/1", "command": "START", "ok": False, "error": "START rejected"},
                           response("STOP"), response("STATUS", state="STOPPED")])
        with self.assertRaisesRegex(DeviceError, "finite device run failed") as caught:
            DeviceClient(wire).run(100, expected_chip="ESP8266", expected_backend="I2S_INTERNAL",
                                   allow_digital_stream=True)
        self.assertEqual(wire.writes[-2:], [b"STOP\n", b"STATUS\n"])
        self.assertEqual(caught.exception.receipt["result"], "FAIL")
        self.assertEqual(caught.exception.receipt["run_error"], "START rejected")

    def test_stale_event_is_not_current_acknowledgement(self):
        wire = FakeSerial([response("EVENT", state="STOPPED"), response("INFO", chip="ESP8266")])
        got = DeviceClient(wire).identify(expected_chip="ESP8266")
        self.assertEqual(got["command"], "INFO")

    def test_stop_acknowledgement_is_not_completion(self):
        wire = FakeSerial([response("STOP"), response("STATUS", state="RUNNING"),
                           response("STATUS", state="STOPPED")])
        stopped = DeviceClient(wire).stop()
        self.assertEqual(stopped["software_stop"], "CONFIRMED")
        self.assertEqual(wire.writes, [b"STOP\n", b"STATUS\n", b"STATUS\n"])


if __name__ == "__main__":
    unittest.main()

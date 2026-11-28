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

    def test_post_start_backend_failure_is_preserved_and_stopped(self):
        wire = FakeSerial([response(chip="ESP32-S3", backend="I2S-DMA"), response("ARM"), response("START"),
            response("STATUS", state="STOPPED", last_error=258), response("STOP"),
            response("STATUS", state="STOPPED", last_error=258)])
        with self.assertRaises(DeviceError) as caught:
            DeviceClient(wire).run(100, expected_chip="ESP32-S3", expected_backend="I2S-DMA", allow_digital_stream=True)
        self.assertEqual(caught.exception.receipt["samples"][0]["last_error"], 258)
        self.assertEqual(caught.exception.receipt["result"], "FAIL")

    def test_no_completed_dma_is_not_success(self):
        for counter in (None, 0, True):
            with self.subTest(counter=counter):
                wire = FakeSerial([response(chip="ESP32-S3", backend="I2S-DMA"), response("ARM"), response("START"),
                    response("STATUS", state="STOPPED", dma_completions=counter), response("STOP"),
                    response("STATUS", state="STOPPED", dma_completions=counter)])
                with self.assertRaises(DeviceError) as caught:
                    DeviceClient(wire).run(100, expected_chip="ESP32-S3", expected_backend="I2S-DMA", allow_digital_stream=True)
                self.assertIn("completed-DMA", caught.exception.receipt["stop_error"])

    def test_completed_work_and_verified_stop_are_retained(self):
        for chip, backend, key in (("ESP8266", "I2S-SLC-INTERNAL", "lines_completed"),
                                   ("ESP32-S3", "SPI-DMA", "dma_completions")):
            with self.subTest(backend=backend):
                wire = FakeSerial([response(chip=chip, backend=backend), response("ARM"), response("START"),
                    response("STATUS", state="RUNNING", **{key: 2}), response("STOP"),
                    response("STATUS", state="STOPPED", **{key: 3})])
                receipt = DeviceClient(wire).run(100, expected_chip=chip, expected_backend=backend, allow_digital_stream=True)
                self.assertEqual(receipt["completed_work"]["count"], 3)
                self.assertEqual(receipt["physical_waveform_observation"], "NOT_RUN")

    def test_unknown_or_missing_run_state_rejected(self):
        for state in (None, "ARMED", "UNKNOWN"):
            with self.subTest(state=state), self.assertRaisesRegex(DeviceError, "invalid finite-run state"):
                DeviceClient.check_run_status({"state": state})


if __name__ == "__main__":
    unittest.main()

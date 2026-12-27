import importlib.util
import io
from pathlib import Path
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
RUNNER_PATH = ROOT / "specimens" / "s3-psram-probe" / "run_op651_prefix_crossover.py"
RUNNER_SPEC = importlib.util.spec_from_file_location("s3_v423_op651_runner", RUNNER_PATH)
RUNNER = importlib.util.module_from_spec(RUNNER_SPEC)
assert RUNNER_SPEC is not None and RUNNER_SPEC.loader is not None
RUNNER_SPEC.loader.exec_module(RUNNER)


class FakePort:
    def __init__(self, *lines: bytes):
        self.lines = list(lines)

    def readline(self) -> bytes:
        return self.lines.pop(0) if self.lines else b""


class Op651PrefixRunnerLineTests(unittest.TestCase):
    def test_firmware_success_record_without_result_is_accepted_after_two_validated_trials(self):
        done = {
            "type": "done",
            "mode": "frame_phasecycle_gap_source1_rotate8_destination",
            "trials": 2,
            "radio_initialized": False,
        }
        self.assertTrue(RUNNER.successful_prefix_completion(done, 2, True))

    def test_success_completion_rejects_failure_or_unverified_shapes(self):
        valid = {
            "type": "done",
            "mode": "frame_phasecycle_gap_source1_rotate8_destination",
            "trials": 2,
            "radio_initialized": False,
        }
        for changes, trial_count, ack in (
            ({"result": "FAIL"}, 2, True),
            ({"mode": "other"}, 2, True),
            ({"trials": 1}, 2, True),
            ({}, 1, True),
            ({}, 2, False),
            ({"radio_initialized": True}, 2, True),
        ):
            done = {**valid, **changes}
            with self.subTest(changes=changes, trial_count=trial_count, ack=ack):
                self.assertFalse(RUNNER.successful_prefix_completion(done, trial_count, ack))

    def test_exact_firmware_command_trace_precedes_ack(self):
        command = "DSTMAP 84 1084 0"
        port = FakePort(
            f"TRACE command={command}\n".encode("ascii"),
            b"DSTMAP OK shift=84 stride=1084 pre_rotation=0\n",
        )
        log = io.StringIO()
        ack = RUNNER.receive_command_ack(
            port, log, time.monotonic(), command,
            "DSTMAP OK shift=84 stride=1084 pre_rotation=0",
        )
        self.assertEqual(ack, "DSTMAP OK shift=84 stride=1084 pre_rotation=0")
        self.assertEqual(len(log.getvalue().splitlines()), 2)

    def test_unexpected_command_response_fails_closed(self):
        port = FakePort(b"TRACE command=DSTMAP 84 1085 4\n")
        with self.assertRaisesRegex(ValueError, "expected command trace/ack"):
            RUNNER.receive_command_ack(
                port, io.StringIO(), time.monotonic(), "DSTMAP 84 1084 0",
                "DSTMAP OK shift=84 stride=1084 pre_rotation=0",
            )

    def test_safeinfo_and_caps_are_plain_text(self):
        port = FakePort(
            b"SAFEINFO radio=off wifi_initialized=0\n",
            b"CAPS SAFEINFO COPYBENCH_V4230_OP651_PREFIX_CROSSOVER_ACK_POLLING_V37_CONTROL OP651ACKPOLL5S\n",
        )
        log = io.StringIO()
        started = time.monotonic()
        safeinfo, safe_obj = RUNNER.receive_prefix(port, log, started, "SAFEINFO ")
        caps, caps_obj = RUNNER.receive_prefix(port, log, started, "CAPS ")
        self.assertEqual(safeinfo, "SAFEINFO radio=off wifi_initialized=0")
        self.assertIsNone(safe_obj)
        self.assertEqual(caps, "CAPS SAFEINFO COPYBENCH_V4230_OP651_PREFIX_CROSSOVER_ACK_POLLING_V37_CONTROL OP651ACKPOLL5S")
        self.assertIsNone(caps_obj)
        self.assertEqual(len(log.getvalue().splitlines()), 2)

    def test_version_and_mcopy_payloads_remain_structured(self):
        port = FakePort(
            b'VERSION {"revision":"v4.23","profile":"esp32s3"}\n',
            b'MCOPY {"type":"info","radio_initialized":false}\n',
        )
        log = io.StringIO()
        started = time.monotonic()
        version, version_obj = RUNNER.receive_prefix(port, log, started, "VERSION ")
        info, info_obj = RUNNER.receive_prefix(port, log, started, "MCOPY ")
        self.assertEqual(version_obj, {"revision": "v4.23", "profile": "esp32s3"})
        self.assertEqual(info_obj, {"type": "info", "radio_initialized": False})
        self.assertTrue(version.startswith("VERSION "))
        self.assertTrue(info.startswith("MCOPY "))


if __name__ == "__main__":
    unittest.main()

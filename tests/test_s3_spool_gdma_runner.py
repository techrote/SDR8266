from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "specimens" / "s3-spool" / "tools" / "run_s3_spool.py"
SPEC = importlib.util.spec_from_file_location("s3_spool_capture_runner", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
RUNNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNNER)


class S3SpoolGdmaRunnerTests(unittest.TestCase):
    def test_capture_command_rejects_admission_error_without_waiting_for_rxidle(self):
        class FakePort:
            def __init__(self):
                self.commands = []

            def write(self, data):
                self.commands.append(data)

            def flush(self):
                pass

            def readline(self):
                return b"ERR spool_admission stage=8 internal_after=30000\r\n"

        port = FakePort()
        transcript = []
        with self.assertRaisesRegex(RUNNER.RunError, "stage=8"):
            RUNNER.send_capture(port, transcript, "gdma")
        self.assertEqual(port.commands, [b"RX IQSSPOOL_GDMA\n"])
        self.assertEqual(transcript, ["ERR spool_admission stage=8 internal_after=30000"])

    def test_invalid_capture_is_drained_through_rxidle_for_diagnostics(self):
        class FakePort:
            def __init__(self):
                self.lines = [
                    b"SPOOL CAPTURE_STARTED id=0123456789abcdef0123456789abcdef\r\n",
                    b"RXACTIVE bounded\r\n",
                    b"SPOOL PATH mode=gdma batches=0 live_batches=0 dma_max_cycles=0 live_max_cycles=0 dma_failures=0 queue_hwm=0 cpu_tail_bytes=0 append_max_cycles=0\r\n",
                    b"SPOOL CAPTURE_INVALID id=0123456789abcdef0123456789abcdef status=1 overflow=0 dropped=0 guards=3 rx_off=1\r\n",
                    b"RXIDLE\r\n",
                ]

            def write(self, _data):
                pass

            def flush(self):
                pass

            def readline(self):
                return self.lines.pop(0) if self.lines else b""

        transcript = []
        result = RUNNER.send_capture(FakePort(), transcript, "gdma")
        self.assertIn("SPOOL PATH mode=gdma", result[1][2])
        self.assertIn("SPOOL CAPTURE_INVALID", result[4] or "")
        self.assertEqual(result[1][-1], "RXIDLE")

    def test_legacy_cpu_capture_does_not_require_path_line(self):
        self.assertEqual(RUNNER.validate_spool_path_line(None, "cpu"), {})

    def test_cpu_path_rejects_gdma_batch_activity(self):
        line = "SPOOL PATH mode=cpu batches=1 live_batches=0 dma_max_cycles=0 live_max_cycles=0 dma_failures=0 queue_hwm=0 cpu_tail_bytes=0 append_max_cycles=10"
        with self.assertRaises(RUNNER.RunError):
            RUNNER.validate_spool_path_line(line, "cpu")

    def test_gdma_path_requires_live_batches_and_bounded_metrics(self):
        line = "SPOOL PATH mode=gdma batches=122 live_batches=120 dma_max_cycles=135555 live_max_cycles=135552 dma_failures=0 queue_hwm=3 cpu_tail_bytes=2104 append_max_cycles=3200"
        fields = RUNNER.validate_spool_path_line(line, "gdma")
        self.assertEqual(fields["mode"], "gdma")
        self.assertEqual(fields["live_batches"], "120")

    def test_gdma_queue_high_water_is_bounded_by_build_queue_slots(self):
        line = "SPOOL PATH mode=gdma batches=122 live_batches=120 dma_max_cycles=135555 live_max_cycles=135552 dma_failures=0 queue_hwm=2 cpu_tail_bytes=2104 append_max_cycles=3200"
        RUNNER.validate_spool_path_line(line, "gdma", queue_slots=2)
        with self.assertRaises(RUNNER.RunError):
            RUNNER.validate_spool_path_line(line.replace("queue_hwm=2", "queue_hwm=3"), "gdma", queue_slots=2)

    def test_gdma_path_requires_path_line_and_nonzero_live_work(self):
        with self.assertRaises(RUNNER.RunError):
            RUNNER.validate_spool_path_line(None, "gdma")
        line = "SPOOL PATH mode=gdma batches=122 live_batches=0 dma_max_cycles=135555 live_max_cycles=0 dma_failures=0 queue_hwm=3 cpu_tail_bytes=2104 append_max_cycles=3200"
        with self.assertRaises(RUNNER.RunError):
            RUNNER.validate_spool_path_line(line, "gdma")

    def test_gdma_path_rejects_failures_and_unbounded_values(self):
        base = "mode=gdma batches=122 live_batches=120 dma_max_cycles=135555 live_max_cycles=135552 dma_failures=0 queue_hwm=3 cpu_tail_bytes=2104"
        invalid_fields = (
            base.replace("dma_failures=0", "dma_failures=1"),
            base.replace("live_max_cycles=135552", "live_max_cycles=170001"),
            base.replace("queue_hwm=3", "queue_hwm=4"),
            base.replace("cpu_tail_bytes=2104", "cpu_tail_bytes=8416"),
            base.replace("dma_max_cycles=135555", "dma_max_cycles=170001"),
        )
        for fields in invalid_fields:
            with self.subTest(fields=fields), self.assertRaises(RUNNER.RunError):
                RUNNER.validate_spool_path_line(f"SPOOL PATH {fields}", "gdma")


if __name__ == "__main__":
    unittest.main()

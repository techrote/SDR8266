import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rxwire import RxCaptureAttemptError
from sdr8266.artifacts import append_suffix
from sdr8266.workbench_capture import capture_with_operator_source


class WorkbenchCaptureTests(unittest.TestCase):
    def test_rejects_same_board_or_port_before_hardware_operation(self):
        with patch("sdr8266.workbench_capture.validate_candidate") as validate, \
             patch("sdr8266.workbench_capture.capture_rx") as capture:
            with self.assertRaisesRegex(ValueError, "different boards"):
                capture_with_operator_source(ROOT, "A", "COM21", "A", "COM24", True)
            with self.assertRaisesRegex(ValueError, "different COM"):
                capture_with_operator_source(ROOT, "A", "COM21", "B", "com21", True)
        validate.assert_not_called()
        capture.assert_not_called()

    def test_success_opens_receiver_only_and_writes_hashable_portable_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            def capture_fake(port, _alias, **kwargs):
                self.assertEqual(port, "COM21")
                prefix = Path(kwargs["output_prefix"])
                prefix.parent.mkdir(parents=True, exist_ok=True)
                append_suffix(prefix, ".cf32").write_bytes(b"complex")
                append_suffix(prefix, ".cf32.json").write_text("{}\n", encoding="utf-8")
                return {
                    "result": "PASS",
                    "device_alias": "Board A",
                    "complex_file": append_suffix(prefix, ".cf32").name,
                    "metadata_file": append_suffix(prefix, ".cf32.json").name,
                    "received_samples": 1024,
                    "sample_count": 1024,
                    "frame_stats": {"valid": 16, "expected": 16, "crc_errors": 0},
                }

            with patch("sdr8266.workbench_capture.validate_candidate") as validate, \
                 patch("sdr8266.workbench_capture.capture_rx", side_effect=capture_fake) as capture:
                receipt = capture_with_operator_source(
                    root, "A", "COM21", "B", "COM24", True, 1024, 12, 8.0
                )

            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["received_samples"], 1024)
            self.assertIn("evidence/physical/rx/", receipt["receipt_file"])
            self.assertEqual(receipt["complex_file_bytes"], 7)
            self.assertEqual(len(receipt["complex_file_sha256"]), 64)
            self.assertEqual(receipt["metadata_file_bytes"], 4)
            self.assertTrue(receipt["source_control"]["operator_confirmed_AP_STARTED"])
            self.assertFalse(receipt["source_control"]["source_status_read_by_workbench"])
            self.assertFalse(receipt["source_control"]["start_command_sent"])
            self.assertFalse(receipt["source_control"]["stop_command_sent"])
            path = root / Path(receipt["receipt_file"])
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["result"], "PASS")
            validate.assert_called_once_with("COM24")
            capture.assert_called_once()
            self.assertEqual(capture.call_args.args[0], "COM21")
            self.assertEqual(capture.call_args.kwargs["sample_count"], 1024)
            self.assertEqual(capture.call_args.kwargs["window_k"], 12)
            self.assertIn("AP_STARTED operator-confirmed", capture.call_args.kwargs["owned_source_label"])

    def test_unconfirmed_source_is_blocked_before_any_serial_open(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch("sdr8266.workbench_capture.validate_candidate") as validate, \
             patch("sdr8266.workbench_capture.capture_rx") as capture:
            receipt = capture_with_operator_source(
                Path(temp), "A", "COM21", "B", "COM24", False
            )
            self.assertEqual(receipt["result"], "BLOCKED")
            self.assertFalse(receipt["physical_capture_started"])
            self.assertFalse(receipt["source_control"]["start_command_sent"])
            self.assertEqual(receipt["failure"]["type"], "OperatorSourceNotConfirmed")
            self.assertTrue((Path(temp) / receipt["receipt_file"]).is_file())
        validate.assert_not_called()
        capture.assert_not_called()

    def test_capture_failure_preserves_stage_and_operator_source_receipt(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch("sdr8266.workbench_capture.validate_candidate"), \
             patch("sdr8266.workbench_capture.capture_rx",
                   side_effect=RxCaptureAttemptError("transfer timeout", "capture-transfer", True)):
            receipt = capture_with_operator_source(
                Path(temp), "A", "COM21", "B", "COM24", True
            )
            self.assertEqual(receipt["result"], "FAIL")
            self.assertTrue(receipt["physical_capture_started"])
            self.assertEqual(receipt["capture_stage"], "capture-transfer")
            self.assertTrue(receipt["source_control"]["operator_confirmed_AP_STARTED"])
            self.assertFalse(receipt["source_control"]["stop_command_sent"])
            self.assertTrue((Path(temp) / receipt["receipt_file"]).is_file())


if __name__ == "__main__":
    unittest.main()

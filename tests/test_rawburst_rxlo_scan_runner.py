from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from tools.run_rawburst_rxlo_scan import (
    RECEIVER_OFFSET_UNITS,
    SOURCE_OFFSET_SEQUENCE,
    run_scan,
)


class RawBurstRxLoScanRunnerTests(unittest.TestCase):
    def test_runner_uses_preregistered_order_and_retains_separate_artifacts(self) -> None:
        calls: list[tuple[str, dict[str, Any]]] = []

        def capture(port: str, output_path: Path, **kwargs: Any) -> dict[str, Any]:
            calls.append((port, kwargs))
            output_path.write_bytes(b"test capture")
            output_path.with_suffix(output_path.suffix + ".capture.json").write_text("{}")
            return {"result": "PASS", "payload_sha256": f"sha-{len(calls)}"}

        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "scan"
            receipt = run_scan("COM24", "COM21", output, capture_fn=capture)
            self.assertEqual(receipt["result"], "CAPTURES_COMPLETE_PENDING_ANALYSIS")
            self.assertEqual([call[1]["source_pll_offset_units"] for call in calls],
                             list(SOURCE_OFFSET_SEQUENCE))
            self.assertTrue(all(call[1]["receiver_pll_offset_units"] == RECEIVER_OFFSET_UNITS
                                for call in calls))
            self.assertTrue(all(call[0] == "COM24" for call in calls))
            self.assertTrue(all(call[1]["source_port"] == "COM21" for call in calls))
            self.assertTrue(all("peer fixed TX" in call[1]["source_label"]
                                for call in calls))
            self.assertEqual(len(list(output.glob("*.cap20"))), 14)
            self.assertEqual(len(list(output.glob("*.cap20.capture.json"))), 14)
            self.assertTrue((output / "scan-run.json").is_file())

    def test_runner_continues_after_failure_and_marks_run_incomplete(self) -> None:
        calls = 0

        def capture(_port: str, output_path: Path, **_kwargs: Any) -> dict[str, Any]:
            nonlocal calls
            calls += 1
            if calls == 2:
                raise TimeoutError("controlled fixture did not acknowledge")
            output_path.write_bytes(b"test capture")
            output_path.with_suffix(output_path.suffix + ".capture.json").write_text("{}")
            return {"result": "PASS"}

        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "scan"
            receipt = run_scan("COM21", "COM24", output, capture_fn=capture)
            self.assertEqual(calls, 14)
            self.assertEqual(receipt["result"], "INCOMPLETE")
            self.assertEqual(receipt["captures"][1]["capture_result"], "FAIL")
            self.assertEqual(receipt["captures"][1]["failure"]["type"], "TimeoutError")

    def test_runner_supports_explicit_opposite_sideband_scan(self) -> None:
        calls: list[dict[str, Any]] = []
        sequence = (12, -3, 6, 0, 9, -6, 3, -6, 12, 0, 6, -3, 9, 3)

        def capture(_port: str, output_path: Path, **kwargs: Any) -> dict[str, Any]:
            calls.append(kwargs)
            output_path.write_bytes(b"test capture")
            output_path.with_suffix(output_path.suffix + ".capture.json").write_text("{}")
            return {"result": "PASS"}

        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "scan"
            receipt = run_scan("COM24", "COM21", output,
                               receiver_offset_units=-12,
                               source_offset_sequence=sequence,
                               capture_fn=capture)
        self.assertEqual(receipt["result"], "CAPTURES_COMPLETE_PENDING_ANALYSIS")
        self.assertEqual(receipt["receiver_pll_offset_units_requested"], -12)
        self.assertEqual(receipt["source_pll_offset_units_sequence"], list(sequence))
        self.assertEqual([call["source_pll_offset_units"] for call in calls], list(sequence))
        self.assertTrue(all(call["receiver_pll_offset_units"] == -12 for call in calls))

    def test_runner_rejects_out_of_range_requested_offsets(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "receiver PLL offset"):
                run_scan("COM24", "COM21", Path(temp) / "rx", receiver_offset_units=13)
            with self.assertRaisesRegex(ValueError, "source PLL offset"):
                run_scan("COM24", "COM21", Path(temp) / "tx",
                         source_offset_sequence=(0, 13))

    def test_runner_records_source_and_receiver_recovery_on_failed_capture(self) -> None:
        calls = 0

        def capture(_port: str, _output_path: Path, **_kwargs: Any) -> dict[str, Any]:
            nonlocal calls
            calls += 1
            if calls == 1:
                error = RuntimeError("gate admission failed")
                error.capture_recovery = {
                    "receiver": {"radio_off_verified": True,
                                 "pll_center_verified": True},
                    "source": {"radio_off_verified": True,
                               "pll_offset_center_restore_verified": True},
                }
                raise error
            raise TimeoutError("stop after first receipt check")

        with tempfile.TemporaryDirectory() as temp:
            receipt = run_scan("COM24", "COM21", Path(temp) / "scan",
                               capture_fn=capture)
        first = receipt["captures"][0]
        self.assertEqual(receipt["result"], "INCOMPLETE")
        self.assertTrue(first["source_stop_and_rx_center_restore_checked"])
        self.assertTrue(first["recovery"]["receiver"]["radio_off_verified"])
        self.assertTrue(first["recovery"]["source"]["radio_off_verified"])

    def test_runner_rejects_same_board_ports_before_creating_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "scan"
            with self.assertRaisesRegex(ValueError, "different boards"):
                run_scan("COM21", "com21", output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()

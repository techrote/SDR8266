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

    def test_runner_rejects_same_board_ports_before_creating_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "scan"
            with self.assertRaisesRegex(ValueError, "different boards"):
                run_scan("COM21", "com21", output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()

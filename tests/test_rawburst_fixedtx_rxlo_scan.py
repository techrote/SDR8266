from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from tools.run_rawburst_fixedtx_rxlo_scan import (
    RECEIVER_OFFSET_SEQUENCE,
    run_scan,
)


class RawBurstFixedTxRxLoScanTests(unittest.TestCase):
    def test_runner_preserves_balanced_fixed_tx_plan(self) -> None:
        calls: list[dict[str, Any]] = []

        def capture(port: str, output_path: Path, **kwargs: Any) -> dict[str, Any]:
            calls.append({"port": port, **kwargs})
            output_path.write_bytes(b"test capture")
            output_path.with_suffix(output_path.suffix + ".capture.json").write_text("{}")
            return {"result": "PASS", "payload_sha256": f"sha-{len(calls)}"}

        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "scan"
            summary = run_scan("COM24", "COM21", output, capture_fn=capture)
            stored = json.loads((output / "scan-run.json").read_text())
            payload_count = len(list(output.glob("*.cap20")))
            sidecar_count = len(list(output.glob("*.cap20.capture.json")))
        self.assertEqual(summary["result"], "CAPTURES_COMPLETE_PENDING_ANALYSIS")
        self.assertEqual(len(calls), 36)
        self.assertEqual([call["receiver_pll_offset_units"] for call in calls],
                         list(RECEIVER_OFFSET_SEQUENCE))
        self.assertTrue(all(call["source_pll_offset_units"] == 6 for call in calls))
        self.assertTrue(all(call["port"] == "COM24" for call in calls))
        self.assertTrue(all(call["source_port"] == "COM21" for call in calls))
        self.assertEqual(stored["minimum_repeats_per_receiver_setting"], 12)
        self.assertEqual(payload_count, 36)
        self.assertEqual(sidecar_count, 36)

    def test_runner_keeps_attempting_after_a_capture_failure(self) -> None:
        calls = 0

        def capture(_port: str, output_path: Path, **_kwargs: Any) -> dict[str, Any]:
            nonlocal calls
            calls += 1
            if calls == 2:
                error = RuntimeError("gate admission failed")
                error.capture_recovery = {
                    "receiver": {"radio_off_verified": True, "pll_center_verified": True},
                    "source": {"radio_off_verified": True,
                               "pll_offset_center_restore_verified": True},
                }
                raise error
            output_path.write_bytes(b"test capture")
            output_path.with_suffix(output_path.suffix + ".capture.json").write_text("{}")
            return {"result": "PASS"}

        with tempfile.TemporaryDirectory() as temporary:
            summary = run_scan("COM24", "COM21", Path(temporary) / "scan",
                               capture_fn=capture)
        self.assertEqual(calls, 36)
        self.assertEqual(summary["result"], "INCOMPLETE")
        failed = summary["captures"][1]
        self.assertEqual(failed["capture_result"], "FAIL")
        self.assertTrue(failed["source_stop_and_rx_center_restore_checked"])

    def test_runner_rejects_invalid_or_unbalanced_plan_before_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "scan"
            with self.assertRaisesRegex(ValueError, r"holds TX at \+6"):
                run_scan("COM24", "COM21", output, source_offset_units=-6)
            with self.assertRaisesRegex(ValueError, "complete three-setting blocks"):
                run_scan("COM24", "COM21", output,
                         receiver_offset_sequence=(12, 0, -12, 12))
            with self.assertRaisesRegex(ValueError, "different boards"):
                run_scan("COM21", "com21", output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()

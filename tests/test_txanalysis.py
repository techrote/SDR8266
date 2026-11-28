import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.txanalysis import (
    analyze_tx_e4_envelope,
    circular_frequency_delta_cycles,
)


class TxAnalysisTests(unittest.TestCase):
    def test_circular_frequency_delta_keeps_signed_shift_across_nyquist(self):
        self.assertAlmostEqual(circular_frequency_delta_cycles(0.34, -0.49), 0.17)
        self.assertAlmostEqual(circular_frequency_delta_cycles(0.34, 0.18), -0.16)
        with self.assertRaisesRegex(ValueError, "finite"):
            circular_frequency_delta_cycles(float("nan"), 0.1)

    def add_capture(self, root: Path, name: str, values: np.ndarray) -> str:
        tx_dir = root / "evidence" / "physical" / "tx"
        tx_dir.mkdir(parents=True, exist_ok=True)
        raw_path = tx_dir / f"{name}.e4u32"
        metadata_path = tx_dir / f"{name}.e4u32.json"
        capture_path = tx_dir / f"{name}.capture.json"
        values = np.asarray(values, dtype="<u4")
        raw_path.write_bytes(values.tobytes())
        raw_hash = hashlib.sha256(raw_path.read_bytes()).hexdigest()
        metadata = {
            "raw_file": raw_path.name,
            "raw_sha256": raw_hash,
            "sample_count": int(values.size),
        }
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
        metadata_hash = hashlib.sha256(metadata_path.read_bytes()).hexdigest()
        capture_path.write_text(json.dumps({
            "e4_series": {
                "raw_file": raw_path.name,
                "raw_sha256": raw_hash,
                "metadata_file": metadata_path.name,
                "metadata_sha256": metadata_hash,
                "sample_count": int(values.size),
                "sample_rate_hz_derived": 8000.0,
            }
        }), encoding="utf-8")
        return capture_path.relative_to(root).as_posix()

    def test_recovers_four_synthetic_ten_ms_gates_without_claiming_rf_proof(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            baseline = np.ones(800, dtype=np.uint32)
            active = np.ones(800, dtype=np.uint32)
            for start_ms in (0, 20, 40, 60):
                active[start_ms * 8:(start_ms + 10) * 8] = 100
            baseline_ref = self.add_capture(root, "baseline", baseline)
            active_ref = self.add_capture(root, "active", active)
            comparison = root / "evidence" / "physical" / "tx" / "comparison.json"
            comparison.write_text(json.dumps({
                "baseline_captures": [baseline_ref],
                "active_captures": [active_ref],
            }), encoding="utf-8")

            receipt = analyze_tx_e4_envelope(comparison, repository_root=root)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["summary"]["active_long_segment_counts"], [4])
            self.assertEqual(receipt["summary"]["waveform_disposition"],
                             "INCONCLUSIVE: four segments were counted but RF timing is not calibrated")
            durations = receipt["summary"]["active_long_segment_durations_ms"][0]
            np.testing.assert_allclose(durations, [10.0] * 4)

    def test_requested_window_uses_whole_e4_samples_without_fixed_one_ms_claim(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            baseline_ref = self.add_capture(root, "baseline", np.ones(80, dtype=np.uint32))
            active_ref = self.add_capture(root, "active", np.ones(80, dtype=np.uint32) * 2)
            comparison = root / "evidence" / "physical" / "tx" / "comparison.json"
            comparison.write_text(json.dumps({
                "baseline_captures": [baseline_ref],
                "active_captures": [active_ref],
            }), encoding="utf-8")

            receipt = analyze_tx_e4_envelope(
                comparison, repository_root=root, window_ms=0.25
            )

            self.assertEqual(receipt["window_ms_requested"], 0.25)
            self.assertTrue(all(capture["window_samples"] == 2
                                for capture in receipt["captures"]))
            self.assertTrue(all(capture["window_duration_s"] == 0.00025
                                for capture in receipt["captures"]))
            self.assertIn("nearest whole E4 sample count", receipt["method"])
            self.assertNotIn("1 ms", receipt["method"])

    def test_rejects_changed_e4_raw_capture(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            baseline_ref = self.add_capture(root, "baseline", np.ones(800, dtype=np.uint32))
            active_ref = self.add_capture(root, "active", np.ones(800, dtype=np.uint32) * 2)
            comparison = root / "evidence" / "physical" / "tx" / "comparison.json"
            comparison.write_text(json.dumps({
                "baseline_captures": [baseline_ref],
                "active_captures": [active_ref],
            }), encoding="utf-8")
            capture = json.loads((root / active_ref).read_text())
            raw_path = (root / active_ref).parent / capture["e4_series"]["raw_file"]
            raw_path.write_bytes(np.zeros(800, dtype="<u4").tobytes())
            with self.assertRaisesRegex(ValueError, "raw SHA-256 mismatch"):
                analyze_tx_e4_envelope(comparison, repository_root=root)


if __name__ == "__main__":
    unittest.main()

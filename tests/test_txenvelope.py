import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.txenvelope import (analyze_envelope_groups, envelope_segments,
                                matches_gate_pattern, rms_envelope)


class TxEnvelopeTests(unittest.TestCase):
    def test_envelope_segments_recover_four_known_gates(self):
        fs = 10_000
        iq = np.zeros(fs // 10, dtype=np.complex128)
        for start_ms in (5, 25, 45, 65):
            start = int(fs * start_ms / 1000)
            iq[start:start + fs // 100] = 1.0 + 0.0j
        env = rms_envelope(iq, fs, block_ms=1.0)
        segments = envelope_segments(env, threshold=0.5, block_ms=1.0)
        self.assertEqual(len(segments), 4)
        self.assertTrue(matches_gate_pattern(segments))

    def test_analysis_uses_baseline_derived_threshold_and_marks_missing_pattern(self):
        fs = 10_000
        baseline = np.full(1000, 0.001 + 0.0j)
        active = np.full(1000, 0.001 + 0.0j)
        active[:700] = 0.1 + 0.0j
        metadata = {"sample_rate_hz": fs, "capture_mode": "physical-rx-finite-iq-estimator",
                    "claim_class": "PHYSICAL"}
        result = analyze_envelope_groups([(baseline, metadata)], [(active, metadata)])
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertAlmostEqual(result["baseline_p99_dimensionless"], 0.001)
        self.assertEqual(result["active_captures"][0]["high_segments"], [
            {"start_ms": 0.0, "end_ms": 70.0, "duration_ms": 70.0}])
        self.assertFalse(result["active_captures"][0]["matches_expected_gate_pattern"])
        self.assertFalse(result["absolute_rf_measurement"])

    def test_invalid_sample_rates_and_empty_files_fail_closed(self):
        with self.assertRaises(ValueError):
            rms_envelope(np.ones(10, dtype=np.complex64), 0)
        with self.assertRaises(ValueError):
            rms_envelope(np.array([], dtype=np.complex64), 1000)


if __name__ == "__main__":
    unittest.main()

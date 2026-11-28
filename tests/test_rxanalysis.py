import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rxanalysis import _periodicity, analyze_e4_response


class RxAnalysisTests(unittest.TestCase):
    def periodic_series(self, rate: float = 2345.21575985, size: int = 1024) -> np.ndarray:
        t = np.arange(size, dtype=np.float64) / rate
        return (100_000 + 70_000 * np.sin(2 * np.pi * 10 * t)).astype("<u4")

    def test_periodicity_recovers_synthetic_ten_hz_feature(self):
        values = self.periodic_series()
        result = _periodicity(values, 2345.21575985, 0.09, 0.11)
        self.assertAlmostEqual(result["best_frequency_hz"], 10.0, delta=1.0)
        self.assertGreater(result["normalized_log1p_autocorrelation"], 0.7)

    def test_response_analysis_validates_hashes_and_emits_pair_summary(self):
        rate = 2345.21575985
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            baseline = self.periodic_series(rate)
            active = self.periodic_series(rate) + 50
            baseline_path = root / "baseline.e4u32"
            active_path = root / "active.e4u32"
            baseline.tofile(baseline_path)
            active.astype("<u4").tofile(active_path)

            def series_info(path: Path, values: np.ndarray) -> dict[str, object]:
                raw = path.read_bytes()
                raw_hash = hashlib.sha256(raw).hexdigest()
                sidecar_path = path.with_name(path.name + ".json")
                sidecar = {
                    "raw_file": path.name,
                    "raw_sha256": raw_hash,
                    "sample_count": int(values.size),
                }
                sidecar_path.write_text(json.dumps(sidecar), encoding="utf-8")
                return {
                    "raw_file": path.name,
                    "raw_sha256": raw_hash,
                    "metadata_file": sidecar_path.name,
                    "metadata_sha256": hashlib.sha256(sidecar_path.read_bytes()).hexdigest(),
                    "sample_count": int(values.size),
                    "sample_rate_hz_derived": rate,
                }

            report = {
                "pairs": [{
                    "pair_id": "r01-ch13",
                    "receiver_channel": 13,
                    "baseline": {"e4_series": series_info(baseline_path, baseline)},
                    "active": {"e4_series": series_info(active_path, active)},
                }]
            }
            report_path = root / "response.json"
            report_path.write_text(json.dumps(report), encoding="utf-8")
            result = analyze_e4_response(report_path)
            self.assertEqual(result["result"], "PASS")
            self.assertEqual(result["pairs"][0]["active"]["sample_count"], 1024)
            self.assertEqual(result["summary_by_receiver_channel"]["13"]["pair_count"], 1)

            report["pairs"][0]["active"]["e4_series"]["metadata_sha256"] = "0" * 64
            report_path.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "metadata SHA-256 mismatch"):
                analyze_e4_response(report_path)

    def test_constant_series_is_rejected_as_uninformative(self):
        with self.assertRaisesRegex(ValueError, "constant"):
            _periodicity(np.full(1024, 1234, dtype=np.uint32), 2345, 0.09, 0.11)


if __name__ == "__main__":
    unittest.main()

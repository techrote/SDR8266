import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rxwindow import (ALTERNATE_ORDER, EXPECTED_ORDER, EXPECTED_SAMPLES,
                              analyze_rx_window_k_screen)


class RxWindowTests(unittest.TestCase):
    def write_json(self, path: Path, value: dict) -> str:
        payload = json.dumps(value, sort_keys=True).encode("utf-8")
        path.write_bytes(payload)
        return hashlib.sha256(payload).hexdigest()

    def add_capture(self, root: Path, name: str, role: str, k: int, samples: int,
                    sample_rate: float) -> str:
        tx_dir = root / "evidence" / "physical" / "tx"
        tx_dir.mkdir(parents=True, exist_ok=True)
        wire_path = tx_dir / f"{name}.s26wire"
        wire_path.write_bytes(b"serial capture")
        wire_hash = hashlib.sha256(wire_path.read_bytes()).hexdigest()
        cf32_path = tx_dir / f"{name}.cf32"
        cf32_path.write_bytes(bytes(samples * 8))
        e4_path = tx_dir / f"{name}.e4u32"
        e4_count = max(1, samples // 4)
        e4_path.write_bytes(bytes(e4_count * 4))
        e4_metadata_path = tx_dir / f"{name}.e4u32.json"
        e4_hash = hashlib.sha256(e4_path.read_bytes()).hexdigest()
        e4_metadata_hash = self.write_json(e4_metadata_path, {
            "raw_file": e4_path.name,
            "raw_sha256": e4_hash,
            "sample_count": e4_count,
        })
        e4_series = {
            "raw_file": e4_path.name,
            "raw_sha256": e4_hash,
            "metadata_file": e4_metadata_path.name,
            "metadata_sha256": e4_metadata_hash,
            "sample_count": e4_count,
        }
        sidecar_path = tx_dir / f"{name}.cf32.json"
        duration = samples / sample_rate
        self.write_json(sidecar_path, {
            "format": "complex-f32-le-interleaved-iq",
            "sample_count": samples,
            "estimator_window_k": k,
            "sample_rate_hz_observed_median": sample_rate,
            "duration_s": duration,
            "capture_duration_s_from_cycles": duration,
            "wire_sha256": wire_hash,
            "firmware": {
                "firmware": "sdr8266-rx-iqest",
                "version": "0.1.4",
                "chip": "ESP8266EX",
                "radio": "off",
            },
        })
        capture = {
            "result": "PASS",
            "device_alias": "Board A",
            "requested_samples": samples,
            "received_samples": samples,
            "window_k": k,
            "channel": 1,
            "metadata_file": sidecar_path.name,
            "complex_file": cf32_path.name,
            "raw_wire_file": wire_path.name,
            "raw_wire_sha256": wire_hash,
            "frame_stats": {
                "crc_errors": 0,
                "sequence_gaps": 0,
                "dropped_samples_estimate": 0,
                "dropped_e4_samples_estimate": 0,
                "iq_valid": 120,
                "iq_expected": 120,
                "e4_valid": 120,
                "e4_expected": 120,
                "valid": 240,
                "expected": 240,
            },
            "e4_series": e4_series,
            "transmission_control": {
                "stop_verified": True,
                "configuration": {
                    "band_scope": "2.4 GHz ISM only",
                    "center_frequency_hz": 2_412_000_000,
                    "absolute_rf_power_measured": False,
                    "receiver_window_k": k,
                },
            },
        }
        receipt_path = tx_dir / f"{name}.capture.json"
        self.write_json(receipt_path, capture)
        return receipt_path.relative_to(root).as_posix()

    def make_screen(self, root: Path, order=EXPECTED_ORDER, prefix="p") -> list[Path]:
        tx_dir = root / "evidence" / "physical" / "tx"
        paths = []
        for ordinal, k in enumerate(order, start=1):
            samples = EXPECTED_SAMPLES[k]
            sample_rate = samples / 0.04
            baseline = self.add_capture(root, f"{prefix}{ordinal}-baseline", "baseline", k,
                                        samples, sample_rate)
            active = self.add_capture(root, f"{prefix}{ordinal}-active", "active", k,
                                      samples, sample_rate)
            comparison = {
                "result": "PASS",
                "receiver_capture_integrity": "PASS",
                "source_stops_verified": True,
                "receiver_channel": 1,
                "source_channel": 1,
                "receiver_window_k": k,
                "receiver_sample_count": samples,
                "minimum_pairwise_active_to_baseline_rms_ratio": float(10 + ordinal),
                "receiver_agc_or_gain_change_excluded": False,
                "baseline_captures": [baseline],
                "active_captures": [active],
            }
            comparison_path = tx_dir / f"{prefix}{ordinal}.comparison.json"
            self.write_json(comparison_path, comparison)
            paths.append(comparison_path)
        return paths

    def test_validates_balanced_screen_and_reports_cadence_and_ratios(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            comparisons = self.make_screen(root)
            receipt = analyze_rx_window_k_screen(comparisons, repository_root=root)

            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["screen_design"]["order"], [8, 12, 10, 10, 12, 8])
            self.assertEqual(receipt["screen_design"]["duration_ms_min"], 40.0)
            self.assertEqual(receipt["by_window_k"]["8"]["samples_per_capture"], 3792)
            self.assertEqual(receipt["by_window_k"]["10"]["contrast_ratio_median"], 13.5)
            self.assertEqual(len(receipt["captures"]), 12)
            self.assertEqual(receipt["median_contrast_ranking_by_window_k"], [8, 10, 12])
            self.assertIn("calibrated RF amplitude", receipt["limitations"][0])

    def test_combines_reverse_balanced_screen_into_four_pairs_per_k(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            comparisons = self.make_screen(root)
            comparisons.extend(self.make_screen(root, ALTERNATE_ORDER, prefix="q"))
            receipt = analyze_rx_window_k_screen(comparisons, repository_root=root)

            self.assertEqual(receipt["screen_design"]["screen_count"], 2)
            self.assertEqual(receipt["screen_design"]["screen_orders"], [
                list(EXPECTED_ORDER), list(ALTERNATE_ORDER)])
            self.assertEqual(receipt["by_window_k"]["8"]["comparison_count"], 4)
            self.assertEqual(receipt["by_window_k"]["12"]["comparison_count"], 4)

    def test_rejects_wrong_balanced_order(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            comparisons = self.make_screen(root)
            comparisons[0], comparisons[1] = comparisons[1], comparisons[0]
            with self.assertRaisesRegex(ValueError, "window-k/sample count differs"):
                analyze_rx_window_k_screen(comparisons, repository_root=root)

    def test_rejects_modified_wire_capture(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            comparisons = self.make_screen(root)
            comparison = json.loads(comparisons[0].read_text())
            receipt = json.loads((root / comparison["active_captures"][0]).read_text())
            wire_path = (root / comparison["active_captures"][0]).parent / receipt["raw_wire_file"]
            wire_path.write_bytes(b"changed capture")
            with self.assertRaisesRegex(ValueError, "wire SHA-256 mismatch"):
                analyze_rx_window_k_screen(comparisons, repository_root=root)


if __name__ == "__main__":
    unittest.main()

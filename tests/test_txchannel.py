import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.txchannel import analyze_tx_channel_screen


class TxChannelAnalysisTests(unittest.TestCase):
    def add_comparison(self, root: Path, name: str, channel: int,
                       baseline: float, active: float, stop_verified: bool = True) -> Path:
        path = root / f"{name}.comparison.json"
        config = {
            "band_scope": "2.4 GHz ISM only",
            "channel": 1,
            "center_frequency_hz": 2_412_000_000,
            "receiver_channel": channel,
            "receiver_sample_count": 4096,
            "pattern": "four 10 ms gated bursts separated by 10 ms gaps",
            "tone_code": 0,
            "ask_code": 63,
            "apwr_input_code": 0,
        }
        comparison = {
            "claim_class": "PHYSICAL",
            "result": "PASS" if active / baseline >= 2.0 else "INCONCLUSIVE",
            "receiver_capture_integrity": "PASS",
            "relative_estimator_rms_contrast": "PASS" if active / baseline >= 2.0 else "INCONCLUSIVE",
            "source_stops_verified": stop_verified,
            "receiver_channel": channel,
            "source_channel": 1,
            "receiver_window_k": 10,
            "receiver_sample_count": 4096,
            "device_alias": "Board A",
            "source_device_alias": "Board B",
            "baseline_rms_relative": [baseline],
            "active_rms_relative": [active],
            "minimum_active_to_max_baseline_ratio": active / baseline,
            "source_controls": [{
                "device_alias": "Board B",
                "stop_verified": stop_verified,
                "configuration": config,
            }],
        }
        path.write_text(json.dumps(comparison), encoding="utf-8")
        return path

    def make_balanced_receipts(self, root: Path) -> list[Path]:
        values = [
            (1, 0.001, 0.020),
            (6, 0.001, 0.004),
            (6, 0.0012, 0.0038),
            (1, 0.0012, 0.024),
            (1, 0.0011, 0.018),
            (6, 0.0011, 0.0035),
        ]
        return [self.add_comparison(root, f"run-{index}", channel, baseline, active)
                for index, (channel, baseline, active) in enumerate(values, 1)]

    def test_stratifies_balanced_interleaved_receipts_and_keeps_selectivity_inconclusive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            paths = self.make_balanced_receipts(root)

            receipt = analyze_tx_channel_screen(paths, repository_root=root)

            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["selectivity_disposition"], "INCONCLUSIVE")
            self.assertEqual(receipt["tuning_response_disposition"], "PRELIMINARY_ON_CHANNEL_EXCESS")
            self.assertEqual(receipt["channel_schedule"], [1, 6, 6, 1, 1, 6])
            self.assertAlmostEqual(
                receipt["channel_summaries"]["1"]["minimum_active_to_maximum_baseline_ratio"],
                15.0,
            )
            self.assertAlmostEqual(
                receipt["channel_summaries"]["6"]["minimum_active_to_maximum_baseline_ratio"],
                3.5 / 1.2,
            )
            self.assertEqual(receipt["channel_summaries"]["6"]["two_x_conservative_response_screen"],
                             "PASS")

    def test_reports_pooled_off_channel_screen_inconclusive_despite_passing_individual_pairs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            values = [
                (1, 0.0010, 0.020), (6, 0.0010, 0.0022),
                (6, 0.0012, 0.0025), (1, 0.0012, 0.024),
                (1, 0.0011, 0.018), (6, 0.0011, 0.0024),
            ]
            paths = [self.add_comparison(root, f"threshold-{index}", channel,
                                         baseline, active)
                     for index, (channel, baseline, active) in enumerate(values, 1)]

            receipt = analyze_tx_channel_screen(paths, repository_root=root)

            off_summary = receipt["channel_summaries"]["6"]
            self.assertEqual(off_summary["two_x_conservative_response_screen"], "INCONCLUSIVE")
            self.assertLess(off_summary["minimum_active_to_maximum_baseline_ratio"], 2.0)
            self.assertIn("below the 2x", receipt["measurement_disposition"])

    def test_includes_valid_inconclusive_pairs_in_channel_aggregation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            values = [
                (1, 0.0010, 0.016075), (11, 0.0010, 0.000954),
                (11, 0.0010, 0.001690), (1, 0.0010, 0.018135),
                (1, 0.0010, 0.018826), (11, 0.0010, 0.002480),
            ]
            paths = [self.add_comparison(root, f"variable-{index}", channel,
                                         baseline, active)
                     for index, (channel, baseline, active) in enumerate(values, 1)]

            receipt = analyze_tx_channel_screen(paths, off_channel=11, repository_root=root)

            self.assertEqual(receipt["channel_schedule"], [1, 11, 11, 1, 1, 11])
            off_summary = receipt["channel_summaries"]["11"]
            for actual, expected in zip(
                    off_summary["pairwise_active_to_baseline_rms_ratios"],
                    [0.954, 1.69, 2.48]):
                self.assertAlmostEqual(actual, expected)
            self.assertAlmostEqual(off_summary["minimum_active_to_maximum_baseline_ratio"],
                                   0.954)
            self.assertEqual(
                [record["comparison_result"] for record in receipt["comparison_receipts"]],
                ["PASS", "INCONCLUSIVE", "INCONCLUSIVE", "PASS", "PASS", "PASS"],
            )
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["selectivity_disposition"], "INCONCLUSIVE")

    def test_rejects_unbalanced_channel_counts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            paths = self.make_balanced_receipts(root)[:-1]

            with self.assertRaisesRegex(ValueError, "counts must be balanced"):
                analyze_tx_channel_screen(paths, repository_root=root)

    def test_rejects_unverified_transmitter_stop(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            paths = self.make_balanced_receipts(root)
            comparison = json.loads(paths[1].read_text(encoding="utf-8"))
            comparison["source_controls"][0]["stop_verified"] = False
            paths[1].write_text(json.dumps(comparison), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "stop is unverified"):
                analyze_tx_channel_screen(paths, repository_root=root)

    def test_rejects_stale_contrast_metric(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            paths = self.make_balanced_receipts(root)
            comparison = json.loads(paths[0].read_text(encoding="utf-8"))
            comparison["minimum_active_to_max_baseline_ratio"] = 3.0
            paths[0].write_text(json.dumps(comparison), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "does not match"):
                analyze_tx_channel_screen(paths, repository_root=root)


if __name__ == "__main__":
    unittest.main()

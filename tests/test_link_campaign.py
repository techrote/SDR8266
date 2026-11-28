import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from qualify_link_campaign import _sequences, run_campaign


class LinkCampaignTests(unittest.TestCase):
    def test_campaign_accounts_for_noise_cfo_timing_erasure_and_crc_failure(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipt_path = root / "link-campaign.json"
            report = run_campaign(root / "captures", receipt_path)

            self.assertEqual(report["result"], "PASS")
            self.assertTrue(receipt_path.is_file())
            self.assertEqual(json.loads(receipt_path.read_text(encoding="utf-8")), report)
            self.assertFalse(report["rf_or_hardware_used"])

            accounting = report["accounting"]
            self.assertEqual(accounting["frames_expected"], 6)
            self.assertEqual(accounting["frames_detected"], 5)
            self.assertEqual(accounting["frames_crc_valid"], 4)
            self.assertEqual(accounting["intentional_erasures"], 1)
            self.assertEqual(accounting["intentional_crc_failures"], 1)
            self.assertEqual(accounting["frame_error_rate"], 2 / 6)
            self.assertEqual(accounting["missing_sequence_count"], 1)
            self.assertEqual(accounting["duplicate_sequence_count"], 0)
            self.assertEqual(accounting["out_of_order_sequence_count"], 0)
            self.assertEqual(accounting["payload_bit_errors_on_crc_valid_comparisons"], 0)
            self.assertEqual(accounting["payload_ber_on_crc_valid_comparisons"], 0.0)
            self.assertGreater(accounting["payload_bit_denominator_on_crc_valid_comparisons"], 0)
            self.assertEqual(
                accounting["payload_bits_unavailable_for_ber"],
                sum(frame["payload_bytes_expected"] * 8
                    for frame in report["frames"] if not frame["crc_valid"]),
            )

            self.assertTrue(all(frame["expected_observation_matched"]
                                for frame in report["frames"]))
            for frame in report["frames"]:
                capture = root / "captures" / frame["capture_file"]
                metadata = root / "captures" / frame["metadata_file"]
                replay = root / "captures" / frame["replay_receipt_file"]
                self.assertTrue(capture.is_file())
                self.assertTrue(metadata.is_file())
                self.assertTrue(replay.is_file())
                replay_receipt = json.loads(replay.read_text(encoding="utf-8"))
                self.assertEqual(replay_receipt["case"], frame["case"])
                self.assertEqual(replay_receipt["sequence"], frame["sequence"])
                self.assertFalse(replay_receipt["rf_or_hardware_used"])

    def test_sequence_accounting_handles_wrap_duplicate_and_reordering(self):
        observed = _sequences([
            {"frame_detected": True, "sequence": 0xFFFFFFFE},
            {"frame_detected": True, "sequence": 1},
            {"frame_detected": True, "sequence": 1},
            {"frame_detected": True, "sequence": 0},
            {"frame_detected": False, "sequence": None},
        ])
        self.assertEqual(observed, {
            "observed_sequences": 4,
            "missing_sequence_count": 2,
            "duplicate_sequence_count": 1,
            "out_of_order_sequence_count": 1,
        })

    def test_same_seed_reproduces_capture_samples_and_metadata(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first = run_campaign(root / "first", root / "first.json", seed=8266)
            second = run_campaign(root / "second", root / "second.json", seed=8266)

        self.assertEqual(first["result"], second["result"])
        self.assertEqual(first["accounting"]["frames_expected"],
                         second["accounting"]["frames_expected"])
        self.assertEqual(first["accounting"]["missing_sequence_count"],
                         second["accounting"]["missing_sequence_count"])
        self.assertEqual(
            [(frame["capture_sha256"], frame["metadata_sha256"])
             for frame in first["frames"]],
            [(frame["capture_sha256"], frame["metadata_sha256"])
             for frame in second["frames"]],
        )


if __name__ == "__main__":
    unittest.main()

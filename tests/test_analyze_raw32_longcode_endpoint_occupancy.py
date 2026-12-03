"""Tests for the descriptive RAW32 endpoint-occupancy replay."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import analyze_raw32_longcode_endpoint_occupancy as occupancy  # noqa: E402


ARCHIVE = ROOT / "evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z"


def pack_word(i_value: int, q_value: int) -> bytes:
    return (((q_value & 0x3FF) << 10) | (i_value & 0x3FF)).to_bytes(4, "little")


def inputs_for(folder: Path) -> tuple[Path, Path, Path]:
    return (folder / "preregistration.json", folder / "run.json",
            folder / "analysis.json")


class Raw32LongcodeEndpointOccupancyTests(unittest.TestCase):
    def test_positive_and_negative_lane_endpoints_are_counted_once_per_sample(self) -> None:
        row0 = [pack_word(0, 0) for _ in range(64)]
        for index in range(10):
            row0[index] = pack_word(-256, 0)
        for index in range(10, 15):
            row0[index] = pack_word(0, 255)
        row0[15] = pack_word(-255, 254)
        row0[16] = pack_word(254, -255)

        row1 = [pack_word(0, 0) for _ in range(64)]
        for index in range(7):
            row1[index] = pack_word(255, 0)
        for index in range(7, 16):
            row1[index] = pack_word(0, -256)
        for index in range(16, 19):
            row1[index] = pack_word(-256, 255)

        # This third row is an all-endpoint guard and must not enter either group.
        guard = [pack_word(-256, 255) for _ in range(64)]
        payload = b"".join(row0 + row1 + guard)
        replay = occupancy.decode_endpoint_occupancy(
            payload, code_bits="01", row_count=3, samples_per_row=64)

        bit0 = replay["by_code_bit"]["0"]
        bit1 = replay["by_code_bit"]["1"]
        self.assertEqual(bit0["sample_denominator"], 64)
        self.assertEqual(bit0["i_endpoint_sample_count"], 10)
        self.assertEqual(bit0["q_endpoint_sample_count"], 5)
        self.assertEqual(bit0["either_lane_endpoint_sample_count"], 15)
        self.assertEqual(bit0["either_lane_endpoint_fraction"], 15 / 64)
        self.assertEqual(bit1["sample_denominator"], 64)
        self.assertEqual(bit1["i_endpoint_sample_count"], 10)
        self.assertEqual(bit1["q_endpoint_sample_count"], 12)
        self.assertEqual(bit1["either_lane_endpoint_sample_count"], 19)
        self.assertEqual(bit1["either_lane_endpoint_fraction"], 19 / 64)

        raw = replay["raw_endpoint_counts"]
        self.assertEqual(raw["rows_scored"], 2)
        self.assertEqual(raw["sample_denominator"], 128)
        self.assertEqual(raw["i_endpoint_sample_count"], 20)
        self.assertEqual(raw["q_endpoint_sample_count"], 17)
        self.assertEqual(raw["either_lane_endpoint_sample_count"], 34)
        self.assertEqual(raw["either_lane_endpoint_fraction"], 34 / 128)

    def test_denominators_and_counts_are_bounded_by_scored_samples(self) -> None:
        payload = b"".join(pack_word(-256, 255) for _ in range(32 * 64))
        replay = occupancy.decode_endpoint_occupancy(payload)
        self.assertEqual(replay["sample_denominator"], 31 * 64)
        self.assertEqual(replay["raw_endpoint_counts"]["sample_denominator"], 31 * 64)
        self.assertEqual(replay["raw_endpoint_counts"]["i_endpoint_sample_count"], 31 * 64)
        self.assertEqual(replay["raw_endpoint_counts"]["q_endpoint_sample_count"], 31 * 64)
        self.assertEqual(
            replay["raw_endpoint_counts"]["either_lane_endpoint_sample_count"], 31 * 64)
        self.assertEqual(replay["raw_endpoint_counts"]["either_lane_endpoint_fraction"], 1.0)
        self.assertEqual(replay["by_code_bit"]["0"]["sample_denominator"], 15 * 64)
        self.assertEqual(replay["by_code_bit"]["1"]["sample_denominator"], 16 * 64)
        for counts in replay["by_code_bit"].values():
            self.assertLessEqual(counts["either_lane_endpoint_sample_count"],
                                 counts["sample_denominator"])

    def test_archived_run_is_bound_and_reported_descriptively(self) -> None:
        report = occupancy.analyze_campaign(*inputs_for(ARCHIVE))
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["disposition"], "DESCRIPTIVE-ONLY")
        self.assertEqual(report["schema"],
                         "sdr8266-raw32-longcode-endpoint-occupancy/2")
        self.assertEqual(report["fixed_campaign_result_preserved"], "FAIL")
        self.assertIn("not an Espressif format specification",
                      report["measurement"]["signed_lane_decode"])
        self.assertIn("signed-9-range boundary",
                      report["measurement"]["endpoint_semantics"])
        self.assertIn("cause is unresolved", report["limits"][1])
        context = report["fixed_campaign_context_preserved"]
        self.assertEqual(context["threshold"], 0.8)
        self.assertEqual(context["scientific_score_gate"], "FAIL")
        self.assertEqual(context["source_association"], "FAIL")
        self.assertEqual(report["inputs"]["analysis"]["sha256"],
                         occupancy._sha((ARCHIVE / "analysis.json").read_bytes()))
        captures = report["per_capture"]
        self.assertEqual(len(captures), 24)
        self.assertTrue(all(row["disposition"] == "DESCRIPTIVE-ONLY" for row in captures))
        self.assertEqual(len(report["inputs"]["capture_artifacts"]), 24)
        self.assertEqual(set(report["inputs"]["capture_artifacts"][0]["artifacts"]),
                         {"payload", "metadata", "bank_receipt", "source_state"})

        active = [row for row in captures if row["condition"] == "bounded-active"]
        controls = [row for row in captures if row["condition"] != "bounded-active"]
        self.assertEqual(len(active), 8)
        self.assertEqual(len(controls), 16)
        for row in active:
            groups = row["endpoint_counts_by_code_bit"]
            self.assertEqual(groups["0"]["chip_count"], 15)
            self.assertEqual(groups["0"]["sample_denominator"], 15 * 64)
            self.assertEqual(groups["1"]["chip_count"], 16)
            self.assertEqual(groups["1"]["sample_denominator"], 16 * 64)
            self.assertLessEqual(groups["0"]["either_lane_endpoint_sample_count"],
                                 groups["0"]["sample_denominator"])
            self.assertLessEqual(groups["1"]["either_lane_endpoint_sample_count"],
                                 groups["1"]["sample_denominator"])
        for row in controls:
            counts = row["raw_endpoint_counts"]
            self.assertEqual(counts["sample_denominator"], 31 * 64)
            self.assertIn(counts["either_lane_endpoint_sample_count"], range(31 * 64 + 1))
            self.assertNotIn("endpoint_counts_by_code_bit", row)

        # A has complete code-group endpoint separation; C has endpoints in nearly
        # every sample in both groups. These are byte-domain summaries only.
        a_active = [row for row in active if row["receiver_alias"] == "A"]
        c_active = [row for row in active if row["receiver_alias"] == "C"]
        self.assertEqual(len(a_active), 4)
        self.assertEqual(len(c_active), 4)
        self.assertTrue(all(row["endpoint_counts_by_code_bit"]["0"]
                            ["either_lane_endpoint_sample_count"] == 0 for row in a_active))
        self.assertTrue(all(row["endpoint_counts_by_code_bit"]["1"]
                            ["either_lane_endpoint_sample_count"] == 16 * 64
                            for row in a_active))
        c_zero_by_id = {row["capture_id"]:
                        row["endpoint_counts_by_code_bit"]["0"]
                        ["either_lane_endpoint_sample_count"] for row in c_active}
        self.assertEqual(c_zero_by_id,
                         {"LC06": 960, "LC11": 902, "LC13": 957, "LC20": 939})
        self.assertTrue(all(row["endpoint_counts_by_code_bit"]["1"]
                            ["either_lane_endpoint_fraction"] == 1.0 for row in c_active))

        summary = report["pooled_descriptive_summary_by_receiver"]
        self.assertEqual(summary["A"]["active_by_code_bit"]["0"], {
            "either_lane_endpoint_sample_count": 0,
            "sample_denominator": 3_840,
            "either_lane_endpoint_fraction": 0.0,
        })
        self.assertEqual(summary["A"]["active_by_code_bit"]["1"], {
            "either_lane_endpoint_sample_count": 4_096,
            "sample_denominator": 4_096,
            "either_lane_endpoint_fraction": 1.0,
        })
        self.assertEqual(summary["C"]["active_by_code_bit"]["0"], {
            "either_lane_endpoint_sample_count": 3_758,
            "sample_denominator": 3_840,
            "either_lane_endpoint_fraction": 3_758 / 3_840,
        })
        self.assertEqual(summary["C"]["active_by_code_bit"]["1"], {
            "either_lane_endpoint_sample_count": 4_096,
            "sample_denominator": 4_096,
            "either_lane_endpoint_fraction": 1.0,
        })
        for receiver in "AC":
            self.assertEqual(summary[receiver]["control_capture_count"], 8)
            self.assertEqual(summary[receiver]["control_union_endpoint_sample_count"], 0)
            self.assertEqual(summary[receiver]["control_sample_denominator"], 15_872)

    def test_changed_payload_fails_hash_binding(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "campaign"
            shutil.copytree(ARCHIVE, folder)
            run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
            payload_path = folder / run["banks"][0]["payload_file"]
            payload = bytearray(payload_path.read_bytes())
            payload[0] ^= 0x01
            payload_path.write_bytes(payload)

            with self.assertRaisesRegex(occupancy.EndpointOccupancyError,
                                        "artifact manifest for payload differs"):
                occupancy.analyze_campaign(*inputs_for(folder))


if __name__ == "__main__":
    unittest.main()

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "s3-psram-probe"
sys.path.insert(0, str(SPECIMEN))
import summarize_v439_descriptor_ownership_1752 as summary  # noqa: E402
import plan_v439_descriptor_ownership_1752 as plan  # noqa: E402


class V439DescriptorOwnershipSummaryTests(unittest.TestCase):
    def test_receipts_validate_all_twelve_cells_and_restores(self):
        result = summary.build_summary()
        self.assertEqual(len(result["cells"]), 12)
        self.assertEqual(
            result["physical_disposition"],
            "MIXED: 8 PASS_PREFIX_RESTORED; 4 INCONCLUSIVE_RESTORED",
        )
        self.assertEqual(sum(c["disposition"] == "PASS_PREFIX" for c in result["cells"]), 8)
        self.assertEqual(sum(c["disposition"] == "INCONCLUSIVE" for c in result["cells"]), 4)
        self.assertTrue(all(c["restore_radio_off_verified"] for c in result["cells"]))
        for board in ("S3-A", "S3-B"):
            board_cells = [c for c in result["cells"] if c["board_id"] == board]
            self.assertEqual(len(board_cells), 6)
            self.assertEqual(sum(c["disposition"] == "INCONCLUSIVE" for c in board_cells), 2)

    def test_descriptor_topology_repeats_and_control_words_are_reported_raw(self):
        result = summary.build_summary()
        comparison = result["descriptor_comparison"]
        self.assertTrue(comparison["address_buffer_link_topology_identical"])
        self.assertEqual(comparison["completed_cells"], 8)
        self.assertEqual(comparison["active_timeout_cells"], 4)
        rows = {(r["side"], r["index"]): r for r in comparison["raw_control_word_comparisons"]}
        self.assertEqual(rows[("rx", 1)]["raw_control_xor"], "0x80000000")
        self.assertEqual(rows[("rx", 2)]["raw_control_xor"], "0xC0000000")
        self.assertEqual(rows[("tx", 0)]["raw_control_xor"], "0x80000000")
        self.assertIn("does not freeze GDMA", comparison["interpretation_limit"])
        self.assertEqual(rows[("rx", 1)]["completed_dw0"]["owner"], "CPU")
        self.assertEqual(rows[("rx", 1)]["active_dw0"]["owner"], "DMA")
        self.assertEqual(rows[("rx", 2)]["completed_dw0"]["suc_eof"], True)
        self.assertEqual(rows[("rx", 2)]["active_dw0"]["suc_eof"], False)
        self.assertEqual(rows[("tx", 0)]["active_dw0"]["owner"], "DMA")

    def test_snapshot_validator_rejects_mismatched_double_read(self):
        item = {
            "descriptor_address": "0x3FCECB10",
            "control_word": "0x00004004",
            "buffer_address": "0x3FCECB44",
            "next_address": "0x3FCECB1C",
        }
        changed = {**item, "control_word": "0x80004004"}
        side = {
            "valid": True,
            "item_count": 1,
            "stored_item_count": 1,
            "truncated": False,
            "repeated_read_equal": True,
            "capture_error": 0,
            "read_pass": [[item], [changed]],
        }
        with self.assertRaisesRegex(ValueError, "double-read payloads"):
            summary.descriptor_side({"rx": side}, "rx", 1, "synthetic/mismatch")

    def test_existing_gdma_status_narrows_the_missing_hardware_progress_signal(self):
        result = summary.build_summary()
        comparison = result["gdma_status_comparison"]
        self.assertEqual(comparison["driver_fsm"]["completed_value_counts"], {"1/IDLE": 8})
        self.assertEqual(comparison["driver_fsm"]["head_timeout_value_counts"], {"3/RUN": 4})
        self.assertEqual(comparison["descriptor_engine_park"]["completed_rx_parked"], 8)
        self.assertEqual(comparison["descriptor_engine_park"]["head_timeout_rx_parked"], 0)
        self.assertEqual(comparison["prefetched_desc_register"]["rx_value_counts"], {"0x0": 12})
        self.assertEqual(
            comparison["next_missing_signal"]["registers"],
            {
                "rx": "GDMA_IN_STATE_CH0_REG, channel offset +0x24",
                "tx": "GDMA_OUT_STATE_CH0_REG, channel offset +0x84",
            },
        )

    def test_plan_now_links_the_receipt_validated_capture(self):
        current = plan.build_plan()
        self.assertEqual(current["physical_status"], "CAPTURE_COMPLETE")
        self.assertEqual(
            current["physical_disposition"],
            "MIXED: 8 PASS_PREFIX_RESTORED; 4 INCONCLUSIVE_RESTORED",
        )
        self.assertEqual(current["physical_capture_comparison"]["capture_cells"], 12)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import copy
import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "specimens" / "s3-psram-probe" / "compare_v43_extended_epoch.py"
SPEC = importlib.util.spec_from_file_location("compare_v43_extended_epoch", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def physical_run(order: str) -> dict:
    path = MODULE.PAIR / f"dual-reset-order-{order}" / "copy-benchmark.json"
    return MODULE.read_json(path)


class V43ExtendedEpochOrderComparisonTests(unittest.TestCase):
    def test_validates_both_physical_orders_and_same_stall_signature(self) -> None:
        summary = MODULE.build_summary()
        self.assertEqual(summary["result"], "INCONCLUSIVE")
        self.assertTrue(summary["comparison"]["same_order_independent_timeout_signature"])
        self.assertFalse(summary["comparison"]["causal_mechanism_established"])
        self.assertEqual(
            [arm["timeout"]["operation_index"] for arm in summary["arms"]],
            [2413, 2413],
        )
        self.assertEqual([arm["reset_order"] for arm in summary["arms"]], ["RX-TX", "TX-RX"])

    def test_s3a_replication_matches_both_s3b_orders(self) -> None:
        summary = MODULE.build_replication_summary()
        self.assertEqual(summary["result"], "INCONCLUSIVE")
        self.assertTrue(summary["comparison"]["timeout_signature_identical_across_all_arms"])
        self.assertEqual([arm["board_id"] for arm in summary["arms"]], ["S3-B", "S3-B", "S3-A"])
        self.assertTrue(all(arm["baseline_restore"] == "PASS_RADIO_OFF" for arm in summary["arms"]))

    def test_rejects_a_run_promoted_to_pass(self) -> None:
        run = copy.deepcopy(physical_run("RX-TX"))
        run["result"] = "PASS"
        with self.assertRaisesRegex(ValueError, "identity, disposition"):
            MODULE.validate_run(run, order="RX-TX")

    def test_rejects_mismatched_reset_sequence_step(self) -> None:
        run = copy.deepcopy(physical_run("TX-RX"))
        run["boundary_reset_records"][0]["selected_reset_channel"] = "RX"
        with self.assertRaisesRegex(ValueError, "reset step 1"):
            MODULE.validate_run(run, order="TX-RX")

    def test_rejects_timeout_at_a_different_mapped_operation(self) -> None:
        run = copy.deepcopy(physical_run("RX-TX"))
        run["expected_boundary_timeout_record"]["operation_index"] = 2412
        with self.assertRaisesRegex(ValueError, "timeout record"):
            MODULE.validate_run(run, order="RX-TX")


if __name__ == "__main__":
    unittest.main()

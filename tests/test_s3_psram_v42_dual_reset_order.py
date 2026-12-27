from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "specimens" / "s3-psram-probe" / "compare_v42_dual_reset_order.py"
SPEC = importlib.util.spec_from_file_location("compare_v42_dual_reset_order", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def run_fixture(order: str) -> dict:
    channels = order.split("-")
    resets = []
    for step, channel in enumerate(channels, start=1):
        mask = 1 if channel == "RX" else 2
        resets.append({
            "type": "boundary_reset", "result": "PASS",
            "current_start_attempt": 1755, "operation_index": 655,
            "reset_sequence_order": order, "reset_sequence_step": step,
            "selected_reset_channel": channel, "selected_mask": mask,
            "reset_selected_mask": mask, "reset_api_attempted": True,
            "reset_api_calls": 1, "reset_error": 0, "radio_initialized": False,
        })
    return {
        "result": "PASS", "experiment_outcome": "BOUNDARY_DUAL_RESET_EPOCH_COMPLETED",
        "copy_integrity_result": "PASS", "board_id": "S3-B", "port": "COM27",
        "dual_reset_order": order, "reset_mode": "BOUNDARY_DUAL_ORDER",
        "safeinfo_before": MODULE.SAFEINFO, "safeinfo_after": MODULE.SAFEINFO,
        "causal_attribution": "NOT_ESTABLISHED: synthetic unit fixture",
        "summary": {
            "reset_api_calls": 2, "reset_events": 2,
            "reset_sequence_order": order, "reset_channels": channels,
            "boundary_reset_attempt": 1755, "internal_canary": "PASS",
        },
        "boundary_reset_records": resets,
        "boundary_reset_hw_snapshots": [
            {
                "type": "boundary_reset_hw_snapshot", "stage": stage,
                "valid": True, "snapshot_error": 0,
                "rx_link_parked": 1, "tx_link_parked": 1,
                "radio_initialized": False,
            }
            for stage in ("before_step1", "after_step1", "before_step2", "after_step2")
        ],
        "boundary_internal_canaries": [{
            "result": "PASS", "bytes": 1052,
            "source_memory": "internal_dma", "destination_memory": "internal_dma",
            "expected_crc32": MODULE.CANARY_CRC32,
            "actual_crc32": MODULE.CANARY_CRC32, "data_errors": 0,
            "radio_initialized": False,
        }],
        "trials": [
            {
                "result": "PASS", "operations": 1099, "bytes": 1156004,
                "elapsed_us": 190000, "bytes_per_second": 6084210,
                "expected_crc32": MODULE.COPY_CRC32,
                "actual_crc32": MODULE.COPY_CRC32,
                "data_errors": 0, "guards_ok": True,
                "radio_initialized": False,
            },
            {
                "result": "PASS", "operations": 1755, "bytes": 1846116,
                "elapsed_us": 737000, "bytes_per_second": 2504900,
                "expected_crc32": MODULE.COPY_CRC32,
                "actual_crc32": MODULE.COPY_CRC32,
                "data_errors": 0, "guards_ok": True,
                "radio_initialized": False,
            },
        ],
    }


class V42DualResetOrderComparisonTests(unittest.TestCase):
    def test_accepts_both_order_arms(self) -> None:
        for order in ("RX-TX", "TX-RX"):
            with self.subTest(order=order):
                result = MODULE.validate_run(run_fixture(order), board="S3-B", port="COM27", order=order)
                self.assertEqual(result["result"], "PASS")
                self.assertEqual(result["trials"][1]["operations"], 1755)
                self.assertEqual(result["trials"][1]["mapped_operations_after_canary"], 1100)

    def test_rejects_reset_mask_that_does_not_match_order(self) -> None:
        fixture = run_fixture("TX-RX")
        fixture["boundary_reset_records"][0]["selected_mask"] = 1
        with self.assertRaisesRegex(ValueError, "reset step 1"):
            MODULE.validate_run(fixture, board="S3-B", port="COM27", order="TX-RX")

    def test_rejects_unparked_or_radio_initialized_snapshot(self) -> None:
        fixture = run_fixture("RX-TX")
        fixture["boundary_reset_hw_snapshots"][2]["rx_link_parked"] = 0
        with self.assertRaisesRegex(ValueError, "snapshot before_step2"):
            MODULE.validate_run(fixture, board="S3-B", port="COM27", order="RX-TX")

    def test_rejects_mapped_copy_integrity_failure(self) -> None:
        fixture = run_fixture("RX-TX")
        fixture["trials"][1]["actual_crc32"] = "00000000"
        with self.assertRaisesRegex(ValueError, "trial 1"):
            MODULE.validate_run(fixture, board="S3-B", port="COM27", order="RX-TX")


if __name__ == "__main__":
    unittest.main()

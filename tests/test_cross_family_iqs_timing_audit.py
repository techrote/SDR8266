from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "cross_family_iqs_timing_audit", ROOT / "tools" / "audit_cross_family_iqs_timing.py"
)
audit = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
sys.modules[SPEC.name] = audit
SPEC.loader.exec_module(audit)


def frame(sequence: int, sample_index: int, host_complete_ns: int) -> audit.Any:
    analysis = audit._load_analysis_module(ROOT)
    return analysis.FrameMetric(
        sequence=sequence,
        sample_index=sample_index,
        count=512,
        host_complete_ns=host_complete_ns,
        duration_ns=4_096_000,
        mean_i_code=0.0,
        mean_q_code=0.0,
        mean_power_code2=100.0,
    )


class IqsTimingAuditTests(unittest.TestCase):
    def test_bursty_receipts_are_reported_as_overlapping_intervals(self) -> None:
        frames = [frame(0, 0, 10_000_000), frame(1, 512, 10_700_000), frame(2, 1024, 11_400_000)]
        result = audit.audit_host_timestamps(frames)
        self.assertEqual(result["shorter_than_next_frame_sample_span"], 2)
        self.assertAlmostEqual(result["implied_adjacent_interval_overlap_ms"], 6.792)
        self.assertFalse(result["constant_lag_can_remove_relative_overlaps"])

    def test_contiguous_host_spacing_has_no_implied_overlap(self) -> None:
        frames = [frame(0, 0, 10_000_000), frame(1, 512, 14_096_000), frame(2, 1024, 18_192_000)]
        result = audit.audit_host_timestamps(frames)
        self.assertEqual(result["shorter_than_next_frame_sample_span"], 0)
        self.assertAlmostEqual(result["implied_adjacent_interval_overlap_ms"], 0.0)

    def test_archived_v3_audit_reproduces_inconclusive_and_keeps_anchors_distinct(self) -> None:
        evidence = ROOT / "evidence" / "physical" / "auxiliary"
        cross = evidence / "cross-family-iqs-com16-com24-20261130"
        run = cross / "runs" / "authorized-pilot-v3-20261130T061238Z" / "run-receipt.json"
        prereg = cross / "preregistration-v3-analysis-lock.json"
        preliminary = run.parent / "paired-analysis-v3-initial-unreviewed.json"
        replica = evidence / "s3-rabbit-hole-20261130" / "com27-iqs-timestamp-replication" / "com27-timing-receipt.json"
        result = audit.build_audit(
            run_receipt_path=run,
            preregistration_path=prereg,
            preliminary_analysis_path=preliminary,
            replication_receipt_path=replica,
        )
        self.assertEqual(result["overall_disposition"], "INCONCLUSIVE")
        canonical = json.loads((run.parent / "paired-analysis-v3.json").read_text(encoding="utf-8"))
        self.assertEqual(canonical["disposition"], "INCONCLUSIVE")
        self.assertEqual(
            result["registered_host_receipt_model"]["physical_timing_audit"]["shorter_than_next_frame_sample_span"],
            818,
        )
        receipt_anchor = result["sample_index_sensitivity"]
        config_anchor = result["sample_index_config_anchor_sensitivity"]
        self.assertAlmostEqual(receipt_anchor["selected_lag_ms"], 32.768)
        self.assertAlmostEqual(receipt_anchor["mean_delta_db"], 20.1754385710, places=8)
        self.assertAlmostEqual(config_anchor["selected_lag_ms"], 16.384)
        self.assertAlmostEqual(config_anchor["mean_delta_db"], 20.2279176371, places=8)
        self.assertEqual(result["independent_host_timing_replication"]["host_timing"]["intervals_shorter_than_current_frame_duration"], 815)


if __name__ == "__main__":
    unittest.main()

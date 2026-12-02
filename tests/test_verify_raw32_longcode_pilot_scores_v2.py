"""Focused tests for the independent v2 RAW32 score replay."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import verify_raw32_longcode_pilot_scores_v2 as verifier  # noqa: E402


ARCHIVE = ROOT / "evidence/physical/raw32-longcode-pilot-20261202/run-20261202T0957Z"


def paths_for(folder: Path) -> tuple[Path, Path, Path]:
    return folder / "preregistration.json", folder / "run.json", folder / "analysis.json"


class Raw32LongcodePilotScoresV2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.plan_path, cls.run_path, cls.analysis_path = paths_for(ARCHIVE)
        cls.report = verifier.verify_campaign(cls.plan_path, cls.run_path, cls.analysis_path)

    def _copy_campaign(self, parent: Path) -> Path:
        target = parent / "campaign-copy"
        shutil.copytree(ARCHIVE, target)
        return target

    def test_archived_fixture_replays_all_24_captures_and_receiver_classification(self) -> None:
        report = self.report
        self.assertEqual(report["verifier_result"], "PASS")
        self.assertEqual(report["captures_replayed"], 24)
        self.assertEqual(len(report["capture_scores"]), 24)
        self.assertTrue(all(len(capture["q_signed10_by_row"]) == 32
                            for capture in report["capture_scores"]))

        scores = report["receiver_score_replay"]
        self.assertEqual(scores["A"]["result"], "PASS")
        self.assertEqual(scores["C"]["result"], "FAIL")
        for receiver in ("A", "C"):
            cells = scores[receiver]["condition_cells"]
            self.assertTrue(cells["source-off"]["all_below_threshold"])
            self.assertTrue(cells["arm-only"]["all_below_threshold"])
        a_active = scores["A"]["condition_cells"]["bounded-active"]
        c_active = scores["C"]["condition_cells"]["bounded-active"]
        self.assertEqual(a_active["count"], 4)
        self.assertTrue(a_active["all_above_or_equal_threshold"])
        self.assertEqual(c_active["count"], 4)
        self.assertFalse(c_active["all_above_or_equal_threshold"])
        self.assertEqual(sum(score >= verifier.THRESHOLD
                             for score in c_active["scores_absolute_correlation"]), 0)

    def test_replay_pass_preserves_scientific_campaign_fail(self) -> None:
        report = self.report
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["verifier_result"], "PASS")
        self.assertEqual(report["campaign_result"], "FAIL")
        self.assertEqual(report["scientific_score_gate"], "FAIL")
        self.assertIn("does not override", report["campaign_gate_relationship"])
        self.assertTrue(any("source-event acknowledgments" in item
                            for item in report["not_independently_verified"]))
        self.assertIn("restoration, image readback, and final board radio-off receipts",
                      report["not_independently_verified"])

    def test_tampered_payload_fails_file_integrity(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            folder = self._copy_campaign(Path(temp))
            _, run_path, _ = paths_for(folder)
            run = json.loads(run_path.read_text(encoding="utf-8"))
            payload_path = folder / run["banks"][0]["payload_file"]
            payload = bytearray(payload_path.read_bytes())
            payload[0] ^= 0x01
            payload_path.write_bytes(payload)

            with self.assertRaisesRegex(verifier.VerificationError, "artifact manifest"):
                verifier.verify_campaign(*paths_for(folder))

    def test_tampered_analysis_score_fails_replay_agreement(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            folder = self._copy_campaign(Path(temp))
            analysis_path = folder / "analysis.json"
            analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
            analysis["per_capture"][0]["signed_correlation"] += 0.01
            analysis_path.write_text(json.dumps(analysis), encoding="utf-8")

            with self.assertRaisesRegex(verifier.VerificationError,
                                        "signed correlation differs"):
                verifier.verify_campaign(*paths_for(folder))


if __name__ == "__main__":
    unittest.main()

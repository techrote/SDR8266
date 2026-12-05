from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rxrawreg023_freeze import (  # noqa: E402
    CI_SCHEMA,
    EXPERIMENT_ID,
    PINNED_SOURCE_PATHS,
    REQUIRED_WORKFLOWS,
    REQUIRED_RUNS,
    _validate_plan,
    validate_ci_qualification,
    verify_one_shot_execution,
)


def _ci(head: str = "a" * 40) -> dict[str, object]:
    return {
        "schema": CI_SCHEMA,
        "result": "PASS",
        "pull_request": 32,
        "head_sha": head,
        "head_branch": "research/iqest-command-accept-timing-001",
        "runs": [
            {**item, "run_id": index + 100, "conclusion": "success",
             "head_sha": head, "head_branch": "research/iqest-command-accept-timing-001",
             "completed_at_utc": f"2026-12-05T08:0{index}:30Z"}
            for index, item in enumerate(REQUIRED_RUNS)
        ],
    }


class RxRawreg023FreezeTests(unittest.TestCase):
    def test_plan_is_one_capture_source_off_and_fixed_profile(self) -> None:
        plan_path = ROOT / "research/iqest-command-accept-timing-001/rawreg-023-one-shot-plan.json"
        plan = _validate_plan(ROOT, plan_path.read_bytes())
        self.assertEqual(plan["experiment_id"], EXPERIMENT_ID)
        self.assertFalse(plan["receiver_profile"]["custom_tx"])
        self.assertEqual(plan["receiver_profile"]["capture_count"], 1)
        self.assertEqual(plan["receiver_profile"]["retry_count"], 0)

    def test_pinned_inventory_contains_workflow_and_build_qualifier_sources(self) -> None:
        self.assertIn(".github/workflows/qualification.yml", PINNED_SOURCE_PATHS)
        self.assertIn(".github/workflows/receiver-inference.yml", PINNED_SOURCE_PATHS)
        self.assertIn("tools/qualify_iqest_raw_register_023_build.py", PINNED_SOURCE_PATHS)
        self.assertIn(".gitattributes", PINNED_SOURCE_PATHS)
        self.assertIn("tests/test_restore_iqest_raw_candidate_v2.py", PINNED_SOURCE_PATHS)
        for path in (
            "tools/qualify_rxrawreg023_ci.py",
            "tests/test_rxrawreg023_ci.py",
            "tools/finalize_rxrawreg023_one_shot.py",
            "python/sdr8266/rxrawreg023_finalizer.py",
            "tests/test_rxrawreg023_finalizer.py",
            "tools/e4_board_c_v2_identity.py",
            "python/sdr8266/e4_board_c_v2_identity.py",
            "tests/test_e4_board_c_v2_identity.py",
            "tools/prepare_iqest_raw_candidate_rom_identity.py",
            "tests/test_iqest_raw_candidate_rom_recovery.py",
            "tools/preflight_iqest_source_association.py",
            "tests/test_iqest_source_association_tools.py",
            "tests/test_rxwire.py",
        ):
            with self.subTest(path=path):
                self.assertIn(path, PINNED_SOURCE_PATHS)

    def test_ci_requires_exact_head_and_every_pinned_workflow(self) -> None:
        receipt = _ci()
        receipt["runs"][0]["completed_at_utc"] = "2026-12-05T08:00:30.900Z"
        checked = validate_ci_qualification(
            {"required_runs": list(REQUIRED_RUNS)}, receipt, "a" * 40
        )
        self.assertEqual(checked["result"], "PASS")
        self.assertEqual(len(checked["runs"]), 3)
        self.assertEqual(checked["runs"][0]["completed_at_utc"],
                         "2026-12-05T08:00:30.900000Z")

    def test_ci_rejects_wrong_head(self) -> None:
        receipt = _ci()
        receipt["head_sha"] = "b" * 40
        with self.assertRaisesRegex(ValueError, "exact PR #32 HEAD"):
            validate_ci_qualification(
                {"required_runs": list(REQUIRED_RUNS)}, receipt, "a" * 40
            )

    def test_ci_rejects_missing_run(self) -> None:
        receipt = _ci()
        receipt["runs"] = receipt["runs"][:-1]
        with self.assertRaisesRegex(ValueError, "exact required run matrix"):
            validate_ci_qualification(
                {"required_runs": list(REQUIRED_RUNS)}, receipt, "a" * 40
            )

    def test_ci_rejects_non_success_run_or_wrong_run_head(self) -> None:
        for mutate in (
            lambda item: item.update(conclusion="failure"),
            lambda item: item.update(head_sha="b" * 40),
            lambda item: item.update(head_branch="other-branch"),
            lambda item: item.update(run_id=0),
            lambda item: item.update(run_id=True),
        ):
            receipt = _ci()
            mutate(receipt["runs"][0])
            with self.subTest(receipt=receipt):
                with self.assertRaisesRegex(ValueError, "required hosted workflow run"):
                    validate_ci_qualification(
                        {"required_runs": list(REQUIRED_RUNS)}, receipt, "a" * 40
                    )

    def test_ci_rejects_duplicate_or_extra_runs(self) -> None:
        receipt = _ci()
        receipt["runs"].append(dict(receipt["runs"][0]))
        with self.assertRaisesRegex(ValueError, "exact required run matrix"):
            validate_ci_qualification(
                {"required_runs": list(REQUIRED_RUNS)}, receipt, "a" * 40
            )

    def test_ci_requires_pr_and_push_events(self) -> None:
        receipt = _ci()
        receipt["runs"][0]["pull_request"] = 32
        with self.assertRaisesRegex(ValueError, "required hosted workflow run"):
            validate_ci_qualification(
                {"required_runs": list(REQUIRED_RUNS)}, receipt, "a" * 40
            )

    def test_execution_gate_rejects_absent_ci_receipt_before_repo_access(self) -> None:
        with self.assertRaisesRegex(ValueError, "requires an exact-head hosted CI"):
            verify_one_shot_execution(ci_qualification_path=None)

    def test_plan_gate_rejects_retry_or_transmit_edit(self) -> None:
        plan_path = ROOT / "research/iqest-command-accept-timing-001/rawreg-023-one-shot-plan.json"
        plan = json.loads(plan_path.read_bytes())
        plan["receiver_profile"]["retry_count"] = 1
        with self.assertRaisesRegex(ValueError, "receiver profile"):
            _validate_plan(ROOT, json.dumps(plan).encode("utf-8"))
        plan["receiver_profile"]["retry_count"] = 0
        plan["receiver_profile"]["custom_tx"] = True
        with self.assertRaisesRegex(ValueError, "receiver profile"):
            _validate_plan(ROOT, json.dumps(plan).encode("utf-8"))

    def test_plan_gate_requires_post_rom_source_off_recheck_and_capture_guards(self) -> None:
        plan_path = ROOT / "research/iqest-command-accept-timing-001/rawreg-023-one-shot-plan.json"
        plan = json.loads(plan_path.read_bytes())
        plan["execution_prerequisites"][-1] = (
            "Use the fixed output prefix and retain one-shot behavior."
        )
        with self.assertRaisesRegex(ValueError, "omits a required source-off"):
            _validate_plan(ROOT, json.dumps(plan).encode("utf-8"))


if __name__ == "__main__":
    unittest.main()

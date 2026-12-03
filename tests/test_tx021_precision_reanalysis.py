from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from preregister_tx021_source_attribution import _read_json  # noqa: E402
import reanalyze_tx021_source_attribution_precision as reanalysis  # noqa: E402
from reanalyze_tx021_source_attribution_precision import (
    PLAN_SHA256,
    validate_postrun_precision_plan,
)


PLAN = ROOT / (
    "evidence/physical/tx021-source-state-20261201/"
    "run-20261201T112958Z-AE1BF552D4F254B4/preregistration.json"
)


class TX021PrecisionReanalysisTests(unittest.TestCase):
    def test_exact_postrun_rebuild_allows_pinned_host_corrections_and_planner_extension(self) -> None:
        plan = _read_json(PLAN)
        validate_postrun_precision_plan(PLAN, plan)
        self.assertEqual(PLAN_SHA256, "C15479C9AA25B4BDC5A74A118D3FBE25C4953C7105B249108AC06D6459C2D604")

    def test_unreviewed_tx021_planner_extension_is_rejected(self) -> None:
        plan = _read_json(PLAN)
        with patch.object(reanalysis, "CURRENT_TX021_PREREG_SOURCE_SHA256", "0" * 64):
            with self.assertRaisesRegex(ValueError, "reviewed geometry-mode extension"):
                validate_postrun_precision_plan(PLAN, plan)

    def test_unreviewed_serialbench_correction_is_rejected(self) -> None:
        plan = _read_json(PLAN)
        with patch.object(reanalysis, "CURRENT_SERIALBENCH_SOURCE_SHA256", "0" * 64):
            with self.assertRaisesRegex(ValueError, "reset-safe opener correction"):
                validate_postrun_precision_plan(PLAN, plan)

    def test_modified_plan_content_is_rejected(self) -> None:
        plan = copy.deepcopy(_read_json(PLAN))
        plan["design"]["decision_rule"] += " post-hoc edit"
        with self.assertRaisesRegex(ValueError, "exact frozen TX021 plan"):
            validate_postrun_precision_plan(PLAN, plan)


if __name__ == "__main__":
    unittest.main()

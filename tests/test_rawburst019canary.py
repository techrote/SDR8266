"""Expose the isolated RAW32 canary tests to repository-root unittest discovery."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN_TEST = (ROOT / "specimens" / "rawburst019canary" / "tests" /
                 "test_rawburst019canary.py")
SPECIMEN_TOOLS = SPECIMEN_TEST.parents[1] / "tools"
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(SPECIMEN_TOOLS))

_SPEC = importlib.util.spec_from_file_location(
    "rawburst019canary_specimen_tests", SPECIMEN_TEST)
if _SPEC is None or _SPEC.loader is None:
    raise ImportError(f"could not load isolated canary tests from {SPECIMEN_TEST}")
_MODULE = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MODULE
_SPEC.loader.exec_module(_MODULE)

# unittest discovery only walks the root tests directory. Re-exporting these
# dedicated specimen TestCase classes runs the same checks in local and hosted CI.
CanaryPatternTests = _MODULE.CanaryPatternTests
FirmwareWiringTests = _MODULE.FirmwareWiringTests


import build_rawburst019canary_receipt as build_receipt  # noqa: E402


class CanaryBuildInputTests(unittest.TestCase):
    def test_build_receipt_binds_the_pinned_serializer_and_target_profile(self) -> None:
        inputs = build_receipt.validate_source_config()
        self.assertEqual(
            inputs["historical_rawburst019_source_sha256"],
            build_receipt.ORIGINAL_SOURCE_SHA256,
        )
        self.assertEqual(inputs["serializer_body_sha256"],
                         inputs["historical_serializer_body_sha256"])
        self.assertEqual(inputs["settings"]["transmit_path"], "NOT-PRESENT")
        self.assertEqual(inputs["settings"]["capture_path_used_by_canary"], False)

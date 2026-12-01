from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import analyze_tx022_matched_receivers as campaign_analyzer  # noqa: E402
from sdr8266 import tx021analysis  # noqa: E402
import verify_tx022_matched_receivers_postrun as postrun  # noqa: E402


class Tx022PostrunVerifierBridgeTests(unittest.TestCase):
    def test_bridges_both_helpers_from_the_pinned_tx021_core(self) -> None:
        module = campaign_analyzer.tx021_analyzer
        with (patch.object(module, "_validate_campaign_binding", None, create=True),
              patch.object(module, "_failed_capture_attempt", None, create=True)):
            postrun._install_tx021_core_helpers()
            self.assertIs(module._validate_campaign_binding,
                          tx021analysis._validate_campaign_binding)
            self.assertIs(module._failed_capture_attempt,
                          tx021analysis._failed_capture_attempt)


if __name__ == "__main__":
    unittest.main()

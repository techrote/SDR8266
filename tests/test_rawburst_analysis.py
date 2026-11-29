from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.formats import write_cf32


class RawBurstAnalysisTests(unittest.TestCase):
    def test_spectrum_analysis_preserves_unknown_gap_and_drop_counts(self) -> None:
        # Import the CLI module under a stable path without invoking its parser.
        import importlib.util
        spec = importlib.util.spec_from_file_location("sdr8266_cli", ROOT / "tools" / "sdr8266.py")
        assert spec and spec.loader
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)

        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "snapshot.cf32"
            output = Path(temp) / "analysis.json"
            iq = np.exp(2j * np.pi * np.arange(256, dtype=np.float32) / 16).astype(np.complex64)
            write_cf32(source, iq, 40_000_000, {
                "gap_count": None,
                "dropped_samples": None,
                "continuity_status": "unknown",
            })
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                result = cli.command_analyze(Namespace(path=str(source), fft_size=256,
                                                       output=str(output)))
            report = json.loads(stdout.getvalue())
            self.assertEqual(result, 0)
            self.assertIsNone(report["gap_count"])
            self.assertIsNone(report["dropped_samples"])
            self.assertIsNone(json.loads(output.read_text())["gap_count"])


if __name__ == "__main__":
    unittest.main()

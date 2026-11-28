import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from qualify_dsp import run


class OfflineQualificationTests(unittest.TestCase):
    def test_all_modulation_fixtures_meet_reconstruction_gates(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            report = run(root / "fixtures", root / "receipt.json", 24000, 1.0, 1000.0)
            self.assertEqual(report["result"], "PASS")
            self.assertEqual(len(report["modes"]), 5)
            self.assertTrue(all(gate["correlation_ge_0_98"] and gate["snr_ge_20_dB"]
                                for gate in report["quality_gates"].values()))
            for mode in ("am", "nfm", "usb", "lsb", "cw"):
                self.assertTrue((root / "fixtures" / f"{mode}.cf32").is_file())
            self.assertTrue((root / "fixtures" / "nfm-reconstructed.wav").is_file())


if __name__ == "__main__":
    unittest.main()

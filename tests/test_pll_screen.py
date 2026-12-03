"""Offline positive/negative qualification of the complete relative PLL screen."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.formats import write_cf32
from sdr8266.txanalysis import analyze_pll_offset_screen


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class PllScreenTests(unittest.TestCase):
    def fixture(self, root, fault=None):
        files = {}
        offsets = {"center": (0, 0), "rx_minus4": (-4, 0),
                   "rx_plus4": (4, 0), "tx_minus4": (0, -4),
                   "tx_plus4": (0, 4)}
        rate = 25000.0
        t = np.arange(4096) / rate
        for label, (rx, tx) in offsets.items():
            active, baseline, controls = [], [], []
            expected = (tx - rx) * 976.5625
            for j in range(3):
                for role, refs in (("active", active), ("baseline", baseline)):
                    name = f"{label}-{role}-{j}"
                    path = root / (name + ".cf32")
                    shift = expected
                    if label == "rx_minus4":
                        if fault == "direction":
                            shift = -expected
                        elif fault == "stationary":
                            shift = 0
                        elif fault == "spread" and j == 2:
                            shift = expected * 1.20
                        elif fault == "spread" and j == 0:
                            shift = expected * 0.80
                    amp = 0.5 if role == "active" else 0.02
                    if fault == "contrast" and label == "rx_minus4":
                        amp = 0.5 if role == "active" else 0.4
                    wire = root / (name + ".s26wire")
                    wire.write_bytes(b"synthetic witness " + name.encode("ascii"))
                    signal = amp * np.exp(2j * np.pi * (8500 + shift) * t)
                    iq, side = write_cf32(path, signal, rate, {
                        "requested_pll_offset_units": rx, "reported_pll_offset_units": rx,
                        "wire_sha256": sha(wire),
                    })
                    receipt = {
                        "result": "PASS", "requested_pll_offset_units": rx,
                        "reported_pll_offset_units": rx, "requested_samples": 4096,
                        "received_samples": 4096, "channel": 1, "window_k": 10,
                        "sample_decimation": 1, "complex_file": iq.name,
                        "complex_sha256": sha(iq), "metadata_file": side.name,
                        "metadata_sha256": sha(side), "raw_wire_file": wire.name,
                        "raw_wire_sha256": sha(wire),
                        "frame_stats": {"expected": 128, "valid": 128,
                                        "iq_expected": 64, "iq_valid": 64,
                                        "e4_expected": 64, "e4_valid": 64,
                                        "crc_errors": 0, "sequence_gaps": 0,
                                        "dropped_samples_estimate": 0,
                                        "dropped_e4_samples_estimate": 0},
                    }
                    rec = root / (name + ".capture.json")
                    rec.write_text(json.dumps(receipt), encoding="utf-8")
                    refs.append(rec.name)
                controls.append({"configuration": {"receiver_pll_offset_units": rx,
                                                     "source_pll_offset_units": tx},
                                 "stop_verified": True,
                                 "pll_offset_center_restore_issued": True})
            comparison = root / (label + ".json")
            comparison.write_text(json.dumps({
                "result": "PASS", "receiver_capture_integrity": "PASS",
                "source_stops_verified": True, "source_controls": controls,
                "active_captures": active, "baseline_captures": baseline,
            }), encoding="utf-8")
            files[label] = comparison.name
        return files

    def test_accepts_signed_shifts_even_across_nyquist(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            receipt = analyze_pll_offset_screen(self.fixture(root), root)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["schema"], "sdr8266-pll-offset-screen-v2")

    def test_wrong_or_unstable_shift_and_weak_contrast_are_not_passes(self):
        for fault in ("direction", "stationary", "spread", "contrast"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                receipt = analyze_pll_offset_screen(self.fixture(root, fault), root)
                self.assertEqual(receipt["result"], "INCONCLUSIVE")
                self.assertTrue(receipt["analysis_completed"])

    def test_detects_modified_cf32_and_metadata(self):
        for suffix in (".cf32", ".cf32.json", ".s26wire"):
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                files = self.fixture(root)
                target = root / ("center-active-0" + suffix)
                target.write_bytes(target.read_bytes() + b" ")
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    analyze_pll_offset_screen(files, root)

    def test_requires_original_hash_or_pinned_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            files = self.fixture(root)
            capture = root / "center-active-0.capture.json"
            data = json.loads(capture.read_text())
            del data["complex_sha256"]
            del data["metadata_sha256"]
            capture.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "required SHA-256 missing"):
                analyze_pll_offset_screen(files, root)
            archive = {}
            for path in root.iterdir():
                raw = path.read_bytes()
                archive[path.name] = hashlib.sha1(
                    f"blob {len(raw)}\0".encode("ascii") + raw).hexdigest()
            self.assertEqual(analyze_pll_offset_screen(files, root, archive)["result"], "PASS")
            capture.write_bytes(capture.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "historical Git blob identity mismatch"):
                analyze_pll_offset_screen(files, root, archive)

    def test_pinned_archive_accepts_windows_checkout_line_endings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            files = self.fixture(root)
            for capture in root.glob("*.capture.json"):
                receipt = json.loads(capture.read_text(encoding="utf-8"))
                receipt.pop("metadata_sha256", None)
                capture.write_text(json.dumps(receipt), encoding="utf-8")
            archive = {}
            for path in root.iterdir():
                raw = path.read_bytes()
                canonical = raw.replace(b"\r\n", b"\n") if path.suffix == ".json" else raw
                archive[path.name] = hashlib.sha1(
                    f"blob {len(canonical)}\0".encode("ascii") + canonical).hexdigest()
                if path.suffix == ".json":
                    path.write_bytes(canonical.replace(b"\n", b"\r\n"))
            self.assertEqual(analyze_pll_offset_screen(files, root, archive)["result"], "PASS")

    def test_rejects_duplicate_capture(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            files = self.fixture(root)
            comparison = root / files["center"]
            value = json.loads(comparison.read_text())
            value["active_captures"][1] = value["active_captures"][0]
            comparison.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "three distinct"):
                analyze_pll_offset_screen(files, root)


if __name__ == "__main__":
    unittest.main()

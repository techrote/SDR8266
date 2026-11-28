import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))
from bytebang.artifacts import save_capture, load_capture, write_json


class ArtifactTests(unittest.TestCase):
    def waveform(self):
        return SimpleNamespace(packed=np.array([0xA5, 0x80], dtype=np.uint8), bit_count=9,
                               sample_rate=1_000_000, metadata={"profile": "test"})

    def test_roundtrip_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "capture"
            save_capture(path, self.waveform())
            got = load_capture(path)
            np.testing.assert_array_equal(got.packed, [0xA5, 0x80])
            self.assertEqual(got.bit_count, 9)
            self.assertEqual(got.manifest["physical_observation"], "NOT_RUN")
            with self.assertRaises(FileExistsError):
                save_capture(path, self.waveform())

    def test_corruption_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "capture"
            save_capture(path, self.waveform())
            (path / "waveform.bits").write_bytes(b"\x00\x80")
            with self.assertRaisesRegex(ValueError, "integrity"):
                load_capture(path)

    def test_size_and_nonfinite_and_padding_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            for idx, change in enumerate(({"bit_count": 17}, {"sample_rate": float("nan")},
                                          {"packed": np.array([0xA5, 0x81], dtype=np.uint8)})):
                waveform = self.waveform()
                for key, value in change.items():
                    setattr(waveform, key, value)
                with self.assertRaises(ValueError):
                    save_capture(Path(tmp) / str(idx), waveform)

    def test_tampered_metadata_count_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "capture"
            save_capture(path, self.waveform())
            manifest = json.loads((path / "manifest.json").read_text())
            manifest["bit_count"] = -1
            (path / "manifest.json").write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):
                load_capture(path)

    def test_json_writes_are_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            write_json(path, {"valid": True})
            with self.assertRaises(FileExistsError):
                write_json(path, {"valid": False})


if __name__ == "__main__":
    unittest.main()

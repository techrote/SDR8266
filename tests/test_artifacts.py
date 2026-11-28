import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.artifacts import append_suffix, validate_distinct_paths


class ArtifactPathTests(unittest.TestCase):
    def test_suffixes_are_appended_after_dotted_versioned_prefixes(self):
        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp) / "capture.rx-0.1.3"
            capture = append_suffix(prefix, ".capture.json")
            complex_data = append_suffix(prefix, ".cf32")
            self.assertEqual(capture.name, "capture.rx-0.1.3.capture.json")
            self.assertEqual(complex_data.name, "capture.rx-0.1.3.cf32")
            self.assertNotEqual(capture, complex_data)

    def test_suffix_must_be_explicit(self):
        with self.assertRaisesRegex(ValueError, "start with a dot"):
            append_suffix("capture", "capture.json")

    def test_distinct_path_validation_resolves_relative_aliases(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp) / "capture.cf32"
            alias = Path(temp) / "nested" / ".." / "capture.cf32"
            validate_distinct_paths(base, Path(temp) / "capture.cf32.json")
            with self.assertRaisesRegex(ValueError, "distinct destinations"):
                validate_distinct_paths(base, alias)


if __name__ == "__main__":
    unittest.main()

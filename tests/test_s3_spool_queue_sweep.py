from __future__ import annotations

import gzip
import hashlib
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

MODULE_PATH = Path(__file__).parents[1] / "specimens" / "s3-spool" / "analyze_queue_sweep.py"
SPEC = importlib.util.spec_from_file_location("s3_spool_queue_sweep", MODULE_PATH)
assert SPEC and SPEC.loader
analysis = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = analysis
SPEC.loader.exec_module(analysis)


class QueueSweepArtifactTests(unittest.TestCase):
    def test_gzip_host_trace_is_checked_against_original_receipt_hash(self):
        raw = b'{"ordinal":1,"start_ns":123}\r\n'
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            compressed = directory / "host-reads.json.gz"
            with compressed.open("wb") as output:
                with gzip.GzipFile(filename="", mode="wb", fileobj=output, mtime=0) as stream:
                    stream.write(raw)
            entry = {
                "artifact": "host-reads.json",
                "artifact_bytes": len(raw),
                "artifact_sha256": hashlib.sha256(raw).hexdigest().upper(),
            }

            report = analysis.verify_artifact(directory, entry, "artifact", "artifact_bytes", "artifact_sha256")
            stored_sha = analysis.sha256(compressed)

        self.assertEqual(report["storage_encoding"], "gzip")
        self.assertEqual(report["stored_as"], "host-reads.json.gz")
        self.assertEqual(report["bytes"], len(raw))
        self.assertEqual(report["sha256"], entry["artifact_sha256"])
        self.assertEqual(report["stored_sha256"], stored_sha)

    def test_gzip_host_trace_mismatch_is_rejected(self):
        raw = b"original trace"
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            compressed = directory / "host-reads.json.gz"
            with gzip.open(compressed, "wb") as stream:
                stream.write(b"changed trace")
            entry = {
                "artifact": "host-reads.json",
                "artifact_bytes": len(raw),
                "artifact_sha256": hashlib.sha256(raw).hexdigest().upper(),
            }
            with self.assertRaisesRegex(ValueError, "wrong size|original SHA-256"):
                analysis.verify_artifact(directory, entry, "artifact", "artifact_bytes", "artifact_sha256")


if __name__ == "__main__":
    unittest.main()

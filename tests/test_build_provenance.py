from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.build_provenance import (
    RECEIVER_SOURCE_FILES,
    SOURCE_SOURCE_FILES,
    SOURCE_TARGET,
    TX_SYNC_RESPONSE_LAYOUT,
    verify_target_build_sources,
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


class TargetBuildProvenanceTests(unittest.TestCase):
    def test_receiver_source_and_configuration_must_match_plan_pins(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = "specimens/rawburst019bankruntime/src/main.cpp"
            config = "specimens/rawburst019bankruntime/platformio.ini"
            for relative, body in ((source, b"rx source"), (config, b"rx config")):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(body)
            receipt = {
                "source_file": source, "source_sha256": _sha(root / source),
                "platformio_file": config, "platformio_sha256": _sha(root / config),
            }
            pins = {source: receipt["source_sha256"],
                    config: receipt["platformio_sha256"]}
            self.assertEqual(
                verify_target_build_sources(receipt, "BANK32-0.1.1", pins, root),
                dict(sorted(pins.items())))
            with self.assertRaisesRegex(ValueError, "frozen target source"):
                verify_target_build_sources(receipt, "BANK32-0.1.1",
                                            {source: "0" * 64, config: pins[config]}, root)

    def test_tx_source_receipt_uses_raw_worktree_hashes_and_exact_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            hashes = {}
            for relative in sorted(SOURCE_SOURCE_FILES):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(relative.encode("ascii"))
                hashes[relative] = _sha(path)
            receipt = {
                "source_hash_semantics": (
                    "source_sha256 is SHA-256 after CRLF and CR newlines are normalized to LF"),
                "source_sha256_raw_worktree_bytes": hashes,
                "clock_sync_protocol": {"response_layout": TX_SYNC_RESPONSE_LAYOUT},
            }
            self.assertEqual(
                verify_target_build_sources(receipt, SOURCE_TARGET, hashes, root),
                dict(sorted(hashes.items())))
            receipt["source_sha256_raw_worktree_bytes"] = {
                key: "F" * 64 for key in hashes
            }
            with self.assertRaisesRegex(ValueError, "frozen target source"):
                verify_target_build_sources(receipt, SOURCE_TARGET, hashes, root)


if __name__ == "__main__":
    unittest.main()

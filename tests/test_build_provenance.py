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
    sha256_text_lf,
    verify_target_build_sources,
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


class TargetBuildProvenanceTests(unittest.TestCase):
    def test_receiver_receipt_normalizes_checkout_endings_but_checks_content(self) -> None:
        source = "specimens/rawburst019bankruntime/src/main.cpp"
        config = "specimens/rawburst019bankruntime/platformio.ini"
        bodies = {source: "rx source\nsecond line\n",
                  config: "rx config\nsecond line\n"}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            crlf_root = root / "crlf"
            lf_root = root / "lf"
            changed_root = root / "changed"
            for item_root in (crlf_root, lf_root, changed_root):
                for relative, body in bodies.items():
                    path = item_root / relative
                    path.parent.mkdir(parents=True, exist_ok=True)
                    ending = "\r\n" if item_root == crlf_root else "\n"
                    if item_root == changed_root and relative == source:
                        body += "different source byte\n"
                    path.write_bytes(body.replace("\n", ending).encode("utf-8"))
            receipt = {
                "source_file": source,
                "source_sha256": _sha(crlf_root / source),
                "source_sha256_normalized_lf": sha256_text_lf(crlf_root / source),
                "platformio_file": config,
                "platformio_sha256": _sha(crlf_root / config),
                "platformio_sha256_normalized_lf": sha256_text_lf(crlf_root / config),
            }
            pins = {source: receipt["source_sha256_normalized_lf"],
                    config: receipt["platformio_sha256_normalized_lf"]}
            self.assertEqual(
                verify_target_build_sources(receipt, "BANK32-0.1.1", pins, crlf_root),
                dict(sorted(pins.items())))
            self.assertEqual(
                verify_target_build_sources(receipt, "BANK32-0.1.1", pins, lf_root),
                dict(sorted(pins.items())))
            with self.assertRaisesRegex(ValueError, "frozen target source"):
                verify_target_build_sources(receipt, "BANK32-0.1.1",
                                            pins, changed_root)

    def test_tx_receipt_uses_normalized_pins_and_preserves_raw_build_hashes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            crlf_root = root / "crlf"
            lf_root = root / "lf"
            raw_hashes = {}
            normalized_hashes = {}
            for relative in sorted(SOURCE_SOURCE_FILES):
                crlf_path = crlf_root / relative
                lf_path = lf_root / relative
                crlf_path.parent.mkdir(parents=True, exist_ok=True)
                lf_path.parent.mkdir(parents=True, exist_ok=True)
                text = relative + "\nsecond line\n"
                crlf_path.write_bytes(text.replace("\n", "\r\n").encode("ascii"))
                lf_path.write_bytes(text.encode("ascii"))
                raw_hashes[relative] = _sha(crlf_path)
                normalized_hashes[relative] = sha256_text_lf(crlf_path)
            receipt = {
                "source_hash_semantics": (
                    "source_sha256 is SHA-256 after CRLF and CR newlines are normalized to LF"),
                "source_sha256": normalized_hashes,
                "source_sha256_raw_worktree_bytes": raw_hashes,
                "clock_sync_protocol": {"response_layout": TX_SYNC_RESPONSE_LAYOUT},
            }
            self.assertEqual(
                verify_target_build_sources(receipt, SOURCE_TARGET, normalized_hashes, crlf_root),
                dict(sorted(normalized_hashes.items())))
            self.assertEqual(
                verify_target_build_sources(receipt, SOURCE_TARGET, normalized_hashes, lf_root),
                dict(sorted(normalized_hashes.items())))
            receipt["source_sha256"][next(iter(normalized_hashes))] = "F" * 64
            with self.assertRaisesRegex(ValueError, "frozen target source"):
                verify_target_build_sources(receipt, SOURCE_TARGET, normalized_hashes, lf_root)


if __name__ == "__main__":
    unittest.main()

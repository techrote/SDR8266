from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import verify_raw32_gain_step_selector_smoke as verifier  # noqa: E402


RECEIPT_REL = verifier.DEFAULT_RECEIPT
MANIFEST_REL = verifier.DEFAULT_MANIFEST


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


class SelectorSmokeVerifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source_receipt = ROOT / RECEIPT_REL
        cls.source_manifest = ROOT / MANIFEST_REL
        cls.original_receipt = read_json(cls.source_receipt)
        cls.original_manifest = read_json(cls.source_manifest)

    def setUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory(prefix="raw32-gain-smoke-verify-")
        self.root = Path(self._temporary.name)
        self.receipt_path = self.root / RECEIPT_REL
        self.manifest_path = self.root / MANIFEST_REL

        # Copy every manifest-bound artifact, then the three detailed board
        # preflight receipts referenced by the collection/smoke receipt.
        paths = {Path(entry["path"]) for entry in self.original_manifest["files"]}
        paths.add(RECEIPT_REL)
        paths.add(MANIFEST_REL)
        for binding in self.original_receipt["preflight"]["board_receipts"].values():
            paths.add(Path(binding["file"]))
        for relative in paths:
            source = ROOT / relative
            destination = self.root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)

    def tearDown(self) -> None:
        self._temporary.cleanup()

    def load_receipt(self) -> dict[str, Any]:
        return read_json(self.receipt_path)

    def load_manifest(self) -> dict[str, Any]:
        return read_json(self.manifest_path)

    def save_receipt(self, receipt: dict[str, Any], *, rebind: bool = False) -> None:
        write_json(self.receipt_path, receipt)
        if rebind:
            self.refresh_manifest_file("selector_smoke_receipt")

    def save_manifest(self, manifest: dict[str, Any]) -> None:
        write_json(self.manifest_path, manifest)

    def refresh_manifest_file(self, role: str) -> None:
        manifest = self.load_manifest()
        entries = [row for row in manifest["files"] if row["role"] == role]
        self.assertEqual(len(entries), 1)
        path = self.root / entries[0]["path"]
        entries[0]["bytes"] = path.stat().st_size
        entries[0]["sha256"] = sha256(path)
        self.save_manifest(manifest)

    def rebind_collection(self, collection: dict[str, Any]) -> None:
        receipt = self.load_receipt()
        collection_path = self.root / receipt["preflight"]["collection_file"]
        write_json(collection_path, collection)
        collection_hash = sha256(collection_path)
        receipt["preflight"]["collection_sha256"] = collection_hash
        write_json(self.receipt_path, receipt)

        manifest = self.load_manifest()
        manifest["preflight"]["collection_sha256"] = collection_hash
        for entry in manifest["files"]:
            path = self.root / entry["path"]
            if entry["role"] == "fresh_identity_and_off_preflight":
                entry["bytes"] = path.stat().st_size
                entry["sha256"] = collection_hash
            elif entry["role"] == "selector_smoke_receipt":
                entry["bytes"] = self.receipt_path.stat().st_size
                entry["sha256"] = sha256(self.receipt_path)
        self.save_manifest(manifest)

    def verify(self) -> dict[str, Any]:
        return verifier.verify_batch(self.root, self.receipt_path, self.manifest_path,
                                     git_root=ROOT)

    def test_committed_evidence_passes_against_recorded_git_head(self) -> None:
        result = verifier.verify_batch(ROOT, self.source_receipt, self.source_manifest,
                                      git_root=ROOT)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["profile_readbacks"], [6, 14, 22])
        self.assertFalse(result["capture_started"])
        self.assertFalse(result["tx_started"])
        self.assertTrue(result["final_all_off"])

    def test_unmodified_copied_fixture_passes(self) -> None:
        result = self.verify()
        self.assertEqual(result["result"], "PASS")

    def test_changed_manifest_bound_receipt_is_rejected(self) -> None:
        receipt = self.load_receipt()
        receipt["candidate_status"]["firmware"]["heap_free"] += 1
        self.save_receipt(receipt)
        with self.assertRaisesRegex(verifier.VerificationError, "manifest SHA-256 mismatch"):
            self.verify()

    def test_rebound_tx_start_claim_is_rejected_by_scope_gate(self) -> None:
        receipt = self.load_receipt()
        receipt["tx_started"] = True
        self.save_receipt(receipt, rebind=True)
        with self.assertRaisesRegex(verifier.VerificationError, "no-capture/no-TX"):
            self.verify()

    def test_gain_readback_cannot_be_changed_even_with_manifest_rebound(self) -> None:
        receipt = self.load_receipt()
        receipt["selector_smoke"]["profiles"][1]["final_info"]["gain_pbus_b3_a2"] = 15
        self.save_receipt(receipt, rebind=True)
        with self.assertRaisesRegex(verifier.VerificationError, "final INFO does not match"):
            self.verify()

    def test_source_identity_is_checked_against_recorded_git_object(self) -> None:
        receipt = self.load_receipt()
        first_path = sorted(verifier.PREREQUISITE_CODE)[0]
        old = receipt["prerequisite_code_sha256_normalized_lf"][first_path]
        receipt["prerequisite_code_sha256_normalized_lf"][first_path] = "0" * 64
        self.assertNotEqual(old, receipt["prerequisite_code_sha256_normalized_lf"][first_path])
        self.save_receipt(receipt, rebind=True)
        with self.assertRaisesRegex(verifier.VerificationError, "prerequisite source hash mismatch"):
            self.verify()

    def test_exact_restore_readback_is_required(self) -> None:
        manifest = self.load_manifest()
        restore_entry = next(row for row in manifest["files"]
                             if row["role"] == "exact_restoration_receipt")
        restore_path = self.root / restore_entry["path"]
        restoration = read_json(restore_path)
        restoration["attempts"][0]["restore_readback"]["readback_sha256"] = "0" * 64
        write_json(restore_path, restoration)
        restore_entry["bytes"] = restore_path.stat().st_size
        restore_entry["sha256"] = sha256(restore_path)
        self.save_manifest(manifest)
        receipt = self.load_receipt()
        receipt["restoration_sha256"] = restore_entry["sha256"]
        self.save_receipt(receipt, rebind=True)
        with self.assertRaisesRegex(verifier.VerificationError,
                                    "exact Board A image readback"):
            self.verify()

    def test_final_radio_off_gate_is_required(self) -> None:
        receipt = self.load_receipt()
        receipt["final_safe_off"]["A"]["radio_off_verified"] = False
        self.save_receipt(receipt, rebind=True)
        with self.assertRaisesRegex(verifier.VerificationError, "final_safe_off Board A"):
            self.verify()

    def test_safe_off_alias_port_and_identity_are_bound(self) -> None:
        receipt = self.load_receipt()
        receipt["final_safe_off"]["A"]["usb_identity_sha256"] = "0" * 64
        self.save_receipt(receipt, rebind=True)
        with self.assertRaisesRegex(verifier.VerificationError,
                                    "Board A usb_identity_sha256 differs"):
            self.verify()

    def test_preflight_safe_off_locator_is_bound_to_detailed_receipt(self) -> None:
        receipt = self.load_receipt()
        collection_path = self.root / receipt["preflight"]["collection_file"]
        collection = read_json(collection_path)
        collection["preflight_safe_off"]["A"]["port"] = "COM24"
        self.rebind_collection(collection)
        with self.assertRaisesRegex(verifier.VerificationError,
                                    "preflight safe-off Board A port differs"):
            self.verify()

    def test_preflight_safe_off_fingerprint_is_bound_to_detailed_receipt(self) -> None:
        receipt = self.load_receipt()
        collection_path = self.root / receipt["preflight"]["collection_file"]
        collection = read_json(collection_path)
        collection["preflight_safe_off"]["A"]["usb_identity_sha256"] = "0" * 64
        self.rebind_collection(collection)
        with self.assertRaisesRegex(verifier.VerificationError,
                                    "preflight safe-off Board A usb_identity_sha256 differs"):
            self.verify()

    def test_preflight_safe_off_fingerprint_field_is_required(self) -> None:
        receipt = self.load_receipt()
        collection_path = self.root / receipt["preflight"]["collection_file"]
        collection = read_json(collection_path)
        del collection["preflight_safe_off"]["A"]["usb_identity_sha256"]
        self.rebind_collection(collection)
        with self.assertRaisesRegex(verifier.VerificationError,
                                    "missing required usb_identity_sha256"):
            self.verify()

    def test_preflight_age_cannot_exceed_thirty_minute_gate(self) -> None:
        receipt = self.load_receipt()
        receipt["preflight"]["age_seconds_at_start"] = 1800.1
        self.save_receipt(receipt, rebind=True)
        with self.assertRaisesRegex(verifier.VerificationError, "30-minute gate"):
            self.verify()

    def test_candidate_must_be_exact_gain_image_and_radio_off_before_init(self) -> None:
        receipt = self.load_receipt()
        receipt["candidate_status"]["firmware"]["version"] = "0.1.3"
        self.save_receipt(receipt, rebind=True)
        with self.assertRaisesRegex(verifier.VerificationError,
                                    "pre-INIT candidate status"):
            self.verify()

    def test_candidate_must_be_radio_off_before_init(self) -> None:
        receipt = self.load_receipt()
        receipt["candidate_status"]["firmware"]["radio"] = "on"
        self.save_receipt(receipt, rebind=True)
        with self.assertRaisesRegex(verifier.VerificationError,
                                    "pre-INIT candidate status"):
            self.verify()


if __name__ == "__main__":
    unittest.main()

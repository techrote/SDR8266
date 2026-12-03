from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.qualify_pinned_firmware_provenance import (
    ROOT,
    _proof_identity,
    _safe_extract_git_archive,
    _validate_row_sources,
    load_manifest,
)


class PinnedFirmwareProvenanceTests(unittest.TestCase):
    def test_expected_proof_compares_images_while_allowing_host_metadata_to_differ(self) -> None:
        manifest = load_manifest()
        base = {
            "schema": "sdr8266-pinned-firmware-source-image-rebuild-v1",
            "claim_class": "HISTORICAL_CLEAN_REBUILD_IMAGE_PARITY",
            "status": "PASS",
            "physical_execution": "NOT_RUN",
            "hardware_accessed": False,
            "serial_ports_opened": False,
            "radio_emission": False,
            "rebuild_isolation": (
                "each exact Git commit extracted with git archive into a new temporary project; "
                "each PlatformIO .pio build directory starts absent"
            ),
            "candidate_manifest_sha256": "a" * 64,
            "qualification_tools": {"platformio_core": "6.2.0", "standalone_esptool": "4.14.0"},
            "target_toolchain": manifest["target_toolchain"],
            "build_requirements": manifest["build_requirements"],
            "execution_environment": {"os": "host one", "python": "3.x"},
            "rows": [{
                "firmware_id": "rx-rawburst-0.1.3",
                "source_commit": manifest["rows"][0]["source_commit"],
                "source_tree": manifest["rows"][0]["source_tree"],
                "source_path": manifest["rows"][0]["source_path"],
                "source_sha256": manifest["rows"][0]["source_sha256"],
                "config_path": manifest["rows"][0]["config_path"],
                "config_sha256": manifest["rows"][0]["config_sha256"],
                "build_receipt_path": manifest["rows"][0]["build_receipt_path"],
                "build_receipt_sha256": manifest["rows"][0]["build_receipt_sha256"],
                "artifact_path": manifest["rows"][0]["artifact_path"],
                "expected_artifact_sha256": manifest["rows"][0]["artifact_sha256"],
                "build_command": ["pio", "run", "-e", "rawburst"],
                "image_header_and_checksum": "PASS",
                "rebuilt_artifact_sha256": manifest["rows"][0]["artifact_sha256"],
                "image_parity": "PASS",
                "build_timeout_s": 900,
            }],
        }
        other_host = {**base, "execution_environment": {"os": "host two", "python": "3.y"}}
        self.assertEqual(_proof_identity(base), _proof_identity(other_host))
        altered = {**other_host, "rows": [dict(other_host["rows"][0], image_parity="FAIL")]}
        self.assertNotEqual(_proof_identity(base), _proof_identity(altered))

    def test_manifest_pins_five_full_historical_source_image_tuples(self) -> None:
        manifest = load_manifest()
        self.assertEqual(len(manifest["rows"]), 5)
        ids = {row["firmware_id"] for row in manifest["rows"]}
        self.assertEqual(ids, {
            "rx-rawburst-0.1.3",
            "tx-fixed-2412-0.1.16",
            "tx-fixed-2412-0.1.18",
            "rx-iqest-0.1.10",
            "rx-rawburst-460800-0.1.5",
        })

    def test_each_historical_commit_contains_exact_candidate_inputs_and_image(self) -> None:
        manifest = load_manifest()
        for candidate in manifest["rows"]:
            with self.subTest(firmware=candidate["firmware_id"]):
                identity = _validate_row_sources(
                    ROOT, candidate, manifest["qualification_tools"], manifest["target_toolchain"],
                    manifest["build_requirements"],
                )
                self.assertEqual(identity["source_commit"], candidate["source_commit"])
                self.assertEqual(identity["source_tree"], candidate["source_tree"])
                self.assertEqual(identity["expected_artifact_sha256"], candidate["artifact_sha256"])

    def test_historical_archive_contains_a_clean_platformio_project(self) -> None:
        candidate = load_manifest()["rows"][0]
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "archive"
            _safe_extract_git_archive(
                ROOT,
                candidate["source_commit"],
                [f"specimens/{candidate['specimen']}", "requirements-build.txt", "requirements.txt"],
                destination,
            )
            self.assertTrue((destination / candidate["config_path"]).is_file())
            self.assertTrue((destination / candidate["source_path"]).is_file())
            self.assertTrue((destination / "requirements-build.txt").is_file())
            self.assertTrue((destination / "requirements.txt").is_file())
            self.assertFalse((destination / "specimens" / candidate["specimen"] / ".pio").exists())


if __name__ == "__main__":
    unittest.main()

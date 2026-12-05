from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import qualify_iqest_raw_register_build as build_qualifier


class IqEstimatorRawRegisterBuildTests(unittest.TestCase):
    def test_build_qualifier_rejects_image_that_differs_from_platformio_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            built = root / "specimens/rx/.pio/build/candidate/firmware.bin"
            built.parent.mkdir(parents=True)
            built.write_bytes(b"built image")
            candidate = root / "candidate.bin"
            candidate.write_bytes(b"different image")
            with patch.object(build_qualifier, "ROOT", root), patch.dict(
                build_qualifier.EXPECTED,
                {"test": {"binary": ".pio/build/candidate/firmware.bin"}},
                clear=False,
            ):
                with self.assertRaisesRegex(ValueError, "does not match"):
                    build_qualifier._validate_binary_matches_build("test", candidate)

    def test_build_qualifier_accepts_exact_platformio_image(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            built = root / "specimens/rx/.pio/build/candidate/firmware.bin"
            built.parent.mkdir(parents=True)
            built.write_bytes(b"same image")
            candidate = root / "candidate.bin"
            candidate.write_bytes(b"same image")
            with patch.object(build_qualifier, "ROOT", root), patch.dict(
                build_qualifier.EXPECTED,
                {"test": {"binary": ".pio/build/candidate/firmware.bin"}},
                clear=False,
            ):
                build_qualifier._validate_binary_matches_build("test", candidate)

    def test_source_hash_uses_committed_git_blob_bytes(self) -> None:
        source_blob = b"line one\nline two\n"
        with patch.object(build_qualifier.subprocess, "check_output",
                          return_value=source_blob) as git_show:
            digest = build_qualifier._committed_source_sha256("src/candidate.py")
        git_show.assert_called_once_with(
            ["git", "show", "HEAD:src/candidate.py"], cwd=build_qualifier.ROOT
        )
        self.assertEqual(digest, hashlib.sha256(source_blob).hexdigest().upper())

    def test_map_receipt_requires_layout_checks_not_only_pass_label(self) -> None:
        valid = {
            "schema": build_qualifier.MAP_SCHEMA,
            "result": "PASS", "elf_sha256": "A" * 64,
            "raw_register_capacity": 1024,
            "raw_register_record_bytes": 12,
            "raw_register_buffer_bytes": 12_288,
            "minimum_runtime_free_heap_bytes": 12_288,
            "minimum_static_dram_headroom_bytes": 16_384,
            "linked_static_headroom_bytes": 34_360,
            "issues": [],
            "checks": {name: True for name in build_qualifier.REQUIRED_MAP_CHECKS},
        }
        build_qualifier._validate_map_receipt(valid, "A" * 64)

        weak = dict(valid, checks=dict(valid["checks"], buffer_in_bss=False))
        with self.assertRaisesRegex(ValueError, "required raw-register layout"):
            build_qualifier._validate_map_receipt(weak, "A" * 64)

        low_headroom = dict(valid, linked_static_headroom_bytes=0)
        with self.assertRaisesRegex(ValueError, "required raw-register layout"):
            build_qualifier._validate_map_receipt(low_headroom, "A" * 64)

    def test_raw_and_historical_profiles_compile_isolated_sources(self) -> None:
        config = (ROOT / "specimens/rx/platformio.ini").read_text(encoding="utf-8")
        for environment in ("rx", "rx160"):
            with self.subTest(environment=environment):
                section = build_qualifier._environment_section(config, environment)
                self.assertIn("build_src_filter = -<*> +<main.cpp>", section)
                self.assertNotIn("rawreg_main.cpp", section)
        for environment in ("rxrawreg", "rxrawreg160", "rxrawreg160timing", "rxrawreg160accept"):
            with self.subTest(environment=environment):
                section = build_qualifier._environment_section(config, environment)
                self.assertIn("build_src_filter = -<*> +<rawreg_main.cpp>", section)
                self.assertNotIn("+<main.cpp>", section)
                if environment == "rxrawreg160timing":
                    self.assertIn('SDR_FIRMWARE_VERSION=\\"0.2.1-rawreg\\"', section)
                    self.assertIn("-D SDR_RX_RAWREG_ACCEPT_CCOUNT=1", section)
                    self.assertEqual(build_qualifier.EXPECTED[environment]["accept_ccount"], True)
                if environment == "rxrawreg160accept":
                    self.assertIn('SDR_FIRMWARE_VERSION=\\"0.2.2-rawreg\\"', section)
                    self.assertIn("-D SDR_RX_RAWREG_ACCEPT_CCOUNT=1", section)
                    self.assertIn("-D SDR_RX_RAWREG_ACCEPT_ACK=1", section)
                    self.assertEqual(build_qualifier.EXPECTED[environment]["accept_ack"], True)


if __name__ == "__main__":
    unittest.main()

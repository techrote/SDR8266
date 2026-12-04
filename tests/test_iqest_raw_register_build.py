from __future__ import annotations

import hashlib
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import qualify_iqest_raw_register_build as build_qualifier


class IqEstimatorRawRegisterBuildTests(unittest.TestCase):
    def test_source_hash_uses_committed_git_blob_bytes(self) -> None:
        source_blob = b"line one\nline two\n"
        with patch.object(build_qualifier.subprocess, "check_output",
                          return_value=source_blob) as git_show:
            digest = build_qualifier._committed_source_sha256("src/candidate.py")
        git_show.assert_called_once_with(
            ["git", "show", "HEAD:src/candidate.py"], cwd=build_qualifier.ROOT
        )
        self.assertEqual(digest, hashlib.sha256(source_blob).hexdigest().upper())

    def test_raw_and_historical_profiles_compile_isolated_sources(self) -> None:
        config = (ROOT / "specimens/rx/platformio.ini").read_text(encoding="utf-8")
        for environment in ("rx", "rx160"):
            with self.subTest(environment=environment):
                section = build_qualifier._environment_section(config, environment)
                self.assertIn("build_src_filter = -<*> +<main.cpp>", section)
                self.assertNotIn("rawreg_main.cpp", section)
        for environment in ("rxrawreg", "rxrawreg160", "rxrawreg160timing"):
            with self.subTest(environment=environment):
                section = build_qualifier._environment_section(config, environment)
                self.assertIn("build_src_filter = -<*> +<rawreg_main.cpp>", section)
                self.assertNotIn("+<main.cpp>", section)
                if environment == "rxrawreg160timing":
                    self.assertIn('SDR_FIRMWARE_VERSION=\\"0.2.1-rawreg\\"', section)
                    self.assertIn("-D SDR_RX_RAWREG_ACCEPT_CCOUNT=1", section)
                    self.assertEqual(build_qualifier.EXPECTED[environment]["accept_ccount"], True)


if __name__ == "__main__":
    unittest.main()

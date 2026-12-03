from __future__ import annotations

import importlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))


class Rawburst019BootmodeImportTests(unittest.TestCase):
    def test_all_bootmode_cli_modules_import(self) -> None:
        for module in (
            "preregister_rawburst019_bootmode",
            "rawburst019_bootmode_common",
            "install_rawburst019_bootmode",
            "restore_rawburst019_bootmode",
            "run_rawburst019_bootmode",
            "verify_rawburst019_bootmode",
            "analyze_rawburst019_bootmode",
            "sdr8266.rawburst019_serial_session",
        ):
            with self.subTest(module=module):
                importlib.import_module(module)


if __name__ == "__main__":
    unittest.main()

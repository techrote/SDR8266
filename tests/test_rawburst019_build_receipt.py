from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import build_rawburst019_receipt


class Rawburst019BuildReceiptToolTests(unittest.TestCase):
    def test_esptool_posix_console_script_name_is_resolved(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            esptool_script = Path(directory) / "esptool.py"
            esptool_script.write_text("#!/usr/bin/env python3\n", encoding="utf-8")

            def which(name: str) -> str | None:
                return str(esptool_script) if name == "esptool.py" else None

            with mock.patch.object(build_rawburst019_receipt.shutil, "which", side_effect=which):
                self.assertEqual(build_rawburst019_receipt._tool("esptool"), str(esptool_script))


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.e4_board_c_v2_provision import original_profile_state


PORTS = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}


class BoardCV2OfflineCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.synthesis_root = self.root / "synthesis"
        self.synthesis_root.mkdir()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _common(self, command: str, output_dir: str) -> list[str]:
        return [
            sys.executable,
            str(ROOT / "tools" / "sdr8266.py"),
            command,
            "--synthesis-root", str(self.synthesis_root),
            "--output-dir", output_dir,
            "--board-a-port", PORTS["Board A"],
            "--board-b-port", PORTS["Board B"],
            "--board-c-port", PORTS["Board C"],
        ]

    def test_dry_run_and_restore_decision_cli_have_no_hardware_or_output_effects(self) -> None:
        preview_run = subprocess.run(
            self._common("tx-e4-board-c-v2-provision-dry-run", "planned/provision"),
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(preview_run.returncode, 0, preview_run.stderr + preview_run.stdout)
        preview = json.loads(preview_run.stdout)
        self.assertEqual(preview["result"], "PASS")
        self.assertFalse(preview["physical_execution_available"])
        self.assertFalse(preview["serial_accessed"])
        self.assertFalse(preview["flash_write"])
        self.assertFalse(preview["radio_emission"])

        preview_path = self.root / "preview.json"
        profiles_path = self.root / "profiles.json"
        preview_path.write_text(json.dumps(preview), encoding="utf-8")
        profiles_path.write_text(json.dumps(original_profile_state()), encoding="utf-8")
        restore_run = subprocess.run(
            self._common("tx-e4-board-c-v2-restore-decision", "planned/restore") + [
                "--provision-output-dir", "planned/provision",
                "--provision-preview", str(preview_path),
                "--observed-profiles", str(profiles_path),
            ],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(restore_run.returncode, 0, restore_run.stderr + restore_run.stdout)
        decision = json.loads(restore_run.stdout)
        self.assertEqual(decision["result"], "PASS")
        self.assertFalse(decision["physical_execution_available"])
        self.assertFalse(decision["serial_accessed"])
        self.assertFalse(decision["flash_write"])
        self.assertFalse(decision["radio_emission"])
        self.assertEqual(decision["planned_flash_write_boards"], [])
        self.assertFalse((self.synthesis_root / "planned/provision").exists())
        self.assertFalse((self.synthesis_root / "planned/restore").exists())

    def test_cli_rejects_edited_preview_without_creating_planned_output(self) -> None:
        preview_run = subprocess.run(
            self._common("tx-e4-board-c-v2-provision-dry-run", "planned/provision"),
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(preview_run.returncode, 0, preview_run.stderr + preview_run.stdout)
        preview = json.loads(preview_run.stdout)
        preview["physical_execution_available"] = True
        preview_path = self.root / "tampered-preview.json"
        profiles_path = self.root / "profiles.json"
        preview_path.write_text(json.dumps(preview), encoding="utf-8")
        profiles_path.write_text(json.dumps(original_profile_state()), encoding="utf-8")

        restore_run = subprocess.run(
            self._common("tx-e4-board-c-v2-restore-decision", "planned/restore") + [
                "--provision-output-dir", "planned/provision",
                "--provision-preview", str(preview_path),
                "--observed-profiles", str(profiles_path),
            ],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(restore_run.returncode, 2)
        failure = json.loads(restore_run.stdout)
        self.assertEqual(failure["result"], "FAIL")
        self.assertFalse(failure["physical_execution_available"])
        self.assertFalse(failure["serial_accessed"])
        self.assertFalse(failure["flash_write"])
        self.assertFalse((self.synthesis_root / "planned/provision").exists())
        self.assertFalse((self.synthesis_root / "planned/restore").exists())


if __name__ == "__main__":
    unittest.main()

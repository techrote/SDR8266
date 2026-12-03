from __future__ import annotations

import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import install_rawburst019_bootmode as installer  # noqa: E402
import restore_rawburst019_bootmode as restorer  # noqa: E402


class Rawburst019BootmodeInstallTests(unittest.TestCase):
    def test_stale_preflight_fails_before_status_or_flash(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            outputs = {"installation_checkpoint": "evidence/test-install/installation.json"}
            plan = {
                "outputs": outputs,
                "artifacts": {"rawburst019_target": {}, "restore_C": {}},
            }
            preregistration = root / "evidence/test-install/preregistration.json"
            output = root / outputs["installation_checkpoint"]
            preregistration.parent.mkdir(parents=True)
            preregistration.write_text("{}", encoding="utf-8")
            with (
                patch.object(installer, "ROOT", root),
                patch.object(installer, "validate_plan", return_value=(
                    plan, {"A": "A", "B": "B", "C": "C"},
                    {"A": "1" * 64, "B": "2" * 64, "C": "3" * 64})),
                patch.object(installer, "validate_preflight_freshness",
                             side_effect=ValueError("preflight collection must be no more than 30 minutes old at installation")),
                patch.object(installer, "receiver_status") as receiver_status,
                patch.object(installer, "source_status") as source_status,
                patch.object(installer, "_install_image") as flash,
            ):
                with self.assertRaisesRegex(ValueError, "no more than 30 minutes"):
                    installer.install(preregistration, output)

            receiver_status.assert_not_called()
            source_status.assert_not_called()
            flash.assert_not_called()
            self.assertFalse(output.exists())

    def test_keyboard_interrupt_from_install_triggers_exact_restore(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            outputs = {
                "installation_checkpoint": "evidence/test-install/installation.json",
                "restoration_checkpoint": "evidence/test-install/restoration.json",
            }
            preregistration = root / "evidence/test-install/preregistration.json"
            installation = root / outputs["installation_checkpoint"]
            preregistration.parent.mkdir(parents=True)
            preregistration.write_text(json.dumps({"outputs": outputs}), encoding="utf-8")
            installation.write_text(json.dumps({"phase": "INSTALLING-C"}), encoding="utf-8")
            argv = ["install_rawburst019_bootmode.py", "--preregistration",
                    str(preregistration), "--output", str(installation)]
            stdout = StringIO()
            with (
                patch.object(installer, "ROOT", root),
                patch.object(sys, "argv", argv),
                patch.object(installer, "install", side_effect=KeyboardInterrupt("operator stop")),
                patch.object(restorer, "restore", return_value={"result": "PASS"}) as restore_mock,
                redirect_stdout(stdout),
            ):
                result = installer.main()

            self.assertEqual(result, 1)
            self.assertIn("KeyboardInterrupt", stdout.getvalue())
            restore_mock.assert_called_once()
            self.assertEqual(restore_mock.call_args.args[0], preregistration.resolve())
            self.assertEqual(restore_mock.call_args.args[1], installation.resolve())
            self.assertIsNone(restore_mock.call_args.args[2])


if __name__ == "__main__":
    unittest.main()

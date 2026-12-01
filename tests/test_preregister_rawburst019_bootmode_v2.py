from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

import preregister_rawburst019_bootmode as v1_builder  # noqa: E402
import preregister_rawburst019_bootmode_v2 as v2_builder  # noqa: E402
import preregister_rawburst019_acqdiag_v2 as acqdiag_v2  # noqa: E402
import analyze_rawburst019_bootmode as v1_analyzer  # noqa: E402
import analyze_rawburst019_bootmode_v2 as v2_analyzer  # noqa: E402
import run_rawburst019_bootmode as v1_runner  # noqa: E402
import run_rawburst019_bootmode_v2 as v2_runner  # noqa: E402
import verify_rawburst019_bootmode as v1_verifier  # noqa: E402
import verify_rawburst019_bootmode_v2 as v2_verifier  # noqa: E402
import install_rawburst019_bootmode_v2 as v2_installer  # noqa: E402
import restore_rawburst019_bootmode_v2 as v2_restorer  # noqa: E402
from rawburst019_bootmode_common import read_json  # noqa: E402


def _base_plan(root: Path, preflight_relative: str) -> dict:
    old_root = (root.relative_to(ROOT) / "plan-v1").as_posix()
    return {
        "schema": v1_builder.SCHEMA,
        "result": "NOT-RUN",
        "mission": "SDR8266-RX-001",
        "created_utc": "2026-12-01T09:00:00+00:00",
        "preflight_collection_receipt": {"file": preflight_relative},
        "implementation_file_sha256": {"base-v1.py": "A" * 64},
        "outputs": {
            "root": old_root,
            "preregistration": f"{old_root}/preregistration.json",
            "installation_checkpoint": f"{old_root}/installation.json",
            "run_order": f"{old_root}/run/run-order.json",
            "analysis": f"{old_root}/run/analysis.json",
            "independent_verification": f"{old_root}/run/independent-verification.json",
            "restoration_checkpoint": f"{old_root}/restoration.json",
        },
        "randomization": {
            "seed_hex": "0123456789ABCDEF",
            "block_order": ["fresh-open-per-capture", "persistent-open-session"],
            "bounded_active_events": 4,
        },
        "schedule": [],
        "device_scope": {"selected_ports": {"A": "COM21", "B": "COM24", "C": "COM12"}},
        "usb_identity_sha256_by_alias": {alias: str(index) * 64
                                          for index, alias in enumerate("ABC", start=1)},
        "artifacts": {},
    }


class Rawburst019BootmodePreregistrationV2Tests(unittest.TestCase):
    @staticmethod
    def _frozen_artifacts() -> dict:
        path = (ROOT / "evidence/physical/rawburst-0.1.9-bootmode-crossover/"
                "run-20261201T082159Z-A1CE0E3AAE/preregistration.json")
        return read_json(path)["artifacts"]

    def _build_round_trip(self, temp_root: Path) -> tuple[dict, Path]:
        preflight = temp_root / "preflight.json"
        preflight.write_text(json.dumps({
            "created_utc": "2026-12-01T09:00:00+00:00",
        }), encoding="utf-8")
        preflight_relative = preflight.relative_to(ROOT).as_posix()
        base = _base_plan(temp_root, preflight_relative)
        with patch.object(v1_builder, "build_plan", return_value=base):
            plan = v2_builder.build_plan(
                temp_root, seed_hex="0123456789ABCDEF",
                now_utc=datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc),
                repo_root=ROOT)
        path = v2_builder.write_plan(plan, repo_root=ROOT)
        with patch.object(v1_builder, "build_plan", return_value=base):
            v2_builder.validate_plan(path, plan, repo_root=ROOT)
        return plan, path

    def test_v2_plan_pins_selected_builder_common_runner_and_support_sources(self) -> None:
        with tempfile.TemporaryDirectory(prefix="bootmode-v2-test-", dir=ROOT / "evidence") as tmp:
            plan, path = self._build_round_trip(Path(tmp))
            self.assertEqual(plan["schema"], "sdr8266-rawburst019-bootmode-preregistration/2")
            self.assertTrue(path.name == "preregistration.json")
            self.assertTrue(plan["outputs"]["root"].endswith("-runner-v2"))
            self.assertEqual(plan["runner_selection"]["runner"], v2_builder.RUNNER_REPO_PATH)
            self.assertEqual(plan["implementation_file_sha256"][v2_builder.RUNNER_REPO_PATH],
                             v1_builder._canonical_source_sha256(
                                 ROOT / v2_builder.RUNNER_REPO_PATH))
            for relative in v2_builder.V2_IMPLEMENTATION_FILES:
                with self.subTest(source=relative):
                    self.assertEqual(
                        plan["implementation_file_sha256"][relative],
                        v1_builder._canonical_source_sha256(ROOT / relative))
            for relative in v2_builder.V2_WORKFLOW_SUPPORT_FILES:
                with self.subTest(workflow_dependency=relative):
                    self.assertIn(relative, v2_builder.V2_IMPLEMENTATION_FILES)
                    self.assertIn(relative, plan["implementation_file_sha256"])

    def test_v2_plan_rejects_a_tampered_workflow_dependency_hash(self) -> None:
        with tempfile.TemporaryDirectory(prefix="bootmode-v2-tamper-", dir=ROOT / "evidence") as tmp:
            temp_root = Path(tmp)
            plan, path = self._build_round_trip(temp_root)
            dependency = "tools/install_rawburst019_prepare_go_receivers.py"
            plan["implementation_file_sha256"][dependency] = "0" * 64
            path.write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8")
            preflight_relative = (temp_root / "preflight.json").relative_to(ROOT).as_posix()
            base = _base_plan(temp_root, preflight_relative)
            with patch.object(v1_builder, "build_plan", return_value=base):
                with self.assertRaisesRegex(ValueError, "v2 plan differs"):
                    v2_builder.validate_plan(path, plan, repo_root=ROOT)

    def test_v2_builder_preserves_frozen_physical_design_and_analysis(self) -> None:
        v1_plan_path = (ROOT / "evidence/physical/rawburst-0.1.9-bootmode-crossover/"
                        "run-20261201T082159Z-A1CE0E3AAE/preregistration.json")
        v1_plan = read_json(v1_plan_path)
        created = datetime.fromisoformat(v1_plan["created_utc"].replace("Z", "+00:00"))
        preflight = ROOT / v1_plan["preflight_collection_receipt"]["file"]

        # This test checks that v2 preserves the frozen physical design. Build
        # bytes are covered by the dedicated target artifact tests and firmware job.
        with patch.object(acqdiag_v2, "_target_artifacts",
                          return_value=self._frozen_artifacts()):
            v2_plan = v2_builder.build_plan(
                preflight.parent,
                seed_hex=v1_plan["randomization"]["seed_hex"],
                now_utc=created,
                repo_root=ROOT)

        for key in (
                "schedule", "randomization", "scientific_question", "scope",
                "source_waveform_model", "controls", "fixed_analysis",
                "prior_evidence", "restoration", "stop_criteria",
                "interpretation_boundary"):
            with self.subTest(field=key):
                self.assertEqual(v2_plan[key], v1_plan[key])
        self.assertNotEqual(v2_plan["outputs"]["root"], v1_plan["outputs"]["root"])

    def test_v1_validation_and_runner_reject_v2_plan_but_historical_v1_plan_still_validates(self) -> None:
        v1_plan_path = (ROOT / "evidence/physical/rawburst-0.1.9-bootmode-crossover/"
                        "run-20261201T082159Z-A1CE0E3AAE/preregistration.json")
        v1_plan = read_json(v1_plan_path)
        with patch.object(acqdiag_v2, "_target_artifacts",
                          return_value=self._frozen_artifacts()):
            v1_builder.validate_plan(v1_plan_path, v1_plan)

        with tempfile.TemporaryDirectory(prefix="bootmode-v2-reject-", dir=ROOT / "evidence") as tmp:
            plan, path = self._build_round_trip(Path(tmp))
            with self.assertRaisesRegex(ValueError, "frozen NOT-RUN preregistration"):
                v1_builder.validate_plan(path, plan)
            with self.assertRaisesRegex(ValueError, "frozen NOT-RUN preregistration"):
                v1_runner.run(path, Path(tmp) / "installation.json")
            with self.assertRaisesRegex(ValueError, "analysis requires a frozen"):
                v1_analyzer.analyze(path, *(Path(tmp) / name for name in (
                    "installation.json", "run-order.json", "restoration.json",
                    "verification.json", "analysis.json")))
            with self.assertRaisesRegex(ValueError, "boot-mode preregistration"):
                v1_verifier.verify(path, *(Path(tmp) / name for name in (
                    "installation.json", "run-order.json", "restoration.json",
                    "verification.json")))

            with patch.object(v2_builder, "validate_plan",
                              return_value=(plan["device_scope"]["selected_ports"],
                                            plan["usb_identity_sha256_by_alias"])) as validator:
                self.assertEqual(v2_analyzer.validate_selected_plan(path), plan)
                self.assertEqual(v2_verifier.validate_selected_plan(path), plan)
                self.assertEqual(validator.call_count, 2)
            with self.assertRaisesRegex(ValueError, "frozen NOT-RUN v2 preregistration"):
                v2_installer.install(v1_plan_path, Path(tmp) / "v2-install.json")
            with self.assertRaisesRegex(ValueError, "frozen NOT-RUN v2 preregistration"):
                v2_restorer.restore(
                    v1_plan_path, Path(tmp) / "v2-install.json", None,
                    Path(tmp) / "v2-restore.json")
            with self.assertRaisesRegex(ValueError, "frozen NOT-RUN v2 preregistration"):
                v2_runner.run(v1_plan_path, Path(tmp) / "v2-install.json")

        self.assertEqual(v1_builder.SCHEMA,
                         "sdr8266-rawburst019-bootmode-preregistration/1")


if __name__ == "__main__":
    unittest.main()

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

import preregister_raw32_gain_step as prereg  # noqa: E402
import run_raw32_gain_step as runner  # noqa: E402
import verify_raw32_gain_step as verifier  # noqa: E402


class Raw32GainStepMapElfBindingTests(unittest.TestCase):
    def assert_binding_passes(self, map_receipt: dict[str, object],
                              target_elf: str) -> None:
        prereg._validate_map_elf_binding(map_receipt, target_elf)
        verifier._verify_map_elf_binding(map_receipt, target_elf)

    def assert_binding_rejected(self, map_receipt: dict[str, object],
                                target_elf: object) -> None:
        with self.assertRaises(ValueError):
            prereg._validate_map_elf_binding(map_receipt, target_elf)
        with self.assertRaises(verifier.VerificationError):
            verifier._verify_map_elf_binding(map_receipt, target_elf)

    def test_committed_map_schema_binds_to_candidate_build_elf(self):
        map_path = ROOT / "evidence/build/rawburst-bank32-gain-0.1.0-20261202-map.json"
        build_path = ROOT / "evidence/build/rawburst-bank32-gain-0.1.0-20261202.json"
        map_receipt = json.loads(map_path.read_text(encoding="utf-8"))
        build_receipt = json.loads(build_path.read_text(encoding="utf-8"))

        self.assertIn("elf_sha256", map_receipt)
        self.assertNotIn("target_elf_sha256", map_receipt)
        self.assert_binding_passes(map_receipt, build_receipt["target_elf_sha256"])
        prereg._validate_target_map_receipt(
            map_receipt, build_receipt["target_elf_sha256"])
        verifier._verify_target_map_receipt(
            map_receipt, build_receipt["target_elf_sha256"])

        entry = {
            "receipt_file": build_path.relative_to(ROOT).as_posix(),
            "receipt_sha256": prereg._sha256(build_path),
            "image_file": build_receipt["artifact_file"],
            "image_sha256": build_receipt["artifact_sha256"],
            "image_bytes": build_receipt["artifact_bytes"],
            "specimen": build_receipt["specimen"],
            "map_receipt_file": map_path.relative_to(ROOT).as_posix(),
            "map_receipt_sha256": prereg._sha256(map_path),
        }
        runner._verify_artifact_entry(entry, "receiver_target")

    def test_freezer_accepts_exact_committed_candidate_and_map_receipts(self):
        now = datetime.now(timezone.utc)
        profiles = {"A": "0.1.3", "B": "0.1.18", "C": "0.1.5"}
        preflight = {
            "created_utc": now.isoformat(),
            "boards": {
                alias: {
                    "preflight_profile": {"version": version},
                    "usb_identity_sha256": f"{index:X}" * 64,
                    "port_at_preflight": port,
                }
                for index, (alias, version, port) in enumerate(
                    (("A", profiles["A"], "COM21"),
                     ("B", profiles["B"], "COM24"),
                     ("C", profiles["C"], "COM12")), start=1)
            },
        }
        bindings = {
            "collection": {"file": "evidence/preflight/collection.json", "sha256": "1" * 64},
            "boards": {alias: {"file": f"evidence/preflight/{alias}.json",
                               "sha256": f"{index:X}" * 64}
                       for index, alias in enumerate("ABC", start=2)},
        }
        layout = {
            "schema": prereg.FIXED_LAYOUT_SCHEMA,
            "height_reference": "floor datum to antenna center",
            "source": {"board_alias": "B", "reference_point": "PCB antenna center",
                       "height_m": 1.0, "orientation": "antenna edge faces north"},
            "receiver": {"board_alias": "A", "reference_point": "PCB antenna center",
                         "height_m": 1.0, "orientation": "antenna edge faces south"},
            "separation": {"distance_m": 2.0, "measurement_method": "tape measure",
                           "from_reference_point": "PCB antenna center",
                           "to_reference_point": "PCB antenna center",
                           "bearing_degrees": 0.0,
                           "bearing_convention": "clockwise_from_true_north_receiver_to_source"},
            "bearing_zero_axis": None,
            "cable_routing": {"source": "runs away from receiver", "receiver": "runs away from source"},
            "nearby_conductors": {"none_observed": True, "items": []},
            "placement_procedure": "Place both boards flat on marked antenna center points.",
            "fixation_method": "Tape down both stands before acquisition.",
        }

        with tempfile.TemporaryDirectory(prefix="gain-map-freeze-", dir=ROOT) as temp_name:
            root = Path(temp_name)
            preflight_path = root / "preflight.json"
            preflight_path.write_text("{}\n", encoding="utf-8")
            plan_dir = root / "experiment"
            plan_dir.mkdir()
            plan_path = plan_dir / "preregistration.json"
            try:
                with patch.object(prereg, "_validate_preflight",
                                  return_value=(preflight, bindings)):
                    plan = prereg.freeze(
                        plan_path, preflight_path, layout, seed=0x20261202,
                        now_utc=now)
                self.assertEqual(plan["result"], "NOT-RUN")
                self.assertEqual(plan["artifacts"]["receiver_target"]["map_receipt_sha256"],
                                 prereg._sha256(ROOT / "evidence/build/"
                                                "rawburst-bank32-gain-0.1.0-20261202-map.json"))
            finally:
                if plan_path.exists():
                    plan_path.chmod(0o600)

    def test_supported_field_names_and_hex_case_are_normalized(self):
        digest = "A" * 64
        self.assert_binding_passes({"elf_sha256": digest.lower()}, digest)
        self.assert_binding_passes({"target_elf_sha256": digest.lower()}, digest)
        self.assert_binding_passes({"elf_sha256": digest.lower(),
                                    "target_elf_sha256": digest}, digest)

    def test_wrong_missing_malformed_and_conflicting_hashes_fail(self):
        digest = "A" * 64
        wrong = "B" * 64
        for label, map_receipt, target in (
            ("wrong target ELF", {"elf_sha256": wrong}, digest),
            ("missing map hash", {}, digest),
            ("malformed map hash", {"elf_sha256": "not-a-digest"}, digest),
            ("null second alias", {"elf_sha256": digest,
                                   "target_elf_sha256": None}, digest),
            ("conflicting map aliases", {"elf_sha256": digest,
                                           "target_elf_sha256": wrong}, digest),
            ("malformed build hash", {"elf_sha256": digest}, "A" * 63),
            ("non-string build hash", {"elf_sha256": digest}, None),
        ):
            with self.subTest(label=label):
                self.assert_binding_rejected(map_receipt, target)

    def test_nonpassing_or_wrong_contract_map_receipts_fail_freezer_and_verifier(self):
        digest = "A" * 64
        valid: dict[str, object] = {
            "schema": "sdr8266-rawburst-bank-runtime-map/1",
            "claim_class": "TARGET-LAYOUT",
            "result": "PASS",
            "geometry_validation": {"result": "PASS"},
            "elf_sha256": digest,
        }
        for label, field, value in (
            ("schema", "schema", "other"),
            ("claim class", "claim_class", "DESCRIPTIVE"),
            ("map result", "result", "FAIL"),
            ("geometry result", "geometry_validation", {"result": "FAIL"}),
        ):
            with self.subTest(label=label):
                mutated = dict(valid)
                mutated[field] = value
                with self.assertRaises(ValueError):
                    prereg._validate_target_map_receipt(mutated, digest)
                with self.assertRaises(verifier.VerificationError):
                    verifier._verify_target_map_receipt(mutated, digest)


if __name__ == "__main__":
    unittest.main()

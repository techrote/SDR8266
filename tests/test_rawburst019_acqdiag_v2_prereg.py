from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import preregister_rawburst019_acqdiag_v2 as prereg  # noqa: E402


class Rawburst019AcqdiagV2PreregTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.now = datetime(2026, 12, 1, 5, 0, tzinfo=timezone.utc)
        self.identities = {alias: alias * 64 for alias in "ABC"}
        self.ports = {"A": "COM41", "B": "COM42", "C": "COM43"}
        self.evidence_root = self.root / prereg.PREFLIGHT_EVIDENCE_REL
        self.preflight_dir = self.evidence_root / "preflight-20261201T050000Z"
        self.preflight_dir.mkdir(parents=True)
        self._write_baseline()
        self._write_preflight(self.now)
        self._write_artifacts()
        self._write_implementation_files()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _write_json(self, path: Path, value: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")

    def _hash(self, path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest().upper()

    def _write_baseline(self) -> None:
        baseline = {
            "receivers": {
                "A": {"usb_identity_sha256": self.identities["A"]},
                "C": {"usb_identity_sha256": self.identities["C"]},
            },
            "source_profile": {"usb_identity_sha256": self.identities["B"]},
        }
        self._write_json(self.root / prereg.IDENTITY_BASELINE_REL, baseline)

    def _firmware(self, alias: str) -> dict:
        if alias == "A":
            return {
                "firmware": "sdr8266-rawburst", "version": "0.1.3",
                "chip": "ESP8266EX", "flash_bytes": 4_194_304,
                "cpu_mhz": 80, "map_safe": True, "radio": "off",
                "channel": 0, "rx_pll_offset_units": 0,
            }
        if alias == "C":
            return {
                "firmware": "sdr8266-rawburst", "version": "0.1.5",
                "chip": "ESP8266EX", "flash_bytes": 4_194_304,
                "cpu_mhz": 160, "map_safe": True, "radio": "off",
                "channel": 0, "rx_pll_offset_units": 0,
            }
        return {
            "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
            "chip": "ESP8266EX", "flash_bytes": 4_194_304,
            "cpu_mhz": 80, "radio": "off", "channel": 0,
            "center_mhz": 0, "tx_pll_offset_units": 0,
            "apwr_code": 32, "ask": 63,
            "manual_mode_off_readback": True, "pbus_teardown_ok": True,
            "tx_clock_disable_issued": True,
            "tone_gate_off_readback": True, "tx_clock_readback": False,
            "wifi_off_readback": True, "shutdown_checks_passed": True,
            "capabilities": "fixed-toneburst,rawburst-window,fixed-ook-frame",
        }

    def _write_preflight(self, created: datetime) -> None:
        timestamp = created.isoformat()
        for alias in "ABC":
            receipt = {
                "created_utc": timestamp,
                "claim_class": "PHYSICAL-STATUS-ONLY",
                "device_alias": f"Board {alias}",
                "port": self.ports[alias],
                "usb_identity_sha256": self.identities[alias],
                "result": "PASS",
                "capture_started": False,
                "rf_stimulus_used": False,
                "radio_off_verified_at_collection_end": True,
                "preflight_safe_off": {
                    "result": "PASS", "radio_off_verified": True,
                },
                "host_serial": {
                    "baud": 115200 if alias != "C" else 460800,
                    "format": "8N1",
                },
                "firmware": self._firmware(alias),
            }
            if alias == "B":
                receipt.update({
                    "action": "status", "radio_off_verified": True,
                    "shutdown_checks_passed": True,
                })
            self._write_json(self.preflight_dir / f"board-{alias.lower()}.json", receipt)

        collection = {
            "schema": prereg.PREFLIGHT_SCHEMA,
            "created_utc": timestamp,
            "result": "PASS",
            "preflight_profiles_passed": True,
            "all_devices_radio_off_verified": True,
            "failures": {}, "safe_off_failures": {}, "safe_off_interruptions": [],
            "selected_ports": self.ports,
            "usb_identity_sha256_by_alias": self.identities,
            "enumerated_ch340_ports": [*self.ports.values(), "COM99"],
            "receipts": {alias: f"board-{alias.lower()}.json" for alias in "ABC"},
        }
        self._write_json(self.preflight_dir / "collection.json", collection)

    def _write_artifact(self, image_rel: Path, receipt_rel: Path, specimen: str,
                        *, schema: str | None = None) -> None:
        image = self.root / image_rel
        image.parent.mkdir(parents=True, exist_ok=True)
        image.write_bytes(("image:" + specimen).encode("ascii"))
        receipt = {
            "result": "PASS", "schema": schema,
            "specimen": specimen,
            "bytes": image.stat().st_size,
            "sha256": self._hash(image),
            "image_header_and_checksum": "PASS",
        }
        if specimen == "rx-rawburst-raw32-prepare-go-0.1.9":
            receipt.update({
                "image_file": image.name,
                "source_file": "specimens/rawburst019/src/main.cpp",
                "platformio_file": "specimens/rawburst019/platformio.ini",
                "elf_file": "specimens/rawburst019/.pio/build/rawburst019080raw32/firmware.elf",
                "settings": {
                    "board_profile": "esp12e", "cpu_hz": "80000000L",
                    "runtime_serial_baud": "115200", "runtime_serial_format": "8N1",
                    "raw32_prepare_go": True, "raw32_encoding": "raw32-le-u32",
                    "max_samples": prereg.SAMPLE_COUNT, "ready_lease_ms": 1500,
                },
            })
        else:
            receipt["firmware_file"] = image.name
        self._write_json(self.root / receipt_rel, receipt)

    def _write_artifacts(self) -> None:
        source = self.root / "specimens/rawburst019/src/main.cpp"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("// target source fixture\n", encoding="utf-8", newline="\n")
        platformio = self.root / "specimens/rawburst019/platformio.ini"
        platformio.write_text("[env:test]\n", encoding="utf-8", newline="\n")
        elf_rel = Path("specimens/rawburst019/.pio/build/rawburst019080raw32/firmware.elf")
        elf = self.root / elf_rel
        elf.parent.mkdir(parents=True, exist_ok=True)
        elf.write_bytes(b"target-elf")

        target_image = self.root / prereg.TARGET_IMAGE
        target_image.parent.mkdir(parents=True, exist_ok=True)
        target_image.write_bytes(b"target-image")
        map_rel = prereg.MAP_RECEIPT
        map_value = {"result": "PASS", "elf_sha256": self._hash(elf)}
        map_path = self.root / map_rel
        self._write_json(map_path, map_value)
        target_receipt = {
            "result": "PASS", "schema": "sdr8266-rawburst019-build-receipt/1",
            "specimen": "rx-rawburst-raw32-prepare-go-0.1.9",
            "bytes": target_image.stat().st_size,
            "sha256": self._hash(target_image),
            "image_file": prereg.TARGET_IMAGE.as_posix(),
            "image_header_and_checksum": "PASS",
            "source_file": "specimens/rawburst019/src/main.cpp",
            "source_sha256": self._hash(source),
            "platformio_file": "specimens/rawburst019/platformio.ini",
            "platformio_sha256": self._hash(platformio),
            "elf_file": elf_rel.as_posix(), "elf_sha256": self._hash(elf),
            "linked_map_receipt_sha256": self._hash(map_path),
            "linked_map_result": "PASS",
            "settings": {
                "board_profile": "esp12e", "cpu_hz": "80000000L",
                "runtime_serial_baud": "115200", "runtime_serial_format": "8N1",
                "raw32_prepare_go": True, "raw32_encoding": "raw32-le-u32",
                "max_samples": prereg.SAMPLE_COUNT, "ready_lease_ms": 1500,
            },
        }
        self._write_json(self.root / prereg.TARGET_RECEIPT, target_receipt)
        self._write_artifact(
            prereg.RESTORE_A_IMAGE, prereg.RESTORE_A_RECEIPT,
            "rx-rawburst-0.1.3")
        self._write_artifact(
            prereg.RESTORE_C_IMAGE, prereg.RESTORE_C_RECEIPT,
            "rx-rawburst-460800-0.1.5")

    def _write_implementation_files(self) -> None:
        for relative in prereg.IMPLEMENTATION_FILES:
            path = self.root / relative
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(f"// {relative}\n", encoding="utf-8", newline="\n")

    def _build_plan(self) -> dict:
        return prereg.build_plan(
            self.preflight_dir, now_utc=self.now, repo_root=self.root)

    def test_schedule_is_fixed_balanced_and_counterbalanced(self) -> None:
        first = prereg.expected_schedule()
        self.assertEqual(first, prereg.expected_schedule())
        prereg.validate_schedule(first)
        self.assertEqual(
            [(row["pair_id"], row["source_mode"]) for row in first],
            [
                ("A-P1", "bounded-active"), ("A-P1", "source-off"),
                ("C-P1", "source-off"), ("C-P1", "bounded-active"),
                ("C-P2", "bounded-active"), ("C-P2", "source-off"),
                ("A-P2", "source-off"), ("A-P2", "bounded-active"),
            ],
        )
        changed = copy.deepcopy(first)
        changed[0]["receiver_pll_offset_units"] = 12
        with self.assertRaisesRegex(ValueError, "fixed counterbalanced"):
            prereg.validate_schedule(changed)

    def test_plan_freezes_pairwise_thresholds_without_receiver_averaging(self) -> None:
        plan = self._build_plan()
        gates = plan["fixed_analysis"]["content"]
        self.assertEqual(gates["control_rms_floor"], 0.001)
        self.assertEqual(gates["minimum_active_to_off_rms_ratio"], 3.0)
        self.assertEqual(gates["per_receiver_pass"], "both matched pairs pass after valid controls")
        self.assertTrue(gates["no_cross_receiver_averaging"])
        self.assertEqual(plan["source_profile"]["commanded_gate_pulse_ms"], 30)
        self.assertEqual(plan["source_profile"]["sdk_timer_gate_deadline_ms"], 100)
        self.assertIn("software fallback", plan["source_profile"]["duration_scope"])
        self.assertNotIn("maximum_event_duration_ms", plan["source_profile"])
        source_gate = plan["fixed_analysis"]["source_state_validation"]
        self.assertEqual(source_gate["commanded_gate_pulse_ms"], 30)
        self.assertEqual(source_gate["sdk_timer_gate_deadline_ms"], 100)
        self.assertEqual(plan["receiver_profiles_during_run"]["A"]["version"], "0.1.9")
        self.assertEqual(plan["receiver_profiles_during_run"]["C"]["version"], "0.1.9")
        self.assertEqual(plan["artifacts"]["restore_A"]["image_sha256"], self._hash(
            self.root / prereg.RESTORE_A_IMAGE))
        self.assertEqual(plan["artifacts"]["restore_C"]["image_sha256"], self._hash(
            self.root / prereg.RESTORE_C_IMAGE))

    def test_stale_0346_preflight_is_rejected_by_age(self) -> None:
        stale = datetime(2026, 12, 1, 3, 46, 24, tzinfo=timezone.utc)
        self._write_preflight(stale)
        with self.assertRaisesRegex(ValueError, "no more than 30 minutes old"):
            prereg.load_preflight(
                self.preflight_dir, now_utc=self.now, repo_root=self.root)

    def test_old_v1_preflight_path_is_rejected_even_if_timestamp_is_new(self) -> None:
        old_tree = self.root / "evidence/physical/rawburst-0.1.9-acqdiag-20261201"
        old_dir = old_tree / "preflight-20261201T045900Z"
        old_dir.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "new path inside the v2 evidence tree"):
            prereg.load_preflight(old_dir, now_utc=self.now, repo_root=self.root)

    def test_identity_and_profile_mismatches_are_rejected(self) -> None:
        board_b = self.preflight_dir / "board-b.json"
        receipt = json.loads(board_b.read_text(encoding="utf-8"))
        receipt["usb_identity_sha256"] = "F" * 64
        self._write_json(board_b, receipt)
        with self.assertRaisesRegex(ValueError, "identity differs from its collection"):
            prereg.load_preflight(self.preflight_dir, now_utc=self.now, repo_root=self.root)

        self._write_preflight(self.now)
        board_c = self.preflight_dir / "board-c.json"
        receipt = json.loads(board_c.read_text(encoding="utf-8"))
        receipt["firmware"]["chip"] = "ESP32-S3"
        self._write_json(board_c, receipt)
        with self.assertRaisesRegex(ValueError, "Board C must be centered/off"):
            prereg.load_preflight(self.preflight_dir, now_utc=self.now, repo_root=self.root)

    def test_preflight_collection_sidecar_identity_tamper_is_rejected(self) -> None:
        collection_path = self.preflight_dir / "collection.json"
        collection = json.loads(collection_path.read_text(encoding="utf-8"))
        collection["selected_ports"]["A"] = "COM77"
        self._write_json(collection_path, collection)
        with self.assertRaisesRegex(ValueError, "preflight must bind three distinct"):
            prereg.load_preflight(self.preflight_dir, now_utc=self.now, repo_root=self.root)

    def test_build_image_tamper_is_rejected_against_receipt_hash(self) -> None:
        image = self.root / prereg.TARGET_IMAGE
        image.write_bytes(b"tampered target image")
        with self.assertRaisesRegex(ValueError, "does not bind the exact"):
            self._build_plan()

    def test_target_build_receipt_accepts_exact_repository_relative_image_path(self) -> None:
        plan = self._build_plan()
        self.assertEqual(
            plan["artifacts"]["rawburst019_target"]["image_file"],
            prereg.TARGET_IMAGE.as_posix())

    def test_target_build_receipt_rejects_a_different_image_path(self) -> None:
        receipt_path = self.root / prereg.TARGET_RECEIPT
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["image_file"] = "dist/other-image.bin"
        self._write_json(receipt_path, receipt)
        with self.assertRaisesRegex(ValueError, "image name differs"):
            self._build_plan()

    def test_implementation_hash_manifest_includes_all_v2_executors_and_generator(self) -> None:
        plan = self._build_plan()
        hashes = plan["implementation_file_sha256"]
        required = {
            "tools/preregister_rawburst019_acqdiag_v2.py",
            "tools/rawburst019_acqdiag_v2_common.py",
            "tools/install_rawburst019_acqdiag_v2.py",
            "tools/run_rawburst019_acqdiag_v2.py",
            "tools/analyze_rawburst019_acqdiag_v2.py",
            "tools/restore_rawburst019_acqdiag_v2.py",
            "tools/verify_rawburst019_acqdiag_v2.py",
            "python/sdr8266/rawburst019_acqdiag_v2.py",
        }
        self.assertTrue(required.issubset(hashes))
        self.assertTrue(all(len(value) == 64 for value in hashes.values()))

    def test_plan_validation_rechecks_sources_preflight_artifacts_and_output_path(self) -> None:
        plan = self._build_plan()
        output = self.root / plan["outputs"]["preregistration"]
        written = prereg.write_plan(
            output, self.preflight_dir, now_utc=self.now, repo_root=self.root)
        ports, identities = prereg.validate_plan(
            output, written, repo_root=self.root)
        self.assertEqual(ports, self.ports)
        self.assertEqual(identities, self.identities)

        board_a = self.preflight_dir / "board-a.json"
        tampered = json.loads(board_a.read_text(encoding="utf-8"))
        tampered["scope"] = "tampered after freeze"
        self._write_json(board_a, tampered)
        with self.assertRaisesRegex(ValueError, "differs from current preflight"):
            prereg.validate_plan(output, written, repo_root=self.root)

    def test_plan_generated_without_explicit_time_revalidates_at_its_frozen_time(self) -> None:
        recent = datetime.now(timezone.utc)
        self._write_preflight(recent)
        plan = prereg.build_plan(self.preflight_dir, repo_root=self.root)
        output = self.root / plan["outputs"]["preregistration"]
        written = prereg.write_plan(output, self.preflight_dir, repo_root=self.root)
        ports, identities = prereg.validate_plan(output, written, repo_root=self.root)
        self.assertEqual(ports, self.ports)
        self.assertEqual(identities, self.identities)

    def test_live_validation_rechecks_each_fingerprint_through_a_stub(self) -> None:
        plan = self._build_plan()
        output = self.root / plan["outputs"]["preregistration"]
        written = prereg.write_plan(
            output, self.preflight_dir, now_utc=self.now, repo_root=self.root)
        # Stub the live USB inventory call: this proves all aliases are checked
        # without enumerating or opening any real endpoint during the test.
        with patch("sdr8266.serialbench.validate_candidate_fingerprint") as check:
            ports, identities = prereg.validate_plan(
                output, written, live=True, repo_root=self.root)
        self.assertEqual(ports, self.ports)
        self.assertEqual(identities, self.identities)
        self.assertEqual(check.call_args_list, [
            call(self.ports[alias], self.identities[alias]) for alias in "ABC"
        ])

    def test_output_path_must_be_unique_and_repository_confined(self) -> None:
        outside = self.root.parent / "outside-prereg.json"
        with self.assertRaisesRegex(ValueError, "inside the repository"):
            prereg.write_plan(outside, self.preflight_dir,
                              now_utc=self.now, repo_root=self.root)
        wrong_inside = self.root / "evidence/other/preregistration.json"
        with self.assertRaisesRegex(ValueError, "unique preregistration path"):
            prereg.write_plan(wrong_inside, self.preflight_dir,
                              now_utc=self.now, repo_root=self.root)


if __name__ == "__main__":
    unittest.main()

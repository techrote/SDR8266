from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "tools"))

import install_rawburst018_prefill_receivers as install_workflow
import preregister_rawburst018_prefill_screen as prereg_workflow
import restore_rawburst018_prefill_receivers as restore_workflow
import run_rawburst018_prefill_screen as run_workflow
from sdr8266.rawburst018_analysis import (
    REQUIRED_BUILD_FLAGS, REQUIRED_IMPLEMENTATION_FILES,
    TARGET_PLATFORMIO_FILE, TARGET_SOURCE_FILE,
)


IDENTITIES = {"A": "A" * 64, "B": "B" * 64, "C": "C" * 64}
PORTS = {"A": "COM21", "B": "COM24", "C": "COM12"}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _canonical_sha(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return hashlib.sha256(text.replace("\r\n", "\n").replace("\r", "\n")
                          .encode("utf-8")).hexdigest().upper()


def _schedule() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for block in range(1, 5):
        cells = [(alias, prefill) for alias in ("A", "C")
                 for prefill in ("0x5AA", "0xA55")]
        # Alternate pair order within each block while keeping the pair members
        # adjacent, as required by the frozen runner contract.
        for cell_index, (alias, prefill) in enumerate(cells):
            pair_order = ("on-first" if (block + cell_index) % 2
                          else "off-first")
            modes = (["bounded-active", "source-off"] if pair_order == "on-first"
                     else ["source-off", "bounded-active"])
            pair_id = f"B{block}-{alias}-{prefill}"
            for mode in modes:
                rows.append({
                    "sequence": len(rows) + 1,
                    "block": block,
                    "receiver_alias": alias,
                    "prefill": prefill,
                    "source_mode": mode,
                    "pair_id": pair_id,
                    "pair_order": pair_order,
                })
    return rows


class Rawburst018WorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(
            dir=ROOT, prefix=".rawburst018-workflow-test-")
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _write_json(self, path: Path, value: object) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8", newline="\n")
        return path

    def _artifact(self, name: str, image_bytes: bytes,
                  map_sha256: str | None = None) -> dict[str, object]:
        image_path = self.root / "artifacts" / f"{name}.bin"
        image_path.parent.mkdir(parents=True, exist_ok=True)
        image_path.write_bytes(image_bytes)
        image_hash = _sha(image_path)
        receipt: dict[str, object] = {
            "result": "PASS", "sha256": image_hash,
            "image_header_and_checksum": "PASS", "bytes": len(image_bytes),
        }
        settings = {"cpu_hz": "80000000L", "runtime_serial_baud": "115200"}
        if name == "target":
            receipt.update({
                "specimen": "rx-rawburst-raw32-prefill-0.1.8",
                "source_file": TARGET_SOURCE_FILE,
                "source_sha256": _canonical_sha(ROOT / TARGET_SOURCE_FILE),
                "platformio_file": TARGET_PLATFORMIO_FILE,
                "platformio_sha256": _canonical_sha(ROOT / TARGET_PLATFORMIO_FILE),
                "build_flags": list(REQUIRED_BUILD_FLAGS),
                "elf_sha256": "E" * 64,
                "linked_map_receipt_sha256": map_sha256,
                "settings": {
                    **settings, "max_samples": 2048,
                    "raw32_encoding": "raw32-le-u32",
                    "prefill_readback_words": 2048,
                },
            })
        receipt_path = self._write_json(image_path.with_suffix(".json"), receipt)
        return {
            "image_file": image_path.relative_to(ROOT).as_posix(),
            "image_sha256": image_hash,
            "image_bytes": len(image_bytes),
            "receipt_file": receipt_path.relative_to(ROOT).as_posix(),
            "receipt_sha256": _sha(receipt_path),
            "settings": settings,
        }

    def _preflight(self, alias: str) -> dict[str, str]:
        path = self._write_json(
            self.root / "preflight" / f"board-{alias.lower()}.json",
            {"device_alias": f"Board {alias}", "port": PORTS[alias],
             "usb_identity_sha256": IDENTITIES[alias], "result": "PASS",
             "radio_off_verified_at_collection_end": True})
        return {"file": path.relative_to(ROOT).as_posix(), "sha256": _sha(path)}

    def _plan(self) -> dict[str, object]:
        preflights = {alias: self._preflight(alias) for alias in "ABC"}
        collection_path = self._write_json(
            self.root / "preflight" / "collection.json",
            {"result": "PASS", "all_devices_radio_off_verified": True,
             "preflight_profiles_passed": True,
             "selected_ports": PORTS,
             "usb_identity_sha256_by_alias": IDENTITIES})
        map_path = self._write_json(
            self.root / "map" / "raw32-map.json",
            {"result": "PASS", "elf_sha256": "E" * 64})
        map_hash = _sha(map_path)
        artifacts = {
            "rawburst018_target": self._artifact("target", b"target-image", map_hash),
            "restore_A": self._artifact("restore-a", b"restore-a-image"),
            "restore_C": self._artifact("restore-c", b"restore-c-image"),
        }
        return {
            "schema": "sdr8266-rawburst018-prefill-preregistration/1",
            "result": "NOT-RUN",
            "receivers": {
                alias: {"port_at_preflight": PORTS[alias],
                        "usb_identity_sha256": IDENTITIES[alias]}
                for alias in ("A", "C")
            },
            "source_profile": {"port_at_preflight": PORTS["B"],
                               "usb_identity_sha256": IDENTITIES["B"]},
            "implementation_file_sha256": {
                relative: _canonical_sha(ROOT / relative)
                for relative in REQUIRED_IMPLEMENTATION_FILES},
            "preflight_receipts": preflights,
            "preflight_collection_receipt": {
                "file": collection_path.relative_to(ROOT).as_posix(),
                "sha256": _sha(collection_path)},
            "artifacts": artifacts,
            "raw32_map_receipt": {
                "file": map_path.relative_to(ROOT).as_posix(),
                "sha256": _sha(map_path)},
            "target_image_sha256": artifacts["rawburst018_target"]["image_sha256"],
            "receiver_profiles_before_install": {
                "A": {"version": "0.1.3", "cpu_mhz": 80, "baud": 115200},
                "C": {"version": "0.1.5", "cpu_mhz": 160, "baud": 460800},
            },
            "schedule": _schedule(),
        }

    def _assert_install_rejected_before_hardware(
            self, plan: dict[str, object], case_name: str) -> None:
        plan_path = self._write_json(self.root / f"{case_name}.json", plan)
        output_path = self.root / f"{case_name}-installation.json"
        with (
            patch.object(install_workflow, "validate_candidate_fingerprint") as fingerprint,
            patch.object(install_workflow, "_install_image") as flash,
            patch.object(install_workflow, "_receiver_status") as receiver_status,
            patch.object(install_workflow, "_source_status") as source_status,
            patch.object(install_workflow, "_safe_final") as safe_final,
        ):
            with self.assertRaises(ValueError):
                install_workflow.install(plan_path, output_path)
        flash.assert_not_called()
        receiver_status.assert_not_called()
        source_status.assert_not_called()
        safe_final.assert_not_called()
        self.assertFalse(output_path.exists())

    def test_valid_factorial_schedule_is_accepted(self) -> None:
        self.assertEqual(len(run_workflow._validate_schedule(_schedule())), 32)

    def test_preregistered_schedule_is_deterministic_and_counterbalanced(self) -> None:
        first = prereg_workflow._schedule()
        self.assertEqual(first, prereg_workflow._schedule())
        self.assertEqual(len(first), 32)
        for block in range(1, 5):
            selected = [row for row in first if row["block"] == block]
            self.assertEqual(
                {(row["receiver_alias"], row["prefill"]) for row in selected},
                {(alias, pattern) for alias in ("A", "C")
                 for pattern in ("0x5AA", "0xA55")})
            orders = [next(row["pair_order"] for row in selected
                           if row["pair_id"] == f"B{block}-{alias}-{pattern}")
                      for alias in ("A", "C") for pattern in ("0x5AA", "0xA55")]
            self.assertEqual(orders.count("off-first"), 2)
            self.assertEqual(orders.count("on-first"), 2)
        for pair_id in {row["pair_id"] for row in first}:
            rows = [row for row in first if row["pair_id"] == pair_id]
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[1]["sequence"], rows[0]["sequence"] + 1)

    def test_complete_install_preregistration_passes_file_gates_without_status_io(self) -> None:
        plan = self._plan()
        path = self._write_json(self.root / "valid-plan.json", plan)
        with patch.object(install_workflow, "validate_candidate_fingerprint") as fingerprint:
            identities = install_workflow._validate_preregistration(path, plan)
        self.assertEqual(identities, IDENTITIES)
        self.assertEqual(fingerprint.call_count, 3)

    def test_schedule_rejects_a_missing_receiver_prefill_cell(self) -> None:
        schedule = _schedule()
        for row in schedule:
            if row["block"] == 1 and row["receiver_alias"] == "A" and row["prefill"] == "0x5AA":
                row["receiver_alias"] = "C"
                row["pair_id"] = "B1-C-0x5AA"
        with self.assertRaisesRegex(ValueError, "each receiver/prefill cell exactly once"):
            run_workflow._validate_schedule(schedule)

    def test_schedule_rejects_a_duplicate_receiver_prefill_cell(self) -> None:
        schedule = _schedule()
        # Duplicate one row's cell while retaining all four distinct cells in
        # the block. The canonical pair ID check must reject the crossed row.
        row = next(row for row in schedule
                   if row["block"] == 1 and row["receiver_alias"] == "A" and
                   row["prefill"] == "0x5AA" and row["source_mode"] == "source-off")
        row["receiver_alias"] = "C"
        with self.assertRaisesRegex(ValueError, "pair ID does not bind"):
            run_workflow._validate_schedule(schedule)

    def test_schedule_rejects_malformed_pair_id(self) -> None:
        schedule = _schedule()
        schedule[0]["pair_id"] = "B1-A-wrong-pattern"
        with self.assertRaisesRegex(ValueError, "pair ID does not bind"):
            run_workflow._validate_schedule(schedule)

    def test_install_requires_both_restore_artifacts_before_hardware(self) -> None:
        for missing in ("restore_A", "restore_C"):
            with self.subTest(missing=missing):
                plan = self._plan()
                del plan["artifacts"][missing]
                self._assert_install_rejected_before_hardware(plan, f"missing-{missing}")

    def test_install_requires_every_board_preflight_before_hardware(self) -> None:
        for missing in "ABC":
            with self.subTest(missing=missing):
                plan = self._plan()
                del plan["preflight_receipts"][missing]
                self._assert_install_rejected_before_hardware(
                    plan, f"missing-preflight-{missing}")

    def test_install_requires_collection_preflight_before_hardware(self) -> None:
        plan = self._plan()
        del plan["preflight_collection_receipt"]
        self._assert_install_rejected_before_hardware(plan, "missing-collection-preflight")

    def test_install_requires_complete_implementation_hash_set_before_hardware(self) -> None:
        plan = self._plan()
        del plan["implementation_file_sha256"][TARGET_SOURCE_FILE]
        self._assert_install_rejected_before_hardware(plan, "missing-target-source-hash")

    def test_install_rejects_external_paths_before_hardware(self) -> None:
        plan_path = self._write_json(self.root / "install-path-plan.json", self._plan())
        with tempfile.TemporaryDirectory(
                dir=ROOT.parent, prefix=".sdr8266-rawburst018-external-") as outside:
            outside_root = Path(outside)
            outside_plan = self._write_json(outside_root / "plan.json", {})
            for preregistration, output in (
                    (outside_plan, self.root / "outside-plan-installation.json"),
                    (plan_path, outside_root / "installation.json")):
                with self.subTest(preregistration=preregistration, output=output):
                    with (
                        patch.object(install_workflow, "validate_candidate_fingerprint") as fingerprint,
                        patch.object(install_workflow, "_install_image") as flash,
                        patch.object(install_workflow, "_receiver_status") as receiver_status,
                        patch.object(install_workflow, "_source_status") as source_status,
                        patch.object(install_workflow, "_safe_final") as safe_final,
                    ):
                        with self.assertRaisesRegex(ValueError, "inside the repository"):
                            install_workflow.install(preregistration, output)
                    fingerprint.assert_not_called()
                    flash.assert_not_called()
                    receiver_status.assert_not_called()
                    source_status.assert_not_called()
                    safe_final.assert_not_called()
                    self.assertFalse(output.exists())

    def test_run_rejects_external_paths_before_hardware_or_output_creation(self) -> None:
        plan_path = self._write_json(self.root / "run-path-plan.json", {})
        install_path = self._write_json(self.root / "run-path-installation.json", {})
        with tempfile.TemporaryDirectory(
                dir=ROOT.parent, prefix=".sdr8266-rawburst018-external-") as outside:
            outside_root = Path(outside)
            outside_plan = self._write_json(outside_root / "plan.json", {})
            outside_install = self._write_json(outside_root / "installation.json", {})
            cases = (
                (outside_plan, install_path, self.root / "run-from-outside-plan"),
                (plan_path, outside_install, self.root / "run-from-outside-install"),
                (plan_path, install_path, outside_root / "run-output"),
            )
            for preregistration, installation, output_dir in cases:
                with self.subTest(preregistration=preregistration,
                                  installation=installation, output_dir=output_dir):
                    with (
                        patch.object(run_workflow, "validate_candidate_fingerprint") as fingerprint,
                        patch.object(run_workflow, "capture_raw32_018_port") as capture,
                        patch.object(run_workflow, "_receiver_status") as receiver_status,
                        patch.object(run_workflow, "_source_status") as source_status,
                        patch.object(run_workflow, "_safe_final") as safe_final,
                    ):
                        with self.assertRaisesRegex(ValueError, "inside the repository"):
                            run_workflow.run(preregistration, installation, output_dir)
                    fingerprint.assert_not_called()
                    capture.assert_not_called()
                    receiver_status.assert_not_called()
                    source_status.assert_not_called()
                    safe_final.assert_not_called()
                    self.assertFalse(output_dir.exists())

    def test_restore_rejects_external_paths_before_hardware(self) -> None:
        preregistration = self._write_json(self.root / "restore-path-plan.json", {})
        installation = self._write_json(self.root / "restore-path-installation.json", {})
        run_order = self._write_json(self.root / "restore-path-run-order.json", {})
        with tempfile.TemporaryDirectory(
                dir=ROOT.parent, prefix=".sdr8266-rawburst018-external-") as outside:
            outside_root = Path(outside)
            outside_plan = self._write_json(outside_root / "plan.json", {})
            outside_install = self._write_json(outside_root / "installation.json", {})
            outside_run_order = self._write_json(outside_root / "run-order.json", {})
            cases = (
                (outside_plan, installation, run_order,
                 self.root / "restore-from-outside-plan.json"),
                (preregistration, outside_install, run_order,
                 self.root / "restore-from-outside-install.json"),
                (preregistration, installation, outside_run_order,
                 self.root / "restore-from-outside-run-order.json"),
                (preregistration, installation, run_order,
                 outside_root / "restoration.json"),
            )
            for plan_path, install_path, order_path, output in cases:
                with self.subTest(plan=plan_path, installation=install_path,
                                  run_order=order_path, output=output):
                    with (
                        patch.object(restore_workflow, "validate_candidate_fingerprint") as fingerprint,
                        patch.object(restore_workflow, "_install_image") as flash,
                        patch.object(restore_workflow, "_receiver_status") as receiver_status,
                        patch.object(restore_workflow, "_safe_final") as safe_final,
                    ):
                        with self.assertRaisesRegex(ValueError, "inside the repository"):
                            restore_workflow.restore(plan_path, install_path,
                                                     order_path, output)
                    fingerprint.assert_not_called()
                    flash.assert_not_called()
                    receiver_status.assert_not_called()
                    safe_final.assert_not_called()
                    self.assertFalse(output.exists())

    def test_restore_continues_to_identified_receiver_when_other_board_is_missing(self) -> None:
        plan = self._plan()
        plan_path = self._write_json(self.root / "recovery-plan.json", plan)
        target = plan["artifacts"]["rawburst018_target"]
        installation_path = self._write_json(
            self.root / "recovery-installation.json",
            {"schema": "sdr8266-rawburst018-prefill-installation/1",
             "result": "PASS", "preregistration_sha256": _sha(plan_path),
             "ports": PORTS, "usb_identity_sha256_by_alias": IDENTITIES,
             "target_image_sha256": target["image_sha256"]})
        output = self.root / "recovery-restoration.json"

        def post_restore_status(alias: str, port: str, identity: str, *,
                                version: str, baud: int) -> dict[str, object]:
            return {
                "result": "PASS", "device_alias": f"Board {alias}",
                "port": port, "usb_identity_sha256": identity,
                "host_baud": baud, "radio_off_verified": True,
                "firmware": {
                    "version": version,
                    "cpu_mhz": 80 if alias == "A" else 160,
                    "channel": 0, "rx_pll_offset_units": 0,
                    "map_safe": True, "radio": "off",
                },
            }

        def flash(port: str, artifact: dict[str, object], identity: str) -> dict[str, object]:
            return {
                "image_sha256": artifact["image_sha256"],
                "readback_sha256": artifact["image_sha256"],
                "readback_bytes": artifact["image_bytes"], "write_verify": "PASS",
            }

        final_status = {
            "A": {"result": "FAIL", "device_alias": "Board A", "port": PORTS["A"],
                  "usb_identity_sha256": IDENTITIES["A"],
                  "radio_off_verified": False, "firmware": {}},
            "C": {**post_restore_status("C", PORTS["C"], IDENTITIES["C"],
                                        version="0.1.5", baud=460800),
                  "firmware": {"chip": "ESP8266EX", "flash_bytes": 4_194_304,
                               "radio": "off", "channel": 0,
                               "rx_pll_offset_units": 0, "version": "0.1.5",
                               "cpu_mhz": 160},
                  "host_baud": 460800},
            "B": {"result": "PASS", "device_alias": "Board B", "port": PORTS["B"],
                  "usb_identity_sha256": IDENTITIES["B"], "radio_off_verified": True,
                  "firmware": {"radio": "off"}},
        }
        with (
            patch.object(restore_workflow, "validate_candidate_fingerprint",
                         side_effect=lambda port, identity: (_ for _ in ()).throw(
                             RuntimeError("Board A not enumerated")) if port == PORTS["A"] else None) as fingerprint,
            patch.object(restore_workflow, "_install_image", side_effect=flash) as install_image,
            patch.object(restore_workflow, "_receiver_status", side_effect=post_restore_status),
            patch.object(restore_workflow, "_safe_final", return_value=final_status) as safe_final,
        ):
            receipt = restore_workflow.restore(
                plan_path, installation_path, None, output)

        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual([step["board_alias"] for step in receipt["steps"]], ["A", "C"])
        self.assertEqual(receipt["steps"][0]["result"], "FAIL")
        self.assertEqual(receipt["steps"][1]["result"], "PASS")
        self.assertEqual(install_image.call_count, 1)
        self.assertTrue(output.is_file())
        safe_final.assert_called_once_with(PORTS, IDENTITIES)

    def test_restore_without_run_order_is_marked_unverified(self) -> None:
        plan = self._plan()
        plan_path = self._write_json(self.root / "unverified-plan.json", plan)
        target = plan["artifacts"]["rawburst018_target"]
        installation_path = self._write_json(
            self.root / "unverified-installation.json",
            {"schema": "sdr8266-rawburst018-prefill-installation/1",
             "result": "PASS", "preregistration_sha256": _sha(plan_path),
             "ports": PORTS, "usb_identity_sha256_by_alias": IDENTITIES,
             "target_image_sha256": target["image_sha256"]})
        output = self.root / "unverified-restoration.json"

        def post_restore_status(alias: str, port: str, identity: str, *,
                                version: str, baud: int) -> dict[str, object]:
            return {
                "result": "PASS", "device_alias": f"Board {alias}",
                "port": port, "usb_identity_sha256": identity,
                "host_baud": baud, "radio_off_verified": True,
                "firmware": {"version": version,
                             "cpu_mhz": 80 if alias == "A" else 160,
                             "channel": 0, "rx_pll_offset_units": 0,
                             "map_safe": True, "radio": "off"},
            }

        def flash(port: str, artifact: dict[str, object], identity: str) -> dict[str, object]:
            return {"image_sha256": artifact["image_sha256"],
                    "readback_sha256": artifact["image_sha256"],
                    "readback_bytes": artifact["image_bytes"], "write_verify": "PASS"}

        def final_board(alias: str, version: str, cpu: int, baud: int) -> dict[str, object]:
            return {"result": "PASS", "device_alias": f"Board {alias}",
                    "port": PORTS[alias], "usb_identity_sha256": IDENTITIES[alias],
                    "host_baud": baud, "radio_off_verified": True,
                    "firmware": {"chip": "ESP8266EX", "flash_bytes": 4_194_304,
                                 "radio": "off", "version": version,
                                 "cpu_mhz": cpu, "channel": 0,
                                 "rx_pll_offset_units": 0}}

        final = {"A": final_board("A", "0.1.3", 80, 115200),
                 "C": final_board("C", "0.1.5", 160, 460800),
                 "B": {"result": "PASS", "device_alias": "Board B",
                       "port": PORTS["B"], "usb_identity_sha256": IDENTITIES["B"],
                       "radio_off_verified": True, "firmware": {"radio": "off"}}}
        with (
            patch.object(restore_workflow, "validate_candidate_fingerprint"),
            patch.object(restore_workflow, "_install_image", side_effect=flash),
            patch.object(restore_workflow, "_receiver_status", side_effect=post_restore_status),
            patch.object(restore_workflow, "_safe_final", return_value=final),
        ):
            receipt = restore_workflow.restore(
                plan_path, installation_path, None, output)
        self.assertEqual(receipt["result"], "RESTORED-UNVERIFIED")
        self.assertEqual(receipt["restoration_mode"], "recovery-without-complete-run-order")


if __name__ == "__main__":
    unittest.main()

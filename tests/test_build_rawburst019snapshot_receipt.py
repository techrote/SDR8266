from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import build_rawburst019snapshot_receipt as builder  # noqa: E402


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def map_value(elf: Path) -> dict[str, object]:
    return {
        "capture_base": "0x3FFE8000", "capture_bytes": 8192,
        "capture_samples": 2048, "claim_class": "TARGET-LAYOUT",
        "created_utc": "2026-12-02T00:00:00+00:00",
        "elf_file": "specimens/rawburst019snapshot/.pio/build/"
                    "rawburst019snapshot080raw32/firmware.elf",
        "elf_sha256": sha256(elf), "guard_bytes": 64, "guard_words": 16,
        "issues": [], "mission": "SDR8266-RX-001", "result": "PASS",
        "checks": {
            "bss_starts_after_capture_and_guard": True,
            "capture_is_at_data_start": True,
            "capture_object_size_exact": True,
            "heap_follows_bss": True,
            "saved_copy_aligned": True,
            "saved_copy_size_exact": True,
            "saved_copy_within_bss": True,
        },
        "scope": "Linked ELF placement only; does not prove runtime DMA behavior or physical capture safety.",
    }


class SnapshotBuildReceiptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="sdr8266-snapshot-build-test-")
        self.root = Path(self.temp.name) / "repo"
        self.specimen = self.root / "specimens" / "rawburst019snapshot"
        self.build_dir = (self.specimen / ".pio" / "build" /
                          "rawburst019snapshot080raw32")
        self.build_dir.mkdir(parents=True)
        self.dist_dir = self.root / "dist" / "rawburst019snapshot"
        self.map_receipt = self.specimen / "qualification-map.json"
        self.receipt = self.specimen / "qualification-build-receipt.json"

        originals = {
            "SOURCE": builder.SOURCE,
            "CONFIG": builder.CONFIG,
            "UPSTREAM_SOURCE": builder.UPSTREAM_SOURCE,
            "MAP_TOOL": builder.MAP_TOOL,
            "FIRMWARE_TESTS": builder.FIRMWARE_TESTS,
            "PARSER": builder.PARSER,
            "PARSER_TESTS": builder.PARSER_TESTS,
            "SMOKE_RUNNER": builder.SMOKE_RUNNER,
            "SMOKE_RUNNER_TESTS": builder.SMOKE_RUNNER_TESTS,
            "BUILD_TESTS": builder.BUILD_TESTS,
            "BUILD_TOOL": builder.BUILD_TOOL,
        }
        self.paths: dict[str, Path] = {}
        for name, original in originals.items():
            target = self.root / original.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(original, target)
            self.paths[name] = target

        self.elf = self.build_dir / "firmware.elf"
        self.image = self.build_dir / "firmware.bin"
        self.elf_bytes = b"synthetic snapshot ELF artifact"
        self.image_bytes = b"synthetic ESP8266 image with checked format"
        self.elf.write_bytes(self.elf_bytes)
        self.image.write_bytes(self.image_bytes)
        self.map_receipt.write_text(json.dumps(map_value(self.elf), indent=2) + "\n",
                                    encoding="utf-8")

        self.pio = self.root / "tools" / "pio.exe"
        self.pio.parent.mkdir(parents=True, exist_ok=True)
        self.pio.write_bytes(b"synthetic pinned pio executable")
        self.esptool_module = self.root / "python" / "esptool.py"
        self.esptool_module.parent.mkdir(parents=True, exist_ok=True)
        self.esptool_module.write_bytes(b"synthetic esptool module")

        self.dist_image = self.dist_dir / builder.ARTIFACT_NAME
        self.dist_checksum = self.dist_dir / f"{builder.ARTIFACT_NAME}.sha256"
        self.facts = {
            "platform": {"name": "espressif8266", "version": "4.2.1",
                         "package_json_sha256": "1" * 64},
            "framework": {"name": "framework-arduinoespressif8266",
                          "version": "3.30102.0", "package_json_sha256": "2" * 64},
            "xtensa_toolchain": {
                "name": "toolchain-xtensa", "version": "2.100300.220621",
                "package_json_sha256": "3" * 64,
                "compiler_file": "xtensa-lx106-elf-gcc.exe",
                "compiler_sha256": "4" * 64,
                "compiler_version": "xtensa-lx106-elf-gcc (crosstool-NG) pinned",
            },
        }
        self.patches = [
            mock.patch.object(builder, "ROOT", self.root),
            mock.patch.object(builder, "SPECIMEN", self.specimen),
            mock.patch.object(builder, "SOURCE", self.paths["SOURCE"]),
            mock.patch.object(builder, "CONFIG", self.paths["CONFIG"]),
            mock.patch.object(builder, "UPSTREAM_SOURCE", self.paths["UPSTREAM_SOURCE"]),
            mock.patch.object(builder, "MAP_TOOL", self.paths["MAP_TOOL"]),
            mock.patch.object(builder, "BUILD_TOOL", self.paths["BUILD_TOOL"]),
            mock.patch.object(builder, "FIRMWARE_TESTS", self.paths["FIRMWARE_TESTS"]),
            mock.patch.object(builder, "PARSER", self.paths["PARSER"]),
            mock.patch.object(builder, "PARSER_TESTS", self.paths["PARSER_TESTS"]),
            mock.patch.object(builder, "SMOKE_RUNNER", self.paths["SMOKE_RUNNER"]),
            mock.patch.object(builder, "SMOKE_RUNNER_TESTS", self.paths["SMOKE_RUNNER_TESTS"]),
            mock.patch.object(builder, "BUILD_TESTS", self.paths["BUILD_TESTS"]),
            mock.patch.object(builder, "BUILD_DIR", self.build_dir),
            mock.patch.object(builder, "ELF", self.elf),
            mock.patch.object(builder, "IMAGE", self.image),
            mock.patch.object(builder, "MAP_RECEIPT", self.map_receipt),
            mock.patch.object(builder, "RECEIPT", self.receipt),
            mock.patch.object(builder, "DIST_DIR", self.dist_dir),
            mock.patch.object(builder, "DIST_IMAGE", self.dist_image),
            mock.patch.object(builder, "DIST_CHECKSUM", self.dist_checksum),
        ]
        for patcher in self.patches:
            patcher.start()

    def tearDown(self) -> None:
        for patcher in reversed(self.patches):
            patcher.stop()
        self.temp.cleanup()

    def test_valid_source_config_pins_snapshot_and_upstream_serializer(self) -> None:
        inputs = builder.validate_source_config()
        self.assertEqual(inputs["upstream_rawburst019_source_sha256"],
                         builder.UPSTREAM_SOURCE_SHA256)
        self.assertEqual(inputs["settings"]["environment"], builder.ENVIRONMENT)
        self.assertTrue(inputs["settings"]["raw32_prepare_go"])
        self.assertEqual(inputs["raw32_serializer_sha256"],
                         inputs["upstream_raw32_serializer_sha256"])
        self.assertEqual(inputs["host_parser_sha256"], sha256(self.paths["PARSER"]))

    def test_target_profile_config_change_is_rejected(self) -> None:
        config_path = self.paths["CONFIG"]
        original = config_path.read_text(encoding="utf-8")
        config_path.write_text(original.replace("80000000L", "160000000L", 1),
                               encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "target settings differ"):
            builder.validate_source_config()

    def test_changed_upstream_source_is_rejected(self) -> None:
        self.paths["UPSTREAM_SOURCE"].write_text("changed upstream", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "upstream source hash changed"):
            builder.validate_source_config()

    def test_capture_diagnostic_order_and_radio_off_gate_are_validated(self) -> None:
        path = self.paths["SOURCE"]
        source = path.read_text(encoding="utf-8")
        source = source.replace(
            "lastCapture.savedCrcBeforeOff = savedWordsCrc32(count);\n"
            "  lastCapture.radioOff = radioOff() ? 1u : 0u;",
            "lastCapture.radioOff = radioOff() ? 1u : 0u;\n"
            "  lastCapture.savedCrcBeforeOff = savedWordsCrc32(count);", 1)
        path.write_text(source, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "bracket verified radio-off in order"):
            builder.validate_source_config()

    def test_map_comparison_ignores_host_elf_hash_but_requires_same_layout(self) -> None:
        retained = map_value(self.elf)
        fresh = {
            **retained,
            "created_utc": "2026-12-03T12:34:56+00:00",
            "elf_sha256": "B" * 64,
        }
        self.assertTrue(builder._same_map_qualification(fresh, retained))

        changed_layout = {**fresh, "checks": dict(fresh["checks"])}
        changed_layout["checks"]["heap_follows_bss"] = False
        self.assertFalse(builder._same_map_qualification(changed_layout, retained))

    def _mock_run(self, command, *, cwd=None, timeout=None):
        command = [str(item) for item in command]
        if command[:3] == [sys.executable, "-m", "unittest"]:
            return "Ran 21 tests in 0.2s\nOK"
        if command[0] == str(self.pio) and command[1:3] == ["run", "-d"]:
            if "clean" in command:
                return "cleaned"
            self.elf.write_bytes(self.elf_bytes)
            self.image.write_bytes(self.image_bytes)
            return "built"
        if command[0] == sys.executable and str(self.paths["MAP_TOOL"]) in command:
            output = Path(command[command.index("--output") + 1])
            value = map_value(self.elf)
            value["created_utc"] = "2026-12-03T12:34:56+00:00"
            output.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
            return "fresh map PASS"
        if "-m" in command and "esptool" in command and "image_info" in command:
            return "ESP8266 image\nChecksum: 0x12345678 (valid)"
        if "-m" in command and "esptool" in command and "version" in command:
            return "esptool.py v4.14.0"
        if command[0] == str(self.pio) and command[1:] == ["--version"]:
            return "PlatformIO Core, version 6.2.0"
        if command[:3] == ["git", "rev-parse", "HEAD"]:
            return "1234567890abcdef1234567890abcdef12345678"
        if command[:3] == ["git", "rev-parse", "HEAD^{tree}"]:
            return "abcdef1234567890abcdef1234567890abcdef12"
        if command[:3] == ["git", "status", "--porcelain"]:
            return "?? specimens/rawburst019snapshot/src/main.cpp"
        raise AssertionError(f"unexpected build command: {command}")

    def test_build_receipt_preserves_exact_dist_image_checksum_and_map(self) -> None:
        retained_map = json.loads(self.map_receipt.read_text(encoding="utf-8"))
        retained_map["elf_sha256"] = "B" * 64
        self.map_receipt.write_text(
            json.dumps(retained_map, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        retained_map_before = self.map_receipt.read_bytes()
        patched = [
            mock.patch.object(builder, "run", side_effect=self._mock_run),
            mock.patch.object(builder, "_toolchain_facts", return_value=self.facts),
            mock.patch.object(builder.importlib.util, "find_spec",
                              return_value=types.SimpleNamespace(origin=str(self.esptool_module))),
        ]
        for patcher in patched:
            patcher.start()
        try:
            receipt = builder.build_receipt(pio=self.pio, force=True)
        finally:
            for patcher in reversed(patched):
                patcher.stop()

        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["focused_tests"]["result"], "PASS")
        self.assertEqual(receipt["focused_tests"]["modules"], list(builder.FOCUSED_TESTS))
        self.assertEqual(receipt["sha256"], sha256(self.dist_image))
        self.assertEqual(receipt["bytes"], len(self.image_bytes))
        self.assertEqual(self.dist_image.read_bytes(), self.image_bytes)
        self.assertEqual(self.dist_checksum.read_text(encoding="ascii"),
                         f"{sha256(self.dist_image)}  {self.dist_image.name}\n")
        self.assertEqual(self.map_receipt.read_bytes(), retained_map_before)
        self.assertEqual(receipt["linked_map_result"], "PASS")
        self.assertEqual(receipt["linked_map_elf_sha256"], "B" * 64)
        self.assertEqual(receipt["fresh_map_gate_elf_sha256"], sha256(self.elf))
        self.assertNotEqual(receipt["linked_map_elf_sha256"],
                            receipt["fresh_map_gate_elf_sha256"])
        self.assertNotEqual(receipt["fresh_map_gate_output_sha256"],
                            receipt["linked_map_receipt_sha256"])
        saved = json.loads(self.receipt.read_text(encoding="utf-8"))
        self.assertEqual(saved["sha256"], receipt["sha256"])
        self.assertEqual(saved["durable_dist_artifact"], True)
        self.assertFalse(saved["source_worktree_clean"])

    def test_runner_edit_does_not_dirty_firmware_inputs_or_create_hash_cycle(self) -> None:
        runner_path = self.paths["SMOKE_RUNNER"]
        runner_path.write_text("runner changed to pin the resulting build receipt\n",
                               encoding="utf-8")
        status_commands: list[list[str]] = []

        def clean_status_run(command, *, cwd=None, timeout=None):
            normalized = [str(item) for item in command]
            if normalized[:3] == ["git", "status", "--porcelain"]:
                status_commands.append(normalized)
                return ""
            return self._mock_run(command, cwd=cwd, timeout=timeout)

        patched = [
            mock.patch.object(builder, "run", side_effect=clean_status_run),
            mock.patch.object(builder, "_toolchain_facts", return_value=self.facts),
            mock.patch.object(builder.importlib.util, "find_spec",
                              return_value=types.SimpleNamespace(origin=str(self.esptool_module))),
        ]
        for patcher in patched:
            patcher.start()
        try:
            receipt = builder.build_receipt(pio=self.pio, force=True)
        finally:
            for patcher in reversed(patched):
                patcher.stop()

        self.assertTrue(receipt["source_worktree_clean"])
        self.assertNotIn("smoke_runner_sha256", receipt)
        self.assertEqual(receipt["smoke_runner_file"],
                         self.paths["SMOKE_RUNNER"].relative_to(self.root).as_posix())
        self.assertEqual(receipt["smoke_runner_test_sha256"],
                         sha256(self.paths["SMOKE_RUNNER_TESTS"]))
        self.assertIn("tests.test_rawburst019snapshot_smoke", receipt["focused_tests"]["modules"])
        self.assertTrue(status_commands)
        self.assertNotIn("tools/run_rawburst019snapshot_smoke.py", status_commands[0])
        self.assertIn("tests/test_rawburst019snapshot_smoke.py", status_commands[0])

    def test_existing_dist_outputs_require_force_before_build_commands(self) -> None:
        self.dist_dir.mkdir(parents=True)
        self.dist_image.write_bytes(b"existing")
        with mock.patch.object(builder, "run") as run_command:
            with self.assertRaisesRegex(FileExistsError, "pass --force"):
                builder.build_receipt(pio=self.pio)
        run_command.assert_not_called()

    def test_fresh_failed_map_gate_writes_no_dist_artifact(self) -> None:
        original = self._mock_run

        def failed_map(command, *, cwd=None, timeout=None):
            command = [str(item) for item in command]
            if str(self.paths["MAP_TOOL"]) in command:
                output = Path(command[command.index("--output") + 1])
                value = map_value(self.elf)
                value["result"] = "FAIL"
                value["created_utc"] = "2026-12-03T12:34:56+00:00"
                output.write_text(json.dumps(value), encoding="utf-8")
                return "map FAIL"
            return original(command, cwd=cwd, timeout=timeout)

        patched = [
            mock.patch.object(builder, "run", side_effect=failed_map),
            mock.patch.object(builder, "_toolchain_facts", return_value=self.facts),
        ]
        for patcher in patched:
            patcher.start()
        try:
            with self.assertRaisesRegex(ValueError, "fresh linked map gate failed"):
                builder.build_receipt(pio=self.pio, force=True)
        finally:
            for patcher in reversed(patched):
                patcher.stop()
        self.assertFalse(self.dist_image.exists())
        self.assertFalse(self.receipt.exists())


if __name__ == "__main__":
    unittest.main()

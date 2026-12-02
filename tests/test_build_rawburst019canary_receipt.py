from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import run_rawburst019canary as runner  # noqa: E402


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


class BuildReceiptValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "repo"
        self.specimen = self.root / "specimens" / "rawburst019canary"
        self.specimen.mkdir(parents=True)
        self.build = self.specimen / ".pio" / "build" / "rawburst019canary080raw32"
        self.build.mkdir(parents=True)
        self.build_image = self.build / "firmware.bin"
        self.build_image.write_bytes(b"synthetic target image")
        self.dist_dir = self.root / "dist" / "rawburst019canary"
        self.dist_dir.mkdir(parents=True)
        self.image = self.dist_dir / "sdr8266-rx-rawburst-0.1.9-canary.1.bin"
        self.image.write_bytes(self.build_image.read_bytes())
        self.checksum = self.dist_dir / (self.image.name + ".sha256")
        self.checksum.write_text(f"{_sha(self.image)}  {self.image.name}\n", encoding="ascii")
        self.elf = self.build / "firmware.elf"
        self.elf.write_bytes(b"synthetic target ELF")
        self.map_path = self.specimen / "qualification-map.json"
        map_value = {"result": "PASS", "elf_sha256": _sha(self.elf),
                     "checks": {"capture_is_at_data_start": True,
                                "bss_starts_after_capture_and_guard": True}}
        self.map_path.write_text(json.dumps(map_value), encoding="utf-8")
        self.receipt_path = self.specimen / "qualification-build-receipt.json"

        input_paths = {
            key: self.root / f"binding/{name}"
            for key, name in (
                ("source_file", "main.cpp"),
                ("platformio_file", "platformio.ini"),
                ("host_tool_file", "host-tool.py"),
                ("focused_tests_file", "specimen-tests.py"),
                ("root_focused_tests_file", "root-test.py"),
                ("runner_tests_file", "runner-tests.py"),
                ("build_receipt_tests_file", "build-receipt-tests.py"),
                ("runner_file", "runner.py"),
                ("historical_rawburst019_source_file", "historical.cpp"),
                ("map_qualifier_file", "map-qualifier.py"),
                ("build_receipt_tool_file", "receipt-builder.py"),
            )
        }
        for input_path in input_paths.values():
            input_path.parent.mkdir(parents=True, exist_ok=True)
            input_path.write_text(input_path.name, encoding="utf-8")
        self.input_paths = input_paths
        self.receipt = {
            "schema": "sdr8266-rawburst019canary-build-receipt/1",
            "result": "PASS", "specimen": "rawburst019canary-0.1.9-canary.1",
            "built_from_commit": "1234567890abcdef1234567890abcdef12345678",
            "source_worktree_clean": True, "source_worktree_status": "",
            "image_header_and_checksum": "PASS", "linked_map_result": "PASS",
            "source_sha256": _sha(input_paths["source_file"]),
            "platformio_sha256": _sha(input_paths["platformio_file"]),
            "host_tool_sha256": _sha(input_paths["host_tool_file"]),
            "focused_tests_sha256": _sha(input_paths["focused_tests_file"]),
            "root_focused_tests_sha256": _sha(input_paths["root_focused_tests_file"]),
            "runner_tests_sha256": _sha(input_paths["runner_tests_file"]),
            "build_receipt_tests_sha256": _sha(input_paths["build_receipt_tests_file"]),
            "runner_sha256": _sha(input_paths["runner_file"]),
            "historical_rawburst019_source_sha256": _sha(
                input_paths["historical_rawburst019_source_file"]),
            "map_qualifier_sha256": _sha(input_paths["map_qualifier_file"]),
            "build_receipt_tool_sha256": _sha(input_paths["build_receipt_tool_file"]),
            "serializer_body_sha256": "C" * 64,
            "historical_serializer_body_sha256": "C" * 64,
            **{key: path.relative_to(self.root).as_posix()
               for key, path in input_paths.items()},
            "settings": {
                "environment": "rawburst019canary080raw32",
                "platform": "espressif8266@4.2.1",
                "framework": "framework-arduinoespressif8266 @ 3.30102.0",
                "board": "esp12e", "cpu_hz": "80000000L", "serial_baud": 115200,
                "serial_format": "8N1", "transmit_path": "NOT-PRESENT",
                "capture_path_used_by_canary": False,
                "canary_upper12": ["0x000", "0x003", "0x5AA", "0xA55", "0xFFF"],
            },
            "image_file": self.image.relative_to(self.root).as_posix(),
            "sha256": _sha(self.image), "bytes": self.image.stat().st_size,
            "durable_dist_artifact": True,
            "checksum_file": self.checksum.relative_to(self.root).as_posix(),
            "checksum_file_sha256": _sha(self.checksum),
            "build_output_image_file": self.build_image.relative_to(self.root).as_posix(),
            "build_output_image_sha256": _sha(self.build_image),
            "build_output_image_bytes": self.build_image.stat().st_size,
            "elf_file": self.elf.relative_to(self.root).as_posix(),
            "elf_sha256": _sha(self.elf), "elf_bytes": self.elf.stat().st_size,
            "linked_map_receipt_file": self.map_path.relative_to(self.root).as_posix(),
            "linked_map_receipt_sha256": _sha(self.map_path),
            "toolchain": {
                "platform": {"version": "4.2.1", "package_json_sha256": "1" * 64},
                "framework": {"version": "3.30102.0", "package_json_sha256": "2" * 64},
                "xtensa_toolchain": {
                    "version": "2.100300.220621", "compiler_sha256": "D" * 64,
                    "package_json_sha256": "3" * 64,
                },
            },
            "platformio_executable_sha256": "E" * 64,
            "python_executable_sha256": "F" * 64,
            "esptool_module_sha256": "A" * 64,
            "platformio_core": "PlatformIO Core, version 6.2.0",
            "esptool_version": "esptool.py v4.14.0",
        }
        self.receipt_path.write_text(json.dumps(self.receipt), encoding="utf-8")
        self.committed = {
            path.resolve(): path.read_bytes() for path in input_paths.values()
        }
        self.committed[self.image.resolve()] = self.image.read_bytes()
        self.committed[self.checksum.resolve()] = self.checksum.read_bytes()
        self.committed[self.build_image.resolve()] = self.build_image.read_bytes()
        self.committed[self.map_path.resolve()] = self.map_path.read_bytes()
        self.committed[self.receipt_path.resolve()] = self.receipt_path.read_bytes()
        self.patches = [
            mock.patch.object(runner, "ROOT", self.root),
            mock.patch.object(runner, "SPECIMEN", self.specimen),
            mock.patch.object(runner, "BUILD_RECEIPT", self.receipt_path),
        ]
        for patcher in self.patches:
            patcher.start()

    def tearDown(self) -> None:
        for patcher in reversed(self.patches):
            patcher.stop()
        self.temp.cleanup()

    def _committed_bytes(self, path: Path, commit: str) -> bytes:
        self.assertEqual(commit, "9" * 40)
        return self.committed[path.resolve()]

    def test_valid_source_only_receipt_binds_image_elf_and_map(self) -> None:
        receipt, artifact = runner.validate_build_receipt(self.receipt_path)
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(artifact["image_sha256"], _sha(self.image))
        self.assertEqual(artifact["image_bytes"], self.image.stat().st_size)
        self.assertEqual(artifact["receipt_file"], self.receipt_path.relative_to(self.root).as_posix())

    def test_committed_dist_image_survives_platformio_build_directory_cleanup(self) -> None:
        self.build_image.unlink()
        self.elf.unlink()
        _, artifact = runner.validate_build_receipt(self.receipt_path)
        self.assertEqual(artifact["image_sha256"], _sha(self.image))

    def test_image_hash_mismatch_is_rejected(self) -> None:
        self.image.write_bytes(b"changed image")
        with self.assertRaisesRegex(ValueError, "image differs"):
            runner.validate_build_receipt(self.receipt_path)

    def test_durable_image_checksum_sidecar_is_mandatory(self) -> None:
        self.checksum.write_text("0" * 64 + "  " + self.image.name + "\n", encoding="ascii")
        self.receipt["checksum_file_sha256"] = _sha(self.checksum)
        self.receipt_path.write_text(json.dumps(self.receipt), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "sidecar"):
            runner.validate_build_receipt(self.receipt_path)

    def test_nonpassing_map_gate_is_rejected(self) -> None:
        map_value = json.loads(self.map_path.read_text(encoding="utf-8"))
        map_value["checks"]["capture_is_at_data_start"] = False
        self.map_path.write_text(json.dumps(map_value), encoding="utf-8")
        self.receipt["linked_map_receipt_sha256"] = _sha(self.map_path)
        self.receipt_path.write_text(json.dumps(self.receipt), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "memory-map gate"):
            runner.validate_build_receipt(self.receipt_path)

    def test_physical_use_requires_exact_head_and_committed_build_inputs(self) -> None:
        commit = "1234567890abcdef1234567890abcdef12345678"
        current_head = "9" * 40
        runner.require_frozen_build_receipt(
            self.receipt, commit=current_head, committed_bytes=self._committed_bytes,
            is_ancestor=lambda ancestor, descendant: ancestor == commit and
            descendant == current_head)
        with self.assertRaisesRegex(ValueError, "ancestor"):
            runner.require_frozen_build_receipt(
                self.receipt, commit=current_head, committed_bytes=self._committed_bytes,
                is_ancestor=lambda ancestor, descendant: False)
        dirty = {**self.receipt, "source_worktree_clean": False,
                 "source_worktree_status": "?? specimens/rawburst019canary/src/main.cpp"}
        with self.assertRaisesRegex(ValueError, "clean at their committed"):
            runner.require_frozen_build_receipt(
                dirty, commit=current_head, committed_bytes=self._committed_bytes,
                is_ancestor=lambda ancestor, descendant: True)

    def test_later_evidence_head_requires_every_build_input_and_artifact_committed(self) -> None:
        current_head = "9" * 40
        runner.require_frozen_build_receipt(
            self.receipt, commit=current_head, committed_bytes=self._committed_bytes,
            is_ancestor=lambda ancestor, descendant: True)

        source = self.input_paths["source_file"]
        source.write_text("changed source", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "hash no longer matches"):
            runner.require_frozen_build_receipt(
                self.receipt, commit=current_head, committed_bytes=self._committed_bytes,
                is_ancestor=lambda ancestor, descendant: True)


if __name__ == "__main__":
    unittest.main()

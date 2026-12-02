"""Tests for the independent BANK32 smoke verifier.

The positive fixture is a private working copy of the preserved, bounded
source-off smoke evidence. Test mutations are applied only to the temporary
copy; the original plan, receipts, and capture bytes remain untouched.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from typing import Any

from tools.verify_raw32_longcode_bank_smoke import (
    VerificationError,
    verify_smoke,
    write_receipt,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_PLAN = REPO_ROOT / (
    "evidence/physical/raw32-longcode-bank-smoke-20261202/"
    "run-20261202T0857Z/preregistration.json"
)
PLAN_REL = Path("evidence/physical/raw32-longcode-bank-smoke-20261202/run-20261202T0857Z/preregistration.json")


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _crc(path: Path) -> str:
    return f"{zlib.crc32(path.read_bytes()) & 0xFFFFFFFF:08X}"


def _wire_replace(line: str, field: str, value: str) -> str:
    prefix = field + "="
    parts = line.split()
    for index, part in enumerate(parts):
        if part.startswith(prefix):
            parts[index] = prefix + value
            return " ".join(parts)
    raise AssertionError(f"wire field not found: {field}")


def _copy_reference(source_root: Path, target_root: Path, relative: str) -> None:
    source = source_root / relative
    target = target_root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def _materialize_fixture(target_root: Path) -> Path:
    """Copy the actual positive run and every frozen build input into a temp repo."""
    if not SOURCE_PLAN.is_file():
        raise AssertionError(f"preserved positive BANK32 fixture is missing: {SOURCE_PLAN}")
    plan = _read_json(SOURCE_PLAN)
    plan_path = target_root / PLAN_REL
    plan_path.parent.mkdir(parents=True, exist_ok=True)

    # Copy all inputs named by the plan. Build receipts name their own map
    # receipts, so include those pinned source records too.
    for artifact in plan["artifacts"].values():
        for key in ("image_file", "build_receipt_file", "receipt_file", "checksums_file"):
            relative = artifact.get(key)
            if relative:
                _copy_reference(REPO_ROOT, target_root, relative)
                if key in {"build_receipt_file", "receipt_file"}:
                    receipt = _read_json(target_root / relative)
                    map_relative = receipt.get("map_receipt_file")
                    if map_relative:
                        _copy_reference(REPO_ROOT, target_root, map_relative)

    for relative in plan["outputs"].values():
        _copy_reference(REPO_ROOT, target_root, relative)
    shutil.copyfile(SOURCE_PLAN, plan_path)

    bank_path = target_root / plan["outputs"]["capture_receipt"]
    # The original capture receipt records absolute workstation paths. Rebase
    # those path fields into this temporary repository, then preserve the
    # run's embedded byte-for-byte capture receipt copy.
    bank = _read_json(bank_path)
    bank_rel = plan["outputs"]["capture_receipt"]
    payload_rel = plan["outputs"]["capture_payload"]
    metadata_rel = plan["outputs"]["capture_metadata"]
    bank["files"] = {"metadata": metadata_rel, "payload": payload_rel,
                     "receipt": bank_rel}
    bank["receipt_file"] = bank_rel
    _write_json(bank_path, bank)

    run_path = target_root / plan["outputs"]["run_receipt"]
    run = _read_json(run_path)
    run["capture_file"] = payload_rel
    run["capture_result"] = bank
    _write_json(run_path, run)
    return plan_path


class VerifyRaw32LongcodeBankSmokeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="raw32-bank-verifier-")
        self.root = Path(self.temp.name)
        self.plan_path = _materialize_fixture(self.root)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _bank_paths(self) -> tuple[Path, Path, Path, Path]:
        plan = _read_json(self.plan_path)
        paths = {key: self.root / value for key, value in plan["outputs"].items()}
        return (paths["capture_payload"], paths["capture_metadata"],
                paths["capture_receipt"], paths["run_receipt"])

    def _save_bank_and_run(self, bank_path: Path, bank: dict[str, Any],
                           run_path: Path, run: dict[str, Any]) -> None:
        _write_json(bank_path, bank)
        run["capture_result"] = bank
        _write_json(run_path, run)

    def test_positive_fixture_passes_and_binds_exact_plan_and_verifier(self) -> None:
        receipt = verify_smoke(self.plan_path, repo_root=self.root)
        raw_plan = self.plan_path.read_bytes()
        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["plan"]["sha256"], hashlib.sha256(raw_plan).hexdigest().upper())
        self.assertEqual(receipt["verifier_source"]["sha256"], _sha(Path(__file__).parents[1] / "tools/verify_raw32_longcode_bank_smoke.py"))
        self.assertEqual(receipt["capture"]["rows_verified"], 32)
        self.assertEqual(receipt["capture"]["max_firmware_wait_release_lateness_us"], 18)
        self.assertEqual(receipt["gates"]["exact_board_c_restore_and_readback"], "PASS")
        self.assertEqual(receipt["gates"]["final_board_a_b_c_radio_off"], "PASS")
        self.assertFalse(receipt["device_identifiers_included"])

    def test_payload_bit_flip_fails_recomputed_sha_and_crc(self) -> None:
        payload, _, _, _ = self._bank_paths()
        data = bytearray(payload.read_bytes())
        data[0] ^= 0x01
        payload.write_bytes(data)
        with self.assertRaisesRegex(VerificationError, "SHA-256 or CRC-32"):
            verify_smoke(self.plan_path, repo_root=self.root)

    def test_row_start_over_deadline_fails_even_with_updated_metadata_hashes(self) -> None:
        _, metadata_path, bank_path, run_path = self._bank_paths()
        metadata = bytearray(metadata_path.read_bytes())
        start_us, _, elapsed, status, changed = struct.unpack_from("<5I", metadata, 0)
        self.assertGreater(start_us, 1000)
        struct.pack_into("<5I", metadata, 0, 2001, 2002, elapsed, status, changed)
        metadata_path.write_bytes(metadata)
        bank = _read_json(bank_path)
        crc = _crc(metadata_path)
        bank["metadata_sha256"] = _sha(metadata_path)
        bank["metadata_crc32_host"] = crc
        bank["data"]["metadata_crc32"] = crc
        bank["data_wire_line"] = _wire_replace(bank["data_wire_line"], "metadata_crc32", crc)
        run = _read_json(run_path)
        self._save_bank_and_run(bank_path, bank, run_path, run)
        with self.assertRaisesRegex(VerificationError, "1000 us CPU-local deadline"):
            verify_smoke(self.plan_path, repo_root=self.root)

    def test_prefill_marker_in_payload_fails_marker_gate_after_hash_updates(self) -> None:
        payload_path, _, bank_path, run_path = self._bank_paths()
        payload = bytearray(payload_path.read_bytes())
        bank = _read_json(bank_path)
        first_seq = bank["ready"]["first_seq"]
        marker = ((0x5AA << 20) | (0x00050000 ^ ((first_seq & 0xFFF) << 4)))
        struct.pack_into("<I", payload, 0, marker)
        payload_path.write_bytes(payload)
        crc = _crc(payload_path)
        bank["payload_sha256"] = _sha(payload_path)
        bank["payload_crc32_host"] = crc
        bank["data"]["payload_crc32"] = crc
        bank["data_wire_line"] = _wire_replace(bank["data_wire_line"], "payload_crc32", crc)
        run = _read_json(run_path)
        self._save_bank_and_run(bank_path, bank, run_path, run)
        with self.assertRaisesRegex(VerificationError, "retains one or more prefill marker words"):
            verify_smoke(self.plan_path, repo_root=self.root)

    def test_any_source_start_attempt_fails_source_off_gate(self) -> None:
        _, _, _, run_path = self._bank_paths()
        run = _read_json(run_path)
        run["source_state"]["start_command_attempted"] = True
        _write_json(run_path, run)
        with self.assertRaisesRegex(VerificationError, "ARM/START attempt"):
            verify_smoke(self.plan_path, repo_root=self.root)

    def test_restore_readback_mismatch_fails_exact_c_restore_gate(self) -> None:
        plan = _read_json(self.plan_path)
        restoration_path = self.root / plan["outputs"]["restoration_receipt"]
        run_path = self.root / plan["outputs"]["run_receipt"]
        restoration = _read_json(restoration_path)
        restoration["restore_flash"]["readback"]["readback_sha256"] = "0" * 64
        _write_json(restoration_path, restoration)
        run = _read_json(run_path)
        run["restoration"] = restoration
        _write_json(run_path, run)
        with self.assertRaisesRegex(VerificationError, "restore flash/readback gate"):
            verify_smoke(self.plan_path, repo_root=self.root)

    def test_final_radio_off_failure_is_rejected(self) -> None:
        plan = _read_json(self.plan_path)
        restoration_path = self.root / plan["outputs"]["restoration_receipt"]
        run_path = self.root / plan["outputs"]["run_receipt"]
        restoration = _read_json(restoration_path)
        restoration["all_board_safe_off"]["C"]["radio_off_verified"] = False
        _write_json(restoration_path, restoration)
        run = _read_json(run_path)
        run["restoration"] = restoration
        run["final_all_board_safe_off"] = restoration["all_board_safe_off"]
        _write_json(run_path, run)
        with self.assertRaisesRegex(VerificationError, "Board C does not pass exact identity/radio-off"):
            verify_smoke(self.plan_path, repo_root=self.root)

    def test_receipt_writer_refuses_existing_output(self) -> None:
        output = self.root / "independent-verification.json"
        output.write_text("preserve me", encoding="utf-8")
        with self.assertRaisesRegex(VerificationError, "refusing to overwrite"):
            write_receipt(output, {"result": "PASS"}, repo_root=self.root)
        self.assertEqual(output.read_text(encoding="utf-8"), "preserve me")


if __name__ == "__main__":
    unittest.main()

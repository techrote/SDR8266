from __future__ import annotations

import copy
import hashlib
import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import verify_raw32_bank_smoke as verifier


ROWS = 32
SAMPLES = 64
FIRST_US = 1_000
PERIOD_US = 2_200
PREFILL = "5AA"
PREFILL_CRC = "F3540FBA"
ROW_STATUS_OK = ((SAMPLES + 1) << 16) | SAMPLES
PLAN_FILE = "run/preregistration.json"
INSTALL_FILE = "run/installation.json"
CAPTURE_FILE = "run/capture/bank.raw32"


def _json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _crc(data: bytes) -> str:
    return f"{zlib.crc32(data) & 0xFFFFFFFF:08X}"


def _all_off() -> dict:
    result = {"all_off": True}
    for alias in "ABC":
        result[alias] = {
            "result": "PASS",
            "radio_off_verified": True,
            "firmware": {"radio": "off"},
        }
    return result


def _capture_bytes() -> tuple[bytes, bytes, list[dict[str, int]]]:
    metadata = bytearray()
    payload = bytearray()
    rows: list[dict[str, int]] = []
    for row in range(ROWS):
        lateness = 33 if row == 0 else 10 + (row % 7)
        expected = FIRST_US + row * PERIOD_US
        start = expected + lateness
        cycles = 1_446 if row == 0 else 171
        metadata.extend(struct.pack("<IIII", start, cycles, ROW_STATUS_OK, SAMPLES))
        rows.append({
            "row": row,
            "start_us": start,
            "expected_start_us": expected,
            "lateness_us": lateness,
            "elapsed_cycles": cycles,
            "status_word": ROW_STATUS_OK,
            "changed": SAMPLES,
        })
        for sample in range(SAMPLES):
            payload.extend(struct.pack("<I", 0x13570000 | (row << 8) | sample))
    return bytes(metadata), bytes(payload), rows


def _end_line(firmware_lateness: int) -> str:
    return (
        "BANKEND rows=32 changed=2048 outside=0 guard=0 radio_off=1 "
        "prefill_words=2048 prefill_mismatches=0 prefill_crc32=F3540FBA "
        f"acquisition_us=69592 max_lateness_us={firmware_lateness} "
        "missed_deadlines=0 lease_ok=1"
    )


class Raw32BankSmokeVerifierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.run_dir = Path(self.temp.name) / "run"
        capture_dir = self.run_dir / "capture"
        capture_dir.mkdir(parents=True)
        metadata, payload, rows = _capture_bytes()
        self.metadata_path = capture_dir / "bank.metadata.bin"
        self.payload_path = capture_dir / "bank.raw32"
        self.metadata_path.write_bytes(metadata)
        self.payload_path.write_bytes(payload)

        outputs = {
            "installation_checkpoint": INSTALL_FILE,
            "capture_payload": CAPTURE_FILE,
            "run_receipt": "run/run.json",
            "restoration_receipt": "run/restoration.json",
        }
        plan = {
            "schema": verifier.PLAN_SCHEMA,
            "result": "NOT-RUN",
            "scope": {
                "capture_count": 1,
                "source_alias": None,
                "source_commands_during_capture": False,
                "custom_transmission": False,
            },
            "fixed_bank_profile": {
                "rows": ROWS,
                "samples_per_row": SAMPLES,
                "first_us": FIRST_US,
                "period_us": PERIOD_US,
                "max_row_lateness_us": 1_000,
                "prefill": PREFILL,
                "source_off": True,
            },
            "outputs": outputs,
            "artifacts": {
                "bank_target": {"image_bytes": 1_024, "image_sha256": "A" * 64},
                "restore_C": {"image_bytes": 512, "image_sha256": "B" * 64},
            },
        }
        self.plan_path = self.run_dir / "preregistration.json"
        _json(self.plan_path, plan)
        self.plan_hash = _sha(self.plan_path.read_bytes())

        self.installation = {
            "schema": verifier.INSTALL_SCHEMA,
            "result": "PASS",
            "phase": "TARGET-PROFILE-PASS",
            "preregistration_file": PLAN_FILE,
            "preregistration_sha256": self.plan_hash,
            "target_flash_attempted": True,
            "board_c_prior_image_readback": {
                "readback_bytes": 512,
                "readback_sha256": "B" * 64,
            },
            "target_flash": {
                "image_bytes": 1_024,
                "image_sha256": "A" * 64,
                "write_verify": "PASS",
                "readback_sha256_check": "PASS",
                "readback": {
                    "readback_bytes": 1_024,
                    "readback_sha256": "A" * 64,
                },
            },
        }
        self.installation_path = self.run_dir / "installation.json"
        _json(self.installation_path, self.installation)
        self.installation_hash = _sha(self.installation_path.read_bytes())

        all_off = _all_off()
        restoration = {
            "schema": verifier.RESTORE_SCHEMA,
            "result": "PASS",
            "phase": "COMPLETE",
            "preregistration_file": PLAN_FILE,
            "preregistration_sha256": self.plan_hash,
            "installation_checkpoint_file": INSTALL_FILE,
            "installation_checkpoint_sha256": self.installation_hash,
            "target_flash_attempted": True,
            "restore_flash": {
                "image_bytes": 512,
                "image_sha256": "B" * 64,
                "write_verify": "PASS",
                "readback_sha256_check": "PASS",
                "readback": {
                    "readback_bytes": 512,
                    "readback_sha256": "B" * 64,
                },
            },
            "restored_profile_verified": True,
            "all_devices_radio_off_verified": True,
            "all_board_safe_off": all_off,
        }
        self.restoration = restoration
        self.restoration_path = self.run_dir / "restoration.json"
        _json(self.restoration_path, restoration)

        data = {
            "first_seq": 1,
            "metadata_bytes": len(metadata),
            "metadata_crc32": _crc(metadata),
            "payload_bytes": len(payload),
            "payload_crc32": _crc(payload),
            "prefill": PREFILL,
            "rows": ROWS,
            "samples": SAMPLES,
        }
        end = {
            "acquisition_us": 69_592,
            "changed": ROWS * SAMPLES,
            "guard": 0,
            "lease_ok": 1,
            "max_lateness_us": 17,
            "metadata_start_lateness_us_max": 33,
            "missed_deadlines": 0,
            "outside": 0,
            "prefill_crc32": int(PREFILL_CRC, 16),
            "prefill_mismatches": 0,
            "prefill_words": 2_048,
            "radio_off": 1,
            "rows": ROWS,
        }
        schedule_timing = {
            "firmware_wait_release_max_lateness_us": 17,
            "row_metadata_start_max_lateness_us": 33,
            "scope": "independent CPU-local checkpoints; not RF/sample clock",
        }
        capture = {
            "schema": verifier.CAPTURE_SCHEMA,
            "result": "PASS",
            "bank_profile": {
                "first_us": FIRST_US,
                "max_row_lateness_us": 1_000,
                "metadata_bytes": len(metadata),
                "payload_bytes": len(payload),
                "period_us": PERIOD_US,
                "rows": ROWS,
                "samples_per_row": SAMPLES,
            },
            "ready": {
                "first_seq": 1,
                "lease_ms": 1_500,
                "prefill": PREFILL,
                "prefill_crc32": PREFILL_CRC,
                "prefill_mismatches": 0,
                "prefill_words": 2_048,
                "rows": ROWS,
                "samples": SAMPLES,
            },
            "start": {
                "first_seq": 1,
                "rows": ROWS,
                "samples": SAMPLES,
                "first_us": FIRST_US,
                "period_us": PERIOD_US,
            },
            "data": data,
            "data_wire_line": (
                "BANKDATA rows=32 samples=64 metadata_bytes=512 payload_bytes=8192 "
                f"metadata_crc32={data['metadata_crc32']} payload_crc32={data['payload_crc32']} "
                "first_seq=1 prefill=5AA"
            ),
            "end": end,
            "end_wire_line": _end_line(17),
            "rows": rows,
            "metadata_start_lateness_us_max": 33,
            "schedule_timing": schedule_timing,
            "metadata_sha256": _sha(metadata),
            "payload_sha256": _sha(payload),
            "metadata_crc32_host": _crc(metadata),
            "payload_crc32_host": _crc(payload),
            "files": {
                "metadata": str(self.metadata_path.resolve()),
                "payload": str(self.payload_path.resolve()),
                "receipt": str((capture_dir / "bank.bank.json").resolve()),
            },
            "final_info": {"radio": "off", "version": "BANK32-0.1.0"},
            "initial_info": {"radio": "off", "version": "BANK32-0.1.0"},
            "radio_off_verified": True,
        }
        self.capture = capture
        self.capture_path = capture_dir / "bank.bank.json"
        _json(self.capture_path, capture)

        run = {
            "schema": verifier.RUN_SCHEMA,
            "result": "PASS",
            "phase": "COMPLETE",
            "failure": None,
            "preregistration_file": PLAN_FILE,
            "preregistration_sha256": self.plan_hash,
            "installation_checkpoint_file": INSTALL_FILE,
            "target_flash_attempted": True,
            "capture_file": CAPTURE_FILE,
            "capture_result": copy.deepcopy(capture),
            "restoration": copy.deepcopy(restoration),
            "final_all_board_safe_off": copy.deepcopy(all_off),
        }
        self.run = run
        self.run_path = self.run_dir / "run.json"
        _json(self.run_path, run)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _reload_capture_and_run(self) -> tuple[dict, dict]:
        return (json.loads(self.capture_path.read_text(encoding="utf-8")),
                json.loads(self.run_path.read_text(encoding="utf-8")))

    def test_complete_synthetic_run_passes_and_reports_only_cpu_local_timing(self) -> None:
        receipt = verifier.verify_run(self.run_dir)

        self.assertEqual(receipt["result"], "PASS")
        self.assertEqual(receipt["capture"]["changed_words_vs_prefill_marker"], 2_048)
        self.assertEqual(receipt["cpu_local_schedule"]["firmware_wait_release_lateness_us_max"], 17)
        self.assertEqual(receipt["cpu_local_schedule"]["metadata_start_lateness_us_max"], 33)
        self.assertIn("not an RF edge", receipt["cpu_local_schedule"]["scope"])
        self.assertTrue(any("sample semantics" in limit for limit in receipt["interpretation_limits"]))

    def test_payload_checksum_corruption_fails(self) -> None:
        content = bytearray(self.payload_path.read_bytes())
        content[15] ^= 0x80
        self.payload_path.write_bytes(content)

        receipt = verifier.verify_run(self.run_dir)

        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["failed_gate"], "artifact_hash_crc")

    def test_firmware_lateness_above_later_metadata_maximum_fails(self) -> None:
        capture, run = self._reload_capture_and_run()
        capture["end"]["max_lateness_us"] = 40
        capture["end_wire_line"] = _end_line(40)
        capture["schedule_timing"]["firmware_wait_release_max_lateness_us"] = 40
        run["capture_result"] = copy.deepcopy(capture)
        _json(self.capture_path, capture)
        _json(self.run_path, run)

        receipt = verifier.verify_run(self.run_dir)

        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["failed_gate"], "two_checkpoint_timing_order")

    def test_restoration_radio_off_failure_fails(self) -> None:
        restoration = json.loads(self.restoration_path.read_text(encoding="utf-8"))
        run = json.loads(self.run_path.read_text(encoding="utf-8"))
        for target in (restoration["all_board_safe_off"],
                       run["final_all_board_safe_off"],
                       run["restoration"]["all_board_safe_off"]):
            target["A"]["radio_off_verified"] = False
            target["all_off"] = False
        restoration["all_devices_radio_off_verified"] = False
        run["restoration"]["all_devices_radio_off_verified"] = False
        _json(self.restoration_path, restoration)
        _json(self.run_path, run)

        receipt = verifier.verify_run(self.run_dir)

        self.assertEqual(receipt["result"], "FAIL")
        self.assertEqual(receipt["failed_gate"], "all_board_safe_off")


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = ROOT / "specimens" / "s3-rabbit-hole" / "tools" / "cross_family_iqs_v4_pilot.py"
SPEC = importlib.util.spec_from_file_location("cross_family_iqs_v4_pilot", TOOL_PATH)
pilot = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
sys.modules[SPEC.name] = pilot
SPEC.loader.exec_module(pilot)

PREREG_PATH = ROOT / "evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4-draft.json"
PREREG = json.loads(PREREG_PATH.read_text(encoding="utf-8"))
PREREG_HASH = pilot.sha256_file(PREREG_PATH)
PLAN = copy.deepcopy(PREREG)
PLAN["source_off_admission_receipt"] = {
    "path": "evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-4500ms/receiver-only/run-receipt.json",
    "sha256": "923991BC44842608C2824695B8563499FF7CE05CF684858D1D86F0C1EFD91A29",
}
PLAN["installation_source_receipt"] = {
    "path": "evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/installation-source-receipt-v4-historical.json",
    "sha256": "A465AF971F1A1317275BE1572C3E3D5ADCB326F35B395C6B257DB7EC288CE3B3",
}


class CrossFamilyV4PilotTests(unittest.TestCase):
    def make_installation_source_receipt(self, fixed: dict) -> dict:
        repo_records = {
            "safe_rx_install_log": "evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/source-off-4500ms/safe-rx-install.log",
            "tx_build_receipt": "evidence/build/tx-fixed-2412-0.1.18.json",
            "tx_flash_log": "evidence/physical/tx/board-b-flash-tx0118-cadence-20261130T0010Z.log",
            "tx_postflash_status": "evidence/physical/tx/board-b-tx0118-pre-cadence-final-20261130T0012Z.json",
            "tx_safeoff_status": "evidence/physical/tx/board-b-tx-toneburst-status-20261130T010851Z.json",
            "tx_pre_source_status": "evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/pre-source-on-status.json",
        }
        receiver_record = {"role": "safe_rx_install_log", "path": repo_records.pop("safe_rx_install_log")}
        receiver_record["sha256"] = pilot.sha256_file(ROOT / receiver_record["path"])
        source_records = []
        for role, relative_path in repo_records.items():
            source_records.append({"role": role, "path": relative_path, "sha256": pilot.sha256_file(ROOT / relative_path)})
        return {
            "schema": "sdr8266-v4-installation-source-receipt/1",
            "result": "PASS",
            "receiver_artifact_sha256": fixed["receiver_artifact_sha256"],
            "source_artifact_sha256": fixed["source_artifact_sha256"],
            "receiver_provenance": {
                "image_write_verified": True,
                "image_write_bytes": 661968,
                "records": [receiver_record],
            },
            "source_provenance": {
                "flash_bytes": 289728,
                "flash_verification": "Hash of data verified.",
                "records": source_records,
            },
            "limits": "Historical installation and readback evidence; live COM16/COM24 identity and radio/gate-off checks remain required for each run.",
        }

    def test_default_is_inert_no_com_no_tx(self) -> None:
        output = io.StringIO()
        with patch.object(pilot, "_open_serial", side_effect=AssertionError("must remain unopened")), contextlib.redirect_stdout(output):
            result = pilot.main([])
        self.assertEqual(result, 0)
        report = json.loads(output.getvalue())
        self.assertFalse(report["hardware_access"])
        self.assertEqual(report["com_ports_opened"], [])
        self.assertEqual(report["rf_transmissions"], 0)

    def test_partial_com24_open_is_closed_before_any_device_write(self) -> None:
        opened = []

        class PartialSerial:
            def __init__(self):
                self.port = None
                self.is_open = False
                self.close_calls = 0
                self.writes = []
                opened.append(self)

            def open(self):
                self.is_open = True
                raise OSError("injected partial COM24 open")

            def close(self):
                self.close_calls += 1
                self.is_open = False

            def write(self, data):
                self.writes.append(data)
                return len(data)

        fake_serial = type("FakeSerialModule", (), {"Serial": PartialSerial})
        with patch.dict(sys.modules, {"serial": fake_serial}):
            with self.assertRaisesRegex(OSError, "partial COM24 open"):
                pilot._open_serial(pilot.SOURCE_PORT, pilot.SOURCE_BAUD)
        self.assertEqual(len(opened), 1)
        self.assertGreaterEqual(opened[0].close_calls, 1)
        self.assertFalse(opened[0].is_open)
        self.assertEqual(opened[0].writes, [])

    def test_frozen_fixed_plan_matches_v4_constants(self) -> None:
        fixed = pilot.validate_fixed_plan(PLAN)
        self.assertEqual(fixed["receiver_artifact_sha256"], PLAN["devices_and_fixed_configuration"]["receiver"]["sha256"])
        self.assertEqual(fixed["source_artifact_sha256"], PLAN["devices_and_fixed_configuration"]["source"]["artifact_sha256"])
        self.assertEqual(PLAN["experimental_schedule"]["randomization"]["assignments"], pilot.canonical_assignments())
        self.assertEqual(PLAN["analysis_plan"]["tie_rule"], "all_maximizing_origins_must_pass_effect_thresholds")
        frozen = copy.deepcopy(PLAN)
        frozen["status"] = "FROZEN"
        plan_hash = "B" * 64
        self.assertEqual(pilot.validate_frozen_plan(frozen, plan_hash, plan_hash), fixed)
        frozen["experimental_schedule"]["randomization"]["seed_to_index_algorithm"] = "different"
        with self.assertRaisesRegex(pilot.V4PilotError, "seed-to-index algorithm"):
            pilot.validate_frozen_plan(frozen, PREREG_HASH, PREREG_HASH)

    def test_randomization_is_reproducible_from_one_seed_and_exact_plan_hash(self) -> None:
        seed = bytes(range(32))
        receipt = pilot.make_randomization_receipt(
            preregistration_sha256=PREREG_HASH,
            mock_rehearsal_receipt_sha256="A" * 64,
            seed=seed,
            now_ns=lambda: 123456789,
        )
        self.assertEqual(receipt["algorithm"], "HMAC-SHA256-rejection-v1")
        self.assertEqual(receipt["seed_sha256"], hashlib.sha256(seed).hexdigest().upper())
        self.assertEqual(receipt["counter"], 0)
        self.assertEqual(receipt["draw_complete_perf_counter_ns"], 123456789)
        self.assertEqual(receipt["assignments"], pilot.canonical_assignments())
        self.assertEqual(receipt["selected_index"], pilot.selected_assignment_index(seed.hex(), PREREG_HASH))
        self.assertEqual(receipt["selected_order"], receipt["assignments"][receipt["selected_index"]])
        self.assertEqual(receipt["assignments_sha256"], pilot.assignments_sha256())
        self.assertEqual(receipt["selected_order_sha256"], pilot.sha256_bytes(pilot._canonical_json(receipt["selected_order"])))
        import hmac
        digest = hmac.new(
            seed,
            b"SDR8266-V4-PAIR-ORDER-v1\x00" + bytes.fromhex(PREREG_HASH) + (0).to_bytes(8, "big"),
            hashlib.sha256,
        ).digest()
        self.assertEqual(receipt["selected_index"], int.from_bytes(digest, "big") % 10)

    def test_randomization_binds_exact_prereg_hash_and_precedes_source_open(self) -> None:
        seed = bytes([7]) * 32
        first = pilot.selected_assignment_index(seed.hex(), "B" * 64)
        second = pilot.selected_assignment_index(seed.hex(), "C" * 64)
        self.assertNotEqual(first, second)
        receipt = pilot.make_randomization_receipt(
            preregistration_sha256=PREREG_HASH,
            mock_rehearsal_receipt_sha256="D" * 64,
            seed=seed,
            now_ns=lambda: 100,
        )
        with self.assertRaisesRegex(pilot.V4PilotError, "after the recorded randomization"):
            pilot.mark_source_open(receipt, source_port_open_perf_counter_ns=100)
        pilot.mark_source_open(receipt, source_port_open_perf_counter_ns=101)
        self.assertEqual(receipt["source_port_open_perf_counter_ns"], 101)
        self.assertTrue(receipt["draw_complete_utc"])
        self.assertTrue(receipt["source_port_open_utc"])

    def test_mock_rehearsal_runs_every_assignment_and_required_fault_paths(self) -> None:
        receipt = pilot.build_mock_rehearsal(preregistration_sha256=PREREG_HASH)
        self.assertEqual(receipt["result"], "PASS", receipt["failure_paths"])
        self.assertTrue(all(receipt["checks"].values()))
        self.assertFalse(receipt["hardware_access"])
        self.assertEqual(receipt["com_ports_opened"], [])
        self.assertEqual(receipt["rf_transmissions"], 0)
        self.assertEqual(len(receipt["schedule_runs"]), 10)
        self.assertEqual(len(receipt["assignments"]), 10)
        self.assertTrue(all(row["off_window_ms"] == [30.0] * 5 for row in receipt["schedule_runs"]))
        self.assertTrue(all(row["on_pulse_ms"] == [30] * 5 for row in receipt["schedule_runs"]))
        self.assertEqual(receipt["failure_paths"]["start_timeout"]["source_start_writes"], 1)
        self.assertEqual(receipt["failure_paths"]["readback_mismatch"]["estop_writes"], 1)
        self.assertTrue(receipt["failure_paths"]["source_reset"]["source_off"])
        self.assertEqual(receipt["failure_paths"]["initial_off_gate_failure"]["estop_writes"], 1)
        self.assertEqual(receipt["failure_paths"]["first_event_off_gate_failure"]["source_start_writes"], 0)
        self.assertEqual(receipt["failure_paths"]["final_off_gate_failure"]["estop_writes"], 1)
        self.assertTrue(receipt["failure_paths"]["disconnect"]["estop_attempted"])

    def test_initial_prestart_and_final_off_failures_each_estop_and_recheck(self) -> None:
        receipt = pilot.build_mock_rehearsal(preregistration_sha256=PREREG_HASH)
        checks = receipt["checks"]
        self.assertTrue(checks["initial_off_verification_failure_estops_and_rechecks"])
        self.assertTrue(checks["prestart_off_verification_failure_estops_without_start"])
        self.assertTrue(checks["final_off_verification_failure_estops_and_rechecks"])
        self.assertTrue(checks["reader_readiness_failure_estops_before_source_start"])
        self.assertTrue(checks["reader_join_receipt_failure_estops_and_rechecks"])
        for name in ("initial_off_gate_failure", "first_event_off_gate_failure", "final_off_gate_failure"):
            path = receipt["failure_paths"][name]
            self.assertTrue(path["aborted"], name)
            self.assertTrue(path["source_off"], name)
            self.assertEqual(path["commands"].count("TX ESTOP"), 1, name)
        self.assertEqual(receipt["failure_paths"]["initial_off_gate_failure"]["source_start_writes"], 0)
        self.assertEqual(receipt["failure_paths"]["first_event_off_gate_failure"]["source_start_writes"], 0)
        readiness = receipt["failure_paths"]["reader_readiness_failure_before_start"]
        self.assertEqual(readiness["source_start_writes"], 0)
        self.assertTrue(readiness["estop_attempted"])
        self.assertEqual(readiness["estop_writes"], 1)
        self.assertTrue(readiness["source_off"])

    def test_join_timeout_and_iqs_receipt_failures_estop_once_before_any_start(self) -> None:
        receipt = pilot.build_mock_rehearsal(preregistration_sha256=PREREG_HASH)
        for name in ("reader_join_timeout", "invalid_iqs_receipt", "iqs_receipt_exception"):
            with self.subTest(name=name):
                path = receipt["failure_paths"][name]
                self.assertTrue(path["aborted"])
                self.assertEqual(path["source_start_writes"], 0)
                self.assertEqual(path["estop_writes"], 1)
                self.assertTrue(path["estop_attempted"])
                self.assertTrue(path["source_off"])
                self.assertTrue(path["recovery_verified_off"])
                self.assertEqual(path["reader_join_calls"], 1)
                self.assertEqual(path["reader_receipt_calls"], 1)

    def test_mock_cli_writes_an_offline_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "mock-rehearsal.json"
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = pilot.main(["--mock-rehearsal", "--mock-output", str(path)])
            self.assertEqual(result, 0)
            receipt = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(receipt["result"], "PASS")
            self.assertFalse(receipt["physical_device_io"])
            self.assertFalse(receipt["serial_module_imported"])
            self.assertEqual(receipt["physical_port_open_calls"], 0)

    def test_mock_rehearsal_sha_and_implementation_hashes_are_checked(self) -> None:
        receipt = pilot.build_mock_rehearsal(preregistration_sha256=PREREG_HASH)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "mock-rehearsal.json"
            pilot.write_json_new(path, receipt)
            digest = pilot.sha256_file(path)
            validated = pilot.validate_mock_rehearsal(
                path,
                expected_sha256=digest,
                preregistration_sha256=PREREG_HASH,
                runner_sha256=pilot.sha256_file(TOOL_PATH),
                analyzer_sha256=pilot.sha256_file(ROOT / "tools/analyze_cross_family_iqs_v4.py"),
                test_source_sha256=pilot.sha256_file(Path(__file__).resolve()),
            )
            self.assertEqual(validated["result"], "PASS")
            with self.assertRaisesRegex(pilot.V4PilotError, "SHA-256"):
                pilot.validate_mock_rehearsal(
                    path,
                    expected_sha256="0" * 64,
                    preregistration_sha256=PREREG_HASH,
                )

    def test_installation_receipt_must_match_both_frozen_images(self) -> None:
        fixed = pilot.validate_fixed_plan(PLAN)
        good = self.make_installation_source_receipt(fixed)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "installation-source-receipt.json"
            pilot.write_json_new(path, good)
            digest = pilot.sha256_file(path)
            self.assertEqual(
                pilot.validate_installation_receipt(path, expected_sha256=digest, fixed_plan=fixed)["result"],
                "PASS",
            )
            path.unlink()
            bad = copy.deepcopy(good)
            bad["source_artifact_sha256"] = "0" * 64
            pilot.write_json_new(path, bad)
            with self.assertRaisesRegex(pilot.V4PilotError, "source_artifact_sha256"):
                pilot.validate_installation_receipt(path, expected_sha256=pilot.sha256_file(path), fixed_plan=fixed)

    def test_pinned_source_off_receipt_validates_raw_crc_index_and_duration(self) -> None:
        source_off = ROOT / PLAN["source_off_admission_receipt"]["path"]
        result = pilot.validate_source_off_gate_receipt(
            source_off,
            expected_sha256=PLAN["source_off_admission_receipt"]["sha256"],
        )
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["frame_count"], 1099)
        self.assertEqual(result["sample_count"], 562594)
        self.assertEqual(result["elapsed_us"], 4500762)

    def test_draft_prereg_is_rejected_before_any_port_open(self) -> None:
        fixed = pilot.validate_fixed_plan(PLAN)
        with tempfile.TemporaryDirectory() as temp:
            mock_path = Path(temp) / "mock.json"
            install_path = Path(temp) / "install.json"
            pilot.write_json_new(mock_path, {"schema": pilot.MOCK_SCHEMA, "result": "PASS"})
            pilot.write_json_new(install_path, {"result": "PASS"})
            with patch.object(pilot, "_open_serial", side_effect=AssertionError("COM must not open")):
                with self.assertRaisesRegex(pilot.V4PilotError, "frozen copy named preregistration-v4.json"):
                    pilot.run_physical(
                        preregistration_path=PREREG_PATH,
                        frozen_preregistration_sha256=PREREG_HASH,
                        mock_rehearsal_receipt_path=mock_path,
                        mock_rehearsal_sha256="0" * 64,
                        output_dir=Path(temp) / "run",
                    )
        self.assertTrue(fixed)

    def test_physical_gate_rejects_local_image_hash_mismatch_before_com_open(self) -> None:
        mutations = (
            ("receiver", "safe-RX artifact hash"),
            ("source", "COM24 TX image hash"),
        )
        for section, message in mutations:
            with self.subTest(section=section), tempfile.TemporaryDirectory() as temp:
                frozen = copy.deepcopy(PLAN)
                frozen["status"] = "FROZEN"
                sha_key = "sha256" if section == "receiver" else "artifact_sha256"
                frozen["devices_and_fixed_configuration"][section][sha_key] = "0" * 64
                plan_path = Path(temp) / "preregistration-v4.json"
                plan_path.write_text(json.dumps(frozen), encoding="utf-8")
                plan_hash = pilot.sha256_file(plan_path)
                with patch.object(pilot, "_open_serial", side_effect=AssertionError("COM must not open")):
                    with self.assertRaisesRegex(pilot.V4PilotError, message):
                        pilot.run_physical(
                            preregistration_path=plan_path,
                            frozen_preregistration_sha256=plan_hash,
                            mock_rehearsal_receipt_path=Path(temp) / "not-needed-mock.json",
                            mock_rehearsal_sha256="0" * 64,
                            output_dir=Path(temp) / "run",
                        )

    def test_iqsend_elapsed_and_sample_count_tolerances_are_enforced(self) -> None:
        valid = {
            "result": "PASS",
            "command": pilot.IQS_COMMAND,
            "duration_ms": pilot.IQS_DURATION_MS,
            "config": {
                "input_rate_hz": 16_000_000, "decimation": 128, "bits": 8,
                "shift": 7, "mode": 0, "center_mhz": 2412,
            },
            "device_report": {
                "elapsed_us": 4_510_000, "frames": 1, "status": 0,
                "drops": 0, "abandoned": 0, "stopped_by_host": 0,
            },
            "sample_count": 562_500 + 5_625,
            "frame_count": 1,
            "frames": [{"sample_index": 0}],
            "errors": [],
            "rxidle": "RXIDLE",
            "final_safeinfo": pilot.V3.SAFEINFO,
        }
        pilot._validate_iqs_receipt(valid)
        too_slow = copy.deepcopy(valid)
        too_slow["device_report"]["elapsed_us"] += 1
        with self.assertRaisesRegex(pilot.V4PilotError, "±10 ms"):
            pilot._validate_iqs_receipt(too_slow)
        too_many = copy.deepcopy(valid)
        too_many["sample_count"] += 1
        with self.assertRaisesRegex(pilot.V4PilotError, "±1 percent"):
            pilot._validate_iqs_receipt(too_many)


if __name__ == "__main__":
    unittest.main()

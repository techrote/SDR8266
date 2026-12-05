from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rxrawreg023_analysis import analyze_one_shot
from sdr8266.rxrawreg023_finalizer import (
    BUILD_IMAGE_BYTES,
    BUILD_IMAGE_SHA256,
    BUILD_RECEIPT_PATH,
    BUILD_RECEIPT_SHA256,
    EXPERIMENT_ID,
    IDENTITY_SCHEMA,
    PLAN_SHA256,
    RESTORE_BUILD_SHA256,
    RESTORE_IMAGE_BYTES,
    RESTORE_IMAGE_SHA256,
    RESTORE_IMAGE_PATH,
    RESTORE_SOURCE_OFF_SCHEMA,
    ROLE_PREFLIGHT_SCHEMA,
    ROM_IDENTITY_SCHEMA,
    finalize_one_shot,
)
from sdr8266.rxrawreg023 import (
    ATTEMPT_LOCK_SCHEMA, parse_rx_end_023, replay_capture_023,
)
from tests.test_rxrawreg023 import _capture_fixture


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _write_json(path: Path, value: dict) -> Path:
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return path


def _tx_status() -> dict:
    return {
        "chip": "ESP8266EX", "flash_bytes": 4 * 1024 * 1024,
        "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
        "cpu_mhz": 80, "radio": "off", "tx_window_ms": 0,
        "shutdown_checks_passed": True, "tone_gate_off_readback": True,
        "pbus_teardown_ok": True, "manual_mode_off_readback": True,
        "wifi_off_readback": True, "tx_clock_disable_issued": True,
        "tx_clock_readback": False,
    }


def _devices(ports: dict[str, str], *, candidate: bool = False) -> dict[str, dict]:
    profiles = {
        "Board A": ("sdr8266-rawburst", "0.1.3", 80, 115200),
        "Board B": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
        "Board C": (("sdr8266-rx-iqest", "0.2.3-rawreg", 160, 460800)
                    if candidate else
                    ("sdr8266-rawburst", "0.1.5", 160, 460800)),
    }
    devices: dict[str, dict] = {}
    for board, (firmware, version, cpu_mhz, baud) in profiles.items():
        if board == "Board B":
            status = _tx_status()
        else:
            status = {
                "chip": "ESP8266EX", "flash_bytes": 4 * 1024 * 1024,
                "firmware": firmware, "version": version,
                "cpu_mhz": cpu_mhz, "radio": "off",
            }
        if board == "Board C" and candidate:
            status["serial_baud"] = baud
        devices[board] = {
            "port_locator": ports[board], "host_baud": baud,
            "radio_off_verified": True, "status_result": "PASS",
            "firmware_status": status,
        }
        if board == "Board B":
            devices[board]["gate_response"] = "TG 0 0 0 0"
    return devices


class RxRawreg023FinalizerTests(unittest.TestCase):
    def _bundle(self, *, begin_elapsed_ns: int = 100_000_000) -> tuple[dict, Path]:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        run = root / "one-shot"
        run.mkdir()
        fixed_prefix_patch = patch(
            "sdr8266.rxrawreg023_finalizer.FIXED_CAPTURE_PREFIX",
            run / "capture-001",
        )
        fixed_prefix_patch.start()
        self.addCleanup(fixed_prefix_patch.stop)
        fixed_lock_patch = patch(
            "sdr8266.rxrawreg023_finalizer.ATTEMPT_LOCK_PATH",
            run / "attempt-lock.json",
        )
        fixed_lock_patch.start()
        self.addCleanup(fixed_lock_patch.stop)
        now = datetime.now(timezone.utc).replace(microsecond=0)
        completed = lambda delta: (now - delta).isoformat().replace("+00:00", "Z")
        ports = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}

        baseline = _write_json(run / "baseline.json", {
            "schema": IDENTITY_SCHEMA, "result": "PASS", "serial_accessed": True,
            "created_utc": completed(timedelta(minutes=3)),
            "completed_utc": completed(timedelta(minutes=3)),
            "ports_by_board": ports, "devices_by_board": _devices(ports),
        })
        baseline_sha = _sha(baseline)

        flash_path = run / "candidate-flash.json"
        flash = {
            "schema": "sdr8266-iqest-rawreg-flash-v1", "result": "PASS",
            "created_utc": completed(timedelta(seconds=170)),
            "completed_utc": completed(timedelta(seconds=150)),
            "write_flash_started_utc": completed(timedelta(seconds=168)),
            "pre_write_checks_completed_utc": completed(timedelta(seconds=169)),
            "readback_result": "PASS", "board": "Board C/right Wemos D1 mini",
            "port": ports["Board C"], "chip": "ESP8266EX",
            "firmware_version": "0.2.3-rawreg", "cpu_mhz": 160,
            "serial_baud": 460800, "flash_bytes": 4 * 1024 * 1024,
            "preflight_result": "PASS", "preflight_radio_off": True,
            "image_file": "firmware.bin", "image_bytes": BUILD_IMAGE_BYTES,
            "image_sha256": BUILD_IMAGE_SHA256,
            "readback_sha256": BUILD_IMAGE_SHA256,
            "build_receipt_sha256": BUILD_RECEIPT_SHA256,
            "identity_preflight_sha256": baseline_sha,
            "identity_preflight_completed_utc": completed(timedelta(minutes=3)),
            "rom_identity_receipt_file": "rom-identity.json",
            "rom_identity_receipt_sha256": "0" * 64,
            "rom_chip_id_sha256_expected": "a" * 64,
            "rom_chip_id_sha256_observed": "a" * 64,
            "rom_chip_id_query_completed_utc": completed(timedelta(seconds=172)),
            "rom_identity_match": "PASS",
            "selected_port_validation": "PASS",
            "pre_write_source_off_check": {
                "schema": RESTORE_SOURCE_OFF_SCHEMA,
                "result": "PASS",
                "completed_utc": completed(timedelta(seconds=171)),
                "ports_by_board": ports,
                "board_b_gate_response": "TG 0 0 0 0",
                "devices_by_board": {
                    "Board A": {
                        "firmware": "sdr8266-rawburst", "version": "0.1.3",
                        "cpu_mhz": 80, "chip": "ESP8266EX",
                        "flash_bytes": 4 * 1024 * 1024, "radio": "off",
                    },
                    "Board B": _tx_status() | {
                        "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
                    },
                },
            },
            "host_execution_provenance": {
                "git_head": "d" * 40,
                "hosted_ci_head_sha": "d" * 40,
                "hosted_ci_run_ids": {
                    "SDR8266 qualification:push": 101,
                    "SDR8266 qualification:pull_request": 102,
                    "Receiver inference offline laboratory:pull_request": 103,
                },
                "hosted_ci_completed_at_utc_by_run": {
                    "101": completed(timedelta(minutes=4)),
                    "102": completed(timedelta(minutes=4, seconds=10)),
                    "103": completed(timedelta(minutes=4, seconds=20)),
                },
                "hosted_ci": {
                    "result": "PASS", "head_sha": "d" * 40,
                    "head_branch": "research/iqest-command-accept-timing-001",
                    "pull_request": 32,
                    "runs": [
                        {
                            "workflow": "SDR8266 qualification", "event": "push",
                            "pull_request": None, "run_id": 101, "conclusion": "success",
                            "head_sha": "d" * 40,
                            "head_branch": "research/iqest-command-accept-timing-001",
                            "completed_at_utc": completed(timedelta(minutes=4)),
                        },
                        {
                            "workflow": "SDR8266 qualification", "event": "pull_request",
                            "pull_request": 32, "run_id": 102, "conclusion": "success",
                            "head_sha": "d" * 40,
                            "head_branch": "research/iqest-command-accept-timing-001",
                            "completed_at_utc": completed(timedelta(minutes=4, seconds=10)),
                        },
                        {
                            "workflow": "Receiver inference offline laboratory",
                            "event": "pull_request", "pull_request": 32,
                            "run_id": 103, "conclusion": "success",
                            "head_sha": "d" * 40,
                            "head_branch": "research/iqest-command-accept-timing-001",
                            "completed_at_utc": completed(timedelta(minutes=4, seconds=20)),
                        },
                    ],
                },
            },
        }
        _write_json(flash_path, flash)
        flash_sha = _sha(flash_path)

        role_path = run / "candidate-role.json"
        role = {
            "schema": ROLE_PREFLIGHT_SCHEMA, "result": "PASS",
            "completed_utc": completed(timedelta(seconds=90)),
            "ports_by_board": ports,
            "serial_ports_opened": [ports["Board A"], ports["Board B"], ports["Board C"]],
            "s3_endpoints_opened": False, "failures": [],
            "devices_by_board": _devices(ports, candidate=True),
        }
        _write_json(role_path, role)
        role_sha = _sha(role_path)

        rom_path = run / "rom-identity.json"
        rom_id_sha = "a" * 64
        rom = {
            "schema": ROM_IDENTITY_SCHEMA, "result": "PASS",
            "board": "Board C/right Wemos D1 mini", "port": ports["Board C"],
            "chip_family": "ESP8266EX", "live_board_c_status_result": "PASS",
            "identity_preflight_sha256": baseline_sha,
            "rom_chip_id_sha256": rom_id_sha,
            "completed_utc": completed(timedelta(seconds=175)),
        }
        _write_json(rom_path, rom)
        rom_sha = _sha(rom_path)
        flash["rom_identity_receipt_sha256"] = rom_sha
        flash["rom_identity_completed_utc"] = rom["completed_utc"]
        _write_json(flash_path, flash)
        flash_sha = _sha(flash_path)

        accept, begin_wire, frame_wire, end_wire = _capture_fixture()
        terminal = end_wire.decode("ascii").strip()
        last_iq = int(terminal.split("last_iq_ccount=")[1].split()[0])
        end_wire = end_wire.replace(b"\r\n", b"\n")
        diagnostic = parse_rx_end_023(end_wire, require_timing=True)
        wire_path = run / "capture-001.s26wire"
        wire = frame_wire + end_wire
        wire_path.write_bytes(wire)
        # The capture/replay protocol records the wire digest in lowercase hex.
        wire_sha = hashlib.sha256(wire_path.read_bytes()).hexdigest()

        provenance = dict(flash)
        provenance.update({
            "flash_receipt_file": flash_path.name,
            "flash_receipt_sha256": flash_sha,
            "build_receipt_file": BUILD_RECEIPT_PATH.name,
            "build_receipt_path": BUILD_RECEIPT_PATH.as_posix(),
        })
        accept_elapsed_ns = 100_000_000
        begin_result = "PASS" if begin_elapsed_ns <= 200_000_000 else "FAIL"
        capture = {
            "schema": "sdr8266-iqest-raw-register-023-capture-v1",
            "result": "PASS" if begin_result == "PASS" else "FAIL",
            "failure": None,
            "capture_data_status": "COMPLETE",
            "device_alias": "Board C/right Wemos D1 mini", "port": ports["Board C"],
            "firmware_identity_expected": {
                "chip": "ESP8266EX", "version": "0.2.3-rawreg",
                "cpu_mhz": 160, "serial_baud": 460800,
                "flash_bytes": 4 * 1024 * 1024, "image_sha256": BUILD_IMAGE_SHA256,
            },
            "firmware": {
                "firmware": "sdr8266-rx-iqest", "version": "0.2.3-rawreg",
                "chip": "ESP8266EX", "cpu_mhz": 160, "serial_baud": 460800,
                "flash_bytes": 4 * 1024 * 1024, "radio": "off",
                "rx_gain_capture_profile": "sp8esa-rf0-vga0",
                "rx_gain_capture_rf": 0, "rx_gain_capture_vga": 0,
                "rx_gain_state": "agc", "rx_gain_restore_ok": True,
                "raw_register_capture_supported": True,
                "rawreg_accept_ccount_supported": True,
                "rawreg_latency_diagnostics_supported": True,
            },
            "firmware_readback_provenance": provenance,
            "capture_profile": {
                "channel": 1, "sample_count": 64, "window_k": 11,
                "decimation": 16, "pll_offset_units": 0,
            },
            "owned_source_label": "Board B source off; no TX commanded",
            "receiver_preparation": {
                "gain_profile": "sp8esa-rf0-vga0", "rf_gain_code": 0,
                "vga_gain_code": 0, "readback_verified": True,
                "pll_offset_units": 0,
            },
            "capture_command_attempted": True,
            "capture_command_write_returned": True,
            "host_execution_provenance": {
                "experiment_id": EXPERIMENT_ID, "verification_result": "PASS",
                "git_head": "d" * 40, "source_freeze_sha256": "b" * 64,
                "plan_sha256": PLAN_SHA256,
                "hosted_ci_run_ids": {
                    "SDR8266 qualification:push": 101,
                    "SDR8266 qualification:pull_request": 102,
                    "Receiver inference offline laboratory:pull_request": 103,
                },
                "hosted_ci_completed_at_utc_by_run": {
                    "101": completed(timedelta(minutes=4)),
                    "102": completed(timedelta(minutes=4, seconds=10)),
                    "103": completed(timedelta(minutes=4, seconds=20)),
                },
                "execution_counts": {"capture_attempts": 1, "retries": 0, "tx_commands": 0},
            },
            "host_gate": {
                "limit_ns": 200_000_000, "rx_accept": "PASS",
                "rx_accept_elapsed_ns": accept_elapsed_ns,
                "rx_begin": begin_result, "rx_begin_elapsed_ns": begin_elapsed_ns,
                "result": begin_result,
            },
            "post_terminal_quiet_check": {"result": "PASS", "window_ns": 25_000_000},
            "partial_observation_tail_bytes": 0,
            "partial_observation_tail_discarded_bytes": 0,
            "frame_stats": {
                "expected": 27, "valid": 27, "crc_errors": 0,
                "sequence_gaps": 0, "duplicate_or_reordered": 0,
                "malformed": 0, "resync_bytes": 0,
            },
            "terminal_acknowledgment_received": True,
            "rx_begin_line": begin_wire.decode("ascii").strip(),
            "rx_end_line": terminal,
            "raw_register_timing_diagnostic": diagnostic,
            "raw_wire_file": wire_path.name, "raw_wire_sha256": wire_sha,
            "raw_wire_bytes": len(wire),
        }
        attempt_lock_path = run / "attempt-lock.json"
        attempt_id = "fixture-attempt-001"
        lock = {
            "schema": ATTEMPT_LOCK_SCHEMA,
            "experiment_id": EXPERIMENT_ID,
            "attempt_id": attempt_id,
            "source_commit": "d" * 40,
            "hosted_ci_run_ids": capture["host_execution_provenance"]["hosted_ci_run_ids"],
            "hosted_ci_completed_at_utc_by_run": capture["host_execution_provenance"]["hosted_ci_completed_at_utc_by_run"],
            "candidate_image_sha256": BUILD_IMAGE_SHA256,
            "build_receipt_sha256": BUILD_RECEIPT_SHA256,
            "flash_receipt_sha256": flash_sha,
            "baseline_preflight_sha256": baseline_sha,
            "rom_identity_receipt_sha256": rom_sha,
            "plan_sha256": PLAN_SHA256,
            "source_freeze_sha256": "b" * 64,
            "device_alias": "Board C/right Wemos D1 mini",
            "port": ports["Board C"],
            "capture_prefix_basename": "capture-001",
            "capture_receipt_name": "capture-001.capture.json",
            "raw_wire_name": wire_path.name,
        }
        _write_json(attempt_lock_path, lock)
        capture["attempt_lock"] = {
            "schema": ATTEMPT_LOCK_SCHEMA, "path": attempt_lock_path.name,
            "sha256": _sha(attempt_lock_path), "attempt_id": attempt_id,
        }
        capture_path = _write_json(run / "capture-001.capture.json", capture)
        capture_sha = _sha(capture_path)
        replay = replay_capture_023(capture_path)
        replay_path = _write_json(run / "capture-001.replay.json", replay)
        analysis = analyze_one_shot(capture_path, replay_path)
        analysis_path = _write_json(run / "capture-001.analysis.json", analysis)

        restore_path = run / "restoration.json"
        restore = {
            "schema": "sdr8266-iqest-rawreg-restoration-v2", "result": "PASS",
            "created_utc": completed(timedelta(seconds=70)),
            "completed_utc": completed(timedelta(seconds=60)),
            "board": "Board C/right Wemos D1 mini", "port": ports["Board C"],
            "recovery_mode": False, "radio_off_verified": True,
            "restore_firmware": "sdr8266-rawburst 0.1.5",
            "restore_cpu_mhz": 160, "restore_serial_baud": 460800,
            "restore_flash_bytes": 4 * 1024 * 1024,
            "write_flash_result": "PASS", "readback_result": "PASS",
            "restore_image_file": RESTORE_IMAGE_PATH.name,
            "restore_image_bytes": RESTORE_IMAGE_BYTES,
            "restore_image_sha256": RESTORE_IMAGE_SHA256,
            "readback_sha256": RESTORE_IMAGE_SHA256,
            "restore_build_receipt_sha256": RESTORE_BUILD_SHA256,
            "candidate_build_receipt_sha256": BUILD_RECEIPT_SHA256,
            "candidate_image_sha256": BUILD_IMAGE_SHA256,
            "candidate_flash_receipt_file": flash_path.name,
            "candidate_flash_receipt_sha256": flash_sha,
            "preflight_sha256": baseline_sha,
            "candidate_role_preflight_file": role_path.name,
            "candidate_role_preflight_sha256": role_sha,
            "rom_identity_receipt_file": rom_path.name,
            "rom_identity_receipt_sha256": rom_sha,
            "rom_identity_match": "PASS",
            "rom_chip_id_sha256_expected": rom_id_sha,
            "rom_chip_id_sha256_observed": rom_id_sha,
            "prewrite_source_off_check": {
                "schema": RESTORE_SOURCE_OFF_SCHEMA,
                "result": "PASS", "completed_utc": completed(timedelta(seconds=65)),
                "ports_by_board": ports,
                "board_b_gate_response": "TG 0 0 0 0",
                "devices_by_board": {
                    "Board A": {
                        "firmware": "sdr8266-rawburst", "version": "0.1.3",
                        "cpu_mhz": 80, "chip": "ESP8266EX",
                        "flash_bytes": 4 * 1024 * 1024, "radio": "off",
                    },
                    "Board B": _tx_status() | {
                        "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
                    },
                },
            },
            "status": {
                "firmware": "sdr8266-rawburst", "version": "0.1.5",
                "chip": "ESP8266EX", "flash_bytes": 4 * 1024 * 1024,
                "cpu_mhz": 160, "serial_baud": 460800,
                "radio": "off", "map_safe": True,
            },
        }
        _write_json(restore_path, restore)

        final_state = _write_json(run / "final-state.json", {
            "schema": IDENTITY_SCHEMA, "result": "PASS", "serial_accessed": True,
            "completed_utc": completed(timedelta(seconds=30)),
            "ports_by_board": ports, "devices_by_board": _devices(ports),
        })
        args = {
            "capture_path": capture_path, "replay_path": replay_path,
            "analysis_path": analysis_path,
            "candidate_flash_receipt_path": flash_path,
            "baseline_preflight_path": baseline,
            "restoration_path": restore_path,
            "candidate_role_preflight_path": role_path,
            "rom_identity_path": rom_path,
            "final_state_path": final_state,
            "output_path": run / "finalization.json",
            "attempt_lock_path": attempt_lock_path,
            "now": now,
        }
        return args, run

    def test_valid_one_shot_closeout_binds_all_artifacts_and_restoration(self) -> None:
        args, _run = self._bundle()
        result = finalize_one_shot(**args)
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["capture_count"], 1)
        self.assertEqual(result["execution_counts"], {
            "capture_attempts": 1, "retries": 0, "tx_commands": 0,
        })
        self.assertEqual(result["custom_tx_commanded"], False)
        self.assertEqual(result["restoration_integrity"], "PASS")
        self.assertEqual(result["final_radio_off"], "PASS")
        self.assertEqual(result["source_association"], "NOT-TESTED")
        self.assertEqual(result["calibrated_interpretation"], "NOT-TESTED")
        self.assertEqual(result["artifacts"]["candidate_build_receipt"]["sha256"],
                         BUILD_RECEIPT_SHA256)
        self.assertEqual(result["artifacts"]["restoration"]["image_sha256"],
                         RESTORE_IMAGE_SHA256)
        self.assertEqual(result["artifacts"]["attempt_lock"]["file"], "attempt-lock.json")

    def test_finalizer_rejects_missing_experiment_attempt_lock(self) -> None:
        args, _run = self._bundle()
        Path(args["attempt_lock_path"]).unlink()
        with self.assertRaisesRegex(FileNotFoundError, "attempt lock"):
            finalize_one_shot(**args)

    def test_finalizer_rejects_tampered_experiment_attempt_lock(self) -> None:
        args, _run = self._bundle()
        lock_path = Path(args["attempt_lock_path"])
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
        lock["attempt_id"] = "different-attempt"
        _write_json(lock_path, lock)
        with self.assertRaisesRegex(ValueError, "attempt lock"):
            finalize_one_shot(**args)

    def test_finalizer_rejects_capture_outside_fixed_one_shot_path(self) -> None:
        args, run = self._bundle()
        alternate = run / "alternate.capture.json"
        alternate.write_bytes(Path(args["capture_path"]).read_bytes())
        args["capture_path"] = alternate
        with self.assertRaisesRegex(ValueError, "fixed one-shot capture receipt"):
            finalize_one_shot(**args)

    def test_finalizer_rejects_alternate_attempt_lock_path(self) -> None:
        args, run = self._bundle()
        alternate = run / "alternate-lock.json"
        alternate.write_bytes(Path(args["attempt_lock_path"]).read_bytes())
        args["attempt_lock_path"] = alternate
        with self.assertRaisesRegex(ValueError, "fixed experiment-wide attempt lock"):
            finalize_one_shot(**args)

    def test_tampered_capture_wire_replay_or_analysis_hash_is_rejected(self) -> None:
        for artifact_key in ("wire", "replay", "analysis"):
            with self.subTest(artifact=artifact_key):
                args, _run = self._bundle()
                target = {
                    "wire": args["capture_path"].parent / "capture-001.s26wire",
                    "replay": args["replay_path"],
                    "analysis": args["analysis_path"],
                }[artifact_key]
                target.write_bytes(target.read_bytes() + b"tampered")
                with self.assertRaises(ValueError):
                    finalize_one_shot(**args)

    def test_host_gate_failure_remains_fail_while_restoration_passes(self) -> None:
        args, _run = self._bundle(begin_elapsed_ns=200_000_001)
        result = finalize_one_shot(**args)
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["host_gates"]["rx_begin"], "FAIL")
        self.assertEqual(result["acquisition_integrity"], "PASS")
        self.assertEqual(result["receiver_local_timing"], "PASS")
        self.assertEqual(result["restoration_integrity"], "PASS")
        self.assertEqual(result["final_radio_off"], "PASS")

    def test_post_terminal_close_failure_cannot_finalize_as_pass(self) -> None:
        args, _run = self._bundle()
        capture = json.loads(args["capture_path"].read_text(encoding="utf-8"))
        capture["result"] = "FAIL"
        capture["failure"] = {
            "stage": "serial connection close", "type": "OSError",
            "message": "connection close failed after RX_END", "timed_out": False,
        }
        _write_json(args["capture_path"], capture)
        _write_json(args["replay_path"], replay_capture_023(args["capture_path"]))
        _write_json(args["analysis_path"], analyze_one_shot(
            args["capture_path"], args["replay_path"]))

        result = finalize_one_shot(**args)

        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["acquisition_integrity"], "FAIL")
        self.assertEqual(result["host_gates"]["rx_begin"], "PASS")
        self.assertEqual(result["restoration_integrity"], "PASS")

    def test_invalid_restoration_is_recorded_as_fail_without_erasing_rx_gates(self) -> None:
        args, _run = self._bundle()
        restoration = json.loads(args["restoration_path"].read_text(encoding="utf-8"))
        restoration["readback_sha256"] = "0" * 64
        _write_json(args["restoration_path"], restoration)
        result = finalize_one_shot(**args)
        self.assertEqual(result["result"], "FAIL")
        self.assertEqual(result["acquisition_integrity"], "PASS")
        self.assertEqual(result["host_gates"]["rx_begin"], "PASS")
        self.assertEqual(result["restoration_integrity"], "FAIL")
        self.assertEqual(result["final_radio_off"], "FAIL")
        self.assertTrue(result["restoration_errors"])

    def test_recovery_mode_accepts_live_source_off_without_candidate_role_preflight(self) -> None:
        args, _run = self._bundle()
        restoration = json.loads(args["restoration_path"].read_text(encoding="utf-8"))
        restoration["recovery_mode"] = True
        restoration["candidate_role_preflight_file"] = None
        restoration["candidate_role_preflight_sha256"] = None
        _write_json(args["restoration_path"], restoration)
        args.pop("candidate_role_preflight_path")

        result = finalize_one_shot(**args)

        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["restoration_integrity"], "PASS")
        self.assertEqual(result["final_radio_off"], "PASS")
        self.assertIsNone(result["artifacts"]["candidate_role_preflight"])
        self.assertEqual(result["acquisition_integrity"], "PASS")
        self.assertEqual(result["host_gates"]["rx_begin"], "PASS")

    def test_recovery_mode_rejects_absent_or_failed_live_source_off(self) -> None:
        for mutation in ("absent", "failed", "wrong_gate", "active_tx"):
            with self.subTest(source_off=mutation):
                args, _run = self._bundle()
                restoration = json.loads(args["restoration_path"].read_text(encoding="utf-8"))
                restoration["recovery_mode"] = True
                restoration["candidate_role_preflight_file"] = None
                restoration["candidate_role_preflight_sha256"] = None
                if mutation == "absent":
                    del restoration["prewrite_source_off_check"]
                else:
                    check = restoration["prewrite_source_off_check"]
                    if mutation == "failed":
                        check["result"] = "FAIL"
                    elif mutation == "wrong_gate":
                        check["board_b_gate_response"] = "TG 0 1 0 0"
                    else:
                        check["devices_by_board"]["Board B"]["tx_window_ms"] = 1
                _write_json(args["restoration_path"], restoration)
                args.pop("candidate_role_preflight_path")

                result = finalize_one_shot(**args)

                self.assertEqual(result["result"], "FAIL")
                self.assertEqual(result["restoration_integrity"], "FAIL")
                self.assertEqual(result["acquisition_integrity"], "PASS")
                self.assertEqual(result["host_gates"]["rx_begin"], "PASS")
                self.assertTrue(result["restoration_errors"])

    def test_recovery_mode_requires_explicit_null_role_binding(self) -> None:
        for field, value in (("candidate_role_preflight_file", "role.json"),
                             ("candidate_role_preflight_sha256", "a" * 64)):
            with self.subTest(field=field):
                args, _run = self._bundle()
                restoration = json.loads(args["restoration_path"].read_text(encoding="utf-8"))
                restoration["recovery_mode"] = True
                restoration["candidate_role_preflight_file"] = None
                restoration["candidate_role_preflight_sha256"] = None
                restoration[field] = value
                _write_json(args["restoration_path"], restoration)
                args.pop("candidate_role_preflight_path")

                result = finalize_one_shot(**args)

                self.assertEqual(result["result"], "FAIL")
                self.assertEqual(result["restoration_integrity"], "FAIL")
                self.assertEqual(result["acquisition_integrity"], "PASS")
                self.assertTrue(result["restoration_errors"])


if __name__ == "__main__":
    unittest.main()

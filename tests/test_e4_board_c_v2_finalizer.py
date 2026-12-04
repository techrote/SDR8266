"""Synthetic offline failure-injection tests for the Board C v2 finalizer."""

from __future__ import annotations

import copy
import hashlib
import importlib
import json
import struct
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import e4_board_c_v2_finalizer as finalizer
from sdr8266 import e4_board_c_v2_bundle as bundle
from sdr8266 import e4_board_c_v2_journal as journal_module
from sdr8266.e4_board_c_v2_plan import DEFAULT_PLAN, _compact_json_sha256

try:
    _physical_replay_test_module = importlib.import_module("test_e4_board_c_v2_physical_replay")
except ModuleNotFoundError:
    _physical_replay_test_module = importlib.import_module("tests.test_e4_board_c_v2_physical_replay")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=False, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def _state_info(version: str) -> dict[str, Any]:
    return {
        "chip": "ESP8266EX",
        "firmware": "sdr8266-tx-fixed-2412",
        "version": version,
        "radio": "off",
        "tx_window_ms": 0,
        "shutdown_checks_passed": True,
        "tone_gate_off_readback": True,
        "pbus_teardown_ok": True,
        "manual_mode_off_readback": True,
        "wifi_off_readback": True,
        "tx_clock_disable_issued": True,
        "tx_clock_readback": False,
    }


def _board_state(plan: dict[str, Any], alias: str, phase: str) -> dict[str, Any]:
    profile_phase = "session" if phase == "runtime_preflight" else "original"
    profile = plan["role_profiles"][alias][profile_phase]
    board = {
        "device_alias": alias,
        "chip": "ESP8266EX",
        "flash_bytes": 4 * 1024 * 1024,
        "firmware": profile["firmware"],
        "version": profile["version"],
        "cpu_mhz": profile["cpu_mhz"],
        "serial_baud": profile["serial_baud"],
        "app_image_sha256": profile["app_image_sha256"],
        "radio": "off",
    }
    if alias == "Board B":
        board.update(_state_info(profile["version"]))
        board.update({"device_alias": alias, "flash_bytes": 4 * 1024 * 1024,
                      "cpu_mhz": profile["cpu_mhz"], "serial_baud": profile["serial_baud"],
                      "app_image_sha256": profile["app_image_sha256"]})
    return board


def _device_state(plan: dict[str, Any], plan_hash: str, phase: str, created_utc: str) -> dict[str, Any]:
    return {
        "schema": finalizer.DEVICE_STATE_SCHEMA,
        "claim_class": "PHYSICAL",
        "result": "PASS",
        "phase": phase,
        "plan_sha256": plan_hash,
        "created_utc": created_utc,
        "all_radios_off_verified": True,
        "boards": {alias: _board_state(plan, alias, phase) for alias in finalizer.BOARD_ORDER},
    }


def _physical_transaction_fixture(*, wrong_prepare_link: bool = False) -> dict[str, Any]:
    """Build synthetic prepare/restore journals with ordered test timestamps."""
    physical = _physical_replay_test_module.PhysicalReplayTests()
    physical.setUp()
    original_append = journal_module.E4BoardCV2Journal.append
    counts = {"prep": 0, "restore": 0}
    starts = {
        "prep": datetime(2026, 12, 3, 10, 1, tzinfo=timezone.utc),
        "restore": datetime(2026, 12, 3, 10, 6, tzinfo=timezone.utc),
    }

    def append_with_ordered_test_time(self: Any, event: Any) -> Any:
        phase = self.transaction_dir.name
        if phase not in counts:
            raise AssertionError("unexpected synthetic journal directory")
        counts[phase] += 1
        timestamp = (starts[phase] + timedelta(seconds=counts[phase])).isoformat(
            timespec="microseconds",
        ).replace("+00:00", "Z")
        with patch.object(journal_module, "_recorded_utc", return_value=timestamp):
            return original_append(self, event)

    try:
        with patch.object(journal_module.E4BoardCV2Journal, "append", append_with_ordered_test_time):
            if wrong_prepare_link:
                paths = physical._build_bundle(
                    restore_bindings_mutator=lambda bindings: bindings.update(
                        preparation_receipt_sha256="0" * 64,
                    ),
                )
            else:
                paths = physical._build_bundle()
        prepare_path, restore_path = paths
        transaction_files = {
            prepare_path: (physical.root / prepare_path).read_bytes(),
            "prep/events.jsonl": (physical.root / "prep" / "events.jsonl").read_bytes(),
            restore_path: (physical.root / restore_path).read_bytes(),
            "restore/events.jsonl": (physical.root / "restore" / "events.jsonl").read_bytes(),
        }
        return {
            "plan": physical.plan,
            "plan_bytes": physical.plan_bytes,
            "seed_receipt_bytes": physical.seed_bytes,
            "ports_by_board": dict(physical.ports),
            "transaction_evidence_files": transaction_files,
            "prepare_terminal_path": prepare_path,
            "restore_terminal_path": restore_path,
        }
    finally:
        physical.tearDown()


def _idle_status(plan: dict[str, Any], created_utc: str) -> dict[str, Any]:
    profile = plan["role_profiles"]["Board A"]["session"]
    return {
        "result": "PASS",
        "claim_class": "PHYSICAL",
        "device_alias": "Board A",
        "action": "status",
        "query_baud": profile["serial_baud"],
        "created_utc": created_utc,
        "radio_off_verified": True,
        "firmware": {
            "chip": "ESP8266EX",
            "firmware": profile["firmware"],
            "version": profile["version"],
            "cpu_mhz": profile["cpu_mhz"],
            "radio": "off",
            "flash_bytes": 4 * 1024 * 1024,
        },
    }


def _make_inputs() -> dict[str, Any]:
    physical = _physical_transaction_fixture()
    plan = physical["plan"]
    plan_bytes = physical["plan_bytes"]
    seed_receipt_bytes = physical["seed_receipt_bytes"]
    plan_hash = _sha(plan_bytes)
    schedule_hash = _compact_json_sha256(plan["schedule"])

    preflight = _device_state(plan, plan_hash, "preflight", "2026-12-03T10:00:00Z")
    runtime = _device_state(plan, plan_hash, "runtime_preflight", "2026-12-03T10:02:00Z")
    postrun = _device_state(plan, plan_hash, "postrun", "2026-12-03T10:10:00Z")
    preflight_bytes = _json_bytes(preflight)
    runtime_preflight_bytes = _json_bytes(runtime)
    postrun_bytes = _json_bytes(postrun)
    physical_bundle = {
        "seed_receipt_bytes": seed_receipt_bytes,
        "ports_by_board": physical["ports_by_board"],
        "transaction_evidence_files": physical["transaction_evidence_files"],
        "prepare_terminal_path": physical["prepare_terminal_path"],
        "restore_terminal_path": physical["restore_terminal_path"],
        "preflight_receipt_bytes": preflight_bytes,
        "runtime_preflight_receipt_bytes": runtime_preflight_bytes,
        "postrun_receipt_bytes": postrun_bytes,
    }
    session = {
        "schema": finalizer.SESSION_SCHEMA,
        "claim_class": "PHYSICAL",
        "result": "PASS",
        "plan_sha256": plan_hash,
        "receiver_board": "Board C",
        "source_board": "Board B",
        "idle_board": "Board A",
        "identities_verified": True,
        "all_radios_off_verified": True,
        "original_images_restored_and_read_back": True,
        "preflight": preflight,
        "runtime_preflight": runtime,
        "postrun": postrun,
    }
    session["physical_evidence"] = bundle.build_session_physical_evidence_binding(
        plan_bytes=plan_bytes,
        seed_receipt_bytes=seed_receipt_bytes,
        ports_by_board=physical["ports_by_board"],
        transaction_evidence_files=physical["transaction_evidence_files"],
        prepare_terminal_path=physical["prepare_terminal_path"],
        restore_terminal_path=physical["restore_terminal_path"],
        capture_manifest_bytes=_json_bytes({
            "plan_sha256": plan_hash, "schedule_sha256": schedule_hash,
            "records": [{} for _ in range(36)],
        }),
        preflight_receipt_bytes=preflight_bytes,
        runtime_preflight_receipt_bytes=runtime_preflight_bytes,
        postrun_receipt_bytes=postrun_bytes,
    )
    session_bytes = _json_bytes(session)

    records: list[dict[str, Any]] = []
    evidence_files: dict[str, bytes] = {}
    first_started = "2026-12-03T10:03:00Z"
    last_completed = "2026-12-03T10:04:11Z"
    for planned in plan["schedule"]:
        sequence = planned["sequence"]
        row_start_s = (sequence - 1) * 2
        row_start = f"2026-12-03T10:{3 + row_start_s // 60:02d}:{row_start_s % 60:02d}Z"
        row_end_s = row_start_s + 1
        row_end = f"2026-12-03T10:{3 + row_end_s // 60:02d}:{row_end_s % 60:02d}Z"
        raw_path = f"evidence/row-{sequence:02d}.e4u32"
        raw_bytes = sequence.to_bytes(4, "little") * 1024
        raw_ref = {"path": raw_path, "sha256": _sha(raw_bytes)}
        evidence_files[raw_path] = raw_bytes

        metadata_path = f"evidence/row-{sequence:02d}.e4.json"
        metadata = {
            "format": "SDR8266-E4U32-v1",
            "endianness": "little",
            "register": "0x600005E4",
            "raw_file": Path(raw_path).name,
            "raw_sha256": raw_ref["sha256"],
            "sample_count": 1024,
            "iq_sample_stride": 4,
            "sample_decimation": 16,
            "estimator_window_k": 11,
            "e4_sample_rate_hz_derived": 125000.0,
            "paired_iq_file": f"row-{sequence:02d}.cf32",
        }
        metadata_bytes = _json_bytes(metadata)
        metadata_ref = {"path": metadata_path, "sha256": _sha(metadata_bytes)}
        evidence_files[metadata_path] = metadata_bytes

        cf32_path = f"evidence/row-{sequence:02d}.cf32"
        cf32_bytes = struct.pack("<f", float(sequence)) * (4096 * 2)
        cf32_ref = {"path": cf32_path, "sha256": _sha(cf32_bytes)}
        evidence_files[cf32_path] = cf32_bytes

        cf32_metadata_path = f"evidence/row-{sequence:02d}.cf32.json"
        cf32_metadata = {
            "format": "complex-f32-le-interleaved-iq",
            "claim_class": "PHYSICAL",
            "device_alias": "Board C",
            "sample_count": 4096,
            "iq_order": "I,Q",
            "scale": "dimensionless linear; not calibrated RF amplitude",
            "capture_mode": "physical-rx-finite-iq-estimator",
            "estimator_channel": 1,
            "estimator_window_k": 11,
            "sample_decimation": 16,
            "requested_pll_offset_units": 0,
            "receiver_prepare_pll_offset_units": 0,
            "sample_rate_hz": 500000.0,
            "e4_holdout": {
                field: planned[field] for field in (
                    "sequence", "capture_id", "block", "pair_index_in_block", "pair_id",
                    "profile", "role", "active_first", "expected_frame_hex",
                )
            },
        }
        cf32_metadata_bytes = _json_bytes(cf32_metadata)
        cf32_metadata_ref = {"path": cf32_metadata_path, "sha256": _sha(cf32_metadata_bytes)}
        evidence_files[cf32_metadata_path] = cf32_metadata_bytes

        source_pre = _state_info("0.1.16")
        source_post = _state_info("0.1.16")
        active = planned["role"] == "active"
        control = None
        if active:
            stop_line = (
                "TX_STOPPED reason=frame-complete radio=off shutdown_checks_passed=1 "
                "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
                "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
                f"previous_active=1 previous_gate_active=1 tx_mode=fixed-ask-frame "
                f"frame_profile_id={planned['profile']} frame_bits_started=40 "
                "frame_symbol_updates=39 frame_max_symbol_lateness_us=73 "
                "pilot_pattern_bits=none long_code_pilot_bits=none long_code_pilot_symbols=0 "
                "previous_pll_offset_units=0 pll_offset_center_restore_issued=0"
            )
            control = {
                "device_alias": "Board B",
                "firmware": source_pre,
                "configuration": {
                    "frame_profile_id": planned["profile"],
                    "frame_hex": planned["expected_frame_hex"],
                    "center_frequency_hz": 2_412_000_000,
                    "apwr_code": 32,
                    "frame_modulation": "ASK",
                    "ask_mark": 32,
                    "ask_space": 63,
                    "tone_code": 0,
                    "space_is_attenuated_carrier": True,
                    "symbol_rate_bps": 100.0 / 3.0,
                    "frame_duration_s": 1.2,
                    "hard_gate_deadline_ms": 1400,
                },
                "arm_command_sent": True,
                "arm_response": (
                    "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
                    "arm_ms=5000 radio=armed"
                ),
                "start_command": (
                    "TX START ASK_LEVEL_FRAME" if planned["profile"] == 0 else
                    f"TX START ASK_LEVEL_FRAME PROFILE {planned['profile']}"
                ),
                "start_response": (
                    f"TX_STARTING mode=fixed-ask-frame frame_profile_id={planned['profile']} "
                    f"frame_hex={planned['expected_frame_hex']} bits=40 symbol_ms=30 "
                    "ask_mark=32 ask_space=63 space_gate=on gate=ASK max_symbol_lateness_us=500 "
                    "sdk_timer_gate_deadline_ms=1400 channel=1 center_mhz=2412 tone_k=0 apwr_code=32 "
                    "analog_scale_return_code=32 measured_rf_power=false"
                ),
                "start_command_sent": True,
                "start_verified": True,
                "frame_complete_verified": True,
                "stop_verified": True,
                "estop_command_sent": False,
                "host_natural_stop_wait_timeout_s": 1.75,
                "frame_stop_response": stop_line,
                "final_info": source_post,
            }
            trace = [
                "INFO", "TX ARM LOW_POWER_ISM_2412", control["start_command"],
                "RX " + stop_line, "INFO",
            ]
        else:
            trace = ["INFO", "INFO"]
        source_state = {
            "schema": finalizer.SOURCE_STATE_SCHEMA,
            "claim_class": "PHYSICAL",
            "result": "PASS",
            "plan_sha256": plan_hash,
            "device_alias": "Board B",
            "capture_id": planned["capture_id"],
            "sequence": planned["sequence"],
            "role": planned["role"],
            "phase": "post_active" if active else "off_capture",
            "created_utc": row_end,
            "pre_info": source_pre,
            "post_info": source_post,
            "command_trace": trace,
            "tx_start_count": 1 if active else 0,
            "start_command_sent": active,
            "start_verified": active,
            "frame_complete_verified": active,
            "stop_verified": True,
            "estop_command_sent": False,
            "frame_profile_id": planned["profile"] if active else None,
            "frame_hex": planned["expected_frame_hex"] if active else None,
            "transmission_control": control,
        }
        source_path = f"evidence/row-{sequence:02d}.source.json"
        source_bytes = _json_bytes(source_state)
        source_ref = {"path": source_path, "sha256": _sha(source_bytes)}
        evidence_files[source_path] = source_bytes

        sidecar_path = f"evidence/row-{sequence:02d}.capture.json"
        sidecar = {
            "schema": finalizer.SIDECAR_SCHEMA,
            "result": "PASS",
            "claim_class": "PHYSICAL",
            "device_alias": "Board C",
            "firmware": {
                "chip": "ESP8266EX",
                "firmware": "sdr8266-rx-iqest",
                "version": "0.1.10",
                "radio": "off",
                "rx_gain_capture_profile": "sp8esa-rf0-vga0",
                "rx_gain_capture_rf": 0,
                "rx_gain_capture_vga": 0,
                "rx_pll_offset_units": 0,
            },
            "channel": 1,
            "requested_samples": 4096,
            "received_samples": 4096,
            "sample_decimation": 16,
            "window_k": 11,
            "receiver_prepared_before_capture": True,
            "receiver_prepare_pll_offset_units": 0,
            "receiver_preparation": {
                "readback_verified": True,
                "gain_profile": "sp8esa-rf0-vga0",
                "rf_gain_code": 0,
                "vga_gain_code": 0,
            },
            "transmitter_state_verified_off": True,
            "transmission_control": control,
            "e4_holdout": {
                field: planned[field] for field in (
                    "sequence", "capture_id", "block", "pair_index_in_block", "pair_id",
                    "profile", "role", "active_first", "expected_frame_hex",
                )
            },
            "e4_series": {
                "raw_file": Path(raw_path).name,
                "raw_sha256": raw_ref["sha256"],
                "metadata_file": Path(metadata_path).name,
                "metadata_sha256": metadata_ref["sha256"],
                "sample_count": 1024,
                "sample_stride": 4,
                "sample_rate_hz_derived": 125000.0,
                "paired_iq_file": cf32_path.split("/")[-1],
            },
            "complex_file": cf32_path.split("/")[-1],
            "complex_sha256": cf32_ref["sha256"],
            "metadata_file": cf32_metadata_path.split("/")[-1],
            "metadata_sha256": cf32_metadata_ref["sha256"],
            "complex_metadata_file": cf32_metadata_path.split("/")[-1],
            "complex_metadata_sha256": cf32_metadata_ref["sha256"],
        }
        sidecar_bytes = _json_bytes(sidecar)
        sidecar_ref = {"path": sidecar_path, "sha256": _sha(sidecar_bytes)}
        evidence_files[sidecar_path] = sidecar_bytes

        binding = {
            "schema": finalizer.BINDING_SCHEMA,
            "claim_class": "PHYSICAL",
            "result": "PASS",
            "plan_sha256": plan_hash,
            "schedule_sha256": schedule_hash,
            **{field: planned[field] for field in (
                "sequence", "capture_id", "block", "pair_index_in_block", "pair_id",
                "profile", "role", "active_first", "expected_frame_hex",
            )},
            "receiver_alias": "Board C",
            "source_alias": "Board B",
            "idle_alias": "Board A",
            "started_utc": row_start,
            "completed_utc": row_end,
            "raw": raw_ref,
            "sidecar": sidecar_ref,
            "metadata": metadata_ref,
            "cf32": cf32_ref,
            "cf32_metadata": cf32_metadata_ref,
            "source_state": source_ref,
        }
        binding_path = f"evidence/row-{sequence:02d}.binding.json"
        binding_bytes = _json_bytes(binding)
        binding_ref = {"path": binding_path, "sha256": _sha(binding_bytes)}
        evidence_files[binding_path] = binding_bytes

        records.append({
            **{field: planned[field] for field in (
                "sequence", "capture_id", "block", "pair_index_in_block", "pair_id",
                "profile", "role", "active_first", "expected_frame_hex",
            )},
            "raw": raw_ref,
            "sidecar": sidecar_ref,
            "metadata": metadata_ref,
            "cf32": cf32_ref,
            "cf32_metadata": cf32_metadata_ref,
            "source_state": source_ref,
            "binding": binding_ref,
            "idle_board_pre_info": _idle_status(
                plan, row_start.replace("Z", ".100Z"),
            ),
            "idle_board_post_info": _idle_status(
                plan, row_start.replace("Z", ".900Z"),
            ),
        })

    manifest = {
        "schema": finalizer.CAPTURE_SCHEMA,
        "claim_class": "PHYSICAL",
        "result": "CAPTURE_COMPLETE_RESTORATION_PENDING",
        "plan_sha256": plan_hash,
        "schedule_sha256": schedule_hash,
        "replay_ready": False,
        "capture_complete": True,
        "planned_rows": 36,
        "completed_rows": 36,
        "created_utc": "2026-12-03T10:02:30Z",
        "capture_started_utc": first_started,
        "capture_completed_utc": last_completed,
        "seed_receipt_sha256": _sha(seed_receipt_bytes),
        "ports_by_board": physical["ports_by_board"],
        "prepare_terminal_path": physical["prepare_terminal_path"],
        "prepare_terminal_sha256": session["physical_evidence"]["prepare"]["terminal_sha256"],
        "prepare_journal_sha256": session["physical_evidence"]["prepare"]["journal_sha256"],
        "preflight_sha256": _sha(preflight_bytes),
        "runtime_preflight_sha256": _compact_json_sha256(runtime),
        "roles": {"receiver_board": "Board C", "source_board": "Board B", "idle_board": "Board A"},
        "failure": None,
        "records": records,
    }
    capture_manifest_bytes = _json_bytes(manifest)
    session["physical_evidence"] = bundle.build_session_physical_evidence_binding(
        plan_bytes=plan_bytes,
        seed_receipt_bytes=seed_receipt_bytes,
        ports_by_board=physical["ports_by_board"],
        transaction_evidence_files=physical["transaction_evidence_files"],
        prepare_terminal_path=physical["prepare_terminal_path"],
        restore_terminal_path=physical["restore_terminal_path"],
        capture_manifest_bytes=capture_manifest_bytes,
        preflight_receipt_bytes=preflight_bytes,
        runtime_preflight_receipt_bytes=runtime_preflight_bytes,
        postrun_receipt_bytes=postrun_bytes,
    )
    session_bytes = _json_bytes(session)
    return {
        "plan_bytes": plan_bytes,
        "capture_manifest_bytes": capture_manifest_bytes,
        "session_bytes": session_bytes,
        "evidence_files": evidence_files,
        "plan": plan,
        "manifest": manifest,
        "session": session,
        "physical_evidence_bundle": physical_bundle,
    }


def _finalize(data: dict[str, Any]) -> dict[str, Any]:
    return finalizer.finalize_e4_board_c_v2(
        data["plan_bytes"], data["capture_manifest_bytes"], data["session_bytes"], data["evidence_files"],
        physical_evidence_bundle=data.get("physical_evidence_bundle"),
    )


def _refresh_manifest(data: dict[str, Any]) -> None:
    data["capture_manifest_bytes"] = _json_bytes(data["manifest"])
    if len(data["manifest"].get("records", [])) != 36:
        return
    physical = data["physical_evidence_bundle"]
    data["session"]["physical_evidence"] = bundle.build_session_physical_evidence_binding(
        plan_bytes=data["plan_bytes"],
        seed_receipt_bytes=physical["seed_receipt_bytes"],
        ports_by_board=physical["ports_by_board"],
        transaction_evidence_files=physical["transaction_evidence_files"],
        prepare_terminal_path=physical["prepare_terminal_path"],
        restore_terminal_path=physical["restore_terminal_path"],
        capture_manifest_bytes=data["capture_manifest_bytes"],
        preflight_receipt_bytes=physical["preflight_receipt_bytes"],
        runtime_preflight_receipt_bytes=physical["runtime_preflight_receipt_bytes"],
        postrun_receipt_bytes=physical["postrun_receipt_bytes"],
    )
    data["session_bytes"] = _json_bytes(data["session"])


def _replace_json_artifact(data: dict[str, Any], record_index: int, field: str,
                           mutator: Any, *, refresh_binding: bool = True) -> None:
    record = data["manifest"]["records"][record_index]
    ref = record[field]
    artifact = json.loads(data["evidence_files"][ref["path"]].decode())
    mutator(artifact)
    payload = _json_bytes(artifact)
    data["evidence_files"][ref["path"]] = payload
    ref["sha256"] = _sha(payload)
    if refresh_binding and field in {"sidecar", "metadata", "source_state"}:
        binding_ref = record["binding"]
        binding = json.loads(data["evidence_files"][binding_ref["path"]].decode())
        binding[field] = ref
        binding_bytes = _json_bytes(binding)
        data["evidence_files"][binding_ref["path"]] = binding_bytes
        binding_ref["sha256"] = _sha(binding_bytes)
    _refresh_manifest(data)


def _replace_bytes_artifact(data: dict[str, Any], record_index: int, field: str,
                            payload: bytes) -> None:
    record = data["manifest"]["records"][record_index]
    ref = record[field]
    data["evidence_files"][ref["path"]] = payload
    ref["sha256"] = _sha(payload)
    binding_ref = record["binding"]
    binding = json.loads(data["evidence_files"][binding_ref["path"]].decode())
    binding[field] = ref
    binding_bytes = _json_bytes(binding)
    data["evidence_files"][binding_ref["path"]] = binding_bytes
    binding_ref["sha256"] = _sha(binding_bytes)
    _refresh_manifest(data)


class E4BoardCV2FinalizerTests(unittest.TestCase):
    def test_complete_fake_evidence_bundle_passes(self) -> None:
        result = _finalize(_make_inputs())
        self.assertEqual(result["schema"], finalizer.FINAL_SCHEMA)
        self.assertEqual(result["result"], "PASS")
        self.assertTrue(result["replay_ready"])
        self.assertEqual(len(result["records"]), 36)
        self.assertFalse(result["physical_execution_permitted"])
        self.assertFalse(result["radio_emission_by_finalizer"])
        self.assertFalse(result["seed_origin_proof_available"])
        self.assertEqual(result["physical_transaction_replay"]["result"], "PASS")
        self.assertFalse(result["physical_transaction_replay"]["hardware_accessed"])
        self.assertFalse(result["physical_transaction_replay"]["seed_origin_proof_available"])

    def test_capture_manifest_must_bind_seed_prepare_ports_and_state_receipts(self) -> None:
        mutations = {
            "seed_receipt_sha256": "0" * 64,
            "ports_by_board": {**_physical_replay_test_module.PORTS, "Board A": "COM99"},
            "prepare_terminal_path": "other/prepare-terminal.json",
            "prepare_terminal_sha256": "1" * 64,
            "prepare_journal_sha256": "2" * 64,
            "preflight_sha256": "3" * 64,
            "runtime_preflight_sha256": "4" * 64,
        }
        for field, value in mutations.items():
            with self.subTest(field=field):
                data = _make_inputs()
                data["manifest"][field] = value
                _refresh_manifest(data)
                result = _finalize(data)
                self.assertFalse(result["replay_ready"])
                self.assertIn("capture manifest is not bound", result["failure"]["message"])

    def test_schema_shaped_session_alone_cannot_produce_replay_ready(self) -> None:
        data = _make_inputs()
        result = finalizer.finalize_e4_board_c_v2(
            data["plan_bytes"], data["capture_manifest_bytes"],
            data["session_bytes"], data["evidence_files"],
        )
        self.assertFalse(result["replay_ready"])
        self.assertEqual(result["result"], "FAIL")
        self.assertIn("requires raw seed", result["failure"]["message"])

    def test_missing_or_tampered_restore_evidence_is_rejected(self) -> None:
        for mutation in ("missing", "tampered"):
            with self.subTest(mutation=mutation):
                data = _make_inputs()
                transaction_files = data["physical_evidence_bundle"]["transaction_evidence_files"]
                if mutation == "missing":
                    transaction_files.pop("restore/events.jsonl")
                else:
                    transaction_files["restore/events.jsonl"] += b"tampered"
                result = _finalize(data)
                self.assertFalse(result["replay_ready"])
                self.assertEqual(result["result"], "FAIL")

    def test_restore_journal_must_link_to_the_replayed_prepare(self) -> None:
        data = _make_inputs()
        wrong = _physical_transaction_fixture(wrong_prepare_link=True)
        data["physical_evidence_bundle"]["transaction_evidence_files"] = wrong["transaction_evidence_files"]
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertEqual(result["result"], "FAIL")
        self.assertIn("replay failed", result["failure"]["message"])

    def test_postrun_receipt_hash_identity_and_time_are_bound_after_capture(self) -> None:
        stale_binding = _make_inputs()
        stale_binding["session"]["physical_evidence"]["state_receipts"]["postrun_sha256"] = "0" * 64
        stale_binding["session_bytes"] = _json_bytes(stale_binding["session"])
        stale_binding_result = _finalize(stale_binding)
        self.assertFalse(stale_binding_result["replay_ready"])
        self.assertIn("physical_evidence hashes/paths", stale_binding_result["failure"]["message"])

        stale_hash = _make_inputs()
        postrun = json.loads(stale_hash["physical_evidence_bundle"]["postrun_receipt_bytes"])
        postrun["created_utc"] = "2026-12-03T10:10:01Z"
        stale_hash["physical_evidence_bundle"]["postrun_receipt_bytes"] = _json_bytes(postrun)
        stale_result = _finalize(stale_hash)
        self.assertFalse(stale_result["replay_ready"])
        self.assertIn("session postrun snapshot differs", stale_result["failure"]["message"])

        wrong_identity = _make_inputs()
        postrun = json.loads(wrong_identity["physical_evidence_bundle"]["postrun_receipt_bytes"])
        postrun["boards"]["Board C"]["app_image_sha256"] = "0" * 64
        wrong_identity["physical_evidence_bundle"]["postrun_receipt_bytes"] = _json_bytes(postrun)
        wrong_identity["session"]["postrun"] = postrun
        wrong_identity["session_bytes"] = _json_bytes(wrong_identity["session"])
        wrong_identity_result = _finalize(wrong_identity)
        self.assertFalse(wrong_identity_result["replay_ready"])
        self.assertIn("application image", wrong_identity_result["failure"]["message"])

        early = _make_inputs()
        bundle_inputs = early["physical_evidence_bundle"]
        postrun = json.loads(bundle_inputs["postrun_receipt_bytes"])
        postrun["created_utc"] = "2026-12-03T10:04:00Z"
        bundle_inputs["postrun_receipt_bytes"] = _json_bytes(postrun)
        early["session"]["postrun"] = postrun
        early["session"]["physical_evidence"] = bundle.build_session_physical_evidence_binding(
            plan_bytes=early["plan_bytes"],
            seed_receipt_bytes=bundle_inputs["seed_receipt_bytes"],
            ports_by_board=bundle_inputs["ports_by_board"],
            transaction_evidence_files=bundle_inputs["transaction_evidence_files"],
            prepare_terminal_path=bundle_inputs["prepare_terminal_path"],
            restore_terminal_path=bundle_inputs["restore_terminal_path"],
            capture_manifest_bytes=early["capture_manifest_bytes"],
            preflight_receipt_bytes=bundle_inputs["preflight_receipt_bytes"],
            runtime_preflight_receipt_bytes=bundle_inputs["runtime_preflight_receipt_bytes"],
            postrun_receipt_bytes=bundle_inputs["postrun_receipt_bytes"],
        )
        early["session_bytes"] = _json_bytes(early["session"])
        early_result = _finalize(early)
        self.assertFalse(early_result["replay_ready"])
        self.assertIn("postrun readback must follow capture completion", early_result["failure"]["message"])

    def test_checked_in_draft_is_rejected(self) -> None:
        data = _make_inputs()
        draft_bytes = Path(DEFAULT_PLAN).read_bytes()
        result = finalizer.finalize_e4_board_c_v2(
            draft_bytes, data["capture_manifest_bytes"], data["session_bytes"], data["evidence_files"],
            physical_evidence_bundle=data["physical_evidence_bundle"],
        )
        self.assertFalse(result["replay_ready"])
        self.assertEqual(result["result"], "FAIL")

    def test_duplicate_json_keys_and_nonfinite_numbers_are_rejected(self) -> None:
        data = _make_inputs()
        duplicate_plan = b'{"schema":"first","schema":"second"}'
        result = finalizer.finalize_e4_board_c_v2(
            duplicate_plan, data["capture_manifest_bytes"], data["session_bytes"], data["evidence_files"],
            physical_evidence_bundle=data["physical_evidence_bundle"],
        )
        self.assertFalse(result["replay_ready"])
        self.assertIn("duplicate JSON object key", result["failure"]["message"])
        nonfinite = data["capture_manifest_bytes"].replace(b'"completed_rows":36', b'"completed_rows":NaN')
        result = finalizer.finalize_e4_board_c_v2(
            data["plan_bytes"], nonfinite, data["session_bytes"], data["evidence_files"],
            physical_evidence_bundle=data["physical_evidence_bundle"],
        )
        self.assertFalse(result["replay_ready"])
        self.assertIn("non-finite", result["failure"]["message"])

        overflow = data["capture_manifest_bytes"].replace(b"{", b'{"unused_number":1e999,', 1)
        result = finalizer.finalize_e4_board_c_v2(
            data["plan_bytes"], overflow, data["session_bytes"], data["evidence_files"],
            physical_evidence_bundle=data["physical_evidence_bundle"],
        )
        self.assertFalse(result["replay_ready"])
        self.assertIn("non-finite", result["failure"]["message"])

    def test_incomplete_manifest_preserves_partial_status(self) -> None:
        data = _make_inputs()
        data["manifest"]["records"] = data["manifest"]["records"][:7]
        data["manifest"]["completed_rows"] = 7
        data["manifest"]["planned_rows"] = 36
        data["manifest"]["capture_complete"] = False
        data["manifest"]["result"] = "CAPTURE_FAILED"
        data["manifest"]["failure"] = {"sequence": 8, "message": "synthetic stopped fixture"}
        _refresh_manifest(data)
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertEqual(result["result"], "INCOMPLETE")
        self.assertEqual(result["partial_status"]["records_present"], 7)
        self.assertEqual(result["partial_status"]["failure"]["sequence"], 8)

    def test_altered_evidence_bytes_fail_hash_binding(self) -> None:
        data = _make_inputs()
        ref = data["manifest"]["records"][0]["raw"]
        data["evidence_files"][ref["path"]] = b"altered" + data["evidence_files"][ref["path"]][7:]
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("digest mismatch", result["failure"]["message"])

    def test_wrong_row_order_and_role_alias_are_rejected(self) -> None:
        data = _make_inputs()
        data["manifest"]["records"][0], data["manifest"]["records"][1] = (
            data["manifest"]["records"][1], data["manifest"]["records"][0],
        )
        _refresh_manifest(data)
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])

        data = _make_inputs()
        data["manifest"]["roles"]["receiver_board"] = "Board A"
        _refresh_manifest(data)
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])

    def test_duplicate_evidence_path_and_duplicate_hash_are_rejected(self) -> None:
        data = _make_inputs()
        data["manifest"]["records"][1]["raw"] = copy.deepcopy(data["manifest"]["records"][0]["raw"])
        _refresh_manifest(data)
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("duplicate evidence reference path", result["failure"]["message"])

        data = _make_inputs()
        first = data["manifest"]["records"][0]["raw"]
        second = data["manifest"]["records"][1]["raw"]
        data["evidence_files"][second["path"]] = data["evidence_files"][first["path"]]
        second["sha256"] = first["sha256"]
        _refresh_manifest(data)
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("duplicate evidence content hash", result["failure"]["message"])

    def test_off_row_cannot_contain_tx_start_or_control(self) -> None:
        data = _make_inputs()
        off_index = next(i for i, row in enumerate(data["manifest"]["records"]) if row["role"] == "off")
        _replace_json_artifact(
            data, off_index, "source_state",
            lambda state: state["command_trace"].append("TX START ASK_LEVEL_FRAME"),
        )
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("off row contains source transmission activity", result["failure"]["message"])

    def test_off_row_rejects_prefixed_or_unrecognized_command_trace(self) -> None:
        data = _make_inputs()
        off_index = next(i for i, row in enumerate(data["manifest"]["records"]) if row["role"] == "off")
        _replace_json_artifact(
            data, off_index, "source_state",
            lambda state: state.update({
                "command_trace": ["INFO", "HOST> TX START ASK_LEVEL_FRAME", "INFO"],
            }),
        )
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("off row contains source transmission activity", result["failure"]["message"])

    def test_active_response_duplicate_fields_are_rejected(self) -> None:
        data = _make_inputs()
        active_index = next(i for i, row in enumerate(data["manifest"]["records"]) if row["role"] == "active")
        _replace_json_artifact(
            data, active_index, "source_state",
            lambda state: state["transmission_control"].update({
                "start_response": state["transmission_control"]["start_response"] + " center_mhz=999",
            }),
        )
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("duplicate response field", result["failure"]["message"])

    def test_active_stop_response_duplicate_fields_are_rejected(self) -> None:
        data = _make_inputs()
        active_index = next(i for i, row in enumerate(data["manifest"]["records"]) if row["role"] == "active")
        _replace_json_artifact(
            data, active_index, "source_state",
            lambda state: state["transmission_control"].update({
                "frame_stop_response": (
                    state["transmission_control"]["frame_stop_response"] + " radio=on"
                ),
            }),
        )
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("duplicate response field", result["failure"]["message"])

    def test_active_responses_reject_unknown_fields_and_incomplete_frame_counts(self) -> None:
        data = _make_inputs()
        active_index = next(i for i, row in enumerate(data["manifest"]["records"]) if row["role"] == "active")
        _replace_json_artifact(
            data, active_index, "source_state",
            lambda state: state["transmission_control"].update({
                "start_response": state["transmission_control"]["start_response"] + " status=TX_REJECTED",
            }),
        )
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("fixed ASK protocol", result["failure"]["message"])

        data = _make_inputs()
        active_index = next(i for i, row in enumerate(data["manifest"]["records"]) if row["role"] == "active")
        _replace_json_artifact(
            data, active_index, "source_state",
            lambda state: state["transmission_control"].update({
                "frame_stop_response": state["transmission_control"]["frame_stop_response"].replace(
                    "frame_symbol_updates=39", "frame_symbol_updates=38",
                ),
            }),
        )
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("complete fixed ASK frame", result["failure"]["message"])

    def test_active_row_requires_natural_completion_and_no_estop(self) -> None:
        data = _make_inputs()
        active_index = next(i for i, row in enumerate(data["manifest"]["records"]) if row["role"] == "active")
        def fail_stop(state: dict[str, Any]) -> None:
            state["estop_command_sent"] = True
            state["transmission_control"]["estop_command_sent"] = True
        _replace_json_artifact(data, active_index, "source_state", fail_stop)
        _replace_json_artifact(
            data, active_index, "sidecar",
            lambda sidecar: sidecar["transmission_control"].update({"estop_command_sent": True}),
        )
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])

    def test_idle_a_pre_and_post_checks_are_required(self) -> None:
        data = _make_inputs()
        data["manifest"]["records"][0]["idle_board_pre_info"]["radio_off_verified"] = False
        _refresh_manifest(data)
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])

        data = _make_inputs()
        data["manifest"]["records"][0]["idle_board_pre_info"]["query_baud"] = 460800
        _refresh_manifest(data)
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("query baud", result["failure"]["message"])

        data = _make_inputs()
        data["manifest"]["records"][0]["idle_board_post_info"]["device_alias"] = "Board C"
        _refresh_manifest(data)
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])

    def test_receiver_sidecar_metadata_and_hashes_are_cross_bound(self) -> None:
        data = _make_inputs()
        _replace_json_artifact(
            data, 0, "metadata", lambda metadata: metadata.update({"sample_decimation": 8}),
        )
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])

        data = _make_inputs()
        _replace_json_artifact(
            data, 0, "sidecar", lambda sidecar: sidecar.update({"metadata_sha256": "0" * 64}),
        )
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("sidecar", result["failure"]["message"])

    def test_cf32_is_row_bound_finite_and_cadence_checked(self) -> None:
        self.assertTrue(_finalize(_make_inputs())["replay_ready"])

        data = _make_inputs()
        ref = data["manifest"]["records"][0]["cf32"]
        _replace_bytes_artifact(data, 0, "cf32", b"\x00" * (len(data["evidence_files"][ref["path"]]) - 4))
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("exactly 4096 complex float32", result["failure"]["message"])

        data = _make_inputs()
        ref = data["manifest"]["records"][0]["cf32"]
        original = data["evidence_files"][ref["path"]]
        changed = struct.pack("<f", float("nan")) + original[4:]
        changed_hash = _sha(changed)
        _replace_json_artifact(
            data, 0, "sidecar", lambda sidecar: sidecar.update({"complex_sha256": changed_hash}),
        )
        _replace_bytes_artifact(data, 0, "cf32", changed)
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("non-finite float32", result["failure"]["message"])

        data = _make_inputs()
        _replace_json_artifact(
            data, 0, "cf32_metadata", lambda metadata: metadata.update({"sample_rate_hz": 400000.0}),
        )
        _replace_json_artifact(
            data, 0, "sidecar",
            lambda sidecar: sidecar.update({
                "metadata_sha256": data["manifest"]["records"][0]["cf32_metadata"]["sha256"],
                "complex_metadata_sha256": data["manifest"]["records"][0]["cf32_metadata"]["sha256"],
            }),
        )
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("cadence", result["failure"]["message"])

        data = _make_inputs()
        _replace_json_artifact(
            data, 0, "cf32_metadata", lambda metadata: metadata["e4_holdout"].update({"sequence": 99}),
        )
        _replace_json_artifact(
            data, 0, "sidecar",
            lambda sidecar: sidecar.update({
                "metadata_sha256": data["manifest"]["records"][0]["cf32_metadata"]["sha256"],
                "complex_metadata_sha256": data["manifest"]["records"][0]["cf32_metadata"]["sha256"],
            }),
        )
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("does not bind its schedule row", result["failure"]["message"])

        data = _make_inputs()
        _replace_json_artifact(
            data, 0, "sidecar", lambda sidecar: sidecar["firmware"].update({"rx_gain_capture_vga": 1}),
        )
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])

    def test_noncanonical_or_out_of_order_utc_is_rejected(self) -> None:
        data = _make_inputs()
        index = 0
        _replace_json_artifact(
            data, index, "binding", lambda binding: binding.update({"started_utc": "2026-12-03T10:03:00+00:00"}),
            refresh_binding=False,
        )
        # The binding itself is replaced, but its record ref still needs its new hash.
        binding_ref = data["manifest"]["records"][index]["binding"]
        binding_ref["sha256"] = _sha(data["evidence_files"][binding_ref["path"]])
        _refresh_manifest(data)
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("canonical UTC", result["failure"]["message"])

        data = _make_inputs()
        data["manifest"]["capture_completed_utc"] = "2026-12-03T10:02:00Z"
        _refresh_manifest(data)
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])

    def test_exact_original_restoration_and_all_off_are_required(self) -> None:
        data = _make_inputs()
        data["session"]["postrun"]["boards"]["Board C"]["app_image_sha256"] = "0" * 64
        data["session_bytes"] = _json_bytes(data["session"])
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])

        data = _make_inputs()
        data["session"]["postrun"]["boards"]["Board B"]["tx_window_ms"] = 10
        data["session_bytes"] = _json_bytes(data["session"])
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])

    def test_extra_unreferenced_evidence_is_rejected(self) -> None:
        data = _make_inputs()
        data["evidence_files"]["evidence/extra.bin"] = b"unused"
        result = _finalize(data)
        self.assertFalse(result["replay_ready"])
        self.assertIn("does not exactly match", result["failure"]["message"])


if __name__ == "__main__":
    unittest.main()

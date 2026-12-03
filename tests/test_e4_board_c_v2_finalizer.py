"""Synthetic offline failure-injection tests for the Board C v2 finalizer."""

from __future__ import annotations

import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import e4_board_c_v2_finalizer as finalizer
from sdr8266.e4_board_c_v2_plan import DEFAULT_PLAN, _compact_json_sha256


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
    # This is an executable-shaped synthetic fixture only. It reuses the
    # checked-in schedule, whose draft remains non-executable; no seed is drawn.
    plan = json.loads(Path(DEFAULT_PLAN).read_bytes().decode("utf-8"))
    plan["schema"] = finalizer.PLAN_SCHEMA
    plan["claim_class"] = "FROZEN_EXECUTABLE_PLAN"
    plan["draft_status"] = "FROZEN_EXECUTABLE"
    plan["draft_enforcement"]["physical_execution_permitted_from_this_artifact"] = True
    plan["draft_enforcement"]["state"] = "FROZEN_EXECUTABLE"
    plan["execution_seed_provenance"] = {
        "status": "HOST_CSPRNG_SEED_RECORDED",
        "accepted_seed": plan["seed"],
        "fixture_only": True,
    }
    plan["frozen_inputs"] = {
        "method_sha256": _sha(b"synthetic frozen method"),
        "generator_sha256": _sha(b"synthetic schedule generator"),
        "template_sha256": _sha(b"synthetic frozen templates"),
        "schedule_sha256": _compact_json_sha256(plan["schedule"]),
    }
    plan_bytes = _json_bytes(plan)
    plan_hash = _sha(plan_bytes)
    schedule_hash = _compact_json_sha256(plan["schedule"])

    preflight = _device_state(plan, plan_hash, "preflight", "2026-12-03T10:00:00Z")
    runtime = _device_state(plan, plan_hash, "runtime_preflight", "2026-12-03T10:02:00Z")
    postrun = _device_state(plan, plan_hash, "postrun", "2026-12-03T10:10:00Z")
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
        }
        metadata_bytes = _json_bytes(metadata)
        metadata_ref = {"path": metadata_path, "sha256": _sha(metadata_bytes)}
        evidence_files[metadata_path] = metadata_bytes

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
            },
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
        "runtime_preflight_sha256": _compact_json_sha256(runtime),
        "roles": {"receiver_board": "Board C", "source_board": "Board B", "idle_board": "Board A"},
        "failure": None,
        "records": records,
    }
    return {
        "plan_bytes": plan_bytes,
        "capture_manifest_bytes": _json_bytes(manifest),
        "session_bytes": session_bytes,
        "evidence_files": evidence_files,
        "plan": plan,
        "manifest": manifest,
        "session": session,
    }


def _finalize(data: dict[str, Any]) -> dict[str, Any]:
    return finalizer.finalize_e4_board_c_v2(
        data["plan_bytes"], data["capture_manifest_bytes"], data["session_bytes"], data["evidence_files"],
    )


def _refresh_manifest(data: dict[str, Any]) -> None:
    data["capture_manifest_bytes"] = _json_bytes(data["manifest"])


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


class E4BoardCV2FinalizerTests(unittest.TestCase):
    def test_complete_synthetic_evidence_set_is_replay_ready(self) -> None:
        result = _finalize(_make_inputs())
        self.assertEqual(result["schema"], finalizer.FINAL_SCHEMA)
        self.assertEqual(result["result"], "PASS")
        self.assertTrue(result["replay_ready"])
        self.assertEqual(len(result["records"]), 36)
        self.assertFalse(result["physical_execution_permitted"])
        self.assertFalse(result["radio_emission_by_finalizer"])
        self.assertFalse(result["seed_origin_proof_available"])

    def test_checked_in_draft_is_rejected(self) -> None:
        data = _make_inputs()
        draft_bytes = Path(DEFAULT_PLAN).read_bytes()
        result = finalizer.finalize_e4_board_c_v2(
            draft_bytes, data["capture_manifest_bytes"], data["session_bytes"], data["evidence_files"],
        )
        self.assertFalse(result["replay_ready"])
        self.assertEqual(result["result"], "FAIL")

    def test_duplicate_json_keys_and_nonfinite_numbers_are_rejected(self) -> None:
        data = _make_inputs()
        duplicate_plan = b'{"schema":"first","schema":"second"}'
        result = finalizer.finalize_e4_board_c_v2(
            duplicate_plan, data["capture_manifest_bytes"], data["session_bytes"], data["evidence_files"],
        )
        self.assertFalse(result["replay_ready"])
        self.assertIn("duplicate JSON object key", result["failure"]["message"])
        nonfinite = data["capture_manifest_bytes"].replace(b'"completed_rows":36', b'"completed_rows":NaN')
        result = finalizer.finalize_e4_board_c_v2(
            data["plan_bytes"], nonfinite, data["session_bytes"], data["evidence_files"],
        )
        self.assertFalse(result["replay_ready"])
        self.assertIn("non-finite", result["failure"]["message"])

        overflow = data["capture_manifest_bytes"].replace(b"{", b'{"unused_number":1e999,', 1)
        result = finalizer.finalize_e4_board_c_v2(
            data["plan_bytes"], overflow, data["session_bytes"], data["evidence_files"],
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

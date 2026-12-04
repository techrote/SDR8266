"""Synthetic-only checks for the independent Board C v2 replay oracle."""

from __future__ import annotations

import copy
import hashlib
import json
import struct
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import e4_board_c_v2_replay_oracle as oracle


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def _compact_sha(value: Any) -> str:
    return _sha(json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def _time(seconds: float) -> str:
    instant = datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc) + timedelta(seconds=seconds)
    precision = "milliseconds" if instant.microsecond else "seconds"
    return instant.isoformat(timespec=precision).replace("+00:00", "Z")


def _tx_off(version: str) -> dict[str, Any]:
    return {
        "chip": "ESP8266EX", "firmware": "sdr8266-tx-fixed-2412", "version": version,
        "radio": "off", "tx_window_ms": 0, "shutdown_checks_passed": True,
        "tone_gate_off_readback": True, "pbus_teardown_ok": True,
        "manual_mode_off_readback": True, "wifi_off_readback": True,
        "tx_clock_disable_issued": True, "tx_clock_readback": False,
    }


def _board(plan: dict[str, Any], alias: str, phase: str) -> dict[str, Any]:
    profile = plan["role_profiles"][alias]["session" if phase == "runtime_preflight" else "original"]
    result = {
        "device_alias": alias, "chip": "ESP8266EX", "flash_bytes": 4 * 1024 * 1024,
        "firmware": profile["firmware"], "version": profile["version"],
        "cpu_mhz": profile["cpu_mhz"], "serial_baud": profile["serial_baud"],
        "app_image_sha256": profile["app_image_sha256"], "radio": "off",
    }
    if alias == "Board B":
        result.update(_tx_off(profile["version"]))
        result.update({
            "device_alias": alias, "flash_bytes": 4 * 1024 * 1024,
            "cpu_mhz": profile["cpu_mhz"], "serial_baud": profile["serial_baud"],
            "app_image_sha256": profile["app_image_sha256"],
        })
    return result


def _device_state(plan_hash: str, plan: dict[str, Any], phase: str, seconds: int) -> dict[str, Any]:
    return {
        "schema": oracle.DEVICE_STATE_SCHEMA, "claim_class": "PHYSICAL", "result": "PASS",
        "phase": phase, "plan_sha256": plan_hash, "created_utc": _time(seconds),
        "all_radios_off_verified": True,
        "boards": {alias: _board(plan, alias, phase) for alias in oracle.ROLES},
    }


def _status(plan: dict[str, Any], seconds: float) -> dict[str, Any]:
    profile = plan["role_profiles"]["Board A"]["session"]
    return {
        "result": "PASS", "claim_class": "PHYSICAL", "device_alias": "Board A",
        "action": "status", "query_baud": profile["serial_baud"], "created_utc": _time(seconds),
        "radio_off_verified": True,
        "firmware": {
            "chip": "ESP8266EX", "firmware": profile["firmware"], "version": profile["version"],
            "cpu_mhz": profile["cpu_mhz"], "radio": "off", "flash_bytes": 4 * 1024 * 1024,
        },
    }


def _bits(value_hex: str) -> list[int]:
    return [((value >> shift) & 1) for value in bytes.fromhex(value_hex) for shift in range(7, -1, -1)]


def _tail_bits(frame: str) -> list[int]:
    return _bits(frame)[16:]


def _raw_fixture(frame_bits: list[int], sequence: int) -> bytes:
    values = [1000 + sequence] * 1024
    start, period = 32, 24
    for symbol, bit in enumerate(frame_bits):
        level = (3000 if bit else 1000) + sequence
        for sample in range(start + symbol * period, start + (symbol + 1) * period):
            values[sample] = level
    return struct.pack("<1024I", *values)


def _make_fixture() -> dict[str, Any]:
    draft = json.loads((ROOT / "research/receiver-inference-002/e4-board-c-replication-draft-plan.json").read_bytes())
    templates = {str(profile): [1.0 if bit else -1.0 for bit in _tail_bits(frame)]
                 for profile, frame in oracle.FRAMES.items()}
    template_artifact = {
        "schema": oracle.TEMPLATE_SCHEMA,
        "claim_class": "SYNTHETIC_TEST_ONLY",
        "physical_operations": "NOT_RUN",
        "hardware_accessed": False,
        "radio_emission": False,
        "template_value_sha256": _sha(b"".join(struct.pack("<d", value) for profile in ("0", "1", "2") for value in templates[profile])),
        "templates": templates,
        "old_capture_exclusion_ledger": [],
    }
    templates_bytes = _json_bytes(template_artifact)
    plan = copy.deepcopy(draft)
    plan.update({
        "schema": oracle.PLAN_SCHEMA,
        "claim_class": "FROZEN_EXECUTABLE_PLAN",
        "draft_status": "FROZEN_EXECUTABLE",
        "draft_enforcement": {
            **plan.get("draft_enforcement", {}),
            "physical_execution_permitted_from_this_artifact": True,
            "state": "FROZEN_EXECUTABLE",
            "fixture_only": True,
        },
        "execution_seed_provenance": {
            "status": "HOST_CSPRNG_SEED_RECORDED", "accepted_seed": plan["seed"], "fixture_only": True,
        },
        "reference_template_sha256": oracle._canonical_text_sha256(templates_bytes),
        "frozen_inputs": {
            "method_sha256": _sha(b"synthetic preregistered method"),
            "generator_sha256": _sha(b"synthetic schedule generator"),
            "template_sha256": oracle._canonical_text_sha256(templates_bytes),
            "schedule_sha256": _compact_sha(plan["schedule"]),
        },
    })
    plan_bytes = _json_bytes(plan)
    plan_hash = _sha(plan_bytes)
    schedule_hash = _compact_sha(plan["schedule"])

    preflight = _device_state(plan_hash, plan, "preflight", 0)
    runtime = _device_state(plan_hash, plan, "runtime_preflight", 60)
    postrun = _device_state(plan_hash, plan, "postrun", 600)
    session = {
        "schema": oracle.SESSION_SCHEMA, "claim_class": "PHYSICAL", "result": "PASS",
        "plan_sha256": plan_hash, "receiver_board": "Board C", "source_board": "Board B",
        "idle_board": "Board A", "identities_verified": True,
        "all_radios_off_verified": True, "original_images_restored_and_read_back": True,
        "preflight": preflight, "runtime_preflight": runtime, "postrun": postrun,
    }
    session_bytes = _json_bytes(session)
    evidence: dict[str, bytes] = {}
    manifest_rows: list[dict[str, Any]] = []
    base_seconds = 180

    def add(path: str, payload: bytes) -> dict[str, str]:
        evidence[path] = payload
        return {"path": path, "sha256": _sha(payload)}

    for planned in plan["schedule"]:
        sequence = planned["sequence"]
        start_s = base_seconds + (sequence - 1) * 2
        end_s = start_s + 1
        # Construct a 40-symbol independent test vector: fixed header plus either
        # the planned active profile tail or one deterministic orthogonal off tail.
        header = _bits("55d3")
        if planned["role"] == "active":
            payload = _tail_bits(oracle.FRAMES[planned["profile"]])
        else:
            off_pattern = "000000000100001000111011"
            payload = [1 if value == "1" else 0 for value in off_pattern]
        frame_bits = header + payload
        raw_bytes = _raw_fixture(frame_bits, sequence)
        raw_ref = add(f"evidence/row-{sequence:02d}.e4u32", raw_bytes)
        rate = 800.0
        metadata = {
            "format": "SDR8266-E4U32-v1", "endianness": "little", "register": "0x600005E4",
            "raw_file": Path(raw_ref["path"]).name, "raw_sha256": raw_ref["sha256"],
            "sample_count": 1024, "iq_sample_stride": 4, "sample_decimation": 16,
            "estimator_window_k": 11, "e4_sample_rate_hz_derived": rate,
            "paired_iq_file": f"row-{sequence:02d}.cf32",
        }
        metadata_ref = add(f"evidence/row-{sequence:02d}.e4.json", _json_bytes(metadata))
        cf32_bytes = struct.pack("<f", float(sequence)) * (4096 * 2)
        cf32_ref = add(f"evidence/row-{sequence:02d}.cf32", cf32_bytes)
        identity_fields = (
            "sequence", "capture_id", "block", "pair_index_in_block", "pair_id",
            "profile", "role", "active_first", "expected_frame_hex",
        )
        cf32_metadata = {
            "format": "complex-f32-le-interleaved-iq", "claim_class": "PHYSICAL",
            "device_alias": "Board C", "sample_count": 4096, "iq_order": "I,Q",
            "scale": "dimensionless linear; not calibrated RF amplitude",
            "capture_mode": "physical-rx-finite-iq-estimator", "estimator_channel": 1,
            "estimator_window_k": 11, "sample_decimation": 16,
            "requested_pll_offset_units": 0, "receiver_prepare_pll_offset_units": 0,
            "sample_rate_hz": rate * 4,
            "e4_holdout": {field: planned[field] for field in identity_fields},
        }
        cf32_metadata_ref = add(
            f"evidence/row-{sequence:02d}.cf32.json", _json_bytes(cf32_metadata),
        )

        pre_info = _tx_off("0.1.16")
        post_info = _tx_off("0.1.16")
        active = planned["role"] == "active"
        control = None
        trace = ["INFO", "INFO"]
        if active:
            frame = oracle.FRAMES[planned["profile"]]
            start_command = "TX START ASK_LEVEL_FRAME" if planned["profile"] == 0 else f"TX START ASK_LEVEL_FRAME PROFILE {planned['profile']}"
            stop_line = (
                "TX_STOPPED reason=frame-complete radio=off shutdown_checks_passed=1 gate_off_readback=1 "
                "pbus_teardown_ok=1 manual_mode_off_readback=1 wifi_off_readback=1 tx_clock_disable_issued=1 "
                "tx_clock_readback=false previous_active=1 previous_gate_active=1 tx_mode=fixed-ask-frame "
                f"frame_profile_id={planned['profile']} frame_bits_started=40 frame_symbol_updates=39 "
                "frame_max_symbol_lateness_us=73 pilot_pattern_bits=none long_code_pilot_bits=none "
                "long_code_pilot_symbols=0 previous_pll_offset_units=0 pll_offset_center_restore_issued=0"
            )
            control = {
                "device_alias": "Board B", "firmware": pre_info,
                "configuration": {
                    "frame_profile_id": planned["profile"], "frame_hex": frame,
                    "center_frequency_hz": 2_412_000_000, "apwr_code": 32,
                    "frame_modulation": "ASK", "ask_mark": 32, "ask_space": 63,
                    "tone_code": 0, "space_is_attenuated_carrier": True,
                    "symbol_rate_bps": 100.0 / 3.0, "frame_duration_s": 1.2,
                    "hard_gate_deadline_ms": 1400,
                },
                "arm_command_sent": True,
                "arm_response": "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed",
                "start_command": start_command,
                "start_response": (
                    f"TX_STARTING mode=fixed-ask-frame frame_profile_id={planned['profile']} frame_hex={frame} "
                    "bits=40 symbol_ms=30 ask_mark=32 ask_space=63 space_gate=on gate=ASK "
                    "max_symbol_lateness_us=500 sdk_timer_gate_deadline_ms=1400 channel=1 center_mhz=2412 "
                    "tone_k=0 apwr_code=32 analog_scale_return_code=32 measured_rf_power=false"
                ),
                "start_command_sent": True, "start_verified": True, "frame_complete_verified": True,
                "stop_verified": True, "estop_command_sent": False,
                "host_natural_stop_wait_timeout_s": 1.75, "frame_stop_response": stop_line,
                "final_info": post_info,
            }
            trace = ["INFO", "TX ARM LOW_POWER_ISM_2412", start_command, "RX " + stop_line, "INFO"]
        source_state = {
            "schema": oracle.SOURCE_STATE_SCHEMA, "claim_class": "PHYSICAL", "result": "PASS",
            "plan_sha256": plan_hash, "device_alias": "Board B", "capture_id": planned["capture_id"],
            "sequence": sequence, "role": planned["role"], "phase": "post_active" if active else "off_capture",
            "created_utc": _time(end_s), "pre_info": pre_info, "post_info": post_info,
            "command_trace": trace, "tx_start_count": 1 if active else 0,
            "start_command_sent": active, "start_verified": active, "frame_complete_verified": active,
            "stop_verified": True, "estop_command_sent": False,
            "frame_profile_id": planned["profile"] if active else None,
            "frame_hex": oracle.FRAMES[planned["profile"]] if active else None,
            "transmission_control": control,
        }
        source_ref = add(f"evidence/row-{sequence:02d}.source.json", _json_bytes(source_state))
        sidecar = {
            "schema": oracle.SIDECAR_SCHEMA, "result": "PASS", "claim_class": "PHYSICAL",
            "device_alias": "Board C",
            "firmware": {
                "chip": "ESP8266EX", "firmware": "sdr8266-rx-iqest", "version": "0.1.10", "radio": "off",
                "rx_gain_capture_profile": "sp8esa-rf0-vga0", "rx_gain_capture_rf": 0,
                "rx_gain_capture_vga": 0, "rx_pll_offset_units": 0,
            },
            "channel": 1, "requested_samples": 4096, "received_samples": 4096,
            "sample_decimation": 16, "window_k": 11,
            "receiver_prepared_before_capture": True, "receiver_prepare_pll_offset_units": 0,
            "receiver_preparation": {"readback_verified": True, "gain_profile": "sp8esa-rf0-vga0", "rf_gain_code": 0, "vga_gain_code": 0},
            "transmitter_state_verified_off": True, "transmission_control": control,
            "e4_holdout": {field: planned[field] for field in (
                "sequence", "capture_id", "block", "pair_index_in_block", "pair_id", "profile", "role", "active_first", "expected_frame_hex",
            )},
            "e4_series": {
                "raw_file": Path(raw_ref["path"]).name, "raw_sha256": raw_ref["sha256"],
                "metadata_file": Path(metadata_ref["path"]).name, "metadata_sha256": metadata_ref["sha256"],
                "sample_count": 1024, "sample_stride": 4, "sample_rate_hz_derived": rate,
                "paired_iq_file": Path(cf32_ref["path"]).name,
            },
            "complex_file": Path(cf32_ref["path"]).name,
            "complex_sha256": cf32_ref["sha256"],
            "metadata_file": Path(cf32_metadata_ref["path"]).name,
            "metadata_sha256": cf32_metadata_ref["sha256"],
            "complex_metadata_file": Path(cf32_metadata_ref["path"]).name,
            "complex_metadata_sha256": cf32_metadata_ref["sha256"],
        }
        sidecar_ref = add(f"evidence/row-{sequence:02d}.capture.json", _json_bytes(sidecar))
        binding = {
            "schema": oracle.BINDING_SCHEMA, "claim_class": "PHYSICAL", "result": "PASS",
            "plan_sha256": plan_hash, "schedule_sha256": schedule_hash,
            **{field: planned[field] for field in (
                "sequence", "capture_id", "block", "pair_index_in_block", "pair_id", "profile", "role", "active_first", "expected_frame_hex",
            )},
            "receiver_alias": "Board C", "source_alias": "Board B", "idle_alias": "Board A",
            "started_utc": _time(start_s), "completed_utc": _time(end_s),
            "raw": raw_ref, "sidecar": sidecar_ref, "metadata": metadata_ref,
            "cf32": cf32_ref, "cf32_metadata": cf32_metadata_ref, "source_state": source_ref,
        }
        binding_ref = add(f"evidence/row-{sequence:02d}.binding.json", _json_bytes(binding))
        manifest_rows.append({
            **{field: planned[field] for field in (
                "sequence", "capture_id", "block", "pair_index_in_block", "pair_id", "profile", "role", "active_first", "expected_frame_hex",
            )},
            "raw": raw_ref, "sidecar": sidecar_ref, "metadata": metadata_ref,
            "cf32": cf32_ref, "cf32_metadata": cf32_metadata_ref,
            "source_state": source_ref, "binding": binding_ref,
            "idle_board_pre_info": _status(plan, start_s + 0.1),
            "idle_board_post_info": _status(plan, start_s + 0.3),
        })
    manifest = {
        "schema": oracle.CAPTURE_SCHEMA, "claim_class": "PHYSICAL",
        "result": "CAPTURE_COMPLETE_RESTORATION_PENDING", "plan_sha256": plan_hash,
        "schedule_sha256": schedule_hash, "runtime_preflight_sha256": _compact_sha(runtime),
        "roles": {"receiver_board": "Board C", "source_board": "Board B", "idle_board": "Board A"},
        "created_utc": _time(150), "capture_started_utc": _time(base_seconds),
        "capture_completed_utc": _time(base_seconds + 71), "capture_complete": True,
        "planned_rows": 36, "completed_rows": 36, "records": manifest_rows,
        "failure": None,
    }
    capture_bytes = _json_bytes(manifest)
    session["physical_evidence"] = {
        "plan_sha256": plan_hash,
        "schedule_sha256": schedule_hash,
        "capture_manifest": {
            "sha256": _sha(capture_bytes),
            "records_sha256": _compact_sha(manifest_rows),
            "record_count": len(manifest_rows),
        },
    }
    session_bytes = _json_bytes(session)
    return {
        "plan_bytes": plan_bytes, "capture_bytes": capture_bytes,
        "session_bytes": session_bytes, "evidence": evidence, "templates_bytes": templates_bytes,
        "plan": plan, "manifest": manifest, "session": session,
    }


def _capture_bytes_bound_to_session(data: dict[str, Any], manifest: dict[str, Any]) -> bytes:
    capture_bytes = _json_bytes(manifest)
    data["session"]["physical_evidence"]["capture_manifest"] = {
        "sha256": _sha(capture_bytes),
        "records_sha256": _compact_sha(manifest["records"]),
        "record_count": len(manifest["records"]),
    }
    data["session_bytes"] = _json_bytes(data["session"])
    return capture_bytes


class BoardCV2ReplayOracleTests(unittest.TestCase):
    def test_canonical_text_hash_normalizes_crlf_to_lf(self) -> None:
        lf = b"alpha\nbeta\n"
        crlf = b"alpha\r\nbeta\r\n"
        expected = hashlib.sha256(lf).hexdigest()
        self.assertEqual(oracle._canonical_text_sha256(lf), expected)
        self.assertEqual(oracle._canonical_text_sha256(crlf), expected)

    def test_utc_parser_matches_canonical_finalizer_form(self) -> None:
        self.assertEqual(
            oracle._utc("2026-12-03T10:00:00Z", "fixture timestamp"),
            datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(
            oracle._utc("2026-12-03T10:00:00.123Z", "fixture timestamp").microsecond,
            123000,
        )
        for malformed in (
            "2026-12-03T10:00:00+00:00",
            "2026-12-03T10:00:00.1234567Z",
            "2026-12-03T10:00:00.Z",
            "2026-12-03T10:00:00+0000",
        ):
            with self.subTest(value=malformed):
                with self.assertRaisesRegex(oracle.E4BoardCV2ReplayOracleError, "canonical UTC ISO-8601"):
                    oracle._utc(malformed, "fixture timestamp")

    def test_full_36_row_synthetic_replay_recomputes_all_preregistered_gates(self) -> None:
        data = _make_fixture()
        report = oracle.replay_e4_board_c_v2(
            data["plan_bytes"], data["capture_bytes"], data["session_bytes"], data["evidence"], data["templates_bytes"],
        )
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["integrity_gate"], "PASS")
        self.assertEqual(report["source_state_gate"], "PASS")
        self.assertEqual(report["input_counts"], {"records": 36, "active": 18, "off": 18})
        self.assertEqual(report["exact_frame_recovery"]["active_exact_frame_and_crc"], 18)
        self.assertEqual(report["exact_frame_recovery"]["off_records"], 18)
        self.assertEqual(report["shape_gate"]["status"], "PASS")
        primary = report["shape_gate"]["profile_specificity_randomization"]
        self.assertEqual(primary["assignments"], 720)
        self.assertLessEqual(primary["p_value_active_profile_margin_one_sided"], 0.05)
        self.assertLessEqual(primary["p_value_one_sided"], 0.05)
        secondary = report["shape_gate"]["secondary_source_state_association"]
        self.assertEqual(secondary["assignments"], 8000)
        self.assertEqual(len(report["records"]), 36)

    def test_replay_ready_flag_does_not_control_acceptance(self) -> None:
        data = _make_fixture()
        manifest = copy.deepcopy(data["manifest"])
        manifest["replay_ready"] = True
        first = oracle.replay_e4_board_c_v2(
            data["plan_bytes"], data["capture_bytes"], data["session_bytes"], data["evidence"], data["templates_bytes"],
        )
        changed_capture_bytes = _capture_bytes_bound_to_session(data, manifest)
        second = oracle.replay_e4_board_c_v2(
            data["plan_bytes"], changed_capture_bytes, data["session_bytes"], data["evidence"], data["templates_bytes"],
        )
        self.assertEqual(first["result"], "PASS")
        self.assertEqual(second["result"], "PASS")
        self.assertEqual(first["shape_gate"], second["shape_gate"])

    def test_mutated_raw_bytes_fail_even_if_other_claims_are_unchanged(self) -> None:
        data = _make_fixture()
        first = data["manifest"]["records"][0]["raw"]["path"]
        data["evidence"][first] = data["evidence"][first][:-1] + bytes([data["evidence"][first][-1] ^ 0x01])
        with self.assertRaisesRegex(oracle.E4BoardCV2ReplayOracleError, "SHA-256 mismatch"):
            oracle.replay_e4_board_c_v2(
                data["plan_bytes"], data["capture_bytes"], data["session_bytes"], data["evidence"], data["templates_bytes"],
            )

    def test_cf32_nan_is_rejected_after_all_row_hash_links_are_updated(self) -> None:
        data = _make_fixture()
        row = data["manifest"]["records"][0]
        evidence = data["evidence"]
        cf32_ref = row["cf32"]
        changed_cf32 = struct.pack("<f", float("nan")) + evidence[cf32_ref["path"]][4:]
        cf32_ref["sha256"] = _sha(changed_cf32)
        evidence[cf32_ref["path"]] = changed_cf32

        sidecar_ref = row["sidecar"]
        sidecar = json.loads(evidence[sidecar_ref["path"]])
        sidecar["complex_sha256"] = cf32_ref["sha256"]
        sidecar_bytes = _json_bytes(sidecar)
        sidecar_ref["sha256"] = _sha(sidecar_bytes)
        evidence[sidecar_ref["path"]] = sidecar_bytes

        binding_ref = row["binding"]
        binding = json.loads(evidence[binding_ref["path"]])
        binding["cf32"] = cf32_ref
        binding["sidecar"] = sidecar_ref
        binding_bytes = _json_bytes(binding)
        binding_ref["sha256"] = _sha(binding_bytes)
        evidence[binding_ref["path"]] = binding_bytes
        capture_bytes = _capture_bytes_bound_to_session(data, data["manifest"])
        with self.assertRaisesRegex(oracle.E4BoardCV2ReplayOracleError, "non-finite float32"):
            oracle.replay_e4_board_c_v2(
                data["plan_bytes"], capture_bytes, data["session_bytes"],
                evidence, data["templates_bytes"],
            )

    def test_stale_generic_cf32_metadata_alias_is_rejected(self) -> None:
        data = _make_fixture()
        row = data["manifest"]["records"][0]
        evidence = data["evidence"]
        sidecar_ref = row["sidecar"]
        sidecar = json.loads(evidence[sidecar_ref["path"]])
        cf32_metadata_ref = row["cf32_metadata"]

        self.assertEqual(sidecar["complex_metadata_file"], Path(cf32_metadata_ref["path"]).name)
        self.assertEqual(sidecar["complex_metadata_sha256"], cf32_metadata_ref["sha256"])
        sidecar["metadata_sha256"] = "0" * 64
        sidecar_bytes = _json_bytes(sidecar)
        sidecar_ref["sha256"] = _sha(sidecar_bytes)
        evidence[sidecar_ref["path"]] = sidecar_bytes

        binding_ref = row["binding"]
        binding = json.loads(evidence[binding_ref["path"]])
        binding["sidecar"] = sidecar_ref
        binding_bytes = _json_bytes(binding)
        binding_ref["sha256"] = _sha(binding_bytes)
        evidence[binding_ref["path"]] = binding_bytes

        capture_bytes = _capture_bytes_bound_to_session(data, data["manifest"])
        with self.assertRaisesRegex(
            oracle.E4BoardCV2ReplayOracleError,
            r"row 1\.sidecar\.metadata_sha256 differs from the frozen contract",
        ):
            oracle.replay_e4_board_c_v2(
                data["plan_bytes"], capture_bytes, data["session_bytes"],
                evidence, data["templates_bytes"],
            )

    def test_wrong_geometry_is_rejected_before_session_claims(self) -> None:
        data = _make_fixture()
        plan = copy.deepcopy(data["plan"])
        plan["fixed_protocol"]["geometry"]["pcb_edge_gap_cm"] = 30
        with self.assertRaisesRegex(oracle.E4BoardCV2ReplayOracleError, "geometry differs"):
            oracle.replay_e4_board_c_v2(
                _json_bytes(plan), data["capture_bytes"], data["session_bytes"], data["evidence"], data["templates_bytes"],
            )

    def test_rehashed_template_must_match_both_frozen_plan_links(self) -> None:
        data = _make_fixture()
        artifact = json.loads(data["templates_bytes"])
        artifact["templates"]["0"][0] += 0.25
        value_bytes = b"".join(
            struct.pack("<d", float(value))
            for profile in ("0", "1", "2")
            for value in artifact["templates"][profile]
        )
        artifact["template_value_sha256"] = _sha(value_bytes)
        changed_templates = _json_bytes(artifact)
        changed_plan = copy.deepcopy(data["plan"])
        changed_plan["reference_template_sha256"] = oracle._canonical_text_sha256(changed_templates)
        # Leave frozen_inputs.template_sha256 bound to the original artifact.
        with self.assertRaisesRegex(oracle.E4BoardCV2ReplayOracleError, "frozen_inputs.template_sha256"):
            oracle.replay_e4_board_c_v2(
                _json_bytes(changed_plan), data["capture_bytes"], data["session_bytes"],
                data["evidence"], changed_templates,
            )

    def test_rehashed_metadata_rate_inconsistency_is_rejected(self) -> None:
        data = _make_fixture()
        row = data["manifest"]["records"][0]
        evidence = data["evidence"]
        metadata_ref = row["metadata"]
        metadata = json.loads(evidence[metadata_ref["path"]])
        metadata["e4_sample_rate_hz_derived"] += 1.0
        metadata_bytes = _json_bytes(metadata)
        metadata_ref["sha256"] = _sha(metadata_bytes)
        evidence[metadata_ref["path"]] = metadata_bytes

        sidecar_ref = row["sidecar"]
        sidecar = json.loads(evidence[sidecar_ref["path"]])
        sidecar["e4_series"]["metadata_sha256"] = metadata_ref["sha256"]
        sidecar_bytes = _json_bytes(sidecar)
        sidecar_ref["sha256"] = _sha(sidecar_bytes)
        evidence[sidecar_ref["path"]] = sidecar_bytes

        binding_ref = row["binding"]
        binding = json.loads(evidence[binding_ref["path"]])
        binding["metadata"] = metadata_ref
        binding["sidecar"] = sidecar_ref
        binding_bytes = _json_bytes(binding)
        binding_ref["sha256"] = _sha(binding_bytes)
        evidence[binding_ref["path"]] = binding_bytes

        capture_bytes = _capture_bytes_bound_to_session(data, data["manifest"])
        with self.assertRaisesRegex(oracle.E4BoardCV2ReplayOracleError, "metadata and sidecar sample rates differ"):
            oracle.replay_e4_board_c_v2(
                data["plan_bytes"], capture_bytes, data["session_bytes"], evidence, data["templates_bytes"],
            )

    def test_rehashed_off_row_start_activity_fails_source_state_gate(self) -> None:
        data = _make_fixture()
        manifest = data["manifest"]
        row = next(record for record in manifest["records"] if record["role"] == "off")
        evidence = data["evidence"]

        state_ref = row["source_state"]
        state = json.loads(evidence[state_ref["path"]])
        state["command_trace"].append("TX START ASK_LEVEL_FRAME")
        state_bytes = _json_bytes(state)
        state_ref["sha256"] = _sha(state_bytes)
        evidence[state_ref["path"]] = state_bytes

        binding_ref = row["binding"]
        binding = json.loads(evidence[binding_ref["path"]])
        binding["source_state"] = state_ref
        binding_bytes = _json_bytes(binding)
        binding_ref["sha256"] = _sha(binding_bytes)
        evidence[binding_ref["path"]] = binding_bytes
        capture_bytes = _capture_bytes_bound_to_session(data, manifest)

        with self.assertRaisesRegex(oracle.E4BoardCV2ReplayOracleError, "source-off row contains TX activity"):
            oracle.replay_e4_board_c_v2(
                data["plan_bytes"], capture_bytes, data["session_bytes"], evidence, data["templates_bytes"],
            )


if __name__ == "__main__":
    unittest.main()

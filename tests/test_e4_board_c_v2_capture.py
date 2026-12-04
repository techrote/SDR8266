from __future__ import annotations

import hashlib
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Mapping
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import e4_board_c_v2_capture as capture
from sdr8266 import e4_board_c_v2_replay_oracle as replay


PLAN_HASH = "1" * 64
SCHEDULE_HASH = "2" * 64
CREATED = "2026-12-03T19:00:00.000Z"
RUNTIME_CREATED = "2026-12-03T19:01:00.000Z"


def _profile(alias: str, phase: str) -> dict[str, Any]:
    firmware, version, cpu, baud, app_sha = replay._PINNED_PROFILES[alias][phase]
    return {
        "firmware": firmware, "version": version, "cpu_mhz": cpu,
        "serial_baud": baud, "app_image_sha256": app_sha,
    }


def _plan(role: str = "off", profile: int = 0) -> dict[str, Any]:
    aliases = {"Board A": "idle", "Board B": "source", "Board C": "receiver"}
    expected_frame = replay.FRAMES[profile] if role == "active" else None
    planned = {
        "sequence": 1, "capture_id": f"e4c-b01-p{profile}-{'on' if role == 'active' else 'off'}",
        "block": 1, "pair_index_in_block": 1, "pair_id": f"b01-p{profile}",
        "profile": profile, "role": role, "active_first": role == "active",
        "expected_frame_hex": expected_frame,
    }
    return {
        "roles": {
            "receiver_board": "Board C", "source_board": "Board B",
            "idle_board": "Board A", "station_by_board": replay.STATIONS,
        },
        "role_profiles": {
            alias: {
                "role": aliases[alias], "original": _profile(alias, "original"),
                "session": _profile(alias, "session"),
            }
            for alias in aliases
        },
        "schedule": [planned],
    }


def _off_info() -> dict[str, Any]:
    return {
        "chip": "ESP8266EX", "firmware": "sdr8266-tx-fixed-2412",
        "version": "0.1.16", "radio": "off", "tx_window_ms": 0,
        "shutdown_checks_passed": True, "tone_gate_off_readback": True,
        "pbus_teardown_ok": True, "manual_mode_off_readback": True,
        "wifi_off_readback": True, "tx_clock_disable_issued": True,
        "tx_clock_readback": False, "ask": 63, "apwr_code": 32,
        "capabilities": "fixed-ask-frame,fixed-ask-frame-profiles-0-1-2",
    }


def _idle_status() -> dict[str, Any]:
    return {
        "result": "PASS", "claim_class": "PHYSICAL", "device_alias": "Board A",
        "action": "status", "created_utc": CREATED, "query_baud": 115200,
        "radio_off_verified": True,
        "firmware": {
            "chip": "ESP8266EX", "firmware": "sdr8266-rawburst",
            "version": "0.1.3", "cpu_mhz": 80,
            "serial_baud": 115200, "flash_bytes": 4 * 1024 * 1024,
            "radio": "off",
        },
    }


def _state_receipt(plan: Mapping[str, Any], phase: str) -> bytes:
    selected_phase = "original" if phase == "preflight" else "session"
    boards: dict[str, Any] = {}
    for alias in ("Board A", "Board B", "Board C"):
        profile = plan["role_profiles"][alias][selected_phase]
        board = {
            "device_alias": alias, "chip": "ESP8266EX",
            "flash_bytes": 4 * 1024 * 1024,
            "firmware": profile["firmware"], "version": profile["version"],
            "cpu_mhz": profile["cpu_mhz"], "serial_baud": profile["serial_baud"],
            "radio": "off", "app_image_sha256": profile["app_image_sha256"],
        }
        if alias == "Board B":
            board.update(_off_info())
            board.update({
                "device_alias": alias, "chip": "ESP8266EX",
                "flash_bytes": 4 * 1024 * 1024,
                "firmware": profile["firmware"], "version": profile["version"],
                "cpu_mhz": profile["cpu_mhz"], "serial_baud": profile["serial_baud"],
                "radio": "off", "app_image_sha256": profile["app_image_sha256"],
            })
        boards[alias] = board
    value = {
        "schema": capture._DEVICE_STATE_SCHEMA, "claim_class": "PHYSICAL",
        "result": "PASS", "phase": phase, "plan_sha256": PLAN_HASH,
        "created_utc": CREATED if phase == "preflight" else RUNTIME_CREATED,
        "all_radios_off_verified": True,
        "ports_by_board": {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"},
        "boards": boards,
    }
    return json.dumps(value).encode("utf-8")


def _source_stop(profile: int) -> str:
    return (
        "TX_STOPPED reason=frame-complete radio=off shutdown_checks_passed=1 "
        "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
        "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
        "previous_active=1 previous_gate_active=1 tx_mode=fixed-ask-frame "
        f"frame_profile_id={profile} frame_bits_started=40 frame_symbol_updates=39 "
        "pilot_pattern_bits=none long_code_pilot_bits=none long_code_pilot_symbols=0 "
        "previous_pll_offset_units=0 pll_offset_center_restore_issued=0 "
        "frame_max_symbol_lateness_us=0"
    )


def _active_outcome(planned: Mapping[str, Any], prefix: Path, monkeypatch) -> dict[str, Any]:
    profile = int(planned["profile"])
    frame = replay.FRAMES[profile]
    start_command = "TX START ASK_LEVEL_FRAME" if profile == 0 else f"TX START ASK_LEVEL_FRAME PROFILE {profile}"
    start_response = (
        "TX_STARTING mode=fixed-ask-frame "
        f"frame_profile_id={profile} frame_hex={frame} bits=40 symbol_ms=30 "
        "ask_mark=32 ask_space=63 space_gate=on gate=ASK max_symbol_lateness_us=500 "
        "sdk_timer_gate_deadline_ms=1400 channel=1 center_mhz=2412 tone_k=0 "
        "apwr_code=32 analog_scale_return_code=32 measured_rf_power=false"
    )
    stop = _source_stop(profile)
    info = _off_info()
    control = {
        "device_alias": "Board B", "firmware": info,
        "arm_command_sent": True, "arm_command": "TX ARM LOW_POWER_ISM_2412",
        "arm_response": "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed",
        "start_command_sent": True, "start_command": start_command,
        "start_response": start_response, "start_verified": True,
        "frame_stop_response": stop, "estop_command_sent": False,
        "estop_response": None, "frame_complete_verified": True,
        "stop_verified": True, "final_info": info,
        "host_natural_stop_wait_timeout_s": 1.4,
        "host_natural_stop_wait_elapsed_s": 1.2,
        "configuration": {
            "frame_profile_id": profile, "frame_hex": frame,
            "center_frequency_hz": 2_412_000_000, "apwr_code": 32,
            "frame_modulation": "ASK", "ask_mark": 32, "ask_space": 63,
            "tone_code": 0, "space_is_attenuated_carrier": True,
            "frame_duration_s": 1.2, "hard_gate_deadline_ms": 1400,
            "symbol_rate_bps": 100 / 3,
        },
    }
    trace = ["INFO", "TX ARM LOW_POWER_ISM_2412", start_command, "RX " + stop, "INFO"]
    return _capture_outcome(prefix, info, control, trace)


def _capture_outcome(prefix: Path, source_info: dict[str, Any],
                     control: dict[str, Any] | None, trace: list[str]) -> dict[str, Any]:
    raw_path = prefix.with_name(prefix.name + ".e4u32")
    raw = b"".join(struct.pack("<I", sample) for sample in range(1024))
    raw_path.write_bytes(raw)
    metadata_path = prefix.with_name(prefix.name + ".e4u32.json")
    cf32_path = prefix.with_name(prefix.name + ".cf32")
    cf32 = struct.pack("<" + "f" * (4096 * 2), *([0.0] * (4096 * 2)))
    cf32_path.write_bytes(cf32)
    cf32_metadata_path = prefix.with_name(prefix.name + ".cf32.json")
    cf32_metadata_path.write_text(json.dumps({
        "format": "complex-f32-le-interleaved-iq", "claim_class": "PHYSICAL",
        "device_alias": "Board C", "sample_count": 4096, "iq_order": "I,Q",
        "scale": "dimensionless linear; not calibrated RF amplitude",
        "capture_mode": "physical-rx-finite-iq-estimator",
        "sample_rate_hz": 4.0, "estimator_channel": 1,
        "estimator_window_k": 11, "sample_decimation": 16,
        "requested_pll_offset_units": 0, "receiver_prepare_pll_offset_units": 0,
    }), encoding="utf-8")
    metadata_path.write_text(json.dumps({
        "format": "SDR8266-E4U32-v1", "endianness": "little",
        "register": "0x600005E4", "raw_file": raw_path.name,
        "raw_sha256": hashlib.sha256(raw).hexdigest(),
        "sample_count": 1024, "iq_sample_stride": 4,
        "sample_decimation": 16, "estimator_window_k": 11,
        "paired_iq_file": cf32_path.name,
        "e4_sample_rate_hz_derived": 1.0,
    }), encoding="utf-8")
    receipt = {
        "result": "PASS", "claim_class": "PHYSICAL", "device_alias": "Board C",
        "channel": 1, "window_k": 11, "requested_samples": 4096,
        "received_samples": 4096, "sample_decimation": 16,
        "receiver_prepared_before_capture": True,
        "receiver_prepare_pll_offset_units": 0,
        "firmware": {
            "chip": "ESP8266EX", "firmware": "sdr8266-rx-iqest",
            "version": "0.1.10", "radio": "off",
            "rx_gain_capture_profile": "sp8esa-rf0-vga0",
            "rx_gain_capture_rf": 0, "rx_gain_capture_vga": 0,
            "rx_pll_offset_units": 0,
        },
        "receiver_preparation": {
            "readback_verified": True, "gain_profile": "sp8esa-rf0-vga0",
            "rf_gain_code": 0, "vga_gain_code": 0,
        },
        "e4_series": {
            "raw_file": raw_path.name, "raw_sha256": hashlib.sha256(raw).hexdigest(),
            "metadata_file": metadata_path.name,
            "metadata_sha256": hashlib.sha256(metadata_path.read_bytes()).hexdigest(),
            "sample_count": 1024, "sample_stride": 4,
            "paired_iq_file": cf32_path.name,
            "sample_rate_hz_derived": 1.0,
        },
        "complex_file": cf32_path.name,
        "complex_sha256": hashlib.sha256(cf32).hexdigest(),
        "metadata_file": cf32_metadata_path.name,
        "metadata_sha256": hashlib.sha256(cf32_metadata_path.read_bytes()).hexdigest(),
    }
    sidecar_path = prefix.with_name(prefix.name + ".capture.json")
    sidecar_path.write_text(json.dumps(receipt), encoding="utf-8")
    return {
        "capture_receipt": receipt,
        "transmission_control": control,
        "command_trace": trace,
        "pre_info": source_info if control is None else control["firmware"],
        "post_info": source_info if control is None else control["final_info"],
        "failure_code": None,
    }


class FakeOps:
    def __init__(self, role: str, profile: int = 0):
        self.role = role
        self.profile = profile
        self.calls: list[str] = []
        self.active_calls = 0
        self.off_calls = 0

    def verify_selected_endpoints(self) -> None:
        self.calls.append("verify")

    def idle_board_status(self, port: str) -> Mapping[str, Any]:
        self.calls.append("idle_status")
        return _idle_status()

    def capture_active_row(self, planned, receiver_port, source_port, output_prefix):
        self.calls.append("active")
        self.active_calls += 1
        return _active_outcome(planned, output_prefix, None)

    def capture_off_row(self, planned, receiver_port, source_port, output_prefix):
        self.calls.append("off")
        self.off_calls += 1
        return _capture_outcome(output_prefix, _off_info(), None, ["INFO", "INFO"])

    def disarm_receiver(self, receiver_port: str) -> Mapping[str, Any]:
        self.calls.append("disarm")
        return {
            "result": "PASS", "sdk_opmode_readback": "off",
            "firmware": {"radio": "off"},
        }


def _run(tmp_path: Path, role: str = "off", profile: int = 0, ops=None):
    plan = _plan(role, profile)
    plan_bytes = json.dumps(plan).encode("utf-8")
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    (evidence_root / "session").mkdir()
    ports = {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"}
    prepare_admission = {
        "result": "PASS", "plan_sha256": PLAN_HASH,
        "schedule_sha256": SCHEDULE_HASH, "seed_receipt_sha256": "3" * 64,
        "prepare_terminal_sha256": "5" * 64, "prepare_journal_sha256": "6" * 64,
        "ports_by_board": ports,
    }
    with (patch.object(capture.physical_replay, "_validate_plan_and_seed",
                       lambda plan_raw, seed_raw: (plan, PLAN_HASH, SCHEDULE_HASH, 17, "3" * 64)),
          patch.object(capture, "_verify_capture_source_identities", lambda raw: "4" * 64),
          patch.object(capture.physical_replay, "admit_e4_board_c_v2_prepare_receipt",
                       lambda **kwargs: prepare_admission)):
        return capture.run_e4_board_c_v2_capture(
            plan_bytes=plan_bytes, seed_receipt_bytes=b"synthetic seed receipt",
            prepare_terminal_path="session/prepare/prepare-terminal.json",
            preflight_receipt_bytes=_state_receipt(plan, "preflight"),
            runtime_preflight_receipt_bytes=_state_receipt(plan, "runtime_preflight"),
            ports_by_board=ports,
            capture_dir="session/capture", evidence_root=evidence_root,
            operator_confirmed_physical_capture=True,
            device_ops=ops or FakeOps(role, profile),
        )


class BoardCV2CaptureTests(unittest.TestCase):
    def test_physical_flag_is_required_before_plan_or_device_access(self):
        ops = FakeOps("off")
        with self.assertRaisesRegex(capture.E4BoardCV2CaptureError, "explicit operator"):
            capture.run_e4_board_c_v2_capture(
                plan_bytes=b"invalid", seed_receipt_bytes=b"invalid",
                prepare_terminal_path="session/prepare/prepare-terminal.json",
                preflight_receipt_bytes=b"invalid",
                runtime_preflight_receipt_bytes=b"invalid", ports_by_board={},
                capture_dir="session/capture", operator_confirmed_physical_capture=False,
                device_ops=ops,
            )
        self.assertEqual(ops.calls, [])

    def test_off_row_produces_v2_artifacts_and_ends_source_and_receiver_off(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ops = FakeOps("off")
            result = _run(root, role="off", ops=ops)
            self.assertTrue(result["capture_complete"])
            self.assertEqual(result["result"], "CAPTURE_COMPLETE_RESTORATION_PENDING")
            self.assertEqual((result["planned_rows"], result["completed_rows"]), (1, 1))
            self.assertEqual(result["receiver_disarm_result"], "PASS")
            self.assertEqual((ops.active_calls, ops.off_calls), (0, 1))
            record = result["records"][0]
            self.assertTrue(record["sidecar"]["path"].endswith(".capture.json"))
            evidence_root = result["manifest_path"].parents[2]
            sidecar = json.loads((evidence_root / record["sidecar"]["path"]).read_text(encoding="utf-8"))
            source_state = json.loads(
                (evidence_root / record["source_state"]["path"]).read_text(encoding="utf-8")
            )
            self.assertEqual(sidecar["schema"], capture._SIDECAR_SCHEMA)
            self.assertEqual(sidecar["device_alias"], "Board C")
            self.assertIsNone(sidecar["transmission_control"])
            cf32_metadata_path = evidence_root / record["cf32_metadata"]["path"]
            final_cf32_metadata_digest = hashlib.sha256(cf32_metadata_path.read_bytes()).hexdigest()
            self.assertEqual(sidecar["metadata_file"], cf32_metadata_path.name)
            self.assertEqual(sidecar["metadata_sha256"], final_cf32_metadata_digest)
            self.assertEqual(sidecar["complex_metadata_file"], sidecar["metadata_file"])
            self.assertEqual(sidecar["complex_metadata_sha256"], sidecar["metadata_sha256"])
            self.assertEqual(source_state["schema"], capture._SOURCE_STATE_SCHEMA)
            self.assertEqual(source_state["command_trace"], ["INFO", "INFO"])
            self.assertEqual(source_state["tx_start_count"], 0)
            self.assertTrue(sidecar["transmitter_state_verified_off"])

    def test_failed_capture_retains_source_state_without_counting_row_complete(self):
        class MissingReceiptOps(FakeOps):
            def capture_off_row(self, planned, receiver_port, source_port, output_prefix):
                self.calls.append("off")
                self.off_calls += 1
                info = _off_info()
                return {
                    "pre_info": info, "post_info": info,
                    "command_trace": ["INFO", "INFO"],
                    "failure_code": "synthetic_missing_capture_receipt",
                }

        with tempfile.TemporaryDirectory() as temporary:
            result = _run(Path(temporary), role="off", ops=MissingReceiptOps("off"))
            self.assertFalse(result["capture_complete"])
            self.assertEqual(result["result"], "FAIL")
            self.assertEqual((result["planned_rows"], result["completed_rows"], result["retained_rows"]),
                             (1, 0, 1))
            record = result["records"][0]
            self.assertEqual(record["artifact_validation"]["result"], "FAIL")
            state_path = result["manifest_path"].parents[2] / record["source_state"]["path"]
            self.assertTrue(state_path.is_file())
            source_state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(source_state["result"], "PASS")
            self.assertEqual(result["failure"]["failure_code"], "synthetic_missing_capture_receipt")

    def test_active_row_source_trace_has_one_start_and_off_bookends(self):
        planned = _plan("active", 1)["schedule"][0]
        info = _off_info()
        frame = replay.FRAMES[1]
        start_command = "TX START ASK_LEVEL_FRAME PROFILE 1"
        start = (
            "TX_STARTING mode=fixed-ask-frame frame_profile_id=1 "
            f"frame_hex={frame} bits=40 symbol_ms=30 ask_mark=32 ask_space=63 "
            "space_gate=on gate=ASK max_symbol_lateness_us=500 "
            "sdk_timer_gate_deadline_ms=1400 channel=1 center_mhz=2412 tone_k=0 "
            "apwr_code=32 analog_scale_return_code=32 measured_rf_power=false"
        )
        stop = _source_stop(1)
        control = {
            "device_alias": "Board B", "firmware": info,
            "arm_command_sent": True, "arm_command": "TX ARM LOW_POWER_ISM_2412",
            "arm_response": "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed",
            "start_command_sent": True, "start_command": start_command,
            "start_response": start, "start_verified": True,
            "frame_stop_response": stop, "estop_command_sent": False,
            "estop_response": None, "frame_complete_verified": True,
            "stop_verified": True, "final_info": info,
            "host_natural_stop_wait_timeout_s": 1.5,
            "configuration": {
                "frame_profile_id": 1, "frame_hex": frame,
                "center_frequency_hz": 2_412_000_000, "apwr_code": 32,
                "frame_modulation": "ASK", "ask_mark": 32, "ask_space": 63,
                "tone_code": 0, "space_is_attenuated_carrier": True,
                "frame_duration_s": 1.2, "hard_gate_deadline_ms": 1400,
                "symbol_rate_bps": 100 / 3,
            },
        }
        outcome = {
            "pre_info": info, "post_info": info,
            "command_trace": ["INFO", "TX ARM LOW_POWER_ISM_2412",
                              start_command, "RX " + stop, "INFO"],
            "transmission_control": control,
        }
        state = capture._make_source_state(planned, PLAN_HASH, outcome)
        self.assertEqual(state["result"], "PASS")
        self.assertEqual(state["tx_start_count"], 1)
        self.assertFalse(state["estop_command_sent"])

    def test_frozen_active_row_dispatches_one_bounded_source_transaction(self):
        with tempfile.TemporaryDirectory() as temporary:
            ops = FakeOps("active", profile=1)
            result = _run(Path(temporary), role="active", profile=1, ops=ops)
            self.assertTrue(result["capture_complete"])
            self.assertEqual((ops.active_calls, ops.off_calls), (1, 0))
            state_ref = result["records"][0]["source_state"]
            state_path = result["manifest_path"].parents[2] / state_ref["path"]
            state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(state["tx_start_count"], 1)
            self.assertEqual(state["frame_profile_id"], 1)
            self.assertFalse(state["estop_command_sent"])

    def test_custom_root_and_existing_capture_dir_fail_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = _run(root, role="off")
            evidence_root = root / "evidence"
            with self.assertRaisesRegex(capture.E4BoardCV2CaptureError, "already exists"):
                capture._validate_capture_location(evidence_root, "session/capture")
            manifest = json.loads(result["manifest_path"].read_text(encoding="utf-8"))
            expected = replay._compact_json_sha256(
                json.loads(_state_receipt(_plan(), "runtime_preflight"))
            )
            self.assertEqual(manifest["runtime_preflight_sha256"], expected)

    def test_duplicate_ports_are_rejected_before_any_device_call(self):
        with tempfile.TemporaryDirectory() as temporary:
            ops = FakeOps("off")
            plan = _plan()
            evidence_root = Path(temporary) / "evidence"
            evidence_root.mkdir()
            with (patch.object(capture.physical_replay, "_validate_plan_and_seed",
                               lambda plan_raw, seed_raw: (plan, PLAN_HASH, SCHEDULE_HASH, 17, "3" * 64)),
                  patch.object(capture, "_verify_capture_source_identities", lambda raw: "4" * 64),
                  patch.object(capture.physical_replay, "admit_e4_board_c_v2_prepare_receipt",
                               lambda **kwargs: {
                                   "result": "PASS", "plan_sha256": PLAN_HASH,
                                   "schedule_sha256": SCHEDULE_HASH,
                                   "seed_receipt_sha256": "3" * 64,
                                   "prepare_terminal_sha256": "5" * 64,
                                   "prepare_journal_sha256": "6" * 64,
                                   "ports_by_board": {"Board A": "COM21", "Board B": "COM12", "Board C": "COM24"},
                               })):
                with self.assertRaisesRegex(capture.E4BoardCV2CaptureError, "port map"):
                    capture.run_e4_board_c_v2_capture(
                        plan_bytes=b"synthetic", seed_receipt_bytes=b"synthetic seed",
                        prepare_terminal_path="prepare/prepare-terminal.json",
                        preflight_receipt_bytes=_state_receipt(plan, "preflight"),
                        runtime_preflight_receipt_bytes=_state_receipt(plan, "runtime_preflight"),
                        ports_by_board={"Board A": "COM21", "Board B": "COM21", "Board C": "COM24"},
                        capture_dir="capture", evidence_root=evidence_root,
                        operator_confirmed_physical_capture=True, device_ops=ops,
                    )
            self.assertEqual(ops.calls, [])

from __future__ import annotations

import hashlib
import json
import struct
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import e4_board_c_v2_identity
from sdr8266.iqest_register_model import model_register_words
from sdr8266.iqest_source_association_002_gate import GATE_QUERY_COMMAND, _query_id
from sdr8266.protocol import (Frame, KIND_IQ_CF32, KIND_IQ_E4_U32,
                              KIND_IQ_RAW_REGISTER_U32X3, encode_frame)
from sdr8266.iqest_source_association_002_finalizer import (
    BUILD_RECEIPT_SHA256, BUILD_RECEIPT_PATH, EXPERIMENT, FREEZE_PATH,
    IMAGE_BYTES, IMAGE_SHA256, PLAN_PATH, PLAN_SHA256, RESULT_SCHEMA,
    TX_BUILD_RECEIPT_PATH, TX_BUILD_RECEIPT_SHA256, TX_CANDIDATE_BYTES,
    TX_CANDIDATE_SHA256, TX_RESTORE_BUILD_SHA256, TX_RESTORE_BUILD_PATH, TX_RESTORE_BYTES,
    TX_RESTORE_IMAGE_PATH, TX_RESTORE_SHA256, _expected_rows,
    finalize_session,
)
from tools import freeze_iqest_source_association_002 as freeze


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _safe_tx_info(version: str) -> dict[str, Any]:
    return {
        "chip": "ESP8266EX", "firmware": "sdr8266-tx-fixed-2412",
        "version": version, "cpu_mhz": 80, "flash_bytes": 4 * 1024 * 1024,
        "radio": "off", "tx_window_ms": 0, "shutdown_checks_passed": True,
        "tone_gate_off_readback": True, "pbus_teardown_ok": True,
        "manual_mode_off_readback": True, "wifi_off_readback": True,
        "tx_clock_disable_issued": True, "tx_clock_readback": False,
    }


def _make_control(expected: dict[str, Any], session_id: str,
                  plan_sha: str, preflight_sha: str,
                  accept_ccount: int, first_iq: int) -> dict[str, Any]:
    active = expected["slot"] == "on"
    write_start = 1_004_500_000
    begin_complete = 1_054_500_000
    capture_return = 1_451_500_000 if active else None
    control: dict[str, Any] = {
        "schema": "sdr8266-iqest-source-control-v1",
        "session_id": session_id, "plan_sha256": plan_sha,
        "runtime_preflight_sha256": preflight_sha,
        "capture_id": expected["capture_id"], "block_id": expected["block_id"],
        "block_kind": expected["block_kind"], "slot": expected["slot"],
        "source_board": "Board B/middle Wemos D1 mini", "source_port": "COM2",
        "source_enabled": active, "source_info_before": _safe_tx_info("0.1.19"),
        "source_final_info": _safe_tx_info("0.1.19"),
        "gate_before_capture": "TG 0 0 0 0 63", "gate_after_capture": "TG 0 0 0 0 63",
        "gate_after_start_pre_capture": "TG 1 1 1 27000 32" if active else None,
        "active_gate_query_rtt_us": 1500 if active else None,
        "source_frame_remaining_lower_bound_us": 1_135_000 if active else None,
        "gate_to_capture_request_us": 2000 if active else None,
        "start_ack_received_monotonic_ns": 1_000_000_000 if active else None,
        "active_gate_query_started_monotonic_ns": 1_001_000_000 if active else None,
        "active_gate_query_received_monotonic_ns": 1_002_500_000 if active else None,
        "receiver_capture_request_monotonic_ns": write_start,
        "receiver_capture_begin_received_monotonic_ns": begin_complete,
        "receiver_capture_request_to_begin_us": 50_000,
        "capture_return_monotonic_ns": capture_return,
        "natural_stop_response_read_monotonic_ns": 1_500_000_000 if active else None,
        "receiver_capture_span_s_from_cycles": 6_300_000 / 160_000_000,
        "receiver_capture_cycle_counter_u32": [first_iq, (first_iq + 6_300_000) & 0xFFFFFFFF],
        "receiver_capture_cycle_counter_cpu_mhz": 160,
        "receiver_capture_cycle_interval_count": 63,
        "receiver_capture_invalid_cycle_intervals": 0,
        "receiver_command_accept_cycle_counter_u32": accept_ccount,
        "receiver_first_iq_cycle_counter_u32": first_iq,
        "receiver_command_accept_to_first_iq_cycles": (first_iq - accept_ccount) & 0xFFFFFFFF,
        "receiver_command_accept_to_first_iq_s_from_cycles": 100_000 / 160_000_000,
        "receiver_capture_begin_received_monotonic_ns": begin_complete,
        "arm_response": (
            "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
            "arm_ms=5000 radio=armed" if active else None
        ),
        "start_response": None,
        "frame_stop_response": None,
        "capture_return_elapsed_from_start_ack_s": None,
        "capture_return_within_two_seconds_of_start_ack": None,
        "source_command_trace": ["TX GATE?", "TX GATE?"],
        "estop_command_sent": False,
    }
    if active:
        control.update({
            "start_response": (
                "TX_STARTING mode=fixed-ask-frame frame_profile_id=0 "
                "frame_hex=55d301a5f5 bits=40 symbol_ms=30 ask_mark=32 ask_space=63 "
                "space_gate=on gate=ASK max_symbol_lateness_us=500 "
                "sdk_timer_gate_deadline_ms=1400 channel=1 center_mhz=2412 tone_k=0 "
                "apwr_code=32 analog_scale_return_code=32 measured_rf_power=false"
            ),
            "frame_stop_response": (
                "TX_STOPPED reason=frame-complete radio=off shutdown_checks_passed=1 "
                "gate_off_readback=1 pbus_teardown_ok=1 manual_mode_off_readback=1 "
                "wifi_off_readback=1 tx_clock_disable_issued=1 tx_clock_readback=false "
                "previous_active=1 previous_gate_active=1 tx_mode=fixed-ask-frame "
                "frame_profile_id=0 frame_bits_started=40 frame_symbol_updates=39 "
                "frame_max_symbol_lateness_us=0"
            ),
            "capture_return_elapsed_from_start_ack_s": 0.4515,
            "capture_return_within_two_seconds_of_start_ack": True,
            "source_command_trace": [
                "TX GATE?", "TX ARM LOW_POWER_ISM_2412", "TX START ASK_LEVEL_FRAME",
                "TX GATE?", "TX GATE?",
            ],
        })
    return control


def _gate_query_proof(port: str, version: str, response: str,
                      session_id: str, phase: str) -> dict[str, Any]:
    raw = (response + "\r\n").encode("ascii")
    context = f"{session_id}:{phase}"
    proof = {
        "schema": "sdr8266-iqest-source-association-002-gate-query-v1",
        "result": "PASS", "command": "TX GATE?",
        "command_bytes_hex": GATE_QUERY_COMMAND.hex().upper(),
        "command_bytes_written": len(GATE_QUERY_COMMAND),
        "port_locator": port, "firmware_version": version,
        "response_line": response, "response_bytes_hex": raw.hex().upper(),
        "response_bytes_sha256": _sha(raw),
        "query_started_monotonic_ns": 100, "response_received_monotonic_ns": 200,
        "clock_domain": "host perf_counter_ns around serial API calls",
        "timestamps_are_wire_times": False, "gate_off_verified": True,
        "receipt_context": context, "phase": phase,
        "query_id": None,
    }
    proof["query_id"] = _query_id(proof)
    return proof


def _runtime_devices(ports: dict[str, str], *, session_id: str = "synthetic-finalizer-test",
                    post_source_restore: bool = False,
                    post_receiver_restore: bool = False) -> dict[str, Any]:
    a = {
        "chip": "ESP8266EX", "firmware": "sdr8266-rawburst", "version": "0.1.3",
        "cpu_mhz": 80, "flash_bytes": 4 * 1024 * 1024, "radio": "off",
    }
    if post_receiver_restore:
        b = _safe_tx_info("0.1.18")
        c = {
            "chip": "ESP8266EX", "firmware": "sdr8266-rawburst", "version": "0.1.5",
            "cpu_mhz": 160, "flash_bytes": 4 * 1024 * 1024, "radio": "off",
            "serial_baud": 460800,
        }
        b_gate = "TG 0 0 0 0"
    elif post_source_restore:
        b = _safe_tx_info("0.1.18")
        c = {
            "chip": "ESP8266EX", "firmware": "sdr8266-rx-iqest", "version": "0.2.2-rawreg",
            "cpu_mhz": 160, "flash_bytes": 4 * 1024 * 1024, "radio": "off",
            "raw_register_capture_supported": True, "rawreg_accept_ccount_supported": True,
        }
        b_gate = "TG 0 0 0 0"
    else:
        b = _safe_tx_info("0.1.19")
        c = {
            "chip": "ESP8266EX", "firmware": "sdr8266-rx-iqest", "version": "0.2.2-rawreg",
            "cpu_mhz": 160, "flash_bytes": 4 * 1024 * 1024, "radio": "off",
            "raw_register_capture_supported": True, "rawreg_accept_ccount_supported": True,
        }
        b_gate = "TG 0 0 0 0 63"
    return {
        "Board A": {"port_locator": ports["Board A"], "radio_off_verified": True,
                    "firmware_status": a},
        "Board B": {"port_locator": ports["Board B"], "radio_off_verified": True,
                    "firmware_status": b, "gate_query_command": "TX GATE?",
                    "gate_query_evidence": _gate_query_proof(
                        ports["Board B"], b["version"], b_gate, session_id,
                        "candidate-role" if post_source_restore or post_receiver_restore else "runtime",
                    ),
                    "gate_response": b_gate},
        "Board C": {"port_locator": ports["Board C"], "radio_off_verified": True,
                    "firmware_status": c},
    }


def _make_wire(accept_ccount: int, iq_code: int) -> tuple[bytes, bytes, str, list[int]]:
    raw_count = 1024
    raw_i = [iq_code << 11] * raw_count
    raw_q = [0] * raw_count
    raw_e4 = [0] * raw_count
    model = model_register_words(raw_i, raw_q, raw_e4, 11, 16)
    cycles = [((accept_ccount + 100_000 + index * 100_000) & 0xFFFFFFFF)
              for index in range(64)]
    first_iq = cycles[0]
    accept_delta = (first_iq - accept_ccount) & 0xFFFFFFFF
    raw_frames = 25
    begin = (
        "RX_BEGIN_RAWREG frames=27 sample_count=64 channel=1 k=11 cpu_mhz=160 "
        "scale=x64 decimation=16 raw_sample_count=1024 e4_count=1024 "
        "e4_mean_u32=0 e4_min_u32=0 e4_max_u32=0 e4_series_count=16 "
        "e4_series_stride=4 iq_frames=1 e4_frames=1 rawreg_count=1024 "
        f"rawreg_frames={raw_frames} rawreg_record_bytes=12 rawreg_records_per_frame=42 "
        f"rawreg_command_accept_ccount={accept_ccount} "
        f"rawreg_first_iq_ccount={first_iq} rawreg_accept_to_first_iq_cycles={accept_delta} "
        "rawreg_admission_heap=20000 pll_offset_units=0"
    )
    iq_payload = b"".join(struct.pack("<Ihh", cycle, code_i, code_q)
                          for cycle, (code_i, code_q) in zip(cycles, model.iq_i16, strict=True))
    e4_payload = b"".join(struct.pack("<I", value) for value in model.e4_series_u32)
    frames = [Frame(KIND_IQ_CF32, 0, 10, iq_payload),
              Frame(KIND_IQ_E4_U32, 1, 10, e4_payload)]
    raw_registers = list(zip(raw_i, raw_q, raw_e4, strict=True))
    for frame_index in range(raw_frames):
        chunk = raw_registers[frame_index * 42:(frame_index + 1) * 42]
        payload = b"".join(struct.pack("<III", *record) for record in chunk)
        frames.append(Frame(KIND_IQ_RAW_REGISTER_U32X3, frame_index + 2, 10, payload))
    wire = (b"".join(encode_frame(frame.kind, frame.sequence, frame.device_us, frame.payload)
                     for frame in frames) + b"RX_END radio=off\r\n")
    cf32 = b"".join(struct.pack("<ff", i / 32768.0, q / 32768.0)
                     for i, q in model.iq_i16)
    return wire, cf32, begin, cycles


class IQestSourceAssociation002FinalizerTests(unittest.TestCase):
    def _fixture(self, directory: Path) -> dict[str, Any]:
        plan = json.loads((ROOT / PLAN_PATH).read_text(encoding="utf-8"))
        expected_rows = _expected_rows(plan)
        ports = {"Board A": "COM1", "Board B": "COM2", "Board C": "COM3"}
        session_id = "synthetic-finalizer-test"
        now = datetime.now(timezone.utc)
        stamp = lambda seconds: (now + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")

        runtime = {
            "schema": "sdr8266-iqest-source-association-preflight-v1", "result": "PASS",
            "ports_by_board": ports, "serial_accessed": True, "s3_endpoints_opened": False,
            "serial_ports_opened": [ports["Board A"], ports["Board B"], ports["Board C"]],
            "devices_by_board": _runtime_devices(ports, session_id=session_id), "created_utc": stamp(-60),
            "gate_query_session_id": session_id, "gate_query_phase": "runtime",
            "gate_query_receipt_schema": "sdr8266-iqest-source-association-002-runtime-role-gate-receipt-v1",
            "completed_utc": stamp(-59),
        }
        runtime_path = directory / "runtime-preflight.json"
        runtime_path.write_bytes(_json_bytes(runtime))
        runtime_sha = _sha(runtime_path.read_bytes())

        flash = {
            "schema": "sdr8266-iqest-rawreg-flash-v1", "result": "PASS",
            "board": "Board C/right Wemos D1 mini", "port": ports["Board C"],
            "chip": "ESP8266EX", "firmware_version": "0.2.2-rawreg",
            "cpu_mhz": 160, "flash_bytes": 4 * 1024 * 1024,
            "image_sha256": IMAGE_SHA256, "image_bytes": IMAGE_BYTES,
            "readback_sha256": IMAGE_SHA256, "readback_result": "PASS",
            "build_receipt_sha256": BUILD_RECEIPT_SHA256,
            "preflight_result": "PASS", "preflight_radio_off": True,
            "identity_preflight_sha256": "A" * 64,
            "completed_utc": stamp(-64),
        }
        flash_path = directory / "candidate-flash.json"
        flash_path.write_bytes(_json_bytes(flash))
        flash_sha = _sha(flash_path.read_bytes())

        source_identity_sha = "B" * 64
        source_flash = {
            "schema": "sdr8266-iqest-source-association-tx-flash-v1", "result": "PASS",
            "action": "install", "board": "Board B/middle Wemos D1 mini",
            "port": ports["Board B"], "firmware_version": "0.1.19",
            "image_bytes": TX_CANDIDATE_BYTES, "image_sha256": TX_CANDIDATE_SHA256,
            "readback_sha256": TX_CANDIDATE_SHA256,
            "write_readback_result": "PASS",
            "build_receipt_file": TX_BUILD_RECEIPT_PATH.name,
            "build_receipt_sha256": TX_BUILD_RECEIPT_SHA256,
            "gate_query_session_id": session_id,
            "postflash_gate_response": "TG 0 0 0 0 63",
            "preflash_gate_query_command": "TX GATE?",
            "prewrite_gate_query_command": "TX GATE?",
            "postflash_gate_query_command": "TX GATE?",
            "preflash_gate_query_evidence": _gate_query_proof(
                ports["Board B"], "0.1.18", "TG 0 0 0 0", session_id, "source-install-preflash"),
            "prewrite_gate_query_evidence": _gate_query_proof(
                ports["Board B"], "0.1.18", "TG 0 0 0 0", session_id, "source-install-prewrite"),
            "postflash_gate_query_evidence": _gate_query_proof(
                ports["Board B"], "0.1.19", "TG 0 0 0 0 63", session_id, "source-install-postflash"),
            "preflash_gate_response": "TG 0 0 0 0",
            "preflash_info": _safe_tx_info("0.1.18"),
            "postflash_info": _safe_tx_info("0.1.19"),
            "device_identity_sha256": source_identity_sha,
            "created_utc": stamp(-66), "completed_utc": stamp(-65),
        }
        source_flash_path = directory / "source-candidate-flash.json"
        source_flash_path.write_bytes(_json_bytes(source_flash))
        source_flash_sha = _sha(source_flash_path.read_bytes())

        session: dict[str, Any] = {
            "schema": "sdr8266-iqest-source-association-002-session-v1",
            "experiment": EXPERIMENT, "session_id": session_id,
            "plan_file": PLAN_PATH.as_posix(), "plan_sha256": PLAN_SHA256,
            "source_freeze_sha256": _sha((ROOT / FREEZE_PATH).read_bytes()),
            "ports_by_board": ports,
            "runtime_preflight_file": runtime_path.name,
            "runtime_preflight_sha256": runtime_sha,
            "candidate_build_receipt_file": BUILD_RECEIPT_PATH.as_posix(),
            "candidate_build_receipt_sha256": BUILD_RECEIPT_SHA256,
            "build_receipt_sha256": BUILD_RECEIPT_SHA256,
            "candidate_image_sha256": IMAGE_SHA256,
            "candidate_image_bytes": IMAGE_BYTES,
            "candidate_flash_receipt_file": flash_path.name,
            "candidate_flash_receipt_sha256": flash_sha,
            "source_build_receipt_file": TX_BUILD_RECEIPT_PATH.as_posix(),
            "source_build_receipt_sha256": TX_BUILD_RECEIPT_SHA256,
            "source_flash_receipt_file": source_flash_path.name,
            "source_flash_receipt_sha256": source_flash_sha,
            "gate_query_session_id": session_id,
            "controlled_tx_commanded": True, "controlled_tx_command_count": 12,
            "result": "CAPTURE_COMPLETE_REQUIRES_OFFLINE_FINALIZATION_AND_RESTORATION",
            "completed_captures": 72, "failure": None,
            "capture_started_utc": stamp(0), "completed_utc": stamp(1),
            "updated_utc": stamp(1), "rows": [],
        }

        for index, expected in enumerate(expected_rows):
            accept_ccount = (0xFFFFFF00 + 1_000_000 * index) & 0xFFFFFFFF
            iq_code = 5 if expected["slot"] == "on" else 0
            wire, cf32, begin, cycles = _make_wire(accept_ccount, iq_code)
            wire_path = directory / f"row-{index + 1:02d}.s26wire"
            cf32_path = directory / f"row-{index + 1:02d}.cf32"
            wire_path.write_bytes(wire)
            cf32_path.write_bytes(cf32)
            first_iq = cycles[0]
            control = _make_control(expected, session_id, PLAN_SHA256,
                                    runtime_sha, accept_ccount, first_iq)
            write_start = control["receiver_capture_request_monotonic_ns"]
            capture_return = control.get("capture_return_monotonic_ns")
            capture: dict[str, Any] = {
                "result": "PASS", "acquisition_integrity": "PASS",
                "device_alias": "Board C/right Wemos D1 mini", "port": ports["Board C"],
                "requested_samples": 64, "received_samples": 64,
                "sample_decimation": 16, "window_k": 11, "channel": 1,
                "receiver_gain_profile_requested": "sp8esa-rf0-vga0",
                "requested_pll_offset_units": 0, "receiver_prepared_before_capture": True,
                "receiver_preparation": {
                    "gain_profile": "sp8esa-rf0-vga0", "pll_offset_units": 0,
                    "readback_verified": True, "rf_gain_code": 0, "vga_gain_code": 0,
                },
                "terminal_acknowledgment_received": True,
                "radio_off_before_serial_transfer": True,
                "firmware": {
                    "chip": "ESP8266EX", "firmware": "sdr8266-rx-iqest",
                    "version": "0.2.2-rawreg", "cpu_mhz": 160,
                    "flash_bytes": 4 * 1024 * 1024, "radio": "off",
                    "raw_register_capture_supported": True,
                    "rawreg_accept_ccount_supported": True,
                    "raw_register_output_limit": 64, "raw_register_record_bytes": 12,
                },
                "firmware_identity_expected": {
                    "chip": "ESP8266EX", "cpu_mhz": 160,
                    "flash_bytes": 4 * 1024 * 1024,
                    "version": "0.2.2-rawreg", "image_sha256": IMAGE_SHA256,
                },
                "firmware_readback_provenance": {
                    "board": "Board C/right Wemos D1 mini", "port": ports["Board C"],
                    "chip": "ESP8266EX", "firmware_version": "0.2.2-rawreg",
                    "cpu_mhz": 160, "flash_bytes": 4 * 1024 * 1024,
                    "result": "PASS", "readback_result": "PASS",
                    "image_sha256": IMAGE_SHA256, "readback_sha256": IMAGE_SHA256,
                    "flash_receipt_file": flash_path.name,
                    "flash_receipt_sha256": flash_sha,
                },
                "raw_register_replay": {
                    "result": "PASS", "iq_transform_exact": True,
                    "e4_stride_transform_exact": True, "e4_summary_exact": True,
                },
                "raw_wire_file": wire_path.name, "raw_wire_sha256": hashlib.sha256(wire).hexdigest(),
                "complex_file": cf32_path.name, "complex_sha256": hashlib.sha256(cf32).hexdigest(),
                "rx_accept_line": f"RX_ACCEPT_RAWREG ccount={accept_ccount}",
                "rx_begin_line": begin,
                "capture_id": expected["capture_id"], "plan_sha256": PLAN_SHA256,
                "source_association_control": control,
                "measurements": {
                    "capture_acceptance_state": "accepted", "rx_begin_received": True,
                    "rx_accept_line": f"RX_ACCEPT_RAWREG ccount={accept_ccount}",
                    "rx_accept_ccount": accept_ccount,
                    "command_accept_cycle_counter_u32": accept_ccount,
                    "first_iq_cycle_counter_u32": first_iq,
                    "command_accept_to_first_iq_cycles": 100_000,
                    "command_accept_to_first_iq_s_from_cycles": 100_000 / 160_000_000,
                    "cycle_counter_cpu_mhz": 160,
                    "cycle_counter_u32": [first_iq, (first_iq + 6_300_000) & 0xFFFFFFFF],
                    "cycle_interval_count": 63, "cycle_intervals_invalid": 0,
                    "intervals_invalid": 0,
                    "capture_duration_s_from_cycles": 6_300_000 / 160_000_000,
                    "capture_accept_received_monotonic_ns": write_start + 10_000_000,
                    "capture_begin_received_monotonic_ns": 1_054_500_000,
                    "capture_return_monotonic_ns": capture_return,
                    "host_capture_timing": {
                        "clock_domain": "host time.perf_counter_ns; serial API and host-read observations",
                        "timestamps_are_wire_times": False,
                        "capture_request_write_api_start_perf_counter_ns": write_start,
                        "capture_request_write_api_return_perf_counter_ns": write_start + 1_000,
                        "rx_accept_first_byte_read_perf_counter_ns": write_start + 5_000_000,
                        "rx_accept_line_complete_perf_counter_ns": write_start + 10_000_000,
                        "rx_begin_first_byte_read_perf_counter_ns": write_start + 11_000_000,
                        "rx_begin_line_complete_perf_counter_ns": 1_054_500_000,
                    },
                },
            }
            capture_path = directory / f"row-{index + 1:02d}.capture.json"
            capture_path.write_bytes(_json_bytes(capture))
            capture_sha = _sha(capture_path.read_bytes())
            replay = {
                "result": "PASS", "capture_receipt_file": capture_path.name,
                "capture_receipt_sha256": capture_sha.lower(),
                "capture_time_offline_agreement": True,
                "input_capture_receipt_result": "PASS",
                "wire_sha256": hashlib.sha256(wire).hexdigest(),
                "iq_transform_exact": True, "e4_stride_transform_exact": True,
                "e4_summary_exact": True,
            }
            replay_path = directory / f"row-{index + 1:02d}.replay.json"
            replay_path.write_bytes(_json_bytes(replay))
            session["rows"].append({
                **expected, "result": "PASS",
                "capture_receipt_file": capture_path.name,
                "capture_receipt_sha256": capture_sha,
                "independent_replay_file": replay_path.name,
                "independent_replay_sha256": _sha(replay_path.read_bytes()),
            })

        tx_restore = {
            "schema": "sdr8266-iqest-source-association-tx-flash-v1", "result": "PASS",
            "action": "restore", "board": "Board B/middle Wemos D1 mini", "port": ports["Board B"],
            "firmware_version": "0.1.18", "image_bytes": TX_RESTORE_BYTES,
            "image_sha256": TX_RESTORE_SHA256, "readback_sha256": TX_RESTORE_SHA256,
            "write_readback_result": "PASS", "build_receipt_file": TX_RESTORE_BUILD_PATH.name,
            "build_receipt_sha256": TX_RESTORE_BUILD_SHA256,
            "source_flash_receipt_sha256": source_flash_sha,
            "gate_query_session_id": session_id,
            "preflash_gate_query_command": "TX GATE?",
            "prewrite_gate_query_command": "TX GATE?",
            "postflash_gate_query_command": "TX GATE?",
            "preflash_gate_query_evidence": _gate_query_proof(
                ports["Board B"], "0.1.19", "TG 0 0 0 0 63", session_id, "source-restore-preflash"),
            "prewrite_gate_query_evidence": _gate_query_proof(
                ports["Board B"], "0.1.19", "TG 0 0 0 0 63", session_id, "source-restore-prewrite"),
            "postflash_gate_query_evidence": _gate_query_proof(
                ports["Board B"], "0.1.18", "TG 0 0 0 0", session_id, "source-restore-postflash"),
            "device_identity_sha256": source_identity_sha,
            "postflash_gate_response": "TG 0 0 0 0", "prewrite_gate_response": "TG 0 0 0 0 63",
            "prewrite_info": _safe_tx_info("0.1.19"),
            "postflash_info": _safe_tx_info("0.1.18"),
            "created_utc": stamp(2), "completed_utc": stamp(3),
        }
        tx_restore_path = directory / "source-restoration.json"
        tx_restore_path.write_bytes(_json_bytes(tx_restore))

        role = {
            "schema": "sdr8266-iqest-source-association-preflight-v1", "result": "PASS",
            "ports_by_board": ports, "serial_accessed": True,
            "serial_ports_opened": [ports["Board A"], ports["Board B"], ports["Board C"]],
            "s3_endpoints_opened": False,
            "devices_by_board": _runtime_devices(ports, session_id=session_id,
                                                   post_source_restore=True),
            "gate_query_session_id": session_id, "gate_query_phase": "candidate-role",
            "gate_query_receipt_schema": "sdr8266-iqest-source-association-002-runtime-role-gate-receipt-v1",
            "completed_utc": stamp(4), "created_utc": stamp(3.9),
        }
        role_path = directory / "candidate-role-preflight.json"
        role_path.write_bytes(_json_bytes(role))
        role_sha = _sha(role_path.read_bytes())

        c_restore = {
            "schema": "sdr8266-iqest-rawreg-restoration-v2", "result": "PASS",
            "radio_off_verified": True, "restore_firmware": "sdr8266-rawburst 0.1.5",
            "restore_cpu_mhz": 160, "restore_serial_baud": 460800,
            "restore_flash_bytes": 4 * 1024 * 1024,
            "write_flash_result": "PASS", "readback_result": "PASS",
            "restore_image_bytes": 284288,
            "restore_image_sha256": "85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF",
            "readback_sha256": "85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF",
            "rom_identity_match": "PASS", "port": ports["Board C"],
            "board": "Board C/right Wemos D1 mini", "candidate_image_sha256": IMAGE_SHA256,
            "candidate_flash_receipt_sha256": flash_sha,
            "candidate_build_receipt_sha256": BUILD_RECEIPT_SHA256,
            "candidate_role_preflight_file": role_path.name,
            "candidate_role_preflight_sha256": role_sha,
            "preflight_sha256": flash["identity_preflight_sha256"],
            "candidate_role_preflight_completed_utc": role["completed_utc"],
            "candidate_role_preflight_file": role_path.name,
            "candidate_role_preflight_sha256": role_sha,
            "prewrite_source_off_check": {
                "result": "PASS", "ports_by_board": ports,
                "devices_by_board": {
                    "Board A": {"chip": "ESP8266EX", "firmware": "sdr8266-rawburst",
                                "version": "0.1.3", "cpu_mhz": 80,
                                "flash_bytes": 4 * 1024 * 1024, "radio": "off"},
                    "Board B": _safe_tx_info("0.1.18"),
                },
                "board_b_gate_response": "TG 0 0 0 0",
            },
            "created_utc": stamp(5), "completed_utc": stamp(6),
        }
        c_restore_path = directory / "receiver-restoration.json"
        c_restore_path.write_bytes(_json_bytes(c_restore))

        final_state = {
            "schema": e4_board_c_v2_identity.RECEIPT_SCHEMA, "result": "PASS",
            "ports_by_board": ports, "serial_accessed": True,
            "devices_by_board": {}, "completed_utc": stamp(7), "created_utc": stamp(6.9),
        }
        for board, status in _runtime_devices(ports, post_receiver_restore=True).items():
            final_state["devices_by_board"][board] = {
                "port_locator": ports[board], "status_result": "PASS",
                "radio_off_verified": True,
                "host_baud": 460800 if board == "Board C" else 115200,
                "firmware_status": status["firmware_status"],
            }
        final_state_path = directory / "final-all-off.json"
        final_state_path.write_bytes(_json_bytes(final_state))

        session_path = directory / "session.json"
        session_path.write_bytes(_json_bytes(session))
        return {
            "directory": directory, "session": session, "session_path": session_path,
            "expected_rows": expected_rows, "flash_path": flash_path,
            "source_flash_path": source_flash_path,
            "tx_restore_path": tx_restore_path, "role_path": role_path,
            "c_restore_path": c_restore_path, "final_state_path": final_state_path,
        }

    def _finalize(self, fixture: dict[str, Any]):
        return finalize_session(
            fixture["session_path"], ROOT / PLAN_PATH,
            fixture["tx_restore_path"], fixture["c_restore_path"],
            fixture["role_path"], fixture["final_state_path"],
        )

    def test_complete_frozen_72_row_session_scores_after_all_closeout_gates(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            fixture = self._fixture(Path(temp))
            result = self._finalize(fixture)
        self.assertEqual(result["schema"], RESULT_SCHEMA)
        self.assertEqual(result["score_schema"], "sdr8266-iqest-source-association-score-v1")
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(result["scientific_result"], "PASS")
        self.assertEqual(result["acquisition_integrity"], "PASS")
        self.assertEqual(result["source_state_integrity"], "PASS")
        self.assertEqual(result["restoration_integrity"], "PASS")
        self.assertEqual(result["final_radio_off"], "PASS")
        self.assertEqual(len(result["capture_rows"]), 72)
        self.assertEqual(result["positive_delta_blocks"], 12)
        self.assertEqual(result["median_effect_control_ratio"], 25.0)

    def test_session_must_bind_current_source_freeze_and_fixed_plan(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            fixture = self._fixture(Path(temp))
            fixture["session"]["source_freeze_sha256"] = "0" * 64
            fixture["session_path"].write_bytes(_json_bytes(fixture["session"]))
            with self.assertRaisesRegex(ValueError, "source_freeze_sha256"):
                self._finalize(fixture)

    def test_runtime_preflight_without_tx_gate_query_evidence_does_not_qualify(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            fixture = self._fixture(Path(temp))
            fixture["session"]["rows"] = fixture["session"]["rows"][:1]
            fixture["session"]["completed_captures"] = 1
            fixture["session"]["failure"] = {"row": 2, "stage": "capture", "reason": "synthetic stop"}
            fixture["session"]["result"] = "ABORTED_FIRST_FAILURE"
            preflight = json.loads(Path(temp, fixture["session"]["runtime_preflight_file"])
                                   .read_text(encoding="utf-8"))
            preflight["devices_by_board"]["Board B"].pop("gate_query_evidence")
            preflight_path = Path(temp, fixture["session"]["runtime_preflight_file"])
            preflight_path.write_bytes(_json_bytes(preflight))
            fixture["session"]["runtime_preflight_sha256"] = _sha(preflight_path.read_bytes())
            fixture["session_path"].write_bytes(_json_bytes(fixture["session"]))
            result = self._finalize(fixture)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertEqual(result["scientific_result"], "NOT-RUN")
        self.assertTrue(any("TX GATE?" in error.get("error", "")
                            for error in result["input_errors"]))

    def test_runtime_preflight_rejects_gate_evidence_replayed_from_another_session(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            fixture = self._fixture(Path(temp))
            fixture["session"]["rows"] = fixture["session"]["rows"][:1]
            fixture["session"]["completed_captures"] = 1
            fixture["session"]["failure"] = {"row": 2, "stage": "capture", "reason": "synthetic stop"}
            fixture["session"]["result"] = "ABORTED_FIRST_FAILURE"
            preflight = json.loads(Path(temp, fixture["session"]["runtime_preflight_file"])
                                   .read_text(encoding="utf-8"))
            evidence = preflight["devices_by_board"]["Board B"]["gate_query_evidence"]
            evidence["receipt_context"] = "older-session:runtime"
            preflight_path = Path(temp, fixture["session"]["runtime_preflight_file"])
            preflight_path.write_bytes(_json_bytes(preflight))
            fixture["session"]["runtime_preflight_sha256"] = _sha(preflight_path.read_bytes())
            fixture["session_path"].write_bytes(_json_bytes(fixture["session"]))
            result = self._finalize(fixture)
        self.assertEqual(result["scientific_result"], "NOT-RUN")
        self.assertTrue(any("does not bind" in error.get("error", "")
                            for error in result["input_errors"]))

    def test_tx_candidate_receipt_must_bind_all_gate_query_commands(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            fixture = self._fixture(Path(temp))
            fixture["session"]["rows"] = fixture["session"]["rows"][:1]
            fixture["session"]["completed_captures"] = 1
            fixture["session"]["failure"] = {"row": 2, "stage": "capture", "reason": "synthetic stop"}
            fixture["session"]["result"] = "ABORTED_FIRST_FAILURE"
            receipt = json.loads(fixture["source_flash_path"].read_text(encoding="utf-8"))
            receipt.pop("postflash_gate_query_evidence")
            fixture["source_flash_path"].write_bytes(_json_bytes(receipt))
            fixture["session"]["source_flash_receipt_sha256"] = _sha(
                fixture["source_flash_path"].read_bytes(),
            )
            fixture["session_path"].write_bytes(_json_bytes(fixture["session"]))
            result = self._finalize(fixture)
        self.assertEqual(result["scientific_result"], "NOT-RUN")
        self.assertTrue(any("TX GATE?" in error.get("error", "")
                            for error in result["input_errors"]))

    def test_source_restore_requires_explicit_gate_query_evidence(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            fixture = self._fixture(Path(temp))
            fixture["session"]["rows"] = fixture["session"]["rows"][:1]
            fixture["session"]["completed_captures"] = 1
            fixture["session"]["failure"] = {"row": 2, "stage": "capture", "reason": "synthetic stop"}
            fixture["session"]["result"] = "ABORTED_FIRST_FAILURE"
            fixture["session_path"].write_bytes(_json_bytes(fixture["session"]))
            restore = json.loads(fixture["tx_restore_path"].read_text(encoding="utf-8"))
            restore.pop("prewrite_gate_query_evidence")
            fixture["tx_restore_path"].write_bytes(_json_bytes(restore))
            result = self._finalize(fixture)
        self.assertEqual(result["scientific_result"], "NOT-RUN")
        self.assertEqual(result["restoration_integrity"], "FAIL")
        self.assertEqual(result["final_radio_off"], "PASS")
        self.assertIn("TX GATE?", result["restoration_errors"][0]["error"])

    def test_candidate_role_preflight_requires_explicit_gate_query_evidence(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            fixture = self._fixture(Path(temp))
            fixture["session"]["rows"] = fixture["session"]["rows"][:1]
            fixture["session"]["completed_captures"] = 1
            fixture["session"]["failure"] = {"row": 2, "stage": "capture", "reason": "synthetic stop"}
            fixture["session"]["result"] = "ABORTED_FIRST_FAILURE"
            fixture["session_path"].write_bytes(_json_bytes(fixture["session"]))
            role = json.loads(fixture["role_path"].read_text(encoding="utf-8"))
            role["devices_by_board"]["Board B"].pop("gate_query_evidence")
            fixture["role_path"].write_bytes(_json_bytes(role))
            role_sha = _sha(fixture["role_path"].read_bytes())
            restore = json.loads(fixture["c_restore_path"].read_text(encoding="utf-8"))
            restore["candidate_role_preflight_sha256"] = role_sha
            fixture["c_restore_path"].write_bytes(_json_bytes(restore))
            result = self._finalize(fixture)
        self.assertEqual(result["scientific_result"], "NOT-RUN")
        self.assertEqual(result["restoration_integrity"], "FAIL")
        self.assertEqual(result["final_radio_off"], "PASS")
        self.assertIn("TX GATE?", result["restoration_errors"][0]["error"])

    def test_first_failure_or_missing_row_is_preserved_but_never_scored(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            fixture = self._fixture(Path(temp))
            fixture["session"]["rows"] = fixture["session"]["rows"][:1]
            fixture["session"]["completed_captures"] = 1
            fixture["session"]["failure"] = {"row": 2, "stage": "capture", "reason": "synthetic stop"}
            fixture["session"]["result"] = "ABORTED_FIRST_FAILURE"
            fixture["session_path"].write_bytes(_json_bytes(fixture["session"]))
            result = self._finalize(fixture)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertEqual(result["scientific_result"], "NOT-RUN")
        self.assertEqual(len(result["capture_rows"]), 1)
        self.assertEqual(result.get("positive_delta_blocks"), None)
        self.assertTrue(any("missing" in item.get("error", "")
                            or "72" in item.get("error", "")
                            for item in result["input_errors"]))

    def test_accept_mismatch_fails_acquisition_and_blocks_scoring(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            fixture = self._fixture(Path(temp))
            fixture["session"]["rows"] = fixture["session"]["rows"][:1]
            fixture["session"]["completed_captures"] = 1
            fixture["session"]["failure"] = {"row": 2, "stage": "capture", "reason": "synthetic ACCEPT mismatch"}
            fixture["session"]["result"] = "ABORTED_FIRST_FAILURE"
            row = fixture["session"]["rows"][0]
            capture_path = Path(temp) / row["capture_receipt_file"]
            capture = json.loads(capture_path.read_text(encoding="utf-8"))
            capture["rx_accept_line"] = "RX_ACCEPT_RAWREG ccount=123"
            capture_path.write_bytes(_json_bytes(capture))
            row["capture_receipt_sha256"] = _sha(capture_path.read_bytes())
            replay_path = Path(temp) / row["independent_replay_file"]
            replay = json.loads(replay_path.read_text(encoding="utf-8"))
            replay["capture_receipt_sha256"] = row["capture_receipt_sha256"].lower()
            replay_path.write_bytes(_json_bytes(replay))
            row["independent_replay_sha256"] = _sha(replay_path.read_bytes())
            fixture["session_path"].write_bytes(_json_bytes(fixture["session"]))
            result = self._finalize(fixture)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertEqual(result["scientific_result"], "NOT-RUN")
        self.assertEqual(result["acquisition_integrity"], "FAIL")
        self.assertIn("CCOUNT", result["acquisition_errors"][0]["error"])

    def test_restoration_readback_mismatch_keeps_the_scientific_gate_not_run(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            fixture = self._fixture(Path(temp))
            fixture["session"]["rows"] = fixture["session"]["rows"][:1]
            fixture["session"]["completed_captures"] = 1
            fixture["session"]["failure"] = {"row": 2, "stage": "restoration", "reason": "synthetic readback mismatch"}
            fixture["session"]["result"] = "ABORTED_FIRST_FAILURE"
            fixture["session_path"].write_bytes(_json_bytes(fixture["session"]))
            restore = json.loads(fixture["tx_restore_path"].read_text(encoding="utf-8"))
            restore["readback_sha256"] = "0" * 64
            fixture["tx_restore_path"].write_bytes(_json_bytes(restore))
            result = self._finalize(fixture)
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertEqual(result["scientific_result"], "NOT-RUN")
        self.assertEqual(result["restoration_integrity"], "FAIL")
        self.assertEqual(result["final_radio_off"], "PASS")

    def test_final_all_board_radio_off_is_checked_independently(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            fixture = self._fixture(Path(temp))
            fixture["session"]["rows"] = fixture["session"]["rows"][:1]
            fixture["session"]["completed_captures"] = 1
            fixture["session"]["failure"] = {"row": 2, "stage": "capture", "reason": "synthetic stop"}
            fixture["session"]["result"] = "ABORTED_FIRST_FAILURE"
            fixture["session_path"].write_bytes(_json_bytes(fixture["session"]))
            state = json.loads(fixture["final_state_path"].read_text(encoding="utf-8"))
            state["devices_by_board"]["Board B"]["radio_off_verified"] = False
            fixture["final_state_path"].write_bytes(_json_bytes(state))
            result = self._finalize(fixture)
        self.assertEqual(result["scientific_result"], "NOT-RUN")
        self.assertEqual(result["final_radio_off"], "FAIL")
        self.assertEqual(result["restoration_integrity"], "FAIL")
        self.assertTrue(result["final_off_errors"])

    def test_board_c_restore_must_start_after_source_restore_and_role_preflight(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            fixture = self._fixture(Path(temp))
            fixture["session"]["rows"] = fixture["session"]["rows"][:1]
            fixture["session"]["completed_captures"] = 1
            fixture["session"]["failure"] = {"row": 2, "stage": "capture", "reason": "synthetic stop"}
            fixture["session"]["result"] = "ABORTED_FIRST_FAILURE"
            fixture["session_path"].write_bytes(_json_bytes(fixture["session"]))

            role = json.loads(fixture["role_path"].read_text(encoding="utf-8"))
            c_restore = json.loads(fixture["c_restore_path"].read_text(encoding="utf-8"))
            c_start = datetime.fromisoformat(c_restore["created_utc"].replace("Z", "+00:00"))
            role["completed_utc"] = (c_start + timedelta(milliseconds=500)).isoformat().replace("+00:00", "Z")
            fixture["role_path"].write_bytes(_json_bytes(role))
            role_sha = _sha(fixture["role_path"].read_bytes())
            c_restore["candidate_role_preflight_completed_utc"] = role["completed_utc"]
            c_restore["candidate_role_preflight_sha256"] = role_sha
            fixture["c_restore_path"].write_bytes(_json_bytes(c_restore))

            result = self._finalize(fixture)
        self.assertEqual(result["scientific_result"], "NOT-RUN")
        self.assertEqual(result["restoration_integrity"], "FAIL")
        self.assertEqual(result["final_radio_off"], "PASS")
        self.assertIn("starts", result["restoration_errors"][0]["error"])

    def test_freeze_pins_finalizer_wrapper_tests_and_reused_sources(self) -> None:
        freeze_receipt = freeze.make_freeze(ROOT)
        finalizer = freeze_receipt["offline_finalizer"]
        self.assertEqual(finalizer["schema"],
                         "sdr8266-iqest-source-association-002-finalizer-freeze-v1")
        self.assertTrue(finalizer["session_contract"][
            "requires_source_freeze_sha256_matching_current_plan_freeze"])
        self.assertTrue(finalizer["session_contract"][
            "requires_fresh_session_bound_tx_gate_query_evidence_in_runtime_and_role_receipts"])
        self.assertEqual(finalizer["finalizer"]["path"],
                         "python/sdr8266/iqest_source_association_002_finalizer.py")
        self.assertEqual(finalizer["wrapper"]["path"],
                         "tools/finalize_iqest_source_association_002.py")
        self.assertIn("python/sdr8266/iqest_raw_replay.py",
                      {item["path"] for item in finalizer["dependencies"]})
        dependencies = {item["path"] for item in finalizer["dependencies"]}
        self.assertIn("python/sdr8266/rawburst_capture.py", dependencies)
        self.assertIn("python/sdr8266/txcontrol.py", dependencies)
        self.assertIn("python/sdr8266/iqest_source_association_002_gate.py", dependencies)
        self.assertIn("tools/record_iqest_source_association_002_gate.py", dependencies)
        self.assertNotIn("tools/preflight_iqest_source_association.py", dependencies)
        self.assertIn("tests/test_iqest_source_association_002_gate.py", dependencies)
        readiness_queries = freeze_receipt["execution_readiness_update"][
            "explicit_tx_gate_query_evidence_required_for_new_runs"]
        self.assertTrue(any("actual Board B TX GATE? write" in item for item in readiness_queries))
        self.assertIn("tools/flash_iqest_source_association_tx.py", dependencies)
        self.assertEqual(freeze_receipt["plan"]["sha256"], PLAN_SHA256)
        readiness = freeze_receipt["execution_readiness_update"]
        self.assertEqual(readiness["status"], "NOT-READY")
        self.assertEqual(readiness["evidence_status"],
                         "PROVISIONAL-PARENT-REPORTED; RECEIPTS PENDING INTEGRATION")
        self.assertEqual(readiness["reported_result"]["rx_begin_gate"], "FAIL")
        self.assertFalse(readiness["scientific_schedule_metrics_and_gates_changed"])
        self.assertTrue(readiness["older_receipts_are_historical_and_do_not_qualify_new_runs"])

        physical_ops = freeze_receipt["receiver_flash_restore_sources"]
        self.assertEqual(
            physical_ops["schema"],
            "sdr8266-iqest-source-association-002-current-flash-restore-source-freeze-v1",
        )
        self.assertEqual(
            {item["path"] for item in physical_ops["sources"]},
            {"tools/flash_iqest_raw_candidate.py",
             "tools/preflight_iqest_source_association.py",
             "tools/restore_iqest_raw_candidate_v2.py"},
        )
        self.assertEqual(
            {item["path"] for item in physical_ops["dependencies"]},
            {"python/sdr8266/rawburst_capture.py",
             "python/sdr8266/serialbench.py",
             "python/sdr8266/txcontrol.py"},
        )
        self.assertEqual(
            {item["path"] for item in physical_ops["tests"]},
            {"tests/test_flash_iqest_raw_candidate.py",
             "tests/test_iqest_source_association_tools.py",
             "tests/test_restore_iqest_raw_candidate_v2.py",
             "tests/test_rawburst_capture.py",
             "tests/test_serialbench.py",
             "tests/test_txcontrol.py"},
        )
        self.assertEqual(physical_ops["source_commit"],
                         freeze.POSTBUILD_OPERATIONAL_SOURCE_COMMIT)
        self.assertEqual(physical_ops["status"], "NOT-READY")
        self.assertFalse(physical_ops["physical_execution_authorized_by_this_freeze"])
        self.assertIn("historical source-bound firmware-build record",
                      physical_ops["build_receipt_note"])
        self.assertIn("does not qualify a physical .002 run",
                      physical_ops["build_receipt_note"])


if __name__ == "__main__":
    unittest.main()

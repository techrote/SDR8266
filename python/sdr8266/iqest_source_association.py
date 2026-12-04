"""Prospective code-domain source-association score for bounded IQ_EST captures."""

from __future__ import annotations

import hashlib
import json
import math
import struct
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

_CF32 = struct.Struct("<ff")
_SAMPLE_COUNT = 64
_BLOCK_COUNT = 12
_MIN_POSITIVE_BLOCKS = 10
_CONTROL_RATIO = 3.0
_CONTROL_FLOOR_CODE2 = 1.0
_RECEIVER_ALIAS = "Board C/right Wemos D1 mini"
_CANDIDATE_SHA256 = "6939276B2466E31ACACAF06B1B1B15183E0774437AA468ABD7B4FAE7D8ACC624"
_BUILD_RECEIPT_SHA256 = "660231995F6348AA1AAFF7793091CE9E7F0FBEB9C3781F527B26FD87FBB3C770"
PLAN_SHA256 = "D26516991C0DE3B00BAC24B56E708F18439A8333D4F9607AD474DD38ACB8EADD"

ASK_FRAME_SYMBOLS = 40
ASK_SYMBOL_DURATION_US = 30_000
ASK_SYMBOL_UPDATE_MARGIN_US = 500
MIN_SOURCE_FRAME_REMAINING_US = 600_000
MAX_SOURCE_GATE_TO_CAPTURE_REQUEST_US = 100_000
MAX_CAPTURE_REQUEST_TO_RX_BEGIN_US = 200_000
MAX_COMMAND_ACCEPT_TO_FIRST_IQ_S = 0.010
MAX_RECEIVER_CAPTURE_SPAN_S = 0.100
MAX_CAPTURE_RETURN_FROM_START_ACK_S = 2.0


def mean_code_power_from_cf32(payload: bytes, expected_sha256: str,
                              expected_samples: int = _SAMPLE_COUNT) -> float:
    """Return mean i16-code squared magnitude from normalized little-endian CF32.

    The raw-register candidate writes each signed IQ_EST output code divided by
    32768 as float32. Every possible int16 value is exactly representable under
    that scale, so this reverses that application normalization without treating
    the values as calibrated RF amplitude.
    """
    if len(expected_sha256) != 64 or any(ch not in "0123456789abcdefABCDEF"
                                         for ch in expected_sha256):
        raise ValueError("expected SHA-256 must contain 64 hexadecimal characters")
    if (isinstance(expected_samples, bool) or not isinstance(expected_samples, int)
            or expected_samples <= 0):
        raise ValueError("expected sample count must be a positive integer")
    if len(payload) != expected_samples * _CF32.size:
        raise ValueError("CF32 byte count does not match the fixed sample count")
    actual_sha256 = hashlib.sha256(payload).hexdigest()
    if actual_sha256.lower() != expected_sha256.lower():
        raise ValueError("CF32 payload SHA-256 differs from its capture receipt")

    total = 0
    for i_norm, q_norm in _CF32.iter_unpack(payload):
        if not math.isfinite(i_norm) or not math.isfinite(q_norm):
            raise ValueError("CF32 contains a non-finite estimator code")
        i_code_float = i_norm * 32768.0
        q_code_float = q_norm * 32768.0
        i_code = round(i_code_float)
        q_code = round(q_code_float)
        if (i_code_float != i_code or q_code_float != q_code
                or not -32768 <= i_code <= 32767
                or not -32768 <= q_code <= 32767):
            raise ValueError("CF32 value does not exactly encode a signed int16 IQ code")
        total += i_code * i_code + q_code * q_code
    return total / expected_samples


def mean_code_power(iq_codes: Sequence[tuple[int, int]]) -> float:
    """Compute mean i16²+q16² for exactly 64 output estimator codes."""
    if len(iq_codes) != _SAMPLE_COUNT:
        raise ValueError("source-association score requires exactly 64 IQ outputs")
    total = 0
    for i_code, q_code in iq_codes:
        if (isinstance(i_code, bool) or isinstance(q_code, bool)
                or not isinstance(i_code, int) or not isinstance(q_code, int)
                or not -32768 <= i_code <= 32767
                or not -32768 <= q_code <= 32767):
            raise ValueError("IQ outputs must be signed int16 codes")
        total += i_code * i_code + q_code * q_code
    return total / _SAMPLE_COUNT


def capture_code_power(capture_receipt_path: Path,
                       independent_replay_path: Path,
                       expected_receiver_port: str) -> dict[str, Any]:
    """Verify a rawreg capture/replay pair and derive its exact IQ code power."""
    if not isinstance(expected_receiver_port, str) or not expected_receiver_port:
        raise ValueError("expected receiver port must be a non-empty mapped locator")
    capture_receipt_path = capture_receipt_path.resolve()
    independent_replay_path = independent_replay_path.resolve()
    capture_bytes = capture_receipt_path.read_bytes()
    capture = json.loads(capture_bytes)
    replay_bytes = independent_replay_path.read_bytes()
    replay = json.loads(replay_bytes)
    if not isinstance(capture, Mapping) or not isinstance(replay, Mapping):
        raise ValueError("capture and replay receipts must be JSON objects")
    capture_sha256 = hashlib.sha256(capture_bytes).hexdigest()
    if (capture.get("result") != "PASS"
            or capture.get("acquisition_integrity") != "PASS"
            or capture.get("device_alias") != _RECEIVER_ALIAS
            or str(capture.get("port", "")).casefold() != expected_receiver_port.casefold()
            or capture.get("terminal_acknowledgment_received") is not True
            or capture.get("radio_off_before_serial_transfer") is not True):
        raise ValueError("capture receipt does not bind Board C and pass acquisition/shutdown gates")
    if (capture.get("requested_samples") != _SAMPLE_COUNT
            or capture.get("received_samples") != _SAMPLE_COUNT
            or capture.get("sample_decimation") != 16
            or capture.get("window_k") != 11
            or capture.get("channel") != 1
            or capture.get("receiver_gain_profile_requested") != "sp8esa-rf0-vga0"
            or capture.get("requested_pll_offset_units") != 0):
        raise ValueError("capture settings differ from the frozen source-association profile")
    live_info = capture.get("firmware")
    if (not isinstance(live_info, Mapping)
            or live_info.get("type") != "info"
            or live_info.get("chip") != "ESP8266EX"
            or live_info.get("firmware") != "sdr8266-rx-iqest"
            or live_info.get("version") != "0.2.1-rawreg"
            or live_info.get("cpu_mhz") != 160
            or live_info.get("flash_bytes") != 4 * 1024 * 1024
            or live_info.get("radio") != "off"
            or live_info.get("raw_register_capture_supported") is not True
            or live_info.get("rawreg_accept_ccount_supported") is not True
            or live_info.get("raw_register_output_limit") != _SAMPLE_COUNT
            or live_info.get("raw_register_record_bytes") != 12):
        raise ValueError("live receiver INFO does not match the pinned Board C rawreg candidate")
    if (capture.get("receiver_prepared_before_capture") is not True
            or capture.get("receiver_preparation") != {
                "gain_profile": "sp8esa-rf0-vga0",
                "pll_offset_units": 0,
                "readback_verified": True,
                "rf_gain_code": 0,
                "vga_gain_code": 0,
            }):
        raise ValueError("capture lacks fixed-gain and centered-PLL preparation readback")
    replay_result = capture.get("raw_register_replay")
    if (not isinstance(replay_result, Mapping)
            or replay_result.get("result") != "PASS"
            or replay_result.get("iq_transform_exact") is not True
            or replay_result.get("e4_stride_transform_exact") is not True
            or replay_result.get("e4_summary_exact") is not True):
        raise ValueError("capture-time application replay does not pass")
    identity = capture.get("firmware_identity_expected")
    readback = capture.get("firmware_readback_provenance")
    if (not isinstance(identity, Mapping) or not isinstance(readback, Mapping)
            or identity.get("chip") != "ESP8266EX"
            or identity.get("cpu_mhz") != 160
            or identity.get("flash_bytes") != 4 * 1024 * 1024
            or identity.get("version") != "0.2.1-rawreg"
            or identity.get("image_sha256") != _CANDIDATE_SHA256
            or readback.get("result") != "PASS"
            or readback.get("readback_result") != "PASS"
            or readback.get("image_sha256") != _CANDIDATE_SHA256
            or readback.get("readback_sha256") != _CANDIDATE_SHA256):
        raise ValueError("capture does not bind the pinned ESP8266 rawreg160 readback")
    if (readback.get("board") != _RECEIVER_ALIAS
            or str(readback.get("port", "")).casefold() != expected_receiver_port.casefold()
            or readback.get("chip") != "ESP8266EX"
            or readback.get("firmware_version") != "0.2.1-rawreg"
            or readback.get("cpu_mhz") != 160
            or readback.get("flash_bytes") != 4 * 1024 * 1024
            or readback.get("readback_result") != "PASS"):
        raise ValueError("flash readback provenance does not bind Board C and its mapped port")
    flash_name = _safe_artifact_name(readback.get("flash_receipt_file"), "flash receipt")
    flash_path = capture_receipt_path.parent / flash_name
    flash_bytes = flash_path.read_bytes()
    flash = json.loads(flash_bytes)
    flash_sha256 = hashlib.sha256(flash_bytes).hexdigest().upper()
    if (flash_sha256 != str(readback.get("flash_receipt_sha256", "")).upper()
            or not isinstance(flash, Mapping)
            or flash.get("schema") != "sdr8266-iqest-rawreg-flash-v1"
            or flash.get("result") != "PASS"
            or flash.get("board") != _RECEIVER_ALIAS
            or str(flash.get("port", "")).casefold() != expected_receiver_port.casefold()
            or flash.get("chip") != "ESP8266EX"
            or flash.get("firmware_version") != "0.2.1-rawreg"
            or flash.get("cpu_mhz") != 160
            or flash.get("flash_bytes") != 4 * 1024 * 1024
            or flash.get("image_sha256") != _CANDIDATE_SHA256
            or flash.get("readback_sha256") != _CANDIDATE_SHA256
            or flash.get("readback_result") != "PASS"
            or flash.get("preflight_result") != "PASS"
            or flash.get("preflight_radio_off") is not True
            or flash.get("build_receipt_sha256") != _BUILD_RECEIPT_SHA256):
        raise ValueError("adjacent flash receipt does not pass the pinned Board C readback")
    preflight_name = _safe_artifact_name(
        flash.get("identity_preflight_file"), "identity preflight receipt"
    )
    preflight_path = capture_receipt_path.parent / preflight_name
    preflight_bytes = preflight_path.read_bytes()
    preflight_sha256 = hashlib.sha256(preflight_bytes).hexdigest().upper()
    if preflight_sha256 != str(flash.get("identity_preflight_sha256", "")).upper():
        raise ValueError("flash receipt identity-preflight hash does not match its file")
    preflight = json.loads(preflight_bytes)
    devices = preflight.get("devices_by_board") if isinstance(preflight, Mapping) else None
    board_c = devices.get("Board C") if isinstance(devices, Mapping) else None
    c_info = board_c.get("firmware_status") if isinstance(board_c, Mapping) else None
    if (not isinstance(preflight, Mapping)
            or preflight.get("schema") != "sdr8266-e4-board-c-v2-identity-preflight-v1"
            or preflight.get("result") != "PASS"
            or not isinstance(board_c, Mapping)
            or board_c.get("radio_off_verified") is not True
            or str(board_c.get("port_locator", "")).casefold() != expected_receiver_port.casefold()
            or not isinstance(c_info, Mapping)
            or c_info.get("chip") != "ESP8266EX"
            or c_info.get("firmware") != "sdr8266-rawburst"
            or c_info.get("version") != "0.1.5"
            or c_info.get("cpu_mhz") != 160
            or c_info.get("radio") != "off"):
        raise ValueError("flash receipt is not bound to a passing Board C radio-off identity preflight")
    if (replay.get("result") != "PASS"
            or replay.get("capture_receipt_file") != capture_receipt_path.name
            or replay.get("capture_receipt_sha256") != capture_sha256
            or replay.get("capture_time_offline_agreement") is not True):
        raise ValueError("independent replay does not bind and pass this capture receipt")

    wire_name = _safe_artifact_name(capture.get("raw_wire_file"), "wire")
    wire_path = capture_receipt_path.parent / wire_name
    wire_sha256 = hashlib.sha256(wire_path.read_bytes()).hexdigest()
    if (wire_sha256 != capture.get("raw_wire_sha256")
            or replay.get("wire_sha256") != wire_sha256):
        raise ValueError("saved wire hash differs between artifact, capture and replay")

    complex_name = _safe_artifact_name(capture.get("complex_file"), "CF32")
    complex_path = capture_receipt_path.parent / complex_name
    complex_bytes = complex_path.read_bytes()
    power = mean_code_power_from_cf32(
        complex_bytes, str(capture.get("complex_sha256")), _SAMPLE_COUNT
    )
    return {
        "result": "PASS",
        "capture_receipt_file": capture_receipt_path.name,
        "capture_receipt_sha256": capture_sha256,
        "independent_replay_file": independent_replay_path.name,
        "independent_replay_sha256": hashlib.sha256(replay_bytes).hexdigest(),
        "raw_wire_sha256": wire_sha256,
        "flash_receipt_sha256": flash_sha256,
        "identity_preflight_sha256": preflight_sha256,
        "complex_file": complex_name,
        "complex_sha256": hashlib.sha256(complex_bytes).hexdigest(),
        "sample_count": _SAMPLE_COUNT,
        "mean_i16_code_power": power,
        "units": "uncalibrated signed estimator-code squared",
    }


def validate_source_control_record(
    control: Mapping[str, Any],
    *,
    expected_source_port: str,
    expected_session_id: str,
    expected_plan_sha256: str,
    expected_preflight_sha256: str,
    expected_capture_id: str,
    expected_block_id: str,
    expected_block_kind: str,
    expected_slot: str,
) -> dict[str, Any]:
    """Recompute the Board B off/on source-state gate from recorded telemetry."""
    errors: list[str] = []
    if control.get("schema") != "sdr8266-iqest-source-control-v1":
        errors.append("source-control schema mismatch")
    for key, expected in (
        ("session_id", expected_session_id),
        ("plan_sha256", expected_plan_sha256),
        ("runtime_preflight_sha256", expected_preflight_sha256),
        ("capture_id", expected_capture_id),
        ("block_id", expected_block_id),
        ("block_kind", expected_block_kind),
        ("slot", expected_slot),
    ):
        if control.get(key) != expected:
            errors.append(f"source-control {key} mismatch")
    if (control.get("source_board") != "Board B/middle Wemos D1 mini"
            or str(control.get("source_port", "")).casefold()
            != expected_source_port.casefold()):
        errors.append("source-control role or mapped port mismatch")

    expected_tx_version = "0.1.19"
    for key in ("source_info_before", "source_final_info"):
        info = control.get(key)
        if (not isinstance(info, Mapping)
                or info.get("chip") != "ESP8266EX"
                or info.get("firmware") != "sdr8266-tx-fixed-2412"
                or info.get("version") != expected_tx_version
                or info.get("radio") != "off"
                or info.get("tx_window_ms") != 0
                or info.get("shutdown_checks_passed") is not True
                or info.get("tone_gate_off_readback") is not True
                or info.get("pbus_teardown_ok") is not True
                or info.get("manual_mode_off_readback") is not True
                or info.get("wifi_off_readback") is not True
                or info.get("tx_clock_disable_issued") is not True
                or info.get("tx_clock_readback") is not False):
            errors.append(f"{key} does not positively show Board B TX 0.1.19 safe-off")
    gate_before = _parse_gate(control.get("gate_before_capture"))
    gate_after = _parse_gate(control.get("gate_after_capture"))
    if gate_before is None or gate_before[0:2] != (0, 0):
        errors.append("source was not verified inactive before capture")
    if gate_after is None or gate_after[0:2] != (0, 0):
        errors.append("source was not verified inactive after capture")

    expected_active = expected_slot == "on"
    if control.get("source_enabled") is not expected_active:
        errors.append("source enabled state does not match the frozen capture slot")
    trace = control.get("source_command_trace")
    if not isinstance(trace, list) or any(not isinstance(row, str) for row in trace):
        errors.append("source command trace is invalid")
        trace = []

    if expected_active:
        expected_trace = ["TX GATE?", "TX ARM LOW_POWER_ISM_2412",
                          "TX START ASK_LEVEL_FRAME", "TX GATE?", "TX GATE?"]
        if trace != expected_trace:
            errors.append("active command trace differs from the single arm/start/gate/stop protocol")
        if trace.count("TX START ASK_LEVEL_FRAME") != 1:
            errors.append("active row must issue exactly one fixed ASK profile-0 start")
        if trace.count("TX ARM LOW_POWER_ISM_2412") != 1:
            errors.append("active row must issue exactly one explicit low-power arm")
        if control.get("arm_response") != (
            "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 "
            "apwr_code=32 arm_ms=5000 radio=armed"
        ):
            errors.append("active row lacks the exact source arm acknowledgment")
        start = control.get("start_response")
        if not _valid_profile0_start_ack(start):
            errors.append("active row lacks the exact profile-0 TX_STARTING acknowledgment")
        gate_active = _parse_gate(control.get("gate_after_start_pre_capture"))
        if (gate_active is None or gate_active[0:2] != (1, 1)
                or gate_active[2] not in range(ASK_FRAME_SYMBOLS)
                or gate_active[3] <= 0
                or gate_active[3] > ASK_SYMBOL_DURATION_US
                or gate_active[4] != _expected_ask_code("55d301a5f5", gate_active[2])):
            errors.append("active row lacks pre-capture active/gated ASK telemetry matching the reported frame symbol")
        else:
            gate_rtt_us = control.get("active_gate_query_rtt_us")
            if (isinstance(gate_rtt_us, bool) or not isinstance(gate_rtt_us, int)
                    or not 0 <= gate_rtt_us <= 100_000):
                errors.append("active source gate query RTT is missing or exceeds 100 ms")
            else:
                frame_remaining_us = (
                    gate_active[3]
                    + (ASK_FRAME_SYMBOLS - 1 - gate_active[2]) * ASK_SYMBOL_DURATION_US
                )
                conservative_remaining_us = max(
                    0, frame_remaining_us - ASK_SYMBOL_DURATION_US - gate_rtt_us
                    - ASK_SYMBOL_UPDATE_MARGIN_US,
                )
                if control.get("source_frame_remaining_lower_bound_us") != conservative_remaining_us:
                    errors.append("active source frame remaining-time lower bound does not match TG telemetry")
                if conservative_remaining_us < MIN_SOURCE_FRAME_REMAINING_US:
                    errors.append("active source did not have the frozen 600 ms conservative frame margin")
            endpoint_fields = (
                "start_ack_received_monotonic_ns",
                "active_gate_query_started_monotonic_ns",
                "active_gate_query_received_monotonic_ns",
                "receiver_capture_request_monotonic_ns",
                "receiver_capture_begin_received_monotonic_ns",
                "capture_return_monotonic_ns",
            )
            endpoints: list[int] = []
            for field in endpoint_fields:
                value = control.get(field)
                if (isinstance(value, bool) or not isinstance(value, int) or value < 0):
                    errors.append(f"active source timing endpoint {field} is missing or invalid")
                else:
                    endpoints.append(value)
            if len(endpoints) == len(endpoint_fields):
                (start_ack_ns, gate_start_ns, gate_received_ns, request_ns,
                 rx_begin_ns, capture_return_ns) = endpoints
                if not (start_ack_ns < gate_start_ns < gate_received_ns
                        < request_ns < rx_begin_ns < capture_return_ns):
                    errors.append("active source request, RX_BEGIN, and capture-return endpoints are not ordered")
                derived_rtt_us = int(round((gate_received_ns - gate_start_ns) / 1000))
                derived_request_delay_us = int(round((request_ns - gate_received_ns) / 1000))
                if control.get("active_gate_query_rtt_us") != derived_rtt_us:
                    errors.append("active source gate query RTT differs from retained monotonic endpoints")
                if (derived_rtt_us > 100_000
                        or control.get("gate_to_capture_request_us") != derived_request_delay_us
                        or derived_request_delay_us > MAX_SOURCE_GATE_TO_CAPTURE_REQUEST_US):
                    errors.append("active source gate-to-CAPTURE request delay exceeds 100 ms")
                derived_capture_begin_us = int(round((rx_begin_ns - request_ns) / 1000))
                if (control.get("receiver_capture_request_to_begin_us") != derived_capture_begin_us
                        or derived_capture_begin_us <= 0
                        or derived_capture_begin_us > MAX_CAPTURE_REQUEST_TO_RX_BEGIN_US):
                    errors.append("receiver RX_BEGIN was not received within 200 ms of CAPTURE write")
                elapsed_ns = capture_return_ns - start_ack_ns
                derived_elapsed_s = elapsed_ns / 1_000_000_000
                max_return_ns = int(MAX_CAPTURE_RETURN_FROM_START_ACK_S * 1_000_000_000)
                if (control.get("capture_return_elapsed_from_start_ack_s") != derived_elapsed_s
                        or elapsed_ns > max_return_ns
                        or control.get("capture_return_within_two_seconds_of_start_ack") is not True):
                    errors.append("receiver transfer did not complete within 2 s of the start acknowledgment")
        stop_line = control.get("frame_stop_response")
        try:
            from .txcontrol import _frame_completion_passed, _shutdown_fields_passed
            stop_ok = (isinstance(stop_line, str)
                       and _frame_completion_passed(stop_line, "fixed-ask-frame", 0)
                       and _shutdown_fields_passed(stop_line))
        except Exception:
            stop_ok = False
        if not stop_ok:
            errors.append("active row lacks exact natural frame completion and shutdown telemetry")
        elapsed = control.get("capture_return_elapsed_from_start_ack_s")
        if (isinstance(elapsed, bool) or not isinstance(elapsed, (int, float))
                or not math.isfinite(elapsed)
                or not 0 <= elapsed <= MAX_CAPTURE_RETURN_FROM_START_ACK_S
                or control.get("capture_return_within_two_seconds_of_start_ack") is not True):
            errors.append("receiver transfer did not complete within 2 s of the start acknowledgment")
        accept_delay = control.get("receiver_command_accept_to_first_iq_s_from_cycles")
        if (isinstance(accept_delay, bool) or not isinstance(accept_delay, (int, float))
                or not math.isfinite(accept_delay) or not 0 < accept_delay
                <= MAX_COMMAND_ACCEPT_TO_FIRST_IQ_S):
            errors.append("receiver command-accept-to-first-IQ CCOUNT delay exceeds 10 ms")
        if (control.get("estop_command_sent") is not False
                or "TX ESTOP" in trace):
            errors.append("successful active rows must finish by natural stop without ESTOP")
    else:
        if trace != ["TX GATE?", "TX GATE?"]:
            errors.append("off/sham command trace differs from the no-transmit protocol")
        if any(command.startswith("TX ARM") or command.startswith("TX START")
               for command in trace):
            errors.append("off/sham row contains a TX arm or start command")
        for field in ("arm_response", "start_response", "gate_after_start_pre_capture",
                      "frame_stop_response", "capture_return_elapsed_from_start_ack_s"):
            if control.get(field) is not None:
                errors.append(f"off/sham row unexpectedly contains {field}")
        if control.get("estop_command_sent") is not False:
            errors.append("off/sham row must not require ESTOP recovery")

    capture_span = control.get("receiver_capture_span_s_from_cycles")
    if (isinstance(capture_span, bool) or not isinstance(capture_span, (int, float))
            or not math.isfinite(capture_span) or not 0 < capture_span
            <= MAX_RECEIVER_CAPTURE_SPAN_S):
        errors.append("receiver IQ_EST CCOUNT span must be positive and no more than 100 ms")
    if control.get("receiver_capture_cycle_interval_count") != _SAMPLE_COUNT - 1:
        errors.append("receiver IQ_EST CCOUNT span must cover all 63 intervals")
    if control.get("receiver_capture_invalid_cycle_intervals") != 0:
        errors.append("receiver IQ_EST CCOUNT span contains invalid intervals")
    if control.get("receiver_capture_cycle_counter_cpu_mhz") != 160:
        errors.append("receiver IQ_EST CCOUNT CPU setting differs from the fixed 160 MHz profile")
    cycle_endpoints = control.get("receiver_capture_cycle_counter_u32")
    if (not isinstance(cycle_endpoints, list) or len(cycle_endpoints) != 2
            or any(isinstance(value, bool) or not isinstance(value, int)
                   or not 0 <= value <= 0xFFFFFFFF for value in cycle_endpoints)):
        errors.append("receiver IQ_EST CCOUNT endpoints are missing or invalid")

    return {
        "result": "PASS" if not errors else "FAIL",
        "errors": errors,
        "source_enabled_expected": expected_active,
        "source_enabled_observed": control.get("source_enabled"),
    }


def _parse_gate(line: Any) -> tuple[int, int, int, int, int] | None:
    if not isinstance(line, str):
        return None
    fields = line.split()
    if len(fields) != 6 or fields[0] != "TG":
        return None
    try:
        return tuple(int(value) for value in fields[1:])  # type: ignore[return-value]
    except ValueError:
        return None


def _expected_ask_code(frame_hex: str, symbol_index: int) -> int | None:
    frame = bytes.fromhex(frame_hex)
    if not 0 <= symbol_index < len(frame) * 8:
        return None
    bit = (frame[symbol_index // 8] >> (7 - symbol_index % 8)) & 1
    return 32 if bit else 63


def _valid_profile0_start_ack(line: Any) -> bool:
    if not isinstance(line, str) or not line.startswith("TX_STARTING "):
        return False
    fields: dict[str, str] = {}
    for token in line.split()[1:]:
        if "=" not in token:
            return False
        key, value = token.split("=", 1)
        if key in fields:
            return False
        fields[key] = value
    expected = {
        "mode": "fixed-ask-frame", "frame_profile_id": "0",
        "frame_hex": "55d301a5f5", "bits": "40", "symbol_ms": "30",
        "ask_mark": "32", "ask_space": "63", "space_gate": "on",
        "gate": "ASK", "max_symbol_lateness_us": "500",
        "sdk_timer_gate_deadline_ms": "1400", "channel": "1",
        "center_mhz": "2412", "tone_k": "0", "apwr_code": "32",
        "measured_rf_power": "false",
    }
    observed = dict(fields)
    analog = observed.pop("analog_scale_return_code", None)
    try:
        analog_valid = analog is not None and 0 <= int(analog) <= 255
    except ValueError:
        analog_valid = False
    return observed == expected and analog_valid


def score_off_on_off_blocks(
    blocks: Sequence[Mapping[str, Any]],
    *,
    sham_blocks: Sequence[Mapping[str, Any]],
    acquisition_integrity: str,
    source_state_integrity: str,
) -> dict[str, Any]:
    """Score active triplets against both bracket drift and sham-center controls."""
    if len(blocks) != _BLOCK_COUNT:
        raise ValueError(f"exactly {_BLOCK_COUNT} off/on/off blocks are required")
    if len(sham_blocks) != _BLOCK_COUNT:
        raise ValueError(f"exactly {_BLOCK_COUNT} off/sham/off blocks are required")

    def _read_triplets(rows: Sequence[Mapping[str, Any]], label: str
                       ) -> list[tuple[float, float, float]]:
        powers: list[tuple[float, float, float]] = []
        for index, block in enumerate(rows, start=1):
            if not isinstance(block, Mapping):
                raise ValueError(f"{label} block {index} must be an object")
            row: list[float] = []
            for key in ("off_before_code_power", "middle_code_power", "off_after_code_power"):
                value = block.get(key)
                if (isinstance(value, bool) or not isinstance(value, (int, float))
                        or not math.isfinite(value) or value < 0):
                    raise ValueError(f"{label} block {index} has an invalid {key}")
                row.append(float(value))
            powers.append((row[0], row[1], row[2]))
        return powers

    active_powers = _read_triplets(blocks, "active")
    sham_powers = _read_triplets(sham_blocks, "sham")
    deltas = [middle - (off_before + off_after) / 2.0
              for off_before, middle, off_after in active_powers]
    off_drift = [abs(off_after - off_before)
                 for off_before, _middle, off_after in active_powers]
    sham_deltas = [middle - (off_before + off_after) / 2.0
                   for off_before, middle, off_after in sham_powers]
    positive_blocks = sum(delta > 0 for delta in deltas)
    positive_shams = sum(delta > 0 for delta in sham_deltas)
    median_delta = _median(deltas)
    median_off_drift = _median(off_drift)
    median_abs_sham = _median([abs(value) for value in sham_deltas])
    control_reference = max(median_off_drift, median_abs_sham, _CONTROL_FLOOR_CODE2)
    effect_control_ratio = median_delta / control_reference
    allowed_gate_states = {"PASS", "FAIL", "INCONCLUSIVE", "NOT-RUN"}
    if acquisition_integrity not in allowed_gate_states:
        raise ValueError("acquisition_integrity must be PASS, FAIL, INCONCLUSIVE or NOT-RUN")
    if source_state_integrity not in allowed_gate_states:
        raise ValueError("source_state_integrity must be PASS, FAIL, INCONCLUSIVE or NOT-RUN")
    acquisition_pass = acquisition_integrity == "PASS"
    source_pass = source_state_integrity == "PASS"
    scientific_pass = (
        positive_blocks >= _MIN_POSITIVE_BLOCKS
        and median_delta >= _CONTROL_RATIO * control_reference
    )
    if not acquisition_pass or not source_pass:
        result = "INCONCLUSIVE"
        scientific_result = "NOT-RUN"
    else:
        result = "PASS" if scientific_pass else "FAIL"
        scientific_result = result

    return {
        "schema": "sdr8266-iqest-source-association-score-v1",
        "claim_class": "CONTROLLED-SOURCE-ASSOCIATION-IN-ESTIMATOR-CODE",
        "result": result,
        "acquisition_integrity": acquisition_integrity,
        "source_state_integrity": source_state_integrity,
        "scientific_result": scientific_result,
        "metric": "mean(i16^2 + q16^2) over exactly 64 outputs; uncalibrated code^2",
        "active_block_count": len(blocks),
        "sham_block_count": len(sham_blocks),
        "positive_delta_blocks": positive_blocks,
        "positive_sham_delta_blocks": positive_shams,
        "median_active_minus_bracketed_off_code2": median_delta,
        "median_active_off_off_absolute_delta_code2": median_off_drift,
        "median_absolute_sham_center_delta_code2": median_abs_sham,
        "effect_control_floor_code2": _CONTROL_FLOOR_CODE2,
        "median_effect_control_ratio": effect_control_ratio,
        "thresholds": {
            "minimum_positive_active_blocks": _MIN_POSITIVE_BLOCKS,
            "required_active_blocks": _BLOCK_COUNT,
            "required_sham_blocks": _BLOCK_COUNT,
            "minimum_effect_to_max_control_ratio": _CONTROL_RATIO,
        },
        "active_block_deltas_code2": deltas,
        "active_block_off_off_deltas_code2": off_drift,
        "sham_center_deltas_code2": sham_deltas,
        "scope": (
            "A PASS would show a source-associated change in IQ_EST application-code power "
            "relative to bracket drift and source-off center-slot shams for this receiver/station. "
            "It would not establish radiative coupling, payload recovery, ROM producer semantics, "
            "ADC interpretation, calibrated RF power, or sample rate."
        ),
    }


def _median(values: Sequence[float]) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def _safe_artifact_name(value: Any, kind: str) -> str:
    if (not isinstance(value, str) or not value or Path(value).name != value
            or "/" in value or "\\" in value):
        raise ValueError(f"capture receipt {kind} artifact name is invalid")
    return value

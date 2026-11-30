"""Fail-closed controller and relative receiver test for the fixed TX specimen."""

from __future__ import annotations

import json
import hashlib
import math
import time
from pathlib import Path
from typing import Any

import numpy as np
import serial

from .artifacts import append_suffix
from .formats import read_cf32
from .ask import (ASK_FRAME_PROFILE_NAMES, ASK_FRAME_PROFILES, FIXED_FRAME,
                  FRAME_DURATION_S, SYMBOL_RATE_BPS, decode_ask_envelope,
                  decode_ask_frame, get_ask_frame_profile)
from .rxwire import (MAX_RX_PLL_OFFSET_UNITS, RX_GAIN_PROFILES, RX_GAIN_PROFILE_FIXED,
                     RX_PLL_OFFSET_UNIT_HZ, RxCaptureAttemptError, capture_rx)
from .serialbench import DEFAULT_BAUD, _connect, validate_candidate
from .pilot import (PILOT_CORRELATION_THRESHOLD, PILOT_PATTERN_BITS, PILOT_PATTERNS,
                    PILOT_SYMBOL_DURATION_S, analyze_fixed_complex_envelope_pilot,
                    analyze_fixed_envelope_pilot)

_ARM_COMMAND = b"TX ARM LOW_POWER_ISM_2412\n"
_START_COMMAND = b"TX START\n"
_ASK_START_COMMAND = b"TX START ASK_FRAME\n"
_ASK_LEVEL_START_COMMAND = b"TX START ASK_LEVEL_FRAME\n"
_PILOT_START_COMMANDS = {
    "10101010": b"TX START ENVELOPE_PILOT\n",
    "11001100": b"TX START ENVELOPE_PILOT_11001100\n",
}
_ESTOP_COMMAND = b"TX ESTOP\n"
_ARM_ACK = "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed"
_START_PREFIX = (
    "TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=100 channel=1 "
    "center_mhz=2412 tone_k=0 ask=63 apwr_code=32"
)
_STOP_PREFIX = "TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 "
_ASK_START_PREFIX = (
    "TX_STARTING mode=fixed-ook-frame frame_hex=55d301a5f5 bits=40 symbol_ms=30 "
    "ask_mark=63 ask_space=128 space_gate=off gate=OOK max_symbol_lateness_us=500 "
    "sdk_timer_gate_deadline_ms=1400 channel=1 center_mhz=2412 tone_k=0 apwr_code=32 "
    "analog_scale_return_code="
)
_ASK_LEVEL_START_PREFIX = (
    "TX_STARTING mode=fixed-ask-frame frame_hex=55d301a5f5 bits=40 symbol_ms=30 "
    "ask_mark=32 ask_space=63 space_gate=on gate=ASK max_symbol_lateness_us=500 "
    "sdk_timer_gate_deadline_ms=1400 channel=1 center_mhz=2412 tone_k=0 apwr_code=32 "
    "analog_scale_return_code="
)
_FRAME_STOP_PREFIX = "TX_STOPPED reason=frame-complete radio=off shutdown_checks_passed=1 "
_ASK_RX_START_DELAY_S = 0.250
_PILOT_STOP_PREFIX = (
    "TX_STOPPED reason=envelope-pilot-complete radio=off shutdown_checks_passed=1 "
)


def _safe_shutdown(info: dict[str, Any]) -> bool:
    return (info.get("radio") == "off"
            and info.get("shutdown_checks_passed") is True
            and info.get("tone_gate_off_readback") is True
            and info.get("pbus_teardown_ok") is True
            and info.get("manual_mode_off_readback") is True
            and info.get("wifi_off_readback") is True
            and info.get("tx_clock_disable_issued") is True
            and info.get("tx_clock_readback") is False)


def _shutdown_fields_passed(line: str) -> bool:
    required = (
        "radio=off", "shutdown_checks_passed=1", "gate_off_readback=1",
        "pbus_teardown_ok=1", "manual_mode_off_readback=1", "wifi_off_readback=1",
        "tx_clock_disable_issued=1", "tx_clock_readback=false",
    )
    return line.startswith("TX_STOPPED ") and all(token in line for token in required)


def _shutdown_response_passed(line: str) -> bool:
    return line.startswith(_STOP_PREFIX) and _shutdown_fields_passed(line)


def _frame_completion_passed(line: str, expected_mode: str = "fixed-ook-frame",
                             expected_profile_id: int | None = None) -> bool:
    if not (line.startswith(_FRAME_STOP_PREFIX) and _shutdown_fields_passed(line)):
        return False
    fields = dict(token.split("=", 1) for token in line.split() if "=" in token)
    try:
        profile_matches = (expected_profile_id is None
                           or fields.get("frame_profile_id") == str(expected_profile_id))
        return (fields.get("tx_mode") == expected_mode
                and profile_matches
                and fields.get("previous_active") == "1"
                and fields.get("previous_gate_active") == "1"
                and fields.get("frame_bits_started") == "40"
                and fields.get("frame_symbol_updates") == "39"
                and int(fields.get("frame_max_symbol_lateness_us", "-1")) <= 500)
    except ValueError:
        return False


def _pilot_completion_passed(line: str, expected_pattern_bits: str = PILOT_PATTERN_BITS) -> bool:
    if not (line.startswith(_PILOT_STOP_PREFIX) and _shutdown_fields_passed(line)):
        return False
    fields = dict(token.split("=", 1) for token in line.split() if "=" in token)
    try:
        return (fields.get("tx_mode") == "fixed-envelope-pilot"
                and fields.get("pilot_pattern_bits") == expected_pattern_bits
                and fields.get("previous_active") == "1"
                and fields.get("previous_gate_active") == "1"
                and fields.get("frame_bits_started") == "8"
                and fields.get("frame_symbol_updates") == "7"
                and int(fields.get("frame_max_symbol_lateness_us", "-1")) <= 5000)
    except ValueError:
        return False


def _pilot_start_prefix(pattern_bits: str) -> str:
    return (
        f"TX_STARTING mode=fixed-envelope-pilot pattern_bits={pattern_bits} symbols=8 "
        "symbol_ms=200 total_ms=1600 ask_mark=32 ask_space=63 space_gate=on gate=ASK "
        "max_symbol_lateness_us=5000 sdk_timer_gate_deadline_ms=1800 "
        "channel=1 center_mhz=2412 tone_k=0 apwr_code=32 analog_scale_return_code="
    )


_REPO_ROOT = Path(__file__).resolve().parents[2]


def _evidence_path(path: Path) -> str:
    """Return a portable path for artifacts stored inside the repository."""
    try:
        return path.resolve().relative_to(_REPO_ROOT).as_posix()
    except ValueError:
        return path.name


class CustomTxCaptureError(RuntimeError):
    """Failed source/receiver attempt with verified stop state and partial evidence."""

    def __init__(self, message: str, baseline: list[dict[str, Any]],
                 source_control: dict[str, Any] | None,
                 capture_error: Exception | None = None):
        super().__init__(message)
        self.baseline = baseline
        self.source_control = source_control
        self.capture_error = capture_error


def _read_tx_info(ser: serial.Serial, timeout_s: float = 2.0) -> dict[str, Any]:
    ser.reset_input_buffer()
    for _attempt in range(3):
        ser.write(b"INFO\n")
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            line = ser.readline()
            try:
                info = json.loads(line.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if info.get("type") not in {"hello", "info"}:
                continue
            firmware_version = (info.get("firmware"), info.get("version"))
            if firmware_version not in {
                ("sdr8266-tx-toneburst", "0.1.1"),
                ("sdr8266-tx-fixed-2412", "0.1.2"),
                ("sdr8266-tx-fixed-2412", "0.1.3"),
                ("sdr8266-tx-fixed-2412", "0.1.4"),
                ("sdr8266-tx-fixed-2412", "0.1.5"),
                ("sdr8266-tx-fixed-2412", "0.1.6"),
                ("sdr8266-tx-fixed-2412", "0.1.7"),
                ("sdr8266-tx-fixed-2412", "0.1.8"),
                ("sdr8266-tx-fixed-2412", "0.1.9"),
                ("sdr8266-tx-fixed-2412", "0.1.10"),
                ("sdr8266-tx-fixed-2412", "0.1.11"),
                ("sdr8266-tx-fixed-2412", "0.1.12"),
                ("sdr8266-tx-fixed-2412", "0.1.13"),
                ("sdr8266-tx-fixed-2412", "0.1.14"),
                ("sdr8266-tx-fixed-2412", "0.1.15"),
                ("sdr8266-tx-fixed-2412", "0.1.16"),
                ("sdr8266-tx-fixed-2412", "0.1.17"),
                ("sdr8266-tx-fixed-2412", "0.1.18"),
                ("sdr8266-tx-fixed-2412", "0.1.19"),
                ("sdr8266-tx-fixed-2412", "0.1.20"),
            }:
                raise RuntimeError("connected firmware is not a reviewed bounded 2412 MHz TX specimen")
            if info.get("chip") != "ESP8266EX":
                raise RuntimeError("TX specimen did not identify as ESP8266EX")
            if info.get("radio") not in {"off", "armed", "tx", "fault"}:
                raise RuntimeError("TX specimen reported an unexpected radio state")
            return info
    raise TimeoutError("no TX specimen INFO response; no arm/start command was sent")


def _require_current_tx_profile(info: dict[str, Any]) -> None:
    """Only permit active TX with the reviewed APWR32/ASK63 fixed profile."""
    if ((info.get("firmware"), info.get("version")) not in {
            ("sdr8266-tx-fixed-2412", "0.1.11"),
            ("sdr8266-tx-fixed-2412", "0.1.12"),
            ("sdr8266-tx-fixed-2412", "0.1.13"),
            ("sdr8266-tx-fixed-2412", "0.1.14"),
            ("sdr8266-tx-fixed-2412", "0.1.15"),
            ("sdr8266-tx-fixed-2412", "0.1.16"),
            ("sdr8266-tx-fixed-2412", "0.1.17"),
            ("sdr8266-tx-fixed-2412", "0.1.18"),
            ("sdr8266-tx-fixed-2412", "0.1.19"),
            ("sdr8266-tx-fixed-2412", "0.1.20"),
        }
            or info.get("chip") != "ESP8266EX"
            or info.get("ask") != 63
            or info.get("apwr_code") != 32):
        raise RuntimeError("active TX requires reviewed ESP8266 fixed TX 0.1.11+ with APWR32/ASK63")


def _read_line(ser: serial.Serial, timeout_s: float, prefix: str) -> str:
    deadline = time.monotonic() + timeout_s
    last = ""
    while time.monotonic() < deadline:
        last = ser.readline().decode("ascii", errors="replace").strip()
        if last.startswith(prefix) or last.startswith("ERR "):
            return last
    return last


def _reported_pll_offset_units(line: str) -> int | None:
    fields = dict(token.split("=", 1) for token in line.split() if "=" in token)
    raw = fields.get("pll_offset_units")
    return int(raw) if raw is not None else None


def _public_info(info: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in info.items()
            if key not in {"chip_id", "flash_chip_id", "mac"}}


def _capture_metrics(prefix: Path) -> dict[str, float]:
    iq, _metadata = read_cf32(append_suffix(prefix, ".cf32"))
    power = np.abs(iq) ** 2
    mean_iq = np.mean(iq)
    return {
        "rms_relative": float(np.sqrt(np.mean(power))),
        "mean_magnitude_relative": float(abs(mean_iq)),
        "p95_magnitude_relative": float(np.percentile(np.abs(iq), 95)),
    }


def _decode_ask_metrics(iq: np.ndarray, iq_metadata: dict[str, Any],
                        prefix: Path, capture_receipt: dict[str, Any],
                        expected_frame: bytes = FIXED_FRAME,
                        ) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Decode IQ magnitude and, when present, the independently stored E4 series."""
    decodes = {
        "complex_iq_magnitude": decode_ask_frame(
            iq, float(iq_metadata["sample_rate_hz"]), expected_frame=expected_frame,
        )
    }
    e4_receipt = capture_receipt.get("e4_series")
    if isinstance(e4_receipt, dict):
        e4_path = append_suffix(prefix, ".e4u32")
        e4_meta_path = append_suffix(prefix, ".e4u32.json")
        e4_raw = e4_path.read_bytes()
        e4_meta_raw = e4_meta_path.read_bytes()
        if hashlib.sha256(e4_raw).hexdigest() != e4_receipt.get("raw_sha256"):
            raise ValueError("E4 ASK input hash does not match the capture receipt")
        if hashlib.sha256(e4_meta_raw).hexdigest() != e4_receipt.get("metadata_sha256"):
            raise ValueError("E4 ASK metadata hash does not match the capture receipt")
        e4_metadata = json.loads(e4_meta_raw)
        e4_values = np.frombuffer(e4_raw, dtype="<u4")
        if e4_values.size != int(e4_receipt.get("sample_count", -1)):
            raise ValueError("E4 ASK sample count does not match the capture receipt")
        if e4_metadata.get("raw_sha256") != e4_receipt.get("raw_sha256"):
            raise ValueError("E4 ASK sidecar raw hash does not match the capture receipt")
        decodes["e4_raw_register"] = decode_ask_envelope(
            e4_values, float(e4_receipt["sample_rate_hz_derived"]),
            expected_frame=expected_frame,
        )

    candidates = [
        (name, result) for name, result in decodes.items()
    ]
    selected_name, selected = max(
        candidates,
        key=lambda pair: (
            pair[1].get("result") == "PASS",
            pair[1].get("frame_detected", False),
            pair[0] == "e4_raw_register",
        ),
    )
    selected = {**selected, "metric_source": selected_name}
    return selected, decodes


def _analyze_pilot_metrics(
    prefix: Path,
    capture_receipt: dict[str, Any],
    selected_pattern_bits: str = PILOT_PATTERN_BITS,
) -> tuple[dict[str, Any], dict[str, dict[str, dict[str, Any]]]]:
    """Score both reviewed patterns independently in complex magnitude and E4."""
    if selected_pattern_bits not in PILOT_PATTERNS:
        raise ValueError(f"unsupported pilot pattern {selected_pattern_bits!r}")
    iq, iq_metadata = read_cf32(append_suffix(prefix, ".cf32"))
    envelopes = {
        "complex_iq_magnitude": (np.abs(iq), float(iq_metadata["sample_rate_hz"])),
    }
    e4_receipt = capture_receipt.get("e4_series")
    if isinstance(e4_receipt, dict):
        e4_path = append_suffix(prefix, ".e4u32")
        e4_meta_path = append_suffix(prefix, ".e4u32.json")
        e4_raw = e4_path.read_bytes()
        e4_meta_raw = e4_meta_path.read_bytes()
        if hashlib.sha256(e4_raw).hexdigest() != e4_receipt.get("raw_sha256"):
            raise ValueError("E4 pilot input hash does not match the capture receipt")
        if hashlib.sha256(e4_meta_raw).hexdigest() != e4_receipt.get("metadata_sha256"):
            raise ValueError("E4 pilot metadata hash does not match the capture receipt")
        e4_metadata = json.loads(e4_meta_raw)
        e4_values = np.frombuffer(e4_raw, dtype="<u4")
        if e4_values.size != int(e4_receipt.get("sample_count", -1)):
            raise ValueError("E4 pilot sample count does not match the capture receipt")
        if e4_metadata.get("raw_sha256") != e4_receipt.get("raw_sha256"):
            raise ValueError("E4 pilot sidecar raw hash does not match the capture receipt")
        envelopes["e4_raw_register"] = (
            e4_values, float(e4_receipt["sample_rate_hz_derived"]),
        )
    analyses_by_pattern = {
        pattern_bits: {
            metric_name: analyze_fixed_envelope_pilot(envelope, sample_rate, pattern_bits)
            for metric_name, (envelope, sample_rate) in envelopes.items()
        }
        for pattern_bits in PILOT_PATTERNS
    }
    for pattern_bits in PILOT_PATTERNS:
        analyses_by_pattern[pattern_bits]["complex_iq_vector_exploratory"] = (
            analyze_fixed_complex_envelope_pilot(
                iq, float(iq_metadata["sample_rate_hz"]), pattern_bits,
            )
        )
    selected_name, selected = max(
        (
            (name, result)
            for name, result in analyses_by_pattern[selected_pattern_bits].items()
            if name != "complex_iq_vector_exploratory"
        ),
        key=lambda pair: pair[1]["absolute_correlation"],
    )
    return {**selected, "metric_source": selected_name}, analyses_by_pattern


def _pilot_metric_detection_summary(
    pair_results: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Require one qualified metric to pass across every matched pair."""
    metric_names = sorted({
        name
        for pair in pair_results
        for name in pair.get("metric_results", {})
        if name != "complex_iq_vector_exploratory"
    })
    summary: dict[str, dict[str, Any]] = {}
    for name in metric_names:
        outcomes = [
            bool(pair.get("metric_results", {}).get(name, {}).get("pattern_detected"))
            for pair in pair_results
        ]
        summary[name] = {
            "pair_pass_count": sum(outcomes),
            "pair_count": len(outcomes),
            "all_pairs_pass": bool(outcomes) and all(outcomes),
            "result": "PASS" if outcomes and all(outcomes) else "INCONCLUSIVE",
        }
    return summary


def operate_tx_fixture(port: str, device_alias: str, action: str) -> dict[str, Any]:
    """Read state or issue an emergency stop; the helper exposes no start path."""
    if action not in {"status", "estop"}:
        raise ValueError("action must be status or estop")
    validate_candidate(port)
    with _connect(port, DEFAULT_BAUD, timeout=0.25) as ser:
        info = _read_tx_info(ser)
        stop_response = None
        final_info = info
        if action == "estop":
            ser.reset_input_buffer()
            ser.write(_ESTOP_COMMAND)
            stop_response = _read_line(ser, 2.0, "TX_STOPPED ")
            final_info = _read_tx_info(ser)
            if not _shutdown_response_passed(stop_response) or not _safe_shutdown(final_info):
                raise RuntimeError("TX emergency stop shutdown checks did not pass")
        elif not _safe_shutdown(info):
            raise RuntimeError("TX specimen is not in its verified firmware-off state")
    return {
        "result": "PASS",
        "claim_class": "PHYSICAL",
        "device_alias": device_alias,
        "action": action,
        "firmware": _public_info(final_info),
        "response": stop_response,
        "radio_off_verified": _safe_shutdown(final_info),
        "shutdown_checks_passed": _safe_shutdown(final_info),
        "tx_clock_readback_available": False,
        "scope": "Status/ESTOP only. This host operation cannot start the custom transmitter.",
    }


def test_active_estop(port: str, device_alias: str, pll_offset_units: int = 0) -> dict[str, Any]:
    """Run one fixed burst, queue ESTOP, and verify offset restore when requested."""
    if (not isinstance(pll_offset_units, int) or isinstance(pll_offset_units, bool)
            or abs(pll_offset_units) > MAX_RX_PLL_OFFSET_UNITS):
        raise ValueError(
            f"PLL offset units must be an integer in -{MAX_RX_PLL_OFFSET_UNITS}..{MAX_RX_PLL_OFFSET_UNITS}"
        )
    validate_candidate(port)
    control: dict[str, Any] = {
        "requested_pll_offset_units": pll_offset_units,
        "arm_command_sent": False,
        "arm_response": None,
        "start_and_estop_sent_together": False,
        "start_response": None,
        "stop_response": None,
        "shutdown_checks_passed": False,
        "active_state_seen_at_stop": False,
        "tone_gate_seen_on_at_stop": False,
        "pll_offset_center_restore_verified": None,
        "tx_clock_readback_available": False,
        "final_info": None,
    }
    failure: str | None = None
    with _connect(port, DEFAULT_BAUD, timeout=0.2) as ser:
        try:
            initial_info = _read_tx_info(ser)
            control["firmware"] = _public_info(initial_info)
            _require_current_tx_profile(initial_info)
            if not _safe_shutdown(initial_info):
                raise RuntimeError("TX specimen must be in verified firmware-off state before active-stop test")
            if pll_offset_units:
                supported = initial_info.get("tx_pll_offset_supported") is True
                maximum = int(initial_info.get("tx_pll_offset_max_units", 0))
                if not supported or abs(pll_offset_units) > maximum:
                    raise RuntimeError("TX firmware does not support the requested bounded PLL offset")
            control["arm_command_sent"] = True
            arm_command = (
                _ARM_COMMAND if pll_offset_units == 0 else
                f"TX ARM LOW_POWER_ISM_2412 OFFSET {pll_offset_units}\n".encode("ascii")
            )
            control["arm_command"] = arm_command.decode("ascii").strip()
            ser.write(arm_command)
            control["arm_response"] = _read_line(ser, 3.0, "TX_ARMED ")
            expected_arm_ack = (
                _ARM_ACK if pll_offset_units == 0 else
                f"{_ARM_ACK} pll_offset_units={pll_offset_units}"
            )
            if control["arm_response"] != expected_arm_ack:
                raise RuntimeError(f"TX arm was not verified: {control['arm_response']!r}")

            control["start_and_estop_sent_together"] = True
            ser.write(_START_COMMAND + _ESTOP_COMMAND)
            control["start_response"] = _read_line(ser, 2.0, "TX_STARTING ")
            if not (control["start_response"].startswith(_START_PREFIX)
                    and control["start_response"].endswith(" measured_rf_power=false")):
                raise RuntimeError(f"TX start was not verified: {control['start_response']!r}")
            control["stop_response"] = _read_line(ser, 2.0, "TX_STOPPED ")
            control["shutdown_checks_passed"] = _shutdown_response_passed(control["stop_response"])
            control["active_state_seen_at_stop"] = "previous_active=1" in control["stop_response"]
            control["tone_gate_seen_on_at_stop"] = "previous_gate_active=1" in control["stop_response"]
            if not control["shutdown_checks_passed"]:
                # Give the firmware a second stop request if the first response
                # was lost or did not certify every off-state check.
                ser.write(_ESTOP_COMMAND)
                retry = _read_line(ser, 1.0, "TX_STOPPED ")
                control["stop_retry_response"] = retry
                control["shutdown_checks_passed"] = _shutdown_response_passed(retry)
            final_info = _read_tx_info(ser)
            control["final_info"] = _public_info(final_info)
            if pll_offset_units:
                stop_fields = dict(
                    token.split("=", 1) for token in control["stop_response"].split() if "=" in token
                )
                control["pll_offset_center_restore_verified"] = (
                    stop_fields.get("previous_pll_offset_units") == str(pll_offset_units)
                    and stop_fields.get("pll_offset_center_restore_issued") == "1"
                    and final_info.get("tx_pll_offset_units") == 0
                    and final_info.get("tx_pll_offset_center_restore_issued") is True
                )
        except Exception as exc:
            failure = f"{type(exc).__name__}: {exc}"
            try:
                # ESTOP is safe whether the start was accepted or the arm is
                # still pending. This recovery path never sends another START.
                ser.write(_ESTOP_COMMAND)
                retry = _read_line(ser, 1.0, "TX_STOPPED ")
                control["stop_retry_response"] = retry
                control["shutdown_checks_passed"] = _shutdown_response_passed(retry)
                final_info = _read_tx_info(ser)
                control["final_info"] = _public_info(final_info)
            except Exception as stop_error:
                control["recovery_failure"] = f"{type(stop_error).__name__}: {stop_error}"

    safe_final = bool(control.get("final_info") and _safe_shutdown(control["final_info"]))
    control["shutdown_checks_passed"] = bool(control["shutdown_checks_passed"] and safe_final)
    active_stop = (control["shutdown_checks_passed"] and control["active_state_seen_at_stop"]
                   and control["tone_gate_seen_on_at_stop"])
    if failure:
        result = "FAIL" if not safe_final else "INCONCLUSIVE"
    elif not control["shutdown_checks_passed"]:
        result = "FAIL"
    elif pll_offset_units and control["pll_offset_center_restore_verified"] is not True:
        result = "FAIL"
    elif active_stop:
        result = "PASS"
    else:
        result = "INCONCLUSIVE"
    return {
        "mission": "SDR8266-TX-001",
        "claim_class": "PHYSICAL",
        "device_alias": device_alias,
        "action": "one-fixed-tone-active-estop",
        "result": result,
        "source_control": control,
        "failure": failure,
        "active_gate_stop_demonstrated": active_stop,
        "final_radio_off_checks_passed": safe_final,
        "scope": (
            "At most one explicit fixed 2412 MHz toneburst; START and ESTOP are sent back-to-back. "
            "A PASS means firmware reported it was in TX with the tone gate on when stop was handled, "
            "then gate/PBUS/manual-mode/Wi-Fi shutdown checks passed. A nonzero PLL offset additionally "
            "requires firmware stop and final INFO receipts to confirm center restore. The ROM TX-clock state has no "
            "readback; no RF power, spectrum or compliance measurement is made."
        ),
    }


def capture_custom_toneburst_comparison(
    source_port: str,
    receiver_port: str,
    source_alias: str,
    receiver_alias: str,
    output_prefix: str | Path,
    repeats: int = 3,
    sample_count: int = 4096,
    receiver_channel: int = 1,
    receiver_window_k: int = 10,
    receiver_pll_offset_units: int = 0,
    source_pll_offset_units: int = 0,
    receiver_low_if_hz: int | None = None,
    receiver_low_if_decimation: int = 256,
) -> dict[str, Any]:
    """Capture paired radio-off baselines and fixed short bursts on two boards."""
    if source_alias.casefold() == receiver_alias.casefold():
        raise ValueError("TX source and receiver must use distinct board aliases")
    if source_port.casefold() == receiver_port.casefold():
        raise ValueError("TX source and receiver must use distinct serial ports")
    if not 1 <= repeats <= 3:
        raise ValueError("repeat count must be in 1..3")
    if not isinstance(sample_count, int) or not 64 <= sample_count <= 4096:
        raise ValueError("receiver sample count must be in 64..4096")
    if not isinstance(receiver_channel, int) or not 1 <= receiver_channel <= 13:
        raise ValueError("receiver channel must be in 1..13")
    if (not isinstance(receiver_window_k, int) or isinstance(receiver_window_k, bool)
            or not 8 <= receiver_window_k <= 12):
        raise ValueError("receiver window k must be in 8..12")
    low_if = receiver_low_if_hz is not None
    if low_if and (not isinstance(receiver_low_if_hz, int)
                   or isinstance(receiver_low_if_hz, bool)
                   or not 20_000 <= receiver_low_if_hz <= 400_000):
        raise ValueError("receiver low-IF frequency must be an integer in 20000..400000 Hz")
    if (not isinstance(receiver_low_if_decimation, int)
            or isinstance(receiver_low_if_decimation, bool)
            or not 4 <= receiver_low_if_decimation <= 512):
        raise ValueError("receiver low-IF CIC decimation must be an integer in 4..512")
    if low_if and receiver_pll_offset_units != 0:
        raise ValueError("low-IF supplies its own receiver LO offset; do not combine PLL offsets")
    for name, value in (("receiver", receiver_pll_offset_units), ("source", source_pll_offset_units)):
        if (not isinstance(value, int) or isinstance(value, bool)
                or abs(value) > MAX_RX_PLL_OFFSET_UNITS):
            raise ValueError(
                f"{name} PLL offset units must be an integer in -{MAX_RX_PLL_OFFSET_UNITS}..{MAX_RX_PLL_OFFSET_UNITS}"
            )
    if receiver_pll_offset_units and source_pll_offset_units:
        raise ValueError("test RX and TX PLL offsets separately to preserve attribution")
    prefix = Path(output_prefix)
    comparison_path = append_suffix(prefix, ".comparison.json")
    capture_prefixes = [
        prefix.with_name(f"{prefix.name}-{role}-{index:02d}")
        for index in range(1, repeats + 1)
        for role in ("baseline", "active")
    ]
    if comparison_path.exists():
        raise FileExistsError(f"refusing to overwrite existing evidence: {comparison_path}")
    for capture_prefix in capture_prefixes:
        for suffix in (".capture.json", ".cf32", ".cf32.json", ".e4u32",
                       ".e4u32.json", ".s26wire", ".partial.s26wire"):
            candidate = append_suffix(capture_prefix, suffix)
            if candidate.exists():
                raise FileExistsError(f"refusing to overwrite existing evidence: {candidate}")
    validate_candidate(source_port)
    validate_candidate(receiver_port)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    baseline_receipts: list[dict[str, Any]] = []
    active_receipts: list[dict[str, Any]] = []
    baseline_metrics: list[dict[str, float]] = []
    active_metrics: list[dict[str, float]] = []

    with _connect(source_port, DEFAULT_BAUD, timeout=0.25) as source_ser:
        initial_info = _read_tx_info(source_ser)
        _require_current_tx_profile(initial_info)
        if not _safe_shutdown(initial_info):
            raise RuntimeError("TX specimen must report radio=off before the comparison")
        if source_pll_offset_units:
            supported = initial_info.get("tx_pll_offset_supported") is True
            maximum = int(initial_info.get("tx_pll_offset_max_units", 0))
            if not supported or abs(source_pll_offset_units) > maximum:
                raise RuntimeError("TX firmware does not support the requested bounded PLL offset")

        active_source_controls: list[dict[str, Any]] = []
        def capture_baseline(index: int) -> None:
            if active_source_controls and not active_source_controls[-1].get("stop_verified"):
                raise CustomTxCaptureError(
                    f"TX comparison baseline {index} blocked because the previous source stop was not verified",
                    baseline_receipts, active_source_controls[-1],
                )
            baseline_prefix = prefix.with_name(f"{prefix.name}-baseline-{index:02d}")
            try:
                receipt = capture_rx(
                    receiver_port, receiver_alias, channel=receiver_channel, sample_count=sample_count,
                    window_k=5 if low_if else receiver_window_k,
                    owned_source_label=(
                        f"{source_alias} TX specimen verified radio-off; receiver channel "
                        f"{receiver_channel} baseline at RX PLL offset {receiver_pll_offset_units}; "
                        + (f"direct low-IF {receiver_low_if_hz} Hz / D={receiver_low_if_decimation}; "
                           if low_if else "") +
                        f"fixed TX source channel 1 at TX PLL offset {source_pll_offset_units}"
                    ),
                    output_prefix=baseline_prefix, timeout_s=25.0 if low_if else 8.0,
                    prepare_receiver=True,
                    decimation=1,
                    pll_offset_units=receiver_pll_offset_units,
                    low_if_hz=receiver_low_if_hz,
                    low_if_decimation=receiver_low_if_decimation,
                )
            except Exception as exc:
                raise CustomTxCaptureError(
                    f"TX comparison baseline {index} failed: {exc}",
                    baseline_receipts, None, exc,
                ) from exc
            receipt["transmitter_state_verified_off"] = True
            receipt["receipt_file"] = _evidence_path(append_suffix(baseline_prefix, ".capture.json"))
            append_suffix(baseline_prefix, ".capture.json").write_text(
                json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            baseline_receipts.append(receipt)
            baseline_metrics.append(_capture_metrics(baseline_prefix))

        # Interleave each radio-off baseline with its paired active capture.
        for index in range(1, repeats + 1):
            capture_baseline(index)
            source_control: dict[str, Any] = {
                "device_alias": source_alias,
                "firmware": None,
                "arm_command_sent": False,
                "arm_response": None,
                "start_command_sent": False,
                "start_response": None,
                "stop_command_sent": False,
                "stop_response": None,
                "stop_verified": False,
                "final_info": None,
                "configuration": {
                    "band_scope": "2.4 GHz ISM only",
                    "channel": 1,
                    "receiver_channel": receiver_channel,
                    "receiver_window_k": 5 if low_if else receiver_window_k,
                    "receiver_pll_offset_units": receiver_pll_offset_units,
                    "receiver_sampling_method": (
                        "direct-iq-est-low-if-cic" if low_if else "rom-iq-est-window-mean"
                    ),
                    "receiver_low_if_hz": receiver_low_if_hz,
                    "receiver_low_if_cic_decimation": (
                        receiver_low_if_decimation if low_if else None
                    ),
                    "source_pll_offset_units": source_pll_offset_units,
                    "pll_offset_unit_hz": RX_PLL_OFFSET_UNIT_HZ,
                    "receiver_pll_offset_hz_requested": receiver_pll_offset_units * RX_PLL_OFFSET_UNIT_HZ,
                    "source_pll_offset_hz_requested": source_pll_offset_units * RX_PLL_OFFSET_UNIT_HZ,
                    "center_frequency_hz": 2_412_000_000,
                    "tone_code": 0,
                    "pattern": "four 10 ms gated bursts separated by 10 ms gaps",
                    "sdk_timer_gate_deadline_ms": 100,
                    "ask_code": 63,
                    "apwr_input_code": 32,
                    "absolute_rf_power_measured": False,
                    "receiver_sample_count": sample_count,
                },
            }
            active_prefix = prefix.with_name(f"{prefix.name}-active-{index:02d}")
            capture_error: Exception | None = None
            active_receipt: dict[str, Any] | None = None

            def start_source() -> None:
                source_control["firmware"] = _public_info(_read_tx_info(source_ser))
                if not _safe_shutdown(source_control["firmware"]):
                    raise RuntimeError("TX source did not remain radio-off before arm")
                source_ser.reset_input_buffer()
                arm_command = (
                    _ARM_COMMAND if source_pll_offset_units == 0 else
                    f"TX ARM LOW_POWER_ISM_2412 OFFSET {source_pll_offset_units}\n".encode("ascii")
                )
                source_control["arm_command"] = arm_command.decode("ascii").strip()
                source_control["arm_command_sent"] = True
                source_ser.write(arm_command)
                source_control["arm_response"] = _read_line(source_ser, 3.0, "TX_ARMED ")
                arm_offset = _reported_pll_offset_units(source_control["arm_response"])
                if (not source_control["arm_response"].startswith(_ARM_ACK)
                        or (arm_offset is not None and arm_offset != source_pll_offset_units)
                        or (source_pll_offset_units != 0 and arm_offset != source_pll_offset_units)):
                    raise RuntimeError(f"TX arm was not verified: {source_control['arm_response']!r}")
                source_control["start_command_sent"] = True
                source_ser.write(_START_COMMAND)
                source_control["start_response"] = _read_line(source_ser, 2.0, "TX_STARTING ")
                source_start_offset = _reported_pll_offset_units(source_control["start_response"])
                if not (source_control["start_response"].startswith(_START_PREFIX)
                        and "analog_scale_return_code=" in source_control["start_response"]
                        and source_control["start_response"].endswith(" measured_rf_power=false")
                        and (source_start_offset is None
                             or source_start_offset == source_pll_offset_units)
                        and (source_pll_offset_units == 0
                             or source_start_offset == source_pll_offset_units)):
                    raise RuntimeError(f"TX start was not verified: {source_control['start_response']!r}")
                source_control["start_verified"] = True

            try:
                active_receipt = capture_rx(
                    receiver_port, receiver_alias, channel=receiver_channel, sample_count=sample_count,
                    window_k=5 if low_if else receiver_window_k,
                    owned_source_label=(
                        f"{source_alias} fixed 2412 MHz gated custom toneburst; receiver channel "
                        f"{receiver_channel}, k={5 if low_if else receiver_window_k}, "
                        f"RX PLL offset {receiver_pll_offset_units}, "
                        + (f"direct low-IF {receiver_low_if_hz} Hz / D={receiver_low_if_decimation}; "
                           if low_if else "") +
                        f"TX PLL offset {source_pll_offset_units}; four 10 ms pulses; "
                        "ASK code 63, APWR input code 32; neither is calibrated power"
                    ),
                    output_prefix=active_prefix, timeout_s=25.0 if low_if else 8.0,
                    prepare_receiver=True,
                    before_capture=start_source,
                    decimation=1,
                    pll_offset_units=receiver_pll_offset_units,
                    low_if_hz=receiver_low_if_hz,
                    low_if_decimation=receiver_low_if_decimation,
                )
            except Exception as exc:
                capture_error = exc
            finally:
                if source_control["arm_command_sent"]:
                    try:
                        source_ser.reset_input_buffer()
                        source_control["stop_command_sent"] = True
                        source_ser.write(_ESTOP_COMMAND)
                        source_control["stop_response"] = _read_line(
                            source_ser, 2.0, "TX_STOPPED ")
                        source_control["pll_offset_center_restore_issued"] = (
                            "pll_offset_center_restore_issued=1" in source_control["stop_response"]
                        )
                        final_info = _read_tx_info(source_ser)
                        source_control["final_info"] = _public_info(final_info)
                        source_control["stop_verified"] = (
                            _shutdown_response_passed(source_control["stop_response"])
                            and _safe_shutdown(final_info)
                            and (source_pll_offset_units == 0
                                 or source_control["pll_offset_center_restore_issued"])
                        )
                    except Exception as stop_error:
                        source_control["stop_failure"] = {
                            "type": type(stop_error).__name__,
                            "message": str(stop_error),
                        }

            active_source_controls.append(source_control)
            if capture_error is not None:
                raise CustomTxCaptureError(
                    f"TX burst capture {index} failed: {capture_error}",
                    baseline_receipts, source_control, capture_error,
                ) from capture_error
            assert active_receipt is not None
            active_receipt["transmission_control"] = source_control
            active_receipt["receipt_file"] = _evidence_path(append_suffix(active_prefix, ".capture.json"))
            if not source_control["stop_verified"]:
                active_receipt["result"] = "INCONCLUSIVE"
                active_receipt["scope"] += " Firmware shutdown checks were not all verified."
            append_suffix(active_prefix, ".capture.json").write_text(
                json.dumps(active_receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            active_receipts.append(active_receipt)
            active_metrics.append(_capture_metrics(active_prefix))

        baseline_rms = [item["rms_relative"] for item in baseline_metrics]
        active_rms = [item["rms_relative"] for item in active_metrics]
        highest_baseline = max(baseline_rms)
        lowest_active = min(active_rms)
        ratio = lowest_active / max(highest_baseline, 1e-20)
        contrast_db = 20.0 * math.log10(max(ratio, 1e-20))
        repeatable_contrast = ratio >= 2.0
        pairwise_ratios = [
            active / max(baseline, 1e-20)
            for baseline, active in zip(baseline_rms, active_rms)
        ]
        source_stopped = all(item.get("stop_verified") for item in active_source_controls)
        capture_integrity = all(
            item.get("result") == "PASS" and
            item.get("frame_stats", {}).get("crc_errors") == 0 and
            item.get("frame_stats", {}).get("sequence_gaps") == 0
            for item in baseline_receipts + active_receipts
        )
        pair_label = "pair" if repeats == 1 else "pairs"
        comparison_design = f"{repeats} interleaved radio-off baseline/active {pair_label}"
        output_name = "direct low-IF complex I/Q" if low_if else "IQ_EST"
        contrast_scope = (
            f"single-run {output_name} RMS contrast only."
            if repeats == 1 else f"repeatable {output_name} RMS contrast only."
        )
        comparison = {
            "mission": "SDR8266-TX-001",
            "claim_class": "PHYSICAL",
            "result": "PASS" if capture_integrity and source_stopped and repeatable_contrast else "INCONCLUSIVE",
            "receiver_capture_integrity": "PASS" if capture_integrity else "FAIL",
            "relative_output_rms_contrast": "PASS" if repeatable_contrast else "INCONCLUSIVE",
            "relative_estimator_rms_contrast": (
                "NOT_APPLICABLE" if low_if else
                "PASS" if repeatable_contrast else "INCONCLUSIVE"
            ),
            "relative_low_if_iq_rms_contrast": (
                ("PASS" if repeatable_contrast else "INCONCLUSIVE")
                if low_if else "NOT_RUN"
            ),
            "receiver_sampling_method": (
                "direct-iq-est-low-if-cic" if low_if else "rom-iq-est-window-mean"
            ),
            "receiver_low_if_hz": receiver_low_if_hz,
            "receiver_low_if_cic_decimation": (
                receiver_low_if_decimation if low_if else None
            ),
            "device_alias": receiver_alias,
            "source_device_alias": source_alias,
            "receiver_channel": receiver_channel,
            "source_channel": 1,
            "receiver_sample_count": sample_count,
            "receiver_window_k": 5 if low_if else receiver_window_k,
            "baseline_captures": [item["receipt_file"] if "receipt_file" in item else None
                                  for item in baseline_receipts],
            "active_captures": [item["receipt_file"] if "receipt_file" in item else None
                                for item in active_receipts],
            "baseline_rms_relative": baseline_rms,
            "active_rms_relative": active_rms,
            "baseline_rms_max": highest_baseline,
            "active_rms_min": lowest_active,
            "minimum_active_to_max_baseline_ratio": ratio,
            "relative_contrast_db": contrast_db,
            "pairwise_active_to_baseline_rms_ratios": pairwise_ratios,
            "minimum_pairwise_active_to_baseline_rms_ratio": min(pairwise_ratios),
            "criterion": (
                f"all active-capture {output_name} RMS values are at least 2x the largest "
                "radio-off baseline RMS"
            ),
            "comparison_design": comparison_design,
            "comparison_order": "radio-off baseline immediately followed by active capture for each pair",
            "receiver_agc_or_gain_change_excluded": False,
            "tone_signature_independently_classified": False,
            "source_stops_verified": source_stopped,
            "source_controls": active_source_controls,
            "scope": (
                f"Fixed gated native test-tone command exercised on owner-controlled ESP8266; {contrast_scope} "
                "Each baseline/active pair was interleaved; receiver "
                "AGC/gain or unrelated channel changes were not independently excluded. ASK/APWR "
                "are undocumented codes, not dBm. Firmware-reported shutdown checks passed; "
                "ROM TX-clock state has no readback. No calibrated EIRP, spectrum, bandwidth or compliance claim."
            ),
        }
        comparison_path.write_text(json.dumps(comparison, indent=2, sort_keys=True) + "\n",
                                   encoding="utf-8")
        comparison["receipt_file"] = _evidence_path(comparison_path)
        return comparison


def capture_custom_ask_frame(
    source_port: str,
    receiver_port: str,
    source_alias: str,
    receiver_alias: str,
    output_prefix: str | Path,
    repeats: int = 3,
    sample_count: int = 4096,
    receiver_window_k: int = 10,
    receiver_gain_profile: str = RX_GAIN_PROFILE_FIXED,
    frame_profile_id: int = 0,
    receiver_decimation: int = 16,
    receiver_pll_offset_units: int = 0,
    source_pll_offset_units: int = 0,
    capture_moments: bool = False,
    receiver_low_if_hz: int | None = None,
    receiver_low_if_decimation: int = 256,
) -> dict[str, Any]:
    """Send one fixed 1.2 s 2412 MHz frame with separately bounded RX/TX offsets."""
    if source_alias.casefold() == receiver_alias.casefold():
        raise ValueError("TX source and receiver must use distinct board aliases")
    if source_port.casefold() == receiver_port.casefold():
        raise ValueError("TX source and receiver must use distinct serial ports")
    if not 1 <= repeats <= 3:
        raise ValueError("repeat count must be in 1..3")
    if not isinstance(capture_moments, bool):
        raise ValueError("capture_moments must be a boolean")
    if not isinstance(sample_count, int) or isinstance(sample_count, bool) or not 64 <= sample_count <= 4096:
        raise ValueError("receiver sample count must be in 64..4096")
    low_if = receiver_low_if_hz is not None
    if not isinstance(receiver_window_k, int) or isinstance(receiver_window_k, bool):
        raise ValueError("receiver window k must be an integer")
    if not low_if and not 8 <= receiver_window_k <= 12:
        raise ValueError("receiver window k must be in 8..12")
    if low_if and (not isinstance(receiver_low_if_hz, int)
                   or isinstance(receiver_low_if_hz, bool)
                   or not 20000 <= receiver_low_if_hz <= 400000):
        raise ValueError("receiver low-IF must be 20 kHz..400 kHz")
    if low_if and (not isinstance(receiver_low_if_decimation, int)
                   or isinstance(receiver_low_if_decimation, bool)
                   or not 4 <= receiver_low_if_decimation <= 512):
        raise ValueError("receiver low-IF CIC decimation must be 4..512")
    if (not isinstance(receiver_decimation, int) or isinstance(receiver_decimation, bool)
            or receiver_decimation not in (4, 16)):
        raise ValueError("receiver decimation must be 4 or 16")
    if receiver_gain_profile not in RX_GAIN_PROFILES:
        raise ValueError(f"receiver gain profile must be one of {RX_GAIN_PROFILES}")
    if (not isinstance(receiver_pll_offset_units, int)
            or isinstance(receiver_pll_offset_units, bool)
            or abs(receiver_pll_offset_units) > MAX_RX_PLL_OFFSET_UNITS):
        raise ValueError(
            f"receiver PLL offset units must be an integer in -{MAX_RX_PLL_OFFSET_UNITS}..{MAX_RX_PLL_OFFSET_UNITS}"
        )
    if (not isinstance(source_pll_offset_units, int)
            or isinstance(source_pll_offset_units, bool)
            or abs(source_pll_offset_units) > MAX_RX_PLL_OFFSET_UNITS):
        raise ValueError(
            f"source PLL offset units must be an integer in -{MAX_RX_PLL_OFFSET_UNITS}..{MAX_RX_PLL_OFFSET_UNITS}"
        )
    if receiver_pll_offset_units and source_pll_offset_units:
        raise ValueError("receiver and source PLL offsets must be tested separately")
    if low_if and receiver_pll_offset_units != 0:
        raise ValueError("low-IF supplies the receiver LO offset; do not combine center-offset tests")
    expected_frame = get_ask_frame_profile(frame_profile_id)
    frame_profile_name = ASK_FRAME_PROFILE_NAMES[frame_profile_id]

    prefix = Path(output_prefix)
    comparison_path = append_suffix(prefix, ".ask-link.json")
    capture_prefixes = [
        prefix.with_name(f"{prefix.name}-{role}-{index:02d}")
        for index in range(1, repeats + 1)
        for role in ("baseline", "active")
    ]
    if comparison_path.exists():
        raise FileExistsError(f"refusing to overwrite existing evidence: {comparison_path}")
    for capture_prefix in capture_prefixes:
        for suffix in (".capture.json", ".cf32", ".cf32.json", ".e4u32",
                       ".e4u32.json", ".rxmom4u32", ".rxmom4u32.json",
                       ".s26wire", ".partial.s26wire"):
            candidate = append_suffix(capture_prefix, suffix)
            if candidate.exists():
                raise FileExistsError(f"refusing to overwrite existing evidence: {candidate}")

    validate_candidate(source_port)
    validate_candidate(receiver_port)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    baseline_receipts: list[dict[str, Any]] = []
    active_receipts: list[dict[str, Any]] = []
    baseline_metrics: list[dict[str, float]] = []
    active_metrics: list[dict[str, float]] = []
    source_controls: list[dict[str, Any]] = []

    with _connect(source_port, DEFAULT_BAUD, timeout=0.25) as source_ser:
        initial_info = _read_tx_info(source_ser)
        tx_identity = (initial_info.get("firmware"), initial_info.get("version"))
        capabilities = set(str(initial_info.get("capabilities", "")).split(","))
        if tx_identity in {
            ("sdr8266-tx-fixed-2412", "0.1.11"),
            ("sdr8266-tx-fixed-2412", "0.1.12"),
        }:
            frame_modulation = "OOK"
            frame_tx_mode = "fixed-ook-frame"
            start_command = _ASK_START_COMMAND
            start_prefix = _ASK_START_PREFIX
        elif tx_identity == ("sdr8266-tx-fixed-2412", "0.1.14"):
            if "fixed-ook-frame" not in capabilities:
                raise RuntimeError("TX fixed-waveform firmware 0.1.14 does not advertise fixed-ook-frame")
            frame_modulation = "OOK"
            frame_tx_mode = "fixed-ook-frame"
            start_command = _ASK_START_COMMAND
            start_prefix = _ASK_START_PREFIX
        elif tx_identity == ("sdr8266-tx-fixed-2412", "0.1.15"):
            if frame_profile_id != 0:
                raise RuntimeError("ASK frame profiles 1 and 2 require TX firmware 0.1.16+")
            if "fixed-ask-frame" not in capabilities:
                raise RuntimeError("TX fixed-waveform firmware 0.1.15 does not advertise fixed-ask-frame")
            frame_modulation = "ASK"
            frame_tx_mode = "fixed-ask-frame"
            start_command = _ASK_LEVEL_START_COMMAND
            start_prefix = _ASK_LEVEL_START_PREFIX
            completion_profile_id = None
        elif tx_identity in {
            ("sdr8266-tx-fixed-2412", "0.1.16"),
            ("sdr8266-tx-fixed-2412", "0.1.17"),
            ("sdr8266-tx-fixed-2412", "0.1.18"),
            ("sdr8266-tx-fixed-2412", "0.1.19"),
            ("sdr8266-tx-fixed-2412", "0.1.20"),
        }:
            required_capabilities = {"fixed-ask-frame", "fixed-ask-frame-profiles-0-1-2"}
            if not required_capabilities.issubset(capabilities):
                raise RuntimeError("TX fixed-waveform firmware 0.1.16+ does not advertise all fixed ASK profiles")
            frame_modulation = "ASK"
            frame_tx_mode = "fixed-ask-frame"
            start_command = (
                _ASK_LEVEL_START_COMMAND if frame_profile_id == 0 else
                f"TX START ASK_LEVEL_FRAME PROFILE {frame_profile_id}\n".encode("ascii")
            )
            start_prefix = (
                f"TX_STARTING mode=fixed-ask-frame frame_profile_id={frame_profile_id} "
                f"frame_hex={expected_frame.hex()} bits=40 symbol_ms=30 "
                "ask_mark=32 ask_space=63 space_gate=on gate=ASK max_symbol_lateness_us=500 "
                "sdk_timer_gate_deadline_ms=1400 channel=1 center_mhz=2412 tone_k=0 apwr_code=32 "
                "analog_scale_return_code="
            )
            completion_profile_id = frame_profile_id
        else:
            raise RuntimeError(
                "fixed frame experiment requires supported TX 0.1.11/0.1.12 OOK, "
                "TX 0.1.14 fixed-ook-frame, TX 0.1.15 profile-0 ASK, or TX 0.1.16+ fixed ASK profiles"
            )
        if tx_identity not in {
            ("sdr8266-tx-fixed-2412", "0.1.16"),
            ("sdr8266-tx-fixed-2412", "0.1.17"),
            ("sdr8266-tx-fixed-2412", "0.1.18"),
            ("sdr8266-tx-fixed-2412", "0.1.19"),
            ("sdr8266-tx-fixed-2412", "0.1.20"),
        }:
            completion_profile_id = None
        if frame_profile_id != 0 and frame_modulation != "ASK":
            raise RuntimeError("nonzero ASK profiles are unavailable in legacy OOK firmware")
        _require_current_tx_profile(initial_info)
        if not _safe_shutdown(initial_info):
            raise RuntimeError("TX specimen must report radio=off before the OOK experiment")
        if source_pll_offset_units:
            supported = initial_info.get("tx_pll_offset_supported") is True
            maximum = int(initial_info.get("tx_pll_offset_max_units", 0))
            if not supported or abs(source_pll_offset_units) > maximum:
                raise RuntimeError("TX firmware does not support the requested bounded PLL offset")

        for index in range(1, repeats + 1):
            baseline_prefix = prefix.with_name(f"{prefix.name}-baseline-{index:02d}")
            try:
                baseline = capture_rx(
                    receiver_port, receiver_alias, channel=1, sample_count=sample_count,
                    window_k=5 if low_if else receiver_window_k,
                    owned_source_label=(
                        f"{source_alias} TX specimen verified radio-off; receiver channel 1 baseline; "
                        f"fixed {frame_modulation} frame source channel 1 / 2412 MHz"
                    ),
                    output_prefix=baseline_prefix, timeout_s=25.0 if low_if else 8.0,
                    prepare_receiver=True,
                    decimation=1 if low_if else receiver_decimation,
                    gain_profile=receiver_gain_profile,
                    pll_offset_units=receiver_pll_offset_units,
                    capture_moments=capture_moments,
                    low_if_hz=receiver_low_if_hz,
                    low_if_decimation=receiver_low_if_decimation,
                )
            except Exception as exc:
                raise CustomTxCaptureError(
                    f"ASK-link baseline {index} failed: {exc}", baseline_receipts, None, exc,
                ) from exc
            baseline["transmitter_state_verified_off"] = True
            baseline_iq, baseline_meta = read_cf32(append_suffix(baseline_prefix, ".cf32"))
            baseline["ask_decode"], baseline["ask_decodes"] = _decode_ask_metrics(
                baseline_iq, baseline_meta, baseline_prefix, baseline,
                expected_frame=expected_frame,
            )
            baseline["receipt_file"] = _evidence_path(append_suffix(baseline_prefix, ".capture.json"))
            append_suffix(baseline_prefix, ".capture.json").write_text(
                json.dumps(baseline, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            baseline_receipts.append(baseline)
            baseline_metrics.append(_capture_metrics(baseline_prefix))

            source_control: dict[str, Any] = {
                "device_alias": source_alias,
                "firmware": None,
                "arm_command_sent": False,
                "arm_response": None,
                "start_command_sent": False,
                "start_response": None,
                "start_verified": False,
                "frame_stop_response": None,
                "estop_command_sent": False,
                "estop_response": None,
                "frame_complete_verified": False,
                "stop_verified": False,
                "final_info": None,
                "configuration": {
                    "band_scope": "2.4 GHz ISM only",
                    "channel": 1,
                    "center_frequency_hz": 2_412_000_000,
                    "tone_code": 0,
                    "apwr_code": 32,
                    "mode": ("fixed gated OOK using the internal 2412 MHz test tone"
                             if frame_modulation == "OOK" else
                             "fixed two-level ASK using the internal 2412 MHz test tone"),
                    "frame_modulation": frame_modulation,
                    "ask_mark": 63 if frame_modulation == "OOK" else 32,
                    "ask_space": 128 if frame_modulation == "OOK" else 63,
                    "tone_gate": ("enabled for marks; disabled for spaces"
                                  if frame_modulation == "OOK" else "enabled for both symbols"),
                    "space_is_attenuated_carrier": frame_modulation == "ASK",
                    "frame_profile_id": frame_profile_id,
                    "frame_profile_name": frame_profile_name,
                    "frame_hex": expected_frame.hex(),
                    "symbol_rate_bps": SYMBOL_RATE_BPS,
                    "symbol_duration_s": FRAME_DURATION_S / 40,
                    "frame_duration_s": FRAME_DURATION_S,
                    "hard_gate_deadline_ms": 1400,
                    "maximum_symbol_lateness_us": 500,
                    "absolute_rf_power_measured": False,
                    "receiver_sample_count": sample_count,
                    "receiver_window_k": 5 if low_if else receiver_window_k,
                    "source_start_delay_after_rx_capture_request_s": _ASK_RX_START_DELAY_S,
                    "receiver_decimation": 1 if low_if else receiver_decimation,
                    "receiver_low_if_hz": receiver_low_if_hz,
                    "receiver_low_if_cic_decimation": (
                        receiver_low_if_decimation if low_if else None
                    ),
                    "receiver_sampling_method": "direct-iq-est-low-if-cic" if low_if else "rom-iq-est-window-mean",
                    "capture_rx_iq_moment_registers": capture_moments,
                    "receiver_gain_profile": receiver_gain_profile,
                    "receiver_pll_offset_units": receiver_pll_offset_units,
                    "receiver_pll_offset_hz_requested": (
                        receiver_pll_offset_units * RX_PLL_OFFSET_UNIT_HZ
                    ),
                    "source_pll_offset_units": source_pll_offset_units,
                    "source_pll_offset_hz_requested": (
                        source_pll_offset_units * RX_PLL_OFFSET_UNIT_HZ
                    ),
                },
            }
            source_controls.append(source_control)
            active_prefix = prefix.with_name(f"{prefix.name}-active-{index:02d}")
            active_receipt: dict[str, Any] | None = None
            capture_error: Exception | None = None

            def start_source_after_rx_request() -> None:
                # RX_CAPTURE begins a synchronous finite acquisition on the
                # receiver before RX_BEGIN is sent. Start the frame during that
                # acquisition, with 250 ms headroom so its training preamble is
                # fully inside the captured block.
                time.sleep(_ASK_RX_START_DELAY_S)
                source_control["firmware"] = _public_info(_read_tx_info(source_ser))
                if not _safe_shutdown(source_control["firmware"]):
                    raise RuntimeError("TX source did not remain radio-off before arm")
                source_ser.reset_input_buffer()
                source_control["arm_command_sent"] = True
                arm_command = (
                    _ARM_COMMAND if source_pll_offset_units == 0 else
                    f"TX ARM LOW_POWER_ISM_2412 OFFSET {source_pll_offset_units}\n".encode("ascii")
                )
                source_control["arm_command"] = arm_command.decode("ascii").strip()
                source_ser.write(arm_command)
                source_control["arm_response"] = _read_line(source_ser, 3.0, "TX_ARMED ")
                arm_offset = _reported_pll_offset_units(source_control["arm_response"])
                if (not source_control["arm_response"].startswith(_ARM_ACK)
                        or (arm_offset is not None and arm_offset != source_pll_offset_units)
                        or (source_pll_offset_units != 0 and arm_offset != source_pll_offset_units)):
                    raise RuntimeError(f"TX arm was not verified: {source_control['arm_response']!r}")
                source_control["start_command_sent"] = True
                source_ser.write(start_command)
                source_control["start_response"] = _read_line(source_ser, 2.0, "TX_STARTING ")
                start_offset = _reported_pll_offset_units(source_control["start_response"])
                expected_start_prefix = start_prefix
                if source_pll_offset_units != 0:
                    expected_start_prefix = start_prefix.replace(
                        "apwr_code=32 analog_scale_return_code=",
                        f"apwr_code=32 pll_offset_units={source_pll_offset_units} "
                        "analog_scale_return_code=",
                    )
                if not (
                    source_control["start_response"].startswith(expected_start_prefix)
                    and source_control["start_response"].endswith(" measured_rf_power=false")
                    and (start_offset is None or start_offset == source_pll_offset_units)
                    and (source_pll_offset_units == 0 or start_offset == source_pll_offset_units)
                ):
                    raise RuntimeError(
                        f"fixed {frame_modulation} frame start was not verified: "
                        f"{source_control['start_response']!r}; expected offset "
                        f"{source_pll_offset_units} and prefix {expected_start_prefix!r}"
                    )
                source_control["start_verified"] = True

            try:
                active_receipt = capture_rx(
                    receiver_port, receiver_alias, channel=1, sample_count=sample_count,
                    window_k=5 if low_if else receiver_window_k,
                    owned_source_label=(
                        f"{source_alias} fixed 2412 MHz {frame_modulation} frame {expected_frame.hex()}; "
                        f"40 bits at {SYMBOL_RATE_BPS:g} bit/s; 1.2 s bounded frame; "
                        "owner-authorized 2.4 GHz ISM experiment"
                    ),
                    output_prefix=active_prefix, timeout_s=25.0 if low_if else 8.0,
                    prepare_receiver=True,
                    after_capture_request=start_source_after_rx_request,
                    decimation=1 if low_if else receiver_decimation,
                    gain_profile=receiver_gain_profile,
                    pll_offset_units=receiver_pll_offset_units,
                    capture_moments=capture_moments,
                    low_if_hz=receiver_low_if_hz,
                    low_if_decimation=receiver_low_if_decimation,
                )
            except Exception as exc:
                capture_error = exc
            finally:
                if source_control["arm_command_sent"]:
                    try:
                        source_control["frame_stop_response"] = _read_line(
                            source_ser, 0.5, "TX_STOPPED ")
                        source_control["frame_complete_verified"] = _frame_completion_passed(
                            source_control["frame_stop_response"], frame_tx_mode,
                            completion_profile_id,
                        )
                        if (
                            not _shutdown_fields_passed(source_control["frame_stop_response"])
                            or (
                                source_pll_offset_units != 0
                                and "pll_offset_center_restore_issued=1"
                                    not in source_control["frame_stop_response"]
                            )
                        ):
                            source_control["estop_command_sent"] = True
                            source_ser.write(_ESTOP_COMMAND)
                            source_control["estop_response"] = _read_line(
                                source_ser, 2.0, "TX_STOPPED ")
                        stop_responses = " ".join(filter(None, (
                            source_control["frame_stop_response"],
                            source_control["estop_response"],
                        )))
                        source_control["pll_offset_center_restore_issued"] = (
                            "pll_offset_center_restore_issued=1" in stop_responses
                        )
                        final_info = _read_tx_info(source_ser)
                        source_control["final_info"] = _public_info(final_info)
                        stop_line_passed = (
                            _shutdown_fields_passed(source_control["frame_stop_response"])
                            or _shutdown_response_passed(source_control["estop_response"] or "")
                        )
                        source_control["pll_offset_center_restore_verified"] = (
                            source_pll_offset_units == 0 or (
                                source_control["pll_offset_center_restore_issued"]
                                and dict(
                                    token.split("=", 1)
                                    for token in stop_responses.split() if "=" in token
                                ).get("previous_pll_offset_units") == str(source_pll_offset_units)
                                and final_info.get("tx_pll_offset_units") == 0
                                and final_info.get("tx_pll_offset_center_restore_issued") is True
                            )
                        )
                        source_control["stop_verified"] = (
                            stop_line_passed and _safe_shutdown(final_info)
                            and source_control["pll_offset_center_restore_verified"] is True
                        )
                    except Exception as stop_error:
                        source_control["stop_failure"] = {
                            "type": type(stop_error).__name__,
                            "message": str(stop_error),
                        }

            if capture_error is not None:
                raise CustomTxCaptureError(
                    f"ASK-link active capture {index} failed: {capture_error}",
                    baseline_receipts, source_control, capture_error,
                ) from capture_error

            assert active_receipt is not None
            low_if_capture = active_receipt.get("low_if") or {}
            capture_pll_offset_units = active_receipt.get("reported_pll_offset_units")
            if capture_pll_offset_units is None:
                capture_pll_offset_units = receiver_pll_offset_units
            source_control["configuration"].update({
                "receiver_capture_pll_offset_units_applied": capture_pll_offset_units,
                "receiver_capture_pll_offset_hz_applied": (
                    capture_pll_offset_units * RX_PLL_OFFSET_UNIT_HZ
                ),
                "receiver_low_if_hz_realized": low_if_capture.get(
                    "realized_if_hz_from_pll_step"
                ),
                "receiver_low_if_pll_offset_units": low_if_capture.get("pll_offset_units"),
            })
            active_iq, active_meta = read_cf32(append_suffix(active_prefix, ".cf32"))
            active_receipt["ask_decode"], active_receipt["ask_decodes"] = _decode_ask_metrics(
                active_iq, active_meta, active_prefix, active_receipt,
                expected_frame=expected_frame,
            )
            active_receipt["transmission_control"] = source_control
            active_receipt["receipt_file"] = _evidence_path(append_suffix(active_prefix, ".capture.json"))
            append_suffix(active_prefix, ".capture.json").write_text(
                json.dumps(active_receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            active_receipts.append(active_receipt)
            active_metrics.append(_capture_metrics(active_prefix))
            if not source_control["stop_verified"] or not source_control["frame_complete_verified"]:
                raise CustomTxCaptureError(
                    f"ASK source {index} did not report a complete frame and verified shutdown; "
                    "further frame attempts are blocked",
                    baseline_receipts, source_control,
                )

    capture_integrity = all(
        item.get("result") == "PASS"
        and item.get("frame_stats", {}).get("crc_errors") == 0
        and item.get("frame_stats", {}).get("sequence_gaps") == 0
        for item in baseline_receipts + active_receipts
    )
    all_frame_decodes = all(
        item.get("ask_decode", {}).get("result") == "PASS" for item in active_receipts
    )
    source_stops = all(item.get("stop_verified") for item in source_controls)
    complete_frames = all(item.get("frame_complete_verified") for item in source_controls)
    baseline_rms = [item["rms_relative"] for item in baseline_metrics]
    active_rms = [item["rms_relative"] for item in active_metrics]
    contrast = min(active_rms) / max(max(baseline_rms), 1e-20)
    if not capture_integrity or not source_stops:
        result = "FAIL"
    elif all_frame_decodes and complete_frames:
        result = "PASS"
    else:
        result = "INCONCLUSIVE"

    representative_low_if = active_receipts[-1].get("low_if") or {}
    receiver_capture_pll_offset_units = active_receipts[-1].get(
        "reported_pll_offset_units"
    )
    if receiver_capture_pll_offset_units is None:
        receiver_capture_pll_offset_units = receiver_pll_offset_units

    comparison = {
        "mission": "SDR8266-LINK-001",
        "claim_class": "PHYSICAL",
        "result": result,
        "device_alias": receiver_alias,
        "source_device_alias": source_alias,
        "receiver_firmware": active_receipts[-1].get("firmware"),
        "source_firmware": source_controls[-1].get("firmware"),
        "receiver_channel": 1,
        "source_channel": 1,
        "source_center_frequency_hz": 2_412_000_000,
        "frame_profile_id": frame_profile_id,
        "frame_profile_name": frame_profile_name,
        "fixed_frame_hex": expected_frame.hex(),
        "symbol_rate_bps": SYMBOL_RATE_BPS,
        "frame_duration_s": FRAME_DURATION_S,
        "receiver_sample_count": sample_count,
        "receiver_window_k": 5 if low_if else receiver_window_k,
        "source_start_delay_after_rx_capture_request_s": _ASK_RX_START_DELAY_S,
        "receiver_sample_decimation": 1 if low_if else receiver_decimation,
        "receiver_low_if_hz": receiver_low_if_hz,
        "receiver_low_if_hz_requested": receiver_low_if_hz,
        "receiver_low_if_hz_realized": representative_low_if.get(
            "realized_if_hz_from_pll_step"
        ),
        "receiver_low_if_pll_offset_units": representative_low_if.get("pll_offset_units"),
        "receiver_low_if_cic_decimation": (
            receiver_low_if_decimation if low_if else None
        ),
        "receiver_sampling_method": "direct-iq-est-low-if-cic" if low_if else "rom-iq-est-window-mean",
        "capture_rx_iq_moment_registers": capture_moments,
        "receiver_gain_profile": receiver_gain_profile,
        "receiver_pll_offset_units": receiver_pll_offset_units,
        "receiver_pll_offset_hz_requested": (
            receiver_pll_offset_units * RX_PLL_OFFSET_UNIT_HZ
        ),
        "receiver_capture_pll_offset_units_applied": receiver_capture_pll_offset_units,
        "receiver_capture_pll_offset_hz_applied": (
            receiver_capture_pll_offset_units * RX_PLL_OFFSET_UNIT_HZ
        ),
        "source_pll_offset_units": source_pll_offset_units,
        "source_pll_offset_hz_requested": (
            source_pll_offset_units * RX_PLL_OFFSET_UNIT_HZ
        ),
        "baseline_captures": [item["receipt_file"] for item in baseline_receipts],
        "active_captures": [item["receipt_file"] for item in active_receipts],
        "baseline_results": [item["ask_decode"]["result"] for item in baseline_receipts],
        "active_decode_results": [item["ask_decode"]["result"] for item in active_receipts],
        "baseline_decode_metrics": [item["ask_decode"].get("metric_source") for item in baseline_receipts],
        "active_decode_metrics": [item["ask_decode"].get("metric_source") for item in active_receipts],
        "active_decoder_results": [
            {name: result["result"] for name, result in item.get("ask_decodes", {}).items()}
            for item in active_receipts
        ],
        "decoded_payload_bytes": [item["ask_decode"].get("decoded_bytes") for item in active_receipts],
        "receiver_capture_integrity": "PASS" if capture_integrity else "FAIL",
        "frame_modulation": frame_modulation,
        "fixed_frame_decoding": "PASS" if all_frame_decodes else "INCONCLUSIVE",
        "fixed_ook_frame_decoding": (
            "PASS" if frame_modulation == "OOK" and all_frame_decodes
            else "INCONCLUSIVE" if frame_modulation == "OOK" else "NOT-APPLICABLE"
        ),
        "fixed_ask_frame_decoding": (
            "PASS" if frame_modulation == "ASK" and all_frame_decodes
            else "INCONCLUSIVE" if frame_modulation == "ASK" else "NOT-APPLICABLE"
        ),
        "automatic_frame_completion": "PASS" if complete_frames else "INCONCLUSIVE",
        "source_shutdown_checks": "PASS" if source_stops else "FAIL",
        "active_to_max_baseline_iq_estimator_rms_ratio": contrast,
        "source_controls": source_controls,
        "scope": (
            (
                "A fixed 40-bit two-level ASK frame used internal digital scale codes "
                "ASK32 for marks and ASK63 for spaces with the tone gate enabled in both states "
                "at channel 1 / 2412 MHz. The frame was searched in a finite IQ_EST capture "
                "using a fixed preamble, sync word, sequence, payload and CRC-8. "
            ) if frame_modulation == "ASK" else (
                "A fixed 40-bit gated OOK frame used internal digital scale code ASK63 for marks "
                "and the tone gate off for spaces at channel 1 / 2412 MHz. The frame was searched "
                "in a finite IQ_EST capture using a fixed preamble, sync word, sequence, payload and CRC-8. "
            )
            + "The host verified transport framing and firmware shutdown reports. Estimator amplitude is "
            "uncalibrated; no RF spectrum, carrier frequency, output power, EIRP or regulatory-compliance "
            "measurement is made. This evidence qualifies only the two-board setup and this finite test frame."
        ),
    }
    comparison_path.write_text(json.dumps(comparison, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    comparison["receipt_file"] = _evidence_path(comparison_path)
    return comparison


def capture_custom_envelope_pilot(
    source_port: str,
    receiver_port: str,
    source_alias: str,
    receiver_alias: str,
    output_prefix: str | Path,
    repeats: int = 3,
    sample_count: int = 4096,
    receiver_window_k: int = 10,
    receiver_gain_profile: str = RX_GAIN_PROFILE_FIXED,
    pattern_bits: str = PILOT_PATTERN_BITS,
    receiver_pll_offset_units: int = 0,
) -> dict[str, Any]:
    """Measure one reviewed 200 ms ASK pattern and score both candidate patterns."""
    if pattern_bits not in _PILOT_START_COMMANDS:
        raise ValueError(f"pattern_bits must be one of {tuple(_PILOT_START_COMMANDS)}")
    if source_alias.casefold() == receiver_alias.casefold():
        raise ValueError("TX source and receiver must use distinct board aliases")
    if source_port.casefold() == receiver_port.casefold():
        raise ValueError("TX source and receiver must use distinct serial ports")
    if not 1 <= repeats <= 3:
        raise ValueError("repeat count must be in 1..3")
    if not isinstance(sample_count, int) or isinstance(sample_count, bool) or not 64 <= sample_count <= 4096:
        raise ValueError("receiver sample count must be in 64..4096")
    if not isinstance(receiver_window_k, int) or isinstance(receiver_window_k, bool) or not 8 <= receiver_window_k <= 12:
        raise ValueError("receiver window k must be in 8..12")
    if receiver_gain_profile not in RX_GAIN_PROFILES:
        raise ValueError(f"receiver gain profile must be one of {RX_GAIN_PROFILES}")
    if (not isinstance(receiver_pll_offset_units, int)
            or isinstance(receiver_pll_offset_units, bool)
            or abs(receiver_pll_offset_units) > MAX_RX_PLL_OFFSET_UNITS):
        raise ValueError(
            f"receiver PLL offset units must be an integer in -{MAX_RX_PLL_OFFSET_UNITS}..{MAX_RX_PLL_OFFSET_UNITS}"
        )

    prefix = Path(output_prefix)
    comparison_path = append_suffix(prefix, ".pilot-link.json")
    capture_prefixes = [
        prefix.with_name(f"{prefix.name}-{role}-{index:02d}")
        for index in range(1, repeats + 1)
        for role in ("baseline", "active")
    ]
    if comparison_path.exists():
        raise FileExistsError(f"refusing to overwrite existing evidence: {comparison_path}")
    for capture_prefix in capture_prefixes:
        for suffix in (".capture.json", ".cf32", ".cf32.json", ".e4u32",
                       ".e4u32.json", ".s26wire", ".partial.s26wire"):
            candidate = append_suffix(capture_prefix, suffix)
            if candidate.exists():
                raise FileExistsError(f"refusing to overwrite existing evidence: {candidate}")

    validate_candidate(source_port)
    validate_candidate(receiver_port)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    baseline_receipts: list[dict[str, Any]] = []
    active_receipts: list[dict[str, Any]] = []
    baseline_analyses: list[dict[str, dict[str, dict[str, Any]]]] = []
    active_analyses: list[dict[str, dict[str, dict[str, Any]]]] = []
    source_controls: list[dict[str, Any]] = []

    with _connect(source_port, DEFAULT_BAUD, timeout=0.25) as source_ser:
        initial_info = _read_tx_info(source_ser)
        required_capability = f"fixed-envelope-pilot-{pattern_bits}"
        if ((initial_info.get("firmware") != "sdr8266-tx-fixed-2412"
             or initial_info.get("version") not in ("0.1.12", "0.1.13"))
                or required_capability not in str(initial_info.get("capabilities", "")).split(",")):
            raise RuntimeError(
                f"envelope pilot {pattern_bits} requires reviewed TX 0.1.12/0.1.13 capability {required_capability}"
            )
        _require_current_tx_profile(initial_info)
        if not _safe_shutdown(initial_info):
            raise RuntimeError("TX specimen must report radio=off before the envelope-pilot experiment")

        for index in range(1, repeats + 1):
            baseline_prefix = prefix.with_name(f"{prefix.name}-baseline-{index:02d}")
            try:
                baseline = capture_rx(
                    receiver_port, receiver_alias, channel=1, sample_count=sample_count,
                    window_k=receiver_window_k,
                    owned_source_label=(
                        f"{source_alias} verified radio-off; {pattern_bits} pilot baseline; receiver channel 1 / "
                        f"2412 MHz at RX PLL offset {receiver_pll_offset_units}"
                    ),
                    output_prefix=baseline_prefix, timeout_s=8.0,
                    prepare_receiver=True, decimation=16,
                    gain_profile=receiver_gain_profile,
                    pll_offset_units=receiver_pll_offset_units,
                )
            except Exception as exc:
                raise CustomTxCaptureError(
                    f"envelope-pilot baseline {index} failed: {exc}", baseline_receipts, None, exc,
                ) from exc
            baseline["transmitter_state_verified_off"] = True
            baseline["receipt_file"] = _evidence_path(append_suffix(baseline_prefix, ".capture.json"))
            baseline_receipts.append(baseline)
            try:
                baseline["pilot_analysis"], baseline_analysis = _analyze_pilot_metrics(
                    baseline_prefix, baseline, pattern_bits,
                )
                baseline["pilot_pattern_analyses"] = baseline_analysis
            except Exception as exc:
                baseline["pilot_analysis"] = None
                baseline["pilot_analysis_failure"] = {
                    "type": type(exc).__name__,
                    "message": str(exc),
                }
                append_suffix(baseline_prefix, ".capture.json").write_text(
                    json.dumps(baseline, indent=2, sort_keys=True) + "\n", encoding="utf-8")
                raise CustomTxCaptureError(
                    f"envelope-pilot baseline {index} analysis failed: {exc}",
                    baseline_receipts, None, exc,
                ) from exc
            append_suffix(baseline_prefix, ".capture.json").write_text(
                json.dumps(baseline, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            baseline_analyses.append(baseline_analysis)

            source_control: dict[str, Any] = {
                "device_alias": source_alias,
                "firmware": None,
                "arm_command_sent": False,
                "arm_response": None,
                "start_command_sent": False,
                "start_response": None,
                "start_ack_received_monotonic_s": None,
                "pilot_completion_response": None,
                "pilot_completion_verified": False,
                "estop_command_sent": False,
                "estop_response": None,
                "stop_verified": False,
                "final_info": None,
                "configuration": {
                    "band_scope": "2.4 GHz ISM only",
                    "channel": 1,
                    "center_frequency_hz": 2_412_000_000,
                    "pattern_bits": pattern_bits,
                    "symbol_duration_s": PILOT_SYMBOL_DURATION_S,
                    "symbol_count": 8,
                    "active_duration_s": 1.6,
                    "hard_gate_deadline_ms": 1800,
                    "max_symbol_lateness_us": 5000,
                    "ask_mark": 32,
                    "ask_space": 63,
                    "space_gate": "on; gate held on for both ASK states",
                    "apwr_code": 32,
                    "power_codes_calibrated": False,
                    "absolute_rf_power_measured": False,
                    "receiver_pll_offset_units": receiver_pll_offset_units,
                    "receiver_pll_offset_hz_requested": (
                        receiver_pll_offset_units * RX_PLL_OFFSET_UNIT_HZ
                    ),
                    "receiver_sample_count": sample_count,
                    "receiver_window_k": receiver_window_k,
                    "receiver_decimation": 16,
                    "receiver_gain_profile": receiver_gain_profile,
                },
            }
            source_controls.append(source_control)
            active_prefix = prefix.with_name(f"{prefix.name}-active-{index:02d}")
            active_receipt: dict[str, Any] | None = None
            capture_error: Exception | None = None

            def start_source() -> None:
                source_control["firmware"] = _public_info(_read_tx_info(source_ser))
                if not _safe_shutdown(source_control["firmware"]):
                    raise RuntimeError("TX source did not remain radio-off before arm")
                source_ser.reset_input_buffer()
                source_control["arm_command_sent"] = True
                source_ser.write(_ARM_COMMAND)
                source_control["arm_response"] = _read_line(source_ser, 3.0, "TX_ARMED ")
                if source_control["arm_response"] != _ARM_ACK:
                    raise RuntimeError(f"TX arm was not verified: {source_control['arm_response']!r}")
                source_control["start_command_sent"] = True
                source_ser.write(_PILOT_START_COMMANDS[pattern_bits])
                source_control["start_response"] = _read_line(source_ser, 2.0, "TX_STARTING ")
                if not (
                    source_control["start_response"].startswith(_pilot_start_prefix(pattern_bits))
                    and source_control["start_response"].endswith(" measured_rf_power=false")
                ):
                    raise RuntimeError(f"fixed envelope-pilot start was not verified: {source_control['start_response']!r}")
                source_control["start_ack_received_monotonic_s"] = time.perf_counter()

            try:
                active_receipt = capture_rx(
                    receiver_port, receiver_alias, channel=1, sample_count=sample_count,
                    window_k=receiver_window_k,
                    owned_source_label=(
                        f"{source_alias} fixed 2412 MHz ASK amplitude pilot {pattern_bits}; "
                        "eight 200 ms states with gate held on; "
                        f"receiver RX PLL offset {receiver_pll_offset_units}; "
                        "bounded owner-authorized 2.4 GHz ISM experiment"
                    ),
                    output_prefix=active_prefix, timeout_s=8.0,
                    prepare_receiver=True, before_capture=start_source,
                    decimation=16, gain_profile=receiver_gain_profile,
                    pll_offset_units=receiver_pll_offset_units,
                )
            except Exception as exc:
                capture_error = exc
            finally:
                if source_control["arm_command_sent"]:
                    try:
                        source_control["pilot_completion_response"] = _read_line(
                            source_ser, 3.0, "TX_STOPPED ",
                        )
                        source_control["pilot_completion_verified"] = _pilot_completion_passed(
                            source_control["pilot_completion_response"], pattern_bits,
                        )
                        if not _shutdown_fields_passed(source_control["pilot_completion_response"]):
                            source_control["estop_command_sent"] = True
                            source_ser.write(_ESTOP_COMMAND)
                            source_control["estop_response"] = _read_line(source_ser, 2.0, "TX_STOPPED ")
                        final_info = _read_tx_info(source_ser)
                        source_control["final_info"] = _public_info(final_info)
                        stop_line_passed = (
                            _shutdown_fields_passed(source_control["pilot_completion_response"])
                            or _shutdown_response_passed(source_control["estop_response"] or "")
                        )
                        source_control["stop_verified"] = stop_line_passed and _safe_shutdown(final_info)
                    except Exception as stop_error:
                        source_control["stop_failure"] = {
                            "type": type(stop_error).__name__,
                            "message": str(stop_error),
                        }
                        try:
                            source_ser.reset_input_buffer()
                            source_control["estop_command_sent"] = True
                            source_ser.write(_ESTOP_COMMAND)
                            source_control["estop_response"] = _read_line(source_ser, 2.0, "TX_STOPPED ")
                            final_info = _read_tx_info(source_ser)
                            source_control["final_info"] = _public_info(final_info)
                            source_control["stop_verified"] = (
                                _shutdown_response_passed(source_control["estop_response"] or "")
                                and _safe_shutdown(final_info)
                            )
                        except Exception as estop_error:
                            source_control["estop_failure"] = {
                                "type": type(estop_error).__name__,
                                "message": str(estop_error),
                            }

            if capture_error is not None:
                raise CustomTxCaptureError(
                    f"envelope-pilot active capture {index} failed: {capture_error}",
                    baseline_receipts, source_control, capture_error,
                ) from capture_error
            assert active_receipt is not None
            active_receipt["pilot_analysis"], active_analysis = _analyze_pilot_metrics(
                active_prefix, active_receipt, pattern_bits,
            )
            active_receipt["pilot_pattern_analyses"] = active_analysis
            active_receipt["transmission_control"] = source_control
            active_receipt["receipt_file"] = _evidence_path(append_suffix(active_prefix, ".capture.json"))
            append_suffix(active_prefix, ".capture.json").write_text(
                json.dumps(active_receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            active_receipts.append(active_receipt)
            active_analyses.append(active_analysis)
            if not source_control["stop_verified"] or not source_control["pilot_completion_verified"]:
                raise CustomTxCaptureError(
                    f"TX pilot {index} did not complete its fixed state schedule and verify shutdown; "
                    "further radio attempts are blocked",
                    baseline_receipts, source_control,
                )

    capture_integrity = all(
        item.get("result") == "PASS"
        and item.get("frame_stats", {}).get("crc_errors") == 0
        and item.get("frame_stats", {}).get("sequence_gaps") == 0
        for item in baseline_receipts + active_receipts
    )
    source_stops = all(item.get("stop_verified") for item in source_controls)
    pilot_completions = all(item.get("pilot_completion_verified") for item in source_controls)
    pair_results: list[dict[str, Any]] = []
    for index, (baseline_analysis, active_analysis) in enumerate(
        zip(baseline_analyses, active_analyses), start=1,
    ):
        metric_results: dict[str, dict[str, Any]] = {}
        for name, active_metric in active_analysis[pattern_bits].items():
            baseline_metric = baseline_analysis[pattern_bits].get(name)
            if baseline_metric is None:
                continue
            alternative_pattern_bits = next(
                candidate for candidate in PILOT_PATTERNS if candidate != pattern_bits
            )
            active_corr = float(active_metric["absolute_correlation"])
            baseline_corr = float(baseline_metric["absolute_correlation"])
            exploratory_vector = name == "complex_iq_vector_exploratory"
            if exploratory_vector:
                # Score the alternate sequence at the expected sequence's
                # selected timing, avoiding a second timing search advantage.
                alternative_corr = float(
                    active_metric["same_timing_alternative_absolute_correlation"]
                )
            else:
                alternative_metric = active_analysis[alternative_pattern_bits][name]
                alternative_corr = float(alternative_metric["absolute_correlation"])
            detected = (
                not exploratory_vector
                and active_corr >= PILOT_CORRELATION_THRESHOLD
                and active_corr - baseline_corr >= 0.20
                and active_corr - alternative_corr >= 0.20
            )
            metric_results[name] = {
                "expected_pattern_bits": pattern_bits,
                "active_absolute_correlation": active_corr,
                "baseline_absolute_correlation": baseline_corr,
                "active_minus_baseline_correlation": active_corr - baseline_corr,
                "alternative_pattern_bits": alternative_pattern_bits,
                "active_alternative_pattern_correlation": alternative_corr,
                "active_minus_alternative_pattern_correlation": active_corr - alternative_corr,
                "active_polarity": active_metric.get("polarity"),
                "baseline_polarity": baseline_metric.get("polarity"),
                "qualification_disposition": (
                    "EXPLORATORY_NOT_QUALIFIED" if exploratory_vector
                    else "QUALIFIED_EXISTING_ENVELOPE_GATE"
                ),
                "pattern_detected": detected,
            }
        pair_results.append({
            "pair": index,
            "metric_results": metric_results,
            "pattern_detected": any(
                row["pattern_detected"] for name, row in metric_results.items()
                if name != "complex_iq_vector_exploratory"
            ),
            "exploratory_complex_iq_vector": metric_results.get(
                "complex_iq_vector_exploratory"
            ),
        })
    detection_by_metric = _pilot_metric_detection_summary(pair_results)
    all_pairs_detected = any(
        item["all_pairs_pass"] for item in detection_by_metric.values()
    )
    if not capture_integrity or not source_stops or not pilot_completions:
        result = "FAIL"
    elif all_pairs_detected:
        result = "PASS"
    else:
        result = "INCONCLUSIVE"

    comparison = {
        "mission": "SDR8266-RX-001 / SDR8266-TX-001",
        "claim_class": "PHYSICAL",
        "result": result,
        "device_alias": receiver_alias,
        "source_device_alias": source_alias,
        "receiver_firmware": active_receipts[-1].get("firmware"),
        "source_firmware": source_controls[-1].get("firmware"),
        "receiver_channel": 1,
        "source_channel": 1,
        "source_center_frequency_hz": 2_412_000_000,
        "pilot_pattern_bits": pattern_bits,
        "scored_pattern_bits": list(PILOT_PATTERNS),
        "symbol_duration_s": PILOT_SYMBOL_DURATION_S,
        "symbol_count": 8,
        "active_duration_s": 1.6,
        "hard_gate_deadline_ms": 1800,
        "receiver_sample_count": sample_count,
        "receiver_window_k": receiver_window_k,
        "receiver_sample_decimation": 16,
        "receiver_pll_offset_units": receiver_pll_offset_units,
        "receiver_pll_offset_hz_requested": receiver_pll_offset_units * RX_PLL_OFFSET_UNIT_HZ,
        "receiver_gain_profile": receiver_gain_profile,
        "baseline_captures": [item["receipt_file"] for item in baseline_receipts],
        "active_captures": [item["receipt_file"] for item in active_receipts],
        "receiver_capture_integrity": "PASS" if capture_integrity else "FAIL",
        "pilot_pattern_detection": "PASS" if all_pairs_detected else "INCONCLUSIVE",
        "pilot_pattern_detection_by_metric": detection_by_metric,
        "pattern_detection_thresholds": {
            "absolute_correlation_minimum": PILOT_CORRELATION_THRESHOLD,
            "active_minus_baseline_correlation_minimum": 0.20,
            "active_minus_alternative_pattern_correlation_minimum": 0.20,
            "all_pairs_required": True,
        },
        "complex_iq_vector_assessment": "EXPLORATORY_NOT_QUALIFIED",
        "complex_iq_vector_scope": (
            "Central 40% complex-symbol means are fit with phase-invariant normalized correlation; "
            "the alternate pattern is scored at the selected expected-pattern timing. This metric "
            "is retained per capture and pair but does not affect the existing PASS/INCONCLUSIVE gate."
        ),
        "pair_results": pair_results,
        "pilot_completion": "PASS" if pilot_completions else "FAIL",
        "source_shutdown_checks": "PASS" if source_stops else "FAIL",
        "source_controls": source_controls,
        "scope": (
            f"A fixed {pattern_bits} ASK amplitude pilot was issued for eight 200 ms states at channel 1 / 2412 MHz. "
            "The capture was scored against both 10101010 and 11001100 patterns to expose cross-pattern matches. "
            "The controller requires explicit ARM and START, the target starts radio-off, and a 1.8 s "
            "hardware gate deadline plus automatic 1.6 s completion bound the source. ASK 32/63 changes "
            "with the tone gate held on. The host checks "
            "a 0.80 fixed-pattern correlation, 0.20 active-over-baseline margin, and 0.20 "
            "expected-over-alternative-pattern margin on every pair. "
            "This is an envelope/amplitude-response test, not payload decoding. IQ_EST and E4 levels are "
            "uncalibrated; no absolute RF power, spectrum, bandwidth, EIRP or compliance claim is made."
        ),
    }
    comparison_path.write_text(json.dumps(comparison, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    comparison["receipt_file"] = _evidence_path(comparison_path)
    return comparison

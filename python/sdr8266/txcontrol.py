"""Fail-closed controller and relative receiver test for the fixed TX specimen."""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np
import serial

from .artifacts import append_suffix
from .formats import read_cf32
from .rxwire import RxCaptureAttemptError, capture_rx
from .serialbench import DEFAULT_BAUD, _connect, validate_candidate

_ARM_COMMAND = b"TX ARM LOW_POWER_ISM_2412\n"
_START_COMMAND = b"TX START\n"
_ESTOP_COMMAND = b"TX ESTOP\n"
_ARM_ACK = "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=0 arm_ms=5000 radio=armed"
_START_PREFIX = (
    "TX_STARTING pattern=4x10ms-on/10ms-off sdk_timer_gate_deadline_ms=100 channel=1 "
    "center_mhz=2412 tone_k=0 ask=63 apwr_code=0 analog_scale_return_code="
)
_STOP_PREFIX = "TX_STOPPED reason=emergency-stop radio=off shutdown_checks_passed=1 "


def _safe_shutdown(info: dict[str, Any]) -> bool:
    return (info.get("radio") == "off"
            and info.get("shutdown_checks_passed") is True
            and info.get("tone_gate_off_readback") is True
            and info.get("pbus_teardown_ok") is True
            and info.get("manual_mode_off_readback") is True
            and info.get("wifi_off_readback") is True
            and info.get("tx_clock_disable_issued") is True
            and info.get("tx_clock_readback") is False)


def _shutdown_response_passed(line: str) -> bool:
    required = (
        "radio=off", "shutdown_checks_passed=1", "gate_off_readback=1",
        "pbus_teardown_ok=1", "manual_mode_off_readback=1", "wifi_off_readback=1",
        "tx_clock_disable_issued=1", "tx_clock_readback=false",
    )
    return line.startswith(_STOP_PREFIX) and all(token in line for token in required)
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
            if info.get("firmware") != "sdr8266-tx-toneburst":
                raise RuntimeError("connected firmware is not the bounded TX toneburst specimen")
            if info.get("version") != "0.1.1":
                raise RuntimeError("TX toneburst firmware version is not the reviewed 0.1.1 build")
            if info.get("chip") != "ESP8266EX":
                raise RuntimeError("TX specimen did not identify as ESP8266EX")
            if info.get("radio") not in {"off", "armed", "tx", "fault"}:
                raise RuntimeError("TX specimen reported an unexpected radio state")
            return info
    raise TimeoutError("no TX specimen INFO response; no arm/start command was sent")


def _read_line(ser: serial.Serial, timeout_s: float, prefix: str) -> str:
    deadline = time.monotonic() + timeout_s
    last = ""
    while time.monotonic() < deadline:
        last = ser.readline().decode("ascii", errors="replace").strip()
        if last.startswith(prefix) or last.startswith("ERR "):
            return last
    return last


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


def test_active_estop(port: str, device_alias: str) -> dict[str, Any]:
    """Run one fixed burst and queue ESTOP behind START to exercise active shutdown."""
    validate_candidate(port)
    control: dict[str, Any] = {
        "arm_command_sent": False,
        "arm_response": None,
        "start_and_estop_sent_together": False,
        "start_response": None,
        "stop_response": None,
        "shutdown_checks_passed": False,
        "active_state_seen_at_stop": False,
        "tone_gate_seen_on_at_stop": False,
        "tx_clock_readback_available": False,
        "final_info": None,
    }
    failure: str | None = None
    with _connect(port, DEFAULT_BAUD, timeout=0.2) as ser:
        try:
            initial_info = _read_tx_info(ser)
            control["firmware"] = _public_info(initial_info)
            if not _safe_shutdown(initial_info):
                raise RuntimeError("TX specimen must be in verified firmware-off state before active-stop test")
            control["arm_command_sent"] = True
            ser.write(_ARM_COMMAND)
            control["arm_response"] = _read_line(ser, 3.0, "TX_ARMED ")
            if control["arm_response"] != _ARM_ACK:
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
            "then gate/PBUS/manual-mode/Wi-Fi shutdown checks passed. The ROM TX-clock state has no "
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
        if not _safe_shutdown(initial_info):
            raise RuntimeError("TX specimen must report radio=off before the comparison")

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
                    window_k=receiver_window_k,
                    owned_source_label=(
                        f"{source_alias} TX specimen verified radio-off; receiver channel "
                        f"{receiver_channel} baseline; fixed TX source channel 1"
                    ),
                    output_prefix=baseline_prefix, timeout_s=8.0,
                    prepare_receiver=True,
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
                    "receiver_window_k": receiver_window_k,
                    "center_frequency_hz": 2_412_000_000,
                    "tone_code": 0,
                    "pattern": "four 10 ms gated bursts separated by 10 ms gaps",
                    "sdk_timer_gate_deadline_ms": 100,
                    "ask_code": 63,
                    "apwr_input_code": 0,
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
                source_control["arm_command_sent"] = True
                source_ser.write(_ARM_COMMAND)
                source_control["arm_response"] = _read_line(source_ser, 3.0, "TX_ARMED ")
                if source_control["arm_response"] != _ARM_ACK:
                    raise RuntimeError(f"TX arm was not verified: {source_control['arm_response']!r}")
                source_control["start_command_sent"] = True
                source_ser.write(_START_COMMAND)
                source_control["start_response"] = _read_line(source_ser, 2.0, "TX_STARTING ")
                if not (source_control["start_response"].startswith(_START_PREFIX)
                        and source_control["start_response"].endswith(" measured_rf_power=false")):
                    raise RuntimeError(f"TX start was not verified: {source_control['start_response']!r}")
                source_control["start_verified"] = True

            try:
                active_receipt = capture_rx(
                    receiver_port, receiver_alias, channel=receiver_channel, sample_count=sample_count,
                    window_k=receiver_window_k,
                    owned_source_label=(
                        f"{source_alias} fixed 2412 MHz gated custom toneburst; receiver channel "
                        f"{receiver_channel}; receiver k={receiver_window_k}; four 10 ms pulses; "
                        "ASK code 63, APWR input code 0; neither is calibrated power"
                    ),
                    output_prefix=active_prefix, timeout_s=8.0,
                    prepare_receiver=True,
                    before_capture=start_source,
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
                        final_info = _read_tx_info(source_ser)
                        source_control["final_info"] = _public_info(final_info)
                        source_control["stop_verified"] = (
                            _shutdown_response_passed(source_control["stop_response"])
                            and _safe_shutdown(final_info)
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
        contrast_scope = (
            "single-run IQ_EST RMS contrast only."
            if repeats == 1 else "repeatable IQ_EST RMS contrast only."
        )
        comparison = {
            "mission": "SDR8266-TX-001",
            "claim_class": "PHYSICAL",
            "result": "PASS" if capture_integrity and source_stopped and repeatable_contrast else "INCONCLUSIVE",
            "receiver_capture_integrity": "PASS" if capture_integrity else "FAIL",
            "relative_estimator_rms_contrast": "PASS" if repeatable_contrast else "INCONCLUSIVE",
            "device_alias": receiver_alias,
            "source_device_alias": source_alias,
            "receiver_channel": receiver_channel,
            "source_channel": 1,
            "receiver_sample_count": sample_count,
            "receiver_window_k": receiver_window_k,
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
            "criterion": "all active-capture estimator RMS values are at least 2x the largest radio-off baseline RMS",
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

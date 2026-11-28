"""Host control for the one-shot, bounded standard-Wi-Fi RX fixture."""

from __future__ import annotations

import re
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import serial
import numpy as np

from .artifacts import append_suffix
from .rxwire import RxCaptureAttemptError, capture_rx, disarm_rx
from .formats import read_cf32
from .serialbench import DEFAULT_BAUD, _connect, validate_candidate

FIXTURE_WINDOW_MS = 30_000
MAX_SESSION_MS = FIXTURE_WINDOW_MS - 2_000
AP_FIXTURE_VERSION = "0.1.4"

_STARTED = re.compile(
    rf"AP_STARTED window_ms={FIXTURE_WINDOW_MS} channel=13 center_mhz=2472 "
    r"tx_power_limit_setting_dbm=0 ssid=SDR8266-RX-TEST clients=0"
)


def _read_matching_line(ser: serial.Serial, prefixes: tuple[str, ...],
                        timeout_s: float) -> str:
    deadline = time.monotonic() + timeout_s
    last = ""
    while time.monotonic() < deadline:
        line = ser.readline().decode("ascii", errors="replace").strip()
        if not line:
            continue
        last = line
        if line.startswith(prefixes):
            return line
    return last


def _read_ap_info(ser: serial.Serial, timeout_s: float = 2.0) -> dict[str, Any]:
    """Identify the AP fixture itself; foundation firmware is a different specimen."""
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
            if info.get("firmware") != "sdr8266-ap-fixture":
                raise RuntimeError("connected firmware is not the AP fixture")
            if info.get("chip") != "ESP8266EX":
                raise RuntimeError("AP fixture did not identify as ESP8266EX")
            if info.get("radio") not in {"off", "ap", "unknown"}:
                raise RuntimeError("AP fixture reported an unexpected radio state")
            if info.get("radio") == "ap" and info.get("channel") != 13:
                raise RuntimeError("active AP fixture is not on the fixed test channel")
            return info
    raise TimeoutError("no AP fixture INFO response; no radio command was sent")


def _public_ap_info(info: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in info.items()
            if key not in {"chip_id", "flash_chip_id", "mac"}}


def _safe_failure_message(error: Exception, operation: str) -> str:
    """Keep public receipts useful without copying raw serial diagnostics or IDs."""
    if isinstance(error, RxCaptureAttemptError):
        return (f"{operation} failed at capture stage {error.stage}; "
                "raw serial diagnostics were omitted from this receipt.")
    return f"{operation} failed; raw serial diagnostics were omitted from this receipt."


def _stop_ap_and_readback(ser: serial.Serial, attempts: int = 2,
                          required_version: str | None = None) -> dict[str, Any]:
    """Idempotently stop the known AP fixture and require radio-off INFO readback."""
    if not 1 <= attempts <= 3:
        raise ValueError("stop attempts must be in 1..3")
    responses = []
    last_info = None
    for _attempt in range(attempts):
        ser.reset_input_buffer()
        ser.write(b"AP STOP\n")
        response = _read_matching_line(ser, ("AP_STOPPED ", "ERR "), 2.0)
        responses.append(response)
        try:
            last_info = _read_ap_info(ser)
        except Exception:
            last_info = None
        version_ok = required_version is None or (
            last_info is not None and last_info.get("version") == required_version
        )
        shutdown_flag_ok = last_info is not None and (
            last_info.get("shutdown_confirmed") in (None, True)
        )
        response_ok = response.startswith("AP_STOPPED reason=operator radio=")
        if (response_ok and version_ok and shutdown_flag_ok and last_info is not None
                and last_info.get("radio") == "off"):
            return {
                "result": "PASS",
                "responses": responses,
                "radio_off_readback": True,
                "firmware": _public_ap_info(last_info),
            }
    return {
        "result": "FAIL",
        "responses": responses,
        "radio_off_readback": bool(last_info and last_info.get("radio") == "off"),
        "firmware": _public_ap_info(last_info) if last_info else None,
    }


def operate_ap_fixture(port: str, device_alias: str, action: str,
                       session_ms: int = 24_000,
                       on_started: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Read identity or operate the fixed one-shot fixture session.

    ``session`` keeps the source UART open while a separate receiver captures,
    then requests shutdown before the firmware's independent 30-second bound.
    """
    if action not in {"status", "start", "stop", "session", "timeout"}:
        raise ValueError("action must be status, start, stop, session or timeout")
    if action == "session" and not 1_000 <= int(session_ms) <= MAX_SESSION_MS:
        raise ValueError(f"session duration must be in 1000..{MAX_SESSION_MS} ms")
    validate_candidate(port)
    with _connect(port, DEFAULT_BAUD, timeout=0.25) as ser:
        info = _read_ap_info(ser)
        response = None
        session_details = None
        if action in {"start", "session", "timeout"}:
            if (info.get("radio") != "off"
                    or info.get("shutdown_confirmed") not in (None, True)):
                raise RuntimeError("AP fixture must report radio=off before start")
            ser.reset_input_buffer()
            ser.write(b"AP START\n")
            start_response = _read_matching_line(ser, ("AP_STARTED ", "ERR "), 4.0)
            if not _STARTED.fullmatch(start_response):
                raise RuntimeError(f"AP start was not verified: {start_response!r}")
            if action == "start":
                response = start_response
            elif action == "session":
                if on_started is not None:
                    on_started(start_response)
                started_at = time.monotonic()
                deadline = started_at + int(session_ms) / 1000.0
                timeout_response = None
                while time.monotonic() < deadline:
                    line = ser.readline().decode("ascii", errors="replace").strip()
                    if line.startswith("AP_STOPPED reason=timeout "):
                        timeout_response = line
                        break
                elapsed_ms = int((time.monotonic() - started_at) * 1000)
                if timeout_response is None:
                    stopped = _stop_ap_and_readback(ser)
                    if stopped["result"] != "PASS":
                        raise RuntimeError(f"AP session stop was not verified: {stopped!r}")
                    timeout_response = stopped["responses"][-1]
                    radio_off = stopped["radio_off_readback"]
                    stop_reason = "operator"
                else:
                    post_timeout_info = _read_ap_info(ser)
                    radio_off = (post_timeout_info.get("radio") == "off"
                                 and post_timeout_info.get("shutdown_confirmed") in (None, True))
                    stop_reason = "timeout"
                session_details = {
                    "requested_session_ms": int(session_ms),
                    "observed_session_ms": elapsed_ms,
                    "stop_reason": stop_reason,
                    "source_uart_held_open": True,
                    "start_response": start_response,
                    "stop_response": timeout_response,
                    "radio_off_readback": radio_off,
                }
                response = session_details
            else:
                if on_started is not None:
                    on_started(start_response)
                started_at = time.monotonic()
                deadline = started_at + (FIXTURE_WINDOW_MS + 2_000) / 1000.0
                timeout_response = None
                while time.monotonic() < deadline:
                    line = ser.readline().decode("ascii", errors="replace").strip()
                    if line.startswith("AP_STOPPED reason=timeout "):
                        timeout_response = line
                        break
                elapsed_ms = int((time.monotonic() - started_at) * 1000)
                if timeout_response is not None:
                    post_timeout_info = _read_ap_info(ser)
                    radio_off = (post_timeout_info.get("radio") == "off"
                                 and post_timeout_info.get("shutdown_confirmed") in (None, True))
                    stop_reason = "timeout"
                else:
                    # Fail safe if the firmware's own deadline was missed.
                    stopped = _stop_ap_and_readback(ser)
                    timeout_response = stopped["responses"][-1] if stopped["responses"] else ""
                    radio_off = stopped["result"] == "PASS"
                    stop_reason = "host-emergency-stop"
                session_details = {
                    "requested_session_ms": FIXTURE_WINDOW_MS,
                    "observed_session_ms": elapsed_ms,
                    "stop_reason": stop_reason,
                    "source_uart_held_open": True,
                    "start_response": start_response,
                    "stop_response": timeout_response,
                    "radio_off_readback": radio_off,
                }
                response = session_details
        elif action == "stop":
            response = _stop_ap_and_readback(ser)
            if response["result"] != "PASS":
                raise RuntimeError(f"AP stop was not verified: {response!r}")

    public_info = _public_ap_info(info)
    receipt: dict[str, Any] = {
        "result": "PASS",
        "claim_class": "PHYSICAL",
        "device_alias": device_alias,
        "action": action,
        "firmware": public_info,
        "response": response,
        "session": session_details,
        "source": {
            "type": "standard-802.11-softap-beacon",
            "ssid": "SDR8266-RX-TEST",
            "channel": 13,
            "center_frequency_hz": 2_472_000_000,
            "maximum_active_window_ms": FIXTURE_WINDOW_MS,
            "output_power_limit_setting_dbm": 0,
            "client_slots": 0,
            "user_payload": False,
            "eirp_or_spectrum_measured": False,
        },
        "scope": "Owned standard-Wi-Fi beacon source for relative RX testing; configured core power limit is not measured EIRP or spectrum.",
    }
    if action == "status":
        receipt["source_active"] = (
            True if info.get("radio") == "ap" else
            False if info.get("radio") == "off" else None
        )
        if info.get("radio") == "unknown" or info.get("shutdown_confirmed") is False:
            receipt["result"] = "INCONCLUSIVE"
            receipt["scope"] += " Firmware could not confirm the SDK radio-off state."
    elif action == "start":
        receipt["source_active"] = True
    else:
        receipt["source_active"] = False
    if action in {"session", "timeout"}:
        receipt["result"] = (
            "PASS" if session_details and (
                (action == "session" and session_details["stop_reason"] == "operator"
                 and session_details["radio_off_readback"])
                or (action == "timeout" and session_details["stop_reason"] == "timeout"
                    and session_details["radio_off_readback"])
            )
            else "FAIL" if action == "timeout" else "INCONCLUSIVE"
        )
    return receipt


class OwnedFixtureCaptureError(RuntimeError):
    """A bounded RX attempt failed, with its source start/stop record attached."""

    def __init__(self, message: str, source_control: dict[str, Any],
                 capture_started: bool | None, capture_error: Exception | None = None):
        super().__init__(message)
        self.source_control = source_control
        self.capture_started = capture_started
        self.capture_error = capture_error


class ChannelResponseExperimentError(RuntimeError):
    """A channel-response run failed after preserving its partial report."""

    def __init__(self, message: str, report_path: Path, report: dict[str, Any]):
        super().__init__(message)
        self.report_path = report_path
        self.report = report


def _write_json_atomic(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8")
    temporary.replace(path)


def _capture_level(prefix: Path) -> dict[str, float]:
    iq, _metadata = read_cf32(append_suffix(prefix, ".cf32"))
    rms = float(np.sqrt(np.mean(np.abs(iq) ** 2)))
    return {
        "complex_estimator_rms_dimensionless": rms,
        "mean_i_dimensionless": float(np.mean(iq.real)),
        "mean_q_dimensionless": float(np.mean(iq.imag)),
    }


def capture_channel_response(source_port: str, receiver_port: str,
                             source_alias: str, receiver_alias: str,
                             output_prefix: str | Path,
                             channels: tuple[int, ...] = (13, 12, 8, 1),
                             repeats: int = 2, sample_count: int = 4096,
                             window_k: int = 12, timeout_s: float = 5.0
                             ) -> dict[str, Any]:
    """Run adjacent off/on pairs while tuning the receiver around an owned AP.

    Each pair first captures with the source verified radio-off, then prepares
    the RX channel and starts one <=30 s source session immediately before the
    finite IQ_EST request. The source is explicitly stopped and read back after
    every active capture. The response is a relative channel-selectivity screen,
    not calibrated receiver bandwidth or sensitivity.
    """
    if source_port.strip().casefold() == receiver_port.strip().casefold():
        raise ValueError("source and receiver must use distinct serial ports")
    if source_alias.strip().casefold() == receiver_alias.strip().casefold():
        raise ValueError("source and receiver must use distinct board aliases")
    if not 0 < timeout_s <= 5.0:
        raise ValueError("capture transfer timeout must be in (0, 5] seconds for the per-boot airtime budget")
    if not 64 <= sample_count <= 4096:
        raise ValueError("sample_count must be in 64..4096")
    if not 8 <= window_k <= 12:
        raise ValueError("window_k must be in 8..12")
    if not 1 <= repeats <= 4:
        raise ValueError("repeats must be in 1..4")
    if (len(channels) < 2 or len(channels) > 8 or len(set(channels)) != len(channels)
            or 13 not in channels or any(not 1 <= channel <= 13 for channel in channels)):
        raise ValueError("channels must contain 13 and at least one distinct channel in 1..13")

    prefix = Path(output_prefix)
    report_path = append_suffix(prefix, ".response.json")
    if report_path.exists():
        raise FileExistsError(f"refusing to overwrite existing evidence: {report_path}")
    pair_plan = []
    for repeat_index in range(repeats):
        order = channels if repeat_index % 2 == 0 else tuple(reversed(channels))
        pair_plan.extend((repeat_index + 1, channel) for channel in order)
    if len(pair_plan) > 8:
        raise ValueError("one experiment is limited to eight bounded AP sessions")
    planned_prefixes = []
    for repeat_index, channel in pair_plan:
        base = prefix.parent / f"{prefix.name}-r{repeat_index:02d}-ch{channel:02d}"
        planned_prefixes.extend((base.with_name(base.name + "-off"),
                                 base.with_name(base.name + "-on")))
    for capture_prefix in planned_prefixes:
        for suffix in (".capture.json", ".cf32", ".cf32.json", ".e4u32",
                       ".e4u32.json", ".s26wire", ".partial.s26wire"):
            candidate = append_suffix(capture_prefix, suffix)
            if candidate.exists():
                raise FileExistsError(f"refusing to overwrite existing evidence: {candidate}")

    validate_candidate(source_port)
    validate_candidate(receiver_port)
    report: dict[str, Any] = {
        "mission": "SDR8266-RX-001",
        "experiment": "interleaved-owned-source-channel-response-screen",
        "claim_class": "PHYSICAL",
        "result": "RUNNING",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_device_alias": source_alias,
        "receiver_device_alias": receiver_alias,
        "source_firmware_required": f"sdr8266-ap-fixture {AP_FIXTURE_VERSION}",
        "source": {
            "type": "standard-802.11-softap-beacon",
            "ssid": "SDR8266-RX-TEST",
            "channel": 13,
            "center_frequency_hz": 2_472_000_000,
            "maximum_active_window_ms": FIXTURE_WINDOW_MS,
            "output_power_limit_setting_dbm": 0,
            "client_slots": 0,
            "user_payload": False,
            "eirp_or_spectrum_measured": False,
        },
        "receiver": {
            "method": "ESP8266 IQ_EST windowed complex mean; not a raw ADC FIFO",
            "channels": list(channels),
            "window_k": window_k,
            "window_conversions": 1 << window_k,
            "sample_count_per_capture": sample_count,
            "estimator_scale": "dimensionless normalized signed window mean; not calibrated RF amplitude",
        },
        "design": {
            "repeats": repeats,
            "pair_order": "verified source-off baseline immediately followed by one source-on capture at the same receiver channel",
            "channel_order_per_repeat": [
                list(channels if index % 2 == 0 else tuple(reversed(channels)))
                for index in range(repeats)
            ],
            "session_policy": "each AP START is explicit and has an independent 30 s firmware timeout; AP STOP and radio-off INFO are required before the next pair",
        },
        "pairs": [],
        "scope": (
            "Relative response of IQ_EST I/Q means and the raw E4 estimator register "
            "statistic to the board's fixed channel-13 SoftAP beacon. This is not a "
            "calibrated channel-selectivity curve, bandwidth, sensitivity, noise-floor, "
            "spectral, or compliance measurement; estimator gain behavior, propagation, "
            "beacon phase, ambient RF, and source output remain uncontrolled."
        ),
    }

    def persist() -> None:
        _write_json_atomic(report_path, report)

    persist()
    try:
        with _connect(source_port, DEFAULT_BAUD, timeout=0.25) as source_ser:
            source_info = _read_ap_info(source_ser)
            if source_info.get("version") != AP_FIXTURE_VERSION:
                recovery = None
                if source_info.get("radio") != "off":
                    recovery = _stop_ap_and_readback(source_ser)
                report["startup_recovery"] = recovery
                raise RuntimeError(
                    f"channel-response experiment requires repeat-session AP fixture {AP_FIXTURE_VERSION}"
                )
            if (source_info.get("radio") != "off"
                    or source_info.get("shutdown_confirmed") is not True):
                recovery = _stop_ap_and_readback(
                    source_ser, required_version=AP_FIXTURE_VERSION
                )
                report["startup_recovery"] = recovery
                persist()
                raise RuntimeError(
                    "source did not start in the verified radio-off state; STOP was attempted and the run was aborted"
                )
            remaining_sessions = int(source_info.get("session_limit", 0)) - int(
                source_info.get("session_count", 0)
            )
            remaining_active_ms = int(source_info.get("active_budget_remaining_ms", 0))
            conservative_budget_ms = len(pair_plan) * (int(timeout_s * 1000) + 1500)
            if remaining_sessions < len(pair_plan) or remaining_active_ms < conservative_budget_ms:
                raise RuntimeError(
                    "source AP per-boot session/airtime budget cannot cover the planned experiment"
                )
            report["source_startup_firmware"] = _public_ap_info(source_info)
            report["source_budget_preflight"] = {
                "planned_ap_sessions": len(pair_plan),
                "available_sessions": remaining_sessions,
                "conservative_required_active_ms": conservative_budget_ms,
                "available_active_ms": remaining_active_ms,
                "pass": True,
            }
            persist()

            for pair_index, (repeat_index, channel) in enumerate(pair_plan, start=1):
                base = prefix.parent / f"{prefix.name}-r{repeat_index:02d}-ch{channel:02d}"
                baseline_prefix = base.with_name(base.name + "-off")
                active_prefix = base.with_name(base.name + "-on")
                pair: dict[str, Any] = {
                    "pair_id": f"r{repeat_index:02d}-ch{channel:02d}",
                    "pair_index": pair_index,
                    "repeat": repeat_index,
                    "receiver_channel": channel,
                    "receiver_center_frequency_hz": 2_407_000_000 + channel * 5_000_000,
                    "baseline": {"source_state": "verified-radio-off"},
                    "active": {"source_state": "bounded-owned-ap-beacon"},
                }
                report["pairs"].append(pair)
                persist()

                off_info = _read_ap_info(source_ser)
                if (off_info.get("version") != AP_FIXTURE_VERSION
                        or off_info.get("radio") != "off"
                        or off_info.get("shutdown_confirmed") is not True):
                    pair["baseline"]["source_recovery"] = _stop_ap_and_readback(
                        source_ser, required_version=AP_FIXTURE_VERSION
                    )
                    persist()
                    raise RuntimeError("source-off baseline precondition failed")
                pair["baseline"]["source_info_before"] = _public_ap_info(off_info)
                baseline_started = datetime.now(timezone.utc).isoformat()
                try:
                    baseline = capture_rx(
                        receiver_port, receiver_alias, channel=channel,
                        sample_count=sample_count, window_k=window_k,
                        owned_source_label=(
                            f"{source_alias} verified radio-off baseline; owned channel-13 "
                            "SoftAP fixture is inactive"
                        ),
                        output_prefix=baseline_prefix, timeout_s=timeout_s,
                        prepare_receiver=True,
                    )
                except Exception as baseline_error:
                    try:
                        pair["baseline"]["receiver_cleanup"] = disarm_rx(receiver_port)
                    except Exception as cleanup_error:
                        pair["baseline"]["receiver_cleanup"] = {
                            "result": "FAIL",
                            "failure": {"type": type(cleanup_error).__name__,
                                        "message": _safe_failure_message(
                                            cleanup_error, "Receiver disarm/readback")},
                        }
                    pair["baseline"]["failure"] = {
                        "type": type(baseline_error).__name__,
                        "message": _safe_failure_message(baseline_error, "RX baseline capture"),
                        "capture_stage": getattr(baseline_error, "stage", None),
                        "capture_started": getattr(baseline_error, "capture_started", None),
                        "partial_artifacts": getattr(baseline_error, "partial_artifacts", None),
                    }
                    persist()
                    raise RuntimeError(f"source-off baseline failed: {baseline_error}") from baseline_error
                baseline_level = _capture_level(baseline_prefix)
                pair["baseline"].update({
                    "capture_created_utc": baseline_started,
                    "capture_receipt": append_suffix(baseline_prefix, ".capture.json").name,
                    "complex_file": append_suffix(baseline_prefix, ".cf32").name,
                    "e4_series": baseline.get("e4_series"),
                    "result": baseline.get("result"),
                    "frame_stats": baseline.get("frame_stats"),
                    "measurements": baseline.get("measurements"),
                    "e4_mean_raw_u32": baseline.get("measurements", {}).get("e4_mean_raw_u32"),
                    "e4_min_raw_u32": baseline.get("measurements", {}).get("e4_min_raw_u32"),
                    "e4_max_raw_u32": baseline.get("measurements", {}).get("e4_max_raw_u32"),
                    **baseline_level,
                })
                if baseline.get("result") != "PASS":
                    try:
                        pair["baseline"]["receiver_cleanup"] = disarm_rx(receiver_port)
                    except Exception as cleanup_error:
                        pair["baseline"]["receiver_cleanup"] = {
                            "result": "FAIL",
                            "failure": {"type": type(cleanup_error).__name__,
                                        "message": _safe_failure_message(
                                            cleanup_error, "Receiver disarm/readback")},
                        }
                    persist()
                    raise RuntimeError("source-off baseline failed framing or terminal-stop checks")

                source_start_sent = False
                start_response = None
                stop_response = None
                stop_info = None
                stop_verified = False
                active_capture = None
                active_error = None

                def start_source() -> None:
                    nonlocal source_start_sent, start_response
                    pre_start = _read_ap_info(source_ser)
                    if (pre_start.get("version") != AP_FIXTURE_VERSION
                            or pre_start.get("radio") != "off"
                            or pre_start.get("shutdown_confirmed") is not True):
                        pair["active"]["source_recovery"] = _stop_ap_and_readback(
                            source_ser, required_version=AP_FIXTURE_VERSION
                        )
                        raise RuntimeError(
                            f"AP START refused: source identity/state is not {AP_FIXTURE_VERSION}/radio-off"
                        )
                    pair["active"]["source_info_before"] = _public_ap_info(pre_start)
                    source_ser.reset_input_buffer()
                    source_start_sent = True
                    source_ser.write(b"AP START\n")
                    start_response = _read_matching_line(source_ser, ("AP_STARTED ", "ERR "), 4.0)
                    if not _STARTED.fullmatch(start_response):
                        raise RuntimeError(f"AP start was not verified: {start_response!r}")
                    pair["active"]["start_response"] = start_response

                try:
                    active_started = datetime.now(timezone.utc).isoformat()
                    active_capture = capture_rx(
                        receiver_port, receiver_alias, channel=channel,
                        sample_count=sample_count, window_k=window_k,
                        owned_source_label=(
                            f"{source_alias} bounded standard 802.11 SoftAP beacon, "
                            "channel 13 / 2472 MHz; SDK output-power limit setting 0 dBm"
                        ),
                        output_prefix=active_prefix, timeout_s=timeout_s,
                        prepare_receiver=True, before_capture=start_source,
                    )
                except Exception as exc:
                    active_error = exc
                finally:
                    if source_start_sent:
                        try:
                            stopped = _stop_ap_and_readback(
                                source_ser, required_version=AP_FIXTURE_VERSION
                            )
                            stop_response = (stopped["responses"][-1]
                                             if stopped["responses"] else None)
                            stop_verified = stopped["result"] == "PASS"
                            stop_info = stopped.get("firmware")
                        except Exception as stop_error:
                            stop_verified = False
                            pair["active"]["stop_failure"] = {
                                "type": type(stop_error).__name__,
                                "message": _safe_failure_message(stop_error, "AP stop verification"),
                            }
                    pair["active"].update({
                        "start_response": start_response,
                        "stop_response": stop_response,
                        "stop_verified": stop_verified,
                        "source_info_after": stop_info,
                        "capture_created_utc": active_started,
                    })

                if active_error is not None:
                    if isinstance(active_error, RxCaptureAttemptError):
                        pair["active"]["capture_started"] = active_error.capture_started
                        pair["active"]["capture_stage"] = active_error.stage
                    pair["active"]["failure"] = {
                        "type": type(active_error).__name__,
                        "message": _safe_failure_message(active_error, "RX active capture"),
                    }
                    pair["active"]["capture_receipt"] = (
                        append_suffix(active_prefix, ".capture.json").name
                        if append_suffix(active_prefix, ".capture.json").exists() else None
                    )
                    try:
                        pair["active"]["receiver_cleanup"] = disarm_rx(receiver_port)
                    except Exception as cleanup_error:
                        pair["active"]["receiver_cleanup"] = {
                            "result": "FAIL",
                            "failure": {"type": type(cleanup_error).__name__,
                                        "message": _safe_failure_message(
                                            cleanup_error, "Receiver disarm/readback")},
                        }
                    persist()
                    reason = (
                        "AP source shutdown was not fully verified"
                        if source_start_sent and not stop_verified
                        else "active channel capture failed"
                    )
                    raise RuntimeError(f"{reason}: {active_error}") from active_error
                assert active_capture is not None
                active_level = _capture_level(active_prefix)
                pair["active"].update({
                    "capture_receipt": append_suffix(active_prefix, ".capture.json").name,
                    "complex_file": append_suffix(active_prefix, ".cf32").name,
                    "e4_series": active_capture.get("e4_series"),
                    "result": active_capture.get("result"),
                    "frame_stats": active_capture.get("frame_stats"),
                    "measurements": active_capture.get("measurements"),
                    "e4_mean_raw_u32": active_capture.get("measurements", {}).get("e4_mean_raw_u32"),
                    "e4_min_raw_u32": active_capture.get("measurements", {}).get("e4_min_raw_u32"),
                    "e4_max_raw_u32": active_capture.get("measurements", {}).get("e4_max_raw_u32"),
                    **active_level,
                })
                if not source_start_sent or not stop_verified:
                    persist()
                    raise RuntimeError("active pair did not verify explicit AP start and radio-off stop")
                if active_capture.get("result") != "PASS":
                    try:
                        pair["active"]["receiver_cleanup"] = disarm_rx(receiver_port)
                    except Exception as cleanup_error:
                        pair["active"]["receiver_cleanup"] = {
                            "result": "FAIL",
                            "failure": {"type": type(cleanup_error).__name__,
                                        "message": _safe_failure_message(
                                            cleanup_error, "Receiver disarm/readback")},
                        }
                    persist()
                    raise RuntimeError("active capture failed framing or terminal-stop checks")

                baseline_rms = pair["baseline"]["complex_estimator_rms_dimensionless"]
                active_rms = pair["active"]["complex_estimator_rms_dimensionless"]
                pair["active_to_baseline_rms_ratio"] = (
                    active_rms / baseline_rms if baseline_rms > 0 else None
                )
                if pair["active_to_baseline_rms_ratio"] is not None:
                    pair["active_to_baseline_delta_db_relative"] = float(
                        20.0 * np.log10(pair["active_to_baseline_rms_ratio"])
                    )
                e4_baseline = pair["baseline"].get("e4_mean_raw_u32")
                e4_active = pair["active"].get("e4_mean_raw_u32")
                pair["active_to_baseline_e4_mean_ratio"] = (
                    e4_active / e4_baseline
                    if e4_active is not None and e4_baseline is not None and e4_baseline > 0
                    else None
                )
                pair["e4_statistic_units"] = (
                    "raw 0x600005E4 u32 mean; register meaning and scale not calibrated"
                )
                persist()

        by_channel: dict[str, Any] = {}
        for channel in channels:
            channel_pairs = [item for item in report["pairs"]
                             if item["receiver_channel"] == channel
                             and item.get("active_to_baseline_rms_ratio") is not None]
            ratios = [item["active_to_baseline_rms_ratio"] for item in channel_pairs]
            e4_ratios = [item["active_to_baseline_e4_mean_ratio"] for item in channel_pairs
                         if item.get("active_to_baseline_e4_mean_ratio") is not None]
            by_channel[str(channel)] = {
                "center_frequency_hz": 2_407_000_000 + channel * 5_000_000,
                "pair_count": len(ratios),
                "active_to_baseline_rms_ratios": ratios,
                "median_active_to_baseline_rms_ratio": float(np.median(ratios)) if ratios else None,
                "active_to_baseline_e4_mean_ratios": e4_ratios,
                "median_active_to_baseline_e4_mean_ratio": (
                    float(np.median(e4_ratios)) if e4_ratios else None
                ),
                "median_relative_delta_db": (
                    float(20.0 * np.log10(np.median(ratios))) if ratios else None
                ),
                "baseline_e4_mean_raw_u32_median": float(np.median([
                    item["baseline"]["e4_mean_raw_u32"] for item in channel_pairs
                    if item["baseline"].get("e4_mean_raw_u32") is not None
                ])) if any(item["baseline"].get("e4_mean_raw_u32") is not None
                           for item in channel_pairs) else None,
                "active_e4_mean_raw_u32_median": float(np.median([
                    item["active"]["e4_mean_raw_u32"] for item in channel_pairs
                    if item["active"].get("e4_mean_raw_u32") is not None
                ])) if any(item["active"].get("e4_mean_raw_u32") is not None
                           for item in channel_pairs) else None,
                "baseline_rms_median_dimensionless": float(np.median([
                    item["baseline"]["complex_estimator_rms_dimensionless"]
                    for item in channel_pairs
                ])) if channel_pairs else None,
                "active_rms_median_dimensionless": float(np.median([
                    item["active"]["complex_estimator_rms_dimensionless"]
                    for item in channel_pairs
                ])) if channel_pairs else None,
            }
        report["summary_by_receiver_channel"] = by_channel
        target = by_channel.get("13", {}).get("median_active_to_baseline_rms_ratio")
        off_channels = [value["median_active_to_baseline_rms_ratio"]
                        for key, value in by_channel.items()
                        if key != "13" and value["median_active_to_baseline_rms_ratio"] is not None]
        report["same_channel_vs_off_channel_iq_estimator_relative_index"] = (
            float(target / max(off_channels)) if target is not None and off_channels and max(off_channels) > 0 else None
        )
        target_e4 = by_channel.get("13", {}).get("median_active_to_baseline_e4_mean_ratio")
        off_channel_e4 = [value["median_active_to_baseline_e4_mean_ratio"]
                          for key, value in by_channel.items()
                          if key != "13" and value["median_active_to_baseline_e4_mean_ratio"] is not None]
        report["same_channel_vs_off_channel_e4_relative_index"] = (
            float(target_e4 / max(off_channel_e4))
            if target_e4 is not None and off_channel_e4 and max(off_channel_e4) > 0
            else None
        )
        all_ratios_present = all(
            item.get("active_to_baseline_rms_ratio") is not None
            and item.get("active_to_baseline_e4_mean_ratio") is not None
            for item in report["pairs"]
        )
        report["result"] = (
            "PASS" if len(report["pairs"]) == len(pair_plan) and all_ratios_present
            else "INCONCLUSIVE"
        )
        report["completed_utc"] = datetime.now(timezone.utc).isoformat()
        persist()
        return report
    except Exception as exc:
        report["result"] = "FAIL"
        report["failure"] = {
            "type": type(exc).__name__,
            "message": _safe_failure_message(exc, "Owned-source capture experiment"),
        }
        report["completed_utc"] = datetime.now(timezone.utc).isoformat()
        persist()
        raise ChannelResponseExperimentError(str(exc), report_path, report) from exc


def capture_with_owned_fixture(source_port: str, receiver_port: str,
                               source_alias: str, receiver_alias: str,
                               output_prefix: str | Path,
                               sample_count: int = 1024, window_k: int = 12,
                               timeout_s: float = 8.0) -> dict[str, Any]:
    """Hold the AP UART open while the other board captures its owned beacon source."""
    if source_port.casefold() == receiver_port.casefold():
        raise ValueError("source and receiver must be distinct serial ports")
    if not 0 < timeout_s <= 8.0:
        raise ValueError("capture transfer timeout must be in (0, 8] seconds for the bounded fixture window")
    validate_candidate(source_port)
    validate_candidate(receiver_port)
    prefix = Path(output_prefix)
    source_control: dict[str, Any] = {
        "device_alias": source_alias,
        "firmware": None,
        "start_command_sent": False,
        "start_response": None,
        "stop_response": None,
        "stop_verified": False,
        "automatic_stop_ms": FIXTURE_WINDOW_MS,
    }
    capture_error: Exception | None = None
    capture_started: bool | None = False
    capture_receipt: dict[str, Any] | None = None
    with _connect(source_port, DEFAULT_BAUD, timeout=0.25) as source_ser:
        info = _read_ap_info(source_ser)
        source_control["firmware"] = {
            key: value for key, value in info.items()
            if key not in {"chip_id", "flash_chip_id", "mac"}
        }
        if (info.get("radio") != "off"
                or info.get("shutdown_confirmed") not in (None, True)):
            recovery = _stop_ap_and_readback(source_ser)
            source_control["startup_recovery"] = recovery
            raise OwnedFixtureCaptureError(
                "AP source was not verified off at startup; STOP was attempted and capture was aborted",
                source_control, False,
            )
        source_ser.reset_input_buffer()
        source_control["start_command_sent"] = True
        source_ser.write(b"AP START\n")
        source_control["start_response"] = _read_matching_line(
            source_ser, ("AP_STARTED ", "ERR "), 4.0)
        try:
            if not _STARTED.fullmatch(source_control["start_response"]):
                raise RuntimeError(f"AP start was not verified: {source_control['start_response']!r}")
            source_control["start_verified"] = True
            capture_receipt = capture_rx(
                receiver_port, receiver_alias, channel=13,
                sample_count=sample_count, window_k=window_k,
                owned_source_label=(
                    f"{source_alias} bounded standard 802.11 SoftAP beacon fixture, "
                    "channel 13 / 2472 MHz; SDK output-power limit setting 0 dBm"
                ),
                output_prefix=prefix,
                timeout_s=timeout_s,
            )
            capture_started = True
        except Exception as exc:
            capture_error = exc
            capture_started = (exc.capture_started if isinstance(exc, RxCaptureAttemptError)
                               else False if "AP start was not verified" in str(exc) else None)
        finally:
            if source_control["start_command_sent"]:
                stopped = _stop_ap_and_readback(source_ser)
                source_control["stop_control"] = stopped
                source_control["stop_response"] = (
                    stopped["responses"][-1] if stopped["responses"] else None
                )
                source_control["stop_verified"] = stopped["result"] == "PASS"

    if not source_control["stop_verified"]:
        raise OwnedFixtureCaptureError(
            "AP source shutdown was not verified after capture; firmware timeout remains the safety fallback",
            source_control, capture_started, capture_error,
        )

    source_control["fixture"] = {
        "type": "standard-802.11-softap-beacon",
        "ssid": "SDR8266-RX-TEST",
        "channel": 13,
        "center_frequency_hz": 2_472_000_000,
        "configured_output_power_limit_dbm": 0,
        "maximum_active_window_ms": FIXTURE_WINDOW_MS,
        "client_slots": 0,
        "user_payload": False,
        "eirp_or_spectrum_measured": False,
    }
    if capture_error is not None:
        raise OwnedFixtureCaptureError(
            f"owned-source RX capture failed: {capture_error}", source_control,
            capture_started, capture_error,
        ) from capture_error
    assert capture_receipt is not None
    capture_receipt["source_control"] = source_control
    if not source_control["stop_verified"]:
        capture_receipt["result"] = "INCONCLUSIVE"
        capture_receipt["scope"] += " Manual stop was not acknowledged; firmware timeout remains the safety bound."
    capture_path = append_suffix(prefix, ".capture.json")
    capture_path.parent.mkdir(parents=True, exist_ok=True)
    capture_path.write_text(json.dumps(capture_receipt, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8")
    return capture_receipt

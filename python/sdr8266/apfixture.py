"""Host control for the one-shot, bounded standard-Wi-Fi RX fixture."""

from __future__ import annotations

import re
import json
import time
from pathlib import Path
from typing import Any

import serial

from .rxwire import RxCaptureAttemptError, capture_rx
from .serialbench import DEFAULT_BAUD, _connect, validate_candidate

_STARTED = re.compile(
    r"AP_STARTED window_ms=10000 channel=13 center_mhz=2472 "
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
            if info.get("radio") not in {"off", "ap"}:
                raise RuntimeError("AP fixture reported an unexpected radio state")
            if info.get("radio") == "ap" and info.get("channel") != 13:
                raise RuntimeError("active AP fixture is not on the fixed test channel")
            return info
    raise TimeoutError("no AP fixture INFO response; no radio command was sent")


def operate_ap_fixture(port: str, device_alias: str, action: str) -> dict[str, Any]:
    """Read identity or start/stop the fixed one-shot fixture session."""
    if action not in {"status", "start", "stop"}:
        raise ValueError("action must be status, start or stop")
    validate_candidate(port)
    with _connect(port, DEFAULT_BAUD, timeout=0.25) as ser:
        info = _read_ap_info(ser)
        response = None
        if action == "start":
            if info.get("radio") != "off":
                raise RuntimeError("AP fixture must report radio=off before start")
            ser.reset_input_buffer()
            ser.write(b"AP START\n")
            response = _read_matching_line(ser, ("AP_STARTED ", "ERR "), 4.0)
            if not _STARTED.fullmatch(response):
                raise RuntimeError(f"AP start was not verified: {response!r}")
        elif action == "stop":
            ser.reset_input_buffer()
            ser.write(b"AP STOP\n")
            response = _read_matching_line(ser, ("AP_STOPPED ", "ERR "), 2.0)
            if response != "AP_STOPPED reason=operator radio=off":
                raise RuntimeError(f"AP stop was not verified: {response!r}")

    public_info = {key: value for key, value in info.items()
                   if key not in {"chip_id", "flash_chip_id", "mac"}}
    receipt: dict[str, Any] = {
        "result": "PASS",
        "claim_class": "PHYSICAL",
        "device_alias": device_alias,
        "action": action,
        "firmware": public_info,
        "response": response,
        "source": {
            "type": "standard-802.11-softap-beacon",
            "ssid": "SDR8266-RX-TEST",
            "channel": 13,
            "center_frequency_hz": 2_472_000_000,
            "maximum_active_window_ms": 10_000,
            "output_power_limit_setting_dbm": 0,
            "client_slots": 0,
            "user_payload": False,
            "eirp_or_spectrum_measured": False,
        },
        "scope": "Owned standard-Wi-Fi beacon source for relative RX testing; configured core power limit is not measured EIRP or spectrum.",
    }
    if action == "status":
        receipt["source_active"] = info.get("radio") == "ap"
    elif action == "start":
        receipt["source_active"] = True
    else:
        receipt["source_active"] = False
    return receipt


class OwnedFixtureCaptureError(RuntimeError):
    """A bounded RX attempt failed, with its source start/stop record attached."""

    def __init__(self, message: str, source_control: dict[str, Any],
                 capture_started: bool | None, capture_error: Exception | None = None):
        super().__init__(message)
        self.source_control = source_control
        self.capture_started = capture_started
        self.capture_error = capture_error


def capture_with_owned_fixture(source_port: str, receiver_port: str,
                               source_alias: str, receiver_alias: str,
                               output_prefix: str | Path,
                               sample_count: int = 1024, window_k: int = 12,
                               timeout_s: float = 8.0) -> dict[str, Any]:
    """Hold the AP UART open while the other board captures its owned beacon source."""
    if source_port.casefold() == receiver_port.casefold():
        raise ValueError("source and receiver must be distinct serial ports")
    if not 0 < timeout_s <= 8.0:
        raise ValueError("capture transfer timeout must be in (0, 8] seconds for the 10 second fixture window")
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
        "automatic_stop_ms": 10_000,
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
        if info.get("radio") != "off":
            raise RuntimeError("AP source must report radio=off before a new fixture session")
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
                source_ser.reset_input_buffer()
                source_ser.write(b"AP STOP\n")
                source_control["stop_response"] = _read_matching_line(
                    source_ser, ("AP_STOPPED ", "ERR "), 2.0)
                source_control["stop_verified"] = (
                    source_control["stop_response"] == "AP_STOPPED reason=operator radio=off"
                )

    source_control["fixture"] = {
        "type": "standard-802.11-softap-beacon",
        "ssid": "SDR8266-RX-TEST",
        "channel": 13,
        "center_frequency_hz": 2_472_000_000,
        "configured_output_power_limit_dbm": 0,
        "maximum_active_window_ms": 10_000,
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
    capture_path = prefix.with_suffix(".capture.json")
    capture_path.parent.mkdir(parents=True, exist_ok=True)
    capture_path.write_text(json.dumps(capture_receipt, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8")
    return capture_receipt

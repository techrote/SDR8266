"""Fail-closed controller and relative receiver test for the fixed TX specimen."""

from __future__ import annotations

import json
import hashlib
import math
import os
import re
import time
from datetime import datetime, timezone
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
                     RX_PLL_OFFSET_UNIT_HZ, RxCaptureAttemptError, capture_rx,
                     disarm_rx, identify_rx)
from .receipt_redaction import redact_device_error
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
_E4_TX_HARD_GATE_DEADLINE_S = 1.400
_E4_TX_STOP_UART_MARGIN_S = 0.250
_E4_TX_STOP_MIN_READ_WINDOW_S = 0.100
_E4_TX_ARMED_STOP_TIMEOUT_S = 0.500
_PILOT_STOP_PREFIX = (
    "TX_STOPPED reason=envelope-pilot-complete radio=off shutdown_checks_passed=1 "
)

E4_HOLDOUT_PLAN_SHA256 = "b99b5ad9bb196fb96f7b4df80e744ae4b48f4ea8ea9fd833818963a8502c3acf"
E4_HOLDOUT_SCHEDULE_SHA256 = "1551360a64d63a2fcd4f68105d5ea6960cb6d426f54aca4d8d9cfab75246e5e9"
E4_HOLDOUT_SEED = 20261203
E4_HOLDOUT_NEARBY_POWER_CABLE = (
    "operator reports close and parallel to the antenna line, supplying a couple of amps; "
    "clearance and parallel length not measured"
)
E4_HOLDOUT_PLAN_RELATIVE_PATH = Path(
    "research/receiver-inference-002/e4-prospective-holdout-plan.json"
)
E4_HOLDOUT_PROFILE_FRAMES = {
    profile_id: get_ask_frame_profile(profile_id).hex()
    for profile_id in (0, 1, 2)
}
E4_HOLDOUT_TARGET_IMAGES = {
    "receiver": "981086e380bd114d418414f664a13cd4823f0eb6e4da7291969aff467bfa7359",
    "source": "5ec14e3c03b3745c8fff81f26b3efcbf390b3797caa23899c06c82df83c69b34",
}
E4_HOLDOUT_RESTORE_PROFILES = {
    "Board A": {
        "firmware": "sdr8266-rawburst", "version": "0.1.3",
        "image_sha256": "9c34a60dd57009aaa8c948d1094d5523ec91188379c26b9f72530b59f8816fde",
    },
    "Board B": {
        "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
        "image_sha256": "b09cf8ea83371d79746ee87e174fbe67f44f33d3c161a09ebb7f877424f93a2c",
    },
    "Board C": {
        "firmware": "sdr8266-rawburst", "version": "0.1.5",
        "image_sha256": "85c2ce0f63ef987f166d15f0ad54d064a0338f2d3078bea87aeb579a9af59cbf",
    },
}
E4_HOLDOUT_SESSION_IMAGE_FIELDS = {
    "receiver_image_sha256": E4_HOLDOUT_TARGET_IMAGES["receiver"],
    "source_image_sha256": E4_HOLDOUT_TARGET_IMAGES["source"],
    "idle_image_sha256": E4_HOLDOUT_RESTORE_PROFILES["Board C"]["image_sha256"],
    "receiver_original_image_sha256": E4_HOLDOUT_RESTORE_PROFILES["Board A"]["image_sha256"],
    "source_original_image_sha256": E4_HOLDOUT_RESTORE_PROFILES["Board B"]["image_sha256"],
    "idle_original_image_sha256": E4_HOLDOUT_RESTORE_PROFILES["Board C"]["image_sha256"],
}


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


def _select_ask_frame_tx_profile(
    info: dict[str, Any], frame_profile_id: int, expected_frame: bytes,
) -> dict[str, Any]:
    """Select the reviewed finite-frame command and acknowledgments for TX firmware."""
    identity = (info.get("firmware"), info.get("version"))
    capabilities = set(str(info.get("capabilities", "")).split(","))
    if identity in {
        ("sdr8266-tx-fixed-2412", "0.1.11"),
        ("sdr8266-tx-fixed-2412", "0.1.12"),
    }:
        modulation = "OOK"
        tx_mode = "fixed-ook-frame"
        start_command = _ASK_START_COMMAND
        start_prefix = _ASK_START_PREFIX
        completion_profile_id = None
    elif identity == ("sdr8266-tx-fixed-2412", "0.1.14"):
        if "fixed-ook-frame" not in capabilities:
            raise RuntimeError("TX fixed-waveform firmware 0.1.14 does not advertise fixed-ook-frame")
        modulation = "OOK"
        tx_mode = "fixed-ook-frame"
        start_command = _ASK_START_COMMAND
        start_prefix = _ASK_START_PREFIX
        completion_profile_id = None
    elif identity == ("sdr8266-tx-fixed-2412", "0.1.15"):
        if frame_profile_id != 0:
            raise RuntimeError("ASK frame profiles 1 and 2 require TX firmware 0.1.16+")
        if "fixed-ask-frame" not in capabilities:
            raise RuntimeError("TX fixed-waveform firmware 0.1.15 does not advertise fixed-ask-frame")
        modulation = "ASK"
        tx_mode = "fixed-ask-frame"
        start_command = _ASK_LEVEL_START_COMMAND
        start_prefix = _ASK_LEVEL_START_PREFIX
        completion_profile_id = None
    elif identity in {
        ("sdr8266-tx-fixed-2412", "0.1.16"),
        ("sdr8266-tx-fixed-2412", "0.1.17"),
        ("sdr8266-tx-fixed-2412", "0.1.18"),
        ("sdr8266-tx-fixed-2412", "0.1.19"),
    }:
        required_capabilities = {"fixed-ask-frame", "fixed-ask-frame-profiles-0-1-2"}
        if not required_capabilities.issubset(capabilities):
            raise RuntimeError("TX fixed-waveform firmware 0.1.16+ does not advertise all fixed ASK profiles")
        modulation = "ASK"
        tx_mode = "fixed-ask-frame"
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
    if frame_profile_id != 0 and modulation != "ASK":
        raise RuntimeError("nonzero ASK profiles are unavailable in legacy OOK firmware")
    return {
        "frame_modulation": modulation,
        "frame_tx_mode": tx_mode,
        "start_command": start_command,
        "start_prefix": start_prefix,
        "completion_profile_id": completion_profile_id,
    }


def _canonical_text_sha256(data: bytes) -> str:
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def _compact_json_sha256(value: Any) -> str:
    encoded = json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_e4_holdout_plan(plan_path: str | Path) -> tuple[dict[str, Any], str]:
    """Load only the source-pinned 20261203 schedule admitted for physical capture."""
    path = Path(plan_path)
    raw = path.read_bytes()
    digest = _canonical_text_sha256(raw)
    if digest != E4_HOLDOUT_PLAN_SHA256:
        raise ValueError(
            "E4 holdout plan SHA-256 differs from the pinned 20261203 plan: "
            f"{digest}"
        )
    try:
        plan = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("E4 holdout plan is not valid UTF-8 JSON") from exc
    if not isinstance(plan, dict):
        raise ValueError("E4 holdout plan root must be a JSON object")
    schedule = plan.get("schedule") if isinstance(plan, dict) else None
    if (plan.get("schema") != "sdr8266-e4-prospective-holdout-plan-v1"
            or plan.get("seed") != E4_HOLDOUT_SEED
            or not isinstance(schedule, list) or len(schedule) != 36
            or plan.get("schedule_sha256") != E4_HOLDOUT_SCHEDULE_SHA256
            or _compact_json_sha256(schedule) != E4_HOLDOUT_SCHEDULE_SHA256):
        raise ValueError("E4 holdout schedule rows differ from the pinned 36-row assignment")
    expected_sequence = 1
    for row in schedule:
        if not isinstance(row, dict):
            raise ValueError("E4 holdout schedule row is not an object")
        profile = row.get("profile")
        role = row.get("role")
        frame = E4_HOLDOUT_PROFILE_FRAMES.get(profile)
        expected_id = (
            f"e4h-b{int(row.get('block', 0)):02d}-p{profile}-"
            f"{'on' if role == 'active' else 'off'}"
        ) if isinstance(profile, int) and not isinstance(profile, bool) else ""
        if (row.get("sequence") != expected_sequence
                or role not in {"active", "off"}
                or frame is None
                or row.get("capture_id") != expected_id
                or row.get("expected_frame_hex") != (frame if role == "active" else None)
                or not isinstance(row.get("pair_id"), str)
                or not isinstance(row.get("active_first"), bool)
                or not isinstance(row.get("pair_index_in_block"), int)):
            raise ValueError(f"invalid frozen E4 holdout row at sequence {expected_sequence}")
        expected_sequence += 1
    templates_path = _REPO_ROOT / E4_HOLDOUT_PLAN_RELATIVE_PATH.parent / "e4-prospective-templates.json"
    if plan.get("reference_template_sha256") != _canonical_text_sha256(
            templates_path.read_bytes()):
        raise ValueError("E4 holdout plan does not pin the adjacent frozen templates artifact")
    geometry = (plan.get("fixed_protocol") or {}).get("geometry") or {}
    if geometry.get("nearby_power_cable") != E4_HOLDOUT_NEARBY_POWER_CABLE:
        raise ValueError("E4 holdout plan lacks the fixed unmeasured nearby-power-cable covariate")
    return plan, digest


def e4_holdout_dry_run(plan_path: str | Path, synthesis_root: str | Path,
                       output_dir: str | Path) -> dict[str, Any]:
    """Return the validated row order without opening serial ports or creating files."""
    plan, plan_hash = load_e4_holdout_plan(plan_path)
    root = Path(synthesis_root).resolve()
    target = Path(output_dir)
    if not target.is_absolute():
        target = root / target
    resolved = target.resolve()
    try:
        relative = resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("E4 holdout output directory must stay inside synthesis root") from exc
    collisions: list[str] = []
    if resolved.exists():
        if not resolved.is_dir():
            collisions.append(relative.as_posix())
        else:
            collisions.extend(
                item.relative_to(root).as_posix() for item in resolved.iterdir()
            )
    return {
        "result": "DRY_RUN",
        "physical_operations": "NOT_RUN",
        "serial_accessed": False,
        "plan_sha256": plan_hash,
        "schedule_sha256": E4_HOLDOUT_SCHEDULE_SHA256,
        "row_count": len(plan["schedule"]),
        "capture_ids_in_order": [row["capture_id"] for row in plan["schedule"]],
        "output_directory": relative.as_posix(),
        "output_collisions": collisions,
    }


def _safe_holdout_output_dir(synthesis_root: Path, output_dir: str | Path) -> Path:
    root = synthesis_root.resolve()
    target = Path(output_dir)
    if not target.is_absolute():
        target = root / target
    resolved = target.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("E4 holdout output directory must stay inside synthesis root") from exc
    if resolved.exists():
        if not resolved.is_dir() or any(resolved.iterdir()):
            raise FileExistsError(f"refusing to use non-empty E4 holdout directory: {resolved}")
    else:
        resolved.mkdir(parents=True, exist_ok=False)
    return resolved


def _write_json(path: Path, value: dict[str, Any], *, exclusive: bool = False) -> str:
    encoded = (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    if exclusive:
        with path.open("xb") as stream:
            stream.write(encoded)
    else:
        path.write_bytes(encoded)
    return hashlib.sha256(encoded).hexdigest()


def _holdout_relative_path(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError as exc:
        raise ValueError(f"E4 evidence must stay inside synthesis root: {path}") from exc


def _holdout_file_ref(root: Path, path: Path) -> dict[str, str]:
    return {
        "path": _holdout_relative_path(root, path),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def _holdout_tx_is_off(info: dict[str, Any], *, original: bool = False) -> bool:
    expected_firmware = "sdr8266-tx-fixed-2412"
    expected_version = "0.1.18" if original else "0.1.16"
    return (
        info.get("chip") == "ESP8266EX"
        and info.get("firmware") == expected_firmware
        and info.get("version") == expected_version
        and info.get("radio") == "off"
        and info.get("tx_window_ms") == 0
        and _safe_shutdown(info)
    )


def _holdout_tx_status(info: dict[str, Any], created_utc: str | None = None) -> dict[str, Any]:
    return {
        "result": "PASS" if _holdout_tx_is_off(info) else "FAIL",
        "claim_class": "PHYSICAL",
        "device_alias": "Board B",
        "action": "status",
        "created_utc": created_utc or datetime.now(timezone.utc).isoformat(),
        "firmware": _public_info(info),
        "response": None,
        "radio_off_verified": _holdout_tx_is_off(info),
        "shutdown_checks_passed": _safe_shutdown(info),
        "tx_clock_readback_available": False,
        "scope": (
            "Board B INFO status only. TX-clock disable was issued; the firmware "
            "provides no readback for whether the clock is physically disabled."
        ),
    }


def _holdout_rawburst_info(ser: Any, timeout_s: float = 2.0) -> dict[str, Any]:
    ser.reset_input_buffer()
    for _attempt in range(3):
        ser.write(b"INFO?\n")
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            line = ser.readline()
            if not line.startswith(b"INFO "):
                continue
            try:
                info = json.loads(line[5:].decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if (info.get("firmware") != "sdr8266-rawburst"
                    or info.get("chip") != "ESP8266EX"):
                raise RuntimeError("Board C INFO did not identify the expected ESP8266 rawburst firmware")
            return info
    raise TimeoutError("Board C did not return a rawburst INFO? response")


def _holdout_rawburst_off(info: dict[str, Any]) -> bool:
    return (info.get("chip") == "ESP8266EX"
            and info.get("firmware") == "sdr8266-rawburst"
            and info.get("version") == "0.1.5"
            and info.get("serial_baud") == 460800
            and info.get("radio") == "off"
            and info.get("flash_bytes") == 4 * 1024 * 1024)


def _holdout_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _holdout_exception_detail(exc: Exception, ports: tuple[str | None, ...] = ()) -> dict[str, str]:
    return {
        "type": type(exc).__name__,
        "message": redact_device_error(exc, (port for port in ports if port)),
    }


def _e4_session_scaffold(plan: dict[str, Any], plan_hash: str) -> dict[str, Any]:
    planned_geometry = dict(plan["fixed_protocol"]["geometry"])
    # The route in the fixed plan is descriptive guidance; the per-session
    # route must be filled by an observer and remains unknown in this scaffold.
    planned_geometry["cable_route"] = None
    session = {
        "receiver_board": "Board A",
        "source_board": "Board B",
        "idle_board": "Board C",
        "identities_verified": None,
        "preflight_all_radios_off": None,
        "postrun_all_radios_off": None,
        "original_images_restored_and_read_back": None,
        "geometry": planned_geometry,
        "firmware": {
            "receiver": "sdr8266-rx-iqest 0.1.10",
            "source": "sdr8266-tx-fixed-2412 0.1.16",
            "idle_board_radio_off": None,
            **{field: None for field in E4_HOLDOUT_SESSION_IMAGE_FIELDS},
        },
        "preflight_receipt": None,
        "postrun_receipt": None,
        "receiver_install_receipt": None,
        "source_install_receipt": None,
    }
    return {
        "schema": "sdr8266-e4-holdout-session-scaffold-v1",
        "claim_class": "INCOMPLETE_SESSION_TEMPLATE",
        "result": "PENDING_EXTERNAL_PREFLIGHT_INSTALL_AND_RESTORATION_EVIDENCE",
        "replay_ready": False,
        "plan_sha256": plan_hash,
        "session": session,
        "instructions": (
            "Fill this session only from fresh identity, image readback, source-state, and restoration receipts. "
            "Do not replace nulls with assumptions; record the actual cable route and conditions."
        ),
    }


class E4HoldoutCaptureError(RuntimeError):
    """Stopped prospective E4 acquisition with its incomplete manifest retained."""

    def __init__(self, message: str, manifest_path: Path, manifest: dict[str, Any]):
        super().__init__(message)
        self.manifest_path = manifest_path
        self.manifest = manifest


def _holdout_info_status(info: dict[str, Any], alias: str, created_utc: str) -> dict[str, Any]:
    if alias == "Board B":
        return _holdout_tx_status(info, created_utc)
    return {
        "result": "PASS" if _holdout_rawburst_off(info) else "FAIL",
        "claim_class": "PHYSICAL",
        "device_alias": alias,
        "action": "status",
        "created_utc": created_utc,
        "firmware": {key: value for key, value in info.items()
                     if key not in {"chip_id", "flash_chip_id"}},
        "radio_off_verified": _holdout_rawburst_off(info),
        "scope": "Read-only INFO? identity/state probe; no RF operation was requested.",
    }


def _holdout_rx_profile_ok(info: dict[str, Any]) -> bool:
    return (info.get("chip") == "ESP8266EX"
            and info.get("firmware") == "sdr8266-rx-iqest"
            and info.get("version") == "0.1.10"
            and info.get("radio") == "off"
            and info.get("rx_gain_capture_profile") == RX_GAIN_PROFILE_FIXED
            and info.get("rx_gain_capture_rf") == 0
            and info.get("rx_gain_capture_vga") == 0
            and info.get("rx_pll_offset_units") == 0)


def _e4_active_capture(
    source_ser: Any,
    receiver_port: str,
    output_prefix: Path,
    planned: dict[str, Any],
    initial_info: dict[str, Any],
) -> dict[str, Any]:
    """Run one reviewed ASK profile using the same bounded RX-triggered TX path."""
    receipt_ports = (receiver_port, getattr(source_ser, "port", None))
    profile_id = int(planned["profile"])
    expected_frame = get_ask_frame_profile(profile_id)
    tx_profile = _select_ask_frame_tx_profile(initial_info, profile_id, expected_frame)
    frame_modulation = tx_profile["frame_modulation"]
    source_control: dict[str, Any] = {
        "device_alias": "Board B",
        "firmware": None,
        "arm_command_sent": False,
        "arm_command": None,
        "arm_response": None,
        "start_command_sent": False,
        "start_command": tx_profile["start_command"].decode("ascii").strip(),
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
            "mode": "fixed two-level ASK using the internal 2412 MHz test tone",
            "frame_modulation": "ASK",
            "ask_mark": 32,
            "ask_space": 63,
            "tone_gate": "enabled for both symbols",
            "space_is_attenuated_carrier": True,
            "frame_profile_id": profile_id,
            "frame_profile_name": ASK_FRAME_PROFILE_NAMES[profile_id],
            "frame_hex": expected_frame.hex(),
            "symbol_rate_bps": SYMBOL_RATE_BPS,
            "symbol_duration_s": FRAME_DURATION_S / 40,
            "frame_duration_s": FRAME_DURATION_S,
            "hard_gate_deadline_ms": 1400,
            "maximum_symbol_lateness_us": 500,
            "absolute_rf_power_measured": False,
            "receiver_sample_count": 4096,
            "receiver_window_k": 11,
            "source_start_delay_after_rx_capture_request_s": _ASK_RX_START_DELAY_S,
            "receiver_decimation": 16,
            "receiver_low_if_hz": None,
            "receiver_low_if_cic_decimation": None,
            "receiver_sampling_method": "rom-iq-est-window-mean",
            "capture_rx_iq_moment_registers": False,
            "receiver_gain_profile": RX_GAIN_PROFILE_FIXED,
            "receiver_pll_offset_units": 0,
            "receiver_pll_offset_hz_requested": 0.0,
            "source_pll_offset_units": 0,
            "source_pll_offset_hz_requested": 0.0,
        },
    }
    command_trace: list[str] = []
    active_receipt: dict[str, Any] | None = None
    capture_error: Exception | None = None
    tx_start_command_sent_monotonic_s: float | None = None
    tx_start_verified_monotonic_s: float | None = None
    source_control.update({
        "host_start_command_to_ack_elapsed_s": None,
        "host_start_ack_to_stop_line_elapsed_s": None,
        "host_natural_stop_wait_timeout_s": None,
        "host_natural_stop_wait_elapsed_s": None,
    })

    def start_source_after_rx_request() -> None:
        nonlocal tx_start_command_sent_monotonic_s, tx_start_verified_monotonic_s
        time.sleep(_ASK_RX_START_DELAY_S)
        info = _read_tx_info(source_ser)
        if not _holdout_tx_is_off(info):
            raise RuntimeError("Board B TX INFO was not positively radio-off before arm")
        source_control["firmware"] = _public_info(info)
        source_ser.reset_input_buffer()
        source_control["arm_command_sent"] = True
        source_control["arm_command"] = _ARM_COMMAND.decode("ascii").strip()
        command_trace.append(source_control["arm_command"])
        source_ser.write(_ARM_COMMAND)
        arm = _read_line(source_ser, 3.0, "TX_ARMED ")
        source_control["arm_response"] = arm
        if arm != _ARM_ACK:
            raise RuntimeError(f"TX arm was not verified: {arm!r}")
        source_control["start_command_sent"] = True
        command_trace.append(source_control["start_command"])
        tx_start_command_sent_monotonic_s = time.monotonic()
        source_ser.write(tx_profile["start_command"])
        start = _read_line(source_ser, 2.0, "TX_STARTING ")
        source_control["start_response"] = start
        if not (start.startswith(tx_profile["start_prefix"])
                and start.endswith(" measured_rf_power=false")):
            raise RuntimeError(f"fixed ASK frame start was not verified: {start!r}")
        source_control["start_verified"] = True
        tx_start_verified_monotonic_s = time.monotonic()
        source_control["host_start_command_to_ack_elapsed_s"] = max(
            0.0, tx_start_verified_monotonic_s - tx_start_command_sent_monotonic_s,
        )

    try:
        active_receipt = capture_rx(
            receiver_port, "Board A", channel=1, sample_count=4096, window_k=11,
            owned_source_label=(
                f"Board B fixed 2412 MHz ASK profile {profile_id} frame {expected_frame.hex()}; "
                "40 bits at 33.3333 bit/s; one 1.2 s bounded frame; owner-authorized 2.4 GHz ISM experiment"
            ),
            output_prefix=output_prefix, timeout_s=8.0, prepare_receiver=True,
            after_capture_request=start_source_after_rx_request,
            decimation=16, gain_profile=RX_GAIN_PROFILE_FIXED,
            pll_offset_units=0, capture_moments=False,
        )
    except Exception as exc:
        capture_error = exc
    finally:
        if source_control["arm_command_sent"]:
            try:
                natural_stop, wait_timeout_s, wait_elapsed_s = _read_e4_natural_stop(
                    source_ser,
                    tx_start_verified_monotonic_s=tx_start_verified_monotonic_s,
                    tx_start_command_sent_monotonic_s=tx_start_command_sent_monotonic_s,
                )
                source_control["host_natural_stop_wait_timeout_s"] = wait_timeout_s
                source_control["host_natural_stop_wait_elapsed_s"] = wait_elapsed_s
                if (tx_start_verified_monotonic_s is not None
                        and natural_stop.startswith("TX_STOPPED ")):
                    source_control["host_start_ack_to_stop_line_elapsed_s"] = max(
                        0.0, time.monotonic() - tx_start_verified_monotonic_s,
                    )
                source_control["frame_stop_response"] = natural_stop
                command_trace.append("RX " + natural_stop)
                source_control["frame_complete_verified"] = _frame_completion_passed(
                    natural_stop, tx_profile["frame_tx_mode"],
                    tx_profile["completion_profile_id"],
                )
                natural_shutdown = _shutdown_fields_passed(natural_stop)
                if not natural_shutdown or not source_control["frame_complete_verified"]:
                    source_control["estop_command_sent"] = True
                    command_trace.append("TX ESTOP")
                    source_ser.reset_input_buffer()
                    source_ser.write(_ESTOP_COMMAND)
                    source_control["estop_response"] = _read_line(
                        source_ser, 2.0, "TX_STOPPED ",
                    )
                final_info = _read_tx_info(source_ser)
                source_control["final_info"] = _public_info(final_info)
                source_control["stop_verified"] = (
                    (natural_shutdown or _shutdown_response_passed(
                        source_control["estop_response"] or ""))
                    and _holdout_tx_is_off(final_info)
                )
                source_control["safe_off_verified"] = _holdout_tx_is_off(final_info)
            except Exception as stop_error:
                source_control["stop_failure"] = _holdout_exception_detail(stop_error, receipt_ports)
                # A missing or malformed stop receipt always triggers an ESTOP attempt,
                # even if the natural-stop read itself failed before returning a line.
                if not source_control["estop_command_sent"]:
                    source_control["estop_command_sent"] = True
                    command_trace.append("TX ESTOP")
                    try:
                        source_ser.reset_input_buffer()
                        source_ser.write(_ESTOP_COMMAND)
                        source_control["estop_response"] = _read_line(
                            source_ser, 2.0, "TX_STOPPED ",
                        )
                    except Exception as estop_error:
                        source_control["estop_failure"] = _holdout_exception_detail(estop_error, receipt_ports)
                try:
                    final_info = _read_tx_info(source_ser)
                    source_control["final_info"] = _public_info(final_info)
                    source_control["safe_off_verified"] = _holdout_tx_is_off(final_info)
                    source_control["stop_verified"] = (
                        _shutdown_response_passed(source_control.get("estop_response") or "")
                        and source_control["safe_off_verified"]
                    )
                except Exception as info_error:
                    source_control["final_info_failure"] = _holdout_exception_detail(info_error, receipt_ports)
                    source_control["safe_off_verified"] = False
                    source_control["stop_verified"] = False
        else:
            try:
                final_info = _read_tx_info(source_ser)
                source_control["final_info"] = _public_info(final_info)
                source_control["safe_off_verified"] = _holdout_tx_is_off(final_info)
                source_control["stop_verified"] = source_control["safe_off_verified"]
            except Exception as info_error:
                source_control["final_info_failure"] = _holdout_exception_detail(info_error, receipt_ports)
                source_control["safe_off_verified"] = False
                source_control["stop_verified"] = False

    if active_receipt is not None:
        active_receipt["transmission_control"] = source_control
        active_receipt["transmitter_state_verified_off"] = bool(
            source_control.get("safe_off_verified")
        )
        active_receipt["e4_holdout"] = {
            key: planned[key] for key in (
                "sequence", "capture_id", "block", "pair_index_in_block", "pair_id",
                "profile", "role", "active_first",
            )
        }
        _write_json(append_suffix(output_prefix, ".capture.json"), active_receipt)
    failure = None
    if capture_error is not None:
        capture_detail = _holdout_exception_detail(capture_error, receipt_ports)
        failure = f"receiver capture failed: {capture_detail['type']}: {capture_detail['message']}"
    elif active_receipt is None:
        failure = "receiver capture returned no receipt"
    elif active_receipt.get("result") != "PASS":
        failure = "receiver capture integrity did not pass"
    elif not source_control.get("start_verified"):
        failure = "source start was not verified"
    elif not source_control.get("frame_complete_verified"):
        failure = "source frame completion receipt did not pass"
    elif not source_control.get("stop_verified"):
        failure = "source stop and final radio-off readback did not pass"
    elif source_control.get("estop_command_sent"):
        failure = "natural frame-stop receipt required ESTOP recovery"
    return {
        "capture": active_receipt,
        "control": source_control,
        "command_trace": command_trace,
        "post_info": source_control.get("final_info"),
        "failure": failure,
    }


def _read_e4_natural_stop(
    source_ser: Any,
    *,
    tx_start_verified_monotonic_s: float | None,
    tx_start_command_sent_monotonic_s: float | None,
) -> tuple[str, float, float]:
    """Wait through the TX hard gate plus bounded UART slack for frame completion.

    RX transfer may finish before the 1.2 s frame. Anchor the wait to the
    verified start acknowledgment (or, if that was malformed/missing, the
    command-write time) so an early receiver return cannot trigger an
    unnecessary ESTOP. If no START was sent, retain the short armed-state
    cleanup window. At least one short read is made when the deadline has
    already passed to collect a stop line buffered at the UART boundary.
    """
    now = time.monotonic()
    start_reference = (tx_start_verified_monotonic_s
                       if tx_start_verified_monotonic_s is not None
                       else tx_start_command_sent_monotonic_s)
    if start_reference is None:
        wait_timeout_s = _E4_TX_ARMED_STOP_TIMEOUT_S
        stop_wait_deadline = now + wait_timeout_s
    else:
        hard_stop_deadline = (start_reference + _E4_TX_HARD_GATE_DEADLINE_S
                              + _E4_TX_STOP_UART_MARGIN_S)
        # Keep one additional short read window after the bounded hard-gate /
        # UART deadline, even when capture returns after that deadline.
        stop_wait_deadline = max(now, hard_stop_deadline) + _E4_TX_STOP_MIN_READ_WINDOW_S
        wait_timeout_s = stop_wait_deadline - now

    # The serial object is opened with a 250 ms timeout. Narrow each blocking
    # readline as the deadline approaches so the bounded wait cannot overshoot
    # by that full serial timeout. Fakes or alternate transports without a
    # timeout attribute still use this monotonic deadline.
    has_timeout = hasattr(source_ser, "timeout")
    original_timeout = getattr(source_ser, "timeout", None)
    started = time.monotonic()
    last = ""
    try:
        while time.monotonic() < stop_wait_deadline:
            remaining_s = max(0.0, stop_wait_deadline - time.monotonic())
            if has_timeout:
                if original_timeout is None or float(original_timeout) <= 0:
                    source_ser.timeout = remaining_s
                else:
                    source_ser.timeout = min(float(original_timeout), remaining_s)
            last = source_ser.readline().decode("ascii", errors="replace").strip()
            if last.startswith("TX_STOPPED ") or last.startswith("ERR "):
                break
    finally:
        if has_timeout:
            source_ser.timeout = original_timeout
    elapsed = max(0.0, time.monotonic() - started)
    return last, wait_timeout_s, elapsed


def _e4_row_source_state(
    planned: dict[str, Any],
    pre_info: dict[str, Any],
    post_info: dict[str, Any] | None,
    *,
    control: dict[str, Any] | None = None,
    command_trace: list[str] | None = None,
) -> dict[str, Any]:
    role = planned["role"]
    active = role == "active"
    if active:
        control = control or {}
        trace = list(command_trace or [])
        state = {
            "schema": "sdr8266-e4-holdout-row-source-state-v1",
            "claim_class": "PHYSICAL",
            "result": "PASS" if (
                post_info is not None and _holdout_tx_is_off(post_info)
                and control.get("start_verified") is True
                and control.get("frame_complete_verified") is True
                and control.get("stop_verified") is True
                and control.get("estop_command_sent") is not True
            ) else "FAIL",
            "device_alias": "Board B",
            "capture_id": planned["capture_id"],
            "sequence": planned["sequence"],
            "role": role,
            "phase": "post_active",
            "created_utc": _holdout_timestamp(),
            "pre_info": _holdout_tx_status(pre_info),
            "post_info": _holdout_tx_status(post_info) if post_info is not None else None,
            "command_trace": trace,
            "tx_start_count": sum(
                1 for command in trace if command.upper().startswith("TX START ")
            ),
            "start_command_sent": control.get("start_command_sent") is True,
            "start_verified": control.get("start_verified") is True,
            "frame_complete_verified": control.get("frame_complete_verified") is True,
            "stop_verified": control.get("stop_verified") is True,
            "estop_command_sent": control.get("estop_command_sent") is True,
            "frame_profile_id": planned["profile"],
            "frame_hex": planned["expected_frame_hex"],
        }
    else:
        state = {
            "schema": "sdr8266-e4-holdout-row-source-state-v1",
            "claim_class": "PHYSICAL",
            "result": "PASS" if (
                post_info is not None and _holdout_tx_is_off(post_info)
            ) else "FAIL",
            "device_alias": "Board B",
            "capture_id": planned["capture_id"],
            "sequence": planned["sequence"],
            "role": role,
            "phase": "off_capture",
            "created_utc": _holdout_timestamp(),
            "pre_info": _holdout_tx_status(pre_info),
            "post_info": _holdout_tx_status(post_info) if post_info is not None else None,
            "command_trace": list(command_trace or ["INFO", "INFO"]),
            "tx_start_count": 0,
            "start_command_sent": False,
            "start_verified": False,
            "frame_complete_verified": False,
            "stop_verified": bool(post_info is not None and _holdout_tx_is_off(post_info)),
            "estop_command_sent": False,
            "frame_profile_id": None,
            "frame_hex": None,
        }
    return state


def _e4_capture_prefix_fields(row: dict[str, Any]) -> dict[str, Any]:
    return {key: row[key] for key in (
        "capture_id", "sequence", "block", "pair_index_in_block", "pair_id",
        "profile", "role", "active_first", "expected_frame_hex",
    )}


def _e4_runtime_holdout_status(rx_port: str, source_port: str, idle_port: str,
                              idle_baud: int) -> dict[str, Any]:
    rx_info = identify_rx(rx_port)
    if not _holdout_rx_profile_ok(rx_info):
        raise RuntimeError("Board A must identify as radio-off RX 0.1.10 with the fixed 0/0 gain profile")
    validate_candidate(source_port)
    validate_candidate(idle_port)
    with _connect(source_port, DEFAULT_BAUD, timeout=0.25) as source_ser:
        tx_info = _read_tx_info(source_ser)
    if not _holdout_tx_is_off(tx_info):
        raise RuntimeError("Board B must identify as TX 0.1.16 with all firmware-off checks passing")
    with _connect(idle_port, idle_baud, timeout=0.25) as idle_ser:
        idle_info = _holdout_rawburst_info(idle_ser)
    if not _holdout_rawburst_off(idle_info):
        raise RuntimeError("Board C must identify as rawburst 0.1.5 with radio off")
    return {
        "created_utc": _holdout_timestamp(),
        "receiver": {key: value for key, value in rx_info.items()
                     if key not in {"chip_id", "flash_chip_id"}},
        "source_status": _holdout_tx_status(tx_info),
        "idle_board": _holdout_info_status(idle_info, "Board C", _holdout_timestamp()),
        "all_radios_off_verified": True,
        "scope": "Read-only identity/status preflight; no firmware write or RF stimulus.",
    }


def _load_e4_preflight_proof(
    session_path: str | Path | None, synthesis_root: Path, plan_hash: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if session_path is None:
        raise ValueError("capture requires --session with plan-bound preflight and image readback receipts")
    try:
        document = json.loads(Path(session_path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("capture preflight session JSON is missing or invalid") from exc
    if (not isinstance(document, dict)
            or document.get("schema") != "sdr8266-e4-holdout-session-v1"
            or document.get("claim_class") != "PHYSICAL"
            or document.get("result") != "PASS"
            or str(document.get("plan_sha256", "")).lower() != plan_hash.lower()
            or not isinstance(document.get("session"), dict)):
        raise ValueError("capture requires a PASS sdr8266-e4-holdout-session-v1 bound to the frozen plan")
    session = document["session"]
    snapshot, _preflight_time = _validate_holdout_preflight_session(
        session, synthesis_root, plan_hash,
    )
    proof = {
        "schema": "sdr8266-e4-holdout-capture-preflight-proof-v1",
        "claim_class": "PHYSICAL",
        "result": "PASS",
        "plan_sha256": plan_hash,
        "session_snapshot_sha256": _compact_json_sha256(snapshot),
        "session_snapshot": snapshot,
    }
    return session, proof


def capture_e4_holdout_schedule(
    plan_path: str | Path,
    synthesis_root: str | Path,
    output_dir: str | Path,
    receiver_port: str,
    source_port: str,
    idle_port: str,
    session_path: str | Path | None,
    idle_baud: int = 460800,
) -> dict[str, Any]:
    """Capture exactly the frozen E4 schedule; never flashes or restores firmware."""
    plan, plan_hash = load_e4_holdout_plan(plan_path)
    receipt_ports = (receiver_port, source_port, idle_port)
    if len({receiver_port.casefold(), source_port.casefold(), idle_port.casefold()}) != 3:
        raise ValueError("Board A, Board B and Board C must use three distinct enumerated ports")
    if idle_baud != 460800:
        raise ValueError("Board C must use the pinned rawburst 0.1.5 / 460800-baud profile")
    root = Path(synthesis_root).resolve()
    _preflight_session, preflight_proof = _load_e4_preflight_proof(
        session_path, root, plan_hash,
    )
    destination = _safe_holdout_output_dir(root, output_dir)
    manifest_path = destination / "capture-manifest.incomplete.json"
    scaffold_path = destination / "session-scaffold.json"
    scaffold = _e4_session_scaffold(plan, plan_hash)
    _write_json(scaffold_path, scaffold, exclusive=True)
    initial_utc = _holdout_timestamp()
    manifest: dict[str, Any] = {
        "schema": "sdr8266-e4-prospective-holdout-capture-incomplete-v1",
        "claim_class": "PHYSICAL",
        "result": "CAPTURE_IN_PROGRESS",
        "replay_ready": False,
        "physical_operations": "CAPTURE_ONLY; no image installation or restoration performed",
        "created_utc": initial_utc,
        "plan_path": _evidence_path(Path(plan_path)),
        "plan_sha256": plan_hash,
        "schedule_sha256": E4_HOLDOUT_SCHEDULE_SHA256,
        "preflight_proof": preflight_proof,
        "session_scaffold": _holdout_file_ref(root, scaffold_path),
        "runtime_preflight": None,
        "runtime_postrun": None,
        "records": [],
        "completed_rows": 0,
        "planned_rows": len(plan["schedule"]),
        "failure": None,
    }
    _write_json(manifest_path, manifest, exclusive=True)

    source_ser = None
    idle_ser = None
    current_row: dict[str, Any] | None = None
    failure: dict[str, str] | None = None
    runtime_postrun: dict[str, Any] = {}
    try:
        validate_candidate(receiver_port)
        validate_candidate(source_port)
        validate_candidate(idle_port)
        rx_info = identify_rx(receiver_port)
        if not _holdout_rx_profile_ok(rx_info):
            raise RuntimeError("Board A must identify as radio-off RX 0.1.10 with fixed RF/VGA 0/0")

        with _connect(source_port, DEFAULT_BAUD, timeout=0.25) as opened_source, \
             _connect(idle_port, idle_baud, timeout=0.25) as opened_idle:
            source_ser = opened_source
            idle_ser = opened_idle
            initial_tx_info = _read_tx_info(source_ser)
            _require_current_tx_profile(initial_tx_info)
            if ((initial_tx_info.get("firmware"), initial_tx_info.get("version"))
                    != ("sdr8266-tx-fixed-2412", "0.1.16")
                    or "fixed-ask-frame-profiles-0-1-2" not in
                    set(str(initial_tx_info.get("capabilities", "")).split(","))
                    or not _holdout_tx_is_off(initial_tx_info)):
                raise RuntimeError("Board B must positively identify as safe-off TX 0.1.16 with all three ASK profiles")
            initial_idle_info = _holdout_rawburst_info(idle_ser)
            if not _holdout_rawburst_off(initial_idle_info):
                raise RuntimeError("Board C must positively identify as rawburst 0.1.5 with radio off")
            manifest["runtime_preflight"] = {
                "created_utc": _holdout_timestamp(),
                "receiver": {key: value for key, value in rx_info.items()
                             if key not in {"chip_id", "flash_chip_id"}},
                "source_status": _holdout_tx_status(initial_tx_info),
                "idle_board": _holdout_info_status(
                    initial_idle_info, "Board C", _holdout_timestamp(),
                ),
                "all_radios_off_verified": True,
            }
            _write_json(manifest_path, manifest)

            for planned in plan["schedule"]:
                current_row = planned
                row_started_utc = _holdout_timestamp()
                idle_pre = _holdout_rawburst_info(idle_ser)
                if not _holdout_rawburst_off(idle_pre):
                    raise RuntimeError(f"Board C radio-off check failed before {planned['capture_id']}")
                pre_info = _read_tx_info(source_ser)
                if not _holdout_tx_is_off(pre_info):
                    raise RuntimeError(f"Board B radio-off check failed before {planned['capture_id']}")
                prefix = destination / planned["capture_id"]
                row_failure: str | None = None
                control: dict[str, Any] | None = None
                command_trace = ["INFO"]
                if planned["role"] == "active":
                    active = _e4_active_capture(
                        source_ser, receiver_port, prefix, planned, pre_info,
                    )
                    capture = active["capture"]
                    control = active["control"]
                    command_trace.extend(active["command_trace"])
                    row_failure = active["failure"]
                    try:
                        post_info = _read_tx_info(source_ser)
                        command_trace.append("INFO")
                    except Exception as exc:
                        post_info = None
                        detail = _holdout_exception_detail(exc, receipt_ports)
                        row_failure = row_failure or f"post-active INFO failed: {detail['type']}: {detail['message']}"
                    if post_info is not None and not _holdout_tx_is_off(post_info):
                        row_failure = row_failure or "post-active TX INFO was not positively radio-off"
                else:
                    capture = None
                    capture_error: Exception | None = None
                    try:
                        capture = capture_rx(
                            receiver_port, "Board A", channel=1, sample_count=4096,
                            window_k=11,
                            owned_source_label=(
                                "Board B TX 0.1.16 freshly verified radio-off; matched source-off E4 row; "
                                "no TX ARM or START command is issued"
                            ),
                            output_prefix=prefix, timeout_s=8.0,
                            prepare_receiver=True, decimation=16,
                            gain_profile=RX_GAIN_PROFILE_FIXED, pll_offset_units=0,
                            capture_moments=False,
                        )
                    except Exception as exc:
                        capture_error = exc
                        detail = _holdout_exception_detail(exc, receipt_ports)
                        row_failure = f"source-off RX capture failed: {detail['type']}: {detail['message']}"
                    try:
                        post_info = _read_tx_info(source_ser)
                        command_trace.append("INFO")
                    except Exception as exc:
                        post_info = None
                        detail = _holdout_exception_detail(exc, receipt_ports)
                        row_failure = row_failure or f"post-off-capture TX INFO failed: {detail['type']}: {detail['message']}"
                    if post_info is not None and not _holdout_tx_is_off(post_info):
                        row_failure = row_failure or "Board B was not positively radio-off after source-off capture"
                    if capture is not None and capture.get("result") != "PASS":
                        row_failure = row_failure or "source-off RX capture integrity did not pass"

                idle_post = _holdout_rawburst_info(idle_ser)
                if not _holdout_rawburst_off(idle_post):
                    row_failure = row_failure or f"Board C radio-off check failed after {planned['capture_id']}"
                if post_info is None:
                    post_status = None
                else:
                    post_status = _holdout_tx_status(post_info)

                row_state = _e4_row_source_state(
                    planned, pre_info, post_info, control=control,
                    command_trace=command_trace,
                )
                if row_failure:
                    row_state["result"] = "FAIL"
                    if capture is not None:
                        capture["result"] = "FAIL"
                if capture is not None:
                    capture["transmission_control"] = control
                    capture["transmitter_state_verified_off"] = bool(
                        post_info is not None and _holdout_tx_is_off(post_info)
                    )
                    capture["e4_holdout"] = _e4_capture_prefix_fields(planned)
                    capture["receipt_file"] = _holdout_relative_path(
                        root, append_suffix(prefix, ".capture.json"),
                    )
                    _write_json(append_suffix(prefix, ".capture.json"), capture)

                row_extra = {
                    "idle_board_pre_info": _holdout_info_status(
                        idle_pre, "Board C", row_started_utc,
                    ),
                    "idle_board_post_info": _holdout_info_status(
                        idle_post, "Board C", _holdout_timestamp(),
                    ),
                }
                record: dict[str, Any] | None = None
                if capture is not None and post_info is not None:
                    state_path = prefix.with_name(prefix.name + ".source-state.json")
                    binding_path = prefix.with_name(prefix.name + ".capture-binding.json")
                    _write_json(state_path, row_state, exclusive=True)
                    raw_path = append_suffix(prefix, ".e4u32")
                    sidecar_path = append_suffix(prefix, ".capture.json")
                    e4 = capture.get("e4_series") or {}
                    metadata_path = prefix.with_name(str(e4.get("metadata_file", "")))
                    if not metadata_path.is_file() or not raw_path.is_file() or not sidecar_path.is_file():
                        row_failure = row_failure or "capture artifacts are incomplete after RX capture"
                    else:
                        record = {
                            **_e4_capture_prefix_fields(planned),
                            **row_extra,
                            "raw": _holdout_file_ref(root, raw_path),
                            "sidecar": _holdout_file_ref(root, sidecar_path),
                            "metadata": _holdout_file_ref(root, metadata_path),
                            "source_state": _holdout_file_ref(root, state_path),
                        }
                        binding = {
                            "schema": "sdr8266-e4-prospective-capture-binding-v1",
                            "claim_class": "PHYSICAL",
                            "plan_sha256": plan_hash,
                            **_e4_capture_prefix_fields(planned),
                            "receiver_alias": "Board A",
                            "source_alias": "Board B",
                            "started_utc": row_started_utc,
                            "completed_utc": _holdout_timestamp(),
                            "raw": record["raw"],
                            "sidecar": record["sidecar"],
                            "metadata": record["metadata"],
                            "source_state": record["source_state"],
                        }
                        _write_json(binding_path, binding, exclusive=True)
                        record["binding"] = _holdout_file_ref(root, binding_path)

                if record is not None:
                    manifest["records"].append(record)
                    manifest["completed_rows"] = len(manifest["records"])
                if row_failure:
                    manifest["failure"] = {
                        "sequence": planned["sequence"],
                        "capture_id": planned["capture_id"],
                        "message": row_failure,
                    }
                    raise RuntimeError(row_failure)
                _write_json(manifest_path, manifest)

            final_tx_info = _read_tx_info(source_ser)
            final_idle_info = _holdout_rawburst_info(idle_ser)
            runtime_postrun.update({
                "source_status": _holdout_tx_status(final_tx_info),
                "idle_board": _holdout_info_status(
                    final_idle_info, "Board C", _holdout_timestamp(),
                ),
                "source_radio_off_verified": _holdout_tx_is_off(final_tx_info),
                "idle_board_radio_off_verified": _holdout_rawburst_off(final_idle_info),
            })
            if not runtime_postrun["source_radio_off_verified"]:
                raise RuntimeError("Board B final TX INFO was not positively radio-off")
            if not runtime_postrun["idle_board_radio_off_verified"]:
                raise RuntimeError("Board C final INFO? was not radio-off")
    except Exception as exc:
        failure = _holdout_exception_detail(exc, receipt_ports)
        if current_row is not None and manifest.get("failure") is None:
            manifest["failure"] = {
                "sequence": current_row.get("sequence"),
                "capture_id": current_row.get("capture_id"),
                "message": failure["message"],
            }
    finally:
        # Reopen for status only after capture handles have closed. If the status
        # path reports unsafe state, issue the existing ESTOP-only helper once.
        try:
            final_tx_status = operate_tx_fixture(source_port, "Board B", "status")
        except Exception as status_error:
            runtime_postrun["source_status_failure"] = _holdout_exception_detail(
                status_error, receipt_ports,
            )
            try:
                final_tx_status = operate_tx_fixture(source_port, "Board B", "estop")
                runtime_postrun["source_estop_recovery"] = final_tx_status
            except Exception as estop_error:
                final_tx_status = None
                runtime_postrun["source_estop_failure"] = _holdout_exception_detail(
                    estop_error, receipt_ports,
                )
        if final_tx_status is not None:
            runtime_postrun["source_status_receipt"] = final_tx_status
            runtime_postrun["source_radio_off_verified"] = (
                final_tx_status.get("result") == "PASS"
                and final_tx_status.get("radio_off_verified") is True
                and _holdout_tx_is_off(final_tx_status.get("firmware", {}))
            )
        try:
            with _connect(idle_port, idle_baud, timeout=0.25) as final_idle_ser:
                final_idle_info = _holdout_rawburst_info(final_idle_ser)
            runtime_postrun["idle_board_status"] = _holdout_info_status(
                final_idle_info, "Board C", _holdout_timestamp(),
            )
            runtime_postrun["idle_board_radio_off_verified"] = _holdout_rawburst_off(final_idle_info)
        except Exception as idle_error:
            runtime_postrun["idle_board_radio_off_verified"] = False
            runtime_postrun["idle_board_status_failure"] = _holdout_exception_detail(
                idle_error, receipt_ports,
            )
        try:
            disarm_receipt = disarm_rx(receiver_port)
            runtime_postrun["receiver_disarm"] = disarm_receipt
            runtime_postrun["receiver_radio_off_verified"] = (
                disarm_receipt.get("result") == "PASS"
                and disarm_receipt.get("sdk_opmode_readback") == "off"
                and disarm_receipt.get("firmware", {}).get("radio") == "off"
            )
        except Exception as exc:
            runtime_postrun["receiver_radio_off_verified"] = False
            runtime_postrun["receiver_disarm_failure"] = _holdout_exception_detail(
                exc, receipt_ports,
            )
        manifest["runtime_postrun"] = runtime_postrun
        manifest["capture_completed_utc"] = _holdout_timestamp()
        if failure is None and manifest["completed_rows"] == len(plan["schedule"]):
            manifest["result"] = "CAPTURE_COMPLETE_RESTORATION_PENDING"
            manifest["capture_complete"] = True
        else:
            manifest["result"] = "FAIL"
            manifest["capture_complete"] = False
            if failure is not None:
                manifest["failure"] = manifest.get("failure") or failure
        manifest["replay_ready"] = False
        manifest["restoration_status"] = "PENDING_EXTERNAL_RESTORE_AND_READBACK"
        manifest["runtime_postrun"]["all_radios_off_verified"] = bool(
            manifest["runtime_postrun"].get("receiver_radio_off_verified")
            and manifest["runtime_postrun"].get("source_radio_off_verified")
            and manifest["runtime_postrun"].get("idle_board_radio_off_verified")
        )
        if not manifest["runtime_postrun"]["all_radios_off_verified"] and failure is None:
            failure = {
                "type": "RuntimeError",
                "message": "not all receiver/source/idle radio-off states were positively verified",
            }
            manifest["result"] = "FAIL"
            manifest["capture_complete"] = False
            manifest["failure"] = {
                **failure,
            }
        _write_json(manifest_path, manifest)

    if manifest["result"] == "FAIL":
        raise E4HoldoutCaptureError(
            f"E4 holdout stopped; inspect incomplete receipt {manifest_path}",
            manifest_path, manifest,
        ) from None
    manifest["manifest_file"] = _holdout_relative_path(root, manifest_path)
    return manifest


def _resolve_holdout_ref(root: Path, reference: dict[str, Any], label: str) -> Path:
    if not isinstance(reference, dict):
        raise ValueError(f"{label} reference must be an object")
    relative = reference.get("path")
    digest = reference.get("sha256")
    if (not isinstance(relative, str) or not relative or Path(relative).is_absolute()
            or re.match(r"^[a-zA-Z]:", relative)
            or any(part in {"", ".", ".."} for part in relative.replace("\\", "/").split("/"))
            or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest, re.I)):
        raise ValueError(f"{label} reference has an unsafe path or invalid SHA-256")
    base = root.resolve()
    path = (base / Path(relative.replace("/", os.sep))).resolve()
    try:
        path.relative_to(base)
    except ValueError as exc:
        raise ValueError(f"{label} path escapes synthesis root") from exc
    if not path.is_file():
        raise FileNotFoundError(f"{label} is missing: {relative}")
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual.lower() != digest.lower():
        raise ValueError(f"{label} SHA-256 mismatch: {relative}")
    return path


def _read_holdout_ref_json(root: Path, reference: dict[str, Any], label: str) -> tuple[dict[str, Any], Path]:
    path = _resolve_holdout_ref(root, reference, label)
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} is not valid JSON") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} JSON root must be an object")
    return value, path


def _datetime_from_receipt(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{label} timestamp is missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} timestamp is invalid") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{label} timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def _validate_original_tx_status(value: Any, label: str) -> dict[str, Any]:
    return _validate_holdout_tx_status(value, label, original=True)


def _validate_holdout_tx_status(
    value: Any, label: str, *, original: bool = False,
) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} is missing its TX STATUS wrapper")
    info = value.get("firmware")
    if (value.get("result") != "PASS" or value.get("claim_class") != "PHYSICAL"
            or value.get("device_alias") != "Board B"
            or value.get("action") != "status"
            or value.get("radio_off_verified") is not True
            or value.get("shutdown_checks_passed") is not True
            or value.get("tx_clock_readback_available") is not False
            or not isinstance(info, dict)
            or not _holdout_tx_is_off(info, original=original)):
        version = "0.1.18" if original else "0.1.16"
        raise ValueError(f"{label} does not prove Board B TX {version} firmware-reported off state")
    return info


def _validate_holdout_state_receipt(
    root: Path, reference: dict[str, Any], phase: str, plan_hash: str,
) -> tuple[dict[str, Any], datetime]:
    receipt, _path = _read_holdout_ref_json(root, reference, f"{phase} state receipt")
    created = _datetime_from_receipt(receipt.get("created_utc"), f"{phase} receipt")
    if (receipt.get("schema") != "sdr8266-e4-holdout-device-state-v1"
            or receipt.get("claim_class") != "PHYSICAL"
            or receipt.get("result") != "PASS"
            or receipt.get("phase") != phase
            or str(receipt.get("plan_sha256", "")).lower() != plan_hash.lower()
            or not isinstance(receipt.get("boards"), dict)):
        raise ValueError(f"{phase} receipt does not match the E4 device-state schema")
    for alias, restore in E4_HOLDOUT_RESTORE_PROFILES.items():
        board = receipt["boards"].get(alias)
        if (not isinstance(board, dict) or board.get("device_alias") != alias
                or board.get("chip") != "ESP8266EX"
                or board.get("flash_bytes") != 4 * 1024 * 1024
                or board.get("firmware") != restore["firmware"]
                or board.get("version") != restore["version"]
                or board.get("radio") != "off"
                or str(board.get("app_image_sha256", "")).lower() != restore["image_sha256"]):
            raise ValueError(f"{phase} receipt does not verify restored original profile for {alias}")
        if alias == "Board B":
            _validate_original_tx_status(board.get("tx_status"), f"{phase} Board B")
    return receipt, created


def _validate_holdout_install_receipt(
    root: Path, reference: dict[str, Any], plan_hash: str, *,
    alias: str, firmware: str, version: str, target_hash: str, original_hash: str,
) -> None:
    receipt, _path = _read_holdout_ref_json(root, reference, f"{alias} install receipt")
    if (receipt.get("schema") != "sdr8266-e4-holdout-install-v1"
            or receipt.get("claim_class") != "PHYSICAL"
            or receipt.get("result") != "PASS"
            or str(receipt.get("plan_sha256", "")).lower() != plan_hash.lower()
            or receipt.get("device_alias") != alias
            or receipt.get("chip") != "ESP8266EX"
            or receipt.get("firmware") != firmware
            or receipt.get("version") != version
            or receipt.get("write_result") != "PASS"
            or receipt.get("readback_verified") is not True
            or str(receipt.get("target_image_sha256", "")).lower() != target_hash
            or str(receipt.get("readback_image_sha256", "")).lower() != target_hash
            or str(receipt.get("original_app_image_sha256", "")).lower() != original_hash):
        raise ValueError(f"{alias} install receipt does not prove the pinned image write/readback")


def _e4_session_preflight_snapshot(session: dict[str, Any]) -> dict[str, Any]:
    """Fields that must remain identical from capture preflight through finalization."""
    fields = (
        "receiver_board", "source_board", "idle_board", "identities_verified",
        "preflight_all_radios_off", "geometry", "firmware", "preflight_receipt",
        "receiver_install_receipt", "source_install_receipt",
    )
    return {field: session.get(field) for field in fields}


def _validate_holdout_preflight_session(
    session: dict[str, Any], synthesis_root: Path, plan_hash: str,
) -> tuple[dict[str, Any], datetime]:
    """Require image-readback and all-off evidence before opening any serial port."""
    if (session.get("receiver_board") != "Board A"
            or session.get("source_board") != "Board B"
            or session.get("idle_board") != "Board C"
            or session.get("identities_verified") is not True
            or session.get("preflight_all_radios_off") is not True):
        raise ValueError("capture requires verified Board A/B/C identities and all-off preflight")
    geometry = session.get("geometry") or {}
    if (geometry.get("antenna_center_spacing_cm") != 31
            or geometry.get("pcb_edge_gap_cm") != 29
            or (geometry.get("station_aliases") or {}).get("left") != "Board A"
            or (geometry.get("station_aliases") or {}).get("middle") != "Board B"
            or (geometry.get("station_aliases") or {}).get("right") != "Board C"
            or geometry.get("receiver_position") != "left of middle source by one antenna-centre interval"
            or geometry.get("antenna_traces_same_direction") is not True
            or geometry.get("boards_face") != "down"
            or geometry.get("surface") != "artexed gypsum board ceiling"
            or geometry.get("steel_rail_below_cm_approximately") != 20
            or geometry.get("nearby_power_cable") != E4_HOLDOUT_NEARBY_POWER_CABLE
            or not isinstance(geometry.get("cable_route"), str)
            or not geometry["cable_route"].strip()):
        raise ValueError("capture session geometry is incomplete or differs from the fixed antenna/cable setup")
    firmware = session.get("firmware") or {}
    if (firmware.get("receiver") != "sdr8266-rx-iqest 0.1.10"
            or firmware.get("source") != "sdr8266-tx-fixed-2412 0.1.16"
            or firmware.get("idle_board_radio_off") is not True):
        raise ValueError("capture preflight must bind the fixed RX/TX images and idle-board off state")
    for field, expected in E4_HOLDOUT_SESSION_IMAGE_FIELDS.items():
        if str(firmware.get(field, "")).lower() != expected:
            raise ValueError(f"capture preflight image hash differs for {field}")
    preflight, preflight_time = _validate_holdout_state_receipt(
        synthesis_root, session.get("preflight_receipt"), "preflight", plan_hash,
    )
    _validate_holdout_install_receipt(
        synthesis_root, session.get("receiver_install_receipt"), plan_hash,
        alias="Board A", firmware="sdr8266-rx-iqest", version="0.1.10",
        target_hash=E4_HOLDOUT_TARGET_IMAGES["receiver"],
        original_hash=E4_HOLDOUT_RESTORE_PROFILES["Board A"]["image_sha256"],
    )
    _validate_holdout_install_receipt(
        synthesis_root, session.get("source_install_receipt"), plan_hash,
        alias="Board B", firmware="sdr8266-tx-fixed-2412", version="0.1.16",
        target_hash=E4_HOLDOUT_TARGET_IMAGES["source"],
        original_hash=E4_HOLDOUT_RESTORE_PROFILES["Board B"]["image_sha256"],
    )
    return _e4_session_preflight_snapshot(session), preflight_time


def _validate_holdout_completed_session(
    session: dict[str, Any], synthesis_root: Path, plan_hash: str,
) -> tuple[datetime, datetime]:
    _snapshot, preflight_time = _validate_holdout_preflight_session(
        session, synthesis_root, plan_hash,
    )
    if (session.get("postrun_all_radios_off") is not True
            or session.get("original_images_restored_and_read_back") is not True):
        raise ValueError("completed session must attest restoration and all radios off")
    preflight, _ = _read_holdout_ref_json(
        synthesis_root, session.get("preflight_receipt"), "preflight receipt",
    )
    postrun, postrun_time = _validate_holdout_state_receipt(
        synthesis_root, session.get("postrun_receipt"), "postrun", plan_hash,
    )
    if postrun_time <= preflight_time:
        raise ValueError("postrun receipt must be later than preflight receipt")
    for alias in E4_HOLDOUT_RESTORE_PROFILES:
        before = preflight["boards"][alias]
        after = postrun["boards"][alias]
        if (before.get("app_image_sha256") != after.get("app_image_sha256")
                or before.get("firmware") != after.get("firmware")
                or before.get("version") != after.get("version")):
            raise ValueError(f"original application image/profile changed for {alias}")
    return preflight_time, postrun_time


def _validate_holdout_row_source_state(
    row_state: dict[str, Any], planned: dict[str, Any],
    active_control: dict[str, Any] | None,
) -> None:
    active = planned["role"] == "active"
    expected_phase = "post_active" if active else "off_capture"
    if (row_state.get("schema") != "sdr8266-e4-holdout-row-source-state-v1"
            or row_state.get("claim_class") != "PHYSICAL"
            or row_state.get("result") != "PASS"
            or row_state.get("device_alias") != "Board B"
            or row_state.get("capture_id") != planned["capture_id"]
            or row_state.get("sequence") != planned["sequence"]
            or row_state.get("role") != planned["role"]
            or row_state.get("phase") != expected_phase
            or not isinstance(row_state.get("command_trace"), list)):
        raise ValueError(f"source-state receipt does not bind {planned['capture_id']}")
    _validate_holdout_tx_status(row_state["pre_info"], planned["capture_id"] + " pre-capture TX INFO")
    _validate_holdout_tx_status(row_state["post_info"], planned["capture_id"] + " post-capture TX INFO")
    starts = [
        command for command in row_state["command_trace"]
        if re.match(r"^TX\s+START\b", str(command), re.I)
    ]
    if active:
        if (len(starts) != 1 or row_state.get("tx_start_count") != 1
                or row_state.get("start_command_sent") is not True
                or row_state.get("start_verified") is not True
                or row_state.get("frame_complete_verified") is not True
                or row_state.get("stop_verified") is not True
                or row_state.get("estop_command_sent") is True
                or row_state.get("frame_profile_id") != planned["profile"]
                or str(row_state.get("frame_hex", "")).lower() != planned["expected_frame_hex"]
                or not isinstance(active_control, dict)
                or active_control.get("start_command_sent") is not True
                or active_control.get("frame_complete_verified") is not True
                or active_control.get("stop_verified") is not True):
            raise ValueError(f"active row lacks one complete frame and natural safe-stop receipt: {planned['capture_id']}")
    elif (starts or row_state.get("tx_start_count") != 0
          or row_state.get("start_command_sent") is not False
          or row_state.get("frame_complete_verified") is not False
          or row_state.get("stop_verified") is not True
          or row_state.get("frame_profile_id") is not None
          or row_state.get("frame_hex") is not None):
        raise ValueError(f"off row contains a TX start or lacks positive off-state checks: {planned['capture_id']}")


def _validate_holdout_natural_stop_wait(control: dict[str, Any], label: str) -> None:
    wait_timeout = control.get("host_natural_stop_wait_timeout_s")
    maximum_wait = (
        _E4_TX_HARD_GATE_DEADLINE_S
        + _E4_TX_STOP_UART_MARGIN_S
        + _E4_TX_STOP_MIN_READ_WINDOW_S
    )
    if (not isinstance(wait_timeout, (int, float)) or isinstance(wait_timeout, bool)
            or not math.isfinite(float(wait_timeout))
            or wait_timeout <= 0
            or wait_timeout > maximum_wait + 1e-9):
        raise ValueError(f"{label} natural-stop host wait exceeds the frozen bounded deadline")


def _validate_holdout_idle_board_status(value: Any, label: str) -> dict[str, Any]:
    if (not isinstance(value, dict)
            or value.get("result") != "PASS"
            or value.get("claim_class") != "PHYSICAL"
            or value.get("device_alias") != "Board C"
            or value.get("action") != "status"
            or value.get("radio_off_verified") is not True
            or not isinstance(value.get("firmware"), dict)
            or not _holdout_rawburst_off(value["firmware"])):
        raise ValueError(f"{label} does not positively verify Board C rawburst 0.1.5 radio-off state")
    return value["firmware"]


def _validate_holdout_capture_runtime_off_states(capture_manifest: dict[str, Any]) -> None:
    preflight = capture_manifest.get("runtime_preflight")
    postrun = capture_manifest.get("runtime_postrun")
    if not isinstance(preflight, dict) or preflight.get("all_radios_off_verified") is not True:
        raise ValueError("capture runtime preflight does not verify all boards radio-off")
    receiver_info = preflight.get("receiver")
    if not isinstance(receiver_info, dict) or not _holdout_rx_profile_ok(receiver_info):
        raise ValueError("capture runtime preflight does not identify Board A RX radio-off")
    _validate_holdout_tx_status(preflight.get("source_status"), "capture runtime preflight")
    _validate_holdout_idle_board_status(preflight.get("idle_board"), "capture runtime preflight")

    if (not isinstance(postrun, dict)
            or postrun.get("all_radios_off_verified") is not True
            or postrun.get("receiver_radio_off_verified") is not True
            or postrun.get("source_radio_off_verified") is not True
            or postrun.get("idle_board_radio_off_verified") is not True):
        raise ValueError("capture runtime postrun does not verify all boards radio-off")
    _validate_holdout_tx_status(postrun.get("source_status"), "capture runtime postrun")
    _validate_holdout_tx_status(postrun.get("source_status_receipt"), "capture runtime postrun status receipt")
    _validate_holdout_idle_board_status(
        postrun.get("idle_board_status"), "capture runtime postrun",
    )
    disarm = postrun.get("receiver_disarm")
    if (not isinstance(disarm, dict)
            or disarm.get("result") != "PASS"
            or disarm.get("sdk_opmode_readback") != "off"
            or not isinstance(disarm.get("firmware"), dict)
            or disarm["firmware"].get("radio") != "off"):
        raise ValueError("capture runtime postrun does not verify Board A receiver disarm/off state")

    records = capture_manifest.get("records")
    if not isinstance(records, list):
        raise ValueError("capture runtime manifest lacks its per-row Board C state records")
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("capture runtime row is not an object")
        capture_id = str(record.get("capture_id", "unknown capture"))
        _validate_holdout_idle_board_status(
            record.get("idle_board_pre_info"), f"{capture_id} Board C pre-capture status",
        )
        _validate_holdout_idle_board_status(
            record.get("idle_board_post_info"), f"{capture_id} Board C post-capture status",
        )


def _validate_holdout_capture_manifest(
    capture_manifest: dict[str, Any],
    plan: dict[str, Any],
    plan_hash: str,
    synthesis_root: Path,
    templates_path: Path,
) -> tuple[datetime, datetime]:
    if (capture_manifest.get("schema") != "sdr8266-e4-prospective-holdout-capture-incomplete-v1"
            or capture_manifest.get("claim_class") != "PHYSICAL"
            or capture_manifest.get("result") != "CAPTURE_COMPLETE_RESTORATION_PENDING"
            or capture_manifest.get("replay_ready") is not False
            or capture_manifest.get("capture_complete") is not True
            or capture_manifest.get("completed_rows") != 36
            or capture_manifest.get("planned_rows") != 36
            or str(capture_manifest.get("plan_sha256", "")).lower() != plan_hash.lower()
            or capture_manifest.get("schedule_sha256") != E4_HOLDOUT_SCHEDULE_SHA256
            or not isinstance(capture_manifest.get("records"), list)
            or len(capture_manifest["records"]) != 36):
        raise ValueError("capture manifest is incomplete, failed, or bound to a different frozen plan")
    _validate_holdout_capture_runtime_off_states(capture_manifest)
    scaffold, _scaffold_path = _read_holdout_ref_json(
        synthesis_root, capture_manifest.get("session_scaffold"), "incomplete session scaffold",
    )
    scaffold_session = scaffold.get("session") or {}
    scaffold_geometry = scaffold_session.get("geometry") or {}
    if (scaffold.get("schema") != "sdr8266-e4-holdout-session-scaffold-v1"
            or scaffold.get("claim_class") != "INCOMPLETE_SESSION_TEMPLATE"
            or scaffold.get("replay_ready") is not False
            or str(scaffold.get("plan_sha256", "")).lower() != plan_hash.lower()
            or scaffold_session.get("receiver_board") != "Board A"
            or scaffold_session.get("source_board") != "Board B"
            or scaffold_session.get("idle_board") != "Board C"
            or any(scaffold_session.get(field) is not None for field in (
                "identities_verified", "preflight_all_radios_off", "postrun_all_radios_off",
                "original_images_restored_and_read_back", "preflight_receipt", "postrun_receipt",
                "receiver_install_receipt", "source_install_receipt",
            ))
            or scaffold_geometry.get("antenna_center_spacing_cm") != 31
            or scaffold_geometry.get("pcb_edge_gap_cm") != 29
            or scaffold_geometry.get("nearby_power_cable") != E4_HOLDOUT_NEARBY_POWER_CABLE
            or scaffold_geometry.get("cable_route") is not None):
        raise ValueError("capture manifest session scaffold is incomplete or differs from the fixed physical setup")
    templates_bytes = templates_path.read_bytes()
    if _canonical_text_sha256(templates_bytes) != plan.get("reference_template_sha256"):
        raise ValueError("template artifact SHA-256 differs from the pinned prospective plan")
    templates = json.loads(templates_bytes.decode("utf-8"))
    exclusions = templates.get("old_capture_exclusion_ledger")
    if not isinstance(exclusions, list) or len(exclusions) != 18:
        raise ValueError("frozen templates lack the complete old-capture exclusion ledger")
    old_hashes = {
        str(row.get(field, "")).lower()
        for row in exclusions for field in ("raw_sha256", "metadata_sha256", "sidecar_sha256")
    }
    old_paths = {
        str(row.get(field, "")).replace("\\", "/")
        for row in exclusions for field in ("raw_path", "metadata_path", "sidecar_path")
    }

    previous_completed: datetime | None = None
    first_started: datetime | None = None
    unique_paths: set[str] = set()
    unique_hashes: dict[str, set[str]] = {
        "raw": set(), "sidecar": set(), "metadata": set(),
        "source_state": set(), "binding": set(),
    }
    for index, planned in enumerate(plan["schedule"]):
        record = capture_manifest["records"][index]
        for key in ("capture_id", "sequence", "block", "pair_index_in_block", "pair_id",
                    "profile", "role", "active_first"):
            if record.get(key) != planned.get(key):
                raise ValueError(f"capture manifest row differs from frozen schedule at sequence {planned['sequence']}")
        refs: dict[str, tuple[dict[str, Any], Path]] = {}
        for field in ("raw", "sidecar", "metadata", "source_state", "binding"):
            ref = record.get(field)
            path = _resolve_holdout_ref(synthesis_root, ref, f"{planned['capture_id']} {field}")
            refs[field] = (ref, path)
            relative = str(ref["path"]).replace("\\", "/")
            if relative in unique_paths:
                raise ValueError(f"duplicate evidence path in capture manifest: {relative}")
            unique_paths.add(relative)
            digest = str(ref["sha256"]).lower()
            if digest in unique_hashes[field]:
                raise ValueError(f"duplicate {field} hash in capture manifest")
            unique_hashes[field].add(digest)
        raw_ref, raw_path = refs["raw"]
        sidecar_ref, sidecar_path = refs["sidecar"]
        metadata_ref, metadata_path = refs["metadata"]
        state_ref, state_path = refs["source_state"]
        binding_ref, binding_path = refs["binding"]
        raw_hash = str(raw_ref["sha256"]).lower()
        metadata_hash = str(metadata_ref["sha256"]).lower()
        sidecar_hash = str(sidecar_ref["sha256"]).lower()
        if (raw_hash in old_hashes or metadata_hash in old_hashes or sidecar_hash in old_hashes
                or str(raw_ref["path"]).replace("\\", "/") in old_paths
                or str(metadata_ref["path"]).replace("\\", "/") in old_paths
                or str(sidecar_ref["path"]).replace("\\", "/") in old_paths):
            raise ValueError(f"capture overlaps the retrospective corpus at {planned['capture_id']}")
        if raw_path.stat().st_size != 4096:
            raise ValueError(f"E4 raw capture is not 1024 little-endian u32 words: {planned['capture_id']}")
        try:
            capture = json.loads(sidecar_path.read_text(encoding="utf-8"))
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            source_state = json.loads(state_path.read_text(encoding="utf-8"))
            binding = json.loads(binding_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"invalid JSON evidence for {planned['capture_id']}") from exc
        e4 = capture.get("e4_series") or {}
        if (capture.get("result") != "PASS"
                or capture.get("claim_class") != "PHYSICAL"
                or capture.get("device_alias") != "Board A"
                or capture.get("firmware", {}).get("chip") != "ESP8266EX"
                or capture.get("firmware", {}).get("firmware") != "sdr8266-rx-iqest"
                or capture.get("firmware", {}).get("version") != "0.1.10"
                or capture.get("firmware", {}).get("radio") != "off"
                or capture.get("firmware", {}).get("rx_gain_capture_profile") != RX_GAIN_PROFILE_FIXED
                or capture.get("firmware", {}).get("rx_gain_capture_rf") != 0
                or capture.get("firmware", {}).get("rx_gain_capture_vga") != 0
                or capture.get("firmware", {}).get("rx_pll_offset_units") != 0
                or capture.get("receiver_prepared_before_capture") is not True
                or (capture.get("receiver_preparation") or {}).get("readback_verified") is not True
                or (capture.get("receiver_preparation") or {}).get("gain_profile") != RX_GAIN_PROFILE_FIXED
                or (capture.get("receiver_preparation") or {}).get("rf_gain_code") != 0
                or (capture.get("receiver_preparation") or {}).get("vga_gain_code") != 0
                or capture.get("receiver_prepare_pll_offset_units") != 0
                or capture.get("transmitter_state_verified_off") is not True
                or capture.get("channel") != 1
                or capture.get("requested_samples") != 4096
                or capture.get("received_samples") != 4096
                or capture.get("sample_decimation") != 16
                or capture.get("window_k") != 11
                or e4.get("sample_count") != 1024
                or e4.get("sample_stride") != 4
                or e4.get("raw_file") != raw_path.name
                or str(e4.get("raw_sha256", "")).lower() != raw_hash
                or not math.isfinite(float(e4.get("sample_rate_hz_derived", 0)))
                or float(e4.get("sample_rate_hz_derived", 0)) <= 0
                or Path(str(e4.get("metadata_file", ""))).name != e4.get("metadata_file")
                or str(e4.get("metadata_sha256", "")).lower() != metadata_hash):
            raise ValueError(f"RX sidecar differs from the frozen E4 settings for {planned['capture_id']}")
        expected_metadata_path = raw_path.parent / str(e4["metadata_file"])
        if expected_metadata_path.resolve() != metadata_path.resolve():
            raise ValueError(f"E4 metadata path does not accompany its raw capture: {planned['capture_id']}")
        if (metadata.get("format") != "SDR8266-E4U32-v1"
                or metadata.get("endianness") != "little"
                or metadata.get("register") != "0x600005E4"
                or metadata.get("raw_file") != raw_path.name
                or str(metadata.get("raw_sha256", "")).lower() != raw_hash
                or metadata.get("sample_count") != 1024
                or metadata.get("iq_sample_stride") != 4
                or metadata.get("sample_decimation") != 16
                or metadata.get("estimator_window_k") != 11
                or not math.isfinite(float(metadata.get("e4_sample_rate_hz_derived", 0)))
                or abs(float(metadata.get("e4_sample_rate_hz_derived", 0))
                       - float(e4["sample_rate_hz_derived"])) > 1e-9):
            raise ValueError(f"E4 metadata content differs from capture sidecar for {planned['capture_id']}")

        active_control = capture.get("transmission_control")
        if planned["role"] == "active":
            config = (active_control or {}).get("configuration") or {}
            final_info = (active_control or {}).get("final_info") or {}
            pre_info = (active_control or {}).get("firmware") or {}
            if (not isinstance(active_control, dict)
                    or active_control.get("device_alias") != "Board B"
                    or config.get("frame_profile_id") != planned["profile"]
                    or config.get("frame_hex") != planned["expected_frame_hex"]
                    or config.get("center_frequency_hz") != 2_412_000_000
                    or config.get("apwr_code") != 32
                    or config.get("frame_modulation") != "ASK"
                    or config.get("ask_mark") != 32 or config.get("ask_space") != 63
                    or config.get("tone_code") != 0
                    or config.get("space_is_attenuated_carrier") is not True
                    or config.get("symbol_rate_bps") != SYMBOL_RATE_BPS
                    or config.get("frame_duration_s") != 1.2
                    or config.get("hard_gate_deadline_ms") != 1400
                    or active_control.get("start_command_sent") is not True
                    or active_control.get("start_verified") is not True
                    or active_control.get("frame_complete_verified") is not True
                    or active_control.get("stop_verified") is not True
                    or active_control.get("estop_command_sent") is True
                    or not _holdout_tx_is_off(pre_info)
                    or not _holdout_tx_is_off(final_info)):
                raise ValueError(f"active TX control does not prove one bounded profile frame: {planned['capture_id']}")
            _validate_holdout_natural_stop_wait(
                active_control, f"{planned['capture_id']} active TX control",
            )
        elif active_control is not None:
            raise ValueError(f"source-off row must not contain a TX control block: {planned['capture_id']}")

        _validate_holdout_row_source_state(source_state, planned, active_control)
        record_started = _datetime_from_receipt(binding.get("started_utc"), "capture binding")
        record_completed = _datetime_from_receipt(binding.get("completed_utc"), "capture binding")
        if record_completed < record_started or (previous_completed and record_started <= previous_completed):
            raise ValueError(f"capture binding timestamps are out of order at {planned['capture_id']}")
        if first_started is None:
            first_started = record_started
        previous_completed = record_completed
        if (binding.get("schema") != "sdr8266-e4-prospective-capture-binding-v1"
                or binding.get("claim_class") != "PHYSICAL"
                or str(binding.get("plan_sha256", "")).lower() != plan_hash.lower()
                or binding.get("receiver_alias") != "Board A"
                or binding.get("source_alias") != "Board B"):
            raise ValueError(f"capture binding does not identify the frozen plan/boards: {planned['capture_id']}")
        for key in ("capture_id", "sequence", "block", "pair_index_in_block", "pair_id",
                    "profile", "role", "active_first"):
            if binding.get(key) != planned.get(key):
                raise ValueError(f"capture binding differs from frozen schedule at {planned['capture_id']}")
        for field, ref in (("raw", raw_ref), ("sidecar", sidecar_ref), ("metadata", metadata_ref),
                           ("source_state", state_ref)):
            if binding.get(field) != ref:
                raise ValueError(f"capture binding does not pin {field} for {planned['capture_id']}")
    if previous_completed is None:
        raise ValueError("capture manifest contains no completed rows")
    capture_completed = _datetime_from_receipt(
        capture_manifest.get("capture_completed_utc"), "capture manifest",
    )
    if (first_started is None or capture_completed < previous_completed
            or _datetime_from_receipt(capture_manifest.get("created_utc"), "capture manifest") > first_started):
        raise ValueError("capture manifest timestamps do not contain the planned row sequence")
    return first_started, capture_completed


def build_e4_holdout_final_manifest(
    capture_manifest_path: str | Path,
    session_path: str | Path,
    plan_path: str | Path,
    templates_path: str | Path,
    synthesis_root: str | Path,
) -> dict[str, Any]:
    """Validate completed external restoration evidence and build a replay-ready manifest."""
    plan, plan_hash = load_e4_holdout_plan(plan_path)
    root = Path(synthesis_root).resolve()
    capture_path = Path(capture_manifest_path).resolve()
    if not capture_path.is_file():
        raise FileNotFoundError("incomplete capture manifest is missing")
    capture_bytes = capture_path.read_bytes()
    try:
        capture_manifest = json.loads(capture_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("incomplete capture manifest is invalid JSON") from exc
    if not isinstance(capture_manifest, dict):
        raise ValueError("incomplete capture manifest root must be an object")
    session_source_path = Path(session_path)
    try:
        session_document = json.loads(session_source_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("completed session receipt set is invalid JSON") from exc
    if (not isinstance(session_document, dict)
            or session_document.get("schema") != "sdr8266-e4-holdout-session-v1"
            or session_document.get("claim_class") != "PHYSICAL"
            or session_document.get("result") != "PASS"
            or str(session_document.get("plan_sha256", "")).lower() != plan_hash.lower()
            or not isinstance(session_document.get("session"), dict)):
        raise ValueError("completed session must be a PASS plan-bound E4 session receipt")
    session = session_document["session"]
    proof = capture_manifest.get("preflight_proof") or {}
    snapshot = _e4_session_preflight_snapshot(session)
    if (proof.get("schema") != "sdr8266-e4-holdout-capture-preflight-proof-v1"
            or proof.get("claim_class") != "PHYSICAL"
            or proof.get("result") != "PASS"
            or str(proof.get("plan_sha256", "")).lower() != plan_hash.lower()
            or proof.get("session_snapshot") != snapshot
            or proof.get("session_snapshot_sha256") != _compact_json_sha256(snapshot)):
        raise ValueError("completed session preflight/image proof differs from the proof pinned before capture")
    capture_started, capture_completed = _validate_holdout_capture_manifest(
        capture_manifest, plan, plan_hash, root, Path(templates_path),
    )
    preflight_time, postrun_time = _validate_holdout_completed_session(
        session, root, plan_hash,
    )
    if (preflight_time > capture_started or postrun_time < capture_completed):
        raise ValueError("preflight/postrun receipts do not bracket the full capture session")
    return {
        "schema": "sdr8266-e4-prospective-holdout-captures-v1",
        "claim_class": "PHYSICAL",
        "result": "PASS",
        "physical_operations": "36 finite captures; no image installation or restoration performed by this controller",
        "created_utc": _holdout_timestamp(),
        "plan_sha256": plan_hash,
        "schedule_sha256": E4_HOLDOUT_SCHEDULE_SHA256,
        "capture_source": {
            "path": _holdout_relative_path(root, capture_path),
            "sha256": hashlib.sha256(capture_bytes).hexdigest(),
        },
        "session": session,
        "records": capture_manifest["records"],
    }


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
        tx_profile = _select_ask_frame_tx_profile(
            initial_info, frame_profile_id, expected_frame,
        )
        frame_modulation = tx_profile["frame_modulation"]
        frame_tx_mode = tx_profile["frame_tx_mode"]
        start_command = tx_profile["start_command"]
        start_prefix = tx_profile["start_prefix"]
        completion_profile_id = tx_profile["completion_profile_id"]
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

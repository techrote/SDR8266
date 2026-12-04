"""Bounded three-board capture coordinator for IQ_EST source-association runs."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import time
import uuid
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .artifacts import append_suffix
from .iqest_source_association import (
    MAX_CAPTURE_RETURN_FROM_START_ACK_S, PLAN_SHA256, _expected_ask_code,
    validate_source_control_record,
)
from .rxwire import RX_GAIN_PROFILE_FIXED, capture_rx, disarm_rx, identify_rx
from .serialbench import _connect, validate_candidate
from .txcontrol import (
    _ARM_ACK, _ARM_COMMAND, _ESTOP_COMMAND, _frame_completion_passed,
    _holdout_rawburst_info, _public_info, _read_e4_natural_stop, _read_line,
    _read_tx_info, _safe_shutdown, _select_ask_frame_tx_profile,
    _shutdown_fields_passed,
)

_ROOT = Path(__file__).resolve().parents[2]
_TOOLS_DIR = _ROOT / "tools"
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))
from freeze_iqest_source_association_host import verify_freeze as verify_host_source_freeze
_PLAN_PATH = _ROOT / "research/iqest-source-association-001/plan.json"
_RX_ALIAS = "Board C/right Wemos D1 mini"
_SOURCE_ALIAS = "Board B/middle Wemos D1 mini"
_IDLE_ALIAS = "Board A/left Wemos D1 mini"
_RX_IMAGE_SHA256 = "6939276B2466E31ACACAF06B1B1B15183E0774437AA468ABD7B4FAE7D8ACC624"
_RX_BUILD_SHA256 = "660231995F6348AA1AAFF7793091CE9E7F0FBEB9C3781F527B26FD87FBB3C770"
_RX_BUILD_RECEIPT_PATH = "evidence/build/rx-iqest-raw-register-0.2.1-160mhz.json"
_TX_IMAGE_SHA256 = "D71C33AE23C87911C0C84B47AEC922581558D70259508557EF1AD00F26AAD101"


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return value


def _safe_name(value: Any, label: str) -> str:
    if (not isinstance(value, str) or not value or Path(value).name != value
            or "/" in value or "\\" in value):
        raise ValueError(f"{label} must be a safe adjacent evidence filename")
    return value


def _copy_once(source: Path, destination: Path) -> str:
    source = source.resolve()
    if not source.is_file():
        raise FileNotFoundError(f"required evidence file is missing: {source.name}")
    raw = source.read_bytes()
    if destination.exists():
        if destination.read_bytes() != raw:
            raise FileExistsError(f"evidence filename collision with different bytes: {destination.name}")
    else:
        shutil.copyfile(source, destination)
    return _hash(raw)


def _validate_preflight(
    path: Path, expected_ports: dict[str, str], *, expected_source_version: str = "0.1.19",
) -> tuple[dict[str, Any], str]:
    raw = path.resolve().read_bytes()
    preflight = json.loads(raw)
    if (not isinstance(preflight, dict)
            or preflight.get("schema") != "sdr8266-iqest-source-association-preflight-v1"
            or preflight.get("result") != "PASS"
            or preflight.get("s3_endpoints_opened") is not False):
        raise ValueError("fresh A/B/C source-association preflight must pass without opening S3 endpoints")
    if {str(k): str(v).upper() for k, v in (preflight.get("ports_by_board") or {}).items()} != expected_ports:
        raise ValueError("preflight board/port map differs from the requested capture ports")
    devices = preflight.get("devices_by_board")
    if not isinstance(devices, dict):
        raise ValueError("preflight lacks the three role-bound device records")
    expected = {
        "Board A": ("sdr8266-rawburst", "0.1.3", 80),
        "Board B": ("sdr8266-tx-fixed-2412", expected_source_version, 80),
        "Board C": ("sdr8266-rx-iqest", "0.2.1-rawreg", 160),
    }
    for board, (firmware, version, cpu_mhz) in expected.items():
        row = devices.get(board)
        info = row.get("firmware_status") if isinstance(row, dict) else None
        if (not isinstance(info, dict)
                or row.get("radio_off_verified") is not True
                or row.get("port_locator", "").upper() != expected_ports[board]
                or info.get("chip") != "ESP8266EX"
                or info.get("firmware") != firmware
                or info.get("version") != version
                or info.get("cpu_mhz") != cpu_mhz
                or info.get("flash_bytes") != 4 * 1024 * 1024
                or info.get("radio") != "off"
                or (board == "Board C"
                    and info.get("rawreg_accept_ccount_supported") is not True)):
            raise ValueError(f"fresh preflight does not prove Board {board[-1]} role identity and radio-off")
    board_b_info = devices["Board B"]["firmware_status"]
    if (board_b_info.get("tx_window_ms") != 0
            or board_b_info.get("shutdown_checks_passed") is not True
            or board_b_info.get("tone_gate_off_readback") is not True
            or board_b_info.get("pbus_teardown_ok") is not True
            or board_b_info.get("manual_mode_off_readback") is not True
            or board_b_info.get("wifi_off_readback") is not True
            or board_b_info.get("tx_clock_disable_issued") is not True
            or board_b_info.get("tx_clock_readback") is not False
            or not _gate_off(
                str(devices["Board B"].get("gate_response", "")),
                expected_version=expected_source_version,
            )):
        raise ValueError("fresh Board B source preflight lacks full safe-off and gate-off evidence")
    return preflight, _hash(raw)


def _require_fresh_preflight(preflight: dict[str, Any], *, max_age_s: int = 900) -> None:
    created = preflight.get("created_utc")
    try:
        created_at = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
        age_s = (datetime.now(timezone.utc) - created_at.astimezone(timezone.utc)).total_seconds()
    except (TypeError, ValueError) as exc:
        raise ValueError("runtime A/B/C preflight created_utc is invalid") from exc
    if age_s < -5 or age_s > max_age_s:
        raise ValueError("runtime A/B/C preflight must be no more than 15 minutes old before capture")


def _gate_off(line: str, *, expected_version: str | None = None) -> bool:
    fields = line.split()
    if expected_version == "0.1.18":
        return fields == ["TG", "0", "0", "0", "0"]
    if expected_version == "0.1.19":
        if len(fields) != 6 or fields[:3] != ["TG", "0", "0"]:
            return False
        try:
            tuple(int(value) for value in fields[3:])
            return True
        except ValueError:
            return False
    return (fields == ["TG", "0", "0", "0", "0"]
            or (len(fields) == 6 and fields[:3] == ["TG", "0", "0"]
                and all(value.isdecimal() for value in fields[3:])))


def _query_gate(ser) -> str:
    ser.write(b"TX GATE?\n")
    deadline = time.monotonic() + 2.0
    last = ""
    while time.monotonic() < deadline:
        last = ser.readline().decode("ascii", errors="replace").strip()
        if last.startswith("TG ") or last.startswith("ERR "):
            return last
    raise TimeoutError(f"Board B TX GATE? timed out: {last!r}")


def _send_estop_once(ser, control: dict[str, Any] | None) -> str:
    """Issue at most one emergency stop for the current row and retain its reply."""
    if control is not None and control.get("estop_command_sent") is True:
        raise RuntimeError("TX ESTOP was already issued for this row")
    if control is not None:
        control["estop_command_sent"] = True
        control.setdefault("source_command_trace", []).append("TX ESTOP")
    # Do not flush the source UART here: a natural TX_STOPPED line may already
    # be queued, and remains useful stop evidence even when this row fails.
    ser.write(_ESTOP_COMMAND)
    line = _read_line(ser, 2.0, "TX_STOPPED ")
    if control is not None:
        control["estop_response"] = line
        if control.get("frame_stop_response") is None:
            control["frame_stop_response"] = line
    return line


def _source_safe_off(info: dict[str, Any]) -> bool:
    return (
        info.get("chip") == "ESP8266EX"
        and info.get("firmware") == "sdr8266-tx-fixed-2412"
        and info.get("version") == "0.1.19"
        and info.get("cpu_mhz") == 80
        and info.get("flash_bytes") == 4 * 1024 * 1024
        and info.get("radio") == "off"
        and info.get("tx_window_ms") == 0
        and info.get("ask") == 63
        and info.get("apwr_code") == 32
        and "fixed-ask-frame-profiles-0-1-2" in
        set(str(info.get("capabilities", "")).split(","))
        and _safe_shutdown(info)
    )


def _query_idle(port: str) -> dict[str, Any]:
    validate_candidate(port)
    with _connect(port, 115200, timeout=0.25) as ser:
        info = _holdout_rawburst_info(ser, timeout_s=2.0)
    if (info.get("version") != "0.1.3" or info.get("cpu_mhz") != 80
            or info.get("flash_bytes") != 4 * 1024 * 1024 or info.get("radio") != "off"):
        raise RuntimeError("Board A is not safely idle on its pinned rawburst 0.1.3 image")
    return _public_info(info)


def _load_rx_flash(flash_path: Path, output_dir: Path, port: str) -> dict[str, Any]:
    flash_path = flash_path.resolve()
    flash = _load_json(flash_path)
    if (flash.get("schema") != "sdr8266-iqest-rawreg-flash-v1"
            or flash.get("result") != "PASS"
            or flash.get("board") != _RX_ALIAS
            or str(flash.get("port", "")).upper() != port.upper()
            or flash.get("chip") != "ESP8266EX"
            or flash.get("firmware_version") != "0.2.1-rawreg"
            or flash.get("cpu_mhz") != 160
            or flash.get("flash_bytes") != 4 * 1024 * 1024
            or flash.get("image_sha256") != _RX_IMAGE_SHA256
            or flash.get("readback_sha256") != _RX_IMAGE_SHA256
            or flash.get("readback_result") != "PASS"
            or flash.get("build_receipt_sha256") != _RX_BUILD_SHA256):
        raise ValueError("receiver flash receipt does not bind the pinned Board C rawreg readback")
    build_relative = flash.get("build_receipt_path")
    if build_relative is None:
        # The first qualified raw-register flash tool predates the explicit
        # path field. Its receipt still binds the unique pinned filename and
        # full build-receipt hash; resolve only that known repository path.
        build_relative = _RX_BUILD_RECEIPT_PATH
    if (flash.get("build_receipt_file") != Path(_RX_BUILD_RECEIPT_PATH).name
            or not isinstance(build_relative, str)
            or Path(build_relative).as_posix() != _RX_BUILD_RECEIPT_PATH):
        raise ValueError("receiver build receipt path is invalid")
    build_path = (_ROOT / _RX_BUILD_RECEIPT_PATH).resolve()
    build_bytes = build_path.read_bytes()
    if _hash(build_bytes) != _RX_BUILD_SHA256:
        raise ValueError("receiver source-bound build receipt hash differs from its pinned value")
    build = json.loads(build_bytes)
    if (build.get("result") != "PASS" or build.get("environment") != "rxrawreg160timing"
            or build.get("firmware_version") != "0.2.1-rawreg"
            or build.get("image", {}).get("sha256") != _RX_IMAGE_SHA256):
        raise ValueError("receiver build receipt does not identify the pinned rawreg160 image")
    preflight_name = _safe_name(flash.get("identity_preflight_file"), "receiver flash preflight")
    preflight_path = flash_path.parent / preflight_name
    if _hash(preflight_path.read_bytes()) != str(flash.get("identity_preflight_sha256", "")).upper():
        raise ValueError("receiver flash receipt preflight hash does not match its file")
    preflight = _load_json(preflight_path)
    c_row = (preflight.get("devices_by_board") or {}).get("Board C")
    c_info = c_row.get("firmware_status") if isinstance(c_row, dict) else None
    if (preflight.get("schema") != "sdr8266-e4-board-c-v2-identity-preflight-v1"
            or preflight.get("result") != "PASS"
            or not isinstance(c_row, dict)
            or c_row.get("radio_off_verified") is not True
            or c_info.get("firmware") != "sdr8266-rawburst"
            or c_info.get("version") != "0.1.5"
            or c_info.get("radio") != "off"):
        raise ValueError("receiver flash receipt lacks its matching radio-off preflash identity")
    _copy_once(flash_path, output_dir / flash_path.name)
    _copy_once(preflight_path, output_dir / preflight_path.name)
    provenance = dict(flash)
    provenance["flash_receipt_file"] = flash_path.name
    provenance["flash_receipt_sha256"] = _hash(flash_path.read_bytes())
    provenance["identity_preflight_file"] = preflight_path.name
    provenance["identity_preflight_sha256"] = _hash(preflight_path.read_bytes())
    provenance["build_receipt_file"] = Path(build_relative).name
    provenance["build_receipt_path"] = Path(build_relative).as_posix()
    return provenance


def _load_tx_flash(flash_path: Path, output_dir: Path, port: str) -> dict[str, Any]:
    flash_path = flash_path.resolve()
    flash = _load_json(flash_path)
    if (flash.get("schema") != "sdr8266-iqest-source-association-tx-flash-v1"
            or flash.get("action") != "install"
            or flash.get("result") != "PASS"
            or flash.get("board") != _SOURCE_ALIAS
            or str(flash.get("port", "")).upper() != port.upper()
            or flash.get("firmware_version") != "0.1.19"
            or flash.get("image_sha256") != _TX_IMAGE_SHA256
            or flash.get("readback_sha256") != _TX_IMAGE_SHA256
            or flash.get("write_readback_result") != "PASS"):
        raise ValueError("source install receipt does not bind the pinned Board B TX 0.1.19 readback")
    preflight_name = _safe_name(flash.get("preflight_file"), "source install preflight")
    preflight_path = flash_path.parent / preflight_name
    if _hash(preflight_path.read_bytes()) != str(flash.get("preflight_sha256", "")).upper():
        raise ValueError("source install receipt preflight hash does not match its file")
    preflight = _load_json(preflight_path)
    b_row = (preflight.get("devices_by_board") or {}).get("Board B")
    b_info = b_row.get("firmware_status") if isinstance(b_row, dict) else None
    if (preflight.get("result") != "PASS"
            or not isinstance(b_info, dict)
            or b_info.get("version") != "0.1.18"
            or b_info.get("radio") != "off"):
        raise ValueError("source install receipt is not bound to the original TX 0.1.18 safe-off state")
    _copy_once(flash_path, output_dir / flash_path.name)
    _copy_once(preflight_path, output_dir / preflight_path.name)
    return {"file": flash_path.name, "sha256": _hash(flash_path.read_bytes())}


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")


def _query_receiver_off(port: str) -> dict[str, Any]:
    info = identify_rx(port)
    if (info.get("version") != "0.2.1-rawreg"
            or info.get("radio") != "off"
            or info.get("chip") != "ESP8266EX"
            or info.get("rawreg_accept_ccount_supported") is not True):
        raise RuntimeError("Board C is not safely off on the pinned rawreg candidate")
    return _public_info(info)


def _make_control(
    *, session_id: str, preflight_sha256: str, capture_id: str, block_id: str,
    block_kind: str, slot: str, source_port: str, source_info_before: dict[str, Any] | None,
    gate_before: str | None, source_enabled: bool,
) -> dict[str, Any]:
    return {
        "schema": "sdr8266-iqest-source-control-v1",
        "session_id": session_id,
        "plan_sha256": PLAN_SHA256,
        "runtime_preflight_sha256": preflight_sha256,
        "capture_id": capture_id,
        "block_id": block_id,
        "block_kind": block_kind,
        "slot": slot,
        "source_board": _SOURCE_ALIAS,
        "source_port": source_port.upper(),
        "source_enabled": source_enabled,
        "source_info_before": source_info_before,
        "gate_before_capture": gate_before,
        "gate_after_start_pre_capture": None,
        "active_gate_query_rtt_us": None,
        "source_frame_remaining_lower_bound_us": None,
        "gate_to_capture_request_us": None,
        "start_ack_received_monotonic_ns": None,
        "active_gate_query_started_monotonic_ns": None,
        "active_gate_query_received_monotonic_ns": None,
        "receiver_capture_request_monotonic_ns": None,
        "receiver_capture_begin_received_monotonic_ns": None,
        "receiver_capture_request_to_begin_us": None,
        "capture_return_monotonic_ns": None,
        "natural_stop_response_read_monotonic_ns": None,
        "receiver_capture_span_s_from_cycles": None,
        "receiver_capture_cycle_counter_u32": None,
        "receiver_capture_cycle_counter_cpu_mhz": None,
        "receiver_capture_cycle_interval_count": None,
        "receiver_capture_invalid_cycle_intervals": None,
        "receiver_command_accept_cycle_counter_u32": None,
        "receiver_first_iq_cycle_counter_u32": None,
        "receiver_command_accept_to_first_iq_cycles": None,
        "receiver_command_accept_to_first_iq_s_from_cycles": None,
        "arm_response": None,
        "start_response": None,
        "frame_stop_response": None,
        "capture_return_elapsed_from_start_ack_s": None,
        "capture_return_within_two_seconds_of_start_ack": None,
        "source_info_final": None,
        "gate_after_capture": None,
        "source_command_trace": [],
        "estop_command_sent": False,
        "natural_stop_verified": False,
        "source_state_integrity": "NOT-RUN",
    }


def _capture_receipt_path(prefix: Path) -> Path:
    return append_suffix(prefix, ".capture.json")


def _finalize_capture_receipt(path: Path, control: dict[str, Any]) -> None:
    if not path.is_file():
        return
    capture = _load_json(path)
    capture["source_association_control"] = control
    temp_path = path.with_name(path.name + ".tmp")
    _write_json(temp_path, capture)
    temp_path.replace(path)


def _load_plan() -> tuple[dict[str, Any], str]:
    raw = _PLAN_PATH.read_bytes()
    if _hash(raw) != PLAN_SHA256:
        raise ValueError("frozen source-association plan hash differs from its pinned value")
    plan = json.loads(raw)
    if (not isinstance(plan, dict)
            or plan.get("schema") != "sdr8266-iqest-source-association-plan-v1"
            or len(plan.get("schedule", [])) != 24
            or sum(len(block.get("captures", [])) for block in plan.get("schedule", [])) != 72):
        raise ValueError("source-association plan shape differs from the frozen 24-block schedule")
    return plan, _hash(raw)


def _verify_runtime_flash_receipts(
    source_flash_path: Path, receiver_flash_path: Path, output_dir: Path,
    ports: dict[str, str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    source = _load_tx_flash(source_flash_path, output_dir, ports["Board B"])
    receiver = _load_rx_flash(receiver_flash_path, output_dir, ports["Board C"])
    return source, receiver


def run_session(
    *, board_a_port: str, board_b_port: str, board_c_port: str,
    runtime_preflight_path: Path, source_flash_receipt_path: Path,
    receiver_flash_receipt_path: Path, source_freeze_path: Path,
    qualified_head_sha: str, output_dir: Path,
) -> dict[str, Any]:
    """Run the exact frozen 72-capture schedule and retain an incomplete manifest on failure."""
    ports = {"Board A": board_a_port.upper(), "Board B": board_b_port.upper(),
             "Board C": board_c_port.upper()}
    if len(set(ports.values())) != 3:
        raise ValueError("Board A, Board B and Board C must use distinct ports")
    output_dir = output_dir.resolve()
    evidence_root = _ROOT / "evidence" / "physical" / "iqest-source-association-001"
    if not output_dir.is_relative_to(evidence_root):
        raise ValueError("session output directory must remain under the source-association evidence directory")
    if output_dir.exists():
        raise FileExistsError(f"refusing to overwrite existing source-association session {output_dir}")
    # Source provenance is checked before any serial endpoint can be opened.
    source_freeze_validation = verify_host_source_freeze(
        _ROOT, source_freeze_path, qualified_head_sha
    )
    plan, plan_sha256 = _load_plan()
    runtime_preflight, preflight_sha256 = _validate_preflight(runtime_preflight_path, ports)
    _require_fresh_preflight(runtime_preflight)
    # Validate every pinned image/build/identity input before creating a session
    # directory. Invalid provenance must not leave a misleading empty session.
    with tempfile.TemporaryDirectory(prefix="iqest-source-association-input-check-") as temp:
        _verify_runtime_flash_receipts(
            source_flash_receipt_path, receiver_flash_receipt_path, Path(temp), ports,
        )
    output_dir.mkdir(parents=True, exist_ok=False)
    runtime_preflight_copy = output_dir / "runtime-preflight.json"
    _copy_once(runtime_preflight_path, runtime_preflight_copy)
    source_freeze_copy = output_dir / "host-source-freeze.json"
    source_freeze_sha256 = _copy_once(source_freeze_path, source_freeze_copy)
    source_flash, receiver_flash = _verify_runtime_flash_receipts(
        source_flash_receipt_path, receiver_flash_receipt_path, output_dir, ports,
    )
    _copy_once(_PLAN_PATH, output_dir / "plan.json")
    session_id = uuid.uuid4().hex
    manifest_path = output_dir / "session.json"
    manifest: dict[str, Any] = {
        "schema": "sdr8266-iqest-source-association-session-v1",
        "claim_class": "PHYSICAL-CAPTURE-SESSION",
        "result": "CAPTURE_IN_PROGRESS",
        "session_id": session_id,
        "created_utc": _utc(),
        "completed_utc": None,
        "plan_file": "plan.json",
        "plan_sha256": plan_sha256,
        "runtime_preflight_file": runtime_preflight_copy.name,
        "runtime_preflight_sha256": preflight_sha256,
        "host_source_freeze_file": source_freeze_copy.name,
        "host_source_freeze_sha256": source_freeze_sha256,
        "host_source_freeze_validation": source_freeze_validation,
        "ports_by_board": ports,
        "runtime_preflight": runtime_preflight,
        "source_flash_receipt": source_flash,
        "receiver_flash_receipt": receiver_flash,
        "planned_blocks": 24,
        "planned_captures": 72,
        "completed_captures": 0,
        "rows": [],
        "runtime_postrun": None,
        "failure": None,
        "scope": "Board B firmware-reported bounded ASK source versus source-off shams; no calibrated RF or sample-clock claim.",
    }
    _write_json(manifest_path, manifest)

    failure: dict[str, str] | None = None
    source_ser = None
    current_control: dict[str, Any] | None = None
    interrupted_row: dict[str, Any] | None = None
    try:
        for port in ports.values():
            validate_candidate(port)
        # Keep the source handle open through both exception recovery and the
        # final A/B/C state verification below. The enclosing nullcontext does
        # not close the serial handle when the capture loop exits.
        with nullcontext(_connect(ports["Board B"], 115200, timeout=0.25)) as opened_source:
            source_ser = opened_source
            initial_tx = _read_tx_info(source_ser)
            initial_gate = _query_gate(source_ser)
            if (not _source_safe_off(initial_tx)
                    or not _gate_off(initial_gate, expected_version="0.1.19")):
                raise RuntimeError("Board B source failed the fresh TX 0.1.19 safe-off and gate-off check")
            initial_a = _query_idle(ports["Board A"])
            initial_c = _query_receiver_off(ports["Board C"])
            manifest["runtime_preflight_live"] = {
                "Board A": initial_a,
                "Board B": _public_info(initial_tx),
                "Board B_gate": initial_gate,
                "Board C": initial_c,
                "all_radios_off": True,
            }
            _write_json(manifest_path, manifest)

            row_sequence = 0
            for block in plan["schedule"]:
                block_id = block["block_id"]
                block_kind = block["kind"]
                idle_before = _query_idle(ports["Board A"])
                if idle_before.get("radio") != "off":
                    raise RuntimeError(f"Board A ceased to be radio-off before block {block_id}")
                for planned in block["captures"]:
                    row_sequence += 1
                    capture_id = planned["capture_id"]
                    slot = planned["slot"]
                    source_enabled = slot == "on"
                    prefix = output_dir / capture_id
                    control: dict[str, Any] = _make_control(
                        session_id=session_id, preflight_sha256=preflight_sha256,
                        capture_id=capture_id, block_id=block_id,
                        block_kind=block_kind, slot=slot,
                        source_port=ports["Board B"], source_info_before=None,
                        gate_before=None, source_enabled=source_enabled,
                    )
                    current_control = control
                    start_command_sent = False
                    arm_command_sent = False
                    start_ack_monotonic: float | None = None
                    start_command_monotonic: float | None = None
                    capture_return_monotonic: float | None = None
                    capture_receipt: dict[str, Any] | None = None
                    capture_exception: Exception | None = None

                    def prepare_source() -> None:
                        nonlocal start_command_sent, arm_command_sent
                        nonlocal start_ack_monotonic, start_command_monotonic
                        before_info = _read_tx_info(source_ser)
                        before_gate = _query_gate(source_ser)
                        control["source_info_before"] = _public_info(before_info)
                        control["gate_before_capture"] = before_gate
                        if (not _source_safe_off(before_info)
                                or not _gate_off(before_gate, expected_version="0.1.19")):
                            raise RuntimeError("Board B source was not positively off before the receiver request")
                        if not source_enabled:
                            return
                        profile = _select_ask_frame_tx_profile(
                            before_info, 0, bytes.fromhex("55d301a5f5"),
                        )
                        source_ser.write(_ARM_COMMAND)
                        control["source_command_trace"].append("TX ARM LOW_POWER_ISM_2412")
                        arm_command_sent = True
                        control["arm_response"] = _read_line(source_ser, 3.0, "TX_ARMED ")
                        if control["arm_response"] != _ARM_ACK:
                            raise RuntimeError(f"Board B arm acknowledgment differed: {control['arm_response']!r}")
                        source_ser.write(profile["start_command"])
                        control["source_command_trace"].append("TX START ASK_LEVEL_FRAME")
                        start_command_sent = True
                        start_command_monotonic = time.monotonic()
                        control["start_response"] = _read_line(source_ser, 2.0, "TX_STARTING ")
                        if (not str(control["start_response"]).startswith(profile["start_prefix"])
                                or not str(control["start_response"]).endswith(" measured_rf_power=false")):
                            raise RuntimeError(f"Board B fixed ASK start acknowledgment differed: {control['start_response']!r}")
                        start_ack_monotonic = time.monotonic()
                        # Serialized endpoint timestamps use the high-resolution
                        # performance counter; monotonic() seconds remain for waits.
                        control["start_ack_received_monotonic_ns"] = time.perf_counter_ns()
                        gate_query_start_ns = time.perf_counter_ns()
                        active_gate = _query_gate(source_ser)
                        gate_query_end_ns = time.perf_counter_ns()
                        gate_query_rtt_us = max(0, int(round(
                            (gate_query_end_ns - gate_query_start_ns) / 1000,
                        )))
                        control["active_gate_query_started_monotonic_ns"] = gate_query_start_ns
                        control["active_gate_query_received_monotonic_ns"] = gate_query_end_ns
                        control["source_command_trace"].append("TX GATE?")
                        control["gate_after_start_pre_capture"] = active_gate
                        fields = active_gate.split()
                        try:
                            values = [int(value) for value in fields[1:]]
                        except (IndexError, ValueError):
                            values = []
                        if (len(fields) != 6 or fields[0] != "TG" or len(values) != 5
                                or values[0:2] != [1, 1]
                                or not 0 <= values[2] < 40
                                or not 0 < values[3] <= 30_000
                                or values[4] != _expected_ask_code(
                                    "55d301a5f5", values[2],
                                )):
                            raise RuntimeError(f"Board B did not report an active ASK gate: {active_gate!r}")
                        frame_remaining_us = values[3] + (39 - values[2]) * 30_000
                        conservative_remaining_us = max(
                            0, frame_remaining_us - 30_000 - gate_query_rtt_us - 500,
                        )
                        control["active_gate_query_rtt_us"] = gate_query_rtt_us
                        control["source_frame_remaining_lower_bound_us"] = conservative_remaining_us
                        if (gate_query_rtt_us > 100_000
                                or conservative_remaining_us < 600_000):
                            raise RuntimeError(
                                "Board B gate telemetry did not leave the frozen 600 ms conservative source-frame margin"
                            )

                    def after_capture_request() -> None:
                        if not source_enabled:
                            return
                        gate_received_ns = control.get("active_gate_query_received_monotonic_ns")
                        if not isinstance(gate_received_ns, int):
                            raise RuntimeError("active source gate was not verified before RX CAPTURE")
                        request_ns = time.perf_counter_ns()
                        control["receiver_capture_request_monotonic_ns"] = request_ns
                        delay_us = max(0, int(round(
                            (request_ns - gate_received_ns) / 1000,
                        )))
                        control["gate_to_capture_request_us"] = delay_us

                    control["source_command_trace"].append("TX GATE?")
                    try:
                        capture_receipt = capture_rx(
                            port=ports["Board C"], device_alias=_RX_ALIAS,
                            channel=1, sample_count=64, window_k=11,
                            owned_source_label=(
                                f"Board B bounded ASK-level profile 0, one 1.2 s frame, slot={slot}; "
                                "source association only; no RF output measurement"
                                if source_enabled else
                                f"Board B source remained firmware-verified radio-off, slot={slot}; "
                                "ambient RF unclassified"
                            ),
                            output_prefix=prefix,
                            timeout_s=10.0,
                            after_capture_request=(after_capture_request if source_enabled else None),
                            prepare_receiver=True,
                            before_capture=prepare_source,
                            decimation=16,
                            gain_profile=RX_GAIN_PROFILE_FIXED,
                            pll_offset_units=0,
                            capture_raw_registers=True,
                            expected_firmware_version="0.2.1-rawreg",
                            expected_cpu_mhz=160,
                            expected_flash_bytes=4 * 1024 * 1024,
                            expected_firmware_sha256=_RX_IMAGE_SHA256,
                            firmware_readback_provenance=_rx_provenance_for_capture(
                                receiver_flash_receipt_path, output_dir, ports["Board C"],
                            ),
                        )
                        capture_return_monotonic = time.monotonic()
                        capture_return_ns = time.perf_counter_ns()
                        control["capture_return_monotonic_ns"] = capture_return_ns
                        measurements = capture_receipt.get("measurements")
                        if isinstance(measurements, dict):
                            control["receiver_capture_span_s_from_cycles"] = measurements.get(
                                "capture_duration_s_from_cycles",
                            )
                            control["receiver_capture_cycle_counter_u32"] = measurements.get(
                                "cycle_counter_u32",
                            )
                            control["receiver_capture_cycle_counter_cpu_mhz"] = measurements.get(
                                "cycle_counter_cpu_mhz",
                            )
                            control["receiver_capture_cycle_interval_count"] = 63
                            control["receiver_capture_invalid_cycle_intervals"] = measurements.get(
                                "intervals_invalid",
                            )
                            begin_ns = measurements.get("capture_begin_received_monotonic_ns")
                            control["receiver_capture_begin_received_monotonic_ns"] = begin_ns
                            request_ns = control.get("receiver_capture_request_monotonic_ns")
                            if isinstance(begin_ns, int) and isinstance(request_ns, int):
                                control["receiver_capture_request_to_begin_us"] = int(round(
                                    (begin_ns - request_ns) / 1000,
                                ))
                            control["receiver_command_accept_cycle_counter_u32"] = measurements.get(
                                "command_accept_cycle_counter_u32",
                            )
                            control["receiver_first_iq_cycle_counter_u32"] = measurements.get(
                                "first_iq_cycle_counter_u32",
                            )
                            control["receiver_command_accept_to_first_iq_cycles"] = measurements.get(
                                "command_accept_to_first_iq_cycles",
                            )
                            control["receiver_command_accept_to_first_iq_s_from_cycles"] = measurements.get(
                                "command_accept_to_first_iq_s_from_cycles",
                            )
                    except Exception as exc:
                        capture_exception = exc
                        capture_return_monotonic = time.monotonic()
                        control["capture_return_monotonic_ns"] = time.perf_counter_ns()

                    cleanup_errors: list[str] = []
                    try:
                        if source_enabled and start_command_sent and capture_exception is None:
                            assert start_ack_monotonic is not None
                            elapsed = capture_return_monotonic - start_ack_monotonic
                            capture_return_ns = control.get("capture_return_monotonic_ns")
                            start_ack_ns = control.get("start_ack_received_monotonic_ns")
                            if isinstance(capture_return_ns, int) and isinstance(start_ack_ns, int):
                                elapsed = (capture_return_ns - start_ack_ns) / 1_000_000_000
                            control["capture_return_elapsed_from_start_ack_s"] = elapsed
                            control["capture_return_within_two_seconds_of_start_ack"] = (
                                elapsed <= MAX_CAPTURE_RETURN_FROM_START_ACK_S
                            )
                            stop, wait_timeout, wait_elapsed = _read_e4_natural_stop(
                                source_ser,
                                tx_start_verified_monotonic_s=start_ack_monotonic,
                                tx_start_command_sent_monotonic_s=start_command_monotonic,
                            )
                            control["natural_stop_response_read_monotonic_ns"] = time.perf_counter_ns()
                            control["frame_stop_response"] = stop
                            control["natural_stop_wait_timeout_s"] = wait_timeout
                            control["natural_stop_wait_elapsed_s"] = wait_elapsed
                            control["natural_stop_verified"] = _frame_completion_passed(
                                stop, "fixed-ask-frame", 0,
                            ) and _shutdown_fields_passed(stop)
                            if not control["natural_stop_verified"]:
                                raise RuntimeError(f"Board B natural frame stop did not pass: {stop!r}")
                        elif source_enabled and (arm_command_sent or start_command_sent
                                                 or capture_exception is not None):
                            stop_line = _send_estop_once(source_ser, control)
                            if not _shutdown_fields_passed(stop_line):
                                raise RuntimeError("Board B ESTOP shutdown response was not verified")
                            raise RuntimeError("active/source setup failed; row is retained but cannot qualify")
                    except Exception as exc:
                        cleanup_errors.append(str(exc))
                        if not control["estop_command_sent"]:
                            try:
                                _send_estop_once(source_ser, control)
                            except Exception as estop_exc:
                                cleanup_errors.append(f"ESTOP attempt failed: {type(estop_exc).__name__}: {estop_exc}")

                    try:
                        final_info = _read_tx_info(source_ser)
                        final_gate = _query_gate(source_ser)
                        control["source_final_info"] = _public_info(final_info)
                        control["gate_after_capture"] = final_gate
                        control["source_command_trace"].append("TX GATE?")
                        if (not _source_safe_off(final_info)
                                or not _gate_off(final_gate, expected_version="0.1.19")):
                            if not control["estop_command_sent"]:
                                _send_estop_once(source_ser, control)
                            else:
                                cleanup_errors.append("source remained unsafe after its one TX ESTOP attempt")
                            final_info = _read_tx_info(source_ser)
                            final_gate = _query_gate(source_ser)
                            control["source_final_info"] = _public_info(final_info)
                            control["gate_after_capture"] = final_gate
                            control["source_command_trace"].append("TX GATE?")
                    except Exception as exc:
                        cleanup_errors.append(f"final Board B status failed: {type(exc).__name__}: {exc}")
                        final_info = {}
                        final_gate = ""

                    expected_slot = slot
                    validation = validate_source_control_record(
                        control,
                        expected_source_port=ports["Board B"],
                        expected_session_id=session_id,
                        expected_plan_sha256=plan_sha256,
                        expected_preflight_sha256=preflight_sha256,
                        expected_capture_id=capture_id,
                        expected_block_id=block_id,
                        expected_block_kind=block_kind,
                        expected_slot=expected_slot,
                    )
                    control["source_control_validation"] = validation
                    control["source_state_integrity"] = validation["result"]
                    if cleanup_errors:
                        control["cleanup_errors"] = cleanup_errors
                        control["source_state_integrity"] = "FAIL"

                    capture_path = _capture_receipt_path(prefix)
                    if capture_receipt is not None and capture_path.is_file():
                        _finalize_capture_receipt(capture_path, control)
                    replay_path = append_suffix(prefix, ".independent-replay.json")
                    replay_result = None
                    if capture_path.is_file():
                        try:
                            from replay_iqest_raw_register_capture import replay_capture
                            replay_result = replay_capture(capture_path, replay_path)
                        except Exception as exc:
                            cleanup_errors.append(
                                f"independent replay failed: {type(exc).__name__}: {exc}"
                            )

                    try:
                        idle_after = _query_idle(ports["Board A"])
                        idle_ok = idle_after.get("radio") == "off"
                    except Exception as exc:
                        idle_after = {"failure": f"{type(exc).__name__}: {exc}"}
                        idle_ok = False

                    row = {
                        "sequence": row_sequence,
                        "capture_id": capture_id,
                        "block_id": block_id,
                        "block_kind": block_kind,
                        "slot": slot,
                        "capture_receipt_file": capture_path.name if capture_path.exists() else None,
                        "capture_receipt_sha256": _hash(capture_path.read_bytes()) if capture_path.exists() else None,
                        "independent_replay_file": replay_path.name if replay_path.exists() else None,
                        "independent_replay_sha256": _hash(replay_path.read_bytes()) if replay_path.exists() else None,
                        "capture_result": capture_receipt.get("result") if isinstance(capture_receipt, dict) else None,
                        "independent_replay_result": replay_result.get("result") if isinstance(replay_result, dict) else None,
                        "source_control_validation": validation,
                        "source_off_after_row": (
                            _source_safe_off(final_info)
                            and _gate_off(final_gate, expected_version="0.1.19")
                        ),
                        "idle_board_off_after_row": idle_ok,
                        "capture_failure": ({
                            "type": type(capture_exception).__name__,
                            "message": str(capture_exception),
                            "partial_artifacts": getattr(capture_exception, "partial_artifacts", None),
                        } if capture_exception else None),
                        "cleanup_errors": cleanup_errors,
                    }
                    manifest["rows"].append(row)
                    manifest["completed_captures"] = len(manifest["rows"])
                    _write_json(manifest_path, manifest)

                    if (capture_exception is not None
                            or not isinstance(capture_receipt, dict)
                            or capture_receipt.get("result") != "PASS"
                            or not isinstance(replay_result, dict)
                            or replay_result.get("result") != "PASS"
                            or validation.get("result") != "PASS"
                            or not row["source_off_after_row"]
                            or not idle_ok):
                        if capture_exception:
                            failure = {"type": type(capture_exception).__name__,
                                       "message": str(capture_exception)}
                        else:
                            failure = {"type": "OperationalGateFailure",
                                       "message": f"row {capture_id} failed capture/replay/source/off-state gate"}
                        raise RuntimeError(f"source-association session stopped at {capture_id}: {failure['message']}")
                    current_control = None

                idle_after_block = _query_idle(ports["Board A"])
                if idle_after_block.get("radio") != "off":
                    raise RuntimeError(f"Board A ceased to be radio-off after block {block_id}")
    except KeyboardInterrupt:
        failure = {"type": "KeyboardInterrupt", "message": "operator interrupted the bounded session"}
        if source_ser is not None:
            try:
                current_info = _read_tx_info(source_ser)
                current_gate = _query_gate(source_ser)
                if (not _source_safe_off(current_info)
                        or not _gate_off(current_gate, expected_version="0.1.19")):
                    _send_estop_once(source_ser, current_control)
            except Exception as cleanup_exc:
                failure["source_cleanup_failure"] = f"{type(cleanup_exc).__name__}: {cleanup_exc}"
        try:
            disarm_rx(ports["Board C"])
        except Exception as cleanup_exc:
            failure["receiver_disarm_failure"] = f"{type(cleanup_exc).__name__}: {cleanup_exc}"
        if current_control is not None:
            current_control["operator_interrupted"] = True
            if current_control.get("estop_command_sent") is True:
                current_control["source_state_integrity"] = "FAIL"
            interrupted_prefix = output_dir / str(current_control.get("capture_id", "interrupted"))
            capture_path = _capture_receipt_path(interrupted_prefix)
            if capture_path.is_file():
                try:
                    _finalize_capture_receipt(capture_path, current_control)
                except Exception as cleanup_exc:
                    failure["partial_capture_receipt_failure"] = f"{type(cleanup_exc).__name__}: {cleanup_exc}"
            interrupted_row = {
                "capture_id": current_control.get("capture_id"),
                "slot": current_control.get("slot"),
                "source_control": current_control,
                "existing_files": sorted(path.name for path in output_dir.glob(
                    f"{current_control.get('capture_id')}*")),
            }
            manifest["interrupted_row"] = interrupted_row
    except Exception as exc:
        if failure is None:
            failure = {"type": type(exc).__name__, "message": str(exc)}
        if source_ser is not None:
            try:
                tx_info = _read_tx_info(source_ser)
                tx_gate = _query_gate(source_ser)
                if (not _source_safe_off(tx_info)
                        or not _gate_off(tx_gate, expected_version="0.1.19")):
                    _send_estop_once(source_ser, current_control)
            except Exception as cleanup_exc:
                failure["source_cleanup_failure"] = f"{type(cleanup_exc).__name__}: {cleanup_exc}"
        try:
            disarm_rx(ports["Board C"])
        except Exception as cleanup_exc:
            failure["receiver_disarm_failure"] = f"{type(cleanup_exc).__name__}: {cleanup_exc}"
    finally:
        runtime_postrun: dict[str, Any] = {}
        try:
            runtime_postrun["Board A"] = _query_idle(ports["Board A"])
            runtime_postrun["Board A_radio_off"] = runtime_postrun["Board A"].get("radio") == "off"
        except Exception as exc:
            runtime_postrun["Board A_failure"] = f"{type(exc).__name__}: {exc}"
            runtime_postrun["Board A_radio_off"] = False
        try:
            if source_ser is not None:
                tx_info = _read_tx_info(source_ser)
                tx_gate = _query_gate(source_ser)
                runtime_postrun["Board B"] = _public_info(tx_info)
                runtime_postrun["Board B_gate"] = tx_gate
                runtime_postrun["Board B_radio_off"] = (
                    _source_safe_off(tx_info)
                    and _gate_off(tx_gate, expected_version="0.1.19")
                )
        except Exception as exc:
            runtime_postrun["Board B_failure"] = f"{type(exc).__name__}: {exc}"
            runtime_postrun["Board B_radio_off"] = False
        try:
            runtime_postrun["Board C"] = _query_receiver_off(ports["Board C"])
            runtime_postrun["Board C_radio_off"] = runtime_postrun["Board C"].get("radio") == "off"
        except Exception as exc:
            runtime_postrun["Board C_failure"] = f"{type(exc).__name__}: {exc}"
            runtime_postrun["Board C_radio_off"] = False
        manifest["runtime_postrun"] = runtime_postrun
        manifest["completed_utc"] = _utc()
        manifest["failure"] = failure
        all_off = all(runtime_postrun.get(key) is True for key in (
            "Board A_radio_off", "Board B_radio_off", "Board C_radio_off",
        ))
        if failure is None and len(manifest["rows"]) == 72 and all_off:
            manifest["result"] = "CAPTURE_COMPLETE_REQUIRES_OFFLINE_FINALIZATION_AND_RESTORATION"
        else:
            manifest["result"] = "CAPTURE_INCOMPLETE"
        try:
            _write_json(manifest_path, manifest)
        finally:
            if source_ser is not None and source_ser.is_open:
                source_ser.close()

    return manifest


def _rx_provenance_for_capture(flash_receipt_path: Path, output_dir: Path,
                               receiver_port: str) -> dict[str, Any]:
    return _load_rx_flash(flash_receipt_path, output_dir, receiver_port)

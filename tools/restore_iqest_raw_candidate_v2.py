#!/usr/bin/env python3
"""Restore Board C's pinned rawburst image using the v1 preflight receipt schema."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_capture import identify_rawburst_port  # noqa: E402
from sdr8266.serialbench import _connect, candidates  # noqa: E402
from sdr8266.txcontrol import (_holdout_rawburst_info, _public_info, _read_tx_info,
                               _safe_shutdown)  # noqa: E402

PREFLIGHT_SCHEMA = "sdr8266-e4-board-c-v2-identity-preflight-v1"
ROLE_PREFLIGHT_SCHEMA = "sdr8266-iqest-source-association-preflight-v1"
FLASH_SCHEMA = "sdr8266-iqest-rawreg-flash-v1"
RESTORE_SCHEMA = "sdr8266-iqest-rawreg-restoration-v2"
ROM_IDENTITY_SCHEMA = "sdr8266-iqest-raw-candidate-rom-identity-v1"
RESTORE_SHA256 = "85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF"
RESTORE_BYTES = 284_288
EVIDENCE_DIR = ROOT / "evidence/physical/receiver-inference-002"
_RAWREG_BUILDS = {
    "rxrawreg160": "0.2.0-rawreg",
    "rxrawreg160timing": "0.2.1-rawreg",
    "rxrawreg160accept": "0.2.2-rawreg",
    "rxrawreg160diag460800": "0.2.3-rawreg",
}
_PORT_RE = re.compile(r"COM([1-9][0-9]*)\Z", re.IGNORECASE)
_SENSITIVE_LINE_RE = re.compile(
    r"(?im)^.*\b(?:mac(?: address)?|chip id|efuse id|serial number)\b.*$"
)
_WINDOWS_PATH_RE = re.compile(r"(?i)\b[A-Z]:\\(?:[^\s\"']+)")
ROLE_PREFLIGHT_MAX_AGE = timedelta(minutes=10)
ROM_IDENTITY_MAX_AGE = timedelta(hours=1)
_CHIP_ID_RE = re.compile(r"(?im)^\s*Chip ID:\s*(?:0x)?([0-9a-f]+)\s*$")


def _safe_diagnostic(text: str) -> str:
    """Retain actionable tool errors while dropping lines that may expose IDs."""
    redacted = _SENSITIVE_LINE_RE.sub("[hardware identifier line redacted]", text)
    redacted = _WINDOWS_PATH_RE.sub("[local path redacted]", redacted)
    return redacted[-2400:]


def _display_command(command: list[str]) -> list[str]:
    """Keep a reproducible command shape without recording local absolute paths."""
    displayed = ["python" if index == 0 else value for index, value in enumerate(command)]
    for index, value in enumerate(displayed):
        candidate = Path(value)
        if not candidate.is_absolute():
            continue
        try:
            displayed[index] = candidate.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            displayed[index] = candidate.name or "<local file>"
    return displayed


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def _live_board_a_b_off(baseline_preflight: dict[str, Any]) -> dict[str, Any]:
    """Recheck the idle board and source immediately before any restore write."""
    ports = baseline_preflight.get("ports_by_board")
    if (not isinstance(ports, dict)
            or set(ports) != {"Board A", "Board B", "Board C"}
            or len(set(ports.values())) != 3):
        raise ValueError("baseline preflight lacks a distinct Board A/B/C map")
    port_a, port_b = ports["Board A"], ports["Board B"]
    enumerated = {str(row.get("port", "")).upper() for row in candidates()}
    for board, port in (("Board A", port_a), ("Board B", port_b)):
        if not isinstance(port, str) or port.upper() not in enumerated:
            raise ValueError(f"{board} baseline locator is no longer an enumerated CH340")

    with _connect(port_a, 115200, timeout=0.25) as ser:
        board_a = _holdout_rawburst_info(ser)
    if (board_a.get("firmware") != "sdr8266-rawburst"
            or board_a.get("version") != "0.1.3"
            or board_a.get("cpu_mhz") != 80
            or board_a.get("flash_bytes") != 4 * 1024 * 1024
            or board_a.get("chip") != "ESP8266EX"
            or board_a.get("radio") != "off"):
        raise ValueError("Board A is not the pinned rawburst 0.1.3/off idle board")

    with _connect(port_b, 115200, timeout=0.25) as ser:
        board_b = _read_tx_info(ser)
        ser.reset_input_buffer()
        ser.write(b"TX GATE?\n")
        deadline = time.monotonic() + 2.0
        gate = ""
        while time.monotonic() < deadline:
            line = ser.readline().decode("ascii", errors="replace").strip()
            if line.startswith("TG ") or line.startswith("ERR "):
                gate = line
                break
    if (board_b.get("firmware") != "sdr8266-tx-fixed-2412"
            or board_b.get("version") != "0.1.18"
            or board_b.get("cpu_mhz") != 80
            or board_b.get("flash_bytes") != 4 * 1024 * 1024
            or board_b.get("chip") != "ESP8266EX"
            or board_b.get("radio") != "off"
            or type(board_b.get("tx_window_ms")) is not int
            or board_b.get("tx_window_ms") != 0
            or not _safe_shutdown(board_b)
            or gate != "TG 0 0 0 0"):
        raise ValueError("Board B is not the pinned TX 0.1.18/gate-off/radio-off source")
    return {
        "schema": "sdr8266-iqest-rawreg-restore-source-off-check-v1",
        "result": "PASS",
        "completed_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "ports_by_board": {key: ports[key] for key in ("Board A", "Board B", "Board C")},
        "devices_by_board": {"Board A": _public_info(board_a),
                             "Board B": _public_info(board_b)},
        "board_b_gate_response": gate,
        "board_c_identity": "verified by pinned ROM identity immediately before write",
    }


class RestoreCandidateError(RuntimeError):
    def __init__(self, message: str, receipt: dict[str, Any]):
        super().__init__(message)
        self.receipt = receipt


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _normalize_chip_id(value: str) -> str:
    text = value.strip().lower()
    if text.startswith("0x"):
        text = text[2:]
    if not text or re.fullmatch(r"[0-9a-f]+", text) is None:
        raise ValueError("ESP8266 chip ID did not contain hexadecimal digits")
    return text.lstrip("0") or "0"


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return value


def _validate_candidate_role_preflight(path: Path, port: str, receiver_version: str,
                                       now: datetime | None = None) -> dict[str, Any]:
    preflight = _read_json(path)
    if (preflight.get("schema") != ROLE_PREFLIGHT_SCHEMA
            or preflight.get("result") != "PASS"):
        raise ValueError("fresh candidate-role all-board preflight is not PASS")
    timestamp = preflight.get("completed_utc")
    if not isinstance(timestamp, str):
        raise ValueError("candidate-role preflight lacks completed_utc")
    completed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    if completed.tzinfo is None:
        raise ValueError("candidate-role preflight timestamp has no timezone")
    age = (now or datetime.now(timezone.utc)) - completed.astimezone(timezone.utc)
    if age < timedelta(seconds=-60) or age > ROLE_PREFLIGHT_MAX_AGE:
        raise ValueError("candidate-role preflight is older than ten minutes or has a future timestamp")
    ports = preflight.get("ports_by_board")
    devices = preflight.get("devices_by_board")
    if (not isinstance(ports, dict) or not isinstance(devices, dict)
            or set(ports) != {"Board A", "Board B", "Board C"}
            or set(devices) != {"Board A", "Board B", "Board C"}
            or ports.get("Board C") != port
            or len(set(ports.values())) != 3
            or preflight.get("serial_ports_opened") != [
                ports.get("Board A"), ports.get("Board B"), ports.get("Board C")
            ]
            or preflight.get("s3_endpoints_opened") is not False):
        raise ValueError("candidate-role preflight does not bind the distinct Board A/B/C port map")
    if any(not isinstance(devices[board], dict)
           or devices[board].get("port_locator") != ports[board]
           for board in ("Board A", "Board B", "Board C")):
        raise ValueError("candidate-role device port locators do not match the Board A/B/C map")
    receiver_baud = 460800 if receiver_version == "0.2.3-rawreg" else 115200
    expected = {
        "Board A": ("sdr8266-rawburst", "0.1.3", 80, 115200),
        "Board B": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
        "Board C": ("sdr8266-rx-iqest", receiver_version, 160, receiver_baud),
    }
    for board, (firmware, version, cpu_mhz, baud) in expected.items():
        device = devices[board]
        status = device.get("firmware_status") if isinstance(device, dict) else None
        if (not isinstance(status, dict)
                or device.get("radio_off_verified") is not True
                or status.get("chip") != "ESP8266EX"
                or status.get("flash_bytes") != 4 * 1024 * 1024
                or status.get("firmware") != firmware
                or status.get("version") != version
                or status.get("cpu_mhz") != cpu_mhz
                or (board == "Board C" and version == "0.2.3-rawreg"
                    and status.get("serial_baud") != baud)
                or ("serial_baud" in status and
                    (type(status.get("serial_baud")) is not int
                     or status.get("serial_baud") != baud))
                or status.get("radio") != "off"):
            raise ValueError(f"{board} lacks the expected candidate-session identity and radio-off status")
    board_b = devices["Board B"]
    tx_status = board_b["firmware_status"]
    if (type(tx_status.get("tx_window_ms")) is not int
            or tx_status.get("tx_window_ms") != 0
            or board_b.get("gate_response") != "TG 0 0 0 0"):
        raise ValueError("Board B must be restored to fixed TX 0.1.18 with its gate off")
    return preflight


def _validate_rom_identity(path: Path, port: str, identity_preflight_path: Path,
                           now: datetime | None = None) -> dict[str, Any]:
    receipt = _read_json(path)
    if (receipt.get("schema") != ROM_IDENTITY_SCHEMA
            or receipt.get("result") != "PASS"
            or receipt.get("board") != "Board C/right Wemos D1 mini"
            or receipt.get("port") != port
            or receipt.get("chip_family") != "ESP8266EX"
            or receipt.get("live_board_c_status_result") != "PASS"
            or receipt.get("identity_preflight_sha256") != _sha256(identity_preflight_path)):
        raise ValueError("fresh ROM identity receipt does not bind this Board C restoration session")
    digest = receipt.get("rom_chip_id_sha256")
    if not isinstance(digest, str) or re.fullmatch(r"[A-Fa-f0-9]{64}", digest) is None:
        raise ValueError("ROM identity receipt lacks a normalized chip-ID SHA-256")
    timestamp = receipt.get("completed_utc")
    if not isinstance(timestamp, str):
        raise ValueError("ROM identity receipt lacks completed_utc")
    completed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    if completed.tzinfo is None:
        raise ValueError("ROM identity timestamp has no timezone")
    age = (now or datetime.now(timezone.utc)) - completed.astimezone(timezone.utc)
    if age < timedelta(seconds=-60) or age > ROM_IDENTITY_MAX_AGE:
        raise ValueError("ROM identity receipt is older than one hour or has a future timestamp")
    return receipt


def validate_inputs(port: str, image_path: Path, restore_build_receipt_path: Path,
                    candidate_build_receipt_path: Path,
                    identity_receipt_path: Path, flash_receipt_path: Path,
                    output_path: Path, candidate_role_preflight_path: Path | None,
                    rom_identity_receipt_path: Path,
                    now: datetime | None = None, recovery_mode: bool = False
                    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    normalized_port = port.strip().upper()
    if _PORT_RE.fullmatch(normalized_port) is None:
        raise ValueError("port must be an explicit COM locator")
    output_path = output_path.resolve()
    if EVIDENCE_DIR.resolve() not in output_path.parents:
        raise ValueError("restoration receipt must be saved in the receiver-inference-002 evidence directory")
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite {output_path}")
    image_path = image_path.resolve()
    restore_build_receipt_path = restore_build_receipt_path.resolve()
    candidate_build_receipt_path = candidate_build_receipt_path.resolve()
    identity_receipt_path = identity_receipt_path.resolve()
    flash_receipt_path = flash_receipt_path.resolve()
    if candidate_role_preflight_path is not None:
        candidate_role_preflight_path = candidate_role_preflight_path.resolve()
    rom_identity_receipt_path = rom_identity_receipt_path.resolve()
    if not image_path.is_file():
        raise FileNotFoundError(image_path)

    restore_build = _read_json(restore_build_receipt_path)
    if (restore_build.get("result") != "PASS" or restore_build.get("bytes") != RESTORE_BYTES
            or restore_build.get("sha256") != RESTORE_SHA256
            or restore_build.get("specimen") != "rx-rawburst-460800-0.1.5"):
        raise ValueError("restoration build receipt is not the pinned rawburst 0.1.5 image")
    if image_path.stat().st_size != RESTORE_BYTES or _sha256(image_path) != RESTORE_SHA256:
        raise ValueError("restoration image does not match the pinned 284,288-byte SHA-256")

    candidate_build = _read_json(candidate_build_receipt_path)
    candidate_image = candidate_build.get("image") or {}
    candidate_version = _RAWREG_BUILDS.get(str(candidate_build.get("environment")))
    if (candidate_build.get("schema") != "sdr8266-iqest-raw-register-build-v1"
            or candidate_build.get("result") != "PASS"
            or candidate_version is None
            or candidate_build.get("cpu_mhz") != 160
            or candidate_build.get("firmware_version") != candidate_version
            or (candidate_version == "0.2.3-rawreg"
                and candidate_build.get("serial_baud") != 460800)
            or not candidate_image.get("sha256") or not candidate_image.get("bytes")):
        raise ValueError("candidate build receipt is not a PASS for a pinned 160 MHz raw-register profile")

    preflight = _read_json(identity_receipt_path)
    if preflight.get("schema") != PREFLIGHT_SCHEMA or preflight.get("result") != "PASS":
        raise ValueError("three-board identity/off preflight is not PASS")
    baseline_ports = preflight.get("ports_by_board")
    if (not isinstance(baseline_ports, dict)
            or set(baseline_ports) != {"Board A", "Board B", "Board C"}
            or len(set(baseline_ports.values())) != 3
            or baseline_ports.get("Board C") != normalized_port):
        raise ValueError("restoration COM port does not match Board C in the identity preflight")
    for board in ("Board A", "Board B", "Board C"):
        device = preflight.get("devices_by_board", {}).get(board, {})
        status = device.get("firmware_status") or {}
        if (device.get("status_result") != "PASS" or device.get("radio_off_verified") is not True
                or status.get("chip") != "ESP8266EX"
                or status.get("flash_bytes") != 4 * 1024 * 1024):
            raise ValueError(f"{board} lacks the pinned ESP8266 identity and radio-off preflight")
    a_status = preflight["devices_by_board"]["Board A"]["firmware_status"]
    b_device = preflight["devices_by_board"]["Board B"]
    b_status = b_device["firmware_status"]
    if (a_status.get("firmware") != "sdr8266-rawburst"
            or a_status.get("version") != "0.1.3"
            or a_status.get("cpu_mhz") != 80):
        raise ValueError("Board A did not start the session on the pinned rawburst 0.1.3 idle profile")
    if (b_status.get("firmware") != "sdr8266-tx-fixed-2412"
            or b_status.get("version") != "0.1.18"
            or b_status.get("cpu_mhz") != 80
            or b_status.get("tx_window_ms") != 0
            or not _safe_shutdown(b_status)):
        raise ValueError("Board B did not start the session on the pinned TX 0.1.18/gate-off profile")
    c_status = preflight["devices_by_board"]["Board C"]["firmware_status"]
    if (c_status.get("firmware") != "sdr8266-rawburst"
            or c_status.get("version") != "0.1.5"
            or c_status.get("cpu_mhz") != 160
            or c_status.get("serial_baud") != 460800):
        raise ValueError("Board C did not start the session on the pinned rawburst 0.1.5 profile")

    flashed = _read_json(flash_receipt_path)
    if (flashed.get("schema") != FLASH_SCHEMA
            or flashed.get("result") not in {"PASS", "FAIL", "INCONCLUSIVE"}
            or flashed.get("port") != normalized_port
            or flashed.get("board") != "Board C/right Wemos D1 mini"
            or flashed.get("firmware_version") != candidate_version
            or flashed.get("cpu_mhz") != 160
            or (candidate_version == "0.2.3-rawreg"
                and flashed.get("serial_baud") != 460800)
            or flashed.get("flash_bytes") != 4 * 1024 * 1024
            or flashed.get("preflight_result") != "PASS"
            or flashed.get("preflight_radio_off") is not True
            or flashed.get("image_sha256") != candidate_image.get("sha256")
            or flashed.get("image_bytes") != candidate_image.get("bytes")
            or flashed.get("build_receipt_sha256") != _sha256(candidate_build_receipt_path)
            or flashed.get("identity_preflight_sha256") != _sha256(identity_receipt_path)):
        raise ValueError("candidate flash receipt does not bind the verified Board C session")
    if flashed.get("result") == "PASS" and (
            flashed.get("readback_result") != "PASS"
            or flashed.get("image_sha256") != flashed.get("readback_sha256")):
        raise ValueError("PASS candidate flash receipt lacks matching exact readback")
    if recovery_mode:
        if candidate_role_preflight_path is not None:
            raise ValueError("ROM recovery mode must not rely on a candidate application preflight")
        current_preflight = None
    else:
        if candidate_role_preflight_path is None:
            raise ValueError("normal restoration requires a fresh candidate-role A/B/C preflight")
        current_preflight = _validate_candidate_role_preflight(
            candidate_role_preflight_path, normalized_port, candidate_version, now
        )
    rom_identity = _validate_rom_identity(
        rom_identity_receipt_path, normalized_port, identity_receipt_path, now
    )
    return restore_build, candidate_build, preflight, flashed, current_preflight, rom_identity


def restore_candidate(port: str, image_path: Path, build_receipt_path: Path,
                      candidate_build_receipt_path: Path, identity_receipt_path: Path,
                      flash_receipt_path: Path, candidate_role_preflight_path: Path | None,
                      rom_identity_receipt_path: Path, output_path: Path,
                      runner: Callable[..., Any] = subprocess.run,
                      status_reader: Callable[[str, int], dict[str, Any]] = identify_rawburst_port,
                      source_off_reader: Callable[[dict[str, Any]], dict[str, Any]] = _live_board_a_b_off,
                      recovery_mode: bool = False,
                      esptool_version: str | None = None) -> dict[str, Any]:
    restore_build, _candidate_build, preflight, flashed, current_preflight, rom_identity = validate_inputs(
        port, image_path, build_receipt_path, candidate_build_receipt_path, identity_receipt_path,
        flash_receipt_path, output_path, candidate_role_preflight_path,
        rom_identity_receipt_path, recovery_mode=recovery_mode,
    )
    normalized_port = port.strip().upper()
    image_path = image_path.resolve()
    build_receipt_path = build_receipt_path.resolve()
    candidate_build_receipt_path = candidate_build_receipt_path.resolve()
    identity_receipt_path = identity_receipt_path.resolve()
    flash_receipt_path = flash_receipt_path.resolve()
    if candidate_role_preflight_path is not None:
        candidate_role_preflight_path = candidate_role_preflight_path.resolve()
    actual_esptool = esptool_version or importlib.metadata.version("esptool")
    if actual_esptool != "4.14.0":
        raise ValueError(f"esptool 4.14.0 is required; found {actual_esptool}")

    receipt: dict[str, Any] = {
        "schema": RESTORE_SCHEMA,
        "claim_class": "PHYSICAL-FLASH-READBACK-AND-STATUS",
        "result": "IN_PROGRESS",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "board": "Board C/right Wemos D1 mini",
        "port": normalized_port,
        "recovery_mode": recovery_mode,
        "preflight_file": identity_receipt_path.name,
        "preflight_sha256": _sha256(identity_receipt_path),
        "candidate_role_preflight_file": (
            candidate_role_preflight_path.name if candidate_role_preflight_path else None
        ),
        "candidate_role_preflight_sha256": (
            _sha256(candidate_role_preflight_path) if candidate_role_preflight_path else None
        ),
        "candidate_role_preflight_completed_utc": (
            current_preflight["completed_utc"] if current_preflight else None
        ),
        "rom_identity_receipt_file": rom_identity_receipt_path.name,
        "rom_identity_receipt_sha256": _sha256(rom_identity_receipt_path),
        "rom_chip_id_sha256_expected": rom_identity["rom_chip_id_sha256"].upper(),
        "rom_chip_id_sha256_observed": None,
        "rom_identity_match": "NOT-RUN",
        "candidate_flash_receipt_file": flash_receipt_path.name,
        "candidate_flash_receipt_sha256": _sha256(flash_receipt_path),
        "candidate_image_sha256": flashed["image_sha256"],
        "restore_firmware": "sdr8266-rawburst 0.1.5",
        "restore_cpu_mhz": 160,
        "restore_serial_baud": 460800,
        "restore_flash_bytes": 4 * 1024 * 1024,
        "restore_image_file": image_path.name,
        "restore_image_bytes": image_path.stat().st_size,
        "restore_image_sha256": _sha256(image_path),
        "restore_build_receipt_sha256": _sha256(build_receipt_path),
        "candidate_build_receipt_sha256": _sha256(candidate_build_receipt_path),
        "esptool_version": actual_esptool,
        "write_flash_result": "NOT-RUN",
        "readback_result": "NOT-RUN",
        "readback_sha256": None,
        "radio_off_verified": False,
        "prewrite_source_off_check": {"result": "NOT-RUN"},
        "status": None,
        "commands": [],
        "failure": None,
    }
    output_path = output_path.resolve()
    _atomic_json(output_path, receipt)

    def persist() -> None:
        receipt["updated_utc"] = datetime.now(timezone.utc).isoformat(
            timespec="milliseconds").replace("+00:00", "Z")
        _atomic_json(output_path, receipt)

    def run_step(name: str, args: list[str]) -> subprocess.CompletedProcess[str]:
        command = [sys.executable, "-m", "esptool", "--chip", "esp8266"] + args
        step: dict[str, Any] = {
            "step": name, "command": _display_command(command), "result": "IN_PROGRESS"
        }
        receipt["commands"].append(step)
        persist()
        try:
            result = runner(command, cwd=ROOT, text=True, capture_output=True, check=False)
        except OSError as exc:
            step["result"] = "INCONCLUSIVE"
            step["diagnostic_excerpt"] = _safe_diagnostic(str(exc))
            if name == "write_flash_verify":
                receipt["write_flash_result"] = "INCONCLUSIVE"
            persist()
            raise RestoreCandidateError(
                _safe_diagnostic(f"esptool {name} could not start: {exc}"), receipt
            ) from exc
        stdout = result.stdout.encode("utf-8", errors="replace")
        stderr = result.stderr.encode("utf-8", errors="replace")
        step.update({
            "returncode": result.returncode,
            "stdout_bytes": len(stdout),
            "stderr_bytes": len(stderr),
            "stdout_sha256": hashlib.sha256(stdout).hexdigest().upper(),
            "stderr_sha256": hashlib.sha256(stderr).hexdigest().upper(),
            "diagnostic_excerpt": _safe_diagnostic(result.stdout + "\n" + result.stderr),
            "result": "PASS" if result.returncode == 0 else "FAIL",
        })
        persist()
        if result.returncode != 0:
            if name == "write_flash_verify":
                receipt["write_flash_result"] = "FAIL"
            elif name == "read_flash":
                receipt["readback_result"] = "INCONCLUSIVE"
            raise RestoreCandidateError(f"esptool {name} failed with exit code {result.returncode}", receipt)
        return result

    try:
        rom_result = run_step("rom_identity_chip_id", [
            "--port", normalized_port, "chip_id",
        ])
        rom_output = rom_result.stdout + "\n" + rom_result.stderr
        if re.search(r"(?im)^\s*Chip is ESP8266EX\b", rom_output) is None:
            raise RestoreCandidateError(
                "pre-write esptool query did not positively identify ESP8266EX", receipt
            )
        match = _CHIP_ID_RE.search(rom_output)
        if match is None:
            raise RestoreCandidateError("pre-write esptool query lacks a ROM chip ID", receipt)
        observed_rom_hash = hashlib.sha256(
            _normalize_chip_id(match.group(1)).encode("ascii")
        ).hexdigest().upper()
        receipt["rom_chip_id_sha256_observed"] = observed_rom_hash
        receipt["rom_identity_match"] = (
            "PASS" if observed_rom_hash == receipt["rom_chip_id_sha256_expected"] else "FAIL"
        )
        if receipt["rom_identity_match"] != "PASS":
            raise RestoreCandidateError("pre-write ROM chip identity differs from the pinned Board C", receipt)
        run_step("image_info", ["image_info", str(image_path)])
        receipt["prewrite_source_off_check"] = {"result": "IN_PROGRESS"}
        persist()
        try:
            source_off = source_off_reader(preflight)
        except Exception as exc:
            receipt["prewrite_source_off_check"] = {
                "result": "FAIL", "diagnostic": _safe_diagnostic(f"{type(exc).__name__}: {exc}"),
            }
            receipt["result"] = "BLOCKED"
            persist()
            raise RestoreCandidateError(
                "fresh Board A/B source-off check failed; Board C flash write was not attempted",
                receipt,
            ) from exc
        if source_off.get("result") != "PASS":
            receipt["prewrite_source_off_check"] = {
                "result": "FAIL", "diagnostic": "live source-off check did not PASS",
            }
            receipt["result"] = "BLOCKED"
            persist()
            raise RestoreCandidateError(
                "fresh Board A/B source-off check failed; Board C flash write was not attempted",
                receipt,
            )
        receipt["prewrite_source_off_check"] = source_off
        persist()
        run_step("write_flash_verify", ["--port", normalized_port, "--baud", "115200",
                                        "write_flash", "--verify", "0x0", str(image_path)])
        receipt["write_flash_result"] = "PASS"
        receipt["readback_result"] = "IN_PROGRESS"
        persist()
        with tempfile.TemporaryDirectory(prefix="sdr8266-rawreg-restore-readback-") as temp_dir:
            readback_path = Path(temp_dir) / "readback.bin"
            run_step("read_flash", ["--port", normalized_port, "--baud", "115200",
                                     "read_flash", "0x0", str(RESTORE_BYTES), str(readback_path)])
            readback_hash = _sha256(readback_path)
        receipt["readback_sha256"] = readback_hash
        receipt["readback_result"] = "PASS" if readback_hash == RESTORE_SHA256 else "FAIL"
        if readback_hash != RESTORE_SHA256:
            raise RestoreCandidateError("restoration readback SHA-256 differs from the pinned image", receipt)

        info = status_reader(normalized_port, 460800)
        if (info.get("firmware") != "sdr8266-rawburst" or info.get("version") != "0.1.5"
                or info.get("chip") != "ESP8266EX" or info.get("flash_bytes") != 4 * 1024 * 1024
                or info.get("cpu_mhz") != 160 or info.get("serial_baud") != 460800
                or info.get("radio") != "off" or info.get("map_safe") is not True):
            raise RestoreCandidateError("restored Board C status does not match rawburst 0.1.5/off", receipt)
        receipt["status"] = {
            key: info.get(key) for key in (
                "firmware", "version", "chip", "flash_bytes", "cpu_mhz", "serial_baud",
                "radio", "map_safe", "rx_pll_offset_units",
            )
        }
        receipt["radio_off_verified"] = True
        receipt["result"] = "PASS"
    except KeyboardInterrupt:
        receipt["result"] = "INTERRUPTED"
        receipt["failure"] = "operator interrupt; current esptool step outcome may be unknown"
        for step in receipt.get("commands", []):
            if step.get("result") == "IN_PROGRESS":
                step["result"] = "INTERRUPTED"
        if receipt.get("write_flash_result") == "NOT-RUN":
            active_write = any(step.get("step") == "write_flash_verify"
                               and step.get("result") == "INTERRUPTED"
                               for step in receipt.get("commands", []))
            if active_write:
                receipt["write_flash_result"] = "INCONCLUSIVE"
        if receipt.get("readback_result") == "IN_PROGRESS":
            receipt["readback_result"] = "INCONCLUSIVE"
        receipt["completed_utc"] = datetime.now(timezone.utc).isoformat(
            timespec="milliseconds").replace("+00:00", "Z")
        persist()
        raise
    except RestoreCandidateError as exc:
        receipt = exc.receipt
        receipt["failure"] = _safe_diagnostic(str(exc))
        if receipt.get("readback_result") == "IN_PROGRESS":
            receipt["readback_result"] = "INCONCLUSIVE"
        if receipt.get("result") != "BLOCKED":
            receipt["result"] = "INCONCLUSIVE"
    except Exception as exc:
        if receipt.get("readback_result") == "IN_PROGRESS":
            receipt["readback_result"] = "INCONCLUSIVE"
        receipt["failure"] = _safe_diagnostic(f"{type(exc).__name__}: {exc}")
        receipt["result"] = "INCONCLUSIVE"

    receipt["completed_utc"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    persist()
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="the Board C locator recorded in the preflight")
    parser.add_argument("--image", type=Path, required=True, help="local rawburst 0.1.5 / 160 MHz image")
    parser.add_argument("--restore-build-receipt", type=Path, required=True)
    parser.add_argument("--candidate-build-receipt", type=Path, required=True)
    parser.add_argument("--identity-preflight", type=Path, required=True)
    parser.add_argument("--flash-receipt", type=Path, required=True,
                        help="verified candidate flash receipt linking this Board C session")
    parser.add_argument("--candidate-role-preflight", type=Path,
                        help="fresh candidate app A/B/C preflight (required outside ROM recovery mode)")
    parser.add_argument("--recovery-mode", action="store_true",
                        help=("restore Board C when candidate application INFO is unavailable; "
                              "the tool still checks ROM identity and live Board A/B source-off "
                              "before writing the pinned .15 image"))
    parser.add_argument("--rom-identity-receipt", type=Path, required=True,
                        help="fresh hashed Board C ROM identity receipt made before candidate flashing")
    parser.add_argument("--output", type=Path, required=True,
                        help="new restoration receipt under evidence/physical/receiver-inference-002")
    args = parser.parse_args()
    try:
        receipt = restore_candidate(args.port, args.image, args.restore_build_receipt,
                                    args.candidate_build_receipt, args.identity_preflight,
                                    args.flash_receipt, args.candidate_role_preflight,
                                    args.rom_identity_receipt, args.output,
                                    recovery_mode=args.recovery_mode)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        output_path = args.output.resolve()
        if (EVIDENCE_DIR.resolve() in output_path.parents and not output_path.exists()):
            failure_receipt = {
                "schema": RESTORE_SCHEMA,
                "claim_class": "PHYSICAL-FLASH-READBACK-AND-STATUS",
                "result": "BLOCKED",
                "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "completed_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "board": "Board C/right Wemos D1 mini",
                "port": args.port.strip().upper(),
                "write_flash_result": "NOT-RUN",
                "readback_result": "NOT-RUN",
                "radio_off_verified": False,
                "commands": [],
                "failure": _safe_diagnostic(f"{type(exc).__name__}: {exc}"),
                "scope": "Input/version validation failed before any restoration command ran.",
            }
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(failure_receipt, indent=2, sort_keys=True) + "\n",
                                   encoding="utf-8", newline="\n")
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

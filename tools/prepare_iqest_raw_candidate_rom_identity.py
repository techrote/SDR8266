#!/usr/bin/env python3
"""Bind Board C's fresh baseline receipt to a hashed ESP8266 ROM identity."""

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
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_ROOT = ROOT / "evidence" / "physical"
if str(ROOT / "python") not in sys.path:
    sys.path.insert(0, str(ROOT / "python"))

try:
    from sdr8266.rawburst_capture import identify_rawburst_port
    from sdr8266.serialbench import validate_candidate
except ImportError:  # pragma: no cover - dependencies are present in the project environment
    identify_rawburst_port = None  # type: ignore[assignment]
    validate_candidate = None  # type: ignore[assignment]

BASELINE_SCHEMA = "sdr8266-e4-board-c-v2-identity-preflight-v1"
ROM_IDENTITY_SCHEMA = "sdr8266-iqest-raw-candidate-rom-identity-v1"
BOARD_C = "Board C/right Wemos D1 mini"
EXPECTED_PROFILES = {
    "Board A": ("sdr8266-rawburst", "0.1.3", 80),
    "Board B": ("sdr8266-tx-fixed-2412", "0.1.18", 80),
    "Board C": ("sdr8266-rawburst", "0.1.5", 160),
}
FRESHNESS = timedelta(hours=1)
PORT_RE = re.compile(r"COM([1-9][0-9]*)\Z", re.IGNORECASE)
SHA256_RE = re.compile(r"[A-Fa-f0-9]{64}\Z")
CHIP_ID_RE = re.compile(r"(?im)^\s*Chip ID:\s*(?:0x)?([0-9a-f]+)\s*$")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_text(value: datetime | None = None) -> str:
    return (value or _utc_now()).astimezone(timezone.utc).isoformat(
        timespec="microseconds"
    ).replace("+00:00", "Z")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return value


def _safe_output_path(path: Path) -> Path:
    output = path.resolve()
    if not output.is_relative_to(EVIDENCE_ROOT.resolve()):
        raise ValueError("ROM identity receipt output must remain inside evidence/physical")
    if output.exists():
        raise FileExistsError(f"refusing to overwrite existing receipt {output}")
    return output


def _write_new_receipt(path: Path, receipt: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(receipt, indent=2, sort_keys=True) + "\n")


def _update_receipt(path: Path, receipt: dict[str, Any]) -> None:
    payload = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, path)
    finally:
        try:
            temporary_path.unlink()
        except FileNotFoundError:
            pass


def _check_fresh_timestamp(receipt: dict[str, Any], now: datetime,
                           description: str) -> str:
    timestamp = receipt.get("completed_utc")
    if not isinstance(timestamp, str):
        raise ValueError(f"{description} lacks completed_utc")
    try:
        completed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{description} completed_utc is invalid") from exc
    if completed.tzinfo is None:
        raise ValueError(f"{description} timestamp has no timezone")
    age = now.astimezone(timezone.utc) - completed.astimezone(timezone.utc)
    if age < timedelta(0) or age > FRESHNESS:
        raise ValueError(f"{description} is older than one hour or has a future timestamp")
    return timestamp


def _check_created_timestamp(receipt: dict[str, Any], completed_text: str,
                             now: datetime, description: str) -> str:
    timestamp = receipt.get("created_utc")
    if not isinstance(timestamp, str):
        raise ValueError(f"{description} lacks created_utc")
    try:
        created = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        completed = datetime.fromisoformat(completed_text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{description} created_utc is invalid") from exc
    if created.tzinfo is None:
        raise ValueError(f"{description} created_utc has no timezone")
    if completed.tzinfo is None:
        raise ValueError(f"{description} completed_utc has no timezone")
    created = created.astimezone(timezone.utc)
    completed = completed.astimezone(timezone.utc)
    if created > now.astimezone(timezone.utc):
        raise ValueError(f"{description} created_utc is future-dated")
    if created > completed:
        raise ValueError(f"{description} was completed before it was created")
    return timestamp


def validate_baseline(port: str, identity_preflight_path: Path,
                      now: datetime | None = None) -> tuple[str, dict[str, Any], str]:
    normalized_port = port.strip().upper()
    if PORT_RE.fullmatch(normalized_port) is None:
        raise ValueError("port must be an explicit COM locator")
    identity_preflight_path = identity_preflight_path.resolve()
    if not identity_preflight_path.is_file():
        raise FileNotFoundError(identity_preflight_path)
    preflight = _read_json(identity_preflight_path)
    if preflight.get("schema") != BASELINE_SCHEMA or preflight.get("result") != "PASS":
        raise ValueError("fresh Board A/B/C identity and radio-off preflight is not PASS")

    ports = preflight.get("ports_by_board")
    devices = preflight.get("devices_by_board")
    if not isinstance(ports, dict) or not isinstance(devices, dict):
        raise ValueError("identity preflight lacks Board A/B/C role mappings")
    if set(ports) != set(EXPECTED_PROFILES) or set(devices) != set(EXPECTED_PROFILES):
        raise ValueError("identity preflight does not contain the expected Board A/B/C roles")
    normalized_ports = {board: str(ports.get(board, "")).strip().upper()
                        for board in EXPECTED_PROFILES}
    if any(PORT_RE.fullmatch(value) is None for value in normalized_ports.values()):
        raise ValueError("identity preflight contains an invalid COM locator")
    if len(set(normalized_ports.values())) != 3:
        raise ValueError("identity preflight Board A/B/C ports are not distinct")
    if normalized_ports["Board C"] != normalized_port:
        raise ValueError("explicit ROM identity port does not match Board C in the identity preflight")
    if normalized_port in {normalized_ports["Board A"], normalized_ports["Board B"]}:
        raise ValueError("selected ROM identity port is assigned to another board role")

    for board, (firmware, version, cpu_mhz) in EXPECTED_PROFILES.items():
        device = devices.get(board)
        status = device.get("firmware_status") if isinstance(device, dict) else None
        if (not isinstance(device, dict) or device.get("status_result") != "PASS"
                or device.get("radio_off_verified") is not True
                or not isinstance(status, dict)
                or status.get("chip") != "ESP8266EX"
                or status.get("flash_bytes") != 4 * 1024 * 1024
                or status.get("firmware") != firmware
                or status.get("version") != version
                or status.get("cpu_mhz") != cpu_mhz
                or status.get("radio") != "off"):
            raise ValueError(f"{board} identity does not match its radio-off baseline profile")
    c_status = devices["Board C"]["firmware_status"]
    if c_status.get("serial_baud") != 460800:
        raise ValueError("Board C baseline is not rawburst 0.1.5 at 460800 baud")

    enumeration = preflight.get("enumeration")
    selected = (enumeration.get("selected_endpoints")
                if isinstance(enumeration, dict) else None)
    c_endpoint = selected.get("Board C") if isinstance(selected, dict) else None
    if (not isinstance(c_endpoint, dict)
            or c_endpoint.get("port_locator", "").strip().upper() != normalized_port
            or c_endpoint.get("ch340_verified") is not True
            or c_endpoint.get("usb_vid_pid") != "1A86:7523"):
        raise ValueError("Board C is not bound to a selected CH340 endpoint in the identity preflight")
    if preflight.get("physical_operations", {}).get("flash_write") is not False:
        raise ValueError("identity preflight records a flash write and cannot serve as the baseline")

    observed_now = now or _utc_now()
    timestamp = _check_fresh_timestamp(preflight, observed_now, "identity preflight")
    _check_created_timestamp(preflight, timestamp, observed_now, "identity preflight")
    return normalized_port, preflight, timestamp


def _normalize_chip_id(value: str) -> str:
    normalized = value.strip().lower()
    if normalized.startswith("0x"):
        normalized = normalized[2:]
    if not normalized or re.fullmatch(r"[0-9a-f]+", normalized) is None:
        raise ValueError("ESP8266 chip ID did not contain hexadecimal digits")
    return normalized.lstrip("0") or "0"


def _display_command(command: list[str]) -> list[str]:
    shown = list(command)
    if shown:
        shown[0] = "python"
    for index, item in enumerate(shown):
        candidate = Path(item)
        if not candidate.is_absolute():
            continue
        try:
            shown[index] = candidate.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            shown[index] = candidate.name or "<local file>"
    return shown


def _stream_text(value: str | bytes | None) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value or ""


def _stream_bytes(value: str | bytes | None) -> bytes:
    return value if isinstance(value, bytes) else _stream_text(value).encode("utf-8", errors="replace")


def _sanitized_excerpt(text: str) -> str:
    retained: list[str] = []
    for line in text.splitlines():
        if re.search(
                r"(?i)\b(?:mac(?:\s+address)?|chip[\s_-]*id|efuse(?:[\s_-]*id)?|"
                r"flash[\s_-]*id|serial[\s_-]*(?:number|no\.?))\b"
                r"\s*(?:[:=]\s*|\s+)(?:0x)?[0-9a-f:.-]{6,}", line):
            retained.append("[hardware identifier line redacted]")
        else:
            retained.append(line)
    safe = "\n".join(retained)
    safe = re.sub(r"(?i)\b[A-Z]:\\(?:[^\s\"']+)", "[local path redacted]", safe)
    return safe[-1200:]


def _safe_failure(value: object) -> str:
    message = _sanitized_excerpt(str(value))
    return message or "operation failed; diagnostic content was redacted"


def probe_rom_identity(port: str, commands: list[dict[str, Any]],
                       runner: Callable[..., Any] = subprocess.run,
                       step: str = "chip_id") -> tuple[str, dict[str, Any]]:
    command = [sys.executable, "-m", "esptool", "--chip", "esp8266",
               "--port", port, "chip_id"]
    record: dict[str, Any] = {
        "step": step,
        "command": _display_command(command),
        "state": "IN_PROGRESS",
    }
    commands.append(record)
    try:
        result = runner(command, cwd=ROOT, text=True, capture_output=True, check=False)
    except KeyboardInterrupt:
        record["state"] = "INTERRUPTED"
        raise
    except Exception as exc:
        record.update({"state": "ERROR", "failure": _safe_failure(exc)})
        raise RuntimeError(f"esptool chip_id could not start: {exc}") from exc

    stdout = _stream_bytes(getattr(result, "stdout", ""))
    stderr = _stream_bytes(getattr(result, "stderr", ""))
    stdout_text = _stream_text(getattr(result, "stdout", ""))
    stderr_text = _stream_text(getattr(result, "stderr", ""))
    combined = stdout_text + "\n" + stderr_text
    record.update({
        "state": "COMPLETE",
        "returncode": result.returncode,
        "stdout_bytes": len(stdout),
        "stdout_sha256": _sha256_bytes(stdout),
        "stderr_bytes": len(stderr),
        "stderr_sha256": _sha256_bytes(stderr),
    })
    if result.returncode != 0:
        raise RuntimeError(f"esptool chip_id failed with exit code {result.returncode}")
    if re.search(r"(?im)^\s*Chip is ESP8266EX\b", combined) is None:
        raise RuntimeError("esptool chip_id did not positively identify the selected ESP8266EX")
    match = CHIP_ID_RE.search(combined)
    if match is None:
        raise RuntimeError("esptool chip_id did not return a ROM chip ID")
    normalized_id = _normalize_chip_id(match.group(1))
    identity_sha256 = _sha256_bytes(normalized_id.encode("ascii"))
    return identity_sha256, {
        "chip_family": "ESP8266EX",
        "rom_chip_id_sha256": identity_sha256,
    }


def _validate_live_board_c_status(info: dict[str, Any]) -> None:
    if (not isinstance(info, dict)
            or info.get("firmware") != "sdr8266-rawburst"
            or info.get("version") != "0.1.5"
            or info.get("chip") != "ESP8266EX"
            or info.get("flash_bytes") != 4 * 1024 * 1024
            or info.get("cpu_mhz") != 160
            or info.get("serial_baud") != 460800
            or info.get("radio") != "off"
            or info.get("map_safe") is not True):
        raise ValueError(
            "live Board C status does not match rawburst 0.1.5/160MHz/4MiB/off/map-safe"
        )


def prepare_rom_identity(port: str, identity_preflight_path: Path, output_path: Path,
                         runner: Callable[..., Any] = subprocess.run,
                         port_validator: Callable[[str], None] | None = None,
                         status_reader: Callable[[str, int], dict[str, Any]] | None = None,
                         esptool_version: str | None = None,
                         now: datetime | None = None) -> dict[str, Any]:
    output_path = _safe_output_path(output_path)
    normalized_port = port.strip().upper()
    receipt: dict[str, Any] = {
        "schema": ROM_IDENTITY_SCHEMA,
        "claim_class": "PHYSICAL-READ-ONLY-ROM-IDENTITY",
        "result": "IN_PROGRESS",
        "created_utc": _utc_text(),
        "board": BOARD_C,
        "port": normalized_port,
        "chip_family": None,
        "rom_chip_id_sha256": None,
        "live_board_c_status_result": "NOT-RUN",
        "identity_preflight_file": Path(identity_preflight_path).name,
        "identity_preflight_sha256": None,
        "identity_preflight_completed_utc": None,
        "esptool_version": None,
        "commands": [],
        "failure": None,
        "scope": "The selected Board C CH340 is revalidated and its rawburst 0.1.5/off status is read immediately before one esptool 4.14.0 chip_id query. Only the normalized ROM chip-ID hash and sanitized command metadata are retained; no flash, capture, reset command, TX, or RF measurement is performed.",
    }
    _write_new_receipt(output_path, receipt)
    try:
        normalized_port, preflight, baseline_completed = validate_baseline(
            normalized_port, identity_preflight_path, now
        )
        identity_preflight_path = Path(identity_preflight_path).resolve()
        actual_esptool = esptool_version or importlib.metadata.version("esptool")
        if actual_esptool != "4.14.0":
            raise ValueError(f"esptool 4.14.0 is required; found {actual_esptool}")
        receipt.update({
            "port": normalized_port,
            "identity_preflight_sha256": _sha256_file(identity_preflight_path),
            "identity_preflight_completed_utc": baseline_completed,
            "esptool_version": actual_esptool,
        })
        selected_port_validator = port_validator or validate_candidate
        selected_status_reader = status_reader or identify_rawburst_port
        if selected_port_validator is None or selected_status_reader is None:
            raise RuntimeError("Board C CH340/status validation helpers are unavailable")
        selected_port_validator(normalized_port)
        receipt["live_board_c_status_result"] = "IN_PROGRESS"
        live_status = selected_status_reader(normalized_port, 460800)
        try:
            _validate_live_board_c_status(live_status)
        except ValueError:
            receipt["live_board_c_status_result"] = "FAIL"
            raise
        receipt["live_board_c_status_result"] = "PASS"
        identity_sha256, details = probe_rom_identity(
            normalized_port, receipt["commands"], runner=runner
        )
        receipt.update(details)
        receipt["rom_chip_id_sha256"] = identity_sha256
        receipt["result"] = "PASS"
    except KeyboardInterrupt:
        receipt["result"] = "INTERRUPTED"
        receipt["failure"] = "ROM identity preparation was interrupted"
        if receipt.get("live_board_c_status_result") == "IN_PROGRESS":
            receipt["live_board_c_status_result"] = "INTERRUPTED"
        for command in receipt["commands"]:
            if command.get("state") == "IN_PROGRESS":
                command["state"] = "INTERRUPTED"
    except Exception as exc:
        receipt["result"] = "BLOCKED" if not receipt["commands"] else "INCONCLUSIVE"
        if receipt.get("live_board_c_status_result") == "IN_PROGRESS":
            receipt["live_board_c_status_result"] = "INCONCLUSIVE"
        receipt["failure"] = _safe_failure(exc)
    receipt["completed_utc"] = _utc_text()
    _update_receipt(output_path, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True,
                        help="explicit Board C CH340 locator from the fresh baseline receipt")
    parser.add_argument("--identity-preflight", type=Path, required=True,
                        help="fresh A/B/C rawburst 0.1.5/off baseline receipt")
    parser.add_argument("--output", type=Path, required=True,
                        help="new sanitized ROM identity receipt under evidence/physical")
    args = parser.parse_args()
    try:
        receipt = prepare_rom_identity(
            args.port, args.identity_preflight, args.output
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

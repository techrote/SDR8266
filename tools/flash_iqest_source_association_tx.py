#!/usr/bin/env python3
"""Install TX 0.1.19 or restore TX 0.1.18 on the identified Board B, with full readback."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.serialbench import _connect, validate_candidate  # noqa: E402
from sdr8266.iqest_source_association_002_gate import query_gate  # noqa: E402
from sdr8266.txcontrol import _public_info, _read_tx_info, _safe_shutdown  # noqa: E402
from sdr8266.iqest_source_association_capture import (  # noqa: E402
    _gate_off, _validate_preflight,
)

_TARGETS = {
    "install": {
        "before": "0.1.18", "version": "0.1.19",
        "build_receipt": ROOT / "evidence/build/tx-fixed-2412-0.1.19.json",
        "image": ROOT / "dist/tx-0.1.19/sdr8266-tx-fixed-2412-0.1.19.bin",
        "sha256": "D71C33AE23C87911C0C84B47AEC922581558D70259508557EF1AD00F26AAD101",
        "bytes": 289824,
    },
    "restore": {
        "before": "0.1.19", "version": "0.1.18",
        "build_receipt": ROOT / "evidence/build/tx-fixed-2412-0.1.18.json",
        "image": ROOT / "dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin",
        "sha256": "B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C",
        "bytes": 289728,
    },
}


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _load_preflight(path: Path, action: str) -> tuple[dict[str, Any], str, str]:
    path = path.resolve()
    if not path.is_relative_to(ROOT / "evidence" / "physical"):
        raise ValueError("preflight receipt must be stored under evidence/physical")
    raw = path.read_bytes()
    receipt = json.loads(raw)
    if (not isinstance(receipt, dict)
            or receipt.get("schema") != "sdr8266-iqest-source-association-preflight-v1"
            or receipt.get("result") != "PASS"
            or receipt.get("s3_endpoints_opened") is not False):
        raise ValueError("fresh source-association preflight must PASS before flashing")
    ports = receipt.get("ports_by_board")
    if not isinstance(ports, dict):
        raise ValueError("preflight lacks explicit Board A/B/C role mapping")
    expected_b = _TARGETS[action]["before"]
    normalized_ports = {str(key): str(value).upper() for key, value in ports.items()}
    expected_ports = {"Board A", "Board B", "Board C"}
    if (set(normalized_ports) != expected_ports
            or len(set(normalized_ports.values())) != 3
            or set(str(port).upper() for port in receipt.get("serial_ports_opened", []))
            != set(normalized_ports.values())):
        raise ValueError("preflight must bind three distinct selected COM ports and open only those ports")
    _validated, _digest = _validate_preflight(
        path, normalized_ports, expected_source_version=expected_b,
    )
    created = receipt.get("created_utc")
    try:
        created_at = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("preflight created_utc is invalid") from exc
    age = datetime.now(timezone.utc) - created_at.astimezone(timezone.utc)
    if age < timedelta(seconds=-5) or age > timedelta(minutes=15):
        raise ValueError("preflight must be no more than 15 minutes old before flashing")
    devices = receipt["devices_by_board"]
    board_b = devices["Board B"]
    port = str(ports.get("Board B", "")).upper()
    if port != str(board_b.get("port_locator", "")).upper():
        raise ValueError("preflight Board B port map is inconsistent")
    return receipt, _hash(raw), port


def _load_target(action: str) -> tuple[dict[str, Any], bytes, str]:
    target = _TARGETS[action]
    build_bytes = target["build_receipt"].read_bytes()
    build = json.loads(build_bytes)
    if (not isinstance(build, dict)
            or build.get("claim_class") != "TARGET-BUILD"
            or build.get("result") != "PASS"
            or build.get("specimen") != f"tx-fixed-2412-{target['version']}"
            or build.get("bytes") != target["bytes"]
            or str(build.get("sha256", "")).upper() != target["sha256"]
            or build.get("settings", {}).get("board_profile") != "esp12e"
            or build.get("settings", {}).get("cpu_hz") != "80000000L"):
        raise ValueError(f"pinned TX {target['version']} target-build receipt failed validation")
    image_bytes = target["image"].read_bytes()
    if len(image_bytes) != target["bytes"] or _hash(image_bytes) != target["sha256"]:
        raise ValueError(f"pinned TX {target['version']} image size/hash mismatch")
    return build, image_bytes, _hash(build_bytes)


def _run(args: list[str]) -> dict[str, Any]:
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=False, check=False)
    return {
        "arguments": [str(value) for value in args[2:]],
        "returncode": result.returncode,
        "stdout_bytes": len(result.stdout),
        "stdout_sha256": _hash(result.stdout),
        "stderr_bytes": len(result.stderr),
        "stderr_sha256": _hash(result.stderr),
    }


def _query_board_b(port: str, *, receipt_context: str,
                   phase: str) -> tuple[dict[str, Any], str, dict[str, Any]]:
    with _connect(port, 115200, timeout=0.25) as ser:
        info = _read_tx_info(ser)
        gate_evidence = query_gate(
            ser, port=port, firmware_version=str(info.get("version", "")),
            receipt_context=receipt_context, phase=phase,
        )
        line = gate_evidence["response_line"]
        if not _gate_off(line, expected_version=str(info.get("version"))):
            raise RuntimeError(f"Board B gate state is not positively inactive: {line!r}")
        if (info.get("chip") != "ESP8266EX"
                or info.get("firmware") != "sdr8266-tx-fixed-2412"
                or info.get("radio") != "off"
                or info.get("tx_window_ms") != 0
                or not _safe_shutdown(info)):
            raise RuntimeError("Board B INFO does not pass the firmware shutdown predicates")
        return _public_info(info), line, gate_evidence


def _normalize_chip_id(value: str) -> str:
    text = value.strip().lower()
    if text.startswith("0x"):
        text = text[2:]
    if not text or re.fullmatch(r"[0-9a-f]+", text) is None:
        raise ValueError("ESP8266 chip ID did not contain hexadecimal digits")
    return text.lstrip("0") or "0"


def _probe_chip_identity(port: str) -> tuple[str, dict[str, Any]]:
    command = [sys.executable, "-m", "esptool", "--chip", "esp8266",
               "--port", port, "chip_id"]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=False, check=False)
    stdout = result.stdout.decode("utf-8", errors="replace")
    stderr = result.stderr.decode("utf-8", errors="replace")
    combined = stdout + "\n" + stderr
    family_ok = "Chip is ESP8266EX" in combined
    match = re.search(r"(?im)^Chip ID:\s*(?:0x)?([0-9a-f]+)\s*$", combined)
    if result.returncode != 0 or not family_ok or match is None:
        raise RuntimeError("esptool chip_id did not positively identify the selected ESP8266EX")
    identity = _normalize_chip_id(match.group(1))
    return hashlib.sha256(identity.encode("ascii")).hexdigest().upper(), {
        "chip_family": "ESP8266EX",
        "device_identity_sha256": hashlib.sha256(identity.encode("ascii")).hexdigest().upper(),
        "stdout_bytes": len(result.stdout), "stdout_sha256": _hash(result.stdout),
        "stderr_bytes": len(result.stderr), "stderr_sha256": _hash(result.stderr),
        "returncode": result.returncode,
    }


def _validate_flash_receipt_path(output_path: Path) -> Path:
    path = output_path.resolve()
    allowed_roots = (
        ROOT / "evidence" / "physical" / "iqest-source-association-001",
        ROOT / "evidence" / "physical" / "iqest-source-association-002",
    )
    if not any(path.is_relative_to(root) for root in allowed_roots):
        raise ValueError("flash receipt output must remain inside the source-association evidence directory")
    if path.exists():
        raise FileExistsError(f"refusing to overwrite existing flash receipt {path}")
    return path


def _write_receipt(path: Path, receipt: dict[str, Any]) -> None:
    path = path.resolve()
    allowed_roots = (
        ROOT / "evidence" / "physical" / "iqest-source-association-001",
        ROOT / "evidence" / "physical" / "iqest-source-association-002",
    )
    if not any(path.is_relative_to(root) for root in allowed_roots):
        raise ValueError("flash receipt output must remain inside the source-association evidence directory")
    if path.exists():
        raise FileExistsError(f"refusing to overwrite existing flash receipt {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")


def _update_receipt(path: Path, receipt: dict[str, Any]) -> None:
    path = path.resolve()
    allowed_roots = (
        ROOT / "evidence" / "physical" / "iqest-source-association-001",
        ROOT / "evidence" / "physical" / "iqest-source-association-002",
    )
    if not any(path.is_relative_to(root) for root in allowed_roots) or not path.is_file():
        raise ValueError("flash receipt update target is invalid")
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


def run_flash(action: str, preflight_path: Path, output_path: Path,
              session_id: str | None = None) -> dict[str, Any]:
    if action not in _TARGETS:
        raise ValueError("action must be install or restore")
    output_path = _validate_flash_receipt_path(output_path)
    preflight_path = preflight_path.resolve()
    preflight, preflight_sha256, port = _load_preflight(preflight_path, action)
    validate_candidate(port)
    gate_session_id = session_id or uuid.uuid4().hex
    current_info, current_gate, current_gate_evidence = _query_board_b(
        port, receipt_context=f"{gate_session_id}:source-{action}-preflash",
        phase=f"source-{action}-preflash",
    )
    if current_info.get("version") != _TARGETS[action]["before"]:
        raise ValueError(f"Board B must be TX {_TARGETS[action]['before']} before {action}")
    build, image_bytes, build_sha256 = _load_target(action)
    target = _TARGETS[action]
    image_path = target["image"]
    started = _utc()
    commands: list[dict[str, Any]] = []
    receipt: dict[str, Any] = {
        "schema": "sdr8266-iqest-source-association-tx-flash-v1",
        "claim_class": "PHYSICAL-FLASH-READBACK",
        "action": action,
        "gate_query_session_id": gate_session_id,
        "result": "IN_PROGRESS",
        "board": "Board B/middle Wemos D1 mini",
        "port": port,
        "created_utc": started,
        "preflight_file": preflight_path.name,
        "preflight_sha256": preflight_sha256,
        "preflight_result": preflight["result"],
        "preflash_info": current_info,
        "preflash_gate_query_command": "TX GATE?",
        "preflash_gate_query_evidence": current_gate_evidence,
        "preflash_gate_response": current_gate,
        "prewrite_info": None,
        "prewrite_gate_query_command": None,
        "prewrite_gate_query_evidence": None,
        "prewrite_gate_response": None,
        "prewrite_rom_identity": None,
        "firmware_version": target["version"],
        "image_file": image_path.name,
        "image_bytes": len(image_bytes),
        "image_sha256": target["sha256"],
        "build_receipt_file": target["build_receipt"].name,
        "build_receipt_sha256": build_sha256,
        "write_readback_result": "NOT-RUN",
        "readback_sha256": None,
        "postflash_info": None,
        "postflash_gate_query_command": None,
        "postflash_gate_query_evidence": None,
        "postflash_gate_response": None,
        "commands": commands,
        "failure": None,
    }
    _write_receipt(output_path, receipt)
    try:
        image_info = _run([sys.executable, "-m", "esptool", "--chip", "esp8266",
                           "image_info", str(image_path)])
        commands.append({"step": "image_info", **image_info})
        if image_info["returncode"] != 0:
            raise RuntimeError("pinned source image_info failed")
        prewrite_info, prewrite_gate, prewrite_gate_evidence = _query_board_b(
            port, receipt_context=f"{gate_session_id}:source-{action}-prewrite",
            phase=f"source-{action}-prewrite",
        )
        if (prewrite_info.get("version") != _TARGETS[action]["before"]
                or prewrite_info.get("chip") != "ESP8266EX"
                or prewrite_info.get("radio") != "off"
                or prewrite_info.get("tx_window_ms") != 0
                or prewrite_info.get("shutdown_checks_passed") is not True):
            raise RuntimeError("fresh Board B INFO immediately before write did not prove the expected safe-off firmware")
        rom_identity_sha256, rom_identity = _probe_chip_identity(port)
        receipt["prewrite_info"] = prewrite_info
        receipt["prewrite_gate_query_command"] = "TX GATE?"
        receipt["prewrite_gate_query_evidence"] = prewrite_gate_evidence
        receipt["prewrite_gate_response"] = prewrite_gate
        receipt["prewrite_rom_identity"] = rom_identity
        receipt["device_identity_sha256"] = rom_identity_sha256
        receipt["write_readback_result"] = "IN_PROGRESS"
        _update_receipt(output_path, receipt)
        write = _run([sys.executable, "-m", "esptool", "--chip", "esp8266",
                      "--port", port, "--baud", "115200", "write_flash", "--verify",
                      "0x0", str(image_path)])
        commands.append({"step": "write_flash_verify", **write})
        if write["returncode"] != 0:
            receipt["write_readback_result"] = "FAIL"
            raise RuntimeError("TX image write/verify command failed")
        with tempfile.TemporaryDirectory(prefix="sdr8266-tx-association-readback-") as temp:
            readback_path = Path(temp) / "readback.bin"
            readback = _run([sys.executable, "-m", "esptool", "--chip", "esp8266",
                             "--port", port, "--baud", "115200", "read_flash", "0x0",
                             str(len(image_bytes)), str(readback_path)])
            commands.append({"step": "read_flash", **readback})
            if readback["returncode"] != 0:
                raise RuntimeError("full TX flash readback command failed")
            actual_sha256 = _hash(readback_path.read_bytes())
        receipt["readback_sha256"] = actual_sha256
        receipt["write_readback_result"] = (
            "PASS" if actual_sha256 == target["sha256"] else "FAIL"
        )
        if actual_sha256 != target["sha256"]:
            raise RuntimeError("full TX flash readback differs from the pinned image")
        post_info, post_gate, post_gate_evidence = _query_board_b(
            port, receipt_context=f"{gate_session_id}:source-{action}-postflash",
            phase=f"source-{action}-postflash",
        )
        if (post_info.get("version") != target["version"]
                or post_info.get("chip") != "ESP8266EX"
                or post_info.get("radio") != "off"):
            raise RuntimeError("postflash INFO does not match the pinned image and radio-off state")
        receipt["postflash_info"] = post_info
        receipt["postflash_gate_query_command"] = "TX GATE?"
        receipt["postflash_gate_query_evidence"] = post_gate_evidence
        receipt["postflash_gate_response"] = post_gate
        receipt["write_readback_result"] = "PASS"
        receipt["result"] = "PASS"
    except KeyboardInterrupt:
        receipt["failure"] = {
            "type": "KeyboardInterrupt",
            "message": "flash process interrupted; use the pinned .18 ROM recovery path",
        }
        receipt["result"] = "INTERRUPTED"
        if receipt.get("write_readback_result") == "IN_PROGRESS":
            receipt["write_readback_result"] = "INCONCLUSIVE"
    except Exception as exc:
        receipt["failure"] = {"type": type(exc).__name__, "message": str(exc)}
        receipt["result"] = "FAIL"
    receipt["commands"] = commands
    receipt["completed_utc"] = _utc()
    # Update the already-created receipt in place so a failure retains its exact phase.
    output_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return receipt


def _load_recovery_source(receipt_path: Path) -> tuple[dict[str, Any], dict[str, Any], str]:
    receipt_path = receipt_path.resolve()
    allowed_root = ROOT / "evidence" / "physical" / "iqest-source-association-001"
    if not receipt_path.is_relative_to(allowed_root):
        raise ValueError("recovery source receipt must be inside the source-association evidence directory")
    source = json.loads(receipt_path.read_text(encoding="utf-8"))
    if isinstance(source, dict):
        parsed_times: dict[str, datetime] = {}
        now = datetime.now(timezone.utc)
        for field in ("created_utc", "completed_utc"):
            value = source.get(field)
            if value is None:
                continue
            if not isinstance(value, str):
                raise ValueError(f"Board B recovery source {field} is invalid")
            try:
                timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError(f"Board B recovery source {field} is invalid") from exc
            if timestamp.tzinfo is None:
                raise ValueError(f"Board B recovery source {field} has no timezone")
            timestamp = timestamp.astimezone(timezone.utc)
            if timestamp > now + timedelta(seconds=5):
                raise ValueError(f"Board B recovery source {field} is future-dated")
            parsed_times[field] = timestamp
        if ("created_utc" in parsed_times and "completed_utc" in parsed_times
                and parsed_times["completed_utc"] < parsed_times["created_utc"]):
            raise ValueError("Board B recovery source completed before it was created")
    action = source.get("action") if isinstance(source, dict) else None
    target = _TARGETS.get(str(action))
    complete_install = bool(
        action == "install"
        and target is not None
        and source.get("result") == "PASS"
        and source.get("write_readback_result") == "PASS"
        and str(source.get("readback_sha256", "")).upper() == target["sha256"]
        and isinstance(source.get("postflash_info"), dict)
        and source["postflash_info"].get("chip") == "ESP8266EX"
        and source["postflash_info"].get("version") == target["version"]
        and source["postflash_info"].get("radio") == "off"
        and source["postflash_info"].get("tx_window_ms") == 0
        and source["postflash_info"].get("shutdown_checks_passed") is True
        and _gate_off(str(source.get("postflash_gate_response", "")),
                      expected_version=target["version"])
        and source.get("failure") is None
    ) if isinstance(source, dict) else False
    exact_readback = bool(
        target is not None
        and source.get("write_readback_result") == "PASS"
        and str(source.get("readback_sha256", "")).upper() == target["sha256"]
    ) if isinstance(source, dict) else False
    incomplete = bool(
        isinstance(source, dict)
        and source.get("result") in {"IN_PROGRESS", "FAIL", "INTERRUPTED"}
        and (source.get("write_readback_result") in {"IN_PROGRESS", "FAIL", "INCONCLUSIVE"}
             or exact_readback)
    )
    if (not isinstance(source, dict)
            or source.get("schema") != "sdr8266-iqest-source-association-tx-flash-v1"
            or action not in {"install", "restore"}
            or source.get("board") != "Board B/middle Wemos D1 mini"
            or not (incomplete or complete_install)
            or not isinstance(source.get("device_identity_sha256"), str)
            or re.fullmatch(r"[A-Fa-f0-9]{64}", source["device_identity_sha256"]) is None):
        raise ValueError(
            "recovery requires a pinned Board B ROM identity from an incomplete flash, "
            "or a fully readback-verified TX 0.1.19 install receipt"
        )
    expected_target = _TARGETS[action]
    if (source.get("image_sha256") != expected_target["sha256"]
            or source.get("firmware_version") != expected_target["version"]
            or source.get("port") is None):
        raise ValueError("incomplete Board B receipt does not identify its pinned target and COM locator")
    preflight_name = Path(str(source.get("preflight_file", ""))).name
    if not preflight_name or preflight_name != source.get("preflight_file"):
        raise ValueError("recovery source preflight filename is invalid")
    preflight_path = receipt_path.parent / preflight_name
    preflight_bytes = preflight_path.read_bytes()
    if _hash(preflight_bytes) != source.get("preflight_sha256"):
        raise ValueError("recovery source's preflash all-off identity receipt hash does not match")
    preflight = json.loads(preflight_bytes)
    ports = preflight.get("ports_by_board")
    if not isinstance(ports, dict):
        raise ValueError("recovery preflight lacks a role-to-port map")
    normalized_ports = {str(key): str(value).upper() for key, value in ports.items()}
    if (str(source["port"]).upper() != normalized_ports.get("Board B")
            or not isinstance(source.get("preflash_info"), dict)):
        raise ValueError("recovery receipt port/preflash identity differs from the role-bound preflight")
    expected_before = str(source["preflash_info"].get("version", ""))
    if expected_before not in {"0.1.18", "0.1.19"}:
        raise ValueError("recovery source does not prove a reviewed preflash TX version")
    _validate_preflight(preflight_path, normalized_ports, expected_source_version=expected_before)
    return source, preflight, str(source["port"]).upper()


def run_recovery(recovery_from_path: Path, output_path: Path) -> dict[str, Any]:
    """Restore the exact .18 image using ROM identity if the TX app no longer boots."""
    output_path = _validate_flash_receipt_path(output_path)
    source_path = Path(recovery_from_path).resolve()
    allowed_root = ROOT / "evidence" / "physical" / "iqest-source-association-001"
    source_sha256 = None
    try:
        if source_path.is_relative_to(allowed_root) and source_path.is_file():
            source_sha256 = _hash(source_path.read_bytes())
    except OSError:
        pass
    target = _TARGETS["restore"]
    receipt: dict[str, Any] = {
        "schema": "sdr8266-iqest-source-association-tx-recovery-v1",
        "claim_class": "PHYSICAL-ESP8266-ROM-RECOVERY-FLASH-READBACK",
        "result": "IN_PROGRESS", "created_utc": _utc(), "completed_utc": None,
        "board": "Board B/middle Wemos D1 mini", "port": None,
        "recovery_source_receipt_file": source_path.name,
        "recovery_source_receipt_sha256": source_sha256,
        "preflight_file": None, "preflight_sha256": None,
        "device_identity_sha256": None,
        "chip_probe": None, "chip_family": "ESP8266EX",
        "port_validation_result": "NOT-RUN",
        "rom_identity_probe_result": "NOT-RUN",
        "prewrite_identity_probe_result": "NOT-RUN",
        "restore_firmware": "sdr8266-tx-fixed-2412 0.1.18",
        "image_file": target["image"].name, "image_bytes": target["bytes"],
        "image_sha256": target["sha256"], "build_receipt_file": target["build_receipt"].name,
        "build_receipt_sha256": None,
        "write_readback_result": "NOT-RUN", "readback_sha256": None,
        "final_info": None, "final_gate_response": None,
        "radio_off_verified": False, "commands": [], "failure": None,
    }
    _write_receipt(output_path, receipt)
    try:
        source, _preflight, port = _load_recovery_source(source_path)
        expected_identity_sha256 = str(source["device_identity_sha256"]).upper()
        receipt.update({
            "port": port,
            "recovery_source_receipt_sha256": _hash(source_path.read_bytes()),
            "preflight_file": source["preflight_file"],
            "preflight_sha256": source["preflight_sha256"],
            "device_identity_sha256": expected_identity_sha256,
        })
        _build, image_bytes, build_sha256 = _load_target("restore")
        receipt["image_bytes"] = len(image_bytes)
        receipt["build_receipt_sha256"] = build_sha256
        _update_receipt(output_path, receipt)

        receipt["port_validation_result"] = "IN_PROGRESS"
        _update_receipt(output_path, receipt)
        try:
            validate_candidate(port)
        except KeyboardInterrupt:
            receipt["port_validation_result"] = "INCONCLUSIVE"
            _update_receipt(output_path, receipt)
            raise
        except Exception:
            receipt["port_validation_result"] = "FAIL"
            _update_receipt(output_path, receipt)
            raise
        receipt["port_validation_result"] = "PASS"
        _update_receipt(output_path, receipt)

        receipt["rom_identity_probe_result"] = "IN_PROGRESS"
        _update_receipt(output_path, receipt)
        observed_identity_sha256, probe = _probe_chip_identity(port)
        receipt["chip_probe"] = probe
        receipt["rom_identity_probe_result"] = (
            "PASS" if observed_identity_sha256 == expected_identity_sha256 else "FAIL"
        )
        _update_receipt(output_path, receipt)
        if observed_identity_sha256 != expected_identity_sha256:
            raise ValueError("selected ESP8266 ROM chip ID does not match the Board B recovery source receipt")

        image_info = _run([sys.executable, "-m", "esptool", "--chip", "esp8266",
                           "image_info", str(target["image"])])
        receipt["commands"].append({"step": "image_info", **image_info})
        _update_receipt(output_path, receipt)
        if image_info["returncode"] != 0:
            raise RuntimeError("pinned TX 0.1.18 image_info failed")
        # Reidentify the exact ROM device immediately before the recovery write.
        receipt["prewrite_identity_probe_result"] = "IN_PROGRESS"
        _update_receipt(output_path, receipt)
        fresh_identity_sha256, fresh_probe = _probe_chip_identity(port)
        receipt["prewrite_chip_probe"] = fresh_probe
        receipt["prewrite_identity_probe_result"] = (
            "PASS" if fresh_identity_sha256 == expected_identity_sha256 else "FAIL"
        )
        _update_receipt(output_path, receipt)
        if fresh_identity_sha256 != expected_identity_sha256:
            raise RuntimeError("Board B ROM identity changed before the recovery write")
        receipt["write_readback_result"] = "IN_PROGRESS"
        _update_receipt(output_path, receipt)
        write = _run([sys.executable, "-m", "esptool", "--chip", "esp8266",
                      "--port", port, "--baud", "115200", "write_flash", "--verify",
                      "0x0", str(target["image"])])
        receipt["commands"].append({"step": "write_flash_verify", **write})
        if write["returncode"] != 0:
            receipt["write_readback_result"] = "FAIL"
            raise RuntimeError("TX 0.1.18 ROM recovery write/verify failed")
        with tempfile.TemporaryDirectory(prefix="sdr8266-tx-rom-recovery-readback-") as temp:
            readback_path = Path(temp) / "readback.bin"
            readback = _run([sys.executable, "-m", "esptool", "--chip", "esp8266",
                             "--port", port, "--baud", "115200", "read_flash", "0x0",
                             str(len(image_bytes)), str(readback_path)])
            receipt["commands"].append({"step": "read_flash", **readback})
            if readback["returncode"] != 0:
                receipt["write_readback_result"] = "INCONCLUSIVE"
                raise RuntimeError("TX 0.1.18 recovery full readback failed")
            readback_sha256 = _hash(readback_path.read_bytes())
        receipt["readback_sha256"] = readback_sha256
        if readback_sha256 != target["sha256"]:
            receipt["write_readback_result"] = "FAIL"
            raise RuntimeError("TX 0.1.18 recovery readback differs from the pinned image")
        receipt["write_readback_result"] = "PASS"
        final_info, final_gate, final_gate_evidence = _query_board_b(
            port, receipt_context=f"recovery:{source_path.name}:postflash",
            phase="recovery-postflash",
        )
        receipt["final_gate_query_evidence"] = final_gate_evidence
        if (final_info.get("version") != "0.1.18"
                or final_info.get("radio") != "off"
                or final_info.get("tx_window_ms") != 0
                or final_info.get("shutdown_checks_passed") is not True
                or not _safe_shutdown(final_info)):
            raise RuntimeError("restored Board B TX 0.1.18 did not report the required safe-off state")
        receipt["final_info"] = final_info
        receipt["final_gate_response"] = final_gate
        receipt["radio_off_verified"] = True
        receipt["result"] = "PASS"
    except KeyboardInterrupt:
        receipt["result"] = "INTERRUPTED"
        receipt["failure"] = {
            "type": "KeyboardInterrupt",
            "message": "ROM recovery was interrupted; rerun recovery using the original flash receipt",
        }
        if receipt.get("write_readback_result") == "IN_PROGRESS":
            receipt["write_readback_result"] = "INCONCLUSIVE"
        for field in ("rom_identity_probe_result", "prewrite_identity_probe_result"):
            if receipt.get(field) == "IN_PROGRESS":
                receipt[field] = "INCONCLUSIVE"
    except Exception as exc:
        if receipt.get("write_readback_result") == "IN_PROGRESS":
            receipt["write_readback_result"] = "INCONCLUSIVE"
            receipt["result"] = "INCONCLUSIVE"
        elif receipt.get("write_readback_result") == "FAIL":
            receipt["result"] = "FAIL"
        elif receipt.get("write_readback_result") == "PASS":
            receipt["result"] = "FAIL"
        else:
            receipt["result"] = "BLOCKED"
        for field in ("rom_identity_probe_result", "prewrite_identity_probe_result"):
            if receipt.get(field) == "IN_PROGRESS":
                receipt[field] = "INCONCLUSIVE"
        receipt["failure"] = {"type": type(exc).__name__, "message": str(exc)}
    receipt["completed_utc"] = _utc()
    _update_receipt(output_path, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--action", required=True, choices=[*sorted(_TARGETS), "recover"])
    parser.add_argument("--preflight", type=Path,
                        help="fresh passing three-board preflight for the current firmware state")
    parser.add_argument("--recovery-from", type=Path,
                        help="pinned TX flash receipt used for ROM-matched .18 recovery; accepts incomplete writes or a verified .19 install")
    parser.add_argument("--output", type=Path, required=True,
                        help="new receipt path inside a source-association evidence directory")
    parser.add_argument("--session-id",
                        help=".002 session ID; binds each actual gate query to its execution phase")
    args = parser.parse_args()
    try:
        if args.action == "recover":
            if args.recovery_from is None or args.preflight is not None:
                parser.error("recover requires --recovery-from and does not accept --preflight")
            receipt = run_recovery(args.recovery_from, args.output)
        else:
            if args.preflight is None or args.recovery_from is not None:
                parser.error("install/restore requires --preflight and does not accept --recovery-from")
            receipt = run_flash(args.action, args.preflight, args.output, args.session_id)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

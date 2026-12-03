#!/usr/bin/env python3
"""Install, run once, and always restore the Board C RAW32 bank smoke."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from freeze_raw32_bank_smoke import (  # noqa: E402
    IMPLEMENTATION_FILES, MAX_PREFLIGHT_AGE, SCHEMA as PLAN_SCHEMA,
    _created_utc, _read_json, _relative, _repo_path, _sha256,
    _source_sha256, _validate_artifacts, _validate_preflight,
)
from sdr8266.rawburst_bank import capture_raw32_bank_port  # noqa: E402
from sdr8266.rawburst_capture import (  # noqa: E402
    _connect, _parse_info, _read_line, _request_rawburst_info,
    emergency_rawburst_off, identify_rawburst_port,
)
from sdr8266.serialbench import (  # noqa: E402
    candidates, hardware_id_fingerprint, validate_candidate_fingerprint,
)
from sdr8266.txcontrol import operate_tx_fixture  # noqa: E402

INSTALL_SCHEMA = "sdr8266-raw32-bank-smoke-installation/1"
RESTORE_SCHEMA = "sdr8266-raw32-bank-smoke-restoration/1"
RUN_SCHEMA = "sdr8266-raw32-bank-smoke-run/1"
BANK32_VERSION = "BANK32-0.1.0"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json_atomic(path: Path, value: dict[str, Any], *, exclusive: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, indent=2, sort_keys=True) + "\n"
    if exclusive and path.exists():
        raise FileExistsError(f"refusing to overwrite evidence: {path}")
    temp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n",
                                         dir=path.parent, prefix=path.name + ".",
                                         suffix=".tmp", delete=False) as handle:
            temp_name = handle.name
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        if exclusive:
            if path.exists():
                raise FileExistsError(f"refusing to overwrite evidence: {path}")
        os.replace(temp_name, path)
        temp_name = None
    finally:
        if temp_name is not None:
            try:
                Path(temp_name).unlink()
            except OSError:
                pass


def _validate_plan(plan_path: Path, plan: dict[str, Any], *, live: bool) -> tuple[dict[str, str], dict[str, str]]:
    plan_path = _repo_path(plan_path, "bank smoke preregistration")
    if plan.get("schema") != PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("bank smoke runner requires the immutable NOT-RUN plan")
    ports, identities = plan.get("ports"), plan.get("usb_identity_sha256_by_alias")
    if (not isinstance(ports, dict) or set(ports) != set("ABC") or
            not isinstance(identities, dict) or set(identities) != set("ABC") or
            len({str(ports[a]).casefold() for a in "ABC"}) != 3 or
            len({identities[a] for a in "ABC"}) != 3 or
            any(not isinstance(identities[a], str) or
                re.fullmatch(r"[0-9A-Fa-f]{64}", identities[a]) is None
                for a in "ABC")):
        raise ValueError("frozen A/B/C port or identity map is invalid")
    ports = {a: str(ports[a]) for a in "ABC"}
    identities = {a: str(identities[a]).upper() for a in "ABC"}

    scope = plan.get("scope", {})
    if (scope.get("source_commands_during_capture") is not False or
            scope.get("capture_count") != 1):
        raise ValueError("plan is not the single, source-command-free bank smoke")
    if (scope.get("receiver_alias") != "C" or scope.get("source_alias") is not None or
            scope.get("custom_transmission") is not False or
            scope.get("all_board_final_radio_off_required") is not True or
            scope.get("esp32_s3_operation") is not False or
            scope.get("pico_or_esp8285_operation") is not False or
            scope.get("unassigned_ports_opened") is not False or
            scope.get("ports_are_locators") is not True):
        raise ValueError("plan includes an excluded device family or receiver")

    artifacts = plan.get("artifacts", {})
    restore = artifacts.get("restore_C", {})
    restore_image = _repo_path(ROOT / str(restore.get("image_file", "")),
                               "frozen Board C restore image")
    restore_receipt_path = _repo_path(ROOT / str(restore.get("receipt_file", "")),
                                      "frozen Board C restore receipt")
    if (not restore_image.is_file() or
            restore_image.stat().st_size != restore.get("image_bytes") or
            _sha256(restore_image) != restore.get("image_sha256") or
            not restore_receipt_path.is_file() or
            _sha256(restore_receipt_path) != restore.get("receipt_sha256")):
        raise ValueError("frozen exact Board C restore image or receipt is missing or changed")
    restore_receipt = _read_json(restore_receipt_path)
    if (restore_receipt.get("specimen") != "rx-rawburst-460800-0.1.5" or
            restore_receipt.get("result") != "PASS" or
            restore_receipt.get("image_header_and_checksum") != "PASS" or
            restore_receipt.get("bytes") != restore_image.stat().st_size or
            restore_receipt.get("sha256") != restore.get("image_sha256")):
        raise ValueError("Board C restore receipt does not validate the exact 0.1.5 image")

    if live:
        preflight = plan.get("preflight", {})
        collection_ref = preflight.get("collection", {})
        collection_path = _repo_path(ROOT / str(collection_ref.get("file", "")),
                                     "frozen preflight collection")
        if (not collection_path.is_file() or
                _sha256(collection_path) != collection_ref.get("sha256")):
            raise ValueError("frozen preflight collection is missing or changed")
        collection, bindings, live_ports, live_identities = _validate_preflight(
            collection_path.parent, datetime.now(timezone.utc))
        if (bindings.get("collection") != collection_ref or
                bindings.get("boards") != preflight.get("board_receipts") or
                live_ports != ports or live_identities != identities):
            raise ValueError("frozen preflight does not match the A/B/C device identity map")
        preflight_age = datetime.now(timezone.utc) - _created_utc(collection, "preflight collection")
        max_age = min(MAX_PREFLIGHT_AGE.total_seconds(),
                      preflight.get("max_age_seconds_at_run", -1))
        if preflight_age.total_seconds() < -5 or preflight_age.total_seconds() > max_age:
            raise ValueError("status-only preflight is stale or future-dated; collect a fresh one")

        current_artifacts = _validate_artifacts()
        if current_artifacts != artifacts:
            raise ValueError("frozen bank/restore artifact identities changed")
        implementation = plan.get("implementation_file_sha256_normalized_lf")
        if not isinstance(implementation, dict) or set(implementation) != set(IMPLEMENTATION_FILES):
            raise ValueError("plan implementation hash list differs from the executor source set")
        for relative, expected_hash in implementation.items():
            source = _repo_path(ROOT / relative, "bank smoke implementation source")
            if not source.is_file() or _source_sha256(source) != expected_hash:
                raise ValueError(f"frozen bank smoke implementation changed: {relative}")

    expected_outputs = {
        "installation_checkpoint": _relative(plan_path.parent / "installation.json"),
        "capture_payload": _relative(plan_path.parent / "capture" / "bank.raw32"),
        "run_receipt": _relative(plan_path.parent / "run.json"),
        "restoration_receipt": _relative(plan_path.parent / "restoration.json"),
    }
    if plan.get("outputs") != expected_outputs:
        raise ValueError("plan output paths differ from its frozen evidence directory")
    if live:
        for alias in "ABC":
            validate_candidate_fingerprint(ports[alias], identities[alias])
    return ports, identities


def _validate_bank32_info(info: dict[str, Any], *, require_off: bool) -> None:
    static = (
        info.get("firmware") == "sdr8266-rawburst" and
        info.get("version") == BANK32_VERSION and
        info.get("chip") == "ESP8266EX" and
        info.get("flash_bytes") == 4_194_304 and
        info.get("cpu_mhz") == 80 and
        info.get("serial_baud") == 115200 and
        info.get("serial_format") == "8N1" and
        info.get("map_safe") is True and
        info.get("rx_pll_offset_units") == 0 and
        info.get("rx_pll_offset_readback_available") is False and
        info.get("encoding") == "CAP20-LSB20-S10" and
        info.get("raw32_capable") is True and
        info.get("raw32_encoding") == "raw32-le-u32" and
        info.get("max_samples") == 2048 and
        info.get("raw32_bank_capable") is True and
        info.get("raw32_bank_rows") == 32 and
        info.get("raw32_bank_samples_per_row") == 64 and
        info.get("raw32_bank_first_us") == 1000 and
        info.get("raw32_bank_period_us") == 2200 and
        isinstance(info.get("heap_free"), int) and not isinstance(info.get("heap_free"), bool) and
        info.get("heap_free") >= 2500
    )
    if not static:
        raise RuntimeError("INFO does not identify the exact BANK32-0.1.0 ESP8266 receiver")
    if require_off and info.get("radio") != "off":
        raise RuntimeError("BANK32 INFO does not verify radio=off")
    if info.get("radio") not in {"off", "rx-idle"}:
        raise RuntimeError("BANK32 INFO reports an unexpected radio state")


def _currently_identified_ports(identities: dict[str, str]
                                ) -> tuple[dict[str, str], dict[str, str]]:
    """Resolve only unique current USB-fingerprint matches; never guess by COM number."""
    discovered = candidates()
    ports: dict[str, str] = {}
    failures: dict[str, str] = {}
    for alias in "ABC":
        matches: list[str] = []
        for item in discovered:
            try:
                fingerprint = hardware_id_fingerprint(item.get("hardware_id"))
            except RuntimeError:
                continue
            if fingerprint == identities[alias]:
                matches.append(str(item.get("port", "")))
        if len(matches) != 1 or not matches[0]:
            failures[alias] = (
                "missing" if not matches else f"duplicated across {len(matches)} candidates")
        else:
            ports[alias] = matches[0]
    if len({port.casefold() for port in ports.values()}) != len(ports):
        failures["mapping"] = "distinct board fingerprints resolve to the same port"
        ports.clear()
    return ports, failures


def _resolve_current_ports(identities: dict[str, str]) -> dict[str, str]:
    ports, failures = _currently_identified_ports(identities)
    if failures:
        detail = "; ".join(f"{alias}: {failure}" for alias, failure in failures.items())
        raise RuntimeError("cannot uniquely reidentify all ESP8266 boards: " + detail)
    for alias in "ABC":
        validate_candidate_fingerprint(ports[alias], identities[alias])
    return ports


def identify_bank32(port: str, identity: str, *, require_off: bool = True
                    ) -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity)
    with _connect(port, 115200, timeout=0.5) as ser:
        info = _request_rawburst_info(ser)
    _validate_bank32_info(info, require_off=require_off)
    return info


def emergency_bank32_off(port: str, identity: str) -> dict[str, Any]:
    """Fingerprint-gated BANK32-only INFO/OFF/INFO safe-off path."""
    validate_candidate_fingerprint(port, identity)
    with _connect(port, 115200, timeout=0.5) as ser:
        delimiter = ser.write(b"\n")
        if delimiter != 1:
            raise IOError("could not resynchronize BANK32 command line before OFF")
        ser.flush()
        before = _request_rawburst_info(ser)
        _validate_bank32_info(before, require_off=False)
        command = b"OFF\n"
        if ser.write(command) != len(command):
            raise IOError("short BANK32 OFF command write")
        ser.flush()
        acknowledgement = _read_line(
            ser, time.monotonic() + 2.0, b"OFF ").decode("ascii")
        if acknowledgement != "OFF ok":
            raise RuntimeError(f"BANK32 OFF acknowledgement failed: {acknowledgement!r}")
        if ser.write(b"INFO?\n") != len(b"INFO?\n"):
            raise IOError("short BANK32 final INFO query write")
        ser.flush()
        after = _parse_info(_read_line(ser, time.monotonic() + 2.0, b"INFO "))
    _validate_bank32_info(after, require_off=True)
    return {"off_ack": acknowledgement, "before": before,
            "firmware": after, "radio_off_verified": True}


def _esptool(port: str, identity: str, *arguments: str) -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity)
    command = [sys.executable, "-m", "esptool", "--chip", "esp8266",
               "--port", port, "--baud", "115200", *arguments]
    result = subprocess.run(command, cwd=ROOT, capture_output=True,
                            text=True, timeout=120)
    if result.returncode != 0:
        operation = arguments[0] if arguments else "command"
        raise RuntimeError(f"esptool {operation} failed with exit code {result.returncode}")
    return {"argv": command, "returncode": result.returncode,
            "stdout_sha256": hashlib.sha256(result.stdout.encode()).hexdigest().upper(),
            "stderr_sha256": hashlib.sha256(result.stderr.encode()).hexdigest().upper()}


def _read_flash_hash(port: str, identity: str, length: int) -> dict[str, Any]:
    if not isinstance(length, int) or isinstance(length, bool) or length < 1:
        raise ValueError("readback length must be positive")
    with tempfile.TemporaryDirectory(prefix="sdr8266-bank-smoke-readback-") as directory:
        output = Path(directory) / "app-readback.bin"
        command = _esptool(port, identity, "read_flash", "0x0",
                           f"0x{length:X}", str(output))
        actual_bytes = output.stat().st_size
        actual_hash = _sha256(output)
    return {"readback_bytes": actual_bytes, "readback_sha256": actual_hash,
            "esptool": command}


def _flash_image(port: str, identity: str, image_relative: str,
                 expected_sha256: str, expected_bytes: int) -> dict[str, Any]:
    image = _repo_path(ROOT / image_relative, "firmware image")
    if (not image.is_file() or image.stat().st_size != expected_bytes or
            _sha256(image) != expected_sha256):
        raise RuntimeError(f"firmware image changed before flash: {image_relative}")
    write = _esptool(port, identity, "write_flash", "--verify", "--flash_size",
                     "keep", "0x0", str(image))
    readback = _read_flash_hash(port, identity, expected_bytes)
    if (readback["readback_bytes"] != expected_bytes or
            readback["readback_sha256"] != expected_sha256):
        raise RuntimeError("firmware flash readback size or SHA-256 mismatch")
    return {"image_file": image_relative, "image_sha256": expected_sha256,
            "image_bytes": expected_bytes, "write_verify": "PASS",
            "write_command": write, "readback": readback,
            "readback_sha256_check": "PASS"}


def _check_live_profiles(ports: dict[str, str], identities: dict[str, str]
                         ) -> dict[str, Any]:
    statuses: dict[str, Any] = {}
    for alias, version, baud, cpu in (
            ("A", "0.1.3", 115200, 80), ("C", "0.1.5", 460800, 160)):
        validate_candidate_fingerprint(ports[alias], identities[alias])
        off = emergency_rawburst_off(ports[alias], baud=baud)
        info = off.get("firmware", {})
        if (info.get("firmware") != "sdr8266-rawburst" or
                info.get("version") != version or info.get("chip") != "ESP8266EX" or
                info.get("flash_bytes") != 4_194_304 or info.get("cpu_mhz") != cpu or
                info.get("radio") != "off" or info.get("channel") != 0 or
                info.get("rx_pll_offset_units") != 0 or info.get("map_safe") is not True or
                off.get("radio_off_verified") is not True or
                off.get("centered") is not True):
            raise RuntimeError(f"Board {alias} live profile is not centered/off {version}")
        statuses[alias] = {"result": "PASS", "port": ports[alias],
                           "usb_identity_sha256": identities[alias], "firmware": info,
                           "radio_off_verified": True, "centered": True,
                           "off_ack": off.get("off_ack")}

    validate_candidate_fingerprint(ports["B"], identities["B"])
    source_before = operate_tx_fixture(ports["B"], "Board B", "status")
    source = operate_tx_fixture(ports["B"], "Board B", "estop")
    info = source.get("firmware", {})
    capabilities = set(str(info.get("capabilities", "")).split(","))
    if (source_before.get("result") != "PASS" or
            source_before.get("radio_off_verified") is not True or
            source_before.get("shutdown_checks_passed") is not True or
            source.get("result") != "PASS" or source.get("radio_off_verified") is not True or
            source.get("shutdown_checks_passed") is not True or
            info.get("firmware") != "sdr8266-tx-fixed-2412" or
            info.get("version") != "0.1.18" or info.get("chip") != "ESP8266EX" or
            info.get("flash_bytes") != 4_194_304 or info.get("cpu_mhz") != 80 or
            info.get("channel") != 0 or info.get("radio") != "off" or
            info.get("tone_gate_off_readback") is not True or
            info.get("tx_clock_readback") is not False or
            info.get("wifi_off_readback") is not True or
            info.get("tx_pll_offset_units") != 0 or "rawburst-window" not in capabilities):
        raise RuntimeError("Board B live source status is not stopped and radio-off")
    statuses["B"] = {"result": "PASS", "port": ports["B"],
                      "usb_identity_sha256": identities["B"],
                      "firmware": info, "radio_off_verified": True,
                      "shutdown_checks_passed": True,
                      "status_before_estop": source_before,
                      "source_command": "ESTOP (no TX START path)"}
    return statuses


def _safe_all_off(ports: dict[str, str], identities: dict[str, str]
                  ) -> dict[str, Any]:
    states: dict[str, Any] = {}
    current_ports, mapping_failures = _currently_identified_ports(identities)
    for alias, baud in (("A", 115200), ("C", 460800)):
        try:
            if alias not in current_ports:
                raise RuntimeError("current identity mapping is not unique: " +
                                   mapping_failures.get(alias, "unavailable"))
            port = current_ports[alias]
            validate_candidate_fingerprint(port, identities[alias])
            if alias == "C":
                try:
                    off = emergency_rawburst_off(port, baud)
                    info = off["firmware"]
                except Exception:
                    # Generic rawburst OFF intentionally excludes BANK32.
                    off = emergency_bank32_off(port, identities[alias])
                    info = off["firmware"]
            else:
                off = emergency_rawburst_off(port, baud)
                info = off["firmware"]
            states[alias] = {
                "result": "PASS" if off.get("radio_off_verified") is True else "FAIL",
                "port": port, "usb_identity_sha256": identities[alias],
                "radio_off_verified": off.get("radio_off_verified") is True,
                "firmware": info,
            }
        except BaseException as exc:
            states[alias] = {"result": "FAIL", "port": current_ports.get(alias),
                             "usb_identity_sha256": identities[alias],
                             "radio_off_verified": False,
                             "error": f"{type(exc).__name__}: {exc}"}

    try:
        if "B" not in current_ports:
            raise RuntimeError("current identity mapping is not unique: " +
                               mapping_failures.get("B", "unavailable"))
        port = current_ports["B"]
        validate_candidate_fingerprint(port, identities["B"])
        status = operate_tx_fixture(port, "Board B", "status")
        info = status.get("firmware", {})
        safe = (status.get("radio_off_verified") is True and
                status.get("shutdown_checks_passed") is True and
                info.get("tone_gate_off_readback") is True and
                info.get("tx_clock_readback") is False and
                info.get("wifi_off_readback") is True)
        if not safe:
            estop = operate_tx_fixture(port, "Board B", "estop")
            final = operate_tx_fixture(port, "Board B", "status")
            info = final.get("firmware", {})
            safe = (estop.get("radio_off_verified") is True and
                    final.get("radio_off_verified") is True and
                    final.get("shutdown_checks_passed") is True and
                    info.get("tone_gate_off_readback") is True and
                    info.get("tx_clock_readback") is False and
                    info.get("wifi_off_readback") is True)
            status = {"status_before_estop": status, "estop": estop,
                      "status_after_estop": final}
        states["B"] = {"result": "PASS" if safe else "FAIL",
                        "port": port,
                        "usb_identity_sha256": identities["B"],
                        "radio_off_verified": safe, "status": status}
    except BaseException as exc:
        states["B"] = {"result": "FAIL", "port": current_ports.get("B"),
                        "usb_identity_sha256": identities["B"],
                        "radio_off_verified": False,
                        "error": f"{type(exc).__name__}: {exc}"}
    states["all_off"] = all(
        states.get(alias, {}).get("result") == "PASS" and
        states.get(alias, {}).get("radio_off_verified") is True for alias in "ABC")
    return states


def _checkpoint_install(path: Path, value: dict[str, Any]) -> None:
    value["updated_utc"] = _utc_now()
    _write_json_atomic(path, value)


def _restore_after_attempt(plan: dict[str, Any], plan_path: Path,
                           install: dict[str, Any],
                           output_path: Path, *,
                           installation_checkpoint_path: Path | None = None,
                           ports_override: dict[str, str] | None = None,
                           recovery_source_estop: dict[str, Any] | None = None,
                           ) -> dict[str, Any]:
    identities = plan["usb_identity_sha256_by_alias"]
    if ports_override is None:
        ports, mapping_failures = _currently_identified_ports(identities)
    else:
        ports = dict(ports_override)
        mapping_failures = {}
    restore = plan["artifacts"]["restore_C"]
    previous: dict[str, Any] = {}
    if output_path.exists():
        previous = _read_json(output_path)
        if (previous.get("schema") != RESTORE_SCHEMA or
                previous.get("preregistration_sha256") != _sha256(plan_path) or
                previous.get("installation_checkpoint_file") != (
                    _relative(installation_checkpoint_path)
                    if installation_checkpoint_path is not None else None) or
                previous.get("installation_checkpoint_sha256") != (
                    _sha256(installation_checkpoint_path)
                    if installation_checkpoint_path is not None and
                    installation_checkpoint_path.is_file() else None) or
                previous.get("result") == "PASS"):
            raise FileExistsError(
                "existing restoration receipt is not resumable for this plan and installation checkpoint")
    receipt: dict[str, Any] = {
        "schema": RESTORE_SCHEMA, "result": "RUNNING",
        "created_utc": previous.get("created_utc", _utc_now()),
        "phase": "BANK32-OFF-ATTEMPT",
        "preregistration_file": _relative(plan_path),
        "preregistration_sha256": _sha256(plan_path),
        "installation_checkpoint_file": (
            _relative(installation_checkpoint_path)
            if installation_checkpoint_path is not None else None),
        "installation_checkpoint_sha256": (
            _sha256(installation_checkpoint_path)
            if installation_checkpoint_path is not None and installation_checkpoint_path.is_file()
            else None),
        "ports_at_recovery": ports, "usb_identity_sha256_by_alias": identities,
        "target_flash_attempted": install.get("target_flash_attempted") is True,
        "recovery_source_estop": recovery_source_estop,
        "restore_image_sha256": restore["image_sha256"],
        "bank32_off": None, "restore_flash": None,
        "restored_status": None, "all_board_safe_off": None,
        "failures": list(previous.get("failures", [])),
        "bank32_off_attempts": list(previous.get("bank32_off_attempts", [])),
    }

    def save() -> None:
        try:
            _write_json_atomic(output_path, receipt)
        except BaseException as exc:
            receipt.setdefault("checkpoint_errors", []).append(
                f"{type(exc).__name__}: {exc}")

    save()
    if install.get("target_flash_attempted") is not True:
        receipt["phase"] = "NO-TARGET-FLASH-ATTEMPT"
        receipt["result"] = "NOT-NEEDED"
        receipt["all_board_safe_off"] = _safe_all_off(ports, identities)
        receipt["result"] = ("NOT-NEEDED" if receipt["all_board_safe_off"].get("all_off")
                              else "FAIL")
        receipt["phase"] = "COMPLETE"
        save()
        return receipt

    # A failed BANK32 OFF must not prevent attempting the exact known restore.
    try:
        if "C" not in ports:
            raise RuntimeError("Board C has no unique current port: " +
                               mapping_failures.get("C", "unavailable"))
        validate_candidate_fingerprint(ports["C"], identities["C"])
        receipt["bank32_off"] = emergency_bank32_off(ports["C"], identities["C"])
    except BaseException as exc:
        failure = {"phase": "BANK32-OFF", "type": type(exc).__name__, "message": str(exc)}
        receipt["failures"].append(failure)
        receipt["bank32_off_attempts"].append(failure)
    else:
        receipt["bank32_off_attempts"].append({"result": "PASS", "off_ack": "OFF ok"})
    receipt["phase"] = "RESTORE-C-IMAGE"
    save()

    try:
        if "C" not in ports:
            raise RuntimeError("Board C has no unique current port: " +
                               mapping_failures.get("C", "unavailable"))
        validate_candidate_fingerprint(ports["C"], identities["C"])
        receipt["restore_flash"] = _flash_image(
            ports["C"], identities["C"], restore["image_file"],
            restore["image_sha256"], restore["image_bytes"])
    except BaseException as exc:
        receipt["failures"].append({
            "phase": "RESTORE-C-IMAGE", "type": type(exc).__name__, "message": str(exc)})
    receipt["phase"] = "VERIFY-C-RESTORE"
    save()

    try:
        validate_candidate_fingerprint(ports["C"], identities["C"])
        info = identify_rawburst_port(ports["C"], baud=460800)
        valid = (info.get("firmware") == "sdr8266-rawburst" and
                 info.get("version") == "0.1.5" and
                 info.get("chip") == "ESP8266EX" and
                 info.get("flash_bytes") == 4_194_304 and
                 info.get("cpu_mhz") == 160 and
                 info.get("serial_baud") == 460800 and
                 info.get("radio") == "off" and info.get("channel") == 0 and
                 info.get("rx_pll_offset_units") == 0 and
                 info.get("map_safe") is True)
        if not valid:
            raise RuntimeError("restored Board C does not report exact 0.1.5/160/460800/off profile")
        receipt["restored_status"] = {"result": "PASS", "firmware": info,
                                      "radio_off_verified": True}
    except BaseException as exc:
        receipt["restored_status"] = {"result": "FAIL",
                                      "error": f"{type(exc).__name__}: {exc}",
                                      "radio_off_verified": False}
        receipt["failures"].append({
            "phase": "VERIFY-C-RESTORE", "type": type(exc).__name__, "message": str(exc)})

    receipt["phase"] = "ALL-BOARD-SAFE-OFF"
    save()
    try:
        receipt["all_board_safe_off"] = _safe_all_off(ports, identities)
    except BaseException as exc:
        receipt["all_board_safe_off"] = {
            "all_off": False, "error": f"{type(exc).__name__}: {exc}"}
        receipt["failures"].append({
            "phase": "ALL-BOARD-SAFE-OFF", "type": type(exc).__name__, "message": str(exc)})
    restored = (receipt.get("restore_flash", {}).get("readback_sha256_check") == "PASS" and
                receipt.get("restored_status", {}).get("result") == "PASS")
    all_off = receipt.get("all_board_safe_off", {}).get("all_off") is True
    receipt["restored_profile_verified"] = restored
    receipt["all_devices_radio_off_verified"] = all_off
    # A failed bank-specific OFF attempt is retained as a gate failure, but it
    # does not invalidate a subsequent exact image restore plus independent
    # radio-off verification. Keep the acquisition/run disposition separate.
    receipt["result"] = "PASS" if restored and all_off else "FAIL"
    receipt["phase"] = "COMPLETE"
    save()
    return receipt


def _restore_only(plan_path: Path, checkpoint_path: Path,
                  output_path: Path) -> dict[str, Any]:
    plan_path = _repo_path(plan_path, "bank smoke plan")
    checkpoint_path = _repo_path(checkpoint_path, "installation checkpoint")
    output_path = _repo_path(output_path, "restoration receipt")
    plan = _read_json(plan_path)
    if plan.get("schema") != PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("crash restoration requires the exact frozen NOT-RUN bank plan")
    # Recovery deliberately skips active preflight age, bank-target build and
    # experiment-source checks. It needs only the immutable plan binding and
    # the known-good C restore image/receipt.
    frozen_ports, identities = _validate_plan(plan_path, plan, live=False)
    expected_checkpoint = _repo_path(
        ROOT / plan.get("outputs", {}).get("installation_checkpoint", ""),
        "frozen installation checkpoint")
    if checkpoint_path != expected_checkpoint:
        raise ValueError("restore checkpoint path differs from the frozen plan")
    checkpoint = _read_json(checkpoint_path)
    artifacts = plan["artifacts"]["restore_C"]
    if (checkpoint.get("schema") != INSTALL_SCHEMA or
            checkpoint.get("preregistration_sha256") != _sha256(plan_path) or
            checkpoint.get("ports") != frozen_ports or
            checkpoint.get("usb_identity_sha256_by_alias") != identities or
            checkpoint.get("restore_image_sha256") != artifacts.get("image_sha256") or
            checkpoint.get("target_flash_attempted") is not True):
        raise ValueError("installation checkpoint does not bind this plan, C identity and restore image")
    if not checkpoint_path.is_file():
        raise ValueError("installation checkpoint is missing")

    if output_path.exists():
        previous = _read_json(output_path)
        if (previous.get("schema") != RESTORE_SCHEMA or
                previous.get("preregistration_sha256") != _sha256(plan_path) or
                previous.get("installation_checkpoint_file") != _relative(checkpoint_path) or
                previous.get("installation_checkpoint_sha256") != _sha256(checkpoint_path) or
                previous.get("result") == "PASS"):
            raise FileExistsError("existing restoration receipt does not bind this resumable crash recovery")

    # Re-resolve all current COM locators from frozen bridge fingerprints.
    # Every admitted board must be uniquely present; unrelated candidates are
    # left unopened and no locator is inferred from a COM number.
    current_ports = _resolve_current_ports(identities)

    source_safeoff: dict[str, Any]
    try:
        validate_candidate_fingerprint(current_ports["B"], identities["B"])
        source_safeoff = operate_tx_fixture(current_ports["B"], "Board B", "estop")
        if (source_safeoff.get("radio_off_verified") is not True or
                source_safeoff.get("shutdown_checks_passed") is not True):
            raise RuntimeError("Board B recovery ESTOP did not verify radio-off shutdown")
    except BaseException as exc:
        source_safeoff = {"result": "FAIL", "radio_off_verified": False,
                          "error": f"{type(exc).__name__}: {exc}"}
    checkpoint["recovery_ports"] = current_ports
    checkpoint["recovery_source_estop"] = source_safeoff
    return _restore_after_attempt(
        plan, plan_path, checkpoint, output_path,
        installation_checkpoint_path=checkpoint_path,
        ports_override=current_ports,
        recovery_source_estop=source_safeoff)


def run_smoke(plan_path: Path) -> dict[str, Any]:
    plan_path = _repo_path(plan_path, "bank smoke plan")
    plan = _read_json(plan_path)
    ports, identities = _validate_plan(plan_path, plan, live=True)
    outputs = plan["outputs"]
    install_path = _repo_path(ROOT / outputs["installation_checkpoint"], "installation checkpoint")
    capture_path = _repo_path(ROOT / outputs["capture_payload"], "bank capture output")
    run_path = _repo_path(ROOT / outputs["run_receipt"], "bank smoke run receipt")
    restoration_path = _repo_path(ROOT / outputs["restoration_receipt"], "restoration receipt")
    for output in (install_path, capture_path, capture_path.with_suffix(".metadata.bin"),
                   capture_path.with_suffix(".bank.json"), run_path, restoration_path):
        if output.exists():
            raise FileExistsError(f"refusing to rerun or overwrite bank smoke output: {output}")

    bank = plan["artifacts"]["bank_target"]
    restore = plan["artifacts"]["restore_C"]
    install_receipt: dict[str, Any] = {
        "schema": INSTALL_SCHEMA, "result": "RUNNING", "phase": "PRE-FLASH",
        "created_utc": _utc_now(), "preregistration_file": _relative(plan_path),
        "preregistration_sha256": _sha256(plan_path), "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "bank_image_sha256": bank["image_sha256"],
        "restore_image_sha256": restore["image_sha256"],
        "target_flash_attempted": False,
        "preflash_profiles": None, "board_c_prior_image_readback": None,
        "target_flash": None, "post_target_status": None,
    }
    run_receipt: dict[str, Any] = {
        "schema": RUN_SCHEMA, "result": "RUNNING", "phase": "PRE-FLASH",
        "created_utc": _utc_now(), "preregistration_file": _relative(plan_path),
        "preregistration_sha256": _sha256(plan_path),
        "installation_checkpoint_file": _relative(install_path),
        "capture_file": _relative(capture_path),
        "capture_result": None, "target_flash_attempted": False,
        "failure": None, "restoration": None, "final_all_board_safe_off": None,
    }
    _write_json_atomic(install_path, install_receipt, exclusive=True)
    _write_json_atomic(run_path, run_receipt, exclusive=True)
    target_flash_attempted = False
    primary_failure: dict[str, Any] | None = None
    operation_pass = False
    try:
        live = _check_live_profiles(ports, identities)
        install_receipt["preflash_profiles"] = live
        run_receipt["preflash_profiles"] = live
        prior_readback = _read_flash_hash(
            ports["C"], identities["C"], restore["image_bytes"])
        if (prior_readback["readback_bytes"] != restore["image_bytes"] or
                prior_readback["readback_sha256"] != restore["image_sha256"]):
            raise RuntimeError("Board C current app-image readback differs from the exact restore image")
        install_receipt["board_c_prior_image_readback"] = prior_readback
        install_receipt["phase"] = "PRE-FLASH-READY"
        _checkpoint_install(install_path, install_receipt)
        run_receipt["phase"] = "TARGET-FLASH-ARMED"
        _write_json_atomic(run_path, run_receipt)

        # Persist the may-have-started bit before invoking esptool. A crash
        # between this checkpoint and the subprocess is safely recoverable by
        # reflashing the exact C image.
        install_receipt["target_flash_attempted"] = True
        install_receipt["phase"] = "FLASHING-BANK32-C"
        _checkpoint_install(install_path, install_receipt)
        target_flash_attempted = True
        run_receipt["target_flash_attempted"] = True
        run_receipt["phase"] = "FLASHING-BANK32-C"
        _write_json_atomic(run_path, run_receipt)

        install_receipt["target_flash"] = _flash_image(
            ports["C"], identities["C"], bank["image_file"],
            bank["image_sha256"], bank["image_bytes"])
        install_receipt["phase"] = "TARGET-IMAGE-READBACK-PASS"
        _checkpoint_install(install_path, install_receipt)
        bank_info = identify_bank32(ports["C"], identities["C"], require_off=True)
        install_receipt["post_target_status"] = bank_info
        install_receipt["result"] = "PASS"
        install_receipt["phase"] = "TARGET-PROFILE-PASS"
        _checkpoint_install(install_path, install_receipt)
        run_receipt["target_image_readback"] = install_receipt["target_flash"]
        run_receipt["post_target_status"] = bank_info
        run_receipt["phase"] = "SOURCE-OFF-BANK-ONCE"
        _write_json_atomic(run_path, run_receipt)

        # This API has no source-port argument and sends only INIT/BANK/OFF/INFO
        # commands to the fingerprint-checked Board C receiver.
        capture_receipt = capture_raw32_bank_port(
            ports["C"], capture_path,
            receiver_usb_identity_sha256=identities["C"],
            baud=115200, timeout_s=10.0)
        run_receipt["capture_result"] = capture_receipt
        operation_pass = capture_receipt.get("result") == "PASS" and capture_receipt.get("radio_off_verified") is True
        if not operation_pass:
            raise RuntimeError("one-shot source-off bank did not pass all acquisition and radio-off gates")
        run_receipt["phase"] = "BANK-PASS-RESTORE-REQUIRED"
        _write_json_atomic(run_path, run_receipt)
    except BaseException as exc:
        primary_failure = {"type": type(exc).__name__, "message": str(exc)}
        run_receipt["failure"] = primary_failure
        if isinstance(exc, KeyboardInterrupt):
            run_receipt["interrupted"] = True
        run_receipt["phase"] = "OPERATION-FAILED-RESTORE-REQUIRED"
        try:
            _write_json_atomic(run_path, run_receipt)
        except BaseException as checkpoint_exc:
            run_receipt.setdefault("checkpoint_errors", []).append(
                f"{type(checkpoint_exc).__name__}: {checkpoint_exc}")
    finally:
        if target_flash_attempted:
            try:
                restoration = _restore_after_attempt(
                    plan, plan_path, install_receipt, restoration_path,
                    installation_checkpoint_path=install_path)
            except BaseException as restore_exc:
                # The exact restoration path is isolated so an unexpected
                # executor failure still triggers an independent final
                # all-board safe-off attempt and leaves a durable failure
                # receipt when the output volume remains writable.
                restoration: dict[str, Any] = {}
                may_write_restoration = True
                try:
                    if restoration_path.is_file():
                        restoration = _read_json(restoration_path)
                        may_write_restoration = (
                            restoration.get("schema") == RESTORE_SCHEMA and
                            restoration.get("preregistration_sha256") == _sha256(plan_path) and
                            restoration.get("installation_checkpoint_file") == _relative(install_path) and
                            restoration.get("installation_checkpoint_sha256") == _sha256(install_path) and
                            restoration.get("result") != "PASS")
                    else:
                        restoration = {
                            "schema": RESTORE_SCHEMA,
                            "created_utc": _utc_now(),
                            "preregistration_file": _relative(plan_path),
                            "preregistration_sha256": _sha256(plan_path),
                            "installation_checkpoint_file": _relative(install_path),
                            "installation_checkpoint_sha256": _sha256(install_path),
                            "usb_identity_sha256_by_alias": identities,
                            "target_flash_attempted": True,
                            "restore_image_sha256": restore["image_sha256"],
                            "failures": [],
                        }
                except BaseException as receipt_exc:
                    may_write_restoration = False
                    restoration = {"receipt_read_error":
                                   f"{type(receipt_exc).__name__}: {receipt_exc}"}
                restoration["result"] = "FAIL"
                restoration["phase"] = "RESTORE-EXECUTOR-EXCEPTION"
                restoration.setdefault("failures", []).append({
                    "phase": "RESTORE-EXECUTOR",
                    "type": type(restore_exc).__name__,
                    "message": str(restore_exc),
                })
                try:
                    final_safe_off = _safe_all_off(ports, identities)
                except BaseException as safe_off_exc:
                    final_safe_off = {
                        "all_off": False,
                        "error": f"{type(safe_off_exc).__name__}: {safe_off_exc}",
                    }
                restoration["all_board_safe_off"] = final_safe_off
                restoration["all_devices_radio_off_verified"] = (
                    final_safe_off.get("all_off") is True)
                restoration["restored_profile_verified"] = False
                restoration["phase"] = "COMPLETE"
                if may_write_restoration:
                    try:
                        _write_json_atomic(restoration_path, restoration)
                    except BaseException as receipt_exc:
                        restoration["receipt_write_error"] = (
                            f"{type(receipt_exc).__name__}: {receipt_exc}")
            run_receipt["restoration"] = restoration
            # Keep installation.json byte-stable after restoration starts: its
            # SHA-256 is the crash-recovery binding recorded in restoration.json.
            run_receipt["final_all_board_safe_off"] = restoration.get("all_board_safe_off")
        else:
            # No flash command may have started; verify that the pre-existing
            # three-board state remains safe without sending a TX command.
            try:
                run_receipt["final_all_board_safe_off"] = _safe_all_off(ports, identities)
            except BaseException as safe_off_exc:
                run_receipt["final_all_board_safe_off"] = {
                    "all_off": False,
                    "error": f"{type(safe_off_exc).__name__}: {safe_off_exc}",
                }
            install_receipt["phase"] = "NO-TARGET-FLASH-ATTEMPT"
            install_receipt["result"] = "NOT-NEEDED"
            try:
                _checkpoint_install(install_path, install_receipt)
            except BaseException as checkpoint_exc:
                install_receipt.setdefault("checkpoint_errors", []).append(
                    f"{type(checkpoint_exc).__name__}: {checkpoint_exc}")

        restore_pass = (not target_flash_attempted or
                        (run_receipt.get("restoration", {}).get("restored_profile_verified") is True and
                         run_receipt.get("restoration", {}).get("all_devices_radio_off_verified") is True))
        safe_pass = run_receipt.get("final_all_board_safe_off", {}).get("all_off") is True
        run_receipt["result"] = "PASS" if operation_pass and restore_pass and safe_pass and not primary_failure else "FAIL"
        run_receipt["phase"] = "COMPLETE"
        run_receipt["updated_utc"] = _utc_now()
        try:
            _write_json_atomic(run_path, run_receipt)
        except BaseException as receipt_exc:
            # Preserve the first operational outcome while making the final
            # checkpoint error explicit in the in-memory result.
            run_receipt.setdefault("checkpoint_errors", []).append(
                f"{type(receipt_exc).__name__}: {receipt_exc}")
    return run_receipt


def _summary_radio_off_verified(result: dict[str, Any]) -> bool:
    restoration = result.get("restoration")
    if isinstance(restoration, dict):
        safe_off = restoration.get("all_board_safe_off")
        return (restoration.get("all_devices_radio_off_verified") is True and
                isinstance(safe_off, dict) and safe_off.get("all_off") is True)
    final = result.get("final_all_board_safe_off")
    return isinstance(final, dict) and final.get("all_off") is True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run", help="run once and restore Board C")
    run_parser.add_argument("--preregistration", type=Path, required=True)
    restore_parser = sub.add_parser("restore", help="restore Board C from a crash checkpoint")
    restore_parser.add_argument("--preregistration", type=Path, required=True)
    restore_parser.add_argument("--installation-checkpoint", type=Path, required=True)
    restore_parser.add_argument("--output", type=Path,
                                help="restoration receipt (defaults to the frozen path)")
    args = parser.parse_args()
    try:
        if args.command == "run":
            result = run_smoke(args.preregistration)
        else:
            plan_path = _repo_path(args.preregistration, "bank smoke plan")
            plan = _read_json(plan_path)
            output = args.output or ROOT / plan["outputs"]["restoration_receipt"]
            result = _restore_only(plan_path, args.installation_checkpoint, output)
        print(json.dumps({
            "result": result.get("result"),
            "phase": result.get("phase"),
            "radio_off_verified": _summary_radio_off_verified(result),
            "interrupted": result.get("interrupted", False),
        }, indent=2, sort_keys=True))
        return 0 if result.get("result") == "PASS" else 1
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        parser.error(f"{type(exc).__name__}: {exc}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

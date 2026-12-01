#!/usr/bin/env python3
"""Install, run, restore, and receipt the radio-free UART SYNC diagnostic."""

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

from preregister_uart_sync_diagnostic import (  # noqa: E402
    IMPLEMENTATION_FILES, RESTORE_ARTIFACTS, _relative, _repo_path, _read_json,
    _sha256_text, _validated_target,
)
from sdr8266 import uart_sync_diagnostic as method  # noqa: E402
from sdr8266.rawburst_capture import emergency_rawburst_off, identify_rawburst_port  # noqa: E402
from sdr8266.serialbench import (  # noqa: E402
    candidates, hardware_id_fingerprint, validate_candidate_fingerprint, _connect,
)
from sdr8266.txcontrol import operate_tx_fixture  # noqa: E402

INFO_QUERY_MAX_ATTEMPTS = 3
INFO_QUERY_RETRY_BACKOFF_S = 0.1


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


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
        if exclusive and path.exists():
            raise FileExistsError(f"refusing to overwrite evidence: {path}")
        os.replace(temp_name, path)
        temp_name = None
    finally:
        if temp_name is not None:
            try:
                Path(temp_name).unlink()
            except OSError:
                pass


def _checkpoint_restoration(path: Path, receipt: dict[str, Any], phase: str) -> bool:
    """Best-effort receipt write that must never prevent a safe restore action."""
    try:
        _write_json_atomic(path, receipt)
        return True
    except BaseException as exc:
        receipt.setdefault("checkpoint_errors", []).append({
            "phase": phase,
            "type": type(exc).__name__,
            "message": str(exc),
        })
        return False


def _integer(value: Any, label: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{label} must be a nonnegative integer")
    return value


def _parse_fields(line: str, prefix: str) -> dict[str, str]:
    if not line.startswith(prefix):
        raise ValueError(f"expected {prefix.strip()} reply")
    fields: dict[str, str] = {}
    for token in line[len(prefix):].split():
        if token.count("=") != 1:
            raise ValueError("malformed diagnostic INFO field")
        key, value = token.split("=", 1)
        if not key or not value or key in fields:
            raise ValueError("empty or duplicate diagnostic INFO field")
        fields[key] = value
    return fields


def _write_line(ser: Any, payload: bytes) -> None:
    written = ser.write(payload)
    if written != len(payload):
        raise IOError(f"short serial command write ({written!r} of {len(payload)} bytes)")
    ser.flush()


def _validate_target_artifact(artifact: dict[str, Any], baud: int) -> dict[str, Any]:
    """Revalidate the full pinned build receipt against the frozen artifact record."""
    receipt_path = _repo_path(artifact.get("receipt_file", ""), "diagnostic build receipt")
    if not receipt_path.is_file() or _sha256(receipt_path) != artifact.get("receipt_sha256"):
        raise ValueError(f"{baud} baud diagnostic build receipt changed after freeze")
    verified = _validated_target(_relative(receipt_path), baud)
    if verified != artifact:
        raise ValueError(f"{baud} baud build receipt no longer matches the frozen artifact record")
    return verified


def _read_line(ser: Any, timeout_s: float, prefix: str) -> str:
    deadline = time.monotonic() + timeout_s
    skipped: list[str] = []
    while time.monotonic() < deadline:
        raw = ser.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="replace").strip()
        if line.startswith(prefix):
            return line
        if line.startswith("ERR "):
            raise RuntimeError(line)
        skipped.append(line[:120])
        if len(skipped) > 4:
            skipped.pop(0)
    raise TimeoutError(f"timed out waiting for {prefix!r}; skipped={skipped}")


def _read_exact(ser: Any, byte_count: int, timeout_s: float = 2.0) -> bytes:
    deadline = time.monotonic() + timeout_s
    data = bytearray()
    while len(data) < byte_count and time.monotonic() < deadline:
        chunk = ser.read(byte_count - len(data))
        if chunk:
            data.extend(chunk)
    if len(data) != byte_count:
        raise TimeoutError(f"short binary SYNC reply ({len(data)}/{byte_count} bytes)")
    return bytes(data)


def _validate_reply(reply: bytes, reply_bytes: int) -> None:
    if len(reply) != reply_bytes or reply[:1] != b"R":
        raise ValueError("SYNC marker or exact reply length failed")
    expected_padding = bytes(
        0xA0 | ((index - 9) & 0x1F) for index in range(9, reply_bytes))
    if reply[9:] != expected_padding:
        raise ValueError("SYNC deterministic padding failed")


def _query_info(ser: Any, baud: int,
                attempt_outcomes: list[dict[str, Any]] | None = None) -> dict[str, str]:
    outcomes = attempt_outcomes if attempt_outcomes is not None else []
    last_timeout: TimeoutError | None = None
    for attempt_number in range(1, INFO_QUERY_MAX_ATTEMPTS + 1):
        ser.reset_input_buffer()
        _write_line(ser, b"INFO?\n")
        try:
            line = _read_line(ser, 2.0, "INFO ")
        except TimeoutError as exc:
            last_timeout = exc
            outcomes.append({
                "attempt": attempt_number,
                "result": "TIMEOUT",
                "error": str(exc)[:1000],
            })
            if attempt_number < INFO_QUERY_MAX_ATTEMPTS:
                time.sleep(INFO_QUERY_RETRY_BACKOFF_S)
            continue
        last_timeout = None
        parts = line.split(maxsplit=2)
        if len(parts) != 3 or parts[0] != "INFO" or parts[1] != "SYNC-DIAG-0.1.0":
            outcomes.append({
                "attempt": attempt_number,
                "result": "IDENTITY-MISMATCH",
                "response": line[:200],
            })
            if attempt_number < INFO_QUERY_MAX_ATTEMPTS:
                time.sleep(INFO_QUERY_RETRY_BACKOFF_S)
            continue
        fields = _parse_fields(parts[2], "")
        expected_keys = {"baud", "reply_bytes", "radio"}
        if set(fields) != expected_keys:
            outcomes.append({
                "attempt": attempt_number,
                "result": "PROTOCOL-ERROR",
                "response": line[:200],
                "error": "diagnostic INFO fields differ from the frozen protocol",
            })
            raise ValueError("diagnostic INFO fields differ from the frozen protocol")
        if (fields["baud"] != str(baud) or fields["radio"] !=
                "framework-boot-off-no-readback"):
            outcomes.append({
                "attempt": attempt_number,
                "result": "PROFILE-MISMATCH",
                "response": line[:200],
            })
            raise RuntimeError("diagnostic INFO profile/boot scope mismatch")
        outcomes.append({
            "attempt": attempt_number,
            "result": "PASS",
            "response": line[:200],
        })
        return fields
    if last_timeout is not None:
        raise TimeoutError(
            f"no diagnostic INFO response after {INFO_QUERY_MAX_ATTEMPTS} attempts; "
            f"last attempt: {last_timeout}") from last_timeout
    raise RuntimeError("diagnostic firmware identity did not match the frozen image")


def _set_reply_length(ser: Any, reply_bytes: int) -> str:
    ser.reset_input_buffer()
    _write_line(ser, f"LEN {reply_bytes}\n".encode("ascii"))
    acknowledgement = _read_line(ser, 2.0, "LEN ")
    if acknowledgement != f"LEN {reply_bytes}":
        raise RuntimeError(f"wrong LEN acknowledgement: {acknowledgement!r}")
    return acknowledgement


def _measure_exchange(ser: Any, reply_bytes: int, repeat_index: int) -> dict[str, Any]:
    ser.reset_input_buffer()
    host_send = time.perf_counter_ns()
    _write_line(ser, b"SYNC\n")
    reply = _read_exact(ser, reply_bytes)
    host_receive = time.perf_counter_ns()
    _validate_reply(reply, reply_bytes)
    return {
        "repeat_index": repeat_index,
        "command": "SYNC\\n",
        "host_send_perf_counter_ns": host_send,
        "host_receive_perf_counter_ns": host_receive,
        "reply_hex": reply.hex().upper(),
    }


def _resolve_ports(identities: dict[str, str]) -> dict[str, str]:
    discovered = candidates()
    resolved: dict[str, str] = {}
    for board in method.BOARDS:
        matches = []
        for item in discovered:
            try:
                fingerprint = hardware_id_fingerprint(item.get("hardware_id"))
            except RuntimeError:
                continue
            if fingerprint == identities[board]:
                matches.append(str(item["port"]))
        if len(matches) != 1:
            raise RuntimeError(
                f"Board {board} USB fingerprint resolves to {len(matches)} current ports; stop and reidentify")
        resolved[board] = matches[0]
    if len({port.casefold() for port in resolved.values()}) != 3:
        raise RuntimeError("three saved board fingerprints did not resolve to distinct current ports")
    for board in method.BOARDS:
        validate_candidate_fingerprint(resolved[board], identities[board])
    return resolved


def _profile_status(board: str, port: str, identity: str) -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity)
    if board in "AC":
        baud = RESTORE_ARTIFACTS[board]["baud"]
        result = emergency_rawburst_off(port, baud=baud)
        info = result.get("firmware", {})
        expected = RESTORE_ARTIFACTS[board]
        if (result.get("radio_off_verified") is not True or
                result.get("centered") is not True or
                info.get("firmware") != expected["firmware"] or
                info.get("version") != expected["version"] or
                info.get("chip") != "ESP8266EX" or
                info.get("cpu_mhz") != expected["cpu_mhz"] or
                info.get("radio") != "off" or info.get("channel") != 0 or
                info.get("rx_pll_offset_units") != 0 or info.get("map_safe") is not True):
            raise RuntimeError(f"Board {board} failed original centered/off profile verification")
    else:
        result = operate_tx_fixture(port, "Board B", "estop")
        info = result.get("firmware", {})
        if (result.get("result") != "PASS" or result.get("radio_off_verified") is not True or
                result.get("shutdown_checks_passed") is not True or
                info.get("firmware") != "sdr8266-tx-fixed-2412" or
                info.get("version") != "0.1.18" or info.get("chip") != "ESP8266EX" or
                info.get("cpu_mhz") != 80 or info.get("radio") != "off" or
                info.get("channel") != 0 or info.get("center_mhz") != 0 or
                info.get("tone_gate_off_readback") is not True or
                info.get("tx_clock_readback") is not False or
                info.get("tx_pll_offset_units") != 0):
            raise RuntimeError("Board B failed original stopped/off TX profile verification")
    return {"result": "PASS", "port": port,
            "usb_identity_sha256": identity, "firmware": info,
            "radio_off_verified": True, "safe_off_receipt": result}


def _run_esptool(port: str, identity: str, *arguments: str) -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity)
    command = [sys.executable, "-m", "esptool", "--chip", "esp8266",
               "--port", port, "--baud", "115200", *arguments]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        operation = arguments[0] if arguments else "command"
        raise RuntimeError(f"esptool {operation} failed with exit code {result.returncode}")
    return {
        "argv": command,
        "returncode": result.returncode,
        "stdout_sha256": hashlib.sha256(result.stdout.encode()).hexdigest().upper(),
        "stderr_sha256": hashlib.sha256(result.stderr.encode()).hexdigest().upper(),
    }


def _read_flash_hash(port: str, identity: str, byte_count: int) -> dict[str, Any]:
    if not isinstance(byte_count, int) or isinstance(byte_count, bool) or byte_count <= 0:
        raise ValueError("flash readback size must be a positive integer")
    with tempfile.TemporaryDirectory(prefix="sdr8266-uart-sync-readback-") as directory:
        path = Path(directory) / "application-readback.bin"
        command = _run_esptool(port, identity, "read_flash", "0x0",
                               f"0x{byte_count:X}", str(path))
        actual_bytes = path.stat().st_size
        actual_hash = _sha256(path)
    return {"readback_bytes": actual_bytes, "readback_sha256": actual_hash,
            "esptool": command}


def _flash_image(port: str, identity: str, image_file: str,
                 expected_sha256: str, expected_bytes: int) -> dict[str, Any]:
    image = _repo_path(image_file, "firmware image")
    if (not image.is_file() or image.stat().st_size != expected_bytes or
            _sha256(image) != expected_sha256):
        raise RuntimeError(f"firmware image changed before flash: {image_file}")
    write = _run_esptool(port, identity, "write_flash", "--verify",
                         "--flash_size", "keep", "0x0", str(image))
    readback = _read_flash_hash(port, identity, expected_bytes)
    if (readback["readback_bytes"] != expected_bytes or
            readback["readback_sha256"] != expected_sha256):
        raise RuntimeError("application image readback differs from the exact frozen image")
    return {"image_file": image_file, "image_sha256": expected_sha256,
            "image_bytes": expected_bytes, "write_verify": "PASS",
            "write": write, "readback": readback}


def _check_plan(plan_path: Path, *, live: bool) -> tuple[dict[str, Any], str]:
    plan_path = _repo_path(plan_path, "preregistration")
    plan = _read_json(plan_path, "preregistration")
    plan_sha = _sha256(plan_path)
    if plan.get("schema") != method.PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("runner requires the immutable NOT-RUN UART SYNC plan")
    if plan.get("schedule") != method.make_schedule(plan.get("schedule_seed")):
        raise ValueError("plan schedule differs from the fixed generator")
    if plan.get("analysis_plan") != method.EXPECTED_ANALYSIS_PLAN or \
            plan.get("scope") != method.EXPECTED_SCOPE:
        raise ValueError("plan method or hardware scope differs from the frozen contract")
    if set(plan.get("boards", {})) != set(method.BOARDS):
        raise ValueError("plan does not bind exactly Boards A/B/C")
    if set(plan.get("artifacts", {}).get("diagnostic_by_baud", {})) != {"115200", "460800"} or \
            set(plan.get("artifacts", {}).get("restore_by_board", {})) != set(method.BOARDS):
        raise ValueError("plan firmware artifact matrix is incomplete")
    outputs = plan.get("outputs", {})
    expected_outputs = {
        "installation": _relative(plan_path.parent / "installation.json"),
        "run": _relative(plan_path.parent / "run.json"),
        "analysis": _relative(plan_path.parent / "analysis.json"),
        "restoration": _relative(plan_path.parent / "restoration.json"),
        "postflight_dir": _relative(plan_path.parent / "postflight"),
    }
    if outputs != expected_outputs:
        raise ValueError("plan output paths differ from its evidence directory")

    implementation = plan.get("implementation_file_sha256")
    if live:
        if not isinstance(implementation, dict) or set(implementation) != set(IMPLEMENTATION_FILES):
            raise ValueError("plan implementation hash list differs from the frozen executor source set")
        for relative, expected in implementation.items():
            source = _repo_path(relative, "implementation source")
            if not source.is_file() or _sha256_text(source) != expected:
                raise ValueError(f"frozen implementation source changed: {relative}")

    if live:
        preflight = plan.get("preflight", {})
        collection_ref = preflight.get("collection", {})
        collection_path = _repo_path(collection_ref.get("file", ""), "preflight collection")
        if not collection_path.is_file() or _sha256(collection_path) != collection_ref.get("sha256"):
            raise ValueError("frozen status-only preflight collection is missing or changed")
        collection = _read_json(collection_path, "preflight collection")
        if (collection.get("result") != "PASS" or
                collection.get("all_devices_radio_off_verified") is not True or
                collection.get("preflight_profiles_passed") is not True):
            raise ValueError("frozen preflight did not pass all-board identity/profile/off gates")
        collection_ports = collection.get("selected_ports", {})
        collection_ids = collection.get("usb_identity_sha256_by_alias", {})
        if set(collection_ports) != set(method.BOARDS) or set(collection_ids) != set(method.BOARDS):
            raise ValueError("preflight does not bind all three boards")
        for board in method.BOARDS:
            frozen_board = plan["boards"][board]
            if (frozen_board.get("port_at_preflight") != collection_ports[board] or
                    str(frozen_board.get("usb_identity_sha256", "")).upper() !=
                    str(collection_ids[board]).upper()):
                raise ValueError(f"Board {board} plan identity differs from its preflight binding")
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(
            collection["created_utc"].replace("Z", "+00:00"))).total_seconds()
        max_age = preflight.get("max_age_seconds_at_run")
        if not isinstance(max_age, int) or isinstance(max_age, bool) or max_age <= 0 or \
                age < -5 or age > max_age:
            raise ValueError("frozen status-only preflight is stale or future-dated")
        for board in method.BOARDS:
            binding = preflight.get("board_receipts", {}).get(board, {})
            path = _repo_path(binding.get("file", ""), f"Board {board} preflight")
            if not path.is_file() or _sha256(path) != binding.get("sha256"):
                raise ValueError(f"Board {board} frozen preflight receipt is missing or changed")

    if live:
        for baud_text, artifact in plan["artifacts"]["diagnostic_by_baud"].items():
            baud = int(baud_text)
            _validate_target_artifact(artifact, baud)
    for board, artifact in plan["artifacts"]["restore_by_board"].items():
        image = _repo_path(artifact.get("image_file", ""), f"Board {board} restore image")
        receipt = _repo_path(artifact.get("receipt_file", ""), f"Board {board} restore receipt")
        if (not image.is_file() or image.stat().st_size != artifact.get("image_bytes") or
                _sha256(image) != artifact.get("image_sha256") or not receipt.is_file() or
                _sha256(receipt) != artifact.get("receipt_sha256")):
            raise ValueError(f"Board {board} restore image or build receipt changed")
        build = _read_json(receipt, f"Board {board} restore receipt")
        if (build.get("result") != "PASS" or
                build.get("image_header_and_checksum") != "PASS" or
                build.get("sha256") != artifact.get("image_sha256") or
                build.get("bytes") != artifact.get("image_bytes")):
            raise ValueError(f"Board {board} restore receipt no longer validates the frozen image")

    identities = {board: str(plan["boards"][board]["usb_identity_sha256"]).upper()
                  for board in method.BOARDS}
    if (len(set(identities.values())) != 3 or
            any(re.fullmatch(r"[0-9A-F]{64}", value) is None
                for value in identities.values())):
        raise ValueError("plan does not bind three distinct USB fingerprints")
    if live:
        for board in method.BOARDS:
            profile = RESTORE_ARTIFACTS[board]
            if plan["boards"][board].get("restore_profile") != profile:
                raise ValueError(f"Board {board} restore profile differs from the fixed role")
    return plan, plan_sha


def _sync_target_status(ser: Any, baud: int,
                        attempt_outcomes: list[dict[str, Any]] | None = None) -> dict[str, str]:
    info = _query_info(ser, baud, attempt_outcomes)
    reply_bytes = int(info["reply_bytes"])
    if reply_bytes not in method.REPLY_LENGTHS:
        raise RuntimeError("diagnostic firmware reports an unregistered SYNC reply length")
    return info


def _restore_images(plan: dict[str, Any], install: dict[str, Any],
                    ports: dict[str, str], installation_path: Path,
                    restoration_path: Path, *, postflight: bool = True) -> dict[str, Any]:
    identities = {board: plan["boards"][board]["usb_identity_sha256"]
                  for board in method.BOARDS}
    restore = {
        "schema": "sdr8266-uart-sync-diagnostic-restoration/1",
        "result": "RUNNING",
        "created_utc": _utc_now(),
        "preregistration_file": _relative(Path(install["preregistration_file"])),
        "preregistration_sha256": install["preregistration_sha256"],
        "installation_checkpoint_file": _relative(installation_path),
        "installation_checkpoint_sha256_before_restore": _sha256(installation_path),
        "target_flash_attempted_by_board": install.get("target_flash_attempted_by_board", {}),
        "resolved_ports_at_restore": ports,
        "usb_identity_sha256_by_alias": identities,
        "restored_images": {},
        "final_safe_off": {},
        "postflight": None,
        "failures": [],
    }
    _checkpoint_restoration(restoration_path, restore, "INITIAL")
    artifacts = plan["artifacts"]["restore_by_board"]
    all_restored = True
    image_ok: dict[str, bool] = {}
    for board in method.BOARDS:
        try:
            validate_candidate_fingerprint(ports[board], identities[board])
            flashed = install.get("target_flash_attempted_by_board", {}).get(board) is True
            prior_readback = install.get("original_application_readbacks", {}).get(board, {})
            artifact = artifacts[board]
            prior_exact = (
                prior_readback.get("result") == "PASS" and
                prior_readback.get("readback_bytes") == artifact["image_bytes"] and
                prior_readback.get("readback_sha256") == artifact["image_sha256"])
            if flashed or not prior_exact:
                image_restore = _flash_image(
                    ports[board], identities[board], artifact["image_file"],
                    artifact["image_sha256"], artifact["image_bytes"])
            else:
                image_restore = {
                    "result": "NOT-NEEDED",
                    "reason": "no target flash attempted and the exact original image was read back before installation",
                    "prior_readback": prior_readback,
                }
            restore["restored_images"][board] = image_restore
            image_ok[board] = True
        except BaseException as exc:
            all_restored = False
            image_ok[board] = False
            restore["restored_images"][board] = {
                "result": "FAIL", "error": f"{type(exc).__name__}: {exc}"}
            restore["failures"].append({"board": board, "phase": "RESTORE_IMAGE",
                                        "type": type(exc).__name__, "message": str(exc)})
        _checkpoint_restoration(restoration_path, restore, f"IMAGE-{board}")

    # Only use original firmware OFF/ESTOP protocols after the exact app image
    # has been confirmed or restored. The target itself has no such protocol,
    # and its INFO string is not a radio-state readback.
    profile_ok = True
    for board in method.BOARDS:
        if not image_ok.get(board):
            profile_ok = False
            restore["final_safe_off"][board] = {
                "result": "NOT-VERIFIED", "radio_off_verified": False,
                "reason": "exact restore image failed; do not send original-protocol commands to the diagnostic target"}
        else:
            try:
                restore["final_safe_off"][board] = _profile_status(
                    board, ports[board], identities[board])
            except BaseException as exc:
                profile_ok = False
                restore["final_safe_off"][board] = {
                    "result": "FAIL", "radio_off_verified": False,
                    "error": f"{type(exc).__name__}: {exc}"}
                restore["failures"].append({"board": board, "phase": "SAFE_OFF",
                                            "type": type(exc).__name__, "message": str(exc)})
        _checkpoint_restoration(restoration_path, restore, f"SAFE-OFF-{board}")

    if postflight and all_restored and profile_ok:
        try:
            from prepare_raw32_preflight import collect
            postflight_dir = _repo_path(plan["outputs"]["postflight_dir"], "postflight directory")
            postflight = collect(ports, postflight_dir)
            restore["postflight"] = {
                "directory": _relative(postflight_dir),
                "collection_file": _relative(postflight_dir / "collection.json"),
                "collection_sha256": _sha256(postflight_dir / "collection.json"),
                "result": postflight.get("result"),
                "all_devices_radio_off_verified": postflight.get(
                    "all_devices_radio_off_verified") is True,
            }
            profile_ok = postflight.get("result") == "PASS" and \
                postflight.get("all_devices_radio_off_verified") is True
        except BaseException as exc:
            profile_ok = False
            restore["postflight"] = {
                "result": "FAIL", "error": f"{type(exc).__name__}: {exc}"}
            restore["failures"].append({"phase": "POSTFLIGHT",
                                        "type": type(exc).__name__, "message": str(exc)})
    restore["exact_app_images_restored"] = all_restored
    restore["all_original_profiles_radio_off"] = profile_ok
    restore["result"] = "PASS" if all_restored and profile_ok else "FAIL"
    restore["completed_utc"] = _utc_now()
    restore["receipt_persisted"] = True
    if not _checkpoint_restoration(restoration_path, restore, "FINAL"):
        restore["receipt_persisted"] = False
        restore["result"] = "FAIL_RECEIPT"
        _checkpoint_restoration(restoration_path, restore, "FINAL-RETRY")
    return restore


def run_plan(plan_path: Path) -> dict[str, Any]:
    plan_path = _repo_path(plan_path, "preregistration")
    plan, plan_sha = _check_plan(plan_path, live=True)
    out = plan_path.parent
    installation_path = _repo_path(plan["outputs"]["installation"], "installation checkpoint")
    run_path = _repo_path(plan["outputs"]["run"], "run receipt")
    analysis_path = _repo_path(plan["outputs"]["analysis"], "analysis receipt")
    restoration_path = _repo_path(plan["outputs"]["restoration"], "restoration receipt")
    if any(path.exists() for path in (installation_path, run_path, analysis_path,
                                      restoration_path)):
        raise FileExistsError("one or more frozen plan output receipts already exist")

    identities = {board: str(plan["boards"][board]["usb_identity_sha256"]).upper()
                  for board in method.BOARDS}
    ports = _resolve_ports(identities)
    installation: dict[str, Any] = {
        "schema": "sdr8266-uart-sync-diagnostic-installation/1",
        "result": "RUNNING",
        "phase": "VERIFY-ORIGINAL-IMAGES",
        "created_utc": _utc_now(),
        "preregistration_file": _relative(plan_path),
        "preregistration_sha256": plan_sha,
        "resolved_ports_at_start": ports,
        "usb_identity_sha256_by_alias": identities,
        "original_application_readbacks": {},
        "preflash_safe_off": {},
        "target_flash_attempted_by_board": {board: False for board in method.BOARDS},
        "target_flash_attempts": [],
    }
    run: dict[str, Any] = {
        "schema": method.RUN_SCHEMA,
        "result": "RUNNING",
        "schedule_result": "NOT-RUN",
        "created_utc": _utc_now(),
        "preregistration_file": _relative(plan_path),
        "preregistration_sha256": plan_sha,
        "schedule": plan["schedule"],
        "ports_at_run": ports,
        "usb_identity_sha256_by_alias": identities,
        "cells": [],
        "target_tx_commands_sent": False,
        "capture_started": False,
        "rf_stimulus_used": False,
        "failure": None,
        "restoration_result": "PENDING",
    }
    _write_json_atomic(installation_path, installation, exclusive=True)
    _write_json_atomic(run_path, run, exclusive=True)
    schedule_complete = False
    try:
        # Confirm the currently installed exact app image on every board before
        # the first temporary application write.
        for board in method.BOARDS:
            artifact = plan["artifacts"]["restore_by_board"][board]
            readback = _read_flash_hash(ports[board], identities[board], artifact["image_bytes"])
            valid = (readback["readback_bytes"] == artifact["image_bytes"] and
                     readback["readback_sha256"] == artifact["image_sha256"])
            installation["original_application_readbacks"][board] = {
                **readback, "result": "PASS" if valid else "FAIL",
                "expected_sha256": artifact["image_sha256"],
                "expected_bytes": artifact["image_bytes"],
            }
            _write_json_atomic(installation_path, installation)
            if not valid:
                raise RuntimeError(f"Board {board} current application image differs from its pinned restore image")
        installation["phase"] = "VERIFY-PRE-FLASH-PROFILES"
        for board in method.BOARDS:
            status = _profile_status(board, ports[board], identities[board])
            installation["preflash_safe_off"][board] = status
            _write_json_atomic(installation_path, installation)

        expected_schedule = plan["schedule"]
        index = 0
        for board in method.BOARDS:
            for baud in method.EXPECTED_BAUD_ORDER[board]:
                cells = [cell for cell in expected_schedule
                         if cell["board"] == board and cell["baud"] == baud]
                target = plan["artifacts"]["diagnostic_by_baud"][str(baud)]
                validate_candidate_fingerprint(ports[board], identities[board])
                attempt = {
                    "board": board, "baud": baud,
                    "target_image_sha256": target["image_sha256"],
                    "start_utc": _utc_now(), "flash_may_have_started": True,
                    "result": "IN-PROGRESS",
                }
                installation["target_flash_attempts"].append(attempt)
                installation["target_flash_attempted_by_board"][board] = True
                installation["phase"] = f"FLASH-{board}-{baud}"
                # Persist the may-have-started flag before launching esptool.
                _write_json_atomic(installation_path, installation)
                attempt["flash"] = _flash_image(
                    ports[board], identities[board], target["image_file"],
                    target["image_sha256"], target["image_bytes"])
                attempt["result"] = "PASS"
                attempt["completed_utc"] = _utc_now()
                _write_json_atomic(installation_path, installation)

                with _connect(ports[board], baud, timeout=0.2) as ser:
                    info_attempts: list[dict[str, Any]] = []
                    try:
                        info = _sync_target_status(ser, baud, info_attempts)
                    except BaseException as exc:
                        attempt["target_info_attempts"] = info_attempts
                        attempt["target_info_result"] = "FAIL"
                        attempt["target_info_failure"] = {
                            "type": type(exc).__name__, "message": str(exc)[:1000],
                        }
                        try:
                            _write_json_atomic(installation_path, installation)
                        except BaseException as receipt_exc:
                            attempt["target_info_attempt_checkpoint_error"] = (
                                f"{type(receipt_exc).__name__}: {receipt_exc}"[:500])
                        raise
                    attempt["target_info_attempts"] = info_attempts
                    attempt["target_info"] = info
                    attempt["target_firmware_scope"] = (
                        "serial-only application; source has no RF/TX APIs; framework boot off is not a readback")
                    attempt["target_info_result"] = "PASS"
                    _write_json_atomic(installation_path, installation)
                    for cell in cells:
                        if index >= len(expected_schedule) or cell != expected_schedule[index]:
                            raise RuntimeError("executor schedule order differs from the frozen plan")
                        index += 1
                        validate_candidate_fingerprint(ports[board], identities[board])
                        ack = _set_reply_length(ser, cell["reply_bytes"])
                        recorded_cell = {
                            **cell,
                            "length_ack": ack,
                            "start_utc": _utc_now(),
                            "exchanges": [],
                            "result": "IN-PROGRESS",
                        }
                        run["cells"].append(recorded_cell)
                        _write_json_atomic(run_path, run)
                        for repeat_index in range(1, cell["exchange_count"] + 1):
                            exchange = _measure_exchange(ser, cell["reply_bytes"], repeat_index)
                            recorded_cell["exchanges"].append(exchange)
                            _write_json_atomic(run_path, run)
                        recorded_cell["result"] = "PASS"
                        recorded_cell["completed_utc"] = _utc_now()
                        _write_json_atomic(run_path, run)
                    post_info = _query_info(ser, baud)
                    attempt["post_session_info"] = post_info
                    if post_info["baud"] != str(baud):
                        raise RuntimeError("diagnostic baud changed during the frozen session")
                installation["phase"] = f"SESSION-COMPLETE-{board}-{baud}"
                _write_json_atomic(installation_path, installation)

        if index != len(expected_schedule):
            raise RuntimeError("executor ended before every frozen cell was run")
        schedule_complete = True
        run["schedule_result"] = "PASS"
        run["completed_utc"] = _utc_now()
    except BaseException as exc:
        schedule_complete = False
        run["schedule_result"] = "STOPPED_FIRST_FAILURE"
        run["failure"] = {"type": type(exc).__name__, "message": str(exc)}
        if isinstance(exc, KeyboardInterrupt):
            run["interrupted"] = True
        run["completed_utc"] = _utc_now()
        try:
            _write_json_atomic(run_path, run)
        except BaseException as checkpoint_exc:
            run.setdefault("checkpoint_errors", []).append(
                f"{type(checkpoint_exc).__name__}: {checkpoint_exc}")
    finally:
        installation["phase"] = "RESTORE-ORIGINAL-APPLICATIONS"
        installation["updated_utc"] = _utc_now()
        try:
            _write_json_atomic(installation_path, installation)
        except BaseException as checkpoint_exc:
            run.setdefault("checkpoint_errors", []).append(
                f"pre-restore checkpoint: {type(checkpoint_exc).__name__}: {checkpoint_exc}")
        try:
            restore_ports = _resolve_ports(identities)
            restoration = _restore_images(
                plan, installation, restore_ports, installation_path,
                restoration_path, postflight=True)
        except BaseException as exc:
            restoration = {
                "schema": "sdr8266-uart-sync-diagnostic-restoration/1",
                "result": "FAIL",
                "completed_utc": _utc_now(),
                "exact_app_images_restored": False,
                "all_original_profiles_radio_off": False,
                "failures": [{"phase": "RESTORE-EXECUTOR",
                              "type": type(exc).__name__, "message": str(exc)}],
            }
            try:
                _write_json_atomic(restoration_path, restoration)
            except BaseException as checkpoint_exc:
                restoration["receipt_write_error"] = (
                    f"{type(checkpoint_exc).__name__}: {checkpoint_exc}")
        run["restoration_result"] = restoration.get("result", "FAIL")
        run["restoration_file"] = _relative(restoration_path)
        if schedule_complete and restoration.get("result") == "PASS":
            run["result"] = "PASS"
        elif schedule_complete:
            run["result"] = "FAIL_RESTORATION"
        else:
            run["result"] = "STOPPED_FIRST_FAILURE"
        try:
            _write_json_atomic(run_path, run)
        except BaseException as checkpoint_exc:
            run.setdefault("checkpoint_errors", []).append(
                f"{type(checkpoint_exc).__name__}: {checkpoint_exc}")
        installation["result"] = (
            "PASS" if restoration.get("result") == "PASS" else "FAIL")
        installation["phase"] = "COMPLETE"
        installation["updated_utc"] = _utc_now()
        _write_json_atomic(installation_path, installation)

    if run.get("schedule_result") == "PASS":
        from analyze_uart_sync_diagnostic import analyze
        analyze(plan_path, run_path, analysis_path)
    return run


def restore_only(plan_path: Path, installation_path: Path,
                 restoration_path: Path) -> dict[str, Any]:
    plan_path = _repo_path(plan_path, "preregistration")
    installation_path = _repo_path(installation_path, "installation checkpoint")
    restoration_path = _repo_path(restoration_path, "restoration receipt")
    plan, _ = _check_plan(plan_path, live=False)
    if not installation_path.is_file():
        raise FileNotFoundError("installation checkpoint is required for recovery")
    install = _read_json(installation_path, "installation checkpoint")
    if (install.get("schema") != "sdr8266-uart-sync-diagnostic-installation/1" or
            install.get("preregistration_sha256") != _sha256(plan_path)):
        raise ValueError("installation checkpoint is not bound to this frozen plan")
    if restoration_path.exists():
        existing = _read_json(restoration_path, "restoration receipt")
        if existing.get("result") == "PASS":
            raise FileExistsError("restoration already passed; refusing to overwrite")
    identities = {board: plan["boards"][board]["usb_identity_sha256"]
                  for board in method.BOARDS}
    ports = _resolve_ports(identities)
    postflight_dir = plan["outputs"]["postflight_dir"]
    if _repo_path(postflight_dir, "postflight directory").exists():
        plan = dict(plan)
        plan["outputs"] = dict(plan["outputs"])
        plan["outputs"]["postflight_dir"] = _relative(
            Path(postflight_dir).parent / f"postflight-recovery-{datetime.now(timezone.utc):%H%M%S}")
    return _restore_images(plan, install, ports, installation_path,
                           restoration_path, postflight=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--restore-only", action="store_true",
                        help="reflash exact original application images from the installation checkpoint")
    parser.add_argument("--installation", type=Path)
    parser.add_argument("--restoration", type=Path)
    args = parser.parse_args()
    plan_path = _repo_path(args.preregistration, "preregistration")
    if args.restore_only:
        if args.installation is None or args.restoration is None:
            parser.error("--restore-only requires --installation and --restoration")
        result = restore_only(plan_path, args.installation, args.restoration)
    else:
        result = run_plan(plan_path)
    print(json.dumps({"result": result.get("result"),
                      "schedule_result": result.get("schedule_result"),
                      "restoration_result": result.get("restoration_result")}, indent=2))
    return 0 if result.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

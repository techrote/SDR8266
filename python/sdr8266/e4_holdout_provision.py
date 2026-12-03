"""Reversible provisioning and restoration for the frozen ESP8266 E4 holdout.

This module exposes explicit functions, not an automatic startup or TX path.
Provisioning accepts only the frozen plan and pinned application images. It
checks all three original profiles and radio-off states before writing either
target image. Restoration is separate and emits a completed session only after
original application-image readback and all-board radio-off checks pass.

The functions are intentionally dependency-injectable at the subprocess and
serial boundaries so their control flow can be tested without a device.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from .rxwire import disarm_rx
from .receipt_redaction import redact_device_error
from .serialbench import DEFAULT_BAUD, _connect, validate_candidate
from .rawburst_capture import _rawburst_serial_profile
from .txcontrol import (
    E4_HOLDOUT_PLAN_SHA256,
    E4_HOLDOUT_RESTORE_PROFILES,
    E4_HOLDOUT_SESSION_IMAGE_FIELDS,
    E4_HOLDOUT_TARGET_IMAGES,
    _holdout_rawburst_info,
    _holdout_rx_profile_ok,
    _holdout_tx_is_off,
    _public_info,
    _read_tx_info,
    _safe_shutdown,
    _validate_holdout_preflight_session,
    load_e4_holdout_plan,
    operate_tx_fixture,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
FLASH_BYTES = 4 * 1024 * 1024
ESPTOOL_VERSION = "4.14.0"
BOARD_BAUD = {"Board A": 115200, "Board B": 115200, "Board C": 460800}
BOARD_ORIGINAL_IMAGES = {
    "Board A": _REPO_ROOT / "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin",
    "Board B": _REPO_ROOT / "dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin",
    "Board C": _REPO_ROOT / "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin",
}
BOARD_TARGET_IMAGES = {
    "Board A": _REPO_ROOT / "dist/rx-0.1.10/sdr8266-rx-iqest-0.1.10.bin",
    "Board B": _REPO_ROOT / "dist/tx-0.1.16/sdr8266-tx-fixed-2412-0.1.16.bin",
}
_ORIGINAL_PROFILE = {
    "Board A": ("sdr8266-rawburst", "0.1.3"),
    "Board B": ("sdr8266-tx-fixed-2412", "0.1.18"),
    "Board C": ("sdr8266-rawburst", "0.1.5"),
}
_TARGET_PROFILE = {
    "Board A": ("sdr8266-rx-iqest", "0.1.10"),
    "Board B": ("sdr8266-tx-fixed-2412", "0.1.16"),
}


class E4HoldoutProvisioningError(RuntimeError):
    """Provisioning/restoration stopped with its durable failure receipt."""

    def __init__(self, message: str, receipt_path: Path, receipt: dict[str, Any]):
        super().__init__(message)
        self.receipt_path = receipt_path
        self.receipt = receipt


class _ProfileMismatch(RuntimeError):
    """A valid INFO exchange positively identified a different app family."""


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _failure_detail(exc: Exception, ports: Mapping[str, str]) -> dict[str, str]:
    return {
        "type": type(exc).__name__,
        "message": redact_device_error(exc, ports.values()),
    }


def _canonical_file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _json_bytes(value: dict[str, Any]) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def _write_json_exclusive(path: Path, value: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = _json_bytes(value)
    with path.open("xb") as stream:
        stream.write(payload)
    return hashlib.sha256(payload).hexdigest()


def _file_ref(root: Path, path: Path) -> dict[str, str]:
    resolved_root = root.resolve()
    resolved_path = path.resolve()
    try:
        relative = resolved_path.relative_to(resolved_root).as_posix()
    except ValueError as exc:
        raise ValueError(f"E4 evidence file must stay beneath synthesis root: {path}") from exc
    return {"path": relative, "sha256": _canonical_file_hash(resolved_path)}


def _json_ref(root: Path, path: Path, value: dict[str, Any]) -> dict[str, str]:
    _write_json_exclusive(path, value)
    return _file_ref(root, path)


def _new_output_dir(root: Path, relative: str | Path) -> Path:
    resolved_root = root.resolve()
    target = Path(relative)
    if not target.is_absolute():
        target = resolved_root / target
    resolved = target.resolve()
    try:
        resolved.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError("E4 provisioning output must stay beneath synthesis root") from exc
    if resolved == resolved_root:
        raise ValueError("E4 provisioning output must be a dedicated child directory")
    if resolved.exists():
        raise FileExistsError(f"refusing to overwrite E4 provisioning directory: {resolved}")
    resolved.mkdir(parents=True, exist_ok=False)
    return resolved


def _validate_ports(
    ports: Mapping[str, str], candidate_validator: Callable[[str], None] | None,
) -> dict[str, str]:
    if set(ports) != {"Board A", "Board B", "Board C"}:
        raise ValueError("ports must map exactly Board A, Board B and Board C")
    normalized = {alias: str(ports[alias]).strip() for alias in ("Board A", "Board B", "Board C")}
    if any(not port for port in normalized.values()):
        raise ValueError("all three current ESP8266 ports are required")
    if len({port.casefold() for port in normalized.values()}) != 3:
        raise ValueError("Board A, Board B and Board C must use distinct current ports")
    validator = candidate_validator or validate_candidate
    for port in normalized.values():
        validator(port)
    return normalized


def _run_process(
    command: list[str], runner: Callable[..., Any] | None, *, timeout: int = 120,
) -> Any:
    execute = runner or subprocess.run
    try:
        result = execute(command, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"command could not be executed ({Path(command[0]).name})") from exc
    if getattr(result, "returncode", 1) != 0:
        raise RuntimeError(
            f"command failed ({Path(command[0]).name}, exit {getattr(result, 'returncode', 'unknown')})"
        )
    return result


def _esptool_base(port: str | None = None) -> list[str]:
    command = [sys.executable, "-m", "esptool", "--chip", "esp8266"]
    if port is not None:
        command.extend(["--port", port, "--baud", "115200"])
    return command


def _check_esptool(runner: Callable[..., Any] | None) -> None:
    result = _run_process([sys.executable, "-m", "esptool", "version"], runner, timeout=30)
    output = f"{getattr(result, 'stdout', '')}\n{getattr(result, 'stderr', '')}"
    versions = re.findall(r"(?:esptool(?:\.py)?\s+v?|^)(\d+\.\d+\.\d+)", output, re.I | re.M)
    if ESPTOOL_VERSION not in versions:
        raise RuntimeError(f"E4 provisioning requires standalone esptool {ESPTOOL_VERSION}")


def _image_specs(
    original_images: Mapping[str, str | Path] | None,
    target_images: Mapping[str, str | Path] | None,
) -> tuple[dict[str, Path], dict[str, Path]]:
    originals = {
        alias: Path((original_images or {}).get(alias, default)).resolve()
        for alias, default in BOARD_ORIGINAL_IMAGES.items()
    }
    targets = {
        alias: Path((target_images or {}).get(alias, default)).resolve()
        for alias, default in BOARD_TARGET_IMAGES.items()
    }
    if original_images is not None and set(original_images) != set(BOARD_ORIGINAL_IMAGES):
        raise ValueError("original_images must map exactly Board A, Board B and Board C")
    if target_images is not None and set(target_images) != set(BOARD_TARGET_IMAGES):
        raise ValueError("target_images must map exactly Board A and Board B")
    expected_originals = {
        alias: E4_HOLDOUT_RESTORE_PROFILES[alias]["image_sha256"]
        for alias in BOARD_ORIGINAL_IMAGES
    }
    for alias, path in originals.items():
        if not path.is_file() or _canonical_file_hash(path) != expected_originals[alias]:
            raise ValueError(f"pinned original application image is missing or differs for {alias}")
    expected_targets = {
        "Board A": E4_HOLDOUT_TARGET_IMAGES["receiver"],
        "Board B": E4_HOLDOUT_TARGET_IMAGES["source"],
    }
    for alias, path in targets.items():
        if not path.is_file() or _canonical_file_hash(path) != expected_targets[alias]:
            raise ValueError(f"pinned target application image is missing or differs for {alias}")
    return originals, targets


def _validate_image_headers(
    paths: Mapping[str, Path], runner: Callable[..., Any] | None,
) -> None:
    for label, path in paths.items():
        result = _run_process(
            [*_esptool_base(), "image_info", str(path)], runner, timeout=30,
        )
        output = f"{getattr(result, 'stdout', '')}\n{getattr(result, 'stderr', '')}"
        if not re.search(r"Checksum:.*\(valid\)", output, re.I):
            raise RuntimeError(f"esptool image checksum is not valid for {label}")


def _flash_id_size(port: str, runner: Callable[..., Any] | None) -> int:
    result = _run_process([*_esptool_base(port), "flash_id"], runner)
    output = f"{getattr(result, 'stdout', '')}\n{getattr(result, 'stderr', '')}"
    match = re.search(r"Detected flash size:\s*(\d+)\s*(KB|MB)", output, re.I)
    if match is None:
        raise RuntimeError("esptool flash_id did not report a recognized flash capacity")
    factor = 1024 if match.group(2).upper() == "KB" else 1024 * 1024
    size = int(match.group(1)) * factor
    if size != FLASH_BYTES:
        raise RuntimeError(f"expected a 4 MiB ESP8266 flash, esptool reports {size} bytes")
    return size


def _read_app_flash(
    alias: str, port: str, length: int, destination: Path,
    runner: Callable[..., Any] | None,
) -> dict[str, Any]:
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite flash readback: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    command = [*_esptool_base(port), "read_flash", "0x000000", hex(length), str(destination)]
    _run_process(command, runner)
    if not destination.is_file() or destination.stat().st_size != length:
        raise RuntimeError(f"{alias} app readback length differs from the pinned image length")
    return {"path": destination.name, "bytes": length, "sha256": _canonical_file_hash(destination)}


def _write_app_flash(
    alias: str, port: str, image: Path, runner: Callable[..., Any] | None,
) -> None:
    _run_process([
        *_esptool_base(port), "write_flash", "--flash_size", "keep", "--flash_mode", "keep",
        "--verify", "0x000000", str(image),
    ], runner, timeout=180)


def _read_json_response(ser: Any, request: bytes, prefix: bytes, timeout_s: float = 2.0) -> dict[str, Any]:
    ser.reset_input_buffer()
    for _attempt in range(3):
        ser.write(request)
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            line = ser.readline()
            if not line.startswith(prefix):
                continue
            payload = line[len(prefix):] if prefix else line
            try:
                value = json.loads(payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if isinstance(value, dict):
                return value
    raise TimeoutError("firmware INFO response was not received")


def _query_rawburst(
    port: str, baud: int, connector: Callable[..., Any] | None,
) -> dict[str, Any]:
    open_serial = connector or _connect
    with open_serial(port, baud, timeout=0.25) as ser:
        for _attempt in range(3):
            try:
                info = _read_json_response(ser, b"INFO?\n", b"INFO ", timeout_s=0.45)
            except TimeoutError:
                continue
            if info.get("firmware") != "sdr8266-rawburst" or info.get("chip") != "ESP8266EX":
                raise _ProfileMismatch("device did not identify as ESP8266 rawburst firmware")
            return info
    raise TimeoutError("rawburst INFO? response was not received")


def _query_tx(
    port: str, connector: Callable[..., Any] | None,
) -> dict[str, Any]:
    open_serial = connector or _connect
    with open_serial(port, DEFAULT_BAUD, timeout=0.25) as ser:
        return _read_tx_info(ser)


def _query_rx_unchecked(
    port: str, connector: Callable[..., Any] | None,
) -> dict[str, Any]:
    open_serial = connector or _connect
    with open_serial(port, DEFAULT_BAUD, timeout=0.25) as ser:
        info = _read_json_response(ser, b"INFO\n", b"", timeout_s=0.45)
    if info.get("firmware") != "sdr8266-rx-iqest" or info.get("chip") != "ESP8266EX":
        raise _ProfileMismatch("Board A INFO positively identified a different firmware/chip profile")
    return info


def _query_board_profile(
    alias: str, port: str, connector: Callable[..., Any] | None,
    *, allow_target: bool = False,
) -> dict[str, Any]:
    if alias == "Board B":
        return _query_tx(port, connector)
    if alias == "Board C":
        return _query_rawburst(port, BOARD_BAUD[alias], connector)
    if allow_target:
        try:
            return _query_rx_unchecked(port, connector)
        except (TimeoutError, _ProfileMismatch):
            return _query_rawburst(port, BOARD_BAUD[alias], connector)
    return _query_rawburst(port, BOARD_BAUD[alias], connector)


def _profile_kind(alias: str, info: dict[str, Any], *, allow_target: bool = False) -> str:
    identity = (info.get("firmware"), info.get("version"))
    if identity == _ORIGINAL_PROFILE[alias]:
        return "original"
    if allow_target and alias in _TARGET_PROFILE and identity == _TARGET_PROFILE[alias]:
        return "target"
    expected = [_ORIGINAL_PROFILE[alias]]
    if allow_target and alias in _TARGET_PROFILE:
        expected.append(_TARGET_PROFILE[alias])
    raise RuntimeError(f"{alias} firmware profile is not one of the admitted images: {identity}")


def _info_is_off(alias: str, info: dict[str, Any], profile_kind: str) -> bool:
    if alias == "Board B":
        return _holdout_tx_is_off(info, original=(profile_kind == "original"))
    if alias == "Board A" and profile_kind == "target":
        return _holdout_rx_profile_ok(info)
    baud = BOARD_BAUD[alias]
    if (info.get("chip") != "ESP8266EX"
            or info.get("firmware") != "sdr8266-rawburst"
            or info.get("version") != _ORIGINAL_PROFILE[alias][1]
            or info.get("flash_bytes") != FLASH_BYTES
            or info.get("radio") != "off"):
        return False
    try:
        reported_baud, serial_format, _baud_evidence = _rawburst_serial_profile(info)
    except RuntimeError:
        return False
    return reported_baud == baud and serial_format == "8N1"


def _image_path_for_profile(
    alias: str, profile_kind: str, originals: Mapping[str, Path], targets: Mapping[str, Path],
) -> Path:
    return originals[alias] if profile_kind == "original" else targets[alias]


def _image_hash_for_profile(alias: str, profile_kind: str) -> str:
    if profile_kind == "original":
        return E4_HOLDOUT_RESTORE_PROFILES[alias]["image_sha256"]
    if alias == "Board A":
        return E4_HOLDOUT_TARGET_IMAGES["receiver"]
    if alias == "Board B":
        return E4_HOLDOUT_TARGET_IMAGES["source"]
    raise ValueError(f"{alias} has no target image in this protocol")


def _rawburst_off(port: str, baud: int, connector: Callable[..., Any] | None) -> dict[str, Any]:
    open_serial = connector or _connect
    with open_serial(port, baud, timeout=0.25) as ser:
        ser.reset_input_buffer()
        ser.write(b"OFF\n")
        response = ser.readline().decode("ascii", errors="replace").strip()
        if response != "OFF ok":
            raise RuntimeError("rawburst OFF command did not return OFF ok")
        return _holdout_rawburst_info(ser)


def _ensure_off(
    alias: str, port: str, info: dict[str, Any], profile_kind: str,
    *, connector: Callable[..., Any] | None, tx_operator: Callable[..., Any] | None,
    rx_disarm: Callable[..., Any] | None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    if alias == "Board B":
        stop = (tx_operator or operate_tx_fixture)(port, alias, "estop")
        info_after = stop.get("firmware") if isinstance(stop, dict) else None
        if (not isinstance(info_after, dict)
                or stop.get("result") != "PASS"
                or stop.get("radio_off_verified") is not True
                or not _holdout_tx_is_off(info_after, original=(profile_kind == "original"))):
            raise RuntimeError("Board B TX ESTOP did not produce the expected firmware-reported off state")
        return info_after, stop
    if alias == "Board A" and profile_kind == "target":
        result = (rx_disarm or disarm_rx)(port)
        info_after = result.get("firmware") if isinstance(result, dict) else None
        if (not isinstance(info_after, dict) or result.get("result") != "PASS"
                or result.get("sdk_opmode_readback") != "off"
                or info_after.get("version") != "0.1.10"
                or info_after.get("radio") != "off"):
            raise RuntimeError("Board A RX DISARM did not positively restore radio-off state")
        return info_after, result
    if _info_is_off(alias, info, profile_kind):
        return info, None
    rawburst = _rawburst_off(port, BOARD_BAUD[alias], connector)
    if not _info_is_off(alias, rawburst, profile_kind):
        raise RuntimeError(f"{alias} rawburst OFF did not verify the admitted firmware/off state")
    return rawburst, {"result": "PASS", "action": "OFF", "response": "OFF ok"}


def _tx_status_wrapper(info: dict[str, Any], profile_kind: str) -> dict[str, Any]:
    is_off = _holdout_tx_is_off(info, original=(profile_kind == "original"))
    return {
        "result": "PASS" if is_off else "FAIL",
        "claim_class": "PHYSICAL",
        "device_alias": "Board B",
        "action": "status",
        "created_utc": _timestamp(),
        "firmware": _public_info(info),
        "response": None,
        "radio_off_verified": is_off,
        "shutdown_checks_passed": _safe_shutdown(info),
        "tx_clock_readback_available": False,
        "scope": "Board B TX INFO only; clock disable was issued and physical clock readback is unavailable.",
    }


def _board_state(
    alias: str, info: dict[str, Any], profile_kind: str, readback: dict[str, Any],
    *, tx_status: dict[str, Any] | None = None,
) -> dict[str, Any]:
    firmware, version = (_ORIGINAL_PROFILE[alias] if profile_kind == "original"
                         else _TARGET_PROFILE[alias])
    board: dict[str, Any] = {
        "device_alias": alias,
        "chip": "ESP8266EX",
        "flash_bytes": FLASH_BYTES,
        "firmware": firmware,
        "version": version,
        "app_image_sha256": readback["sha256"],
        "app_image_bytes": readback["bytes"],
        "app_readback": readback,
        "radio": "off",
        "runtime_info_redacted": _public_info(info),
    }
    if tx_status is not None:
        board["tx_status"] = tx_status
    return board


def _device_state_receipt(
    phase: str, plan_hash: str, boards: dict[str, Any], *, result: str = "PASS",
) -> dict[str, Any]:
    return {
        "schema": "sdr8266-e4-holdout-device-state-v1",
        "claim_class": "PHYSICAL",
        "result": result,
        "phase": phase,
        "created_utc": _timestamp(),
        "plan_sha256": plan_hash,
        "boards": boards,
    }


def _target_install_receipt(
    alias: str, plan_hash: str, original_hash: str, readback: dict[str, Any],
) -> dict[str, Any]:
    firmware, version = _TARGET_PROFILE[alias]
    target_hash = _image_hash_for_profile(alias, "target")
    return {
        "schema": "sdr8266-e4-holdout-install-v1",
        "claim_class": "PHYSICAL",
        "result": "PASS",
        "created_utc": _timestamp(),
        "plan_sha256": plan_hash,
        "device_alias": alias,
        "chip": "ESP8266EX",
        "firmware": firmware,
        "version": version,
        "write_result": "PASS",
        "readback_verified": readback["sha256"] == target_hash,
        "target_image_sha256": target_hash,
        "readback_image_sha256": readback["sha256"],
        "readback_image": readback,
        "original_app_image_sha256": original_hash,
        "esptool_flash_write_verify": "PASS",
        "radio_startup": "OFF; no RF operation was requested",
    }


def _readback_and_check(
    alias: str, port: str, profile_kind: str, image_path: Path, expected_hash: str,
    phase: str, directory: Path, runner: Callable[..., Any] | None,
) -> dict[str, Any]:
    size = image_path.stat().st_size
    _flash_id_size(port, runner)
    readback = _read_app_flash(
        alias, port, size, directory / "readbacks" / f"{phase}-{alias.replace(' ', '-').lower()}.bin", runner,
    )
    if readback["sha256"].lower() != expected_hash.lower():
        raise RuntimeError(f"{alias} app flash readback hash differs from its pinned {profile_kind} image")
    return readback


def _port_map_session_check(session: dict[str, Any], plan_hash: str, root: Path) -> dict[str, Any]:
    if (session.get("schema") != "sdr8266-e4-holdout-session-v1"
            or session.get("claim_class") != "PHYSICAL"
            or session.get("result") != "PASS"
            or str(session.get("plan_sha256", "")).lower() != plan_hash.lower()
            or not isinstance(session.get("session"), dict)):
        raise ValueError("session does not bind a PASS preflight/install record to the frozen plan")
    body = session["session"]
    _validate_holdout_preflight_session(body, root, plan_hash)
    return body


def _prepared_port_map_matches(
    session_document: dict[str, Any], current_ports: Mapping[str, str],
) -> bool:
    provisioning = session_document.get("provisioning")
    pinned = provisioning.get("port_locators") if isinstance(provisioning, dict) else None
    if not isinstance(pinned, dict) or set(pinned) != {"Board A", "Board B", "Board C"}:
        return False
    return all(
        isinstance(pinned.get(alias), str)
        and pinned[alias].strip().casefold() == current_ports[alias].strip().casefold()
        for alias in ("Board A", "Board B", "Board C")
    )


def prepare_e4_holdout(
    synthesis_root: str | Path,
    output_dir: str | Path,
    ports: Mapping[str, str],
    cable_route: str,
    *,
    plan_path: str | Path | None = None,
    original_images: Mapping[str, str | Path] | None = None,
    target_images: Mapping[str, str | Path] | None = None,
    command_runner: Callable[..., Any] | None = None,
    serial_connector: Callable[..., Any] | None = None,
    candidate_validator: Callable[[str], None] | None = None,
    tx_operator: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Verify originals, install pinned RX/TX apps and write capture-ready session JSON.

    ``ports`` are current CH340 locators keyed by Board A/B/C. All three
    original images and safe-off profiles are positively checked before the
    first write. This function never sends a TX ARM or TX START command.
    """
    root = Path(synthesis_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    selected_plan = Path(plan_path) if plan_path else _REPO_ROOT / "research/receiver-inference-002/e4-prospective-holdout-plan.json"
    plan, plan_hash = load_e4_holdout_plan(selected_plan)
    if plan_hash != E4_HOLDOUT_PLAN_SHA256:
        raise ValueError("frozen E4 plan identity changed")
    if not isinstance(cable_route, str) or not cable_route.strip():
        raise ValueError("record the actual cable route as a nonempty per-session description")
    port_by_alias = _validate_ports(ports, candidate_validator)
    originals, targets = _image_specs(original_images, target_images)
    _check_esptool(command_runner)
    _validate_image_headers(
        {**{f"original-{alias}": path for alias, path in originals.items()},
         **{f"target-{alias}": path for alias, path in targets.items()}},
        command_runner,
    )
    destination = _new_output_dir(root, output_dir)

    boards: dict[str, Any] = {}
    try:
        for alias in ("Board A", "Board B", "Board C"):
            info = _query_board_profile(alias, port_by_alias[alias], serial_connector)
            kind = _profile_kind(alias, info)
            if not _info_is_off(alias, info, kind):
                raise RuntimeError(f"{alias} did not positively report its original radio-off state")
            original_path = originals[alias]
            readback = _readback_and_check(
                alias, port_by_alias[alias], kind, original_path,
                E4_HOLDOUT_RESTORE_PROFILES[alias]["image_sha256"], "preflight", destination,
                command_runner,
            )
            # Esptool resets the MCU during ROM-loader access. Recheck runtime identity
            # and off state after readback instead of trusting the pre-read status.
            post_info = _query_board_profile(alias, port_by_alias[alias], serial_connector)
            if (_profile_kind(alias, post_info) != "original"
                    or not _info_is_off(alias, post_info, "original")):
                raise RuntimeError(f"{alias} failed its post-readback identity/radio-off check")
            tx_status = _tx_status_wrapper(post_info, "original") if alias == "Board B" else None
            boards[alias] = _board_state(alias, post_info, "original", readback, tx_status=tx_status)
    except Exception as exc:
        failure = {
            "schema": "sdr8266-e4-holdout-preflight-failure-v1",
            "claim_class": "PHYSICAL",
            "result": "FAIL",
            "phase": "preflight",
            "created_utc": _timestamp(),
            "plan_sha256": plan_hash,
            "completed_board_checks": list(boards),
            "verified_board_profiles": {
                alias: {
                    "firmware": board["firmware"], "version": board["version"],
                    "app_image_sha256": board["app_image_sha256"], "radio": board["radio"],
                }
                for alias, board in boards.items()
            },
            "failure": _failure_detail(exc, port_by_alias),
            "target_writes_started": False,
        }
        failure_path = destination / "preflight-failure.json"
        _write_json_exclusive(failure_path, failure)
        raise E4HoldoutProvisioningError(
            f"E4 preflight stopped; inspect {failure_path}", failure_path, failure,
        ) from exc

    preflight = _device_state_receipt("preflight", plan_hash, boards)
    preflight_ref = _json_ref(root, destination / "preflight-device-state.json", preflight)
    install_refs: dict[str, dict[str, str]] = {}
    attempted: list[str] = []
    try:
        for alias in ("Board A", "Board B"):
            port = port_by_alias[alias]
            target = targets[alias]
            attempted.append(alias)
            _write_app_flash(alias, port, target, command_runner)
            target_readback = _readback_and_check(
                alias, port, "target", target, _image_hash_for_profile(alias, "target"),
                "install", destination, command_runner,
            )
            post_info = _query_board_profile(alias, port, serial_connector, allow_target=True)
            if (_profile_kind(alias, post_info, allow_target=True) != "target"
                    or not _info_is_off(alias, post_info, "target")):
                raise RuntimeError(f"{alias} did not boot the target image in its required radio-off profile")
            install_receipt = _target_install_receipt(
                alias, plan_hash, E4_HOLDOUT_RESTORE_PROFILES[alias]["image_sha256"], target_readback,
            )
            install_name = f"{alias.replace(' ', '-').lower()}-install.json"
            install_refs[alias] = _json_ref(root, destination / install_name, install_receipt)
    except Exception as exc:
        rollback: dict[str, Any] = {}
        for alias in reversed(attempted):
            try:
                port = port_by_alias[alias]
                kind: str | None = None
                live: dict[str, Any] | None = None
                try:
                    live = _query_board_profile(alias, port, serial_connector, allow_target=True)
                    kind = _profile_kind(alias, live, allow_target=True)
                    live, _off_result = _ensure_off(
                        alias, port, live, kind, connector=serial_connector,
                        tx_operator=tx_operator, rx_disarm=disarm_rx,
                    )
                except Exception:
                    # The board/port association and exact original image were
                    # verified before installation. If target startup/INFO is
                    # now broken, still attempt the pinned app-only recovery
                    # image on that previously verified port.
                    live = None
                original = originals[alias]
                # This board was marked attempted immediately before the target
                # write. Always rewrite its pinned original in rollback, even if
                # runtime INFO still looks original; the target write could have
                # damaged a part of the application without changing boot identity.
                _write_app_flash(alias, port, original, command_runner)
                readback = _readback_and_check(
                    alias, port, "original", original,
                    E4_HOLDOUT_RESTORE_PROFILES[alias]["image_sha256"],
                    "install-failure-rollback", destination, command_runner,
                )
                restored_info = _query_board_profile(alias, port, serial_connector)
                if (_profile_kind(alias, restored_info) != "original"
                        or not _info_is_off(alias, restored_info, "original")):
                    raise RuntimeError("rollback post-write identity/off verification failed")
                rollback[alias] = {
                    "result": "PASS", "app_readback": readback,
                    "radio_off_verified": True,
                    "runtime_identity_before_recovery": (
                        "VERIFIED" if live is not None
                        else "UNAVAILABLE; pinned app recovery was attempted"
                    ),
                }
            except Exception as rollback_error:
                rollback[alias] = {"result": "FAIL", "failure": type(rollback_error).__name__}
        failure = {
            "schema": "sdr8266-e4-holdout-provision-failure-v1",
            "claim_class": "PHYSICAL",
            "result": "FAIL",
            "created_utc": _timestamp(),
            "plan_sha256": plan_hash,
            "stage": "install-or-readback",
            "failure": _failure_detail(exc, port_by_alias),
            "attempted_target_boards": attempted,
            "rollback": rollback,
            "all_attempted_boards_restored_and_off": bool(rollback) and all(
                row.get("result") == "PASS" for row in rollback.values()
            ),
        }
        path = destination / "provision-failure.json"
        _write_json_exclusive(path, failure)
        raise E4HoldoutProvisioningError(
            f"E4 provisioning stopped; inspect {path}", path, failure,
        ) from exc

    geometry = dict(plan["fixed_protocol"]["geometry"])
    geometry["cable_route"] = cable_route.strip()
    session = {
        "receiver_board": "Board A",
        "source_board": "Board B",
        "idle_board": "Board C",
        "identities_verified": True,
        "preflight_all_radios_off": True,
        "postrun_all_radios_off": None,
        "original_images_restored_and_read_back": None,
        "geometry": geometry,
        "firmware": {
            "receiver": "sdr8266-rx-iqest 0.1.10",
            "source": "sdr8266-tx-fixed-2412 0.1.16",
            "idle_board_radio_off": True,
            **E4_HOLDOUT_SESSION_IMAGE_FIELDS,
        },
        "preflight_receipt": preflight_ref,
        "receiver_install_receipt": install_refs["Board A"],
        "source_install_receipt": install_refs["Board B"],
        "postrun_receipt": None,
    }
    document = {
        "schema": "sdr8266-e4-holdout-session-v1",
        "claim_class": "PHYSICAL",
        "result": "PASS",
        "plan_sha256": plan_hash,
        "session": session,
        "provisioning": {
            "physical_operations": "original app readback plus two radio-off firmware writes",
        "esptool": ESPTOOL_VERSION,
            "port_locators": dict(port_by_alias),
            "tx_start_commands_sent": 0,
            "rf_output_measured": False,
        },
    }
    session_path = destination / "session.json"
    _write_json_exclusive(session_path, document)
    # Check the emitted contract with the same validator the capture command uses.
    _validate_holdout_preflight_session(session, root, plan_hash)
    document["session_file"] = _file_ref(root, session_path)
    return document


def restore_e4_holdout(
    synthesis_root: str | Path,
    preflight_session: str | Path,
    output_dir: str | Path,
    ports: Mapping[str, str],
    *,
    plan_path: str | Path | None = None,
    original_images: Mapping[str, str | Path] | None = None,
    target_images: Mapping[str, str | Path] | None = None,
    command_runner: Callable[..., Any] | None = None,
    serial_connector: Callable[..., Any] | None = None,
    candidate_validator: Callable[[str], None] | None = None,
    tx_operator: Callable[..., Any] | None = None,
    rx_disarm: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Restore original Board A/B images, verify untouched Board C, and emit postrun.

    Restoration is retryable after a partial first attempt: each A/B board may
    be either its exact pinned target or its exact pinned original app image.
    The function never flashes Board C and never sends TX START.
    """
    root = Path(synthesis_root).resolve()
    selected_plan = Path(plan_path) if plan_path else _REPO_ROOT / "research/receiver-inference-002/e4-prospective-holdout-plan.json"
    plan, plan_hash = load_e4_holdout_plan(selected_plan)
    if plan_hash != E4_HOLDOUT_PLAN_SHA256:
        raise ValueError("frozen E4 plan identity changed")
    try:
        session_document = json.loads(Path(preflight_session).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("preflight session JSON is missing or invalid") from exc
    session = _port_map_session_check(session_document, plan_hash, root)
    port_by_alias = _validate_ports(ports, candidate_validator)
    originals, targets = _image_specs(original_images, target_images)
    _check_esptool(command_runner)
    _validate_image_headers(
        {**{f"original-{alias}": path for alias, path in originals.items()},
         **{f"target-{alias}": path for alias, path in targets.items()}},
        command_runner,
    )
    destination = _new_output_dir(root, output_dir)

    observed: dict[str, tuple[str, dict[str, Any], dict[str, Any]]] = {}
    recovery_receipts: dict[str, dict[str, str]] = {}
    recovery_attempts: dict[str, dict[str, Any]] = {}
    original_write_attempted: list[str] = []
    fallback_map_matches = _prepared_port_map_matches(session_document, port_by_alias)
    try:
        for alias in ("Board A", "Board B", "Board C"):
            try:
                info = _query_board_profile(
                    alias, port_by_alias[alias], serial_connector,
                    allow_target=(alias in _TARGET_PROFILE),
                )
            except (TimeoutError, OSError) as info_error:
                if alias not in _TARGET_PROFILE or not fallback_map_matches:
                    raise RuntimeError(
                        f"{alias} INFO is unavailable; pinned port-locator map does not authorize recovery"
                    ) from info_error
                original = originals[alias]
                recovery_attempts[alias] = {
                    "result": "IN_PROGRESS",
                    "port_locator_map_matched": True,
                    "esptool_chip": "esp8266",
                    "flash_bytes": None,
                    "target_image_sha256": _image_hash_for_profile(alias, "target"),
                    "original_image_sha256": E4_HOLDOUT_RESTORE_PROFILES[alias]["image_sha256"],
                }
                # A previous, plan-bound preflight pinned this alias to these
                # current locators and verified the original app image before
                # installation. When its target INFO is now absent, use only
                # an exact readback of this alias's currently installed target
                # image as the ownership proof before rewriting the original.
                # COM locators and a generic ESP8266/flash-size handshake alone
                # do not positively identify which board is connected.
                target_readback = _readback_and_check(
                    alias, port_by_alias[alias], "target", targets[alias],
                    _image_hash_for_profile(alias, "target"),
                    "runtime-loss-recovery-target-prewrite", destination, command_runner,
                )
                recovery_attempts[alias]["flash_bytes"] = FLASH_BYTES
                recovery_attempts[alias]["target_image_readback"] = target_readback
                original_write_attempted.append(alias)
                _write_app_flash(alias, port_by_alias[alias], original, command_runner)
                recovery_readback = _readback_and_check(
                    alias, port_by_alias[alias], "original", original,
                    E4_HOLDOUT_RESTORE_PROFILES[alias]["image_sha256"],
                    "runtime-loss-recovery", destination, command_runner,
                )
                recovered_info = _query_board_profile(alias, port_by_alias[alias], serial_connector)
                if _profile_kind(alias, recovered_info) != "original":
                    raise RuntimeError(f"{alias} recovery image did not return its pinned original profile")
                recovered_info, off_result = _ensure_off(
                    alias, port_by_alias[alias], recovered_info, "original",
                    connector=serial_connector, tx_operator=tx_operator, rx_disarm=rx_disarm,
                )
                if not _info_is_off(alias, recovered_info, "original"):
                    raise RuntimeError(f"{alias} recovery status did not prove radio off")
                recovery_document = {
                    "schema": "sdr8266-e4-holdout-runtime-loss-recovery-v1",
                    "claim_class": "PHYSICAL",
                    "result": "PASS",
                    "created_utc": _timestamp(),
                    "plan_sha256": plan_hash,
                    "device_alias": alias,
                    "port_locator_map_matched": True,
                    "esptool_chip": "esp8266",
                    "flash_bytes": FLASH_BYTES,
                    "target_image_before_recovery_sha256": target_readback["sha256"],
                    "target_image_before_recovery_readback": target_readback,
                    "original_image_sha256": E4_HOLDOUT_RESTORE_PROFILES[alias]["image_sha256"],
                    "write_result": "PASS",
                    "readback_verified": recovery_readback["sha256"] ==
                    E4_HOLDOUT_RESTORE_PROFILES[alias]["image_sha256"],
                    "readback_image": recovery_readback,
                    "runtime_profile": {
                        "firmware": recovered_info.get("firmware"),
                        "version": recovered_info.get("version"),
                        "chip": recovered_info.get("chip"),
                        "radio": recovered_info.get("radio"),
                    },
                    "radio_off_verified": True,
                    "safe_off_action": (
                        off_result.get("action") if isinstance(off_result, dict)
                        else "status-already-off"
                    ),
                }
                recovery_name = f"runtime-loss-recovery-{alias.replace(' ', '-').lower()}.json"
                recovery_receipts[alias] = _json_ref(
                    root, destination / recovery_name, recovery_document,
                )
                recovery_attempts[alias] = {
                    "result": "PASS",
                    "receipt": recovery_receipts[alias],
                }
                observed[alias] = ("original", recovered_info, recovery_readback)
                continue
            kind = _profile_kind(alias, info, allow_target=(alias in _TARGET_PROFILE))
            image_path = _image_path_for_profile(alias, kind, originals, targets)
            expected_hash = _image_hash_for_profile(alias, kind)
            readback = _readback_and_check(
                alias, port_by_alias[alias], kind, image_path, expected_hash,
                "restore-preflight", destination, command_runner,
            )
            after_read_info = _query_board_profile(
                alias, port_by_alias[alias], serial_connector,
                allow_target=(alias in _TARGET_PROFILE),
            )
            if _profile_kind(alias, after_read_info, allow_target=(alias in _TARGET_PROFILE)) != kind:
                raise RuntimeError(f"{alias} changed firmware profile during restoration preflight")
            off_info, _off_receipt = _ensure_off(
                alias, port_by_alias[alias], after_read_info, kind,
                connector=serial_connector, tx_operator=tx_operator, rx_disarm=rx_disarm,
            )
            # Board C has no target profile and must remain its original idle image.
            if (alias == "Board C" and kind != "original") or not _info_is_off(alias, off_info, kind):
                raise RuntimeError(f"{alias} could not be placed in its expected radio-off state")
            observed[alias] = (kind, off_info, readback)
    except Exception as exc:
        failure = {
            "schema": "sdr8266-e4-holdout-restore-preflight-failure-v1",
            "claim_class": "PHYSICAL",
            "result": "FAIL",
            "phase": "restore-preflight",
            "created_utc": _timestamp(),
            "plan_sha256": plan_hash,
            "completed_board_checks": list(observed),
            "failure": _failure_detail(exc, port_by_alias),
            "original_image_writes_started": bool(original_write_attempted),
            "runtime_loss_recovery_attempts": recovery_attempts,
        }
        failure_path = destination / "restore-preflight-failure.json"
        _write_json_exclusive(failure_path, failure)
        raise E4HoldoutProvisioningError(
            f"E4 restoration preflight stopped; inspect {failure_path}", failure_path, failure,
        ) from exc

    postrun_boards: dict[str, Any] = {}
    restored: dict[str, dict[str, Any]] = {}
    try:
        for alias in ("Board A", "Board B"):
            port = port_by_alias[alias]
            kind = observed[alias][0]
            original = originals[alias]
            if kind != "original":
                _write_app_flash(alias, port, original, command_runner)
            readback = _readback_and_check(
                alias, port, "original", original,
                E4_HOLDOUT_RESTORE_PROFILES[alias]["image_sha256"],
                "postrun", destination, command_runner,
            )
            info = _query_board_profile(alias, port, serial_connector)
            if (_profile_kind(alias, info) != "original"
                    or not _info_is_off(alias, info, "original")):
                raise RuntimeError(f"{alias} original restore did not boot radio-off")
            tx_status = _tx_status_wrapper(info, "original") if alias == "Board B" else None
            postrun_boards[alias] = _board_state(
                alias, info, "original", readback, tx_status=tx_status,
            )
            if alias in recovery_receipts:
                postrun_boards[alias]["runtime_loss_recovery_receipt"] = recovery_receipts[alias]
            restored[alias] = {"result": "PASS", "image_sha256": readback["sha256"],
                               "readback": readback}

        # Board C is intentionally never flashed. Verify its live profile and
        # current app bytes again at postrun so the receipt proves that it stayed idle.
        c_port = port_by_alias["Board C"]
        c_readback = _readback_and_check(
            "Board C", c_port, "original", originals["Board C"],
            E4_HOLDOUT_RESTORE_PROFILES["Board C"]["image_sha256"],
            "postrun", destination, command_runner,
        )
        c_info = _query_rawburst(c_port, BOARD_BAUD["Board C"], serial_connector)
        if not _info_is_off("Board C", c_info, "original"):
            raise RuntimeError("Board C did not remain in its original radio-off profile")
        postrun_boards["Board C"] = _board_state("Board C", c_info, "original", c_readback)
        restored["Board C"] = {"result": "PASS", "image_sha256": c_readback["sha256"],
                               "readback": c_readback, "flashed": False}
    except Exception as exc:
        failure = {
            "schema": "sdr8266-e4-holdout-restore-failure-v1",
            "claim_class": "PHYSICAL",
            "result": "FAIL",
            "created_utc": _timestamp(),
            "plan_sha256": plan_hash,
            "restoration": restored,
            "failure": _failure_detail(exc, port_by_alias),
        }
        path = destination / "restore-failure.json"
        _write_json_exclusive(path, failure)
        raise E4HoldoutProvisioningError(f"E4 restoration stopped; inspect {path}", path, failure) from exc

    postrun = _device_state_receipt("postrun", plan_hash, postrun_boards)
    postrun_ref = _json_ref(root, destination / "postrun-device-state.json", postrun)
    completed_session = dict(session)
    completed_session["postrun_all_radios_off"] = True
    completed_session["original_images_restored_and_read_back"] = True
    completed_session["postrun_receipt"] = postrun_ref
    completed_document = {
        "schema": "sdr8266-e4-holdout-session-v1",
        "claim_class": "PHYSICAL",
        "result": "PASS",
        "plan_sha256": plan_hash,
        "session": completed_session,
        "provisioning": session_document.get("provisioning"),
        "restoration": {
            "created_utc": _timestamp(),
            "all_original_application_images_verified": True,
            "all_radios_off_verified": True,
            "board_c_flashed": False,
            "runtime_loss_recovery_receipts": recovery_receipts,
            "tx_start_commands_sent": 0,
            "rf_output_measured": False,
        },
    }
    path = destination / "completed-session.json"
    _write_json_exclusive(path, completed_document)
    _validate_holdout_preflight_session(completed_session, root, plan_hash)
    completed_document["session_file"] = _file_ref(root, path)
    return completed_document


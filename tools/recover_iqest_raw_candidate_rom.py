#!/usr/bin/env python3
"""Recover Board C to the exact pinned rawburst 0.1.5 image by ROM identity."""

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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_ROOT = ROOT / "evidence" / "physical"
RESTORE_IMAGE = ROOT / "dist" / "rawburst-0.1.5" / "sdr8266-rx-rawburst-460800-0.1.5.bin"
RESTORE_BUILD = ROOT / "evidence" / "build" / "rx-rawburst-460800-0.1.5.json"
RESTORE_SCHEMA = "sdr8266-iqest-raw-candidate-rom-recovery-v1"
ROM_IDENTITY_SCHEMA = "sdr8266-iqest-raw-candidate-rom-identity-v1"
RESTORE_SHA256 = "85C2CE0F63EF987F166D15F0AD54D064A0338F2D3078BEA87AEB579A9AF59CBF"
RESTORE_BUILD_SHA256 = "2FFEAC0E323FCBF1115B799DAF853CFC264245F0827F2A09061ED0BD8D6492D4"
RESTORE_BYTES = 284_288
BOARD_C = "Board C/right Wemos D1 mini"

if str(ROOT / "python") not in sys.path:
    sys.path.insert(0, str(ROOT / "python"))

try:
    from . import prepare_iqest_raw_candidate_rom_identity as rom_identity
except ImportError:  # Direct execution as tools/recover_iqest_raw_candidate_rom.py
    import prepare_iqest_raw_candidate_rom_identity as rom_identity  # type: ignore[no-redef]

try:
    from sdr8266.rawburst_capture import identify_rawburst_port
except ImportError:  # pragma: no cover - exercised only when the package is unavailable
    identify_rawburst_port = None  # type: ignore[assignment]


def _utc_text() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return value


def _receipt_datetime(receipt: dict[str, Any], key: str, description: str) -> datetime:
    value = receipt.get(key)
    if not isinstance(value, str):
        raise ValueError(f"{description} lacks {key}")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{description} {key} is invalid") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{description} {key} has no timezone")
    return parsed.astimezone(timezone.utc)


def _safe_output_path(path: Path) -> Path:
    output = path.resolve()
    if not output.is_relative_to(EVIDENCE_ROOT.resolve()):
        raise ValueError("recovery receipt output must remain inside evidence/physical")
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


def _check_artifacts() -> tuple[dict[str, Any], str, str]:
    if not RESTORE_IMAGE.is_file():
        raise FileNotFoundError(RESTORE_IMAGE)
    if not RESTORE_BUILD.is_file():
        raise FileNotFoundError(RESTORE_BUILD)
    image_sha256 = _sha256_file(RESTORE_IMAGE)
    build_sha256 = _sha256_file(RESTORE_BUILD)
    if (RESTORE_IMAGE.stat().st_size != RESTORE_BYTES
            or image_sha256 != RESTORE_SHA256):
        raise ValueError("restoration image does not match the pinned rawburst 0.1.5 image")
    if build_sha256 != RESTORE_BUILD_SHA256:
        raise ValueError("restoration build receipt does not match the pinned rawburst 0.1.5 build")
    build = _read_json(RESTORE_BUILD)
    if (build.get("result") != "PASS"
            or build.get("specimen") != "rx-rawburst-460800-0.1.5"
            or build.get("firmware_file") != RESTORE_IMAGE.name
            or build.get("bytes") != RESTORE_BYTES
            or build.get("sha256") != RESTORE_SHA256
            or build.get("standalone_esptool") != "4.14.0"
            or build.get("settings", {}).get("cpu_hz") != "160000000L"):
        raise ValueError("restoration build receipt is not a PASS for the pinned rawburst 0.1.5 image")
    return build, image_sha256, build_sha256


def _validate_identity_receipts(port: str, identity_preflight_path: Path,
                                rom_identity_path: Path,
                                now: datetime | None = None
                                ) -> tuple[str, dict[str, Any], dict[str, Any], str, str]:
    rom_identity_path = rom_identity_path.resolve()
    if not rom_identity_path.is_relative_to(EVIDENCE_ROOT.resolve()):
        raise ValueError("ROM identity receipt must be inside evidence/physical")
    prepared = _read_json(rom_identity_path)
    if (prepared.get("schema") != ROM_IDENTITY_SCHEMA
            or prepared.get("result") != "PASS"
            or prepared.get("board") != BOARD_C
            or prepared.get("chip_family") != "ESP8266EX"):
        raise ValueError("prepared Board C ROM identity receipt is not a PASS for ESP8266EX")
    preparation_started = _receipt_datetime(
        prepared, "created_utc", "prepared Board C ROM identity"
    )
    prepared_completed = _receipt_datetime(
        prepared, "completed_utc", "prepared Board C ROM identity"
    )
    current_time = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if preparation_started > current_time or prepared_completed > current_time:
        raise ValueError("prepared Board C ROM identity is future-dated")
    if prepared_completed < preparation_started:
        raise ValueError("prepared Board C ROM identity completed before it was created")

    normalized_port, preflight, baseline_completed = rom_identity.validate_baseline(
        port, identity_preflight_path, preparation_started
    )
    identity_preflight_path = identity_preflight_path.resolve()
    baseline_completed_time = _receipt_datetime(
        preflight, "completed_utc", "identity preflight"
    )
    if baseline_completed_time > preparation_started:
        raise ValueError("baseline identity completed after ROM identity preparation started")
    if prepared.get("port", "").strip().upper() != normalized_port:
        raise ValueError("selected COM locator does not match the prepared Board C ROM identity")
    if (prepared.get("identity_preflight_file") != identity_preflight_path.name
            or prepared.get("identity_preflight_sha256") != _sha256_file(identity_preflight_path)
            or prepared.get("identity_preflight_completed_utc") != baseline_completed):
        raise ValueError("prepared ROM identity does not match the supplied baseline identity receipt/hash")
    identity_sha256 = prepared.get("rom_chip_id_sha256")
    if (not isinstance(identity_sha256, str)
            or rom_identity.SHA256_RE.fullmatch(identity_sha256) is None):
        raise ValueError("prepared Board C ROM identity receipt lacks a valid chip-ID hash")
    commands = prepared.get("commands")
    expected_command = ["python", "-m", "esptool", "--chip", "esp8266",
                        "--port", normalized_port, "chip_id"]
    if (not isinstance(commands, list) or len(commands) != 1
            or not isinstance(commands[0], dict)
            or commands[0].get("step") != "chip_id"
            or commands[0].get("command") != expected_command
            or commands[0].get("returncode") != 0
            or commands[0].get("state") != "COMPLETE"):
        raise ValueError("prepared Board C ROM identity receipt lacks its sanitized chip_id command record")
    if prepared.get("esptool_version") != "4.14.0":
        raise ValueError("prepared Board C ROM identity was not collected with esptool 4.14.0")
    return (normalized_port, preflight, prepared, _sha256_file(identity_preflight_path),
            str(prepared["completed_utc"]))


def _display_command(command: list[str]) -> list[str]:
    return rom_identity._display_command(command)


def _stream_bytes(value: str | bytes | None) -> bytes:
    return rom_identity._stream_bytes(value)


def _sanitized_excerpt(text: str) -> str:
    return rom_identity._sanitized_excerpt(text)


def _run_step(name: str, command: list[str], commands: list[dict[str, Any]],
              runner: Callable[..., Any],
              persist: Callable[[], None] | None = None) -> Any:
    record: dict[str, Any] = {
        "step": name,
        "command": _display_command(command),
        "state": "IN_PROGRESS",
    }
    commands.append(record)
    if persist is not None:
        persist()
    try:
        result = runner(command, cwd=ROOT, text=True, capture_output=True, check=False)
    except KeyboardInterrupt:
        record["state"] = "INTERRUPTED"
        if persist is not None:
            persist()
        raise
    except Exception as exc:
        record.update({"state": "ERROR", "failure": rom_identity._safe_failure(exc)})
        if persist is not None:
            persist()
        raise RuntimeError(f"esptool {name} could not start: {exc}") from exc
    stdout = _stream_bytes(getattr(result, "stdout", ""))
    stderr = _stream_bytes(getattr(result, "stderr", ""))
    record.update({
        "state": "COMPLETE",
        "returncode": result.returncode,
        "stdout_bytes": len(stdout),
        "stdout_sha256": _sha256_bytes(stdout),
        "stderr_bytes": len(stderr),
        "stderr_sha256": _sha256_bytes(stderr),
        "diagnostic_excerpt": _sanitized_excerpt(
            (getattr(result, "stdout", "") or "") + "\n" +
            (getattr(result, "stderr", "") or "")
            if isinstance(getattr(result, "stdout", ""), str)
            and isinstance(getattr(result, "stderr", ""), str)
            else ""
        ),
    })
    if persist is not None:
        persist()
    if result.returncode != 0:
        raise RuntimeError(f"esptool {name} failed with exit code {result.returncode}")
    return result


def _safe_status(info: dict[str, Any]) -> dict[str, Any]:
    return {
        key: info.get(key)
        for key in (
            "firmware", "version", "chip", "flash_bytes", "cpu_mhz", "serial_baud",
            "radio", "map_safe", "rx_pll_offset_units",
        )
    }


def recover_candidate_rom(port: str, identity_preflight_path: Path,
                          rom_identity_path: Path, output_path: Path,
                          runner: Callable[..., Any] = subprocess.run,
                          status_reader: Callable[[str, int], dict[str, Any]] | None = None,
                          esptool_version: str | None = None,
                          now: datetime | None = None) -> dict[str, Any]:
    output_path = _safe_output_path(output_path)
    receipt: dict[str, Any] = {
        "schema": RESTORE_SCHEMA,
        "claim_class": "PHYSICAL-ESP8266-ROM-RECOVERY-FLASH-READBACK-AND-STATUS",
        "result": "IN_PROGRESS",
        "created_utc": _utc_text(),
        "board": BOARD_C,
        "port": port.strip().upper(),
        "identity_preflight_file": Path(identity_preflight_path).name,
        "identity_preflight_sha256": None,
        "rom_identity_receipt_file": Path(rom_identity_path).name,
        "rom_identity_receipt_sha256": None,
        "rom_chip_id_sha256": None,
        "restore_firmware": "sdr8266-rawburst 0.1.5",
        "restore_cpu_mhz": 160,
        "restore_serial_baud": 460800,
        "restore_flash_bytes": 4 * 1024 * 1024,
        "restore_image_file": RESTORE_IMAGE.name,
        "restore_image_bytes": RESTORE_BYTES,
        "restore_image_sha256": RESTORE_SHA256,
        "restore_build_receipt_file": RESTORE_BUILD.name,
        "restore_build_receipt_sha256": RESTORE_BUILD_SHA256,
        "esptool_version": None,
        "write_flash_result": "NOT-RUN",
        "readback_result": "NOT-RUN",
        "readback_sha256": None,
        "radio_off_verified": False,
        "status": None,
        "status_result": "NOT-RUN",
        "commands": [],
        "failure": None,
        "scope": "Board C ESP8266EX only. Recovery uses the Board C CH340 mapping captured by the fresh source baseline and matching prepared ROM chip-ID hash, writes only the pinned rawburst 0.1.5 image, verifies the full readback, and queries final INFO status. No capture, TX, S3, unmatched endpoint, or RF measurement is used.",
    }
    _write_new_receipt(output_path, receipt)
    try:
        persist = lambda: _update_receipt(output_path, receipt)
        (normalized_port, _preflight, prepared, baseline_sha256,
         _prepared_completed) = _validate_identity_receipts(
            port, identity_preflight_path, rom_identity_path, now
        )
        receipt.update({
            "port": normalized_port,
            "identity_preflight_sha256": baseline_sha256,
            "rom_identity_receipt_sha256": _sha256_file(rom_identity_path.resolve()),
            "rom_chip_id_sha256": prepared["rom_chip_id_sha256"].upper(),
        })
        actual_esptool = esptool_version or importlib.metadata.version("esptool")
        if actual_esptool != "4.14.0":
            raise ValueError(f"esptool 4.14.0 is required; found {actual_esptool}")
        receipt["esptool_version"] = actual_esptool
        _build, image_sha256, build_sha256 = _check_artifacts()
        if image_sha256 != RESTORE_SHA256 or build_sha256 != RESTORE_BUILD_SHA256:
            raise ValueError("pinned rawburst 0.1.5 image/build hash changed during validation")

        expected_identity_sha256 = prepared["rom_chip_id_sha256"].upper()
        observed_identity_sha256, _probe = rom_identity.probe_rom_identity(
            normalized_port, receipt["commands"], runner=runner,
            step="confirm_board_c_rom_identity",
        )
        if observed_identity_sha256 != expected_identity_sha256:
            raise ValueError("selected ESP8266 ROM chip ID does not match prepared Board C identity")

        _run_step("image_info", [sys.executable, "-m", "esptool", "--chip", "esp8266",
                                  "image_info", str(RESTORE_IMAGE)], receipt["commands"], runner,
                  persist=persist)
        prewrite_identity_sha256, _prewrite_probe = rom_identity.probe_rom_identity(
            normalized_port, receipt["commands"], runner=runner,
            step="prewrite_board_c_rom_identity",
        )
        if prewrite_identity_sha256 != expected_identity_sha256:
            raise ValueError("Board C ROM identity changed before the recovery write")

        write_command = [sys.executable, "-m", "esptool", "--chip", "esp8266",
                         "--port", normalized_port, "--baud", "115200",
                         "write_flash", "--verify", "0x0", str(RESTORE_IMAGE)]
        receipt["write_flash_result"] = "IN_PROGRESS"
        _update_receipt(output_path, receipt)
        try:
            _run_step("write_flash_verify", write_command, receipt["commands"], runner,
                      persist=persist)
        except KeyboardInterrupt:
            receipt["write_flash_result"] = "INCONCLUSIVE"
            _update_receipt(output_path, receipt)
            raise
        except Exception:
            receipt["write_flash_result"] = "FAIL"
            _update_receipt(output_path, receipt)
            raise
        receipt["write_flash_result"] = "PASS"
        _update_receipt(output_path, receipt)

        receipt["readback_result"] = "IN_PROGRESS"
        _update_receipt(output_path, receipt)
        with tempfile.TemporaryDirectory(prefix="sdr8266-board-c-rom-recovery-readback-") as temp_dir:
            readback_path = Path(temp_dir) / "readback.bin"
            read_command = [sys.executable, "-m", "esptool", "--chip", "esp8266",
                            "--port", normalized_port, "--baud", "115200", "read_flash",
                            "0x0", str(RESTORE_BYTES), str(readback_path)]
            _run_step("read_flash", read_command, receipt["commands"], runner,
                      persist=persist)
            readback_sha256 = _sha256_file(readback_path)
        receipt["readback_sha256"] = readback_sha256
        receipt["readback_result"] = "PASS" if readback_sha256 == RESTORE_SHA256 else "FAIL"
        if readback_sha256 != RESTORE_SHA256:
            raise ValueError("restoration readback SHA-256 differs from the pinned image")

        selected_status_reader = status_reader or identify_rawburst_port
        if selected_status_reader is None:
            raise RuntimeError("rawburst status reader is unavailable")
        receipt["status_result"] = "IN_PROGRESS"
        _update_receipt(output_path, receipt)
        info = selected_status_reader(normalized_port, 460800)
        receipt["status"] = _safe_status(info)
        status_ok = (
            info.get("firmware") == "sdr8266-rawburst"
            and info.get("version") == "0.1.5"
            and info.get("chip") == "ESP8266EX"
            and info.get("flash_bytes") == 4 * 1024 * 1024
            and info.get("cpu_mhz") == 160
            and info.get("serial_baud") == 460800
            and info.get("radio") == "off"
            and info.get("map_safe") is True
        )
        receipt["status_result"] = "PASS" if status_ok else "FAIL"
        _update_receipt(output_path, receipt)
        if not status_ok:
            raise ValueError("restored Board C status does not match rawburst 0.1.5/off")
        receipt["radio_off_verified"] = True
        receipt["result"] = "PASS"
    except KeyboardInterrupt:
        receipt["result"] = "INTERRUPTED"
        receipt["failure"] = "Board C ROM recovery was interrupted"
        if receipt.get("write_flash_result") == "IN_PROGRESS":
            receipt["write_flash_result"] = "INCONCLUSIVE"
        if receipt.get("readback_result") == "IN_PROGRESS":
            receipt["readback_result"] = "INCONCLUSIVE"
        if receipt.get("status_result") == "IN_PROGRESS":
            receipt["status_result"] = "INCONCLUSIVE"
        for command in receipt["commands"]:
            if command.get("state") == "IN_PROGRESS":
                command["state"] = "INTERRUPTED"
    except Exception as exc:
        receipt["failure"] = rom_identity._safe_failure(exc)
        if receipt.get("write_flash_result") == "IN_PROGRESS":
            receipt["write_flash_result"] = "INCONCLUSIVE"
        if receipt.get("readback_result") == "IN_PROGRESS":
            receipt["readback_result"] = "INCONCLUSIVE"
        if receipt.get("status_result") == "IN_PROGRESS":
            receipt["status_result"] = "INCONCLUSIVE"
        if receipt.get("readback_result") == "FAIL":
            receipt["result"] = "FAIL"
        elif receipt.get("write_flash_result") == "FAIL":
            receipt["result"] = "FAIL"
        elif receipt.get("status_result") == "FAIL":
            receipt["result"] = "FAIL"
        elif receipt.get("write_flash_result") == "NOT-RUN":
            receipt["result"] = "BLOCKED"
        else:
            receipt["result"] = "INCONCLUSIVE"
    receipt["completed_utc"] = _utc_text()
    _update_receipt(output_path, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True,
                        help="explicit Board C CH340 locator from the fresh baseline receipt")
    parser.add_argument("--identity-preflight", type=Path, required=True,
                        help="same A/B/C all-off baseline used to prepare the ROM identity")
    parser.add_argument("--rom-identity", type=Path, required=True,
                        help="sanitized ROM identity receipt created by the preparation tool")
    parser.add_argument("--output", type=Path, required=True,
                        help="new recovery receipt under evidence/physical")
    args = parser.parse_args()
    try:
        receipt = recover_candidate_rom(
            args.port, args.identity_preflight, args.rom_identity, args.output
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

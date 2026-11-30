#!/usr/bin/env python3
"""Install one app image at 0x10000 on a positively enrolled ESP32-S3 board."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
SPOOL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SPOOL_ROOT))
import prepare as PREP  # noqa: E402


IDF_PYTHON = Path("C:/Users/_/.codex/idf-tools-v5.5.5/python_env/idf5.5_py3.12_env/Scripts/python.exe")
EXPECTED_IDF_ESPTOOL = "4.12.0"
EXPECTED_UPSTREAM = "3ab3b65bb62f2d9427ee33c2c3b627427e729294"
EXPECTED_PROFILE = "esp32s3"
APP_OFFSET = "0x10000"
VID = 0x303A
PID = 0x1001


class FlashError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def normalize_mac(value: str) -> str:
    return re.sub(r"[^0-9a-f]", "", value.casefold())


def enrolled_port(identity_map: dict[str, Any], board_id: str):
    try:
        from serial.tools import list_ports
    except ImportError as exc:
        raise FlashError("pyserial is required for enrolled device discovery") from exc
    board = next((item for item in identity_map.get("boards", []) if item.get("board_id") == board_id), None)
    if identity_map.get("schema") != "s3-private-board-identities/1" or not board:
        raise FlashError("private identity map does not enroll the selected S3 board")
    enrolled_usb = board.get("usb_serial_number", "").strip().casefold()
    if not enrolled_usb:
        raise FlashError("selected S3 has no enrolled USB serial")
    matches = [item for item in list_ports.comports()
               if isinstance(item.serial_number, str) and item.serial_number.strip().casefold() == enrolled_usb]
    if len(matches) != 1:
        raise FlashError(f"enrolled {board_id} USB identity has {len(matches)} current port matches")
    port = matches[0]
    if (port.vid, port.pid) != (VID, PID):
        raise FlashError("enrolled USB endpoint does not report the expected ESP32-S3 USB identity")
    return board, port


def run_esptool(port: str, args: list[str], log_path: Path, *, accept_disconnect: bool = False):
    command = [str(IDF_PYTHON), "-m", "esptool", "--chip", "esp32s3", "--port", port, *args]
    completed = subprocess.run(command, text=True, capture_output=True, check=False, timeout=180)
    log_path.write_text(completed.stdout + completed.stderr, encoding="utf-8", errors="replace")
    if completed.returncode and not accept_disconnect:
        raise FlashError(f"esptool {args[-1]} failed (exit {completed.returncode}); see private log")
    return completed


def verify_application(board_id: str, identity_map: dict[str, Any], expected_caps_mode: str,
                       private_dir: Path, timeout_s: float = 12.0) -> tuple[str, str, str]:
    try:
        import serial
    except ImportError as exc:
        raise FlashError("pyserial is required for post-flash verification") from exc
    deadline = time.monotonic() + timeout_s
    last_error = "no matching native USB endpoint"
    while time.monotonic() < deadline:
        try:
            _, found = enrolled_port(identity_map, board_id)
            port = serial.Serial(port=None, baudrate=2_000_000, timeout=0.2, write_timeout=2.0,
                                 rtscts=False, dsrdtr=False)
            port.port = found.device
            port.dtr = False
            port.rts = False
            port.open()
            port.dtr = False
            port.rts = False
            port.reset_input_buffer()
            replies = []
            for command, prefix in (("SAFEINFO?", "SAFEINFO "), ("VERSION?", "VERSION "), ("CAPS", "CAPS ")):
                port.write(command.encode("ascii") + b"\n")
                port.flush()
                answer = None
                until = time.monotonic() + 3.0
                while time.monotonic() < until:
                    raw = port.readline()
                    if raw:
                        line = raw.decode("ascii", errors="replace").rstrip("\r\n")
                        if line.startswith(prefix):
                            answer = line
                            break
                        if line.startswith("ERR "):
                            raise FlashError(f"application rejected {command}")
                if answer is None:
                    raise FlashError(f"no {prefix.strip()} response")
                replies.append(answer)
            port.close()
            safe, version_line, caps_line = replies
            if safe != PREP.SAFEINFO:
                raise FlashError("application is not in verified radio-off startup state")
            version = json.loads(version_line[len("VERSION "):])
            expected_revision = ("s3-quad-psram-copybench-0.7.0"
                                 if expected_caps_mode == "copybench"
                                 else EXPECTED_UPSTREAM + "-dirty")
            if version.get("revision") != expected_revision or version.get("profile") != EXPECTED_PROFILE:
                raise FlashError("running firmware identity does not match the pinned receive image")
            caps = set(caps_line.split()[1:])
            if expected_caps_mode == "spool":
                if not {"RX_IQS_SPOOL_V1", "SPOOL_EXPORT_V1"}.issubset(caps):
                    raise FlashError("spool candidate capabilities did not become active")
            elif expected_caps_mode == "baseline":
                if "RX_IQS_TEL" not in caps or "RX_IQS_SPOOL_V1" in caps:
                    raise FlashError("qualified baseline capabilities did not become active")
            elif expected_caps_mode == "copybench":
                if caps != {"SAFEINFO", "COPYBENCH_V7", "FRAMEONLY_V1", "FRAMEPERMUTE_V2",
                            "FRAMEREINSTALL_V1", "FRAMEBACKLOG2_V1"}:
                    raise FlashError("radio-disabled PSRAM copy benchmark capabilities did not become active")
            else:
                raise FlashError("unknown capability verification mode")
            return found.device, version_line, caps_line
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            time.sleep(0.25)
    raise FlashError(f"post-flash application did not verify: {last_error}")


def run(args: argparse.Namespace) -> dict[str, Any]:
    identity_map = read_json(Path(args.identity_map))
    manifest = read_json(Path(args.board_manifest))
    PREP.selected_board(manifest, args.board_id)
    private_board, port = enrolled_port(identity_map, args.board_id)
    expected_rom = normalize_mac(private_board.get("rom_mac", ""))
    if len(expected_rom) != 12:
        raise FlashError("private ROM identity is missing or malformed")

    image = Path(args.image).resolve()
    expected_sha = args.sha256.upper()
    actual_sha = sha256(image)
    if expected_sha != actual_sha:
        raise FlashError("application image does not match the supplied SHA-256")
    if image.stat().st_size == 0 or image.stat().st_size > 0xF0000:
        raise FlashError("application image does not fit the recorded 1 MiB factory partition")
    if not IDF_PYTHON.is_file():
        raise FlashError("pinned ESP-IDF Python is missing")

    private_dir = Path(args.private_log_dir).resolve()
    private_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "schema": "s3-app-only-flash/1",
        "started_utc": utc_now(),
        "board_id": args.board_id,
        "port": port.device,
        "chip": "ESP32-S3",
        "flash_bytes": 4_194_304,
        "psram_bytes_reported": 2_097_152,
        "image": image.name,
        "image_bytes": image.stat().st_size,
        "image_sha256": actual_sha,
        "app_offset": APP_OFFSET,
        "bootloader_partition_nvs_otp_writes": False,
        "backup_performed": False,
        "rom_identity_verified": False,
        "app_write_verified": False,
        "post_flash_status_verified": False,
        "result": "FAIL",
    }

    chip_log = private_dir / f"{args.board_id}-chip-id.log"
    chip = run_esptool(port.device, ["--before", "default_reset", "--after", "no_reset", "chip_id"], chip_log)
    chip_text = chip.stdout + chip.stderr
    mac_match = re.search(r"\bMAC:\s*([0-9a-fA-F:.-]{12,17})", chip_text)
    if not mac_match or normalize_mac(mac_match.group(1)) != expected_rom:
        record["port"] = port.device
        raise FlashError("ROM chip identity does not match the enrolled S3 board; app write refused")
    if "ESP32-S3" not in chip_text:
        raise FlashError("ROM did not identify ESP32-S3; app write refused")
    record["rom_identity_verified"] = True

    flash_id_log = private_dir / f"{args.board_id}-flash-id.log"
    flash_id = run_esptool(port.device, ["--before", "no_reset", "--after", "no_reset", "flash_id"], flash_id_log)
    if not re.search(r"Detected flash size:\s*4MB\b", flash_id.stdout + flash_id.stderr):
        raise FlashError("ROM did not report the authorized 4 MiB flash layout; app write refused")

    write_log = private_dir / f"{args.board_id}-write-flash.log"
    write = run_esptool(port.device,
                        ["--baud", "921600", "--before", "no_reset", "--after", "no_reset",
                         "write_flash", "--flash_mode", "dio", "--flash_size", "4MB", "--flash_freq", "80m",
                         "--verify", APP_OFFSET, str(image)],
                        write_log)
    if "Hash of data verified" not in write.stdout + write.stderr:
        raise FlashError("esptool did not report full application image verification")
    record["app_write_verified"] = True

    reset_log = private_dir / f"{args.board_id}-watchdog-reset.log"
    run_esptool(port.device,
                ["--before", "no_reset", "--after", "watchdog_reset", "chip_id"],
                reset_log, accept_disconnect=True)
    app_port, version_line, caps_line = verify_application(args.board_id, identity_map,
                                                           args.capability_mode, private_dir)
    record["port"] = app_port
    record["version_reply"] = version_line
    record["caps_reply"] = caps_line
    record["safeinfo_reply"] = PREP.SAFEINFO
    record["post_flash_status_verified"] = True
    record["result"] = "PASS"
    record["finished_utc"] = utc_now()
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FlashError(f"refusing to overwrite deployment receipt: {output}")
    output.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), required=True)
    parser.add_argument("--board-manifest", required=True)
    parser.add_argument("--identity-map", required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--capability-mode", choices=("spool", "baseline", "copybench"), required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--private-log-dir", default="C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/spool-run-20261130/esptool")
    return parser.parse_args()


if __name__ == "__main__":
    try:
        result = run(parse_args())
        print(json.dumps(result, indent=2))
    except Exception as error:
        print(f"FAIL: {error}", file=sys.stderr)
        raise SystemExit(1)

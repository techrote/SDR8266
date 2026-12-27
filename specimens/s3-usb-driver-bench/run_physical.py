#!/usr/bin/env python3
"""Run the one-shot, radio-off USB driver benchmark with app-only restore."""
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

ROOT = Path(__file__).resolve().parents[2]
SPECIMEN = Path(__file__).resolve().parent
SPOOL = ROOT / "specimens" / "s3-spool"
sys.path.insert(0, str(SPOOL))
sys.path.insert(0, str(SPOOL / "tools"))
import flash_s3_app as FLASH  # noqa: E402

IMAGE = SPECIMEN / "artifacts" / "s3-usb-driver-txbench-0.1.0.bin"
BUILD_RECEIPT = SPECIMEN / "artifacts" / "build-receipt.json"
BASELINE = ROOT / "specimens" / "s3-rabbit-hole" / "artifacts" / "esp-sdr-iqtel2-quad-psram-0.1.0.bin"
BASELINE_SHA = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
BOARD_MANIFEST = ROOT / "evidence" / "physical" / "auxiliary" / "s3-luna-ready-20261130" / "boards.json"
DEFAULT_IDENTITY_MAP = Path("C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json")
DEFAULT_EVIDENCE_ROOT = ROOT / "evidence" / "physical" / "auxiliary" / "s3-usb-driver-bench-20261205"
APP_OFFSET = "0x10000"
IMAGE_SHA = "F85F7584F8B43B79393895D9A68A4856653E664B4F838E10C01DE06123520B76"
PROFILE = "s3-usb-driver-bench-0.1.0"


class RunError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def validate_inputs(identity_map_path: Path) -> dict:
    for path in (IMAGE, BUILD_RECEIPT, BASELINE, BOARD_MANIFEST, identity_map_path):
        if not path.is_file():
            raise RunError(f"required input is missing: {path}")
    if sha256(IMAGE) != IMAGE_SHA or sha256(BASELINE) != BASELINE_SHA:
        raise RunError("candidate or qualified baseline image hash mismatch")
    receipt = FLASH.read_json(BUILD_RECEIPT)
    if (receipt.get("schema") != "s3-usb-jtag-txbench-build/1"
            or receipt.get("specimen") != "s3-usb-driver-bench"
            or receipt.get("firmware_version") != "0.1.0"
            or receipt.get("target") != "esp32s3"
            or receipt.get("app_sha256") != IMAGE_SHA
            or receipt.get("app_bytes") != IMAGE.stat().st_size
            or receipt.get("physical_execution") != "NOT-RUN"
            or receipt.get("flash_or_reset") is not False
            or "none" not in receipt.get("rf_activity", "").lower()):
        raise RunError("candidate is not bound to the reviewed radio-off build receipt")
    manifest = FLASH.read_json(BOARD_MANIFEST)
    identities = FLASH.read_json(identity_map_path)
    if manifest.get("schema") != "s3-luna-ready/1" or identities.get("schema") != "s3-private-board-identities/1":
        raise RunError("unexpected enrolled S3 manifest or private identity-map schema")
    return {"build": receipt, "manifest": manifest, "identities": identities}


def run_helper(board_id: str, identity_map: Path, image: Path, image_sha: str,
               output: Path, private_dir: Path, *, preflight_only: bool = False) -> dict:
    command = [
        str(FLASH.IDF_PYTHON), str(SPOOL / "tools" / "flash_s3_app.py"),
        "--board-id", board_id,
        "--board-manifest", str(BOARD_MANIFEST),
        "--identity-map", str(identity_map),
        "--image", str(image),
        "--sha256", image_sha,
        "--capability-mode", "baseline",
        "--output", str(output),
        "--private-log-dir", str(private_dir),
    ]
    if preflight_only:
        command.extend(("--require-current-capability-mode", "baseline", "--preflight-only"))
    completed = subprocess.run(command, capture_output=True, text=True, timeout=240, check=False)
    (output.parent / f"{output.stem}.stdout.txt").write_text(
        completed.stdout + completed.stderr, encoding="utf-8", errors="replace")
    if completed.returncode != 0 or not output.is_file():
        raise RunError(f"enrolled S3 app helper failed; see {output.stem}.stdout.txt")
    result = FLASH.read_json(output)
    expected = "PASS_PREFLIGHT" if preflight_only else "PASS"
    if result.get("result") != expected or result.get("board_id") != board_id:
        raise RunError(f"enrolled S3 app helper did not return {expected}")
    return result


def wait_for_enrolled_port(identity_map: dict, board_id: str, expected_port: str,
                           timeout_s: float = 30.0) -> str:
    deadline = time.monotonic() + timeout_s
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            _, found = FLASH.enrolled_port(identity_map, board_id)
            if found.device.casefold() != expected_port.casefold():
                raise RunError("enrolled board reappeared on a different port than the board manifest")
            return found.device
        except RunError:
            raise
        except Exception as error:
            last_error = error
            time.sleep(0.25)
    raise RunError(f"enrolled {board_id} USB identity did not reappear within {timeout_s:.0f}s") from last_error


def install_candidate(board_id: str, expected_port: str, identities: dict,
                      attempt_name: str, private_dir: Path) -> dict:
    private_board = next((item for item in identities.get("boards", [])
                          if item.get("board_id") == board_id), None)
    if private_board is None:
        raise RunError("selected board is absent from the private identity map")
    _, enrolled = FLASH.enrolled_port(identities, board_id)
    if enrolled.device.casefold() != expected_port.casefold():
        raise RunError("current enrolled port does not match the selected board manifest")

    chip_log = private_dir / f"{attempt_name}-{board_id}-candidate-chip-id.log"
    chip = FLASH.run_esptool(expected_port,
                             ["--before", "default_reset", "--after", "no_reset", "chip_id"], chip_log)
    chip_text = chip.stdout + chip.stderr
    observed = re.search(r"\bMAC:\s*([0-9a-fA-F:.-]{12,17})", chip_text)
    expected_rom = FLASH.normalize_mac(str(private_board.get("rom_mac", "")))
    if (not observed or FLASH.normalize_mac(observed.group(1)) != expected_rom
            or "ESP32-S3" not in chip_text):
        raise RunError("ROM identity mismatch; candidate application write refused")

    flash_log = private_dir / f"{attempt_name}-{board_id}-candidate-flash-id.log"
    flash_info = FLASH.run_esptool(expected_port,
                                  ["--before", "no_reset", "--after", "no_reset", "flash_id"], flash_log)
    if not re.search(r"Detected flash size:\s*4MB\b", flash_info.stdout + flash_info.stderr):
        raise RunError("ROM did not confirm the enrolled 4 MiB flash")

    write_log = private_dir / f"{attempt_name}-{board_id}-candidate-write.log"
    write = FLASH.run_esptool(expected_port, [
        "--baud", "921600", "--before", "no_reset", "--after", "no_reset",
        "write_flash", "--flash_mode", "dio", "--flash_size", "4MB", "--flash_freq", "80m",
        "--verify", APP_OFFSET, str(IMAGE),
    ], write_log)
    if "Hash of data verified" not in write.stdout + write.stderr:
        raise RunError("esptool did not verify the complete USB benchmark application")

    reset_log = private_dir / f"{attempt_name}-{board_id}-candidate-reset.log"
    FLASH.run_esptool(expected_port,
                      ["--before", "no_reset", "--after", "watchdog_reset", "chip_id"],
                      reset_log, accept_disconnect=True)
    return {
        "rom_identity_verified": True,
        "flash_size_verified_bytes": 4_194_304,
        "app_write_verified": True,
        "app_offset": APP_OFFSET,
        "app_image_sha256": IMAGE_SHA,
    }


def run_host(board_id: str, port: str, output: Path, timeout_s: float) -> dict:
    host = SPECIMEN / "host" / "run.py"
    command = [sys.executable, str(host), "--port", port,
               "--output-dir", str(output), "--timeout", str(timeout_s)]
    completed = subprocess.run(command, capture_output=True, text=True,
                               timeout=timeout_s + 15.0, check=False)
    (output.parent / "host-run.stdout.txt").write_text(
        completed.stdout + completed.stderr, encoding="utf-8", errors="replace")
    receipt_path = output / "receipt.json"
    if not receipt_path.is_file():
        raise RunError(f"host runner did not create a receipt for {board_id}")
    receipt = FLASH.read_json(receipt_path)
    if completed.returncode != 0 or receipt.get("result") != "PASS":
        raise RunError(f"host USB validation failed for {board_id}; see capture receipt and host-run.stdout.txt")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), required=True)
    parser.add_argument("--attempt-name", default="attempt01")
    parser.add_argument("--identity-map", type=Path, default=DEFAULT_IDENTITY_MAP)
    parser.add_argument("--evidence-root", type=Path, default=DEFAULT_EVIDENCE_ROOT)
    parser.add_argument("--timeout", type=float, default=15.0)
    parser.add_argument("--execute", action="store_true", help="perform one app-only flash/run/restore sequence")
    args = parser.parse_args()
    if not re.fullmatch(r"attempt[0-9]{2}", args.attempt_name):
        parser.error("--attempt-name must match attemptNN")
    validated = validate_inputs(args.identity_map)
    boards = [row for row in validated["manifest"].get("boards", [])
              if row.get("board_id") == args.board_id]
    if len(boards) != 1 or boards[0].get("port") not in {"COM16", "COM27"}:
        raise SystemExit("selected S3 is not uniquely enrolled on an expected port")
    expected_port = boards[0]["port"]
    attempt = args.evidence_root / args.board_id / args.attempt_name
    if attempt.exists():
        raise SystemExit(f"refusing to overwrite attempt directory: {attempt}")
    if not args.execute:
        print(json.dumps({"result": "VALIDATE_ONLY", "board_id": args.board_id,
                          "expected_port": expected_port, "candidate_sha256": IMAGE_SHA,
                          "baseline_sha256": BASELINE_SHA, "physical_operations": "NOT-RUN"}, indent=2))
        return 0

    attempt.mkdir(parents=True)
    (attempt / "candidate-build-receipt.json").write_bytes(BUILD_RECEIPT.read_bytes())
    private_dir = Path(
        f"C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/usb-driver-bench-{args.board_id}-{args.attempt_name}"
    )
    private_dir.mkdir(parents=True, exist_ok=True)
    preflight_path = attempt / "baseline-preflight.json"
    restore_path = attempt / "baseline-restore.json"
    final_path = attempt / "final-radio-off-preflight.json"
    capture_dir = attempt / "capture"
    record = {
        "schema": "sdr8266.s3-usb-driver-bench-physical/1",
        "result": "RUNNING",
        "started_utc": utc_now(),
        "board_id": args.board_id,
        "port": expected_port,
        "candidate_image_sha256": IMAGE_SHA,
        "candidate_image_bytes": IMAGE.stat().st_size,
        "build_receipt_sha256": sha256(BUILD_RECEIPT),
        "runner_sha256": sha256(Path(__file__)),
        "baseline_image_sha256": BASELINE_SHA,
        "app_offset": APP_OFFSET,
        "radio_initialization_in_candidate": "absent",
        "radio_rf_commands_sent": False,
        "host_bulk_payload_sent": False,
        "host_start_command_sent": False,
        "candidate_install_verified": False,
        "host_capture": "NOT-RUN",
        "restore_verified": False,
        "final_radio_off_preflight": False,
        "failure": None,
    }
    write_json(attempt / "physical-receipt.json", record)
    preflight_ok = False
    target_identity_verified = False
    candidate_write_started = False
    host_receipt = None
    failure = None
    restore_failure = None
    try:
        preflight = run_helper(args.board_id, args.identity_map, BASELINE, BASELINE_SHA,
                               preflight_path, private_dir, preflight_only=True)
        if (preflight.get("port") != expected_port
                or preflight.get("pre_flash_status_verified") is not True
                or preflight.get("pre_flash_capability_mode") != "baseline"):
            raise RunError("selected board failed enrolled radio-off IQTEL2 baseline preflight")
        preflight_ok = True
        record["baseline_preflight"] = "PASS"

        # Once the ROM identity passes, a started write always triggers baseline restoration,
        # even if esptool reports an interrupted or unverifiable application write.
        candidate_write_started = True
        install = install_candidate(args.board_id, expected_port, validated["identities"],
                                    args.attempt_name, private_dir)
        target_identity_verified = install["rom_identity_verified"]
        record["candidate_install"] = install
        record["candidate_install_verified"] = True

        current_port = wait_for_enrolled_port(validated["identities"], args.board_id, expected_port)
        host_receipt = run_host(args.board_id, current_port, capture_dir, args.timeout)
        record["host_capture"] = "PASS"
        record["host_receipt"] = {
            "path": "capture/receipt.json",
            "sha256": sha256(capture_dir / "receipt.json"),
            "bulk_file": f"capture/{host_receipt.get('bulk_file')}",
            "bulk_sha256": host_receipt.get("bulk_sha256"),
            "payload_sha256": host_receipt.get("payload_sha256"),
            "host_bulk_elapsed_s": host_receipt.get("host_bulk_elapsed_s"),
            "host_payload_goodput_bytes_per_second": host_receipt.get("host_payload_goodput_bytes_per_second"),
            "device_producer_us": host_receipt.get("device_producer_us"),
            "device_write_call_us": host_receipt.get("device_write_call_us"),
            "device_final_wait_tx_done_us": host_receipt.get("device_final_wait_tx_done_us"),
            "frames": host_receipt.get("frame_count"),
            "payload_bytes": host_receipt.get("payload_bytes"),
        }
    except Exception as error:
        failure = f"{type(error).__name__}: {error}"
    finally:
        # install_candidate validates ROM identity before any write. We conservatively call the
        # baseline restore after any write-stage entry only if the enrolled ROM was positively
        # identified; otherwise the candidate write has been refused by the installer.
        if candidate_write_started:
            try:
                identity = FLASH.read_json(args.identity_map)
                _, current = FLASH.enrolled_port(identity, args.board_id)
                if current.device.casefold() != expected_port.casefold():
                    raise RunError("current enrolled port changed before baseline restoration")
                private_board = next(row for row in identity["boards"] if row["board_id"] == args.board_id)
                rom_log = private_dir / f"{args.attempt_name}-{args.board_id}-restore-chip-id.log"
                rom = FLASH.run_esptool(expected_port,
                                        ["--before", "default_reset", "--after", "no_reset", "chip_id"], rom_log)
                rom_text = rom.stdout + rom.stderr
                observed = re.search(r"\bMAC:\s*([0-9a-fA-F:.-]{12,17})", rom_text)
                if (not observed or FLASH.normalize_mac(observed.group(1)) !=
                        FLASH.normalize_mac(str(private_board.get("rom_mac", "")))
                        or "ESP32-S3" not in rom_text):
                    raise RunError("restore ROM identity did not match the enrolled S3; baseline write refused")
                target_identity_verified = True
                restored = run_helper(args.board_id, args.identity_map, BASELINE, BASELINE_SHA,
                                      restore_path, private_dir)
                record["restore_verified"] = (
                    restored.get("image_sha256") == BASELINE_SHA
                    and restored.get("app_offset") == APP_OFFSET
                    and restored.get("app_write_verified") is True)
                if not record["restore_verified"]:
                    raise RunError("baseline restore receipt failed image/offset verification")
                final = run_helper(args.board_id, args.identity_map, BASELINE, BASELINE_SHA,
                                   final_path, private_dir, preflight_only=True)
                record["final_radio_off_preflight"] = (
                    final.get("result") == "PASS_PREFLIGHT"
                    and final.get("pre_flash_status_verified") is True
                    and final.get("pre_flash_capability_mode") == "baseline")
                if not record["final_radio_off_preflight"]:
                    raise RunError("final IQTEL2 radio-off preflight failed")
            except Exception as error:
                restore_failure = f"{type(error).__name__}: {error}"

    record["finished_utc"] = utc_now()
    if host_receipt is None and (capture_dir / "receipt.json").is_file():
        try:
            host_receipt = FLASH.read_json(capture_dir / "receipt.json")
        except Exception:
            host_receipt = None
    if host_receipt is not None:
        record["host_start_command_sent"] = host_receipt.get("host_start_command_sent") is True
    record["baseline_preflight_pass"] = preflight_ok
    record["target_rom_identity_verified"] = target_identity_verified
    record["failure"] = failure
    record["restore_failure"] = restore_failure
    record["result"] = "PASS" if (
        preflight_ok and record["candidate_install_verified"] and record["host_capture"] == "PASS"
        and record["restore_verified"] and record["final_radio_off_preflight"]
        and failure is None and restore_failure is None
    ) else "FAIL"
    write_json(attempt / "physical-receipt.json", record)
    print(json.dumps({key: record.get(key) for key in (
        "result", "board_id", "port", "host_capture", "restore_verified",
        "final_radio_off_preflight", "failure", "restore_failure")}, indent=2))
    return 0 if record["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Safely run the finite radio-off S3 PSRAM copy-crossover specimen."""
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

IMAGE = SPECIMEN / "artifacts" / "s3-spool-copy-crossover-0.1.0.bin"
BUILD_RECEIPT = SPECIMEN / "artifacts" / "build-receipt.json"
BASELINE = ROOT / "specimens" / "s3-rabbit-hole" / "artifacts" / "esp-sdr-iqtel2-quad-psram-0.1.0.bin"
BASELINE_SHA = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
BOARD_MANIFEST = ROOT / "evidence" / "physical" / "auxiliary" / "s3-luna-ready-20261130" / "boards.json"
DEFAULT_IDENTITY_MAP = Path("C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json")
DEFAULT_EVIDENCE_ROOT = ROOT / "evidence" / "physical" / "auxiliary" / "s3-copy-crossover-20261205"
APP_OFFSET = "0x10000"
PROFILE = "s3-spool-copy-crossover-0.1.0"
READY_PREFIX = "COPYBENCH "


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
    if sha256(BASELINE) != BASELINE_SHA:
        raise RunError("qualified radio-off baseline image hash mismatch")
    receipt = json.loads(BUILD_RECEIPT.read_text(encoding="utf-8-sig"))
    if (receipt.get("schema") != "sdr8266.s3-spool-copy-crossover-build/1"
            or receipt.get("profile") != PROFILE
            or receipt.get("target") != "esp32s3"
            or receipt.get("radio_initialization") != "absent"
            or receipt.get("physical_execution") != "NOT-RUN"
            or receipt.get("image", {}).get("sha256") != sha256(IMAGE)
            or receipt.get("image", {}).get("bytes") != IMAGE.stat().st_size
            or receipt.get("image_app_offset_if_flashed") != APP_OFFSET):
        raise RunError("candidate image does not match its reviewed radio-off build receipt")
    manifest = json.loads(BOARD_MANIFEST.read_text(encoding="utf-8-sig"))
    if manifest.get("schema") != "s3-luna-ready/1":
        raise RunError("unexpected enrolled S3 board manifest schema")
    identities = FLASH.read_json(identity_map_path)
    if identities.get("schema") != "s3-private-board-identities/1":
        raise RunError("unexpected private S3 identity map schema")
    return {"build": receipt, "manifest": manifest, "identities": identities}


def run_helper(board_id: str, identity_map: Path, image: Path, image_sha: str,
               mode: str, output: Path, private_dir: Path, *, preflight_only: bool = False) -> dict:
    command = [
        str(FLASH.IDF_PYTHON), str(SPOOL / "tools" / "flash_s3_app.py"),
        "--board-id", board_id,
        "--board-manifest", str(BOARD_MANIFEST),
        "--identity-map", str(identity_map),
        "--image", str(image),
        "--sha256", image_sha,
        "--capability-mode", mode,
        "--output", str(output),
        "--private-log-dir", str(private_dir),
    ]
    if preflight_only:
        command.extend(("--require-current-capability-mode", mode, "--preflight-only"))
    completed = subprocess.run(command, capture_output=True, text=True, timeout=240, check=False)
    (output.parent / f"{output.stem}.stdout.txt").write_text(
        completed.stdout + completed.stderr, encoding="utf-8", errors="replace")
    if completed.returncode != 0 or not output.is_file():
        raise RunError(f"enrolled S3 app helper failed; see {output.stem}.stdout.txt")
    result = json.loads(output.read_text(encoding="utf-8-sig"))
    expected = "PASS_PREFLIGHT" if preflight_only else "PASS"
    if result.get("result") != expected or result.get("board_id") != board_id:
        raise RunError(f"enrolled S3 app helper did not return {expected}")
    return result


def wait_for_enrolled_port(identity_map: dict, board_id: str, expected_port: str,
                           timeout_s: float = 30.0):
    deadline = time.monotonic() + timeout_s
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            _, found = FLASH.enrolled_port(identity_map, board_id)
            if found.device.casefold() != expected_port.casefold():
                raise RunError("enrolled board reappeared on a different port than the manifest")
            return found
        except Exception as error:
            last_error = error
            if isinstance(error, RunError):
                raise
            time.sleep(0.25)
    raise RunError(f"enrolled {board_id} USB identity did not reappear within {timeout_s:.0f}s") from last_error


def capture_campaign(board_id: str, identity_map: dict, expected_port: str,
                     transcript_path: Path) -> tuple[dict, float, str, float]:
    import serial

    port_wait_started = time.monotonic()
    found = wait_for_enrolled_port(identity_map, board_id, expected_port)
    port_wait_s = time.monotonic() - port_wait_started
    port = serial.Serial(port=None, baudrate=2_000_000, timeout=0.2, write_timeout=2.0,
                         rtscts=False, dsrdtr=False)
    port.dtr = False
    port.rts = False
    port.port = found.device
    port.open()
    transcript = bytearray()
    ready = None
    started = time.monotonic()
    info_sent = False
    try:
        ready_deadline = time.monotonic() + 10.0
        while time.monotonic() < ready_deadline:
            raw = port.readline()
            if raw:
                transcript.extend(raw)
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                if line.startswith(READY_PREFIX + "{"):
                    row = json.loads(line[len(READY_PREFIX):])
                    if row.get("type") == "ready":
                        ready = row
                        break
            elif not info_sent and time.monotonic() - started >= 0.5:
                port.write(b"INFO?\n")
                info_sent = True
        if ready is None:
            raise RunError("candidate did not report a ready record before the finite campaign")
        if (ready.get("profile") != PROFILE or ready.get("radio_initialized") is not False
                or ready.get("psram_initialized") is not True
                or ready.get("psram_bytes", 0) < 2 * 1024 * 1024
                or ready.get("cpu_frequency_hz") != 240_000_000
                or ready.get("command") != "RUN"):
            raise RunError("candidate ready record failed radio-off, PSRAM, CPU, or profile admission")

        run_started_utc = utc_now()
        run_started = time.monotonic()
        if port.write(b"RUN\n") != 4:
            raise RunError("short write for explicit RUN command")
        campaign = None
        deadline = time.monotonic() + 180.0
        while time.monotonic() < deadline:
            raw = port.readline()
            if not raw:
                continue
            transcript.extend(raw)
            line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            if not line.startswith(READY_PREFIX + "{"):
                continue
            row = json.loads(line[len(READY_PREFIX):])
            if row.get("type") == "campaign_complete":
                campaign = row
                break
        if campaign is None:
            raise RunError("campaign completion record timed out")
        if campaign.get("profile") != PROFILE or campaign.get("radio_initialized") is not False:
            raise RunError("campaign completion identity/radio state mismatch")
        final = port.readline()
        if final:
            # Preserve the firmware's final idle record when it is immediately available.
            transcript.extend(final)
        elapsed_s = time.monotonic() - run_started
        transcript_path.write_bytes(transcript)
        return {"ready": ready, "campaign_complete": campaign}, elapsed_s, run_started_utc, port_wait_s
    finally:
        if transcript and not transcript_path.exists():
            transcript_path.write_bytes(transcript)
        port.close()


def run_analyzer(transcript: Path, output_dir: Path) -> dict:
    command = [
        sys.executable, str(SPECIMEN / "analyze_copy_crossover.py"),
        "--input", str(transcript), "--build-receipt", str(BUILD_RECEIPT),
        "--output-dir", str(output_dir),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
    (output_dir.parent / "offline-analysis.stdout.txt").write_text(
        completed.stdout + completed.stderr, encoding="utf-8", errors="replace")
    if completed.returncode != 0:
        raise RunError("offline transcript analysis failed")
    report = json.loads((output_dir / "copy-crossover-analysis.json").read_text(encoding="utf-8"))
    if report.get("disposition") != "PASS_RECEIPTS_AND_COPY_INTEGRITY":
        raise RunError("offline analyzer did not pass the captured campaign")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), required=True)
    parser.add_argument("--attempt-name", default="physical-attempt01")
    parser.add_argument("--identity-map", type=Path, default=DEFAULT_IDENTITY_MAP)
    parser.add_argument("--evidence-root", type=Path, default=DEFAULT_EVIDENCE_ROOT)
    parser.add_argument("--execute", action="store_true", help="perform the bounded app-only flash/run/restore sequence")
    args = parser.parse_args()
    if not re.fullmatch(r"physical-attempt[0-9]{2}", args.attempt_name):
        parser.error("--attempt-name must match physical-attemptNN")
    validated = validate_inputs(args.identity_map)
    attempt = args.evidence_root / args.board_id / args.attempt_name
    if attempt.exists():
        raise SystemExit(f"refusing to overwrite attempt directory: {attempt}")
    boards = [row for row in validated["manifest"].get("boards", [])
              if row.get("board_id") == args.board_id]
    if len(boards) != 1:
        raise SystemExit("selected board is not unique in the enrolled board manifest")
    expected_port = boards[0].get("port")
    if not isinstance(expected_port, str) or not expected_port:
        raise SystemExit("selected board has no enrolled port locator")
    if not args.execute:
        print(json.dumps({"result": "VALIDATE_ONLY", "board_id": args.board_id,
                          "expected_port": expected_port, "candidate_sha256": sha256(IMAGE),
                          "baseline_sha256": BASELINE_SHA, "physical_operations": "NOT-RUN"}, indent=2))
        return 0

    attempt.mkdir(parents=True)
    (attempt / "candidate-build-receipt.json").write_bytes(BUILD_RECEIPT.read_bytes())
    private_dir = Path(f"C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/s3-copy-crossover-{args.board_id}-{args.attempt_name}")
    private_dir.mkdir(parents=True, exist_ok=True)
    transcript = attempt / "serial-transcript.log"
    record: dict = {
        "schema": "sdr8266.s3-spool-copy-crossover-physical/1",
        "result": "RUNNING",
        "started_utc": utc_now(),
        "board_id": args.board_id,
        "port": expected_port,
        "chip": "ESP32-S3",
        "flash_bytes": 4_194_304,
        "psram_bytes_reported": 2_097_152,
        "candidate_image_sha256": sha256(IMAGE),
        "candidate_image_bytes": IMAGE.stat().st_size,
        "app_offset": APP_OFFSET,
        "baseline_image_sha256": BASELINE_SHA,
        "radio_initialization_in_candidate": "absent",
        "rf_commands_sent": False,
        "candidate_install_verified": False,
        "campaign": "NOT-RUN",
        "restore_verified": False,
        "final_radio_off_preflight": False,
        "failure": None,
    }
    write_json(attempt / "physical-receipt.json", record)
    preflight_ok = False
    target_identity_verified = False
    write_attempted = False
    serial_result = None
    analysis = None
    failure = None
    restore_failure = None
    try:
        preflight = run_helper(args.board_id, args.identity_map, BASELINE, BASELINE_SHA,
                               "baseline", attempt / "baseline-preflight.json", private_dir,
                               preflight_only=True)
        if (preflight.get("port") != expected_port
                or preflight.get("pre_flash_status_verified") is not True
                or preflight.get("pre_flash_capability_mode") != "baseline"):
            raise RunError("selected board failed the enrolled radio-off baseline preflight")
        preflight_ok = True
        record["baseline_preflight"] = "PASS"

        write_attempted = True
        identity_map = validated["identities"]
        board_id_data = next(row for row in identity_map["boards"] if row["board_id"] == args.board_id)
        _, identity_port = FLASH.enrolled_port(identity_map, args.board_id)
        if identity_port.device.casefold() != expected_port.casefold():
            raise RunError("enrolled USB port differs from the selected board manifest")
        chip_log = private_dir / f"{args.attempt_name}-{args.board_id}-candidate-chip-id.log"
        chip = FLASH.run_esptool(expected_port,
                                 ["--before", "default_reset", "--after", "no_reset", "chip_id"],
                                 chip_log)
        chip_text = chip.stdout + chip.stderr
        observed = re.search(r"\bMAC:\s*([0-9a-fA-F:.-]{12,17})", chip_text)
        expected_rom = FLASH.normalize_mac(str(board_id_data.get("rom_mac", "")))
        if (not observed or FLASH.normalize_mac(observed.group(1)) != expected_rom
                or "ESP32-S3" not in chip_text):
            raise RunError("ROM chip identity mismatch; candidate write refused")
        target_identity_verified = True
        flash_log = private_dir / f"{args.attempt_name}-{args.board_id}-candidate-flash-id.log"
        flash_info = FLASH.run_esptool(expected_port,
                                      ["--before", "no_reset", "--after", "no_reset", "flash_id"],
                                      flash_log)
        if not re.search(r"Detected flash size:\s*4MB\b", flash_info.stdout + flash_info.stderr):
            raise RunError("ROM did not confirm 4 MiB flash; candidate write refused")

        write_log = private_dir / f"{args.attempt_name}-{args.board_id}-candidate-write.log"
        write = FLASH.run_esptool(expected_port, [
            "--baud", "921600", "--before", "no_reset", "--after", "no_reset",
            "write_flash", "--flash_mode", "dio", "--flash_size", "4MB", "--flash_freq", "80m",
            "--verify", APP_OFFSET, str(IMAGE),
        ], write_log)
        if "Hash of data verified" not in write.stdout + write.stderr:
            raise RunError("esptool did not verify the complete candidate application")
        record["candidate_install_verified"] = True
        record["rom_identity_verified"] = True
        reset_log = private_dir / f"{args.attempt_name}-{args.board_id}-candidate-reset.log"
        FLASH.run_esptool(expected_port,
                          ["--before", "no_reset", "--after", "watchdog_reset", "chip_id"],
                          reset_log, accept_disconnect=True)

        runtime, elapsed, run_started_utc, port_wait_s = capture_campaign(
            args.board_id, identity_map, expected_port, transcript)
        record["campaign"] = runtime["campaign_complete"].get("result", "FAIL")
        record["campaign_start_utc"] = run_started_utc
        record["campaign_elapsed_s"] = elapsed
        record["usb_reenumeration_wait_s"] = port_wait_s
        record["ready"] = runtime["ready"]
        record["campaign_complete"] = runtime["campaign_complete"]
        record["serial_transcript"] = transcript.name
        record["serial_transcript_sha256"] = sha256(transcript)
        if record["campaign"] != "PASS":
            raise RunError("firmware campaign reported FAIL")
    except Exception as error:
        failure = str(error)
        record["failure"] = failure
    finally:
        if write_attempted and target_identity_verified:
            try:
                restored = run_helper(args.board_id, args.identity_map, BASELINE, BASELINE_SHA,
                                      "baseline", attempt / "baseline-restore.json", private_dir)
                record["restore_verified"] = (
                    restored.get("image_sha256") == BASELINE_SHA
                    and restored.get("app_offset") == APP_OFFSET
                    and restored.get("app_write_verified") is True)
                if not record["restore_verified"]:
                    raise RunError("baseline app-only restore receipt failed image/offset verification")
                final = run_helper(args.board_id, args.identity_map, BASELINE, BASELINE_SHA,
                                   "baseline", attempt / "final-radio-off-preflight.json", private_dir,
                                   preflight_only=True)
                record["final_radio_off_preflight"] = (
                    final.get("result") == "PASS_PREFLIGHT"
                    and final.get("pre_flash_status_verified") is True
                    and final.get("pre_flash_capability_mode") == "baseline")
                if not record["final_radio_off_preflight"]:
                    raise RunError("final baseline radio-off preflight did not pass")
            except Exception as error:
                restore_failure = str(error)
        elif write_attempted and not target_identity_verified:
            restore_failure = "ROM identity was not confirmed; no application write or recovery write was issued."

    if transcript.is_file():
        try:
            analysis = run_analyzer(transcript, attempt / "analysis")
            record["analysis"] = {
                "disposition": analysis.get("disposition"),
                "json": "analysis/copy-crossover-analysis.json",
                "markdown": "analysis/copy-crossover-analysis.md",
                "device_log_sha256": analysis.get("device_log_sha256"),
            }
        except Exception as error:
            if failure is None:
                failure = str(error)

    record["finished_utc"] = utc_now()
    record["baseline_preflight_pass"] = preflight_ok
    record["failure"] = failure
    record["restore_failure"] = restore_failure
    result_ok = (preflight_ok and record["candidate_install_verified"]
                 and record["campaign"] == "PASS" and record["restore_verified"]
                 and record["final_radio_off_preflight"]
                 and analysis is not None
                 and analysis.get("disposition") == "PASS_RECEIPTS_AND_COPY_INTEGRITY"
                 and failure is None and restore_failure is None)
    record["result"] = "PASS" if result_ok else "FAIL"
    write_json(attempt / "physical-receipt.json", record)
    print(json.dumps({"result": record["result"], "board_id": args.board_id,
                      "port": expected_port, "attempt": str(attempt),
                      "restore_verified": record["restore_verified"],
                      "final_radio_off_preflight": record["final_radio_off_preflight"],
                      "failure": failure, "restore_failure": restore_failure}, indent=2))
    return 0 if result_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Run the radio-off GDMA raw-LL specimen with enrollment and app restore."""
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
sys.path.insert(0, str(SPOOL / "tools"))
import flash_s3_app as FLASH  # noqa: E402

IMAGE = SPECIMEN / "artifacts" / "s3-spool-gdma-rawll-0.1.1.bin"
BUILD_RECEIPT = SPECIMEN / "artifacts" / "build-receipt-0.1.1.json"
BASELINE = ROOT / "specimens" / "s3-rabbit-hole" / "artifacts" / "esp-sdr-iqtel2-quad-psram-0.1.0.bin"
BASELINE_SHA = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
BOARD_MANIFEST = ROOT / "evidence" / "physical" / "auxiliary" / "s3-luna-ready-20261130" / "boards.json"
DEFAULT_IDENTITY_MAP = Path("C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/luna-ready-20261130/identities.json")
DEFAULT_EVIDENCE_ROOT = ROOT / "evidence" / "physical" / "auxiliary" / "s3-gdma-rawll-v011-20261205"
APP_OFFSET = "0x10000"
PROFILE = "s3-spool-gdma-rawll-0.1.1"
PREFIX = "GDRAWLL "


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
    if (receipt.get("schema") != "sdr8266.s3-spool-gdma-rawll-build/1"
            or receipt.get("profile") != PROFILE
            or receipt.get("target") != "esp32s3"
            or receipt.get("radio_initialization") != "absent"
            or receipt.get("physical_execution") != "NOT-RUN"
            or receipt.get("image", {}).get("sha256") != sha256(IMAGE)
            or receipt.get("image", {}).get("bytes") != IMAGE.stat().st_size
            or receipt.get("image_app_offset_if_flashed") != APP_OFFSET):
        raise RunError("candidate image does not match its radio-off build receipt")
    for relative, digest in receipt.get("source_files", {}).items():
        source = ROOT / Path(relative)
        if not source.is_file() or sha256(source) != digest:
            raise RunError(f"candidate build source changed after receipt: {relative}")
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

    wait_started = time.monotonic()
    found = wait_for_enrolled_port(identity_map, board_id, expected_port)
    port_wait_s = time.monotonic() - wait_started
    port = serial.Serial(port=None, baudrate=2_000_000, timeout=0.2, write_timeout=2.0,
                         rtscts=False, dsrdtr=False)
    port.port = found.device
    port.dtr = False
    port.rts = False
    port.open()
    transcript = bytearray()
    safeinfo = False
    ready = None
    started = time.monotonic()
    info_sent = False
    try:
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            raw = port.readline()
            if raw:
                transcript.extend(raw)
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                if line.startswith("SAFEINFO radio=off wifi_initialized=0 wifi_started=0"):
                    safeinfo = True
                if line.startswith(PREFIX + "{"):
                    row = json.loads(line[len(PREFIX):])
                    if row.get("type") == "ready":
                        ready = row
                if safeinfo and ready is not None:
                    break
            elif not info_sent and time.monotonic() - started >= 0.5:
                port.write(b"INFO?\n")
                info_sent = True
        if ready is None or not safeinfo:
            raise RunError("candidate did not report the expected radio-off SAFEINFO and ready records")
        if (ready.get("profile") != PROFILE or ready.get("radio_initialized") is not False
                or ready.get("psram_initialized") is not True
                or ready.get("psram_bytes", 0) < 2 * 1024 * 1024
                or ready.get("cpu_hz") != 240_000_000 or ready.get("command") != "RUN"):
            raise RunError("candidate ready record failed profile, radio, PSRAM, CPU, or command admission")

        run_started_utc = utc_now()
        run_started = time.monotonic()
        if port.write(b"RUN\n") != 4:
            raise RunError("short write for explicit RUN command")
        complete = None
        idle = None
        deadline = time.monotonic() + 180.0
        while time.monotonic() < deadline:
            raw = port.readline()
            if not raw:
                continue
            transcript.extend(raw)
            line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            if not line.startswith(PREFIX + "{"):
                continue
            row = json.loads(line[len(PREFIX):])
            if row.get("type") == "campaign_complete":
                complete = row
            elif row.get("type") == "idle":
                idle = row
                break
        if complete is None or idle is None:
            raise RunError("campaign completion or idle record timed out")
        if complete.get("profile") != PROFILE or complete.get("radio_initialized") is not False:
            raise RunError("campaign completion profile or radio state mismatch")
        if idle.get("result") != "PASS":
            raise RunError("firmware idle record did not confirm campaign pass")
        elapsed_s = time.monotonic() - run_started
        transcript_path.write_bytes(transcript)
        return {"ready": ready, "campaign_complete": complete, "idle": idle}, elapsed_s, run_started_utc, port_wait_s
    finally:
        if transcript:
            transcript_path.write_bytes(transcript)
        port.close()


def run_analyzer(transcript: Path, output_path: Path) -> dict:
    completed = subprocess.run([
        sys.executable, str(SPECIMEN / "analyze_gdma_rawll.py"),
        "--input", str(transcript), "--build-receipt", str(BUILD_RECEIPT),
        "--output", str(output_path),
    ], capture_output=True, text=True, timeout=120, check=False)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    (output_path.parent / "analysis.stdout.txt").write_text(
        completed.stdout + completed.stderr, encoding="utf-8", errors="replace")
    if completed.returncode != 0 or not output_path.is_file():
        raise RunError("offline transcript analysis failed")
    report = json.loads(output_path.read_text(encoding="utf-8"))
    if report.get("disposition") != "PASS_RAW_LL_COMPLETION_AND_INTEGRITY":
        raise RunError("offline transcript analyzer did not pass the captured campaign")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), default="S3-A")
    parser.add_argument("--attempt-name", default="physical-attempt01")
    parser.add_argument("--identity-map", type=Path, default=DEFAULT_IDENTITY_MAP)
    parser.add_argument("--evidence-root", type=Path, default=DEFAULT_EVIDENCE_ROOT)
    parser.add_argument("--execute", action="store_true", help="perform app-only install/run/restore")
    args = parser.parse_args()
    if not re.fullmatch(r"physical-attempt[0-9]{2}", args.attempt_name):
        parser.error("--attempt-name must match physical-attemptNN")
    validated = validate_inputs(args.identity_map)
    attempt = args.evidence_root / args.board_id / args.attempt_name
    if attempt.exists():
        raise SystemExit(f"refusing to overwrite attempt directory: {attempt}")
    manifest_rows = [row for row in validated["manifest"].get("boards", [])
                     if row.get("board_id") == args.board_id]
    identity_rows = [row for row in validated["identities"].get("boards", [])
                     if row.get("board_id") == args.board_id]
    if len(manifest_rows) != 1 or len(identity_rows) != 1:
        raise SystemExit("selected board is not uniquely enrolled in both manifests")
    expected_port = manifest_rows[0].get("port")
    if not isinstance(expected_port, str) or not expected_port:
        raise SystemExit("selected board has no enrolled port locator")
    if not args.execute:
        print(json.dumps({"result": "VALIDATE_ONLY", "board_id": args.board_id,
                          "expected_port": expected_port, "candidate_sha256": sha256(IMAGE),
                          "baseline_sha256": BASELINE_SHA, "physical_operations": "NOT-RUN"}, indent=2))
        return 0

    attempt.mkdir(parents=True)
    (attempt / "candidate-build-receipt.json").write_bytes(BUILD_RECEIPT.read_bytes())
    private_dir = Path(f"C:/Users/_/.codex/hardware-private/SDR8266-S3-pair/s3-gdma-rawll-v011-{args.board_id}-{args.attempt_name}")
    private_dir.mkdir(parents=True, exist_ok=True)
    transcript = attempt / "serial-transcript.log"
    record: dict = {
        "schema": "sdr8266.s3-spool-gdma-rawll-physical/1",
        "result": "RUNNING",
        "started_utc": utc_now(),
        "board_id": args.board_id,
        "port": expected_port,
        "chip": "ESP32-S3",
        "flash_bytes": 4_194_304,
        "psram_bytes_expected": 2_097_152,
        "candidate_image_sha256": sha256(IMAGE),
        "candidate_image_bytes": IMAGE.stat().st_size,
        "app_offset": APP_OFFSET,
        "baseline_image_sha256": BASELINE_SHA,
        "radio_initialization_in_candidate": "absent",
        "rf_commands_sent": False,
        "baseline_preflight": False,
        "rom_identity_verified": False,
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
    failure = None
    restore_failure = None
    runtime = None
    analysis = None
    try:
        preflight = run_helper(args.board_id, args.identity_map, BASELINE, BASELINE_SHA,
                               "baseline", attempt / "baseline-preflight.json", private_dir,
                               preflight_only=True)
        if (preflight.get("port") != expected_port
                or preflight.get("pre_flash_status_verified") is not True
                or preflight.get("pre_flash_capability_mode") != "baseline"):
            raise RunError("selected board failed enrolled radio-off baseline preflight")
        preflight_ok = True
        record["baseline_preflight"] = True

        _, port = FLASH.enrolled_port(validated["identities"], args.board_id)
        if port.device.casefold() != expected_port.casefold():
            raise RunError("enrolled USB port differs from the selected board manifest")
        expected_rom = FLASH.normalize_mac(str(identity_rows[0].get("rom_mac", "")))
        chip_log = private_dir / f"{args.attempt_name}-{args.board_id}-candidate-chip-id.log"
        chip = FLASH.run_esptool(expected_port,
            ["--before", "default_reset", "--after", "no_reset", "chip_id"], chip_log)
        chip_text = chip.stdout + chip.stderr
        observed = re.search(r"\bMAC:\s*([0-9a-fA-F:.-]{12,17})", chip_text)
        if not observed or FLASH.normalize_mac(observed.group(1)) != expected_rom or "ESP32-S3" not in chip_text:
            raise RunError("ROM chip identity mismatch; candidate write refused")
        target_identity_verified = True
        record["rom_identity_verified"] = True
        flash_log = private_dir / f"{args.attempt_name}-{args.board_id}-candidate-flash-id.log"
        flash_info = FLASH.run_esptool(expected_port,
            ["--before", "no_reset", "--after", "no_reset", "flash_id"], flash_log)
        if not re.search(r"Detected flash size:\s*4MB\b", flash_info.stdout + flash_info.stderr):
            raise RunError("ROM did not confirm 4 MiB flash; candidate write refused")

        write_attempted = True
        write_log = private_dir / f"{args.attempt_name}-{args.board_id}-candidate-write.log"
        write = FLASH.run_esptool(expected_port, [
            "--baud", "921600", "--before", "no_reset", "--after", "no_reset",
            "write_flash", "--flash_mode", "dio", "--flash_size", "4MB", "--flash_freq", "80m",
            "--verify", APP_OFFSET, str(IMAGE),
        ], write_log)
        if "Hash of data verified" not in write.stdout + write.stderr:
            raise RunError("esptool did not verify the complete candidate application")
        record["candidate_install_verified"] = True
        reset_log = private_dir / f"{args.attempt_name}-{args.board_id}-candidate-reset.log"
        FLASH.run_esptool(expected_port,
            ["--before", "no_reset", "--after", "watchdog_reset", "chip_id"],
            reset_log, accept_disconnect=True)

        runtime, elapsed, started_utc, port_wait = capture_campaign(
            args.board_id, validated["identities"], expected_port, transcript)
        record["campaign"] = runtime["campaign_complete"].get("result", "FAIL")
        record["campaign_start_utc"] = started_utc
        record["campaign_elapsed_s"] = elapsed
        record["usb_reenumeration_wait_s"] = port_wait
        record["runtime"] = runtime
        record["transcript_sha256"] = sha256(transcript)
        if record["campaign"] != "PASS":
            raise RunError("firmware campaign reported FAIL")
    except Exception as error:
        failure = str(error)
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
                    raise RunError("final baseline radio-off preflight failed")
            except Exception as error:
                restore_failure = str(error)
        elif write_attempted and not target_identity_verified:
            restore_failure = "ROM identity was not confirmed; no candidate or recovery write was issued."

    if transcript.is_file():
        try:
            analysis = run_analyzer(transcript, attempt / "analysis" / "gdma-rawll-analysis.json")
            record["analysis"] = {
                "disposition": analysis.get("disposition"),
                "json": "analysis/gdma-rawll-analysis.json",
                "markdown": "analysis/gdma-rawll-analysis.md",
                "transcript_sha256": analysis.get("transcript", {}).get("sha256"),
                "median_goodput_bytes_s": analysis.get("median_goodput_bytes_s"),
                "gdma_to_cpu_median_goodput_ratio": analysis.get("gdma_to_cpu_median_goodput_ratio"),
                "runtime_warning_count": len(analysis.get("runtime_warnings", [])),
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
                 and record["final_radio_off_preflight"] and analysis is not None
                 and analysis.get("disposition") == "PASS_RAW_LL_COMPLETION_AND_INTEGRITY"
                 and failure is None and restore_failure is None)
    record["result"] = "PASS" if result_ok else "FAIL"
    write_json(attempt / "physical-receipt.json", record)
    print(json.dumps({"result": record["result"], "board_id": args.board_id,
                      "port": expected_port, "attempt": str(attempt),
                      "campaign": record["campaign"], "restore_verified": record["restore_verified"],
                      "final_radio_off_preflight": record["final_radio_off_preflight"],
                      "failure": failure, "restore_failure": restore_failure}, indent=2))
    return 0 if result_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

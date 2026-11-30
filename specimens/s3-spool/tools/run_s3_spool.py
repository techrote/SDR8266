#!/usr/bin/env python3
"""Run one enrolled-board finite S3 PSRAM spool capture and save its receipt."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
import time
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
SPOOL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SPOOL_ROOT))
sys.path.insert(0, str(SPOOL_ROOT / "host"))
import prepare as PREP  # noqa: E402
import envelope as ENV  # noqa: E402


EXPECTED_REVISION = "3ab3b65bb62f2d9427ee33c2c3b627427e729294-dirty"
EXPECTED_PROFILE = "esp32s3"
USB_VID = 0x303A
USB_PID = 0x1001
BODY_FIXED_BYTES = ENV.HEADER_BYTES + ENV.FOOTER_BYTES
START_TIMEOUT_S = 45.0
EXPORT_TIMEOUT_S = 16.0


class RunError(RuntimeError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def repo_relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.name


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def load_candidate(receipt_path: Path) -> tuple[dict[str, Any], Path]:
    receipt = read_json(receipt_path)
    if receipt.get("schema") != "s3-psram-spool-build/1":
        raise RunError("candidate receipt is not an S3 PSRAM spool build")
    if (receipt.get("upstream_commit") != "3ab3b65bb62f2d9427ee33c2c3b627427e729294"
            or receipt.get("idf_commit") != "b774170ff46c393eeb5e495ea37936038d3f4f4f"
            or receipt.get("psram_mode") != "quad" or receipt.get("psram_mhz") != 40):
        raise RunError("candidate receipt does not match the pinned S3/quad-PSRAM profile")
    image = receipt_path.parent / receipt.get("artifact", "")
    if not image.is_file():
        raise RunError("candidate application image is missing")
    image_data = image.read_bytes()
    if len(image_data) != receipt.get("bytes") or sha256(image_data) != receipt.get("sha256"):
        raise RunError("candidate image length/hash does not match its build receipt")
    return receipt, image


def enrolled_port(identity_map: dict[str, Any], board_id: str):
    try:
        from serial.tools import list_ports
    except ImportError as exc:
        raise RunError("pyserial is required for physical capture") from exc
    enrolled = PREP.private_usb_serial(identity_map, board_id)
    matches = [p for p in list_ports.comports()
               if isinstance(p.serial_number, str) and p.serial_number.strip().casefold() == enrolled]
    if len(matches) != 1:
        raise RunError(f"enrolled {board_id} USB identity has {len(matches)} current port matches")
    port = matches[0]
    if port.vid != USB_VID or port.pid != USB_PID:
        raise RunError(f"enrolled {board_id} endpoint has unexpected USB VID/PID")
    return port


def serial_module():
    try:
        import serial
    except ImportError as exc:
        raise RunError("pyserial is required for physical capture") from exc
    return serial


def query_line(port, command: str, prefix: str, timeout_s: float, transcript: list[str]) -> str:
    port.write(command.encode("ascii") + b"\n")
    port.flush()
    return read_prefix(port, prefix, timeout_s, transcript, command)


def read_prefix(port, prefix: str, timeout_s: float, transcript: list[str], command: str) -> str:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        raw = port.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="replace").rstrip("\r\n")
        transcript.append(line)
        if line.startswith(prefix):
            return line
        if line.startswith("ERR "):
            raise RunError(f"{command} rejected: {line}")
    raise RunError(f"timed out waiting for {prefix!r} after {command}")


def send_capture(port, transcript: list[str]) -> tuple[str, list[str], float]:
    port.write(b"RX IQSSPOOL\n")
    port.flush()
    deadline = time.monotonic() + START_TIMEOUT_S
    start_line = None
    lines: list[str] = []
    started = time.monotonic()
    while time.monotonic() < deadline:
        raw = port.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="replace").rstrip("\r\n")
        transcript.append(line)
        lines.append(line)
        if line.startswith("SPOOL CAPTURE_STARTED "):
            start_line = line
        if line.startswith("SPOOL CAPTURE_INVALID "):
            raise RunError(f"firmware rejected the physical capture: {line}")
        if line == "RXIDLE":
            if start_line is None:
                raise RunError("RXIDLE arrived without the spool start acknowledgment")
            elapsed = time.monotonic() - started
            return start_line, lines, elapsed
    raise RunError("timed out waiting for bounded RX IQSSPOOL teardown/RXIDLE")


def read_exact(port, count: int, timeout_s: float) -> bytes:
    deadline = time.monotonic() + timeout_s
    data = bytearray()
    while len(data) < count and time.monotonic() < deadline:
        chunk = port.read(min(65536, count - len(data)))
        if chunk:
            data.extend(chunk)
    if len(data) != count:
        raise RunError(f"truncated export: received {len(data)} of {count} expected bytes")
    return bytes(data)


def run(args: argparse.Namespace) -> dict[str, Any]:
    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=False)
    transcript: list[str] = []
    receipt: dict[str, Any] = {
        "schema": "s3-psram-spool-capture/1",
        "started_utc": utc_now(),
        "board_id": args.board_id,
        "result": "FAIL",
        "physical_scope": "bounded 4.5 s receive-only IQS1 capture; no source transmitter",
        "candidate_sha256": None,
        "serial_number_published": False,
        "port": None,
        "radio_state": "not checked",
        "capture_host_elapsed_s": None,
        "export_host_elapsed_s": None,
        "failure": None,
    }
    port = None
    capture_id = None
    partial_body = bytearray()
    body_path = output / "spool-export.partial.bin"
    try:
        manifest = read_json(Path(args.board_manifest))
        identity_map = read_json(Path(args.identity_map))
        board = PREP.selected_board(manifest, args.board_id)
        candidate, image = load_candidate(Path(args.candidate_receipt).resolve())
        receipt["candidate_sha256"] = candidate["sha256"]
        receipt["candidate_build_receipt"] = repo_relative(Path(args.candidate_receipt))
        receipt["firmware_image"] = image.name

        found = enrolled_port(identity_map, args.board_id)
        receipt["port"] = found.device
        serial = serial_module()
        port = serial.Serial(port=None, baudrate=2_000_000, timeout=0.15, write_timeout=3.0,
                             rtscts=False, dsrdtr=False)
        port.port = found.device
        port.dtr = False
        port.rts = False
        port.open()
        port.dtr = False
        port.rts = False
        port.reset_input_buffer()

        safe_before = query_line(port, "SAFEINFO?", "SAFEINFO ", 3.0, transcript)
        if safe_before != ENV.SAFEINFO_LINE:
            raise RunError("candidate did not report the exact radio-off startup state")
        version_line = query_line(port, "VERSION?", "VERSION ", 3.0, transcript)
        if not version_line.startswith("VERSION {"):
            raise RunError("candidate VERSION response is malformed")
        version = json.loads(version_line[len("VERSION "):])
        if version.get("revision") != EXPECTED_REVISION or version.get("profile") != EXPECTED_PROFILE:
            raise RunError("connected application is not the pinned S3 source profile")
        caps_line = query_line(port, "CAPS", "CAPS ", 3.0, transcript)
        caps = set(caps_line.split()[1:])
        if not {"RX_IQS_SPOOL_V1", "SPOOL_EXPORT_V1"}.issubset(caps):
            raise RunError("connected firmware does not advertise the built spool protocol")
        receipt["version_reply"] = version_line
        receipt["caps_reply"] = caps_line
        receipt["initial_safeinfo"] = safe_before

        start_line, capture_lines, capture_elapsed = send_capture(port, transcript)
        capture_id = ENV.parse_start(start_line)
        start_text = capture_id.hex()
        receipt["capture_id"] = start_text
        receipt["capture_lines"] = capture_lines
        receipt["capture_host_elapsed_s"] = round(capture_elapsed, 6)
        spool_report = next((line for line in capture_lines if line.startswith("SPOOLRX ")), None)
        if not spool_report or len(spool_report.split()) != 13:
            raise RunError("capture completed without the expected ring result line")
        if spool_report.split()[1] != "0":
            raise RunError(f"receiver ring result is nonzero: {spool_report}")
        if not any(line.startswith("SPOOL CAPTURE_COMPLETE ") for line in capture_lines):
            raise RunError("firmware did not declare the finite spool capture complete")

        safe_after = query_line(port, "SAFEINFO?", "SAFEINFO ", 3.0, transcript)
        ENV.require_safeinfo(safe_after)
        status_line = query_line(port, f"SPOOL STATUS {start_text}", "SPOOL READY ", 3.0, transcript)
        ready = ENV.parse_readiness(status_line, capture_id)
        receipt["after_capture_safeinfo"] = safe_after
        receipt["readiness_line"] = status_line

        export_started = time.monotonic()
        port.write(f"SPOOL EXPORT {start_text}\n".encode("ascii"))
        port.flush()
        begin_raw = port.readline()
        begin_line = begin_raw.decode("ascii", errors="replace").rstrip("\r\n")
        transcript.append(begin_line)
        begin_match = ENV._BEGIN_RE.fullmatch(begin_line)
        if not begin_match:
            raise RunError(f"missing export begin line: {begin_line!r}")
        if bytes.fromhex(begin_match.group(1)) != capture_id:
            raise RunError("export begin line uses a different capture ID")
        expected_body = BODY_FIXED_BYTES + ready.stream_bytes
        partial_body = bytearray(read_exact(port, expected_body, EXPORT_TIMEOUT_S))
        receipt["export_host_elapsed_s"] = round(time.monotonic() - export_started, 6)
        body_path = output / f"spool-{start_text}.sph1"
        body_path.write_bytes(partial_body)
        decoded = ENV.decode_export(
            start_line=start_line,
            safeinfo_line=safe_after,
            readiness_line=status_line,
            begin_line=begin_line,
            body=bytes(partial_body),
            expected_capture_id=capture_id,
        )
        raw_iqs_path = output / f"capture-{start_text}.iqs"
        raw_iqs_path.write_bytes(decoded.raw_iqs_stream)

        port.write(f"SPOOL DISCARD {start_text}\n".encode("ascii"))
        port.flush()
        discarded = read_prefix(port, "SPOOL DISCARDED ", 3.0, transcript, "SPOOL DISCARD")
        if not discarded.endswith(f"id={start_text}"):
            raise RunError("firmware did not confirm discard of the exported capture ID")
        safe_final = query_line(port, "SAFEINFO?", "SAFEINFO ", 3.0, transcript)
        ENV.require_safeinfo(safe_final)

        receipt.update({
            "result": "PASS",
            "radio_state": "verified off after capture and discard",
            "capture": {
                "frames": decoded.header.frame_count,
                "complex_samples": decoded.header.sample_count,
                "raw_iqs_bytes": decoded.header.stream_bytes,
                "duration_us": decoded.header.elapsed_us,
                "center_mhz": decoded.header.center_mhz,
                "input_rate_hz": decoded.header.input_rate_hz,
                "decimation": decoded.header.decimation,
                "component_bits": decoded.header.bits,
                "shift": decoded.header.shift,
                "overflow_count": decoded.header.overflow_count,
                "drop_count": decoded.header.drop_count,
                "guard_flags": decoded.header.guard_flags,
                "stream_crc32": f"{decoded.header.stream_crc32:08x}",
            },
            "export_bytes_including_envelope": len(partial_body),
            "spool_file": {"name": body_path.name, "bytes": body_path.stat().st_size,
                           "sha256": sha256(body_path.read_bytes())},
            "iqs_file": {"name": raw_iqs_path.name, "bytes": raw_iqs_path.stat().st_size,
                          "sha256": sha256(raw_iqs_path.read_bytes())},
            "discard_reply": discarded,
            "final_safeinfo": safe_final,
            "claim_scope": "finite capture and deferred USB export verified; no continuous rate or calibrated RF claim",
        })
    except Exception as exc:
        receipt["failure"] = f"{type(exc).__name__}: {exc}"
        if partial_body:
            try:
                body_path.write_bytes(partial_body)
                receipt["partial_export"] = {"name": body_path.name, "bytes": len(partial_body),
                                              "sha256": sha256(bytes(partial_body))}
            except OSError as write_error:
                receipt["partial_export_write_error"] = str(write_error)
    finally:
        receipt["finished_utc"] = utc_now()
        receipt["serial_transcript"] = transcript
        if port is not None and port.is_open:
            port.close()
        (output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    if receipt["result"] != "PASS":
        raise RunError(receipt["failure"] or "physical spool run failed")
    return receipt


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), required=True)
    parser.add_argument("--board-manifest", required=True, help="public s3-luna-ready board manifest")
    parser.add_argument("--identity-map", required=True, help="private enrolled identity map outside Git")
    parser.add_argument("--candidate-receipt", required=True, help="pinned build receipt for the spool app")
    parser.add_argument("--output-dir", required=True, help="new evidence directory; existing data is never overwritten")
    return parser.parse_args()


if __name__ == "__main__":
    try:
        result = run(parse_args())
        print(json.dumps(result, indent=2))
    except Exception as error:
        print(f"FAIL: {error}", file=sys.stderr)
        raise SystemExit(1)

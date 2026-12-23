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


def load_candidate(receipt_path: Path, profile: ENV.SpoolProfile) -> tuple[dict[str, Any], Path]:
    receipt = read_json(receipt_path)
    if receipt.get("schema") != "s3-psram-spool-build/1":
        raise RunError("candidate receipt is not an S3 PSRAM spool build")
    if (receipt.get("upstream_commit") != "3ab3b65bb62f2d9427ee33c2c3b627427e729294"
            or receipt.get("idf_commit") != "b774170ff46c393eeb5e495ea37936038d3f4f4f"
            or receipt.get("psram_mode") != "quad" or receipt.get("psram_mhz") != 40):
        raise RunError("candidate receipt does not match the pinned S3/quad-PSRAM profile")
    capture_profile = receipt.get("capture_profile", ENV.PROFILE_125K_45S.name)
    if capture_profile != profile.name:
        raise RunError(f"candidate capture profile {capture_profile!r} does not match {profile.name!r}")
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


def send_capture(port, transcript: list[str], path: str = "cpu") -> tuple[str, list[str], float, dict[str, Any], str | None]:
    command_send_ns = time.perf_counter_ns()
    command_send_utc = utc_now()
    operation = "IQSSPOOL_GDMA" if path == "gdma" else "IQSSPOOL"
    port.write(f"RX {operation}\n".encode("ascii"))
    port.flush()
    deadline = time.monotonic() + START_TIMEOUT_S
    start_line = None
    start_ack_ns: int | None = None
    start_ack_utc: str | None = None
    idle_ns: int | None = None
    idle_utc: str | None = None
    invalid_line: str | None = None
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
            start_ack_ns = time.perf_counter_ns()
            start_ack_utc = utc_now()
        if line.startswith("SPOOL CAPTURE_INVALID "):
            invalid_line = line
        if line.startswith("ERR "):
            raise RunError(f"{operation} rejected before capture start: {line}")
        if line == "RXIDLE":
            if start_line is None:
                raise RunError("RXIDLE arrived without the spool start acknowledgment")
            idle_ns = time.perf_counter_ns()
            idle_utc = utc_now()
            elapsed = time.monotonic() - started
            timing = {
                "clock": "shared host time.perf_counter_ns within one process",
                "capture_command_sent_utc": command_send_utc,
                "capture_command_sent_monotonic_ns": command_send_ns,
                "capture_started_ack_received_utc": start_ack_utc,
                "capture_started_ack_received_monotonic_ns": start_ack_ns,
                "rxidle_received_utc": idle_utc,
                "rxidle_received_monotonic_ns": idle_ns,
                "ack_to_rxidle_ms": round((idle_ns - start_ack_ns) / 1_000_000, 3),
                "interpretation": "host-observed serial transaction interval; CAPTURE_STARTED precedes radio initialization and RXIDLE follows shutdown, so these timestamps do not identify exact RF sample edges",
            }
            return start_line, lines, elapsed, timing, invalid_line
    raise RunError("timed out waiting for bounded RX IQSSPOOL teardown/RXIDLE")


def validate_spool_path_line(path_line: str | None, path: str, queue_slots: int = 3) -> dict[str, str]:
    if path not in {"cpu", "gdma"}:
        raise RunError(f"unsupported spool path {path!r}")
    if not path_line:
        if path == "gdma":
            raise RunError("capture completed without the spool-path receipt line")
        return {}  # Legacy CPU-only spool firmware predates this line.
    fields = dict(token.split("=", 1) for token in path_line.split()[2:] if "=" in token)
    if fields.get("mode") != path:
        raise RunError(f"firmware used {fields.get('mode')!r} path instead of requested {path!r}")
    if path == "gdma":
        if type(queue_slots) is not int or not 1 <= queue_slots <= 3:
            raise RunError("candidate build receipt has an invalid GDMA queue size")
        try:
            metrics = {key: int(fields[key]) for key in (
                "batches", "live_batches", "dma_max_cycles", "live_max_cycles", "dma_failures",
                "queue_hwm", "cpu_tail_bytes")}
        except (KeyError, ValueError) as exc:
            raise RunError("GDMA path receipt is missing valid metrics") from exc
        if (metrics["batches"] <= 0 or metrics["live_batches"] <= 0 or
                metrics["live_batches"] > metrics["batches"] or
                metrics["dma_max_cycles"] > 160_000 or metrics["live_max_cycles"] > 160_000 or
                metrics["dma_failures"] != 0 or not 1 <= metrics["queue_hwm"] <= queue_slots or
                metrics["cpu_tail_bytes"] >= 8_416):
            raise RunError(f"GDMA path metrics are outside the admitted bounds: {path_line}")
    elif fields.get("batches") != "0" or fields.get("live_batches") != "0":
        raise RunError(f"CPU reference unexpectedly reported GDMA batches: {path_line}")
    return fields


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
    profile_name = getattr(args, "capture_profile", ENV.PROFILE_125K_45S.name)
    profile = ENV.PROFILES[profile_name]
    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=False)
    transcript: list[str] = []
    path = getattr(args, "path", "cpu")
    receipt: dict[str, Any] = {
        "schema": "s3-psram-spool-capture/1",
        "started_utc": utc_now(),
        "board_id": args.board_id,
        "result": "FAIL",
        "physical_scope": (f"bounded {profile.capture_ms / 1000:g} s receive-only IQS1 capture at "
                           f"{profile.output_rate_hz} configured complex pairs/s; no source transmitter"),
        "capture_profile": profile.name,
        "spool_path": path,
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
        candidate_receipt_path = Path(args.candidate_receipt).resolve()
        candidate, image = load_candidate(candidate_receipt_path, profile)
        receipt["candidate_sha256"] = candidate["sha256"]
        receipt["candidate_build_receipt_sha256"] = sha256(candidate_receipt_path.read_bytes())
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
        required_caps = {profile.capability, "SPOOL_EXPORT_V1"}
        if path == "gdma":
            required_caps.add("RX_IQS_SPOOL_GDMA_V1")
        if not required_caps.issubset(caps):
            raise RunError("connected firmware does not advertise the built spool protocol")
        receipt["version_reply"] = version_line
        receipt["caps_reply"] = caps_line
        receipt["initial_safeinfo"] = safe_before

        start_gate = getattr(args, "start_barrier", None)
        if start_gate is not None:
            # A paired runner can hold both boards here until both have passed
            # identity, radio-off, firmware and capability checks.
            start_gate.wait(timeout=20.0)
        start_line, capture_lines, capture_elapsed, capture_window, capture_invalid = send_capture(port, transcript, path)
        capture_id = ENV.parse_start(start_line)
        start_text = capture_id.hex()
        receipt["capture_id"] = start_text
        receipt["capture_lines"] = capture_lines
        receipt["capture_host_elapsed_s"] = round(capture_elapsed, 6)
        receipt["capture_window_host"] = capture_window
        if capture_invalid:
            receipt["capture_invalid_line"] = capture_invalid
            safe_after_invalid = query_line(port, "SAFEINFO?", "SAFEINFO ", 3.0, transcript)
            ENV.require_safeinfo(safe_after_invalid)
            receipt["after_capture_safeinfo"] = safe_after_invalid
            receipt["radio_state"] = "verified off after invalid capture"
            raise RunError(f"firmware rejected the physical capture: {capture_invalid}")
        spool_report = next((line for line in capture_lines if line.startswith("SPOOLRX ")), None)
        if not spool_report or len(spool_report.split()) != 13:
            raise RunError("capture completed without the expected ring result line")
        if spool_report.split()[1] != "0":
            raise RunError(f"receiver ring result is nonzero: {spool_report}")
        if not any(line.startswith("SPOOL CAPTURE_COMPLETE ") for line in capture_lines):
            raise RunError("firmware did not declare the finite spool capture complete")

        path_line = next((line for line in capture_lines if line.startswith("SPOOL PATH ")), None)
        validate_spool_path_line(path_line, path, candidate.get("gdma_queue_slots", 3))
        if path_line:
            receipt["spool_path_line"] = path_line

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
            profile=profile,
        )
        if abs(decoded.header.sample_count - profile.expected_samples) > profile.sample_tolerance:
            raise RunError(
                f"capture sample count {decoded.header.sample_count} is outside "
                f"{profile.name} nominal bounds around {profile.expected_samples}"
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
                "nominal_output_rate_hz": profile.output_rate_hz,
                "component_bits": decoded.header.bits,
                "shift": decoded.header.shift,
                "overflow_count": decoded.header.overflow_count,
                "drop_count": decoded.header.drop_count,
                "guard_flags": decoded.header.guard_flags,
                "stream_crc32": f"{decoded.header.stream_crc32:08x}",
                "expected_complex_samples": profile.expected_samples,
                "sample_count_tolerance": profile.sample_tolerance,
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
    parser.add_argument("--path", choices=("cpu", "gdma"), default="cpu",
                        help="select the CPU reference or bounded raw-LL GDMA capture path")
    parser.add_argument("--capture-profile", choices=tuple(ENV.PROFILES),
                        default=ENV.PROFILE_125K_45S.name,
                        help="finite acquisition profile; must match the pinned build receipt")
    parser.add_argument("--output-dir", required=True, help="new evidence directory; existing data is never overwritten")
    return parser.parse_args()


if __name__ == "__main__":
    try:
        result = run(parse_args())
        print(json.dumps(result, indent=2))
    except Exception as error:
        print(f"FAIL: {error}", file=sys.stderr)
        raise SystemExit(1)

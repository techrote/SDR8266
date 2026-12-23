#!/usr/bin/env python3
"""Bounded CAP20 and IQS transport experiments for the safe S3 specimen."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import hashlib
import json
import struct
import time
import zlib
from pathlib import Path

import serial
from clock_brackets import ClockBracket, analyze_affine_clock, parse_clock_reply
from iqs_telemetry import (
    MAGIC as IQS_TEL_MAGIC,
    MAGIC_V3 as IQS_TEL_MAGIC_V3,
    MAGIC_V4 as IQS_TEL_MAGIC_V4,
    MAX_RECORDS as IQS_TEL_MAX_RECORDS,
    RECORD_BYTES as IQS_TEL_RECORD_BYTES,
    VERSION as IQS_TEL_VERSION,
    VERSION_V3 as IQS_TEL_VERSION_V3,
    VERSION_V4 as IQS_TEL_VERSION_V4,
    header_struct_for_prefix as iqs_telemetry_header_for_prefix,
    parse_block as parse_iqs_telemetry,
)

IQS_HEADER = struct.Struct("<4sIQHBBHBB")
SPEC_HEADER = struct.Struct("<4sIQIHBBHBB")
IQS_MAX_PAYLOAD_BYTES = 1024
IQS_RATE_CODE = 6
IQS_INPUT_RATE_HZ = 16_000_000
IQS_MODE = 0
IQS_CENTER_MHZ = 2412
REPO_ROOT = Path(__file__).resolve().parents[3]
REPORT_FIELDS = (
    "status detail units pairs elapsed_us late_max work_max frames drops abandoned ffts stopped_by_host"
).split()


def evaluate_iqs_capture(
    *,
    reports: dict,
    frame_count: int,
    sample_count: int,
    crc_errors: int,
    sequence_gaps: int,
    sample_index_gaps: int,
    gap_flags: int,
    drop_flags: int,
    frame_configuration_errors: int = 0,
    bytes_total: int,
    telemetry_requested: bool = False,
    telemetry_summary: dict | None = None,
) -> tuple[str, bool | None, str]:
    """Return continuity, telemetry consistency, and the receipt disposition."""
    terminal_loss_free = all(
        reports.get(field) == 0
        for field in ("drops", "abandoned", "ffts", "stopped_by_host")
    )
    continuity_ok = (
        frame_count > 0
        and sample_count > 0
        and not crc_errors
        and not sequence_gaps
        and not sample_index_gaps
        and not gap_flags
        and not drop_flags
        and not frame_configuration_errors
        and terminal_loss_free
    )
    continuity = "PASS" if continuity_ok else "FAIL"

    telemetry_consistent: bool | None = None
    if telemetry_requested:
        telemetry_consistent = bool(
            telemetry_summary is not None
            and telemetry_summary.get("complete")
            and telemetry_summary.get("frames_enqueued") == reports["frames"]
            and telemetry_summary.get("frames_dropped") == reports["drops"]
            and telemetry_summary.get("accepted_bytes") == bytes_total
            and telemetry_summary.get("queue_remaining_bytes") == 0
        )

    passed = (
        reports["status"] == 0
        and reports["frames"] == frame_count
        and terminal_loss_free
        and continuity == "PASS"
        and (not telemetry_requested or telemetry_consistent is True)
    )
    return continuity, telemetry_consistent, "PASS" if passed else "FAIL"


class Port:
    def __init__(self, name: str, baudrate: int = 2_000_000):
        self.serial = serial.Serial()
        self.serial.port = name
        self.serial.baudrate = baudrate
        self.serial.timeout = 10
        self.serial.dtr = False
        self.serial.rts = False
        self.serial.open()
        self.read_trace: list[dict] | None = None
        self.trace_phase = "unassigned"
        # Native USB Serial/JTAG can enumerate while the S3 is still emitting
        # early boot logs. Let the radio-off startup finish, then discard only
        # that pre-command console output so it cannot prefix SAFEINFO replies.
        time.sleep(1.0)
        deadline = time.monotonic() + 3.0
        quiet_since = time.monotonic()
        while time.monotonic() < deadline:
            waiting = self.serial.in_waiting
            if waiting:
                self.serial.read(waiting)
                quiet_since = time.monotonic()
            elif time.monotonic() - quiet_since >= 0.25:
                break
            else:
                time.sleep(0.02)
        self.serial.reset_input_buffer()

    def close(self) -> None:
        self.serial.close()

    def read_line_bytes(self) -> bytes:
        before = self.serial.in_waiting if self.read_trace is not None else 0
        start_ns = time.perf_counter_ns() if self.read_trace is not None else 0
        raw = self.serial.readline()
        if self.read_trace is not None:
            end_ns = time.perf_counter_ns()
            after = self.serial.in_waiting
            self.read_trace.append(
                {
                    "ordinal": len(self.read_trace),
                    "phase": self.trace_phase,
                    "method": "readline",
                    "requested_bytes": None,
                    "returned_bytes": len(raw),
                    "start_ns": start_ns,
                    "end_ns": end_ns,
                    "in_waiting_before": before,
                    "in_waiting_after": after,
                }
            )
        return raw

    def line(self) -> str:
        raw = self.read_line_bytes()
        if not raw:
            raise TimeoutError("serial line timeout")
        return raw.decode("ascii", errors="replace").strip()

    def read_exact(self, size: int) -> bytes:
        deadline = time.monotonic() + max(10.0, size / 40_000.0)
        result = bytearray()
        while len(result) < size:
            if time.monotonic() >= deadline:
                raise TimeoutError(f"short serial read: {len(result)}/{size}")
            before = self.serial.in_waiting if self.read_trace is not None else 0
            start_ns = time.perf_counter_ns() if self.read_trace is not None else 0
            block = self.serial.read(size - len(result))
            if self.read_trace is not None:
                end_ns = time.perf_counter_ns()
                after = self.serial.in_waiting
                self.read_trace.append(
                    {
                        "ordinal": len(self.read_trace),
                        "phase": self.trace_phase,
                        "method": "read",
                        "requested_bytes": size - len(result),
                        "returned_bytes": len(block),
                        "start_ns": start_ns,
                        "end_ns": end_ns,
                        "in_waiting_before": before,
                        "in_waiting_after": after,
                    }
                )
            if block:
                result.extend(block)
        return bytes(result)

    def command(self, text: str) -> str:
        self.serial.write((text + "\n").encode("ascii"))
        return self.line()


def collect_target_clock_brackets(port: Port, count: int, first_sequence: int) -> list[dict]:
    """Collect causal host/target timestamp brackets without changing radio state."""
    if not 1 <= count <= 64 or not 0 <= first_sequence <= 65_535 - count + 1:
        raise ValueError("clock bracket count or sequence range is invalid")
    saved_trace = port.read_trace
    saved_phase = port.trace_phase
    port.read_trace = None
    observations = []
    try:
        for sequence in range(first_sequence, first_sequence + count):
            command = f"CLOCK? {sequence}\n".encode("ascii")
            host_send_ns = time.perf_counter_ns()
            written = port.serial.write(command)
            host_write_return_ns = time.perf_counter_ns()
            if written != len(command):
                raise IOError(f"short target clock query write: {written}/{len(command)} bytes")
            raw = port.read_line_bytes()
            host_receive_ns = time.perf_counter_ns()
            if not raw:
                raise TimeoutError(f"target clock query {sequence} timed out")
            line = raw.decode("ascii", errors="replace").strip()
            target_us = parse_clock_reply(line, sequence)
            observation = ClockBracket(
                sequence=sequence,
                target_us=target_us,
                host_send_ns=host_send_ns,
                host_write_return_ns=host_write_return_ns,
                host_receive_ns=host_receive_ns,
            )
            observations.append(
                {
                    "sequence": observation.sequence,
                    "target_us": observation.target_us,
                    "host_send_ns": observation.host_send_ns,
                    "host_write_return_ns": observation.host_write_return_ns,
                    "host_receive_ns": observation.host_receive_ns,
                    "reply": line,
                }
            )
    finally:
        port.read_trace = saved_trace
        port.trace_phase = saved_phase
    return observations


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest().upper()


def repo_relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.name


def resolve_enrolled_port(identity_map_path: Path, board_id: str) -> str:
    """Resolve one board by its private enrolled native-USB serial identity."""
    data = json.loads(identity_map_path.read_text(encoding="utf-8-sig"))
    if data.get("schema") != "s3-private-board-identities/1":
        raise RuntimeError("private identity map has an unsupported schema")
    board = next((item for item in data.get("boards", []) if item.get("board_id") == board_id), None)
    if board is None or not board.get("usb_serial_number"):
        raise RuntimeError(f"private identity map does not enroll {board_id}")
    expected = board["usb_serial_number"].strip().casefold()
    from serial.tools import list_ports
    matches = [item for item in list_ports.comports()
               if isinstance(item.serial_number, str) and item.serial_number.strip().casefold() == expected]
    if len(matches) != 1:
        raise RuntimeError(f"enrolled {board_id} USB identity has {len(matches)} current port matches")
    port = matches[0]
    if (port.vid, port.pid) != (0x303A, 0x1001):
        raise RuntimeError(f"enrolled {board_id} endpoint has unexpected USB VID/PID")
    return port.device


def validate_spool_candidate(receipt_path: Path, supplied_sha256: str | None, patch_path: Path) -> dict:
    """Require exact local image and source-patch identities for matched captures."""
    receipt = json.loads(receipt_path.read_text(encoding="utf-8-sig"))
    schema = receipt.get("schema")
    if schema not in (
        "s3-psram-spool-build/1",
        "s3-psram-spool-build/2",
        "s3-psram-spool-build/3",
        "s3-psram-spool-build/4",
        "s3-psram-spool-build/5",
    ):
        raise RuntimeError("candidate receipt is not an S3 PSRAM spool build")
    image = receipt_path.parent / receipt.get("artifact", "")
    if not image.is_file() or image.stat().st_size != receipt.get("bytes"):
        raise RuntimeError("spool image length does not match the candidate build receipt")
    actual_sha = sha256_file(image)
    expected_sha = str(receipt.get("sha256", "")).upper()
    if not expected_sha or actual_sha != expected_sha:
        raise RuntimeError("spool image hash does not match the candidate build receipt")
    if supplied_sha256 and supplied_sha256.upper() != actual_sha:
        raise RuntimeError("supplied firmware SHA-256 does not match the candidate image")
    patch_bytes = patch_path.read_bytes().replace(b"\r\n", b"\n")
    patch_sha = hashlib.sha256(patch_bytes).hexdigest().upper()
    if patch_sha != receipt.get("source_patch_sha256_lf"):
        raise RuntimeError("source patch hash does not match the candidate build receipt")
    queue_bytes = receipt.get("txq_capacity_bytes", 16_384)
    if queue_bytes not in (16_384, 32_768):
        raise RuntimeError("candidate receipt declares an unsupported internal TX queue size")
    segment_bytes = receipt.get("txq_segment_bytes", queue_bytes)
    segment_count = receipt.get("txq_segment_count", 1)
    if (type(segment_bytes) is not int or type(segment_count) is not int
            or segment_bytes <= 0 or segment_count <= 0
            or segment_bytes * segment_count != queue_bytes):
        raise RuntimeError("candidate receipt has an invalid internal TX queue segmentation")
    segment_memory = receipt.get("txq_segment_memory", ["internal"] * segment_count)
    if (not isinstance(segment_memory, list) or len(segment_memory) != segment_count
            or any(memory not in ("internal", "psram") for memory in segment_memory)):
        raise RuntimeError("candidate receipt has an invalid TX queue memory layout")
    txq_timing_telemetry = receipt.get("txq_timing_telemetry", False)
    if type(txq_timing_telemetry) is not bool or txq_timing_telemetry != (
        schema in ("s3-psram-spool-build/3", "s3-psram-spool-build/4", "s3-psram-spool-build/5")
    ):
        raise RuntimeError("candidate timing telemetry flag disagrees with its build receipt schema")
    iqs_epoch_telemetry = receipt.get("iqs_epoch_telemetry", False)
    # Pre-v4 build receipts may serialize this later-added optional field as null.
    # Since those schemas cannot contain the epoch hook, null means disabled.
    epoch_schema = schema in ("s3-psram-spool-build/4", "s3-psram-spool-build/5")
    if not epoch_schema and iqs_epoch_telemetry is None:
        iqs_epoch_telemetry = False
    if type(iqs_epoch_telemetry) is not bool or iqs_epoch_telemetry != epoch_schema:
        raise RuntimeError("candidate IQS epoch telemetry flag disagrees with its build receipt schema")
    target_clock_bracket = receipt.get("target_clock_bracket", False)
    if type(target_clock_bracket) is not bool or target_clock_bracket != (schema == "s3-psram-spool-build/5"):
        raise RuntimeError("candidate target clock bracket flag disagrees with its build receipt schema")
    if target_clock_bracket and not iqs_epoch_telemetry:
        raise RuntimeError("target clock brackets require IQS epoch telemetry")
    if txq_timing_telemetry and (queue_bytes != 32_768 or segment_memory != ["internal", "psram"]):
        raise RuntimeError("timing telemetry requires the 32 KiB internal/PSRAM hybrid queue")
    admission = receipt.get("txq_internal_admission")
    if admission is not None:
        required = (
            "pre_rx_min_free_bytes",
            "pre_rx_min_largest_block_bytes",
            "after_wifi_min_free_bytes",
            "after_wifi_min_largest_block_bytes",
        )
        if any(not isinstance(admission.get(key), int) or admission[key] <= 0 for key in required):
            raise RuntimeError("candidate receipt has an invalid internal queue admission gate")
    return {
        "image_sha256": actual_sha,
        "txq_capacity_bytes": queue_bytes,
        "txq_segment_bytes": segment_bytes,
        "txq_segment_count": segment_count,
        "txq_segment_memory": segment_memory,
        "txq_timing_telemetry": txq_timing_telemetry,
        "iqs_epoch_telemetry": iqs_epoch_telemetry,
        "target_clock_bracket": target_clock_bracket,
        "txq_internal_admission": admission,
    }


def parse_iqs_queue_admission(line: str, expected_capacity: int, thresholds: dict) -> dict:
    parts = line.split()
    if not parts or parts[0] != "IQSQUEUE":
        raise RuntimeError(f"missing IQS queue admission record: {line!r}")
    fields = {}
    for part in parts[1:]:
        if "=" not in part:
            raise RuntimeError("malformed IQS queue admission field")
        key, value = part.split("=", 1)
        if key in fields:
            raise RuntimeError(f"duplicate IQS queue admission field: {key}")
        fields[key] = value
    names = ("capacity", "free_before", "largest_before", "free_alloc", "largest_alloc",
             "free_wifi", "largest_wifi", "result")
    if set(fields) != set(names):
        raise RuntimeError("IQS queue admission record has missing or unknown fields")
    try:
        metrics = {key: int(fields[key]) for key in names[:-1]}
    except ValueError as exc:
        raise RuntimeError("IQS queue admission metric is not an integer") from exc
    if metrics["capacity"] != expected_capacity:
        raise RuntimeError("running firmware TX queue size disagrees with its candidate receipt")
    if fields["result"] not in ("PASS", "FAIL"):
        raise RuntimeError("IQS queue admission result is invalid")
    if fields["result"] != "PASS":
        raise RuntimeError("firmware denied the internal queue memory admission gate")
    checks = (
        ("free_alloc", "pre_rx_min_free_bytes"),
        ("largest_alloc", "pre_rx_min_largest_block_bytes"),
        ("free_wifi", "after_wifi_min_free_bytes"),
        ("largest_wifi", "after_wifi_min_largest_block_bytes"),
    )
    if any(metrics[metric] < thresholds[threshold] for metric, threshold in checks):
        raise RuntimeError("firmware reported PASS below the candidate's internal heap reserve")
    return {"schema": "s3-iqs-queue-admission/1", **metrics, "result": fields["result"],
            "thresholds": dict(thresholds)}


def verify_idle(port: Port, stage: str) -> dict:
    port.serial.write(b"SAFEINFO?\n")
    expected = (
        "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
        "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
    )
    deadline = time.monotonic() + 5.0
    replies = []
    while time.monotonic() < deadline:
        reply = port.line()
        replies.append(reply)
        if reply == expected or reply.endswith(expected):
            return {
                "stage": stage,
                "reply": expected,
                "startup_prefix_discarded": reply != expected,
                "result": "PASS",
            }
    raise RuntimeError(f"{stage}: unexpected safe status replies: {replies!r}")


def collect_read_only_preflight(port: Port, board_id: str, port_name: str) -> dict:
    """Identify an enrolled application and confirm idle state without tuning or RX/TX."""
    idle = verify_idle(port, "read_only_preflight")
    version = port.command("VERSION?")
    caps = port.command("CAPS")
    if not version.startswith("VERSION ") or not caps.startswith("CAPS "):
        raise RuntimeError(f"unexpected read-only identity replies: {version!r}, {caps!r}")
    return {
        "schema": "s3-rabbit-hole-read-only-preflight/1",
        "observed_utc": datetime.now(timezone.utc).isoformat(),
        "result": "PASS_PREFLIGHT",
        "board_id": board_id,
        "port": port_name,
        "identity_method": "private enrolled native-USB identity map; unique current VID/PID match",
        "transport": "native USB Serial/JTAG; DTR/RTS held low",
        "read_only_commands": ["SAFEINFO?", "VERSION?", "CAPS"],
        "safeinfo": idle,
        "firmware_version": version,
        "capabilities": caps,
        "firmware_image_sha256": None,
        "firmware_image_hash_status": "NOT-READ; obtain from exact-image install receipt or ROM flash readback",
        "receive_session_started": False,
        "rf_transmission": "none",
    }


def parse_iqs_report(line: str) -> dict:
    parts = line.split()
    if not parts or parts[0] != "IQSEND" or len(parts) != 1 + len(REPORT_FIELDS):
        raise RuntimeError(f"unexpected IQS terminal line: {line!r}")
    values = dict(zip(REPORT_FIELDS, (int(v) for v in parts[1:])))
    values["status_name"] = "OK" if values["status"] == 0 else f"STATUS_{values['status']}"
    return values


def classify_iqs_telemetry_error(marker: bytes, tail: bytes) -> dict:
    """Classify a line-oriented firmware error that shares the binary marker prefix."""
    response = marker + tail
    normalized = response.rstrip(b"\r\n")
    if normalized == b"IQTELERR":
        return {
            "code": "IQTELERR",
            "message": "firmware completed the command without an exportable telemetry block",
            "response_hex": response.hex(),
        }
    return {
        "code": "unexpected_telemetry_prefix",
        "message": "telemetry response did not start with a supported IQTEL binary marker",
        "response_hex": response.hex(),
    }


def capture_cap20(port: Port, port_name: str, output_dir: Path, samples: int = 4096) -> dict:
    port.serial.write(f"RX CAP20 {samples} 6\n".encode("ascii"))
    start = port.line()
    if start != "RXACTIVE bounded":
        raise RuntimeError(f"CAP20 did not arm receive path: {start!r}")
    header = port.line().split()
    if len(header) != 4 or header[0] != "DATA":
        raise RuntimeError(f"unexpected CAP20 header: {header!r}")
    count, expected_crc, capture_us = int(header[1]), int(header[2], 16), int(header[3])
    if count != samples:
        raise RuntimeError(f"CAP20 count {count} does not match request {samples}")
    payload = port.read_exact((count * 20 + 7) // 8)
    actual_crc = zlib.crc32(payload) & 0xFFFFFFFF
    idle = port.line()
    if idle != "RXIDLE":
        raise RuntimeError(f"CAP20 teardown acknowledgment missing: {idle!r}")
    idle_status = verify_idle(port, "after_cap20")
    path = output_dir / f"{port_name.lower()}-cap20-{count}-rate6.bin"
    path.write_bytes(payload)
    return {
        "command": f"RX CAP20 {count} 6",
        "result": "PASS" if actual_crc == expected_crc else "FAIL",
        "sample_count": count,
        "rate_code": 6,
        "nominal_input_rate_hz": 16_000_000,
        "nominal_capture_horizon_us": count / 16.0,
        "capture_elapsed_us": capture_us,
        "payload_bytes": len(payload),
        "crc32_expected": f"{expected_crc:08X}",
        "crc32_actual": f"{actual_crc:08X}",
        "iq_encoding": "packed signed 10-bit I, negated-Q words, 20 bits per complex pair",
        "artifact": path.name,
        "artifact_sha256": sha256_file(path),
        "idle_verification": idle_status,
    }


def capture_iqs(
    port: Port,
    port_name: str,
    output_dir: Path,
    label: str,
    duration_ms: int,
    decimation: int,
    bits: int,
    telemetry: bool = False,
    firmware_sha256: str | None = None,
    txq_capacity_bytes: int = 16_384,
    txq_internal_admission: dict | None = None,
    txq_segment_memory: list[str] | None = None,
    iqs_epoch_telemetry: bool = False,
    target_clock_bracket: bool = False,
    clock_brackets_per_side: int = 16,
) -> dict:
    capture_started_utc = datetime.now(timezone.utc).isoformat()
    command = "RX IQSTEL" if telemetry else f"RX IQS {duration_ms} {decimation} {bits} {IQS_RATE_CODE}"
    if telemetry:
        if (duration_ms, decimation, bits) != (4500, 128, 8):
            raise ValueError("IQS telemetry uses its fixed 4.5 s / 125 ksample/s / 8-bit profile")
        port.read_trace = []
    clock_preflight = None
    clock_pre = []
    clock_post_preflight = None
    clock_post = []
    clock_post_error = None
    if target_clock_bracket:
        if not telemetry or not iqs_epoch_telemetry:
            raise ValueError("target clock brackets require IQTEL4 telemetry capture")
        if not 1 <= clock_brackets_per_side <= 64:
            raise ValueError("clock brackets per side must be from 1 through 64")
        clock_preflight = verify_idle(port, "before_target_clock_preflight")
        clock_pre = collect_target_clock_brackets(port, clock_brackets_per_side, 0)
    port.trace_phase = "rx-active"
    port.serial.write((command + "\n").encode("ascii"))
    start = port.line()
    if start != "RXACTIVE bounded":
        pre_rx_refusal = (
            start.startswith("IQSQUEUE ") and "result=FAIL" in start
        ) or start == "ERR spool_admission"
        if telemetry and txq_internal_admission is not None and pre_rx_refusal:
            # Queue preparation can fail before Wi-Fi startup, or the internal
            # heap gate can refuse after Wi-Fi was initialized. Distinguish
            # those cases while requiring the same verified final idle state.
            rxidle = port.line()
            if rxidle != "RXIDLE":
                raise RuntimeError(f"pre-RX refusal did not confirm RXIDLE: {rxidle!r}")
            idle_verification = verify_idle(port, "after_queue_admission_failure")
            fields = dict(part.split("=", 1) for part in start.split()[1:] if "=" in part)
            wifi_heap_observed = "reason" not in fields and int(fields.get("free_wifi", "0")) > 0
            failure_phase = "post_wifi_heap_admission" if wifi_heap_observed else "pre_radio_queue_preparation"
            refusal_path = output_dir / "pre-rx-refusal.json"
            if refusal_path.exists():
                raise RuntimeError(f"refusing to overwrite pre-RX refusal evidence: {refusal_path}")
            refusal = {
                "schema": "s3-iqs-pre-rx-refusal/1",
                "observed_utc": datetime.now(timezone.utc).isoformat(),
                "port": port_name,
                "command": command,
                "firmware_image_sha256": firmware_sha256.upper() if firmware_sha256 else None,
                "target_clock_preflight": clock_preflight,
                "target_clock_brackets_before": clock_pre,
                "txq_capacity_bytes": txq_capacity_bytes,
                "txq_internal_admission": txq_internal_admission,
                "firmware_reply": start,
                "failure_phase": failure_phase,
                "rxidle_reply": rxidle,
                "idle_verification": idle_verification,
                "radio_path_started": False,
                "wifi_radio_startup_attempted": wifi_heap_observed,
                "receiver_sampling_started": False,
                "rf_transmission": "none",
                "capture_data_written": False,
                "result": "FAIL",
            }
            refusal_path.write_text(json.dumps(refusal, indent=2) + "\n", encoding="utf-8")
            raise RuntimeError(f"firmware refused capture during {failure_phase}: {start}")
        raise RuntimeError(f"IQS did not arm receive path: {start!r}")
    queue_admission = None
    if telemetry and txq_internal_admission is not None:
        queue_line = port.line()
        try:
            queue_admission = parse_iqs_queue_admission(
                queue_line, txq_capacity_bytes, txq_internal_admission
            )
        except Exception:
            if queue_line.startswith("IQSQUEUE ") and "result=FAIL" in queue_line:
                rxidle = port.line()
                if rxidle == "RXIDLE":
                    idle_verification = verify_idle(port, "after_queue_admission_failure")
                    refusal_path = output_dir / "queue-admission-refusal.json"
                    if refusal_path.exists():
                        raise RuntimeError(f"refusing to overwrite queue refusal evidence: {refusal_path}")
                    refusal = {
                        "schema": "s3-iqs-queue-admission-refusal/1",
                        "observed_utc": datetime.now(timezone.utc).isoformat(),
                        "port": port_name,
                        "command": command,
                        "firmware_image_sha256": firmware_sha256.upper() if firmware_sha256 else None,
                        "txq_capacity_bytes": txq_capacity_bytes,
                        "txq_internal_admission": txq_internal_admission,
                        "rxactive_ack": start,
                        "firmware_reply": queue_line,
                        "rxidle_reply": rxidle,
                        "idle_verification": idle_verification,
                        "radio_path_started": True,
                        "capture_started": False,
                        "capture_data_written": False,
                        "result": "FAIL",
                    }
                    refusal_path.write_text(json.dumps(refusal, indent=2) + "\n", encoding="utf-8")
            raise
    port.trace_phase = "iqs-configuration"
    config = port.line().split()
    if len(config) != 7 or config[0] != "IQS":
        raise RuntimeError(f"unexpected IQS configuration: {config!r}")
    input_rate, got_decimation, got_bits, shift, mode, center_mhz = map(int, config[1:])
    expected_shift = max(0, 15 - bits)
    expected_configuration = (
        IQS_INPUT_RATE_HZ, decimation, bits, expected_shift, IQS_MODE, IQS_CENTER_MHZ,
    )
    accepted_configuration = (
        input_rate, got_decimation, got_bits, shift, mode, center_mhz,
    )
    if accepted_configuration != expected_configuration:
        raise RuntimeError(
            f"device accepted unexpected IQS configuration {accepted_configuration!r}; "
            f"expected {expected_configuration!r}"
        )
    if telemetry and (input_rate, shift, mode, center_mhz) != (16_000_000, 7, 0, 2412):
        raise RuntimeError(f"telemetry profile returned unexpected IQS configuration: {config!r}")

    path = output_dir / f"{port_name.lower()}-iqs-{label}.iqs"
    sample_count = frame_count = bytes_total = payload_total = 0
    crc_errors = sequence_gaps = sample_index_gaps = gap_flags = drop_flags = 0
    frame_configuration_errors = 0
    first_index = last_index = None
    previous_sequence = previous_end = None
    reports: dict | None = None
    stream_started = time.perf_counter()
    with path.open("wb") as f:
        while True:
            port.trace_phase = "iqs-frame-prefix-or-terminal"
            prefix = port.read_exact(4)
            if prefix != b"IQS1":
                port.trace_phase = "iqsend-terminal"
                terminal = (prefix + port.read_line_bytes()).decode("ascii", errors="replace").strip()
                reports = parse_iqs_report(terminal)
                break
            port.trace_phase = "iqs-frame-header"
            suffix = port.read_exact(IQS_HEADER.size - 4)
            header = prefix + suffix
            magic, sequence, sample_index, count, frame_bits, flags, frame_decimation, gain, frame_shift = (
                IQS_HEADER.unpack(header)
            )
            if magic != b"IQS1" or not count or frame_bits not in (4, 8, 16):
                raise RuntimeError(f"invalid IQS frame header: {header.hex()}")
            if frame_bits == 4:
                payload_size = count
            elif frame_bits == 8:
                payload_size = count * 2
            else:
                payload_size = count * 4
            if payload_size > IQS_MAX_PAYLOAD_BYTES:
                raise RuntimeError(
                    f"IQS payload exceeds {IQS_MAX_PAYLOAD_BYTES}-byte frame bound: "
                    f"{payload_size} bytes for {count} {frame_bits}-bit samples"
                )
            port.trace_phase = "iqs-frame-payload"
            payload = port.read_exact(payload_size)
            port.trace_phase = "iqs-frame-crc"
            crc_bytes = port.read_exact(4)
            expected_crc = struct.unpack("<I", crc_bytes)[0]
            actual_crc = zlib.crc32(header + payload) & 0xFFFFFFFF
            crc_errors += int(expected_crc != actual_crc)
            frame_configuration_errors += int(
                frame_bits != got_bits
                or frame_decimation != got_decimation
                or frame_shift != shift
                or bool(flags & ~0x03)
            )
            if previous_sequence is None:
                sequence_gaps += int(sequence != 0)
            elif sequence != previous_sequence + 1:
                sequence_gaps += 1
            if previous_end is not None and sample_index != previous_end:
                sample_index_gaps += 1
            if flags & 1:
                gap_flags += 1
            if flags & 2:
                drop_flags += 1
            if first_index is None:
                if sample_index != 0:
                    sample_index_gaps += 1
                first_index = sample_index
            last_index = sample_index + count - 1
            previous_sequence = sequence
            previous_end = sample_index + count
            frame = header + payload + crc_bytes
            f.write(frame)
            frame_count += 1
            sample_count += count
            payload_total += payload_size
            bytes_total += len(frame)
    wall_s = time.perf_counter() - stream_started
    telemetry_summary = None
    telemetry_path = None
    if telemetry:
        port.trace_phase = "telemetry-header"
        marker = port.read_exact(len(IQS_TEL_MAGIC))
        if marker not in (IQS_TEL_MAGIC, IQS_TEL_MAGIC_V3, IQS_TEL_MAGIC_V4):
            tail_bytes = port.read_line_bytes()
            telemetry_error = classify_iqs_telemetry_error(marker, tail_bytes)
            rxidle_reply = None
            idle_status = None
            idle_error = None
            if telemetry_error["code"] == "IQTELERR":
                try:
                    port.trace_phase = "rxidle-after-telemetry-error"
                    rxidle_reply = port.line()
                    if rxidle_reply != "RXIDLE":
                        raise RuntimeError(f"unexpected receive teardown reply: {rxidle_reply!r}")
                    idle_status = verify_idle(port, "after_iqs_telemetry_error")
                except Exception as exc:
                    idle_error = f"{type(exc).__name__}: {exc}"
            failure_path = output_dir / f"{port_name.lower()}-iqs-telemetry-host-failure.json"
            trace_path = None
            trace_count = 0
            if port.read_trace is not None:
                trace_path = output_dir / f"{port_name.lower()}-iqs-telemetry-host-reads.json"
                trace_count = len(port.read_trace)
                trace_path.write_text(json.dumps(port.read_trace, indent=2) + "\n", encoding="utf-8")
                port.read_trace = None
            failure_receipt = {
                "schema": "s3-rabbit-hole-iqs-telemetry-host-failure/1",
                "result": "FAIL",
                "port": port_name,
                "capture_started_utc": capture_started_utc,
                "command": command,
                "duration_ms": duration_ms,
                "input_rate_hz": input_rate,
                "decimation": decimation,
                "output_rate_hz": input_rate // decimation,
                "component_bits": bits,
                "shift": shift,
                "mode": mode,
                "center_mhz": center_mhz,
                "firmware_image_sha256_supplied": firmware_sha256.upper() if firmware_sha256 else None,
                "device_report": reports,
                "frames_received": frame_count,
                "samples_received": sample_count,
                "crc_errors": crc_errors,
                "sequence_gap_events": sequence_gaps,
                "sample_index_gap_events": sample_index_gaps,
                "gap_flag_frames": gap_flags,
                "drop_flag_frames": drop_flags,
                "iqs_artifact": path.name,
                "iqs_artifact_bytes": path.stat().st_size,
                "iqs_artifact_sha256": sha256_file(path),
                "telemetry_error": telemetry_error,
                "marker_bytes_hex": marker.hex(),
                "tail_bytes_hex": tail_bytes.hex(),
                "rxidle_reply": rxidle_reply,
                "idle_verification": idle_status,
                "idle_verification_error": idle_error,
                "host_read_trace": (
                    {
                        "artifact": trace_path.name,
                        "artifact_bytes": trace_path.stat().st_size,
                        "artifact_sha256": sha256_file(trace_path),
                        "read_calls": trace_count,
                    }
                    if trace_path
                    else None
                ),
            }
            failure_path.write_text(json.dumps(failure_receipt, indent=2) + "\n", encoding="utf-8")
            raise RuntimeError(
                f"telemetry unavailable ({telemetry_error['code']}); "
                f"device report={reports!r}; failure receipt={failure_path}"
            )
        prefix = marker + port.read_exact(2)
        try:
            header_struct = iqs_telemetry_header_for_prefix(prefix)
        except ValueError as exc:
            raise RuntimeError(f"malformed IQTEL header identity: {exc}") from exc
        header = prefix + port.read_exact(header_struct.size - len(prefix))
        header_values = header_struct.unpack(header)
        expected_version = {
            IQS_TEL_MAGIC: IQS_TEL_VERSION,
            IQS_TEL_MAGIC_V3: IQS_TEL_VERSION_V3,
            IQS_TEL_MAGIC_V4: IQS_TEL_VERSION_V4,
        }[marker]
        if (header_values[1] != expected_version or header_values[2] != header_struct.size
                or header_values[3] != IQS_TEL_RECORD_BYTES
                or header_values[5] > IQS_TEL_MAX_RECORDS
                or header_values[6] != header_values[5] * IQS_TEL_RECORD_BYTES):
            raise RuntimeError(f"malformed {marker.decode('ascii')} header identity or payload length")
        payload_bytes = header_values[6]
        port.trace_phase = "telemetry-payload"
        telemetry_raw = header + port.read_exact(payload_bytes)
        telemetry_path = output_dir / f"{port_name.lower()}-iqs-telemetry.bin"
        telemetry_path.write_bytes(telemetry_raw)
        try:
            telemetry_block = parse_iqs_telemetry(telemetry_raw, queue_capacity_bytes=txq_capacity_bytes)
        except Exception:
            if port.read_trace is not None:
                trace_path = output_dir / f"{port_name.lower()}-iqs-telemetry-host-reads.json"
                trace_path.write_text(json.dumps(port.read_trace, indent=2) + "\n", encoding="utf-8")
                port.read_trace = None
            raise
        if iqs_epoch_telemetry and telemetry_block.header["version"] != IQS_TEL_VERSION_V4:
            raise RuntimeError("candidate receipt requires IQTEL4 epoch telemetry")
        telemetry_summary = {
            **telemetry_block.header,
            "event_count": len(telemetry_block.events),
            "event_enqueues": sum(event["enqueued"] for event in telemetry_block.events),
            "event_drops": sum(not event["enqueued"] for event in telemetry_block.events),
            "artifact": telemetry_path.name,
            "artifact_bytes": len(telemetry_raw),
            "artifact_sha256": sha256_file(telemetry_path),
        }
    port.trace_phase = "rxidle"
    idle = port.line()
    if idle != "RXIDLE":
        raise RuntimeError(f"IQS teardown acknowledgment missing: {idle!r}")
    trace_path = None
    trace_hash = None
    trace_count = 0
    if telemetry:
        trace = port.read_trace or []
        port.read_trace = None
        trace_count = len(trace)
        trace_path = output_dir / f"{port_name.lower()}-iqs-telemetry-host-reads.json"
        trace_path.write_text(json.dumps(trace, indent=2) + "\n", encoding="utf-8")
        trace_hash = sha256_file(trace_path)
    if target_clock_bracket:
        clock_post_preflight = verify_idle(port, f"after_iqs_{label}_before_clock")
        try:
            clock_post = collect_target_clock_brackets(port, clock_brackets_per_side, clock_brackets_per_side)
        except Exception as exc:
            clock_post_error = f"{type(exc).__name__}: {exc}"
        idle_status = verify_idle(port, f"after_iqs_{label}_clock_queries")
    else:
        idle_status = verify_idle(port, f"after_iqs_{label}")
    if reports is None:
        raise RuntimeError("missing IQSEND report")
    path_hash = sha256_file(path)
    continuity, telemetry_consistent, result_disposition = evaluate_iqs_capture(
        reports=reports,
        frame_count=frame_count,
        sample_count=sample_count,
        crc_errors=crc_errors,
        sequence_gaps=sequence_gaps,
        sample_index_gaps=sample_index_gaps,
        gap_flags=gap_flags,
        drop_flags=drop_flags,
        frame_configuration_errors=frame_configuration_errors,
        bytes_total=bytes_total,
        telemetry_requested=telemetry,
        telemetry_summary=telemetry_summary,
    )
    clock_correlation = None
    if target_clock_bracket:
        clock_correlation = {
            "result": "FAIL" if clock_post_error else "INCONCLUSIVE",
            "preflight_radio_off": clock_preflight,
            "post_capture_preflight_radio_off": clock_post_preflight,
            "post_query_radio_off": idle_status,
            "brackets_per_side_requested": clock_brackets_per_side,
            "brackets_before": clock_pre,
            "brackets_after": clock_post,
            "query_error": clock_post_error,
        }
        if not clock_post_error and telemetry_summary is not None:
            target_events = {}
            for event_name in ("t_start_us", "iqs_index0_materialized_us"):
                event_time = telemetry_summary.get(event_name)
                if type(event_time) is int:
                    target_events[event_name] = event_time
            if target_events:
                combined = clock_pre + clock_post
                try:
                    clock_analysis = analyze_affine_clock(
                        [ClockBracket(**{key: item[key] for key in (
                            "sequence", "target_us", "host_send_ns", "host_write_return_ns", "host_receive_ns"
                        )}) for item in combined],
                        target_events,
                    )
                    clock_correlation["analysis"] = clock_analysis
                    clock_correlation["result"] = (
                        "PASS"
                        if "t_start_us" in target_events and "iqs_index0_materialized_us" in target_events
                        else "INCONCLUSIVE"
                    )
                    if clock_correlation["result"] == "INCONCLUSIVE":
                        clock_correlation["analysis_limit"] = "IQTEL4 did not report both capture start and index-zero materialization."
                except Exception as exc:
                    clock_correlation["result"] = "FAIL"
                    clock_correlation["analysis_error"] = f"{type(exc).__name__}: {exc}"
            else:
                clock_correlation["result"] = "FAIL"
                clock_correlation["analysis_error"] = "IQTEL4 event timestamps were unavailable."
    result = {
        "command": command,
        "result": result_disposition,
        "continuity": continuity,
        "duration_ms": duration_ms,
        "input_rate_hz": input_rate,
        "decimation": decimation,
        "output_rate_hz": input_rate // decimation,
        "component_bits": bits,
        "shift": shift,
        "mode": mode,
        "center_mhz": center_mhz,
        "frames_received": frame_count,
        "samples_received": sample_count,
        "first_sample_index": first_index,
        "last_sample_index": last_index,
        "crc_errors": crc_errors,
        "sequence_gap_events": sequence_gaps,
        "sample_index_gap_events": sample_index_gaps,
        "gap_flag_frames": gap_flags,
        "drop_flag_frames": drop_flags,
        "frame_configuration_error_frames": frame_configuration_errors,
        "payload_bytes": payload_total,
        "framed_bytes": bytes_total,
        "host_framed_goodput_bytes_per_second": bytes_total / wall_s if wall_s else 0.0,
        "txq_capacity_bytes": txq_capacity_bytes,
        "txq_segment_memory": txq_segment_memory or ["internal"],
        "txq_admission": queue_admission,
        "host_payload_goodput_bytes_per_second": payload_total / wall_s if wall_s else 0.0,
        "host_stream_wall_seconds": wall_s,
        "device_report": reports,
        "idle_verification": idle_status,
        "artifact": path.name,
        "artifact_bytes": path.stat().st_size,
        "artifact_sha256": path_hash,
        "firmware_image_sha256_supplied": firmware_sha256.upper() if firmware_sha256 else None,
    }
    if telemetry_summary is not None:
        result["transport_telemetry"] = telemetry_summary
        result["telemetry_consistent_with_iqs"] = telemetry_consistent
        result["telemetry_host_read_trace"] = {
            "artifact": trace_path.name,
            "artifact_bytes": trace_path.stat().st_size,
            "artifact_sha256": trace_hash,
            "read_calls": trace_count,
        }
    if clock_correlation is not None:
        result["target_clock_correlation"] = clock_correlation
    return result


def capture_spec(port: Port, port_name: str, output_dir: Path, duration_ms: int = 1000) -> dict:
    command = f"RX SPEC {duration_ms} 64 1 0 6 2048 0"
    port.serial.write((command + "\n").encode("ascii"))
    start = port.line()
    if start != "RXACTIVE bounded":
        raise RuntimeError(f"SPEC did not arm receive path: {start!r}")
    config = port.line().split()
    if len(config) != 5 or config[0] != "SPEC":
        raise RuntimeError(f"unexpected SPEC configuration: {config!r}")
    nfft, input_rate, threshold, center_mhz = map(int, config[1:])
    if nfft != 2048 or input_rate != 16_000_000:
        raise RuntimeError(f"device accepted unexpected SPEC settings: {config!r}")
    path = output_dir / f"{port_name.lower()}-spec-2048-stride64-1s.spec"
    frame_count = bytes_total = crc_errors = sequence_gaps = index_gaps = 0
    pair_total = ffts_total = drop_flags = abandoned_flags = 0
    previous_sequence = previous_end = None
    report: dict | None = None
    wall_start = time.perf_counter()
    with path.open("wb") as f:
        while True:
            prefix = port.read_exact(4)
            if prefix != b"SPC1":
                terminal = (prefix + port.serial.readline()).decode("ascii", errors="replace").strip()
                if not terminal.startswith("SPECEND "):
                    raise RuntimeError(f"unexpected SPEC terminal line: {terminal!r}")
                report = parse_iqs_report("IQSEND " + " ".join(terminal.split()[1:]))
                break
            header = prefix + port.read_exact(SPEC_HEADER.size - 4)
            magic, sequence, pair_index, pairs, ffts, flags, gain, drops, log2n, db_step = SPEC_HEADER.unpack(header)
            if magic != b"SPC1" or not pairs or (1 << log2n) != nfft:
                raise RuntimeError(f"invalid SPEC frame header: {header.hex()}")
            payload = port.read_exact(nfft)
            crc_bytes = port.read_exact(4)
            expected_crc = struct.unpack("<I", crc_bytes)[0]
            actual_crc = zlib.crc32(header + payload) & 0xFFFFFFFF
            crc_errors += int(expected_crc != actual_crc)
            if previous_sequence is not None and sequence != previous_sequence + 1:
                sequence_gaps += 1
            if previous_end is not None and pair_index != previous_end:
                index_gaps += 1
            previous_sequence = sequence
            previous_end = pair_index + pairs
            frame = header + payload + crc_bytes
            f.write(frame)
            frame_count += 1
            bytes_total += len(frame)
            pair_total += pairs
            ffts_total += ffts
            drop_flags += int(bool(flags & 4))
            abandoned_flags += int(bool(flags & 2))
    wall_s = time.perf_counter() - wall_start
    idle = port.line()
    if idle != "RXIDLE":
        raise RuntimeError(f"SPEC teardown acknowledgment missing: {idle!r}")
    idle_status = verify_idle(port, "after_spec")
    if report is None:
        raise RuntimeError("missing SPECEND report")
    return {
        "command": command,
        "result": "PASS" if report["status"] == 0 and report["frames"] == frame_count and frame_count > 0 and not crc_errors else "FAIL",
        "claim": "continuous receiver ring, sparse spectral output; no IQ frames are exported by SPEC",
        "duration_ms": duration_ms,
        "input_rate_hz": input_rate,
        "nfft": nfft,
        "stride": 64,
        "units_per_frame": 1,
        "mean_or_max": "mean",
        "threshold_pairs": threshold,
        "center_mhz": center_mhz,
        "frames_received": frame_count,
        "pair_spans_in_frames": pair_total,
        "ffts_in_frames": ffts_total,
        "crc_errors": crc_errors,
        "sequence_gap_events": sequence_gaps,
        "pair_index_gap_events": index_gaps,
        "frame_drop_flag_count": drop_flags,
        "abandoned_work_flag_count": abandoned_flags,
        "framed_bytes": bytes_total,
        "host_framed_goodput_bytes_per_second": bytes_total / wall_s if wall_s else 0.0,
        "host_stream_wall_seconds": wall_s,
        "device_report": report,
        "idle_verification": idle_status,
        "artifact": path.name,
        "artifact_bytes": path.stat().st_size,
        "artifact_sha256": sha256_file(path),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", help="explicit COM port; omit when resolving a private enrollment")
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), help="resolve this enrolled S3 by private USB identity")
    parser.add_argument("--identity-map", type=Path, help="private enrolled identity map outside the repository")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--duration-ms", type=int, default=3000)
    parser.add_argument("--stress-ms", type=int, default=1000)
    parser.add_argument("--baudrate", type=int, default=2_000_000)
    parser.add_argument("--iqs-only", action="store_true", help="run one bounded IQS stream")
    parser.add_argument(
        "--iqs-telemetry",
        action="store_true",
        help="run the fixed 4.5 s receive-only IQS transport telemetry command (requires diagnostic firmware)",
    )
    parser.add_argument(
        "--clock-brackets-per-side",
        type=int,
        default=16,
        help="read-only target timer queries immediately before and after an r10 IQTEL4 capture",
    )
    parser.add_argument("--firmware-sha256", help="optional exact installed app image SHA-256 for the receipt")
    parser.add_argument("--candidate-receipt", type=Path, help="pinned spool build receipt for matched-image capture")
    parser.add_argument("--require-spool-profile", action="store_true",
                        help="require the spool candidate image and spool/export capabilities")
    parser.add_argument(
        "--source-patch", type=Path,
        default=Path(__file__).resolve().parents[1] / "patches" / "safe-rx-adaptation.patch",
        help="exact applied source patch for the firmware receipt",
    )
    parser.add_argument("--iqs-decimation", type=int, default=64)
    parser.add_argument("--iqs-bits", type=int, choices=(4, 8, 16), default=8)
    parser.add_argument(
        "--preflight-only",
        action="store_true",
        help="identify an enrolled board and verify radio-off status without tuning or starting RX/TX",
    )
    args = parser.parse_args()
    if not 1 <= args.duration_ms <= 5000 or not 1 <= args.stress_ms <= 5000:
        parser.error("durations must be in the firmware's 1–5,000 ms receive bound")
    if args.baudrate < 115_200:
        parser.error("baudrate must be at least 115200")
    if args.firmware_sha256 and (len(args.firmware_sha256) != 64 or any(c not in "0123456789abcdefABCDEF" for c in args.firmware_sha256)):
        parser.error("--firmware-sha256 must be 64 hexadecimal characters")
    if not 64 <= args.iqs_decimation <= 1024 or args.iqs_decimation & (args.iqs_decimation - 1):
        parser.error("IQS decimation must be a power of two from 64 through 1024")
    if args.iqs_telemetry and not args.source_patch.is_file():
        parser.error("--source-patch must identify the installed telemetry firmware patch")
    if not 1 <= args.clock_brackets_per_side <= 64:
        parser.error("--clock-brackets-per-side must be from 1 through 64")
    if bool(args.board_id) != bool(args.identity_map):
        parser.error("--board-id and --identity-map must be supplied together")
    if args.preflight_only:
        if not args.board_id or not args.identity_map:
            parser.error("--preflight-only requires an enrolled --board-id and --identity-map")
        if (args.iqs_only or args.iqs_telemetry or args.require_spool_profile
                or args.candidate_receipt or args.firmware_sha256):
            parser.error("--preflight-only cannot be combined with receive or candidate-image options")
    if args.identity_map:
        try:
            enrolled = resolve_enrolled_port(args.identity_map, args.board_id)
        except Exception as exc:
            parser.error(str(exc))
        if args.port and args.port.casefold() != enrolled.casefold():
            parser.error("explicit --port does not match the enrolled board's current endpoint")
        args.port = enrolled
    elif not args.port:
        parser.error("--port or enrolled --board-id/--identity-map is required")
    candidate_sha256 = None
    candidate_details = None
    if args.require_spool_profile:
        if not args.iqs_telemetry or not args.candidate_receipt or not args.firmware_sha256:
            parser.error("--require-spool-profile requires --iqs-telemetry, --candidate-receipt and --firmware-sha256")
        try:
            candidate_details = validate_spool_candidate(
                args.candidate_receipt, args.firmware_sha256, args.source_patch
            )
            candidate_sha256 = candidate_details["image_sha256"]
        except Exception as exc:
            parser.error(str(exc))
    preflight_path = args.output_dir / f"{args.board_id.lower()}-preflight.json" if args.preflight_only else None
    if preflight_path is not None and preflight_path.exists():
        parser.error(f"refusing to overwrite existing preflight receipt: {preflight_path}")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    port = Port(args.port, args.baudrate)
    try:
        if args.preflight_only:
            receipt = collect_read_only_preflight(port, args.board_id, args.port)
            assert preflight_path is not None
            with preflight_path.open("x", encoding="utf-8", newline="\n") as output:
                json.dump(receipt, output, indent=2)
                output.write("\n")
            print(json.dumps(receipt, indent=2))
            return
        before = verify_idle(port, "before")
        version = port.command("VERSION?")
        caps = port.command("CAPS")
        tune = port.command("FREQ 2412")
        if not version.startswith("VERSION ") or not caps.startswith("CAPS ") or tune != "OK stored":
            raise RuntimeError(f"unexpected identity/configuration replies: {version!r}, {caps!r}, {tune!r}")
        if args.require_spool_profile:
            try:
                version_data = json.loads(version[len("VERSION "):])
            except json.JSONDecodeError as exc:
                raise RuntimeError("firmware VERSION reply is not valid JSON") from exc
            if (version_data.get("revision") != "3ab3b65bb62f2d9427ee33c2c3b627427e729294-dirty"
                    or version_data.get("profile") != "esp32s3"):
                raise RuntimeError("firmware VERSION does not match the pinned spool profile source")
            capabilities = set(caps.split()[1:])
            if not {"RX_IQS_TEL", "RX_IQS_SPOOL_V1", "SPOOL_EXPORT_V1"}.issubset(capabilities):
                raise RuntimeError("firmware CAPS does not advertise the required spool and IQTEL modes")
            if candidate_details["txq_internal_admission"] is not None and "RX_IQS_TEL_QMEM_V1" not in capabilities:
                raise RuntimeError("candidate receipt requires queue admission reporting absent from CAPS")
            if candidate_details["txq_timing_telemetry"] and "RX_IQS_TEL_TIMING_V1" not in capabilities:
                raise RuntimeError("candidate receipt requires timing telemetry absent from CAPS")
            if candidate_details["iqs_epoch_telemetry"] and "RX_IQS_TEL_EPOCH_V1" not in capabilities:
                raise RuntimeError("candidate receipt requires IQS epoch telemetry absent from CAPS")
            if candidate_details["target_clock_bracket"] and "TARGET_CLOCK_BRACKET_V1" not in capabilities:
                raise RuntimeError("candidate receipt requires target clock queries absent from CAPS")
        if args.iqs_telemetry:
            if "RX_IQS_TEL" not in caps.split():
                raise RuntimeError("firmware CAPS does not advertise RX_IQS_TEL")
            stream = capture_iqs(
                port,
                args.port,
                args.output_dir,
                "telemetry_8b_125ksps_4500ms",
                4500,
                128,
                8,
                telemetry=True,
                firmware_sha256=args.firmware_sha256,
                txq_capacity_bytes=(candidate_details["txq_capacity_bytes"] if candidate_details else 16_384),
                txq_internal_admission=(candidate_details["txq_internal_admission"] if candidate_details else None),
                txq_segment_memory=(candidate_details["txq_segment_memory"] if candidate_details else ["internal"]),
                iqs_epoch_telemetry=(candidate_details["iqs_epoch_telemetry"] if candidate_details else False),
                target_clock_bracket=(candidate_details["target_clock_bracket"] if candidate_details else False),
                clock_brackets_per_side=args.clock_brackets_per_side,
            )
            after = verify_idle(port, "final")
            patch_path = args.source_patch
            receipt = {
                "schema": "s3-rabbit-hole-iqs-telemetry-experiment/1",
                "board_id": args.board_id,
                "port": args.port,
                "transport": "native USB Serial/JTAG; DTR/RTS held low",
                "host_line_setting_baudrate": args.baudrate,
                "claim_class": "PHYSICAL-RECEIVE-AND-USB-TRANSPORT",
                "rf_transmission": "none",
                "firmware_version": version,
                "firmware_image_sha256": args.firmware_sha256.upper() if args.firmware_sha256 else None,
                "candidate_build_receipt": repo_relative(args.candidate_receipt) if args.candidate_receipt else None,
                "candidate_image_sha256_verified_locally": candidate_sha256,
                "txq_capacity_bytes": (candidate_details["txq_capacity_bytes"] if candidate_details else 16_384),
                "txq_segment_bytes": (candidate_details["txq_segment_bytes"] if candidate_details else 16_384),
                "txq_segment_count": (candidate_details["txq_segment_count"] if candidate_details else 1),
                "txq_segment_memory": (candidate_details["txq_segment_memory"] if candidate_details else ["internal"]),
                "txq_timing_telemetry": (candidate_details["txq_timing_telemetry"] if candidate_details else False),
                "iqs_epoch_telemetry": (candidate_details["iqs_epoch_telemetry"] if candidate_details else False),
                "target_clock_bracket": (candidate_details["target_clock_bracket"] if candidate_details else False),
                "clock_brackets_per_side_requested": args.clock_brackets_per_side,
                "specimen_source_commit": "3ab3b65bb62f2d9427ee33c2c3b627427e729294",
                "safe_rx_patch_sha256": sha256_file(patch_path),
                "source_patch": repo_relative(patch_path),
                "capabilities": caps,
                "tune_reply": tune,
                "idle_checks": [before, after],
                "iqs_stream": stream,
                "calibration": "none; native codes and transport internals only; no signal-level claim",
            }
            path = args.output_dir / f"{args.port.lower()}-iqs-telemetry-experiment.json"
            path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(receipt, indent=2))
            return
        if args.iqs_only:
            output_ksps = f"{16_000 / args.iqs_decimation:g}"
            stream = capture_iqs(
                port,
                args.port,
                args.output_dir,
                f"{args.iqs_bits}b_{output_ksps}ksps_baud{args.baudrate}",
                args.duration_ms,
                args.iqs_decimation,
                args.iqs_bits,
                firmware_sha256=args.firmware_sha256,
            )
            after = verify_idle(port, "final")
            receipt = {
                "schema": "s3-rabbit-hole-iqs-baud-experiment/1",
                "port": args.port,
                "board_id": args.board_id,
                "transport": "native USB Serial/JTAG; DTR/RTS held low",
                "firmware_image_sha256": args.firmware_sha256.upper() if args.firmware_sha256 else None,
                "host_line_setting_baudrate": args.baudrate,
                "iqs_decimation": args.iqs_decimation,
                "iqs_component_bits": args.iqs_bits,
                "claim_class": "PHYSICAL-RECEIVE-AND-USB-TRANSPORT",
                "rf_transmission": "none",
                "firmware_version": version,
                "capabilities": caps,
                "tune_reply": tune,
                "idle_checks": [before, after],
                "iqs_stream": stream,
                "calibration": "none; native codes and throughput only; no signal-level claim",
            }
            path = args.output_dir / f"{args.port.lower()}-iqs-baud{args.baudrate}-experiment.json"
            path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(receipt, indent=2))
            return
        invalid = port.command("RX IQS 0 64 8 6")
        if invalid != "ERR rx_args":
            raise RuntimeError(f"unbounded IQS request was not rejected: {invalid!r}")
        after_reject = verify_idle(port, "after_rejected_unbounded_iqs")
        cap = capture_cap20(port, args.port, args.output_dir)
        spec = capture_spec(port, args.port, args.output_dir)
        streams = [
            capture_iqs(port, args.port, args.output_dir, "8b_250ksps", args.duration_ms, 64, 8),
            capture_iqs(port, args.port, args.output_dir, "16b_125ksps", args.duration_ms, 128, 16),
            capture_iqs(port, args.port, args.output_dir, "16b_250ksps_stress", args.stress_ms, 64, 16),
        ]
        after = verify_idle(port, "final")
        receipt = {
            "schema": "s3-rabbit-hole-rx-experiment/1",
            "port": args.port,
            "transport": "native USB Serial/JTAG; DTR/RTS held low",
            "host_line_setting_baudrate": args.baudrate,
            "claim_class": "PHYSICAL-RECEIVE-AND-USB-TRANSPORT",
            "rf_transmission": "none",
            "firmware_version": version,
            "capabilities": caps,
            "tune_reply": tune,
            "idle_checks": [before, after_reject, after],
            "unbounded_iqs_rejection": {"reply": invalid, "result": "PASS"},
            "finite_capture": cap,
            "sparse_spectrum": spec,
            "iqs_streams": streams,
            "calibration": "none; native codes and throughput only; no signal-level claim",
        }
        path = args.output_dir / f"{args.port.lower()}-experiment.json"
        path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(receipt, indent=2))
    finally:
        port.close()


if __name__ == "__main__":
    main()

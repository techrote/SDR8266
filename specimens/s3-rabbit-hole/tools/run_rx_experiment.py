#!/usr/bin/env python3
"""Bounded CAP20 and IQS transport experiments for the safe S3 specimen."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import time
import zlib
from pathlib import Path

import serial

IQS_HEADER = struct.Struct("<4sIQHBBHBB")
SPEC_HEADER = struct.Struct("<4sIQIHBBHBB")
REPORT_FIELDS = (
    "status detail units pairs elapsed_us late_max work_max frames drops abandoned ffts stopped_by_host"
).split()


class Port:
    def __init__(self, name: str, baudrate: int = 2_000_000):
        self.serial = serial.Serial()
        self.serial.port = name
        self.serial.baudrate = baudrate
        self.serial.timeout = 10
        self.serial.dtr = False
        self.serial.rts = False
        self.serial.open()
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

    def line(self) -> str:
        raw = self.serial.readline()
        if not raw:
            raise TimeoutError("serial line timeout")
        return raw.decode("ascii", errors="replace").strip()

    def read_exact(self, size: int) -> bytes:
        deadline = time.monotonic() + max(10.0, size / 40_000.0)
        result = bytearray()
        while len(result) < size:
            if time.monotonic() >= deadline:
                raise TimeoutError(f"short serial read: {len(result)}/{size}")
            block = self.serial.read(size - len(result))
            if block:
                result.extend(block)
        return bytes(result)

    def command(self, text: str) -> str:
        self.serial.write((text + "\n").encode("ascii"))
        return self.line()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest().upper()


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


def parse_iqs_report(line: str) -> dict:
    parts = line.split()
    if not parts or parts[0] != "IQSEND" or len(parts) != 1 + len(REPORT_FIELDS):
        raise RuntimeError(f"unexpected IQS terminal line: {line!r}")
    values = dict(zip(REPORT_FIELDS, (int(v) for v in parts[1:])))
    values["status_name"] = "OK" if values["status"] == 0 else f"STATUS_{values['status']}"
    return values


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
) -> dict:
    port.serial.write(f"RX IQS {duration_ms} {decimation} {bits} 6\n".encode("ascii"))
    start = port.line()
    if start != "RXACTIVE bounded":
        raise RuntimeError(f"IQS did not arm receive path: {start!r}")
    config = port.line().split()
    if len(config) != 7 or config[0] != "IQS":
        raise RuntimeError(f"unexpected IQS configuration: {config!r}")
    input_rate, got_decimation, got_bits, shift, mode, center_mhz = map(int, config[1:])
    if (got_decimation, got_bits) != (decimation, bits):
        raise RuntimeError(f"device accepted unexpected IQS settings: {config!r}")

    path = output_dir / f"{port_name.lower()}-iqs-{label}.iqs"
    sample_count = frame_count = bytes_total = payload_total = 0
    crc_errors = sequence_gaps = sample_index_gaps = gap_flags = drop_flags = 0
    first_index = last_index = None
    previous_sequence = previous_end = None
    reports: dict | None = None
    stream_started = time.perf_counter()
    with path.open("wb") as f:
        while True:
            prefix = port.read_exact(4)
            if prefix != b"IQS1":
                terminal = (prefix + port.serial.readline()).decode("ascii", errors="replace").strip()
                reports = parse_iqs_report(terminal)
                break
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
            payload = port.read_exact(payload_size)
            crc_bytes = port.read_exact(4)
            expected_crc = struct.unpack("<I", crc_bytes)[0]
            actual_crc = zlib.crc32(header + payload) & 0xFFFFFFFF
            crc_errors += int(expected_crc != actual_crc)
            if previous_sequence is not None and sequence != previous_sequence + 1:
                sequence_gaps += 1
            if previous_end is not None and sample_index != previous_end:
                sample_index_gaps += 1
            if flags & 1:
                gap_flags += 1
            if flags & 2:
                drop_flags += 1
            if first_index is None:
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
    idle = port.line()
    if idle != "RXIDLE":
        raise RuntimeError(f"IQS teardown acknowledgment missing: {idle!r}")
    idle_status = verify_idle(port, f"after_iqs_{label}")
    if reports is None:
        raise RuntimeError("missing IQSEND report")
    path_hash = sha256_file(path)
    continuity = (
        "PASS"
        if not crc_errors and not sequence_gaps and not sample_index_gaps and not gap_flags and not drop_flags
        else "FAIL"
    )
    result = {
        "command": f"RX IQS {duration_ms} {decimation} {bits} 6",
        "result": "PASS" if reports["status"] == 0 and reports["frames"] == frame_count and not crc_errors else "FAIL",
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
        "payload_bytes": payload_total,
        "framed_bytes": bytes_total,
        "host_framed_goodput_bytes_per_second": bytes_total / wall_s if wall_s else 0.0,
        "host_payload_goodput_bytes_per_second": payload_total / wall_s if wall_s else 0.0,
        "host_stream_wall_seconds": wall_s,
        "device_report": reports,
        "idle_verification": idle_status,
        "artifact": path.name,
        "artifact_bytes": path.stat().st_size,
        "artifact_sha256": path_hash,
    }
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
    parser.add_argument("--port", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--duration-ms", type=int, default=3000)
    parser.add_argument("--stress-ms", type=int, default=1000)
    parser.add_argument("--baudrate", type=int, default=2_000_000)
    parser.add_argument("--iqs-only", action="store_true", help="run one bounded IQS stream")
    parser.add_argument("--iqs-decimation", type=int, default=64)
    parser.add_argument("--iqs-bits", type=int, choices=(4, 8, 16), default=8)
    args = parser.parse_args()
    if not 1 <= args.duration_ms <= 5000 or not 1 <= args.stress_ms <= 5000:
        parser.error("durations must be in the firmware's 1–5,000 ms receive bound")
    if args.baudrate < 115_200:
        parser.error("baudrate must be at least 115200")
    if not 64 <= args.iqs_decimation <= 1024 or args.iqs_decimation & (args.iqs_decimation - 1):
        parser.error("IQS decimation must be a power of two from 64 through 1024")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    port = Port(args.port, args.baudrate)
    try:
        before = verify_idle(port, "before")
        version = port.command("VERSION?")
        caps = port.command("CAPS")
        tune = port.command("FREQ 2412")
        if not version.startswith("VERSION ") or not caps.startswith("CAPS ") or tune != "OK stored":
            raise RuntimeError(f"unexpected identity/configuration replies: {version!r}, {caps!r}, {tune!r}")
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
            )
            after = verify_idle(port, "final")
            receipt = {
                "schema": "s3-rabbit-hole-iqs-baud-experiment/1",
                "port": args.port,
                "transport": "native USB Serial/JTAG; DTR/RTS held low",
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

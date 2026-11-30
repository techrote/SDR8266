#!/usr/bin/env python3
"""Run one preregistered source-off COM16 CAP20 timing/integrity trial."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path

import serial

SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Port:
    def __init__(self, name: str, baudrate: int = 2_000_000):
        self.serial = serial.Serial()
        self.serial.port = name
        self.serial.baudrate = baudrate
        self.serial.timeout = 0.1
        self.serial.dtr = False
        self.serial.rts = False
        self.serial.open()
        time.sleep(0.25)
        self.serial.reset_input_buffer()

    def close(self) -> None:
        self.serial.close()

    def line(self, timeout_s: float = 5.0) -> str:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            row = self.serial.readline()
            if row:
                return row.decode("ascii", errors="replace").strip()
        raise TimeoutError("serial response timeout")

    def response(self, command: str, predicate, timeout_s: float = 5.0) -> dict:
        started = time.perf_counter_ns()
        self.serial.write((command + "\n").encode("ascii"))
        rows = []
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            row = self.serial.readline()
            if not row:
                continue
            line = row.decode("ascii", errors="replace").strip()
            rows.append(line)
            if predicate(line):
                return {
                    "command": command,
                    "response_host_mono_ns": time.perf_counter_ns(),
                    "elapsed_ms": (time.perf_counter_ns() - started) / 1_000_000,
                    "reply": line,
                    "preceding_lines": rows[:-1],
                }
        raise TimeoutError(f"no response to {command!r}; received {rows!r}")

    def read_exact(self, size: int, timeout_s: float = 5.0) -> bytes:
        deadline = time.monotonic() + timeout_s
        out = bytearray()
        while len(out) < size and time.monotonic() < deadline:
            block = self.serial.read(size - len(out))
            if block:
                out.extend(block)
        if len(out) != size:
            raise TimeoutError(f"short binary read: {len(out)}/{size}")
        return bytes(out)


def verify_s3_idle(port: Port, stage: str) -> dict:
    row = port.response("SAFEINFO?", lambda x: x.endswith(SAFEINFO))
    row.update({"stage": stage, "result": "PASS"})
    return row


def read_source_state(port: Port, stage: str) -> dict:
    info = port.response("INFO", lambda x: x.startswith("{") and '"type":"info"' in x)
    parsed = json.loads(info["reply"])
    gate = port.response("TX GATE?", lambda x: x.startswith("TG "))
    gate_fields = gate["reply"].split()
    ok = (
        parsed.get("firmware") == "sdr8266-tx-fixed-2412"
        and parsed.get("version") == "0.1.18"
        and parsed.get("chip") == "ESP8266EX"
        and parsed.get("radio") == "off"
        and parsed.get("shutdown_checks_passed") is True
        and parsed.get("tone_gate_off_readback") is True
        and parsed.get("wifi_off_readback") is True
        and gate_fields == ["TG", "0", "0", "0", "0"]
    )
    return {
        "stage": stage,
        "identity": {
            key: parsed.get(key)
            for key in ("firmware", "version", "chip", "cpu_mhz", "flash_bytes")
        },
        "radio_off": {
            key: parsed.get(key)
            for key in (
                "radio",
                "channel",
                "center_mhz",
                "shutdown_checks_passed",
                "tone_gate_off_readback",
                "pbus_teardown_ok",
                "manual_mode_off_readback",
                "wifi_off_readback",
            )
        },
        "gate_query": {"command": "TX GATE?", "reply": gate["reply"]},
        "result": "PASS" if ok else "FAIL",
    }


def decode_data_header(line: str) -> tuple[int, int, int]:
    fields = line.split()
    if len(fields) != 4 or fields[0] != "DATA":
        raise ValueError(f"unexpected CAP20 header: {line!r}")
    return int(fields[1]), int(fields[2], 16), int(fields[3])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--s3-port", default="COM16")
    parser.add_argument("--source-port", default="COM24")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.s3_port.upper() != "COM16" or args.source_port.upper() != "COM24":
        parser.error("this preregistered run is restricted to COM16 and COM24")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    receipt: dict = {
        "schema": "cross-family-source-off-cap20-trial/1",
        "created_utc": utc_now(),
        "condition": "OFF",
        "ports": {"receiver": "COM16", "source": "COM24"},
        "rf_transmission": "none",
        "sample_pairs_requested": 4096,
        "rate_code": 6,
        "nominal_input_rate_hz": 16_000_000,
        "nominal_sample_horizon_us": 256,
        "tune_mhz": 2412,
        "trial_count": 1,
    }
    source = Port(args.source_port, 115_200)
    s3 = Port(args.s3_port)
    try:
        source_before = read_source_state(source, "before_capture")
        receipt["source_before"] = source_before
        if source_before["result"] != "PASS":
            raise RuntimeError("COM24 was not radio/gate off at the source-off trial admission check")

        s3_before = verify_s3_idle(s3, "before_tune")
        version = s3.response("VERSION?", lambda x: x.startswith("VERSION "))
        caps = s3.response("CAPS", lambda x: x.startswith("CAPS "))
        tune = s3.response("FREQ 2412", lambda x: x == "OK stored")
        s3_tuned_idle = verify_s3_idle(s3, "after_tune_before_capture")
        receipt["receiver_setup"] = {
            "firmware_version": version["reply"],
            "capabilities": caps["reply"],
            "tune": tune["reply"],
            "idle_checks": [s3_before, s3_tuned_idle],
        }

        command = "RX CAP20 4096 6"
        command_send_ns = time.perf_counter_ns()
        s3.serial.write((command + "\n").encode("ascii"))
        first = s3.line(timeout_s=10.0)
        active_receive_ns = time.perf_counter_ns()
        if first != "RXACTIVE bounded":
            raise RuntimeError(f"CAP20 did not enter bounded RX: {first!r}")
        active_ms = (active_receive_ns - command_send_ns) / 1_000_000
        data_header = s3.line(timeout_s=5.0)
        count, expected_crc, capture_elapsed_us = decode_data_header(data_header)
        payload_bytes = (count * 20 + 7) // 8
        payload = s3.read_exact(payload_bytes)
        payload_complete_ns = time.perf_counter_ns()
        actual_crc = zlib.crc32(payload) & 0xFFFFFFFF
        raw_path = args.output_dir / "source-off-cap20.bin"
        raw_path.write_bytes(payload)
        rxidle = s3.line(timeout_s=5.0)
        s3_idle = verify_s3_idle(s3, "after_capture")
        source_after = read_source_state(source, "after_capture")
        raw_hash = hashlib.sha256(payload).hexdigest().upper()
        timing_pass = active_ms <= 20.0
        integrity_pass = (
            count == 4096
            and payload_bytes == 10240
            and len(payload) == 10240
            and actual_crc == expected_crc
            and rxidle == "RXIDLE"
        )
        idle_pass = s3_idle["result"] == "PASS" and source_after["result"] == "PASS"
        receipt.update(
            {
                "command": command,
                "timing": {
                    "command_send_host_mono_ns": command_send_ns,
                    "rxactive_receive_host_mono_ns": active_receive_ns,
                    "command_to_rxactive_ms": active_ms,
                    "preregistered_maximum_ms": 20.0,
                    "result": "PASS" if timing_pass else "FAIL",
                    "basis": "Host monotonic command-send to RXACTIVE receipt; RXACTIVE is emitted after Wi-Fi/PHY initialization and immediately before CAP20 dispatch.",
                },
                "capture": {
                    "rxactive_reply": first,
                    "data_header": data_header,
                    "sample_count": count,
                    "payload_bytes_expected": payload_bytes,
                    "payload_bytes_actual": len(payload),
                    "capture_elapsed_us_device": capture_elapsed_us,
                    "crc32_expected": f"{expected_crc:08X}",
                    "crc32_actual": f"{actual_crc:08X}",
                    "payload_sha256": raw_hash,
                    "payload_artifact": raw_path.name,
                    "payload_complete_host_mono_ns": payload_complete_ns,
                    "rxidle": rxidle,
                    "result": "PASS" if integrity_pass else "FAIL",
                },
                "receiver_after": s3_idle,
                "source_after": source_after,
                "safe_idle_result": "PASS" if idle_pass else "FAIL",
                "source_on_admitted": False,
                "source_on_authorization_gate": "Parent must review this source-off result before any TX activity.",
                "trial_result": "PASS" if timing_pass and integrity_pass and idle_pass else "FAIL",
            }
        )
        receipt_path = args.output_dir / "source-off-trial.json"
        receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(receipt, indent=2))
        return 0 if receipt["trial_result"] == "PASS" else 1
    except Exception as exc:
        receipt["error"] = f"{type(exc).__name__}: {exc}"
        try:
            receipt["receiver_after_error"] = verify_s3_idle(s3, "after_error")
        except Exception as status_exc:
            receipt["receiver_after_error"] = {"result": "FAIL", "error": str(status_exc)}
        try:
            receipt["source_after_error"] = read_source_state(source, "after_error")
        except Exception as status_exc:
            receipt["source_after_error"] = {"result": "FAIL", "error": str(status_exc)}
        receipt["trial_result"] = "FAIL"
        receipt["source_on_admitted"] = False
        (args.output_dir / "source-off-trial.json").write_text(
            json.dumps(receipt, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(receipt, indent=2))
        return 1
    finally:
        s3.close()
        source.close()


if __name__ == "__main__":
    raise SystemExit(main())

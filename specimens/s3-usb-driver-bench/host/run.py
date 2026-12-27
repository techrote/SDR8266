#!/usr/bin/env python3
"""Run the one-way S3 USB TX benchmark after the candidate is installed."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

from protocol import END, HEADER, parse_bulk, parse_end, parse_header

GLOBAL_TIMEOUT_S = 15.0
STALL_TIMEOUT_S = 2.0
START_COMMAND = b"START\n"
READY_LINE = b"S3TXREADY1 run=0x20261205 frames=250 payload=4096\n"
BEGIN_LINE = b"S3TXBEGIN1 run=0x20261205\n"
START_HANDSHAKE_TIMEOUT_S = 10.0


class IncompleteRead(TimeoutError):
    def __init__(self, expected: int, received: int, stalled: bool):
        self.expected = expected
        self.received = received
        self.stalled = stalled
        reason = "no bytes received before stall timeout" if stalled else "global read deadline expired"
        super().__init__(f"{reason}: received {received} of {expected} bytes")


class StartHandshakeError(RuntimeError):
    def __init__(self, message: str, bytes_accepted: int = 0):
        self.bytes_accepted = bytes_accepted
        super().__init__(message)


def read_exact(port, count: int, deadline: float, observed: bytearray,
               on_first_byte=None, stall_timeout_s: float = STALL_TIMEOUT_S) -> bytes:
    data = bytearray()
    last_data = time.monotonic()
    while len(data) < count and time.monotonic() < deadline:
        chunk = port.read(min(65536, count - len(data)))
        if chunk:
            data.extend(chunk)
            observed.extend(chunk)
            last_data = time.monotonic()
            if len(data) == len(chunk) and on_first_byte is not None:
                on_first_byte(time.perf_counter_ns())
        elif time.monotonic() - last_data >= stall_timeout_s:
            raise IncompleteRead(count, len(data), True)
    if len(data) != count:
        raise IncompleteRead(count, len(data), False)
    return bytes(data)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def send_start(port, timeout_s: float = START_HANDSHAKE_TIMEOUT_S) -> tuple[int, int]:
    """Wait for target readiness, send one START, and drain control lines to BEGIN."""
    if timeout_s <= 0:
        raise ValueError("timeout_s must be positive")
    bytes_accepted = 0
    try:
        ready_deadline = time.monotonic() + timeout_s
        pending_line = bytearray()
        while time.monotonic() < ready_deadline:
            part = port.readline()
            if not part:
                continue
            pending_line.extend(part)
            if len(pending_line) > 256:
                raise StartHandshakeError("pre-start control line exceeded 256 bytes")
            if not pending_line.endswith(b"\n"):
                continue
            line = bytes(pending_line)
            pending_line.clear()
            if line != READY_LINE:
                # Windows can open the native USB port halfway through one
                # already queued READY line. Ignore that bounded partial line;
                # no data starts until a complete exact READY is received.
                continue
            bytes_accepted = int(port.write(START_COMMAND))
            if bytes_accepted != len(START_COMMAND):
                raise StartHandshakeError(
                    f"short write for START command: {bytes_accepted}/{len(START_COMMAND)} bytes",
                    bytes_accepted,
                )
            port.flush()
            begin_deadline = time.monotonic() + 3.0
            pending_line.clear()
            while time.monotonic() < begin_deadline:
                part = port.readline()
                if not part:
                    continue
                pending_line.extend(part)
                if len(pending_line) > 256:
                    raise StartHandshakeError("post-start control line exceeded 256 bytes", bytes_accepted)
                if not pending_line.endswith(b"\n"):
                    continue
                reply = bytes(pending_line)
                pending_line.clear()
                if reply == BEGIN_LINE:
                    return bytes_accepted, time.perf_counter_ns()
                if reply and reply != READY_LINE:
                    raise StartHandshakeError(
                        f"unexpected control line while awaiting BEGIN: {reply!r}", bytes_accepted)
            raise StartHandshakeError("target accepted START write but did not confirm BEGIN", bytes_accepted)
        raise StartHandshakeError("target READY handshake was not received before timeout")
    except StartHandshakeError:
        raise
    except Exception as exc:
        raise StartHandshakeError(str(exc), bytes_accepted) from exc


def run(port_name: str, output_dir: Path, timeout_s: float) -> dict:
    output_dir.mkdir(parents=True, exist_ok=False)
    raw_path = output_dir / "usb-tx-bulk.bin"
    receipt_path = output_dir / "receipt.json"
    completion_partial_path = output_dir / "usb-tx-completion.partial.bin"
    started_utc = utc_now()
    observed_bulk = bytearray()
    observed_completion = bytearray()
    start_command_sent = False
    start_command_bytes_accepted = 0
    base_receipt = {
        "schema": "s3-usb-jtag-txbench/1",
        "result": "FAIL",
        "started_utc": started_utc,
        "scope": "radio-off USB Serial/JTAG transmit only; no RF receive/transmit; host sends one fixed START control line and no bulk payload",
        "host_start_command_sent": False,
        "port": port_name,
        "host_policy": {
            "baud_setting": 2_000_000,
            "timeout_s": 0.15,
            "read_max_bytes": 65536,
            "stall_timeout_s": STALL_TIMEOUT_S,
            "global_timeout_s": timeout_s,
            "rtscts": False,
            "dsrdtr": False,
            "dtr": False,
            "rts": False,
            "reset_input_buffer_before_ready": False,
            "start_handshake": "wait for READY, send one START line, drain READY repetitions through BEGIN",
            "reconnect_policy": "none; close port and preserve failure receipt; a fresh device reset and new explicit host session are required to retry",
        },
    }
    port = None
    try:
        try:
            import serial
        except ImportError as exc:
            raise RuntimeError("pyserial is required to use the physical host runner") from exc
        port = serial.Serial(port=None, baudrate=2_000_000, timeout=0.15,
                             write_timeout=1.0, rtscts=False, dsrdtr=False)
        port.port = port_name
        port.dtr = False
        port.rts = False
        port.open()
        port.dtr = False
        port.rts = False
        # Do not clear buffered READY records: a board may have announced
        # readiness while Windows was still opening the same native USB port.
        begin_ack_ns = None
        try:
            start_command_bytes_accepted, begin_ack_ns = send_start(port)
            start_command_sent = True
        except StartHandshakeError as exc:
            start_command_bytes_accepted = exc.bytes_accepted
            start_command_sent = exc.bytes_accepted == len(START_COMMAND)
            raise
        deadline = time.monotonic() + min(timeout_s, GLOBAL_TIMEOUT_S)
        first = read_exact(port, HEADER.size, deadline, observed_bulk)
        header = parse_header(first)
        if (header["run_id"] != 0x20261205 or header["frame_count"] != 250
                or header["frame_payload_bytes"] != 4096):
            raise ValueError("device header differs from the pinned fixed benchmark profile")
        tail = read_exact(port, header["wire_bytes"] - HEADER.size, deadline, observed_bulk)
        bulk = first + tail
        bulk_end_ns = time.perf_counter_ns()
        receipt_deadline = time.monotonic() + min(5.0, timeout_s)
        completion_raw = read_exact(port, END.size, receipt_deadline, observed_completion)
        raw_path.write_bytes(bulk)
        parsed, payload = parse_bulk(bulk)
        completion = parse_end(completion_raw, parsed)
        if begin_ack_ns is None:
            raise RuntimeError("bulk timer was not anchored to the completed BEGIN handshake")
        elapsed_s = (bulk_end_ns - begin_ack_ns) / 1_000_000_000
        receipt = {
            **base_receipt,
            "result": "PASS",
            "host_start_command_sent": start_command_sent,
            "host_start_command_bytes_accepted": start_command_bytes_accepted,
            "finished_utc": utc_now(),
            "host_policy": {**base_receipt["host_policy"], "policy_reference": "matches s3-spool port setup and read_exact(): 2 MBaud line setting, 0.15 s read timeout, and 65,536-byte maximum read"},
            "run_id": parsed["run_id"],
            "frame_count": parsed["frame_count"],
            "payload_bytes": parsed["payload_bytes"],
            "bulk_wire_bytes": parsed["wire_bytes"],
            "completion_receipt_bytes": len(completion_raw),
            "host_bulk_elapsed_s": round(elapsed_s, 6),
            "host_bulk_timer_start": "BEGIN acknowledgment fully recognized by host",
            "host_payload_goodput_bytes_per_second": round(len(payload) / elapsed_s, 3),
            "host_wire_goodput_bytes_per_second": round(len(bulk) / elapsed_s, 3),
            "device_producer_us": completion["producer_us"],
            "device_write_call_us": completion["write_call_us"],
            "device_final_wait_tx_done_us": completion["drain_us"],
            "device_status": completion["status"],
            "payload_sha256": hashlib.sha256(payload).hexdigest().upper(),
            "bulk_sha256": hashlib.sha256(bulk).hexdigest().upper(),
            "bulk_file": raw_path.name,
            "claim_scope": [
                "target USB Serial/JTAG driver-ring API path only",
                "producer elapsed includes write_bytes API execution and any blocking caused by a full driver TX ring while the USB host drains data",
                "final wait_tx_done elapsed is the residual driver drain after all bulk write calls returned; it does not isolate the full wire transfer time",
                "host elapsed is end-to-end for the framed bulk block and includes USB and host serial scheduling",
                "not continuous RF/IQ capture or a guarantee of uninterrupted 500 kB/s host delivery",
            ],
        }
        receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        return receipt
    except Exception as exc:
        if observed_bulk:
            raw_path.write_bytes(observed_bulk)
        if observed_completion:
            completion_partial_path.write_bytes(observed_completion)
        failure = {
            **base_receipt,
            "finished_utc": utc_now(),
            "host_start_command_sent": start_command_sent,
            "host_start_command_bytes_accepted": start_command_bytes_accepted,
            "failure": str(exc),
            "bulk_bytes_received": len(observed_bulk),
            "completion_bytes_received": len(observed_completion),
            "bulk_file": raw_path.name if observed_bulk else None,
            "bulk_sha256": hashlib.sha256(observed_bulk).hexdigest().upper() if observed_bulk else None,
            "completion_partial_file": completion_partial_path.name if observed_completion else None,
            "reconnect_behavior": "no automatic reopen or resume; require operator reset and a new run after resolving the transport failure",
        }
        receipt_path.write_text(json.dumps(failure, indent=2) + "\n", encoding="utf-8")
        raise
    finally:
        if port is not None:
            port.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="explicit USB Serial/JTAG COM port")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--timeout", type=float, default=15.0)
    args = parser.parse_args()
    try:
        receipt = run(args.port, args.output_dir, args.timeout)
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

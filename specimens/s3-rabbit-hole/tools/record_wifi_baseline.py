#!/usr/bin/env python3
"""Read and sanitize the existing WiDAC idle status on COM16 and COM27."""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import serial

FIELDS = (
    "profile source_sha source_digest sdk sdk_sha backend_commit chip_revision cpu_mhz init_mode "
    "initialization_attempted initialized direct_rx_enabled wifi_driver_initialized nvs_enabled rx_ready "
    "transfer_failures continuous_capture"
).split()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def read_info(port_name: str) -> dict:
    dev = serial.Serial()
    dev.port = port_name
    dev.baudrate = 115_200
    dev.timeout = 0.2
    dev.dtr = False
    dev.rts = False
    dev.open()
    try:
        time.sleep(0.2)
        dev.reset_input_buffer()
        dev.write(b"metal info\n")
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            line = dev.readline().strip()
            if not line:
                continue
            if not line.startswith(b"METAL "):
                raise RuntimeError(f"unexpected {port_name} response prefix: {line[:80]!r}")
            record = json.loads(line[6:].decode("utf-8"))
            if record.get("type") != "info" or record.get("schema") != 1:
                raise RuntimeError(f"unexpected {port_name} record: {record!r}")
            public = {key: record[key] for key in FIELDS if key in record}
            if (public.get("profile") != "s3-metal-snapshot" or public.get("init_mode") != "none" or
                    public.get("initialization_attempted") is not False or public.get("initialized") is not False or
                    public.get("wifi_driver_initialized") is not False or public.get("nvs_enabled") is not False or
                    public.get("rx_ready") is not False or public.get("continuous_capture") is not False):
                raise RuntimeError(f"{port_name} did not report the expected radio-off WiDAC image: {public!r}")
            return public
        raise TimeoutError(f"no METAL info from {port_name}")
    finally:
        dev.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    boards = [{"port": port, "result": "PASS", "info": read_info(port)} for port in ("COM16", "COM27")]
    receipt = {
        "schema": "s3-rabbit-hole-wifi-preflight/1",
        "created_utc": utc_now(),
        "read_only": True,
        "transport": "native USB Serial/JTAG; DTR/RTS low",
        "rf_activity": "none; radio remains uninitialized",
        "boards": boards,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()

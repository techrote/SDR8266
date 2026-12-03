#!/usr/bin/env python3
"""Build, package, and hash the isolated ESP8266 TX 0.1.24 timing specimen."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from firmware_receipts import collect  # noqa: E402


SPECIMEN = "tx-burst-timing-0.1.24"
ENVIRONMENT = "fixed2412timing0124"
SPECIMEN_ID = "tx-fixed-2412-timing"
IMAGE_DIR = ROOT / "dist" / SPECIMEN
RECEIPT_DIR = ROOT / "evidence" / "build"
GLOBAL_CHECKSUMS = ROOT / "dist" / "SHA256SUMS.txt"


def build_receipt() -> dict[str, object]:
    subprocess.run(
        [sys.executable, "-m", "platformio", "run", "-d",
         f"specimens/{SPECIMEN}", "-e", ENVIRONMENT],
        cwd=ROOT, check=True,
    )
    results = collect(RECEIPT_DIR, IMAGE_DIR, selected=[SPECIMEN],
                      environment=ENVIRONMENT)
    if len(results) != 1 or results[0].get("specimen") != f"{SPECIMEN_ID}-0.1.24":
        raise RuntimeError("receipt collector did not select the TX 0.1.24 timing target")
    receipt_path = RECEIPT_DIR / f"{SPECIMEN_ID}-0.1.24.json"
    manifest = json.loads(receipt_path.read_text(encoding="utf-8"))
    source_root = ROOT / "specimens" / SPECIMEN
    source_paths = [source_root / "platformio.ini", source_root / "src" / "main.cpp"]
    normalized_hashes: dict[str, str] = {}
    raw_hashes: dict[str, str] = {}
    import hashlib
    for path in source_paths:
        relative = path.relative_to(ROOT).as_posix()
        data = path.read_bytes()
        normalized_hashes[relative] = hashlib.sha256(
            data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")).hexdigest().upper()
        raw_hashes[relative] = hashlib.sha256(data).hexdigest().upper()

    source = (source_root / "src" / "main.cpp").read_text(encoding="utf-8")
    profile = (source_root / "platformio.ini").read_text(encoding="utf-8")
    if ('TX_BURST_ACK profile=4x10ms gate=off' not in source or
            'TX_BURST_STARTED profile=4x10ms gate_on_readback=1' not in source or
            'epoch_us=%08lX' not in source or
            'requestOffsetUs' not in source or 'readbackOffsetUs' not in source or
            'requestUs = micros();' not in source or
            'command == "TX SYNC"' not in source or
            "kToneburstMaxScheduleLatenessUs = 2000u" not in source or
            'SDR_FIRMWARE_VERSION=\\"0.1.24\\"' not in profile):
        raise RuntimeError("TX 0.1.24 source/profile does not match the bounded trace design")
    ack = "TX_BURST_ACK profile=4x10ms gate=off"
    ack_bytes = len(ack.encode("ascii")) + 2  # Arduino println emits CRLF.
    post_gate_ack = "TX_BURST_STARTED profile=4x10ms gate_on_readback=1"
    post_gate_ack_bytes = len(post_gate_ack.encode("ascii")) + 2
    manifest.update({
        "build_environment": ENVIRONMENT,
        "execution_scope": "Built and ESP8266 image-validated; not flashed or run on hardware",
        "source_hash_semantics": "source_sha256 is SHA-256 after CRLF and CR newlines are normalized to LF",
        "source_sha256": normalized_hashes,
        "source_sha256_raw_worktree_bytes": raw_hashes,
        "command_ack": {
            "wire_line_body": ack,
            "wire_terminator": "CRLF",
            "wire_bytes_including_terminator": ack_bytes,
            "target_max_wire_bytes": 48,
            "emitted_before_first_gate_enable": True,
            "format": "115200 baud 8N1",
            "calculation": f"{ack_bytes} bytes * 10 UART bits / 115200 bit/s",
            "estimated_uart_serialization_ms": ack_bytes * 10 / 115200 * 1000,
            "scope": "UART serialization estimate only; excludes USB, host scheduling, command-reply handling, and gate register execution.",
        },
        "post_gate_readback_ack": {
            "wire_line_body": post_gate_ack,
            "wire_terminator": "CRLF",
            "wire_bytes_including_terminator": post_gate_ack_bytes,
            "emitted_after_gate_register_on_readback": True,
            "format": "115200 baud 8N1",
            "calculation": f"{post_gate_ack_bytes} bytes * 10 UART bits / 115200 bit/s",
            "estimated_uart_serialization_ms": post_gate_ack_bytes * 10 / 115200 * 1000,
            "scope": "software gate-register readback only; not an RF edge or measured output",
        },
        "telemetry_scope": {
            "pattern": "four 10 ms on pulses separated by three 10 ms off gaps",
            "expected_gate_edge_offsets_us": [0, 10000, 20000, 30000,
                                               40000, 50000, 60000, 70000],
            "schedule": "absolute micros() targets from the first gate-on register-write request",
            "maximum_gate_readback_lateness_us": 2000,
            "overrun": "source-off stop; incomplete trace and non-pattern-complete stop reason",
            "sdk_hard_gate_deadline_ms": 100,
            "clock": "ESP8266 micros() sampled immediately before tone-gate register writes and after readback",
            "edge_bracket": "each transition is bounded by write-request and register-readback timestamps; not an RF edge",
            "rf_edge_measurement": False,
            "rf_frequency_or_power_calibration": False,
        },
        "clock_sync_protocol": {
            "command_ascii": "TX SYNC\\n",
            "response_bytes": 9,
            "response_layout": "ASCII marker T followed by little-endian uint32 micros at command handler entry and immediately before reply write",
            "clock_scope": "software CPU timing only; does not measure an RF edge or sample clock",
        },
        "absolute_toneburst_epoch": {
            "field": "epoch_us",
            "format": "8 uppercase hexadecimal digits in TX_BURST_TIMING",
            "meaning": "ESP8266 micros() value immediately before the first gate-register-on write",
            "rf_edge_measurement": False,
        },
    })
    receipt_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
    image_rel = str(manifest["firmware_file"])
    checksum_path = f"{SPECIMEN}/{image_rel}"
    checksum_line = f"{manifest['sha256']}  {checksum_path}"
    existing = GLOBAL_CHECKSUMS.read_text(encoding="ascii").splitlines()
    retained = [line for line in existing if not line.endswith(f"  {checksum_path}")]
    GLOBAL_CHECKSUMS.write_text("\n".join([*retained, checksum_line]) + "\n",
                               encoding="ascii", newline="\n")
    manifest["receipt_file"] = receipt_path.relative_to(ROOT).as_posix()
    return manifest


def main() -> int:
    print(json.dumps(build_receipt(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

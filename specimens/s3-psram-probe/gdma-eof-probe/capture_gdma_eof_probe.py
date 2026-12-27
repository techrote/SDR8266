#!/usr/bin/env python3
"""Capture controlled internal-SRAM GDMA EOF register observations by enrolled S3 identity."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from typing import Any

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT.parents[2]
FLASH_TOOL = ROOT / "specimens" / "s3-spool" / "tools" / "flash_s3_app.py"
sys.path.insert(0, str(FLASH_TOOL.parent))
import flash_s3_app as FLASH  # noqa: E402

BASELINE_SHA = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
EXPECTED_TRIALS = ("nonfinal", "final")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def read_line_until(port, prefix: str, timeout_s: float = 3.0) -> str:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        raw = port.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="replace").rstrip("\r\n")
        if line.startswith("ERR "):
            raise RuntimeError(f"device rejected command: {line}")
        if line.startswith(prefix):
            return line
    raise TimeoutError(f"device did not return {prefix.strip()} within {timeout_s:g} s")


def command(port, text: str, prefix: str) -> str:
    port.write(text.encode("ascii") + b"\n")
    port.flush()
    return read_line_until(port, prefix)


def capture_case(port, trial: str) -> list[dict[str, Any]]:
    port.write(f"RUN {trial.upper()}\n".encode("ascii"))
    port.flush()
    deadline = time.monotonic() + 8.0
    records: list[dict[str, Any]] = []
    while time.monotonic() < deadline:
        raw = port.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="replace").rstrip("\r\n")
        if line.startswith("ERR "):
            raise RuntimeError(f"device rejected RUN {trial.upper()}: {line}")
        if not line.startswith("GDMAPROBE "):
            continue
        try:
            record = json.loads(line[len("GDMAPROBE "):])
        except json.JSONDecodeError:
            records.append({"type": "malformed", "trial": trial, "raw_line": line})
            continue
        if not isinstance(record, dict):
            records.append({"type": "malformed", "trial": trial, "raw_line": line})
            continue
        if record.get("trial") != trial:
            record["protocol_error"] = "probe output trial identity changed during the run"
        records.append(record)
        if record.get("type") in {"complete", "timeout"}:
            return records
    records.append({
        "type": "host_timeout",
        "trial": trial,
        "detail": f"RUN {trial.upper()} did not reach its completion marker",
    })
    return records


def hex_int(value: str) -> int:
    if not isinstance(value, str) or not value.startswith("0x"):
        raise ValueError(f"expected hexadecimal address string, got {value!r}")
    return int(value, 16)


def analyze_case(trial: str, records: list[dict[str, Any]]) -> dict[str, Any]:
    descriptors = sorted(
        (record for record in records if record.get("type") == "descriptor" and record.get("role") == "rx"),
        key=lambda item: item["index"],
    )
    cases = [record for record in records if record.get("type") == "case"]
    eof_events = [record for record in records if record.get("type") == "eof"]
    results = [record for record in records if record.get("type") == "result"]
    errors = [record for record in records if record.get("type") in {"error", "timeout"}]
    old_callback_gate_timeout = (
        len(errors) == 1
        and errors[0].get("type") == "timeout"
        and errors[0].get("rx_done_count") == 1
        and errors[0].get("rx_eof_count") == 1
        and errors[0].get("tx_eof_count") == 1
        and not results
        and not eof_events
    )
    structurally_complete = (
        len(descriptors) == 3
        and [item.get("index") for item in descriptors] == [0, 1, 2]
        and len(cases) == 1
        and len(eof_events) == 1
        and len(results) == 1
        and not errors
        and not any(record.get("type") in {"host_timeout", "malformed"} for record in records)
        and not any(record.get("protocol_error") for record in records)
    )
    if not structurally_complete:
        if old_callback_gate_timeout:
            return {
                "trial": trial,
                "result": "INCONCLUSIVE",
                "reason": (
                    "v0.1.0 waited for three RX_DONE callbacks even though RX EOF, TX EOF, and one RX_DONE "
                    "callback had arrived; it did not snapshot destination bytes or EOF registers."
                ),
                "eof_event": None,
                "completion": None,
                "host_timeout_observed": True,
                "raw_probe_records": records,
                "interpretation_scope": "The v0.1.0 callback-count gate did not establish a hardware transfer timeout.",
            }
        is_timeout = any(record.get("type") in {"timeout", "host_timeout"} for record in records)
        return {
            "trial": trial,
            "result": "FAIL" if errors else "INCONCLUSIVE",
            "reason": (
                "target reported a GDMA error or transfer timeout"
                if errors else "capture did not contain one complete, internally consistent case"
            ),
            "eof_event": eof_events[0] if len(eof_events) == 1 else None,
            "completion": results[0] if len(results) == 1 else None,
            "host_timeout_observed": is_timeout,
            "raw_probe_records": records,
            "interpretation_scope": (
                "Incomplete capture is retained without assigning pointer semantics or explaining the separate PSRAM timeout."
            ),
        }

    case = cases[0]
    expected_index = 2 if trial == "final" else 1
    if case.get("eof_index") != expected_index or case.get("final_index") != 2:
        raise ValueError(f"{trial}: firmware EOF/final descriptor schedule differs from the registered case")
    addresses = [hex_int(item["descriptor_address"]) for item in descriptors]
    target_address = addresses[expected_index]
    next_address = hex_int(descriptors[expected_index]["next_address"])
    link_shape_ok = (next_address == 0) if trial == "final" else (next_address == addresses[2])
    event = eof_events[0]
    result = results[0]
    event_matches_target = hex_int(event["event_descriptor_address"]) == target_address
    state_descriptor = hex_int(event["in_state"]) & 0x3FFFF
    low18_matches_target = state_descriptor == (target_address & 0x3FFFF)
    pointer_associations = {
        "event_descriptor_address": [i for i, addr in enumerate(addresses)
                                     if hex_int(event["event_descriptor_address"]) == addr],
        "in_suc_eof_des_addr": [i for i, addr in enumerate(addresses)
                                if hex_int(event["in_suc_eof_des_addr"]) == addr],
        "in_state_low18": [i for i, addr in enumerate(addresses)
                           if state_descriptor == (addr & 0x3FFFF)],
        "in_dscr": [i for i, addr in enumerate(addresses) if hex_int(event["in_dscr"]) == addr],
        "in_dscr_bf0": [i for i, addr in enumerate(addresses) if hex_int(event["in_dscr_bf0"]) == addr],
        "in_dscr_bf1": [i for i, addr in enumerate(addresses) if hex_int(event["in_dscr_bf1"]) == addr],
    }
    transfer_passed = (
        bool(link_shape_ok)
        and event.get("normal_eof") is True
        and event.get("abnormal_eof") is False
        and result.get("data_match") is True
        and result.get("event_valid") is True
        and result.get("rx_done_count", 0) >= 1
        and result.get("rx_eof_count") == 1
        and result.get("rx_error_count") == 0
        and result.get("tx_eof_count") == 1
        and result.get("rx_owner_cpu_mask") == 7
        and result.get("matching_bytes") == 96
        and result.get("expected_bytes") == 96
        and result.get("rx_engine_idle") is True
        and result.get("target_transfer_complete") is True
    )
    association_matches = event_matches_target and low18_matches_target
    return {
        "trial": trial,
        "result": "PASS" if transfer_passed else "FAIL",
        "transfer_result": "PASS" if transfer_passed else "FAIL",
        "eof_association_result": "MATCH" if association_matches else "MISMATCH",
        "expected_eof_descriptor_index": expected_index,
        "expected_eof_descriptor_address": f"0x{target_address:08X}",
        "final_descriptor_index": 2,
        "final_descriptor_next_address": f"0x{next_address:08X}",
        "link_shape_ok": link_shape_ok,
        "event_descriptor_matches_expected": event_matches_target,
        "in_state_low18_matches_expected": low18_matches_target,
        "pointer_to_known_descriptor_indices": pointer_associations,
        "eof_event": event,
        "completion": result,
        "raw_probe_records": records,
        "interpretation_scope": (
            "Register-to-descriptor associations are descriptive comparisons at callback delivery; "
            "they are not atomic EOF-edge samples. Association differences do not imply a failed "
            "memory-to-memory transfer and do not explain the independent PSRAM timeout."
        ),
    }


def capture(board_id: str, identity_map_path: Path, output: Path, repetitions: int) -> dict[str, Any]:
    if output.exists():
        raise FileExistsError(f"refusing to overwrite capture receipt: {output}")
    identity_map = FLASH.read_json(identity_map_path)
    _, port_info = FLASH.enrolled_port(identity_map, board_id)
    verified_port, version, caps, probe_line = FLASH.verify_application(
        board_id, identity_map, FLASH.GDMA_EOF_PROBE_MODE, output.parent / "private-log",
    )
    if verified_port != port_info.device:
        raise RuntimeError("enrolled USB endpoint changed between identity and firmware verification")

    try:
        import serial
    except ImportError as exc:
        raise RuntimeError("pinned Python environment must provide pyserial") from exc
    port = serial.Serial(port=None, baudrate=2_000_000, timeout=0.2, write_timeout=2.0,
                         rtscts=False, dsrdtr=False)
    port.port = port_info.device
    port.dtr = False
    port.rts = False
    port.open()
    port.dtr = False
    port.rts = False
    try:
        port.reset_input_buffer()
        safe = command(port, "SAFEINFO?", "SAFEINFO ")
        observed_version = command(port, "VERSION?", "VERSION ")
        observed_caps = command(port, "CAPS", "CAPS ")
        observed_probe = command(port, "PROBE?", "PROBE ")
        if (safe != FLASH.PREP.SAFEINFO or observed_version != version or observed_caps != caps or
                observed_probe != probe_line):
            raise RuntimeError("read-only device identity changed before capture")

        order = []
        for repetition in range(repetitions):
            order.extend(("nonfinal", "final") if repetition % 2 == 0 else ("final", "nonfinal"))
        runs = []
        for index, trial in enumerate(order, start=1):
            raw_records = capture_case(port, trial)
            analyzed = analyze_case(trial, raw_records)
            runs.append({"sequence": index, **analyzed})
    finally:
        port.close()

    passed = all(item["result"] == "PASS" for item in runs)
    overall_result = (
        "PASS" if passed else
        "FAIL" if any(item["result"] == "FAIL" for item in runs) else
        "INCONCLUSIVE"
    )
    receipt = {
        "schema": "s3-gdma-eof-probe-capture/1",
        "started_utc": utc_now(),
        "board_id": board_id,
        "port": port_info.device,
        "chip": "ESP32-S3",
        "firmware_version_reply": version,
        "firmware_caps_reply": caps,
        "firmware_probe_reply": probe_line,
        "radio_initialized": False,
        "memory_domain": "internal_sram",
        "repeat_count_per_case": repetitions,
        "scheduled_order": order,
        "runs": runs,
        "candidate_restore_image_sha256": BASELINE_SHA,
        "capture_result": overall_result,
        "claim_scope": (
            "Physical AHB-GDMA memory-to-memory behavior on one enrolled S3 specimen under this exact image. "
            "No RF, Wi-Fi/PHY, PSRAM, or signal acquisition was exercised."
        ),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), required=True)
    parser.add_argument("--identity-map", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 10:
        parser.error("--repetitions must be between 1 and 10")
    receipt = capture(args.board_id, args.identity_map, args.output.resolve(), args.repetitions)
    print(json.dumps(receipt, indent=2))
    return 0 if receipt["capture_result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

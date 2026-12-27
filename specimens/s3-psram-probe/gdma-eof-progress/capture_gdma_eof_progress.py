#!/usr/bin/env python3
"""Capture per-descriptor GDMA pointer observations with an observer-off control."""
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

PROFILE = FLASH.GDMA_EOF_PROGRESS_PROFILE
MODE = FLASH.GDMA_EOF_PROGRESS_MODE
RX_DESCRIPTOR_COUNT = 16
RX_DESCRIPTOR_BYTES = 3072
TRANSFER_BYTES = RX_DESCRIPTOR_COUNT * RX_DESCRIPTOR_BYTES
FULL_OWNER_MASK = (1 << RX_DESCRIPTOR_COUNT) - 1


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


def capture_case(port, trial: str, observer_mode: str) -> list[dict[str, Any]]:
    command_text = f"RUN {trial.upper()} {observer_mode.upper()}"
    port.write((command_text + "\n").encode("ascii"))
    port.flush()
    deadline = time.monotonic() + 12.0
    records: list[dict[str, Any]] = []
    while time.monotonic() < deadline:
        raw = port.readline()
        if not raw:
            continue
        line = raw.decode("ascii", errors="replace").rstrip("\r\n")
        if line.startswith("ERR "):
            return [{"type": "protocol_rejected", "trial": trial, "detail": line}]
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
        if record.get("observer_mode", observer_mode) != observer_mode:
            record["protocol_error"] = "probe output observer mode changed during the run"
        records.append(record)
        if record.get("type") in {"complete", "timeout"}:
            return records
    records.append({
        "type": "host_timeout",
        "trial": trial,
        "detail": f"{command_text} did not reach its completion marker",
    })
    return records


def hex_int(value: str) -> int:
    if not isinstance(value, str) or not value.startswith("0x"):
        raise ValueError(f"expected hexadecimal address string, got {value!r}")
    return int(value, 16)


def descriptor_matches(address: str, descriptors: list[int]) -> list[int]:
    value = hex_int(address)
    return [index for index, candidate in enumerate(descriptors) if value == candidate]


def analyze_case(trial: str, observer_mode: str,
                 records: list[dict[str, Any]]) -> dict[str, Any]:
    descriptors = sorted(
        (record for record in records if record.get("type") == "descriptor" and record.get("role") == "rx"),
        key=lambda item: item.get("index", -1),
    )
    cases = [record for record in records if record.get("type") == "case"]
    events = [record for record in records if record.get("type") == "eof"]
    done_snapshots = [record for record in records if record.get("type") == "rx_done"]
    results = [record for record in records if record.get("type") == "result"]
    errors = [record for record in records if record.get("type") in {"error", "timeout"}]
    complete_markers = [record for record in records if record.get("type") == "complete"]
    if len(records) == 1 and records[0].get("type") == "protocol_rejected":
        return {
            "trial": trial,
            "observer_mode": observer_mode,
            "result": "NOT-RUN",
            "reason": f"device rejected the trial command before emitting probe records: {records[0].get('detail')}",
            "raw_probe_records": records,
        }
    structurally_complete = (
        len(descriptors) == RX_DESCRIPTOR_COUNT
        and [item.get("index") for item in descriptors] == list(range(RX_DESCRIPTOR_COUNT))
        and len(cases) == len(events) == len(results) == len(complete_markers) == 1
        and not errors
        and not any(record.get("type") in {"host_timeout", "malformed"} for record in records)
        and not any(record.get("protocol_error") for record in records)
    )
    if not structurally_complete:
        return {
            "trial": trial,
            "result": "FAIL" if errors else "INCONCLUSIVE",
            "reason": "target reported transfer error/timeout" if errors else "capture was incomplete or malformed",
            "raw_probe_records": records,
        }

    case = cases[0]
    event = events[0]
    completion = results[0]
    if trial not in {"nonfinal", "final"}:
        raise ValueError(f"unknown registered trial: {trial}")
    if observer_mode not in {"count", "observe"}:
        raise ValueError(f"unknown registered observer mode: {observer_mode}")
    expected_index = RX_DESCRIPTOR_COUNT - 1 if trial == "final" else 1
    geometry_ok = (
        case.get("rx_descriptor_count") == RX_DESCRIPTOR_COUNT
        and case.get("rx_descriptor_bytes") == RX_DESCRIPTOR_BYTES
        and case.get("bytes") == TRANSFER_BYTES
        and case.get("eof_index") == expected_index
        and case.get("final_index") == RX_DESCRIPTOR_COUNT - 1
        and case.get("trailing_descriptors_after_eof") == RX_DESCRIPTOR_COUNT - expected_index - 1
        and case.get("radio_initialized") is False
        and case.get("observer_mode") == observer_mode
    )
    addresses = [hex_int(item["descriptor_address"]) for item in descriptors]
    next_addresses = [hex_int(item["next_address"]) for item in descriptors]
    link_shape_ok = all(next_addresses[i] == addresses[i + 1] for i in range(RX_DESCRIPTOR_COUNT - 1))
    link_shape_ok = link_shape_ok and next_addresses[-1] == 0
    target_address = addresses[expected_index]
    state_low18 = hex_int(event["in_state"]) & 0x3FFFF
    pointers = {
        "event_descriptor_address": descriptor_matches(event["event_descriptor_address"], addresses),
        "in_suc_eof_des_addr": descriptor_matches(event["in_suc_eof_des_addr"], addresses),
        "in_state_low18": [i for i, addr in enumerate(addresses) if state_low18 == (addr & 0x3FFFF)],
        "in_dscr": descriptor_matches(event["in_dscr"], addresses),
        "in_dscr_bf0": descriptor_matches(event["in_dscr_bf0"], addresses),
        "in_dscr_bf1": descriptor_matches(event["in_dscr_bf1"], addresses),
    }

    rx_done_observer_ok = (
        completion.get("observer_mode") == observer_mode
        and completion.get("rx_done_snapshot_overflow") == 0
        and completion.get("rx_done_snapshot_count") == (RX_DESCRIPTOR_COUNT if observer_mode == "observe" else 0)
        and len(done_snapshots) == (RX_DESCRIPTOR_COUNT if observer_mode == "observe" else 0)
    )
    done_pointer_rows: list[dict[str, Any]] = []
    if observer_mode == "observe" and len(done_snapshots) == RX_DESCRIPTOR_COUNT:
        ordered_done = sorted(done_snapshots, key=lambda item: item.get("ordinal", -1))
        rx_done_observer_ok = (
            rx_done_observer_ok
            and [item.get("ordinal") for item in ordered_done] == list(range(1, RX_DESCRIPTOR_COUNT + 1))
            and all(item.get("observer_mode") == observer_mode for item in ordered_done)
        )
        for snapshot in ordered_done:
            try:
                snapshot_state_low18 = hex_int(snapshot["in_state"]) & 0x3FFFF
                done_pointer_rows.append({
                    "ordinal": snapshot["ordinal"],
                    "raw_intr_status": snapshot["raw_intr_status"],
                    "masked_intr_status": snapshot["masked_intr_status"],
                    "pointer_to_known_descriptor_indices": {
                        "in_state_low18": [i for i, addr in enumerate(addresses)
                                           if snapshot_state_low18 == (addr & 0x3FFFF)],
                        "in_suc_eof_des_addr": descriptor_matches(snapshot["in_suc_eof_des_addr"], addresses),
                        "in_dscr": descriptor_matches(snapshot["in_dscr"], addresses),
                        "in_dscr_bf0": descriptor_matches(snapshot["in_dscr_bf0"], addresses),
                        "in_dscr_bf1": descriptor_matches(snapshot["in_dscr_bf1"], addresses),
                    },
                    "raw_snapshot": snapshot,
                })
            except (KeyError, ValueError) as exc:
                rx_done_observer_ok = False
                done_pointer_rows.append({"ordinal": snapshot.get("ordinal"), "parse_error": str(exc),
                                          "raw_snapshot": snapshot})
    elif done_snapshots:
        rx_done_observer_ok = False

    transfer_passed = (
        geometry_ok and link_shape_ok
        and event.get("normal_eof") is True and event.get("abnormal_eof") is False
        and completion.get("data_match") is True
        and completion.get("event_valid") is True
        and completion.get("rx_done_count") == RX_DESCRIPTOR_COUNT
        and completion.get("rx_eof_count") == 1
        and completion.get("rx_error_count") == 0
        and completion.get("tx_eof_count") == 1
        and completion.get("rx_owner_cpu_mask") == FULL_OWNER_MASK
        and completion.get("matching_bytes") == TRANSFER_BYTES
        and completion.get("expected_bytes") == TRANSFER_BYTES
        and completion.get("rx_engine_idle") is True
        and completion.get("target_transfer_complete") is True
    )
    overall_passed = transfer_passed and rx_done_observer_ok
    return {
        "trial": trial,
        "observer_mode": observer_mode,
        "result": "PASS" if overall_passed else "FAIL" if not transfer_passed else "INCONCLUSIVE",
        "transfer_result": "PASS" if transfer_passed else "FAIL",
        "rx_done_observer_result": "PASS" if rx_done_observer_ok else "INCONCLUSIVE",
        "rx_done_pointer_observations": done_pointer_rows,
        "expected_eof_descriptor_index": expected_index,
        "expected_eof_descriptor_address": f"0x{target_address:08X}",
        "geometry_ok": geometry_ok,
        "link_shape_ok": link_shape_ok,
        "event_descriptor_matches_expected": pointers["event_descriptor_address"] == [expected_index],
        "suc_eof_register_matches_expected": pointers["in_suc_eof_des_addr"] == [expected_index],
        "pointer_to_known_descriptor_indices": pointers,
        "eof_event": event,
        "completion": completion,
        "raw_probe_records": records,
        "interpretation_scope": "The observer samples MMIO in each RX_DONE callback. The RX_DONE callback ordinal is not asserted to be a descriptor index; pointer addresses are mapped against the captured descriptor inventory. EOF callback samples are also after dispatch begins, not atomic samples at a hardware edge.",
    }


def capture(board_id: str, identity_map_path: Path, output: Path, repetitions: int) -> dict[str, Any]:
    if output.exists():
        raise FileExistsError(f"refusing to overwrite capture receipt: {output}")
    identity_map = FLASH.read_json(identity_map_path)
    _, port_info = FLASH.enrolled_port(identity_map, board_id)
    verified_port, version, caps, probe_line = FLASH.verify_application(
        board_id, identity_map, MODE, output.parent / "private-log",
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
            raise RuntimeError("read-only firmware identity changed before capture")
        order = []
        conditions = [("nonfinal", "count"), ("nonfinal", "observe"),
                      ("final", "observe"), ("final", "count")]
        for repetition in range(repetitions):
            rotated = conditions[repetition % len(conditions):] + conditions[:repetition % len(conditions)]
            order.extend({"trial": trial, "observer_mode": observer_mode}
                         for trial, observer_mode in rotated)
        runs = []
        for sequence, condition in enumerate(order, start=1):
            trial = condition["trial"]
            observer_mode = condition["observer_mode"]
            try:
                analyzed = analyze_case(trial, observer_mode,
                                        capture_case(port, trial, observer_mode))
            except Exception as exc:
                analyzed = {
                    "trial": trial,
                    "observer_mode": observer_mode,
                    "result": "INCONCLUSIVE",
                    "reason": f"host capture failed with {type(exc).__name__}: {exc}",
                }
                runs.append({"sequence": sequence, **analyzed})
                break
            runs.append({"sequence": sequence, **analyzed})
    finally:
        port.close()
    if runs and all(run.get("result") == "NOT-RUN" for run in runs):
        overall_result = "NOT-RUN"
    elif any(run.get("result") == "FAIL" for run in runs):
        overall_result = "FAIL"
    elif any(run.get("result") != "PASS" for run in runs):
        overall_result = "INCONCLUSIVE"
    else:
        overall_result = "PASS"
    receipt = {
        "schema": "s3-gdma-eof-progress-capture/1",
        "started_utc": utc_now(),
        "board_id": board_id,
        "port": port_info.device,
        "chip": "ESP32-S3",
        "firmware_version_reply": version,
        "firmware_caps_reply": caps,
        "firmware_probe_reply": probe_line,
        "radio_initialized": False,
        "memory_domain": "internal_sram",
        "rx_descriptor_count": RX_DESCRIPTOR_COUNT,
        "rx_descriptor_bytes": RX_DESCRIPTOR_BYTES,
        "transfer_bytes": TRANSFER_BYTES,
        "repeat_count_per_case": repetitions,
        "scheduled_order": order,
        "runs": runs,
        "result": overall_result,
        "claim_scope": "Physical radio-off internal-SRAM AHB-GDMA memory-to-memory chain with per-RX_DONE register observer ON/OFF. Ordinal is callback order, not a descriptor identity. No PSRAM or RF path was used.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), required=True)
    parser.add_argument("--identity-map", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 10:
        raise SystemExit("repetitions must be 1 through 10")
    receipt = capture(args.board_id, args.identity_map, args.output, args.repetitions)
    print(json.dumps({"board_id": receipt["board_id"], "result": receipt["result"],
                      "runs": len(receipt["runs"]), "output": str(args.output)}, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

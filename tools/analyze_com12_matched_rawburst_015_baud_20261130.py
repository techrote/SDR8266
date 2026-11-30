#!/usr/bin/env python3
"""Validate a matched COM12 rawburst 0.1.5 source-off baud comparison.

Only metadata, payload byte counts, SHA-256 digests, CRC-32, counters and host
timings are inspected. CAP20 words are never unpacked or interpreted. The
analyzer accepts exactly three captures at each supported baud and rejects
the historical 0.1.4 and source-controlled 0.1.5 groups.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import zlib
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EXPECTED_PORT = "COM12"
EXPECTED_VERSION = "0.1.5"
EXPECTED_CPU_MHZ = 160
EXPECTED_FLASH_BYTES = 4_194_304
EXPECTED_CHANNEL = 1
EXPECTED_SAMPLE_COUNT = 2048
EXPECTED_PAYLOAD_BYTES = 5120
EXPECTED_SAMPLE_RATE_HZ = 40_000_000.0
EXPECTED_SOURCE_LABEL = "source-off transport check; no RF stimulus commanded"
EXPECTED_SOURCE_SCOPE = (
    "no host-controlled source command was issued; ambient RF presence was not characterized"
)
EXPECTED_CAPTURE_NAMES = tuple(f"capture-{index:02d}.cap20" for index in range(1, 4))
EXPECTED_RUN_ORDER = (
    (1, 1, 115200, "115200", "capture-01.cap20"),
    (2, 1, 460800, "460800", "capture-01.cap20"),
    (3, 2, 460800, "460800", "capture-02.cap20"),
    (4, 2, 115200, "115200", "capture-02.cap20"),
    (5, 3, 115200, "115200", "capture-03.cap20"),
    (6, 3, 460800, "460800", "capture-03.cap20"),
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read capture receipt {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"capture receipt is not a JSON object: {path}")
    return value


def _sha256_and_size(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest().upper(), size


def _display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(ROOT).as_posix()
    except ValueError:
        return resolved.as_posix()


def _positive_finite(value: Any) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool) and
            math.isfinite(value) and value > 0)


def _resolve_payload(group: Path, root: Path, reference: Any, expected_name: str) -> Path:
    _require(isinstance(reference, str) and bool(reference),
             f"missing payload_file for {expected_name}")
    reference_path = Path(reference)
    expected = (group / expected_name).resolve()
    if reference_path.is_absolute():
        resolved = reference_path.resolve()
    else:
        root_relative = (root / reference_path).resolve()
        group_relative = (group / reference_path).resolve()
        resolved = root_relative if root_relative == expected else group_relative
    _require(resolved == expected,
             f"payload_file does not point to its sibling payload: {expected_name}")
    return resolved


def _crc32_field(value: Any, field: str, capture_name: str) -> int:
    _require(isinstance(value, str) and len(value) == 8 and
             all(character in "0123456789ABCDEF" for character in value),
             f"{field} must be eight uppercase hexadecimal digits: {capture_name}")
    return int(value, 16)


def _analyze_group(group: Path, root: Path, *, baud: int) -> dict[str, Any]:
    group = group.resolve()
    receipts = sorted(group.glob("capture-*.cap20.capture.json"))
    payloads = sorted(group.glob("capture-*.cap20"))
    _require(len(receipts) == 3 and len(payloads) == 3,
             f"{baud} baud group must contain exactly three CAP20 payload/receipt pairs")
    receipt_by_name = {path.name.removesuffix(".capture.json"): path for path in receipts}
    _require(tuple(sorted(receipt_by_name)) == EXPECTED_CAPTURE_NAMES and
             tuple(path.name for path in payloads) == EXPECTED_CAPTURE_NAMES,
             f"{baud} baud group must contain capture-01 through capture-03 exactly")

    records: list[dict[str, Any]] = []
    comparable_conditions: set[tuple[Any, ...]] = set()
    for payload_name in EXPECTED_CAPTURE_NAMES:
        receipt_path = receipt_by_name[payload_name]
        payload_path = (group / payload_name).resolve()
        receipt = _read_json(receipt_path)
        payload_reference = _resolve_payload(group, root, receipt.get("payload_file"),
                                             payload_name)
        _require(payload_reference == payload_path,
                 f"payload path/receipt pair mismatch: {payload_name}")
        payload_digest, payload_size = _sha256_and_size(payload_path)

        _require(receipt.get("mission") == "SDR8266-RX-001" and
                 receipt.get("claim_class") == "PHYSICAL-FINITE-RAWBURST" and
                 receipt.get("result") == "PASS",
                 f"capture receipt did not pass its capture-time gates: {receipt_path.name}")
        _require(receipt.get("capture_port") == EXPECTED_PORT,
                 f"capture port is not {EXPECTED_PORT}: {receipt_path.name}")
        device = receipt.get("device")
        _require(isinstance(device, dict) and
                 device.get("firmware") == "sdr8266-rawburst" and
                 device.get("version") == EXPECTED_VERSION and
                 device.get("chip") == "ESP8266EX" and
                 device.get("cpu_mhz") == EXPECTED_CPU_MHZ and
                 device.get("flash_bytes") == EXPECTED_FLASH_BYTES and
                 device.get("capture_map_safe") is True,
                 f"capture device identity/profile mismatch: {receipt_path.name}")
        _require(receipt.get("serial_baud") == baud and
                 receipt.get("serial_format") == "8N1" and
                 receipt.get("serial_baud_validation") == "firmware-reported",
                 f"firmware-reported UART profile mismatch: {receipt_path.name}")
        _require(receipt.get("channel") == EXPECTED_CHANNEL and
                 receipt.get("sample_count") == EXPECTED_SAMPLE_COUNT and
                 receipt.get("received_sample_count") == EXPECTED_SAMPLE_COUNT and
                 receipt.get("sample_rate_hz_user_supplied") == EXPECTED_SAMPLE_RATE_HZ and
                 receipt.get("sample_rate_is_physical_measurement") is False and
                 receipt.get("payload_bytes") == EXPECTED_PAYLOAD_BYTES and
                 payload_size == EXPECTED_PAYLOAD_BYTES,
                 f"capture channel/count/size/replay-profile mismatch: {receipt_path.name}")
        _require(receipt.get("radio_state_after_capture") == "off" and
                 receipt.get("capture_end_checks") == {
                     "changed": EXPECTED_SAMPLE_COUNT,
                     "outside": 0,
                     "guard": 0,
                     "radio_off": 1,
                 },
                 f"capture integrity or receiver radio-off status failed: {receipt_path.name}")
        _require(receipt.get("source_label") == EXPECTED_SOURCE_LABEL and
                 receipt.get("source_state_scope") == EXPECTED_SOURCE_SCOPE and
                 receipt.get("source_rf_stimulus_commanded_by_capture_host") is False and
                 "source_control" not in receipt and
                 receipt.get("source_pll_offset_units_requested") == 0 and
                 receipt.get("receiver_pll_offset_units_requested") == 0,
                 f"capture is not an explicitly source-off, centered-LO trial: {receipt_path.name}")

        actual_crc = zlib.crc32(payload_path.read_bytes()) & 0xFFFFFFFF
        expected_crc = _crc32_field(receipt.get("payload_crc32_expected"),
                                    "payload_crc32_expected", receipt_path.name)
        recorded_actual_crc = _crc32_field(receipt.get("payload_crc32_actual"),
                                           "payload_crc32_actual", receipt_path.name)
        _require(expected_crc == actual_crc == recorded_actual_crc,
                 f"CAP20 payload CRC-32 mismatch: {receipt_path.name}")
        _require(receipt.get("payload_sha256") == payload_digest,
                 f"CAP20 payload SHA-256 mismatch: {receipt_path.name}")

        timing = receipt.get("transport_timing")
        _require(isinstance(timing, dict) and
                 timing.get("start_event") == "host wrote CAP20 request line" and
                 "not pure UART" in str(timing.get("scope", "")),
                 f"transport timing scope is missing or inconsistent: {receipt_path.name}")
        duration_ms = timing.get("payload_complete_ms")
        logged_kbps = timing.get("request_to_payload_effective_kbps")
        _require(_positive_finite(duration_ms) and _positive_finite(logged_kbps),
                 f"capture timing is not a positive finite measurement: {receipt_path.name}")
        derived_kbps = EXPECTED_PAYLOAD_BYTES * 8.0 / float(duration_ms)
        _require(math.isclose(float(logged_kbps), derived_kbps,
                              rel_tol=1e-9, abs_tol=1e-8),
                 f"receipt effective payload rate arithmetic mismatch: {receipt_path.name}")

        comparable_conditions.add((
            receipt.get("capture_port"), device.get("version"), device.get("cpu_mhz"),
            receipt.get("channel"), receipt.get("sample_count"),
            receipt.get("sample_rate_hz_user_supplied"), receipt.get("source_label"),
            receipt.get("source_rf_stimulus_commanded_by_capture_host"),
        ))
        records.append({
            "capture_receipt": receipt_path.name,
            "capture_receipt_sha256": _sha256_and_size(receipt_path)[0],
            "payload_file": payload_name,
            "payload_bytes": payload_size,
            "payload_sha256": payload_digest,
            "payload_crc32": f"{actual_crc:08X}",
            "capture_port": EXPECTED_PORT,
            "firmware_version": EXPECTED_VERSION,
            "cpu_mhz": EXPECTED_CPU_MHZ,
            "channel": EXPECTED_CHANNEL,
            "sample_count": EXPECTED_SAMPLE_COUNT,
            "serial_baud": baud,
            "serial_format": "8N1",
            "source_mode": "source-off; host commanded no RF stimulus",
            "radio_state_after_capture": "off",
            "payload_complete_from_CAP20_write_ms": float(duration_ms),
            "request_to_payload_effective_kbps": derived_kbps,
        })

    _require(len(comparable_conditions) == 1,
             f"{baud} baud captures do not share identical COM12/source-off conditions")
    durations = [row["payload_complete_from_CAP20_write_ms"] for row in records]
    rates = [row["request_to_payload_effective_kbps"] for row in records]
    return {
        "port": EXPECTED_PORT,
        "firmware_version": EXPECTED_VERSION,
        "cpu_mhz": EXPECTED_CPU_MHZ,
        "channel": EXPECTED_CHANNEL,
        "sample_count": EXPECTED_SAMPLE_COUNT,
        "sample_rate_hz_user_supplied_not_measured": EXPECTED_SAMPLE_RATE_HZ,
        "serial": {"baud": baud, "format": "8N1"},
        "source_mode": "source-off; no host RF stimulus command; ambient RF not characterized",
        "capture_count": len(records),
        "captures": records,
        "payload_complete_from_CAP20_write_ms": {
            "minimum": min(durations),
            "median": statistics.median(durations),
            "maximum": max(durations),
        },
        "request_to_payload_effective_kbps": {
            "minimum": min(rates),
            "median": statistics.median(rates),
            "maximum": max(rates),
            "scope": (
                "5,120 payload bytes / CAP20-write-to-payload-complete duration; includes target capture, "
                "framing, UART delivery and host scheduling; not pure UART goodput"
            ),
        },
    }


def _validate_run_order(path: Path, low_dir: Path, high_dir: Path) -> dict[str, Any]:
    path = path.resolve()
    receipt = _read_json(path)
    _require(receipt.get("schema") ==
             "sdr8266-com12-matched-rawburst-015-source-off-run-order/1" and
             receipt.get("result") == "PASS",
             "matched run-order receipt schema/result is invalid")
    _require(receipt.get("port") == EXPECTED_PORT and
             receipt.get("firmware_version") == EXPECTED_VERSION and
             receipt.get("cpu_mhz") == EXPECTED_CPU_MHZ and
             receipt.get("channel") == EXPECTED_CHANNEL and
             receipt.get("sample_count") == EXPECTED_SAMPLE_COUNT and
             receipt.get("source_mode") == "source-off",
             "matched run-order receipt conditions do not match the COM12 source-off trial")
    entries = receipt.get("entries")
    _require(isinstance(entries, list) and len(entries) == len(EXPECTED_RUN_ORDER),
             "matched run-order receipt must contain exactly six entries")

    group_dirs = {"115200": low_dir, "460800": high_dir}
    seen_slots: set[tuple[str, str]] = set()
    normalized: list[dict[str, Any]] = []
    for entry, expected in zip(entries, EXPECTED_RUN_ORDER, strict=True):
        sequence_index, pair_index, baud, group, capture_file = expected
        _require(isinstance(entry, dict),
                 f"run-order entry {sequence_index} is not an object")
        entry_group = entry.get("group")
        entry_capture = entry.get("capture_file")
        _require(isinstance(entry_group, str) and entry_group in group_dirs and
                 isinstance(entry_capture, str),
                 f"run-order entry {sequence_index} has an invalid group/capture filename")
        slot = (entry_group, entry_capture)
        _require(slot not in seen_slots,
                 f"run-order capture slot is duplicated: {entry_group}/{entry_capture}")
        seen_slots.add(slot)
        _require(entry.get("sequence_index") == sequence_index and
                 entry.get("pair_index") == pair_index and
                 entry.get("baud") == baud and entry.get("group") == group and
                 entry.get("capture_file") == capture_file,
                 f"run-order slot {sequence_index} violates the preregistered AB/BA/AB order")
        receipt_path = group_dirs[group] / f"{capture_file}.capture.json"
        receipt_digest, _receipt_size = _sha256_and_size(receipt_path)
        declared_digest = entry.get("capture_receipt_sha256")
        _require(isinstance(declared_digest, str) and
                 declared_digest.upper() == receipt_digest,
                 f"run-order capture receipt SHA-256 mismatch: {group}/{capture_file}")
        normalized.append({
            "sequence_index": sequence_index,
            "pair_index": pair_index,
            "baud": baud,
            "group": group,
            "capture_file": capture_file,
            "capture_receipt_sha256": receipt_digest,
        })
    _require(len(seen_slots) == len(EXPECTED_RUN_ORDER),
             "run-order receipt does not use six unique capture slots")
    return {
        "receipt_file": _display_path(path),
        "receipt_sha256": _sha256_and_size(path)[0],
        "entries": normalized,
    }


def analyze(low_baud_dir: Path, high_baud_dir: Path,
            run_order_receipt: Path) -> dict[str, Any]:
    low_dir = low_baud_dir.resolve()
    high_dir = high_baud_dir.resolve()
    _require(low_dir.is_dir() and high_dir.is_dir(),
             "both source-off baud group directories must exist")
    _require(low_dir != high_dir and low_dir not in high_dir.parents and
             high_dir not in low_dir.parents,
             "115200 and 460800 groups must be separate, non-nested directories")
    root = ROOT.resolve()
    low = _analyze_group(low_dir, root, baud=115200)
    high = _analyze_group(high_dir, root, baud=460800)
    shared = ("port", "firmware_version", "cpu_mhz", "channel", "sample_count",
              "sample_rate_hz_user_supplied_not_measured", "source_mode")
    _require(all(low[key] == high[key] for key in shared),
             "baud groups differ in COM12, firmware, CPU, channel, count, or source-off conditions")
    run_order = _validate_run_order(run_order_receipt, low_dir, high_dir)
    low_median = low["request_to_payload_effective_kbps"]["median"]
    high_median = high["request_to_payload_effective_kbps"]["median"]
    return {
        "schema": "sdr8266-com12-matched-rawburst-015-source-off-baud-analysis/1",
        "claim_class": "PHYSICAL-RECEIPT-ANALYSIS",
        "result": "PASS",
        "groups": [low, high],
        "validated_run_order": run_order,
        "descriptive_median_effective_payload_rate_ratio_460800_over_115200": {
            "value": high_median / low_median,
            "interpretation": (
                "Matched same-board, same-firmware, source-off comparison of the host payload-rate metric. "
                "It is not a pure UART goodput ratio; capture, framing and host scheduling contribute."
            ),
        },
        "limitations": [
            "Payload bytes were hashed, sized and CRC checked only; CAP20 words were not unpacked or interpreted.",
            "No RF stimulus was commanded, but ambient RF presence was not characterized.",
            "The 40 MHz sample-rate field is user supplied and is not a measured acquisition rate.",
            "Request-to-payload timing includes target capture, framing, UART delivery and host scheduling.",
            "No RF response, signal amplitude, sensitivity, noise floor, bandwidth or frequency accuracy is inferred.",
            "This analyzer accepts only paired rawburst 0.1.5 source-off groups; historical 0.1.4 and 0.1.5 source-on groups remain separate.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--115200-dir", dest="low_baud_dir", type=Path, required=True,
                        help="directory with exactly three matched 0.1.5 source-off captures")
    parser.add_argument("--460800-dir", dest="high_baud_dir", type=Path, required=True,
                        help="separate directory with exactly three matched 0.1.5 source-off captures")
    parser.add_argument("--run-order", type=Path, required=True,
                        help="six-entry hash-linked AB/BA/AB run-order receipt")
    parser.add_argument("--output", type=Path, required=True,
                        help="analysis JSON path; no output is written unless explicitly supplied")
    args = parser.parse_args()
    try:
        result = analyze(args.low_baud_dir, args.high_baud_dir, args.run_order)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                               encoding="utf-8", newline="\n")
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

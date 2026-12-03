#!/usr/bin/env python3
"""Validate and summarize two COM12 CAP20 transport receipt groups.

Payload files are streamed only to verify byte count and SHA-256. No CAP20 word
is unpacked, inspected, or interpreted as an IQ or RF measurement.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LOW_GROUP = Path("evidence/physical/auxiliary/esp8266-com12-transport-20261130")
HIGH_GROUP = Path("evidence/physical/auxiliary/esp8266-com12-460800-transport-20261130")
EXPECTED_CAPTURE_COUNT = 3
EXPECTED_SAMPLE_COUNT = 2048
EXPECTED_PAYLOAD_BYTES = 5120


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON receipt {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"receipt is not a JSON object: {path}")
    return value


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _sha256_and_size(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest().upper(), size


def _validate_status_receipt(path: Path, *, version: str,
                             baud: int, format_: str = "8N1") -> dict[str, Any]:
    receipt = _read_json(path)
    _require(receipt.get("result") == "PASS", f"status receipt did not pass: {path.name}")
    _require(receipt.get("port") == "COM12", f"status receipt port mismatch: {path.name}")
    info = receipt.get("firmware")
    _require(isinstance(info, dict), f"missing firmware INFO object: {path.name}")
    _require(info.get("firmware") == "sdr8266-rawburst" and
             info.get("version") == version and info.get("chip") == "ESP8266EX" and
             info.get("flash_bytes") == 4_194_304 and info.get("radio") == "off" and
             info.get("map_safe") is True,
             f"firmware identity/radio/map gate failed: {path.name}")
    serial = receipt.get("host_serial")
    _require(isinstance(serial, dict) and serial.get("baud") == baud and
             serial.get("format") == format_,
             f"host serial profile mismatch: {path.name}")
    return receipt


def _validate_low_group(root: Path) -> dict[str, Any]:
    group = root / LOW_GROUP
    summary_path = group / "run-summary.json"
    summary = _read_json(summary_path)
    _require(summary.get("schema") == "sdr8266-com12-source-off-transport-check-v1",
             "0.1.4 group summary schema mismatch")
    _require(summary.get("result") == "PASS" and summary.get("port") == "COM12",
             "0.1.4 group summary did not pass for COM12")
    config = summary.get("configuration")
    _require(isinstance(config, dict) and config.get("baud") == 115200 and
             config.get("channel") == 1 and config.get("sample_count_each") == EXPECTED_SAMPLE_COUNT and
             config.get("rf_stimulus_commanded") is False and
             config.get("source_port_opened") is False and
             config.get("sample_rate_physical_measurement") is False and
             "source-off" in str(config.get("source_label", "")).lower(),
             "0.1.4 source-off configuration gate failed")
    _require(summary.get("validation", {}).get("capture_count") == EXPECTED_CAPTURE_COUNT and
             summary.get("validation", {}).get("passed_capture_count") == EXPECTED_CAPTURE_COUNT,
             "0.1.4 group-level capture PASS counts mismatch")

    for linked_key in ("preflight_receipt", "postflight_receipt"):
        linked = summary.get(linked_key)
        _require(isinstance(linked, dict), f"0.1.4 summary missing {linked_key}")
        linked_path = group / str(linked.get("file", ""))
        digest, _size = _sha256_and_size(linked_path)
        _require(digest == str(linked.get("sha256", "")).upper(),
                 f"0.1.4 linked receipt hash mismatch: {linked_key}")
        status = _read_json(linked_path)
        info = status.get("firmware", {})
        _require(status.get("result") == "PASS" and status.get("port") == "COM12" and
                 status.get("rf_stimulus_used") is False and
                 info.get("version") == "0.1.4" and info.get("radio") == "off",
                 f"0.1.4 {linked_key} status gate failed")

    _validate_status_receipt(group / "preflash-final-info.json", version="0.1.4", baud=115200)
    return _analyze_capture_files(
        root, LOW_GROUP, version="0.1.4", baud=115200, source_mode="source-off",
        group_summary=summary,
    )


def _validate_tx_shutdown(receipt: dict[str, Any], capture_name: str) -> None:
    _require(receipt.get("source_rf_stimulus_commanded_by_capture_host") is True,
             f"controlled-source marker missing: {capture_name}")
    source_control = receipt.get("source_control")
    _require(isinstance(source_control, dict), f"source control object missing: {capture_name}")
    start = source_control.get("start")
    _require(isinstance(start, dict) and
             start.get("initial_firmware", {}).get("firmware") == "sdr8266-tx-fixed-2412" and
             start.get("initial_firmware", {}).get("version") == "0.1.18" and
             "TX_STARTING mode=rawburst-window" in str(start.get("start_ack", "")) and
             "TX_ARMED" in str(start.get("arm_ack", "")),
             f"COM24 source start evidence failed: {capture_name}")
    gate = source_control.get("capture_gate_check")
    _require(isinstance(gate, dict) and gate.get("tx_active_readback") is True and
             gate.get("tone_gate_register_readback") is True,
             f"controlled source capture gate failed: {capture_name}")

    finish = source_control.get("finish")
    _require(isinstance(finish, dict) and finish.get("shutdown_checks_passed") is True and
             finish.get("pll_offset_center_restore_verified") is True,
             f"COM24 shutdown/center restore result failed: {capture_name}")
    final = finish.get("final_firmware")
    required_final = {
        "firmware": "sdr8266-tx-fixed-2412",
        "version": "0.1.18",
        "radio": "off",
        "shutdown_checks_passed": True,
        "tone_gate_off_readback": True,
        "pbus_teardown_ok": True,
        "manual_mode_off_readback": True,
        "wifi_off_readback": True,
        "tx_clock_disable_issued": True,
        "tx_window_ms": 0,
        "tx_pll_offset_units": 0,
    }
    _require(isinstance(final, dict) and
             all(final.get(key) == value for key, value in required_final.items()),
             f"COM24 final TX-off readbacks failed: {capture_name}")
    stop_ack = str(finish.get("stop_ack", ""))
    required_tokens = (
        "TX_STOPPED", "radio=off", "shutdown_checks_passed=1", "gate_off_readback=1",
        "pbus_teardown_ok=1", "manual_mode_off_readback=1", "wifi_off_readback=1",
        "tx_clock_disable_issued=1",
    )
    _require(all(token in stop_ack for token in required_tokens),
             f"COM24 TX_STOPPED acknowledgement incomplete: {capture_name}")


def _validate_high_group(root: Path) -> dict[str, Any]:
    group = root / HIGH_GROUP
    for name in ("postflash-info.json", "postflight-info.json"):
        _validate_status_receipt(group / name, version="0.1.5", baud=460800)
    for name in ("com24-source-preflight.json", "com24-source-postflight.json"):
        status = _read_json(group / name)
        firmware = status.get("firmware", {})
        _require(status.get("result") == "PASS" and status.get("radio_off_verified") is True and
                 status.get("shutdown_checks_passed") is True and
                 firmware.get("firmware") == "sdr8266-tx-fixed-2412" and
                 firmware.get("version") == "0.1.18" and firmware.get("radio") == "off" and
                 firmware.get("shutdown_checks_passed") is True,
                 f"COM24 status receipt failed: {name}")

    return _analyze_capture_files(
        root, HIGH_GROUP, version="0.1.5", baud=460800,
        source_mode="controlled-COM24-one-shot",
    )


def _analyze_capture_files(root: Path, group_relative: Path, *, version: str,
                           baud: int, source_mode: str,
                           group_summary: dict[str, Any] | None = None) -> dict[str, Any]:
    group = root / group_relative
    receipt_paths = sorted(group.glob("capture-*.cap20.capture.json"))
    payload_paths = sorted(group.glob("capture-*.cap20"))
    _require(len(receipt_paths) == EXPECTED_CAPTURE_COUNT and
             len(payload_paths) == EXPECTED_CAPTURE_COUNT,
             f"expected exactly {EXPECTED_CAPTURE_COUNT} capture/receipt pairs in {group_relative}")
    group_resolved = group.resolve()
    records: list[dict[str, Any]] = []
    for receipt_path in receipt_paths:
        receipt = _read_json(receipt_path)
        capture_name = receipt_path.name.removesuffix(".capture.json")
        payload_path = group / capture_name
        _require(payload_path.is_file(), f"missing CAP20 payload for {receipt_path.name}")
        referenced = Path(str(receipt.get("payload_file", "")))
        referenced_path = (root / referenced).resolve() if not referenced.is_absolute() else referenced.resolve()
        _require(referenced_path.parent == group_resolved and referenced_path == payload_path.resolve(),
                 f"payload path does not match receipt/pair: {receipt_path.name}")
        receipt_digest, _receipt_size = _sha256_and_size(receipt_path)
        payload_digest, payload_size = _sha256_and_size(payload_path)

        _require(receipt.get("mission") == "SDR8266-RX-001" and
                 receipt.get("claim_class") == "PHYSICAL-FINITE-RAWBURST" and
                 receipt.get("result") == "PASS",
                 f"capture receipt schema/result gate failed: {receipt_path.name}")
        device = receipt.get("device")
        _require(isinstance(device, dict) and
                 device.get("firmware") == "sdr8266-rawburst" and
                 device.get("version") == version and device.get("chip") == "ESP8266EX" and
                 device.get("cpu_mhz") == 160 and device.get("flash_bytes") == 4_194_304 and
                 device.get("capture_map_safe") is True,
                 f"capture firmware identity/profile mismatch: {receipt_path.name}")
        _require(receipt.get("channel") == 1 and
                 receipt.get("sample_count") == EXPECTED_SAMPLE_COUNT and
                 receipt.get("payload_bytes") == EXPECTED_PAYLOAD_BYTES and
                 payload_size == EXPECTED_PAYLOAD_BYTES and
                 (EXPECTED_SAMPLE_COUNT * 20 + 7) // 8 == EXPECTED_PAYLOAD_BYTES and
                 receipt.get("radio_state_after_capture") == "off" and
                 receipt.get("sample_rate_is_physical_measurement") is False,
                 f"capture count/size/radio/profile gate failed: {receipt_path.name}")
        _require(receipt.get("payload_sha256") == payload_digest,
                 f"raw payload SHA-256 mismatch: {receipt_path.name}")

        if version == "0.1.5":
            _require(receipt.get("serial_baud") == baud and
                     receipt.get("serial_format") == "8N1" and
                     receipt.get("serial_baud_validation") == "firmware-reported",
                     f"firmware-reported UART profile mismatch: {receipt_path.name}")
            _require("COM24 owner-controlled" in str(receipt.get("source_label", "")) and
                     "COM12" in str(receipt.get("source_label", "")),
                     f"controlled-source label mismatch: {receipt_path.name}")
            _validate_tx_shutdown(receipt, receipt_path.name)
        else:
            _require(receipt.get("source_label") ==
                     "source-off transport check; no RF stimulus commanded" and
                     "source_control" not in receipt,
                     f"0.1.4 source-off receipt labeling mismatch: {receipt_path.name}")

        timing = receipt.get("transport_timing")
        _require(isinstance(timing, dict) and
                 timing.get("start_event") == "host wrote CAP20 request line" and
                 "not pure UART" in str(timing.get("scope", "")),
                 f"transport timing receipt fields missing: {receipt_path.name}")
        duration_ms = timing.get("payload_complete_ms")
        logged_rate = timing.get("request_to_payload_effective_kbps")
        _require(isinstance(duration_ms, (int, float)) and not isinstance(duration_ms, bool) and
                 math.isfinite(duration_ms) and duration_ms > 0 and
                 isinstance(logged_rate, (int, float)) and not isinstance(logged_rate, bool) and
                 math.isfinite(logged_rate) and logged_rate > 0,
                 f"invalid transport duration/rate: {receipt_path.name}")
        derived_rate = EXPECTED_PAYLOAD_BYTES * 8.0 / float(duration_ms)
        _require(math.isclose(float(logged_rate), derived_rate, rel_tol=1e-9, abs_tol=1e-8),
                 f"receipt effective-rate arithmetic mismatch: {receipt_path.name}")

        record = {
            "capture_receipt": receipt_path.relative_to(root).as_posix(),
            "capture_receipt_sha256": receipt_digest,
            "payload_file": payload_path.relative_to(root).as_posix(),
            "payload_bytes": payload_size,
            "payload_sha256": payload_digest,
            "firmware_version": version,
            "serial_baud": baud,
            "serial_format": "8N1",
            "payload_complete_from_CAP20_write_ms": float(duration_ms),
            "request_to_payload_effective_kbps": derived_rate,
            "source_mode": source_mode,
            "radio_state_after_capture": "off",
        }
        if version == "0.1.5":
            record["tx_shutdown_checks_passed"] = True
        records.append(record)

    if group_summary is not None:
        entries = group_summary.get("captures")
        _require(isinstance(entries, list) and len(entries) == EXPECTED_CAPTURE_COUNT,
                 "0.1.4 group summary capture list does not contain three rows")
        by_name = {record["payload_file"].split("/")[-1]: record for record in records}
        for entry in entries:
            record = by_name.get(entry.get("payload_file"))
            _require(record is not None and entry.get("result") == "PASS" and
                     entry.get("payload_sha256") == record["payload_sha256"] and
                     entry.get("payload_bytes") == record["payload_bytes"] and
                     entry.get("sample_count") == EXPECTED_SAMPLE_COUNT and
                     math.isclose(float(entry.get("payload_complete_ms")),
                                  record["payload_complete_from_CAP20_write_ms"],
                                  rel_tol=0.0, abs_tol=1e-12),
                     "0.1.4 group summary row disagrees with capture receipt")

    durations = [item["payload_complete_from_CAP20_write_ms"] for item in records]
    rates = [item["request_to_payload_effective_kbps"] for item in records]
    return {
        "group": group_relative.as_posix(),
        "firmware_version": version,
        "runtime_serial": {"baud": baud, "format": "8N1"},
        "source_mode": source_mode,
        "capture_count": len(records),
        "passed_capture_count": len(records),
        "capture_records": records,
        "payload_complete_from_CAP20_write_ms": {
            "minimum": min(durations),
            "median": statistics.median(durations),
            "maximum": max(durations),
        },
        "request_to_payload_effective_kbps": {
            "minimum": min(rates),
            "median": statistics.median(rates),
            "maximum": max(rates),
            "scope": "payload bytes / host CAP20-write-to-payload-complete duration; includes target capture, framing, UART and host scheduling",
        },
        "controlled_source_shutdown_passed": (
            None if version == "0.1.4" else
            all(record.get("tx_shutdown_checks_passed") is True for record in records)
        ),
    }


def analyze(root: Path = ROOT) -> dict[str, Any]:
    root = root.resolve()
    low = _validate_low_group(root)
    high = _validate_high_group(root)
    ratio = (high["request_to_payload_effective_kbps"]["median"] /
             low["request_to_payload_effective_kbps"]["median"])
    return {
        "schema": "sdr8266-com12-rawburst-baud-transport-analysis/1",
        "claim_class": "PHYSICAL-RECEIPT-ANALYSIS",
        "result": "PASS",
        "board_alias": "Board C",
        "port": "COM12",
        "groups": [low, high],
        "descriptive_median_goodput_ratio_460800_over_115200": {
            "value": ratio,
            "interpretation": (
                "Descriptive only. The receiver firmware versions differ (0.1.4 vs 0.1.5), "
                "and the 115200 group is source-off while the 460800 group uses a controlled "
                "COM24 source; this ratio does not isolate a baud-rate effect."
            ),
        },
        "limitations": [
            "Raw CAP20 payload bytes were hashed and sized only; no IQ words were decoded or analyzed.",
            "Request-to-payload duration and effective kbit/s include target capture, framing, UART transfer and host scheduling; they are not pure UART goodput.",
            "The 40 MHz replay value in capture receipts is not a measured acquisition rate.",
            "No RF response, signal amplitude, sensitivity, noise-floor, frequency-accuracy or bandwidth inference is made.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT,
                        help="repository root containing the two fixed evidence folders")
    parser.add_argument("--output", type=Path,
                        default=ROOT / HIGH_GROUP / "baud-comparison-analysis.json",
                        help="analysis receipt output path")
    args = parser.parse_args()
    result = analyze(args.root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

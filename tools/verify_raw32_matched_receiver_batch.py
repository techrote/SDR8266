#!/usr/bin/env python3
"""Independent standard-library verifier for a RAW32 matched-receiver run."""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import zlib
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEDULE = ["A", "C", "C", "A", "A", "C"]
SENTINEL = 0x5AA
CRC_ALGORITHM = "CRC-32/ISO-HDLC over all four little-endian bytes per sample word"


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object: {path}")
    return value


def _verify_capture(run_dir: Path, entry: dict[str, Any], expected_alias: str,
                    expected_port: str, source_port: str,
                    profile: dict[str, Any], expected_sequence: int,
                    receiver_identity: str, source_identity: str) -> dict[str, Any]:
    if entry.get("receiver_alias") != expected_alias or entry.get("result") != "PASS":
        raise ValueError("capture order/result mismatch")
    if (entry.get("sequence") != expected_sequence or
            entry.get("receiver_port_at_preflight") != expected_port or
            entry.get("receiver_usb_identity_sha256") != receiver_identity or
            entry.get("source_alias") != "B" or
            entry.get("source_port_at_preflight") != source_port or
            entry.get("source_usb_identity_sha256") != source_identity or
            entry.get("channel") != profile.get("channel") or
            entry.get("sample_count") != profile.get("sample_count") or
            entry.get("baud") != profile.get("serial_baud") or
            entry.get("capture_encoding") != "raw32"):
        raise ValueError("run-order receiver identity/settings differ from preregistration")
    payload_path = run_dir / entry["payload_file"]
    receipt_path = run_dir / entry["capture_receipt_file"]
    payload = payload_path.read_bytes()
    receipt = _read_json(receipt_path)
    digest = _hash(payload_path)
    receipt_digest = _hash(receipt_path)
    if digest != entry.get("payload_sha256") or receipt_digest != entry.get("capture_receipt_sha256"):
        raise ValueError("run-order payload or capture-receipt hash mismatch")
    count = receipt.get("sample_count")
    if (not isinstance(count, int) or isinstance(count, bool) or
            count != profile.get("sample_count") or count != 2048):
        raise ValueError("invalid RAW32 sample_count")
    if (receipt.get("capture_port") != expected_port or
            receipt.get("capture_port_usb_identity_sha256") != receiver_identity or
            receipt.get("source_port_usb_identity_sha256") != source_identity or
            receipt.get("serial_baud") != profile.get("serial_baud") or
            receipt.get("channel") != profile.get("channel")):
        raise ValueError("capture receipt port/channel/baud differs from preregistered receiver")
    if (receipt.get("payload_sha256", "").upper() != digest or
            receipt.get("payload_bytes") != len(payload)):
        raise ValueError("capture sidecar payload hash/length differs from payload bytes")
    if receipt.get("received_sample_count") != count or len(payload) != count * 4:
        raise ValueError("RAW32 count or exact payload length mismatch")
    if receipt.get("encoding") != "raw32-le-u32" or receipt.get("normalization") != (
            "dimensionless signed 10-bit A/B codes from low 20 word bits; upper 12 bits are opaque"):
        raise ValueError("RAW32 receipt encoding/interpretation mismatch")
    if receipt.get("payload_crc32_algorithm") != CRC_ALGORITHM:
        raise ValueError("RAW32 CRC scope does not include every full word")
    actual_crc = zlib.crc32(payload) & 0xFFFFFFFF
    actual_crc_text = f"{actual_crc:08X}"
    if (receipt.get("payload_crc32_expected", "").upper() != actual_crc_text or
            receipt.get("payload_crc32_actual", "").upper() != actual_crc_text):
        raise ValueError("RAW32 full-payload CRC mismatch")
    if receipt.get("radio_state_after_capture") != "off":
        raise ValueError("receiver radio-off state missing from capture receipt")
    if receipt.get("capture_end_checks") != {
            "changed": count, "outside": 0, "guard": 0, "radio_off": 1}:
        raise ValueError("RAW32 capture-end count, guard or radio-off flags failed")
    if receipt.get("capture_sequence") != entry.get("capture_sequence"):
        raise ValueError("capture sequence differs from run-order entry")
    device = receipt.get("device", {})
    if (device.get("version") != "0.1.7" or device.get("cpu_mhz") != 80 or
            device.get("firmware") != "sdr8266-rawburst" or
            device.get("chip") != "ESP8266EX" or
            device.get("flash_bytes") != 4_194_304 or
            device.get("capture_map_safe") is not True or
            device.get("raw32_capable") is not True or
            device.get("raw32_encoding") != "raw32-le-u32"):
        raise ValueError("capture used the wrong rawburst profile")
    source = receipt.get("source_control", {})
    start = source.get("start", {})
    gate = source.get("capture_gate_check", {})
    finish = source.get("finish", {})
    if ("mode=rawburst-window" not in start.get("start_ack", "") or
            gate.get("tone_gate_register_readback") is not True or
            finish.get("shutdown_checks_passed") is not True):
        raise ValueError("controlled-source gate/start/stop evidence is incomplete")
    words = struct.iter_unpack("<I", payload)
    upper = [(word[0] >> 20) & 0xFFF for word in words]
    histogram = Counter(upper)
    bit_counts = [sum((value >> bit) & 1 for value in upper) for bit in range(12)]
    sentinel_count = histogram.get(SENTINEL, 0)
    return {
        "sequence": expected_sequence,
        "receiver_alias": expected_alias,
        "payload_sha256": digest,
        "capture_sequence": receipt["capture_sequence"],
        "sample_count": count,
        "payload_bytes": len(payload),
        "crc32": actual_crc_text,
        "upper_word_bits": {
            "opaque_bit_range": "20..31",
            "pre_capture_sentinel": f"0x{SENTINEL:03X}",
            "sentinel_match_count": sentinel_count,
            "sentinel_match_fraction": sentinel_count / count,
            "value_histogram": [
                {"value_hex": f"0x{value:03X}", "count": histogram[value]}
                for value in sorted(histogram)
            ],
            "set_count_by_bit_lsb_first": bit_counts,
        },
        "capture_integrity": "PASS",
        "source_gate_stop": "PASS",
    }


def verify(prereg_path: Path, run_order_path: Path,
           analysis_path: Path | None = None) -> dict[str, Any]:
    plan = _read_json(prereg_path)
    order = _read_json(run_order_path)
    if plan.get("schema") != "sdr8266-raw32-matched-receiver-preregistration/1":
        raise ValueError("unsupported preregistration schema")
    if (order.get("schema") != "sdr8266-raw32-matched-receiver-run-order/1" or
            order.get("result") != "PASS"):
        raise ValueError("run-order receipt did not pass")
    planned_identities = {
        "A": plan.get("receivers", {}).get("A", {}).get("usb_identity_sha256"),
        "B": plan.get("source_profile", {}).get("usb_identity_sha256"),
        "C": plan.get("receivers", {}).get("C", {}).get("usb_identity_sha256"),
    }
    if order.get("usb_identity_sha256_by_alias") != planned_identities:
        raise ValueError("run-order USB hardware identities differ from preregistration")
    if order.get("preregistration_sha256") != _hash(prereg_path):
        raise ValueError("run-order preregistration hash mismatch")
    if order.get("implementation_file_sha256") != plan.get("implementation_file_sha256"):
        raise ValueError("run-order implementation hash set differs from preregistration")
    repo_root = (prereg_path.resolve().parents[3]
                 if len(prereg_path.resolve().parents) > 3 else prereg_path.resolve().parent)
    for relative, expected_hash in plan.get("implementation_file_sha256", {}).items():
        implementation = repo_root / relative
        if not implementation.is_file() or _hash(implementation) != expected_hash:
            raise ValueError(f"preregistered implementation source changed: {relative}")
    for artifact in plan.get("artifacts", {}).values():
        image = repo_root / artifact["image_file"]
        receipt = repo_root / artifact["receipt_file"]
        if (_hash(image) != artifact["image_sha256"] or
                _hash(receipt) != artifact["receipt_sha256"]):
            raise ValueError("preregistered firmware artifact identity changed")
    for status in plan.get("preflight_receipts", {}).values():
        receipt = repo_root / status["file"]
        if _hash(receipt) != status["sha256"]:
            raise ValueError("preregistered preflight identity changed")
    map_ref = plan.get("raw32_map_receipt", {})
    map_path = repo_root / map_ref.get("file", "")
    if (not map_path.is_file() or _hash(map_path) != map_ref.get("sha256") or
            _read_json(map_path).get("result") != "PASS"):
        raise ValueError("preregistered RAW32 memory-map receipt is missing or failed")
    if order.get("raw32_map_receipt_sha256") != map_ref.get("sha256"):
        raise ValueError("run-order memory-map hash differs from preregistration")
    install_ref = Path(order.get("installation_receipt_file", ""))
    install_path = install_ref if install_ref.is_absolute() else repo_root / install_ref
    if (not install_path.is_file() or _hash(install_path) !=
            order.get("installation_receipt_sha256")):
        raise ValueError("run-order installation receipt is missing or hash-mismatched")
    installation = _read_json(install_path)
    ports_expected = {
        "A": plan.get("receivers", {}).get("A", {}).get("port_at_preflight"),
        "B": plan.get("source_profile", {}).get("port_at_preflight"),
        "C": plan.get("receivers", {}).get("C", {}).get("port_at_preflight"),
    }
    identities = {
        "A": plan.get("receivers", {}).get("A", {}).get("usb_identity_sha256"),
        "B": plan.get("source_profile", {}).get("usb_identity_sha256"),
        "C": plan.get("receivers", {}).get("C", {}).get("usb_identity_sha256"),
    }
    if (any(not isinstance(value, str) or len(value) != 64 for value in identities.values()) or
            len(set(identities.values())) != 3):
        raise ValueError("preregistered USB hardware identity fingerprints are incomplete")
    if (installation.get("schema") != "sdr8266-raw32-matched-receiver-installation/1" or
            installation.get("result") != "PASS" or
            installation.get("preregistration_sha256") != _hash(prereg_path) or
            installation.get("ports") != ports_expected or
            installation.get("usb_identity_sha256_by_alias") != identities or
            installation.get("installation_order") != ["A", "C"] or
            installation.get("identity_chain_passed") is not True or
            [item.get("board_alias") for item in installation.get("steps", [])] != ["A", "C"]):
        raise ValueError("ordered RAW32 installation identity chain did not pass")
    install_target_hash = plan.get("artifacts", {}).get("raw32_target", {}).get("image_sha256")
    install_initial = installation.get("status_snapshots", {})
    for alias, version, baud in (("A", "0.1.3", 115200), ("C", "0.1.5", 460800)):
        state = install_initial.get(alias, {})
        if (state.get("port") != ports_expected[alias] or
                state.get("usb_identity_sha256") != identities[alias] or
                state.get("host_baud") != baud or
                state.get("radio_off_verified") is not True or
                state.get("firmware", {}).get("version") != version):
            raise ValueError(f"installation baseline does not bind Board {alias} USB identity/profile")
    initial_source = install_initial.get("B", {})
    if (initial_source.get("port") != ports_expected["B"] or
            initial_source.get("usb_identity_sha256") != identities["B"] or
            initial_source.get("radio_off_verified") is not True or
            initial_source.get("firmware", {}).get("version") != "0.1.18"):
        raise ValueError("installation baseline does not bind Board B USB identity/profile")
    for step, alias, other, other_version in zip(
            installation["steps"], ("A", "C"), ("C", "A"), ("0.1.5", "0.1.7")):
        other_status = step.get("other_receiver_status", {})
        source_status = step.get("source_status", {})
        if (step.get("port") != ports_expected[alias] or
                step.get("usb_identity_sha256") != identities[alias] or
                step.get("flash", {}).get("image_sha256") != install_target_hash or
                step.get("flash", {}).get("readback_sha256") != install_target_hash or
                step.get("pre_install_status", {}).get("usb_identity_sha256") != identities[alias] or
                step.get("post_install_status", {}).get("usb_identity_sha256") != identities[alias] or
                source_status.get("usb_identity_sha256") != identities["B"] or
                other_status.get("port") != ports_expected[other] or
                other_status.get("usb_identity_sha256") != identities[other] or
                other_status.get("radio_off_verified") is not True or
                other_status.get("firmware", {}).get("version") != other_version):
            raise ValueError("installation receipt does not bind flash order to A/C profiles")
    profile = plan.get("receiver_profile_during_run", {})
    if (profile.get("version") != "0.1.7" or profile.get("cpu_mhz") != 80 or
            profile.get("serial_baud") != 115200 or profile.get("channel") != 1 or
            profile.get("sample_count") != 2048 or
            profile.get("receiver_pll_offset_units") != 0):
        raise ValueError("preregistered receiver settings differ from the fixed RAW32 screen")
    receivers = plan.get("receivers", {})
    source_port = plan.get("source_profile", {}).get("port_at_preflight")
    for alias in ("A", "C"):
        port = receivers.get(alias, {}).get("port_at_preflight")
        if not isinstance(port, str) or not port:
            raise ValueError(f"preregistered Board {alias} port is missing")
    if order.get("raw32_map_receipt_sha256") != map_ref.get("sha256"):
        raise ValueError("run-order map receipt hash differs from preregistration")
    if order.get("expected_schedule") != SCHEDULE or len(order.get("captures", [])) != len(SCHEDULE):
        raise ValueError("run-order schedule is incomplete")
    if order.get("completed_schedule") != SCHEDULE:
        raise ValueError("completed receiver schedule differs from preregistration")
    if order.get("all_devices_radio_off_verified") is not True:
        raise ValueError("final all-device radio-off verification did not pass")
    final = order.get("final_status", {})
    initial = order.get("initial_status", {})
    for alias in ("A", "C"):
        if (initial.get(alias, {}).get("result") != "PASS" or
                initial.get(alias, {}).get("port") != ports_expected[alias] or
                initial.get(alias, {}).get("usb_identity_sha256") != identities[alias] or
                initial.get(alias, {}).get("firmware", {}).get("version") != "0.1.7" or
                initial.get(alias, {}).get("firmware", {}).get("radio") != "off"):
            raise ValueError(f"initial Board {alias} receiver status did not pass")
        if (final.get(alias, {}).get("result") != "PASS" or
                final.get(alias, {}).get("port") != ports_expected[alias] or
                final.get(alias, {}).get("usb_identity_sha256") != identities[alias] or
                final.get(alias, {}).get("firmware", {}).get("version") != "0.1.7" or
                final.get(alias, {}).get("firmware", {}).get("radio") != "off"):
            raise ValueError(f"final Board {alias} receiver status did not pass")
    if (final.get("B", {}).get("result") != "PASS" or
            final.get("B", {}).get("port") != ports_expected["B"] or
            final.get("B", {}).get("usb_identity_sha256") != identities["B"] or
            final.get("B", {}).get("firmware", {}).get("tone_gate_off_readback") is not True or
            final.get("B", {}).get("firmware", {}).get("tx_clock_readback") is not False or
            final.get("B", {}).get("firmware", {}).get("version") != "0.1.18" or
            final.get("B", {}).get("radio_off_verified") is not True or
            final.get("B", {}).get("shutdown_checks_passed") is not True):
        raise ValueError("final Board B source status did not pass")
    initial_b = initial.get("B", {})
    if (initial_b.get("port") != ports_expected["B"] or
            initial_b.get("usb_identity_sha256") != identities["B"] or
            initial_b.get("firmware", {}).get("version") != "0.1.18" or
            initial_b.get("radio_off_verified") is not True):
        raise ValueError("initial Board B source status did not pass")

    run_dir = run_order_path.parent
    rows = [_verify_capture(
        run_dir, entry, alias,
        receivers[alias]["port_at_preflight"], source_port, profile, sequence,
        identities[alias], identities["B"])
        for sequence, (entry, alias) in enumerate(zip(order["captures"], SCHEDULE), start=1)]
    per_receiver: dict[str, Any] = {}
    for alias in ("A", "C"):
        captures = [row for row in rows if row["receiver_alias"] == alias]
        fractions = [row["upper_word_bits"]["sentinel_match_fraction"] for row in captures]
        if len(captures) != 3:
            raise ValueError(f"Board {alias} does not have three capture replicates")
        per_receiver[alias] = {
            "capture_count": len(captures),
            "sentinel_match_fraction_by_capture": fractions,
            "capture_level_median": sorted(fractions)[1],
            "capture_level_min": min(fractions),
            "capture_level_max": max(fractions),
        }

    if analysis_path is not None:
        report = _read_json(analysis_path)
        if (report.get("schema") != "sdr8266-raw32-matched-receiver-analysis/1" or
                report.get("result") != "PASS" or
                report.get("scientific_disposition") != "DESCRIPTIVE_ONLY" or
                report.get("preregistration_sha256") != _hash(prereg_path) or
                report.get("run_order_sha256") != _hash(run_order_path) or
                report.get("capture_count") != len(rows) or
                report.get("threshold_applied") is not False):
            raise ValueError("primary analysis metadata does not match verified inputs")
        report_by_hash: dict[str, list[dict[str, Any]]] = {}
        for primary_row in report.get("captures", []):
            report_by_hash.setdefault(primary_row.get("payload_sha256", ""), []).append(primary_row)
        for row in rows:
            matches = report_by_hash.get(row["payload_sha256"], [])
            primary = matches.pop(0) if matches else None
            primary_bits = primary.get("upper_word_bits", {}) if primary else {}
            if (primary is None or
                    primary.get("capture_sequence") != row["capture_sequence"] or
                    primary.get("schedule_sequence") != row["sequence"] or
                    primary.get("receiver_alias") != row["receiver_alias"] or
                    primary.get("receiver_port_at_preflight") !=
                    receivers[row["receiver_alias"]]["port_at_preflight"] or
                    primary.get("receiver_usb_identity_sha256") !=
                    identities[row["receiver_alias"]] or
                    primary.get("sample_count") != row["sample_count"] or
                    primary.get("capture_integrity") != "PASS" or
                    primary.get("source_gate_and_stop_verified") is not True or
                    primary_bits.get("sentinel_match_count") !=
                    row["upper_word_bits"]["sentinel_match_count"] or
                    primary_bits.get("sentinel_match_fraction") !=
                    row["upper_word_bits"]["sentinel_match_fraction"] or
                    primary_bits.get("nonzero_word_count") !=
                    sum(item["count"] for item in row["upper_word_bits"]["value_histogram"]
                        if item["value_hex"] != "0x000") or
                    primary_bits.get("value_histogram") !=
                    row["upper_word_bits"]["value_histogram"] or
                    primary_bits.get("set_count_by_bit_lsb_first") !=
                    row["upper_word_bits"]["set_count_by_bit_lsb_first"]):
                raise ValueError("independent upper-word metrics differ from primary analysis")
        if any(report_by_hash.values()):
            raise ValueError("primary analysis contains extra or unmatched capture rows")
        expected_summaries = {
            alias: per_receiver[alias] for alias in ("A", "C")
        }
        if report.get("per_receiver_capture_level_summary") != expected_summaries:
            raise ValueError("primary per-receiver summary differs from independent values")

    return {
        "schema": "sdr8266-raw32-matched-receiver-independent-verification/1",
        "claim_class": "INDEPENDENT-OFFLINE-VERIFICATION",
        "result": "PASS",
        "scientific_disposition": "DESCRIPTIVE_ONLY",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_sha256": _hash(prereg_path),
        "run_order_sha256": _hash(run_order_path),
        "capture_count": len(rows),
        "per_receiver_capture_level_summary": per_receiver,
        "captures": rows,
        "independent_method": (
            "Python standard-library JSON, SHA-256, zlib CRC-32, struct.iter_unpack('<I'), "
            "and scalar bit masks; no NumPy or primary analyzer imported."
        ),
        "interpretation_limit": (
            "Verification establishes the byte-level transport and reproduces the registered sentinel "
            "descriptions; it does not establish RF/sample-clock calibration or sample width."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--analysis", type=Path,
                        help="optional primary analysis JSON to compare field-by-field")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify(args.preregistration, args.run_order, args.analysis)
    except Exception as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

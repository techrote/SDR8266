#!/usr/bin/env python3
"""Independently verify a CAP20 code-geometry report with scalar bit unpacking."""

from __future__ import annotations

import hashlib
import json
import math
import argparse
import sys
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _inside_root(root: Path, relative: str) -> Path:
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError("evidence path escapes repository root") from exc
    if not candidate.is_file():
        raise ValueError(f"evidence file is missing: {relative}")
    return candidate


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _assert_close(actual: Any, expected: float | None, label: str,
                  tolerance: float = 1.0e-12) -> float:
    if expected is None:
        _require(actual is None, f"{label} should be null")
        return 0.0
    _require(isinstance(actual, (int, float)) and not isinstance(actual, bool)
             and math.isfinite(float(actual)), f"{label} should be a finite number")
    difference = abs(float(actual) - expected)
    _require(difference <= tolerance,
             f"{label} differs by {difference:.3g}, tolerance {tolerance:.3g}")
    return difference


def _unpack_scalar(payload: bytes, sample_count: int) -> tuple[list[int], list[int]]:
    _require(len(payload) == (sample_count * 20 + 7) // 8,
             "CAP20 payload byte count does not match sample count")
    a_codes: list[int] = []
    b_codes: list[int] = []
    for index in range(sample_count):
        bit_offset = 20 * index
        byte_offset, shift = divmod(bit_offset, 8)
        packed = int.from_bytes(payload[byte_offset:byte_offset + 4], "little")
        word = (packed >> shift) & 0xFFFFF
        a = word & 0x3FF
        b = (word >> 10) & 0x3FF
        a_codes.append(a - 1024 if a >= 512 else a)
        b_codes.append(b - 1024 if b >= 512 else b)
    return a_codes, b_codes


def _geometry(a_codes: list[int], b_codes: list[int]) -> dict[str, Any]:
    count = len(a_codes)
    i_values = [code / 512.0 for code in a_codes]
    q_values = [-code / 512.0 for code in b_codes]
    mean_i = math.fsum(i_values) / count
    mean_q = math.fsum(q_values) / count
    centered_i = [value - mean_i for value in i_values]
    centered_q = [value - mean_q for value in q_values]
    variance_i = math.fsum(value * value for value in centered_i) / count
    variance_q = math.fsum(value * value for value in centered_q) / count
    covariance_iq = math.fsum(i * q for i, q in zip(centered_i, centered_q)) / count
    total_variance = variance_i + variance_q
    anisotropy = math.hypot(variance_i - variance_q, 2.0 * covariance_iq)
    eigen_max = max(0.0, (total_variance + anisotropy) / 2.0)
    eigen_min = max(0.0, (total_variance - anisotropy) / 2.0)
    tolerance = 16.0 * 2.220446049250313e-16 * max(total_variance, 2.2250738585072014e-308)

    if total_variance == 0.0:
        circularity = None
        ratio = None
        ratio_status = "undefined_zero_variance"
        orientation = None
        orientation_status = "undefined_zero_variance"
    else:
        circularity = min(1.0, anisotropy / total_variance)
        if eigen_min == 0.0:
            ratio = None
            ratio_status = "infinite_rank_one"
        else:
            ratio = eigen_max / eigen_min
            ratio_status = "finite"
        if anisotropy <= tolerance:
            orientation = None
            orientation_status = "undefined_isotropic_covariance"
        else:
            orientation = 0.5 * math.atan2(2.0 * covariance_iq,
                                          variance_i - variance_q)
            orientation_status = "defined_modulo_pi"

    minus_512 = {"A": a_codes.count(-512), "B": b_codes.count(-512)}
    plus_511 = {"A": a_codes.count(511), "B": b_codes.count(511)}
    return {
        "sample_count": count,
        "encoded_component_code_occupancy": {
            "A_distinct_code_count": len(set(a_codes)),
            "A_min_code": min(a_codes),
            "A_max_code": max(a_codes),
            "B_distinct_code_count": len(set(b_codes)),
            "B_min_code": min(b_codes),
            "B_max_code": max(b_codes),
            "signed_10_bit_endpoint_counts": {
                "minus_512": minus_512,
                "plus_511": plus_511,
            },
            "endpoint_component_code_count": sum(minus_512.values()) + sum(plus_511.values()),
        },
        "component_mean_normalized": {"I": mean_i, "Q": mean_q},
        "component_covariance_normalized_squared": {
            "II": variance_i, "IQ": covariance_iq, "QQ": variance_q,
        },
        "covariance_eigenvalues_normalized_squared_minor_major": [eigen_min, eigen_max],
        "ellipse_eigenvalue_ratio_major_minor": ratio,
        "ellipse_ratio_status": ratio_status,
        "major_axis_orientation_radians_iq_modulo_pi": orientation,
        "orientation_status": orientation_status,
        "complex_pseudocovariance_normalized_squared": {
            "real": variance_i - variance_q,
            "imag": 2.0 * covariance_iq,
            "magnitude": anisotropy,
        },
        "circularity_coefficient": circularity,
    }


def _compare_geometry(actual: dict[str, Any], expected: dict[str, Any]) -> float:
    _require(actual.get("sample_count") == expected["sample_count"],
             "sample_count mismatch")
    _require(actual.get("encoded_component_code_occupancy") ==
             expected["encoded_component_code_occupancy"], "component occupancy mismatch")
    _require(actual.get("ellipse_ratio_status") == expected["ellipse_ratio_status"],
             "ellipse ratio status mismatch")
    _require(actual.get("orientation_status") == expected["orientation_status"],
             "orientation status mismatch")
    differences: list[float] = []
    for section, fields in (
        ("component_mean_normalized", ("I", "Q")),
        ("component_covariance_normalized_squared", ("II", "IQ", "QQ")),
        ("complex_pseudocovariance_normalized_squared", ("real", "imag", "magnitude")),
    ):
        for field in fields:
            differences.append(_assert_close(actual.get(section, {}).get(field),
                                             expected[section][field], f"{section}.{field}"))
    for index, value in enumerate(expected["covariance_eigenvalues_normalized_squared_minor_major"]):
        differences.append(_assert_close(
            actual.get("covariance_eigenvalues_normalized_squared_minor_major", [None, None])[index],
            value, f"covariance eigenvalue {index}"))
    for field in ("ellipse_eigenvalue_ratio_major_minor",
                  "major_axis_orientation_radians_iq_modulo_pi", "circularity_coefficient"):
        differences.append(_assert_close(actual.get(field), expected[field], field))
    return max(differences, default=0.0)


def verify_report(report_path: Path, repo_root: Path) -> dict[str, Any]:
    report_path = report_path.resolve()
    repo_root = repo_root.resolve()
    try:
        report_path.relative_to(repo_root)
    except ValueError as exc:
        raise ValueError("report must be inside the repository root") from exc
    report = json.loads(report_path.read_text(encoding="utf-8"))
    _require(report.get("schema") == "sdr8266-rawburst-code-geometry-descriptive/1",
             "unsupported code-geometry report schema")
    _require(report.get("registered_parent_result") == "INCONCLUSIVE"
             and report.get("registered_result_preserved") == "INCONCLUSIVE",
             "registered result must remain INCONCLUSIVE")

    run_order_path = _inside_root(repo_root, report.get("run_order_file", ""))
    _require(_sha256(run_order_path) == report.get("run_order_sha256"),
             "run-order hash mismatch")
    run_order = json.loads(run_order_path.read_text(encoding="utf-8"))
    entries = run_order.get("captures")
    rows = report.get("captures")
    _require(isinstance(entries, list) and len(entries) == 56
             and isinstance(rows, list) and len(rows) == 56,
             "verification requires 56 run-order entries and report rows")
    registered_path = _inside_root(repo_root, report.get("registered_analysis_file", ""))
    _require(_sha256(registered_path) == report.get("registered_analysis_sha256"),
             "registered analysis hash mismatch")
    registered_analysis = json.loads(registered_path.read_text(encoding="utf-8"))
    _require(registered_analysis.get("result") == "INCONCLUSIVE"
             and registered_analysis.get("matched_receiver_replication", {}).get("result") == "INCONCLUSIVE",
             "registered parent result is not INCONCLUSIVE")

    max_difference = 0.0
    pair_buckets: dict[tuple[str, int, int], dict[str, float | None]] = {}
    for entry, row in zip(entries, rows):
        _require(entry.get("sequence_index") == row.get("sequence_index"),
                 "run-order/report sequence mismatch")
        _require(entry.get("payload_file") == row.get("payload_file")
                 and entry.get("capture_receipt_file") == row.get("capture_receipt_file"),
                 "run-order/report artifact path mismatch")
        payload_path = _inside_root(repo_root, entry["payload_file"])
        receipt_path = _inside_root(repo_root, entry["capture_receipt_file"])
        payload = payload_path.read_bytes()
        receipt_bytes = receipt_path.read_bytes()
        payload_hash = hashlib.sha256(payload).hexdigest().upper()
        receipt_hash = hashlib.sha256(receipt_bytes).hexdigest().upper()
        _require(payload_hash == str(entry.get("payload_sha256", "")).upper()
                 == row.get("payload_sha256"), f"payload hash mismatch: {payload_path.name}")
        _require(receipt_hash == str(entry.get("capture_receipt_sha256", "")).upper()
                 == row.get("capture_receipt_sha256"),
                 f"capture receipt hash mismatch: {receipt_path.name}")
        receipt = json.loads(receipt_bytes)
        _require(receipt.get("result") == "PASS"
                 and receipt.get("encoding") == "cap20-lsb-first-signed-10-bit-A-B"
                 and receipt.get("complex_convention") == "I=A/512, Q=-B/512"
                 and receipt.get("sample_count") == 2048
                 and receipt.get("payload_sha256", "").upper() == payload_hash,
                 f"capture receipt sample/hash mismatch: {receipt_path.name}")
        integrity = receipt.get("capture_integrity_gates", {})
        _require(all(integrity.get(field) is True for field in (
            "crc32_match", "exact_sample_count", "guard_zero", "outside_buffer_zero",
            "radio_off", "target_unwritten_and_overrun_error_gates_passed")),
            f"capture integrity flags failed: {receipt_path.name}")
        _require(zlib.crc32(payload) & 0xFFFFFFFF == int(
            str(receipt.get("payload_crc32_expected", "")), 16)
            == int(str(receipt.get("payload_crc32_actual", "")), 16),
            f"capture CRC mismatch: {payload_path.name}")

        a_codes, b_codes = _unpack_scalar(payload, 2048)
        expected_geometry = _geometry(a_codes, b_codes)
        max_difference = max(max_difference,
                             _compare_geometry(row.get("geometry", {}), expected_geometry))

        evidence_rows = report.get("capture_evidence", [])
        matching_evidence = next((item for item in evidence_rows
                                  if item.get("sequence_index") == row["sequence_index"]), None)
        _require(matching_evidence is not None, "source-status evidence row is missing")
        evidence = matching_evidence.get("source_status_receipts", {})
        for key in ("source_status_preflight", "source_status_postflight"):
            status_ref = evidence.get(key)
            _require(isinstance(status_ref, dict), f"{key} hash reference is missing")
            _require(status_ref.get("file") == entry.get(key)
                     and status_ref.get("sha256", "").upper() == str(
                         entry.get(f"{key}_sha256", "")).upper(),
                     f"{key} run-order/report evidence mismatch")
            status_path = _inside_root(repo_root, status_ref.get("file", ""))
            status_hash = _sha256(status_path)
            _require(status_hash == status_ref.get("sha256"), f"{key} hash mismatch")
            status = json.loads(status_path.read_text(encoding="utf-8"))
            firmware = status.get("firmware", {})
            _require(status.get("result") == "PASS" and firmware.get("chip") == "ESP8266EX"
                     and firmware.get("radio") == "off"
                     and firmware.get("tone_gate_off_readback") is True
                     and firmware.get("shutdown_checks_passed") is True
                     and firmware.get("tx_pll_offset_units") == 0,
                     f"{key} is not verified source-off/centered")

        key = (entry.get("receiver"), entry.get("replicate"), entry.get("tx_offset_label_units"))
        bucket = pair_buckets.setdefault(key, {})
        condition = entry.get("condition")
        _require(condition not in bucket, f"duplicate pair condition: {key}")
        bucket[condition] = expected_geometry["circularity_coefficient"]

    _require(len(pair_buckets) == 28 and all(
        set(bucket) == {"source_on", "source_off"} for bucket in pair_buckets.values()),
        "on/off pairing does not reproduce 28 complete pairs")
    for receiver in ("A", "C"):
        rows_for_receiver = [
            row for row in report["by_receiver"][receiver].get("pairs", [])
        ]
        _require(len(rows_for_receiver) == 14, f"Board {receiver} pair count mismatch")
        for pair in rows_for_receiver:
            key = (receiver, pair.get("replicate"), pair.get("tx_offset_label_units"))
            expected = pair_buckets[key]
            for field, condition in (("source_on_circularity", "source_on"),
                                     ("source_off_circularity", "source_off")):
                max_difference = max(max_difference, _assert_close(
                    pair.get(field), expected[condition], f"pair {key} {field}"))
            delta = (expected["source_on"] - expected["source_off"]
                     if expected["source_on"] is not None and expected["source_off"] is not None
                     else None)
            max_difference = max(max_difference, _assert_close(
                pair.get("source_on_minus_off_circularity"), delta,
                f"pair {key} circularity delta"))

    _require(report.get("capture_count") == 56 and report.get("pair_count") == 28,
             "report capture/pair counts do not match verification")
    return {
        "schema": "sdr8266-rawburst-code-geometry-independent-verification/1",
        "claim_class": "INDEPENDENT-OFFLINE-VERIFICATION",
        "result": "PASS",
        "hardware_accessed": False,
        "report_file": str(report_path.relative_to(repo_root)).replace("\\", "/"),
        "report_sha256": _sha256(report_path),
        "verifier_source": "tools/verify_rawburst_code_geometry.py",
        "verifier_source_sha256": _sha256(Path(__file__).resolve()),
        "capture_count_verified": 56,
        "pair_count_verified": 28,
        "independent_decoder": "standard-library scalar LSB-first 20-bit unpacking; no NumPy or primary decoder imports",
        "geometry_fields_verified_per_capture": 27,
        "maximum_absolute_numeric_difference": max_difference,
        "registered_parent_result_preserved": "INCONCLUSIVE",
    }


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True,
                        help="hash-linked code-geometry report to verify")
    parser.add_argument("--output", type=Path, required=True,
                        help="new verification receipt; existing files are never overwritten")
    args = parser.parse_args()
    report_path = args.report if args.report.is_absolute() else root / args.report
    output_path = args.output if args.output.is_absolute() else root / args.output
    if output_path.exists():
        parser.error(f"refusing to overwrite existing receipt: {output_path}")
    try:
        receipt = verify_report(report_path, root)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"rawburst code-geometry verification failed: {exc}", file=sys.stderr)
        return 2
    receipt["created_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(f"{output_path}: independently verified {receipt['capture_count_verified']} captures and "
          f"{receipt['pair_count_verified']} pairs; parent result remains INCONCLUSIVE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

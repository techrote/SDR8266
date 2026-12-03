"""Hash-validated descriptive code geometry for one matched RX run."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from statistics import median
from typing import Any

from .rawburst_quality import summarize_code_geometry
from .rawburst_replay import read_cap20


RUN_SCHEMA = "sdr8266-matched-rawburst-receiver-run/1"
EXPECTED_RUN_ORDER = "sdr8266-matched-rawburst-receiver-run-order/1"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _inside_root(root: Path, relative: str) -> Path:
    if not isinstance(relative, str) or not relative:
        raise ValueError("run-order path must be a nonempty string")
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError("run-order path escapes the repository root") from exc
    if not candidate.is_file():
        raise ValueError(f"run-order input is missing: {relative}")
    return candidate


def _validate_hash(path: Path, expected: str, label: str) -> str:
    actual = _sha256(path)
    if not isinstance(expected, str) or actual != expected.upper():
        raise ValueError(f"{label} SHA-256 mismatch: {path.name}")
    return actual


def _validate_source_off(path: Path, expected_sha256: str) -> dict[str, Any]:
    _validate_hash(path, expected_sha256, "source status receipt")
    receipt = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(receipt, dict) or receipt.get("result") != "PASS":
        raise ValueError(f"source status receipt failed: {path.name}")
    firmware = receipt.get("firmware")
    if not isinstance(firmware, dict):
        raise ValueError(f"source firmware status missing: {path.name}")
    if (firmware.get("chip") != "ESP8266EX" or firmware.get("radio") != "off"
            or firmware.get("tone_gate_off_readback") is not True
            or firmware.get("shutdown_checks_passed") is not True
            or firmware.get("tx_pll_offset_units") != 0):
        raise ValueError(f"source is not verified off and centered: {path.name}")
    return receipt


def _summarize_ratio(rows: list[dict[str, Any]]) -> dict[str, Any]:
    ratios = [row["geometry"]["ellipse_eigenvalue_ratio_major_minor"] for row in rows]
    statuses = [row["geometry"]["ellipse_ratio_status"] for row in rows]
    finite = [value for value in ratios if value is not None]
    rank_one = statuses.count("infinite_rank_one")
    zero_variance = statuses.count("undefined_zero_variance")
    defined_ratios = sorted(finite + [float("inf")] * rank_one)
    if defined_ratios:
        midpoint = len(defined_ratios) // 2
        if len(defined_ratios) % 2:
            value = defined_ratios[midpoint]
        else:
            lower, upper = defined_ratios[midpoint - 1:midpoint + 1]
            value = float("inf") if math.isinf(upper) else (lower + upper) / 2.0
        if math.isinf(value):
            extended_median = "infinite"
            median_status = "infinite"
        else:
            extended_median = float(value)
            median_status = "finite"
    else:
        extended_median = None
        median_status = "undefined_zero_variance"
    return {
        "median_major_minor_eigenvalue_ratio": extended_median,
        "median_ratio_status": median_status,
        "finite_ratio_capture_count": len(finite),
        "rank_one_infinite_ratio_capture_count": rank_one,
        "zero_variance_capture_count": zero_variance,
    }


def _condition_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    circularities = [row["geometry"]["circularity_coefficient"] for row in rows]
    defined = [value for value in circularities if value is not None]
    if len(defined) != len(rows):
        circularity_median: float | None = float(median(defined)) if defined else None
        circularity_defined_count = len(defined)
    else:
        circularity_median = float(median(defined))
        circularity_defined_count = len(rows)
    return {
        "capture_count": len(rows),
        "median_circularity_coefficient": circularity_median,
        "circularity_defined_capture_count": circularity_defined_count,
        **_summarize_ratio(rows),
    }


def analyze_run_order(run_order_path: Path, repo_root: Path) -> dict[str, Any]:
    """Validate and describe one completed 56-capture matched A/C run."""
    run_order_path = run_order_path.resolve()
    repo_root = repo_root.resolve()
    try:
        run_order_path.relative_to(repo_root)
    except ValueError as exc:
        raise ValueError("run-order file must be inside the repository root") from exc

    run_order = json.loads(run_order_path.read_text(encoding="utf-8"))
    if not isinstance(run_order, dict) or run_order.get("schema") != EXPECTED_RUN_ORDER:
        raise ValueError("unsupported matched rawburst run-order schema")
    captures = run_order.get("captures")
    if not isinstance(captures, list) or len(captures) != 56:
        raise ValueError("matched run-order must contain exactly 56 captures")
    if [row.get("sequence_index") for row in captures if isinstance(row, dict)] != list(range(1, 57)):
        raise ValueError("run-order must preserve capture sequence 1..56")

    run_summary_path = run_order_path.with_name("run-summary.json")
    if not run_summary_path.is_file():
        raise ValueError("complete-run summary is required next to run-order.json")
    run_summary = json.loads(run_summary_path.read_text(encoding="utf-8"))
    if (not isinstance(run_summary, dict) or run_summary.get("schema") != RUN_SCHEMA
            or run_summary.get("capture_count_completed") != 56
            or run_summary.get("capture_count_planned") != 56
            or run_summary.get("final_safe_off_verified") is not True
            or run_summary.get("rf_events_completed") != 28
            or run_summary.get("rf_events_planned") != 28):
        raise ValueError("run summary does not confirm all captures and final source safe-off")

    analysis_path = run_order_path.with_name("analysis.json")
    if not analysis_path.is_file():
        raise ValueError("registered analysis.json is required next to run-order.json")
    registered_analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
    replication = registered_analysis.get("matched_receiver_replication")
    if (not isinstance(registered_analysis, dict) or not isinstance(replication, dict)
            or registered_analysis.get("result") != "INCONCLUSIVE"
            or replication.get("result") != "INCONCLUSIVE"):
        raise ValueError("registered matched receiver result must remain INCONCLUSIVE")

    capture_rows: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    pair_buckets: dict[tuple[str, int, int], dict[str, dict[str, Any]]] = {}
    for entry in captures:
        if not isinstance(entry, dict) or entry.get("result") != "PASS":
            raise ValueError("every run-order capture must be a PASS object")
        receiver = entry.get("receiver")
        condition = entry.get("condition")
        replicate = entry.get("replicate")
        tx_offset = entry.get("tx_offset_label_units")
        if (receiver not in {"A", "C"} or condition not in {"source_on", "source_off"}
                or not isinstance(replicate, int) or isinstance(replicate, bool)
                or replicate not in {1, 2} or not isinstance(tx_offset, int)
                or isinstance(tx_offset, bool)):
            raise ValueError("capture must identify a registered A/C, replicate, offset, and condition")

        payload_path = _inside_root(repo_root, entry.get("payload_file"))
        receipt_path = _inside_root(repo_root, entry.get("capture_receipt_file"))
        _validate_hash(payload_path, entry.get("payload_sha256"), "run-order payload")
        _validate_hash(receipt_path, entry.get("capture_receipt_sha256"), "capture receipt")
        expected_adjacent = Path(f"{payload_path}.capture.json").resolve()
        if receipt_path != expected_adjacent:
            raise ValueError(f"run-order receipt is not adjacent to payload: {payload_path.name}")

        iq, metadata = read_cap20(payload_path)
        receipt = metadata["source_capture_receipt"]
        integrity = receipt.get("capture_integrity_gates")
        end_checks = receipt.get("capture_end_checks")
        if (iq.size != 2048 or receipt.get("sample_count") != 2048
                or receipt.get("device", {}).get("version") != "0.1.5"
                or receipt.get("device", {}).get("cpu_mhz") != 160
                or receipt.get("device", {}).get("flash_bytes") != 4_194_304):
            raise ValueError(f"capture does not match the registered rawburst 0.1.5 profile: {payload_path.name}")
        if (not isinstance(integrity, dict)
                or any(integrity.get(field) is not True for field in (
                    "crc32_match", "exact_sample_count", "guard_zero", "outside_buffer_zero",
                    "radio_off", "target_unwritten_and_overrun_error_gates_passed"))
                or not isinstance(end_checks, dict)
                or end_checks.get("guard") != 0 or end_checks.get("outside") != 0
                or end_checks.get("radio_off") != 1
                or receipt.get("payload_crc32_actual") != receipt.get("payload_crc32_expected")):
            raise ValueError(f"capture integrity/recovery gates are incomplete: {payload_path.name}")
        if (receipt.get("source_off_control") is not (condition == "source_off")
                or receipt.get("source_rf_stimulus_commanded_by_capture_host") is not (
                    condition == "source_on")
                or receipt.get("receiver_pll_offset_units_requested") != entry.get(
                    "receiver_pll_offset_units_requested")
                or receipt.get("source_pll_offset_units_requested") != entry.get(
                    "source_pll_offset_units_requested")):
            raise ValueError(f"capture receipt/run-order condition mismatch: {payload_path.name}")

        source_evidence: dict[str, dict[str, str]] = {}
        for status_key, hash_key in (
            ("source_status_preflight", "source_status_preflight_sha256"),
            ("source_status_postflight", "source_status_postflight_sha256"),
        ):
            status_path = _inside_root(repo_root, entry.get(status_key))
            _validate_source_off(status_path, str(entry.get(hash_key, "")))
            source_evidence[status_key] = {
                "file": entry[status_key],
                "sha256": _sha256(status_path),
            }

        geometry = summarize_code_geometry(iq)
        row = {
            "sequence_index": entry["sequence_index"],
            "receiver": receiver,
            "replicate": replicate,
            "tx_offset_label_units": tx_offset,
            "condition": condition,
            "payload_file": entry["payload_file"],
            "payload_sha256": _sha256(payload_path),
            "capture_receipt_file": entry["capture_receipt_file"],
            "capture_receipt_sha256": _sha256(receipt_path),
            "geometry": geometry,
        }
        capture_rows.append(row)
        evidence_rows.append({
            "sequence_index": row["sequence_index"],
            "payload_file": row["payload_file"],
            "payload_sha256": row["payload_sha256"],
            "capture_receipt_file": row["capture_receipt_file"],
            "capture_receipt_sha256": row["capture_receipt_sha256"],
            "source_status_receipts": source_evidence,
        })
        key = (receiver, replicate, tx_offset)
        bucket = pair_buckets.setdefault(key, {})
        if condition in bucket:
            raise ValueError(f"duplicate condition within receiver/replicate/offset pair {key}")
        bucket[condition] = row

    if len(pair_buckets) != 28 or any(set(bucket) != {"source_on", "source_off"}
                                      for bucket in pair_buckets.values()):
        raise ValueError("expected 28 complete receiver/replicate/offset on/off pairs")

    pair_rows: list[dict[str, Any]] = []
    for (receiver, replicate, tx_offset), bucket in sorted(pair_buckets.items()):
        active = bucket["source_on"]["geometry"]
        sham = bucket["source_off"]["geometry"]
        active_circularity = active["circularity_coefficient"]
        sham_circularity = sham["circularity_coefficient"]
        pair_rows.append({
            "receiver": receiver,
            "replicate": replicate,
            "tx_offset_label_units": tx_offset,
            "source_on_circularity": active_circularity,
            "source_off_circularity": sham_circularity,
            "source_on_minus_off_circularity": (
                active_circularity - sham_circularity
                if active_circularity is not None and sham_circularity is not None else None
            ),
        })

    by_receiver: dict[str, Any] = {}
    for receiver in ("A", "C"):
        receiver_rows = [row for row in capture_rows if row["receiver"] == receiver]
        on_rows = [row for row in receiver_rows if row["condition"] == "source_on"]
        off_rows = [row for row in receiver_rows if row["condition"] == "source_off"]
        receiver_pairs = [row for row in pair_rows if row["receiver"] == receiver]
        deltas = [row["source_on_minus_off_circularity"] for row in receiver_pairs
                  if row["source_on_minus_off_circularity"] is not None]
        by_receiver[receiver] = {
            "source_on": _condition_summary(on_rows),
            "source_off": _condition_summary(off_rows),
            "paired_condition_count": len(receiver_pairs),
            "paired_circularity_delta_median": float(median(deltas)) if deltas else None,
            "source_on_circularity_higher_pair_count": sum(delta > 0.0 for delta in deltas),
            "pairs": receiver_pairs,
        }

    return {
        "schema": "sdr8266-rawburst-code-geometry-descriptive/1",
        "claim_class": "DESCRIPTIVE-POSTHOC-OFFLINE-DSP",
        "result": "DESCRIPTIVE_POSTHOC",
        "hardware_accessed": False,
        "registered_parent_result": "INCONCLUSIVE",
        "registered_analysis_file": str(analysis_path.relative_to(repo_root)).replace("\\", "/"),
        "registered_analysis_sha256": _sha256(analysis_path),
        "registered_result_preserved": "INCONCLUSIVE",
        "run_order_file": str(run_order_path.relative_to(repo_root)).replace("\\", "/"),
        "run_order_sha256": _sha256(run_order_path),
        "run_summary_sha256": _sha256(run_summary_path),
        "matched_profile": replication.get("matched_profile"),
        "capture_count": len(capture_rows),
        "pair_count": len(pair_rows),
        "method": {
            "implementation": "sdr8266.rawburst_quality.summarize_code_geometry",
            "covariance": "population covariance over decoded CAP20 I/Q code coordinates",
            "complex_pseudocovariance": "E[(z-mean(z))^2]",
            "circularity": "abs(E[(z-mean(z))^2]) / E[abs(z-mean(z))^2]",
            "ellipse": "eigenvalue ratio and major-axis orientation of decoded I/Q covariance",
            "component_endpoints": "counts at encoded signed 10-bit A/B values -512 and +511",
            "finite_sample_limit": "descriptive code geometry; no hypothesis test or decision threshold",
        },
        "implementation_sources": {
            relative: _sha256(repo_root / relative)
            for relative in (
                "python/sdr8266/rawburst.py",
                "python/sdr8266/rawburst_replay.py",
                "python/sdr8266/rawburst_quality.py",
                "python/sdr8266/rawburst_code_geometry_batch.py",
                "tools/analyze_rawburst_code_geometry.py",
            )
        },
        "by_receiver": by_receiver,
        "captures": capture_rows,
        "capture_evidence": evidence_rows,
        "limits": [
            "This post-hoc analysis does not alter the preregistered matched-receiver INCONCLUSIVE result.",
            "Source-on/off labels are controlled capture conditions, not independent RF attribution.",
            "CAP20 A/B are repository decoding coordinates; their physical ADC/RF semantics remain unestablished.",
            "Endpoint-code occupancy alone does not establish clipping or analog saturation.",
            "No RF sample rate, frequency, amplitude, bandwidth, sensitivity, power, or compliance is calibrated.",
            "Capture pairs share receiver, replicate, offset, and session context; these are descriptive summaries, not independent qualification trials.",
        ],
    }

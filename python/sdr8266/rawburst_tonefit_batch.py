"""Pair descriptive finite-CAP20 tone fits from one frozen rawburst run."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from statistics import median
from typing import Any

from .rawburst_replay import read_cap20
from .rawburst_tonefit import fit_complex_tone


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


def _status_off(path: Path, expected_sha256: str) -> dict[str, Any]:
    actual_hash = _sha256(path)
    if actual_hash != expected_sha256.upper():
        raise ValueError(f"source status receipt hash mismatch: {path.name}")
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


def summarize_pair_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize paired tone-fit metrics without applying a detection gate."""
    if len(rows) != 24:
        raise ValueError("this descriptive batch requires exactly 24 capture rows")
    by_pair: dict[str, dict[str, dict[str, Any]]] = {}
    for row in rows:
        pair = row.get("pair_id")
        condition = row.get("condition")
        if not isinstance(pair, str) or condition not in {"source_on", "source_off"}:
            raise ValueError("each row needs a pair_id and source_on/source_off condition")
        bucket = by_pair.setdefault(pair, {})
        if condition in bucket:
            raise ValueError(f"duplicate condition in pair {pair}")
        bucket[condition] = row
    if len(by_pair) != 12 or any(set(pair) != {"source_on", "source_off"}
                                 for pair in by_pair.values()):
        raise ValueError("the batch must contain 12 complete on/off pairs")

    pair_results: list[dict[str, Any]] = []
    block_values: dict[int, list[float]] = {}
    for pair_id in sorted(by_pair):
        active = by_pair[pair_id]["source_on"]
        sham = by_pair[pair_id]["source_off"]
        for field in ("block", "receiver_pll_offset_units_requested",
                      "relative_tx_to_rx_pll_offset_units_requested"):
            if active.get(field) != sham.get(field):
                raise ValueError(f"pair {pair_id} has mismatched {field}")
        block = active.get("block")
        if not isinstance(block, int) or isinstance(block, bool) or block not in range(1, 5):
            raise ValueError(f"pair {pair_id} has an invalid block")
        differences: dict[str, float] = {}
        for metric in ("explained_fraction_of_centered_power",
                       "frequency_cycles_per_sample"):
            active_value = active.get(metric)
            sham_value = sham.get(metric)
            if (isinstance(active_value, bool) or not isinstance(active_value, (int, float))
                    or isinstance(sham_value, bool) or not isinstance(sham_value, (int, float))
                    or not math.isfinite(float(active_value))
                    or not math.isfinite(float(sham_value))):
                raise ValueError(f"pair {pair_id} has invalid {metric}")
            if metric == "explained_fraction_of_centered_power" and not (
                    0.0 <= active_value <= 1.0 and 0.0 <= sham_value <= 1.0):
                raise ValueError(f"pair {pair_id} has a tone fraction outside [0, 1]")
            differences[metric] = float(active_value) - float(sham_value)
        for condition_row in (active, sham):
            if not isinstance(condition_row.get("frequency_search_edge_limited"), bool):
                raise ValueError(f"pair {pair_id} is missing its frequency edge flag")
        block_values.setdefault(block, []).append(
            differences["explained_fraction_of_centered_power"])
        pair_results.append({
            "pair_id": pair_id,
            "block": block,
            "receiver_pll_offset_units_requested": active[
                "receiver_pll_offset_units_requested"],
            "relative_tx_to_rx_pll_offset_units_requested": active[
                "relative_tx_to_rx_pll_offset_units_requested"],
            "source_on_explained_fraction": active["explained_fraction_of_centered_power"],
            "source_off_explained_fraction": sham["explained_fraction_of_centered_power"],
            "source_on_minus_off_explained_fraction": differences[
                "explained_fraction_of_centered_power"],
            "source_on_peak_cycles_per_sample": active["frequency_cycles_per_sample"],
            "source_off_peak_cycles_per_sample": sham["frequency_cycles_per_sample"],
            "source_on_frequency_search_edge_limited": active[
                "frequency_search_edge_limited"],
            "source_off_frequency_search_edge_limited": sham[
                "frequency_search_edge_limited"],
            "source_on_minus_off_peak_cycles_per_sample": differences[
                "frequency_cycles_per_sample"],
        })

    deltas = [row["source_on_minus_off_explained_fraction"] for row in pair_results]
    block_summaries = []
    for block in range(1, 5):
        values = block_values.get(block, [])
        if len(values) != 3:
            raise ValueError(f"block {block} must contain three complete pairs")
        block_summaries.append({
            "block": block,
            "pair_count": len(values),
            "median_source_on_minus_off_tone_fraction": float(median(values)),
            "positive_pair_count": sum(value > 0.0 for value in values),
        })
    return {
        "pair_count": len(pair_results),
        "source_on_fraction_higher_pair_count": sum(value > 0.0 for value in deltas),
        "median_source_on_fraction": float(median(
            row["source_on_explained_fraction"] for row in pair_results)),
        "median_source_off_fraction": float(median(
            row["source_off_explained_fraction"] for row in pair_results)),
        "median_paired_fraction_difference": float(median(deltas)),
        "source_on_frequency_edge_limited_count": sum(
            row["source_on_frequency_search_edge_limited"] for row in pair_results),
        "source_off_frequency_edge_limited_count": sum(
            row["source_off_frequency_search_edge_limited"] for row in pair_results),
        "block_summaries": block_summaries,
        "pairs": pair_results,
        "disposition": "DESCRIPTIVE_POSTHOC",
        "registered_rxlo_result_unchanged": "INCONCLUSIVE",
    }


def analyze_run_order(run_order_path: Path, repo_root: Path) -> dict[str, Any]:
    """Validate and analyze one 24-capture Board A RX-LO run offline."""
    run_order_path = run_order_path.resolve()
    repo_root = repo_root.resolve()
    try:
        run_order_path.relative_to(repo_root)
    except ValueError as exc:
        raise ValueError("run-order file must be inside the repository root") from exc
    run_order = json.loads(run_order_path.read_text(encoding="utf-8"))
    if not isinstance(run_order, dict) or run_order.get("schema") != (
            "sdr8266-fixedtx-rxlo-source-control-run/1"):
        raise ValueError("unsupported rawburst run-order schema")
    captures = run_order.get("captures")
    if not isinstance(captures, list) or len(captures) != 24:
        raise ValueError("run-order must contain 24 captures")
    sequence = [row.get("sequence_index") for row in captures if isinstance(row, dict)]
    if sequence != list(range(1, 25)):
        raise ValueError("run-order must preserve capture sequence 1..24")
    summary_path = run_order_path.with_name("run-summary.json")
    if not summary_path.is_file():
        raise ValueError("complete-run summary is required next to run-order.json")
    run_summary = json.loads(summary_path.read_text(encoding="utf-8"))
    if (not isinstance(run_summary, dict)
            or run_summary.get("capture_count_completed") != 24
            or run_summary.get("capture_count_planned") != 24
            or run_summary.get("final_safe_off_verified") is not True
            or run_summary.get("source_on_events_completed") != 12):
        raise ValueError("run-summary does not confirm 24 captures and final source safe-off")
    analysis_path = run_order_path.with_name("analysis.json")
    if not analysis_path.is_file():
        raise ValueError("registered analysis.json is required next to run-order.json")
    registered_analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
    if (not isinstance(registered_analysis, dict)
            or registered_analysis.get("result") != "INCONCLUSIVE"
            or registered_analysis.get("experiment_screen_disposition") != "INCONCLUSIVE"):
        raise ValueError("registered RX-LO analysis must remain INCONCLUSIVE")

    fit_rows: list[dict[str, Any]] = []
    capture_evidence: list[dict[str, Any]] = []
    for entry in captures:
        if not isinstance(entry, dict):
            raise ValueError("run-order capture rows must be objects")
        if entry.get("result") != "PASS":
            raise ValueError("all source-run captures must have a PASS run-order result")
        payload_path = _inside_root(repo_root, entry.get("payload_file"))
        receipt_path = _inside_root(repo_root, entry.get("capture_receipt_file"))
        if _sha256(payload_path) != str(entry.get("payload_sha256", "")).upper():
            raise ValueError(f"run-order payload hash mismatch: {payload_path.name}")
        if _sha256(receipt_path) != str(entry.get("capture_receipt_sha256", "")).upper():
            raise ValueError(f"run-order capture receipt hash mismatch: {receipt_path.name}")
        iq, metadata = read_cap20(payload_path)
        capture_receipt = metadata["source_capture_receipt"]
        if capture_receipt.get("sample_count") != 2048 or iq.size != 2048:
            raise ValueError(f"capture is not a 2048-sample record: {payload_path.name}")
        if capture_receipt.get("receiver_pll_offset_units_requested") != entry.get(
                "receiver_pll_offset_units_requested"):
            raise ValueError(f"CAP20 receipt/run-order receiver offset mismatch: {payload_path.name}")
        if capture_receipt.get("source_pll_offset_units_requested") != entry.get(
                "source_pll_offset_units_requested"):
            raise ValueError(f"CAP20 receipt/run-order source offset mismatch: {payload_path.name}")
        if capture_receipt.get("source_off_control") is not (entry["condition"] == "source_off"):
            raise ValueError(f"CAP20 receipt/run-order source condition mismatch: {payload_path.name}")
        if capture_receipt.get("source_rf_stimulus_commanded_by_capture_host") is not (
                entry["condition"] == "source_on"):
            raise ValueError(f"CAP20 receipt/run-order stimulus marker mismatch: {payload_path.name}")
        if entry.get("relative_tx_to_rx_pll_offset_units_requested") != (
                entry.get("source_pll_offset_units_requested")
                - entry.get("receiver_pll_offset_units_requested")):
            raise ValueError(f"run-order relative-offset arithmetic failed: {payload_path.name}")
        for status_key, hash_key in (("source_status_preflight", "source_status_preflight_sha256"),
                                     ("source_status_postflight", "source_status_postflight_sha256")):
            status_path = _inside_root(repo_root, entry.get(status_key))
            _status_off(status_path, str(entry.get(hash_key, "")))
        fit = fit_complex_tone(iq, metadata["sample_rate_hz"])
        fraction = fit["fit"]["explained_fraction_of_centered_power"]
        frequency = fit["single_tone_model"]["frequency_cycles_per_sample"]
        minimum_frequency = fit["search"]["minimum_search_frequency_cycles_per_sample"]
        edge_limited = abs(abs(frequency) - minimum_frequency) <= 1.0e-7
        fit_rows.append({
            "pair_id": entry["pair_id"],
            "block": entry["block"],
            "condition": entry["condition"],
            "receiver_pll_offset_units_requested": entry[
                "receiver_pll_offset_units_requested"],
            "relative_tx_to_rx_pll_offset_units_requested": entry[
                "relative_tx_to_rx_pll_offset_units_requested"],
            "explained_fraction_of_centered_power": fraction,
            "frequency_cycles_per_sample": frequency,
            "frequency_search_edge_limited": edge_limited,
        })
        capture_evidence.append({
            "sequence_index": entry["sequence_index"],
            "pair_id": entry["pair_id"],
            "condition": entry["condition"],
            "payload_file": entry["payload_file"],
            "payload_sha256": _sha256(payload_path),
            "capture_receipt_file": entry["capture_receipt_file"],
            "capture_receipt_sha256": _sha256(receipt_path),
            "explained_fraction_of_centered_power": fraction,
            "frequency_cycles_per_sample": frequency,
            "minimum_search_frequency_cycles_per_sample": minimum_frequency,
            "frequency_search_edge_limited": edge_limited,
        })
    summary = summarize_pair_metrics(fit_rows)
    return {
        "schema": "sdr8266-rawburst-tonefit-paired-descriptive/1",
        "claim_class": "DESCRIPTIVE-POSTHOC-OFFLINE-DSP",
        "hardware_accessed": False,
        "result": "DESCRIPTIVE_POSTHOC",
        "registered_parent_result": "INCONCLUSIVE",
        "run_order_file": str(run_order_path.relative_to(repo_root)).replace("\\", "/"),
        "run_order_sha256": _sha256(run_order_path),
        "run_summary_sha256": _sha256(summary_path),
        "registered_analysis_file": str(analysis_path.relative_to(repo_root)).replace("\\", "/"),
        "registered_analysis_sha256": _sha256(analysis_path),
        "registered_analysis_disposition": registered_analysis["experiment_screen_disposition"],
        "implementation_sources": {
            path: _sha256(repo_root / path)
            for path in (
                "python/sdr8266/rawburst_replay.py",
                "python/sdr8266/rawburst_tonefit.py",
                "python/sdr8266/rawburst_tonefit_batch.py",
                "tools/analyze_rawburst_tonefit_batch.py",
            )
        },
        "captures": capture_evidence,
        "tonefit_method": {
            "implementation": "sdr8266.rawburst_tonefit.fit_complex_tone",
            "model": "complex single sinusoid plus fitted constant",
            "frequency_scale": "cycles/sample; 40 MS/s remains user-supplied and uncalibrated",
            "minimum_search_frequency_cycles_per_sample": 1.0 / 2048.0,
            "edge_limited_frequency_is_estimate_of_true_tone": False,
            "tone_fraction_is_detection_test": False,
        },
        "summary": summary,
        "limits": [
            "Post-hoc description; it does not alter the preregistered RX-LO INCONCLUSIVE outcome.",
            "Strongest-tone selection over many frequencies is biased upward in every record.",
            "Source-on/off labels are controlled conditions, not proof that the fitted tone is RF.",
            "CAP20 values are dimensionless codes; no absolute amplitude or sample-rate calibration exists.",
            "The 12 pairs share four blocks; pair counts are descriptive and are not independent replicates.",
        ],
    }

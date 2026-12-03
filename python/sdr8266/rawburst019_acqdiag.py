"""Offline sample-content diagnostics for RAW32 0.1.9 acquisition controls.

The analyzer keeps byte/receipt integrity, firmware-reported source state,
sample-content summaries, and RF/sample calibration as separate results. It
does not detect RF energy or establish that commanded source state caused a
sample response.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from .rawburst_replay import read_raw32

RUN_ORDER_SCHEMA = "sdr8266-rawburst019-acqdiag-run-order/1"
ANALYSIS_SCHEMA = "sdr8266-rawburst019-acqdiag-analysis/2"
EXPECTED_CAPTURES = 8
EXPECTED_SAMPLE_COUNT = 2048
EXPECTED_RX_OFFSETS = (0, 12)
SOURCE_MODES = {"bounded-active", "source-off"}
CONTROL_RMS_FLOOR = 0.001
MIN_ACTIVE_TO_OFF_RMS_RATIO = 3.0
MIN_OFFSET12_ACTIVE_COHERENCE = 0.8


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _resolve_input(path_value: str | Path, *, base_dir: Path) -> Path:
    path = Path(path_value)
    if path.is_absolute():
        return path.resolve()
    # Campaign run orders often store repository-relative paths. Temporary
    # synthetic fixtures and portable run orders instead use sibling paths.
    repository_path = Path(__file__).resolve().parents[2] / path
    if repository_path.is_file():
        return repository_path.resolve()
    return (base_dir / path).resolve()


def _required_hash(value: Any, label: str) -> str:
    if (not isinstance(value, str) or len(value) != 64 or
            any(char not in "0123456789abcdefABCDEF" for char in value)):
        raise ValueError(f"{label} must be a 64-character SHA-256 hex digest")
    return value.upper()


def _validate_run_order(captures: Any) -> list[dict[str, Any]]:
    if not isinstance(captures, list) or len(captures) != EXPECTED_CAPTURES:
        raise ValueError("acquisition diagnostic requires exactly eight capture rows")

    rows: list[dict[str, Any]] = []
    pair_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for sequence, raw in enumerate(captures, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f"capture row {sequence} must be an object")
        if raw.get("sequence") != sequence:
            raise ValueError("capture rows must have consecutive 1-based sequence values")
        pair_id = raw.get("pair_id")
        alias = raw.get("receiver_alias")
        offset = raw.get("receiver_pll_offset_units_requested")
        source_offset = raw.get("source_pll_offset_units_requested")
        mode = raw.get("source_mode")
        if not isinstance(pair_id, str) or not pair_id.strip():
            raise ValueError(f"capture row {sequence} requires a non-empty pair_id")
        if alias != "C":
            raise ValueError("the acquisition diagnostic is preregistered for Board C only")
        if (not isinstance(offset, int) or isinstance(offset, bool) or
                offset not in EXPECTED_RX_OFFSETS):
            raise ValueError("receiver offset must be requested 0 or +12 units")
        if (not isinstance(source_offset, int) or isinstance(source_offset, bool) or
                source_offset != 0):
            raise ValueError("source offset must remain requested 0 units")
        if mode not in SOURCE_MODES:
            raise ValueError("source_mode must be bounded-active or source-off")
        for key in ("payload_file", "payload_sha256", "capture_receipt_file",
                    "capture_receipt_sha256"):
            if key not in raw:
                raise ValueError(f"capture row {sequence} is missing {key}")
        row = dict(raw)
        rows.append(row)
        pair_rows[pair_id].append(row)

    if len(pair_rows) != 4:
        raise ValueError("the diagnostic requires four matched pairs")
    pairs_per_offset: dict[int, list[list[dict[str, Any]]]] = defaultdict(list)
    for pair_id, members in pair_rows.items():
        if len(members) != 2:
            raise ValueError(f"pair {pair_id} must contain exactly two captures")
        members.sort(key=lambda row: row["sequence"])
        if (members[1]["sequence"] != members[0]["sequence"] + 1 or
                members[0]["receiver_pll_offset_units_requested"] !=
                members[1]["receiver_pll_offset_units_requested"]):
            raise ValueError(f"pair {pair_id} must be adjacent and use one receiver offset")
        if {member["source_mode"] for member in members} != SOURCE_MODES:
            raise ValueError(f"pair {pair_id} must contain one active and one source-off capture")
        pairs_per_offset[members[0]["receiver_pll_offset_units_requested"]].append(members)

    if set(pairs_per_offset) != set(EXPECTED_RX_OFFSETS) or any(
            len(pairs_per_offset[offset]) != 2 for offset in EXPECTED_RX_OFFSETS):
        raise ValueError("each receiver offset must have exactly two matched pairs")
    for offset, pairs in pairs_per_offset.items():
        first_modes = [pair[0]["source_mode"] for pair in pairs]
        if set(first_modes) != SOURCE_MODES:
            raise ValueError(
                f"offset {offset} must balance active-first and source-off-first pairs")
    return rows


def _validate_expected_schedule(expected: Any,
                               captures: list[dict[str, Any]]) -> None:
    if not isinstance(expected, list) or len(expected) != EXPECTED_CAPTURES:
        raise ValueError("run order must retain the exact eight-row preregistered schedule")
    for sequence, (schedule_row, capture) in enumerate(zip(expected, captures), start=1):
        if not isinstance(schedule_row, dict):
            raise ValueError(f"expected schedule row {sequence} must be an object")
        matched = (
            schedule_row.get("sequence") == sequence and
            schedule_row.get("sequence") == capture["sequence"] and
            schedule_row.get("pair_id") == capture["pair_id"] and
            schedule_row.get("receiver_alias") == capture["receiver_alias"] == "C" and
            schedule_row.get("receiver_pll_offset_units") ==
                capture["receiver_pll_offset_units_requested"] and
            schedule_row.get("source_mode") == capture["source_mode"] and
            schedule_row.get("pair_order") == capture.get("pair_order") and
            schedule_row.get("block") == capture.get("block") and
            schedule_row.get("prefill") == capture.get("prefill") == "0x5AA"
        )
        if not matched:
            raise ValueError(
                f"capture row {sequence} differs from the frozen preregistered schedule")


def _capture_metrics(iq: np.ndarray) -> dict[str, Any]:
    values = np.asarray(iq, dtype=np.complex128)
    if (values.ndim != 1 or values.size != EXPECTED_SAMPLE_COUNT or
            not np.all(np.isfinite(values.real)) or
            not np.all(np.isfinite(values.imag))):
        raise ValueError("strict RAW32 replay returned an invalid diagnostic sample vector")

    # RAW32 stores signed A in I and signed B as negative Q, each in 10 bits.
    a_codes = np.rint(values.real * 512.0).astype(np.int16)
    b_codes = np.rint(-values.imag * 512.0).astype(np.int16)
    pairs = np.column_stack((a_codes, b_codes))
    unique_pairs = np.unique(pairs, axis=0)

    mean = complex(np.mean(values))
    centered = values - mean
    mean_removed_rms = float(np.sqrt(np.mean(np.abs(centered) ** 2)))
    left, right = centered[:-1], centered[1:]
    left_energy = float(np.vdot(left, left).real)
    right_energy = float(np.vdot(right, right).real)
    lag = np.vdot(left, right)
    denominator = math.sqrt(left_energy * right_energy)
    coherence = min(1.0, float(abs(lag) / denominator)) if denominator > 0.0 else 0.0
    phase_slope = (float(np.angle(lag) / (2.0 * math.pi))
                   if denominator > 0.0 and abs(lag) > 0.0 else None)

    return {
        "sample_count": int(values.size),
        "unique_signed_ab_pair_count": int(unique_pairs.shape[0]),
        "all_samples_same_signed_ab_pair": bool(unique_pairs.shape[0] == 1),
        "constant_signed_ab_pair": ([int(unique_pairs[0, 0]), int(unique_pairs[0, 1])]
                                     if unique_pairs.shape[0] == 1 else None),
        "signed_a_code_min": int(np.min(a_codes)),
        "signed_a_code_max": int(np.max(a_codes)),
        "signed_b_code_min": int(np.min(b_codes)),
        "signed_b_code_max": int(np.max(b_codes)),
        "normalized_complex_mean": {
            "real": float(mean.real),
            "imag": float(mean.imag),
            "magnitude": float(abs(mean)),
        },
        "mean_removed_rms_normalized_code_units": mean_removed_rms,
        "lag1_coherence": coherence,
        "phase_slope_cycles_per_sample": phase_slope,
        "phase_slope_available": phase_slope is not None,
        "low_ac_content_at_control_floor": mean_removed_rms <= CONTROL_RMS_FLOOR,
    }


def _resolve_pair_ratio(active: dict[str, Any], off: dict[str, Any]) -> dict[str, Any]:
    active_rms = active["metrics"]["mean_removed_rms_normalized_code_units"]
    off_rms = off["metrics"]["mean_removed_rms_normalized_code_units"]
    ratio = active_rms / off_rms if off_rms > CONTROL_RMS_FLOOR else None
    if ratio is None:
        result = "INCONCLUSIVE"
    else:
        result = "PASS" if ratio >= MIN_ACTIVE_TO_OFF_RMS_RATIO else "FAIL"
    return {
        "pair_id": active["pair_id"],
        "receiver_pll_offset_units_requested": active[
            "receiver_pll_offset_units_requested"],
        "active_mean_removed_rms_normalized_code_units": active_rms,
        "source_off_mean_removed_rms_normalized_code_units": off_rms,
        "control_rms_floor_normalized_code_units": CONTROL_RMS_FLOOR,
        "active_to_off_rms_ratio": ratio,
        "minimum_ratio": MIN_ACTIVE_TO_OFF_RMS_RATIO,
        "result": result,
        "scope": "commanded source-state code-domain AC RMS screen; not RF detection or calibrated amplitude",
    }


def _pair_screen(offset: int, pair_results: list[dict[str, Any]]) -> dict[str, Any]:
    if len(pair_results) != 2:
        raise ValueError(f"offset {offset} must have two matched-pair results")
    results = [row["result"] for row in pair_results]
    if "INCONCLUSIVE" in results:
        result = "INCONCLUSIVE"
    else:
        result = "PASS" if all(value == "PASS" for value in results) else "FAIL"
    return {
        "receiver_pll_offset_units_requested": offset,
        "matched_pair_count": len(pair_results),
        "required_pair_ratio_results": ["PASS", "PASS"],
        "result": result,
        "pairs": pair_results,
    }


def _offset12_active_consistency(captures: list[dict[str, Any]]) -> dict[str, Any]:
    active = [capture for capture in captures
              if capture["receiver_pll_offset_units_requested"] == 12 and
              capture["source_mode"] == "bounded-active"]
    if len(active) != 2:
        raise ValueError("+12 active-content screen requires exactly two active captures")
    rms_ok = all(row["metrics"]["mean_removed_rms_normalized_code_units"] >
                 CONTROL_RMS_FLOOR for row in active)
    coherence_ok = all(row["metrics"]["lag1_coherence"] >=
                       MIN_OFFSET12_ACTIVE_COHERENCE for row in active)
    slopes = [row["metrics"]["phase_slope_cycles_per_sample"] for row in active]
    slope_signs = [1 if slope is not None and slope > 0 else
                   -1 if slope is not None and slope < 0 else 0
                   for slope in slopes]
    slope_sign_ok = slope_signs[0] != 0 and slope_signs[0] == slope_signs[1]
    passed = rms_ok and coherence_ok and slope_sign_ok
    return {
        "receiver_pll_offset_units_requested": 12,
        "active_capture_count": len(active),
        "mean_removed_rms_above_floor": rms_ok,
        "minimum_lag1_coherence": min(row["metrics"]["lag1_coherence"] for row in active),
        "required_lag1_coherence": MIN_OFFSET12_ACTIVE_COHERENCE,
        "phase_slopes_cycles_per_sample": slopes,
        "phase_slope_signs_match_nonzero": slope_sign_ok,
        "result": "PASS" if passed else "FAIL",
        "scope": (
            "descriptive active-record consistency screen; +12 is an exploratory requested setting, "
            "not a validated positive control, and this screen does not gate paired or centered results"
        ),
    }


def analyze_run_order(
        run_order: Mapping[str, Any], *,
        run_order_path: str | Path | None = None) -> dict[str, Any]:
    """Strictly replay the eight scheduled RAW32 records, then report metrics.

    Each run-order capture row must contain: ``sequence``, ``pair_id``,
    ``receiver_alias`` (``C``), ``receiver_pll_offset_units_requested``
    (0 or 12), ``source_pll_offset_units_requested`` (0), ``source_mode``
    (``bounded-active`` or ``source-off``), ``payload_file``,
    ``payload_sha256``, ``capture_receipt_file``, and
    ``capture_receipt_sha256``. Each capture row also binds the planned C/B
    ports and USB identities. Pair members must be adjacent and pair order
    must be counterbalanced independently at each receiver offset.
    """
    if not isinstance(run_order, Mapping):
        raise ValueError("run order must be a JSON object")
    schema = run_order.get("schema")
    if schema != RUN_ORDER_SCHEMA:
        raise ValueError(f"unsupported acquisition diagnostic run-order schema: {schema!r}")
    rows = _validate_run_order(run_order.get("captures"))
    _validate_expected_schedule(run_order.get("expected_schedule"), rows)
    probes = run_order.get("protocol_safety_probes")
    rejection_raw = probes.get("wrong_nonce_and_expired_token") if isinstance(probes, Mapping) else None
    duplicate_raw = probes.get("duplicate_consumed_token") if isinstance(probes, Mapping) else None
    rejection_probe = rejection_raw if isinstance(rejection_raw, Mapping) else {}
    duplicate_probe = duplicate_raw if isinstance(duplicate_raw, Mapping) else {}
    if (run_order.get("result") != "PASS" or
            run_order.get("completed_sequence_count") != EXPECTED_CAPTURES or
            run_order.get("all_devices_radio_off_verified") is not True or
            run_order.get("failure") is not None or
            rejection_probe.get("result") != "PASS" or
            rejection_probe.get("valid_go_sent") is not False or
            duplicate_probe.get("result") != "PASS" or
            duplicate_probe.get("radio_off_verified") is not True or
            duplicate_probe.get("valid_go_sent") is not False):
        raise ValueError("analysis requires all eight rows, protocol safety probes, and final radio-off PASS")
    ports = run_order.get("ports")
    identities = run_order.get("usb_identity_sha256_by_alias")
    if (not isinstance(ports, Mapping) or set(ports) != set("ABC") or
            len({str(value).casefold() for value in ports.values()}) != 3 or
            not isinstance(identities, Mapping) or set(identities) != set("ABC") or
            any(not isinstance(value, str) or len(value) != 64 or
                any(char not in "0123456789abcdefABCDEF" for char in value)
                for value in identities.values()) or len(set(identities.values())) != 3):
        raise ValueError("run order must bind distinct A/B/C ports and USB identity fingerprints")
    for row in rows:
        if (row.get("receiver_port") != ports["C"] or
                row.get("receiver_usb_identity_sha256") != identities["C"] or
                row.get("source_alias") != "B" or
                row.get("source_port") != ports["B"] or
                row.get("source_usb_identity_sha256") != identities["B"]):
            raise ValueError("capture row device binding differs from the run-order A/B/C identity map")
    if run_order_path is not None:
        base_dir = Path(run_order_path).resolve().parent
    else:
        base_dir = Path.cwd()

    analyzed: list[dict[str, Any]] = []
    pair_members: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        payload_path = _resolve_input(row["payload_file"], base_dir=base_dir)
        sidecar_path = _resolve_input(row["capture_receipt_file"], base_dir=base_dir)
        expected_sidecar_path = Path(f"{payload_path}.capture.json").resolve()
        if sidecar_path != expected_sidecar_path:
            raise ValueError(
                f"capture row {row['sequence']} receipt path is not adjacent to its RAW32 payload")
        expected_payload_hash = _required_hash(
            row["payload_sha256"], f"capture row {row['sequence']} payload_sha256")
        expected_receipt_hash = _required_hash(
            row["capture_receipt_sha256"],
            f"capture row {row['sequence']} capture_receipt_sha256")
        if not payload_path.is_file() or _sha256(payload_path) != expected_payload_hash:
            raise ValueError(f"capture row {row['sequence']} payload hash differs from run order")
        if not sidecar_path.is_file() or _sha256(sidecar_path) != expected_receipt_hash:
            raise ValueError(f"capture row {row['sequence']} receipt hash differs from run order")

        # Do not derive or report content metrics until the canonical strict
        # replay validator has accepted payload, CRC, token, target, and state.
        iq, metadata = read_raw32(payload_path)
        receipt = metadata["source_capture_receipt"]
        offset = row["receiver_pll_offset_units_requested"]
        expected_source_off = row["source_mode"] == "source-off"
        device = receipt.get("device", {})
        if (receipt.get("sample_count") != EXPECTED_SAMPLE_COUNT or
                receipt.get("channel") != 1 or
                device.get("version") != "0.1.9" or
                device.get("cpu_mhz") != 80 or
                receipt.get("receiver_pll_offset_units_requested") != offset or
                receipt.get("source_pll_offset_units_requested") != 0 or
                receipt.get("source_off_control") is not expected_source_off):
            raise ValueError(
                f"capture row {row['sequence']} sidecar differs from its frozen profile/condition")
        if (receipt.get("capture_port_usb_identity_sha256") != identities["C"] or
                receipt.get("source_port_usb_identity_sha256") != identities["B"]):
            raise ValueError(
                f"capture row {row['sequence']} sidecar USB identities differ from run order")
        if (receipt.get("receiver_pll_offset_hardware_readback") is not False or
                (offset != 0 and receipt.get("receiver_pll_center_restore_issued") is not True)):
            raise ValueError(
                f"capture row {row['sequence']} lacks honest RX offset/center-restore telemetry")

        metrics = _capture_metrics(iq)
        result_row = {
            "sequence": row["sequence"],
            "pair_id": row["pair_id"],
            "receiver_alias": "C",
            "receiver_pll_offset_units_requested": offset,
            "source_pll_offset_units_requested": 0,
            "source_mode": row["source_mode"],
            "payload_file": Path(row["payload_file"]).as_posix(),
            "payload_sha256": expected_payload_hash,
            "capture_receipt_file": Path(row["capture_receipt_file"]).as_posix(),
            "capture_receipt_sha256": expected_receipt_hash,
            "strict_raw32_replay": "PASS",
            "source_state_validation": "PASS",
            "acquisition_integrity": "PASS",
            "metrics": metrics,
        }
        analyzed.append(result_row)
        pair_members[row["pair_id"]].append(result_row)

    pair_results_by_offset: dict[int, list[dict[str, Any]]] = {
        offset: [] for offset in EXPECTED_RX_OFFSETS
    }
    for members in pair_members.values():
        active = next(row for row in members if row["source_mode"] == "bounded-active")
        off = next(row for row in members if row["source_mode"] == "source-off")
        pair_results_by_offset[active["receiver_pll_offset_units_requested"]].append(
            _resolve_pair_ratio(active, off))
    for pair_list in pair_results_by_offset.values():
        pair_list.sort(key=lambda row: row["pair_id"])
    per_offset = {
        offset: _pair_screen(offset, pair_results_by_offset[offset])
        for offset in EXPECTED_RX_OFFSETS
    }
    offset12_consistency = _offset12_active_consistency(analyzed)
    centered_active = [row for row in analyzed
                       if row["receiver_pll_offset_units_requested"] == 0 and
                       row["source_mode"] == "bounded-active"]
    centered_low_ac_count = sum(
        row["metrics"]["low_ac_content_at_control_floor"] for row in centered_active)
    if centered_low_ac_count == len(centered_active):
        centered_content = "BOTH_CENTERED_ACTIVE_RECORDS_LOW_AC"
    elif centered_low_ac_count:
        centered_content = "MIXED_CENTERED_ACTIVE_CONTENT"
    else:
        centered_content = "CENTERED_ACTIVE_RECORDS_ABOVE_AC_FLOOR"

    if (per_offset[0]["result"] == "PASS" and
          per_offset[12]["result"] == "PASS"):
        disposition = "BOTH_OFFSETS_CODE_AC_SCREENS_PASS"
    elif per_offset[12]["result"] == "PASS" and per_offset[0]["result"] != "PASS":
        disposition = "OFFSET_SENSITIVE_CODE_AC_RESPONSE"
    elif per_offset[0]["result"] == "PASS" and per_offset[12]["result"] != "PASS":
        disposition = "CENTERED_CODE_AC_SCREEN_ONLY_PASS"
    elif any(result["result"] == "INCONCLUSIVE" for result in per_offset.values()):
        disposition = "NO_CODE_AC_SCREEN_PASS_CONTROL_RMS_INCONCLUSIVE"
    else:
        disposition = "NO_CODE_AC_SCREEN_PASS"

    return {
        "schema": ANALYSIS_SCHEMA,
        "analysis_result": "PASS",
        "diagnostic_disposition": disposition,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "run_order_schema": schema,
        "run_order_sha256": (
            _sha256(Path(run_order_path).resolve()) if run_order_path is not None else None),
        "capture_count": len(analyzed),
        "matched_pair_count": len(pair_members),
        "capture_replicates_are_not_independent_samples": True,
        "gates": {
            "acquisition_integrity": "PASS",
            "source_state_validation": "PASS",
            "execution_safe_off": "PASS",
            "content_quality": "DESCRIPTIVE; no minimum diversity is folded into transport integrity",
            "offset_plus_12_active_content_consistency_screen": offset12_consistency,
            "commanded_source_state_ac_rms_screen": {
                "offset_0": per_offset[0],
                "offset_plus_12": per_offset[12],
                "thresholds_are_screening_rules_not_significance_or_false_alarm_bounds": True,
            },
            "rf_output_calibration": "NOT-ASSESSED",
            "sample_clock_calibration": "NOT-ASSESSED",
        },
        "centered_active_content_summary": {
            "active_record_count": len(centered_active),
            "low_ac_record_count": centered_low_ac_count,
            "result": centered_content,
            "scope": "descriptive sample-code content only; a DC-like record is not evidence of no RF",
        },
        "captures": analyzed,
        "interpretation_limit": (
            "Results describe finite dimensionless signed A/B code content and association with "
            "the commanded source mode under firmware status checks. They do not detect RF, "
            "establish RF causation or emission, calibrate code amplitude, sample rate, frequency, "
            "or prove complex-I/Q semantics beyond the stored decode convention."
        ),
    }


def analyze_file(run_order_path: str | Path, output_path: str | Path) -> dict[str, Any]:
    """Load a run-order JSON, strictly analyze it, and write a new report."""
    source = Path(run_order_path).resolve()
    target = Path(output_path).resolve()
    if target.exists():
        raise FileExistsError(f"refusing to overwrite analysis report: {target}")
    run_order = json.loads(source.read_text(encoding="utf-8"))
    report = analyze_run_order(run_order, run_order_path=source)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")
    temporary.replace(target)
    return report

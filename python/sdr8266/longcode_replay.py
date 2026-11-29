"""Offline, hash-checked reanalysis of saved fixed-code physical captures."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from .codedpilot_qualification import (
    ACTIVE_BASELINE_MARGIN_MINIMUM,
    E4_ACTIVE_BASELINE_MARGIN_MINIMUM,
    E4_SIGNED_CORRELATION_MINIMUM,
)
from .formats import read_cf32
from .pilot import (
    FIXED_VECTOR_PILOT_CODE_BITS,
    FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
    FIXED_VECTOR_PILOT_START_SEARCH_S,
    analyze_complex_code_sequence,
    analyze_e4_code_sequence,
    analyze_iq_magnitude_code_sequence,
)


COMPLEX_ABSOLUTE_CORRELATION_MINIMUM = 0.80
COMPLEX_WINDOW_FRACTION = 0.40
E4_WINDOW_FRACTION = 0.60
E4_PERIOD_TOLERANCE = FIXED_VECTOR_PILOT_PERIOD_TOLERANCE


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _rooted_file(root: Path, parent: Path, name: Any) -> Path:
    if not isinstance(name, str) or not name or Path(name).name != name:
        raise ValueError("capture receipt artifact names must be plain filenames")
    path = (parent / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError("capture artifact resolves outside the repository root")
    if not path.is_file():
        raise ValueError(f"capture artifact is missing: {path.name}")
    return path


def _capture_analysis(root: Path, receipt_path: Path,
                      e4_period_tolerance: float,
                      iq_magnitude_envelope: bool = False) -> dict[str, Any]:
    receipt_path = receipt_path.resolve()
    if not receipt_path.is_relative_to(root) or not receipt_path.is_file():
        raise ValueError("capture receipt must exist inside the repository root")
    receipt_bytes = receipt_path.read_bytes()
    capture = json.loads(receipt_bytes.decode("utf-8"))
    if capture.get("result") != "PASS":
        raise ValueError(f"capture did not pass transport validation: {receipt_path.name}")
    frame_stats = capture.get("frame_stats") or {}
    if frame_stats.get("crc_errors") != 0 or frame_stats.get("sequence_gaps") != 0:
        raise ValueError(f"capture framing failed: {receipt_path.name}")

    parent = receipt_path.parent
    complex_path = _rooted_file(root, parent, capture.get("complex_file"))
    complex_sidecar = _rooted_file(root, parent, capture.get("metadata_file"))
    complex_bytes = complex_path.read_bytes()
    complex_sidecar_bytes = complex_sidecar.read_bytes()
    if capture.get("complex_sha256") != _sha256(complex_bytes):
        raise ValueError(f"CF32 hash mismatch: {complex_path.name}")
    if capture.get("metadata_sha256") != _sha256(complex_sidecar_bytes):
        raise ValueError(f"CF32 sidecar hash mismatch: {complex_sidecar.name}")
    iq, iq_metadata = read_cf32(complex_path)
    if iq_metadata.get("sample_count") != int(iq.size):
        raise ValueError(f"CF32 sample count mismatch: {complex_path.name}")

    wire_path = _rooted_file(root, parent, capture.get("raw_wire_file"))
    wire_bytes = wire_path.read_bytes()
    if capture.get("raw_wire_sha256") != _sha256(wire_bytes):
        raise ValueError(f"serial wire hash mismatch: {wire_path.name}")

    e4_link = capture.get("e4_series")
    if not isinstance(e4_link, dict):
        raise ValueError(f"paired E4 series is missing: {receipt_path.name}")
    e4_path = _rooted_file(root, parent, e4_link.get("raw_file"))
    e4_sidecar = _rooted_file(root, parent, e4_link.get("metadata_file"))
    e4_bytes = e4_path.read_bytes()
    e4_sidecar_bytes = e4_sidecar.read_bytes()
    if e4_link.get("raw_sha256") != _sha256(e4_bytes):
        raise ValueError(f"E4 raw hash mismatch: {e4_path.name}")
    if e4_link.get("metadata_sha256") != _sha256(e4_sidecar_bytes):
        raise ValueError(f"E4 sidecar hash mismatch: {e4_sidecar.name}")
    if len(e4_bytes) % 4:
        raise ValueError(f"E4 series is not whole little-endian u32 values: {e4_path.name}")
    e4_metadata = json.loads(e4_sidecar_bytes.decode("utf-8"))
    e4_values = np.frombuffer(e4_bytes, dtype="<u4").copy()
    e4_rate = float(e4_metadata.get("e4_sample_rate_hz_derived", 0.0))
    stride = int(e4_metadata.get("iq_sample_stride", 0))
    if (
        e4_metadata.get("format") != "SDR8266-E4U32-v1"
        or e4_metadata.get("endianness") != "little"
        or e4_metadata.get("raw_file") != e4_path.name
        or e4_metadata.get("paired_iq_file") != complex_path.name
        or e4_metadata.get("sample_count") != int(e4_values.size)
        or e4_metadata.get("raw_sha256") != _sha256(e4_bytes)
        or e4_link.get("sample_count") != int(e4_values.size)
        or e4_link.get("sample_stride") != stride
        or not math.isfinite(e4_rate)
        or e4_rate <= 0
        or not math.isclose(e4_rate * stride, float(iq_metadata["sample_rate_hz"]),
                            rel_tol=1e-6, abs_tol=1e-6)
    ):
        raise ValueError(f"E4 format, pairing, count, stride or cadence mismatch: {e4_path.name}")

    complex_fit = analyze_complex_code_sequence(
        iq,
        float(iq_metadata["sample_rate_hz"]),
        FIXED_VECTOR_PILOT_CODE_BITS,
        window_fraction=COMPLEX_WINDOW_FRACTION,
    )
    magnitude_fit = (analyze_iq_magnitude_code_sequence(
        iq,
        float(iq_metadata["sample_rate_hz"]),
        FIXED_VECTOR_PILOT_CODE_BITS,
        start_search_s=FIXED_VECTOR_PILOT_START_SEARCH_S,
        period_tolerance=FIXED_VECTOR_PILOT_PERIOD_TOLERANCE,
        window_fraction=COMPLEX_WINDOW_FRACTION,
    ) if iq_magnitude_envelope else None)
    e4_fit = analyze_e4_code_sequence(
        e4_values,
        e4_rate,
        FIXED_VECTOR_PILOT_CODE_BITS,
        start_search_s=FIXED_VECTOR_PILOT_START_SEARCH_S,
        period_tolerance=e4_period_tolerance,
        window_fraction=E4_WINDOW_FRACTION,
    )
    analysis = {
        "capture_receipt": receipt_path.relative_to(root).as_posix(),
        "capture_receipt_sha256": _sha256(receipt_bytes),
        "transport": {
            "result": capture["result"],
            "crc_errors": frame_stats.get("crc_errors"),
            "sequence_gaps": frame_stats.get("sequence_gaps"),
            "received_samples": capture.get("received_samples"),
            "requested_samples": capture.get("requested_samples"),
        },
        "receiver": {
            "device_alias": capture.get("device_alias"),
            "firmware": capture.get("firmware"),
            "sample_count": int(iq.size),
            "iq_sample_rate_hz": float(iq_metadata["sample_rate_hz"]),
            "iq_duration_s": float(iq.size / float(iq_metadata["sample_rate_hz"])),
            "e4_sample_count": int(e4_values.size),
            "e4_sample_rate_hz": e4_rate,
            "e4_duration_s": float(e4_values.size / e4_rate),
        },
        "artifacts": {
            "cf32": {"file": complex_path.relative_to(root).as_posix(),
                     "sha256": _sha256(complex_bytes)},
            "cf32_metadata": {"file": complex_sidecar.relative_to(root).as_posix(),
                              "sha256": _sha256(complex_sidecar_bytes)},
            "e4u32": {"file": e4_path.relative_to(root).as_posix(),
                      "sha256": _sha256(e4_bytes)},
            "e4u32_metadata": {"file": e4_sidecar.relative_to(root).as_posix(),
                                "sha256": _sha256(e4_sidecar_bytes)},
            "s26wire": {"file": wire_path.relative_to(root).as_posix(),
                        "sha256": _sha256(wire_bytes)},
        },
        "complex_iq_fit": {
            "absolute_correlation": float(complex_fit["absolute_correlation"]),
            "start_offset_s": float(complex_fit["start_offset_s"]),
            "observed_symbol_duration_s": float(complex_fit["observed_symbol_duration_s"]),
        },
        "e4_fit": {
            "signed_correlation": float(e4_fit["signed_correlation"]),
            "start_offset_s": float(e4_fit["start_offset_s"]),
            "observed_symbol_duration_s": float(e4_fit["observed_symbol_duration_s"]),
            "search_start_s": e4_fit["search_start_s"],
        },
    }
    if magnitude_fit is not None:
        analysis["low_if_iq_magnitude_envelope_fit"] = {
            "absolute_correlation": float(magnitude_fit["absolute_correlation"]),
            "start_offset_s": float(magnitude_fit["start_offset_s"]),
            "observed_symbol_duration_s": float(magnitude_fit["observed_symbol_duration_s"]),
            "search_start_s": magnitude_fit["search_start_s"],
            "metric_source": magnitude_fit["metric_source"],
        }
    return analysis


def replay_long_code_pilot(
    comparison_path: str | Path,
    repository_root: str | Path,
    *,
    e4_period_tolerance: float = E4_PERIOD_TOLERANCE,
) -> dict[str, Any]:
    """Recompute current detectors from saved paired physical capture receipts."""
    if (isinstance(e4_period_tolerance, bool)
            or not isinstance(e4_period_tolerance, (int, float))
            or not math.isfinite(e4_period_tolerance)
            or not 0 <= e4_period_tolerance <= 0.10):
        raise ValueError("e4_period_tolerance must be finite and in 0..0.10")
    root = Path(repository_root).resolve()
    comparison_path = Path(comparison_path).resolve()
    if not comparison_path.is_relative_to(root) or not comparison_path.is_file():
        raise ValueError("comparison receipt must exist inside the repository root")
    comparison_bytes = comparison_path.read_bytes()
    comparison = json.loads(comparison_bytes.decode("utf-8"))
    iq_magnitude_envelope = (
        comparison.get("receiver_sampling_method") == "low-if-iq-magnitude-envelope"
    )
    detector_name = (
        "low_if_iq_magnitude_envelope" if iq_magnitude_envelope else "complex_iq"
    )
    baseline_names = comparison.get("baseline_captures")
    active_names = comparison.get("active_captures")
    if (not isinstance(baseline_names, list) or not baseline_names
            or not isinstance(active_names, list) or len(active_names) != len(baseline_names)):
        raise ValueError("comparison receipt must contain matched baseline and active captures")
    baseline = [
        _capture_analysis(
            root, (root / name).resolve(), e4_period_tolerance,
            iq_magnitude_envelope=iq_magnitude_envelope,
        )
        for name in baseline_names
    ]
    active = [
        _capture_analysis(
            root, (root / name).resolve(), e4_period_tolerance,
            iq_magnitude_envelope=iq_magnitude_envelope,
        )
        for name in active_names
    ]
    receiver_ids = {
        (item["receiver"]["device_alias"],
         item["receiver"]["firmware"].get("firmware"),
         item["receiver"]["firmware"].get("version"))
        for item in baseline + active
    }
    if len(receiver_ids) != 1:
        raise ValueError("baseline and active captures must use one receiver identity")

    source_controls = comparison.get("source_controls") or []
    source_control_integrity = bool(source_controls) and all(
        item.get("completion_verified") is True and item.get("stop_verified") is True
        for item in source_controls
    )
    pairs = []
    for index, (base, on) in enumerate(zip(baseline, active), start=1):
        iq_fit_key = (
            "low_if_iq_magnitude_envelope_fit" if iq_magnitude_envelope else "complex_iq_fit"
        )
        iq_active = on[iq_fit_key]["absolute_correlation"]
        iq_baseline = base[iq_fit_key]["absolute_correlation"]
        e4_active = on["e4_fit"]["signed_correlation"]
        e4_baseline = base["e4_fit"]["signed_correlation"]
        iq_margin = iq_active - iq_baseline
        e4_margin = e4_active - e4_baseline
        detector_result = {
            "active_absolute_correlation": iq_active,
            "baseline_absolute_correlation": iq_baseline,
            "active_minus_baseline": iq_margin,
            "detected": (
                iq_active >= COMPLEX_ABSOLUTE_CORRELATION_MINIMUM
                and iq_margin >= ACTIVE_BASELINE_MARGIN_MINIMUM
            ),
        }
        pair = {
            "pair": index,
            "baseline_capture": base["capture_receipt"],
            "active_capture": on["capture_receipt"],
            detector_name: detector_result,
        }
        e4_result = {
                "active_signed_correlation": e4_active,
                "baseline_signed_correlation": e4_baseline,
                "active_minus_baseline": e4_margin,
                "detected": (
                    e4_active >= E4_SIGNED_CORRELATION_MINIMUM
                    and e4_margin >= E4_ACTIVE_BASELINE_MARGIN_MINIMUM
                ),
            }
        pair["e4_raw_register_diagnostic" if iq_magnitude_envelope else "e4_raw_register"] = e4_result
        pairs.append(pair)

    detector_pass = all(row[detector_name]["detected"] for row in pairs)
    e4_pass = (not iq_magnitude_envelope
               and all(row["e4_raw_register"]["detected"] for row in pairs))
    integrity_pass = all(
        item["transport"]["crc_errors"] == 0
        and item["transport"]["sequence_gaps"] == 0
        for item in baseline + active
    )
    return {
        "schema": "SDR8266-LONG-CODE-PILOT-REPLAY-v1",
        "claim_class": "NATIVE-EXECUTED",
        "source_data_claim_class": "PHYSICAL",
        "hardware_accessed": False,
        "created_utc": None,
        "original_comparison": comparison_path.relative_to(root).as_posix(),
        "original_comparison_sha256": _sha256(comparison_bytes),
        "original_physical_result": comparison.get("result"),
        "fixed_code_bits": FIXED_VECTOR_PILOT_CODE_BITS,
        "criteria": {
            "all_pairs_required": True,
            detector_name: {
                "absolute_correlation_minimum": COMPLEX_ABSOLUTE_CORRELATION_MINIMUM,
                "active_minus_baseline_minimum": ACTIVE_BASELINE_MARGIN_MINIMUM,
                "window_fraction": COMPLEX_WINDOW_FRACTION,
                "start_search_s": ([0.0, FIXED_VECTOR_PILOT_START_SEARCH_S]
                                    if iq_magnitude_envelope else [0.0, 0.020]),
                "metric_source": ("complex-IQ magnitude envelope"
                                  if iq_magnitude_envelope else "complex I/Q"),
            },
            **({} if iq_magnitude_envelope else {"e4_raw_register": {
                "signed_correlation_minimum": E4_SIGNED_CORRELATION_MINIMUM,
                "active_minus_baseline_minimum": E4_ACTIVE_BASELINE_MARGIN_MINIMUM,
                "window_fraction": E4_WINDOW_FRACTION,
                "period_tolerance_fraction": e4_period_tolerance,
                "start_search_s": [0.0, FIXED_VECTOR_PILOT_START_SEARCH_S],
                "polarity": "mark-high-positive",
            }}),
        },
        "baseline_captures": baseline,
        "active_captures": active,
        "capture_integrity": "PASS" if integrity_pass else "FAIL",
        "source_control_integrity": "PASS" if source_control_integrity else "INCONCLUSIVE",
        "pair_results": pairs,
        "fixed_code_detection_by_metric": {
            detector_name: "PASS" if detector_pass else "INCONCLUSIVE",
            "e4_raw_register": (
                "NOT_RUN" if iq_magnitude_envelope else
                "PASS" if e4_pass else "INCONCLUSIVE"
            ),
        },
        "result": "PASS" if integrity_pass and source_control_integrity
        and (detector_pass or e4_pass) else "INCONCLUSIVE",
        "limitations": [
            "This replays saved physical estimator data and does not perform a new acquisition or RF test.",
            ("Low-IF E4 data are hash-checked for transport and reported only as a diagnostic; the physical decision uses the I/Q magnitude envelope."
             if iq_magnitude_envelope else
             "The E4 detector is screened only against seeded synthetic controls and E4 is undocumented and uncalibrated."),
            "No arbitrary payload decoding, RF power, sensitivity, spectrum, EIRP, or compliance measurement is performed.",
        ],
    }

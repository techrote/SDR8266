"""Offline paired CF32/IQ_EST and E4 analysis for fixed ASK captures."""

from __future__ import annotations

import hashlib
import json
import math
import statistics
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from .ask import byte_bits, decode_ask_frame, get_ask_frame_profile
from .askreplay import replay_ask_capture
from .formats import read_cf32


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _display_path(path: Path) -> str:
    """Use repository-relative evidence paths in receipts when possible."""
    resolved = path.resolve()
    repo_root = Path(__file__).resolve().parents[2]
    try:
        return resolved.relative_to(repo_root).as_posix()
    except ValueError:
        return resolved.as_posix()


def _binary_bit_array(bits: Iterable[int], minimum: int = 1) -> np.ndarray:
    values = np.asarray(tuple(bits))
    numeric = np.issubdtype(values.dtype, np.number) or np.issubdtype(values.dtype, np.bool_)
    if (values.ndim != 1 or values.size < minimum or not numeric
            or np.issubdtype(values.dtype, np.complexfloating)
            or not np.isfinite(values).all()
            or np.any((values != 0) & (values != 1))):
        raise ValueError("bits must be a finite one-dimensional binary sequence")
    return values.astype(np.uint8, copy=False)


def _neighbor(capture_path: Path, name: Any, digest: Any, description: str) -> Path:
    if not isinstance(name, str) or Path(name).name != name:
        raise ValueError(f"{description} must be a filename beside its capture receipt")
    if not isinstance(digest, str) or len(digest) != 64:
        raise ValueError(f"{description} SHA-256 is missing or malformed")
    path = capture_path.parent / name
    if _sha256(path) != digest.lower():
        raise ValueError(f"{description} SHA-256 does not match its capture receipt")
    return path


def _load_capture(path: str | Path, profile_id: int) -> dict[str, Any]:
    receipt_path = Path(path).resolve()
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt.get("claim_class") != "PHYSICAL":
        raise ValueError("paired IQ/E4 analysis requires physical capture receipts")

    # The established replay validates the capture, CF32 samples and E4 files.
    replay = replay_ask_capture(receipt_path, expected_profile_id=profile_id)
    if replay["capture_integrity"] != "PASS" or replay["hardware_accessed"] is not False:
        raise ValueError("offline hash-checked capture replay did not pass")

    measurements = receipt.get("measurements", {})
    sample_count = int(receipt.get("requested_samples", -1))
    if (sample_count < 64 or receipt.get("received_samples") != sample_count
            or measurements.get("sample_count") != sample_count):
        raise ValueError("capture sample counts are incomplete or inconsistent")

    metadata_path = _neighbor(
        receipt_path, receipt.get("metadata_file"), receipt.get("metadata_sha256"),
        "CF32 metadata",
    )
    wire_path = _neighbor(
        receipt_path, receipt.get("raw_wire_file"), receipt.get("raw_wire_sha256"),
        "raw UART capture",
    )
    cf32_path = _neighbor(
        receipt_path, receipt.get("complex_file"), receipt.get("complex_sha256"),
        "CF32 input",
    )
    e4_info = receipt.get("e4_series")
    if not isinstance(e4_info, dict):
        raise ValueError("paired E4 series metadata is missing")
    e4_path = _neighbor(
        receipt_path, e4_info.get("raw_file"), e4_info.get("raw_sha256"), "E4 input",
    )
    e4_metadata_path = _neighbor(
        receipt_path, e4_info.get("metadata_file"), e4_info.get("metadata_sha256"),
        "E4 metadata",
    )

    iq, iq_metadata = read_cf32(cf32_path)
    cf32_metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if (iq.size != sample_count or cf32_metadata.get("sample_count") != sample_count
            or cf32_metadata.get("sample_rate_hz") != iq_metadata.get("sample_rate_hz")):
        raise ValueError("CF32 sample count or metadata do not match the physical receipt")
    observed_rate = measurements.get("sample_rate_hz_observed_median")
    sample_rate_hz = float(iq_metadata["sample_rate_hz"])
    if (not isinstance(observed_rate, (int, float))
            or not math.isclose(sample_rate_hz, float(observed_rate), rel_tol=1e-9)):
        raise ValueError("CF32 sample rate disagrees with the physical cadence measurement")

    e4 = np.fromfile(e4_path, dtype="<u4")
    e4_metadata = json.loads(e4_metadata_path.read_text(encoding="utf-8"))
    stride = int(e4_info.get("sample_stride", -1))
    e4_rate = float(e4_info.get("sample_rate_hz_derived", 0.0))
    expected_e4_count = (sample_count + stride - 1) // stride if stride > 0 else -1
    if (stride != 4 or e4.size != expected_e4_count
            or e4.size != int(e4_info.get("sample_count", -1))
            or e4_metadata.get("iq_sample_stride") != stride
            or not math.isclose(sample_rate_hz / e4_rate, stride, rel_tol=1e-6)):
        raise ValueError("CF32/E4 counts, stride or measured cadences are inconsistent")

    return {
        "path": receipt_path,
        "receipt": receipt,
        "replay": replay,
        "iq": iq,
        "e4": e4.astype(np.float64),
        "sample_rate_hz": sample_rate_hz,
        "e4_rate_hz": e4_rate,
        "e4_stride": stride,
        "hashes": {
            "capture_receipt_sha256": _sha256(receipt_path),
            "cf32_sha256": _sha256(cf32_path),
            "cf32_metadata_sha256": _sha256(metadata_path),
            "e4_sha256": _sha256(e4_path),
            "e4_metadata_sha256": _sha256(e4_metadata_path),
            "raw_wire_sha256": _sha256(wire_path),
        },
    }


def _pearson(left: np.ndarray, right: np.ndarray) -> float | None:
    if left.size != right.size or left.size < 3:
        return None
    a = left.astype(np.float64, copy=False)
    b = right.astype(np.float64, copy=False)
    a = a - np.mean(a)
    b = b - np.mean(b)
    denominator = float(np.sqrt(np.dot(a, a) * np.dot(b, b)))
    if not math.isfinite(denominator) or denominator <= 0:
        return None
    return float(np.dot(a, b) / denominator)


def lag_correlation(left: Iterable[float], right: Iterable[float],
                    max_lag: int) -> dict[str, float | int | None]:
    """Return zero-lag and max-absolute Pearson correlation; positive lag means right is delayed."""
    a = np.asarray(tuple(left), dtype=np.float64).reshape(-1)
    b = np.asarray(tuple(right), dtype=np.float64).reshape(-1)
    if a.size != b.size or a.size < 3:
        raise ValueError("correlation inputs must have equal length of at least three")
    if max_lag < 0 or max_lag >= a.size - 2:
        raise ValueError("max_lag must be non-negative and leave at least three samples")
    zero = _pearson(a, b)
    candidates: list[tuple[float, int]] = []
    for lag in range(-max_lag, max_lag + 1):
        if lag < 0:
            corr = _pearson(a[-lag:], b[:lag])
        elif lag > 0:
            corr = _pearson(a[:-lag], b[lag:])
        else:
            corr = zero
        if corr is not None:
            candidates.append((corr, lag))
    if not candidates:
        return {"zero_lag_pearson": zero, "best_pearson": None, "best_lag_samples": None}
    best, best_lag = max(candidates, key=lambda item: (abs(item[0]), -abs(item[1])))
    return {
        "zero_lag_pearson": zero,
        "best_pearson": float(best),
        "best_lag_samples": int(best_lag),
    }


def symbol_level_separation(values: Iterable[float], sample_rate_hz: float,
                            frame_start_s: float, symbol_duration_s: float,
                            bits: Iterable[int], inner_fraction: float = 0.5) -> dict[str, Any]:
    """Measure known-bit interior levels; this is descriptive, not a decoder."""
    samples = np.asarray(tuple(values), dtype=np.float64).reshape(-1)
    bit_values = _binary_bit_array(bits)
    if (samples.size < 3 or not np.isfinite(samples).all() or bit_values.size == 0
            or np.any(bit_values > 1) or not math.isfinite(sample_rate_hz)
            or sample_rate_hz <= 0 or not math.isfinite(frame_start_s)
            or frame_start_s < 0 or not math.isfinite(symbol_duration_s)
            or symbol_duration_s <= 0 or not 0 < inner_fraction <= 1):
        raise ValueError("finite samples, valid bits, rate, timing and interior fraction are required")

    margin = (1.0 - inner_fraction) / 2.0
    levels = np.empty(bit_values.size, dtype=np.float64)
    for index in range(bit_values.size):
        start_s = frame_start_s + (index + margin) * symbol_duration_s
        end_s = frame_start_s + (index + 1.0 - margin) * symbol_duration_s
        first = max(0, int(math.floor(start_s * sample_rate_hz)))
        last = min(samples.size, int(math.ceil(end_s * sample_rate_hz)))
        if last - first < 1:
            raise ValueError("symbol aperture contains no samples")
        if start_s < 0 or end_s * sample_rate_hz > samples.size:
            raise ValueError("complete frame does not fit inside the supplied samples")
        levels[index] = float(np.median(samples[first:last]))

    marks = levels[bit_values == 1]
    spaces = levels[bit_values == 0]
    mark_median = float(np.median(marks))
    space_median = float(np.median(spaces))
    mark_mean = float(np.mean(marks))
    space_mean = float(np.mean(spaces))
    mark_variance = float(np.var(marks, ddof=1)) if marks.size > 1 else 0.0
    space_variance = float(np.var(spaces, ddof=1)) if spaces.size > 1 else 0.0
    pooled = math.sqrt((mark_variance + space_variance) / 2.0)
    threshold = (mark_median + space_median) / 2.0
    classified = levels > threshold
    return {
        "mark_symbol_count": int(marks.size),
        "space_symbol_count": int(spaces.size),
        "mark_median": mark_median,
        "space_median": space_median,
        "mark_mean": mark_mean,
        "space_mean": space_mean,
        "mark_minus_space_median": mark_median - space_median,
        "mark_to_space_median_ratio": (
            mark_median / space_median if abs(space_median) > 1e-30 else None
        ),
        "pooled_standard_deviation": pooled,
        "d_prime_in_sample": (mark_mean - space_mean) / pooled if pooled > 0 else None,
        "threshold_in_sample": threshold,
        "classification_accuracy_in_sample": float(np.mean(classified == bit_values)),
        "aperture_fraction": float(inner_fraction),
        "sampled_symbol_levels": levels.tolist(),
        "scope": "Post-hoc known-bit window statistic; it is not an independent frame decode.",
    }


def _feature_stats(values: np.ndarray) -> dict[str, float]:
    return {
        "mean": float(np.mean(values)),
        "median": float(np.median(values)),
        "p95": float(np.percentile(values, 95)),
        "standard_deviation": float(np.std(values)),
    }


def estimator_spectrum(samples: Iterable[complex] | np.ndarray,
                       sample_rate_hz: float,
                       symbol_rate_hz: float | None = None) -> dict[str, Any]:
    """Describe a finite estimator-output sequence with a Hann periodogram.

    The frequency axis is tied to the measured output-record cadence. For IQ_EST
    data it describes variation in the estimator sequence, not RF bandwidth.
    """
    try:
        values = np.asarray(samples if isinstance(samples, np.ndarray) else tuple(samples))
    except TypeError as exc:
        raise ValueError("spectrum samples must be a finite one-dimensional sequence") from exc
    if (values.ndim != 1 or values.size < 16
            or not np.issubdtype(values.dtype, np.number)
            or np.issubdtype(values.dtype, np.bool_)
            or not np.isfinite(values).all()
            or not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0):
        raise ValueError("spectrum requires at least 16 finite samples and a positive rate")
    if symbol_rate_hz is not None and (
            not math.isfinite(symbol_rate_hz) or symbol_rate_hz <= 0):
        raise ValueError("symbol_rate_hz must be positive and finite when supplied")

    complex_input = np.iscomplexobj(values)
    x = values.astype(np.complex128 if complex_input else np.float64, copy=False)
    n = int(x.size)
    mean = np.mean(x)
    centered = x - mean
    window = np.hanning(n)
    window_sum = float(np.sum(window))
    window_power = float(np.dot(window, window))
    # Remove the window-weighted residual too, so the DC bin is exactly excluded
    # from the AC periodogram while the unweighted sample mean remains reported.
    centered = centered - np.sum(centered * window) / window_sum
    transform = np.fft.fftshift(np.fft.fft(centered * window))
    psd = np.square(np.abs(transform)) / (sample_rate_hz * window_power)
    frequencies = np.fft.fftshift(np.fft.fftfreq(n, d=1.0 / sample_rate_hz))
    bin_width = sample_rate_hz / n
    integrated_power = float(np.sum(psd) * bin_width)
    non_dc = frequencies != 0.0
    if np.any(non_dc) and np.max(psd[non_dc]) > 0.0:
        peak_index = int(np.argmax(np.where(non_dc, psd, -np.inf)))
        peak_frequency = float(frequencies[peak_index])
        peak_psd = float(psd[peak_index])
    else:
        peak_frequency = None
        peak_psd = None

    bands: dict[str, Any] = {}
    nyquist = sample_rate_hz / 2.0
    if symbol_rate_hz is not None:
        edges = (0.0, min(symbol_rate_hz, nyquist),
                 min(4.0 * symbol_rate_hz, nyquist), nyquist)
        labels = ("below_1_symbol_rate", "1_to_4_symbol_rates",
                  "4_symbol_rates_to_nyquist")
        absolute_frequency = np.abs(frequencies)
        for index, label in enumerate(labels):
            lower, upper = edges[index], edges[index + 1]
            selected = ((absolute_frequency >= lower)
                        & ((absolute_frequency < upper) if index < 2
                           else (absolute_frequency <= upper)))
            power = float(np.sum(psd[selected]) * bin_width)
            bands[label] = {
                "lower_hz": lower,
                "upper_hz": upper,
                "integrated_power": power,
                "fraction_of_ac_periodogram_power": (
                    power / integrated_power if integrated_power > 0 else None
                ),
            }

    mean_record: dict[str, float] | float
    if complex_input:
        mean_record = {"i": float(np.real(mean)), "q": float(np.imag(mean))}
    else:
        mean_record = float(mean)
    return {
        "sample_count": n,
        "sample_rate_hz": float(sample_rate_hz),
        "frequency_resolution_hz": float(bin_width),
        "window": "symmetric Hann",
        "spectrum_type": "two-sided periodogram; sample mean removed",
        "sample_mean": mean_record,
        "power_units": "input sample units squared",
        "psd_units": "input sample units squared per estimator-output hertz",
        "mean_power_including_dc": float(np.mean(np.abs(x) ** 2)),
        "mean_removed_power": float(np.mean(np.abs(x - mean) ** 2)),
        "periodogram_integrated_power": integrated_power,
        "peak_non_dc_frequency_hz": peak_frequency,
        "peak_non_dc_psd_per_hz": peak_psd,
        "symbol_rate_reference_hz": symbol_rate_hz,
        "symbol_rate_bands": bands,
    }


def _symbol_complex_medians(samples: np.ndarray, sample_rate_hz: float,
                            frame_start_s: float, symbol_duration_s: float,
                            bits: np.ndarray, inner_fraction: float = 0.5) -> np.ndarray:
    if (samples.ndim != 1 or samples.size < 3 or not np.isfinite(samples).all()
            or not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0
            or not math.isfinite(frame_start_s) or frame_start_s < 0
            or not math.isfinite(symbol_duration_s) or symbol_duration_s <= 0
            or not 0 < inner_fraction <= 1):
        raise ValueError("complex samples, rate and timing must be finite and positive")
    margin = (1.0 - inner_fraction) / 2.0
    levels = np.empty(bits.size, dtype=np.complex128)
    for index in range(bits.size):
        start_s = frame_start_s + (index + margin) * symbol_duration_s
        end_s = frame_start_s + (index + 1.0 - margin) * symbol_duration_s
        first = max(0, int(math.floor(start_s * sample_rate_hz)))
        last = min(samples.size, int(math.ceil(end_s * sample_rate_hz)))
        if end_s * sample_rate_hz > samples.size or last - first < 1:
            raise ValueError("complete frame does not fit inside the supplied complex samples")
        levels[index] = complex(
            float(np.median(samples[first:last].real)),
            float(np.median(samples[first:last].imag)),
        )
    return levels


def _known_symbol_separation(levels: np.ndarray, bits: np.ndarray,
                              threshold: float | None = None) -> dict[str, Any]:
    values = np.asarray(levels, dtype=np.float64).reshape(-1)
    if (values.size != bits.size or values.size < 2 or not np.isfinite(values).all()
            or np.any(bits > 1) or not np.any(bits == 0) or not np.any(bits == 1)):
        raise ValueError("finite symbol values must match the known binary sequence")
    marks = values[bits == 1]
    spaces = values[bits == 0]
    mark_median = float(np.median(marks))
    space_median = float(np.median(spaces))
    mark_mean = float(np.mean(marks))
    space_mean = float(np.mean(spaces))
    mark_variance = float(np.var(marks, ddof=1)) if marks.size > 1 else 0.0
    space_variance = float(np.var(spaces, ddof=1)) if spaces.size > 1 else 0.0
    pooled = math.sqrt((mark_variance + space_variance) / 2.0)
    decision = ((mark_median + space_median) / 2.0 if threshold is None else float(threshold))
    return {
        "mark_median": mark_median,
        "space_median": space_median,
        "mark_mean": mark_mean,
        "space_mean": space_mean,
        "mark_minus_space_median": mark_median - space_median,
        "pooled_standard_deviation": pooled,
        "d_prime_in_sample": (mark_mean - space_mean) / pooled if pooled > 0 else None,
        "threshold": decision,
        "classification_accuracy_in_sample": float(np.mean((values > decision) == bits)),
        "sampled_symbol_levels": values.tolist(),
    }


def complex_vector_separation(active_iq: np.ndarray, radio_off_iq: np.ndarray,
                              active_rate_hz: float, radio_off_rate_hz: float,
                              frame_start_s: float, symbol_duration_s: float,
                              bits: Iterable[int]) -> dict[str, Any]:
    """Fit and measure an in-sample complex ASK direction using known active bits."""
    active = np.asarray(active_iq, dtype=np.complex128).reshape(-1)
    radio_off = np.asarray(radio_off_iq, dtype=np.complex128).reshape(-1)
    bit_values = _binary_bit_array(bits, minimum=2)
    if (not np.isfinite(active.real).all() or not np.isfinite(active.imag).all()
            or not np.isfinite(radio_off.real).all() or not np.isfinite(radio_off.imag).all()
            or not np.any(bit_values == 0) or not np.any(bit_values == 1)):
        raise ValueError("finite active/off complex samples and known binary bits are required")
    dc = complex(float(np.mean(radio_off.real)), float(np.mean(radio_off.imag)))
    active_levels = _symbol_complex_medians(
        active - dc, active_rate_hz, frame_start_s, symbol_duration_s, bit_values,
    )
    off_levels = _symbol_complex_medians(
        radio_off - dc, radio_off_rate_hz, frame_start_s, symbol_duration_s, bit_values,
    )
    mark_centroid = complex(np.mean(active_levels[bit_values == 1]))
    space_centroid = complex(np.mean(active_levels[bit_values == 0]))
    delta = mark_centroid - space_centroid
    magnitude = abs(delta)
    if magnitude <= 1e-30:
        return {
            "result": "INCONCLUSIVE",
            "reason": "active mark and space centroids are indistinguishable",
            "radio_off_mean_removed": {"i": dc.real, "q": dc.imag},
        }
    unit = delta / magnitude
    active_projection = np.real(active_levels * np.conj(unit))
    off_projection = np.real(off_levels * np.conj(unit))
    active_stats = _known_symbol_separation(active_projection, bit_values)
    off_stats = _known_symbol_separation(off_projection, bit_values, active_stats["threshold"])
    return {
        "result": "EXPLORATORY",
        "timing_source": "independent E4 timing estimate",
        "direction_source": "known active-frame bit labels; in-sample phase fit",
        "radio_off_mean_removed": {"i": dc.real, "q": dc.imag},
        "mark_centroid_after_off_mean_removal": {
            "i": mark_centroid.real, "q": mark_centroid.imag,
        },
        "space_centroid_after_off_mean_removal": {
            "i": space_centroid.real, "q": space_centroid.imag,
        },
        "mark_minus_space_vector": {
            "i": delta.real,
            "q": delta.imag,
            "magnitude": magnitude,
            "phase_degrees": float(np.angle(delta, deg=True)),
        },
        "active_projection": active_stats,
        "radio_off_projection_same_frame_timing": off_stats,
        "scope": "The phase and threshold are fitted from these known active bits; this is not a receiver or held-out decoder result.",
    }


def analyze_iq_e4_pair(active_capture: str | Path, baseline_capture: str | Path,
                       expected_profile_id: int) -> dict[str, Any]:
    """Verify and compare one physical active/off pair without accessing hardware."""
    expected_frame = get_ask_frame_profile(expected_profile_id)
    active = _load_capture(active_capture, expected_profile_id)
    baseline = _load_capture(baseline_capture, expected_profile_id)
    active_receipt = active["receipt"]
    baseline_receipt = baseline["receipt"]
    for key in ("channel", "window_k", "sample_decimation", "requested_samples",
                "receiver_gain_profile_requested"):
        if active_receipt.get(key) != baseline_receipt.get(key):
            raise ValueError(f"active/off pair differs in {key}")
    if (active_receipt.get("firmware", {}).get("version")
            != baseline_receipt.get("firmware", {}).get("version")):
        raise ValueError("active/off pair uses different receiver firmware")
    if (active_receipt.get("iq_estimator_mode")
            != baseline_receipt.get("iq_estimator_mode")):
        raise ValueError("active/off pair uses different IQ_EST modes")
    tx_config = active_receipt.get("transmission_control", {}).get("configuration", {})
    if tx_config.get("frame_profile_id") != expected_profile_id:
        raise ValueError("active frame metadata does not match expected profile")

    iq_on = active["iq"]
    iq_off = baseline["iq"]
    e4_on = active["e4"]
    e4_off = baseline["e4"]
    stride = active["e4_stride"]
    if baseline["e4_stride"] != stride:
        raise ValueError("active/off E4 stride differs")

    baseline_dc_mean = complex(float(np.mean(iq_off.real)), float(np.mean(iq_off.imag)))
    baseline_dc_median = complex(float(np.median(iq_off.real)), float(np.median(iq_off.imag)))
    iq_features = {
        "magnitude": (np.abs(iq_on), np.abs(iq_off)),
        "magnitude_after_baseline_mean_removal": (
            np.abs(iq_on - baseline_dc_mean), np.abs(iq_off - baseline_dc_mean),
        ),
        "magnitude_after_baseline_median_removal": (
            np.abs(iq_on - baseline_dc_median), np.abs(iq_off - baseline_dc_median),
        ),
        "power_after_baseline_mean_removal": (
            np.abs(iq_on - baseline_dc_mean) ** 2,
            np.abs(iq_off - baseline_dc_mean) ** 2,
        ),
    }
    correlations: dict[str, Any] = {}
    for name, (on_values, off_values) in iq_features.items():
        correlations[name] = {
            "active": lag_correlation(on_values[::stride][:e4_on.size], e4_on, min(8, e4_on.size // 4)),
            "radio_off": lag_correlation(off_values[::stride][:e4_off.size], e4_off, min(8, e4_off.size // 4)),
            "alignment": "E4 index n is paired with IQ_EST output index n*4 by the firmware capture format",
        }

    active_e4_decode = active["replay"]["all_decodes"].get("e4_raw_register", {})
    frame_timing: dict[str, Any] | None = None
    symbol_metrics: dict[str, Any] | None = None
    if (isinstance(active_e4_decode.get("sync_start_sample"), int)
            or isinstance(active_e4_decode.get("sync_start_sample"), float)):
        period_e4 = float(active_e4_decode["period_samples"])
        sync_start_e4 = float(active_e4_decode["sync_start_sample"])
        frame_start_s = (sync_start_e4 - 8.0 * period_e4) / active["e4_rate_hz"]
        symbol_duration_s = period_e4 / active["e4_rate_hz"]
        frame_timing = {
            "reference_metric": "independent E4 replay timing search",
            "reference_decode_result": active_e4_decode.get("result"),
            "frame_start_s": frame_start_s,
            "symbol_duration_s": symbol_duration_s,
            "symbol_rate_bps": 1.0 / symbol_duration_s,
            "period_samples_e4": period_e4,
            "period_samples_cf32": period_e4 * stride,
            "timing_is_crc_valid": bool(active_e4_decode.get("crc_valid")),
        }
        frame_bits = [bit for octet in expected_frame for bit in byte_bits(octet)]
        feature_values: dict[str, tuple[np.ndarray, np.ndarray, float, float]] = {
            "e4_raw_u32": (e4_on, e4_off, active["e4_rate_hz"], baseline["e4_rate_hz"]),
            "cf32_magnitude": (
                np.abs(iq_on), np.abs(iq_off),
                active["sample_rate_hz"], baseline["sample_rate_hz"],
            ),
            "cf32_magnitude_after_baseline_mean_removal": (
                iq_features["magnitude_after_baseline_mean_removal"][0],
                iq_features["magnitude_after_baseline_mean_removal"][1],
                active["sample_rate_hz"], baseline["sample_rate_hz"],
            ),
        }
        symbol_metrics = {}
        for name, (on_values, off_values, on_rate, off_rate) in feature_values.items():
            try:
                symbol_metrics[name] = {
                    "active": symbol_level_separation(
                        on_values, on_rate, frame_start_s, symbol_duration_s, frame_bits,
                    ),
                    "radio_off_same_capture_time": symbol_level_separation(
                        off_values, off_rate, frame_start_s, symbol_duration_s, frame_bits,
                    ),
                }
            except ValueError as exc:
                symbol_metrics[name] = {"result": "INCONCLUSIVE", "reason": str(exc)}
        try:
            symbol_metrics["complex_vector_in_sample"] = complex_vector_separation(
                iq_on, iq_off, active["sample_rate_hz"], baseline["sample_rate_hz"],
                frame_start_s, symbol_duration_s, frame_bits,
            )
        except ValueError as exc:
            symbol_metrics["complex_vector_in_sample"] = {
                "result": "INCONCLUSIVE", "reason": str(exc),
            }

    corrected_decodes = {}
    for name, dc in (("paired_off_mean_removed", baseline_dc_mean),
                     ("paired_off_median_removed", baseline_dc_median)):
        decoded = decode_ask_frame(iq_on - dc, active["sample_rate_hz"], expected_frame)
        corrected_decodes[name] = {
            "result": decoded["result"],
            "frame_detected": decoded.get("frame_detected"),
            "crc_valid": decoded.get("crc_valid"),
            "decoded_bytes": decoded.get("decoded_bytes"),
            "reason": decoded.get("reason"),
        }

    i_codes = np.rint(iq_on.real * 32768.0)
    q_codes = np.rint(iq_on.imag * 32768.0)
    symbol_rate_reference = (
        frame_timing["symbol_rate_bps"] if frame_timing is not None else None
    )
    active_spectra = {
        "cf32_complex_iqest": estimator_spectrum(
            iq_on, active["sample_rate_hz"], symbol_rate_reference,
        ),
        "cf32_magnitude_envelope": estimator_spectrum(
            np.abs(iq_on), active["sample_rate_hz"], symbol_rate_reference,
        ),
        "cf32_magnitude_after_baseline_mean_removal": estimator_spectrum(
            iq_features["magnitude_after_baseline_mean_removal"][0],
            active["sample_rate_hz"], symbol_rate_reference,
        ),
        "e4_raw_statistic": estimator_spectrum(
            e4_on, active["e4_rate_hz"], symbol_rate_reference,
        ),
    }
    baseline_spectra = {
        "cf32_complex_iqest": estimator_spectrum(
            iq_off, baseline["sample_rate_hz"], symbol_rate_reference,
        ),
        "cf32_magnitude_envelope": estimator_spectrum(
            np.abs(iq_off), baseline["sample_rate_hz"], symbol_rate_reference,
        ),
        "cf32_magnitude_after_baseline_mean_removal": estimator_spectrum(
            iq_features["magnitude_after_baseline_mean_removal"][1],
            baseline["sample_rate_hz"], symbol_rate_reference,
        ),
        "e4_raw_statistic": estimator_spectrum(
            e4_off, baseline["e4_rate_hz"], symbol_rate_reference,
        ),
    }
    spectral_power_ratios: dict[str, Any] = {}
    for name, active_spectrum in active_spectra.items():
        off_spectrum = baseline_spectra[name]
        active_power = active_spectrum["periodogram_integrated_power"]
        off_power = off_spectrum["periodogram_integrated_power"]
        ratio: dict[str, float | None] = {
            "periodogram_integrated_power": (
                active_power / off_power if off_power > 0 else None
            ),
        }
        for band_name, active_band in active_spectrum["symbol_rate_bands"].items():
            off_band_power = off_spectrum["symbol_rate_bands"][band_name]["integrated_power"]
            ratio[band_name] = (
                active_band["integrated_power"] / off_band_power
                if off_band_power > 0 else None
            )
        spectral_power_ratios[name] = ratio
    input_hashes = {"active": active["hashes"], "radio_off": baseline["hashes"]}
    return {
        "schema": "sdr8266-ask-iq-e4-pair-analysis-v1",
        "claim_class": "OFFLINE-ANALYSIS",
        "hardware_accessed": False,
        "result": "PASS" if (
            active["replay"]["capture_integrity"] == "PASS"
            and baseline["replay"]["capture_integrity"] == "PASS"
        ) else "FAIL",
        "expected_profile_id": expected_profile_id,
        "expected_frame_hex": expected_frame.hex(),
        "gain_profile": active_receipt.get("receiver_gain_profile_requested"),
        "iq_estimator_mode": active_receipt.get("iq_estimator_mode"),
        "channel": active_receipt.get("channel"),
        "window_k": active_receipt.get("window_k"),
        "sample_decimation": active_receipt.get("sample_decimation"),
        "sample_counts": {"cf32": int(iq_on.size), "e4": int(e4_on.size), "e4_stride": stride},
        "sample_rates_hz": {
            "cf32_active": active["sample_rate_hz"],
            "cf32_radio_off": baseline["sample_rate_hz"],
            "e4_active": active["e4_rate_hz"],
            "e4_radio_off": baseline["e4_rate_hz"],
            "active_cf32_to_e4_ratio": active["sample_rate_hz"] / active["e4_rate_hz"],
            "radio_off_cf32_to_e4_ratio": baseline["sample_rate_hz"] / baseline["e4_rate_hz"],
        },
        "active_replay": {
            "capture_integrity": active["replay"]["capture_integrity"],
            "frame_decoding": active["replay"]["fixed_frame_decoding"],
            "selected_metric": active["replay"]["selected_metric"],
            "cf32_magnitude_result": active["replay"]["all_decodes"].get("complex_iq_magnitude", {}).get("result"),
            "e4_result": active_e4_decode.get("result"),
        },
        "radio_off_replay": {
            "capture_integrity": baseline["replay"]["capture_integrity"],
            "frame_decoding": baseline["replay"]["fixed_frame_decoding"],
            "selected_metric": baseline["replay"]["selected_metric"],
            "cf32_magnitude_result": baseline["replay"]["all_decodes"].get("complex_iq_magnitude", {}).get("result"),
            "e4_result": baseline["replay"]["all_decodes"].get("e4_raw_register", {}).get("result"),
        },
        "dc_estimate_from_paired_radio_off_capture": {
            "mean_i": baseline_dc_mean.real,
            "mean_q": baseline_dc_mean.imag,
            "median_i": baseline_dc_median.real,
            "median_q": baseline_dc_median.imag,
            "scale": "dimensionless CF32 estimator coordinates, not RF volts",
        },
        "active_cf32_statistics": {
            "i": _feature_stats(iq_on.real),
            "q": _feature_stats(iq_on.imag),
            "magnitude": _feature_stats(np.abs(iq_on)),
            "quantization": {
                "i_unique_codes": int(np.unique(i_codes).size),
                "q_unique_codes": int(np.unique(q_codes).size),
                "i_code_min": int(np.min(i_codes)),
                "i_code_max": int(np.max(i_codes)),
                "q_code_min": int(np.min(q_codes)),
                "q_code_max": int(np.max(q_codes)),
                "max_fractional_code_error": float(max(
                    np.max(np.abs(iq_on.real * 32768.0 - i_codes)),
                    np.max(np.abs(iq_on.imag * 32768.0 - q_codes)),
                )),
                "source_scale": "signed i16 estimator code divided by 32768",
            },
        },
        "active_e4_statistics": _feature_stats(e4_on),
        "radio_off_iq_e4_pearson": correlations,
        "e4_timing_reference": frame_timing,
        "known_symbol_level_separation": symbol_metrics,
        "cf32_decoder_after_paired_off_dc_removal": corrected_decodes,
        "spectral_characterization": {
            "frequency_axis_basis": (
                "Measured estimator-output cadence. CF32 spectral offsets describe the "
                "windowed IQ_EST sequence, not RF carrier offset, raw ADC spectrum or "
                "receiver bandwidth. E4 is a separate raw-register statistic stream."
            ),
            "window_and_estimator": (
                "Full-capture symmetric-Hann two-sided periodogram with sample mean removed."
            ),
            "symbol_rate_reference_hz": symbol_rate_reference,
            "active": active_spectra,
            "radio_off_same_capture_length": baseline_spectra,
            "active_to_radio_off_power_ratios": spectral_power_ratios,
            "scope": (
                "Finite capture sequence description only; no calibrated RF PSD, "
                "occupied bandwidth, sensitivity or emissions claim."
            ),
        },
        "inputs": {
            "active_capture": _display_path(active["path"]),
            "radio_off_capture": _display_path(baseline["path"]),
            "sha256": input_hashes,
        },
        "limitations": [
            "CF32 contains windowed complex IQ_EST means, not raw ADC FIFO samples.",
            "E4 is a separate raw estimator register statistic and is not calibrated RF power.",
            "Symbol-level values use the independent E4 timing estimate and known test bits; they are in-sample descriptive statistics, not a decoder or held-out validation.",
            "Paired radio-off mean/median subtraction is a simple exploratory DC estimate, not a complete receiver calibration.",
            "No absolute carrier, RF amplitude, sensitivity, occupied bandwidth, EIRP or compliance claim is made.",
        ],
    }


def analyze_link_receipt(link_receipt_path: str | Path) -> dict[str, Any]:
    """Analyze paired captures in either physical ASK aggregate receipt form."""
    link_path = Path(link_receipt_path).resolve()
    link = json.loads(link_path.read_text(encoding="utf-8"))
    if link.get("claim_class") != "PHYSICAL":
        raise ValueError("link analysis requires a PHYSICAL aggregate receipt")
    comparisons = link.get("comparisons")
    repo_root = Path(__file__).resolve().parents[2]
    pair_specs: list[tuple[str | None, Path, Path, int, Path | None]] = []
    if isinstance(comparisons, list) and comparisons:
        for comparison in comparisons:
            receipt_name = comparison.get("receipt_file")
            if not isinstance(receipt_name, str):
                raise ValueError("comparison is missing its ASK pair receipt")
            pair_path = (repo_root / receipt_name).resolve()
            if pair_path.parent != link_path.parent:
                raise ValueError("ASK pair receipt must remain inside the evidence directory")
            pair = json.loads(pair_path.read_text(encoding="utf-8"))
            active = pair.get("active_captures", [])
            baseline = pair.get("baseline_captures", [])
            if len(active) != 1 or len(baseline) != 1:
                raise ValueError("each comparison must contain exactly one matched pair")
            active_path = (repo_root / active[0]).resolve()
            baseline_path = (repo_root / baseline[0]).resolve()
            if active_path.parent != pair_path.parent or baseline_path.parent != pair_path.parent:
                raise ValueError("ASK captures must remain beside their pair receipt")
            profile_id = pair.get("frame_profile_id")
            pair_specs.append((comparison.get("label"), active_path, baseline_path,
                               profile_id, pair_path))
    else:
        # Physical tx-ask-link receipts store capture arrays directly and have no
        # intermediate one-pair receipt or `comparisons` collection.
        active = link.get("active_captures")
        baseline = link.get("baseline_captures")
        if (not isinstance(active, list) or not isinstance(baseline, list)
                or not active or len(active) != len(baseline)):
            raise ValueError("link receipt has no matched active/baseline captures")
        profile_id = link.get("frame_profile_id")
        for index, (active_name, baseline_name) in enumerate(zip(active, baseline), start=1):
            if not isinstance(active_name, str) or not isinstance(baseline_name, str):
                raise ValueError("link captures must be relative receipt filenames")
            active_path = (repo_root / active_name).resolve()
            baseline_path = (repo_root / baseline_name).resolve()
            if active_path.parent != link_path.parent or baseline_path.parent != link_path.parent:
                raise ValueError("link captures must remain beside the aggregate receipt")
            pair_specs.append((f"capture-pair-{index}", active_path,
                               baseline_path, profile_id, None))

    pairs = []
    for label, active_path, baseline_path, profile_id, pair_path in pair_specs:
        analyzed = analyze_iq_e4_pair(active_path, baseline_path, profile_id)
        analyzed["comparison_label"] = label
        if pair_path is not None:
            analyzed["pair_receipt"] = _display_path(pair_path)
            analyzed["pair_receipt_sha256"] = _sha256(pair_path)
        pairs.append(analyzed)

    all_integrity = all(pair["result"] == "PASS" for pair in pairs)
    e4_passes = sum(pair["active_replay"]["e4_result"] == "PASS" for pair in pairs)
    cf32_passes = sum(pair["active_replay"]["cf32_magnitude_result"] == "PASS" for pair in pairs)
    dc_corrected_passes = sum(
        any(value["result"] == "PASS" and value["crc_valid"] is True
            for value in pair["cf32_decoder_after_paired_off_dc_removal"].values())
        for pair in pairs
    )
    return {
        "schema": "sdr8266-ask-iq-e4-link-analysis-v1",
        "claim_class": "OFFLINE-ANALYSIS",
        "hardware_accessed": False,
        "result": "PASS" if all_integrity else "FAIL",
        "link_receipt": _display_path(link_path),
        "link_receipt_sha256": _sha256(link_path),
        "pair_count": len(pairs),
        "capture_integrity": "PASS" if all_integrity else "FAIL",
        "analysis_disposition": {
            "e4_crc_valid_frames": f"{e4_passes}/{len(pairs)}",
            "cf32_magnitude_crc_valid_frames": f"{cf32_passes}/{len(pairs)}",
            "cf32_after_paired_off_dc_removal_crc_valid_frames": (
                f"{dc_corrected_passes}/{len(pairs)}"
            ),
            "meaning_of_result": "PASS means inputs were hash-checked and analysis completed; it does not denote CF32 frame recovery.",
        },
        "pairs": pairs,
        "scope": "Hash-checked offline analysis of paired ESP8266 windowed CF32/IQ_EST and E4 estimator captures.",
    }


def compare_estimator_mode_analyses(
        mode0_analyses: Iterable[dict[str, Any]],
        mode1_analyses: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    """Summarize matched ASK analyses from IQ_EST modes 0 and 1."""
    def collect(analyses: Iterable[dict[str, Any]], expected_mode: int) -> list[dict[str, Any]]:
        observations: list[dict[str, Any]] = []
        for analysis in analyses:
            if (analysis.get("result") != "PASS"
                    or analysis.get("capture_integrity") != "PASS"
                    or analysis.get("hardware_accessed") is not False):
                raise ValueError("mode comparison requires passed offline analyses")
            pairs = analysis.get("pairs")
            if not isinstance(pairs, list) or not pairs or analysis.get("pair_count") != len(pairs):
                raise ValueError("analysis pair count is missing or inconsistent")
            for pair in pairs:
                if pair.get("result") != "PASS":
                    raise ValueError("each mode comparison pair must pass capture integrity")
                observed_mode = pair.get("iq_estimator_mode")
                if expected_mode == 1 and observed_mode != 1:
                    raise ValueError("mode-1 analysis is missing its estimator-mode identity")
                if expected_mode == 0 and observed_mode not in (None, 0):
                    raise ValueError("mode-0 analysis reports a different estimator mode")
                try:
                    level = pair["known_symbol_level_separation"]["cf32_magnitude"]["active"]
                    periodogram_ratio = pair["spectral_characterization"][
                        "active_to_radio_off_power_ratios"]["cf32_complex_iqest"][
                            "periodogram_integrated_power"]
                    rates = pair["sample_rates_hz"]
                    timing = pair["e4_timing_reference"]
                    active = pair["active_replay"]
                    values = {
                        "cf32_known_bit_d_prime": level["d_prime_in_sample"],
                        "cf32_known_bit_accuracy": level["classification_accuracy_in_sample"],
                        "cf32_mark_to_space_median_ratio": level[
                            "mark_to_space_median_ratio"],
                        "cf32_active_to_radio_off_periodogram_ratio": periodogram_ratio,
                        "cf32_sample_rate_hz": rates["cf32_active"],
                        "e4_sample_rate_hz": rates["e4_active"],
                        "e4_derived_symbol_rate_hz": timing["symbol_rate_bps"],
                    }
                except (KeyError, TypeError) as exc:
                    raise ValueError("analysis is missing a required comparison metric") from exc
                if any(not isinstance(value, (int, float)) or not math.isfinite(value)
                       for value in values.values()):
                    raise ValueError("mode comparison metrics must be finite numbers")
                observations.append({
                    "expected_profile_id": pair.get("expected_profile_id"),
                    "expected_frame_hex": pair.get("expected_frame_hex"),
                    "channel": pair.get("channel"),
                    "gain_profile": pair.get("gain_profile"),
                    "window_k": pair.get("window_k"),
                    "sample_decimation": pair.get("sample_decimation"),
                    "sample_counts": pair.get("sample_counts"),
                    "active_e4_crc_valid": active.get("e4_result") == "PASS",
                    "active_cf32_magnitude_crc_valid": (
                        active.get("cf32_magnitude_result") == "PASS"
                    ),
                    **values,
                })
        if not observations:
            raise ValueError("each estimator mode needs at least one capture pair")
        return observations

    mode0 = collect(mode0_analyses, 0)
    mode1 = collect(mode1_analyses, 1)
    config_keys = (
        "expected_profile_id", "expected_frame_hex", "channel", "gain_profile",
        "window_k", "sample_decimation", "sample_counts",
    )
    reference_config = {key: mode0[0][key] for key in config_keys}
    if any(any(observation[key] != reference_config[key] for key in config_keys)
           for observation in mode0 + mode1):
        raise ValueError("mode observations do not share identical capture settings")

    def summarize(observations: list[dict[str, Any]]) -> dict[str, Any]:
        def stats(field: str) -> dict[str, float]:
            values = [float(item[field]) for item in observations]
            return {
                "mean": statistics.fmean(values),
                "median": statistics.median(values),
                "minimum": min(values),
                "maximum": max(values),
            }

        return {
            "capture_pair_count": len(observations),
            "e4_crc_valid_frames": sum(item["active_e4_crc_valid"] for item in observations),
            "cf32_magnitude_crc_valid_frames": sum(
                item["active_cf32_magnitude_crc_valid"] for item in observations
            ),
            "posthoc_cf32_known_bit_d_prime": stats("cf32_known_bit_d_prime"),
            "posthoc_cf32_known_bit_accuracy": stats("cf32_known_bit_accuracy"),
            "posthoc_cf32_mark_to_space_median_ratio": stats(
                "cf32_mark_to_space_median_ratio"),
            "cf32_active_to_radio_off_periodogram_ratio": stats(
                "cf32_active_to_radio_off_periodogram_ratio"),
            "cf32_sample_rate_hz": stats("cf32_sample_rate_hz"),
            "e4_sample_rate_hz": stats("e4_sample_rate_hz"),
            "e4_derived_symbol_rate_hz": stats("e4_derived_symbol_rate_hz"),
            "observations": observations,
        }

    summary0 = summarize(mode0)
    summary1 = summarize(mode1)
    return {
        "schema": "sdr8266-iq-estimator-mode-comparison-v1",
        "claim_class": "OFFLINE-ANALYSIS",
        "hardware_accessed": False,
        "result": "PASS",
        "capture_configuration": reference_config,
        "mode_0": summary0,
        "mode_1": summary1,
        "mode_1_minus_mode_0": {
            "posthoc_cf32_known_bit_d_prime_mean": (
                summary1["posthoc_cf32_known_bit_d_prime"]["mean"]
                - summary0["posthoc_cf32_known_bit_d_prime"]["mean"]
            ),
            "posthoc_cf32_known_bit_accuracy_mean": (
                summary1["posthoc_cf32_known_bit_accuracy"]["mean"]
                - summary0["posthoc_cf32_known_bit_accuracy"]["mean"]
            ),
            "cf32_magnitude_crc_valid_frames": (
                f"{summary1['cf32_magnitude_crc_valid_frames']}/"
                f"{summary1['capture_pair_count']} vs "
                f"{summary0['cf32_magnitude_crc_valid_frames']}/"
                f"{summary0['capture_pair_count']}"
            ),
            "interpretation": (
                "INCONCLUSIVE for a mode-1 receiver-quality benefit. The post-hoc known-bit "
                "statistics use E4-derived timing and are not held-out decodes or calibrated SNR."
            ),
        },
        "scope": (
            "Matched finite captures of the owned fixed ASK source on channel 1 / 2412 MHz. "
            "Active/off periodogram ratios are not RF SNR or received power; estimator-sequence "
            "spectra do not describe RF carrier offset or bandwidth."
        ),
    }

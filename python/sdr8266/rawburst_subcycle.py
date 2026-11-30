"""Descriptive DC/trend/sub-cycle model comparison for finite CAP20 records.

All frequencies are cycles per stored sample.  This module does not interpret
the user-supplied replay rate as a measured ADC or RF sample clock.
"""

from __future__ import annotations

import cmath
import math
from typing import Any, Sequence

import numpy as np


PROFILE_GRID_POINTS = 1025
CV_FOLDS = 4
SCALAR_GRID_STRIDE = 8


def _validate(iq: np.ndarray, grid_points: int, cv_folds: int) -> np.ndarray:
    values = np.asarray(iq, dtype=np.complex128)
    if values.ndim != 1 or values.size < 32:
        raise ValueError("sub-cycle fit requires a one-dimensional record of at least 32 samples")
    if not np.all(np.isfinite(values.real)) or not np.all(np.isfinite(values.imag)):
        raise ValueError("sub-cycle fit input contains non-finite values")
    if (isinstance(grid_points, bool) or not isinstance(grid_points, int) or
            grid_points < 33 or grid_points % 2 == 0):
        raise ValueError("profile grid_points must be an odd integer of at least 33")
    if isinstance(cv_folds, bool) or not isinstance(cv_folds, int) or cv_folds < 2:
        raise ValueError("cv_folds must be an integer of at least 2")
    if values.size % cv_folds:
        raise ValueError("sample count must divide evenly into contiguous CV folds")
    centered = values - np.mean(values)
    if float(np.vdot(centered, centered).real) <= np.finfo(np.float64).tiny:
        raise ValueError("sub-cycle fit requires nonzero finite AC sample energy")
    return values


def _profile_rss(values: np.ndarray, indices: np.ndarray,
                 frequencies: np.ndarray) -> np.ndarray:
    """Vectorized RSS for DC plus a complex sinusoid at each fixed frequency."""
    observed = values[indices]
    mean_observed = np.mean(observed)
    centered_observed = observed - mean_observed
    base = float(np.vdot(centered_observed, centered_observed).real)
    scores = np.zeros(frequencies.size, dtype=np.float64)
    samples = indices.astype(np.float64)
    denominator_floor = np.finfo(np.float64).eps * max(1, indices.size)
    chunk_size = 128
    for first in range(0, frequencies.size, chunk_size):
        last = min(frequencies.size, first + chunk_size)
        tone = np.exp(2j * np.pi * frequencies[first:last, None] * samples[None, :])
        tone_mean = np.mean(tone, axis=1)
        centered_tone = tone - tone_mean[:, None]
        denominator = np.sum(np.abs(centered_tone) ** 2, axis=1)
        numerator = centered_tone.conj() @ centered_observed
        valid = denominator > denominator_floor
        explained = np.zeros(last - first, dtype=np.float64)
        explained[valid] = np.abs(numerator[valid]) ** 2 / denominator[valid]
        scores[first:last] = np.maximum(0.0, base - explained)
    return scores


def _linear_fit(values: np.ndarray, train: np.ndarray,
                predict: np.ndarray, count: int) -> np.ndarray:
    """Fit a complex intercept and slope on a record-wide normalized axis."""
    coordinate = (np.arange(count, dtype=np.float64) - (count - 1) / 2.0) / count
    x = coordinate[train]
    y = values[train]
    x_mean = float(np.mean(x))
    y_mean = complex(np.mean(y))
    x_centered = x - x_mean
    denominator = float(np.dot(x_centered, x_centered))
    slope = (np.vdot(x_centered, y - y_mean) / denominator
             if denominator > np.finfo(np.float64).tiny else 0j)
    intercept = y_mean - slope * x_mean
    return intercept + slope * coordinate[predict]


def _tone_fit(values: np.ndarray, train: np.ndarray, predict: np.ndarray,
              frequency: float) -> np.ndarray:
    """Fit DC and a complex exponential using training samples only."""
    y = values[train]
    mean_y = complex(np.mean(y))
    tone_train = np.exp(2j * np.pi * frequency * train.astype(np.float64))
    mean_tone = complex(np.mean(tone_train))
    centered_tone = tone_train - mean_tone
    denominator = float(np.vdot(centered_tone, centered_tone).real)
    floor = np.finfo(np.float64).eps * max(1, train.size)
    if denominator <= floor:
        return np.full(predict.size, mean_y, dtype=np.complex128)
    coefficient = np.vdot(centered_tone, y - mean_y) / denominator
    intercept = mean_y - coefficient * mean_tone
    tone_predict = np.exp(2j * np.pi * frequency * predict.astype(np.float64))
    return intercept + coefficient * tone_predict


def _profile_condition(values: np.ndarray, frequency: float) -> dict[str, Any]:
    count = values.size
    tone = np.exp(2j * np.pi * frequency * np.arange(count, dtype=np.float64))
    correlation = float(abs(np.mean(tone)))
    remainder = max(0.0, 1.0 - correlation)
    if remainder <= 64.0 * np.finfo(np.float64).eps:
        condition_number: float | None = None
        status = "rank-deficient-or-numerically-singular-with-DC"
    else:
        # The condition number of the two-column Gram matrix [1, exp(jwn)].
        condition_number = (1.0 + correlation) / remainder
        status = "finite; larger values indicate stronger DC/tone confounding"
    return {
        "absolute_mean_of_unit_tone": correlation,
        "dc_tone_gram_condition_number": condition_number,
        "condition_status": status,
    }


def _standard_library_profile(values: Sequence[complex],
                              frequencies: Sequence[float]) -> list[float]:
    """Independent scalar implementation used to check selected NumPy grid points.

    This implementation deliberately uses only the Python standard library and
    explicit scalar loops; it does not call the vectorized fitting routines.
    """
    count = len(values)
    mean_value = sum(values) / count
    centered = [complex(value) - mean_value for value in values]
    base = sum(value.real * value.real + value.imag * value.imag for value in centered)
    result: list[float] = []
    floor = math.ulp(1.0) * max(1, count)
    for frequency in frequencies:
        tones = [cmath.exp(2j * math.pi * float(frequency) * index)
                 for index in range(count)]
        mean_tone = sum(tones) / count
        numerator = 0j
        denominator = 0.0
        for tone_value, observed in zip(tones, centered):
            delta = tone_value - mean_tone
            numerator += delta.conjugate() * observed
            denominator += delta.real * delta.real + delta.imag * delta.imag
        explained = (abs(numerator) ** 2 / denominator
                     if denominator > floor else 0.0)
        result.append(max(0.0, base - explained) / base if base > 0.0 else 0.0)
    return result


def fit_subcycle_components(iq: np.ndarray, *,
                            grid_points: int = PROFILE_GRID_POINTS,
                            cv_folds: int = CV_FOLDS,
                            scalar_grid_stride: int = SCALAR_GRID_STRIDE
                            ) -> dict[str, Any]:
    """Compare DC, linear trend, and DC-plus-tone on a signed ±1/N profile.

    The objective curve is retained in full.  Contiguous CV blocks are fixed
    equal-width segments; each held-out segment is predicted from the other
    samples without refitting on the held-out values.
    """
    values = _validate(iq, grid_points, cv_folds)
    if (isinstance(scalar_grid_stride, bool) or not isinstance(scalar_grid_stride, int)
            or scalar_grid_stride < 1):
        raise ValueError("scalar_grid_stride must be a positive integer")

    count = int(values.size)
    all_indices = np.arange(count, dtype=np.int64)
    frequencies = np.linspace(-1.0 / count, 1.0 / count, grid_points,
                               dtype=np.float64)
    centered = values - np.mean(values)
    ac_energy = float(np.vdot(centered, centered).real)
    dc_rss = ac_energy

    coordinate = (all_indices.astype(np.float64) - (count - 1) / 2.0) / count
    coordinate_centered = coordinate - np.mean(coordinate)
    line_denominator = float(np.dot(coordinate_centered, coordinate_centered))
    line_slope = np.vdot(coordinate_centered, centered) / line_denominator
    line_rss = max(0.0, ac_energy - float(abs(np.vdot(coordinate_centered, centered)) ** 2 /
                                               line_denominator))

    profile_rss = _profile_rss(values, all_indices, frequencies)
    best_index = int(np.argmin(profile_rss))
    best_frequency = float(frequencies[best_index])
    tone_rss = float(profile_rss[best_index])
    edge = best_index <= 1 or best_index >= grid_points - 2
    tone = np.exp(2j * np.pi * best_frequency * all_indices.astype(np.float64))
    tone_mean = complex(np.mean(tone))
    centered_tone = tone - tone_mean
    tone_denominator = float(np.vdot(centered_tone, centered_tone).real)
    if tone_denominator > np.finfo(np.float64).eps * count:
        tone_coefficient = np.vdot(centered_tone, centered) / tone_denominator
        tone_intercept = complex(np.mean(values)) - tone_coefficient * tone_mean
    else:
        tone_coefficient = 0j
        tone_intercept = complex(np.mean(values))

    profile_scalar_indices = list(range(0, grid_points, scalar_grid_stride))
    if profile_scalar_indices[-1] != grid_points - 1:
        profile_scalar_indices.append(grid_points - 1)
    scalar_frequencies = [float(frequencies[index]) for index in profile_scalar_indices]
    scalar_profile = _standard_library_profile(values.tolist(), scalar_frequencies)
    numpy_profile = [float(profile_rss[index] / ac_energy)
                     for index in profile_scalar_indices]
    scalar_delta = max(abs(left - right)
                       for left, right in zip(numpy_profile, scalar_profile))

    fold_indices = np.array_split(all_indices, cv_folds)
    cv_rows: list[dict[str, Any]] = []
    cv_errors = {"dc_only": [], "linear_trend": [], "profiled_subcycle_tone": []}
    cv_tone_frequencies: list[float] = []
    cv_tone_edges: list[bool] = []
    for fold_index, heldout in enumerate(fold_indices, start=1):
        training = np.concatenate([part for index, part in enumerate(fold_indices)
                                   if index != fold_index - 1])
        train_values = values[training]
        dc_prediction = np.full(heldout.size, np.mean(train_values), dtype=np.complex128)
        line_prediction = _linear_fit(values, training, heldout, count)
        fold_profile = _profile_rss(values, training, frequencies)
        fold_best_index = int(np.argmin(fold_profile))
        fold_frequency = float(frequencies[fold_best_index])
        tone_prediction = _tone_fit(values, training, heldout, fold_frequency)
        dc_mse = float(np.mean(np.abs(values[heldout] - dc_prediction) ** 2))
        line_mse = float(np.mean(np.abs(values[heldout] - line_prediction) ** 2))
        tone_mse = float(np.mean(np.abs(values[heldout] - tone_prediction) ** 2))
        cv_errors["dc_only"].append(dc_mse)
        cv_errors["linear_trend"].append(line_mse)
        cv_errors["profiled_subcycle_tone"].append(tone_mse)
        cv_tone_frequencies.append(fold_frequency)
        cv_tone_edges.append(fold_best_index <= 1 or fold_best_index >= grid_points - 2)
        cv_rows.append({
            "fold": fold_index,
            "heldout_start_index": int(heldout[0]),
            "heldout_end_index_exclusive": int(heldout[-1] + 1),
            "training_sample_count": int(training.size),
            "heldout_sample_count": int(heldout.size),
            "profiled_tone_frequency_cycles_per_sample": fold_frequency,
            "profiled_tone_edge_limited": cv_tone_edges[-1],
            "heldout_mean_squared_complex_code_error": {
                "dc_only": dc_mse,
                "linear_trend": line_mse,
                "profiled_subcycle_tone": tone_mse,
            },
        })

    profile_fraction = profile_rss / ac_energy
    zero_index = int(np.argmin(np.abs(frequencies)))
    edge_fraction = [float(profile_fraction[0]), float(profile_fraction[-1])]
    return {
        "sample_count": count,
        "model_comparison": {
            "residual_sum_squares_complex_code_units": {
                "dc_only": dc_rss,
                "linear_trend": line_rss,
                "profiled_subcycle_tone": tone_rss,
            },
            "residual_fraction_of_centered_ac_energy": {
                "dc_only": dc_rss / ac_energy,
                "linear_trend": line_rss / ac_energy,
                "profiled_subcycle_tone": tone_rss / ac_energy,
            },
            "linear_trend_slope_per_normalized_record_axis": {
                "i": float(line_slope.real), "q": float(line_slope.imag),
            },
            "profiled_subcycle_tone": {
                "frequency_cycles_per_sample": best_frequency,
                "frequency_in_cycles_per_record": best_frequency * count,
                "tone_coefficient": {
                    "i": float(tone_coefficient.real), "q": float(tone_coefficient.imag),
                },
                "fitted_dc": {
                    "i": float(tone_intercept.real), "q": float(tone_intercept.imag),
                },
                "edge_limited": edge,
                "edge_distance_grid_points": min(best_index, grid_points - 1 - best_index),
                "dc_tone_identifiability": _profile_condition(values, best_frequency),
                "rss_fraction_at_zero_frequency": float(profile_fraction[zero_index]),
                "rss_fraction_at_negative_edge": edge_fraction[0],
                "rss_fraction_at_positive_edge": edge_fraction[1],
                "rss_reduction_from_dc_fraction_of_ac_energy":
                    (dc_rss - tone_rss) / ac_energy,
                "rss_reduction_from_linear_fraction_of_ac_energy":
                    (line_rss - tone_rss) / ac_energy,
            },
        },
        "profile": {
            "frequency_grid_cycles_per_sample": [float(value) for value in frequencies],
            "residual_fraction_of_centered_ac_energy": [float(value)
                                                           for value in profile_fraction],
            "fixed_search_range_cycles_per_sample": [-1.0 / count, 1.0 / count],
            "grid_points": grid_points,
            "grid_spacing_cycles_per_record": 2.0 / (grid_points - 1),
            "frequency_is_physical_hz": False,
        },
        "held_out_contiguous_block_residuals": {
            "fold_count": cv_folds,
            "fold_definition": "equal contiguous blocks held out in order; all other blocks train each model",
            "mean_squared_complex_code_error_by_fold": cv_rows,
            "mean_squared_complex_code_error_by_model": {
                name: float(np.mean(errors)) for name, errors in cv_errors.items()
            },
            "profiled_tone_frequency_cycles_per_sample_by_fold": cv_tone_frequencies,
            "profiled_tone_edge_limited_by_fold": cv_tone_edges,
        },
        "independent_standard_library_grid_check": {
            "implementation": "explicit Python complex/math scalar loops; no NumPy or primary vectorized scorer",
            "grid_stride_from_full_profile": scalar_grid_stride,
            "checked_grid_point_count": len(scalar_profile),
            "maximum_absolute_rss_fraction_difference": scalar_delta,
        },
        "interpretation_limits": [
            "All model fits are descriptive finite sample-code comparisons; they are not detection tests or confidence intervals.",
            "A fitted trend or rotating component does not identify its RF source or establish source association.",
            "Frequencies are cycles per stored sample only; no physical Hz, ADC sample-rate, carrier, RF, or amplitude calibration is inferred.",
            "Near-zero sinusoid columns can be strongly confounded with DC; the reported Gram condition number and profile curve are diagnostics, not proof of identifiability.",
            "The pre-existing registered RX-LO result is not changed by this post-hoc model comparison.",
        ],
    }

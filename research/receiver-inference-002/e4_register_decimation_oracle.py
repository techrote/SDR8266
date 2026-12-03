#!/usr/bin/env python3
"""Independent standard-library replay for the D=16/stride-four synthetic assay."""

from __future__ import annotations

import argparse
import array
import hashlib
import json
import math
import struct
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
FREEZE_REL = "research/receiver-inference-002/e4-register-decimation-freeze.json"
METHOD_REL = "research/receiver-inference-002/E4-REGISTER-DECIMATION-METHOD.md"
SCRIPT_REL = "research/receiver-inference-002/e4_register_decimation.mjs"
ORACLE_REL = "research/receiver-inference-002/e4_register_decimation_oracle.py"
TEST_REL = "tests/test_e4_register_decimation.py"
RX_SOURCE_REL = "specimens/rx/src/main.cpp"
BASE_METHOD_REL = "research/receiver-inference-002/E4-OBSERVATION-IDENTIFIABILITY-METHOD.md"
BASE_SCRIPT_REL = "research/receiver-inference-002/e4_observation_identifiability.mjs"
BASE_ORACLE_REL = "research/receiver-inference-002/e4_observation_identifiability_oracle.py"
BASE_FREEZE_REL = "research/receiver-inference-002/e4-observation-identifiability-freeze.json"
BASE_RESULT_REL = "research/receiver-inference-002/e4-observation-identifiability-result.json"
HASH_BOUND_SOURCES = [
    METHOD_REL, SCRIPT_REL, ORACLE_REL, TEST_REL, RX_SOURCE_REL,
    BASE_METHOD_REL, BASE_SCRIPT_REL, BASE_ORACLE_REL, BASE_FREEZE_REL, BASE_RESULT_REL,
]

CONFIG: dict[str, Any] = {
    "schema": "sdr8266-e4-register-decimation-config-v1",
    "claim_class": "SYNTHETIC_ONLY",
    "receiver_source_commit": "32cffdfc6fc8f6b584fb8d4da0b845b380837404",
    "retained_sample_count": 1024,
    "raw_reads_per_iq_est_output": 16,
    "e4_iq_est_stride": 4,
    "e4_retained_phase": 0,
    "raw_reads_per_retained_e4": 64,
    "register_reads_averaged": 16,
    "e4_sample_count_rule": "ceil(IQ_EST_output_count / 4)",
    "symbol_profiles": {"0": "55d301a5f5", "1": "55d3023c0c", "2": "55d3039646"},
    "nominal_start_retained_samples": 128,
    "nominal_period_retained_samples": 16,
    "symbol_count": 40,
    "aperture_fraction": 0.6,
    "header_training_symbols": list(range(1, 15)),
    "tail_first_symbol": 16,
    "tail_symbol_count": 24,
    "rank_tolerance": 1e-12,
    "sigma_over_mark_space": 0.25,
    "calibration_seed_start": 20000,
    "calibration_seed_count": 24,
    "holdout_seed_start": 30000,
    "holdout_seed_count": 96,
    "holdout_block_count": 6,
    "null_models": ["state_only", "state_drift"],
    "scored_models": ["state_only", "state_drift", "ask_direct", "ask_filtered", "mixed", "permuted"],
    "calibration_null_quantile": 0.95,
    "filtered_tau_symbols": 0.20,
    "drift_component_period_samples": [512, 256, 128],
    "drift_amplitude_over_mark_space": 0.45,
    "e4_off_baseline": 1000,
    "e4_active_baseline": 3000,
    "e4_mark_space_gain": 1000,
    "cf32_off_log_power_baseline": 1.0,
    "cf32_active_log_power_baseline": 2.0,
    "cf32_mark_space_log_power_gain": 0.8,
    "cf32_complex_noise_fraction": 0.70,
    "cf32_estimator_code_scale": 2048,
    "timing_start_jitter_retained_samples": [-1, 0, 1],
    "timing_period_fractional_jitter": [-0.02, 0, 0.02],
    "random_generator": "fixed 32-bit LCG plus 12-uniform normal approximation; synthetic seeds only",
    "residual_noise_model": "iid Gaussian raw-read noise with standard deviation 4*sigma, analytically averaged so retained sigma matches the base assay",
    "quantile_rule": "nearest rank: sorted[ceil(p*n)-1]",
    "threshold_rule": "per feature, nearest-rank 95th percentile of both null models across all profiles and calibration seeds",
    "blocks": "six reporting blocks of 16 consecutive holdout seeds; no holdout values tune the threshold",
}

DOMAINS = ("e4", "cf32_log_power")
SIGMA = CONFIG["sigma_over_mark_space"]
PROFILES = CONFIG["symbol_profiles"]
_LATENT_CACHE: dict[tuple[str, str, int], tuple[array.array, ...]] = {}


def read_bytes(relative: str) -> bytes:
    path = (ROOT / relative).resolve()
    if ROOT.resolve() not in path.parents:
        raise ValueError(f"source escapes root: {relative}")
    return path.read_bytes()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_identities() -> list[dict[str, str]]:
    return [{"path": path, "sha256": sha256(read_bytes(path))} for path in HASH_BOUND_SOURCES]


def lcg(seed: int):
    state = seed & 0xFFFFFFFF

    def draw() -> float:
        nonlocal state
        state = (1664525 * state + 1013904223) & 0xFFFFFFFF
        return (state + 0.5) / 4294967296.0

    return draw


def normal_approx(random) -> float:
    return sum(random() for _ in range(12)) - 6.0


def frame_bits(hex_string: str) -> list[int]:
    return [(byte >> shift) & 1 for byte in bytes.fromhex(hex_string) for shift in range(7, -1, -1)]


def mean(values) -> float | None:
    return sum(values) / len(values) if values else None


def median(values) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2.0


def nearest_rank(values, probability: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("cannot take quantile of empty values")
    return ordered[math.ceil(probability * len(ordered)) - 1]


def rms(values) -> float:
    return math.sqrt(mean([value * value for value in values]))


def f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def clamp_i16(value: int) -> int:
    return max(-32768, min(32767, value))


def trunc_zero(value: float) -> int:
    return math.ceil(value) if value < 0 else math.floor(value)


def shuffled_tail(bits: list[int], profile: str) -> list[int]:
    tail = bits[CONFIG["tail_first_symbol"] :]
    order = list(range(len(tail)))
    random = lcg((0x8266 + int(profile) * 0x10001) & 0xFFFFFFFF)
    for index in range(len(order) - 1, 0, -1):
        swap = math.floor(random() * (index + 1))
        order[index], order[swap] = order[swap], order[index]
    result = [tail[index] for index in order]
    is_rotation = any(tail[rotation:] + tail[:rotation] == result for rotation in range(len(tail)))
    if sum(result) != sum(tail) or is_rotation:
        raise ValueError(f"invalid fixed shuffled tail for profile {profile}")
    return result


def model_input(model: str, bits: list[int], shuffled: list[int], symbol: int) -> float:
    if symbol < 0:
        return bits[0]
    if symbol >= CONFIG["symbol_count"]:
        return 0.0
    if model in ("state_only", "state_drift"):
        return bits[symbol] if symbol < CONFIG["tail_first_symbol"] else 0.5
    if model == "permuted":
        return bits[symbol] if symbol < CONFIG["tail_first_symbol"] else shuffled[symbol - CONFIG["tail_first_symbol"]]
    return bits[symbol]


def drift_phases(seed: int, profile: str) -> list[float]:
    random = lcg((seed + int(profile) * 10007 + 0x51F15E) & 0xFFFFFFFF)
    return [random() * 2.0 * math.pi for _ in CONFIG["drift_component_period_samples"]]


def drift_at_retained_coordinate(coordinate: float, phases: list[float]) -> float:
    total = 0.0
    for period, phase in zip(CONFIG["drift_component_period_samples"], phases, strict=True):
        total += math.cos((2.0 * math.pi * coordinate) / period + phase)
    return total / math.sqrt(len(phases) / 2.0)


def latent_averages(model: str, profile: str, seed: int) -> tuple[array.array, ...]:
    key = (model, profile, seed)
    if key in _LATENT_CACHE:
        return _LATENT_CACHE[key]

    bits = frame_bits(PROFILES[profile])
    shuffled = shuffled_tail(bits, profile)
    start_jitter = CONFIG["timing_start_jitter_retained_samples"][seed % 3]
    period_jitter = CONFIG["timing_period_fractional_jitter"][math.floor(seed / 3) % 3]
    actual_start_raw = (CONFIG["nominal_start_retained_samples"] + start_jitter) * CONFIG["raw_reads_per_retained_e4"]
    actual_period_raw = CONFIG["nominal_period_retained_samples"] * (1.0 + period_jitter) * CONFIG["raw_reads_per_retained_e4"]
    filtered = model in ("ask_filtered", "mixed")
    tau_raw = CONFIG["filtered_tau_symbols"] * actual_period_raw
    alpha = 1.0 - math.exp(-1.0 / tau_raw) if filtered else 1.0
    phases = drift_phases(seed, profile)
    drifted = model in ("state_drift", "mixed")
    response_averages = array.array("d")
    e4_active_averages = array.array("d")
    iq_active_mean_codes = array.array("d")
    iq_active_amplitude_mean = array.array("d")
    state = float(bits[0])

    for retained in range(CONFIG["retained_sample_count"]):
        raw_start = retained * CONFIG["raw_reads_per_retained_e4"]
        response_sum = 0.0
        e4_register_sum = 0
        iq_code_sum = 0
        iq_amplitude_sum = 0.0
        raw_end = raw_start + CONFIG["register_reads_averaged"]
        update_end = raw_start + CONFIG["raw_reads_per_retained_e4"] if filtered else raw_end
        for raw in range(raw_start, update_end):
            symbol = math.floor((raw - actual_start_raw) / actual_period_raw)
            input_value = model_input(model, bits, shuffled, symbol)
            state += alpha * (input_value - state)
            if raw >= raw_end:
                continue
            response = state
            drift = (
                CONFIG["drift_amplitude_over_mark_space"]
                * drift_at_retained_coordinate(raw / CONFIG["raw_reads_per_retained_e4"], phases)
                if drifted
                else 0.0
            )
            response_sum += response
            e4_register_sum += max(
                0,
                math.floor(CONFIG["e4_active_baseline"] + CONFIG["e4_mark_space_gain"] * response
                           + CONFIG["e4_mark_space_gain"] * drift + 0.5),
            )
            target_log_power = max(
                0.05,
                CONFIG["cf32_active_log_power_baseline"]
                + CONFIG["cf32_mark_space_log_power_gain"] * response
                + CONFIG["cf32_mark_space_log_power_gain"] * drift,
            )
            amplitude = math.sqrt(math.expm1(target_log_power))
            real_code = clamp_i16(math.floor(amplitude * CONFIG["cf32_estimator_code_scale"] + 0.5))
            iq_code_sum += real_code
            iq_amplitude_sum += amplitude
        response_averages.append(response_sum / CONFIG["register_reads_averaged"])
        e4_active_averages.append(e4_register_sum // CONFIG["register_reads_averaged"])
        iq_active_mean_codes.append(clamp_i16(trunc_zero(iq_code_sum / CONFIG["register_reads_averaged"])))
        iq_active_amplitude_mean.append(iq_amplitude_sum / CONFIG["register_reads_averaged"])

    result = (response_averages, e4_active_averages, iq_active_mean_codes, iq_active_amplitude_mean)
    _LATENT_CACHE[key] = result
    return result


def channel_samples(domain: str, active: bool, latent: tuple[array.array, ...], sigma: float, seed: int, profile: str) -> list[float]:
    _, e4_active_averages, iq_active_mean_codes, iq_active_amplitude_mean = latent
    domain_code = 17 if domain == "e4" else 31
    random = lcg((seed + int(profile) * 10007 + domain_code * 1000003 + (0 if active else 0x12345)) & 0xFFFFFFFF)
    if domain == "e4":
        base = None if active else CONFIG["e4_off_baseline"]
        sigma_mean = sigma * CONFIG["e4_mark_space_gain"]
        return [
            max(0, math.floor((e4_active_averages[index] if active else base) + sigma_mean * normal_approx(random) + 0.5))
            for index in range(CONFIG["retained_sample_count"])
        ]

    baseline_log = CONFIG["cf32_active_log_power_baseline"] if active else CONFIG["cf32_off_log_power_baseline"]
    baseline_amplitude = math.sqrt(math.expm1(baseline_log))
    result = []
    for sample in range(CONFIG["retained_sample_count"]):
        amplitude = iq_active_amplitude_mean[sample] if active else baseline_amplitude
        mean_real_code = (
            iq_active_mean_codes[sample]
            if active
            else clamp_i16(math.floor(baseline_amplitude * CONFIG["cf32_estimator_code_scale"] + 0.5))
        )
        component_sigma = (
            sigma * CONFIG["cf32_complex_noise_fraction"] * amplitude
            * CONFIG["cf32_estimator_code_scale"]
        )
        real = f32((mean_real_code + component_sigma * normal_approx(random)) / CONFIG["cf32_estimator_code_scale"])
        imag = f32(component_sigma * normal_approx(random) / CONFIG["cf32_estimator_code_scale"])
        result.append(math.log1p(real * real + imag * imag))
    return result


def aperture_means(samples: list[float]) -> list[float]:
    prefix = [0.0] * (len(samples) + 1)
    for index, value in enumerate(samples):
        prefix[index + 1] = prefix[index] + value

    def integral(position: float) -> float:
        integer = math.floor(position)
        return prefix[integer] if integer == len(samples) else prefix[integer] + (position - integer) * samples[integer]

    result = []
    start = CONFIG["nominal_start_retained_samples"]
    period = CONFIG["nominal_period_retained_samples"]
    aperture = CONFIG["aperture_fraction"]
    for symbol in range(CONFIG["symbol_count"]):
        low = start + (symbol + (1.0 - aperture) / 2.0) * period
        high = low + aperture * period
        result.append((integral(high) - integral(low)) / (high - low))
    return result


def score_order(levels: list[float], bits: list[int]) -> dict[str, float | int | None]:
    groups = [[], []]
    for index in CONFIG["header_training_symbols"]:
        groups[bits[index]].append(levels[index])
    mean0, mean1 = mean(groups[0]), mean(groups[1])
    intercept, gain = mean0, mean1 - mean0
    tail_bits = bits[CONFIG["tail_first_symbol"] :]
    tail_levels = levels[CONFIG["tail_first_symbol"] :]
    sse = []
    for rotation in range(CONFIG["tail_symbol_count"]):
        rotated = tail_bits[rotation:] + tail_bits[:rotation]
        sse.append(sum(
            (tail_levels[index] - (intercept + gain * rotated[index])) ** 2
            for index in range(CONFIG["tail_symbol_count"])
        ))
    denominator = CONFIG["tail_symbol_count"] * gain * gain
    alternatives = sorted(sse[1:])
    tolerance = CONFIG["rank_tolerance"] * max(1.0, *[abs(value) for value in sse])
    best_rotation = min(range(len(sse)), key=lambda index: sse[index])
    return {
        "gain": gain,
        "structure_score": (alternatives[len(alternatives) // 2] - sse[0]) / denominator if denominator > 0 else None,
        "exact_order_score": (min(sse[1:]) - sse[0]) / denominator if denominator > 0 else None,
        "best_rotation": best_rotation,
        "zero_rotation_rank": 1 + sum(value < sse[0] - tolerance for value in sse[1:]),
    }


def analyze_trial(profile: str, model: str, sigma: float, seed: int, domain: str) -> dict[str, Any]:
    latent = latent_averages(model, profile, seed)
    active = channel_samples(domain, True, latent, sigma, seed, profile)
    off = channel_samples(domain, False, latent, sigma, seed, profile)
    score = score_order(aperture_means(active), frame_bits(PROFILES[profile]))
    return {
        **score,
        "source_level_rms_ratio": rms(active) / rms(off),
        "block": math.floor((seed - CONFIG["holdout_seed_start"]) / (CONFIG["holdout_seed_count"] / CONFIG["holdout_block_count"])) + 1,
        "start_jitter_retained_samples": CONFIG["timing_start_jitter_retained_samples"][seed % 3],
        "period_fractional_jitter": CONFIG["timing_period_fractional_jitter"][math.floor(seed / 3) % 3],
    }


def describe(values: list[float]) -> dict[str, Any]:
    return {
        "count": len(values),
        "mean": mean(values),
        "median": median(values),
        "q05_nearest_rank": nearest_rank(values, 0.05),
        "q95_nearest_rank": nearest_rank(values, 0.95),
        "positive_count": sum(value > 0 for value in values),
    }


def summarize(values: list[float], threshold: float) -> dict[str, Any]:
    above = sum(value > threshold for value in values)
    return {**describe(values), "above_null_threshold_count": above, "above_null_threshold_fraction": above / len(values)}


def baseline_reference() -> dict[str, Any]:
    freeze_bytes = read_bytes(BASE_FREEZE_REL)
    result_bytes = read_bytes(BASE_RESULT_REL)
    report = json.loads(result_bytes)
    summaries = [
        {
            "domain": row["domain"],
            "model": row["model"],
            "sigma_over_mark_space": SIGMA,
            "order_score": row["order_score"],
            "structure_vs_typical_rotation": row["structure_vs_typical_rotation"],
            "zero_rotation_best_count": row["zero_rotation_best_count"],
            "source_level_rms_ratio_median": row["source_level_rms_ratio_median"],
        }
        for row in report["holdout_summaries"]
        if row["sigma_over_mark_space"] == SIGMA
    ]
    if len(summaries) != len(DOMAINS) * len(CONFIG["scored_models"]):
        raise ValueError("baseline report lacks expected 0.25-noise rows")
    return {"freeze_sha256": sha256(freeze_bytes), "result_sha256": sha256(result_bytes), "summaries": summaries}


def compute_analysis() -> dict[str, Any]:
    calibration_scores = []
    thresholds = {}
    for domain in DOMAINS:
        values = []
        for model in CONFIG["null_models"]:
            for profile in PROFILES:
                for offset in range(CONFIG["calibration_seed_count"]):
                    seed = CONFIG["calibration_seed_start"] + offset
                    trial = analyze_trial(profile, model, SIGMA, seed, domain)
                    row = {"domain": domain, "model": model, "profile": int(profile), "seed": seed,
                           "exact_order_score": trial["exact_order_score"]}
                    calibration_scores.append(row)
                    values.append(trial["exact_order_score"])
        thresholds[domain] = {
            "rule": CONFIG["threshold_rule"],
            "null_models": CONFIG["null_models"],
            "records": len(values),
            "threshold": nearest_rank(values, CONFIG["calibration_null_quantile"]),
        }

    holdout_trials = []
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for domain in DOMAINS:
        for model in CONFIG["scored_models"]:
            group = {"scores": [], "structure": [], "rms": [], "best_zero": 0, "blocks": {}}
            groups[(domain, model)] = group
            for profile in PROFILES:
                for offset in range(CONFIG["holdout_seed_count"]):
                    seed = CONFIG["holdout_seed_start"] + offset
                    trial = analyze_trial(profile, model, SIGMA, seed, domain)
                    row = {
                        "domain": domain,
                        "model": model,
                        "profile": int(profile),
                        "seed": seed,
                        "sigma_over_mark_space": SIGMA,
                        "exact_order_score": trial["exact_order_score"],
                        "structure_score": trial["structure_score"],
                        "best_rotation": trial["best_rotation"],
                        "zero_rotation_rank": trial["zero_rotation_rank"],
                        "source_level_rms_ratio": trial["source_level_rms_ratio"],
                        "block": trial["block"],
                        "start_jitter_retained_samples": trial["start_jitter_retained_samples"],
                        "period_fractional_jitter": trial["period_fractional_jitter"],
                    }
                    holdout_trials.append(row)
                    group["scores"].append(row["exact_order_score"])
                    group["structure"].append(row["structure_score"])
                    group["rms"].append(row["source_level_rms_ratio"])
                    group["best_zero"] += row["best_rotation"] == 0
                    group["blocks"].setdefault(row["block"], []).append(row["exact_order_score"])

    holdout_summaries = []
    for domain in DOMAINS:
        threshold = thresholds[domain]["threshold"]
        for model in CONFIG["scored_models"]:
            group = groups[(domain, model)]
            holdout_summaries.append({
                "domain": domain,
                "sigma_over_mark_space": SIGMA,
                "model": model,
                "order_score": summarize(group["scores"], threshold),
                "structure_vs_typical_rotation": describe(group["structure"]),
                "zero_rotation_best_count": group["best_zero"],
                "source_level_rms_ratio_median": median(group["rms"]),
                "reporting_blocks": [
                    {
                        "block": block,
                        "records": len(scores),
                        "above_null_threshold_count": sum(value > threshold for value in scores),
                        "above_null_threshold_fraction": sum(value > threshold for value in scores) / len(scores),
                    }
                    for block, scores in sorted(group["blocks"].items())
                ],
            })
    return {
        "calibration_scores": calibration_scores,
        "calibration_thresholds": thresholds,
        "holdout_trials": holdout_trials,
        "holdout_summaries": holdout_summaries,
    }


def deep_compare(expected: Any, actual: Any, path: str = "$", counter: list[int] | None = None) -> None:
    if counter is None:
        counter = [0]
    if isinstance(expected, bool) or isinstance(actual, bool):
        if expected != actual:
            raise AssertionError(f"{path}: boolean mismatch {expected!r} != {actual!r}")
        return
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        counter[0] += 1
        if not math.isclose(float(expected), float(actual), rel_tol=2e-10, abs_tol=2e-9):
            raise AssertionError(f"{path}: numeric mismatch {expected!r} != {actual!r}")
        return
    if type(expected) is not type(actual):
        raise AssertionError(f"{path}: type mismatch {type(expected).__name__} != {type(actual).__name__}")
    if isinstance(expected, dict):
        if expected.keys() != actual.keys():
            raise AssertionError(f"{path}: object keys differ")
        for key in expected:
            deep_compare(expected[key], actual[key], f"{path}.{key}", counter)
    elif isinstance(expected, list):
        if len(expected) != len(actual):
            raise AssertionError(f"{path}: array length mismatch {len(expected)} != {len(actual)}")
        for index, (left, right) in enumerate(zip(expected, actual, strict=True)):
            deep_compare(left, right, f"{path}[{index}]", counter)
    elif expected != actual:
        raise AssertionError(f"{path}: value mismatch {expected!r} != {actual!r}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--node-report", type=Path, required=True)
    args = parser.parse_args()
    freeze_bytes = read_bytes(FREEZE_REL)
    freeze = json.loads(freeze_bytes)
    if freeze.get("schema") != "sdr8266-e4-register-decimation-freeze-v1" or freeze.get("config") != CONFIG:
        raise ValueError("freeze does not match independent oracle configuration")
    if freeze.get("source_identities") != source_identities():
        raise ValueError("freeze-bound source identities changed")
    source = read_bytes(RX_SOURCE_REL).decode("utf-8")
    if "if ((index % kE4SampleStride) == 0)" not in source or "energyGroup / decimation" not in source:
        raise ValueError("receiver source no longer matches the registered digital path")

    node_report = json.loads(args.node_report.read_text(encoding="utf-8"))
    if node_report.get("schema") != "sdr8266-e4-register-decimation-result-v1":
        raise ValueError("unexpected Node result schema")
    if node_report.get("freeze_sha256") != sha256(freeze_bytes):
        raise ValueError("Node report is not tied to the current freeze")
    if node_report.get("source_identities") != source_identities():
        raise ValueError("Node report source identities changed")
    if node_report.get("config") != CONFIG:
        raise ValueError("Node report configuration differs from independent oracle")

    artifact = node_report.get("holdout_trial_artifact")
    if not isinstance(artifact, dict) or artifact.get("format") != "jsonl":
        raise ValueError("Node report lacks the JSONL holdout artifact declaration")
    filename = artifact.get("filename")
    if not isinstance(filename, str) or Path(filename).name != filename:
        raise ValueError("holdout artifact filename must be a local basename")
    artifact_path = args.node_report.parent / filename
    artifact_bytes = artifact_path.read_bytes()
    if sha256(artifact_bytes) != artifact.get("sha256"):
        raise ValueError("holdout JSONL SHA-256 does not match Node report")
    holdout_rows = [json.loads(line) for line in artifact_bytes.decode("utf-8").splitlines() if line]
    if len(holdout_rows) != artifact.get("rows"):
        raise ValueError("holdout JSONL row count does not match Node report")

    expected = compute_analysis()
    expected_holdout_trials = expected.pop("holdout_trials")
    expected["holdout_trial_artifact"] = {
        "format": "jsonl",
        "filename": filename,
        "rows": len(holdout_rows),
        "sha256": sha256(artifact_bytes),
    }
    deep_compare(baseline_reference(), node_report.get("baseline_reference"))
    numeric_count = [0]
    for key, value in expected.items():
        deep_compare(value, node_report.get(key), key, numeric_count)
    deep_compare(expected_holdout_trials, holdout_rows, "holdout_trials", numeric_count)
    if len(expected["holdout_summaries"]) != 12 or len(expected_holdout_trials) != 3456:
        raise AssertionError("independent replay produced unexpected row counts")
    print(json.dumps({
        "status": "PASS",
        "claim_class": "SYNTHETIC_ONLY",
        "conditions": len(expected["holdout_summaries"]),
        "holdout_trials": len(expected_holdout_trials),
        "calibration_scores": len(expected["calibration_scores"]),
        "numeric_fields": numeric_count[0],
        "baseline_rows": len(baseline_reference()["summaries"]),
        "hardware_accessed": False,
        "serial_ports_opened": False,
        "radio_emission": False,
    }, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # keep CI diagnostics concise and actionable
        print(f"FAIL: {error}", file=sys.stderr)
        sys.exit(1)

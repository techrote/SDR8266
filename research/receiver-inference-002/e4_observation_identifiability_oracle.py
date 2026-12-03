#!/usr/bin/env python3
"""Independent standard-library replay for the synthetic E4 identifiability assay."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path
from statistics import median
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
FREEZE_REL = "research/receiver-inference-002/e4-observation-identifiability-freeze.json"
HASH_BOUND_SOURCES = (
    "research/receiver-inference-002/E4-OBSERVATION-IDENTIFIABILITY-METHOD.md",
    "research/receiver-inference-002/e4_observation_identifiability.mjs",
    "research/receiver-inference-002/e4_observation_identifiability_oracle.py",
    "tests/test_e4_observation_identifiability.py",
    "research/receiver-inference-002/E4-ORDER-SPECIFICITY-METHOD.md",
    "research/receiver-inference-002/e4_order_specificity.mjs",
)
EXPECTED_PROFILE_FRAMES = {"0": "55d301a5f5", "1": "55d3023c0c", "2": "55d3039646"}
EXPECTED_NOISE = [0.10, 0.25, 0.50]
EXPECTED_MODELS = ["state_only", "state_drift", "ask_direct", "ask_filtered", "mixed", "permuted"]
EXPECTED_NULL_MODELS = ["state_only", "state_drift"]


def read_repo_bytes(relative: str) -> bytes:
    candidate = (ROOT / relative).resolve()
    if not candidate.is_relative_to(ROOT):
        raise ValueError(f"source escapes root: {relative}")
    return candidate.read_bytes()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_and_verify_freeze() -> tuple[dict[str, Any], bytes]:
    freeze_bytes = read_repo_bytes(FREEZE_REL)
    freeze = json.loads(freeze_bytes)
    if freeze.get("schema") != "sdr8266-e4-observation-identifiability-freeze-v1":
        raise ValueError("unexpected freeze schema")
    if freeze.get("claim_class") != "SYNTHETIC_ONLY":
        raise ValueError("freeze must remain synthetic only")
    config = freeze.get("config")
    if not isinstance(config, dict):
        raise ValueError("freeze config is missing")
    if config.get("profiles") != EXPECTED_PROFILE_FRAMES:
        raise ValueError("registered profile frame map changed")
    if config.get("noise_sigma_over_mark_space") != EXPECTED_NOISE:
        raise ValueError("registered noise grid changed")
    if config.get("scored_models") != EXPECTED_MODELS or config.get("null_models") != EXPECTED_NULL_MODELS:
        raise ValueError("registered model families changed")
    expected_sources = [
        {"path": relative, "sha256": sha256(read_repo_bytes(relative))}
        for relative in HASH_BOUND_SOURCES
    ]
    if freeze.get("source_identities") != expected_sources:
        raise ValueError("hash-bound source identities changed")
    if freeze.get("physical_operations") != "NOT_RUN" or freeze.get("hardware_accessed") is not False:
        raise ValueError("freeze claims physical activity")
    return freeze, freeze_bytes


def lcg(seed: int):
    state = seed & 0xFFFFFFFF

    def draw() -> float:
        nonlocal state
        state = (1664525 * state + 1013904223) & 0xFFFFFFFF
        return (state + 0.5) / 4294967296.0

    return draw


def normal_approx(random) -> float:
    return sum(random() for _ in range(12)) - 6.0


def frame_bits(hex_frame: str) -> list[int]:
    return [(byte >> shift) & 1 for byte in bytes.fromhex(hex_frame) for shift in range(7, -1, -1)]


def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def nearest_rank(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    return ordered[math.ceil(probability * len(ordered)) - 1]


def rms(values: list[float]) -> float:
    return math.sqrt(mean([value * value for value in values]))


def f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def shuffled_tail(bits: list[int], profile: str, config: dict[str, Any]) -> list[int]:
    tail = bits[config["tail_first_symbol"]:]
    order = list(range(len(tail)))
    random = lcg((0x8266 + int(profile) * 0x10001) & 0xFFFFFFFF)
    for index in range(len(order) - 1, 0, -1):
        swap = math.floor(random() * (index + 1))
        order[index], order[swap] = order[swap], order[index]
    shuffled = [tail[index] for index in order]
    is_rotation = any(tail[rotation:] + tail[:rotation] == shuffled for rotation in range(len(tail)))
    if sum(shuffled) != sum(tail) or is_rotation:
        raise ValueError(f"registered permutation invalid for profile {profile}")
    return shuffled


def make_drift(seed: int, profile: str, config: dict[str, Any]) -> list[float]:
    random = lcg((seed + int(profile) * 10007 + 0x51F15E) & 0xFFFFFFFF)
    phases = [random() * 2.0 * math.pi for _ in config["drift_component_period_samples"]]
    count = config["sample_count"]
    periods = config["drift_component_period_samples"]
    norm = math.sqrt(len(periods) / 2.0)
    return [
        sum(math.cos((2.0 * math.pi * sample) / period + phase)
            for period, phase in zip(periods, phases)) / norm
        for sample in range(count)
    ]


def model_input(model: str, bits: list[int], shuffled: list[int], symbol: int, config: dict[str, Any]) -> float:
    if symbol < 0:
        return float(bits[0])
    if symbol >= config["symbol_count"]:
        return 0.0
    if model in ("state_only", "state_drift"):
        return float(bits[symbol]) if symbol < config["tail_first_symbol"] else 0.5
    if model == "permuted":
        return float(bits[symbol]) if symbol < config["tail_first_symbol"] else float(shuffled[symbol - config["tail_first_symbol"]])
    return float(bits[symbol])


def latent_response(model: str, bits: list[int], shuffled: list[int], seed: int, config: dict[str, Any]):
    start_jitter = config["timing_start_jitter_samples"][seed % len(config["timing_start_jitter_samples"])]
    period_jitter = config["timing_period_fractional_jitter"][
        (seed // len(config["timing_start_jitter_samples"])) % len(config["timing_period_fractional_jitter"])
    ]
    actual_start = config["nominal_start_sample"] + start_jitter
    actual_period = config["nominal_period_samples"] * (1.0 + period_jitter)
    filtered = model in ("ask_filtered", "mixed")
    tau = config["filtered_tau_symbols"] * actual_period
    alpha = 1.0 - math.exp(-1.0 / tau) if filtered else 1.0
    state = float(bits[0])
    response: list[float] = []
    for sample in range(config["sample_count"]):
        symbol = math.floor((sample - actual_start) / actual_period)
        value = model_input(model, bits, shuffled, symbol, config)
        state += alpha * (value - state)
        response.append(state)
    return response, start_jitter, period_jitter


def channel_samples(domain: str, active: bool, model: str, response: list[float], drift: list[float],
                    sigma: float, seed: int, profile: str, config: dict[str, Any]) -> list[float]:
    domain_code = 17 if domain == "e4" else 31
    active_code = 0 if active else 0x12345
    random = lcg((seed + int(profile) * 10007 + domain_code * 1000003 + active_code) & 0xFFFFFFFF)
    drifted = active and model in ("state_drift", "mixed")
    output: list[float] = []
    if domain == "e4":
        base = config["e4_active_baseline"] if active else config["e4_off_baseline"]
        gain = config["e4_mark_space_gain"]
        for sample in range(config["sample_count"]):
            signal = gain * response[sample] if active else 0.0
            nuisance = config["drift_amplitude_over_mark_space"] * gain * drift[sample] if drifted else 0.0
            noise = sigma * gain * normal_approx(random)
            output.append(math.floor(base + signal + nuisance + noise + 0.5))
        return output
    base = config["cf32_active_log_power_baseline"] if active else config["cf32_off_log_power_baseline"]
    gain = config["cf32_mark_space_log_power_gain"]
    for sample in range(config["sample_count"]):
        signal = gain * response[sample] if active else 0.0
        nuisance = config["drift_amplitude_over_mark_space"] * gain * drift[sample] if drifted else 0.0
        target_log_power = max(0.05, base + signal + nuisance)
        amplitude = math.sqrt(math.expm1(target_log_power))
        noise_scale = sigma * config["cf32_complex_noise_fraction"]
        re = f32(amplitude + amplitude * noise_scale * normal_approx(random))
        im = f32(amplitude * noise_scale * normal_approx(random))
        output.append(math.log1p(re * re + im * im))
    return output


def aperture_means(samples: list[float], config: dict[str, Any]) -> list[float]:
    prefix = [0.0]
    for value in samples:
        prefix.append(prefix[-1] + value)

    def integral(position: float) -> float:
        integer = math.floor(position)
        if integer == len(samples):
            return prefix[integer]
        return prefix[integer] + (position - integer) * samples[integer]

    result = []
    start = config["nominal_start_sample"]
    period = config["nominal_period_samples"]
    aperture = config["aperture_fraction"]
    for symbol in range(config["symbol_count"]):
        low = start + (symbol + (1.0 - aperture) / 2.0) * period
        high = low + aperture * period
        result.append((integral(high) - integral(low)) / (high - low))
    return result


def score_order(levels: list[float], bits: list[int], config: dict[str, Any]) -> dict[str, Any]:
    groups: tuple[list[float], list[float]] = ([], [])
    for index in config["header_training_symbols"]:
        groups[bits[index]].append(levels[index])
    mean0, mean1 = mean(groups[0]), mean(groups[1])
    intercept, gain = mean0, mean1 - mean0
    tail_bits = bits[config["tail_first_symbol"]:]
    tail_levels = levels[config["tail_first_symbol"]:]
    sse: list[float] = []
    for rotation in range(config["tail_symbol_count"]):
        rotated = tail_bits[rotation:] + tail_bits[:rotation]
        total = 0.0
        for index in range(config["tail_symbol_count"]):
            error = tail_levels[index] - (intercept + gain * rotated[index])
            total += error * error
        sse.append(total)
    denominator = config["tail_symbol_count"] * gain * gain
    alternatives = sorted(sse[1:])
    min_alternative = alternatives[0]
    # There are 23 nonzero rotations, so the median is the single 12th value.
    median_alternative = alternatives[11]
    best_rotation = min(range(len(sse)), key=lambda index: sse[index])
    tolerance = config["rank_tolerance"] * max(1.0, *[abs(value) for value in sse])
    return {
        "gain": gain,
        "structure_score": (median_alternative - sse[0]) / denominator if denominator > 0 else None,
        "exact_order_score": (min_alternative - sse[0]) / denominator if denominator > 0 else None,
        "best_rotation": best_rotation,
        "zero_rotation_rank": 1 + sum(value < sse[0] - tolerance for value in sse[1:]),
    }


def analyze_trial(profile: str, model: str, sigma: float, seed: int, domain: str,
                  config: dict[str, Any]) -> dict[str, Any]:
    bits = frame_bits(config["profiles"][profile])
    shuffled = shuffled_tail(bits, profile, config)
    response, start_jitter, period_jitter = latent_response(model, bits, shuffled, seed, config)
    drift = make_drift(seed, profile, config)
    active = channel_samples(domain, True, model, response, drift, sigma, seed, profile, config)
    off = channel_samples(domain, False, model, response, drift, sigma, seed, profile, config)
    score = score_order(aperture_means(active, config), bits, config)
    block_size = config["holdout_seed_count"] // config["holdout_block_count"]
    return {
        **score,
        "source_level_rms_ratio": rms(active) / rms(off),
        "block": math.floor((seed - config["holdout_seed_start"]) / block_size) + 1,
        "start_jitter_samples": start_jitter,
        "period_fractional_jitter": period_jitter,
    }


def describe_values(values: list[float]) -> dict[str, Any]:
    return {
        "count": len(values),
        "mean": mean(values),
        "median": median(values),
        "q05_nearest_rank": nearest_rank(values, 0.05),
        "q95_nearest_rank": nearest_rank(values, 0.95),
        "positive_count": sum(value > 0 for value in values),
    }


def summarize_values(values: list[float], threshold: float) -> dict[str, Any]:
    summary = describe_values(values)
    above = sum(value > threshold for value in values)
    return {
        **summary,
        "above_null_threshold_count": above,
        "above_null_threshold_fraction": above / len(values),
    }


def compute_analysis(config: dict[str, Any]) -> dict[str, Any]:
    thresholds: dict[str, dict[str, dict[str, Any]]] = {}
    domains = ("e4", "cf32_log_power")
    for domain in domains:
        thresholds[domain] = {}
        for sigma in config["noise_sigma_over_mark_space"]:
            null_scores = [
                analyze_trial(profile, model, sigma, config["calibration_seed_start"] + offset, domain, config)["exact_order_score"]
                for model in config["null_models"]
                for profile in config["profiles"]
                for offset in range(config["calibration_seed_count"])
            ]
            thresholds[domain][str(sigma)] = {
                "rule": config["threshold_rule"],
                "null_models": config["null_models"],
                "records": len(null_scores),
                "threshold": nearest_rank(null_scores, config["calibration_null_quantile"]),
            }

    groups: dict[tuple[str, float, str], dict[str, Any]] = {}
    for domain in domains:
        for sigma in config["noise_sigma_over_mark_space"]:
            for model in config["scored_models"]:
                groups[(domain, sigma, model)] = {
                    "scores": [], "structure_scores": [], "rms_ratios": [], "best_zero_count": 0, "blocks": {}
                }
                group = groups[(domain, sigma, model)]
                for profile in config["profiles"]:
                    for offset in range(config["holdout_seed_count"]):
                        seed = config["holdout_seed_start"] + offset
                        trial = analyze_trial(profile, model, sigma, seed, domain, config)
                        group["scores"].append(trial["exact_order_score"])
                        group["structure_scores"].append(trial["structure_score"])
                        group["rms_ratios"].append(trial["source_level_rms_ratio"])
                        if trial["best_rotation"] == 0:
                            group["best_zero_count"] += 1
                        group["blocks"].setdefault(trial["block"], []).append(trial["exact_order_score"])

    summaries: list[dict[str, Any]] = []
    for domain in domains:
        for sigma in config["noise_sigma_over_mark_space"]:
            threshold = thresholds[domain][str(sigma)]["threshold"]
            for model in config["scored_models"]:
                group = groups[(domain, sigma, model)]
                summaries.append({
                    "domain": domain,
                    "sigma_over_mark_space": sigma,
                    "model": model,
                    "order_score": summarize_values(group["scores"], threshold),
                    "structure_vs_typical_rotation": describe_values(group["structure_scores"]),
                    "zero_rotation_best_count": group["best_zero_count"],
                    "source_level_rms_ratio_median": median(group["rms_ratios"]),
                    "reporting_blocks": [
                        {
                            "block": block,
                            "records": len(values),
                            "above_null_threshold_count": sum(value > threshold for value in values),
                            "above_null_threshold_fraction": sum(value > threshold for value in values) / len(values),
                        }
                        for block, values in sorted(group["blocks"].items())
                    ],
                })
    return {"calibration_thresholds": thresholds, "holdout_summaries": summaries}


def numeric_compare(expected: Any, actual: Any, path: str = "$") -> tuple[int, list[str]]:
    count = 0
    errors: list[str] = []
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or expected.keys() != actual.keys():
            return 0, [f"{path}: object keys differ"]
        for key in expected:
            sub_count, sub_errors = numeric_compare(expected[key], actual[key], f"{path}.{key}")
            count += sub_count
            errors.extend(sub_errors)
        return count, errors
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(expected) != len(actual):
            return 0, [f"{path}: array lengths differ"]
        for index, (left, right) in enumerate(zip(expected, actual)):
            sub_count, sub_errors = numeric_compare(left, right, f"{path}[{index}]")
            count += sub_count
            errors.extend(sub_errors)
        return count, errors
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        if not isinstance(actual, (int, float)) or isinstance(actual, bool):
            return 0, [f"{path}: numeric type differs"]
        count += 1
        tolerance = 3e-9 * max(1.0, abs(float(expected)), abs(float(actual)))
        if abs(float(expected) - float(actual)) > tolerance:
            errors.append(f"{path}: {expected!r} != {actual!r}")
        return count, errors
    if expected != actual:
        return 0, [f"{path}: {expected!r} != {actual!r}"]
    return 0, []


def verify_node_report(report_path: Path) -> dict[str, Any]:
    freeze, freeze_bytes = load_and_verify_freeze()
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report.get("schema") != "sdr8266-e4-observation-identifiability-result-v1":
        raise ValueError("unexpected Node result schema")
    if report.get("claim_class") != "SYNTHETIC_ONLY" or report.get("status") != "COMPLETED_SYNTHETIC_ONLY":
        raise ValueError("Node result has wrong claim/status")
    if report.get("freeze_sha256") != sha256(freeze_bytes):
        raise ValueError("Node result does not match committed freeze")
    if report.get("source_identities") != freeze["source_identities"]:
        raise ValueError("Node result source identities differ from freeze")
    expected = compute_analysis(freeze["config"])
    count, errors = numeric_compare(expected, {"calibration_thresholds": report.get("calibration_thresholds"),
                                               "holdout_summaries": report.get("holdout_summaries")})
    if errors:
        raise ValueError("independent replay mismatch: " + "; ".join(errors[:8]))
    return {"status": "PASS", "numeric_fields": count, "conditions": len(expected["holdout_summaries"]),
            "thresholds": sum(len(value) for value in expected["calibration_thresholds"].values()),
            "freeze_sha256": sha256(freeze_bytes)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--node-report", required=True, type=Path)
    arguments = parser.parse_args()
    try:
        result = verify_node_report(arguments.node_report)
    except Exception as error:  # fail closed with a short reproducible diagnostic
        print(json.dumps({"status": "FAIL", "error": str(error)}, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

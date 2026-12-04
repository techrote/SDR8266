#!/usr/bin/env python3
"""Independent standard-library replay for the matched raw-window phase assay."""

from __future__ import annotations

import hashlib
import json
import math
import struct
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import e4_register_decimation_oracle as base  # noqa: E402

METHOD_REL = "research/receiver-inference-002/E4-PAIRED-PHASE-METHOD.md"
SCRIPT_REL = "research/receiver-inference-002/e4_paired_phase.mjs"
ORACLE_REL = "research/receiver-inference-002/e4_paired_phase_oracle.py"
TEST_REL = "tests/test_e4_paired_phase.py"
RX_SOURCE_REL = "specimens/rx/src/main.cpp"
BASE_SCRIPT_REL = "research/receiver-inference-002/e4_register_decimation.mjs"
BASE_ORACLE_REL = "research/receiver-inference-002/e4_register_decimation_oracle.py"
PRIOR_METHOD_REL = "research/receiver-inference-002/E4-TIMING-APERTURE-PHASE-METHOD.md"
PRIOR_FREEZE_REL = "research/receiver-inference-002/e4-timing-aperture-phase-freeze.json"
PRIOR_RESULT_REL = "research/receiver-inference-002/e4-timing-aperture-phase-result.json"
PRIOR_ROWS_REL = "research/receiver-inference-002/e4-timing-aperture-phase-result.holdout.jsonl"
FREEZE_REL = "research/receiver-inference-002/e4-paired-phase-freeze.json"
HASH_BOUND = [
    METHOD_REL, SCRIPT_REL, ORACLE_REL, TEST_REL, RX_SOURCE_REL,
    BASE_SCRIPT_REL, BASE_ORACLE_REL,
    PRIOR_METHOD_REL, PRIOR_FREEZE_REL, PRIOR_RESULT_REL, PRIOR_ROWS_REL,
]
BASE = base.CONFIG
CONFIG: dict[str, Any] = {
    "schema": "sdr8266-e4-paired-phase-config-v1",
    "claim_class": "SYNTHETIC_ONLY",
    "receiver_source_commit": BASE["receiver_source_commit"],
    "source_cadence": "D=16 integer register mean; stride=4; retained phase=0; fixed windows [64n,64n+16)",
    "raw_window_phase_offsets": [0, 16, 32, 48],
    "phase_assignment": "every calibration and holdout seed is evaluated at all four phase offsets",
    "analysis_apertures": [0.4, 0.6, 0.8],
    "primary": {
        "domain": "e4_and_cf32_log_power_separately",
        "model": "ask_direct",
        "aperture_fraction": 0.6,
        "statistic": "holdout mean of per-seed (phase-48 active threshold exceedance minus phase-0 exceedance)",
        "paired_units": "same 108 seeds x 3 profiles within each domain",
        "decision": "descriptive only; no p-value or physical pass/fail gate",
    },
    "analysis_timing": "fixed nominal start=128 and period=16 retained samples; no timing fit or holdout selection",
    "residual_timing_generator": {
        "start_jitter_retained_samples": BASE["timing_start_jitter_retained_samples"],
        "period_fractional_jitter": BASE["timing_period_fractional_jitter"],
    },
    "sigma_over_mark_space": BASE["sigma_over_mark_space"],
    "calibration_seed_start": 50000,
    "calibration_seed_count": 72,
    "holdout_seed_start": 60000,
    "holdout_seed_count": 108,
    "holdout_block_count": 6,
    "holdout_seeds_per_block": 18,
    "calibration_null_quantile": BASE["calibration_null_quantile"],
    "sign_zero_tolerance": 1e-8,
    "null_models": BASE["null_models"],
    "scored_models": BASE["scored_models"],
    "symbol_profiles": BASE["symbol_profiles"],
    "domains": ["e4", "cf32_log_power"],
    "threshold_rule": "per domain, aperture and phase, nearest-rank 95th percentile from both null models, all profiles and 72 calibration seeds",
    "common_random_numbers": "same LCG state sequence for each domain/profile/seed/active-state across all phases; hash all 32-bit draws",
    "random_generator": BASE["random_generator"],
    "sample_interval_convention": "digital raw-read tick model only; no RF time scale",
    "blocks": "six consecutive blocks of 18 holdout seeds; every block has two complete nine-seed jitter cycles",
    "source_identities": "raw SHA-256 over LF-pinned worktree bytes listed in the freeze receipt",
}
PHASES = CONFIG["raw_window_phase_offsets"]
APERTURES = CONFIG["analysis_apertures"]
DOMAINS = CONFIG["domains"]
MODELS = CONFIG["scored_models"]
NULL_MODELS = CONFIG["null_models"]
PROFILES = list(CONFIG["symbol_profiles"])
SIGMA = CONFIG["sigma_over_mark_space"]


def paired_lcg(seed: int):
    """Match the frozen Node generator's exact state-to-uniform mapping."""
    state = seed & 0xFFFFFFFF

    def draw() -> float:
        nonlocal state
        state = (1664525 * state + 1013904223) & 0xFFFFFFFF
        return state / 4294967296.0

    return draw


# The base Python reference uses centered uniforms `(state + 0.5) / 2**32`.
# This assay binds to the Node generator's `state / 2**32` mapping instead.
base.lcg = paired_lcg


def read_bytes(relative: str) -> bytes:
    return (ROOT / relative).read_bytes()


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def identities() -> list[dict[str, str]]:
    return [{"relative_path": item, "sha256": sha256(read_bytes(item))} for item in HASH_BOUND]


def nearest_rank(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("nearest rank requires values")
    return ordered[math.ceil(probability * len(ordered)) - 1]


def describe(values: list[float], sign_tolerance: float = CONFIG["sign_zero_tolerance"]) -> dict[str, Any]:
    return {
        "count": len(values),
        "mean": base.mean(values),
        "median": base.median(values),
        "q05_nearest_rank": nearest_rank(values, 0.05),
        "q95_nearest_rank": nearest_rank(values, 0.95),
        "positive_count": sum(value > sign_tolerance for value in values),
        "zero_count": sum(abs(value) <= sign_tolerance for value in values),
        "negative_count": sum(value < -sign_tolerance for value in values),
    }


@lru_cache(maxsize=None)
def noise_hash(domain: str, active: bool, seed: int, profile: str) -> str:
    domain_code = 17 if domain == "e4" else 31
    state = (seed + int(profile) * 10007 + domain_code * 1000003 + (0 if active else 0x12345)) & 0xFFFFFFFF
    draws = BASE["retained_sample_count"] * (1 if domain == "e4" else 2)
    raw = bytearray(draws * 12 * 4)
    offset = 0
    for _ in range(draws):
        for _ in range(12):
            state = (state * 1664525 + 1013904223) & 0xFFFFFFFF
            struct.pack_into("<I", raw, offset, state)
            offset += 4
    return sha256(bytes(raw))


def jitter(seed: int) -> dict[str, float | int]:
    return {
        "start": BASE["timing_start_jitter_retained_samples"][seed % 3],
        "period": BASE["timing_period_fractional_jitter"][math.floor(seed / 3) % 3],
    }


def timing_balance(seed_start: int, seed_count: int, block_size: int | None = None) -> dict[str, Any]:
    block_count = seed_count // block_size if block_size else 1
    result = {}
    for block in range(1, block_count + 1):
        counts = {
            str(start): {str(period): 0 for period in BASE["timing_period_fractional_jitter"]}
            for start in BASE["timing_start_jitter_retained_samples"]
        }
        first = (block - 1) * block_size if block_size else 0
        last = first + block_size if block_size else seed_count
        for offset in range(first, last):
            value = jitter(seed_start + offset)
            counts[str(value["start"])][str(value["period"])] += 1
        result[str(block)] = counts
    return result


def threshold_id(domain: str, aperture: float, phase: int) -> str:
    return f"{domain}|aperture={aperture:.1f}|phase={phase}"


@lru_cache(maxsize=8)
def latent_for(model: str, profile: str, seed: int, phase: int) -> tuple:
    # The two modeled domains use the same source-bound latent acquisition.
    # A small cache retains one seed's phase set while crossing domains.
    return base.latent_averages(model, profile, seed, phase)


@lru_cache(maxsize=None)
def off_exact_order_score(domain: str, profile: str, seed: int, aperture: float) -> float:
    # Off-state samples and scores depend on the common noise stream, profile,
    # domain and aperture, not on the active model or raw-window phase.
    latent = latent_for("ask_direct", profile, seed, 0)
    samples = base.channel_samples(domain, False, latent, SIGMA, seed, profile)
    bits = base.frame_bits(BASE["symbol_profiles"][profile])
    return base.score_order(base.aperture_means(samples, aperture), bits)["exact_order_score"]


def score_pair(domain: str, model: str, profile: str, seed: int, phase: int,
               aperture: float, active_samples: list[float]) -> dict[str, Any]:
    bits = base.frame_bits(BASE["symbol_profiles"][profile])
    active_score = base.score_order(base.aperture_means(active_samples, aperture), bits)
    return {
        "domain": domain,
        "model": model,
        "profile": int(profile),
        "seed": seed,
        "phase_offset_ticks": phase,
        "aperture_fraction": aperture,
        "noise_stream_key": f"{domain}|{int(profile)}|{seed}",
        "active_exact_order_score": active_score["exact_order_score"],
        "off_exact_order_score": off_exact_order_score(domain, profile, seed, aperture),
    }


def summarize_phase_rows(rows: list[dict[str, Any]], threshold: float) -> dict[str, Any]:
    active = [row["active_exact_order_score"] for row in rows]
    off = [row["off_exact_order_score"] for row in rows]
    return {
        "records": len(rows),
        "threshold": threshold,
        "active_score": describe(active),
        "active_threshold_exceedances": sum(value > threshold for value in active),
        "active_threshold_exceedance_fraction": sum(value > threshold for value in active) / len(rows),
        "off_score": describe(off),
        "off_threshold_exceedances": sum(value > threshold for value in off),
        "reporting_blocks": [],
    }


def prior_reference() -> dict[str, Any]:
    prior_result_bytes = read_bytes(PRIOR_RESULT_REL)
    prior_result = json.loads(prior_result_bytes)
    primary = [
        {
            "domain": row["domain"],
            "phase_offset_ticks": row["raw_window_phase_offset_ticks"],
            "records": row["order_score"]["count"],
            "exceedance_fraction": row["order_score"]["above_null_threshold_fraction"],
        }
        for row in prior_result["holdout_summaries"]
        if row["model"] == "ask_direct" and row["aperture_fraction"] == 0.6
        and row["raw_window_phase_offset_ticks"] in (0, 48)
    ]
    if len(primary) != 4:
        raise ValueError("prior phase result lacks direct-ASK primary phase rows")
    return {
        "prior_method_sha256": sha256(read_bytes(PRIOR_METHOD_REL)),
        "prior_freeze_sha256": sha256(read_bytes(PRIOR_FREEZE_REL)),
        "prior_result_sha256": sha256(prior_result_bytes),
        "prior_holdout_rows_sha256": sha256(read_bytes(PRIOR_ROWS_REL)),
        "prior_unpaired_ask_direct_60_percent_rates_phase_0_vs_48": primary,
    }


def compute_analysis() -> dict[str, Any]:
    calibration: list[dict[str, Any]] = []
    calibration_groups = {
        (domain, aperture, phase): []
        for domain in DOMAINS for aperture in APERTURES for phase in PHASES
    }
    for model in NULL_MODELS:
        for profile in PROFILES:
            for offset in range(CONFIG["calibration_seed_count"]):
                seed = CONFIG["calibration_seed_start"] + offset
                seed_jitter = jitter(seed)
                for phase in PHASES:
                    latent = latent_for(model, profile, seed, phase)
                    bits = base.frame_bits(BASE["symbol_profiles"][profile])
                    for domain in DOMAINS:
                        active_samples = base.channel_samples(domain, True, latent, SIGMA, seed, profile)
                        for aperture in APERTURES:
                            score = base.score_order(base.aperture_means(active_samples, aperture), bits)["exact_order_score"]
                            if score is None or not math.isfinite(score):
                                raise ValueError(f"invalid calibration score {domain}/{aperture}/{phase}/{model}/{profile}/{seed}")
                            row = {
                                "domain": domain, "aperture_fraction": aperture,
                                "phase_offset_ticks": phase, "model": model,
                                "profile": int(profile), "seed": seed,
                                "exact_order_score": score,
                                "start_jitter_retained_samples": seed_jitter["start"],
                                "period_fractional_jitter": seed_jitter["period"],
                            }
                            calibration.append(row)
                            calibration_groups[(domain, aperture, phase)].append(score)
    thresholds = {}
    for domain in DOMAINS:
        for aperture in APERTURES:
            for phase in PHASES:
                ident = threshold_id(domain, aperture, phase)
                scores = calibration_groups[(domain, aperture, phase)]
                if len(scores) != 432:
                    raise ValueError(f"calibration count mismatch at {ident}: {len(scores)}")
                thresholds[ident] = {
                    "threshold_id": ident, "domain": domain,
                    "aperture_fraction": aperture, "phase_offset_ticks": phase,
                    "records": len(scores),
                    "per_null_model_records": {model: 216 for model in NULL_MODELS},
                    "rule": CONFIG["threshold_rule"],
                    "threshold": nearest_rank(scores, CONFIG["calibration_null_quantile"]),
                }

    holdout: list[dict[str, Any]] = []
    for model in MODELS:
        for profile in PROFILES:
            for offset in range(CONFIG["holdout_seed_count"]):
                seed = CONFIG["holdout_seed_start"] + offset
                for domain in DOMAINS:
                    for phase in PHASES:
                        latent = latent_for(model, profile, seed, phase)
                        active_samples = base.channel_samples(domain, True, latent, SIGMA, seed, profile)
                        for aperture in APERTURES:
                            row = score_pair(domain, model, profile, seed, phase, aperture, active_samples)
                            holdout.append(row)

    common_random_streams = []
    common_random_stream_map = {}
    for domain in DOMAINS:
        for profile in PROFILES:
            for offset in range(CONFIG["holdout_seed_count"]):
                seed = CONFIG["holdout_seed_start"] + offset
                key = f"{domain}|{profile}|{seed}"
                identity = {
                    "domain": domain, "profile": int(profile), "seed": seed,
                    "active_noise_stream_sha256": noise_hash(domain, True, seed, profile),
                    "off_noise_stream_sha256": noise_hash(domain, False, seed, profile),
                }
                common_random_streams.append(identity)
                common_random_stream_map[key] = identity

    group_rows: dict[tuple[str, str, float, int], list[dict[str, Any]]] = {
        (domain, model, aperture, phase): []
        for domain in DOMAINS for model in MODELS for aperture in APERTURES for phase in PHASES
    }
    for row in holdout:
        group_rows[(row["domain"], row["model"], row["aperture_fraction"], row["phase_offset_ticks"])].append(row)
    summaries = []
    for domain in DOMAINS:
        for model in MODELS:
            for aperture in APERTURES:
                for phase in PHASES:
                    ident = threshold_id(domain, aperture, phase)
                    rows = group_rows[(domain, model, aperture, phase)]
                    summary = summarize_phase_rows(rows, thresholds[ident]["threshold"])
                    summary["reporting_blocks"] = []
                    for block in range(1, CONFIG["holdout_block_count"] + 1):
                        selected = [row for row in rows if math.floor(
                            (row["seed"] - CONFIG["holdout_seed_start"]) / CONFIG["holdout_seeds_per_block"]
                        ) + 1 == block]
                        above = sum(row["active_exact_order_score"] > thresholds[ident]["threshold"] for row in selected)
                        summary["reporting_blocks"].append({
                            "block": block, "records": len(selected),
                            "active_threshold_exceedances": above,
                            "active_threshold_exceedance_fraction": above / len(selected),
                            "active_score_mean": base.mean([row["active_exact_order_score"] for row in selected]),
                            "off_score_mean": base.mean([row["off_exact_order_score"] for row in selected]),
                        })
                    if len(rows) != 324 or any(item["records"] != 54 for item in summary["reporting_blocks"]):
                        raise ValueError(f"holdout allocation mismatch {domain}/{model}/{aperture}/{phase}")
                    summaries.append({
                        "domain": domain, "model": model,
                        "aperture_fraction": aperture, "phase_offset_ticks": phase,
                        "threshold_id": ident, "calibration_records": thresholds[ident]["records"],
                        **summary,
                    })

    phase_pairs = []
    primary_contrasts = []
    for domain in DOMAINS:
        for model in MODELS:
            for aperture in APERTURES:
                paired: dict[tuple[int, int], dict[int, dict[str, Any]]] = {}
                for row in holdout:
                    if (row["domain"], row["model"], row["aperture_fraction"]) != (domain, model, aperture):
                        continue
                    paired.setdefault((row["profile"], row["seed"]), {})[row["phase_offset_ticks"]] = row
                if len(paired) != 324 or any(any(phase not in rows for phase in PHASES) for rows in paired.values()):
                    raise ValueError(f"paired phase rows incomplete {domain}/{model}/{aperture}")
                phase0_rows = [rows[0] for rows in paired.values()]
                phase48_rows = [rows[48] for rows in paired.values()]
                for phase in PHASES[1:]:
                    differences = []
                    for rows in paired.values():
                        zero = rows[0]
                        current = rows[phase]
                        noise_identity = common_random_stream_map.get(
                            f"{domain}|{zero['profile']}|{zero['seed']}"
                        )
                        if noise_identity is None:
                            raise ValueError("missing common-random noise identity")
                        noise_key = f"{domain}|{zero['profile']}|{zero['seed']}"
                        if current["noise_stream_key"] != zero["noise_stream_key"] or zero["noise_stream_key"] != noise_key:
                            raise ValueError("paired phase rows do not share a common-random identity")
                        zero_threshold = thresholds[threshold_id(domain, aperture, 0)]["threshold"]
                        phase_threshold = thresholds[threshold_id(domain, aperture, phase)]["threshold"]
                        differences.append({
                            "block": math.floor((zero["seed"] - CONFIG["holdout_seed_start"])
                                                / CONFIG["holdout_seeds_per_block"]) + 1,
                            "score_difference": current["active_exact_order_score"] - zero["active_exact_order_score"],
                            "exceedance_difference": int(current["active_exact_order_score"] > phase_threshold)
                            - int(zero["active_exact_order_score"] > zero_threshold),
                            "off_score_difference": current["off_exact_order_score"] - zero["off_exact_order_score"],
                            "off_noise_identical": current["noise_stream_key"] == zero["noise_stream_key"]
                            and len(noise_identity["off_noise_stream_sha256"]) == 64,
                            "active_noise_identical": current["noise_stream_key"] == zero["noise_stream_key"]
                            and len(noise_identity["active_noise_stream_sha256"]) == 64,
                        })
                    score_diffs = [row["score_difference"] for row in differences]
                    exceed_diffs = [row["exceedance_difference"] for row in differences]
                    off_diffs = [row["off_score_difference"] for row in differences]
                    blocks = []
                    for block in range(1, CONFIG["holdout_block_count"] + 1):
                        selected = [row for row in differences if row["block"] == block]
                        blocks.append({
                            "block": block, "paired_units": len(selected),
                            "active_score_difference_mean": base.mean([row["score_difference"] for row in selected]),
                            "active_exceedance_difference_mean": base.mean([row["exceedance_difference"] for row in selected]),
                            "off_score_difference_mean": base.mean([row["off_score_difference"] for row in selected]),
                        })
                    primary = model == CONFIG["primary"]["model"] and aperture == CONFIG["primary"]["aperture_fraction"] and phase == 48
                    contrast = {
                        "domain": domain, "model": model, "aperture_fraction": aperture,
                        "phase_offset_ticks": phase, "paired_units": len(differences),
                        "active_score_difference_from_phase_zero": describe(score_diffs),
                        "active_exceedance_difference_from_phase_zero": describe(exceed_diffs),
                        "off_score_difference_from_phase_zero": describe(off_diffs),
                        "off_score_equal_pairs": sum(value == 0 for value in off_diffs),
                        "identical_active_noise_hash_pairs": sum(row["active_noise_identical"] for row in differences),
                        "identical_off_noise_hash_pairs": sum(row["off_noise_identical"] for row in differences),
                        "reporting_blocks": blocks,
                        "primary": primary,
                    }
                    phase_pairs.append(contrast)
                    if not primary:
                        continue
                    threshold0 = thresholds[threshold_id(domain, aperture, 0)]["threshold"]
                    threshold48 = thresholds[threshold_id(domain, aperture, 48)]["threshold"]
                    primary_contrasts.append({
                        "domain": domain, "model": model, "aperture_fraction": aperture,
                        "paired_units": len(differences),
                        "phase_0_threshold": threshold0, "phase_48_threshold": threshold48,
                        "phase_0_active_exceedances": sum(row["active_exact_order_score"] > threshold0 for row in phase0_rows),
                        "phase_0_active_exceedance_fraction": base.mean([int(row["active_exact_order_score"] > threshold0) for row in phase0_rows]),
                        "phase_48_active_exceedances": sum(row["active_exact_order_score"] > threshold48 for row in phase48_rows),
                        "phase_48_active_exceedance_fraction": base.mean([int(row["active_exact_order_score"] > threshold48) for row in phase48_rows]),
                        "paired_exceedance_difference": describe(exceed_diffs),
                        "phase_0_active_score": describe([row["active_exact_order_score"] for row in phase0_rows]),
                        "phase_48_active_score": describe([row["active_exact_order_score"] for row in phase48_rows]),
                        "paired_active_score_difference": describe(score_diffs),
                        "paired_off_score_difference": describe(off_diffs),
                        "reporting_blocks": blocks,
                        "classification": "DESCRIPTIVE_SYNTHETIC_ONLY",
                    })

    invariant_groups: dict[tuple, dict[int, dict[str, Any]]] = {}
    for row in holdout:
        key = (row["domain"], row["model"], row["profile"], row["seed"], row["aperture_fraction"])
        invariant_groups.setdefault(key, {})[row["phase_offset_ticks"]] = row
    invariant_count = 0
    for key, phases in invariant_groups.items():
        if any(phase not in phases for phase in PHASES):
            raise ValueError(f"off control missing phase {key}")
        first = phases[0]
        for phase in PHASES[1:]:
            row = phases[phase]
            identity = common_random_stream_map.get(
                f"{key[0]}|{key[2]}|{key[3]}"
            )
            if (row["off_exact_order_score"] != first["off_exact_order_score"]
                    or identity is None
                    or len(identity["off_noise_stream_sha256"]) != 64
                    or len(identity["active_noise_stream_sha256"]) != 64
                    or row["noise_stream_key"] != first["noise_stream_key"]
                    or first["noise_stream_key"] != f"{key[0]}|{key[2]}|{key[3]}"):
                raise ValueError(f"phase-invariant off control differs {key}")
            invariant_count += 1

    calibration_balance = timing_balance(CONFIG["calibration_seed_start"], CONFIG["calibration_seed_count"])
    holdout_balance = timing_balance(CONFIG["holdout_seed_start"], CONFIG["holdout_seed_count"], CONFIG["holdout_seeds_per_block"])
    if any(value != 8 for count in calibration_balance["1"].values() for value in count.values()):
        raise ValueError("calibration jitter is not balanced at eight per cell")
    if any(value != 2 for block in holdout_balance.values() for count in block.values() for value in count.values()):
        raise ValueError("holdout jitter is not balanced twice per cell in each block")
    if len(calibration) != 10368 or len(holdout) != 46656 or len(summaries) != 144 or len(phase_pairs) != 108 or len(primary_contrasts) != 2:
        raise ValueError("paired assay totals differ from registered design")
    expected_invariant = (len(holdout) // len(PHASES)) * (len(PHASES) - 1)
    return {
        "calibration_scores": calibration,
        "calibration_thresholds": thresholds,
        "common_random_stream_identities": common_random_streams,
        "calibration_timing_balance": calibration_balance,
        "holdout_timing_balance_by_block": holdout_balance,
        "holdout_trials": holdout,
        "holdout_summaries": summaries,
        "phase_pair_diagnostics": phase_pairs,
        "primary_contrasts": primary_contrasts,
        "phase_invariant_off_control": {
            "status": "PASS" if invariant_count == expected_invariant else "FAIL",
            "equal_off_score_and_common_random_identity_comparisons": invariant_count,
            "expected_comparisons": expected_invariant,
        },
    }


EXACT_INTEGER_FIELDS = {
    "active_threshold_exceedances",
    "block",
    "calibration_records",
    "calibration_seed_count",
    "calibration_seed_start",
    "count",
    "equal_off_score_and_common_random_identity_comparisons",
    "expected_comparisons",
    "holdout_block_count",
    "holdout_seed_count",
    "holdout_seed_start",
    "holdout_seeds_per_block",
    "identical_active_noise_hash_pairs",
    "identical_off_noise_hash_pairs",
    "negative_count",
    "off_score_equal_pairs",
    "off_threshold_exceedances",
    "paired_units",
    "phase_0_active_exceedances",
    "phase_48_active_exceedances",
    "period_fractional_jitter",
    "phase_offset_ticks",
    "positive_count",
    "profile",
    "records",
    "rows",
    "seed",
    "start_jitter_retained_samples",
    "state_drift",
    "state_only",
    "zero_count",
}
EXACT_INTEGER_PATH_PREFIXES = (
    "$.calibration_timing_balance.",
    "$.config.raw_window_phase_offsets[",
    "$.holdout_timing_balance_by_block.",
)


def deep_compare(expected: Any, actual: Any, path: str = "$", counter: list[int] | None = None) -> None:
    if counter is None:
        counter = [0]
    if isinstance(expected, bool) or isinstance(actual, bool):
        if expected is not actual:
            raise ValueError(f"{path}: boolean mismatch {expected!r} != {actual!r}")
        return
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        counter[0] += 1
        field = path.rsplit(".", 1)[-1].split("[", 1)[0]
        integer_path = any(path.startswith(prefix) for prefix in EXACT_INTEGER_PATH_PREFIXES)
        if (
            isinstance(expected, int) and isinstance(actual, int)
        ) or field in EXACT_INTEGER_FIELDS or integer_path:
            if float(expected) != float(actual):
                raise ValueError(f"{path}: exact numeric mismatch {expected!r} != {actual!r}")
            return
        # Node serializes integral-valued scores as JSON integers; Python may
        # retain a tiny nonzero float from the same statistic. Non-count score
        # fields therefore stay under the registered numeric tolerance.
        tolerance = 1e-8 + 2e-9 * max(1.0, abs(float(expected)), abs(float(actual)))
        if not math.isfinite(float(actual)) or abs(float(expected) - float(actual)) > tolerance:
            raise ValueError(f"{path}: numeric mismatch {expected!r} != {actual!r}")
        return
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or set(expected) != set(actual):
            raise ValueError(f"{path}: object keys differ")
        for key, value in expected.items():
            deep_compare(value, actual[key], f"{path}.{key}", counter)
        return
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(expected) != len(actual):
            raise ValueError(f"{path}: list lengths differ")
        for index, (left, right) in enumerate(zip(expected, actual, strict=True)):
            deep_compare(left, right, f"{path}[{index}]", counter)
        return
    if expected != actual:
        raise ValueError(f"{path}: value mismatch {expected!r} != {actual!r}")


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node-report", type=Path, required=True)
    args = parser.parse_args()
    freeze_bytes = read_bytes(FREEZE_REL)
    freeze = json.loads(freeze_bytes)
    if (freeze.get("schema") != "sdr8266-e4-paired-phase-freeze-v1"
            or freeze.get("claim_class") != "SYNTHETIC_ONLY"
            or freeze.get("status") != "FROZEN_SYNTHETIC_METHOD"
            or freeze.get("config") != CONFIG
            or freeze.get("source_identities") != identities()):
        raise ValueError("freeze schema, configuration, or source identities changed")
    rx_source = read_bytes(RX_SOURCE_REL).decode("utf-8")
    if "if ((index % kE4SampleStride) == 0)" not in rx_source or "energyGroup / decimation" not in rx_source:
        raise ValueError("pinned receiver source no longer matches D=16/stride-four path")

    report = json.loads(args.node_report.read_text(encoding="utf-8"))
    if report.get("schema") != "sdr8266-e4-paired-phase-result-v1":
        raise ValueError("unexpected Node result schema")
    if report.get("freeze_sha256") != sha256(freeze_bytes):
        raise ValueError("Node result is not tied to the current freeze")
    if report.get("source_identities") != identities() or report.get("config") != CONFIG:
        raise ValueError("Node result configuration or source identities differ")
    if (report.get("claim_class") != "SYNTHETIC_ONLY"
            or report.get("status") != "COMPLETED_SYNTHETIC_ONLY"
            or report.get("hardware_accessed") is not False
            or report.get("serial_ports_opened") is not False
            or report.get("radio_emission") is not False
            or report.get("physical_operations") != "NONE; no hardware, serial, capture, seed draw, flash, or RF used"):
        raise ValueError("Node result must remain synthetic-only and operation-free")

    artifact = report.get("holdout_trial_artifact")
    if not isinstance(artifact, dict) or artifact.get("format") != "jsonl":
        raise ValueError("Node result lacks its holdout JSONL artifact")
    filename = artifact.get("filename")
    if not isinstance(filename, str) or Path(filename).name != filename:
        raise ValueError("holdout filename must be a basename")
    artifact_bytes = (args.node_report.parent / filename).read_bytes()
    if sha256(artifact_bytes) != artifact.get("sha256"):
        raise ValueError("holdout JSONL hash differs from Node result")
    holdout_rows = [json.loads(line) for line in artifact_bytes.decode("utf-8").splitlines() if line]
    if len(holdout_rows) != artifact.get("rows"):
        raise ValueError("holdout row count differs from Node result")

    expected = compute_analysis()
    expected_holdout = expected.pop("holdout_trials")
    expected["holdout_trial_artifact"] = {
        "format": "jsonl", "filename": filename,
        "rows": len(holdout_rows), "sha256": sha256(artifact_bytes),
    }
    deep_compare(prior_reference(), report.get("prior_unpaired_grid_reference"), "$.prior_unpaired_grid_reference")
    counter = [0]
    for key, value in expected.items():
        deep_compare(value, report.get(key), f"$.{key}", counter)
    deep_compare(expected_holdout, holdout_rows, "$.holdout_trials", counter)
    if (len(expected_holdout) != 46656 or len(expected["calibration_scores"]) != 10368
            or len(expected["calibration_thresholds"]) != 24
            or len(expected["holdout_summaries"]) != 144
            or len(expected["phase_pair_diagnostics"]) != 108
            or expected["phase_invariant_off_control"]["status"] != "PASS"):
        raise ValueError("independent replay failed exact design counts or off control")
    print(json.dumps({
        "status": "PASS", "claim_class": "SYNTHETIC_ONLY",
        "calibration_scores": len(expected["calibration_scores"]),
        "threshold_cells": len(expected["calibration_thresholds"]),
        "holdout_rows": len(expected_holdout),
        "holdout_summaries": len(expected["holdout_summaries"]),
        "paired_phase_diagnostics": len(expected["phase_pair_diagnostics"]),
        "primary_contrasts": expected["primary_contrasts"],
        "numeric_fields": counter[0],
        "hardware_accessed": False,
        "serial_ports_opened": False,
        "radio_emission": False,
    }, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # concise failing-path diagnostics for CI
        print(f"FAIL: {error}", file=sys.stderr)
        sys.exit(1)

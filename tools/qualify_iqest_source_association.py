#!/usr/bin/env python3
"""Qualify the IQ_EST source-association scorer on deterministic code fixtures."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.iqest_source_association import (mean_code_power,
                                               score_off_on_off_blocks)

_OUTPUTS = 64
_BLOCKS = 12
_SEED = 0x826601


def _capture(rng: random.Random, *, source: bool, sigma: float = 90.0,
             dc_i: int = 0, dc_q: int = 0) -> list[tuple[int, int]]:
    samples: list[tuple[int, int]] = []
    source_phase = rng.uniform(-math.pi, math.pi)
    for index in range(_OUTPUTS):
        i_value = int(round(rng.gauss(dc_i, sigma)))
        q_value = int(round(rng.gauss(dc_q, sigma)))
        if source:
            # Generic sustained synthetic complex-code perturbation, not an RF model.
            amplitude = 420
            phase = source_phase + index * 0.31
            i_value += round(amplitude * math.cos(phase))
            q_value += round(amplitude * math.sin(phase))
        samples.append((max(-32768, min(32767, i_value)),
                        max(-32768, min(32767, q_value))))
    return samples


def _power_triplet(before: float, middle: float, after: float) -> dict[str, float]:
    return {
        "off_before_code_power": before,
        "middle_code_power": middle,
        "off_after_code_power": after,
    }


def synthetic_cases(seed: int = _SEED) -> dict[str, dict[str, Any]]:
    rng = random.Random(seed)
    positive = []
    null = []
    assignment_swap = []
    sham = []
    sham_transient = []
    for _ in range(_BLOCKS):
        off_before = _capture(rng, source=False)
        on = _capture(rng, source=True)
        off_after = _capture(rng, source=False)
        positive.append({
            "off_before_code_power": mean_code_power(off_before),
            "middle_code_power": mean_code_power(on),
            "off_after_code_power": mean_code_power(off_after),
        })

        null_before = _capture(rng, source=False)
        null_on = _capture(rng, source=False)
        null_after = _capture(rng, source=False)
        null.append({
            "off_before_code_power": mean_code_power(null_before),
            "middle_code_power": mean_code_power(null_on),
            "off_after_code_power": mean_code_power(null_after),
        })

        # Label-swap control: active and off roles are reversed while samples
        # remain unchanged. This tests state assignment, not IQ sample order.
        assignment_swap.append({
            "off_before_code_power": mean_code_power(on),
            "middle_code_power": mean_code_power(off_before),
            "off_after_code_power": mean_code_power(off_after),
        })
        sham_before = _capture(rng, source=False)
        sham_middle = _capture(rng, source=False)
        sham_after = _capture(rng, source=False)
        sham.append({
            "off_before_code_power": mean_code_power(sham_before),
            "middle_code_power": mean_code_power(sham_middle),
            "off_after_code_power": mean_code_power(sham_after),
        })
        sham_transient.append(_power_triplet(100.0, 200.0, 100.0))

    linear_code_power_drift = []
    constant_sham = []
    before = mean_code_power([(0, 0)] * _OUTPUTS)
    midpoint = mean_code_power([(3, 1)] * _OUTPUTS)
    after = mean_code_power([(4, 2)] * _OUTPUTS)
    for _ in range(_BLOCKS):
        linear_code_power_drift.append(_power_triplet(before, midpoint, after))
        constant_sham.append(_power_triplet(before, midpoint, after))

    center_transient_active = [_power_triplet(100.0, 200.0, 100.0)
                               for _ in range(_BLOCKS)]

    return {
        "positive": {"blocks": positive, "sham_blocks": sham, "expected": "PASS"},
        "null": {"blocks": null, "sham_blocks": sham, "expected": "FAIL"},
        "linear_code_power_drift": {
            "blocks": linear_code_power_drift,
            "sham_blocks": constant_sham,
            "expected": "FAIL",
        },
        "source_state_assignment_swap": {
            "blocks": assignment_swap, "sham_blocks": sham, "expected": "FAIL",
        },
        "common_middle_slot_transient": {
            "blocks": center_transient_active,
            "sham_blocks": sham_transient,
            "expected": "FAIL",
        },
    }


def qualify(seed: int = _SEED) -> dict[str, Any]:
    cases: dict[str, Any] = {}
    for name, fixture in synthetic_cases(seed).items():
        scored = score_off_on_off_blocks(
            fixture["blocks"], sham_blocks=fixture["sham_blocks"],
            acquisition_integrity="PASS",
            source_state_integrity="PASS",
        )
        cases[name] = {
            "expected": fixture["expected"],
            "observed": scored["result"],
            "result_matches_expected": scored["result"] == fixture["expected"],
            "positive_delta_blocks": scored["positive_delta_blocks"],
            "median_active_minus_bracketed_off_code2":
                scored["median_active_minus_bracketed_off_code2"],
            "median_active_off_off_absolute_delta_code2":
                scored["median_active_off_off_absolute_delta_code2"],
            "median_absolute_sham_center_delta_code2":
                scored["median_absolute_sham_center_delta_code2"],
            "median_effect_control_ratio": scored["median_effect_control_ratio"],
        }
    passed = all(case["result_matches_expected"] for case in cases.values())
    return {
        "schema": "sdr8266-iqest-source-association-scorer-qualification-v1",
        "claim_class": "DETERMINISTIC-SYNTHETIC-SCORER-QUALIFICATION",
        "result": "PASS" if passed else "FAIL",
        "seed": seed,
        "fixture_blocks_per_case": _BLOCKS,
        "iq_codes_per_capture": _OUTPUTS,
        "cases": cases,
        "scope": (
            "Deterministic code-domain fixtures exercise the scorer only. They do not "
            "estimate false-positive rates, validate a physical source, establish RF "
            "calibration, or provide evidence from the three retained source-off captures."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True,
                        help="new qualification JSON receipt")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(f"refusing to overwrite qualification receipt: {output}")
    result = qualify()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8", newline="\n")
    print(json.dumps({"output": output.as_posix(), "result": result["result"],
                      "cases": {name: row["observed"]
                                for name, row in result["cases"].items()}}, indent=2))
    return 0 if result["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
